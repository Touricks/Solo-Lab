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
DEFAULT_MODELS = {"coordinator": "opus", "task": "opus"}        # 1.3.0: the entry too. A pool that needs one more model stops when that one has run out
REQUIRED_SEQUENCES = ("pmo", "quality")
BIN_SCRIPTS = ("orgspec.py", "item_data.py", "ledger_core.py", "ledger.py", "docs.py", "doc_blocks.py", "lessons.py", "workitem.py",
               "route.py", "notify.py", "todo.py", "space.py", "pool.py", "pool_cmd.py", "project_paths.py", "onboarding.py")
HOOK_SCRIPTS = ("guard.py", "audit.py", "instances.py", "inbox.py", "feishu_cmd.py", "dialogs.py")
SHARED_HOOK_SCRIPTS = ("pool.py", "project_paths.py")     # kept in scripts/, copied into the hooks too (pool.py loads the other)
# 1.3.0: the pool opens with the coordinator of each team, the router and the scribe (the researcher, 2026-12-26). A task session is opened
# for the task that needs one: until then the pool opened one for each of three teams, which auto mode kept stopping.
POOL_DEFAULTS = {"max_sessions": 30, "label": ""}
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
    "Bash(python3.12 -I .claude/solo-lab/bin/ledger.py status *)",
    "Bash(python3.12 -I .claude/solo-lab/bin/ledger.py settled *)",
    "Bash(python3.12 -I .claude/solo-lab/bin/ledger.py mql *)",
    "Bash(python3.12 -I .claude/solo-lab/bin/ledger.py took *)",
    "Bash(python3.12 -I .claude/solo-lab/bin/docs.py pull constraints)", "Bash(python3.12 -I .claude/solo-lab/bin/docs.py pull api_docs)",
    "Bash(python3.12 -I .claude/solo-lab/bin/docs.py pull releases)",
    "Bash(python3.12 -I .claude/solo-lab/bin/space.py snapshot *)",
    "Bash(python3.12 -I .claude/solo-lab/bin/space.py bind *)",
    "Bash(python3.12 -I .claude/solo-lab/bin/space.py check *)",
    "Bash(python3.12 -I .claude/solo-lab/bin/space.py show *)",
    "Bash(python3.12 -I .claude/solo-lab/bin/route.py classify *)",
    "Bash(python3.12 -I .claude/solo-lab/bin/orgspec.py show *)",
]
# What no session runs, whatever its role: Claude Code refuses these before a hook is asked, and a hook's
# "allow" does not lift a deny. So nothing a role may run belongs here. Until 1.0.10 the list also denied
# every lark-cli command with --yes, and build_settings denied every high-risk command: the scribe's
# wiki +node-delete, which guard.py let through, was refused all the same. --yes and the high-risk commands
# are guard.py's to judge, by role (check_lark); the two lists have to say the same.
ADMIN_DENY = [
    "Bash(lark-cli auth login *)",
    "Bash(lark-cli auth logout *)", "Bash(lark-cli config *)", "Bash(lark-cli profile *)",
    "Bash(lark-cli update *)", "Bash(meegle auth login *)", "Bash(meegle auth logout *)",
    "Bash(meegle telemetry enable *)", "Bash(meegle telemetry disable *)", "Bash(meegle config set *)",
    "Bash(meegle config init *)", "Bash(meegle preference *)", "Bash(meegle ai-handoff *)",
]


class SetupError(Exception):
    pass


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
            raise SetupError("The template lacks a value: %s" % m.group(1))
        return values[m.group(1)]
    return re.sub(r"\{\{([a-z_]+)\}\}", rep, template)


def dump_json(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2) + "\n"


def yaml_str(value):
    return json.dumps(value, ensure_ascii=False)


def bullets(items, indent=""):
    return "\n".join("%s- %s" % (indent, i) for i in items)


def code_list(items):
    return ", ".join("`%s`" % p for p in items) if items else "None"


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

    The task file holds only what scripts and hooks use: names, editable_paths,
    protected_paths (eval protocol), the Feishu space this project is bound to and the models.
    What the experiment is goes into .solo-lab/spec/spec.md and .solo-lab/spec/eval-protocol.md.
    """
    try:
        raw = json.loads(read_text(path))
    except (OSError, ValueError) as e:
        raise SetupError("Cannot read the task file %s: %s" % (path, e))
    if not isinstance(raw, dict):
        raise SetupError("The task file %s has to be one JSON object" % path)
    return parse_task(raw)


def parse_task(raw):
    """What a task file says, checked and filled in with the defaults. Only this version's keys are read: a task
    file from an older plugin is written again (the researcher, 2026-11-23: no backward compatibility)."""
    for key in ("name", "description"):
        if not isinstance(raw.get(key), str) or not raw[key].strip():
            raise SetupError("In the task file, %s has to be a text that is not empty" % key)
    unknown = sorted(k for k in raw if k not in TASK_KEYS and not k.startswith("_"))
    if unknown:
        raise SetupError("The task file has keys nobody knows: %s; the ones it can have are %s" % (", ".join(unknown), ", ".join(TASK_KEYS)))
    task = {"name": raw["name"], "description": raw["description"]}
    for key in ("editable_paths", "protected_paths"):
        paths = raw.get(key)
        if paths is None:
            paths = []
        if not isinstance(paths, list) or not all(isinstance(p, str) and p for p in paths):
            raise SetupError("In the task file, %s has to be a list of paths" % key)
        clean = []
        for written in paths:
            p = written
            while p.startswith("./"):         # the hook compares paths without ./ and without a trailing /
                p = p[2:]
            if p.endswith("/"):
                p += "**"
            if not p or p.startswith("/") or ".." in p.split("/"):
                raise SetupError("%s has to be written as a relative path inside the project directory: %s" % (key, written))
            clean.append(p)
        task[key] = clean
    feishu = raw.get("feishu")
    if feishu is None:
        feishu = {}
    if not isinstance(feishu, dict) or not all(isinstance(v, str) for v in feishu.values() if v is not None):
        raise SetupError("In the task file, feishu has to be written as {\"meegle_space\": \"...\", ...}, with texts as values")
    if not (feishu.get("meegle_space") or "").strip():
        raise SetupError("The task file has to say which Feishu project space this project uses: put the name of the space, its simple_name or its project_key into feishu.meegle_space. "
                         "After the initialisation, bind that space with space.py feishu --live")
    if feishu.get("template_url") is not None and not re.match(r"https://[^\s/]+/\S+$", feishu["template_url"]):
        raise SetupError("In the task file, feishu.template_url has to be the https link of a Feishu project template")
    task["feishu"] = feishu
    if raw.get("models") is not None and not (
            isinstance(raw["models"], dict) and all(isinstance(v, str) for v in raw["models"].values())):
        raise SetupError("In the task file, models has to be written as {\"<role or rank>\": \"<model name>\"}")
    if raw.get("runtime", "claude") != "claude":
        raise SetupError("This version runs only in the Claude desktop app: delete the line runtime from the task file, or write claude there")
    task["runtime"] = "claude"
    models = dict(DEFAULT_MODELS)
    models.update(raw.get("models") or {})
    task["models"] = models
    if raw.get("mode", "pool") != "pool":
        raise SetupError("In the task file, mode can only be pool (the desktop session pool): there is no CLI mode any more, so delete the line mode or write pool there")
    task["pool"] = load_pool_settings(raw.get("pool"))
    return {k: task[k] for k in TASK_KEYS if k in task}


def load_pool_settings(raw):
    """The pool section of the task file: a cap on all sessions, and the name their titles begin with."""
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise SetupError("In the task file, pool has to be written as {\"max_sessions\": 30}")
    unknown = sorted(k for k in raw if k not in POOL_DEFAULTS and not k.startswith("_"))
    if unknown:
        raise SetupError("In the task file, pool has keys nobody knows: %s; the ones it can have are max_sessions and label" % ", ".join(unknown))
    out = dict(POOL_DEFAULTS)
    out.update({k: v for k, v in raw.items() if not k.startswith("_")})
    cap = out["max_sessions"]
    if not isinstance(cap, int) or isinstance(cap, bool) or not POOL_SESSIONS[0] <= cap <= POOL_SESSIONS[1]:
        raise SetupError("In the task file, pool.max_sessions has to be a whole number from %d to %d" % POOL_SESSIONS)
    label = out["label"]
    if not isinstance(label, str) or len(label.strip()) > 40 or re.search(r"[\[\]\n]", label):
        raise SetupError("In the task file, pool.label has to be a text of at most 40 characters without square brackets: it is the prefix of the session titles and the name of the sidebar section; "
                         "without it, the name of the Feishu project space is used")
    out["label"] = label.strip()
    return out


def pick_sequences(spec, wanted):
    all_ids = [s for s, _, _ in spec.sequences()]
    if not wanted:
        return all_ids
    chosen = [s.strip() for s in wanted.split(",") if s.strip()]
    unknown = [s for s in chosen if s not in all_ids]
    if unknown:
        raise SetupError("There are no such teams: %s; the ones there are: %s" % (", ".join(unknown), ", ".join(all_ids)))
    for s in REQUIRED_SEQUENCES:
        if s not in chosen:
            raise SetupError("The team %s has to be enabled: PMO is the entry, and Quality gives the official score" % s)
    return [s for s in all_ids if s in chosen]


def refuse_other_runtime(target):
    """A directory with the organisation of the Codex adapter (.agent-org/, in the plugin until 1.0.12) is left alone."""
    if os.path.isfile(os.path.join(target, ".agent-org", "manifest.json")):
        raise SetupError("The target directory already has the organisation of another platform. Use a directory of its own, and keep the old binding, packages and receipts before you move over")


def old_layout_keys(target):
    """The files a project's manifest still keeps at the project's root, in the five directories as init made
    them until 1.1.7: init, announce and the check refuse it. [] for a project in the layout of today, and for a
    directory that was never initialised. It reads the plugin's own record, so directories of those names that
    are the user's count for nothing."""
    m = load_json_file(os.path.join(project_paths.runtime_dir(target), "manifest.json"))
    keys = list(m.get("files") or {}) + list(m.get("pending_new") or []) if isinstance(m, dict) else []
    return sorted({k for k in keys if isinstance(k, str) and "/" in k and k.split("/", 1)[0] in project_paths.TOPS})


def not_migrated(keys):
    """What the scripts say of a project in the layout until 1.1.7. An init that went on made a second, empty set of
    files inside the hidden directory and wrote the old keys out of the manifest: the binding was not read any more."""
    return ("This project has the layout of Solo-Lab 1.1.7 and earlier: its manifest lists %d files under %s at the project root. "
            "This version keeps them in %s/ and cannot use this project, so nothing was written. Initialise a new project in an "
            "empty directory instead: setup.py init --target <empty directory> --task <task file>" % (
                len(keys), ", ".join("%s/" % t for t in project_paths.TOPS), project_paths.HOME))


def old_project(target):
    """space.OLD_PROJECT when the project in target is bound for an older contract (one of 1.2.x or earlier), else None.
    The binding is read where the layout keeps it: a project of the layout until 1.1.7 has it at its root, and every
    such project that was bound was bound for contract 3 or before. So init, announce, env and the check ask this
    before the layout. A file that cannot be read is no binding here: what reads it next says so."""
    rel = os.path.join(project_paths.HOME, "feishu", "ids.json")
    if old_layout_keys(target):                        # until 1.1.7: the same path without HOME in front
        rel = os.path.relpath(rel, project_paths.HOME)
    ids = ledger_core.load_json(os.path.join(target, rel), {})
    return space.old_binding(ids if isinstance(ids, dict) else {}, orgspec.Contract(orgspec.OrgSpec()))


def load_ids(target):
    path = os.path.join(target, project_paths.HOME, "feishu", "ids.json")
    if not os.path.isfile(path):
        return {}
    try:
        ids = json.loads(read_text(path))
    except ValueError:
        raise SetupError("%s is not valid JSON" % path)
    if not isinstance(ids, dict) or any(not isinstance(ids.get(k), (dict, type(None))) for k in ("meegle", "wiki", "lark")):
        raise SetupError("The structure of %s is wrong: it has to be an object, with meegle, wiki and lark each an object" % path)
    return ids


# --------------------------------------------------------------- roles
ENTRY, ROUTER, SCRIBE = orgspec.ENTRY, orgspec.ROUTER, orgspec.SCRIBE
LEAD = orgspec.LEAD


def agent_name(seq, rank):
    """<seq>-coordinator for a sequence's lead, <seq>-task for its members; the PMO's task session here is the scribe, and its router,
    a task session too, is named where it is meant (spec.roles_of lists all three)."""
    return orgspec.OrgSpec.role_name(seq, rank)


def tag_of(abbrev, rank, fixed=None):
    """[Alg-coordinator], [Alg-task]; the PMO's two fixed members go by their names: [PMO-router], [PMO-ledger]."""
    word = (fixed or "").rsplit("-", 1)[-1]
    return "[%s-%s]" % (abbrev, word) if word in pool_state.FIXED_WORDS else "[%s-%s]" % (abbrev, pool_state.RANK_WORDS[rank])


# every coordinator's text, the entry's included: CLAUDE.md says where the rules of the project are, this who writes them there
CONSTRAINTS_RULE = ("A rule for the whole project goes into “Constraints”. To propose one, ask the researcher first; once they agree, write it there with their words or the link of the decision: "
                    "take the page with `docs.py pull constraints`, then run `docs.py revise constraints <draft> --apply`.")
# said in the role texts and in CLAUDE.md
TASK_FILES = "The documents of a general task are drafted in `tasks/<work item ID>/`; what it makes outside a code repository goes into `deliverables/<work item ID>/`."


def write_paths(name, seq, rank, task):
    if seq == "pmo":
        return {ENTRY: [".solo-lab/packages/**", ".solo-lab/inbox/**"], ROUTER: [".solo-lab/packages/drafts/pmo/**"],
                SCRIBE: [".solo-lab/packages/**", ".solo-lab/feishu/**"]}[name]
    paths = [".solo-lab/packages/drafts/%s/**" % seq, "tasks/**", "deliverables/**"]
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
            # a lead has one name, as the PMO's fixed members have: Alg-coordinator. A task session has a seat, and a work name after its task.
            only = fixed.get(name) or ("%s-coordinator" % abbrev if rank == LEAD else None)
            pol = {"tag": tag_of(abbrev, rank, fixed.get(name)), "abbrev": abbrev, "rank": rank, "sequence": seq,
                   "sequence_cn": spec.term("seq", seq),
                   "limit": limits[name] if name in limits else limits[pool_state.RANK_WORDS[rank]], "fixed_session": only,
                   "session_pattern": only or "%s-<work item ID>" % abbrev, "spawn": spec.dispatch_targets(name, seq, rank, seqs),
                   "write_paths": write_paths(name, seq, rank, task), "lark_write": [],
                   "meegle_write": [], "ledger_write": False}     # 1.1.0: a comment on a work item is the scribe's too
            if name == "pmo-scribe":
                pol.update(meegle_write=SCRIBE_MEEGLE, ledger_write=True)
            elif name == "pmo-coordinator":
                pol["lark_write"] = ["im +messages-send", "im +messages-reply"]
            agents[name] = pol
    leads = [agent_name(s, LEAD) for s in seqs]
    infra = [role for role, _ in spec.roles_of("infra")] if "infra" in seqs else []
    # Hard: what the rules and the claims depend on. The researcher changes these through init.
    owned = {".claude/hooks/**": [], ".claude/settings.json": [], ".claude/settings.local.json": [],
             ".claude/state/**": [], ".claude/agents/**": [], ".claude/solo-lab/**": [], ".solo-lab/task.json": [],
             ".claude/**": infra}
    # Soft: who drafts which document, a reminder and no prompt. The settings asked the researcher before each edit of
    # .solo-lab/org/ and .solo-lab/spec/ until 1.3.3: one change of wording stopped a team for 23 minutes (2026-12-29).
    soft_owned = {".claude/agent-memory/**": leads, ".solo-lab/org/**": [],
                  ".solo-lab/spec/spec.md": ["alg-coordinator"] if "alg" in seqs else [],
                  ".solo-lab/spec/requirements.md": ["product-coordinator"] if "product" in seqs else [],
                  ".solo-lab/spec/eval-protocol.md": ["quality-coordinator"]}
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
        "h_paths": list(task["protected_paths"]),         # the read-only paths of the eval protocol
        "x_paths": list(task["editable_paths"]),          # the paths that may be changed
        "h_writers": [role for role, _ in spec.roles_of("quality")],
        "x_writers": [role for role, _ in spec.roles_of("rnd")] if "rnd" in seqs else [],
        "owned_paths": owned,
        "soft_owned": soft_owned,
        "hard_limits": [entry["scribe"]],
        "identity": {"user_domains": ["docs", "wiki", "drive", "markdown", "base", "sheets"],
                     "bot_commands": ["im +messages-send", "im +messages-reply", "event consume"]},
        "dispatch": {k: v for k, v in rules["dispatch"].items() if k != "note"},
        "msg": spec.message_names(),
        "said": spec.terms["said"],                       # what the researcher types, for the hooks to read
        "to_entry": spec.to_entry()["why"],               # what a message to the entry is for: the words of its line `Why:`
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
                                         "route.py audit", "route.py cross", "notify.py send", "notify.py handoff", "notify.py focus")]
SCRIBE_ALLOW = ["Bash(python3.12 -I .claude/solo-lab/bin/%s.py %s *)" % (script, w) for script, words in (
    ("workitem", ("register", "reply", "confirm", "send-back", "deprecate", "overturn", "rollback", "forward", "update", "comment", "archive")),
    ("docs", ("upload", "attach", "page", "revise", "status-block", "append", "relink", "ensure-node", "brief", "lesson",
              "pull"))) for w in words]
POOL_HOOK_EVENTS = ("Stop", "StopFailure", "Notification", "PermissionRequest", "PermissionDenied", "PostCompact")
# The desktop app's terminal panel tool runs shell commands outside the Bash tool. A matcher with
# regex characters is an unanchored regex, so it gets its own anchored group.
TERMINAL_TOOL = "^mcp__.+__run_in_terminal$"
# The desktop app's end-of-turn tool (an MCP tool whose name ends in __wrap_up) can draw a question
# box for the researcher; guard.py takes the question out in a turn another session woke.
WRAPUP_TOOL = "^mcp__.+__wrap_up$"
# The two tools that send another session a message: Claude Code's own, and the desktop app's. guard.py stops what is not for the entry.
MESSAGE_TOOL = "^(SendMessage|mcp__.+__send_message)$"


def hook_python():
    """The interpreter a hook command names. A hook runs in the environment the desktop app gives it, and
    whether python3.12 is on that PATH is the app's doing: so the full path found now is written out. The
    bare name stays when it cannot be found (init stops on that before anything is written)."""
    found = shutil.which(PYTHON)
    return shlex.quote(found) if found else PYTHON


def plugin_command(script, *args):
    """A command of the plugin's own script, as a session can copy and run it."""
    return shlex.join([PYTHON, "-I", os.path.join(HERE, script)] + list(args))


def has_plugin_hooks(target):
    """Does the project's .claude/settings.json run a hook of the plugin? False when there is no such file, or
    none the app can read."""
    try:
        data = load_json_file(os.path.join(target, ".claude", "settings.json"))
    except (SetupError, OSError, UnicodeDecodeError):
        return False
    hooks = data.get("hooks") if isinstance(data, dict) else None
    if not isinstance(hooks, dict):
        return False
    mine = tuple("/.claude/hooks/%s" % s for s in HOOK_SCRIPTS)
    return any(isinstance(h, dict) and any(m in str(h.get("command") or "") for m in mine)
               for entries in hooks.values() if isinstance(entries, list)
               for e in entries if isinstance(e, dict) and isinstance(e.get("hooks"), list) for h in e["hooks"])


def build_settings(task, risk, policy):
    high = sorted(k for k, v in risk.get("commands", {}).items() if v == "high-risk-write")
    deny = ADMIN_DENY + ["Bash(lark-cli %s *)" % k for k in high if k != "update"]
    ask = ["Edit(/.claude/settings.json)", "Edit(/.claude/settings.local.json)", "Edit(/.claude/hooks/**)",
           "Edit(/.claude/agents/**)", "Edit(/.claude/solo-lab/**)", "Edit(/.claude/state/**)"]
    ask += ["Edit(/%s)" % p for p in task["protected_paths"]]
    allow = list(READ_ALLOW)

    def hook(script):
        return [{"type": "command", "timeout": 30,
                 "command": "%s -I -B \"$CLAUDE_PROJECT_DIR/.claude/hooks/%s\"" % (hook_python(), script)}]
    hooks = {
        "PreToolUse": [{"matcher": "Bash|Monitor|Edit|Write|NotebookEdit|Agent|Task|AskUserQuestion",
                        "hooks": hook("guard.py")},
                       {"matcher": TERMINAL_TOOL, "hooks": hook("guard.py")},
                       {"matcher": WRAPUP_TOOL, "hooks": hook("guard.py")},
                       {"matcher": MESSAGE_TOOL, "hooks": hook("guard.py")}],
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
                return table, "Risk table: the one in the project, for lark-cli %s, is kept" % installed
        except ValueError:
            pass
    note = "Risk table: the static table that comes with the plugin (lark-cli %s)" % static.get("lark_cli_version")
    if installed and installed != static.get("lark_cli_version"):
        note += "; this machine has %s, so the risk of a new command may be missing: a command not in the table is checked as a write, and when the hook finds nothing wrong it gives no answer, so Claude Code's own permission check decides" % installed
    return static, note


# -------------------------------------------------------------- render
def naming_lines(spec):
    n = spec.rules["naming"]
    entry, router, scribe = (n["fixed_sessions"][k] for k in (ENTRY, ROUTER, SCRIBE))
    name, answer = (orgspec.text("title.package", package=pkg, author="<session name of the author>", task=task)
                    for pkg, task in (("<package name>", "<task name>"), ("<name of the package that answers>", "<the same task name>")))
    main_doc = orgspec.text("title.with_item", id="<work item ID>", title=name)
    return [
        "A session has one name everywhere: in the sidebar, in messages, in documents and on Feishu. The coordinator of a team is `%s`. A task session is called after its task, `%s`: the short name is given once, when the task is registered, and every team that works on the task takes it. "
        "The entry is `%s`, the router `%s`, the scribe `%s`. A name like `Alg-01` is the seat of a task session in the claims of this machine: write it nowhere else, and say to the researcher what the session is called in the sidebar." % (n["session"], n["session_task"], entry, router, scribe),
        "The tag of a session is its name in brackets, `%s`; comments on Feishu and entries in “Activity log” begin with it." % n["tag"],
        "A work item is named `%s`; the title of its main document is `%s`; an answer that hangs under it is titled `%s`." % (name, main_doc, answer),
        "A draft goes to `%s`, with product, alg, rnd, infra, quality, pmo or comms for the team." % n["draft"],
        "A date field takes noon UTC of the day meant. In the workitem commands of meegle the type of a work item is its api_name; a table name in MQL takes the type_key or the present name of the type, not the api_name. The ledger scripts see to this; mind it when you write a command by hand.",
    ]


def describe_writes(pol):
    parts = []
    if pol["ledger_write"]:
        parts.append("all write commands of `workitem.py` and `docs.py`")
    parts += ["`lark-cli %s`" % k for k in pol["lark_write"]]
    parts += ["`meegle %s`" % k for k in pol["meegle_write"]]
    return ", ".join(parts) or "none"


def tools_for(seq, pol):
    tools = ["Read", "Grep", "Glob", "Bash", "Skill", "Write", "Edit"]
    if seq in ("product", "alg"):
        tools += ["WebSearch", "WebFetch"]
    if pol["spawn"] or seq != "pmo":        # a task session hands work to no session, and may run subagents for its own
        tools.append("Agent")
    return tools


SPEC_DOC_NAMES = {".solo-lab/spec/spec.md": "the experiment spec", ".solo-lab/spec/eval-protocol.md": "the eval protocol", ".solo-lab/spec/requirements.md": "the requirements doc"}


def msg_head(spec, kind, item="<work item ID>", sender="<your session name>", receiver="<name of the receiving session>"):
    word = spec.term("msg", kind)
    return "【%s%s】%s → %s" % (word, " #%s" % item if item else "", sender, receiver)


STATUS_CMD = pool_state.STATUS_CMD % "<project task ID>"     # the command the hook names after a compaction, too


def after_compaction(upper="the level above", entry=False):
    """What every role does once its context was compacted (the researcher, 2026-11-16): a session then
    remembers the work items it holds, not where they sit in their project task, so it reads the task's
    Status block before it goes on. upper: whom it tells when the Status block and the package in hand disagree. The entry
    keeps the Status block of every project task that is not archived, so it reads those too."""
    whose = ("the project tasks that are not archived (`ledger.py query tasks`), and those your work items belong to" if entry else "the project tasks your work items belong to")
    nothing = "When there is no project task to read" if entry else "When you hold no work item"
    return ("After a compaction, before you go on, read the status block of the project task: find %s (when what you hold is a project task, read its own; "
            "for anything else see the field “Source task” in `ledger.py get <work item ID>`), run `%s`, and go on once you have read it. "
            "Where the experiment conditions that are fixed, or what is paused, say something else in the status block than in the package you hold, the status block and the ledger hold: tell %s. "
            "%s, or no project task is to be found, say “skipped” and go on; when `ledger.py status` cannot read it, say why and go on, and do not get stuck." % (
                whose, STATUS_CMD, upper, nothing))


def common_role_lines(name, pol, task, policy):
    """The lines both ranks of a sequence keep. The read commands are in neither CLAUDE.md nor the hook, so one line
    names them (1.1.8). The read-only paths are in CLAUDE.md and the hook refuses edits there; only the quality
    sequence, which may change them with the researcher's consent, is told about them here."""
    lines = ["- Read documents with `lark-cli docs +fetch --as user`, the ledger with `ledger.py get/query/status`, and what was settled before with `ledger.py settled`: do not say it from memory."]
    docs = [p for p, owners in sorted(policy["soft_owned"].items()) if name in owners and p in SPEC_DOC_NAMES]
    writable = code_list(pol["write_paths"]) + (", and %s, which you draft (the researcher is asked before it is written)" % code_list(docs) if docs else "")
    lines.append("- By the rules you write local files only here: %s%s." % (
        writable, "; a change to the read-only paths of the eval protocol (%s) needs the researcher to confirm it" % code_list(task["protected_paths"]) if name in policy["h_writers"] else ""))
    lines.append("- " + TASK_FILES)
    for doc in docs:
        how = "" if doc == ".solo-lab/spec/requirements.md" else ", by the skill `solo-lab:spec`"
        lines.append("- You draft %s, `%s`%s." % (SPEC_DOC_NAMES[doc], doc, how))
    return lines


def direct_lines(spec, seq, rank, notice):
    """How a session of a sequence takes work (1.3.0): by which skills, what it does with work that is not its own, what it runs
    when the researcher comes straight to it, and that it may use subagents. The skills come from the lines of rules.json."""
    skills = list(dict.fromkeys(skill for line in spec.lines([agent_name(seq, LEAD)]) for skill in line["skills"]))
    settled = ("What you settle with them goes into a decision package, with `channel` as `researcher`" if rank == LEAD else "What you settle with them goes into your delivery doc")
    return ["- Work of your line is done by %s. When the researcher brings some, begin, and do not ask which skill to use." % " and ".join(
                filter(None, [", ".join("`solo-lab:%s`" % skill for skill in skills[:-1]), "`solo-lab:%s`" % skills[-1]])),
            "- Work of another line: say whose it is by the table in `CLAUDE.md`, and hand it over with `notify.py handoff`. When the researcher says to stay, or names a skill, do it here. "
            "When they say that the other session should do it and that they will not go there, hand it over, then send that session a 【%s】 which asks it to begin." % notice,
            "- The researcher may come straight to you, which is the usual way. When you begin on what they bring, run once `python3.12 -I .claude/solo-lab/bin/notify.py focus open --topic '<one sentence>' [--work-item <ID>]`. "
            "It tells the router%s. Then go by what it prints. When they come to go on with something you know nothing of, read the newest `handoff-*-<your session name>.md` under `.solo-lab/packages/drafts/` first. %s: what is not in the ledger does not count." % (
                "" if rank == LEAD else " and your coordinator", settled),
            "- You may run subagents for work of your own.%s" % ("" if rank == LEAD else " You pass it on to no other session.")]


def sequence_lines(spec, seq, rank):
    """What only one sequence keeps to and its focus does not say (1.1.8: quality's rules are its focus word for word).
    Quality-coordinator hears what to look at in an experiment spec, which no script does (1.3.0).
    Comms (1.1.8): the one place that says the researcher hands the material over himself; its coordinator is
    also told that it opens a general task for what the entry hands over (1.3.0), and where the Advisor cross-reference is written up."""
    if seq == "quality" and rank == LEAD:
        return ["- When you are asked to check the criteria of an experiment, read its success criteria, the estimate of the variance and the source of each number in one go, and say before “Sign off” which of them do not fit. No script looks at these."]
    if seq != "comms":
        return []
    material = ("- %sBefore any piece of material goes out the researcher signs it (by a decision package), and passes it on themselves. "
                "The readers do not use Feishu: give them no rights there.")
    own = spec.sequence(seq)["on_demand"]["title"]
    if rank != LEAD:
        return ["- Before you write a plan or material, read the section “%s” of your role file." % own, material % "Material is written as the delivery and goes into the knowledge base with `docs.py upload`, which you run yourself. "]
    return ["- Before you write any material, read the section “%s” of your role file." % own,
            "- A weekly report, or other material for outside that draws on several tasks, is a general task which you open yourself. The researcher comes to you with it, or the entry hands it over. "
            "When a notice says that they will not come, write the one-pager, have it registered and go on: the note of “Interview” is what they said, word for word from the handoff, and what you would ask them goes into the open questions.",
            material % ("The material of a general task is handed in as its delivery doc, with `docs.py attach <ID> delivery_link`. "),
            "- %s: with 【%s】 the router hands you the words of the advisor as the entry noted them, without a work item ID. Write one for each letter; it sets out facts alone. "
            "How to look things up, how to write it, where it hangs, how to hand it in, and what comes first when you have material in hand: read the section “%s” of your role file first." % (spec.term("msg", "crossref"), spec.term("msg", "crossref"), ADVISOR)]


def sequence_sections(spec, seq, rank):
    """[(title, lines)]: the on-demand sections only one sequence's role has (1.1.8). Comms-coordinator writes an Advisor cross-reference for
    every letter of the advisor's: how is read when one is due, not in every turn. 1.2.0: the advisor's words are no
    work item; the crossref hangs under the project task it bears on most, or waits until one is registered."""
    own = spec.sequence(seq)["on_demand"]
    sections = [(own["title"], [own["text"]])] if own else []
    if seq != "comms" or rank != LEAD:
        return sections
    report, crossref = spec.term("msg", "report"), spec.term("msg", "crossref")
    return sections + [(ADVISOR, [
        "- First read the file with the words that the router handed you, then look up the work items concerned with `ledger.py settled`, `ledger.py query` and `ledger.py status`; "
        "earlier cross-references, and the promises to the advisor in them, are among the working notes `ledger.py get <project task ID>` lists, with “%s” in the title. "
        "Write it by `.claude/solo-lab/templates/advisor-crossref.md` into `.solo-lab/packages/drafts/comms/`. "
        "Run `docs.py page <project task ID> <file> --note '%s' --apply`: it goes into “Working notes” of the project task it bears on most. "
        "Then send the router a 【%s】: the link on the first line, and below it, in three lines at most, how many points you found, how many conflicts and gaps, and how many new promises." % (crossref, crossref, report),
        "- While the space has no project task, the cross-reference stays on this machine: write “none yet, kept locally” on the line “Project task”, and the path of the file on the first line of the 【%s】, saying that it does not hang anywhere yet. "
        "Once the first project task is registered the router reminds you: put that task on the line, hang it there, and tell the router the link." % report,
        "- A cross-reference only sets out facts: do not judge the opinions of the advisor, do not mention experiment design, do not say which team should get it, do not change the ledger, do not register promises. What does not match the ledger, or has no source there, goes into “Conflicts and gaps”; do not report it anywhere else. "
        "Once it is handed in, write no second one; when a link or a state in it is wrong, correct it in place as version 2. When the entry or Product come back later with a new question, tell them in one sentence to look it up themselves, and do not do it for them. You write it yourself and give it to no task session.",
        "- When words of the advisor come from the router while you are writing material, finish this turn, then write the cross-reference first, hand it in, and go on with the material. When the material only lacks the signature of the researcher, hand in the decision package first.",
    ])]


def agent_mechanics(spec, seq, rank, name, pol, task, policy):
    scribe = policy["agents"]["pmo-scribe"]["fixed_session"]
    router = policy["agents"]["pmo-router"]["fixed_session"]
    reg, receipt = spec.term("msg", "register_request"), spec.term("msg", "register_receipt")
    notice, resume, report = spec.term("msg", "notice"), spec.term("msg", "resume"), spec.term("msg", "report")
    zero, plan = agent_name(seq, 0), spec.sequence(seq)["plan"]
    # the on-demand part (pool.ON_DEMAND): read from the file when the session is about to do the thing, not injected.
    # 1.1.8: what to do after a compaction is one of them; the hook's line after a compaction names the section.
    delegate, decide, cross, step = [], [], [], []
    compact = ["- " + after_compaction("the router" if rank == LEAD else "the session that assigned you the work")]
    # 1.1.8: the session name, tag and header rule are in the hook's first line, the reminder line and CLAUDE.md
    lines = [
        "- When you begin, take work over or draft for another session: read the package you were given first, then “%s” of the main document with `python3.12 -I .claude/solo-lab/bin/ledger.py get <work item ID>`. Do not keep track of the state from the conversation or from messages." % orgspec.STATUS,
        "- Write packages by the skill `solo-lab:packages`. A draft is two files in `.solo-lab/packages/drafts/%s/`: the text in `<draft>.md`, what the scripts need in `<draft>.json` beside it. "
        "The scripts write the opening of the document and count the versions." % seq,
    ]
    # 1.1.0: whoever delivers uploads its own delivery (docs.py upload), and the upload prints the next step: the
    # scribe fills the request's delivery package field and confirms “Do the work”. 1.2.0: what a task session answers is a work item too.
    # 1.1.8: that a cross-sequence delivery goes straight to the coordinator that sent the request, and what the receipt
    # holds, are in CLAUDE.md
    lines.append("- To deliver: write the delivery, upload it yourself with `%sdocs.py upload <path of the delivery> --apply`, and send the scribe a 【%s】 as the output says; once you have the 【%s】, send a 【%s #<work item ID>】 to whoever assigned the work. "
                 "The receipt goes into the last sentence of the turn." % (BIN, reg, receipt, report))
    overlap = "work that changes files which another session is changing waits for that session"
    if rank == LEAD:
        # 1.1.0: a sequence has no middle rank. What goes to a task session is a hand-down request: the task session hands in a plan first and the
        # coordinator confirms it (the first step of a same-team request). 1.2.0: the only relation of a same-team request, and a work item.
        # The researcher, 2026-12-28: a coordinator that did the work itself read “stop” only when the work was done, 7 minutes
        # later. What another session sends arrives between turns.
        lines.append("- Give away before you begin: writing code, runs for numbers, deliverables, reading 3 or more outside sources, waiting for a job. "
                     "Read the section “%s” first, then end your turn: messages reach you only between turns." % DELEGATE)
        # 1.1.8: the core names the package for the task session (output); what goes into it is read when the package is written.
        # rules.json keeps the two parts apart (core, detail): nothing here depends on where a sentence ends.
        member = spec.sequence(seq)["ranks"][LEAD]["to_member"]
        if member:
            delegate.append("- In a request package for a task session: %s." % member["detail"].rstrip("."))
        # The researcher, 2026-12-31: what is made is made where they can see it. A coordinator had written a whole program itself, with the rule of
        # 12-28 in front of it, and the subagents that rule named are hard for them to see.
        delegate.append("- Making work goes to a task session of your team, where the researcher can see it: writing code, running an experiment or a script for its numbers, making a deliverable. You make none of it yourself; a count or a check of a few lines you do. "
                        "Run `python3.12 -I .claude/solo-lab/bin/pool.py show --place %s` each time, with `--item <work item ID>` when it goes on with one, and do what it prints: it names a free task session, a new one, a start card, or a subagent when a session cannot be opened." % zero)
        delegate.append("- Checks by somebody who wrote none of it, first readings and searches go to a subagent in the background (Agent tool, `general-purpose`). Say in this window in one line what you sent off, and in one line what came back.")
        delegate.append("- You have as many tasks under way as you have sessions and subagents for. A new task is an addition: it stops nothing, unless the researcher says to stop or to replace the other. Only %s, first come, first served, unless they name an order." % overlap)
        # The researcher, 2026-12-31: the middle rank cut on 11-21 had become a messenger, and this one must not. So it is told what it adds.
        delegate.append("- You are no messenger. A message goes through you only when you add something to it: how the work is split, what counts as done, which of two jobs comes first, or whether a result passes. "
                        "What a task session asks about the method, a parameter, the order or a tool you answer yourself in that turn, from the spec and what the researcher said, and ask nobody. Note what you settled under `made` of your next delivery; when none is due, in one line in this window. "
                        "A result you pass on as its link with your verdict: what you checked, and whether it passes.")
        delegate.append("- Work that a subagent has begun because opening a session failed stays with it to its end. Write in this window what you handed out, why it has no session of its own, and how it stands when that changes.")
        delegate.append("- What whoever does the work gets: the goal with the researcher's words, the acceptance criteria, the files it may change, where the result goes, and what is left alone. Once it is started, end your turn at once with one line on what is running: a decision package, a check or anything else that comes to mind waits for its report, since until your turn ends you read no message. "
                        "When it hands back, hold the result against the criteria yourself. Say what you checked and whether it passes, and give the link of the result instead of writing it again. When it fails them, tell the same one what to change. You upload and have things registered.")
        delegate.append("- When the researcher says to stop work or to replace it, stop it at once, with TaskStop for a subagent and `stop_session` for a task session that you opened, then hand out the new work. For anything else let it come to its end.")
        delegate.append("- When you are in the middle of work that turns out long (after 5 minutes the hook says so once): what is done within 5 minutes more you finish. Otherwise go on to the next break, such as a script that has run or a section that is written, and give the rest away with five things: "
                        "the goal and the researcher's words; what is done, with the evidence; where the files are; the next step; what is dropped.")
        delegate.append("- Three examples. “Has anybody made a benchmark for this?”: a subagent reads the papers, and you check the numbers you pass on in the source. “Measure a baseline on one film first”: you choose the film, the measure and the threshold, a task session runs it. "
                        "“Leave that, measure the baseline first”: stop the session that builds, then give out the measuring. “Measure the baseline too”: the session that builds goes on, and another one measures. A question on what your own spec says you answer at once.")
        delegate.append("- To hand over “Build” of a general task, send `%s: <links of the code spec, the implementation plan and the task list>`. "
                        "There is no request package and no plan to confirm: the task session starts at the row “Build” of `.claude/solo-lab/general-task.md`. "
                        "It sends you the summary of each group with 【%s #ID】, and the delivery doc with 【%s #ID】. You are still the one who accepts the step: you tell the researcher and the router, and ask the scribe to confirm it." % (
                            msg_head(spec, "assign", item="<project task ID>", receiver="%s-<short name of the task>" % pol["abbrev"]), notice, report))
        delegate.append("- Work inside the team goes to a task session with an assigned request package: it has a work item, the task session that takes it on hands in a plan first, starts once you have agreed to it, and then judges for itself within the plan.")
        # 1.1.1: which task session takes it. The coordinator reads the pool table itself: no session relays what the task sessions are doing.
        delegate.append("- Which task session gets it is what `pool.py show --place` names. One takes one task after another, and its name goes with the task. `pool.py show --role %s` lists what each has in hand. "
                     "When the new work touches the files that a task session is changing, it waits for that one, and no new one is opened." % zero)
        delegate.append("- To assign it to a task session (a subagent works without package and work item, so ask `--place` first): write the request package, upload it yourself with `%sdocs.py upload <path of the draft> --apply`, then send `%s` a 【%s】 with the path of the draft. "
                     "Once you have the 【%s #ID】, run `docs.py relink <ID> --apply` first, which writes the work item ID into the document, then ask `python3.12 -I .claude/solo-lab/bin/pool.py show --place %s` who gets it, "
                     "and send it the message that the receipt has: `%s: <package name> <package path>`. When none is free any more by then, the work item waits at “%s” until one is." % (
                         BIN, scribe, reg, receipt, zero, msg_head(spec, "assign", receiver="%s-<short name of the task>" % pol["abbrev"]), spec.term("state", "queued")))
        delegate.append("- To agree on a plan: the task session that took it on hands you the plan with 【%s #ID】. Hold it against the goal and the acceptance criteria of the request, and look at two things: whether this way can meet the criteria, and whether the resources are enough. "
                     "What a plan of your team is: %s. When it will do, send `%s` a 【%s】 that says “Confirm the step: #<ID>, by <your session name>, required fields: plan_link=@<plan file>”, and once you have the 【%s】 send that task session a 【%s #ID】 to begin. "
                     "When it has to change, tell it what with 【%s #ID】 and do not confirm the step. After that, whatever changes the goal or the acceptance criteria, goes over the resource limit or goes beyond the plan makes it stop and come to you: "
                     "when you agree, it hands in the next version of the plan, and you ask the scribe to put that into the field “Work plan” (action “Change a field”, with plan_link=@<new plan file> and one sentence on what changed, which the scribe records as a comment)." % (
                         notice, plan, scribe, reg, receipt, resume, resume))
        shared = {"rnd": "the main line of the code: in which order changes go in, and what holds when two of them meet", "quality": "the standards of acceptance: one measure for every task, set before the code is there, and never by whoever writes it",
                  "infra": "the environment and the computing: who uses which machine, and who waits"}.get(seq)
        if shared:                                       # the researcher, 12-26: why these teams have a coordinator beside the sessions of a task
            delegate.insert(0, "- A task session answers for one task. You answer for what the tasks have in common, %s." % shared)
        delegate.append("- To accept a work item (an assigned request, a cross-team request): when the 【%s】 comes, hold the delivery against the acceptance criteria of the request; its link is in the field “Delivery doc” of `ledger.py get <request ID>`. When it passes, send `%s` a 【%s】 with the actions “Confirm the step” and “Archive”: "
                     "write “Confirm the step: #<request ID>, by <your session name>”, and your verdict in one sentence as “note: <verdict>”, which the scribe records as a comment. "
                     "When it does not pass, the action is “Roll back”: write “Roll back: #<request ID> to Do the work, reason: <one sentence>”, "
                     "and once you have the 【%s】 send a 【%s】 to the one that took the request on, saying what to change. For a cross-team request you raised, the coordinator that took it on sends the 【%s】 straight to you: accept it the same way, and tell it directly what to change." % (
                         report, scribe, reg, receipt, resume, report))
        delegate.append("- Limit and refill: your team has at most %d task sessions. "
                     "`pool.py refill %s --for %s-<short name of the task>` prints the row to open and how. When the researcher began this turn in this window, open it at once. Otherwise put up its start card, start the wait for it in the background as the output says, and end your turn. "
                     "When nobody clicks, the wait wakes you after 30 minutes: withdraw the card first, and only when the app says it is withdrawn give the work to a subagent. When the app answers “Nothing was proposed” or refuses to open the session, a subagent gets it at once." % (spec.rules["limits"]["task"], zero, pol["abbrev"]))
    else:
        # 1.1.8: the plan template says what to write, how to upload it and whom to hand it to; the core keeps when to start
        lines.append("- For an assigned request the plan comes first: write it by `.claude/solo-lab/templates/plan.md` (what a plan of your team has to say is the first item of “What you produce” above). The template says how to upload it and hand it to whoever assigned the work. "
                     "Start only when the 【%s #ID】 comes. When the goal, the acceptance criteria or the resource limit has to change later, or something goes beyond the plan, stop first and tell whoever assigned the work with 【%s #ID】. "
                     "The plan is for a request of your coordinator alone. An 【%s #<project task ID>】 for “Build” needs none: start at that row of `.claude/solo-lab/general-task.md`. "
                     "Send the summary of each group and the delivery doc to your coordinator, who accepts the step." % (resume, notice, spec.term("msg", "assign")))
    if rank == LEAD:
        # 1.0.12: a request to another sequence goes to the router once (duplicates, conflicts, registration), and
        # from then on the two coordinators talk to each other (CLAUDE.md rules for handing over). docs.py upload names the scribe for every
        # new item, so the core keeps that this one goes to the router.
        # 1.1.8: where a request goes is printed by docs.py upload; that one which came in is taken on first is said
        # by the inbox hook when it comes, and what its sender is told then by the confirmation of pick-up
        lines.append("- Cross-team requests, those you raise and those that the coordinator of another team sends you with 【%s #ID】: read the section “%s” of your role file first." % (
            spec.term("msg", "assign"), CROSS))
        cross.append("- Write a cross-team request package as a draft, upload it yourself with `%sdocs.py upload <path of the draft> --apply`, then send the router `%s` a `%s: cross-team request package <package path>`. It searches the ledger for duplicates and conflicts, has the scribe register it, "
                     "and returns the work item ID to you with 【%s #ID】. Run `docs.py relink <ID> --apply`, then send the coordinator that is to take it on `%s: <package name> <package path>` directly. When PMO is to take it on, the router passes it to the entry after the registration, and you assign nothing yourself. When the router says that it repeats work under way or touches a frozen item, do what it says first and assign nothing." % (
                         BIN, router, msg_head(spec, "notice", item=None, receiver=router), notice,
                         msg_head(spec, "assign", receiver="<session name of the coordinator that takes it on>")))
        # 1.1.8: how a decision package, a quick decision and a researcher to-do differ is in CLAUDE.md
        lines.append("- What the researcher settles, picks or approves: read the section “%s” of your role file first." % DECIDE)
        decide.append("- Write a decision package as a draft, upload it yourself with `%sdocs.py upload <path of the draft> --apply`, and send `%s` a 【%s】 to register it. Once you have the 【%s #ID】, run `docs.py relink <ID> --apply`, "
                     "then send the router `%s` a `%s: <the matter in one sentence> <link of the main document>`. The router tells the entry, who brings it to the researcher. In a turn the researcher began you may tell them yourself as well: register it all the same, and give them the link." % (
                         BIN, scribe, reg, receipt, router, msg_head(spec, "decide", receiver=router)))
        # 1.1.2: what the researcher only has to nod to goes to him as a quick decision with its background, not as one line
        # in the entry's chat; it becomes a work item only when it is promoted after he decided.
        decide.append("- What can be undone and stays within what the researcher allowed you settle yourself and report. Where their taste or something only they know settles it, it is no decision package but a quick decision, one for each matter: write it by `.claude/solo-lab/templates/brief.md`, upload it with `docs.py brief <draft> --apply`, "
                     "then send the router `%s` a `%s: for the researcher to confirm: <one sentence> <link>`. The template says how the answer is written back and how it is promoted. "
                     "A decision package it stays when it is for a signature, when it cannot be undone, when it changes the scope, the success criteria, a frozen item or a rule of the organisation, or when the researcher has to do something by hand once it is decided." % (
                         router, msg_head(spec, "notice", item=None, receiver=router)))
        decide.append("- “Already settled” in a decision package is not written by hand. Run `%sledger.py settled` with `--task`, `--sequence` or `--keyword` for the range and look through the list. "
                      "Pick at most 5 that bear on this decision and run `%sledger.py settled <the same range> --cards <ID,ID> --into <draft>.json`: the IDs and the range go into the data file, and the script writes the section. "
                      "What an earlier decision means for this one goes into the recommendation, and only for those with a card. An old decision that this one puts out of force goes into `supersedes`." % (BIN, BIN))
        # how the researcher's words reach a coordinator, and that the two coordinator of a cross-sequence request talk directly, are in CLAUDE.md
        lines.append("- Progress and milestones go to the router `%s`, which keeps the status block. Tell it with 【%s #ID】 when a step of a project task is done, a cross-team request is accepted, "
                     "or something needs the researcher's own hands." % (router, notice))
        cross.append("- A cross-team request from another team comes straight from the coordinator that raised it, with 【%s #ID】. Take it on first: send `%s` a 【%s】 that says “Confirm the step: #<ID>, by <your session name>”, with one sentence when you take it on under a condition, take on only some of its items, or found a mistake in it. "
                     "Do not write the delivery yet. Once you have the 【%s】, tell the one that raised it with 【%s #ID】 and copy your sentence into it. When you do not take it on, ask the scribe “Roll back: #<ID> to Raise”, with the reason, then tell the one that raised it. Once it is taken on, assign the work in your team as usual." % (
                         spec.term("msg", "assign"), scribe, reg, receipt, notice))
        # 1.1.8: ledger.py next says the two ways a link field is filled, the delivery of what was handed down among them
        lines.append("- When a project task comes to a step your team accepts, that step is yours to move on. The scribe tells you with 【%s】 once it has confirmed the step before. First see what is required with `ledger.py next <project task ID>`. "
                     "Before you fill in fields, hang up supporting material or ask the scribe to confirm the step, read the section “%s” of your role file." % (notice, STEP))
        step.append("- When a project task comes to a step your team accepts, that step is yours to move on; the scribe tells you with 【%s】 once it has confirmed the step before. First see what this step requires with `python3.12 -I .claude/solo-lab/bin/ledger.py next <project task ID>`. "
                    "What your team does itself you do, and long work you give away (“%s”); for the help of another team send a cross-team request. An output that needs a link gets it in one of two ways. What you wrote yourself (a spec or a requirements doc you worked out with the researcher, and the like): write it locally "
                    "and put it up yourself with `docs.py attach <task ID> <field> <local file> --apply`: it goes into the node of the project task that is for that field. In the registration request write the field as `<field>=@<local file>`; the scribe finds the document by the file and fills in the link. "
                    "When the researcher has to read it before signing, put the link that attach printed into the decision package. What you handed out (a context doc, an experiment plan, notes of a trial: what has to be looked up, run or put together) "
                    "goes by a same-team request of your team: once it is accepted, use the link of the Delivery doc of the one that took it on, which is in the field “Delivery doc” of that request. "
                    "“Eval protocol” and “Code spec” do not take the link of a delivery, only a document that `docs.py attach` put up; the command takes a few more arguments, as `ledger.py next` prints it. When the outputs are complete, send `%s` a 【%s】 to confirm the step, with the value of each required field. "
                    "On a general task `ledger.py next` prints the whole command for the step: put it into the request with the links filled in. The next coordinator hears from the scribe, so write no request package from step to step. "
                    "The request for “Conclude” or “Ship” also says which standing documents you updated, `--standing constraints,api_docs`, or why none, `--no-standing '<why>'`: write into “Constraints”, “API docs” or “Releases” first what came of the task. "
                    "To give the output of a step that is confirmed already a new version, do not go back a step: the author of the document, or whoever accepts that step, puts the new one up and asks the scribe to change the field, with one sentence on what this version changes, which the scribe records as a comment. "
                    "Once a project task is signed, what is frozen (the experiment spec, the eval protocol with its eval set version, the total budget) is not replaced this way, and the script stops it. To change it, ask the scribe to roll the task back to step 3 “Design experiment”, put the new version in, then ask for a fast-forward: write “Fast-forward: #<project task ID>, by <your session name>”. It stops at “Sign off”: ask the researcher to approve the new version once, then fast-forward again. "
                    "Supporting material that is in no field and that the researcher is to read or comment on (a document on the baseline, an explanation in plain words, notes of a search, and the like) you put up yourself with `docs.py page <work item ID> <file> --note '<what it is>' --apply`. "
                    "On a project task it goes into “Working notes”; with `--kind report` into “Results”, with `--kind handover` into “Handoffs”, and with `--field <field>` under the document of that field. On a request or a decision it goes under the main document. Put the link into the decision package or the quick decision and do not copy the text." % (notice, DELEGATE, scribe, reg))
        if seq == "infra":
            step.append("- “Review and deploy”, step 7 of a formal experiment, is yours to have confirmed, and Quality-coordinator reviews the code. Send them a cross-team request with the commit and the link of the code spec, "
                        "or of the experiment spec when there is none. They store the code review doc on the project task. Ask the scribe to confirm the step only once you have that document and its verdict is Passed. "
                        "When it is not, tell RnD-coordinator what is wrong with the link, and have the new version reviewed again.")
    else:
        lines.append("- What needs another team, or a decision, goes into the delivery, and the coordinator of your team sees to it; when it cannot wait for the delivery, tell your coordinator first with 【%s】. You do not go to another team yourself." % notice)
    if rank == LEAD:
        lines.append("- " + CONSTRAINTS_RULE)
        lines.append("- When a task has a task list, have a subagent that wrote none of it check each group of tasks before you begin the next, "
                     "then sum the group up for the researcher in this session, in a turn that a message woke as well: what is done, where it differs from the spec, what you settled within the spec, "
                     "what they have to settle. Send `%s` the same in one line, 【%s #<project task ID>】." % (router, notice))
    lines += common_role_lines(name, pol, task, policy)
    lines += direct_lines(spec, seq, rank, notice)
    if rank == LEAD:
        decide += [
            "- What the researcher only has to do by hand, with no options to pick from, is no decision package but a researcher to-do (`todo.py add`: what to do, why, how to tell that it is done, and what you tried yourself). How to do it, and how to terminate a work item that was made by mistake, is under “How all sessions here work” in CLAUDE.md.",
            "- What the researcher has to do by hand once a decision is made, such as sorting data, an API, a sandbox, Docker or a setting, goes into the data file of the decision package. "
            "`executor` says who carries the decision out: `researcher`, or the name of a session, mostly your own. It takes a coordinator, the entry or the router: what a task session is to do, you hand down with a request package. "
            "As soon as one option needs the researcher's own hands, `executor` is `researcher`, and `researcher_action` says what they do. With a session in `executor`, `researcher_action` is `null`. "
            "When they pick an option that needs nothing from them, the router has the scribe confirm “Decide” with `--executor`, which puts a session there.",
            "- When a decision holds work up, tell the router at which step: it puts that into the status block. Go on once the decision is archived. "
            "Once the researcher has decided, the scribe confirms “Decide”, the decision goes to “To carry out”, and whoever carries it out is told. When that is the researcher, the router has it archived after they have done it, and tells you. "
            "When it is you, the scribe sends you what was decided. Carry it out, then ask the scribe at once to archive it.",
            "- To change a decision that is registered and not decided yet, change its two files and run `docs.py revise <decision ID> <draft> --note '<what changed>' --apply`. The script counts the version, and nothing is registered anew. "
            "Send the scribe the registration request it prints, if any. When it stops because the document was edited on the web, do what it says. When you no longer have the files, `docs.py pull <decision ID> --apply` brings them back. "
            "No revision is pushed to the researcher. While the decision waits, nobody does what `frozen` names. Preparation that favours no option goes on.",
            "- What is on the list of irreversible actions (`.solo-lab/org/org.md`) waits until the researcher has decided: "
            "an ordinary decision covers what the option they picked lists, one that only asks to approve or not covers what the documents under approval list. "
            "No hook stops these commands or holds them for a decision that waits; whether one may run is up to the permission check of Claude Code. "
            "Both rules hold all the same, and you keep to them by yourself. Judge by the criteria whether a thing is irreversible: the list is the least that has to be called so.",
            "- With an option in `default`, a reversible decision is taken as the scribe registers it. Whoever carries it out goes ahead, the entry tells the researcher, and they may overturn it. "
            "With `wait`, or once it was overturned and sent back to wait, it waits for the researcher however long.",
        ]
        lines.append("- The memory of the project is in `.claude/agent-memory/%s/`. Read it before you begin; note there only standards and judgements that hold beyond one stage." % name)
    lines += sequence_lines(spec, seq, rank)
    sections = [(DELEGATE, delegate), (DECIDE, decide), (CROSS, cross), (STEP, step)]
    sections += sequence_sections(spec, seq, rank) + [(COMPACT, compact)]
    return "\n".join(lines) + "\n\n%s\n\n%s" % (pool_state.ON_DEMAND, ON_DEMAND_NOTE) + "".join(
        "\n\n### %s\n\n%s" % (title, "\n".join(body)) for title, body in sections if body)


DELEGATE, DECIDE = "Handing out work in your team", "What the researcher settles, picks or approves"
CROSS, STEP, COMPACT = pool_state.CROSS, pool_state.STEP, pool_state.COMPACT          # a hook or a command names these
ADVISOR = "Writing the %s" % orgspec.NAMES.term("msg", "crossref")         # Comms-coordinator alone has it
ON_DEMAND_NOTE = "This section is not put into your context with the role text. Before you do one of the things below, read its part first."


def agent_file(spec, seq, rank, task, policy):
    name = agent_name(seq, rank)
    pol = policy["agents"][name]
    s = spec.sequence(seq)
    row = s["ranks"][rank]
    desc = "%s %s. It is given: %s. It reports up when: %s." % (s["cn"], spec.term("rank", pool_state.RANK_WORDS[rank]), row["given"].replace("<br>", "; "),
                                         row["escalate"].replace("<br>", "; "))
    desc = POOL_DESC + desc
    # 1.1.8: a coordinator names the package for its task session here; what goes into it is under DELEGATE
    outputs = row["core_outputs"]
    values = {
        "name": name, "description_json": yaml_str(desc), "tools": ", ".join(tools_for(seq, pol)),
        "model": task["models"].get(name) or task["models"].get(pool_state.RANK_WORDS[rank]) or "inherit",
        "memory_line": "memory: project\n" if rank == LEAD else "",
        "project": task["name"], "seq_cn": s["cn"], "rank": pool_state.RANK_NAMES[rank],
        "seq_intro": s["core"], "rank_given": row["given"], "rank_outputs": bullets(outputs, "  "),
        "rank_escalate": row["escalate"],
        "mechanics": agent_mechanics(spec, seq, rank, name, pol, task, policy),
    }
    return render(scaffold("agents/agent.md.tmpl"), values)


POOL_DESC = "Do not start this role with the Agent tool: send its session a message. "
CROSS_RECORD = ".solo-lab/packages/drafts/pmo/cross-team-record.md"     # the router keeps it; route.py cross names it too


def entry_values(spec, policy):
    """The parts of the entry's definition that name sessions and message heads or come from the rules. The entry is the board (1.3.0): it
    answers from the ledger and the pool, and hands the work of another line to the session whose it is. What other sessions
    have to know goes to the router once, written down as it was said."""
    pol = policy["agents"]["pmo-coordinator"]
    router = policy["agents"]["pmo-router"]["fixed_session"]
    me = pol["fixed_session"]
    return {
        "entry_from_router": "It alone writes to you, and the line `Why:` says what for. On `unclear`, ask them when you cannot tell either. All else stands in the status block.",
        "entry_preface": "The section “Language” of `CLAUDE.md` says which language to answer in. Begin with the conclusion. Read before you change a thing, and check the result afterwards. "
                         "Guess no parameter and make up no result. Keep no state in the conversation, which will be compacted: read it each time from the ledger, the status blocks and `pool.py show`.",
        "to_router_head": msg_head(spec, "notice", item=None, sender=me, receiver=router),
        "decide": spec.term("msg", "decide"), "crossref": spec.term("msg", "crossref"),
        "notice": spec.term("msg", "notice"), "compact": COMPACT,
        "entry_queue": "When the list is long and needs the options and a recommendation, have the router `%s` put it into a table: for each the state, the title with the version, the urgency, the day it is wanted by, "
                       "who carries it out, what the researcher does by hand, the options and the recommendation. Those with “%s” come first, the rest by when they were registered, the oldest first." % (router, spec.term("data", "values.jump")),
        "on_demand": pool_state.ON_DEMAND, "on_demand_note": ON_DEMAND_NOTE,
        "constraints_rule": CONSTRAINTS_RULE, "said_of_a_decision": SAID_OF_A_DECISION,
        "entry_focus": "**The session pool.** When the researcher says “recover”, “refill” or “open another …”, or asks about a permission prompt, read the section “The session pool” of your role file first.",
        "entry_focus_rule": spec.render(spec.rules["entry"]["focus_rule"]),
        "entry_pool": ("When the researcher says “recover”, run `pool.py show --recover` and give the list to the router, which sends the messages on it and has the scribe complete what was registered halfway. "
                       "Open a session only when they say “refill” or “open another …” here. The router and the scribe are yours to open, a session of another team is its coordinator's. "
                       "Open it by the table in the output of `pool.py claim`, then run `pool.py expect` at once. When nobody asks, open none."),
        "entry_cross": "Cross-team requests do not go through you: see `route.py cross` and the cross-team record.",
        "entry_permissions": "**Permission prompts.** The prompt of a session shows in that session alone. `pool.py show --watch` puts the sessions that wait for the researcher first. Ask them not to pick “don't ask again” on a prompt for writing to Feishu.",
        "after_compaction": after_compaction("the researcher", entry=True),
    }


# What the researcher says of a decision, and the one command the scribe runs for it (1.3.0). In the texts of the entry, the
# router and the scribe alike, so that nobody takes one for another.
SAID_OF_A_DECISION = """| What the researcher says | The scribe runs |
| --- | --- |
| They approve it, pick an option, or say another way to do it | `workitem.py confirm <ID> --by researcher --set decided_text='<their words>'`, with `--option <letter>` when it has options, `--option None` when they picked none of them |
| Not like this: neither it nor any of its options, and no other way | `workitem.py send-back <ID> --by researcher --note '<their words>'` |
| We do not do this, or what was decided no longer counts, and nothing takes its place | `workitem.py deprecate <ID> --by researcher --note '<their words>'` |
| They take back what was decided, or pick another option now | `workitem.py overturn <ID> --by researcher --note '<their words>'` |"""


REGISTER_FORM = """```text
Registration request
- Draft: .solo-lab/packages/drafts/<team>/<file>.md (the one who asks has put it up already with docs.py upload)
- Action: Create the work item / Fill in the delivery / Confirm the step / Roll back / Fast-forward / Archive / Change a field / Comment / confirm, send-back, deprecate or overturn a decision
- Source task: #<project task ID>
- Confirm the step: #<ID>, by <session that asks>, required fields: <field>=<value>; a link field takes <field>=@<local file> (put up first with docs.py attach) or <field>=<link of the document>. “Interview” of a general task: note: <what the researcher said, in their words>. “Conclude” and “Ship”: --standing <key>,<key>, or --no-standing '<why>'
- Change a field: #<ID>, by <session that asks>, <field>=<value>; when it replaces the output of a step that is confirmed already, add “note: <what this version changes>”
- Roll back: #<ID> to <step>, reason: <one sentence>; for a project task also the steps that are not done again: <step>, <step>
- Decision: #<ID>, by researcher: confirm / send-back / deprecate / overturn. The version they saw: <N>. Option: <letter>, or None
- Their words: <what the researcher said, copied, and in which session they said it>
```"""


def pmo_file(spec, name, task, policy):
    """The definition of one of the PMO's three roles: the entry, the router, the scribe."""
    pol = policy["agents"][name]
    rank = pol["rank"]
    s = spec.sequence("pmo")
    row = s["roles"][name]
    model = task["models"].get(name) or task["models"].get(pool_state.RANK_WORDS[rank]) or "inherit"
    prefix = POOL_DESC
    common = {"project": task["name"], "session": pol["fixed_session"], "tag": pol["tag"], "model": model,
              "rank_given": row["given"], "rank_outputs": bullets(row["outputs"], "  "),
              "rank_escalate": row["escalate"], "naming": bullets(naming_lines(spec))}
    scribe = policy["agents"]["pmo-scribe"]["fixed_session"]
    entry = policy["agents"]["pmo-coordinator"]["fixed_session"]
    if rank == LEAD:
        desc = "PMO coordinator (Entry). The board: tells the researcher how far things are, what waits for them and who has a thing in hand, from the ledger, the status blocks and the session pool. Hands the work of another line to the session whose it is."
        common.update({
            "description_json": yaml_str(prefix + desc),
            "seq_intro": s["core"],
            "writes": describe_writes(pol),
        })
        common.update(entry_values(spec, policy))
        return render(scaffold("agents/entry.md.tmpl"), common)
    if name == ROUTER:
        me, notice, reg, receipt = pol["fixed_session"], spec.term("msg", "notice"), spec.term("msg", "register_request"), spec.term("msg", "register_receipt")
        router_scribe = "Send `%s` a 【%s】 in this form:\n\n%s" % (scribe, reg, REGISTER_FORM)
        tell = spec.to_entry()      # 1.1.8: one list of what reaches the entry, for the router, org.md and the entry
        router_report = ("**Messages to the entry.** Each begins a turn the researcher sees: send only what one of these words names, and write it below the header as `Why: <word>`:\n\n%s\n\n"
                         "All else goes into the status block, under “Risks” %s. What belongs to no project task you leave with `notify.py send PMO-coordinator`, which wakes nobody. "
                         "Say in each message which task and matter it is, why it comes now, and what its names, options and numbers stand for.") % (
            "\n".join("- `%s`: %s." % pair for pair in tell["why"].items()), ", ".join(tell["exceptions"]))
        router_status = ("“%s” at the end of the main document of a project task says how the task stands now: which decision holds it up, which experiment conditions are fixed, which work is paused. "
                         "You rewrite it when the state of a work item changes, when work is held up by a decision, when the researcher decides something new, and when some work is paused or taken up again. Read the present one with `ledger.py status <project task ID>`, change the whole section (“Now”“Recent changes”“Risks”) and save it as a file under `.solo-lab/packages/drafts/pmo/`, "
                         "then replace the whole section with `python3.12 -I .claude/solo-lab/bin/docs.py status-block <project task ID> --file <file> --apply`. "
                         # 1.2.0 (problem 65): what a sequence decided within its authority is in no work item; one over
                         # the threshold, or not sure, is taken all the same and reported (Algorithm, 12-17). 1.3.0: the script lists them
                         "What sessions settled within their authority goes into “Recent changes”: copy the lines under “%s” that `ledger.py status <project task ID>` prints, each with its team in front, and open no delivery for them. "
                         "A line that begins with “[past the threshold]” belonged to the researcher first. Send the entry 【%s #<work item ID>】 about it, with `Why: confirm`. "
                         "The line a coordinator sends you after a group of tasks goes into “Recent changes” of its task as well. What they settled within the approved spec is not reported to the entry.") % (orgspec.STATUS, spec.term("data", "made"), notice)
        # 1.0.12: the router is where a request to another sequence starts, and it keeps the record of what the
        # two coordinator then settle between themselves. 1.1.0: the coordinator uploads the package itself before it hands it in.
        router_cross = (
            "**Assigning a cross-team request.** The coordinator of each team uploads its cross-team request package itself and then sends you the path of the draft with 【%s】. First run `python3.12 -I .claude/solo-lab/bin/route.py classify --draft <package path>`; a draft that does not pass the check goes back to its author. "
            "Then look up two things in the ledger: whether it repeats work under way (`ledger.py query cross`, `ledger.py query open --sequence <team that takes it on>`), "
            "and whether it touches a field that was frozen by the signature of its project task, or what a pending decision has “On hold until decided” (`ledger.py status <project task ID>`, `ledger.py query queue`). "
            "When nothing is wrong: send `%s` a 【%s】 (the path of the draft, the action “Create the work item”), and once you have the 【%s #ID】 answer the one that raised it with `%s: registered, you may assign it`; it assigns it directly to the coordinator that takes it on. "
            "When PMO-coordinator is the one to take it on (Comms wants a new query of the ledger, for example), you pass it to the entry after the registration with 【%s #ID】 and `Why: yours` (the hook reminds you when you send a 【%s】), and its answer comes back through you as well. "
            "When you pass it on, ask the entry to say whether it takes it on: with one sentence when it does so under a condition or for only some of the items, with the reason when it does not. After its answer you send the 【%s】 (by `%s`: when it takes it on, confirm the step, with its sentence if there is one; "
            "when it does not, roll back to “Raise”, with the reason), then send the one that raised it the 【%s】 that the output of the scribe prints, word for word. "
            "When something is wrong: do not register it, and tell the one that raised it which item it is; when the researcher has to settle it, ask the one that raised it for a decision package. You do not change the package, do not judge for a team whether to do it, and do not assign it to the one that takes it on.\n\n"
            "**The cross-team record.** Once a cross-team request is registered, the two coordinators deal with each other directly, not through you or the entry. Each time the scribe writes on such a work item (taken on, delivered, accepted, rolled back, archived), it sends you a copy of the 【%s】. "
            "Then run `python3.12 -I .claude/solo-lab/bin/route.py cross <work item ID>` to see the exchange (the log keeps only the first line of each message; for the content read the package the first line names), "
            "and update `%s`: one line for each cross-team request under way, with who waits for whom, at which step it is stuck, whether what it needs first is there, and when they last wrote. "
            "In these cases note it under “Risks” of the status block, with the request and the sentence concerned: %s (deadlines are in `ledger.py query cross`; `route.py cross` marks those without an exchange for 48 hours). "
            "Send the entry nothing about it: when it takes a word of the researcher, ask the one that raised the request for a decision package or a quick decision.") % (
            notice, scribe, reg, receipt,
            msg_head(spec, "notice", item="<work item ID>", sender=me, receiver="<session name of the coordinator that raised it>"),
            notice, spec.term("msg", "assign"),            # the dispatch rules have no 【Assignment】 from the router to the entry
            reg, entry, notice,                            # the entry asks the scribe for nothing: pick-up is asked for in its name
            receipt, CROSS_RECORD, "; ".join(tell["cross"]))
        common.update({"description_json": yaml_str(prefix + "PMO task session (Router). The hub of the messages: holds the words of the researcher against the ledger and passes them to the sessions, takes in progress, deliveries and what needs a decision from the teams, keeps the status blocks of the project tasks and the cross-team record, and gives the entry only what is for the researcher; searches cross-team requests for duplicates and has them registered."),
                       "routing_table": spec.routing_table(), "router_scribe": router_scribe, "router_report": router_report,
                       "router_cross": router_cross, "router_status": router_status, "after_compaction": after_compaction("the entry", entry=True),
                       "notice": notice, "reg": reg, "receipt": receipt, "resume": spec.term("msg", "resume"), "scribe": scribe, "on_demand": pool_state.ON_DEMAND, "on_demand_note": ON_DEMAND_NOTE, "cross": CROSS, "compact": COMPACT, "decide": spec.term("msg", "decide"), "assign": spec.term("msg", "assign"),
                       "said_of_a_decision": SAID_OF_A_DECISION, "report": spec.term("msg", "report"), "crossref": spec.term("msg", "crossref"), "entry": entry})
        return render(scaffold("agents/router.md.tmpl"), common)
    # 1.2.0: init registers no project task, so after a flow's first one the scribe reads the space again (Algorithm, 2026-12-17)
    intake = ("Of the write commands of `workitem.py` only `register` is previewed first, without `--apply`, and run with it once you have checked it: a work item that was made cannot be deleted from the command line. The other ten (`update`, `comment`, `reply`, `confirm`, `send-back`, `deprecate`, `overturn`, `rollback`, `forward`, `archive`) are run with `--apply` straight away: the script checks all the same before it writes, and writes nothing when something does not match. Afterwards answer the one who asked with `%s: <what was written>`, and list below it what is odd (the ledger and the document do not match, a write failed, it is unclear whose something is); do not paste the whole output. Use `workitem.py` for every write and put together no meegle write command yourself; `docs.py` you use only to make nodes of the knowledge base (`ensure-node`). "
              "When the output of a registration says \"Next, read the space again\", run the `space.py snapshot` command it gives yourself and pass it on to nobody.") % (
        msg_head(spec, "register_receipt", sender=scribe, receiver="<session that asked>"),)
    common.update({"description_json": yaml_str(prefix + "PMO task session (Scribe). It alone writes the four types of work items with a flow: makes work items by registration requests, writes fields and comments, confirms steps and rolls back to them, archives. Documents are uploaded by the sessions themselves: the scribe uploads, revises and deletes none. Researcher to-dos are written by each session with todo.py."),
                   "docs_tree": spec.docs_tree(), "scribe_intake": intake, "compact": COMPACT, "said_of_a_decision": SAID_OF_A_DECISION, "after_compaction": after_compaction("the router")})
    return render(scaffold("agents/scribe.md.tmpl"), common)


def task_summary(task):
    lines = ["- Name: %s (%s)" % (task["name"], task["description"]),
             "- Research question, goal and criteria: the charter (the main document of the “Project task” work item in the Feishu project) and `.solo-lab/spec/requirements.md`.",
             "- Experiment spec: `.solo-lab/spec/spec.md`, with the metric, the hypothesis and thresholds, the total budget and the baseline, frozen once it is signed; what may be changed, what it costs and how to search are in the experiment plan of each round. Editable paths: %s. Engineering changes them, or the maker of a general task." % (
                 code_list(task["editable_paths"])),
             "- Eval protocol: `.solo-lab/spec/eval-protocol.md`, with the data, the split, the scoring and the evidence it takes. Read-only paths: %s." % code_list(task["protected_paths"])]
    return "\n".join(lines)


def space_names(task, ids):
    """(project space, knowledge space) by the names Feishu gave when they were bound, else as the
    task file wrote them: the task file may name the project space by simple_name or project_key."""
    fs = task.get("feishu") or {}
    return ((ids.get("meegle") or {}).get("space_name") or fs.get("meegle_space") or "not filled in",
            (ids.get("wiki") or {}).get("space_name") or fs.get("wiki_space") or task["name"])


def where_text(task, ids):
    m = ids.get("meegle") or {}
    w = ids.get("wiki") or {}
    meegle, wiki = space_names(task, ids)
    state = ("- The claims of the session pool and the state of each session are in `.claude/state/`, kept by the hooks: do not change them by hand. Assignments, deliveries and claims are recorded in `.claude/logs/dispatch.jsonl`; "
             "the opening list is in `.claude/solo-lab/pool-plan.json`, the log of writes to Feishu in `.solo-lab/feishu/write-log.jsonl`, the inboxes in `.solo-lab/inbox/`.")
    return "\n".join([
        "- Ledger: the Feishu Project space “%s”, project_key %s; the structure of the space (types, flows, fields) is in `.solo-lab/feishu/space.md`." % (
            meegle, "`%s`" % m["project_key"] if m.get("project_key") else "to be filled in (run `space.py feishu`)"),
        "- Packages: the Feishu knowledge space “%s”%s; until they are sent the drafts are in `.solo-lab/packages/drafts/<team>/`." % (
            wiki, ", space_id `%s`" % w["space_id"] if w.get("space_id") else ""),
        "- " + TASK_FILES,
        "- Material that has to do with no work item (explanations, notes and the like): when the user wants it on Feishu and does not say where, suggest their personal document library and store it once they agree "
        "(`lark-cli docs +create --title <title> --content @<file> --doc-format markdown --parent-position my_library --as user`), "
        "then give them the link. What has to do with a task under way is hung under the task with `docs.py page` as always.",
        "- The files of the organisation are all in the hidden directory `.solo-lab/`: write the whole path, and list it with `ls -a`. The experiment spec, the eval protocol and the requirements doc are in `.solo-lab/spec/`; the flows of a project task, with who accepts each step and what it requires, in `.solo-lab/org/phases.md`.",
        "- Run records are in `runs/`: Engineering may write all of `runs/`, while Algorithm, Quality and Infrastructure each write only `runs/<team>/`. Alg-coordinator settles the format in its cross-team request to RnD-coordinator, and it is then written into `runs/README.md`; "
        "each run is known by its run ID. Run IDs are listed under “Evidence and sources” of a delivery, and those of the official runs go into the field “Run IDs” of the project task.",
        state,
    ])


HARD_RULES = ("The hook stops only two kinds of things: what damages data, and questions to the researcher when they are most likely away. In every session it refuses: changing the hooks, the configuration and the role definitions under `.claude/` with an editing tool; "
              "changing the read-only paths of the eval protocol with an editing tool (except in the sessions of the Quality team and the researcher's own, where a dialog asks the researcher to confirm the change; in the modes bypass and dontAsk it is refused there too); "
              "Feishu commands that are high-risk-write or carry `--yes`; starting an agent with a `name`; starting the scribe with the Agent tool; claims, pre-registrations and releases not written as prescribed; a second claim of the entry or the scribe. "
              "It asks with a dialog in the researcher's own session, and refuses in the others: writing work items from any session but the scribe (the write commands of `workitem.py` and `meegle`), "
              "writing to the knowledge base of the project with `lark-cli` directly, from any session (it is written only through `docs.py`, which every session with a claim may run, and the script checks who may do what), Feishu messages from any session but the entry, Feishu mail and changes of the mail rules from any session (a draft may be saved), "
              "switching the branch, stash, reset or pull in the shared working tree, releasing a claim. "
              "The hook stops neither the commands on the list of irreversible actions (`.solo-lab/org/org.md`) nor shell commands that delete or change files: they go by the permission check of Claude Code itself. The rules stay the same and are kept by rule and by the reminder of each turn: "
              "what is on the list first needs a decision the researcher approved, nobody does what a pending decision has “On hold until decided”, and the read-only paths of the eval protocol and the files under `.claude/` are not to be changed with shell commands either. "
              "In a turn that another agent session woke, a session of the pool is refused AskUserQuestion, and questions are taken out of the tool that ends the turn (ask, actions, blocked); "
              "only the turn in which the router passes on to the entry a decision that jumps the queue is let through once. "
              "The other rules of dispatch are conventions: the hook reminds and logs, and stops nothing.")


def shared_mechanics(spec, policy):
    agents = policy["agents"]
    entry, router, scribe = (agents[r]["fixed_session"] for r in ("pmo-coordinator", "pmo-router", "pmo-scribe"))
    words = ", ".join("【%s】" % spec.term("msg", k) for k in ("report", "register_request", "register_receipt", "decide", "resume", "notice"))
    return bullets([
        "This directory is a session pool: each role is a desktop session the researcher can see. In one section of the sidebar stand the coordinators of %d teams, each with the task sessions it opened under it, and beside the entry `%s` the router `%s` and the scribe `%s`. The name says the team." % (
            len(policy.get("sequences") or []), entry, router, scribe),
        "Claiming: only a session whose first sentence says “Claim <role> (session name <name>)” claims a role. It runs `python3.12 -I .claude/solo-lab/bin/pool.py claim <role> --as <session name>` as that sentence says and reads the role text in the output, which tells it its work. A session whose first sentence does not say so is the researcher's own: it claims nothing by itself and does not do the work of a role of the pool.",
        "Finding a session: before you assign work run `python3.12 -I .claude/solo-lab/bin/pool.py show --role <role>`, see which sessions are busy, which work item each holds and its desktop session ID, and send the work as the script suggests. A coordinator, the router and the scribe get it at once, also while they are at work: the message waits by itself until their turn is over. Only a task session has to be free: the coordinator asks `pool.py show --place` who gets the work.",
        "Sending: assignments, deliveries, registration requests and decisions go by the message tool of the sessions, to the desktop session ID of the receiver. The first line is the heading `%s: <package name> <package path>`, with the names the sessions go by, yours and the receiver's: a task session that works on a task is called after it, as the title in the sidebar and `pool.py show` have it. The other kinds change only the word in the heading: %s; the eighth, 【%s】, goes only from the router to %s and has no work item ID. The content is in the package file: the message has only the heading, the path of the package and a summary of at most three lines. It is sent only when the answer of the tool is delivered or queued; note the message_id. Whether it arrived is told by the time that the hook of the receiver logs in `.claude/logs/dispatch.jsonl`." % (
            msg_head(spec, "assign"), words, spec.term("msg", "crossref"), spec.lead("comms")),
        "Work that waits: when a delivery comes in, deal with it, then run `pool.py show --queue <your session name>`. When a work item waits to be started and a session is free, assign it. The session that has just delivered is free, also when it still shows as busy: the message waits until its turn is over. "
        "A session that you opened yourself on a refill also wakes you each time it ends a turn. That is no delivery: look at the queue in the same way, and when nothing is to be assigned end the turn with one sentence. A 【%s】 (further information, for example) is a message too and wakes the receiver for its next turn. Do not interrupt one that `pool.py show` marks \"in use by the researcher\": leave a message in its inbox with `notify.py send <session name> --text '...'`. Once the mark is gone (it was idle for 30 minutes, or was free when the researcher spoke in another session), the router wakes it, and the message need not be sent again." % spec.term("msg", "notice"),
        "Opening sessions: the session that initialises opens the pool at the setup. After that a task session is opened by the coordinator of its team, and sits under it in the sidebar. "
        "`pool.py refill <role> --for <team>-<short name of the task>`, run by the session that opens the role, prints the row to open and how: at once when the researcher asked for it in that session (“refill”, “open another alg-task”), else by a start card, which opens it when the researcher clicks it there. A session that must not know the project is none of the pool: any session opens it, in a folder of its own, see the first example under “What you ask the researcher”. Run by another session it records a request that the opener takes up.",
        "The four types of work items with a flow, their fields, steps and comments, are written only by the one scribe with a claim, `%s` (`workitem.py`), and researcher to-dos by `todo.py`. "
        "Any session may make a document: the knowledge base of the project is written only through `docs.py`, with which each session uploads and revises; the receipt records the author, and the scribe makes it count by filling in the field. "
        "Only the entry sends Feishu messages; nobody sends Feishu mail and nobody changes the mail rules, a draft may be saved, and when it is to be sent, tell the researcher; every other Feishu write goes directly through lark-cli, with `--as` for the identity the rules name. "
        "Who accepts each step and what it requires is what the Feishu space says: read it with `ledger.py next <work item ID>`." % scribe,
        "What the researcher tells the entry `%s` and other sessions have to know goes to the router `%s` in their own words, with a restatement, and the router passes it on: go by their words. "
        "Progress, deliveries and 【%s】 go to the router, which keeps the status block of each project task." % (entry, router, spec.term("msg", "decide")),
        "Feishu commands that are high-risk-write or carry `--yes`, and git commands such as switching the branch, stash or reset in this directory, are run by the researcher: write the whole command down for them.",
        "Commands on the knowledge base, documents and the drive carry `--as user`; sending and receiving messages and subscribing to events carry `--as bot`.",
        "A date is always the date of this machine, the same as the scripts write, not the UTC date.",
        HARD_RULES,
    ])


def pool_sections(spec, policy):
    entry = policy["agents"]["pmo-coordinator"]["fixed_session"]
    router = policy["agents"]["pmo-router"]["fixed_session"]
    decide = spec.term("msg", "decide")
    return "\n".join([
        "", "## How this directory applies the global conventions", "",
        bullets([
            "The heading on the first line of a message says the session name of its sender.",
            "For the chain of authority look at the registration receipt (`.solo-lab/packages/sent/<work item ID>.json`) and the dispatch graph (“The dispatch graph” in `.solo-lab/org/org.md`): when they match, do it; when they do not, tell the router `%s`." % router,
            "Whether a message arrived is told by the log of the receiver's hook: send no ACK and wait for none.",
            "Work goes to another role by a message to its session: that is what the pool is for. For work of your own you may use subagents. "
            "No role of the pool is started as a subagent. A subagent writes nothing to Feishu Project and runs no ledger command with `--apply`: "
            "it hands back what is to be written to the session that started it.",
            "Do not send a notice to everyone when you changed a shared file. Who works on which work item the others see for themselves with `pool.py show`.",
            "In a turn that another agent session woke the researcher is most likely away: do not ask them anything. There are three kinds of such turns: a message from another session, the report that a session opened by this one ended a turn, and the first turn, written by the session that opened this one. "
            "Then write the researcher one line of status at most (the entry writes no status: it tells them what the router has just brought, with the background its role text asks for), do not mark it as waiting for their answer, and do not repeat a decision that is registered already. What needs their decision a coordinator writes as a decision package. Once it is registered, and the checks on it and its files have passed, it sends the router a 【%s】, and none for a version that is still changing; what turns on their taste, or on something only they know, a coordinator writes as a quick decision for the router, and a task session puts either kind into its delivery. The summary of a group of tasks is the exception: a coordinator writes it out in such a turn too. "
            "The hook takes out questions at the end of the turn and refuses AskUserQuestion; the only exception is the turn in which the router passes on to the entry a decision that jumps the queue, at the end of which the entry may ask the researcher once." % decide,
            "What the researcher only has to do by hand, with no options to pick from (restoring the connection to the cluster, downloading data, connecting a VPN, running a command only they can run, and the like), is no decision package but a researcher to-do: run `todo.py add --text '<what they are to do>' --why '<why, and what is stuck without it>' --done-when '<how to tell that it is done>' --tried '<what you tried and what stopped it, or why it is theirs alone>' --for <work item ID>`. "
            "The script makes the background document, the work item in the Feishu project and a Feishu task assigned to them, then tells the entry, without the scribe. When it is urgent, ask them in the conversation first and record it at the same time. "
            "Whether they tick it in Feishu tasks or say in the conversation that it is done or not needed any more, it is settled: the entry or the session that raised it runs `todo.py done <number or work item ID> --note '<their words, or what the check showed>'`, and another session that hears of it tells the entry. "
            "After that the session that raised it checks it against “Done when”, and when it was not achieved runs `todo.py reopen <number or work item ID> --note '<what is missing>'`. "
            "A work item that was made by mistake, or whose work was dropped, cannot be archived, and its steps are not to be pushed: record a researcher to-do for it as well, with its ID in `--for` and “terminate #<ID> on the web page” in `--text`. What has options to pick from is no researcher to-do: write a decision package or a quick decision. "
            "What has options for the researcher to pick from, and has to be done by their own hands afterwards (sorting data, an API, a sandbox, Docker, a setting), is a decision. "
            "The coordinator of the sequence it holds up writes the package, uploads it, has it registered and sends it to the router `%s`, with `executor` as `researcher` and what they do in `researcher_action`. When it goes to the router, say at which step it holds work up: the router puts that into the status block. "
            "`executor` takes `researcher`, or the name of a session: a coordinator, the entry or the router, mostly the one who sends it. As soon as one option needs the researcher's own hands it is `researcher`. "
            "With a session there, `researcher_action` is `null`. When they pick an option that needs nothing from them, the scribe confirms “Decide” with `--executor`, which puts a session there. "
            "A decision goes through three steps: to decide, to carry out, archived. Once the researcher has decided, the scribe confirms “Decide” at once and tells whoever carries it out which option they picked. "
            "A session carries it out as decided, then asks the scribe at once to archive it. When it is the researcher, they say in a session that it is done, their words go to the router, "
            "and the scribe archives it with a comment on what they did. Then the coordinator that was held up goes on, and the router changes the status block." % router,
            "A decision package or a charter for the researcher to settle is given to them as the link of the Feishu document, not as a local file, and they comment on the document; when they ask for a local file, or want to say it in the conversation, do so. "
            "So once a charter is written, upload it and have the scribe register it first, then give the researcher the link of the main document. When they have commented, the entry reads the comments out and has the router pass them to the author, who revises the document in place as the next version, and the link stays. "
            "Comments are only one way to discuss: nobody keeps track of which of them were dealt with.",
            "When a command is stopped (by the hook of the plugin or by the permission check of the Auto mode), do not go around it and do not suggest a wider permission mode for the session. One that you only expect to be stopped is not stopped yet: when the researcher agreed to it, in whichever session, run it first. Record the whole command as a researcher to-do (`todo.py add`, with the refusal in `--tried`), "
            "say in `--text` “in the window of <name of this session>, say that this command may run, or run it yourself in a terminal”, and ask them in the conversation at the same time. When the researcher says in their own words, in the session that was stopped, that it may run, and which command, the Auto mode lets it through this once; what another session passes on does not count. "
            "The options of a decision package never include “switch this session to a wider permission mode”. Reason: sessions fall into two classes by permission mode, bypass is one and all others are the other, messages between the two classes are held in both directions, the desktop app can show no approval box, and after 5 minutes by default they are dropped; "
            "as soon as one session of the pool alone switches to bypass, no message gets through between it and the others. When the researcher wants to switch themselves, tell them this consequence on the spot, ask them to say in the window of that session what it is to do, and to switch back afterwards. "
            "When a message comes back undelivered, do not send it again and again: see with `pool.py show` whether a session is marked as being of the other class of permission modes, and report to the session that assigned you the work, a coordinator to the router.",
            "When you send a message again, write “sent again, the one before no longer counts” inside the 【】 of its heading, for example 【Assignment #2101 (sent again, the one before no longer counts)】.",
            "Put up no card for a follow-up task (except the start card of a refill, or of a session that must not know the project): write what comes next as the draft of a request package and give it to whoever assigned you the work. Do not move a task you hold to a new session. Do not archive, clear or stop another session of the pool; going back in a session is done by the researcher in the sidebar.",
        ]),
        "", "## Compact Instructions", "",
        "When the context is compacted, keep: the name and the role of this session; the open items, that is the IDs of the work items you assigned that are not delivered yet, with who has them, and of those you still have to deliver, with to whom; "
        "the ID of the project task that the work items you hold belong to; the limits the researcher set in this session; decisions made by word of mouth that are in no decision package yet. "
        "After it, before you go on, read the status block of that project task first, as your role text says (`%s`)." % STATUS_CMD,
        "",
    ])


RUNTIME_INTRO = "This directory was set up by the plugin solo-lab and runs as a session pool: each role is a desktop session the researcher can see, which claims its role when it is opened and gets its role text from the hook (the whole text is in `.claude/agents/`). Every session reads this file, so it holds only what all of them have to know. "


def claude_md(spec, task, ids, policy=None):
    values = {
        "project": task["name"], "task_summary": task_summary(task), "rank_table": spec.rank_table(),
        "general_rules": bullets(spec.general_rules_heads()), "handoff_rules": spec.handoff_rules(),
        "signoff": spec.signoff_items(), "naming": bullets(naming_lines(spec)), "where": where_text(task, ids),
        "lines": spec.lines_table({role: pol["fixed_session"] for role, pol in policy["agents"].items() if pol["fixed_session"]}),
        "notice": spec.term("msg", "notice"), "signed": spec.term("field", "code_spec"),
        "mechanics": shared_mechanics(spec, policy), "runtime_intro": RUNTIME_INTRO,
        "pool_sections": pool_sections(spec, policy),
    }
    return render(scaffold("CLAUDE.md.tmpl"), values)


def irreversible_md(spec, task=None):
    """.solo-lab/org/org.md's section on irreversible actions: the criteria, the list, the rule that goes with it (no hook
    checks it), and the paths this project protects."""
    lines = ["## Irreversible actions", "", spec.irreversible_section(), ""]
    if task is not None:
        lines += ["The protected paths this project registered (protected_paths in the task file `.solo-lab/task.json`): %s." % code_list(task["protected_paths"]), ""]
    return lines


def org_md(spec, seqs, task=None):
    parts = ["# Rules of the organisation", "",
             "> Made from the rule file of the plugin solo-lab (`.claude/solo-lab/orgspec/rules.json`): do not change it here. A change of the rules of the organisation goes by a decision package: once the researcher has signed it, the rule file is changed and the setup is run again. The rules of this project are in “Constraints” in the knowledge base; where they say otherwise, they hold.", "",
             "## Ranks", "", spec.rank_table(), ""]
    for head, body in spec.general_rules():
        parts += ["**%s** %s" % (head, body), ""]
    parts += ["## What only a person can do", "", spec.signoff_items(), ""] + irreversible_md(spec, task)
    parts += ["## Teams", "", spec.sequence_overview(), ""]
    for sid in seqs:
        s = spec.sequence(sid)
        parts += ["### %s" % s["heading"], "", s["intro"], "", s["core"], "", *([s["on_demand"]["text"], ""] if s["on_demand"] else []),
                  orgspec.md_table(["Rank", "What it is given", "What it produces", "When it reports up"],
                                   [[r["label"], r["given"], "<br>".join(r["outputs"]), r["escalate"]]
                                    for r in s["roles"].values()]), ""]
        if s["notes"]:
            parts += [s["notes"], ""]
    parts += ["## Packages", "", spec.package_table(), "", "### The two relations", "", spec.relation_matrix(), "",
              "### How packages travel", "", spec.package_routes(), "", "### Handoff rules", "", spec.handoff_rules(), "",
              "## The entry and the router", "", spec.routing_table(), "", "### The dispatch graph", "", spec.dispatch_table(), "",
              "## How a project task moves on", "", spec.task_rules(), "",
              "## What no script checks", "", "The scripts check the data file of a document and do not read its text. What to look at in the text:", "",
              spec.unchecked_table(), "",
              "## The ledger: Feishu Project", "", spec.work_items_table(), "", "### Flows and fields", "", spec.rules["feishu"]["structure_note"], "",
              "The structure of the space of this project is in `.solo-lab/feishu/space.md`, and the two flows of a project task side by side in `.solo-lab/org/phases.md`.", "",
              "## The documents of packages: Feishu documents", "", spec.docs_tree(), ""]
    return "\n".join(parts)


def initial_pool(policy, name):
    """How many sessions of this role the pool opens at first."""
    return 1 if policy["agents"][name].get("fixed_session") else 0       # a lead, the router, the scribe: one session each


def grants_md(spec, task, policy):
    rows = []
    for name, pol in policy["agents"].items():
        s = spec.sequence(pol["sequence"])
        row = [name, s["cn"], spec.term("rank", pool_state.RANK_WORDS[pol["rank"]]),
               task["models"].get(name) or task["models"].get(pool_state.RANK_WORDS[pol["rank"]]) or "inherit", pol["limit"]]
        row.append(initial_pool(policy, name))
        rows.append(row + [s["roles"][name]["given"], "granted at the start, not evaluated yet"])
    head = spec.general_rules_heads()[2]
    cols = ["Configuration", "Team", "Rank", "Model", "Limit", "Initial pool", "Work it is trusted with (what it is given)", "State"]
    note = "The limit is how many sessions of this role the pool opens at most (the entry and the scribe can have only one claim each), the initial pool how many are opened with the pool."
    return "\n".join(["# Grants: configuration × kind of work", "",
                      "> A rule of the organisation: **%s** A configuration is one definition in `.claude/agents/`, with its model, prompt and tools; the work it is trusted with is the kind of package under “What it is given” of that rank. When it is settled anew by the results of an evaluation, change this table and the agent definition that goes with it: that is a change of the rules of the organisation, and the researcher signs it. %s" % (head, note), "",
                      orgspec.md_table(cols, rows), ""])


def pool_label(task, ids=None):
    """The prefix of every session title and the name of the sidebar section: pool.label,
    else the name of the Feishu project space."""
    m = (ids or {}).get("meegle") or {}
    label = (task["pool"].get("label") or m.get("space_name") or (task.get("feishu") or {}).get("meegle_space")
             or task["name"])
    if len(label) > 40 or re.search(r"[\[\]\n]", label):
        raise SetupError("The prefix of the session titles is the name of the Feishu project space, “%s”: it is longer than 40 characters or has square brackets. Write another prefix into pool.label of the task file" % label)
    return label


BRIEF_END = ", answer with one sentence, “Claimed %s”, end the turn and wait for messages that assign work."
PLAN_VERSION = 8
# what the researcher pastes into a session opened by hand ends with this: nobody else titles and files it
BY_HAND = (" I opened this session by hand. Set its title to “%s” with set_session_title. Then put it into the sidebar section “%s” with move_sessions; "
           "when there is no such section, make it first with create_section.")


def pool_entry(spec, task, policy, role, name, label):
    pol = policy["agents"][role]
    route = "python3.12 -I .claude/solo-lab/bin/pool.py"
    line = "Claim %s (session name %s)." % (role, name)
    title = "[%s] %s" % (label, name)
    return {
        "role": role, "name": name, "short": "{short}" if name == "{name}" else name.lower(),
        "title": title,
        "model": task["models"].get(role) or task["models"].get(pool_state.RANK_WORDS[pol["rank"]]) or "inherit",
        "brief": "%s First run %s claim %s --as %s and read the role text in the output%s" % (line, route, role, name, BRIEF_END % name),
        "opening": line + BY_HAND % (title, label),
        "background": "This directory is the agent organization of “%s”, run as a session pool: each role is a desktop session, work is assigned, delivered and registered by message, and CLAUDE.md of the project has the format of the headings. "
                      "You are %s (%s %s). Claim your role first; the role text in the output of the claim tells you your work. Work items and status blocks are on Feishu: do not keep a status in the conversation." % (
                          task["name"], name, pol["sequence_cn"], spec.term("rank", pool_state.RANK_WORDS[pol["rank"]])),
        "expect": "%s expect %s --role %s --desk <the desktop session ID that came back when the session was opened>" % (route, name, role),
    }


# 1.1.1: the scribe's writes at init are no longer part of its opening line. The pool opens without Feishu
# (the scribe only claims), and the session that initialises sends this once the project is bound: so a pool
# can be opened on its own, and a pool that fails to open has cost nothing on the Feishu side. 1.2.0 (problem 65):
# building the knowledge-base nodes is all of it, which keeps the tenant domain too; init registers no project task,
# the first one is opened when the researcher tells the entry what to do.
SCRIBE_WRITES = (
    "Do the writes at initialization: make the knowledge base nodes, and answer when they are done. Run all commands in the project directory, with python3.12 -I .claude/solo-lab/bin/ in front; "
    "onboarding.py only takes the time: when it reports an error, leave it out, the writes do not depend on it: "
    "onboarding.py start nodes; docs.py ensure-node all --apply; onboarding.py end nodes. "
    "Say in your answer how many nodes were made, how many were there already, and whether the link of the knowledge space is recorded; when a command fails, paste the error as it is, and do not try more than twice again.")


MODEL_TIERS = ("haiku", "sonnet", "opus", "fable")


def model_tier(model):
    """Where a model sits among the families; -1 when it cannot be told (inherit, an unknown id)."""
    text = str(model or "").lower()
    return next((i for i, word in enumerate(MODEL_TIERS) if word in text), -1)


def plan_entries(plan):
    """Every session of a pool plan, in the order they are opened."""
    return (plan or {}).get("sessions") or []


def pool_plan(spec, task, policy, seqs, ids=None):
    """.claude/solo-lab/pool-plan.json: the sessions of the pool, the entry first, then the router, the scribe and the
    coordinator of each other team. 1.3.0: the session that initialises opens every one of them. Until then a coordinator opened its task sessions
    and the entry the router and the scribe; auto mode stopped 15 of 23, for want of the researcher's own words in the
    conversation of the session that opened them, and none of the sessions opened where the researcher asked for the
    initialisation (12-26). `refills` has the row of each session a coordinator or the entry opens later. When no session can be
    opened, the researcher opens them by hand (`opening`)."""
    label = pool_label(task, ids)
    row = lambda role, name: pool_entry(spec, task, policy, role, name, label)
    sessions, refills = [], {}
    for seq in sorted(seqs, key=lambda x: x != "pmo"):     # the entry first
        lead = agent_name(seq, LEAD)
        members = [role for role, _ in spec.roles_of(seq)[1:]]
        opened = [lead] + (members if seq == "pmo" else [])                 # the router and the scribe, one session each
        sessions += [row(role, policy["agents"][role]["fixed_session"]) for role in opened]
        refills.update((role, row(role, "{name}")) for role in members)
    cap = task["pool"]["max_sessions"]
    plan = {"version": PLAN_VERSION, "project": task["name"], "label": label, "max_sessions": cap, "total": len(sessions),
            "scribe_writes": SCRIBE_WRITES, "sessions": sessions, "refills": refills}
    if plan["total"] > cap:
        raise SetupError("Opening the pool takes %d sessions, more than pool.max_sessions=%d of the task file: raise max_sessions. "
                         "Change the file given to --task; when --task was not given, copy .solo-lab/task.json to a place outside the project directory and change it there, "
                         "then run init --task <changed file> --apply" % (plan["total"], cap))
    return plan


# What each section of .solo-lab/spec/spec.md and .solo-lab/spec/eval-protocol.md asks for, until the interview fills it in.
SECTION_HINTS = {
    "metric_seed": "<the name of the metric and which way is better, on which split it is computed; how several seeds make one score; how much better counts, and by which test or confidence interval; which guardrail metrics must not get worse; which score is looked at while optimising and which goes into the final report>",
    "eval_seed": "<in one sentence: which data, how it is scored, who can see what while candidates are improved>",
}


def spec_files(spec, task, seqs):
    sign = "The requirements doc, the spec, the permission policy and the like are signed by the researcher"
    for item in spec.rules.get("only_humans", []):
        if item.startswith("Sign: "):
            sign = item
    req = "\n\n".join("## %s\n\nNone" % h for h in ("The problem and who has it", "How it is done today", "What counts as success (written down beforehand)",
                                                 "What must not change", "When to stop", "Trying it out"))
    common = {"project": task["name"], "sign_rule": sign, "req_sections": req,
              "spec_drafting": "%s drafts it after interviewing the researcher" % spec.lead("alg") if "alg" in seqs
                               else "this project has no Algorithm team, so the researcher writes it",
              "eval_drafting": "%s drafts it after interviewing the researcher" % spec.lead("quality"), **SECTION_HINTS}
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
        items.append(spec.render(item))
    return bullets(items) if items else "- None"


def feishu_readme(task, ids):
    m = ids.get("meegle") or {}
    meegle, wiki = space_names(task, ids)
    line = "Feishu project “%s” (project_key %s); knowledge space “%s”." % (meegle, m.get("project_key") or "to be filled in", wiki)
    return render(scaffold("feishu/README.md.tmpl"), {"space_line": line})


# ---------------------------------------------------------------- plan
class Plan:
    def __init__(self):
        self.files = {}      # rel -> (content, executable, keep_existing)
        self.decided = {}    # rel -> what to do with a kept file that differs, decided from its content
        self.notes = []
        self.manifest = {}


def build_plan(target, task_path, seq_arg):
    spec = orgspec.OrgSpec()
    problems = spec.validate()
    if problems:
        raise SetupError("The rules file has problems, fix them first:\n" + "\n".join(problems))
    task = load_task(task_path)
    refuse_other_runtime(target)
    seqs = pick_sequences(spec, seq_arg)
    ids = load_ids(target)
    risk, note = resolve_risk(target)
    plan = Plan()
    plan.notes.append(note)
    if not (ids.get("meegle") or {}).get("project_key"):
        plan.notes.append("Reminder: this project is not bound to a Feishu space yet. After the initialisation run `space.py feishu --target <project directory> --live`, look at how the space of the task file matches, and add --apply once it is checked; until it is bound, the ledger scripts do not work.")
    policy = build_policy(spec, task, seqs)
    f = plan.files

    def put(rel, content, executable=False, keep=False):
        f[rel] = (content, executable, keep)

    put("CLAUDE.md", claude_md(spec, task, ids, policy))
    put(".claude/settings.json", dump_json(build_settings(task, risk, policy)))
    put(".claude/hooks/policy.json", dump_json(policy))
    put(".claude/hooks/lark-risk.json", dump_json(risk))
    for script in HOOK_SCRIPTS:
        put(".claude/hooks/" + script, scaffold("hooks/" + script), script not in ("feishu_cmd.py", "dialogs.py"))
    for script in SHARED_HOOK_SCRIPTS:
        put(".claude/hooks/" + script, read_text(os.path.join(HERE, script)))
    for seq in seqs:
        for name, rank in spec.roles_of(seq):
            content = pmo_file(spec, name, task, policy) if seq == "pmo" else agent_file(spec, seq, rank, task, policy)
            put(".claude/agents/%s.md" % name, content)
    for script in BIN_SCRIPTS:
        put(".claude/solo-lab/bin/" + script, read_text(os.path.join(HERE, script)), True)
    for name in ("rules.json", orgspec.TERMS_FILE, "contract.json", "irreversible.json", "data.json"):
        put(".claude/solo-lab/orgspec/" + name, read_text(os.path.join(orgspec.ORGSPEC_DIR, name)))
    for name in orgspec.template_names():
        put(".claude/solo-lab/templates/" + name, read_text(orgspec.template_path(name)))
    put(ledger_core.GENERAL_PAGE, read_text(os.path.join(PLUGIN_ROOT, "skills", "general-task", "SKILL.md")))
    put(".claude/solo-lab/pool-plan.json", dump_json(pool_plan(spec, task, policy, seqs, ids)))
    plan.notes.append("Open the pool once init and the binding are both done: `pool.py open --target <project directory>` prints the list of sessions to open.")
    put(".solo-lab/org/org.md", org_md(spec, seqs, task))
    put(".solo-lab/org/grants.md", grants_md(spec, task, policy))
    put(".solo-lab/org/decisions.md", render(scaffold("org/decisions.md.tmpl"), {"deviations": deviations_text(spec)}))
    snap, bound = load_json_file(os.path.join(target, project_paths.HOME, "feishu", "space.json")), space.binding_of(ids)
    if snap and bound["types"]:                    # a bound project: the flows as its snapshot has them, the rules as
        put(".solo-lab/org/phases.md", space.phases_md(spec, snap, bound), keep=True)     # they read now, so a reworded rule does not stay
        plan.decided[".solo-lab/org/phases.md"] = "regen"
    else:
        put(".solo-lab/org/phases.md", space.phases_md(spec), keep=True)
    for rel, content in spec_files(spec, task, seqs).items():
        put(rel, content, keep=rel != ".solo-lab/task.json")
    if not task["editable_paths"]:
        plan.notes.append("Reminder: the task file has no editable_paths, so the Engineering team cannot change any code.")
    if not task["protected_paths"]:
        plan.notes.append("Reminder: the task file has no protected_paths, so the evaluation scripts and evaluation sets are not protected as read-only.")
    for key in ("editable_paths", "protected_paths"):
        for p in task[key]:
            if not re.search(r"[*?\[]", p) and os.path.isdir(os.path.join(target, p)):
                plan.notes.append("Reminder: %s has %s, which is a directory; write %s/** to cover the files in it." % (key, p, p))
    put(".solo-lab/feishu/README.md", feishu_readme(task, ids))
    put(".solo-lab/packages/README.md", scaffold("packages/README.md.tmpl"))
    for seq in seqs:
        put(".solo-lab/packages/drafts/%s/.gitkeep" % seq, "")
    put(".solo-lab/packages/sent/.gitkeep", "")
    put(".solo-lab/inbox/README.md", scaffold("inbox/README.md.tmpl"))
    # 1.1.8: init makes no runs/. It is the sessions' workspace, and what its README said is in CLAUDE.md
    plan.manifest = {
        "plugin": "solo-lab", "plugin_version": plugin_version(),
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
        elif rel in plan.decided:                      # .solo-lab/org/phases.md: regen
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


# The hook scripts import pool.py, feishu_cmd.py and dialogs.py from their own directory: a project runs them all from
# one version, or the inbox hook may fail on every prompt.
HOOK_CODE = tuple(".claude/hooks/" + s for s in HOOK_SCRIPTS + SHARED_HOOK_SCRIPTS)
GUARD_PAIR = (".claude/hooks/guard.py", ".claude/hooks/policy.json")


def pair_problem(target):
    """What a guard.py and a policy.json of different versions do, or None when they go together."""
    gv, pv = disk_guard_version(target), disk_policy_version(target)
    if gv is None or pv is None or gv == pv:
        return None
    if gv < pv:
        return ("guard.py and policy.json do not fit together: guard.py is version %s, older than version %s of policy.json. The hook denies nothing for it, but an old guard is running on new rules, "
                "and some hard rules have changed without a word. Merge .claude/hooks/guard.py.new in a terminal outside Claude, then run init again" % (gv, pv))
    return ("guard.py and policy.json do not fit together: guard.py is version %s, newer than version %s of policy.json, and the hook denies everything. "
            "Merge .claude/hooks/policy.json.new in a terminal outside Claude, then run init again" % (gv, pv))


POLICY_VERSION = 18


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
        raise SetupError("This version of the plugin needs Python %d.%d or later, and this is %s: start the command with %s instead (%s -I <plugin directory>/scripts/setup.py …); "
                         "if this machine does not have it, install it first, for example with brew install python@3.12" % (
                             MIN_PYTHON + (".".join(str(x) for x in found), PYTHON, PYTHON)))


def space_gap(target):
    """What has to be there before the scribe writes anything at init: the project space is bound and there is a
    knowledge space. None when both are."""
    ids = load_json_file(os.path.join(target, project_paths.HOME, "feishu", "ids.json")) or {}
    meegle = ids.get("meegle") or {}
    if not (meegle.get("bound_at") and meegle.get("types")):
        return "The Feishu project space is not bound yet: run space.py feishu --target <project directory> --live, then add --apply once it is checked"
    if not (ids.get("wiki") or {}).get("space_id"):
        return "There is no knowledge space yet: run space.py feishu --target <project directory> --live --apply, which makes one when none has the name"
    return None


def feishu_gaps(target, seqs):
    """What the project still lacks on the Feishu side, read from .solo-lab/feishu/ids.json: the project
    space binding, then the knowledge space (space_gap), then the node skeleton."""
    gap = space_gap(target)
    if gap:
        return [gap]
    nodes = ((load_json_file(os.path.join(target, project_paths.HOME, "feishu", "ids.json")) or {}).get("wiki") or {}).get("nodes") or {}
    missing = [k for k in orgspec.OrgSpec().node_keys() if not (nodes.get(k) or {}).get("node_token")]
    if missing:
        return ["%d knowledge base nodes are still missing (%s): the scribe makes them all with docs.py ensure-node all" % (
            len(missing), ", ".join(missing[:6]) + (" and more" if len(missing) > 6 else ""))]
    return []


# 1.2.0: where the tenant domain comes from, which the knowledge space's link is made of (docs.keep_tenant)
TENANT_LATER = "the scribe records the tenant domain in .solo-lab/feishu/ids.json when it makes the knowledge base nodes"


def scribe_gaps(target, seqs):
    """What the scribe's writes at init still leave (1.2.0: the knowledge-base nodes, which keep the tenant domain
    too): feishu_gaps, then the tenant domain. [] when they are done."""
    gaps = feishu_gaps(target, seqs)
    if gaps:
        return gaps
    ids = load_json_file(os.path.join(target, project_paths.HOME, "feishu", "ids.json")) or {}
    if not (ids.get("wiki") or {}).get("tenant_domain"):
        return ["The link of the knowledge space is not recorded yet: %s; ask the scribe to run docs.py ensure-node all --apply again, which, when all nodes are there, only reads the information of one node" % TENANT_LATER]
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


TASK_SCOPES = ("task:task:read", "task:task:write", "task:tasklist:read", "task:tasklist:write")   # 1.1.6: a researcher to-do has a Feishu task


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
        missing.append("the Feishu project space is not bound yet")
    if w.get("space_id") and w.get("tenant_domain"):
        out["FEISHU_WIKI_URL"] = "https://%s/wiki/space/%s" % (w["tenant_domain"], w["space_id"])
    else:
        missing.append("the link of the knowledge space cannot be put together yet: %s" % TENANT_LATER)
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
        raise SetupError("%s is not valid JSON" % path)
