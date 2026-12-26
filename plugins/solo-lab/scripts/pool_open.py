#!/usr/bin/env python3
"""The sessions an initialisation opens. Run as pool.py open, where the plugin is installed: the list comes
from what setup_core.py knows about the project.

    python3.12 -I scripts/pool.py open --target DIR [--manual]
    python3.12 -I scripts/pool.py open --target DIR --wait SECONDS
    python3.12 -I scripts/pool.py open --target DIR --writes [--wait SECONDS]
    python3.12 -I scripts/pool.py trust --target DIR [--wait SECONDS | --session ID]
    python3.12 -I scripts/pool.py failed --target DIR [--add ID --name NAME [--reason R] | --done ID | --asked]

`pool.py open` prints, for the session that initialises, every session of the pool with its
title, model and opening line, and the claims so far (read only). That session opens them all
in the turn the researcher began (1.3.0): there the limits of the app on sessions that sessions
open themselves do not count, and auto mode has the researcher's own words to go by. One that is
refused all the same is opened there in a second step, when the researcher has asked for it.
--wait SECONDS waits until every session has claimed and the first turns are over. --manual
prints how the researcher opens the sessions by hand when that session cannot open any. While the
directory waits for the researcher's trust there is nothing to open yet: `pool.py open` lists
no session, names pool.py trust and returns 2; --manual prints its list all the same (1.3.0).
Opening the pool touches nothing in Feishu (1.1.1): the scribe's writes at init (the knowledge nodes, which
keep the tenant domain too; 1.2.0: no project task) are a step of their own, once the pool is open and the
project is bound. --writes prints what to send the scribe; --writes --wait SECONDS waits until it is done.
So a pool can be opened alone, to try the opening without creating anything in Feishu.
`pool.py trust` reads the app's log, before the pool is opened, for the researcher's trust of the
directory saved after its settings were last written, or after it went back to waiting for it (1.2.0,
trust_check), and waits for it that long with --wait (1.3.0). With --session it prints what the
researcher does in the session opened for that trust (1.3.0, trust_guide). `pool.py failed` keeps
the sessions opened here that the app did not start, for the one question at hand-over (1.2.0, failed_cmd).
Python 3.12 standard library only.
"""
import datetime
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import setup_core  # noqa: E402

TURN_RUNNING = ("busy", "unknown", "uncertain")       # a session whose turn is not over, as far as the hooks know
# 1.2.0 (problem 61): start_session reports a session opened even when the app could not start it; get_session shows
# it failed. Such a session is recorded (pool.py failed --add) and one of the same name opened in its place, once; at
# hand-over the researcher is asked once whether to archive them (the researcher 12-17: asked once at the hand-over). A session that
# failed for want of trust (TRUST_REQUIRED) says the directory is not trusted: any other fails the same way, so
# nothing more is opened until the trust is confirmed as before the pool (review 12-18).
TRUST_REQUIRED = "trust_required"
FAILED_SEEN = "the state is failed, or there is an error or an errorCategory"
FAILED_ADD = "pool.py failed --target <project directory> --add <session ID> --name <session name> --reason <errorCategory>"
FAILED_CHECK = ("Look at each with get_session (the session ID is the one that came back when you opened it). When " + FAILED_SEEN + ", the session did not start: run for each "
                + FAILED_ADD + " to record it. When the errorCategory is " + TRUST_REQUIRED + ", the directory is not trusted, and another session would not start either: "
                "open nothing more. First run pool.py trust --target <project directory> and do what it prints; when it returns 0, open another one of the same name, by the opening list, for each that has not claimed. "
                "For any other reason, open another one of the same name at once, by the opening list (start_session, detach_session, and run its expect with the new session ID that came back: "
                "the new pre-registration replaces the old one), then run this command again. When the replacement does not start either, record it too, and open no third one. "
                "Do not click Try again on a session that did not start, and do not archive it now: ask the researcher once, at the closing walkthrough, whether to archive them.")
# 1.3.0: auto mode checks every start_session, and what it goes by is the researcher's own words in the session that
# opens. One it refuses is asked for by name, here, and opened in the turn the researcher then begins.
SECOND_STEP = ("When auto mode or the app refuses to open one, go on with the others: do not try it again in this turn, and do not have another session open it. "
               "Once the others are open, tell the researcher here which ones are still missing, by name, and that auto mode held them back, and ask them to tell you here to open those. Then end the turn. "
               "When they have said it, run pool.py open --target <project directory> again and open the ones it lists as not claimed. "
               "When one is refused once more, the researcher opens it by hand: add --manual to the same command.")
FAILED_LEFT = ("The last sessions opened for %s are recorded as not started: they need no second look. When the reason is " + TRUST_REQUIRED + ", open another one once the trust is confirmed; "
               "one that did not start after a second try is not opened again, and is listed at the closing walkthrough.")
OPEN_AT_ONCE = 4               # a session waits 60 seconds for its pre-registration (pool_cmd.CLAIM_WAIT), and opening one takes about 3
WRITES_NEXT = ("run pool.py open --target <project directory> --writes and send the scribe the text it prints, as it says, "
               "then run pool.py open --target <project directory> --writes --wait 240.")


def unbound(target):
    """Why the scribe's writes at init cannot be done yet: the project space is not bound, or there is no
    knowledge space. None when both are there."""
    return setup_core.space_gap(target)


def writes_due(target):
    """The scribe's writes at init are still to do: a node is missing, or the tenant domain is not kept."""
    return bool(setup_core.scribe_gaps(target, setup_core.enabled_sequences(target)))


def after_open(target):
    """What follows a pool that is open: the scribe's writes at init when the project is bound and they are
    still to do, the check otherwise."""
    why = unbound(target)
    if why:
        return ("The project is not bound to Feishu yet: %s. When only the pool was to be opened, this is the end; to go on with the initialization, bind it, then have the scribe do its writes at initialization: %s" % (why, WRITES_NEXT))
    if writes_due(target):
        return "Go on with the scribe's writes at initialization: %s" % WRITES_NEXT
    return "The scribe's writes at initialization are done already. Go on and run check.py check --target <project directory> --live."


def own_mode(target):
    """The permission mode the hooks recorded for the session that runs this command; None when unknown."""
    import pool
    sid = os.environ.get(pool.SESSION_ENV) or ""
    return pool.load_session(target, sid).get("permission_mode") if sid else None


TRUST_FIRST = ("The researcher has not trusted this directory yet, and no session starts in it until they do. Open none. "
               "Run this first, and pool.py open again when it returns 0:\n   %s")
TRUST_BY_HAND = ("This directory is not trusted yet. When the researcher sends the opening line in the first session, "
                 "\"Trust this workspace?\" comes up. They click Trust workspace (Cancel is preselected), and the line goes through.")


def pool_checklist(target, manual=False):
    """`pool.py open`: how to open the pool, and the claims so far. 2 with no list while the directory waits for the
    researcher's trust, unless he opens the sessions by hand (manual). Reads only."""
    import pool
    plan = setup_core.load_json_file(os.path.join(target, ".claude", "solo-lab", "pool-plan.json"))
    policy = setup_core.load_json_file(os.path.join(target, ".claude", "hooks", "policy.json")) or {}
    if not policy.get("agents") or not plan:
        print("This project has no opening list yet: first run init --apply.")
        return 2
    if plan.get("version") != setup_core.PLAN_VERSION:
        print("The opening list was made by an earlier version of the plugin: run init --apply again.")
        return 2
    awaited = pool.trust_pending(target)
    if awaited and not manual:
        print(TRUST_FIRST % setup_core.plugin_command("pool.py", "trust", "--target", target))
        return 2
    pl, ok = pool.load(target)
    claimed = set(pl["claims"]) if ok else set()
    label, sessions = plan["label"], setup_core.plan_entries(plan)
    left = [e for e in sessions if e["name"] not in claimed]
    print("Opening list: %s (%d sessions in all, total limit %d). The prefix of the session titles, and the name of the sidebar section: %s" % (
        plan["project"], plan["total"], plan["max_sessions"], label))
    print("The session that initialises opens all of them. In its first turn each one only claims its role. In the sidebar they stand beside each other.")
    print("")
    if manual:
        print("Opening the pool by hand (for when the researcher's session cannot open sessions):")
        if awaited:
            print(TRUST_BY_HAND)
        print("The researcher opens a new session in the desktop app for each line below (New session, with this project as the directory and no worktree), picks the model in the brackets, and sends the line as the first message:")
        for i, e in enumerate(sessions, 1):
            print("%d. %s (%s, %s)%s" % (i, e["name"], e["model"], "claimed" if e["name"] in claimed else "not claimed", "" if e["name"] in claimed else ": " + e["opening"]))
        print("Each one claims its role, changes its title and goes into the sidebar section “%s” by itself. Once the pool is open, the scribe's writes at initialization are a step of their own: %s" % (label, WRITES_NEXT))
    else:
        if pool.mode_class(own_mode(target)) == "bypass" and left:
            # measured 2026-11-13: in bypass mode the app asks the user before every start_session, in whichever session calls it
            print("Note: this session is in bypass mode. In this mode the app asks the researcher to confirm each session that is opened, and the card comes up here. "
                  "The %d sessions still to be opened take %d clicks; this session stands still until each click." % (len(left), len(left)))
            if claimed:
                print("The sessions that are open already are in bypass mode too, and with another mode the messages between the new sessions and the old ones would be held back, so go on opening in this session. Before you do, tell the researcher: for each session that is opened, "
                      "click Allow once here.")
            else:
                print("Stop before you open the pool. Tell the researcher both ways below in full, in their language, and wait for their choice:")
                print("1. Change to auto mode: the researcher opens a new session in auto mode in the project directory and says “set this directory up with solo-lab”; it goes on from the opening of the pool, without clicks. This session ends here.")
                print("2. Stay in this session: go on opening; for each session that is opened, the researcher clicks Allow once here.")
            print("")
        print("- Open them yourself, in the order of the list, %d at a time. Each group takes three steps, in this order: 1. open them with the session tool start_session; 2. call detach_session on each, "
              "which moves it to the top level, beside this session; 3. run the expect of each with the desktop session ID that came back. A session can claim only after its expect, and gives up after a minute: do not open more before the expects have run." % OPEN_AT_ONCE)
        print("- The parameters of start_session: initiation is user_asked, context is fresh, use_worktree is false, and the permission mode stays empty (it is the one of this session); "
              "name, title, model, prompt and background go in as the table below has them. When the tool is not loaded yet, look it up with ToolSearch first. "
              "When model does not go in, leave it empty, and change it once the session is open; a model above that of this session does not take effect: note it for the closing walkthrough.")
        print("- " + SECOND_STEP)
        print("- When all are open: when the sidebar has no section “%s”, make one with create_section; put these sessions and this one into it with one move_sessions. "
              "When the app gave this session its title, change it to “[%s] Initialization” with set_session_title: it is the session that does the initialization, not the entry. "
              "Then run pool.py open --target <project directory> --wait 240: it returns when all have claimed and their first turns are over, and otherwise lists who is still missing and what to do." % (label, label))
        print("- start_session may report a session as opened that did not start. When the wait lists one as not claimed, look at it with get_session: when " + FAILED_SEEN
              + ", run " + FAILED_ADD + " to record it. When the reason is " + TRUST_REQUIRED + ", open nothing more: first run "
              "pool.py trust --target <project directory> and do what it prints, and go on opening when it returns 0. For any other reason, open another one of the same name by the table below. At the closing walkthrough ask the researcher once whether to archive them; archive none before they say yes.")
        print("- Opening the pool does not touch Feishu. Once the pool is open, the scribe's writes at initialization (making the knowledge base nodes) are a step of their own: %s "
              "While the project is not bound to a Feishu project space, leave that step out; when only the pool was to be opened, you are done once it is open." % WRITES_NEXT)
        print("")
        for i, e in enumerate(sessions, 1):
            if e["name"] in claimed:
                print("%d. %s (claimed already, not to be opened)" % (i, e["name"]))
                continue
            print("%d. %s (not claimed)" % (i, e["name"]))
            print("   name: %s  title: %s  model: %s" % (e["short"], e["title"], e["model"]))
            print("   prompt: %s" % e["brief"])
            print("   background: %s" % e["background"])
            print("   expect: %s" % e["expect"])
        print("")
        print("When this session cannot open any session (for example because the message of another session started this turn, not the researcher): pool.py open --target <project directory> --manual prints how to open the pool by hand.")
    print("")
    if ok:
        rows = pool.session_view(target, policy, pl)
        entry = len(pool.claims_of(pl, policy["entry_role"]))
        scribe = len(pool.claims_of(pl, policy["scribe_role"]))
        print("Now: %d of %d claimed; the entry has %d claims, the scribe %d; %d permits to be promoted." % (
            len(pl["claims"]), plan["total"], entry, scribe, len(pl["permits"])))
        no_desk = [r["name"] for r in rows if not r["desk"]]
        if no_desk:
            print("No desktop session ID is recorded for: %s (sessions opened in a terminal have none; desktop sessions should have one)" % ", ".join(no_desk))
        mixed = pool.mixed_modes(rows)
        if mixed:
            print("The permission mode is of another kind than that of most sessions: %s" % ", ".join(mixed))
        if len(pl["claims"]) >= plan["total"] and entry == 1 and scribe == 1 and not pl["permits"]:
            print("The pool is open. %s" % after_open(target))
    else:
        print(".claude/state/pool.json cannot be read.")
    return 0


# 1.2.0 (problem 61): whether the app saved the researcher's trust of a directory is read from the app's own log, and
# only read. When he clicks Trust workspace it writes, in local time with no zone (app 19.28495.1, 2026-12-17):
#   2026-12-17 20:10:29 [info] LocalSessions.saveTrust: cwd=<the directory>
# A save later than the last write of the directory's .claude/settings.json is a trust of the settings as they are; an
# earlier one was given before the hooks went in. A session opened later that failed for want of trust puts the
# directory back to waiting from its pre-registration (trust_lost): a save before that is of a trust the app has lost
# since (review 12-18). ~/.claude.json is not read: its hasTrustDialogAccepted stayed true while the app asked again
# after the settings were written (11-23, 11-30). 1.3.0: why there is no save yet is not read from the log. He is told
# the same whatever he did, and a log that cannot be read is a save not seen: the session he clicks in starts, and its
# SessionStart hook ends the wait all the same (pool.note_trusted).
APP_LOGS = os.path.join(os.path.expanduser("~"), "Library", "Logs", "Claude")
APP_LOG_FILES = ("main1.log", "main.log")              # the one the app rotated out, then its log: in the order written
SAVE_LINE = re.compile(r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) \[\w+\] LocalSessions\.saveTrust: cwd=(.*)")
LOG_TIME = "%Y-%m-%d %H:%M:%S"


def saved_trust(target, since):
    """The last save of the trust of target in the app's log later than since (epoch seconds): (time, log file), or
    None."""
    want, found = os.path.realpath(target), None
    for name in APP_LOG_FILES:
        path = os.path.join(APP_LOGS, name)
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                for line in f:
                    m = "LocalSessions.saveTrust" in line and SAVE_LINE.fullmatch(line.rstrip("\r\n"))
                    if not m:
                        continue
                    try:                                 # a line the app garbled: a time or a path no system has
                        at = datetime.datetime.strptime(m.group(1), LOG_TIME).astimezone()
                        if at.timestamp() > since and os.path.realpath(m.group(2)) == want:
                            found = (at, path)
                    except ValueError:
                        continue
        except OSError:
            continue
    return found


TRUST_NOT_YET = (
    "The trust of this directory is not saved yet. Do not open the pool. Pass the next paragraph on to the researcher in "
    "their language, with the button names as they are, and end your turn.\n\n"
    "Send one more message in the \"Trust directory\" session. Try again does not help. When \"Trust this workspace?\" comes "
    "up, click Trust workspace. If there is no such session, or nothing comes up, open a new session in this directory "
    "yourself and send one message in it. After the click, come back here and say “go on”.\n\n"
    "When they say it, run:\n   %s")


def trust_check(target, seconds=0):
    """`pool.py trust [--wait SECONDS]`: is the project trusted since its settings were last written, or since it went
    back to waiting for the trust (trust_lost) if that is later? The app's log says so (saved_trust, recorded here), or a
    session that started in the directory did (pool.note_trusted). Looks every 2 seconds for that long, once without
    --wait. 0 as soon as it is, or when no trust is awaited; 1 when it is not yet, with what to tell the researcher; 2 at
    once when the plugin's hooks are not in the settings: there is nothing to trust yet."""
    import pool
    if not setup_core.has_plugin_hooks(target):
        print(trust_merge(target))
        return 2
    settings, deadline = pool.settings_written(target), time.time() + seconds
    while True:
        rec = pool.trust_record(target)
        if rec.get("state") != pool.TRUST_PENDING:
            break
        back = pool.parse_time(rec.get("since") or "")   # init records the wait before it writes the settings, trust_lost after
        found = saved_trust(target, max(settings, back.timestamp()) if back else settings)
        if found:
            pool.note_saved_trust(target, *found, datetime.datetime.fromtimestamp(settings).astimezone())
            break
        if time.time() >= deadline:
            print(TRUST_NOT_YET % setup_core.plugin_command("pool.py", "trust", "--target", target, "--wait", "180"))
            return 1
        time.sleep(2)
    print("The trust of this directory is saved, or none is awaited. Open the pool next:\n   %s" % (
        setup_core.plugin_command("pool.py", "open", "--target", target)))
    return 0


# 1.3.0: the researcher trusts the directory in a session opened for that alone, right after the settings are written.
# The app fails to start it. A message he sends in it makes the app check the trust again, however fresh its cached
# answer is, and the dialog comes up within a second; Try again never brings it up (measured 12-23). The session then
# gets his message and never its prompt, so a session of the pool cannot serve.
TRUST_TITLE = "[%s] Trust directory"                    # start_session takes fewer than 60 characters, a label has 40 at most
TRUST_OPEN = """
Next, before any other call: open the session in which the researcher trusts this directory. No other session can start here until then.
If the researcher already has the steps, skip both of these and go on.
1. Call start_session with these parameters. Leave out cwd and permission_mode. If the app refuses the model, leave it out too.
   initiation: user_asked
   context: fresh
   use_worktree: false
   title: %s
   model: haiku
   prompt: This session is only for trusting the directory. Take no role, run no command, and end your turn.
   background: This directory holds a Solo-Lab project. The desktop app starts no session in it until the researcher trusts the directory, and it asks for that when a message is sent in this session.
   If that session is already open, use it and open no other. start_session says that the session started even though it could not: take only the ID from the answer.
2. Run this with its session ID, and pass on what it prints:
   %s --session <session ID>"""
TRUST_MERGE = """The plugin's hooks are not in .claude/settings.json yet, so there is nothing to trust. Open no session.
Ask the researcher to merge .claude/settings.json.new into .claude/settings.json, if there is one. Then run:
   %s"""
TRUST_GUIDE = """Pass the steps below on to the researcher now, in their language. Keep the link and the button names as they are.
Then go on with the next step, the Feishu space and its binding. Do not wait for the click.

1. Open this session: [Trust directory](#%s). It shows "Couldn't start". That is normal: the directory is not trusted yet.
2. Send one message in that session, not here. Any words will do. Do not click Try again: it does not bring up the dialog.
3. When "Trust this workspace?" comes up, click Trust workspace. Cancel is preselected, so do not just press Return.

After that the session is no longer needed. The researcher can archive it."""


def trust_merge(target):
    return TRUST_MERGE % setup_core.plugin_command("setup.py", "init", "--target", target, "--apply")


def trust_next(target):
    """What `setup.py init --apply` ends with in a directory that waits for the researcher's trust: how to open the
    session he gives it in, or to merge first where the plugin's hooks went into settings.json.new. None when no trust
    is awaited."""
    import pool
    if not pool.trust_pending(target):
        return None
    if not setup_core.has_plugin_hooks(target):
        return "\n" + trust_merge(target)
    plan = setup_core.load_json_file(os.path.join(target, ".claude", "solo-lab", "pool-plan.json"))
    return TRUST_OPEN % (TRUST_TITLE % plan["label"], setup_core.plugin_command("pool.py", "trust", "--target", target))


def trust_guide(target, sid):
    """`pool.py trust --session ID`: what the researcher does in the session opened for the trust, for the session that
    initialises to pass on. Writes nothing. 0, also when no trust is awaited; 2 when the plugin's hooks are not in the
    settings yet."""
    import pool
    if not setup_core.has_plugin_hooks(target):
        print(trust_merge(target))
        return 2
    print(TRUST_GUIDE % sid if pool.trust_pending(target) else
          "This directory is not waiting for the researcher's trust: there is nothing to pass on. Go on with the next step.")
    return 0


def pool_wait(target, seconds, every=5):
    """Wait until every session of the opening list has claimed and its first turn is over. Nothing in Feishu is looked
    at: the scribe's writes at init are waited for by pool_writes. 0 when that is so; 1 with who is still missing and
    what to do."""
    import pool
    policy = setup_core.load_json_file(os.path.join(target, ".claude", "hooks", "policy.json")) or {}
    plan = setup_core.load_json_file(os.path.join(target, ".claude", "solo-lab", "pool-plan.json")) or {}
    if not policy or plan.get("version") != setup_core.PLAN_VERSION:
        print("This project has no opening list, or the list was made by an earlier version of the plugin: run init --apply again.")
        return 2
    names = [e["name"] for e in setup_core.plan_entries(plan)]
    deadline = time.time() + max(0, seconds)
    while True:
        pl, ok = pool.load(target)
        missing = [n for n in names if n not in pl["claims"]] if ok else names
        state = {r["name"]: r["status"] for r in (pool.session_view(target, policy, pl) if ok else [])}
        running = [n for n in names if state.get(n) in TURN_RUNNING]
        asking = [n for n in names if state.get(n) == "waiting_researcher"]
        if (ok and not missing and not running and not asking) or time.time() >= deadline:
            break
        time.sleep(every)
    if not ok:
        print(".claude/state/pool.json cannot be read.")
        return 1
    if not missing:
        print("The pool is open: %d of %d claimed." % (len(names), len(names)))
    else:
        print("After %d seconds, %d of %d sessions have not claimed: %s." % (seconds, len(missing), len(names), ", ".join(missing)))
        failed = pool.failed_names(target, pl)              # their last session is recorded as failed already
        look, seen = [n for n in missing if n not in failed], [n for n in missing if n in failed]
        if look:
            print("- %s: %s" % (", ".join(look), FAILED_CHECK))
            print("- " + SECOND_STEP)
        if seen:
            print("- " + FAILED_LEFT % ", ".join(seen))
    if asking:
        print("- Stopped at a confirmation that the researcher has to give: %s. Ask the researcher to open them in the sidebar and see to it, then run this command again." % ", ".join(asking))
    if running:
        print("- Their first turns are not over: %s. Run this command again and keep waiting." % ", ".join(running))
    if missing or asking or running:
        return 1
    print(after_open(target))
    return 0


def pool_writes(target, seconds=None, every=5):
    """The scribe's writes at init, a step of their own since 1.1.1: the knowledge nodes, which keep the tenant
    domain too (1.2.0: init registers no project task). Without seconds: what the session that initialises sends
    the scribe, and to whom. With: wait until the scribe's turn is over, the nodes are in place and the domain is
    kept. 0 when there is nothing left to do or the writes are done; 1 with what is still missing; 2 when the
    project is not ready for them."""
    import pool
    policy = setup_core.load_json_file(os.path.join(target, ".claude", "hooks", "policy.json")) or {}
    plan = setup_core.load_json_file(os.path.join(target, ".claude", "solo-lab", "pool-plan.json")) or {}
    if not policy or plan.get("version") != setup_core.PLAN_VERSION:
        print("This project has no opening list, or the list was made by an earlier version of the plugin: run init --apply again.")
        return 2
    why = unbound(target)
    if why:
        print("The scribe's writes at initialization wait until Feishu is bound: %s. When only the pool is to be opened, leave this step out." % why)
        return 2

    def scribe_row():
        pl, ok = pool.load(target)
        rows = pool.session_view(target, policy, pl) if ok else []
        return next((r for r in rows if r["role"] == policy.get("scribe_role")), None)
    scribe = scribe_row()
    if not scribe:
        print("The scribe has not claimed yet: first open the whole pool (pool.py open --target <project directory> --wait 240), then do this step.")
        return 2
    if seconds is None:
        if not writes_due(target):
            print("The scribe's writes at initialization are done already: the knowledge base nodes are all there, and the link of the knowledge space is recorded. Go on and run check.py check --target <project directory> --live.")
            return 0
        print("The scribe's writes at initialization (making the knowledge base nodes). Send the scribe %s (desktop session %s) the text below as it is, with the session tool send_message:" % (
            scribe["name"], scribe.get("desk") or "ID not recorded, look it up with pool.py show"))
        print("")
        print(plan["scribe_writes"])
        print("")
        print("When it is sent, run pool.py open --target <project directory> --writes --wait 240: it returns when this turn of the scribe is over, the knowledge base nodes are all there and the link of the knowledge space is recorded.")
        return 0
    deadline = time.time() + max(0, seconds)
    while True:
        scribe = scribe_row() or scribe
        gaps = setup_core.scribe_gaps(target, setup_core.enabled_sequences(target))
        running = scribe["status"] in TURN_RUNNING
        if (not gaps and not running) or time.time() >= deadline:
            break
        time.sleep(every)
    read = "read the last messages of the scribe (desktop session %s) with the session tool list_events" % (scribe.get("desk") or "ID not recorded")
    if running:
        print("After %d seconds, this turn of the scribe is not over (status: %s), and the writes at initialization are still being done: run this command again and keep waiting." % (seconds, scribe["status"]))
        return 1
    if scribe["status"] == "waiting_researcher":
        print("The scribe has stopped at a confirmation and waits for the researcher: ask the researcher to open it in the sidebar and see to it, then run this command again.")
        return 1
    if gaps:
        print("After %d seconds, the scribe is not running, and something is still missing: %s." % (seconds, gaps[0]))
        print("When the text has not been sent to it yet, first run pool.py open --target <project directory> --writes and do what it says; when it has, %s, and go by “What the scribe may answer” in the skill." % read)
        return 1
    print("The scribe's writes at initialization are done: the knowledge base nodes are all there, and the link of the knowledge space is recorded. Go on and run check.py check --target <project directory> --live.")
    return 0


ARCHIVE_YES, ARCHIVE_NO = "Archive", "Keep them for now"          # the two reply buttons of the question at hand-over
FAILED_ASK = ("The report of the closing walkthrough lists these sessions as above (session name, session ID, reason), and asks the researcher once, in their language: “These %d sessions did not start and are still in the sidebar. Shall I archive them?” "
              "Ask with the tool that ends the turn, marked as waiting for the researcher (blocked), with two answer buttons, “" + ARCHIVE_YES + "” and “" + ARCHIVE_NO + "”. "
              "When they answer “" + ARCHIVE_YES + "”: call archive_session once for each session; when the app asks for a confirmation, ask them to click it; when one fails, change what the error says and call it once more; "
              "for each that is archived, run pool.py failed --target <project directory> --done <session ID>, and list those that could not be archived for them to archive by hand in the sidebar. "
              "When they answer “" + ARCHIVE_NO + "”, or do not say yes: archive none, and tell them that these sessions stay in the sidebar. "
              "Whatever they answer, run pool.py failed --target <project directory> --asked after it: it records that they were asked, and later walkthroughs and checks do not raise it again. "
              "Without this answer of theirs, do not call archive_session.")


def trust_lost(target, sid):
    """A session opened here, sid, failed for want of trust: put the directory back to waiting for the researcher's
    trust (pool.await_trust), so that pool.py trust reads the app's log again and pool.py open lists nothing until it
    is saved. It waits from the session's pre-registration, right after the app refused to start it: a save of the trust
    after that is a new one, even when made before the session is recorded here, while the pool is waited for (review
    12-18); from now when it has none. Not when it waits already, nor when a trust was recorded at or after the
    pre-registration: it failed before that trust. The time it waits from when this put it back, None otherwise."""
    import pool
    rec = pool.trust_record(target)
    if rec.get("state") == pool.TRUST_PENDING:
        return None
    pl, ok = pool.load(target)
    opened = next((p.get("at") for p in pl["permits"] if p.get("desk") == sid), None) if ok else None
    trusted, opened = pool.parse_time(rec.get("trusted_at") or ""), pool.parse_time(opened or "")
    if rec.get("state") == pool.TRUST_DONE and trusted and opened and trusted >= opened:
        return None
    since = opened or pool.now()
    pool.await_trust(target, os.environ.get(pool.SESSION_ENV), os.environ.get(pool.DESK_ENV), since)
    return since


def failed_cmd(target, add=None, name=None, reason=None, done=None, asked=False):
    """`pool.py failed`. --add records a session this session opened that the app did not start (pool.note_failed_start;
    one that failed for want of trust puts the directory back to waiting for it, trust_lost), --done marks one archived,
    --asked marks the rest asked once the researcher has answered; 0 for each, 2 when the name is not on the opening
    list, the session holds a claim (it started) or is not recorded. With none: what the hand-over says of them, 0 when
    nothing is left to ask, 1 with the sessions listed and the one question to ask (the researcher 12-17: asked once at the hand-over)."""
    import pool
    plan = setup_core.load_json_file(os.path.join(target, ".claude", "solo-lab", "pool-plan.json")) or {}
    if plan.get("version") != setup_core.PLAN_VERSION:
        print("This project has no opening list, or the list was made by an earlier version of the plugin: run init --apply again.")
        return 2
    if add:
        names = [e["name"] for e in setup_core.plan_entries(plan)]
        if name not in names:
            print("Error: the opening list has no session %s: --name takes a session name of the list, such as %s." % (name, names[0]))
            return 2
        pl, ok = pool.load(target)
        held = pool.claim_by_desk(pl, add) if ok else None
        if held:                                                # it started: never put up for archiving
            print("Error: %s has claimed %s, so it did start; there is nothing to record." % (add, held["name"]))
            return 2
        row, new = pool.note_failed_start(target, add, name, reason)
        if not new:
            print("%s is recorded already (%s), and was not recorded again." % (add, row["name"]))
            return 0
        print("Recorded: %s (%s) did not start%s. List it at the closing walkthrough and ask the researcher once whether to archive it; do not archive it before they say yes." % (
            name, add, ", reason %s" % reason if reason else ""))
        since = trust_lost(target, add) if reason == TRUST_REQUIRED else None
        if since:
            print("The directory is not trusted: the record of the trust is back to waiting for it (.claude/state/trust.json), "
                  "and pool.py trust reads the log of the app again to see that the trust is saved, looking only at entries after the wait began again (%s)." % (
                      since.astimezone().strftime(LOG_TIME)))
        return 0
    if done:
        row, marked = pool.note_archived(target, done)
        if not row:
            print("Error: no session %s is recorded: pool.py failed --target <project directory> lists those that are." % done)
            return 2
        print("%s (%s) %s." % (row["name"], done, "is recorded as archived" if marked else "was recorded as archived before"))
        return 0
    if asked:
        marked = pool.note_asked(target)
        if not marked:
            print("No session that did not start is still to be asked about; there is nothing to record.")
            return 0
        print("Recorded that the researcher was asked: %s. Later walkthroughs and checks do not raise it again; when they say that they archived one by hand in the sidebar, run pool.py failed --target <project directory> "
              "--done <session ID>." % ", ".join("%s (%s)" % (r["name"], r["id"]) for r in marked))
        return 0
    rows = pool.failed_starts(target)
    left = pool.failed_unasked(target)
    if not left:
        print("All %d recorded sessions that did not start are archived, were asked about, or have claimed a role: the closing walkthrough does not ask about archiving again." % len(rows) if rows else
              "No session is recorded as not started: the closing walkthrough does not ask about archiving.")
        return 0
    print("%d sessions did not start and are still in the sidebar (they claimed nothing, and their names are free):" % len(left))
    for r in left:
        print("- %s (%s): %s" % (r["name"], r["id"], r.get("reason") or "no reason recorded"))
    print(FAILED_ASK % len(left))
    return 1


def failed_main(args):
    """`pool.py failed`, with the arguments pool_cmd.py parsed."""
    try:
        setup_core.need_python()
        if sum(bool(x) for x in (args.add, args.done, args.asked)) > 1:
            raise setup_core.SetupError("--add, --done and --asked go one at a time")
        if not args.add and (args.name or args.reason):
            raise setup_core.SetupError("--name and --reason go only with --add")
        if args.add and not args.name:
            raise setup_core.SetupError("--add goes with --name: pool.py failed --target <project directory> --add <session ID> --name <session name>")
        return failed_cmd(os.path.abspath(args.target), args.add, args.name, args.reason, args.done, args.asked)
    except (setup_core.SetupError, OSError) as e:
        print("Error: %s" % e)
        return 2


def trust_main(args):
    """`pool.py trust`, with the arguments pool_cmd.py parsed."""
    try:
        setup_core.need_python()
        target = os.path.abspath(args.target)
        return trust_guide(target, args.session) if args.session else trust_check(target, args.wait)
    except (setup_core.SetupError, OSError) as e:
        print("Error: %s" % e)
        return 2


def main(args):
    """`pool.py open`, with the arguments pool_cmd.py parsed."""
    try:
        setup_core.need_python()
        if args.writes:
            if args.manual:
                raise setup_core.SetupError("--writes does not go with --manual")
            return pool_writes(os.path.abspath(args.target), args.wait)
        if args.wait is not None:
            return pool_wait(os.path.abspath(args.target), args.wait)
        return pool_checklist(os.path.abspath(args.target), args.manual)
    except (setup_core.SetupError, ValueError, OSError) as e:
        print("Error: %s" % e)
        return 2
