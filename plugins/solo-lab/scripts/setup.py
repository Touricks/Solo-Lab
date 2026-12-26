#!/usr/bin/env python3
"""Initialise a project directory for the agent organisation (the plugin's init step).

    python3.12 -I scripts/setup.py announce --target DIR [--name NAME | --task task.json] [--sequences ...]
    python3.12 -I scripts/setup.py init --target DIR [--task task.json] [--sequences product,alg,...] [--apply]
    python3.12 -I scripts/setup.py login [--wait]
    python3.12 -I scripts/setup.py env --target DIR [--apply]

What the project should look like is setup_core.py's. The checks are check.py (precheck, check), the binding
to the Feishu space is space.py (feishu, template), the list of sessions to open is pool.py open.

announce says what an initialisation is about to create: the project space and the knowledge
space by name, the knowledge-base nodes, the sessions and the files in the project directory (1.2.0:
no project task, the first one is opened when the researcher tells the entry what to do), and what he
is to do on the way (1.3.0: the message and the click that trust the directory, where init will wait for that).
It reads local files only and writes nothing.

init renders agents, project settings (permissions and hooks), CLAUDE.md, .solo-lab/org/,
.solo-lab/packages/, .solo-lab/inbox/, .solo-lab/spec/ and a copy of the plugin's scripts and rules into
.claude/solo-lab/. Without --apply it only previews. Existing files are never
overwritten: a different version goes next to them as <file>.new. Running it
twice with the same inputs writes nothing. In a directory that was initialised
before, init without --task goes by the task file in effect, the one the last
init wrote into the project (.solo-lab/task.json)
(1.1.8: the task file the project was first set up from may have fallen behind,
and an upgrade run from it took the read-only paths off the evaluation set).
The sequences are the ones enabled then unless --sequences names them, with --task
or without: a changed task file is no wish for more sequences.
In a directory that waits for the researcher's trust, init --apply ends with the
session to open for it (1.3.0, pool_open.trust_next).

No project of 1.2.x or earlier is upgraded: init, announce and env refuse one bound for an older contract
(setup_core.old_project) and one in the layout until 1.1.7, the five directories at the project's root
(setup_core.old_layout_keys), before anything is read or written.

Every role runs as a desktop session the researcher can see (the session pool): init adds
the pool hooks and .claude/solo-lab/pool-plan.json. A task file may say "mode": "pool"; any
other mode is refused.

login starts a device-code login of the command-line tool whose login is gone and prints a
QR code and a link for the researcher; --wait reads the login back. No device code, password
or token is printed. env writes the links of the project space and the knowledge space into
the project's .env and touches no other line of it.
Python 3.12 standard library only (1.0.12: until then 3.9, the python3 macOS ships).
"""
import argparse
import contextlib
import datetime
import difflib
import io
import json
import os
import re
import stat
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import orgspec  # noqa: E402
import setup_core  # noqa: E402
import project_paths  # noqa: E402
import pool  # noqa: E402
import pool_open  # noqa: E402

def load_task(path):
    return setup_core.load_task(path)


def project_dir(path):
    """The directory to initialise, as an absolute path: not the home directory, not the root."""
    target = os.path.abspath(path)
    if os.path.realpath(target) in (os.path.realpath(os.path.expanduser("~")), os.path.realpath(os.sep)):
        raise setup_core.SetupError("Do not initialise in the home directory or the root directory: take a directory that holds only this project")
    return target


# what init writes into the project directory, by top-level name
LOCAL_TOPS = ("CLAUDE.md", ".claude/", "%s/" % project_paths.HOME)      # 1.1.8: runs/ is the sessions' own, init makes none
TASK_IN_EFFECT = ".solo-lab/task.json"      # the task file init writes into the project: what its policy and texts came from
FROM_EFFECT = "Task file: without --task, the one in effect since this directory was last initialised, %s%%s." % TASK_IN_EFFECT
SAME_SEQUENCES = "; the teams enabled are those of last time as well"
KEPT_SEQUENCES = "Teams enabled: without --sequences, those enabled when this directory was last initialised: %s."
FEWER_SEQUENCES = "Teams enabled: --sequences does not name %s, enabled last time, so from now on they are not. To keep one, write it into --sequences too."
NOT_YET = "This directory was never initialised and has no task file in effect: the first time, name the task file with --task"
PREVIEW = "This is a preview, and no file was written. "


gone = None                                        # the stdout whose reader went away, once one has


def emit(text=""):
    """Print, and take a reader that went away (init ... | head) for what it is: no failure of the command. The
    lines of a run that has changed the project go through here, and what is said of one that failed.
    stdout then points nowhere, so that the flush when Python ends does not turn the exit code either.
    Returns whether the text was written. False from the first line that was not: what is printed after that
    goes nowhere, so nothing more is tried. False too where there is no stdout (closed before the command
    started, >&-): this raised until the review of 1.1.8. main goes by the answer when it has an error to say."""
    global gone
    out = sys.stdout
    if out is None or out is gone:
        return False
    try:
        print(text)
        out.flush()
        return True
    except BrokenPipeError:
        reader_gone(out)
        return False


def reader_gone(out):
    """The reader of this stdout went away: remember it, and point the descriptor nowhere, so that what is still
    buffered does not raise again when Python ends and turn the exit code."""
    global gone
    gone = out
    try:
        fd = out.fileno()
    except (AttributeError, OSError, ValueError):
        return
    null = os.open(os.devnull, os.O_WRONLY)
    os.dup2(null, fd)
    os.close(null)


def previewed(show):
    """Print a preview. A reader that went away while it was printed (init ... | head) is no failure of it:
    nothing was to be written, and the lines that were read are the ones the reader wanted. Left to main, this
    was said as an error on stderr after the review of 1.1.8 had errors go there when stdout is gone, and a
    preview that had gone well read as one that had not."""
    try:
        show()
        if sys.stdout is not None:                     # what is left in the buffer too, here where the error is caught:
            sys.stdout.flush()                         # written as Python ended, it turned the exit code to 120
    except BrokenPipeError:
        reader_gone(sys.stdout)


def tell(said):
    """Print in one piece what a run kept back while it was writing to the project."""
    if said.getvalue().strip():
        emit(said.getvalue().rstrip("\n"))


def in_effect(target):
    """The task file a directory that was initialised before goes by when a command names none: the one init
    wrote into it. None for a directory that was not initialised."""
    known = os.path.join(target, *TASK_IN_EFFECT.split("/"))
    return known if os.path.isfile(known) else None


def enabled_before(target):
    """The sequences the last init enabled here, as --sequences takes them, from the manifest; None for a
    directory that was not initialised, where every sequence is enabled. A command goes by them whenever
    --sequences names none. Until the review of 1.1.8 only one without --task did: a project of two sequences
    that was given a changed task file, which is how a setting is changed, came out with all seven."""
    return ",".join(setup_core.enabled_sequences(target) or []) or None


def announce(target, name=None, task_path=None, seq_arg=None):
    """`setup.py announce`: what the researcher's opening sentence lets this initialisation create,
    said once before anything is made. The counts come from the rules and the pool plan, the names
    from the task file when there is one, else from the project's name. Reads local files only.
    A project in the layout until 1.1.7 is refused as init refuses it: taken for a directory nobody initialised,
    it was told a list of spaces and sessions to create anew. A project bound by 1.2.x or earlier is refused before that."""
    old = setup_core.old_project(target)
    if old:
        raise setup_core.SetupError(old)
    stale = setup_core.old_layout_keys(target)
    if stale:
        raise setup_core.SetupError(setup_core.not_migrated(stale))
    spec = orgspec.OrgSpec()
    known = in_effect(target)
    again = not task_path and bool(known)
    if task_path or again:                         # initialised before and no file named: the settings it was initialised with
        task = load_task(task_path or known)
        seq_arg = seq_arg or enabled_before(target)
    else:
        setup_core.refuse_other_runtime(target)
        name = (name or "").strip()
        if not name:                               # a directory's name is no project's name: it may not follow any rule
            raise setup_core.SetupError("There is no project name yet: ask the researcher what the project is called, then pass it with --name. When the researcher gave only the name of the Feishu project space or the knowledge space,"
                             " use that one. It becomes the name of the project and of both spaces and the prefix of the session titles; the name of the directory is not used in its place")
        task = setup_core.parse_task({"name": name, "description": "To be filled in at the project interview", "feishu": {"meegle_space": name}})
    setup_core.refuse_other_runtime(target)
    seqs = setup_core.pick_sequences(spec, seq_arg)
    policy = setup_core.build_policy(spec, task, seqs)
    ids = setup_core.load_ids(target)
    plan = setup_core.pool_plan(spec, task, policy, seqs, ids)
    asks = ["scan a QR code when the login of a Feishu command-line tool has run out"]
    if not setup_core.has_plugin_hooks(target) or pool.trust_pending(target):   # init will wait for his trust (I1)
        asks.append("once the project files are written, open the session I give you, send a message there, and in the Trust this workspace? dialog that comes up click Trust workspace"
                    " (Cancel is the one selected by default), to trust this directory")
    asks.append("click when the app asks for a confirmation")
    print("Tell the researcher what the list below says, in the researcher's language: every line, nothing left out and nothing added, with names and button names copied as they are. Run the next command only after it is sent.")
    print("")
    print("\n".join([
        "To be made (what is already there is used, not made again):",
        "- 1 Feishu project space: %s, made from the template" % setup_core.space_names(task, ids)[0],
        "- 1 Feishu knowledge space: %s" % setup_core.space_names(task, ids)[1],
        "- %d knowledge base nodes" % len(spec.node_keys()),
        "- %d desktop sessions, 1 sidebar section: %s" % (plan["total"], plan["label"]),
        "- in the project directory %s: %s, and the two lines with links in .env" % (target, ", ".join(LOCAL_TOPS)),
        "What you do on the way: %s." % "; ".join(asks),
        "Permission mode: in auto mode the sessions open without a click. Auto mode may hold some of them back. Those open in a second step, here in this session: I tell you which ones, and you tell me to open them. "
        "In bypass mode the app asks you to confirm each session it opens, %d times for this pool." % plan["total"],
        "Anything other than making new things (deleting, overwriting, changing what is there, changing who it is shared with) stops and asks you first."]))
    if again:
        print("This directory was initialised before: the names and the number of sessions come from its %s." % TASK_IN_EFFECT)
    return 0


LABELS = {"create": "new", "same": "same, skipped", "chmod": "made executable", "update": "updated (nobody changed it since it was last generated)",
          "new": "changed here, the new version goes to .new", "paired": "goes with the file that was changed, so its new version goes to .new too",
          "pending": "content differs, .new already there", "kept": "already there, kept up by the researcher, not touched",
          "regen": "updated (generated again from the space snapshot and the current rules)"}


def manifest_text(plan, acts):
    m = dict(plan.manifest)
    m["pending_new"] = sorted(rel for kind, rel, _ in acts if kind in ("new", "pending", "paired"))
    files = dict(m["files"])
    for kind, rel, current in acts:                  # a paired file keeps its old hash: once its partner is
        if kind == "paired" and current is not None:  # merged, the next init updates it in place
            files[rel] = setup_core.sha256(current)
    m["files"] = files
    return setup_core.dump_json(m)


def report(target, plan, acts, apply):
    """What an init changes in target."""
    print("Target directory: %s" % target)
    for n in plan.notes:
        print(n)
    counts = {}
    for kind, rel, current in acts:
        counts[kind] = counts.get(kind, 0) + 1
        if kind in ("same", "kept"):
            continue
        print("  [%s] %s" % (LABELS[kind], rel))
        if kind in ("new", "update", "paired", "regen"):
            diff = difflib.unified_diff((current or "").splitlines(True), plan.files[rel][0].splitlines(True),
                                        rel, rel + ".new", n=1)
            print("".join("      " + line for line in list(diff)[:60]), end="")     # print: nothing where there is no stdout
    print("In all: " + ", ".join("%s %d" % (LABELS[k], v) for k, v in sorted(counts.items())))
    paired = {rel for kind, rel, _ in acts if kind == "paired"}
    if paired.intersection(setup_core.HOOK_CODE):
        print("Reminder: the hook scripts in .claude/hooks/ share pool.py, so they are replaced together or not at all: merge the one that was changed here, put the other .new files in place with it, then run init again. "
              "With only some of them replaced, old and new scripts run side by side, and the inbox hook may fail on every turn.")
    on_disk = setup_core.disk_policy_version(target)
    if paired.intersection(setup_core.GUARD_PAIR) and on_disk is not None and on_disk != setup_core.POLICY_VERSION:
        print("Reminder: guard.py and policy.json are updated as a pair. Merge both .new files, then run init again. With only guard.py.new merged, the hook denies everything; "
              "with only policy.json.new merged, the old guard runs on the new rules, and some hard rules change without a word.")
    problem = setup_core.pair_problem(target)
    if problem:
        print("Reminder: " + problem)
    if not apply:
        print(PREVIEW + "Add --apply to write.")


def apply_plan(target, plan, acts):
    written = 0
    for kind, rel, _ in acts:
        path = os.path.join(target, rel)
        if kind in ("create", "new", "update", "paired", "regen"):
            content, executable, _ = plan.files[rel]
            dest = path + ".new" if kind in ("new", "paired") else path
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "w", encoding="utf-8") as fh:
                fh.write(content)
            if executable:
                os.chmod(dest, os.stat(dest).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
            written += 1
        elif kind == "chmod":
            os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
            written += 1
    mpath = os.path.join(target, ".claude", "solo-lab", "manifest.json")
    text = manifest_text(plan, acts)
    if not (os.path.isfile(mpath) and setup_core.read_text(mpath) == text):
        os.makedirs(os.path.dirname(mpath), exist_ok=True)
        with open(mpath, "w", encoding="utf-8") as fh:
            fh.write(text)
        written += 1
    print("Written in %d places." % written)
    return written


def plan_for(target, task_arg, seq_arg):
    """(plan, what it changes) of an init in target. With no task file named, the one in effect (1.1.8: an
    upgrade goes by what is in effect). With no sequences named, the ones the last init enabled, whether a
    task file is named or not; every sequence in a directory that was not initialised. Sequences that are named
    are the whole list, not ones to add: those enabled before and not named now are said by name, since a run
    that followed one error after another to "--sequences product,pmo,quality" dropped a fourth without a word."""
    task_path = task_arg or in_effect(target)
    if not task_path:
        raise setup_core.SetupError(NOT_YET)
    before = enabled_before(target)
    plan = setup_core.build_plan(target, task_path, seq_arg or before)
    head = []
    if not task_arg:
        head.append(FROM_EFFECT % ("" if seq_arg else SAME_SEQUENCES))
    elif before and not seq_arg:
        head.append(KEPT_SEQUENCES % before.replace(",", ", "))
    dropped = [s for s in (before or "").split(",") if s and s not in plan.manifest["sequences"]] if seq_arg else []
    if dropped:
        head.append(FEWER_SEQUENCES % ", ".join(dropped))
    plan.notes[:0] = head
    return plan, setup_core.actions_for(target, plan)


def init_cmd(target, task_arg, seq_arg, apply):
    """`setup.py init`. With --apply nothing is printed until the files are written: what there is to say is kept
    and said afterwards, in one piece, to a reader that may have gone. Printed as it went, the diffs of an
    upgrade filled the pipe of `init --apply | head`, the error that came back ended the run before a file was
    written, and nothing on the screen or in the exit code of the pipe said so. All of it is still said, the
    files and their diffs too: the skill runs --apply without a preview, and this is the one place they show.
    No project of 1.2.x or earlier is upgraded: one bound for an older contract, or in the layout until 1.1.7, is refused
    before anything is read or written; it would come out half upgraded."""
    old = setup_core.old_project(target)
    if old:
        raise setup_core.SetupError(old)
    stale = setup_core.old_layout_keys(target)
    if stale:
        raise setup_core.SetupError(setup_core.not_migrated(stale))
    plan, acts = plan_for(target, task_arg, seq_arg)
    if not apply:
        previewed(lambda: report(target, plan, acts, False))
        return 0
    said = io.StringIO()
    try:
        with contextlib.redirect_stdout(said):
            report(target, plan, acts, True)
            if not setup_core.has_plugin_hooks(target):    # 1.1.11: the hooks go into this directory for the first time;
                pool.await_trust(target, os.environ.get(pool.SESSION_ENV), os.environ.get(pool.DESK_ENV))  # before the files: a run
            apply_plan(target, plan, acts)                 # that fails halfway still waits
            then = pool_open.trust_next(target)
            if then:
                print(then)
    finally:                                               # a run that failed: what it did until then, before the error
        tell(said)
    return 0


# --------------------------------------------------------------- login
LOGIN_WAIT = 300
MEEGLE_HOSTS = {"feishu": "project.feishu.cn", "lark": "project.larksuite.com"}


def needs_login():
    """(tools whose login is gone, the meegle host this tenant uses)."""
    out = []
    code, text, _ = setup_core.run(["lark-cli", "auth", "status"])
    try:
        doc = json.loads(text)
    except ValueError:
        doc = {}
    if not setup_core.lark_user_ready(doc)[0]:
        out.append("lark-cli")
    code, _, _ = setup_core.run(["meegle", "auth", "status"])
    if code != 0:
        out.append("meegle")
    return out, MEEGLE_HOSTS.get(doc.get("brand"), MEEGLE_HOSTS["feishu"])


def login_state():
    """(a directory of this user's own under /tmp, the file of pending logins). lark-cli auth
    qrcode only writes under the current directory, /tmp or ~/files. Device codes stay in that
    file, readable by the user only, and go when the login ends."""
    d = "/tmp/solo-lab-login-%d" % os.getuid()
    try:
        os.mkdir(d, 0o700)
    except FileExistsError:
        pass
    st = os.lstat(d)
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid() or stat.S_IMODE(st.st_mode) & 0o077:
        raise setup_core.SetupError("%s is not a directory that only you can read and write, so no temporary login file goes there: delete it and try again" % d)
    return d, os.path.join(d, "pending.json")


def start_login(cli, host):
    """Start a device-code login: {url, expires_at, the codes the poll needs}. What the tool
    prints goes nowhere else."""
    if cli == "lark-cli":
        cmd, keys, links = ["lark-cli", "auth", "login", "--no-wait", "--json"], ("device_code",), ("verification_url",)
    else:
        cmd = ["meegle", "auth", "login", "--device-code", "--phase", "init", "--host", host, "--format", "json"]
        keys, links = ("device_code", "client_id"), ("verification_uri_complete", "verification_uri")
    code, out, _ = setup_core.run(cmd, 60)
    try:
        doc = json.loads(out) if code == 0 else {}
    except ValueError:
        doc = {}
    url = next((doc[k] for k in links if doc.get(k)), None) if isinstance(doc, dict) else None
    if not url or not all(doc.get(k) for k in keys):
        raise setup_core.SetupError("The device-code login of %s could not be started (exit code %s): the researcher runs its auth login in a terminal to see why" % (cli, code))
    until = datetime.datetime.now().astimezone() + datetime.timedelta(seconds=int(doc.get("expires_in") or 600))
    return dict({k: doc[k] for k in keys}, url=url, expires_at=until.isoformat(timespec="seconds"))


def poll_login(cli, info, seconds):
    """Wait for the researcher to authorise; the answer is read back from auth status, not from here."""
    if cli == "lark-cli":
        setup_core.run(["lark-cli", "auth", "login", "--device-code", info["device_code"]], seconds)
    else:
        setup_core.run(["meegle", "auth", "login", "--device-code", "--phase", "poll", "--device-code-value", info["device_code"],
             "--client-id", info["client_id"], "--expires-in", str(max(int(seconds), 5)), "--interval", "5", "--format", "json"],
            seconds + 10)


def save_pending(path, pending):
    if not pending:
        if os.path.lexists(path):
            os.remove(path)
        return
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(pending, f)


def login(wait=False, timeout=LOGIN_WAIT):
    """Log meegle and lark-cli in by device code: this starts the login and prints a QR code
    and a link for the researcher; `--wait` polls until he has authorised. The session never
    sees a password, a verification code or a token, and no device code is printed."""
    d, path = login_state()
    pending = setup_core.load_json_file(path) or {}
    left = lambda info: (datetime.datetime.fromisoformat(info["expires_at"]) - datetime.datetime.now().astimezone()).total_seconds()
    if not wait:
        need, host = needs_login()
        if not need:
            save_pending(path, {})
            print("lark-cli and meegle are both logged in; there is nothing to do.")
            return 0
        for cli in need:
            info = start_login(cli, host)
            png = os.path.join(d, "%s.png" % cli)
            code, _, _ = setup_core.run(["lark-cli", "auth", "qrcode", info["url"], "-o", png])
            info["qrcode"] = png if code == 0 and os.path.isfile(png) else None
            pending[cli] = info
            save_pending(path, pending)
            print("%s: ask the researcher to scan the QR code or open the link and authorise it; valid for %d minutes." % (cli, (max(left(info), 0) + 59) // 60))
            print("  QR code image: %s" % (info["qrcode"] or "could not be made, use the link"))
            print("  Link: %s" % info["url"])
        print("Send the researcher the QR code images and the links. Once the researcher has authorised them, run setup.py login --wait to read the login back.")
        return 0
    if not pending:
        print("No login is pending: run setup.py login first.")
        return 2
    deadline = time.monotonic() + timeout
    for cli, info in pending.items():
        budget = min(deadline - time.monotonic(), left(info))
        if budget > 0:
            poll_login(cli, info, budget)
    still, _ = needs_login()
    code = 0
    for cli in list(pending):
        info = pending[cli]
        if cli not in still:
            print("%s: logged in." % cli)
        elif left(info) <= 0:
            print("%s: the authorisation timed out, and this QR code is no longer valid; run setup.py login again." % cli)
            code = 1
        else:
            print("%s: not authorised yet; the QR code is valid for another %d minutes. Once the researcher has authorised it, run setup.py login --wait again." % (cli, (left(info) + 59) // 60))
            code = 1
            continue
        if info.get("qrcode") and os.path.isfile(info["qrcode"]):
            os.remove(info["qrcode"])
        del pending[cli]
    save_pending(path, pending)
    return code


# ----------------------------------------------------------------- env
ENV_HEAD = "# solo-lab: generated from .solo-lab/feishu/ids.json"
ENV_OURS = re.compile(r"^\s*(?:export\s+)?(?:FEISHU_PROJECT_URL|FEISHU_WIKI_URL)\s*=")


def env_text(current, values):
    """A .env with our lines set. Every other line stays as it was and where it was."""
    kept = [line for line in (current or "").split("\n") if line.strip() != ENV_HEAD and not ENV_OURS.match(line)]
    while kept and not kept[-1].strip():
        kept.pop()
    return "\n".join(kept + ([""] if kept else []) + [ENV_HEAD] + ["%s=%s" % kv for kv in values.items()]) + "\n"


def env_cmd(target, apply):
    """Write the two links into the project's .env. Only these lines are shown or changed."""
    stale = setup_core.old_layout_keys(target)     # the binding of the layout until 1.1.7 is not where it is read
    old = setup_core.old_project(target) or (setup_core.not_migrated(stale) if stale else None)
    if old:
        print("Error: %s" % old)
        return 1
    values, missing = setup_core.env_values(target)
    if missing:
        print("Error: %s." % "; ".join(missing))
        return 1
    current = setup_core.read_env(target)
    new = env_text(current, values)
    state = "new" if current is None else ("same" if new == current else "changed")
    print("[%s] .env" % {"new": "new", "same": "unchanged", "changed": "updated"}[state])
    for kv in values.items():
        print("  %s=%s" % kv)
    if not apply:
        print("This is a preview. Add --apply to write; the other lines of .env are neither changed nor shown.")
        return 0
    if state == "new":
        fd = os.open(os.path.join(target, ".env"), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(new)
    elif state == "changed":
        with open(os.path.join(target, ".env"), "w", encoding="utf-8", errors="surrogateescape") as f:
            f.write(new)
    print("Written: .env." if state != "same" else ".env is already like this; nothing was changed.")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Initialise the project directory of an agent organisation")
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("announce")
    p.add_argument("--target", required=True)
    p.add_argument("--name", help="name of the project; also the default name of both spaces and of the prefix of the session titles")
    p.add_argument("--task", help="task file: the project name, the names of the spaces and the number of sessions are read from it")
    p.add_argument("--sequences")
    p = sub.add_parser("init")
    p.add_argument("--target", required=True)
    p.add_argument("--task", help="task file; without it, the %s in effect since this directory was last initialised" % TASK_IN_EFFECT)
    p.add_argument("--sequences", help="the teams to enable, separated by commas; without it, those enabled when this directory was last initialised, or all of them when it never was")
    p.add_argument("--apply", action="store_true")
    p = sub.add_parser("login")
    p.add_argument("--wait", action="store_true", help="once the researcher has authorised: wait until the login is done and read it back")
    p.add_argument("--timeout", type=int, default=LOGIN_WAIT, help="the most seconds that --wait waits")
    p = sub.add_parser("env")
    p.add_argument("--target", required=True)
    p.add_argument("--apply", action="store_true")
    args = ap.parse_args(argv)
    try:
        setup_core.need_python()
        if args.cmd == "announce":
            return announce(project_dir(args.target), args.name, args.task, args.sequences)
        if args.cmd == "init":
            return init_cmd(project_dir(args.target), args.task, args.sequences, args.apply)
        if args.cmd == "login":
            return login(args.wait, args.timeout)
        if args.cmd == "env":
            return env_cmd(os.path.abspath(args.target), args.apply)
    except (setup_core.SetupError, ValueError, OSError) as e:
        # An error nobody can read on stdout is said on stderr. Until the review of 1.1.8 it went with the rest
        # to a reader that had gone: `init --apply | head` wrote no file and showed nothing but the first lines.
        if not emit("Error: %s" % e) and sys.stderr is not None:
            try:
                print("Error: %s" % e, file=sys.stderr)
            except OSError:
                pass
        return 2
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
