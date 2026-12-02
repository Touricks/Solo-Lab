#!/usr/bin/env python3
"""What the initialisation scripts share: what a project should look like. The files init renders (agents,
project settings with permissions and hooks, CLAUDE.md, .solo-lab/org/, .solo-lab/packages/, .solo-lab/spec/, the hook policy, the pool
plan, the copy of the plugin's scripts and rules), the plan that holds them and what it would change in a
directory, and the helpers that read a project back.

setup.py (announce, init, login, env), check.py (precheck, check), space_cmd.py (space.py feishu, template)
and pool_open.py (pool.py open) load it; it has no commands of its own. It reads the plugin's scaffold and
rules next to it, so it stays where the plugin is installed and is not copied into a project.
Python 3.12 standard library only (1.0.12: until then 3.9, the python3 macOS ships).
"""
import datetime
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import orgspec  # noqa: E402
import ledger_core  # noqa: E402
import pool as pool_state  # noqa: E402
import space  # noqa: E402
import project_paths  # noqa: E402

PLUGIN_ROOT = orgspec.PLUGIN_ROOT
SCAFFOLD = os.path.join(PLUGIN_ROOT, "scaffold")
TEMPLATES = os.path.join(PLUGIN_ROOT, "skills", "packages", "assets")
DEFAULT_MODELS = {"p1": "opus", "p0": "opus", "pmo-p1": "fable"}
REQUIRED_SEQUENCES = ("pmo", "quality")
BIN_SCRIPTS = ("orgspec.py", "ledger_core.py", "ledger.py", "docs.py", "lessons.py", "workitem.py", "route.py", "notify.py", "todo.py",
               "space.py", "pool.py", "pool_cmd.py", "project_paths.py", "onboarding.py")
HOOK_SCRIPTS = ("guard.py", "audit.py", "instances.py", "inbox.py", "feishu_cmd.py")
SHARED_HOOK_SCRIPTS = ("pool.py", "project_paths.py")     # kept in scripts/, copied into the hooks too (pool.py loads the other)
# comms writes for readers other than the researcher: its +0s are opened when the first piece is due
# later: sequences that open with their +1 alone. 产品 and 算法 joined 运营 in 1.0.12 (the researcher, 2026-11-20): their
# work is one line of thought, and of 1217 messages a real pool sent in a day the sessions below their +1 received five.
# 1.1.0: a sequence has no middle rank (the researcher, 2026-11-21), so p0 is the only size left.
POOL_DEFAULTS = {"p0": 1, "later": ["comms", "product", "alg"], "max_sessions": 30, "label": ""}
# plugin scripts the researcher's own session runs from the plugin directory; the hook trusts them by path and hash
PLUGIN_RUN = ("setup.py", "check.py", "space.py", "pool.py", "onboarding.py")
FIRST_TASK = ledger_core.FIRST_TASK
POOL_SESSIONS = (7, 57)

# 1.1.0: no session runs a lark-cli write itself. A document is written through docs.py by the session that
# answers for it (the script checks who that is), moved to the archive by the scribe's workitem.py archive, and
# deleted by the researcher on the web: a session that wants one gone puts it on the researcher's to-do list.
# Until 1.0.12 the scribe had docs +create, docs +update, wiki +node-create, wiki +move and the drive comment
# commands, and from 1.0.10 the one high-risk command a session ran, wiki +node-delete.
SCRIBE_MEEGLE = ["workitem create", "workitem update", "comment add", "attachment +upload", "attachment prepare-upload"]
READ_ALLOW = [
    "Bash(lark-cli docs +fetch *)", "Bash(lark-cli docs +search *)", "Bash(lark-cli wiki +node-list *)",
    "Bash(lark-cli wiki +node-get *)", "Bash(lark-cli wiki +space-list *)",
    "Bash(lark-cli drive +list-comments *)", "Bash(lark-cli im +chat-messages-list *)",
    "Bash(lark-cli doctor)", "Bash(lark-cli whoami)", "Bash(lark-cli --version)",
    "Bash(lark-cli schema *)", "Bash(lark-cli * --help)",
    "Bash(meegle workitem get *)", "Bash(meegle workitem query *)", "Bash(meegle workitem meta-types *)",
    "Bash(meegle workitem meta-fields *)", "Bash(meegle workitem meta-roles *)",
    "Bash(meegle workitem meta-create-fields *)", "Bash(meegle workitem list-op-records *)",
    "Bash(meegle comment list *)", "Bash(meegle workflow get-node *)",
    "Bash(meegle workflow list-state-required *)", "Bash(meegle project search *)",
    "Bash(meegle view search *)", "Bash(meegle view get *)", "Bash(meegle user me *)",
    "Bash(meegle auth status)", "Bash(meegle telemetry status)", "Bash(meegle version)",
    "Bash(python3.12 -I .claude/solo-lab/bin/ledger.py get *)",
    "Bash(python3.12 -I .claude/solo-lab/bin/ledger.py next *)",
    "Bash(python3.12 -I .claude/solo-lab/bin/ledger.py query *)",
    "Bash(python3.12 -I .claude/solo-lab/bin/ledger.py trace *)",
    "Bash(python3.12 -I .claude/solo-lab/bin/ledger.py status *)",
    "Bash(python3.12 -I .claude/solo-lab/bin/ledger.py settled *)",
    "Bash(python3.12 -I .claude/solo-lab/bin/ledger.py mql *)",
    "Bash(python3.12 -I .claude/solo-lab/bin/ledger.py took *)",
    "Bash(python3.12 -I .claude/solo-lab/bin/space.py snapshot *)",
    "Bash(python3.12 -I .claude/solo-lab/bin/space.py bind *)",
    "Bash(python3.12 -I .claude/solo-lab/bin/space.py check *)",
    "Bash(python3.12 -I .claude/solo-lab/bin/space.py show *)",
    "Bash(python3.12 -I .claude/solo-lab/bin/route.py classify *)",
    "Bash(python3.12 -I .claude/solo-lab/bin/orgspec.py lint *)",
    "Bash(python3.12 -I .claude/solo-lab/bin/orgspec.py show *)",
]
# What no session runs, whatever its role: Claude Code refuses these before a hook is asked, and a hook's
# "allow" does not lift a deny. So nothing a role may run belongs here. Until 1.0.10 the list also denied
# every lark-cli command with --yes, and build_settings denied every high-risk command: the scribe's
# wiki +node-delete, which guard.py let through, was refused all the same. --yes and the high-risk commands
# are guard.py's to judge, by role (check_lark); the development repository's lint holds the two lists against each other.
ADMIN_DENY = [
    "Bash(lark-cli auth login *)",
    "Bash(lark-cli auth logout *)", "Bash(lark-cli config *)", "Bash(lark-cli profile *)",
    "Bash(lark-cli update *)", "Bash(meegle auth login *)", "Bash(meegle auth logout *)",
    "Bash(meegle telemetry enable *)", "Bash(meegle telemetry disable *)", "Bash(meegle config set *)",
    "Bash(meegle config init *)", "Bash(meegle preference *)", "Bash(meegle ai-handoff *)",
]


class SetupError(Exception):
    pass


class LaterOff(SetupError):
    """pool.later names a sequence that is not enabled. plain: the sentence without the way to enable it, for a
    run that has its own way to give (the rehearsal of a migration)."""

    def __init__(self, text, plain):
        super().__init__(text)
        self.plain = plain


# ------------------------------------------------------------- helpers
def sha256(data):
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def read_text(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def scaffold(rel):
    return read_text(os.path.join(SCAFFOLD, rel))


def render(template, values):
    def rep(m):
        if m.group(1) not in values:
            raise SetupError("模板缺少取值：%s" % m.group(1))
        return values[m.group(1)]
    return re.sub(r"\{\{([a-z_]+)\}\}", rep, template)


def dump_json(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2) + "\n"


def yaml_str(value):
    return json.dumps(value, ensure_ascii=False)


def bullets(items, indent=""):
    return "\n".join("%s- %s" % (indent, i) for i in items)


def code_list(items):
    return "、".join("`%s`" % p for p in items) if items else "无"


def run(cmd, timeout=30):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, "", str(e)


def plugin_version():
    try:
        return json.loads(read_text(os.path.join(PLUGIN_ROOT, ".claude-plugin", "plugin.json"))).get("version")
    except (OSError, ValueError):
        return None


# -------------------------------------------------------------- inputs
TASK_KEYS = ("name", "description", "runtime", "mode", "pool", "editable_paths", "protected_paths", "feishu", "models")
def load_task(path):
    """The task file, checked and filled in with the defaults.

    The task file holds only what scripts and hooks use: names, editable_paths (可改范围),
    protected_paths (评测协议), the Feishu space this project is bound to and the models.
    What the experiment is goes into .solo-lab/spec/spec.md and .solo-lab/spec/eval-protocol.md.
    """
    try:
        raw = json.loads(read_text(path))
    except (OSError, ValueError) as e:
        raise SetupError("读不到研究任务 %s：%s" % (path, e))
    if not isinstance(raw, dict):
        raise SetupError("研究任务 %s 要写成一个 JSON 对象" % path)
    return parse_task(raw)


def parse_task(raw):
    """What a task file says, checked and filled in with the defaults. Only this version's keys are read: a task
    file from an older plugin is written again (the researcher, 2026-11-23: no backward compatibility)."""
    for key in ("name", "description"):
        if not isinstance(raw.get(key), str) or not raw[key].strip():
            raise SetupError("研究任务的 %s 要写成非空的文字" % key)
    unknown = sorted(k for k in raw if k not in TASK_KEYS and not k.startswith("_"))
    if unknown:
        raise SetupError("研究任务里有不认识的字段：%s；能写的是 %s" % ("、".join(unknown), "、".join(TASK_KEYS)))
    task = {"name": raw["name"], "description": raw["description"]}
    for key in ("editable_paths", "protected_paths"):
        paths = raw.get(key)
        if paths is None:
            paths = []
        if not isinstance(paths, list) or not all(isinstance(p, str) and p for p in paths):
            raise SetupError("研究任务的 %s 要写成路径列表" % key)
        clean = []
        for written in paths:
            p = written
            while p.startswith("./"):         # the hook compares paths without ./ and without a trailing /
                p = p[2:]
            if p.endswith("/"):
                p += "**"
            if not p or p.startswith("/") or ".." in p.split("/"):
                raise SetupError("%s 要写成项目目录内的相对路径：%s" % (key, written))
            clean.append(p)
        task[key] = clean
    feishu = raw.get("feishu")
    if feishu is None:
        feishu = {}
    if not isinstance(feishu, dict) or not all(isinstance(v, str) for v in feishu.values() if v is not None):
        raise SetupError("研究任务的 feishu 要写成 {\"meegle_space\": \"...\", ...}，值都是文字")
    if not (feishu.get("meegle_space") or "").strip():
        raise SetupError("研究任务要写明这个项目用哪个飞书项目空间：feishu.meegle_space 填空间名、simple_name 或 project_key。"
                         "初始化以后用 space.py feishu --live 绑定这个空间")
    if feishu.get("template_url") is not None and not re.match(r"https://[^\s/]+/\S+$", feishu["template_url"]):
        raise SetupError("研究任务的 feishu.template_url 要写成飞书项目模板的 https 链接")
    task["feishu"] = feishu
    if raw.get("models") is not None and not (
            isinstance(raw["models"], dict) and all(isinstance(v, str) for v in raw["models"].values())):
        raise SetupError("研究任务的 models 要写成 {\"角色或职级\": \"模型名\"}")
    if raw.get("runtime", "claude") != "claude":
        raise SetupError("这一版只在 Claude 桌面端运行：把研究任务里 runtime 那一行删掉，或者写成 claude")
    task["runtime"] = "claude"
    models = dict(DEFAULT_MODELS)
    models.update(raw.get("models") or {})
    task["models"] = models
    if raw.get("mode", "pool") != "pool":
        raise SetupError("研究任务的 mode 只支持 pool（桌面会话池）：CLI 模式已取消，把 mode 这一行删掉或写成 pool")
    task["pool"] = load_pool_settings(raw.get("pool"))
    return {k: task[k] for k in TASK_KEYS if k in task}


def load_pool_settings(raw):
    """The pool section of the task file: initial +0 sessions per sequence, sequences
    that start with their +1 only, and a cap on all sessions."""
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise SetupError("研究任务的 pool 要写成 {\"p0\": 1, \"later\": [\"comms\", \"product\", \"alg\"], \"max_sessions\": 30}")
    if "p1" in raw:
        raise SetupError("研究任务的 pool.p1 从 1.1.0 起没有了：各序列只有 +1 和 +0 两级，把这一行删掉")
    unknown = sorted(k for k in raw if k not in POOL_DEFAULTS and not k.startswith("_"))
    if unknown:
        raise SetupError("研究任务的 pool 里有不认识的字段：%s；能写的是 p0、later、max_sessions、label" % "、".join(unknown))
    out = dict(POOL_DEFAULTS)
    out.update({k: v for k, v in raw.items() if not k.startswith("_")})
    limits = orgspec.OrgSpec().rules["limits"]
    for key in ("p0",):
        v = out[key]
        if not isinstance(v, int) or isinstance(v, bool) or not 0 <= v <= limits[key]:
            raise SetupError("研究任务的 pool.%s 要写 0 到 %d 之间的整数：每个序列初始开几个 +%s 会话" % (key, limits[key], key[1]))
    later = out["later"]
    if not isinstance(later, list) or not all(isinstance(x, str) for x in later):
        raise SetupError("研究任务的 pool.later 要写成序列名的列表，比如 [\"comms\"]")
    if "pmo" in later:
        raise SetupError("pool.later 不能有 pmo：路由和书记员开池时就要在")
    cap = out["max_sessions"]
    if not isinstance(cap, int) or isinstance(cap, bool) or not POOL_SESSIONS[0] <= cap <= POOL_SESSIONS[1]:
        raise SetupError("研究任务的 pool.max_sessions 要写 %d 到 %d 之间的整数" % POOL_SESSIONS)
    label = out["label"]
    if not isinstance(label, str) or len(label.strip()) > 40 or re.search(r"[\[\]\n]", label):
        raise SetupError("研究任务的 pool.label 要写成 40 个字以内的文字，不带方括号：它是会话标题的前缀和侧栏分区的名字；"
                         "不写就用飞书项目空间的名字")
    out["label"] = label.strip()
    out["later"] = list(dict.fromkeys(later))
    return out


def pick_sequences(spec, wanted):
    all_ids = [s for s, _, _ in spec.sequences()]
    if not wanted:
        return all_ids
    chosen = [s.strip() for s in wanted.split(",") if s.strip()]
    unknown = [s for s in chosen if s not in all_ids]
    if unknown:
        raise SetupError("没有这些序列：%s；可选：%s" % ("、".join(unknown), "、".join(all_ids)))
    for s in REQUIRED_SEQUENCES:
        if s not in chosen:
            raise SetupError("序列 %s 必须启用：项目管理是入口，质量负责验收" % s)
    return [s for s in all_ids if s in chosen]


def settle_later(spec, task, seqs, own=False):
    """pool.later against the enabled sequences: the default only speaks of those that are enabled.
    A sequence of the rules that is not enabled is enabled with --sequences, which names the whole list and not
    the ones to add: the error says so and writes the list out, and says the other way too, to take the name off
    pool.later. Until the review of 1.1.8 it named the sequence and no more, and --sequences with that one alone
    met the next error. The list is written out only when every name that is not enabled is a sequence of the
    rules: beside one that is none (liaison, in a task file of 1.1.7) it read as the way on, and a migration
    that followed it enabled a sequence nobody had asked for.
    own: the task file is the one in effect, which init wrote itself (no --task). A sequence it keeps in
    pool.later that is not enabled now was dropped with --sequences since then: it goes from the list. It was
    this error, which told a run that was taking a sequence away how to enable it. Returns the names that went."""
    later = task["pool"]["later"]
    if later == POOL_DEFAULTS["later"]:
        later = [x for x in later if x in seqs]
    known = [s for s, _, _ in spec.sequences()]
    unknown = [x for x in later if x not in seqs]
    off = [x for x in unknown if x in known]
    went = []
    if own and off == unknown:
        went, later, unknown = off, [x for x in later if x in seqs], []
    task["pool"]["later"] = later
    if unknown:
        it = "它" if len(off) == 1 else "它们"
        how = "。这次启用的是 %s。要启用 %s，--sequences 里把这几个和%s都写上：--sequences %s；不启用的话，把%s从任务文件的 pool.later 里去掉" % (
            "、".join(seqs), "、".join(off), it, ",".join(s for s in known if s in seqs or s in off), it) if off == unknown else ""
        plain = "pool.later 里的序列没有启用：%s" % "、".join(unknown)
        raise LaterOff(plain + how, plain)
    return went


def refuse_other_runtime(target):
    """A directory with the organisation of the Codex adapter (.agent-org/, in the plugin until 1.0.12) is left alone."""
    if os.path.isfile(os.path.join(target, ".agent-org", "manifest.json")):
        raise SetupError("目标目录已有另一运行平台的组织。请使用独立目录，先保留原绑定、任务包与回执，再迁移")


def old_layout_keys(target):
    """The files a project's manifest still keeps at the project's root, in the five directories as init made
    them until 1.1.7: such a project was not migrated. [] for a project in the layout of today, and for a
    directory that was never initialised. It reads the plugin's own record, so directories of those names that
    are the user's count for nothing."""
    m = load_json_file(os.path.join(project_paths.runtime_dir(target), "manifest.json"))
    keys = list(m.get("files") or {}) + list(m.get("pending_new") or []) if isinstance(m, dict) else []
    return sorted({k for k in keys if isinstance(k, str) and "/" in k and k.split("/", 1)[0] in project_paths.TOPS})


def not_migrated(keys):
    """What init and the check say of a project that was not migrated. It stays when init --migrate is gone:
    an init that went on made a second, empty set of files inside the hidden directory and wrote the old keys out
    of the manifest, after which the binding was not read and nothing could be migrated any more.
    The steps are all here, in their order: the command alone, as this said until the review of 1.1.8, stopped
    on any project 1.1.7 had made, at a sequence that has another id now, and said nothing of the pool.
    The task file is named as the manifest names it: where it lay until 1.1.7 is not said in this file."""
    task = next((k for k in keys if k.rsplit("/", 1)[-1] == "task.json"), None)
    return ("这个项目还是 1.1.7 以前的布局：manifest 里有 %d 个文件记在项目根目录的 %s 下，1.1.8 起它们在 %s/ 里。"
            "没迁移就接着跑，脚本会在 %s/ 里另建一套空的，绑定和回执都读不到，所以停在这里，不写任何文件。"
            "迁移照这个顺序做。一，先停会话池：没有会话在忙、在等批准或者有后台任务。"
            "二，把项目里生效的任务文件%s复制到项目目录以外，pool.later 里改了名的序列换成新名字（1.1.8 把 liaison 改成了 comms）。"
            "三，运行 setup.py init --target <项目目录> --migrate --task <改好的文件> 预览，核对后加 --apply。"
            "手上的插件已经没有 --migrate 的（在用的项目都迁完以后它会删掉）：先装 1.1.8 迁移一次，再升到新版；或者换一个空目录重新初始化。" % (
                len(keys), "、".join("%s/" % t for t in project_paths.TOPS), project_paths.HOME, project_paths.HOME,
                "（%s）" % task if task else ""))


def load_ids(target):
    path = os.path.join(target, project_paths.HOME, "feishu", "ids.json")
    if not os.path.isfile(path):
        return {}
    try:
        ids = json.loads(read_text(path))
    except ValueError:
        raise SetupError("%s 不是合法 JSON" % path)
    if not isinstance(ids, dict) or any(not isinstance(ids.get(k), (dict, type(None))) for k in ("meegle", "wiki", "lark")):
        raise SetupError("%s 的结构不对：要是一个对象，meegle、wiki、lark 各是一个对象" % path)
    return ids


# --------------------------------------------------------------- roles
ENTRY, ROUTER, SCRIBE = orgspec.ENTRY, orgspec.ROUTER, orgspec.SCRIBE
LEAD = orgspec.LEAD


def agent_name(seq, rank):
    """<seq>-p1 for a sequence's lead, <seq>-p0 for its members; the PMO's +0 here is the scribe, and its router,
    a +0 too, is named where it is meant (spec.roles_of lists all three)."""
    return orgspec.OrgSpec.role_name(seq, rank)


def tag_of(abbrev, rank, fixed=None):
    """[Alg+1], [Alg+0]; the PMO's two fixed members go by their names: [PMO-router], [PMO-ledger]."""
    word = (fixed or "").rsplit("-", 1)[-1]
    return "[%s-%s]" % (abbrev, word) if word in pool_state.FIXED_WORDS else "[%s+%d]" % (abbrev, rank)


def write_paths(name, seq, rank, task):
    if seq == "pmo":
        return {ENTRY: [".solo-lab/packages/**", ".solo-lab/inbox/**", ".solo-lab/org/**"], ROUTER: [".solo-lab/packages/drafts/pmo/**"],
                SCRIBE: [".solo-lab/packages/**", ".solo-lab/feishu/**"]}[name]
    paths = [".solo-lab/packages/drafts/%s/**" % seq]
    if rank == LEAD:
        paths.append(".claude/agent-memory/%s/**" % name)
    if seq == "rnd":
        paths += list(task["editable_paths"]) + ["runs/**"]
    elif seq in ("alg", "quality"):
        paths.append("runs/%s/**" % seq)
    elif seq == "infra":
        paths += ["infra/**", "runs/infra/**"]
    return paths


def build_policy(spec, task, seqs):
    rules = spec.rules
    limits, fixed = rules["limits"], rules["naming"]["fixed_sessions"]
    agents = {}
    for seq in seqs:
        abbrev = spec.term("abbrev", seq)
        for name, rank in spec.roles_of(seq):
            # a lead has one name, as the PMO's fixed members have: Alg-p1. A +0 is a slot, and takes a work name on a task.
            only = fixed.get(name) or ("%s-p1" % abbrev if rank == LEAD else None)
            pol = {"tag": tag_of(abbrev, rank, fixed.get(name)), "abbrev": abbrev, "rank": rank, "sequence": seq,
                   "sequence_cn": spec.term("seq", seq),
                   "limit": limits[name] if name in limits else limits["p%d" % rank], "fixed_session": only,
                   "session_pattern": only or "%s-p0-<任务编号>" % abbrev, "spawn": spec.dispatch_targets(name, seq, rank, seqs),
                   "write_paths": write_paths(name, seq, rank, task), "lark_write": [],
                   "meegle_write": [], "ledger_write": False}     # 1.1.0: a comment on a work item is the scribe's too
            if name == "pmo-scribe":
                pol.update(meegle_write=SCRIBE_MEEGLE, ledger_write=True)
            elif name == "pmo-p1":
                pol["lark_write"] = ["im +messages-send", "im +messages-reply"]
            agents[name] = pol
    leads = [agent_name(s, LEAD) for s in seqs]
    infra = [role for role, _ in spec.roles_of("infra")] if "infra" in seqs else []
    # Hard: what the rules and the claims depend on. The researcher changes these through init.
    owned = {".claude/hooks/**": [], ".claude/settings.json": [], ".claude/settings.local.json": [],
             ".claude/state/**": [], ".claude/agents/**": [], ".claude/solo-lab/**": [], ".solo-lab/task.json": [],
             ".claude/**": infra}
    # Soft: who drafts which document; the settings still ask the researcher before .solo-lab/org/ and .solo-lab/spec/ change.
    soft_owned = {".claude/agent-memory/**": leads, ".solo-lab/org/**": ["pmo-p1"],
                  ".solo-lab/spec/spec.md": ["alg-p1"] if "alg" in seqs else [],
                  ".solo-lab/spec/requirements.md": ["product-p1"] if "product" in seqs else [],
                  ".solo-lab/spec/eval-protocol.md": ["quality-p1"]}
    entry = rules["entry"]
    policy = {
        "version": POLICY_VERSION,
        "entry_role": entry["role"],
        "router_role": entry["router"],
        "scribe_role": entry["scribe"],
        "single_claim_roles": [entry["role"], entry["scribe"]],
        "channel": "send_message",
        "agents": agents,
        "default_agent": {"tag": "[unknown]", "abbrev": "", "rank": 0, "sequence": "", "sequence_cn": "", "limit": 0,
                          "fixed_session": None, "session_pattern": "", "spawn": [], "write_paths": [],
                          "lark_write": [], "meegle_write": [], "ledger_write": False},
        "h_paths": list(task["protected_paths"]),         # 评测协议的只读路径
        "x_paths": list(task["editable_paths"]),          # 可改范围的可写路径
        "h_writers": [role for role, _ in spec.roles_of("quality")],
        "x_writers": [role for role, _ in spec.roles_of("rnd")] if "rnd" in seqs else [],
        "owned_paths": owned,
        "soft_owned": soft_owned,
        "hard_limits": [entry["scribe"]],
        "identity": {"user_domains": ["docs", "wiki", "drive", "markdown", "base", "sheets"],
                     "bot_commands": ["im +messages-send", "im +messages-reply", "event consume"]},
        "dispatch": {k: v for k, v in rules["dispatch"].items() if k != "note"},
        "msg": dict(spec.terms["msg"]),
        "sequences": seqs,
    }
    policy["pool"] = {k: v for k, v in task["pool"].items() if k != "label"}      # the label only names titles
    return policy


# The interpreter every command the plugin writes names: the hooks in settings.json, the permission rules, the
# role texts, the skills. From 1.0.12 the scripts are tested under Python 3.12 alone and run there alone (the
# researcher, 2026-11-20). The command names the version, python3.12 and not python3: on macOS python3 is the
# system's 3.9, and whatever the researcher installed for it (their experiments' packages) hangs on that name.
PYTHON = "python3.12"
MIN_PYTHON = (3, 12)
BIN = "%s -I .claude/solo-lab/bin/" % PYTHON
POOL_ALLOW = ["Bash(python3.12 -I .claude/solo-lab/bin/onboarding.py *)"] + [
    "Bash(%s%s)" % (BIN, c) for c in ("pool.py show", "route.py audit", "route.py cross", "todo.py push", "todo.py sync")] + [
    "Bash(%s%s *)" % (BIN, c) for c in ("pool.py claim", "pool.py expect", "pool.py show", "pool.py refill", "todo.py add", "todo.py done",
                                         "todo.py reopen",
                                         "route.py audit", "route.py cross", "notify.py send", "notify.py focus")]
SCRIBE_ALLOW = ["Bash(python3.12 -I .claude/solo-lab/bin/%s.py %s *)" % (script, w) for script, words in (
    ("workitem", ("register", "reply", "confirm", "rollback", "update", "comment", "archive")),
    ("docs", ("upload", "accept", "attach", "page", "revise", "status-block", "append", "relink", "ensure-node", "brief", "lesson"))) for w in words]
POOL_HOOK_EVENTS = ("Stop", "StopFailure", "Notification", "PermissionRequest", "PermissionDenied", "PostCompact")
# The desktop app's terminal panel tool runs shell commands outside the Bash tool. A matcher with
# regex characters is an unanchored regex, so it gets its own anchored group.
TERMINAL_TOOL = "^mcp__.+__run_in_terminal$"
# The desktop app's end-of-turn tool (an MCP tool whose name ends in __wrap_up) can draw a question
# box for the researcher; guard.py takes the question out in a turn another session woke.
WRAPUP_TOOL = "^mcp__.+__wrap_up$"


def hook_python():
    """The interpreter a hook command names. A hook runs in the environment the desktop app gives it, and
    whether python3.12 is on that PATH is the app's doing: so the full path found now is written out. The
    bare name stays when it cannot be found (init stops on that before anything is written)."""
    found = shutil.which(PYTHON)
    return shlex.quote(found) if found else PYTHON


TRUST_FILE = os.path.join(os.path.expanduser("~"), ".claude.json")     # where Claude keeps what it was told to trust


def workspace_trust(target):
    """Has the researcher trusted this directory in Claude? True or False as TRUST_FILE records it for this
    path, None when the file cannot be read: then nothing is known, and nothing is said. The desktop app
    starts no session that another session opens in a directory which holds hooks and is not trusted; only
    the researcher can trust one. The file is read, never written."""
    try:
        with open(TRUST_FILE, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):                         # not the file this was written against
        return None
    projects = data.get("projects")
    for path in dict.fromkeys((os.path.abspath(target), os.path.realpath(target))):
        rec = projects.get(path) if isinstance(projects, dict) else None
        if isinstance(rec, dict) and rec.get("hasTrustDialogAccepted"):
            return True
    return False


TRUST_HOW = ("请研究员信任这个目录：在侧栏点开做初始化的这个会话，应用提示这个目录还没有受信任时选 Trust workspace；"
             "没有提示的话，在桌面应用里新建一个会话、目录选本项目，应用会问。只有研究员能批准，会话不替他改设置，也不绕开。")


def trust_lines(target):
    """What to say before sessions are opened in a directory the researcher has not trusted: [] when the
    record says trusted, or when there is no record to read."""
    if workspace_trust(target) is not False:
        return []
    return ["注意：没有查到研究员信任这个目录的记录。目录里现在有 hook 和权限规则，桌面应用要研究员信任这个目录，"
            "才让会话在里面开出会话；没信任时开出来的会话显示 “Couldn't start: This workspace isn't trusted”。",
            "开会话之前先停下，" + TRUST_HOW,
            "研究员说信任过了就接着做：查不到记录也可能是应用把它记在了别处。"]


def build_settings(task, risk, policy):
    high = sorted(k for k, v in risk.get("commands", {}).items() if v == "high-risk-write")
    deny = ADMIN_DENY + ["Bash(lark-cli %s *)" % k for k in high if k != "update"]
    ask = ["Edit(/.claude/settings.json)", "Edit(/.claude/settings.local.json)", "Edit(/.claude/hooks/**)",
           "Edit(/.claude/agents/**)", "Edit(/.claude/solo-lab/**)", "Edit(/.claude/state/**)", "Edit(/%s/org/**)" % project_paths.HOME,
           "Edit(/%s/spec/**)" % project_paths.HOME]
    ask += ["Edit(/%s)" % p for p in task["protected_paths"]]
    allow = list(READ_ALLOW)

    def hook(script):
        return [{"type": "command", "timeout": 30,
                 "command": "%s -I -B \"$CLAUDE_PROJECT_DIR/.claude/hooks/%s\"" % (hook_python(), script)}]
    hooks = {
        "PreToolUse": [{"matcher": "Bash|Monitor|Edit|Write|NotebookEdit|Agent|Task|AskUserQuestion",
                        "hooks": hook("guard.py")},
                       {"matcher": TERMINAL_TOOL, "hooks": hook("guard.py")},
                       {"matcher": WRAPUP_TOOL, "hooks": hook("guard.py")}],
        "PostToolUse": [{"matcher": "Bash|Monitor|Agent|Task", "hooks": hook("audit.py")},
                        {"matcher": TERMINAL_TOOL, "hooks": hook("audit.py")}],
        "PostToolUseFailure": [{"matcher": "Bash|Monitor|Agent|Task", "hooks": hook("audit.py")},
                               {"matcher": TERMINAL_TOOL, "hooks": hook("audit.py")}],
        "SubagentStart": [{"hooks": hook("instances.py")}],
        "SubagentStop": [{"hooks": hook("instances.py")}],
        "SessionStart": [{"hooks": hook("instances.py")}],
        "SessionEnd": [{"hooks": hook("instances.py")}],
        "UserPromptSubmit": [{"hooks": hook("inbox.py")}],
    }
    out = {}
    out["env"] = {"MEEGLE_NO_UPDATE_CHECK": "1", "MEEGLE_AI_HANDOFF": "disabled"}
    out["autoMemoryEnabled"] = False          # 21 sessions would share one memory directory
    allow += POOL_ALLOW + SCRIBE_ALLOW        # guard.py denies the ledger writes of every session but the scribe
    for event in POOL_HOOK_EVENTS:
        hooks[event] = [{"hooks": hook("instances.py")}]
    out["permissions"] = {"allow": allow, "ask": ask, "deny": deny}
    out["hooks"] = hooks
    return out


# ----------------------------------------------------------- lark risk
def installed_lark_version():
    code, out, _ = run(["lark-cli", "--version"])
    found = re.findall(r"\d+\.\d+\.\d+", out or "") if code == 0 else []
    return found[0] if found else None


def resolve_risk(target):
    """Prefer an existing table for the installed lark-cli; else the plugin's static table."""
    static = json.loads(scaffold("hooks/lark-risk.static.json"))
    installed = installed_lark_version()
    existing = os.path.join(target, ".claude", "hooks", "lark-risk.json")
    if installed and os.path.isfile(existing):
        try:
            table = json.loads(read_text(existing))
            if table.get("lark_cli_version") == installed:
                return table, "风险表：沿用项目里 lark-cli %s 的风险表" % installed
        except ValueError:
            pass
    note = "风险表：用插件自带的静态表（lark-cli %s）" % static.get("lark_cli_version")
    if installed and installed != static.get("lark_cli_version"):
        note += "；本机是 %s，新命令的风险等级可能缺失，未知的写命令一律按写处理" % installed
    return static, note


# -------------------------------------------------------------- render
def naming_lines(spec):
    n = spec.rules["naming"]
    entry, router, scribe = (n["fixed_sessions"][k] for k in (ENTRY, ROUTER, SCRIBE))
    return [
        "各序列 +1 的会话名写作 `%s`，每个序列一个；+0 的池位名写作 `<简写>-p0-<两位序号>`，接了任务以后在包里用工作名 `%s`；"
        "入口是 `%s`，路由是 `%s`，书记员是 `%s`。" % (n["session"], n["session_p0"], entry, router, scribe),
        "会话标签写作 `%s`，路由和书记员是 `[PMO-router]`、`[PMO-ledger]`；飞书评论和交接记录的开头都带上它。" % n["tag"],
        "工作项名称写作 `%s`；主文档标题写作 `%s`；挂在下面的答复写作 `%s`。" % (n["work_item"], n["main_doc"], n["reply_doc"]),
        "草稿路径写作 `%s`，序列用 product、alg、rnd、infra、quality、pmo、comms。" % n["draft"],
        "日期字段写目标日期的 UTC 中午。meegle 的 workitem 命令里工作项类型写 api_name；MQL 的表名认 type_key 或类型现名，不认 api_name。台账脚本已经处理好，手写时注意。",
    ]


def describe_writes(pol):
    parts = []
    if pol["ledger_write"]:
        parts.append("`workitem.py` 和 `docs.py` 的全部写命令")
    parts += ["`lark-cli %s`" % k for k in pol["lark_write"]]
    parts += ["`meegle %s`" % k for k in pol["meegle_write"]]
    return "、".join(parts) or "无"


def tools_for(seq, pol):
    tools = ["Read", "Grep", "Glob", "Bash", "Skill", "Write", "Edit"]
    if seq in ("product", "alg"):
        tools += ["WebSearch", "WebFetch"]
    if pol["spawn"]:
        tools.append("Agent")
    return tools


SPEC_DOC_NAMES = {".solo-lab/spec/spec.md": "实验规格", ".solo-lab/spec/eval-protocol.md": "评测协议", ".solo-lab/spec/requirements.md": "需求文档"}


def msg_head(spec, kind, item="<工作项 ID>", sender="<你的会话名>", receiver="<接收方会话名>"):
    word = spec.term("msg", kind)
    return "【%s%s】%s → %s" % (word, " #%s" % item if item else "", sender, receiver)


STATUS_CMD = pool_state.STATUS_CMD % "<研究任务 ID>"     # the command the hook names after a compaction, too


def after_compaction(upper="上一级", entry=False):
    """What every role does once its context was compacted (the researcher, 2026-11-16): a session then
    remembers the work items it holds, not where they sit in their research task, so it reads the task's
    状态包 before it goes on. upper: whom it tells when the 状态包 and the package in hand disagree. The entry
    keeps the 状态包 of every research task that is not archived, so it reads those too."""
    whose = ("没归档的研究任务（`ledger.py query tasks`），和手上工作项所属的研究任务" if entry else "手上工作项所属的研究任务")
    nothing = "没有研究任务可读" if entry else "手上没有工作项"
    return ("压缩上下文以后、接着干活之前，先读研究任务的状态包：找出%s（`ledger.py get <工作项 ID>` 的“所属研究任务”字段；"
            "没有这个字段的，用 `ledger.py trace <工作项 ID>` 沿“来源工作项”往上找到研究任务），运行 `%s`，读完再继续。"
            "状态包里已定的实验条件和暂停范围，和手上任务包的写法冲突时，以状态包和台账为准，并报给%s。"
            "%s，或者找不到所属研究任务，说一句“跳过”再继续；`ledger.py status` 读失败，报出失败原因后继续，不卡住。" % (
                whose, STATUS_CMD, upper, nothing))


def common_role_lines(name, pol, task, policy):
    """The lines both ranks of a sequence keep. The read commands are in neither CLAUDE.md nor the hook, so one line
    names them (1.1.8). The read-only paths are in CLAUDE.md and the hook refuses edits there; only the quality
    sequence, which may change them with the researcher's consent, is told about them here."""
    lines = ["- 读文档用 `lark-cli docs +fetch --as user`；读台账用 `ledger.py get/query/status/trace`；以前定过什么用 `ledger.py settled` 查，不凭记忆说。"]
    docs = [p for p, owners in sorted(policy["soft_owned"].items()) if name in owners and p in SPEC_DOC_NAMES]
    writable = code_list(pol["write_paths"]) + ("，以及你起草的 %s（写之前会请研究员确认）" % code_list(docs) if docs else "")
    lines.append("- 本地文件照规范只写：%s%s。" % (
        writable, "；评测协议的只读路径（%s）改动要研究员确认" % code_list(task["protected_paths"]) if name in policy["h_writers"] else ""))
    for doc in docs:
        how = "" if doc == ".solo-lab/spec/requirements.md" else "：用技能 `solo-lab:spec`"
        lines.append("- 你负责起草%s `%s`%s。" % (SPEC_DOC_NAMES[doc], doc, how))
    return lines


def sequence_lines(spec, seq, rank):
    """What only one sequence keeps to and its 重心 does not say (1.1.8: quality's rules are its 重心 word for word).
    运营 (1.1.8, 外联 before): the one place that says the researcher hands the material over himself; its +1 is
    also told that what the entry asked for goes back through the router, and where the 导师意见对照 is written up."""
    if seq != "comms":
        return []
    material = ("- 材料写成交付包，自己用 `docs.py upload` 传进知识库。每份材料发出前要研究员签字（走决策包），研究员自己转交。"
                "读者不用飞书，不给他们开任何飞书权限。写给研究员本人或组织里的会话看的材料，不归运营写")
    if rank != LEAD:
        return [material + "。"]
    return ["- 入口发起的需求由路由委托给你。接单的三项、交付、签字用的决策包，都回给路由，不直接发给入口。",
            material + "；导师意见对照例外，见下一条。",
            "- 导师意见对照：路由用【%s #反馈ID】交给你，一条反馈写一份，只摆事实。怎么查、怎么写、写完怎么交、手上有材料时谁先，做之前读角色文件的“%s”一节。" % (
                spec.term("msg", "assign"), ADVISOR)]


def sequence_sections(spec, seq, rank):
    """[(title, lines)]: the on-demand sections only one sequence's role has (1.1.8). 运营 +1 writes a 导师意见对照 for
    every piece of the advisor's feedback: how is read when one is due, not in every turn."""
    if seq != "comms" or rank != LEAD:
        return []
    return [(ADVISOR, [
        "- 先读反馈的原话（`ledger.py get` 列出链接），再用 `ledger.py settled`、`ledger.py query`、`ledger.py status` 查相关的工作项，"
        "照 `.claude/solo-lab/templates/advisor-crossref.md` 写到 `.solo-lab/packages/drafts/comms/`。运行 `docs.py page <反馈ID> <对照文件> --note '导师意见对照' --apply` 挂到反馈下面，"
        "再给路由发【%s #反馈ID】：首行写对照的链接，下面三行以内写拆出几个要点、几处冲突和缺口、几条新出现的承诺。" % spec.term("msg", "report"),
        "- 对照只摆事实：不评价导师的意见，不提实验设计，不写该交给哪个序列，不改台账，不登记承诺。和台账对不上的、台账里找不到出处的，写进“冲突和缺口”，不另外上报。"
        "交出去以后不再写第二份；链接或状态写错了，原位改成第 2 版。入口和产品后来补问的新问题，回一句请对方自己查，不替他们查。对照由你自己写，不派给 +0。",
        "- 手上在写材料时收到对照的委托，做完这一轮就先写对照，交了再接着写材料。材料只差请研究员签字的，先把决策包交出去。",
    ])]


def agent_mechanics(spec, seq, rank, name, pol, task, policy):
    scribe = policy["agents"]["pmo-scribe"]["fixed_session"]
    router = policy["agents"]["pmo-router"]["fixed_session"]
    reg, receipt = spec.term("msg", "register_request"), spec.term("msg", "register_receipt")
    notice, resume, report = spec.term("msg", "notice"), spec.term("msg", "resume"), spec.term("msg", "report")
    zero, plan = agent_name(seq, 0), spec.sequence(seq)["plan"]
    # the on-demand part (pool.ON_DEMAND): read from the file when the session is about to do the thing, not injected.
    # 1.1.8: what to do after a compaction is one of them; the hook's line after a compaction names the section.
    delegate, decide, cross, step, split = [], [], [], [], []
    compact = ["- " + after_compaction("路由" if rank == LEAD else "委托你的会话")]
    # 1.1.8: the session name, tag and header rule are in the hook's first line, the reminder line and CLAUDE.md
    lines = [
        "- 开工、接手或替别的会话起草文档：先读交给你的包，再用 `python3.12 -I .claude/solo-lab/bin/ledger.py get <工作项 ID 或任务编号>` 读主文档的“状态包”接上进度，不靠对话和来信记状态。",
        "- 写包用技能 `solo-lab:packages`，草稿写到 `.solo-lab/packages/drafts/%s/`。" % seq,
    ]
    # 1.1.0: whoever delivers uploads its own delivery (docs.py upload), and the upload prints the next step: for a
    # work item the scribe fills the request's 交付包 field and confirms 执行; a closed task needs nobody else.
    if rank == 0:
        lines.append("- 交付：照模板写交付包，“关联工作项”写委托消息里的编号（任务编号像 2101-3，或工作项 ID），运行 `%sdocs.py upload <交付包路径> --apply` 自己上传，"
                     "照它打印的下一步做：下发的需求给书记员发【%s】，等它回【%s】。最后给委托方发【%s #<编号>】，回执写进本轮最后一句。" % (
                         BIN, reg, receipt, report))
    else:
        # 1.1.8: that a cross-sequence delivery goes straight to the +1 that sent the request, and what the receipt
        # holds, are in CLAUDE.md
        lines.append("- 交付：写好交付包，运行 `%sdocs.py upload <交付包路径> --apply` 自己上传，照输出请书记员登记；拿到【%s】后给委托方发【%s #<工作项 ID>】。"
                     "回执写进本轮最后一句。" % (BIN, receipt, report))
    # 1.1.0: a closed task (执行) has no work item. The session that hands it out uploads the package, gets a
    # number for it, sends it and accepts the delivery itself; the scribe is not asked.
    to_p0 = ("这类活不建工作项，也不找书记员：运行 `%sdocs.py upload <草稿路径> --source <%s> --apply`，输出里给出任务编号（上级工作项 ID-序号，比如 2101-3）。"
             "再跑 `pool.py show --role %s` 找空闲的 +0，发 `%s：<包名> <包路径>`，消息里单独写一行“会话名：%s-p0-<编号>”；没有空闲的先放着，`pool.py show --queue <你的会话名>` 会列出还没派出去的。"
             "收到【%s #<编号>】后对照验收标准看交付包（`ledger.py get <编号>` 列出它的链接），运行 `docs.py accept <编号> --result 通过 --apply`；"
             "不通过的写 `--result 不通过 --note '<要改什么>'`，再给它发【%s #<编号>】。")
    overlap = "要派的活和在途的 +0 有没有改同一批文件，有重叠的排在它后面做，不并行"
    if rank == LEAD:
        # 1.1.0: a sequence has no middle rank. What needs judgement on the way goes to a +0 as a 下发 request: the +0 hands in
        # a plan first and the +1 confirms it (the first step of a 同序列需求). A closed task goes out as before.
        lines.append("- 把活交给本序列的 +0：做之前读角色文件的“%s”一节，分下发和执行两种，派给谁、怎么委托、确认方案、验收、补位都在里面。" % DELEGATE)
        # 1.1.8: the core names the package for the +0 (产出); what goes into it is read when the package is written.
        # rules.json keeps the two parts apart (core, detail): nothing here depends on where a sentence ends.
        member = spec.sequence(seq)["ranks"][LEAD]["to_member"]
        if member:
            delegate.append("- 给 +0 的需求包：%s。" % member["detail"].rstrip("。"))
        delegate.append("- 同序列的活委托给 +0，分两种，看一件事做到一半还需不需要新的信息或新的判断。需要的（要设计、要开跑一个批次并盯着、要合并和解冲突这类）写下发关系："
                     "建工作项，承接的 +0 先交方案，你确认了它才动手，之后它在方案的范围内自己判断。不需要的是封闭任务，写执行关系：方法和验收标准一起写明，不建工作项。"
                     "补 +0 之前先看：%s。" % overlap)
        # 1.1.1: which +0 takes it. The +1 reads the pool table itself: no session relays what the +0s are doing.
        delegate.append("- 派给哪个 +0：先运行 `python3.12 -I .claude/solo-lab/bin/pool.py show --role %s`，它列出本序列每个 +0 是空闲还是在忙、手上负责哪些活。"
                     "有空闲的，交给它。都在忙，新活和在途的活不碰同一批文件的，补位新开一个（见下面“上限和补位”）。"
                     "新活接着某个 +0 手上的事，或者和它碰同一批文件的，排给那个 +0，等它交付了再委托，不新开。" % zero)
        delegate.append("- 委托下发的需求：写好需求包，运行 `%sdocs.py upload <草稿路径> --apply` 自己上传，再给 `%s` 发【%s】（写草稿路径）。"
                     "拿到【%s #ID】后先运行 `docs.py relink <ID> --apply` 把工作项 ID 写进文档，再跑 `python3.12 -I .claude/solo-lab/bin/pool.py show --role %s` 找空闲的 +0，"
                     "发 `%s：<包名> <包路径>`，消息里单独写一行“会话名：%s-p0-<编号>”。没有空闲的，工作项留在“%s”排队，等有会话空出来再委托。" % (
                         BIN, scribe, reg, receipt, zero, msg_head(spec, "assign", receiver="<+0 的池位名>"), pol["abbrev"], spec.term("state", "queued")))
        delegate.append("- 确认方案：承接的 +0 用【%s #ID】把方案交给你。对照需求包的目标和验收标准看三件事：照这个做法能不能达到验收标准，拆出去的子任务是不是封闭任务，资源够不够。"
                     "本序列的方案是%s。可以：给 `%s` 发【%s】，写“确认节点：#<ID>，由 <你的会话名> 提出，必填项：方案=@<方案文件>”，拿到【%s】后给那个 +0 发【%s #ID】让它动手。"
                     "要改：用【%s #ID】告诉它改什么，不确认节点。方案确认以后，要改目标、改验收标准、超出资源上限或者超出方案的事，它会停下来找你："
                     "你同意的，它交方案的下一版，你请书记员把“方案”字段换成新的（动作“改字段”，写 方案=@<新的方案文件>）。" % (
                         notice, plan, scribe, reg, receipt, resume, resume))
        delegate.append("- 委托封闭任务：需求包写执行关系。" + to_p0 % (
            BIN, "这件活所属的工作项 ID：研究任务、跨序列需求或下发的需求", zero, msg_head(spec, "assign", item="<编号>", receiver="<+0 的池位名>"), pol["abbrev"],
            report, resume))
        if seq in (task.get("pool") or {}).get("later", []):
            lines.append("- 本序列开池时只有你一个会话：活自己做。有封闭任务（查文献、跑一段分析、独立复核这类），或者有可以先交方案再做的问题时补 +0。")
        delegate.append("- 验收工作项（下发的需求、跨序列需求）：收到【%s】后，对照需求包的验收标准看交付包，`ledger.py get <需求 ID>` 的“交付包”字段是它的链接。通过：给 `%s` 发【%s】，动作“确认节点”和“归档”，"
                     "写“确认节点：#<需求 ID>，由 <你的会话名> 提出”。不通过：动作“回滚节点”，写“回滚节点：#<需求 ID> 退回到 执行，原因：<一句话>”，"
                     "拿到【%s】后给承接方发【%s】说明要改什么。你发起的跨序列需求，承接方 +1 直接给你发【%s】，验收的做法一样，要改什么也直接告诉它。" % (
                         report, scribe, reg, receipt, resume, report))
        delegate.append("- 上限和补位：本序列的 +0 最多 %d 个会话，由你开，侧栏里嵌在你下面。没有空闲会话就排队。"
                     "开局那句话点了名的，认领那一轮就开；此后研究员在你的会话里明确说“补位”或“再开一个 …”时照表开"
                     "（开法照 `pool.py claim` 输出里的表，开好马上 `pool.py expect` 预登记）。人手不够时运行 `pool.py refill %s` 记一条补位请求，"
                     "同一轮为表里“补位用”的那一行提一张启动卡（先 `pool.py expect … --card`，再 start_session，initiation 写 own_initiative），"
                     "研究员在你的会话里点一下就开。+0 记了补位请求的，也由你提卡。" % (spec.rules["limits"]["p0"], zero))
    else:
        lines.append("- 委托给你的活看需求包包头的“关系”分两种。执行：封闭任务，编号是“上级工作项 ID-序号”，照需求包的方法和验收标准做完就交付；"
                     "任务中途第二次被要求转向（改方法、改范围、撤掉重来这类）时先停下，告诉委托方“这个任务不是封闭任务”，第一次转向照做。下发：编号是纯数字的工作项 ID，做法由你定。")
        # 1.1.8: the plan template says what to write, how to upload it and whom to hand it to; the core keeps when to start
        lines.append("- 下发的需求先交方案：照 `.claude/solo-lab/templates/plan.md` 写（本序列要写清的几项见上面“产出”第一条），上传和交给委托方的步骤在模板里。"
                     "收到【%s #ID】才动手；之后要改目标、验收标准、资源上限或者超出方案的，先停下用【%s #ID】告诉委托方。" % (resume, notice))
        lines.append("- 方案的“拆分”一节有子任务的，方案确认以后、派出去之前，读角色文件的“%s”一节。" % SPLIT)
        split.append("- 下发的需求里有能分给别人做的封闭部分时，写进方案的“拆分”一节，方案确认以后由你派给本序列别的 +0：需求包写执行关系，按验收标准划分，不按运行次数划分。" + to_p0 % (
            BIN, "你手上这条下发需求的工作项 ID", zero, msg_head(spec, "assign", item="<编号>", receiver="<+0 的池位名>"), pol["abbrev"],
            report, resume)
            + "没有空闲的 +0 时运行 `pool.py refill %s` 记一条补位请求，本序列 +1 会提启动卡。子任务都验收以后，把它们的结论写进你的交付包的“子任务汇总”一节。" % zero)
    if rank == LEAD:
        # 1.0.12: a request to another sequence goes to the router once (duplicates, conflicts, registration), and
        # from then on the two +1 talk to each other (CLAUDE.md 交接规则). docs.py upload names the scribe for every
        # new item, so the core keeps that this one goes to the router.
        # 1.1.8: where a request goes is printed by docs.py upload; that one which came in is taken on first is said
        # by the inbox hook when it comes, and what its sender is told then by the confirmation of 接单
        lines.append("- 跨序列需求：自己发出的，和别的序列的 +1 用【%s #ID】发来的，做之前都读角色文件的“%s”一节。" % (
            spec.term("msg", "assign"), CROSS))
        cross.append("- 跨序列的需求包写成草稿，运行 `%sdocs.py upload <草稿路径> --apply` 自己上传，再给路由 `%s` 发 `%s：跨序列需求包 <包路径>`。它对照台账查重复和冲突，请书记员登记，"
                     "用【%s #ID】把工作项 ID 回给你；你运行 `docs.py relink <ID> --apply`，再直接给承接方 +1 发 `%s：<包名> <包路径>`；承接方是项目管理的，登记以后由路由转给入口，不直接发委托。路由说和进行中的工作重复、或者碰到冻结项的，照它说的先处理，不发委托。" % (
                         BIN, router, msg_head(spec, "notice", item=None, receiver=router), notice,
                         msg_head(spec, "assign", receiver="<承接方 +1 的会话名>")))
        # 1.1.8: how a decision package, a 简版决策 and a 研究员待办 differ is in CLAUDE.md
        lines.append("- 要研究员定、挑或点头的事：做之前读角色文件的“%s”一节。" % DECIDE)
        decide.append("- 决策包写成草稿，运行 `%sdocs.py upload <草稿路径> --apply` 自己上传，给 `%s` 发【%s】登记；拿到【%s #ID】后运行 `docs.py relink <ID> --apply`，"
                     "再给路由 `%s` 发 `%s：<事项一句话> <主文档链接>`。路由转告入口，入口讲给研究员；你不直接找入口。" % (
                         BIN, scribe, reg, receipt, router, msg_head(spec, "decide", receiver=router)))
        # 1.1.2: what the researcher only has to nod to goes to him as a 简版决策 with its background, not as one line
        # in the entry's chat; it becomes a work item only when it is promoted after he decided.
        decide.append("- 只要研究员挑一下或点个头的事不写决策包，写简版决策，一事一份：照 `.claude/solo-lab/templates/brief.md` 写，运行 `docs.py brief <草稿> --apply` 上传，"
                     "再给路由 `%s` 发 `%s：要研究员确认 <一句话> <链接>`。他定了以后的写回和升级见模板。"
                     "用来签字的，不可逆的，改范围、成功标准、冻结项或组织规则的，定下以后要他亲手做的，照旧写决策包。" % (
                         router, msg_head(spec, "notice", item=None, receiver=router)))
        decide.append("- 决策包的“已有的决定和结论”一节不手写：先运行 `%sledger.py settled`（加 `--task`、`--sequence` 或 `--keyword` 定范围）看清单，"
                     "挑出和这次要定的事直接有关的，最多 5 条，再运行 `%sledger.py settled <同样的范围> --cards <ID,ID> --into <草稿路径>`，"
                     "脚本把范围、清单和卡片写进草稿。以前的决定对这次有什么影响，写在“建议”里，只引有卡片的；这条决策定下以后不再算数的旧决策，写在包头“取代的决策”。" % (BIN, BIN))
        # how the researcher's words reach a +1, and that the two +1 of a cross-sequence request talk directly, are in CLAUDE.md
        lines.append("- 进展和里程碑发给路由 `%s`，不发入口：研究任务走完一步、跨序列需求验收、出现要研究员动手的事、工作项过了截止时间，用【%s #ID】告诉它。" % (router, notice))
        cross.append("- 别的序列发来的跨序列需求，发起方 +1 直接用【%s #ID】发给你。先接单：给 `%s` 发【%s】，写“确认节点：#<ID>，由 <你的会话名> 提出”和三项必填（需求复述、承接范围、预计交付时间），"
                     "这时还不写交付包；拿到【%s】后用【%s #ID】把这三项告诉发起方。不接：请书记员“回滚节点：#<ID> 退回到 提出”并写原因，再告诉发起方。接了以后序列内照常委托。" % (
                         spec.term("msg", "assign"), scribe, reg, receipt, notice))
        # 1.1.8: ledger.py next says the two ways a link field is filled, the delivery of what was handed down among them
        lines.append("- 研究任务走到你们序列负责的那一步时，这一步归你推进，书记员确认上一步以后会用【%s】告诉你：先用 `ledger.py next <研究任务 ID>` 看必填什么。"
                     "填字段、挂支撑材料、请书记员确认节点之前，读角色文件的“%s”一节。" % (notice, STEP))
        step.append("- 研究任务走到你们序列负责的那一步时，这一步归你推进；书记员确认上一步以后会用【%s】告诉你。先用 `python3.12 -I .claude/solo-lab/bin/ledger.py next <研究任务 ID>` 看这一步必填什么，"
                    "序列内的事委托 +0，要别的序列配合就发跨序列的需求包。要填链接的产出有两条路。你自己写的（和研究员谈出来的规格、需求文档这一类）：写在本地，"
                    "运行 `docs.py attach <任务 ID> <字段> <本地文件> --apply` 自己传到研究任务单下面，登记请求里把字段写成 `<字段>=@<本地文件>`，书记员照文件找到那份文档、填上链接；"
                    "研究员签字前要看的，把 attach 输出的链接写进决策包。委托下去做的（要查、要跑、要整理的调研文档、实验方案、探索记录这一类）："
                    "走本序列的一条同序列需求，验收通过以后用承接方那份交付包文档的链接，它在那条需求的“交付包”字段里。产出齐了，给 `%s` 发【%s】请它确认节点，写明各必填字段的值。"
                    "不进字段、要研究员读或批注的支撑材料（基线文档、白话说明、调研记录这一类），运行 `docs.py page <工作项 ID> <文件> --note '<写了什么>' --apply` "
                    "挂到它支撑的那份文档下（说明某个字段文档的加 `--field <字段>`），链接写进决策包或简版决策，不整篇抄进去。" % (notice, scribe, reg))
    else:
        lines.append("- 需要别的序列配合的、要拍板的事，写进交付包，由本序列 +1 去办；等不到交付的，用【%s】先告诉本序列 +1。你不直接找别的序列。" % notice)
    lines += common_role_lines(name, pol, task, policy)
    if rank == LEAD:
        # 1.1.8: notify.py focus open prints how to go on, and the hook repeats it in every turn the flag is on; a turn
        # another session woke is in CLAUDE.md and in the hook's line for it
        lines.append("- 研究员会直接点开你的会话交代事情。这时先运行 `python3.12 -I .claude/solo-lab/bin/notify.py focus open --topic '<一句话>'`，用 `notify.py send %s --text '…'` 告诉路由，之后照它的输出和每轮的提示办。"
                     "谈定的事写成决策包（渠道：研究员主动发起），没写进台账的决定不算数。" % router)
        decide += [
            "- 只要研究员动一下手、没有选项要他挑的事不写决策包，记成研究员待办（`todo.py add`，写清做什么、为什么、做完怎么算数）；做法和建错的工作项怎么终止，见 CLAUDE.md 的“所有会话共同遵守的运行机制”。",
            "- 决策定下以后要研究员亲手做的事（整理数据、挂 API、维护沙箱、开 Docker、调设置这类），写在决策包包头“研究员要做的事”。"
            "每份决策包都有这一行，没有要研究员亲手做的写“无”。"
            "包头还有“执行方”一行，写这条决策定下以后由谁执行：“研究员”，或者执行它的会话名，多半是你自己。"
            "执行方写会话的只收各序列的 +1、入口和路由，要下级干的活由你用需求包委托。"
            "只要有一个选项要研究员亲手做，执行方就写“研究员”；他选了不用他动手的选项，路由请书记员确认“决定”时用 `--executor` 把执行方改成会话。"
            "执行方是研究员时“研究员要做的事”不能是“无”，执行方是会话时写“无”，对不上包检查会退回。"
            "被决策卡住的工作项，登记以后请书记员把阻塞原因写成“等研究员：决策 #<ID>”，这条决策归档以后再请它清掉。"
            "研究员定了，书记员确认“决定”，决策到“待执行”，并通知执行方。执行方是研究员的，他做完了，路由请书记员归档，再通知你；"
            "执行方是你的，书记员把决定内容发给你，你照决定执行完，马上请书记员归档，不在待执行里停留。",
            "- 决策登记以后、研究员定之前要改，复制主文档开头到“状态包”之前的部分改成新草稿，“版本”写上一版加 1，自己运行 "
            "`docs.py revise <决策 ID> <新草稿> --note '<改了什么>' --apply` 原位换掉，不另登记；输出里列出要书记员改的字段（紧急程度、执行方这类）的，照它给书记员发登记请求。修订不推给研究员。决策待定期间，包里“冻结的动作”谁都不做，选项中立的准备照常做。不可逆事项清单（`.solo-lab/org/org.md`）里的事，"
            "要等研究员定了、所选选项里列了它才做。hook 不拦这些命令，也不按待定决策冻结，权限照 Claude Code 自己的检查。"
            "上面两条规矩不变，靠你照规则办、每轮的冻结提示和包检查。一件事可逆不可逆，你按判据判断，清单是必须写不可逆的下限。"
            "可逆的决策登记满到期时长（`.solo-lab/org/decisions.md`，默认 24 小时）"
            "还没定，书记员按包头的到期默认动作记成决定，执行方照它办；不可逆的、要研究员亲手做事的、定过一次又回滚到待决定的一直等研究员。",
        ]
        lines.append("- 项目级记忆在 `.claude/agent-memory/%s/`，开工前读；只记跨阶段要沿用的标准和判断。" % name)
    else:
        # a turn another session woke: the hook says it in every such turn, and CLAUDE.md
        lines.append("- 研究员也可能直接点开你的会话。照做，开工时用 `notify.py send <委托你的会话名> --text '…'` 告诉它。")
    lines += sequence_lines(spec, seq, rank)
    sections = [(DELEGATE, delegate), (DECIDE, decide), (CROSS, cross), (STEP, step), (SPLIT, split)]
    sections += sequence_sections(spec, seq, rank) + [(COMPACT, compact)]
    return "\n".join(lines) + "\n\n%s\n\n%s" % (pool_state.ON_DEMAND, ON_DEMAND_NOTE) + "".join(
        "\n\n### %s\n\n%s" % (title, "\n".join(body)) for title, body in sections if body)


DELEGATE, DECIDE = "把活交给本序列的 +0", "要研究员定、挑或点头的事"
CROSS, STEP, SPLIT = "跨序列需求", "推进研究任务的一步", "把封闭子任务派给本序列别的 +0"
COMPACT = "压缩上下文以后"         # the hook's line after a compaction names it (pool.COMPACTED)
ADVISOR = "写导师意见对照"         # 运营 +1 alone has it
ON_DEMAND_NOTE = "这一节不随角色说明注入上下文。要做下面哪件事，先读那一小节，再动手。"


def agent_file(spec, seq, rank, task, policy):
    name = agent_name(seq, rank)
    pol = policy["agents"][name]
    s = spec.sequence(seq)
    row = s["ranks"][rank]
    desc = "%s +%d。接手：%s。何时上报：%s。" % (s["cn"], rank, row["given"].replace("<br>", "；"),
                                         row["escalate"].replace("<br>", "；"))
    desc = POOL_DESC + desc
    # 1.1.8: a +1 names the package for its +0 here; what goes into it is under DELEGATE
    outputs = row["core_outputs"]
    values = {
        "name": name, "description_json": yaml_str(desc), "tools": ", ".join(tools_for(seq, pol)),
        "model": task["models"].get(name) or task["models"].get("p%d" % rank) or "inherit",
        "memory_line": "memory: project\n" if rank == LEAD else "",
        "project": task["name"], "seq_cn": s["cn"], "rank": str(rank),
        "seq_intro": core_intro(s["intro"]), "rank_given": row["given"], "rank_outputs": bullets(outputs, "  "),
        "rank_escalate": row["escalate"],
        "mechanics": agent_mechanics(spec, seq, rank, name, pol, task, policy),
    }
    return render(scaffold("agents/agent.md.tmpl"), values)


def core_intro(intro):
    """What a role's text keeps of its sequence's 重心: from the line that names it (……的重心是：) on. Why the
    sequence exists is in .solo-lab/org/org.md; a session does not need it in every turn (1.1.2)."""
    m = re.search(r"^[^\n]*重心是：$", intro, re.M)
    # 1.1.8: in .solo-lab/org/org.md the line follows its background (因此……); in a role's text nothing comes before it
    return re.sub(r"^因此，?", "", intro[m.start():]) if m else intro


POOL_DESC = "不要用 Agent 工具派这个角色，给它的会话发消息。"
CROSS_RECORD = ".solo-lab/packages/drafts/pmo/跨序列协调记录.md"     # the router keeps it; route.py cross names it too


def entry_values(spec, policy):
    """The parts of the entry's definition that name sessions and message heads. From 1.1.0 the entry talks to the
    researcher and to the router only: what the researcher says goes to the router once, written down as it was
    said; what the sequences report reaches the router, which passes on milestones and decisions."""
    pol = policy["agents"]["pmo-p1"]
    router = policy["agents"]["pmo-router"]["fixed_session"]
    me = pol["fixed_session"]
    tell = spec.to_entry()          # 1.1.8: the router's text and .solo-lab/org/org.md read the same list
    return {
        "entry_from_router": "路由只给你%s种消息：%s。最后一种它只问你一次：你也判断不了，问研究员。另有一类异常它也告诉你，写明是哪条工作项：%s。除了这些，别的进展不到你这里，要看时自己读状态包。" % (
            tell["count"], "、".join(tell["messages"] + ["它" + tell["unsure"]]), "，".join(tell["exceptions"])),
        "entry_runs_as": "在会话池里是研究员平时对话的会话",
        "entry_preface": "用中文回答，先给结论。先读再改，做完核对结果。不猜参数，不编结果。你会运行很久，上下文一定会被压缩，所以不靠对话记状态，每次都从台账、状态包和 `pool.py show` 读。",
        "to_router_head": msg_head(spec, "notice", item=None, sender=me, receiver=router),
        "decide": spec.term("msg", "decide"),
        "entry_queue": "清单长、要附选项和建议时，请路由 `%s` 汇总成表：每件写状态、事项、紧急程度、回复期限、执行方、要研究员亲手做的事、选项、建议，改过版的在事项后面写版本号；已经到期、继续等研究员的排最前，其次是“插队”的。" % router,
        "on_demand": pool_state.ON_DEMAND, "on_demand_note": ON_DEMAND_NOTE,
        "entry_focus": "**会话池。** 研究员说“恢复”“补位”“再开一个 …”，或者问起权限提示时，做之前读角色文件的“会话池”一节。",
        "entry_focus_rule": spec.render(spec.rules["entry"]["focus_rule"]),
        "entry_pool": ("研究员说“恢复”时，运行 `pool.py show --recover`，把清单交给路由，由它照清单发消息、让书记员补完写到一半的登记。"
                       "研究员在本会话明确说“补位”或“再开一个 …”时才开会话：路由和书记员由你开，其余序列的会话由那个序列的 +1 开；"
                       "开法照 `pool.py claim` 输出里的开池表，开好马上 `pool.py expect` 预登记。没人要求时不开会话。"),
        "entry_cross": "跨序列需求不经你，看进展用 `route.py cross` 和路由的协调记录。",
        "entry_permissions": "**权限提示。** 每个会话的权限提示只出现在它自己的会话里；`pool.py show --watch` 把等研究员批准的会话列在最前。请研究员不要对飞书写操作的提示选“不再询问”。",
        "after_compaction": after_compaction("研究员", entry=True),
    }


REGISTER_FORM = """```text
登记请求
- 草稿：.solo-lab/packages/drafts/<序列>/<文件>.md（请求方已经用 docs.py upload 传好）
- 动作：新建工作项 / 填交付包字段 / 确认节点 / 回滚节点 / 归档 / 改字段 / 评论
- 来源工作项：#<ID>
- 确认节点：#<ID>，由 <提出请求的会话名> 提出，必填项：<字段名>=<值>；链接字段可以写 <字段名>=@<本地文件>（先用 docs.py attach 传好）或 <字段名>=<文档链接>
- 回滚节点：#<ID> 退回到 <节点名>，原因：<一句话>；研究任务的回退附研究员批准的决策 #<ID>
```"""


def pmo_file(spec, name, task, policy):
    """The definition of one of the PMO's three roles: the entry, the router, the scribe."""
    pol = policy["agents"][name]
    rank = pol["rank"]
    s = spec.sequence("pmo")
    row = s["roles"][name]
    model = task["models"].get(name) or task["models"].get("p%d" % rank) or "inherit"
    prefix = POOL_DESC
    common = {"project": task["name"], "session": pol["fixed_session"], "tag": pol["tag"], "model": model,
              "rank_given": row["given"], "rank_outputs": bullets(row["outputs"], "  "),
              "rank_escalate": row["escalate"], "naming": bullets(naming_lines(spec))}
    scribe = policy["agents"]["pmo-scribe"]["fixed_session"]
    entry = policy["agents"]["pmo-p1"]["fixed_session"]
    if rank == LEAD:
        desc = "项目管理 +1（入口）。研究员平时对话的会话：只和研究员对话，把他的话记下原话、写好转述交给路由，读状态包、决策队列和台账回答他，把决策和里程碑讲给他。"
        common.update({
            "description_json": yaml_str(prefix + desc),
            "seq_intro": core_intro(s["intro"]),
            "writes": describe_writes(pol),
        })
        common.update(entry_values(spec, policy))
        return render(scaffold("agents/entry.md.tmpl"), common)
    if name == ROUTER:
        me, notice, reg, receipt = pol["fixed_session"], spec.term("msg", "notice"), spec.term("msg", "register_request"), spec.term("msg", "register_receipt")
        # 1.1.8: the router sends one nearly every day and no command output checks the form, so it stays injected
        router_scribe = "**交给书记员。** 给 `%s` 发【%s】，格式：\n\n%s" % (scribe, reg, REGISTER_FORM)
        tell = spec.to_entry()      # 1.1.8: one list of what reaches the entry, for the router, org.md and the entry
        router_report = "**给入口的消息。** 只有%s种：%s。另有一类异常也告诉入口，写明是哪条工作项：%s。别的不给入口发。" % (
            tell["count"], "，".join(tell["messages"] + ["你" + tell["unsure"]]), "，".join(tell["exceptions"]))
        router_status = ("**状态包由你维护。** 研究任务主文档末尾的“状态包”记这条任务现在的状态：上游卡在哪条决策、哪些实验条件已经定死、哪些工作暂停了；"
                         "工作项状态变化、研究员定下新决策、暂停或恢复某类工作时，你改写它：先 `ledger.py status <研究任务 ID>` 读现在的，把整段（简介、当前状态、近期变化、风险）改好存成 `.solo-lab/packages/drafts/pmo/` 下的文件，"
                         "运行 `python3.12 -I .claude/solo-lab/bin/docs.py status-block <研究任务 ID> --file <文件> --apply` 整段替换。")
        # 1.0.12: the router is where a request to another sequence starts, and it keeps the record of what the
        # two +1 then settle between themselves. 1.1.0: the +1 uploads the package itself before it hands it in.
        router_cross = (
            "**跨序列需求的委托。** 各序列的 +1 把跨序列的需求包自己上传，再把草稿路径用【%s】发给你。先跑 `python3.12 -I .claude/solo-lab/bin/route.py classify --draft <包路径>`，草稿没通过检查的退回作者。"
            "再对照台账查两件事：和进行中的工作有没有重复（`ledger.py query cross`、`ledger.py query open --sequence <承接序列>`）；"
            "有没有碰到所属研究任务签字后冻结的字段，或者待定决策“冻结的动作”（`ledger.py status <研究任务 ID>`、`ledger.py query queue`）。"
            "没有问题：给 `%s` 发【%s】（草稿路径，动作“新建工作项”），拿到【%s #ID】后回给发起方 `%s：已登记，可以委托`，由它直接委托承接方 +1。"
            "承接方是项目管理 +1 的（比如运营要新的台账查询），登记后由你用【%s #ID】转给入口（发【%s】hook 会提醒），它的答复也经你转回。"
            "转给它时请它给出需求复述、承接范围、预计交付时间，或者不接的原因；它答复以后你发【%s】（由 `%s` 提出：接单的写确认节点，带这三项；"
            "不接的写回滚到“提出”和原因），再照书记员输出里印的【%s】原文发给发起方。"
            "有问题：不登记，把是哪一条回给发起方；要研究员定的，请发起方写决策包。你不改写包的内容，不替序列判断做不做，也不委托承接方。\n\n"
            "**协调记录。** 跨序列需求登记以后，两个 +1 直接往来，不经你和入口。书记员在这类工作项上每写一次（接单、交付、验收、回滚、归档），会把【%s】另发一份给你。"
            "收到后跑 `python3.12 -I .claude/solo-lab/bin/route.py cross <工作项 ID>` 看这条需求的往来（日志只记每条消息的首行，内容读首行写的包），"
            "更新 `%s`：每条进行中的跨序列需求一行，写谁在等谁、卡在哪一步、前置条件齐没齐、最近一次往来。"
            "有下面几种情况，告诉入口，写明是哪条需求、哪一句：%s（期限看 `ledger.py query cross`，`route.py cross` 会标出 48 小时没有往来的）。"
            "都没有就一句话结束本轮，不给入口发消息。") % (
            notice, scribe, reg, receipt,
            msg_head(spec, "notice", item="<工作项 ID>", sender=me, receiver="<发起方 +1 的会话名>"),
            notice, spec.term("msg", "assign"),            # the dispatch rules have no 【委托】 from the router to the entry
            reg, entry, notice,                            # the entry asks the scribe for nothing: 接单 is asked for in its name
            receipt, CROSS_RECORD, "；".join(tell["cross"]))
        common.update({"description_json": yaml_str(prefix + "项目管理 +0（路由）。消息的枢纽：把研究员的话对着台账分给会话，收各序列的进展、交付和要拍板的事，维护研究任务的状态包和跨序列协调记录，只把里程碑和要研究员定的事交给入口；给跨序列需求查重、安排登记。"),
                       "routing_table": spec.routing_table(), "router_scribe": router_scribe, "router_report": router_report,
                       "router_cross": router_cross, "router_status": router_status, "after_compaction": after_compaction("入口", entry=True),
                       "notice": notice, "reg": reg, "receipt": receipt, "resume": spec.term("msg", "resume"), "scribe": scribe, "on_demand": pool_state.ON_DEMAND, "on_demand_note": ON_DEMAND_NOTE, "decide": spec.term("msg", "decide"), "assign": spec.term("msg", "assign"),
                       "report": spec.term("msg", "report"), "entry": entry})
        return render(scaffold("agents/router.md.tmpl"), common)
    intake = "每条写命令先不加 `--apply` 预览，核对后再加。写完给请求方回 `%s：<写了什么>`，下面列出异常（台账和文档对不上、写入失败、归属不明的信息），不贴整段命令输出。写操作都用 `workitem.py`，不直接拼 meegle 写命令；`docs.py` 你只用来建知识库节点（`ensure-node`）和初始化时传首条研究任务单。" % (
        msg_head(spec, "register_receipt", sender=scribe, receiver="<请求方会话名>"),)
    common.update({"description_json": yaml_str(prefix + "项目管理 +0（书记员）。走流程的五类工作项只由它写：按登记请求建工作项、写字段和评论、确认和回滚节点、归档；文档由各会话自己上传，书记员不上传、不修订、不删；研究员待办由各会话用 todo.py 写。"),
                   "docs_tree": spec.docs_tree(), "scribe_intake": intake, "after_compaction": after_compaction("路由")})
    return render(scaffold("agents/scribe.md.tmpl"), common)


def task_summary(task):
    lines = ["- 名称：%s（%s）" % (task["name"], task["description"]),
             "- 研究问题、目标和判据：研究任务单（飞书项目里“研究任务”工作项的主文档）和 `.solo-lab/spec/requirements.md`。",
             "- 实验规格：`.solo-lab/spec/spec.md`，写可改范围、目标指标、实验资源和搜索方法。可写路径：%s，只有工程序列能写。" % (
                 code_list(task["editable_paths"])),
             "- 评测协议：`.solo-lab/spec/eval-protocol.md`，写数据、划分、打分和证据标准。只读路径：%s。" % code_list(task["protected_paths"])]
    return "\n".join(lines)


def space_names(task, ids):
    """(project space, knowledge space) by the names Feishu gave when they were bound, else as the
    task file wrote them: the task file may name the project space by simple_name or project_key."""
    fs = task.get("feishu") or {}
    return ((ids.get("meegle") or {}).get("space_name") or fs.get("meegle_space") or "未填",
            (ids.get("wiki") or {}).get("space_name") or fs.get("wiki_space") or task["name"])


def where_text(task, ids):
    m = ids.get("meegle") or {}
    w = ids.get("wiki") or {}
    meegle, wiki = space_names(task, ids)
    state = ("- 会话池的认领表和各会话的状态在 `.claude/state/`，由 hook 维护，不要手改；委托、交付和认领的记录在 `.claude/logs/dispatch.jsonl`；"
             "开池清单在 `.claude/solo-lab/pool-plan.json`；飞书写操作的日志在 `.solo-lab/feishu/write-log.jsonl`；收件箱在 `.solo-lab/inbox/`。")
    return "\n".join([
        "- 台账：飞书项目空间「%s」，project_key %s；空间的结构（类型、流程、字段）在 `.solo-lab/feishu/space.md`。" % (
            meegle, "`%s`" % m["project_key"] if m.get("project_key") else "待填（跑 `space.py feishu`）"),
        "- 任务包：飞书知识库空间「%s」%s；发出前的草稿在 `.solo-lab/packages/drafts/<序列>/`。" % (
            wiki, "，space_id `%s`" % w["space_id"] if w.get("space_id") else ""),
        "- 和工作项无关的资料（讲解、整理之类）：用户要放到飞书、又没说放哪的，建议放在他的个人文档库，他同意了再存"
        "（`lark-cli docs +create --title <标题> --content @<文件> --doc-format markdown --parent-position my_library --as user`），"
        "存完把链接给他；和在途任务有关的，照旧用 `docs.py page` 挂到任务下。",
        "- 组织自己的文件都在隐藏目录 `.solo-lab/` 下，路径写全，列目录用 `ls -a`。实验规格、评测协议和需求文档在 `.solo-lab/spec/`，研究任务的流程（每一步谁负责、必填什么）在 `.solo-lab/org/phases.md`。",
        "- 运行记录在 `runs/`：工程序列可以写整个 `runs/`，算法、质量和基础设施各自只写 `runs/<序列>/`。记录格式由算法 +1 在给工程 +1 的跨序列需求包里定，定了以后写进 `runs/README.md`；"
        "每次运行靠运行 ID 记录，运行 ID 写进同序列需求工作项的“运行 ID”字段。",
        state,
    ])


HARD_RULES = ("hook 只拦两类事：会损坏数据的，和研究员多半不在时向他提的问题。在任何会话里都直接拒绝：用编辑工具改 `.claude/` 下的 hook、配置和角色定义，"
              "用编辑工具改评测协议的只读路径（质量序列的会话和研究员自己的会话例外：改动弹窗要研究员确认，bypass 和 dontAsk 模式下也拒绝），"
              "high-risk-write 和带 `--yes` 的飞书命令，派发时带 `name`，用 Agent 工具派书记员，不照规定写法的认领、预登记和释放，第二条入口或书记员认领。"
              "在研究员自己的会话里弹窗询问、在别的会话里拒绝：书记员以外的会话写工作项（`workitem.py` 和 `meegle` 的写命令），"
              "任何会话直接敲 `lark-cli` 写项目知识库的命令（往知识库写只经 `docs.py`，每个认领的会话都能运行，该谁做的由脚本核对），入口以外的会话写飞书消息，任何会话发飞书邮件或改邮箱规则（草稿可以存），"
              "在共享工作区里切分支、stash、reset 或 pull，释放认领。"
              "不可逆事项清单（`.solo-lab/org/org.md`）里的命令、删改文件的 shell 命令，hook 都不拦，权限照 Claude Code 自己的检查。规矩不变，靠规则、每轮提示和包检查："
              "清单里的事要先有研究员批准的决策，待定决策“冻结的动作”谁都不做，评测协议的只读路径和 `.claude/` 下的文件用 shell 命令也不许改。"
              "池会话被其他 agent 会话叫醒的轮次：拒绝 AskUserQuestion，去掉收尾工具里的提问（ask、actions、blocked），"
              "只有路由把一条插队的决策转告入口的那一轮放行一次。"
              "别的派发规则是规范：违反时 hook 提醒、记日志，不拦截。")


def shared_mechanics(spec, policy):
    agents = policy["agents"]
    entry, router, scribe = (agents[r]["fixed_session"] for r in ("pmo-p1", "pmo-router", "pmo-scribe"))
    words = "、".join("【%s】" % spec.term("msg", k) for k in ("report", "register_request", "register_receipt", "decide", "resume", "notice"))
    return bullets([
        "本目录是会话池：每个角色是研究员看得见的一个桌面会话。侧栏顶层是 %d 个序列的 +1，+1 下面是本序列的 +0：谁开出的会话就嵌在谁下面；入口 `%s` 下面是路由 `%s` 和书记员 `%s`。研究员平时找入口，特殊情况直接点开某个会话交代。" % (
            len(policy.get("sequences") or []), entry, router, scribe),
        "认领：只有开局第一句写着“认领 <角色>（会话名 <名字>）”的会话才认领，照那句话运行 `python3.12 -I .claude/solo-lab/bin/pool.py claim <角色> --as <会话名>`，读输出里的角色说明，它就是本会话的工作说明。第一句没有这句话的，是研究员自己的会话：不要自己认领，也不替池里的角色干活。",
        "找人：委托前先跑 `python3.12 -I .claude/solo-lab/bin/pool.py show --role <角色>`，看各会话忙不忙、手上是哪个工作项、桌面会话 ID，照脚本的建议发给空闲的会话。没有空闲的就排队，台账里“待开工”的工作项就是队列。",
        "发消息：委托、交付、登记请求、需拍板都用会话管理工具发消息，按对方的桌面会话 ID 发，同一家族里也可以写短名（会话名的小写）。首行写抬头 `%s：<包名> <包路径>`，抬头里的会话名写池位名（`pool.py show` 列的那个，+0 也写 `Alg-p0-01` 这样的池位名），其余几种只换抬头里的词：%s。正文放在包文件里，消息里只写抬头、包路径和三行以内的摘要。回执是 delivered 或 queued 才算发出，记下 message_id；对方收没收到，以对方 hook 记在 `.claude/logs/dispatch.jsonl` 的时间为准。" % (
            msg_head(spec, "assign"), words),
        "自动提醒：你开的会话每结束一轮，应用会叫醒你一次。这不算交付：先跑 `pool.py show --queue <自己的会话名>`，有待开工的工作项、又有空闲会话就委托出去，没有就一句话结束本轮。【%s】（比如补充信息）也是消息，会叫起对方的下一轮；对方在 `pool.py show` 里显示“研究员在用”的不打断，改用 `notify.py send <会话名> --text '...'` 留在它的收件箱；标记解除以后（它空闲满 30 分钟，或者研究员到别的会话说话时它正空着）路由会叫起它，留言不用重发。" % spec.term("msg", "notice"),
        "开会话：+0 由本序列的 +1 开，侧栏里新会话嵌在开它的会话下面。开局那句话点了名要你开的，在认领那一轮照认领输出开，这是研究员初始化时定下的开法；"
        "此后研究员在你的会话里明确要求（“补位”“再开一个 alg-p0”）时照表开。人手不够时运行 `pool.py refill <角色>` 记一条补位请求，"
        "开这个角色的会话在同一轮提一张启动卡；研究员在那个会话里点一下才开，不会自动开。",
        "走流程的五类工作项，它们的字段、节点和评论只由唯一认领的书记员 `%s` 写（`workitem.py`），研究员待办由 `todo.py` 写；"
        "建文档谁都能做：往项目知识库写只经 `docs.py`，各会话用它上传和修订，回执记下作者，让它生效由书记员填字段；"
        "飞书消息只有入口发；飞书邮件谁都不发、邮箱规则谁都不改，草稿可以存，要发告诉研究员；别的飞书写操作用 lark-cli 直接写，身份照规则带 `--as`。"
        "派给 +0 的封闭任务（执行关系）不建工作项，按“上级工作项 ID-序号”编号（比如 2101-3），在消息抬头里和工作项 ID 一样用。每一步谁负责、必填什么，以飞书空间为准：`ledger.py next <工作项 ID>` 现读。" % scribe,
        "入口 `%s` 只和研究员、路由往来：研究员的话由入口记下原话、写好转述交给路由 `%s`，路由转给该知道的会话，收到的以原话为准；进展、交付和【%s】发给路由，不发入口。" % (entry, router, spec.term("msg", "decide")),
        "high-risk-write 和带 `--yes` 的飞书命令、在本目录切分支、stash、reset 之类的 git 命令都由研究员执行：把完整命令写给研究员。",
        "知识库、文档和云空间的命令显式带 `--as user`；收发消息和订阅事件带 `--as bot`。",
        "写日期一律用本机日期，和脚本写的日期一致，不写 UTC 日期。",
        HARD_RULES,
    ])


def pool_sections(spec, policy):
    entry = policy["agents"]["pmo-p1"]["fixed_session"]
    router = policy["agents"]["pmo-router"]["fixed_session"]
    decide = spec.term("msg", "decide")
    return "\n".join([
        "", "## 本目录怎样落实全局约定", "",
        bullets([
            "消息首行的抬头就是自报会话名。",
            "授权链看登记回执（`.solo-lab/packages/sent/<工作项 ID>.json`）和派发图（`.solo-lab/org/org.md` 的“派发图”）：对得上就照做；对不上，告诉路由 `%s`。" % router,
            "送达以收方 hook 的记录为准，不回 ACK，也不等 ACK。",
            "本项目的会话池就是研究员认可的派发方式：委托消息发给池里的会话，不改用后台子智能体。",
            "改了共享文件不群发通知，别人看台账里的“负责会话”。",
            "被其他 agent 会话叫醒的轮次，研究员多半不在，不向研究员提问。这类轮次有三种：其他会话发来的消息、本会话开出的会话结束一轮的回报、开会话时上级写的首轮。"
            "这时面向研究员最多写一行状态，不标“等研究员回答”，不复述已经登记过的决策；要研究员拍板的事，+1 写成决策包，登记后给路由发【%s】，只要他点头的事 +1 写简版决策交路由，+0 写进交付包。"
            "hook 会去掉收尾里的提问、拒绝 AskUserQuestion；唯一的例外是路由把一条插队的决策转告入口的那一轮，入口可以在收尾里问研究员一次。" % decide,
            "只要研究员动一下手、没有选项要他挑的事（恢复集群连接、下载数据、连 VPN、跑一条只有他能跑的命令这类），不写决策包，记成研究员待办：运行 `todo.py add --text '<要他做什么>' --why '<为什么，不做会卡住什么>' --done-when '<做完怎么算数>' --for <工作项 ID>`。"
            "脚本建好背景文档、飞书项目里的工作项和一条指给他的飞书任务，再通知入口，不经书记员；急事先在对话里请他做，同时记下。"
            "他在飞书任务里打勾，或者在对话里说做完了、不用做了，都算解决：入口或提出的会话运行 `todo.py done <编号或工作项 ID> --note '<他的原话，或者核对到的结果>'`，别的会话听到了告诉入口。"
            "解决以后提出的会话照“做完怎么算数”核对，没做成运行 `todo.py reopen <编号或工作项 ID> --note '<差什么>'`。"
            "建错的、不做了的工作项归档不了，也不去推它的节点：同样记成研究员待办，`--for` 写它的 ID，`--text` 写“在网页上终止 #<ID>”。有选项要他挑的不记研究员待办：写决策包或简版决策。"
            "有选项要研究员挑、定下以后又要他亲手做的事（整理数据、挂 API、维护沙箱、开 Docker、调设置这类）是决策：卡住的那个序列 +1 写决策包，上传、登记后交路由 `%s`，"
            "包头“执行方”写“研究员”，“研究员要做的事”写明要他做什么；卡住的工作项照旧记阻塞，阻塞原因写“等研究员：决策 #<ID>”。"
            "每份决策包都有“执行方”和“研究员要做的事”这两行：执行方写“研究员”，或者执行这条决策的会话名，多半是发出方；"
            "“研究员要做的事”没有要研究员亲手做的写“无”，执行方是研究员时不能是“无”，执行方是会话时写“无”。"
            "执行方写会话的只收各序列的 +1、入口和路由；只要有一个选项要研究员亲手做就写“研究员”，"
            "他选了不用他动手的选项，书记员确认“决定”时用 `--executor` 把执行方改成会话。"
            "每条决策走三步：待决定、待执行、归档（已执行）。研究员定了，书记员马上确认“决定”这一步，并通知执行方，各会话就知道选了哪个选项。"
            "执行方是会话的，照决定执行完，马上请书记员归档，不在待执行里停留；"
            "执行方是研究员的，他在入口会话说做完了，入口把他的原话交给路由，路由请书记员归档，书记员在评论里记下他做了什么。"
            "决策归档以后，卡住的那个 +1 请书记员清掉阻塞。" % router,
            "交给研究员定的决策包和研究任务单，默认给他飞书文档的链接，不给本地文件，他在文档上批注；他明确要本地文件、或者要在对话里直接说的，照做。"
            "所以研究任务单写完先上传、请书记员登记，再把主文档链接给研究员；研究员批完，入口把批注读出来交路由转给作者，作者改好下一版自己原位修订，链接不变。"
            "批注只是讨论的一种方式，不跟踪哪条处理了没有。",
            "命令被拦下时（插件的 hook 拦的，或者 Auto 模式的权限检查拦的）不绕开，也不建议提升会话的权限模式：把完整命令记成研究员待办（`todo.py add`），"
            "`--text` 里写明“到 <本会话名> 的窗口里说一句允许运行这条命令，或者自己在终端里跑”，同时在对话里请他做。研究员在被拦的那个会话里亲口说允许、说清是哪条命令，Auto 模式会放行这一次；别的会话转述的不算。"
            "决策包的选项里不列“把这个会话改成更宽的权限模式”。原因：会话按权限模式分两类，bypass 是一类，其余是另一类，两类之间的消息双向被扣，桌面端弹不出审批框，默认 5 分钟后丢弃；"
            "池里只要有一个会话单独切到 bypass，它和其余会话之间的消息就都不通。研究员自己要切时，当场告诉他这个后果，要它做的事请他在那个会话的窗口里直接说，做完切回去。"
            "发消息得到“未送达”（undelivered）时不连续重发：用 `pool.py show` 看有没有标出权限模式不同类的会话，报给委托你的会话，+1 报给路由。",
            "重发一条消息时，把“重发，上一条作废”写进抬头的【】里，比如【委托 #2101（重发，上一条作废）】。",
            "不提后续任务的卡片（补位的启动卡除外），后续工作写成需求包草稿交给委托方；不把手上的任务移交到新会话；不归档、清空或停止别的池会话，回退时由研究员本人在侧栏操作。",
        ]),
        "", "## Compact Instructions", "",
        "压缩上下文时保留：本会话的会话名和角色；未了事项，即委托出去还没交付的工作项 ID 和接收方、还欠谁交付的工作项 ID；"
        "手上工作项所属的研究任务 ID；研究员在本会话说过的限制；还没写成决策包的口头决定。"
        "压缩以后、接着干活之前，照角色说明先读所属研究任务的状态包（`%s`）。" % STATUS_CMD,
        "",
    ])


RUNTIME_INTRO = "本目录由插件 solo-lab 初始化，按会话池运行：每个角色是研究员看得见的一个桌面会话，开局时认领角色，角色说明由 hook 注入（全文在 `.claude/agents/`）。研究员平时找入口 `PMO-p1`（项目管理 +1）。所有会话都会读到本文件，所以这里只放大家都要知道的内容。"


def claude_md(spec, task, ids, policy=None):
    values = {
        "project": task["name"], "task_summary": task_summary(task), "rank_table": spec.rank_table(),
        "general_rules": bullets(spec.general_rules_heads()), "handoff_rules": spec.handoff_rules(),
        "signoff": spec.signoff_items(), "naming": bullets(naming_lines(spec)), "where": where_text(task, ids),
        "mechanics": shared_mechanics(spec, policy), "runtime_intro": RUNTIME_INTRO,
        "pool_sections": pool_sections(spec, policy),
    }
    return render(scaffold("CLAUDE.md.tmpl"), values)


def irreversible_md(spec, task=None):
    """.solo-lab/org/org.md's section on irreversible actions: the criteria, the list, the rule that goes with it (no hook
    checks it), and the paths this project protects."""
    lines = ["## 不可逆事项", "", spec.irreversible_section(), ""]
    if task is not None:
        lines += ["本项目登记的受保护路径（任务文件 `.solo-lab/task.json` 的 protected_paths）：%s。" % code_list(task["protected_paths"]), ""]
    return lines


def org_md(spec, seqs, task=None):
    parts = ["# 组织规则", "",
             "> 由插件 solo-lab 的规则文件（`.claude/solo-lab/orgspec/rules.json`）生成，不要在这里改。组织规则的变更走决策包，研究员签字后改规则文件，再重跑初始化。研究员的补充决定在 `.solo-lab/org/decisions.md`。", "",
             "## 职级", "", spec.rank_table(), ""]
    for head, body in spec.general_rules():
        parts += ["**%s**%s" % (head, body), ""]
    parts += ["## 只能由人来做的事", "", spec.signoff_items(), ""] + irreversible_md(spec, task)
    parts += ["## 序列", "", spec.sequence_overview(), ""]
    for sid in seqs:
        s = spec.sequence(sid)
        parts += ["### %s" % s["heading"], "", s["intro"], "",
                  orgspec.md_table(["职级", "已给定", "产出", "何时上报"],
                                   [[r["label"], r["given"], "<br>".join(r["outputs"]), r["escalate"]]
                                    for r in s["roles"].values()]), ""]
        if s["notes"]:
            parts += [s["notes"], ""]
    parts += ["## 任务包", "", spec.package_table(), "", "### 三种关系", "", spec.relation_matrix(), "",
              "### 包的流向", "", spec.package_routes(), "", "### 交接规则", "", spec.handoff_rules(), "",
              "## 入口和路由", "", spec.routing_table(), "", "### 派发图", "", spec.dispatch_table(), "",
              "## 研究任务怎么推进", "", spec.task_rules(), "",
              "## 台账：飞书项目", "", spec.work_items_table(), "", "### 流程和字段", "", spec.rules["feishu"]["structure_note"], "",
              "这个项目的空间结构在 `.solo-lab/feishu/space.md`，研究任务两个流程的对照在 `.solo-lab/org/phases.md`。", "",
              "## 任务包文档：飞书文档", "", spec.docs_tree(), ""]
    return "\n".join(parts)


def initial_pool(task, policy, name):
    """How many sessions of this role the pool opens at first."""
    pol = policy["agents"][name]
    cfg = task["pool"]
    if pol.get("fixed_session"):                 # a lead, the router, the scribe: one session each
        return 1
    if pol["sequence"] in cfg.get("later", []):
        return 0
    return cfg["p%d" % pol["rank"]]


def grants_md(spec, task, policy):
    rows = []
    for name, pol in policy["agents"].items():
        s = spec.sequence(pol["sequence"])
        row = [name, s["cn"], "+%d" % pol["rank"],
               task["models"].get(name) or task["models"].get("p%d" % pol["rank"]) or "inherit", pol["limit"]]
        row.append(initial_pool(task, policy, name))
        rows.append(row + [s["roles"][name]["given"], "初始授权，待评测"])
    head = spec.general_rules_heads()[2]
    cols = ["配置", "序列", "职级", "模型", "上限", "初始池", "授权的任务（已给定）", "状态"]
    note = "上限在会话池里是这个角色最多开几个会话（入口和书记员各只能有一条认领），初始池是开池时开几个。"
    return "\n".join(["# 授权表：配置 × 任务类型", "",
                      "> 组织规则：**%s**一份配置就是 `.claude/agents/` 里的一份定义，包括模型、提示词和工具；授权的任务就是这一级“已给定”的那类包。按评测结果重新核定时，改这张表和对应的 agent 定义，走组织规则变更，由研究员签字。%s" % (head, note), "",
                      orgspec.md_table(cols, rows), ""])


def plugin_scripts():
    """{path: sha256} of the plugin scripts the researcher's session runs where the plugin is installed."""
    return {os.path.join(HERE, name): sha256(read_text(os.path.join(HERE, name))) for name in PLUGIN_RUN}


def pool_label(task, ids=None):
    """The prefix of every session title and the name of the sidebar section: pool.label,
    else the name of the Feishu project space."""
    m = (ids or {}).get("meegle") or {}
    label = (task["pool"].get("label") or m.get("space_name") or (task.get("feishu") or {}).get("meegle_space")
             or task["name"])
    if len(label) > 40 or re.search(r"[\[\]\n]", label):
        raise SetupError("会话标题的前缀取自飞书项目空间的名字“%s”：它超过 40 个字，或者带方括号。在任务文件的 pool.label 里另写一个前缀" % label)
    return label


BRIEF_END = "，回一句“已认领 %s”就结束本轮，等委托消息。"      # how an opening line ends when nothing else is asked
# The desktop app runs at most this many sessions at once that sessions started on their own: a +0
# opened by its +1, the router and the scribe opened by the entry. It counts them across everything one initialising session set
# off, also after a +1 is moved to top level. Measured again on the desktop app 6.28899.6 (2026-11-23): both
# limits stand. A start past the first is refused; a +1 is woken to open what it was refused only when one of
# its own sessions reports, so a +1 both of whose sessions were refused stays stuck: hence the batches.
# Until 1.1.0 one of the five was kept for the scribe, whose first turn did the two first writes; they are a
# step of their own now (SCRIBE_WRITES), and a batch takes all five.
AUTO_RUNNING = 5
OPEN_BUDGET = AUTO_RUNNING
# ...and after each message from the user it starts at most this many of them. A round is what the
# initialising session opens after one message; two are kept spare.
MESSAGE_STARTS = 10
ROUND_BUDGET = MESSAGE_STARTS - 2
RESUME_WORDS = "继续开池"                  # what the researcher is asked to say between two rounds
PLAN_VERSION = 7
# what the researcher pastes into a +1 opened by hand ends with this: that +1 titles and files itself
BY_HAND = "本会话由研究员手工开出。"
# ...and when the session opens the next level in its first turn
OPENS = "；再照输出里的表开出 %s，每开一个马上运行表里的 expect；然后回一句“已认领 %s，已开 …”，结束本轮。"


def pool_entry(spec, task, policy, role, name, label):
    pol = policy["agents"][role]
    route = "python3.12 -I .claude/solo-lab/bin/pool.py"
    claim = "认领 %s（会话名 %s）。先运行 %s claim %s --as %s，读输出里的角色说明" % (role, name, route, role, name)
    return {
        "role": role, "name": name, "short": "{short}" if name == "{name}" else name.lower(),
        "title": "[%s] %s" % (label, name),
        "model": task["models"].get(role) or task["models"].get("p%d" % pol["rank"]) or "inherit",
        "claim": claim, "brief": claim + BRIEF_END % name,
        "background": "本目录是「%s」的智能体组织，按会话池运行：每个角色一个桌面会话，委托、交付、登记都发消息，抬头格式见项目的 CLAUDE.md。"
                      "你是 %s（%s +%d），开局先认领角色，认领输出里的角色说明就是你的工作说明；工作项和状态包在飞书，不靠对话记状态。" % (
                          task["name"], name, pol["sequence_cn"], pol["rank"]),
        "expect": "%s expect %s --role %s --desk <开会话时返回的桌面会话 ID>" % (route, name, role),
        "children": [],
    }


# 1.1.1: the scribe's two first writes are no longer part of its opening line. The pool opens without Feishu
# (the scribe only claims), and the session that initialises sends this once the project is bound: so a pool
# can be opened on its own, and a pool that fails to open has cost nothing on the Feishu side.
SCRIBE_WRITES = (
    "做初始化的两件写入，做完再回话。命令都在项目目录里运行，前缀是 python3.12 -I .claude/solo-lab/bin/；"
    "onboarding.py 只管计时，它报错就跳过，不影响写入："
    "1. onboarding.py start nodes；docs.py ensure-node all --apply；onboarding.py end nodes。"
    "2. ledger.py query tasks，空间里已经有研究任务就跳过这一件；没有的话 onboarding.py start first_task；"
    "docs.py upload %s --apply；workitem.py register %s --apply；照登记输出的工作项 ID 运行 docs.py relink <工作项 ID> --apply；"
    "onboarding.py end first_task。"
    "回话写明：建了几个节点、沿用了几个，研究任务的工作项 ID 和主文档链接；哪一条命令失败，原样贴出报错，不要重试两次以上。" % (FIRST_TASK, FIRST_TASK))


MODEL_TIERS = ("haiku", "sonnet", "opus", "fable")


def model_tier(model):
    """Where a model sits among the families; -1 when it cannot be told (inherit, an unknown id)."""
    text = str(model or "").lower()
    return next((i for i, word in enumerate(MODEL_TIERS) if word in text), -1)


def plan_entries(plan):
    """Every session of a pool plan, a parent before the sessions it opens."""
    def walk(entry):
        yield entry
        for child in entry.get("children") or []:
            yield from walk(child)
    for top in (plan or {}).get("top") or []:
        yield from walk(top)


def pool_plan(spec, task, policy, seqs, ids=None):
    """.claude/solo-lab/pool-plan.json: the pool as a tree, the way work is handed down. The
    initialising session opens each sequence's +1; a +1 opens its +0s in its first turn (the entry
    the router and the scribe), so the sidebar nests them: a session sits under the one that opened
    it. A +0 opens no session, so the tree is two levels deep (1.1.1). When that session cannot open
    any, the researcher opens the +1s by hand (`opening`)."""
    cfg = task["pool"]
    later = set(cfg.get("later") or [])
    label = pool_label(task, ids)
    tops = []
    for seq in sorted(seqs, key=lambda x: x != "pmo"):     # the entry first
        role2 = agent_name(seq, LEAD)
        top = pool_entry(spec, task, policy, role2, policy["agents"][role2]["fixed_session"], label)
        members = [role for role, _ in spec.roles_of(seq)[1:]]
        if seq == "pmo":                                    # the entry opens the router and the scribe
            top["children"] = [pool_entry(spec, task, policy, role, policy["agents"][role]["fixed_session"], label)
                               for role in members]
        else:                                               # the +0s hang under their +1
            pol = policy["agents"][members[0]]
            top["children"] = [] if seq in later else [
                pool_entry(spec, task, policy, members[0], pool_state.slot_name(pol, i), label) for i in range(1, cfg["p0"] + 1)]
        kids = [c["name"] for c in top["children"]]
        if kids:
            top["brief"] = top["claim"] + OPENS % ("、".join(kids), top["name"])
        else:
            top["brief"] += "本序列的 +0 开池时先不开，研究员说“补位”时再照认领输出开。"
        # templates for a refill: a +1 opens another +0
        top["child_roles"] = [pool_entry(spec, task, policy, role, "{name}", label) for role in members]
        top["opening"] = ("认领 %s（会话名 %s），然后照认领输出开出 %s。" % (role2, top["name"], "、".join(kids)) if kids
                          else "认领 %s（会话名 %s）。本序列先不开下一级。" % (role2, top["name"])) + BY_HAND
        top["rebuild"] = "认领 %s（会话名 %s），不开下一级；用 pool.py show 找回本序列已有的会话，按桌面会话 ID 给它们发消息。%s" % (
            role2, top["name"], BY_HAND)
        tops.append(top)
    below = {t["name"]: sum(1 for _ in plan_entries({"top": t["children"]})) for t in tops}
    batches, load = [[]], 0                                # +1s opened together: what they open below stays within the budget
    for top in tops:
        if below[top["name"]] and batches[-1] and load + below[top["name"]] > OPEN_BUDGET:   # a +1 that opens nothing fits anywhere
            batches.append([])
            load = 0
        batches[-1].append(top["name"])
        load += below[top["name"]]
    rounds, load = [[]], 0                                 # batches opened after one message of the researcher
    for number, names in enumerate(batches, 1):
        weight = sum(below[n] for n in names)
        if weight and rounds[-1] and load + weight > ROUND_BUDGET:
            rounds.append([])
            load = 0
        rounds[-1].append(number)
        load += weight
    plan = {"version": PLAN_VERSION, "project": task["name"], "label": label, "max_sessions": cfg["max_sessions"],
            "order": [t["name"] for t in tops], "batches": batches, "rounds": rounds,
            "scribe_writes": SCRIBE_WRITES, "opens": OPENS, "top": tops}
    plan["total"] = sum(1 for _ in plan_entries(plan))
    if plan["total"] > cfg["max_sessions"]:
        raise SetupError("开池要开 %d 个会话，超过任务文件的 pool.max_sessions=%d：调小 pool.p0，把不急的序列写进 pool.later，"
                         "或调大 max_sessions。改的是传给 --task 的那份；没写 --task 的，把 .solo-lab/task.json 复制到项目目录以外改好，"
                         "运行 init --task <改好的文件> --apply" % (plan["total"], cfg["max_sessions"]))
    return plan


def first_task_sheet(task):
    """The smallest research-task sheet: the project's name and its one line. The scribe
    registers it while the pool opens; the entry's interview replaces it afterwards."""
    return "\n".join([
        "# 研究任务单：%s" % task["name"], "",
        "- 流程：正式实验", "- 发出方：研究员", "- 关联工作项：待建", "",
        "## 目标", task["description"], "",
        "## 成功标准", "待定：立项访谈以后写。", "",
        "## 范围", "- 包含：待定", "- 不做：待定", "- 停止条件：待定", "",
        "## 资源上限", "- 总预算初值：待定", "- 期限：待定", "- 超出时：研究员决定", "- 执行环境：待研究员确认",
        "- 计算资源：待研究员确认", "",
        "## 已知的上下文", "待定", "",
        "## 风险和未决事项",
        "这份研究任务单是初始化时照项目名和一句话描述生成的。入口用技能 `solo-lab:charter` 访谈研究员，写出修订稿，"
        "再请书记员运行 `docs.py revise <这条研究任务的工作项 ID> <修订稿> --note '<改了什么>'` 原位换掉主文档开头；工作项和文档链接都不变。", ""])


def registered_tasks(target):
    """Receipts of registered research-task sheets: [(receipt, path of the draft)]."""
    sent = os.path.join(target, project_paths.HOME, "packages", "sent")
    out = []
    for name in sorted(os.listdir(sent)) if os.path.isdir(sent) else []:
        rec = load_json_file(os.path.join(sent, name)) if name.endswith(".json") and not name.startswith("reply-") else None
        if isinstance(rec, dict) and rec.get("status") == "registered" and rec.get("draft"):
            draft = os.path.join(target, rec["draft"])
            if os.path.isfile(draft) and ledger_core.sheet_kind(draft) == "research_task":
                out.append((rec, draft))
    return sorted(out, key=lambda x: str(x[0].get("updated_at") or ""), reverse=True)   # a revised sheet before the one it replaced


def phases_md(spec, snap=None, binding=None):
    """.solo-lab/org/phases.md: the flows of the main-line type as the space has them. Before the space
    is bound there is nothing to show; `space.py feishu --apply` writes it again from the snapshot."""
    main = (((binding or {}).get("types") or {}).get(orgspec.Contract(spec).main_line()) or {}).get("type_key")
    flows = space.flows_md(snap, types=[main]) if snap and main else ""
    return render(scaffold("org/phases.md.tmpl"), {
        "flows": flows or "还没读到空间里的流程：绑定飞书空间后，`space.py feishu --live --apply` 会把两个流程的节点、负责角色和必填项写在这里。",
        "rules": spec.task_rules()})


# What each section of .solo-lab/spec/spec.md and .solo-lab/spec/eval-protocol.md asks for, until the interview fills it in.
SECTION_HINTS = {
    "scope_seed": "<能改哪些模块、配置、超参或提示词；即使在可写路径里也不能碰的文件；一个候选是什么，比如一个 git 快照；从哪个版本起步，它的分数是多少；能用哪些依赖和外部服务>",
    "metric_seed": "<指标名称和方向，在哪个划分上算；多个种子怎么合成一个分数；提高多少才算数，用什么检验或置信区间判断；哪些护栏指标不能变差；优化时看哪个分数，最终报告用哪个>",
    "resources_seed": "<用什么计成本：GPU 小时、API 费用、token、墙钟时间，评测本身的花费也算；单个候选的上限和总预算；谁计量、记在哪；超了谁叫停>",
    "eval_seed": "<一句话说清：用什么数据、怎么打分、优化过程中谁能看到什么>",
    "search_seed": "<外层怎样生成候选、怎样挑下一个要扩展的候选、什么时候停>",
}


def spec_files(spec, task, seqs):
    sign = "需求文档、规格、权限策略……由研究员签字"
    for item in spec.rules.get("only_humans", []):
        if item.startswith("签字"):
            sign = item
    req = "\n\n".join("## %s\n\n无" % h for h in ("要解决的问题和目标用户", "现状工作流和基线", "成功判据（事先写下）",
                                                 "约束", "停止条件", "试点方案"))
    common = {"project": task["name"], "sign_rule": sign, "req_sections": req,
              "spec_drafting": "由%s +1 访谈研究员后起草" % spec.term("seq", "alg") if "alg" in seqs
                               else "这个项目没有启用算法序列，由研究员本人写",
              "eval_drafting": "由%s +1 访谈研究员后起草" % spec.term("seq", "quality"), **SECTION_HINTS}
    return {".solo-lab/spec/spec.md": render(scaffold("spec/spec.md.tmpl"), common),
            ".solo-lab/spec/requirements.md": render(scaffold("spec/requirements.md.tmpl"), common),
            ".solo-lab/spec/eval-protocol.md": render(scaffold("spec/eval-protocol.md.tmpl"), common),
            ".solo-lab/task.json": dump_json(task)}


# Headings only the templates before the rename used; such a document is still the old draft.
def deviations_text(spec):
    items = []
    for item in spec.rules.get("plugin_decisions", []):
        if isinstance(item, dict):
            item = item["text"]
        items.append(item)
    return bullets(items) if items else "- 无"


# .solo-lab/org/decisions.md is the researcher's file, except the section under this heading: the plugin writes it
# from rules.json plugin_decisions and init keeps it current.
PLUGIN_SECTION = "## 插件定下的几处安排"
# SHA-256 of that section as each version of the plugin wrote it, white space collapsed (squeeze). A
# section that still reads like one of them was not edited: init replaces it in place. When
# plugin_decisions change, add the new hash here (a test says which) so the next version can do the same.
# Only the versions projects still run are kept: no backward compatibility (the researcher, 2026-11-23).
PLUGIN_SECTIONS = {
    "638b49ce0cda8554f86f2c29c765902888af0cc5e8a6c50e625f201a2f646bb9": "1.1.8",
    "8f9c16c213ef631618f92a0af0a36847e18fbbba2b820064980104b96c7e1f76": "1.1.9",
}


def squeeze(text):
    return " ".join(text.split())


def section_span(text, heading):
    """(start, end) of the section under heading: from its heading line up to the next "## " heading,
    or to the end of text. None when text has no such heading."""
    m = re.search(r"^%s[ \t]*$" % re.escape(heading), text, re.M)
    if not m:
        return None
    nxt = re.search(r"^## ", text[m.end():], re.M)
    return m.start(), m.end() + nxt.start() if nxt else len(text)


def decisions_file(target, fresh):
    """(content, kind) for .solo-lab/org/decisions.md; fresh is the file a new project gets. In a file that
    exists only the plugin's section can change: a section that reads like the current rules is left
    alone; one an earlier version wrote and nobody edited (PLUGIN_SECTIONS) is replaced in place,
    every other byte kept (kind update); one the researcher edited stays, and the file with the
    section replaced goes to .new (kind new). A file without the section, or not in UTF-8, is the
    researcher's alone (kind None: kept)."""
    path = os.path.join(target, project_paths.HOME, "org", "decisions.md")
    try:
        current = read_text(path) if os.path.isfile(path) else None
    except (UnicodeDecodeError, OSError):
        current = None
    span = section_span(current, PLUGIN_SECTION) if current is not None else None
    if span is None:
        return fresh, None
    start, end = section_span(fresh, PLUGIN_SECTION)
    old, new = current[span[0]:span[1]], fresh[start:end]
    if squeeze(old) == squeeze(new):
        return current, None
    if span[1] == len(current):                    # the section ends the file
        new = new.rstrip("\n") + "\n"
    content = current[:span[0]] + new + current[span[1]:]
    return content, "update" if sha256(squeeze(old)) in PLUGIN_SECTIONS else "new"


def feishu_readme(task, ids):
    m = ids.get("meegle") or {}
    meegle, wiki = space_names(task, ids)
    line = "飞书项目「%s」（project_key %s）；知识库「%s」。" % (meegle, m.get("project_key") or "待填", wiki)
    return render(scaffold("feishu/README.md.tmpl"), {"space_line": line})


# ---------------------------------------------------------------- plan
class Plan:
    def __init__(self):
        self.files = {}      # rel -> (content, executable, keep_existing)
        self.decided = {}    # rel -> what to do with a kept file that differs, decided from its content
        self.notes = []
        self.manifest = {}


def build_plan(target, task_path, seq_arg, own=False):
    """own: the task file is the one in effect (no --task), see settle_later."""
    spec = orgspec.OrgSpec()
    problems = spec.validate()
    if problems:
        raise SetupError("规则文件有问题，先修好：\n" + "\n".join(problems))
    task = load_task(task_path)
    refuse_other_runtime(target)
    seqs = pick_sequences(spec, seq_arg)
    ids = load_ids(target)
    risk, note = resolve_risk(target)
    plan = Plan()
    plan.notes.append(note)
    if not (ids.get("meegle") or {}).get("project_key"):
        plan.notes.append("提醒：项目还没绑定飞书空间。初始化以后跑 `space.py feishu --target <项目目录> --live`，看任务文件里那个空间的匹配结果，核对后加 --apply；绑定以前台账脚本不能用。")
    # 1.1.8: before the policy takes the pool settings in. .solo-lab/task.json is written with pool.later settled, and an
    # init that reads it back (setup.py init without --task) has to come to the policy the first one wrote
    went = settle_later(spec, task, seqs, own)
    if went:
        plan.notes.append("会话池：pool.later 里的 %s 这次没有启用，从名单里去掉了。以后再启用的，开池时连 +0 一起开；要只开 +1，"
                          "把 %s/task.json 复制到项目目录以外、写回 pool.later，用 --task 传给 init。" % ("、".join(went), project_paths.HOME))
    policy = build_policy(spec, task, seqs)
    f = plan.files

    def put(rel, content, executable=False, keep=False):
        f[rel] = (content, executable, keep)

    put("CLAUDE.md", claude_md(spec, task, ids, policy))
    put(".claude/settings.json", dump_json(build_settings(task, risk, policy)))
    put(".claude/hooks/policy.json", dump_json(policy))
    put(".claude/hooks/lark-risk.json", dump_json(risk))
    for script in HOOK_SCRIPTS:
        put(".claude/hooks/" + script, scaffold("hooks/" + script), script != "feishu_cmd.py")
    for script in SHARED_HOOK_SCRIPTS:
        put(".claude/hooks/" + script, read_text(os.path.join(HERE, script)))
    for seq in seqs:
        for name, rank in spec.roles_of(seq):
            content = pmo_file(spec, name, task, policy) if seq == "pmo" else agent_file(spec, seq, rank, task, policy)
            put(".claude/agents/%s.md" % name, content)
    for script in BIN_SCRIPTS:
        put(".claude/solo-lab/bin/" + script, read_text(os.path.join(HERE, script)), True)
    for name in ("rules.json", "terms.zh.json", "contract.json", "irreversible.json"):
        put(".claude/solo-lab/orgspec/" + name, read_text(os.path.join(orgspec.ORGSPEC_DIR, name)))
    for name in sorted(os.listdir(TEMPLATES)):
        if name.endswith(".md"):
            put(".claude/solo-lab/templates/" + name, read_text(os.path.join(TEMPLATES, name)))
    put(".claude/solo-lab/pool-plan.json", dump_json(pool_plan(spec, task, policy, seqs, ids)))
    plan.notes.append("init 和绑定都做完以后开池：`pool.py open --target <项目目录>` 打印开池清单。")
    put(FIRST_TASK, first_task_sheet(task), keep=True)
    put(".solo-lab/org/org.md", org_md(spec, seqs, task))
    put(".solo-lab/org/grants.md", grants_md(spec, task, policy))
    decisions, kind = decisions_file(target, render(scaffold("org/decisions.md.tmpl"), {"deviations": deviations_text(spec)}))
    put(".solo-lab/org/decisions.md", decisions, keep=True)
    if kind:
        plan.decided[".solo-lab/org/decisions.md"] = kind
    snap, bound = load_json_file(os.path.join(target, project_paths.HOME, "feishu", "space.json")), space.binding_of(ids)
    if snap and bound["types"]:                    # a bound project: the flows as its snapshot has them, the rules as
        put(".solo-lab/org/phases.md", phases_md(spec, snap, bound), keep=True)     # they read now, so a reworded rule does not stay
        plan.decided[".solo-lab/org/phases.md"] = "regen"
    else:
        put(".solo-lab/org/phases.md", phases_md(spec), keep=True)
    for rel, content in spec_files(spec, task, seqs).items():
        put(rel, content, keep=rel != ".solo-lab/task.json")
    if not task["editable_paths"]:
        plan.notes.append("提醒：任务文件没有写 editable_paths，工程序列改不了任何代码。")
    if not task["protected_paths"]:
        plan.notes.append("提醒：任务文件没有写 protected_paths，评测脚本和评测集没有只读保护。")
    for key in ("editable_paths", "protected_paths"):
        for p in task[key]:
            if not re.search(r"[*?\[]", p) and os.path.isdir(os.path.join(target, p)):
                plan.notes.append("提醒：%s 里的 %s 是目录，写成 %s/** 才能管到里面的文件。" % (key, p, p))
    put(".solo-lab/feishu/README.md", feishu_readme(task, ids))
    put(".solo-lab/packages/README.md", scaffold("packages/README.md.tmpl"))
    for seq in seqs:
        put(".solo-lab/packages/drafts/%s/.gitkeep" % seq, "")
    put(".solo-lab/packages/sent/.gitkeep", "")
    put(".solo-lab/inbox/README.md", scaffold("inbox/README.md.tmpl"))
    # 1.1.8: init makes no runs/. It is the sessions' workspace, and what its README said is in CLAUDE.md
    plan.manifest = {
        "plugin": "solo-lab", "plugin_version": plugin_version(), "plugin_scripts": plugin_scripts(),
        "sequences": seqs, "entry_role": policy["entry_role"],
        "task_sha256": sha256(dump_json(task)),
        "rules_sha256": sha256(read_text(spec.rules_path)), "terms_sha256": sha256(read_text(spec.terms_path)),
        "contract_sha256": sha256(read_text(os.path.join(orgspec.ORGSPEC_DIR, "contract.json"))),
        "lark_risk": {"lark_cli_version": risk.get("lark_cli_version"), "commands": len(risk.get("commands", {}))},
        "files": {p: sha256(c) for p, (c, _, _) in sorted(f.items())},
    }
    return plan


def previous_hashes(target):
    m = os.path.join(target, ".claude", "solo-lab", "manifest.json")
    try:
        return json.loads(read_text(m)).get("files", {})
    except (OSError, ValueError):
        return {}


def actions_for(target, plan):
    acts = []
    before = previous_hashes(target)
    for rel, (content, executable, keep) in sorted(plan.files.items()):
        path = os.path.join(target, rel)
        if not os.path.lexists(path):
            acts.append(("create", rel, None))
            continue
        try:
            current = read_text(path) if os.path.isfile(path) else None
        except UnicodeDecodeError:
            current = None
        if current == content:
            ok = not executable or os.access(path, os.X_OK)
            acts.append(("same" if ok else "chmod", rel, None))
        elif rel in plan.decided:                      # .solo-lab/org/decisions.md: its plugin section decides; .solo-lab/org/phases.md: regen
            kind = plan.decided[rel]
            if kind == "new" and os.path.isfile(path + ".new") and read_text(path + ".new") == content:
                kind = "pending"
            acts.append((kind, rel, current))
        elif keep:
            acts.append(("kept", rel, None))
        elif current is not None and before.get(rel) == sha256(current):
            acts.append(("update", rel, current))
        elif os.path.isfile(path + ".new") and read_text(path + ".new") == content:
            acts.append(("pending", rel, current))
        else:
            acts.append(("new", rel, current))
    groups = [HOOK_CODE]
    on_disk = disk_policy_version(target)
    if on_disk is not None and on_disk != POLICY_VERSION:
        groups.append(GUARD_PAIR)
    held = True
    while held:                                        # one file of a group held back holds back the rest
        held = False
        stuck = {rel for kind, rel, _ in acts if kind in ("new", "pending", "paired")}
        for group in groups:
            if stuck.intersection(group):
                for i, (kind, rel, cur) in enumerate(acts):
                    if rel in group and kind == "update":
                        acts[i] = ("paired", rel, cur)
                        held = True
    return acts


# The hook scripts import pool.py and feishu_cmd.py from their own directory: a project runs them all from
# one version, or the inbox hook may fail on every prompt.
HOOK_CODE = tuple(".claude/hooks/" + s for s in HOOK_SCRIPTS + SHARED_HOOK_SCRIPTS)
GUARD_PAIR = (".claude/hooks/guard.py", ".claude/hooks/policy.json")


def pair_problem(target):
    """What a guard.py and a policy.json of different versions do, or None when they go together."""
    gv, pv = disk_guard_version(target), disk_policy_version(target)
    if gv is None or pv is None or gv == pv:
        return None
    if gv < pv:
        return ("guard.py 和 policy.json 不配套：guard.py 第 %s 版比 policy.json 第 %s 版旧。hook 不会拒绝，但旧 guard 在按新规则跑，"
                "部分硬规则已经悄悄变样。在 Claude 以外的终端里合并 .claude/hooks/guard.py.new，再重跑 init" % (gv, pv))
    return ("guard.py 和 policy.json 不配套：guard.py 第 %s 版比 policy.json 第 %s 版新，hook 会全部拒绝。"
            "在 Claude 以外的终端里合并 .claude/hooks/policy.json.new，再重跑 init" % (gv, pv))


POLICY_VERSION = 15


def disk_policy_version(target):
    """The version of the policy.json in the project, None when there is none."""
    data = load_json_file(os.path.join(target, ".claude", "hooks", "policy.json")) if target else None
    return (data or {}).get("version") if isinstance(data, dict) else None


def disk_guard_version(target):
    """POLICY_VERSION in the project's guard.py; a guard older than 0.5.0 has none and goes with policy 3."""
    try:
        m = re.search(r"^POLICY_VERSION = (\d+)", read_text(os.path.join(target, ".claude", "hooks", "guard.py")), re.M)
    except (OSError, UnicodeDecodeError):
        return None
    return int(m.group(1)) if m else 3


# ------------------------------------------------------------ precheck
def need_python(version=None):
    """setup.py is how a project gets the plugin's files, so it is where an older interpreter is turned away:
    nothing is written, and the project keeps the files it has, which still run under what it had."""
    found = tuple((version or sys.version_info)[:3])
    if found < MIN_PYTHON:
        raise SetupError("这个版本的插件用 Python %d.%d 以上运行，现在是 %s：把命令开头换成 %s（%s -I <插件目录>/scripts/setup.py …）；"
                         "本机没有的话先装一个，比如 brew install python@3.12" % (
                             MIN_PYTHON + (".".join(str(x) for x in found), PYTHON, PYTHON)))


def feishu_gaps(target, seqs):
    """What the project still lacks on the Feishu side, read from .solo-lab/feishu/ids.json: the project
    space binding, then the knowledge space, then the node skeleton."""
    ids = load_json_file(os.path.join(target, project_paths.HOME, "feishu", "ids.json")) or {}
    meegle, wiki = ids.get("meegle") or {}, ids.get("wiki") or {}
    if not (meegle.get("bound_at") and meegle.get("types")):
        return ["飞书项目空间还没绑定：运行 space.py feishu --target <项目目录> --live，核对后加 --apply"]
    if not wiki.get("space_id"):
        return ["还没有知识空间：运行 space.py feishu --target <项目目录> --live --apply，没有同名的知识空间时它会新建一个"]
    nodes = wiki.get("nodes") or {}
    missing = [k for k in orgspec.OrgSpec().node_keys(seqs) if not (nodes.get(k) or {}).get("node_token")]
    if missing:
        return ["知识库节点还缺 %d 个（%s）：书记员用 docs.py ensure-node all 建齐" % (
            len(missing), "、".join(missing[:6]) + ("等" if len(missing) > 6 else ""))]
    return []


def enabled_sequences(target):
    """The sequences init enabled in this project, from its manifest; None (every sequence) when unknown."""
    m = load_json_file(os.path.join(project_paths.runtime_dir(target), "manifest.json")) if target else None
    return (m or {}).get("sequences") or None


def read_space(contract, project, maps, old_binding=None):
    """Snapshot a space, fill the contract's slots and check the flows: (snapshot, binding,
    problems, notes). Reads only."""
    try:
        snap = space.snapshot(project, space.wanted_by(contract, maps, old_binding), state_flows=space.state_flows_of(contract))
    except space.SpaceError as e:
        raise SetupError(str(e))
    binding, problems = space.bind(contract, snap, old_binding, maps)
    more, notes = space.check(contract, snap, binding)
    return snap, binding, problems + more, notes


def lark_user_ready(doc):
    """(usable, the user identity as lark-cli reports it): ready, or its access token ran out
    while the refresh token still holds, since the next call renews it."""
    user = ((doc or {}).get("identities") or {}).get("user") or {}
    if user.get("available"):
        return True, user
    try:
        alive = datetime.datetime.fromisoformat(user.get("refreshExpiresAt") or "") > datetime.datetime.now().astimezone()
    except (TypeError, ValueError):
        alive = False
    return alive and user.get("status") != "missing", user


TASK_SCOPES = ("task:task:read", "task:task:write", "task:tasklist:read", "task:tasklist:write")   # 1.1.6: a 研究员待办 has a Feishu task


def lark_missing_scopes(user):
    """Those of TASK_SCOPES the user's login does not carry. A login that names no scope at all (a lark-cli
    that does not report them) is not judged: []."""
    granted = str((user or {}).get("scope") or "").split()
    return [s for s in TASK_SCOPES if s not in granted] if granted else []


def env_values(target):
    """({FEISHU_PROJECT_URL, FEISHU_WIKI_URL} as far as .solo-lab/feishu/ids.json has them, what is missing)."""
    ids = load_json_file(os.path.join(target, project_paths.HOME, "feishu", "ids.json")) or {}
    m, w = ids.get("meegle") or {}, ids.get("wiki") or {}
    out, missing = {}, []
    if m.get("simple_name") or m.get("project_key"):
        out["FEISHU_PROJECT_URL"] = "https://%s/%s" % (m.get("host") or "project.feishu.cn", m.get("simple_name") or m["project_key"])
    else:
        missing.append("飞书项目空间还没绑定")
    if w.get("space_id") and w.get("tenant_domain"):
        out["FEISHU_WIKI_URL"] = "https://%s/wiki/space/%s" % (w["tenant_domain"], w["space_id"])
    else:
        missing.append("知识空间的链接还拼不出来：租户域名在书记员登记第一份文档以后才记进 .solo-lab/feishu/ids.json")
    return out, missing


def read_env(target):
    path = os.path.join(target, ".env")
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8", errors="surrogateescape") as f:
        return f.read()


def load_json_file(path):
    if not path or not os.path.isfile(path):
        return None
    try:
        return json.loads(read_text(path))
    except ValueError:
        raise SetupError("%s 不是合法 JSON" % path)
