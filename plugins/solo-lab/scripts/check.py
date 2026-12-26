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

MIN_VERSIONS = {"lark-cli": "1.0.96", "meegle": "1.0.23", "claude": "2.1.219"}


def version_tuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "")[:3])


def python_on_path():
    """(found, detail) for the precheck: the hooks and every command in the role texts start with PYTHON."""
    path = shutil.which(setup_core.PYTHON)
    if not path:
        return False, "%s is not on PATH: the hooks and the commands in the role files use it; install one first, for example with brew install python@3.12" % setup_core.PYTHON
    code, out, err = setup_core.run([path, "--version"])
    return code == 0, "%s (%s)" % ((out or err or "").strip() or "?", path)


# how a line of the precheck prints its status
PRECHECK = {"ok": "passed", "failed": "failed", "note": "reminder", "skipped": "skipped"}


def precheck():
    import pool
    rows = []

    def add(item, status, detail):
        rows.append((item, status, detail))

    found, detail = python_on_path()
    add(setup_core.PYTHON, "ok" if found else "failed", detail)

    if sys.platform == "darwin":
        apps = [p for p in ("/Applications/Lark.app", "/Applications/Feishu.app",
                            os.path.expanduser("~/Applications/Lark.app"),
                            os.path.expanduser("~/Applications/Feishu.app")) if os.path.isdir(p)]
        add("Feishu client", "ok" if apps else "note", apps[0] if apps else "Neither Lark.app nor Feishu.app was found; the web version works too")
    else:
        add("Feishu client", "skipped", "not macOS, check by hand")
    for cli, cmd in (("lark-cli", ["lark-cli", "--version"]), ("meegle", ["meegle", "version"]),
                     ("claude", ["claude", "--version"])):
        code, out, err = setup_core.run(cmd)
        found = re.findall(r"\d+\.\d+\.\d+", out or "")
        if code != 0 or not found:
            add("%s version" % cli, "note" if cli == "claude" else "failed",
                (err or out or "not installed").strip()[:pool.ERROR_SHOWN] + ("; with only the desktop app installed there is no such command, and it does not matter" if cli == "claude" else ""))
        else:
            ok = version_tuple(found[0]) >= version_tuple(MIN_VERSIONS[cli])
            add("%s version" % cli, "ok" if ok else "failed", "%s (lowest: %s)" % (found[0], MIN_VERSIONS[cli]))
    code, out, _ = setup_core.run(["lark-cli", "doctor"], 60)
    try:
        doctor = json.loads(out)
        bad = [c for c in doctor.get("checks", []) if c.get("status") != "pass"]
        add("lark-cli doctor", "ok" if doctor.get("ok") else "failed",
            "; ".join("%s=%s" % (c.get("name"), c.get("status")) for c in bad) or "all passed")
    except ValueError:
        add("lark-cli doctor", "failed", "the output is not JSON (exit code %s)" % code)
    code, out, _ = setup_core.run(["lark-cli", "auth", "status"])
    try:
        ok, user = setup_core.lark_user_ready(json.loads(out))
        add("lark-cli user identity", "ok" if ok else "failed", "status=%s tokenStatus=%s%s" % (
            user.get("status"), user.get("tokenStatus"), "" if ok else "; run setup.py login to start a login, and the researcher scans the QR code"))
        if ok:                                         # 1.1.6: a researcher to-do is paired with a Feishu task assigned to the researcher
            lacking = setup_core.lark_missing_scopes(user)
            add("Feishu tasks permission", "note" if lacking else "ok",
                "the login lacks %s: no Feishu task can be made for a researcher to-do, which then stays local. The researcher adds it with lark-cli auth login --domain task in their own terminal (only the researcher logs in)" % ", ".join(lacking)
                if lacking else "can read and write tasks and task lists" if user.get("scope") else "lark-cli does not report the permissions of the login; not checked")
    except ValueError:
        add("lark-cli user identity", "failed", "the output of auth status is not JSON (exit code %s)" % code)
    code, _, _ = setup_core.run(["meegle", "auth", "status"])
    add("meegle login", "ok" if code == 0 else "failed",
        "exit code %s%s" % (code, "" if code == 0 else "; run setup.py login to start a login, and the researcher scans the QR code"))
    code, out, _ = setup_core.run(["meegle", "project", "search", "--page-num", "1", "--format", "json"], 60)
    try:
        projects = (json.loads(out) or {}).get("projects") or []
        add("Feishu project permission", "ok" if projects else "note",
            "can access %d spaces" % len(projects) if projects else "this account sees no space yet; the initialisation makes one from the template")
    except ValueError:
        add("Feishu project permission", "failed", "the output of project search is not JSON (exit code %s)" % code)
    code, out, _ = setup_core.run(["meegle", "telemetry", "status"])
    try:
        enabled = json.loads(out).get("enabled")
        add("meegle telemetry", "note" if enabled else "ok",
            "on; ask the researcher whether to turn it off (meegle telemetry disable, run by the researcher)" if enabled else "off")
    except ValueError:
        add("meegle telemetry", "skipped", "the subcommand telemetry does not work (exit code %s)" % code)
    add("Python", "ok" if sys.version_info[:2] >= (3, 9) else "failed", sys.version.split()[0])
    for name in ("lark-doc", "lark-wiki", "meegle"):
        here = any(os.path.isdir(os.path.expanduser(os.path.join(b, name))) for b in ("~/.claude/skills", "~/.agents/skills"))
        add("skill %s" % name, "ok" if here else "note", "installed" if here else "not found; the scribe uses the ledger scripts and does not need it, but it helps when a problem is traced by hand")
    width = max(len(r[0]) for r in rows)
    for item, status, detail in rows:
        print("%s  %s  %s" % (item.ljust(width), PRECHECK[status], detail))
    failed = [r for r in rows if r[1] == "failed"]
    print("Precheck: %d failed." % len(failed) if failed else "Precheck: nothing failed.")
    return 1 if failed else 0


# --------------------------------------------------------------- check
def local_layer(target, m):
    """(problems, reminders) of the project's own files against the plugin that made them, and of the researcher's
    trust, confirmed in another directory when the project was moved or copied since (1.3.0)."""
    import pool
    problems, notes = [], []
    trust = pool.trust_record(target)
    if "moved_from" in trust:
        problems.append("Waiting for the researcher's trust: the trust on record was confirmed in %s, not in this directory. "
                        "Next, run: %s" % (trust["moved_from"] or "a directory it does not name",
                                           setup_core.plugin_command("pool.py", "trust", "--target", target)))
    if m.get("plugin_version") != setup_core.plugin_version():
        problems.append("Plugin version: the project has %s, the plugin is %s; run init again to preview the differences" % (m.get("plugin_version"), setup_core.plugin_version()))
    rules = setup_core.read_text(os.path.join(orgspec.ORGSPEC_DIR, "rules.json"))
    if m.get("rules_sha256") != setup_core.sha256(rules):
        problems.append("The rules file differs from its copy in the project; run init again to preview the differences")
    if m.get("terms_sha256") != setup_core.sha256(setup_core.read_text(os.path.join(orgspec.ORGSPEC_DIR, orgspec.TERMS_FILE))):
        problems.append("The terms file differs from its copy in the project; run init again to preview the differences")
    if m.get("contract_sha256") != setup_core.sha256(setup_core.read_text(os.path.join(orgspec.ORGSPEC_DIR, "contract.json"))):
        problems.append("The contract file differs from its copy in the project; run init again to preview the differences, then space.py feishu --live to check the binding")
    task_path = os.path.join(target, project_paths.HOME, "task.json")
    fresh = None
    if os.path.isfile(task_path) and m.get("files", {}).get(".solo-lab/task.json") not in (None, setup_core.sha256(setup_core.read_text(task_path))):
        problems.append("Changed: .solo-lab/task.json (not what the last init generated). It is generated by init and not edited by hand: to change a setting, copy it to a place outside the project directory, change it there, then run init --task <changed file> --apply; "
                        "when there is a .solo-lab/task.json.new, compare and merge the two. Until it is changed back, the project is not compared with the current plugin")
    else:
        try:      # regenerate from the project's own task and sequences: catches script, template and ID changes
            fresh = setup_core.build_plan(target, task_path, ",".join(m.get("sequences") or []) or None)
        except setup_core.SetupError as e:
            problems.append("Cannot generate the files again with the current plugin to compare: %s" % e)
    if fresh:
        stale = [rel for rel, (content, _, keep) in sorted(fresh.files.items())
                 if not keep and m.get("files", {}).get(rel) != setup_core.sha256(content)]
        risk_reported = ".claude/hooks/lark-risk.json" in stale
        if risk_reported:                                   # follows the lark-cli on this machine, not the plugin
            stale.remove(".claude/hooks/lark-risk.json")
            table = (setup_core.load_json_file(os.path.join(target, ".claude", "hooks", "lark-risk.json")) or {}).get("lark_cli_version")
            problems.append("The lark-cli risk table does not fit the lark-cli of this machine: the table in the project is for %s, this machine has %s; running init again puts the right one in place" % (
                table or "an unknown version", setup_core.installed_lark_version() or "no lark-cli"))
        table = (setup_core.load_json_file(os.path.join(target, ".claude", "hooks", "lark-risk.json")) or {}).get("lark_cli_version")
        installed = setup_core.installed_lark_version()
        if table and installed and installed != table and not risk_reported:
            notes.append("This machine has lark-cli %s, and the risk table of the project is for %s (the table that comes with the plugin). The risk of a new command may be missing: a command not in the table is checked as a write, and when the hook finds nothing wrong it gives no answer, so Claude Code's own permission check decides" % (installed, table))
        if stale:
            problems.append("The current plugin, rules or .solo-lab/feishu/ids.json generate something other than at the initialisation (%d files: %s); run init again to preview the differences" % (
                len(stale), ", ".join(stale[:12]) + (" and more" if len(stale) > 12 else "")))
        # init writes files and takes none away: a role an earlier version had leaves its definition behind
        roles_dir = os.path.join(target, ".claude", "agents")
        gone = sorted(".claude/agents/" + n for n in (os.listdir(roles_dir) if os.path.isdir(roles_dir) else [])
                      if n.endswith(".md") and ".claude/agents/" + n not in fresh.files)
        # ...and so does a sequence that --sequences took away: its roles are in the rules, and not in this project
        rules = orgspec.OrgSpec()
        known = {".claude/agents/%s.md" % name for seq, _, _ in rules.sequences() for name, _ in rules.roles_of(seq)}
        off, old = [g for g in gone if g in known], [g for g in gone if g not in known]
        if off:
            problems.append("These roles belong to teams that are not enabled in this project now (taken out of --sequences): %s; ask the researcher to delete the files" % ", ".join(off))
        if old:
            problems.append("These role definitions were left by an older version, and the current rules have no such roles (since 1.1.0 every team has only the two ranks coordinator and task session, and the role that leads it is called <team>-coordinator): %s; ask the researcher to delete the files" % ", ".join(old))
    for rel, digest in sorted(m.get("files", {}).items()):
        path = os.path.join(target, rel)
        if not os.path.isfile(path):
            problems.append("File missing: %s" % rel)
        elif rel == ".solo-lab/org/phases.md" or rel.startswith((".solo-lab/spec/", ".solo-lab/packages/drafts/")):
            continue            # the researcher's and the project's documents; a draft gets its work item written in
        else:
            try:
                changed = setup_core.sha256(setup_core.read_text(path)) != digest
            except (UnicodeDecodeError, OSError):
                problems.append("Cannot read: %s (not UTF-8?)" % rel)
                continue
            if changed and not (fresh and rel in fresh.files and setup_core.read_text(path) == fresh.files[rel][0]):
                problems.append("Changed: %s (not as it was at the initialisation)" % rel)
    for rel in m.get("pending_new", []):
        if os.path.isfile(os.path.join(target, rel + ".new")):
            problems.append("To be merged: %s.new" % rel)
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
        problems += ["Space structure: %s, %s. %s" % tuple(row) for row in found + space.stale(contract, old, now_)]
    except (setup_core.SetupError, KeyError) as e:
        problems.append("Cannot read the Feishu project space: %s" % e)
    nodes = wiki.get("nodes") or {}

    def lost(key):
        code, out, _ = setup_core.run(["lark-cli", "wiki", "+node-get", "--node-token", (nodes.get(key) or {}).get("node_token") or "", "--as", "user"], 60)
        try:
            doc = json.loads(out) if code == 0 else None
        except ValueError:
            doc = None
        where = ledger_core._find(doc or {}, ("space_id",))
        return not doc or bool(where) and str(where) != str(wiki.get("space_id"))
    keys = spec.node_keys()
    with ThreadPoolExecutor(max_workers=4) as workers:          # independent read-only requests
        bad = [k for k, gone in zip(keys, workers.map(lost, keys)) if gone]
    if bad:
        problems.append("Knowledge base nodes that cannot be read or are not in this knowledge space (%d): %s" % (len(bad), ", ".join(bad[:8]) + (" and more" if len(bad) > 8 else "")))
    return problems, list(notes)


def feishu_layer(target, m, live):
    """(problems, reminders): the binding, the knowledge space and its nodes, the links in .env."""
    seqs = m.get("sequences") or None
    problems = setup_core.feishu_gaps(target, seqs)
    if problems:
        return problems, []
    problems = env_gaps(target)
    lark = (setup_core.load_json_file(os.path.join(target, project_paths.HOME, "feishu", "ids.json")) or {}).get("lark") or {}
    if not (lark.get("todo_tasklist") or {}).get("guid"):      # 1.1.6: without it a researcher to-do stays a line in pool.json
        problems.append("There is no Feishu task list yet: run space.py feishu --target <project directory> --live --apply, which looks for “%s” and makes it when there is none; "
                        "when it cannot be made, the login most likely lacks the permissions to read and write Feishu tasks: see the line “Feishu tasks permission” of check.py precheck" % orgspec.text("task.tasklist", space="<name of the space>"))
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
    """(problems, reminders, what it found) of the scribe's writes. 1.2.0 (problem 65): init registers no project
    task, and this layer says what that registration used to show. The knowledge base: the tenant domain is kept,
    which the knowledge space's link is made of, and the scribe can write there once it built a node with docs.py
    ensure-node (obj_token kept); nodes it found there and only recorded say nothing of writing, so a reminder.
    Whether this account may edit the project space no read-only meegle command tells (1.0.27, 2026-12-17): it may in
    a space init made from the template, as its admin (meegle.created_by_init, written by the binding that found the
    space init had looked for in vain), and in one a work item was registered into from here; a reminder otherwise."""
    gaps = setup_core.scribe_gaps(target, m.get("sequences") or None)
    if gaps:
        return ["The scribe's writes of the initialisation are not finished: %s" % gaps[0]], [], []
    ids = setup_core.load_json_file(os.path.join(target, project_paths.HOME, "feishu", "ids.json")) or {}
    meegle, nodes = ids.get("meegle") or {}, (ids.get("wiki") or {}).get("nodes") or {}
    made = sum(1 for n in nodes.values() if isinstance(n, dict) and n.get("obj_token"))
    link = setup_core.env_values(target)[0]["FEISHU_WIKI_URL"]
    notes = []
    if made:
        found = ["Knowledge base: writable, the scribe made %d nodes with docs.py ensure-node%s; the link of the knowledge space is recorded: %s" % (
            made, " and used %d that were there" % (len(nodes) - made) if len(nodes) > made else "", link)]
    else:
        found = ["Knowledge base: all %d nodes were there before; the link of the knowledge space is recorded: %s" % (len(nodes), link)]
        notes.append("Knowledge base: all nodes were there before, and the scribe has written nothing into it; whether this account can write is seen at the first upload of a document")
    if registered_here(target, meegle):
        found.append("Feishu project space: writable, a work item was registered into this space from this directory")
    elif meegle.get("created_by_init"):
        found.append("Feishu project space: writable, this initialisation made the space from the template")
    else:
        notes.append("Feishu project space: the space bound was there before, and no command tells whether this account can edit in it; that is seen when the first work item is registered")
    return [], notes, found


def in_project(here, cwd):
    """Is a session's working directory the project directory or a directory inside it? A session that
    changed into runs/<team>/ is still in the project (reported as a problem until 1.1.1); one in a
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
    import pool
    rows = setup_core.load_json_file(path)
    if not isinstance(rows, list):
        return ["The file given to --sessions is not a list of sessions: save the result of list_sessions as it is into a JSON file (with include_archived true and limit large enough)"], []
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
        if row.get("title") != "[%s] %s" % (label, pool.called(claim)):
            titled.append(name)
    some = lambda names: ", ".join(names[:8]) + (" and more" if len(names) > 8 else "")
    problems = [text % some(names) for names, text in (
        (gone, "Claimed sessions that are not in the client's list of sessions: %s (the session was deleted, or the list is not complete)"),
        (archived, "Archived sessions that still hold a claim: %s"),
        (elsewhere, "Sessions whose working directory is not in the project directory: %s"),
        (loose, "Sessions that are not in the sidebar section “" + str(label) + "”: %s")) if names]
    notes = [text % some(names) for names, text in (
        (unknown, "Sessions whose section the client has not reported yet, not checked: %s"),
        (pinned, "Pinned sessions: %s (a session of the pool belongs in the section and is not pinned)"),
        (titled, "Sessions whose title is not “[" + str(label) + "] <session name>”: %s")) if names]
    return problems, notes


def session_readback(target, path):
    """(problems, reminders, rows): what each claimed session actually runs, against the pool plan
    and the session that initialised. The file is what get_session and get_usage reported, saved by
    that session: {"self": {model, effort, contextWindow}, "sessions": [{sessionId, model, effort,
    contextWindow}, ...]}; a value it could not read is null."""
    import pool
    data = setup_core.load_json_file(path)
    if not isinstance(data, dict) or not isinstance(data.get("self"), dict) or not isinstance(data.get("sessions"), list):
        return ["The file given to --readback is not a readback table: write it as {\"self\": {...}, \"sessions\": [...]}, each entry with sessionId, model, effort and "
                "contextWindow, and null for what cannot be read; step 8 of the setup skill says how"], [], []
    pl, ok = pool.load(target)
    if not ok:
        return [], [], []                              # pool_health reports the broken claims table
    plan = setup_core.load_json_file(os.path.join(target, ".claude", "solo-lab", "pool-plan.json")) or {}
    entries = list(setup_core.plan_entries(plan))
    planned = {e["name"]: e["model"] for e in entries}
    by_role = {e["role"]: e["model"] for e in list((plan.get("refills") or {}).values()) + entries}      # one opened since, too
    window = lambda r: r.get("contextWindow") if type(r.get("contextWindow")) is int else None
    own, by_id = data["self"], {str(r.get("sessionId")): r for r in data["sessions"] if isinstance(r, dict)}
    names = [e["name"] for e in entries if e["name"] in pl["claims"]] + sorted(set(pl["claims"]) - set(planned))
    models, narrow, efforts, unread = [], [], [], []
    rows = [("this session", "—", own.get("model"), own.get("effort"), window(own))]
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
    some = lambda names: ", ".join(names[:8]) + (" and more" if len(names) > 8 else "")
    problems, notes = [], []
    if models:
        problems.append("Sessions whose model is not of the tier in the opening list: %s. A session cannot have a higher model than the session that opened it, so the session that initialises has to run opus or a higher one; "
                        "switch the models in the app by the readback table. To change a default, copy .solo-lab/task.json to a place outside the project directory, change models there, "
                        "and run init --task <changed file> --apply" % some(models))
    if narrow:
        problems.append("Sessions whose window is smaller than that of this session (%d): %s. Look for autoCompactWindow in the user settings, the project settings and the local project settings, and for the environment variable "
                        "CLAUDE_CODE_AUTO_COMPACT_WINDOW; settings are read only when a session process starts, so after a change ask the researcher to quit the desktop app and open it again" % (window(own), some(narrow)))
    if window(own) is None:
        notes.append("The readback table has no window for this session, so the windows of the sessions were not compared")
    if efforts:
        notes.append("Sessions whose effort differs from that of this session (%s): %s" % (own["effort"], some(efforts)))
    if unread:
        notes.append("Sessions whose model or window was not read: %s (they cannot be read while the session process is not running, is still starting, or is archived; read again after a while, and report at the closing walkthrough what still cannot be read)" % some(unread))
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
        notes.append("Sessions that did not start and are still in the sidebar: %s. At the closing walkthrough ask the researcher once whether to archive them (pool.py failed --target <project directory> lists them)" % (
            ", ".join("%s (%s)" % (r["name"], r["id"]) for r in left)))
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
        print("There is no %s: this directory is not initialised yet." % mpath)
        return 2
    m = json.loads(setup_core.read_text(mpath))
    stale = setup_core.old_layout_keys(target)
    old = setup_core.old_project(target) or (setup_core.not_migrated(stale) if stale else None)
    if old:                                            # of 1.2.x or earlier: the local layer would advise an upgrade
        print("Local setup: 1 problems")
        print("  Problem: " + old)
        print("Check: 1 problems left (Local setup 1). The three layers Feishu, Sessions and Scribe's writes were not checked.")
        return 1
    scribe = scribe_layer(target, m)
    layers = [("Local setup",) + local_layer(target, m), ("Feishu",) + feishu_layer(target, m, live),
              ("Sessions",) + session_layer(target, m, sessions), ("Scribe's writes",) + scribe[:2]]
    said = {"Scribe's writes": scribe[2]}                  # 1.2.0: what the layer found, said before its reminders
    more, extra, rows = session_readback(target, readback) if readback else ([], [], [])
    layers[2] = ("Sessions", layers[2][1] + more, layers[2][2] + extra)
    for name, problems, notes in layers:
        print("%s: %s" % (name, "%d problems" % len(problems) if problems else "ready"))
        for line in said.get(name, ()):
            print("  " + line)
        for n in notes:
            print("  Reminder: " + n)
        for p in problems:
            print("  Problem: " + p)
    if rows:
        print("Readback table:")
        print("| Session | Planned model | Actual model | Effort | Window |")
        print("| --- | --- | --- | --- | --- |")
        for row in rows:
            print("| %s |" % " | ".join("not read" if v is None else str(v) for v in row))
    bad = [(name, len(problems)) for name, problems, _ in layers if problems]
    print("Check: %s%s" % ("%d problems left (%s)" % (sum(n for _, n in bad), ", ".join("%s %d" % x for x in bad)) if bad else "all four layers are ready",
                        "" if live else ". For Feishu only the IDs recorded here were looked at; add --live to read Feishu back"))
    return 1 if bad else 0


def pool_health(target, manifest):
    """(problems, reminders) from the claims and the sessions' status files."""
    import pool
    policy = setup_core.load_json_file(os.path.join(target, ".claude", "hooks", "policy.json")) or {}
    if not policy.get("agents"):
        return ["Cannot read .claude/hooks/policy.json"], []
    if not policy.get("entry_role") or not policy.get("scribe_role"):
        return ["policy.json is still that of an older version: merge the .new files in .claude/hooks/ in a terminal outside Claude first, run init --apply again, then check the session pool"], []
    pl, ok = pool.load(target)
    if not ok:
        return ["Cannot read .claude/state/pool.json: the claims table is broken, and every ledger write will be denied; ask the researcher to look at this file first"], []
    problems, notes = [], []
    plan = setup_core.load_json_file(os.path.join(target, ".claude", "solo-lab", "pool-plan.json")) or {}
    planned = [e["name"] for e in setup_core.plan_entries(plan)]
    held = {}
    for c in pl["claims"].values():
        held.setdefault(c["role"], []).append(c["name"])
    retired = sorted(n for role, names in held.items() if role not in policy["agents"] for n in names)
    if retired:
        # 1.1.8: whom the work goes to is not said: the session of a retired role may be its sequence's coordinator itself
        problems.append("The claims table has roles that the current rules do not have: %s. Have them hand over the work they hold first, "
                        "then ask the researcher to archive these sessions and to run pool.py release <session name> for each" % ", ".join(retired))
    for role in (policy["entry_role"], policy["scribe_role"]):
        if len(held.get(role, [])) > 1:
            problems.append("%s has %d claims (%s), and there can be only one; ask the researcher to pool.py release the extra ones" % (role, len(held[role]), ", ".join(held[role])))
    failed = pool.failed_names(target, pl)              # 1.2.0: opened, did not start, not opened a third time
    missing = sorted(set(planned) - set(pl["claims"]) - set(failed))
    if missing:
        problems.append("The session pool is not complete: nobody has claimed %s (%d/%d claims in all); pool.py open prints the list" % (
            ", ".join(missing[:8]) + (" and more" if len(missing) > 8 else ""), len(set(planned) & set(pl["claims"])), len(planned)))
    if failed:
        problems.append("Sessions that were opened, did not start and are recorded as unable to start: %s. The opening does not open them again and sends them no message: report them at the closing walkthrough exactly as listed here" % ", ".join(
            "%s (%s)" % (n, failed[n].get("reason") or "no reason recorded") for n in sorted(failed)))
    stale = [p["name"] for p in pl["permits"] if pool.card_expired(p, pool.now())]       # 1.1.10: these wait for nobody
    waiting = [p["name"] for p in pl["permits"] if not pool.card_expired(p, pool.now()) and p["name"] not in failed]
    if waiting:
        problems.append("%d pre-registrations have not been promoted: %s. Wait until these sessions claim at their start; for one no longer wanted, ask the researcher to run pool.py release <session name> in this project directory"
                        % (len(waiting), ", ".join(waiting)))
    if stale:
        notes.append("Nobody clicked the start card for %d days or more, so these pre-registrations no longer count: %s. The next write to the session pool clears them; there is nothing to do"
                     % (pool.CARD_DAYS, ", ".join(stale)))
    over = [r for r, names in held.items() if len(names) > pool.role_limit(policy, r)]
    if over:
        problems.append("Roles over their limit: %s" % ", ".join(over))
    rows = pool.session_view(target, policy, pl)
    problems += [r["not_reattached"] for r in rows if r["not_reattached"]]
    at = pool.now()
    gone = [r["name"] for r in rows if r["status"] == "offline" and r["last"] and at - pool.parse_time(r["last"]) > pool.OFFLINE_LONG]
    if gone:
        notes.append("Sessions offline for more than 24 hours: %s" % ", ".join(gone))
    mixed = pool.mixed_modes(rows)
    if mixed:
        problems.append("Sessions whose permission mode is not of the kind most sessions have: %s (messages between bypass and the other modes are held back)" % ", ".join(mixed))
    away = [r["name"] for r in rows if r.get("cwd") and not in_project(os.path.realpath(target), r["cwd"])]
    if away:
        problems.append("Sessions whose working directory is not in the project directory: %s (a session is opened in the project directory, not in a worktree)" % ", ".join(away))
    old = [r["name"] for r in rows if r.get("plugin_version") != manifest.get("plugin_version")]
    if old:
        notes.append("Sessions still on the rules of an older plugin version: %s. They get the new role file at their next start, compaction or clear; when the researcher quits the desktop app and opens it again, they get it on their next turn" % ", ".join(old))
    versions = sorted({r["version"] for r in rows if r.get("version")})
    if len(versions) > 1:
        notes.append("The Claude Code versions in the pool differ (%s); when something behaves differently, run the session pool experiments again" % ", ".join(versions))
    return problems, notes


def env_gaps(target):
    """Problems of the project's .env against .solo-lab/feishu/ids.json; other lines are not looked at."""
    values, missing = setup_core.env_values(target)
    if missing:
        return [".env cannot be written yet: %s" % "; ".join(missing)]
    current = setup_core.read_env(target)
    have = dict(line.strip().split("=", 1) for line in (current or "").split("\n")
                if line.strip().startswith(tuple(values)) and "=" in line)
    if have != values:
        return ["The .env of the project directory does not have the links of the Feishu project space and the knowledge space yet, or they do not match .solo-lab/feishu/ids.json: run setup.py env --target <project directory> --apply"]
    return []


def main(argv=None):
    ap = argparse.ArgumentParser(description="The precheck of an initialisation and the check of its four layers")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("precheck")
    p = sub.add_parser("check")
    p.add_argument("--target", required=True)
    p.add_argument("--live", action="store_true", help="read Feishu back, read only: the structure and the binding, the knowledge base nodes")
    p.add_argument("--sessions", metavar="FILE", help="a JSON file with the result of list_sessions in the client: checks that the sessions are still there, not archived and all in the section of the project")
    p.add_argument("--readback", metavar="FILE",
                   help="a JSON file with the model, effort and window of each session, which this session read back with get_session and get_usage: the model is compared with the opening list, window and effort with this session")
    args = ap.parse_args(argv)
    try:
        setup_core.need_python()
        if args.cmd == "precheck":
            return precheck()
        if args.cmd == "check":
            return check(os.path.abspath(args.target), args.live, args.sessions, args.readback)
    except (setup_core.SetupError, ValueError, OSError) as e:
        print("Error: %s" % e)
        return 2
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
