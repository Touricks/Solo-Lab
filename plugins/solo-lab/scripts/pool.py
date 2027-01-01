#!/usr/bin/env python3
"""Session pool state.

Every org role runs as a desktop session the researcher can see and talk
to. A session becomes a role by claiming it, and a claim needs a permit:
- a pre-registration (pool.py expect) by the session that opened it, keyed by the new
  session's desktop ID (or, in a terminal, its session ID); or
- the opening line the researcher sends in a session they opened by hand,
  "claim <role> (session name <name>) …", for coordinator roles only.
Hooks turn a permit into a claim; the commands (pool_cmd.py) only write permits and pending entries.

A claim belongs to one session ID. Its desktop ID moves it to a new session ID only when the
app goes on with the session in a new process, after its context was cleared or a turn was
rewritten and re-sent: the old process has ended and the new one starts with the same desktop
ID (may_reattach). A resume keeps the session ID, so it needs no move. Any other process that
shows the same desktop ID, such as a claude started (or resumed) from that session's shell, is
a desk conflict: it holds no role and no write right.

Every prompt starts a turn, and turn_origin says who started it: another agent session
(agent: its message, the report of a session this one opened, or the first turn the session
that opened this one wrote), the researcher (researcher: what they typed, also when the app
puts <system-reminder> blocks in front of it), or the app itself (system: a background
task's report, a prompt that is nothing but the app's reminders, and the like). The inbox
hook writes it into the session's status file with researcher_at (when the researcher last
started a turn) and ask_ok (the decision the entry may ask the researcher about in this
turn); the guard hook reads them.

setup.py copies this file to .claude/hooks/ (for the hooks) and .claude/solo-lab/bin/
(for the scripts). Being the one module both sides load, it also holds the word a
decision's registration receipt records when the registration decided it
(AT_REGISTRATION): ledger.py writes it, the inbox hook reads it.

    .claude/state/pool.json            claims, permits, pending, tombstones, work item
                                       owners, refill requests, focus flags, re-attach notes,
                                       the researcher's tasks until Feishu has them and whoever asked has heard (todos: n, text, by, at, work_item, task …)
    .claude/state/sessions/<id>.json   one session's status, written by its own hooks
    .claude/logs/dispatch.jsonl        messages seen, claims, releases, refills, queued decisions
                                       the entry was told about

Writers lock .claude/state/pool.lock and replace pool.json atomically; readers do not
lock. None of this is a security boundary: a shell can still write the files. The guard
hook denies edits to .claude/state/ and checks the claims again before each ledger write.
Python 3.9 standard library only.
"""
import contextlib
import datetime
import fcntl
import glob
import html
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))      # python -I leaves the script's directory out
import project_paths  # noqa: E402

# Session names, from 1.3.0. A team's lead is its coordinator, Alg-coordinator: there is one. The PMO's is the entry,
# PMO-coordinator, and its two fixed members are PMO-router and PMO-ledger (the scribe). The other members are task
# sessions, and each has two names. Its seat, Alg-01, is the key of its claim: it stays, and is seen on this machine
# alone. Its work name, Alg-google-auth, is the team and the short name of the task: the title of the session, and what
# messages and Feishu call it. It changes with the task. pool.json keeps the work name of each work item (names) and
# the last one of each seat (works_as). A role is the team in small letters and the word of the rank: alg-task.
RANK_WORDS = {1: "coordinator", 0: "task"}
RANK_NAMES = {1: "coordinator", 0: "task session"}              # as a sentence says them
TEAMS = "PMO|Product|Alg|RnD|Infra|Quality|Comms"             # the abbreviations of rules.json, which the hooks do not read
FIXED_WORDS = ("router", "ledger")
# what a short name is made of: no blank and no sign but a hyphen inside it, and a letter somewhere. -2 at its end is the team's second session on one task
SHORT = r"(?=[^\s:\uff1a\u2192]*[^\W\d_])[\w.+][\w.+-]*"
SEAT_IN_TEXT = r"(?i:%s)-(?i:coordinator|router|ledger|\d\d)(?![\w-])" % TEAMS
NAME_IN_TEXT = r"(?:%s|(?i:%s)-%s)" % (SEAT_IN_TEXT, TEAMS, SHORT)
NAME_RE = re.compile(r"^(?i:(%s))-(?:(?i:(coordinator)|(router|ledger|\d\d))|(%s))$" % (TEAMS, SHORT))
# The words in these two lines are filled in from policy.json (said_re).
OPENING_LINE = r"^\s*%%s\s*([a-z]+-(?:coordinator|router|scribe|task))\s*[\uff08(]\s*%%s\s*[\uff1a:]?\s*(%s)\s*[)\uff09]" % SEAT_IN_TEXT
# 1.1.9: the researcher takes a claim back into the session he types in, the whole message this one line.
TAKE_BACK_LINE = r"^\s*%%s\s*[\uff1a:]?\s*(%s)\s*[\u3002.]?\s*$" % SEAT_IN_TEXT
# A work item ID (1.2.0: every task has one; the numbers <ID>-<n> of the tasks without one are gone)
ITEM_IN_TEXT = r"\d{3,}"
HEADER_LINES = 5                      # a message header starts one of the first non-empty lines
STALE_BUSY = datetime.timedelta(minutes=15)
FOCUS_IDLE = datetime.timedelta(minutes=30)
AT_COMPUTER = datetime.timedelta(minutes=30)       # 1.3.6: how long after their last message in any window of the pool the researcher counts as at the computer (12-31)
OFFLINE_LONG = datetime.timedelta(hours=24)
# 1.1.8: Claude Code shows a session what a hook injects up to 10000 characters, counted as JavaScript counts
# them (UTF-16 code units: units). A longer text goes into a file, the session sees its first 2000 characters and
# is not told to read the rest. So both limits are that number, and the plugin cuts what it injects itself.
INJECT_LIMIT = 10000                  # the role text with its opening, the open items and the line after a compaction
# 1.1.2: a role file has two parts. What a session keeps to in every turn is injected; how a thing is done that
# it does now and then (handing work to a task session, putting a decision to the researcher) comes under this heading and
# is read from the file when the session is about to do it. A real pool read a skill only when its role text named
# it for an act; a rule in the last fifth of 9000 injected characters went unread.
ON_DEMAND = "## Read before you do one of these"
# The sections of a role file that a hook or a command names. They are written here alone:
# the role files are made with these titles. CROSS and STEP are in the file of a coordinator of a sequence, COMPACT in every one.
CROSS, STEP, COMPACT = "Cross-team requests", "Carrying a step of a project task", "After a compaction"
CONTEXT_LIMIT = 10000                 # everything the inbox hook injects in one turn, blank lines included
ROLE_FLOOR = 2000                     # of it, what the role text is left at least in the turn that opens a session
JOIN = "\n\n"                         # the hooks put a blank line between the paragraphs they inject
LEFT_OUT = "The other notes do not fit into this turn; they come in the next one."
ITEMS_SHOWN = 20
ERROR_SHOWN = 300                      # characters of an error a message repeats: what to do about it stands at its end
BYPASS_MODES = ("bypassPermissions", "dontAsk")
DESK_ENV = "CLAUDE_CODE_HOST_SESSION_ID"
SESSION_ENV = "CLAUDE_CODE_SESSION_ID"
LIST_KEYS = ("permits", "pending", "tombstones", "refills", "todos")    # a "reattach" list left by 1.1.8 is not read (1.1.9)
DICT_KEYS = ("owners", "names", "focus", "wake")


class PoolError(Exception):
    pass


# --------------------------------------------------------------- length
def units(text):
    """The length of text as Claude Code counts it: UTF-16 code units, JavaScript's String.length. A character
    outside the basic plane (an emoji) is 2; Chinese, punctuation and arrows are 1, as len has them."""
    return len(text) + sum(1 for c in text if c > "\uffff")


def clip(text, limit):
    """The start of text that is limit units long at most; no character is cut in two."""
    if limit <= 0:
        return ""
    if len(text) * 2 <= limit:
        return text
    n = 0
    for i, c in enumerate(text):
        n += 2 if c > "\uffff" else 1
        if n > limit:
            return text[:i]
    return text


def fit_parts(parts, limit=CONTEXT_LIMIT, floor=0):
    """(parts, room): the paragraphs a hook injects in one turn, fitted into limit units with the blank lines
    between them (JOIN). One of them may be None, the place of the role text, which is written last: it is left
    floor units at least, and room is what the paragraphs that stay leave it. The other paragraphs make way from
    the end: those that do not fit are dropped, and LEFT_OUT says so in their place. Until 1.1.8 the floor came
    on top of the limit, and the blank lines were not counted."""
    kept = list(parts)
    budget = limit - (floor if None in kept else 0)

    def cost(some):
        return sum(units(p) for p in some if p is not None) + units(JOIN) * max(len(some) - 1, 0)
    if cost(kept) > budget:
        while True:
            last = max((i for i, p in enumerate(kept) if p is not None), default=None)
            if last is None:
                break
            del kept[last]
            if cost(kept + [LEFT_OUT]) <= budget:
                kept.append(LEFT_OUT)
                break
    return kept, limit - cost(kept)


# ----------------------------------------------------------------- time
def now():
    return datetime.datetime.now().astimezone()


def stamp(at=None):
    return (at or now()).isoformat(timespec="seconds")


def parse_time(text):
    try:
        return datetime.datetime.fromisoformat(text)
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------- files
def state_dir(root):
    return os.path.join(root, ".claude", "state")


def pool_path(root):
    return os.path.join(state_dir(root), "pool.json")


POOL_VERSION = 2                      # 2: sessions are named as 1.1.0 names them (renamed_1_1_0)


def empty():
    return {"version": POOL_VERSION, "claims": {}, "permits": [], "pending": [], "tombstones": [], "owners": {}, "names": {},
            "refills": [], "focus": {}, "todos": [], "wake": {}}


def save_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = "%s.%d.tmp" % (path, os.getpid())
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


# ---------------------------------------------------------------- trust (1.1.11)
# The desktop app starts no session in a directory that holds hooks until the researcher has trusted it, and only
# he can: on a message he sends in a session there, the app asks "Trust this workspace?". Whether he has is not
# read from Claude's files (they could say trusted while sessions still failed to start, 11-30): `init --apply`
# records "pending" when it writes the plugin's hooks into a directory for the first time, with the session that
# runs it. The first desktop session that then starts in the project from scratch (SessionStart,
# source startup, a desktop session ID: a terminal's claude goes by a trust of its own)
# shows that the app let it in: its hook turns the record into "trusted". The initialising session's own
# compaction or resumption starts nothing new, so it counts for nothing, and neither does its own ID.
# 1.2.0: the app's own log says it first. pool.py trust (pool_open.py) finds the line the app writes when it saves
# his trust of the directory, later than the last write of the settings (or than the directory going back to waiting
# for it, when a session opened later failed for want of trust), and records it here (note_saved_trust). The session
# start counts when the log cannot tell.
# 1.3.0: the app trusts a directory, and trust.json goes along when the project is moved or copied. The record says
# where it was made (path, the real path): a trust confirmed anywhere else reads as a wait (trust_record). While it
# waits, pool.py open lists no session.
TRUST_PENDING, TRUST_DONE = "pending", "trusted"


def settings_written(root):
    """When the project's .claude/settings.json was last written (epoch seconds), None when it has none: the later of
    its modification and status-change times. A settings.json.new merged with mv keeps the time the .new was written,
    while the hooks are in force from the merge."""
    try:
        st = os.stat(os.path.join(root, ".claude", "settings.json"))
    except OSError:
        return None
    return max(st.st_mtime, st.st_ctime)


def trust_path(root):
    return os.path.join(state_dir(root), "trust.json")


def trust_record(root):
    """The record as it holds for root. A trust confirmed in another directory, or that does not say where, reads as a
    wait for trust, with that directory in moved_from; the file is left as it is."""
    rec = load_json(trust_path(root), {})
    if not isinstance(rec, dict):
        return {}
    if rec.get("state") == TRUST_DONE and rec.get("path") != os.path.realpath(root):
        return {"state": TRUST_PENDING, "moved_from": rec.get("path")}
    return rec


def trust_pending(root):
    return trust_record(root).get("state") == TRUST_PENDING


@contextlib.contextmanager
def trust_locked(root):
    """trust.json under an exclusive lock: the record as it reads, saved afterwards when the block changed it."""
    os.makedirs(state_dir(root), exist_ok=True)
    with open(os.path.join(state_dir(root), "trust.lock"), "a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            rec = trust_record(root)
            before = dict(rec)
            yield rec
            if rec != before:
                save_json(trust_path(root), rec)
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def await_trust(root, session=None, desk=None, since=None):
    """init: the plugin's hooks go into this directory for the first time; no session opens here until a
    session started in it shows that the researcher trusted it. Recorded before the files are written. Recorded again
    when a session opened here failed for want of trust (1.2.0, pool.py failed), waiting since that session's
    pre-registration (since, a datetime; now when not given)."""
    with trust_locked(root) as rec:
        rec.clear()
        rec.update({"state": TRUST_PENDING, "since": stamp(since), "initializer": session or None,
                    "initializer_desk": desk or None, "path": os.path.realpath(root)})


def note_trusted(root, sid, source, desk=None):
    """SessionStart: a desktop session that started in the project from scratch, not the initialising one, ends a
    wait for trust. True when this start did."""
    if source != "startup" or not sid or not desk or not os.path.exists(trust_path(root)):
        return False
    with trust_locked(root) as rec:
        if rec.get("state") != TRUST_PENDING or sid == rec.get("initializer") or desk == rec.get("initializer_desk"):
            return False
        rec.pop("moved_from", None)
        rec.update(state=TRUST_DONE, trusted_at=stamp(), session_id=sid, desk=desk, path=os.path.realpath(root))
    log_event(root, {"event": "trusted", "session_id": sid, "desk": desk})
    return True


def note_saved_trust(root, at, log, settings_at):
    """pool.py trust: the app's log (log, a file) has the trust of the project saved at at, after its settings were
    last written at settings_at. Recorded whatever the record said before."""
    with trust_locked(root) as rec:
        for key in ("session_id", "desk", "moved_from"):      # of the trust recorded before: this one is the log's
            rec.pop(key, None)
        rec.update(state=TRUST_DONE, trusted_at=stamp(at), log=log, settings_at=stamp(settings_at), path=os.path.realpath(root))
    log_event(root, {"event": "trusted", "log": log, "at": stamp(at)})


# ---------------------------------------------------------------- failed starts (1.2.0)
# The tool that opens a session reports it opened even when the app could not start it (trust_required, say): the
# session stays in the sidebar, marked failed, and holds no claim. The session that initialises looks at the ones it
# opened with get_session, records each that failed (pool.py failed --add, pool_open.py), opens one of the same name in
# its place (for want of trust, once the trust is confirmed), and at hand-over asks the researcher once whether to
# archive them (the researcher 12-17: asked once at the hand-over); archive_session is called on his yes alone, each one archived is
# marked (--done), and once he has answered the rest are marked asked (--asked): neither comes up again. Only that
# session writes the file, one command at a time: no lock.
def failed_path(root):
    return os.path.join(state_dir(root), "failed-sessions.json")


def failed_starts(root):
    """The sessions recorded as failed to start, in the order recorded: {id, name, reason, at}, and archived_at once
    archived, asked_at once the researcher was asked about them."""
    rows = load_json(failed_path(root), [])
    return [r for r in rows if isinstance(r, dict) and isinstance(r.get("id"), str)] if isinstance(rows, list) else []


def failed_unasked(root):
    """The failed starts the hand-over is to ask the researcher about: neither archived nor asked about, and holding no
    claim. One that does started after all (he trusted the directory in it) and is a session of the pool (1.3.0)."""
    pl, _ = load(root)
    return [r for r in failed_starts(root)
            if not r.get("archived_at") and not r.get("asked_at") and not claim_by_desk(pl, r["id"])]


def failed_names(root, pl):
    """{name: its row} of the names in the claims table pl whose pre-registration waits for a session recorded as
    failed to start: the last one opened under the name did not start, and none was opened in its place since."""
    by_id = {r["id"]: r for r in failed_starts(root)}
    return {p["name"]: by_id[p["desk"]] for p in pl["permits"] if p.get("desk") in by_id}


def note_failed_start(root, sid, name, reason=None):
    """Record the session sid (its desktop ID), opened as name, as failed to start: (its row, whether it is new). A
    session recorded before is not recorded again."""
    rows = failed_starts(root)
    row = next((r for r in rows if r["id"] == sid), None)
    if row:
        return row, False
    row = {"id": sid, "name": name, "reason": reason or None, "at": stamp()}
    save_json(failed_path(root), rows + [row])
    return row, True


def note_archived(root, sid):
    """The failed start sid was archived: (its row, whether this marked it), (None, False) when it is not recorded."""
    rows = failed_starts(root)
    row = next((r for r in rows if r["id"] == sid), None)
    if not row or row.get("archived_at"):
        return row, False
    row["archived_at"] = stamp()
    save_json(failed_path(root), rows)
    return row, True


def note_asked(root):
    """The researcher answered the question at hand-over: every failed start he was asked about (failed_unasked) is
    marked asked, and the hand-over and the check bring it up no more. The rows marked."""
    asked = {r["id"] for r in failed_unasked(root)}
    rows = failed_starts(root)
    marked = [r for r in rows if r["id"] in asked]
    if marked:
        at = stamp()
        for r in marked:
            r["asked_at"] = at
        save_json(failed_path(root), rows)
    return marked


ENTRY_FIELDS = ("name", "role", "session_id", "desk")


def _entry_ok(x):
    return isinstance(x, dict) and all(isinstance(x.get(k), (str, type(None))) for k in ENTRY_FIELDS)


def well_formed(data):
    """pool.json has the shape this module writes: anything else counts as unreadable."""
    if not isinstance(data, dict):
        return False
    claims = data.get("claims", {})
    if not isinstance(claims, dict) or not all(_entry_ok(c) for c in claims.values()):
        return False
    for key in LIST_KEYS:
        v = data.get(key, [])
        if not isinstance(v, list) or not all(_entry_ok(x) for x in v):
            return False
    if not all(isinstance(r.get("count", 1), int) for r in data.get("refills", [])):
        return False
    for key in DICT_KEYS:
        if not isinstance(data.get(key, {}), dict):
            return False
    return all(isinstance(v, str) for v in data.get("owners", {}).values()) and \
        all(isinstance(v, dict) for v in data.get("focus", {}).values())


def load(root):
    """(pool, ok). A missing file is an empty pool; an unreadable or misshapen one gives ok=False."""
    path = pool_path(root)
    if not os.path.isfile(path):
        return empty(), True
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return empty(), False
    if not well_formed(data):
        return empty(), False
    for key, value in empty().items():
        if key != "version":
            data.setdefault(key, value)
    return data, True


@contextlib.contextmanager
def locked(root):
    """Load pool.json under an exclusive lock; save it if the block succeeds."""
    os.makedirs(state_dir(root), exist_ok=True)
    with open(os.path.join(state_dir(root), "pool.lock"), "a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            data, ok = load(root)
            if not ok:
                raise PoolError(".claude/state/pool.json cannot be read; ask the researcher to look at this file first, and do not have a session change it")
            data["permits"] = [p for p in data.get("permits", []) if not card_expired(p)]   # 1.1.10: they wait for nobody
            yield data
            save_json(pool_path(root), data)
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def log_event(root, rec):
    try:
        path = os.path.join(root, ".claude", "logs", "dispatch.jsonl")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        rec = dict(rec)
        rec.setdefault("ts", stamp())
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except OSError:
        pass


def read_events(root):
    """The records of dispatch.jsonl. A line that is no JSON object is skipped, and so is one with a byte that
    is no UTF-8: the hooks that read the log (the injection after a compaction, the open items) go on with the rest."""
    out = []
    path = os.path.join(root, ".claude", "logs", "dispatch.jsonl")
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if isinstance(rec, dict):
                    out.append(rec)
    except OSError:
        pass
    return out


def manifest_version(root):
    try:
        with open(os.path.join(root, ".claude", "solo-lab", "manifest.json"), encoding="utf-8") as f:
            return json.load(f).get("plugin_version")
    except (OSError, ValueError, AttributeError):
        return None


# ------------------------------------------------------- session status
def session_file(root, sid):
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", sid or "")[:100] or "_"
    return os.path.join(state_dir(root), "sessions", safe + ".json")


def load_session(root, sid):
    try:
        with open(session_file(root, sid), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def update_session(root, sid, change):
    """Apply change(state) to this session's own status file under a lock; return the new state."""
    if not sid:
        return {}
    path = session_file(root, sid)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".lock", "a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            state = load_session(root, sid)
            state.setdefault("session_id", sid)
            change(state)
            state["updated_at"] = stamp()
            save_json(path, state)
            return state
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


WAIT_KEYS = ("waiting_tool_use_id", "waiting_self", "waiting_agent_id", "status_before_wait")


def set_status(root, sid, status, **fields):
    def change(state):
        if not status.startswith("waiting"):
            for k in WAIT_KEYS:
                state.pop(k, None)
        state["status"] = status
        state["status_at"] = stamp()
        state.update({k: v for k, v in fields.items() if v is not None})
    return update_session(root, sid, change)


def end_wait(st, agent_id=None):
    """A tool call went on, so a prompt it was waiting on was answered. A subagent's call ends only a
    wait that is not the session's own prompt (waiting_self) and not another subagent's
    (waiting_agent_id); the session's own call ends any wait but a subagent's. Returns True when
    the wait ended."""
    if not str(st.get("status", "")).startswith("waiting"):
        return False
    owner = st.get("waiting_agent_id")
    if agent_id:
        if st.get("waiting_self") or (owner and owner != agent_id):
            return False
        st["status"] = st.get("status_before_wait") or "busy"
    else:
        if owner and not st.get("waiting_self"):
            return False
        st["status"] = "busy"
    st["status_at"] = stamp()
    for k in WAIT_KEYS:
        st.pop(k, None)
    return True


def mark_claimed(root, sid, claim):
    """Record in the session's own file which claim it holds and under which plugin version."""
    version = manifest_version(root)
    try:
        update_session(root, sid, lambda st: st.update({"name": claim.get("name"), "plugin_version": version}))
    except OSError:
        pass


def files_in(folder, pattern):
    """Paths in folder whose names match the glob pattern, sorted. The folder is taken literally:
    a project path can hold glob characters, as in Phase1[Current]."""
    return sorted(glob.glob(os.path.join(glob.escape(folder), pattern)))


def all_sessions(root):
    out = {}
    for path in files_in(os.path.join(state_dir(root), "sessions"), "*.json"):
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and data.get("session_id"):
            out[data["session_id"]] = data
    return out


def mode_class(mode):
    """The desktop holds a message back when sender and receiver are in different classes."""
    if not mode:
        return None
    return "bypass" if mode == "bypassPermissions" else "other"


# ---------------------------------------------------------------- names
def role_id(seq, rank):
    """alg-coordinator, alg-task: the role of a team's lead and of its other sessions. The router and the scribe go by
    their own names."""
    return "%s-%s" % (seq, RANK_WORDS[rank])


def parse_name(name):
    """(abbreviation as written, rank, rest) of a session name: rest is None for a lead, router or ledger for the
    PMO's fixed members, else a member's seat (two digits) or the short name of its task as written. None when the text
    is no session name."""
    m = NAME_RE.match((name or "").strip())
    if not m:
        return None
    return (m.group(1), 1, None) if m.group(2) else (m.group(1), 0, (m.group(3) or "").lower() or m.group(4))


def role_named(policy, name):
    """The role a session name belongs to, case aside; None when it names none."""
    parsed = parse_name(name)
    if not parsed:
        return None
    abbrev, rank, rest = parsed
    for role, pol in policy["agents"].items():
        if (pol.get("abbrev") or "").lower() != abbrev.lower() or pol.get("rank") != rank:
            continue
        word = (pol.get("fixed_session") or "").rsplit("-", 1)[-1].lower()
        if (word if word in FIXED_WORDS else None) == (rest if rest in FIXED_WORDS else None):
            return role
    return None


def canonical(policy, name):
    """Alg-01 for alg-01 or ALG-01, Alg-coordinator for alg-coordinator;
    None when the name names no role."""
    role = role_named(policy, name)
    if not role:
        return None
    _, rank, rest = parse_name(name)
    return "%s-%s" % (policy["agents"][role]["abbrev"], RANK_WORDS[rank] if rest is None else rest)


def role_of(policy, name):
    return role_named(policy, name)


def is_work_name(name):
    """Alg-google-auth: the name of a task session by its task, and neither a seat (Alg-01) nor a fixed name."""
    parsed = parse_name(name)
    return bool(parsed) and parsed[1] == 0 and parsed[2] not in FIXED_WORDS and not parsed[2].isdigit()


def is_slot(name):
    """A name a claim is held under: a coordinator's, the router's, the scribe's or a seat."""
    return bool(parse_name(name)) and not is_work_name(name)


def item_named(pool, name):
    """The work item a work name stands for, case aside; None when the table has none."""
    return next((item for item, given in (pool.get("names") or {}).items() if given.lower() == (name or "").lower()), None)


def new_name(pool, abbrev, short, item):
    """The work name of a work item: the team and the short name of the task, with -2 and so on when another work item of
    the team has it. Asked again for the same item it stays."""
    if str(item) in (pool.get("names") or {}):
        return pool["names"][str(item)]
    base, n = "%s-%s" % (abbrev, short), 1
    while item_named(pool, base if n == 1 else "%s-%d" % (base, n)):
        n += 1
    return base if n == 1 else "%s-%d" % (base, n)


def called(claim):
    """What people call a session: its work name when it has one, else the name of its claim."""
    return (claim or {}).get("works_as") or (claim or {}).get("name")


def slot_name(pol, n):
    """The name of a role's n-th session: a lead and the PMO's fixed members have one name each."""
    if pol.get("fixed_session"):
        return pol["fixed_session"]
    return "%s-%s" % (pol["abbrev"], RANK_WORDS[1] if pol["rank"] == 1 else "%02d" % n)


def short_name(name):
    return (name or "").lower()


def resolve(policy, pool, name, item=None):
    """The claim a name in a header or a ledger field stands for: the claim itself, or for a work name (Alg-google-auth) the
    claim that answers for that work item. Other names come back canonical."""
    c = canonical(policy, name)
    if not c:
        return name or None
    if c in pool["claims"]:
        return c
    owner = (pool.get("owners") or {}).get(item_named(pool, c))
    if owner and owner in pool["claims"]:
        return owner
    return c


# --------------------------------------------------------------- claims
def claims_of(pool, role=None):
    return [c for c in pool["claims"].values() if role is None or c.get("role") == role]


def claim_by_session(pool, sid):
    if not sid:
        return None
    return next((c for c in pool["claims"].values() if c.get("session_id") == sid), None)


def claim_by_desk(pool, desk):
    if not desk:
        return None
    return next((c for c in pool["claims"].values() if c.get("desk") == desk), None)


def permit_for(pool, sid, desk):
    return next((p for p in pool["permits"]
                 if (sid and p.get("session_id") == sid) or (desk and p.get("desk") == desk)), None)


CARD_DAYS = 7                         # a start card nobody clicked is gone from the app after a week


def card_expired(p, at=None):
    """A permit a start card was to bind that nobody clicked for CARD_DAYS: the card is gone from the app, and
    the permit waits for nobody."""
    if p.get("via") != "card" or p.get("session_id") or p.get("desk"):
        return False
    made = parse_time(p.get("at") or "")
    return made is not None and ((at or now()) - made).days >= CARD_DAYS


def card_permit(pool, name, role, at=None):
    """The permit that waits under a session name for whichever session a start card opens: `pool.py expect
    --card` writes it without a session, since a card has none until the researcher clicks it, and the
    session's own `pool.py claim --as <name>` binds it. An expired one (card_expired) waits for nobody."""
    if not name:
        return None
    for p in pool["permits"]:
        if p.get("via") == "card" and p.get("name") == name and p.get("role") == role and not (p.get("session_id") or p.get("desk")):
            if not card_expired(p, at):
                return p
    return None


def pending_for(pool, sid):
    return [p for p in pool["pending"] if sid and p.get("session_id") == sid]


def tombstoned(pool, sid, desk):
    return any((sid and t.get("session_id") == sid) or (desk and t.get("desk") == desk)
               for t in pool["tombstones"])


def single_roles(policy):
    return policy.get("single_claim_roles") or [policy.get("entry_role", "pmo-coordinator"), policy.get("scribe_role", "pmo-scribe")]


def role_limit(policy, role):
    pol = policy["agents"].get(role) or {}
    return 1 if role in single_roles(policy) else int(pol.get("limit") or 1)


def opens(policy, role):
    """The roles whose sessions a session of this role opens on a refill (1.1.1): the entry the router and the scribe,
    another coordinator the task sessions of its sequence, a task session none. Whom a role hands work to is its policy's spawn, and the
    two differ in the project management sequence: the router hands work to every coordinator and opens no session."""
    agents = policy.get("agents") or {}
    mine = agents.get(role) or {}
    if role == policy.get("entry_role"):
        return [r for r in (policy.get("router_role"), policy.get("scribe_role")) if r]
    if mine.get("rank") != 1:
        return []
    return [r for r, a in agents.items() if a.get("sequence") == mine.get("sequence") and a.get("rank") == 0]


def fixed_name(policy, role):
    return (policy["agents"].get(role) or {}).get("fixed_session")


def consume_refill(pool, role):
    for r in pool["refills"]:
        if r.get("role") == role:
            r["count"] = int(r.get("count") or 1) - 1
            if r["count"] <= 0:
                pool["refills"].remove(r)
            return


def promote(pool, policy, permit, sid, desk, at=None):
    """Turn permit into a claim for session sid. Returns (claim, note); claim is None when refused."""
    role = permit.get("role")
    pol = policy["agents"].get(role)
    if not pol:
        return None, "there is no role %s" % role
    held = claims_of(pool, role)
    if len(held) >= role_limit(policy, role):
        return None, "%s has %d claims already (%s), and the limit is %d; to put another session in the place of one, the researcher releases the old claim first" % (
            role, len(held), ", ".join(c["name"] for c in held), role_limit(policy, role))
    name, note = permit.get("name"), None
    fixed = pol.get("fixed_session")
    if fixed:
        if name != fixed:
            note = "the session name of %s is always %s" % (role, fixed)
        name = fixed
        if name in pool["claims"]:
            return None, "the session name %s is taken already" % name
    elif name in pool["claims"]:                     # 1.1.9: a name that is held is not swapped for a free one
        return None, "the session name %s has a claim already; to put another session in its place, the researcher releases the old claim first; to open a new task session, take a session name that is free" % name
    elif not name:
        n = 1
        while slot_name(pol, n) in pool["claims"]:
            n += 1
        name = slot_name(pol, n)
    claim = {"name": name, "short": short_name(name), "role": role, "session_id": sid,
             "desk": desk or permit.get("desk"), "claimed_at": stamp(at), "via": permit.get("via"),
             "by": permit.get("by")}
    if permit.get("works_as"):
        claim["works_as"] = permit["works_as"]
    pool["claims"][name] = claim
    # the permit that was used, and any other one for this same session: a coordinator opened by the researcher's
    # session is pre-registered by its desktop ID and may claim through its opening line first
    pool["permits"] = [p for p in pool["permits"] if p is not permit
                       and not (sid and p.get("session_id") == sid) and not (claim["desk"] and p.get("desk") == claim["desk"])]
    pool["pending"] = [p for p in pool["pending"] if p.get("session_id") != sid]
    pool["tombstones"] = [t for t in pool["tombstones"]
                          if not ((sid and t.get("session_id") == sid) or (claim["desk"] and t.get("desk") == claim["desk"]))]
    consume_refill(pool, role)
    return claim, note


def promote_session(root, policy, sid, desk, how):
    """Promote a permit waiting for this session, under the lock. A permit that cannot be
    promoted is dropped, so it is not retried on every hook call. Returns the claim or None."""
    permit = None
    try:
        with locked(root) as pool:
            claim = claim_by_session(pool, sid)
            if claim:
                return claim
            permit = permit_for(pool, sid, desk)
            if not permit:
                return None
            claim, note = promote(pool, policy, permit, sid, desk)
            if claim is None and permit in pool["permits"]:
                pool["permits"].remove(permit)
    except (PoolError, OSError):
        return None
    log_event(root, {"event": "claim" if claim else "claim_refused", "how": how, "session_id": sid,
                     "desk": desk or None, "name": (claim or permit).get("name"),
                     "role": (claim or permit).get("role"), "note": note})
    if claim:
        mark_claimed(root, sid, claim)
    return claim


def reattach(root, name, sid, desk, how, still=None, source=None):
    """The claim `name` moves to session sid, its desktop ID kept (1.1.9): when the desktop app went on with the
    session in a new process (how desk, at the SessionStart that source came with; see may_reattach) or when the
    researcher said so in that session (how researcher). Under the lock the claim must still record this desktop ID
    and another session, sid must hold no claim, and still(claim) must hold. Returns the claim, or None and nothing
    changed."""
    try:
        with locked(root) as pool:
            claim = pool["claims"].get(name)
            if (not claim or not desk or claim.get("desk") != desk or claim.get("session_id") == sid
                    or claim_by_session(pool, sid) or (still and not still(claim))):
                return None
            old = claim.get("session_id")
            claim["session_id"] = sid
            claim["reattached_at"] = stamp()
    except (PoolError, OSError):
        return None
    rec = {"event": "reattach", "how": how, "name": name, "old_session_id": old, "session_id": sid, "desk": desk}
    log_event(root, dict(rec, source=source) if source else rec)
    mark_claimed(root, sid, claim)
    return claim


def no_write(pol):
    p = dict(pol)
    p.update(lark_write=[], meegle_write=[], ledger_write=False)
    return p


class Identity:
    """Who a hook call comes from.

    origin: subagent | agent_flag | claim | permit | pending | tombstone | desk_conflict |
            pool_unreadable | researcher.
    researcher: the researcher drives this session (it holds no claim, permit or tombstone):
    hard rules ask instead of deny.
    """

    def __init__(self, role, pol, origin, name=None, researcher=False, claim=None, conflict=None):
        self.role, self.pol, self.origin, self.name = role, pol, origin, name
        self.researcher, self.claim, self.conflict = researcher, claim, conflict
        self.reattached = False                      # this call moved the claim to the session (1.1.9)

    @property
    def label(self):
        """What a message calls the caller: its session name, or what kind of caller it is (1.1.9: until then the
        researcher's own session read " (researcher)" in its prompts)."""
        return self.name or ORIGIN_LABEL.get(self.origin) or self.role


def scribe_ok(pool, policy, claim):
    """The claim is the one unreleased scribe claim: the only session that writes the ledger."""
    scribe = policy.get("scribe_role", "pmo-scribe")
    held = claims_of(pool, scribe)
    return claim.get("role") == scribe and len(held) == 1 and held[0].get("name") == claim.get("name")


def claim_identity(policy, pool, claim):
    role = claim.get("role")
    pol = policy["agents"].get(role)
    if not pol:
        return Identity(role or "unknown", policy["default_agent"], "claim", claim.get("name"), False, claim)
    if role == policy.get("scribe_role", "pmo-scribe") and not scribe_ok(pool, policy, claim):
        pol = no_write(pol)
    return Identity(role, pol, "claim", claim.get("name"), False, claim)


# How long the SessionStart of a forked process waits for the old one's end, and how often it looks (seconds). In the
# app's log of 13 re-sent turns the old process ended about 2 seconds after the new one began twice. The hook's timeout is 30.
REATTACH_WAIT, REATTACH_STEP = 5, 0.2


def may_reattach(root, claim, data, sid):
    """1.1.9: a claim found by this session's desktop ID alone moves to it at its SessionStart when the claim's
    session is offline and this one is the app's next process (startup, clear or fork, not resume). The desktop app
    clears a context by stopping the session's process and starting a new one at the next message, with a new
    session ID and the same desktop ID, source startup; the old one's SessionEnd has marked it offline by then. A
    turn that is rewritten and re-sent goes on in a new process too, source fork, which may begin before the old
    one's end (move_claim). A desktop session runs one process at a time, so a second one with its ID while the first
    runs is one started inside it (claude in its Bash), which stays a desk conflict; resumed later, its source is
    resume. How the old one ended is not looked at: the app reports a clear as other."""
    return (data.get("hook_event_name") == "SessionStart" and (data.get("source") or "startup") in ("startup", "clear", "fork")
            and claim.get("session_id") != sid and offline(root, claim))


def move_claim(root, data, sid, desk):
    """The claim of desktop session desk, moved to sid if may_reattach lets it, or None. At the SessionStart of a
    forked process it is tried again until the claim's process has ended, for REATTACH_WAIT at most and without the
    pool's lock in between. The claim is read anew each time: when a turn is rewritten twice in a row, the first new
    process may have got it meanwhile, and its end is the one to wait for."""
    fork = data.get("hook_event_name") == "SessionStart" and data.get("source") == "fork"
    for left in range(round(REATTACH_WAIT / REATTACH_STEP) if fork else 0, -1, -1):
        claim = claim_by_desk(load(root)[0], desk)
        if claim is None:                                # released meanwhile
            return None
        if may_reattach(root, claim, data, sid):
            claim = reattach(root, claim["name"], sid, desk, "desk", lambda c: may_reattach(root, c, data, sid),
                             source=data.get("source") or "startup")
            if claim:
                return claim
        if left:
            time.sleep(REATTACH_STEP)
    return None


def offline(root, claim):
    """The claim's session ended: its SessionEnd marked it offline."""
    return load_session(root, claim.get("session_id") or "").get("status") == "offline"


def identify(data, policy, root, env=None, promote_permits=True):
    env = os.environ if env is None else env
    agents = policy["agents"]
    agent = data.get("agent_type") or ""
    sid = data.get("session_id") or ""
    desk = env.get(DESK_ENV) or ""
    if data.get("agent_id"):
        pol = agents.get(agent, policy["default_agent"])
        return Identity(agent if agent in agents else (agent or "unknown"),
                        no_write(pol), "subagent")
    if agent in agents:                                  # claude --agent <role> in a terminal
        return Identity(agent, no_write(agents[agent]), "agent_flag")
    pool, ok = load(root)
    if not ok:
        return Identity("unknown", policy["default_agent"], "pool_unreadable")
    claim, moved = claim_by_session(pool, sid), False
    if claim is None and promote_permits and claim_by_desk(pool, desk):
        claim = move_claim(root, data, sid, desk)
        moved = claim is not None
        pool, ok = load(root)
        if not ok:
            return Identity("unknown", policy["default_agent"], "pool_unreadable")
    if claim is None:
        other = claim_by_desk(pool, desk)
        if other is not None:
            return Identity("desk_conflict", policy["default_agent"], "desk_conflict", conflict=other.get("name"))
        permit = permit_for(pool, sid, desk)
        if permit and promote_permits:
            claim = promote_session(root, policy, sid, desk, "hook")
            pool, _ = load(root)
        if claim is None and permit and permit in pool["permits"]:
            return Identity(permit.get("role"), no_write(agents.get(permit.get("role"), policy["default_agent"])),
                            "permit", permit.get("name"))
    if claim:
        who = claim_identity(policy, pool, claim)
        who.reattached = moved
        return who
    pend = pending_for(pool, sid)
    if pend:
        return Identity(pend[0].get("role"), no_write(agents.get(pend[0].get("role"), policy["default_agent"])),
                        "pending", pend[0].get("name"))
    if tombstoned(pool, sid, desk):
        return Identity("released", policy["default_agent"], "tombstone")
    return Identity("researcher", policy["default_agent"], "researcher", researcher=True)


# --------------------------------------------------------------- opening
def said_re(policy, key):
    """A pattern for a word the researcher types, in any of the ways policy.json lists, capitalized or not."""
    return "(?i:%s)" % "|".join(re.escape(word) for word in policy["said"][key])


def opening_permit(root, policy, sid, desk, prompt):
    """The researcher's opening line in a session opened by hand: a permit for the role it names."""
    m = re.match(OPENING_LINE % (said_re(policy, "claim"), said_re(policy, "name")), prompt or "")
    if not m:
        return None, None
    role, name = m.group(1), canonical(policy, m.group(2))
    pol = policy["agents"].get(role)
    if not pol or role_of(policy, name) != role or not is_slot(name):
        return None, "the role %s and the session name %s of the opening line do not go together" % (role, m.group(2))
    if pol.get("fixed_session") and name != pol["fixed_session"]:
        return None, "the session name of %s is always %s, and the opening line has it wrong; change it to “Claim %s (session name %s)” and open another session" % (
            role, pol["fixed_session"], role, pol["fixed_session"])
    try:
        with locked(root) as pool:
            if claim_by_session(pool, sid):
                return None, None
            permit = {"name": name, "role": role, "session_id": sid, "desk": desk or None,
                      "by": "researcher", "via": "opening", "at": stamp()}
            pool["permits"] = [p for p in pool["permits"] if p.get("session_id") != sid]
            pool["permits"].append(permit)
            claim, note = promote(pool, policy, permit, sid, desk)
            if claim is None:
                pool["permits"].remove(permit)
    except (PoolError, OSError) as e:
        return None, str(e)
    log_event(root, {"event": "claim" if claim else "claim_refused", "how": "opening", "session_id": sid,
                     "desk": desk or None, "name": name, "role": role, "note": note})
    if claim:
        mark_claimed(root, sid, claim)
    return claim, note


def take_back(root, policy, sid, desk, text):
    """1.1.9: the researcher's "take back <session name>" in a session whose claim did not move to it after a clear or a re-sent
    turn, because the old process left no end (the app was quit by force, say) or ended too late. The claim moves
    when this session holds none and the claim records this session's desktop ID; whether the old one is offline is
    not asked: the researcher says so.
    (claim, None), (None, why not) with nothing changed, or (None, None) when text is not that line."""
    m = re.match(TAKE_BACK_LINE % said_re(policy, "take_back"), text or "")
    if not m:
        return None, None
    name = canonical(policy, m.group(1)) or m.group(1)
    pl, ok = load(root)
    why = None
    if not ok:
        why = "The claims table .claude/state/pool.json cannot be read, so %s cannot be taken back." % name
    elif claim_by_session(pl, sid):
        why = "This session is %s already and need not take it back." % claim_by_session(pl, sid)["name"]
    elif name not in pl["claims"]:
        why = "The claims table has no %s: its claim is released, or the name is wrong. To open this role again, claim it again with the opening line or a pre-registration." % name
    elif not desk or pl["claims"][name].get("desk") != desk:
        why = ("The claim of %s has the desktop session ID of another session, not of this one, so it cannot be taken back. When a new session is to take its place, the researcher first runs pool.py release %s, "
               "and then it is claimed again with the opening line or a pre-registration." % (name, name))
    claim = None if why else reattach(root, name, sid, desk, "researcher")
    if not why and not claim:
        why = "%s was not taken back: the claims table changed just now; check it with pool.py show and say it once more." % name
    if why:
        log_event(root, {"event": "reattach_refused", "how": "researcher", "name": name, "session_id": sid,
                         "desk": desk or None, "note": why})
    return claim, why


# -------------------------------------------------------------- messages
def header_re(policy):
    names = sorted((policy.get("msg") or {}).values(), key=len, reverse=True)
    return re.compile(r"^\s*(?:\*\*)?(?:[\uff08(【]\u91cd\u53d1[^\uff09)】]*[\uff09)】]\s*)?【(%s)(?:\s*#(%s))?[^】]*】\s*(?:(%s)\s*(?:→|->)\s*(%s))?" % (
        "|".join(re.escape(n) for n in names), ITEM_IN_TEXT, NAME_IN_TEXT, NAME_IN_TEXT))


def parse_message(policy, text):
    """The message header that starts one of the first non-empty lines: kind, work item ID, sender,
    receiver. A header quoted inside a sentence is not a message. None if there is none. id is the first
    work item the header names and ids all of them."""
    if not text or not policy.get("msg"):
        return None
    kinds = {v: k for k, v in policy["msg"].items()}
    rx = header_re(policy)
    lines = [ln for ln in text.splitlines() if ln.strip()][:HEADER_LINES]
    for line in lines:
        m = rx.match(line)
        if not m:
            continue
        named = re.search(r"【%s[^】]*】" % re.escape(m.group(1)), line)       # 【Registration receipt #2140 / #2141】: one answer for several items
        return {"kind": kinds[m.group(1)], "id": m.group(2), "ids": re.findall(r"#(%s)" % ITEM_IN_TEXT, named.group(0)) if named else [],
                "from": canonical(policy, m.group(3)) or m.group(3), "to": canonical(policy, m.group(4)) or m.group(4),
                "line": line.strip()[:200]}
    return None


WHY_RE = re.compile(r"^\s*(?:[-*]\s+)?\**Why:\**\s*`?([a-z]+)", re.I)


def why_of(text):
    """The word in the line `Why:` of a message to the entry, in small letters: it stands right below the header. None when there is none."""
    lines = [ln for ln in (text or "").splitlines() if ln.strip()][:HEADER_LINES + 1]
    return next((m.group(1).lower() for m in map(WHY_RE.match, lines) if m), None)


# ----------------------------------------------------------------- turns
REMINDER_RE = re.compile(r"\s*<system-reminder(?:\s[^>]*)?>.*?</system-reminder>", re.S)
WRAPPER_RE = re.compile(r"\s*(?:Another Claude session sent a message:\s*)?"
                        r"<cross-session-message\b([^>]*)>(.*?)(?:</cross-session-message>|\Z)", re.S)
ATTR_RE = re.compile(r"""([\w-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')""")
SIDE_EVENT_RE = re.compile(r"<side-sessions-event[\s>]")
STARTED_BY = "Background (from the session that started this one):"
GENERATED = re.compile(r"\s*<[a-z]+(?:-[a-z]+)+[\s>]")     # <task-notification> and other text the app writes
FROM_MY_SESSIONS = "the sessions this one opened"
FROM_MY_OPENER = "the session that opened this one"


def strip_reminders(text):
    """text without the <system-reminder> blocks the app may put in front of it, and without the
    white space before what is left."""
    text = text or ""
    while True:
        m = REMINDER_RE.match(text)
        if not m:
            return text.lstrip()
        text = text[m.end():]


def unwrap(text):
    """(body, sender) for a message another session sent: the text inside <cross-session-message>
    (the model sees the line "Another Claude session sent a message:" before it, so that is taken
    too) and {"from": its session ID, "from_name": its title}; (text, None) for anything else."""
    m = WRAPPER_RE.match(text or "")
    if not m:
        return text, None
    attrs = {k: html.unescape(dq or sq) for k, dq, sq in ATTR_RE.findall(m.group(1))}
    return m.group(2).strip(), {"from": attrs.get("from"), "from_name": attrs.get("from-name")}


def turn_origin(policy, prompt):
    """(origin, source) for the turn a prompt starts; origin is agent, researcher or system.

    After the <system-reminder> blocks in front:
    - a <cross-session-message> (after "Another Claude session sent a message:" or not): agent,
      from the sender's title (from-name), or its session ID (from) when it has none;
    - <side-sessions-event>: agent, a session this one opened finished a turn;
    - "Background (from the session that started this one):": agent, the first turn the session
      that opened this one wrote;
    - a message header (parse_message) at the start of one of the first lines: agent, from the
      sender in the header;
    - any other tag the app writes (<task-notification> ...): system, no source;
    - nothing (the app's reminders alone): system, no source;
    - anything else: researcher, no source. A header quoted inside a sentence is the researcher's.
    """
    text = strip_reminders(prompt)
    if not text:
        return "system", None
    _, sender = unwrap(text)
    if sender is not None:
        return "agent", sender.get("from_name") or sender.get("from") or None
    if SIDE_EVENT_RE.match(text):
        return "agent", FROM_MY_SESSIONS
    if text.startswith(STARTED_BY):
        return "agent", FROM_MY_OPENER
    msg = parse_message(policy, text)
    if msg:
        return "agent", msg.get("from")
    if GENERATED.match(text):
        return "system", None
    return "researcher", None


def addressed_to(policy, pool, msg, me):
    """Is this message addressed to the claim me? A work name of my own role that no other session answers for counts as me."""
    to = msg.get("to")
    if not to or to == me["name"]:
        return True
    return is_work_name(to) and role_of(policy, to) == me.get("role") and (pool.get("owners") or {}).get(item_named(pool, to), me["name"]) == me["name"]


def _matches(policy, spec, role):
    """An end of an edge names a role, or a rank: coordinator and task stand for the sequences' own roles, and the
    router and the scribe go by their names (orgspec._edge_targets reads the graph the same way)."""
    pol = policy["agents"].get(role)
    return bool(pol) and (spec == role or (spec == RANK_WORDS[pol["rank"]] and role == role_id(pol["sequence"], pol["rank"])))


def edge_ok(policy, edge, a, b):
    if not (_matches(policy, edge["from"], a) and _matches(policy, edge["to"], b)):
        return False
    sa, sb = policy["agents"][a]["sequence"], policy["agents"][b]["sequence"]
    scope = edge.get("scope")
    if scope == "same_sequence":
        return sa == sb
    if scope == "other_sequences":
        return sa != sb
    return True


def kind_allowed(policy, kind, sender, receiver):
    """Does the dispatch graph let sender send this kind of message to receiver (role names)?"""
    d = policy.get("dispatch") or {}
    rule = (d.get("kinds") or {}).get(kind)
    if rule is None or sender not in policy["agents"] or receiver not in policy["agents"]:
        return False
    if rule.get("along"):
        a, b = (receiver, sender) if rule.get("reverse") else (sender, receiver)
        along = [rule["along"]] if isinstance(rule["along"], str) else rule["along"]    # one group of edges, or several
        return any(edge_ok(policy, e, a, b) for group in along for e in d.get(group, []))
    if rule.get("to") and receiver != rule["to"]:
        return False
    if rule.get("from") and sender != rule["from"]:
        return False
    return True


def receipt_exists(root, item_id):
    if not item_id:
        return False
    sent, key = os.path.join(root, project_paths.HOME, "packages", "sent"), glob.escape(str(item_id))
    return bool(files_in(sent, key + ".json") or files_in(sent, key + "-*.json"))


def receive_checks(policy, root, pool, msg, me):
    """Reminders for a message this claim received; also the norms it breaks, for the log.
    msg["from"] is already resolved to a claim name where possible."""
    out = []
    names = policy["msg"]
    kind, item, sender = msg["kind"], msg.get("id"), msg.get("from")
    sender_claim = pool["claims"].get(sender) if sender else None
    if sender and not sender_claim:
        out.append("the sender %s is not in the claims table of the session pool; check first with pool.py show who sent it" % sender)
    if not addressed_to(policy, pool, msg, me):
        out.append("the heading is addressed to %s, not to this session %s; check whether it came to the wrong one" % (msg["to"], me["name"]))
    if sender_claim and not kind_allowed(policy, kind, sender_claim["role"], me["role"]):
        out.append("in the dispatch graph %s (%s) sends %s (%s) no 【%s】; by the rules it goes through the coordinator of its own team, and between teams the two coordinators deal with each other; settle with the sender first whether you take it on" % (
            sender, sender_claim["role"], me["name"], me["role"], names.get(kind, kind)))
    mine = policy["agents"].get(me["role"]) or {}
    routing = sender_claim and sender_claim["role"] == policy.get("entry_role") and me["role"] == policy.get("router_role")
    if kind == "assign" and item and not receipt_exists(root, item):
        out.append("#%s has no registration receipt in .solo-lab/packages/sent/; an assignment must be registered first, so check with the one that assigned it" % item)
    if kind == "assign" and not item and not routing:
        out.append("the assignment has no work item ID; check first with the one that assigned it whether it is registered")
    if kind == "assign" and mine.get("rank") == 0 and not mine.get("fixed_session") and not is_work_name(msg.get("to")):
        out.append("an assignment to a task session is addressed by its work name, <team>-<short name of the task>, as the registration receipt has it; settle the name with the one that assigned it first")
    if kind == "report" and item:
        owner = (pool.get("owners") or {}).get(item)
        if owner and sender and owner != sender:
            owner_claim, above = pool["claims"].get(owner), False
            if owner_claim and sender_claim:
                o, s = policy["agents"].get(owner_claim["role"]) or {}, policy["agents"].get(sender_claim["role"]) or {}
                above = s.get("sequence") == o.get("sequence") and s.get("rank", 0) > o.get("rank", 0)
            # the owner's own coordinator passing the result up, and whoever reports to the entry, is the normal
            # way; a report from elsewhere may be a late one from the session the item was taken from
            if not above and me["role"] != policy.get("entry_role"):
                out.append("the session responsible for #%s is %s, and this delivery is from %s; it may be a late one from the old session after the work was assigned again, so check it before you use it" % (item, owner, sender))
    return out


# ------------------------------------------------------------ open items
def all_open_items(root, owners=None, until=None):
    """{name: ({#ID: receiver} assigned and not reported back, {#ID: sender} still owed)} from the
    messages the receivers' hooks saw. One pass over dispatch.jsonl. A session owes an item until it reports
    it: to the session it owes it to, or to another one the dispatch graph lets it report to (in_graph, which
    the receiver's hook writes from 1.0.12 on). With until, as it was at that time."""
    owners = owners or {}
    sent, owed = {}, {}
    for rec in read_events(root):
        if rec.get("event") != "message" or not rec.get("id"):
            continue
        if until and (parse_time(rec.get("ts")) or until) > until:
            continue
        kind, item = rec.get("kind"), rec["id"]
        frm, to = rec.get("from"), rec.get("seen_by") or rec.get("to")
        if not frm or not to:
            continue
        if kind == "assign":
            prev = sent.get(frm, {}).get(item)
            if prev and prev != to and owed.get(prev, {}).get(item) == frm:
                owed[prev].pop(item)                 # re-dispatched: the old receiver owes nothing
            sent.setdefault(frm, {})[item] = to
            owed.setdefault(to, {})[item] = frm
        elif kind == "report":
            mine = sent.get(to, {})
            if item in mine and (mine[item] == frm or owners.get(item) == frm):
                mine.pop(item)
            theirs = owed.get(frm, {})
            if theirs.get(item) == to:
                theirs.pop(item)
            elif item in theirs and rec.get("in_graph"):
                # delivered to somebody else, along an edge of the graph: a cross-team request the entry passed on before
                # 1.0.12 is answered to the coordinator that asked for it, and the entry is owed nothing more
                waiting = theirs.pop(item)
                if sent.get(waiting, {}).get(item) == frm:
                    sent[waiting].pop(item)
    names = set(sent) | set(owed)
    return {n: (sent.get(n, {}), owed.get(n, {})) for n in names}


def open_items(root, name, owners=None):
    """([(#ID, receiver)] assigned by name and not reported back, [(#ID, sender)] name still owes)."""
    sent, owed = all_open_items(root, owners).get(name, ({}, {}))
    return sorted(sent.items()), sorted(owed.items())


# ----------------------------------------------- project tasks of held items
# A session whose context was compacted still knows the work items it holds, not where they sit in their
# project task: which decision the task waits on, which conditions of the experiment are settled, what is
# paused. The task's main document keeps that in its Status block (`ledger.py status <project task ID>`; the entry keeps it
# current). So what is injected after a compaction names the project tasks of the items the session holds,
# as far as the registration receipts say (.solo-lab/packages/sent/<ID>.json, written by ledger.py: type, task, source),
# with the command that prints a task's Status block, given once. Local files only: nothing here calls Feishu, and
# whatever cannot be found becomes one line that says so, never an error. The line shares the injection's
# limit with the role text and the open items, and the entry's role text nearly fills it: the line names the
# tasks, not every item again, and the open items are written by session (items_text).
TASK_TYPE = "project_task"            # the contract's main-line type, as a receipt names it
TASKS_SHOWN = 4                        # project tasks named in the line, at most
TASK_ITEMS_SHOWN = 6                   # work items named for one project task, at most
STATUS_CMD = "python3.12 -I .claude/solo-lab/bin/ledger.py status %s"
COMPACTED = "Your context was just compacted. Before you go on, read the status blocks of the project tasks your work belongs to (the rule is in “%s” of your role file): " % COMPACT
NOTHING_HELD = ("Your context was just compacted. The dispatch log has no open work item for this session: when you really have none in hand, say “skipped” and go on; "
                "when you have, find the project task it belongs to, by “%s” of your role file, and first run %s to read its status block." % (COMPACT, STATUS_CMD % "<project task ID>"))
TASK_UNKNOWN = ("the receipts here do not say to which project task %s belongs: when what you have in hand is itself a project task, read its own block; for anything else, look at the field “Source task” with ledger.py get <work item ID>, "
                "and when you have found it, %s; when you cannot find it, say “skipped” and go on")
EACH_TASK = "run %s for each" % (STATUS_CMD % "<project task ID>")
# The router keeps the Status block of every project task that is not archived and the entry answers the researcher from
# them (1.1.0; until then the entry kept them), so both read them all, whatever they hold.
ENTRY_COMPACTED = "Your context was just compacted. Before you go on, read the status blocks of the project tasks (the rule is in “%s” of your role file): " % COMPACT
ENTRY_TASKS = ENTRY_COMPACTED + "your open items belong to project task %s; for these and for the others that are not archived (ledger.py query tasks lists them), " + EACH_TASK + "."
ENTRY_NOTHING = ENTRY_COMPACTED + "list the project tasks that are not archived with ledger.py query tasks, and " + EACH_TASK + "; when there is none, say “skipped” and go on."
HINT_FAILED = "Your context was just compacted. The receipts here could not be searched for the project tasks of the work items in hand (%%s): find them yourself, by “%s” of your role file; when you cannot find them, say “skipped” and go on." % COMPACT


# <ID>.json, <ID>-<draft file>.json; not reply-<ID>-….json
RECEIPT_NAME = re.compile(r"(\d+)(?:-.*)?\.json$")


def receipt_files(root):
    """{work item ID: [paths]} of the registration receipts in .solo-lab/packages/sent/, <ID>.json before <ID>-<draft
    file>.json, from one listing of the folder; {} when it cannot be listed."""
    sent, out = os.path.join(root, project_paths.HOME, "packages", "sent"), {}
    try:
        names = os.listdir(sent)
    except OSError:
        return out
    for name in sorted(names, key=lambda n: ("-" in n, n)):
        m = RECEIPT_NAME.match(name)
        if m:
            out.setdefault(m.group(1), []).append(os.path.join(sent, name))
    return out


AT_REGISTRATION = "registration"   # 1.2.0 (D1): decided_by of a decision its default action settled as it was registered


def registration_receipt(root, item_id, files=None, seen=None):
    """The registration receipt of a work item, .solo-lab/packages/sent/<ID>.json or <ID>-<draft file>.json; {} when
    there is none or it cannot be read. files: receipt_files(root), when the caller looks up many; seen:
    receipts read before, by ID."""
    key = str(item_id)
    if seen is not None and key in seen:
        return seen[key]
    found = {}
    for path in (receipt_files(root) if files is None else files).get(key, []):
        try:
            with open(path, encoding="utf-8") as f:
                rec = json.load(f)
        except (OSError, ValueError):
            continue
        if isinstance(rec, dict) and str(rec.get("work_item_id")) == key:
            found = rec
            break
    if seen is not None:
        seen[key] = found
    return found


def project_task_of(root, item_id, files=None):
    """The ID of the project task a work item belongs to, by its registration receipt alone: the item itself when it
    is a project task, else the task the receipt names. None when there is no receipt."""
    item = str(item_id or "").lstrip("#")
    rec = registration_receipt(root, item, files)
    return item if rec.get("type") == TASK_TYPE else rec.get("task")


def listed(ids, shown):
    """#1, #2 … for the first IDs, then how many there are when more."""
    text = ", ".join("#%s" % i for i in ids[:shown])
    return text + (" and more, %d in all" % len(ids) if len(ids) > shown else "")


def status_hint(root, items, entry=False):
    """What a session is told once its context was compacted: the project tasks of the work items it holds
    (items: their IDs, the ones it is working on first) and the command that prints a task's Status block, written
    once: with the task's ID when there is one task, with a placeholder when there are several. For an item
    whose project task the receipts do not give, how to find it and that it may be skipped; with no item, that
    there is nothing to read. The entry keeps the Status block of every project task that is not archived: it is
    told to list those and read each, whatever it holds, and its own items are named by their tasks alone (the open
    items above the line have the IDs). One paragraph; never raises."""
    try:
        ids = []
        for i in items or []:
            i = str(i or "").lstrip("#")
            if re.fullmatch(r"\d+", i) and i not in ids:
                ids.append(i)
        tasks, unknown, files = {}, [], receipt_files(root) if ids else {}       # the folder is listed once
        for i in ids:
            task = project_task_of(root, i, files)
            if task:
                tasks.setdefault(task, []).append(i)
            else:
                unknown.append(i)
        if entry:
            return ENTRY_TASKS % listed(list(tasks), TASKS_SHOWN) if tasks else ENTRY_NOTHING
        if not ids:
            return NOTHING_HELD
        shown = list(tasks.items())[:TASKS_SHOWN]
        one = len(tasks) == 1                        # one task: the command with its ID; several: the command once
        parts = []
        for task, held in shown:
            held = [i for i in held if i != task]
            parts.append("%sproject task #%s%s" % ("%s: part of " % listed(held, TASK_ITEMS_SHOWN) if held else "in hand: ", task,
                                            ", run %s" % (STATUS_CMD % task) if one else ""))
        if len(tasks) > TASKS_SHOWN:
            parts.append("%d more project tasks, which ledger.py query tasks lists" % (len(tasks) - TASKS_SHOWN))
        if not one and tasks:
            parts.append(EACH_TASK)
        if unknown:
            parts.append(TASK_UNKNOWN % (listed(unknown, TASK_ITEMS_SHOWN),
                                         "run %s" % (STATUS_CMD % "<project task ID>") if one or not tasks else "read it with the command above"))
        return COMPACTED + "; ".join(parts) + "."
    except Exception as e:                           # a hint, never a reason to fail the hook
        return HINT_FAILED % (str(e)[:ERROR_SHOWN] or type(e).__name__)


def reads_every_task(policy, role):
    """The two sessions that read the Status block of every project task that is not archived, whatever they hold: the
    router keeps them (1.1.0; until then the entry did), and the entry answers the researcher from them."""
    return role in (policy.get("entry_role"), policy.get("router_role"))


def compaction_hint(root, policy, claim, owners=None, current=None):
    """status_hint for the session that holds claim, from the open items the dispatch log gives it and the item
    its status file names (current). Whatever goes wrong on the way becomes the line that says so."""
    try:
        sent, owed = open_items(root, claim.get("name"), owners)
        return status_hint(root, held_items(sent, owed, current), entry=reads_every_task(policy, claim.get("role")))
    except Exception as e:
        return HINT_FAILED % (str(e)[:ERROR_SHOWN] or type(e).__name__)


def role_body(root, role):
    try:
        with open(os.path.join(root, ".claude", "agents", role + ".md"), encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return ""
    if text.startswith("---\n"):
        end = text.find("\n---\n", 4)
        if end >= 0:
            text = text[end + 5:]
    return text.strip()


def role_core(body):
    """The part of a role file's text that is injected: what comes before ON_DEMAND, all of it when the file
    has no such heading."""
    at = body.find("\n" + ON_DEMAND)
    return body[:at].rstrip() if at >= 0 else body


def title_of(root, claim):
    """The title of a session: the name of the project in brackets, then what the session is called."""
    plan = load_json(os.path.join(root, ".claude", "solo-lab", "pool-plan.json"), {}) or {}
    return "[%s] %s" % (plan.get("label") or "", called(claim))


def tag_of(policy, claim):
    """What a comment on Feishu and an entry in the activity log begin with: the name people know the session by."""
    return "[%s]" % called(claim) if called(claim) else (policy["agents"].get((claim or {}).get("role")) or {}).get("tag", "")


def describe(policy, claim):
    works = ", working as %s" % claim["works_as"] if claim.get("works_as") else ""
    return "%s%s (role %s, tag %s)" % (claim.get("name"), works, claim.get("role"), tag_of(policy, claim))


def items_text(pairs, fmt, more):
    """The first ITEMS_SHOWN of [(#ID, session)], the items of one session written together (#1, #2→X; #3→Y):
    a session that assigned many items to a few others sees them all in little room."""
    groups = {}
    for item, other in pairs[:ITEMS_SHOWN]:
        groups.setdefault(other, []).append("#%s" % item)
    shown = [fmt % (", ".join(ids), other) for other, ids in groups.items()]
    if len(pairs) > ITEMS_SHOWN:
        shown.append(more % (len(pairs) - ITEMS_SHOWN))
    return "; ".join(shown)


def held_items(sent, owed, current=None):
    """The IDs of the work items a session holds, the ones it works on first: what it still owes, the item
    its last 【Assignment】 or 【Go ahead】 named, or the general task the scribe wrote to it about (current), then what it assigned and
    has not got back."""
    ids = [i for i, _ in owed] + [current] + [i for i, _ in sent]
    return [i for n, i in enumerate(ids) if i and i not in ids[:n]]


def injection(root, policy, claim, reason="", limit=INJECT_LIMIT, owners=None, compacted=False, current=None):
    """Role text injected after a claim, a resume, a compaction or a /clear: the role definition
    without frontmatter, the open items and a pointer, at most limit units (units): what does not fit is cut
    from the end of the role text, with a pointer to the file. After a compaction (compacted) it ends with
    the project tasks of the items the session holds and the command that reads a task's Status block
    (status_hint); current is the work item the session's status file names."""
    name, role = claim.get("name"), claim.get("role")
    sent, owed = open_items(root, name, owners)
    items = []
    if sent:
        items.append("assigned and not delivered yet: " + items_text(sent, "%s→%s", "%d more, which pool.py show --recover lists in full"))
    if owed:
        items.append("still to be delivered: " + items_text(owed, "%s (to %s)", "%d more"))
    head = "%sThis session is %s. The role text below tells you your work." % (reason, describe(policy, claim))
    tail = "Open items: %s. The ledger and the status blocks are the record: read a work item with ledger.py get before you start on it, and find a session with pool.py show. The full role text is .claude/agents/%s.md: before you do something that the text above names a section for, read that section in the file." % (
        "; ".join(items) or "none", role)
    if compacted:
        tail += "\n\n" + status_hint(root, held_items(sent, owed, current), entry=reads_every_task(policy, role))
    body = role_core(role_body(root, role))
    room = limit - units(head) - units(tail) - 2 * units(JOIN)
    if units(body) > room:
        cut = "… (the rest is in .claude/agents/%s.md)" % role
        body = clip(body, room - units(cut)) + cut
    return clip(JOIN.join(x for x in (head, body, tail) if x), limit)


def reminder_line(policy, claim):
    pol = policy["agents"].get(claim.get("role")) or {}
    return "You are %s%s (%s %s), tag %s. Work is assigned, delivered and registered by message, with the headings of CLAUDE.md; before you write to a session, find it with pool.py show." % (
        claim.get("name"), ", working as %s" % claim["works_as"] if claim.get("works_as") else "", pol.get("sequence_cn") or pol.get("sequence", ""), RANK_NAMES.get(pol.get("rank"), "?"), tag_of(policy, claim))


# ------------------------------------------------------------------ view
def last_activity(st):
    times = [t for t in (parse_time(st.get("last_tool_at")), parse_time(st.get("status_at"))) if t]
    return max(times) if times else None


def after_stop(st):
    """The status of a session, idle since the stop when the researcher stopped its turn. No hook runs at a stop, so its file goes on
    saying busy: in the test project, 2026-12-31, “in use by the researcher” would have held for as long as nobody woke the session."""
    if st.get("status") != "busy":
        return st
    path = transcript_of(st)
    try:
        halt = last_stop(path, last_activity(st)) if path else None
    except OSError:
        halt = None
    return dict(st, status="idle", status_at=stamp(halt.astimezone())) if halt else st


def focus_expired(st, at=None):
    """A focus flag lapses once its session has been idle for 30 minutes."""
    at = at or now()
    since = parse_time(st.get("status_at"))
    return st.get("status") in ("idle", "idle_bg", "offline") and bool(since) and at - since > FOCUS_IDLE


NOT_REATTACHED = ("NOT RE-ATTACHED: %(name)s. Its process %(end)s; the process in that desktop session now (source %(source)s, "
                  "started %(began)s) holds no role. The researcher sends “%(word)s %(name)s” alone, as one message, in that session.")


def not_reattached(policy, pool, claim, st, sessions):
    """The line about a claim whose desktop session went on in a new process without it, or None. st is the status of
    the claim's process. A new process is one of the same desktop session, not offline and without a claim, that was
    active after the claim's process ended; or a forked one (a turn rewritten and re-sent) when the claim's process
    began before it and did nothing since, but for what it still wrote within REATTACH_WAIT as it was stopped. The
    times leave out a claude started inside a session that goes on, and files left by processes without an end."""
    held = {c.get("session_id") for c in pool["claims"].values()}
    end = parse_time(st.get("status_at")) if st.get("status") == "offline" else None
    began, active = parse_time(st.get("started_at")), last_activity(dict(st, status_at=st.get("prev_status_at")) if end else st)
    found = []
    for new in sessions.values():
        start, seen = parse_time(new.get("started_at")), last_activity(new)
        if not claim.get("desk") or new.get("desk") != claim["desk"] or new.get("session_id") in held \
                or new.get("status") == "offline" or not start or not seen:
            continue
        earlier = not began or began <= start
        quiet = not active or active <= start + datetime.timedelta(seconds=REATTACH_WAIT)
        if (new.get("source") == "fork" and earlier and quiet) or (end and seen > end):
            found.append((start, new.get("source")))
    if not found:
        return None
    start, source = max(found)
    return NOT_REATTACHED % {"name": claim.get("name"), "end": "ended at %s" % stamp(end) if end else "has no end on record",
                             "source": source, "began": stamp(start), "word": policy["said"]["take_back"][0]}


# ------------------------------------------- stopped by the researcher (1.3.6)
# No hook runs when the researcher presses Stop, or when they turn down a call. The app writes this line into the
# transcript as a message of theirs, and nothing else tells of it: the next message of another session sets the status to
# busy and then idle again. On 2026-12-29 a program stood still for 26 hours that way, and the pool showed its session as idle.
STOP_MARK = "[Request interrupted by user"
TAIL_READ = 4 * 1024 * 1024                    # of a transcript, from its end; one of a coordinator grows to 47 MB


def transcript_of(st):
    """The transcript of a session: the path its hooks were given, else the file of its ID where Claude Code keeps them."""
    path = st.get("transcript")
    if path and os.path.isfile(path):
        return path
    home = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
    found = glob.glob(os.path.join(glob.escape(home), "projects", "*", "%s.jsonl" % glob.escape(st.get("session_id") or "-")))
    return found[0] if found else None


def last_stop(path, since=None, size=TAIL_READ):
    """The time of the last interruption in the end of a transcript that came after since, or None. OSError when it cannot
    be read. The words count only as a message of their own: a session that reads or quotes them was not stopped by it."""
    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        start = max(0, f.tell() - size)
        f.seek(start)
        lines = f.read().split(b"\n")[1 if start else 0:]
    mark = STOP_MARK.encode()
    for line in reversed(lines):
        if mark not in line:
            continue
        try:
            rec = json.loads(line)
            content = rec["message"]["content"]
        except (ValueError, KeyError, TypeError):
            continue
        if rec.get("type") != "user" or rec.get("isSidechain"):
            continue
        texts = [content] if isinstance(content, str) else [b.get("text") or "" for b in content if isinstance(b, dict) and b.get("type") == "text"]
        at = parse_time(rec.get("timestamp"))
        if at and any(t.startswith(STOP_MARK) for t in texts):
            return at if not since or at > since else None
    return None


SEEN_AFTER = datetime.timedelta(seconds=3)     # a message finished later than this before an answer was not read yet: on 2026-12-31 and 2027-01-01 one came 51 and 88 ms before


def _texts(content):
    return [content] if isinstance(content, str) else [b.get("text") or "" for b in content or [] if isinstance(b, dict) and b.get("type") == "text"]


def said(path, policy, snippet=None, at=None, size=TAIL_READ):
    """What the researcher said in a session, from its transcript: {at, words, answered, late, clicked}. None when nothing fits.
    The last message of theirs, or the last with snippet in it, or the one nearest to the time at, within two minutes. answered is
    the message they answered: the last one that was finished SEEN_AFTER before theirs; late are those after it, which they had
    probably not seen. Of an option they clicked, answered is the question. Never what another session or the app wrote. OSError when it cannot be read."""
    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        start = max(0, f.tell() - size)
        f.seek(start)
        lines = f.read().split(b"\n")[1 if start else 0:]
    told, found, squeeze = [], [], lambda s: "".join(s.split())
    for line in lines:
        try:
            rec = json.loads(line)
            content, when = rec["message"]["content"], parse_time(rec.get("timestamp"))
        except (ValueError, KeyError, TypeError):
            continue
        if rec.get("isSidechain") or not when:
            continue
        if rec.get("type") == "assistant":
            words, ident = "\n".join(x for x in _texts(content) if x.strip()), rec["message"].get("id")
            if words and told and ident and told[-1][2] == ident:       # one message comes in several lines: finished with the last
                told[-1] = (when, told[-1][1] + "\n" + words, ident)
            elif words:
                told.append((when, words, ident))
            continue
        if rec.get("type") != "user":
            continue
        result = rec.get("toolUseResult")
        if isinstance(result, dict) and isinstance(result.get("answers"), dict) and result.get("questions"):
            for question, answer in result["answers"].items():
                found.append({"at": when, "words": str(answer), "answered": question, "late": [], "clicked": True})
            continue
        kind = (rec.get("origin") or {}).get("kind")
        words = "\n".join(x for x in _texts(content) if x.strip() and not x.startswith("[Image")).strip()
        if rec.get("isMeta") or rec.get("isCompactSummary") or not words or words.startswith(STOP_MARK) or kind not in (None, "human") \
                or not kind and turn_origin(policy, words)[0] != "researcher":
            continue
        seen = [m for m in told if when - m[0] >= SEEN_AFTER]
        found.append({"at": when, "words": words, "answered": seen[-1][1] if seen else None, "late": [m[1] for m in told[len(seen):]], "clicked": False})
    fits = [f for f in found if not snippet or squeeze(snippet) in squeeze(f["words"])]
    if at:
        fits = sorted((f for f in fits if abs(f["at"] - at) <= datetime.timedelta(minutes=2)), key=lambda f: abs(f["at"] - at), reverse=True)
    if fits:
        return fits[-1]
    return said(path, policy, snippet, at, sys.maxsize) if start else None


def stopped(root, name, st, owners=None):
    """What stands still because the researcher stopped this session: None when they did not, or wrote in its window since;
    ("stopped", time, {#ID: who assigned it}) with the work it owed then and still owes; ("unknown", None, what it owes) when its
    transcript cannot be read. What another session passes on of their words does not end a stop."""
    owes = lambda until=None: dict(all_open_items(root, owners, until).get(name, ({}, {}))[1])       # noqa: E731
    at = parse_time(st.get("stopped_at"))
    if not at:
        path = transcript_of(st)
        try:
            at = last_stop(path, parse_time(st.get("researcher_at"))) if path else None
        except OSError:
            path = None
        if not path:
            return ("unknown", None, owes()) if owes() else None
        if not at:
            return None
    then, still = owes(at), owes()
    return "stopped", at, {item: by for item, by in still.items() if item in then}


def stops(root, pool, sessions=None):
    """{name: what stopped() says} of the sessions whose work stands still, or of which nobody can tell."""
    sessions = all_sessions(root) if sessions is None else sessions
    found = {n: stopped(root, n, sessions[c["session_id"]], pool.get("owners")) for n, c in pool["claims"].items() if c.get("session_id") in sessions}
    return {n: s for n, s in found.items() if s}


def stands_still(items):
    return ", ".join("#%s (assigned by %s)" % row for row in sorted(items.items()))


GO_ON = "go on with #%s"                      # what the researcher writes in the window of a stopped session, in their own language


def researcher_seen(pool, sessions):
    """When the researcher last wrote in a window of the pool, or None. Sessions without a claim do not count."""
    times = [parse_time((sessions.get(c.get("session_id")) or {}).get("researcher_at")) for c in pool["claims"].values()]
    return max((t for t in times if t), default=None)


def at_computer(pool, sessions, at=None):
    seen = researcher_seen(pool, sessions)
    return bool(seen) and (at or now()) - seen < AT_COMPUTER


def place(root, policy, pool, me, role, item=None, at=None):
    """Who gets making work of this role, asked by the coordinator with the claim me: (verdict, session name or None, reason).
    The first that fits: session, one that goes on with the work item, or is idle and owes nothing; open, a new one, since
    the researcher began this turn in this window; card, a start card, since they are at the computer; subagent.
    The app opens a session without a click only in a turn they began themselves, and shows no card on a phone."""
    at, sessions = at or now(), all_sessions(root)
    rows = [r for r in session_view(root, policy, pool, sessions, at) if r["role"] == role]
    owner = (pool.get("owners") or {}).get(str(item)) if item else None
    halted = {n for n, s in stops(root, pool, sessions).items() if s[0] == "stopped"}
    if any(r["name"] == owner and r["status"] != "offline" for r in rows):
        return "session", owner, "it has #%s in hand%s" % (item, "; the researcher stopped it, so it goes on only once they write in its window" if owner in halted else "")
    items = all_open_items(root, pool.get("owners"))
    for r in rows:
        if r["status"] == "idle" and not r["focus"] and r["name"] not in halted and not items.get(r["name"], ({}, {}))[1]:
            return "session", r["name"], "it is idle and owes no work"
    waiting = [p for p in pool["permits"] if p.get("role") == role]
    limit, cap = role_limit(policy, role), (policy.get("pool") or {}).get("max_sessions")
    if len(rows) + len(waiting) >= limit:
        return "subagent", None, "no task session is free, and the team has its %d" % limit
    if cap and len(pool["claims"]) + len(pool["permits"]) >= cap:
        return "subagent", None, "no task session is free, and the pool has its %d sessions" % cap
    if (sessions.get(me.get("session_id")) or {}).get("turn_origin") == "researcher":
        return "open", None, "no task session is free, and the researcher began this turn in this window"
    if at_computer(pool, sessions, at):
        return "card", None, "no task session is free, and the researcher wrote in the pool less than %d minutes ago" % (AT_COMPUTER.total_seconds() // 60)
    return "subagent", None, "no task session is free, and the researcher is away"


def session_view(root, policy, pool, sessions=None, at=None):
    """One row per claim: name, role, status (with uncertain for a busy session gone quiet), work
    items, last activity, desktop ID, permission mode, focus flag, quota pause, status before the end, and the line
    about a claim its session did not get back (not_reattached)."""
    at = at or now()
    sessions = all_sessions(root) if sessions is None else sessions
    owners = {}
    for item, owner in (pool.get("owners") or {}).items():
        owners.setdefault(owner, []).append(item)
    rows = []
    for name, claim in sorted(pool["claims"].items()):
        st = after_stop(sessions.get(claim.get("session_id")) or {})
        status = st.get("status") or "unknown"
        last = last_activity(st)
        if status == "busy" and last and at - last > STALE_BUSY:
            status = "uncertain"
        focus = (pool.get("focus") or {}).get(name)
        focus_left = None
        if focus:
            if focus_expired(st, at):
                focus = None
            elif st.get("status") in ("idle", "idle_bg", "offline") and parse_time(st.get("status_at")):
                focus_left = int((FOCUS_IDLE - (at - parse_time(st["status_at"]))).total_seconds() // 60)
        rows.append({"name": name, "called": called(claim), "short": claim.get("short"), "role": claim.get("role"), "status": status,
                     "work_items": sorted(owners.get(name, [])), "last": stamp(last) if last else None,
                     "desk": claim.get("desk"), "permission_mode": st.get("permission_mode"), "cwd": st.get("cwd"),
                     "version": st.get("version"), "plugin_version": st.get("plugin_version"),
                     "denied": st.get("denied", 0), "focus": focus, "focus_left_min": focus_left,
                     "quota": st.get("quota"), "quota_at": st.get("quota_at"),
                     "prev_status": st.get("prev_status"), "last_message": st.get("last_message"),
                     "not_reattached": not_reattached(policy, pool, claim, st, sessions)})
    return rows


def mixed_modes(rows):
    """Names whose permission-mode class differs from most of the pool."""
    classes = [mode_class(r.get("permission_mode")) for r in rows if r.get("permission_mode")]
    if len(set(classes)) < 2:
        return []
    major = max(set(classes), key=classes.count)
    return [r["name"] for r in rows if r.get("permission_mode") and mode_class(r["permission_mode"]) != major]


# ------------------------------------------------- shared by the session scripts
# What pool_cmd.py, notify.py, todo.py and route.py all use: who is running the script, the hook policy,
# the inbox files. Until 1.1.0 this was in route.py.
def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


# ------------------------------------------------------- inbox & focus
def inbox_key(msg):
    return msg.get("id") or "%s|%s" % (msg.get("ts"), msg.get("text"))


def inbox_unread(path):
    """Unread messages in path, oldest first; lines that are not JSON objects are skipped."""
    if not os.path.isfile(path):
        return []
    out = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if isinstance(msg, dict) and not msg.get("read"):
                out.append(msg)
    return out


def inbox_mark_read(path, keys):
    """Mark the messages with these keys read, under a lock; other lines are kept as they are."""
    if not keys or not os.path.isfile(path):
        return
    with open(path + ".lock", "a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            with open(path, encoding="utf-8") as f:
                lines = f.read().splitlines()
            out = []
            for line in lines:
                try:
                    msg = json.loads(line)
                except ValueError:
                    out.append(line)
                    continue
                if isinstance(msg, dict) and not msg.get("read") and inbox_key(msg) in keys:
                    msg["read"] = True
                    line = json.dumps(msg, ensure_ascii=False)
                out.append(line)
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                f.write("\n".join(out) + "\n")
            os.replace(tmp, path)
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def inbox_line(msg):
    head = str(msg.get("ts", ""))[:16]
    if msg.get("from"):
        head += " from %s" % msg["from"]
    if msg.get("work_item"):
        head += ", work item #%s" % msg["work_item"]
    return "- %s: %s" % (head, str(msg.get("text") or "").strip())


def inboxes(root, policy, claim):
    """The inbox files of a session: its own, and its role's when the role has one session. One file where the
    two are the same file: Alg-coordinator.jsonl and alg-coordinator.jsonl are, on a file system that does not tell upper case
    from lower (macOS by default), and until 1.1.5 such a session was shown every message twice."""
    box = os.path.join(root, project_paths.HOME, "inbox")
    paths = [os.path.join(box, claim["name"] + ".jsonl")]
    if role_limit(policy, claim.get("role")) == 1:
        by_role = os.path.join(box, claim["role"] + ".jsonl")
        if not (os.path.exists(paths[0]) and os.path.exists(by_role) and os.path.samefile(paths[0], by_role)):
            paths.append(by_role)
    return paths


FOCUS_NOTE = ("This session is in use by the researcher: tasks that other sessions send go only into its inbox and do not wake me%s. This ends by itself once I have been idle for %d minutes, which would be at %s; "
              "it also ends when you speak in another session while I am idle. To end it now, say “%s”.")
FOCUS_IDLE_OUT = "idle for %d minutes" % (FOCUS_IDLE.total_seconds() // 60)
FOCUS_LEFT = "the researcher spoke in %s"


def focus_note(root, policy, pl, claim, at=None):
    """The line a session the researcher is using ends every reply to the researcher with (1.1.6): the state, what
    it means for the other sessions, when it ends by itself and what to say to end it now. None when the session
    carries no flag. The researcher saw none of this: two sessions kept what others sent them for 12 and 41
    minutes while he thought the work went on (2026-11-27). The clock is this moment plus FOCUS_IDLE, so the
    session asks for the line right before it answers; it is local time, as the researcher reads it."""
    if claim["name"] not in (pl.get("focus") or {}):
        return None
    waiting = sum(len(inbox_unread(p)) for p in inboxes(root, policy, claim))
    until = ((at or now()) + FOCUS_IDLE).astimezone()
    return FOCUS_NOTE % (" (%d messages are waiting)" % waiting if waiting else "", FOCUS_IDLE.total_seconds() // 60,
                         until.strftime("%H:%M"), policy["said"]["focus_off"][0])


def focus_over(root, policy, pl, me, at, here=False):
    """[(session name, why)]: the other sessions whose flag “in use by the researcher” no longer holds, seen from the turn of me
    (None: from a command nobody's turn runs).
    A flag stands for "the researcher is in that session". It is over once the session has been idle for
    FOCUS_IDLE, and, when the researcher types in this session (here), once it is idle at all: he is here, not
    there. A session still busy with what he asked keeps its flag. Until 1.1.5 only the session's own next turn
    found its flag lapsed, so what waited in its inbox waited until somebody wrote to it again (41 minutes once,
    11 of them after the flag had lapsed, 2026-11-27)."""
    out = []
    for name in sorted(pl.get("focus") or {}):
        claim = pl["claims"].get(name)
        if name == (me or {}).get("name") or not claim:
            continue
        st = after_stop(load_session(root, claim.get("session_id") or ""))
        if focus_expired(st, at):
            out.append((name, FOCUS_IDLE_OUT))
        elif here and st.get("status") in ("idle", "idle_bg", "offline"):
            out.append((name, FOCUS_LEFT % me["name"]))    # here is said of a session's own turn
    return out


def end_focus(root, policy, me, over):
    """Take the flags of focus_over off, under the lock. Returns [(name, why, unread)] for those this call took
    off: each session is told when the researcher comes back to it (focus_lapsed), and one with messages unread
    goes onto the list of sessions to wake, which the router's turns read until that session has had a turn."""
    done = []
    with locked(root) as pl:
        for name, why in over:
            claim = pl["claims"].get(name)
            if name not in pl.get("focus", {}) or not claim:
                continue
            del pl["focus"][name]
            unread = sum(len(inbox_unread(p)) for p in inboxes(root, policy, claim))
            if unread:
                pl.setdefault("wake", {})[name] = {"at": stamp(), "why": why, "unread": unread}
            done.append((name, why, unread, claim.get("session_id") or ""))
    for name, why, unread, sid in done:
        update_session(root, sid, lambda st: st.update({"focus_lapsed": True}))
        log_event(root, {"event": "focus_expired", "name": name, "why": why, "seen_by": (me or {}).get("name"), "unread": unread})
    return [d[:3] for d in done]


def append_inbox(root, role, msg):
    path = os.path.join(root, project_paths.HOME, "inbox", role + ".jsonl")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".lock", "a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            with open(path, "a", encoding="utf-8") as f:
                f.write(json.dumps(msg, ensure_ascii=False) + "\n")
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


ORIGIN_LABEL = {"researcher": "a session of the researcher", "desk_conflict": "a process that shares its desktop session ID with a claimed session",
                "tombstone": "a session whose claim is released", "permit": "a session that is not promoted yet", "pending": "a session that is not promoted yet",
                "pool_unreadable": "a session, while the claims table cannot be read", "outside": "a session of another directory",
                "no_session": "a process without a session ID"}
# 1.1.9: what a command only the researcher runs says to anyone else who is not a pool session.
RESEARCHER_HERE = "a command for the researcher alone, to be run in a terminal or in a session that was opened in this project directory"


def sender_label(me, origin):
    """Who a message or request is from: the claim's name, or what kind of caller ran the script.
    A process with neither a session ID nor a desktop ID is a plain terminal, not a session."""
    if me:
        return me["name"]
    if origin == "researcher" and not os.environ.get(SESSION_ENV) and not os.environ.get(DESK_ENV):
        return "a process in the terminal (without a session ID)"
    return ORIGIN_LABEL.get(origin, "a session without a claim")


# ------------------------------------------------------------------ pool
def load_policy(root):
    return load_json(os.path.join(root, ".claude", "hooks", "policy.json"), None)


def caller(root, policy):
    """(claim, origin) of the session running this script, from its Bash environment. A desktop ID whose
    claim belongs to another session counts as a desk conflict, not as that claim: the hook moves a claim to
    the session's next process, at its SessionStart. A session the project's hooks have never seen (1.1.9: no
    status file of it under .claude/state/sessions/) was opened in another directory and only cd'ed here: it is
    not the researcher's (origin outside). A process without a session ID is a terminal, and is, unless Claude
    started it (1.3.0: CLAUDECODE is set): a command took the session ID away, and it is nobody (origin no_session)."""
    sid = os.environ.get(SESSION_ENV) or ""
    desk = os.environ.get(DESK_ENV) or ""
    pl, ok = load(root)
    if not ok:
        return None, "pool_unreadable"
    claim = claim_by_session(pl, sid)
    if claim:
        return claim, "claim"
    if claim_by_desk(pl, desk):
        return None, "desk_conflict"
    if permit_for(pl, sid, desk):
        return None, "permit"
    if pending_for(pl, sid):
        return None, "pending"
    if tombstoned(pl, sid, desk):
        return None, "tombstone"
    if sid and not os.path.isfile(session_file(root, sid)):
        return None, "outside"
    if not sid and os.environ.get("CLAUDECODE"):
        return None, "no_session"
    return None, "researcher"


def need_pool(root):
    policy = load_policy(root)
    if not policy:
        raise SystemExit(".claude/hooks/policy.json cannot be read: this directory is not initialized yet")
    return policy


def open_todos(pl):
    return [t for t in pl.get("todos", []) if isinstance(t.get("n"), int)]


def stale_todo(t):
    """Was this line written before 1.1.6? It has no work item and lacks what a researcher to-do is made of (why, and
    when it counts as done), so nothing carries it to Feishu: whoever knows the matter writes it again."""
    return not t.get("work_item") and not ((t.get("why") or "").strip() and (t.get("done_when") or "").strip())



def main(argv=None):
    """`pool.py <command>`: the commands are in pool_cmd.py. The hooks load this file on every tool call and
    must not pay for what the commands import."""
    import pool_cmd
    return pool_cmd.main(argv)


if __name__ == "__main__":
    raise SystemExit(main())

