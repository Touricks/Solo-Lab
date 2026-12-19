#!/usr/bin/env python3
"""What an initialisation checks: the machine before it starts, the four layers after it.

    python3.12 -I scripts/check.py precheck
    python3.12 -I scripts/check.py check --target DIR [--live] [--sessions FILE] [--readback FILE]

check reports four layers: the project's own files, the Feishu side, the sessions, the scribe's
writes. It returns 0 only when all four are ready. --live reads Feishu back (read
only); --sessions takes the client's own list of sessions saved as JSON; --readback takes each
session's model, effort and context window as the client reported them, holds the model against
the pool plan and the window against the session that initialised, and prints the table.

What the project should look like is setup_core.py's.
Python 3.12 standard library only.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import orgspec  # noqa: E402
import ledger_core  # noqa: E402
import space  # noqa: E402
import setup_core  # noqa: E402
import project_paths  # noqa: E402
import migrate  # noqa: E402

MIN_VERSIONS = {"lark-cli": "1.0.96", "meegle": "1.0.23", "claude": "2.1.219"}


def version_tuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "")[:3])


def python_on_path():
    """(found, detail) for the precheck: the hooks and every command in the role texts start with PYTHON."""
    path = shutil.which(setup_core.PYTHON)
    if not path:
        return False, "PATH 里找不到 %s：hook 和角色说明里的命令都用它；先装一个，比如 brew install python@3.12" % setup_core.PYTHON
    code, out, err = setup_core.run([path, "--version"])
    return code == 0, "%s（%s）" % ((out or err or "").strip() or "?", path)


def precheck():
    rows = []

    def add(item, status, detail):
        rows.append((item, status, detail))

    found, detail = python_on_path()
    add(setup_core.PYTHON, "通过" if found else "失败", detail)

    if sys.platform == "darwin":
        apps = [p for p in ("/Applications/Lark.app", "/Applications/Feishu.app",
                            os.path.expanduser("~/Applications/Lark.app"),
                            os.path.expanduser("~/Applications/Feishu.app")) if os.path.isdir(p)]
        add("飞书客户端", "通过" if apps else "提醒", apps[0] if apps else "没找到 Lark.app 或 Feishu.app；网页版也能用")
    else:
        add("飞书客户端", "跳过", "不是 macOS，请人工确认")
    for cli, cmd in (("lark-cli", ["lark-cli", "--version"]), ("meegle", ["meegle", "version"]),
                     ("claude", ["claude", "--version"])):
        code, out, err = setup_core.run(cmd)
        found = re.findall(r"\d+\.\d+\.\d+", out or "")
        if code != 0 or not found:
            add("%s 版本" % cli, "提醒" if cli == "claude" else "失败",
                (err or out or "未安装").strip()[:120] + ("；只装了桌面应用时没有这条命令，不影响" if cli == "claude" else ""))
        else:
            ok = version_tuple(found[0]) >= version_tuple(MIN_VERSIONS[cli])
            add("%s 版本" % cli, "通过" if ok else "失败", "%s（最低 %s）" % (found[0], MIN_VERSIONS[cli]))
    code, out, _ = setup_core.run(["lark-cli", "doctor"], 60)
    try:
        doctor = json.loads(out)
        bad = [c for c in doctor.get("checks", []) if c.get("status") != "pass"]
        add("lark-cli doctor", "通过" if doctor.get("ok") else "失败",
            "；".join("%s=%s" % (c.get("name"), c.get("status")) for c in bad) or "全部通过")
    except ValueError:
        add("lark-cli doctor", "失败", "输出不是 JSON（退出码 %s）" % code)
    code, out, _ = setup_core.run(["lark-cli", "auth", "status"])
    try:
        ok, user = setup_core.lark_user_ready(json.loads(out))
        add("lark-cli 用户身份", "通过" if ok else "失败", "status=%s tokenStatus=%s%s" % (
            user.get("status"), user.get("tokenStatus"), "" if ok else "；运行 setup.py login 发起登录，研究员扫码"))
        if ok:                                         # 1.1.6: a 研究员待办 is paired with a Feishu task assigned to the researcher
            lacking = setup_core.lark_missing_scopes(user)
            add("飞书任务权限", "提醒" if lacking else "通过",
                "登录里缺 %s：研究员待办建不了飞书任务，只留在本地。研究员在自己的终端运行 lark-cli auth login --domain task 补上（登录只由他本人做）" % "、".join(lacking)
                if lacking else "任务和任务清单的读写权限都有" if user.get("scope") else "lark-cli 没有报登录带的权限，没有核对")
    except ValueError:
        add("lark-cli 用户身份", "失败", "auth status 输出不是 JSON（退出码 %s）" % code)
    code, _, _ = setup_core.run(["meegle", "auth", "status"])
    add("meegle 登录", "通过" if code == 0 else "失败",
        "退出码 %s%s" % (code, "" if code == 0 else "；运行 setup.py login 发起登录，研究员扫码"))
    code, out, _ = setup_core.run(["meegle", "project", "search", "--page-num", "1", "--format", "json"], 60)
    try:
        projects = (json.loads(out) or {}).get("projects") or []
        add("飞书项目权限", "通过" if projects else "提醒",
            "能访问 %d 个空间" % len(projects) if projects else "这个账号还看不到任何空间；初始化时用模板新建一个")
    except ValueError:
        add("飞书项目权限", "失败", "project search 输出不是 JSON（退出码 %s）" % code)
    code, out, _ = setup_core.run(["meegle", "telemetry", "status"])
    try:
        enabled = json.loads(out).get("enabled")
        add("meegle 诊断上报", "提醒" if enabled else "通过",
            "开着，请研究员决定是否关闭（meegle telemetry disable，本人执行）" if enabled else "已关闭")
    except ValueError:
        add("meegle 诊断上报", "跳过", "telemetry 子命令不可用（退出码 %s）" % code)
    add("Python", "通过" if sys.version_info[:2] >= (3, 9) else "失败", sys.version.split()[0])
    for name in ("lark-doc", "lark-wiki", "meegle"):
        here = any(os.path.isdir(os.path.expanduser(os.path.join(b, name))) for b in ("~/.claude/skills", "~/.agents/skills"))
        add("技能 %s" % name, "通过" if here else "提醒", "已安装" if here else "没找到；书记员用账本脚本，不依赖它，但人工排查时有用")
    width = max(len(r[0]) for r in rows)
    for item, status, detail in rows:
        print("%s  %s  %s" % (item.ljust(width), status, detail))
    failed = [r for r in rows if r[1] == "失败"]
    print("预检：%d 项失败。" % len(failed) if failed else "预检：没有失败项。")
    return 1 if failed else 0


# --------------------------------------------------------------- check
def local_layer(target, m):
    """(problems, reminders) of the project's own files against the plugin that made them."""
    problems, notes = [], []
    if m.get("plugin_version") != setup_core.plugin_version():
        problems.append("插件版本：项目是 %s，插件是 %s；重跑 init 预览差异" % (m.get("plugin_version"), setup_core.plugin_version()))
    rules = setup_core.read_text(os.path.join(orgspec.ORGSPEC_DIR, "rules.json"))
    if m.get("rules_sha256") != setup_core.sha256(rules):
        problems.append("规则文件和项目里的副本不一致；重跑 init 预览差异")
    if m.get("terms_sha256") != setup_core.sha256(setup_core.read_text(os.path.join(orgspec.ORGSPEC_DIR, "terms.zh.json"))):
        problems.append("术语表和项目里的副本不一致；重跑 init 预览差异")
    if m.get("contract_sha256") != setup_core.sha256(setup_core.read_text(os.path.join(orgspec.ORGSPEC_DIR, "contract.json"))):
        problems.append("约定文件和项目里的副本不一致；重跑 init 预览差异，再跑 space.py feishu --live 核对绑定")
    if m.get("plugin_scripts") != setup_core.plugin_scripts():
        problems.append("插件脚本的位置或内容和初始化时不同，hook 不再放行研究员会话里的 setup.py；重跑 init --apply"
                        "（hook 拦下时，请研究员在自己的终端里运行这一次）")
    task_path = os.path.join(target, project_paths.HOME, "task.json")
    fresh = None
    if os.path.isfile(task_path) and m.get("files", {}).get(".solo-lab/task.json") not in (None, setup_core.sha256(setup_core.read_text(task_path))):
        problems.append("改过：.solo-lab/task.json（和上次 init 生成的不同）。它由 init 生成，不手改：要改设置，把它复制到项目目录以外改好，再运行 init --task <改好的文件> --apply；"
                        "有 .solo-lab/task.json.new 的，对照合并。改回来之前，先不比对插件更新")
    else:
        try:      # regenerate from the project's own task and sequences: catches script, template and ID changes
            fresh = setup_core.build_plan(target, task_path, ",".join(m.get("sequences") or []) or None, own=True)
        except setup_core.SetupError as e:
            problems.append("没法按现在的插件重新生成来比对：%s" % e)
    if fresh:
        stale = [rel for rel, (content, _, keep) in sorted(fresh.files.items())
                 if not keep and m.get("files", {}).get(rel) != setup_core.sha256(content)]
        risk_reported = ".claude/hooks/lark-risk.json" in stale
        if risk_reported:                                   # follows the lark-cli on this machine, not the plugin
            stale.remove(".claude/hooks/lark-risk.json")
            table = (setup_core.load_json_file(os.path.join(target, ".claude", "hooks", "lark-risk.json")) or {}).get("lark_cli_version")
            problems.append("lark-cli 风险表和本机的 lark-cli 对不上：项目里的表按 %s 生成，本机是 %s；重跑 init 会换成对应的表" % (
                table or "未知版本", setup_core.installed_lark_version() or "没装 lark-cli"))
        table = (setup_core.load_json_file(os.path.join(target, ".claude", "hooks", "lark-risk.json")) or {}).get("lark_cli_version")
        installed = setup_core.installed_lark_version()
        if table and installed and installed != table and not risk_reported:
            notes.append("本机 lark-cli 是 %s，项目的风险表按 %s 生成（插件自带的表）；新命令的风险等级可能缺失，未知的写命令一律按写处理" % (installed, table))
        if stale:
            problems.append("现在的插件、规则或 .solo-lab/feishu/ids.json 生成的内容和初始化时不同（%d 个文件：%s）；重跑 init 预览差异" % (
                len(stale), "、".join(stale[:12]) + ("等" if len(stale) > 12 else "")))
        # init writes files and takes none away: a role an earlier version had leaves its definition behind
        roles_dir = os.path.join(target, ".claude", "agents")
        gone = sorted(".claude/agents/" + n for n in (os.listdir(roles_dir) if os.path.isdir(roles_dir) else [])
                      if n.endswith(".md") and ".claude/agents/" + n not in fresh.files)
        # ...and so does a sequence that --sequences took away: its roles are in the rules, and not in this project
        rules = orgspec.OrgSpec()
        known = {".claude/agents/%s.md" % name for seq, _, _ in rules.sequences() for name, _ in rules.roles_of(seq)}
        off, old = [g for g in gone if g in known], [g for g in gone if g not in known]
        if off:
            problems.append("这些角色所在的序列这个项目现在没有启用（--sequences 里去掉了）：%s；请研究员删掉这些文件" % "、".join(off))
        if old:
            problems.append("这些角色定义是旧版留下的，现在的规则里没有这些角色（1.1.0 起各序列只有 +1 和 +0 两级，带队的角色叫 <序列>-p1）：%s；请研究员删掉这些文件" % "、".join(old))
    for rel, digest in sorted(m.get("files", {}).items()):
        path = os.path.join(target, rel)
        if not os.path.isfile(path):
            problems.append("缺文件：%s" % rel)
        elif rel in (".solo-lab/org/decisions.md", ".solo-lab/org/phases.md") or rel.startswith((".solo-lab/spec/", ".solo-lab/packages/drafts/")):
            continue            # the researcher's and the project's documents; a draft gets its work item written in
        else:
            try:
                changed = setup_core.sha256(setup_core.read_text(path)) != digest
            except (UnicodeDecodeError, OSError):
                problems.append("读不了：%s（不是 UTF-8 编码？）" % rel)
                continue
            if changed and not (fresh and rel in fresh.files and setup_core.read_text(path) == fresh.files[rel][0]):
                problems.append("改过：%s（和初始化时不同）" % rel)
    for rel in m.get("pending_new", []):
        if os.path.isfile(os.path.join(target, rel + ".new")):
            problems.append("待合并：%s.new" % rel)
    # 1.1.8: a project that was migrated, and the plugin's files are at its root again. The guard refuses a session
    # that writes them there with an editing tool; a shell command it does not see. Goes with init --migrate.
    back = migrate.residue(target)
    if back:
        problems.append("项目根目录的旧位置又出现了插件的文件（%d 个）：%s。这个项目迁移过，它们现在的位置是前面加上 %s/："
                        "多半是哪个会话还照旧路径用 shell 写，或者迁移以前启动的进程还在跑。"
                        "核对内容，并进 %s/ 里对应的文件，再删掉旧位置的。" % (
                            len(back), "、".join(back[:12]) + ("等" if len(back) > 12 else ""), project_paths.HOME, project_paths.HOME))
    problem = setup_core.pair_problem(target)
    if problem:
        problems.append(problem)
    return problems, notes


def live_feishu(target, seqs):
    """Read the space and the knowledge nodes as they are now: the binding still holds and
    every node is in the knowledge space. Reads only."""
    spec = orgspec.OrgSpec()
    contract = orgspec.Contract(spec)
    ids = setup_core.load_json_file(os.path.join(target, project_paths.HOME, "feishu", "ids.json")) or {}
    m, wiki = ids.get("meegle") or {}, ids.get("wiki") or {}
    problems, notes = [], []
    try:
        old = space.binding_of(ids)
        _, now_, found, notes = setup_core.read_space(
            contract, {"project_key": m["project_key"], "simple_name": m.get("simple_name"), "name": m.get("space_name")}, {}, old)
        problems += ["空间结构：%s，%s。%s" % tuple(row) for row in found + space.stale(contract, old, now_)]
    except (setup_core.SetupError, KeyError) as e:
        problems.append("读不了飞书项目空间：%s" % e)
    nodes = wiki.get("nodes") or {}

    def lost(key):
        code, out, _ = setup_core.run(["lark-cli", "wiki", "+node-get", "--node-token", (nodes.get(key) or {}).get("node_token") or "", "--as", "user"], 60)
        try:
            doc = json.loads(out) if code == 0 else None
        except ValueError:
            doc = None
        where = ledger_core._find(doc or {}, ("space_id",))
        return not doc or bool(where) and str(where) != str(wiki.get("space_id"))
    keys = spec.node_keys(seqs)
    with ThreadPoolExecutor(max_workers=4) as workers:          # independent read-only requests
        bad = [k for k, gone in zip(keys, workers.map(lost, keys)) if gone]
    if bad:
        problems.append("知识库节点读不到，或者不在这个知识空间里（%d 个）：%s" % (len(bad), "、".join(bad[:8]) + ("等" if len(bad) > 8 else "")))
    return problems, list(notes)


def feishu_layer(target, m, live):
    """(problems, reminders): the binding, the knowledge space and its nodes, the links in .env."""
    seqs = m.get("sequences") or None
    problems = setup_core.feishu_gaps(target, seqs)
    if problems:
        return problems, []
    problems = env_gaps(target)
    lark = (setup_core.load_json_file(os.path.join(target, project_paths.HOME, "feishu", "ids.json")) or {}).get("lark") or {}
    if not (lark.get("todo_tasklist") or {}).get("guid"):      # 1.1.6: without it a 研究员待办 stays a line in pool.json
        problems.append("还没有飞书任务清单：运行 space.py feishu --target <项目目录> --live --apply，按“<空间名> 等研究员处理”找，没有就新建；"
                        "建不出来多半是登录没带飞书任务的读写权限，看 check.py precheck 的“飞书任务权限”一行")
    notes = []
    if live:
        more, notes = live_feishu(target, seqs)
        problems += more
    return problems, notes


def registered_here(target, meegle):
    """Has a work item been registered from this directory into the project space bound now? A registration receipt
    says when its item was made (registered_at); one made before the project moved to this space (meegle's
    previous_spaces) was made in another."""
    moved = [ledger_core.parse_stamp(p.get("left_at")) for p in meegle.get("previous_spaces") or [] if isinstance(p, dict)]
    since = max((t for t in moved if t), default=None)
    sent = os.path.join(target, project_paths.HOME, "packages", "sent")
    for name in sorted(os.listdir(sent)) if os.path.isdir(sent) else []:
        rec = setup_core.load_json_file(os.path.join(sent, name)) if name.endswith(".json") and not name.startswith("reply-") else None
        at = ledger_core.parse_stamp(rec.get("registered_at")) if isinstance(rec, dict) and rec.get("status") == "registered" else None
        if at and (since is None or at > since):
            return True
    return False


def scribe_layer(target, m):
    """(problems, reminders, what it found) of the scribe's writes. 1.2.0 (problem 65): init registers no research
    task, and this layer says what that registration used to show. The knowledge base: the tenant domain is kept,
    which the knowledge space's link is made of, and the scribe can write there once it built a node with docs.py
    ensure-node (obj_token kept); nodes it found there and only recorded say nothing of writing, so a reminder.
    Whether this account may edit the project space no read-only meegle command tells (1.0.27, 2026-12-17): it may in
    a space init made from the template, as its admin (meegle.created_by_init, written by the binding that found the
    space init had looked for in vain), and in one a work item was registered into from here; a reminder otherwise."""
    gaps = setup_core.scribe_gaps(target, m.get("sequences") or None)
    if gaps:
        return ["书记员的初始化写入还没做完：%s" % gaps[0]], [], []
    ids = setup_core.load_json_file(os.path.join(target, project_paths.HOME, "feishu", "ids.json")) or {}
    meegle, nodes = ids.get("meegle") or {}, (ids.get("wiki") or {}).get("nodes") or {}
    made = sum(1 for n in nodes.values() if isinstance(n, dict) and n.get("obj_token"))
    link = setup_core.env_values(target)[0]["FEISHU_WIKI_URL"]
    notes = []
    if made:
        found = ["知识库：能写，书记员用 docs.py ensure-node 建了 %d 个节点%s；知识空间的链接已记下：%s" % (
            made, "、沿用了 %d 个" % (len(nodes) - made) if len(nodes) > made else "", link)]
    else:
        found = ["知识库：%d 个节点都是沿用的；知识空间的链接已记下：%s" % (len(nodes), link)]
        notes.append("知识库：节点都是沿用的，书记员没往里写过，这个账号能不能写，第一次上传文档时验证")
    if registered_here(target, meegle):
        found.append("飞书项目：能写，这个目录往这个空间登记过工作项")
    elif meegle.get("created_by_init"):
        found.append("飞书项目：能写，空间是这次初始化用模板新建的")
    else:
        notes.append("飞书项目：绑定的是已有的空间，命令行查不了这个账号在空间里能不能编辑，第一次登记工作项时验证")
    return [], notes, found


def in_project(here, cwd):
    """Is a session's working directory the project directory or a directory inside it? A session that
    changed into runs/<序列>/ is still in the project (reported as a problem until 1.1.1); one in a
    worktree under .claude/worktrees is not: it works on a copy."""
    cwd = os.path.realpath(cwd)
    if cwd == here:
        return True
    rel = os.path.relpath(cwd, here)
    parts = rel.split(os.sep)
    return parts[0] != os.pardir and not os.path.isabs(rel) and parts[:2] != [".claude", "worktrees"]


def listed_sessions(target, path, plan, pl):
    """(problems, reminders) of the claims against the client's own list of sessions: the
    result of list_sessions saved as it came."""
    rows = setup_core.load_json_file(path)
    if not isinstance(rows, list):
        return ["--sessions 给的文件不是会话列表：把 list_sessions 的结果原样存成 JSON 文件（include_archived 写 true，limit 写够）"], []
    by_id = {str(r.get("sessionId")): r for r in rows if isinstance(r, dict)}
    label, here = plan.get("label"), os.path.realpath(target)
    desks = {str(c.get("desk")) for c in pl["claims"].values()}      # the session that initialised is not one of them
    gone, archived, elsewhere, loose, pinned, titled, unknown = [], [], [], [], [], [], []
    for name, claim in sorted(pl["claims"].items()):
        row = by_id.get(str(claim.get("desk")))
        if not row:
            gone.append(name)
            continue
        if row.get("isArchived"):
            archived.append(name)
        if row.get("cwd") and not in_project(here, row["cwd"]):
            elsewhere.append(name)
        above, seen = row, set()                       # a nested session is filed where the pool session above it is
        while above.get("startedBy") in desks and above["startedBy"] in by_id and above["startedBy"] not in seen:
            seen.add(above["startedBy"])
            above = by_id[above["startedBy"]]
        if "group" not in row and "group" not in above:
            unknown.append(name)
        elif label not in ((row.get("group") or {}).get("name"), (above.get("group") or {}).get("name")):
            loose.append(name)
        if row.get("pinned"):
            pinned.append(name)
        if row.get("title") != "[%s] %s" % (label, name):
            titled.append(name)
    some = lambda names: "、".join(names[:8]) + ("等" if len(names) > 8 else "")
    problems = [text % some(names) for names, text in (
        (gone, "客户端的会话列表里没有这些认领的会话：%s（会话被删了，或者列表没取全）"),
        (archived, "已经归档的会话还占着认领：%s"),
        (elsewhere, "工作目录不在项目目录里的会话：%s"),
        (loose, "不在侧栏分区“" + str(label) + "”里的会话：%s")) if names]
    notes = [text % some(names) for names, text in (
        (unknown, "客户端还没报告这些会话的分区，没核对：%s"),
        (pinned, "置顶了的会话：%s（会话池的会话归分区，不置顶）"),
        (titled, "标题不是“[" + str(label) + "] <会话名>”的会话：%s")) if names]
    return problems, notes


def session_readback(target, path):
    """(problems, reminders, rows): what each claimed session actually runs, against the pool plan
    and the session that initialised. The file is what get_session and get_usage reported, saved by
    that session: {"self": {model, effort, contextWindow}, "sessions": [{sessionId, model, effort,
    contextWindow}, ...]}; a value it could not read is null."""
    import pool
    data = setup_core.load_json_file(path)
    if not isinstance(data, dict) or not isinstance(data.get("self"), dict) or not isinstance(data.get("sessions"), list):
        return ["--readback 给的文件不是回读表：要写成 {\"self\": {...}, \"sessions\": [...]}，每条带 sessionId、model、effort、"
                "contextWindow，读不到的写 null；做法见 setup 技能第 8 步"], [], []
    pl, ok = pool.load(target)
    if not ok:
        return [], [], []                              # pool_health reports the broken claims table
    plan = setup_core.load_json_file(os.path.join(target, ".claude", "solo-lab", "pool-plan.json")) or {}
    entries = list(setup_core.plan_entries(plan))
    planned = {e["name"]: e["model"] for e in entries}
    by_role = {e["role"]: e["model"] for e in entries}
    window = lambda r: r.get("contextWindow") if type(r.get("contextWindow")) is int else None
    own, by_id = data["self"], {str(r.get("sessionId")): r for r in data["sessions"] if isinstance(r, dict)}
    names = [e["name"] for e in entries if e["name"] in pl["claims"]] + sorted(set(pl["claims"]) - set(planned))
    models, narrow, efforts, unread = [], [], [], []
    rows = [("本会话", "—", own.get("model"), own.get("effort"), window(own))]
    for name in names:
        claim = pl["claims"][name]
        r = by_id.get(str(claim.get("desk"))) or {}
        want = planned.get(name) or by_role.get(claim.get("role")) or "inherit"
        model, effort, size = r.get("model"), r.get("effort"), window(r)
        rows.append((name, want, model, effort, size))
        if not model or size is None:
            unread.append(name)
        if model and setup_core.model_tier(want) >= 0 and setup_core.model_tier(model) != setup_core.model_tier(want):
            models.append(name)
        if size is not None and window(own) and size < window(own):
            narrow.append(name)
        if effort and own.get("effort") and effort != own["effort"]:
            efforts.append(name)
    some = lambda names: "、".join(names[:8]) + ("等" if len(names) > 8 else "")
    problems, notes = [], []
    if models:
        problems.append("模型和开池清单不在一档的会话：%s。会话的模型不能高于开它的会话，入口要用 fable，做初始化的会话本身就得是 fable；"
                        "照回读表在应用里切换模型；要换默认，把 .solo-lab/task.json 复制到项目目录以外改 models，"
                        "运行 init --task <改好的文件> --apply" % some(models))
    if narrow:
        problems.append("窗口小于本会话（%d）的会话：%s。查用户设置、项目设置、项目本地设置里的 autoCompactWindow 和环境变量 "
                        "CLAUDE_CODE_AUTO_COMPACT_WINDOW；设置只在会话进程启动时读，改完请研究员退出并重开桌面应用" % (window(own), some(narrow)))
    if window(own) is None:
        notes.append("回读表里没有本会话的窗口，各会话的窗口没比对")
    if efforts:
        notes.append("推理强度和本会话（%s）不同的会话：%s" % (own["effort"], some(efforts)))
    if unread:
        notes.append("没读到模型或窗口的会话：%s（会话进程没在跑、还在启动或已归档时读不到；过一会儿重读，还读不到就写进交接）" % some(unread))
    return problems, notes, rows


def session_layer(target, m, listing=None):
    """(problems, reminders): every planned session holds its claim, one entry and one scribe,
    no pre-registration left over, one class of permission mode, all working in the project. The sessions opened that
    did not start, the researcher not asked about them yet, are a reminder: the hand-over asks him (1.2.0); one the
    client's list (listing) shows archived is not."""
    import pool
    problems, notes = pool_health(target, m)
    rows = setup_core.load_json_file(listing) if listing else None
    archived = {str(r.get("sessionId")) for r in rows if isinstance(r, dict) and r.get("isArchived")} if isinstance(rows, list) else set()
    left = [r for r in pool.failed_unasked(target) if r["id"] not in archived]
    if left:
        notes.append("开不起来、还留在侧栏里的会话：%s。交接时问研究员一次归不归档（pool.py failed --target <项目目录> 列出来）" % (
            "、".join("%s（%s）" % (r["name"], r["id"]) for r in left)))
    if listing:
        pl, ok = pool.load(target)
        plan = setup_core.load_json_file(os.path.join(target, ".claude", "solo-lab", "pool-plan.json")) or {}
        if ok:
            more, extra = listed_sessions(target, listing, plan, pl)
            problems += more
            notes += extra
    return problems, notes


def check(target, live=False, sessions=None, readback=None):
    """Is the project ready, layer by layer: its own files, the Feishu side, the sessions, the
    scribe's writes. 0 only when every layer is. --live reads Feishu back (read only);
    --readback holds each session's model, window and effort against the pool plan."""
    mpath = os.path.join(target, ".claude", "solo-lab", "manifest.json")
    if not os.path.isfile(mpath):
        print("没有 %s：这个目录还没初始化。" % mpath)
        return 2
    m = json.loads(setup_core.read_text(mpath))
    old = setup_core.old_project(target)
    if old:                                            # 1.2.0: a project of 1.1.x, in either layout; the local layer would advise an upgrade
        print("本地配置：1 个问题")
        print("  问题：" + old)
        print("检查：还有 1 个问题（本地配置 1）。飞书、会话、书记员写入三层没有查。")
        return 1
    stale = setup_core.old_layout_keys(target)
    if stale:                                          # 1.1.8: every layer would read an empty .solo-lab/ and say so
        print("本地配置：1 个问题")
        print("  问题：" + setup_core.not_migrated(stale))
        print("检查：还有 1 个问题（本地配置 1）。项目没迁移，飞书、会话、书记员写入三层没有查：迁移以后再跑。")
        return 1
    scribe = scribe_layer(target, m)
    layers = [("本地配置",) + local_layer(target, m), ("飞书",) + feishu_layer(target, m, live),
              ("会话",) + session_layer(target, m, sessions), ("书记员写入",) + scribe[:2]]
    said = {"书记员写入": scribe[2]}                  # 1.2.0: what the layer found, said before its reminders
    more, extra, rows = session_readback(target, readback) if readback else ([], [], [])
    layers[2] = ("会话", layers[2][1] + more, layers[2][2] + extra)
    for name, problems, notes in layers:
        print("%s：%s" % (name, "%d 个问题" % len(problems) if problems else "就绪"))
        for line in said.get(name, ()):
            print("  " + line)
        for n in notes:
            print("  提醒：" + n)
        for p in problems:
            print("  问题：" + p)
    if rows:
        print("回读表：")
        print("| 会话 | 清单模型 | 实际模型 | 推理强度 | 窗口 |")
        print("| --- | --- | --- | --- | --- |")
        for row in rows:
            print("| %s |" % " | ".join("读不到" if v is None else str(v) for v in row))
    bad = [(name, len(problems)) for name, problems, _ in layers if problems]
    print("检查：%s%s" % ("还有 %d 个问题（%s）" % (sum(n for _, n in bad), "、".join("%s %d" % x for x in bad)) if bad else "四层都就绪",
                        "" if live else "。飞书一侧只看了本地记下的标识；加 --live 回读飞书"))
    return 1 if bad else 0


def pool_health(target, manifest):
    """(problems, reminders) from the claims and the sessions' status files."""
    import pool
    policy = setup_core.load_json_file(os.path.join(target, ".claude", "hooks", "policy.json")) or {}
    if not policy.get("agents"):
        return ["读不到 .claude/hooks/policy.json"], []
    if not policy.get("entry_role") or not policy.get("scribe_role"):
        return ["policy.json 还是旧版的：先在 Claude 以外的终端里合并 .claude/hooks/ 下的 .new，重跑 init --apply，再查会话池"], []
    pl, ok = pool.load(target)
    if not ok:
        return ["读不出 .claude/state/pool.json：认领表坏了，账本写入会全部被拒；请研究员先看这个文件"], []
    problems, notes = [], []
    plan = setup_core.load_json_file(os.path.join(target, ".claude", "solo-lab", "pool-plan.json")) or {}
    planned = [e["name"] for e in setup_core.plan_entries(plan)]
    held = {}
    for c in pl["claims"].values():
        held.setdefault(c["role"], []).append(c["name"])
    retired = sorted(n for role, names in held.items() if role not in policy["agents"] for n in names)
    if retired:
        # 1.1.8: whom the work goes to is not said: the session of a retired role may be its sequence's +1 itself
        problems.append("认领表里有现在的规则没有的角色：%s。先让它们把手上的活交接出去，"
                        "再请研究员归档这些会话，逐个运行 pool.py release <会话名>" % "、".join(retired))
    for role in (policy["entry_role"], policy["scribe_role"]):
        if len(held.get(role, [])) > 1:
            problems.append("%s 有 %d 条认领（%s），只能有一条；请研究员 pool.py release 多余的" % (role, len(held[role]), "、".join(held[role])))
    failed = pool.failed_names(target, pl)              # 1.2.0: opened, did not start, not opened a third time
    missing = sorted(set(planned) - set(pl["claims"]) - set(failed))
    if missing:
        problems.append("会话池还没开齐：%s 没人认领（共 %d/%d 条认领）；清单见 pool.py open" % (
            "、".join(missing[:8]) + ("等" if len(missing) > 8 else ""), len(set(planned) & set(pl["claims"])), len(planned)))
    if failed:
        problems.append("开出来没起来、已记成开不起来的会话：%s。开池时不再补开，也不给它发消息：原样写进交接" % "、".join(
            "%s（%s）" % (n, failed[n].get("reason") or "原因没记下") for n in sorted(failed)))
    stale = [p["name"] for p in pl["permits"] if pool.card_expired(p, pool.now())]       # 1.1.10: these wait for nobody
    waiting = [p["name"] for p in pl["permits"] if not pool.card_expired(p, pool.now()) and p["name"] not in failed]
    if waiting:
        problems.append("有 %d 条预登记还没转正：%s。等这些会话开局认领；不要了的，请研究员在本项目目录里运行 pool.py release <会话名>"
                        % (len(waiting), "、".join(waiting)))
    if stale:
        notes.append("启动卡过了 %d 天没人点，这几条预登记已经作废：%s。会话池下次写入时自动清掉，不用处理"
                     % (pool.CARD_DAYS, "、".join(stale)))
    over = [r for r, names in held.items() if len(names) > pool.role_limit(policy, r)]
    if over:
        problems.append("超过上限的角色：%s" % "、".join(over))
    rows = pool.session_view(target, policy, pl)
    at = pool.now()
    gone = [r["name"] for r in rows if r["status"] == "offline" and r["last"] and at - pool.parse_time(r["last"]) > pool.OFFLINE_LONG]
    if gone:
        notes.append("离线超过 24 小时的会话：%s" % "、".join(gone))
    mixed = pool.mixed_modes(rows)
    if mixed:
        problems.append("权限模式和多数会话不是一类：%s（bypass 和其他模式之间的消息会被扣下）" % "、".join(mixed))
    away = [r["name"] for r in rows if r.get("cwd") and not in_project(os.path.realpath(target), r["cwd"])]
    if away:
        problems.append("工作目录不在项目目录里的会话：%s（会话要在项目目录里开，不开 worktree）" % "、".join(away))
    old = [r["name"] for r in rows if r.get("plugin_version") != manifest.get("plugin_version")]
    if old:
        notes.append("还停在旧版插件规则上的会话：%s；它们下次开局、压缩或清空上下文时收到新的角色说明，研究员退出并重开桌面应用的话下一轮就收到" % "、".join(old))
    versions = sorted({r["version"] for r in rows if r.get("version")})
    if len(versions) > 1:
        notes.append("池里的 Claude Code 版本不一致（%s）；行为有变化时重跑一遍会话池实验" % "、".join(versions))
    return problems, notes


def env_gaps(target):
    """Problems of the project's .env against .solo-lab/feishu/ids.json; other lines are not looked at."""
    values, missing = setup_core.env_values(target)
    if missing:
        return ["还写不了 .env：%s" % "；".join(missing)]
    current = setup_core.read_env(target)
    have = dict(line.strip().split("=", 1) for line in (current or "").split("\n")
                if line.strip().startswith(tuple(values)) and "=" in line)
    if have != values:
        return ["项目目录的 .env 还没有飞书项目和知识空间的链接，或者和 .solo-lab/feishu/ids.json 对不上：运行 setup.py env --target <项目目录> --apply"]
    return []


def main(argv=None):
    ap = argparse.ArgumentParser(description="初始化的前置检查和四层检查")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("precheck")
    p = sub.add_parser("check")
    p.add_argument("--target", required=True)
    p.add_argument("--live", action="store_true", help="只读回读飞书：结构和绑定、知识库节点")
    p.add_argument("--sessions", metavar="FILE", help="客户端 list_sessions 的结果存成的 JSON 文件：核对会话还在、没归档、都在项目分区里")
    p.add_argument("--readback", metavar="FILE",
                   help="本会话用 get_session、get_usage 读回的各会话模型、推理强度和窗口存成的 JSON 文件：模型对照开池清单，窗口和推理强度对照本会话")
    args = ap.parse_args(argv)
    try:
        setup_core.need_python()
        if args.cmd == "precheck":
            return precheck()
        if args.cmd == "check":
            return check(os.path.abspath(args.target), args.live, args.sessions, args.readback)
    except (setup_core.SetupError, ValueError, OSError) as e:
        print("出错：%s" % e)
        return 2
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
