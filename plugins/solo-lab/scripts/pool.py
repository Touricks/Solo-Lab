#!/usr/bin/env python3
"""Session pool state.

Every org role runs as a desktop session the researcher can see and talk
to. A session becomes a role by claiming it, and a claim needs a permit:
- a pre-registration (pool.py expect) by the session that opened it, keyed by the new
  session's desktop ID (or, in a terminal, its session ID); or
- the opening line the researcher pastes into a new top-level session,
  "认领 <角色>（会话名 <名字>）…", for +1 roles only.
Hooks turn a permit into a claim; the commands (pool_cmd.py) only write permits and pending entries.

A claim belongs to one session ID. Its desktop ID moves it to a new session ID only after
/clear: the old session's SessionEnd(clear) and the new session's SessionStart(clear) with
the same desktop ID (or, without it, a pairing by time). A resume keeps the session ID, so
it needs no move. Any other process that shows the same desktop ID, such as a claude
started (or resumed) from that session's shell, is a desk conflict: it holds no role and
no write right.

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

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))      # python -I leaves the script's directory out
import project_paths  # noqa: E402

# Session names, from 1.1.0. A sequence's lead (+1) is named without a number, Alg-p1: there is one. Its members
# (+0) are pool slots, Alg-p0-01; on a package or a work item a member goes by a work name after the work item,
# Alg-p0-2101. The PMO's lead is the entry, PMO-p1, and its two fixed members are
# PMO-p0-router and PMO-p0-ledger (the scribe).
# A name from before 1.1.0 is read where an old message, package or work item still carries one (current_name).
OPENING_RE = re.compile(r"^\s*认领\s*([a-z]+-p1)\s*[（(]\s*会话名\s*[：:]?\s*([A-Za-z]+-[pP][0-2][\w-]*)\s*[)）]")
# 1.1.9: the researcher takes a claim back into the session he types in, the whole message this one line.
TAKE_BACK_RE = re.compile(r"^\s*接回\s*[：:]?\s*([A-Za-z]+-[pP][0-2][\w-]*)\s*[。.]?\s*$")
FIXED_WORDS = ("router", "ledger")
NAME_RE = re.compile(r"^([A-Za-z]+)-[pP](?:(1)|(0)-(router|ledger|\d+))$")
NAME_IN_TEXT = r"[A-Za-z]+-[pP](?:1(?![\w-])|0-(?:router|ledger)(?![\w-])|[0-2]-\d+)"
FORMER_NAME = re.compile(r"^([A-Za-z]+)-[pP]([12])-(\d+)$")
# A work item ID (1.2.0: every task has one; the numbers <ID>-<n> of the tasks without one are gone)
ITEM_IN_TEXT = r"\d{3,}"
HEADER_LINES = 5                      # a message header starts one of the first non-empty lines
# 1.2.0: the 【委托】 with which the router hands 运营 +1 the advisor's words names no work item; its text says this
CROSSREF = "导师意见对照"
STALE_BUSY = datetime.timedelta(minutes=15)
FOCUS_IDLE = datetime.timedelta(minutes=30)
OFFLINE_LONG = datetime.timedelta(hours=24)
# 1.1.8: Claude Code shows a session what a hook injects up to 10000 characters, counted as JavaScript counts
# them (UTF-16 code units: units). A longer text goes into a file, the session sees its first 2000 characters and
# is not told to read the rest. So both limits are that number, and the plugin cuts what it injects itself.
INJECT_LIMIT = 10000                  # the role text with its opening, the open items and the line after a compaction
# 1.1.2: a role file has two parts. What a session keeps to in every turn is injected; how a thing is done that
# it does now and then (handing work to a +0, putting a decision to the researcher) comes under this heading and
# is read from the file when the session is about to do it. A real pool read a skill only when its role text named
# it for an act; a rule in the last fifth of 9000 injected characters went unread.
ON_DEMAND = "## 做下面的事之前先读"
CONTEXT_LIMIT = 10000                 # everything the inbox hook injects in one turn, blank lines included
ROLE_FLOOR = 2000                     # of it, what the role text is left at least in the turn that opens a session
JOIN = "\n\n"                         # the hooks put a blank line between the paragraphs they inject
LEFT_OUT = "其余提示这一轮放不下，下一轮显示。"
ITEMS_SHOWN = 20
BYPASS_MODES = ("bypassPermissions", "dontAsk")
DESK_ENV = "CLAUDE_CODE_HOST_SESSION_ID"
SESSION_ENV = "CLAUDE_CODE_SESSION_ID"
LIST_KEYS = ("permits", "pending", "tombstones", "refills", "todos")    # a "reattach" list left by 1.1.8 is not read (1.1.9)
DICT_KEYS = ("owners", "focus", "wake")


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
    return {"version": POOL_VERSION, "claims": {}, "permits": [], "pending": [], "tombstones": [], "owners": {},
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
# runs it. 1.2.0: that session goes on with the space and the binding and stops once, before it opens the pool
# (setup.py trust-wait). The first desktop session that then starts in the project from scratch (SessionStart,
# source startup, a desktop session ID: a terminal's claude goes by a trust of its own)
# shows that the app let it in: its hook turns the record into "trusted". The initialising session's own
# compaction or resumption starts nothing new, so it counts for nothing, and neither does its own ID.
# 1.2.0: the app's own log says it first. pool.py trust (pool_open.py) finds the line the app writes when it saves
# his trust of the directory, later than the last write of the settings (or than the directory going back to waiting
# for it, when a session opened later failed for want of trust), and records it here (note_saved_trust); the pool is
# then opened with no session opened first to probe. The session start counts when the log cannot tell.
TRUST_PENDING, TRUST_DONE = "pending", "trusted"
# 1.2.0 (problem 61): the app keeps its answer to "is this directory trusted?" 5 minutes, in its main process and in
# its window each, and writing the settings clears neither (运维 12-17): a message the researcher sends meanwhile may go
# out on the trust from before the hooks went in, with no dialog (12-06, 12-16; 12-17 on 19.28495.1: none 47 s after
# the write, the dialog each of three times 7 to 9 minutes after). Both times below count from settings_written;
# pool.py trust's from the directory going back to waiting, when a session opened later failed for want of trust: from
# that session's pre-registration (pool_open.trust_lost).
# TRUST_WAIT: setup.py trust-wait gives the guidance message no sooner, one cache's 5 minutes and a minute to spare.
# TRUST_STALE: both caches have surely run out, the window's taken from the main process's at its last moment lasting
# some 10 minutes from the write at worst (运维's inference), and a minute to spare (算法 12-17). Till then pool.py trust
# takes a log with neither a save nor a check that found no trust for an app not refreshed yet, and asks for no click.
TRUST_WAIT, TRUST_STALE = 360, 11 * 60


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
    rec = load_json(trust_path(root), {})
    return rec if isinstance(rec, dict) else {}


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
                    "initializer_desk": desk or None})


def note_trusted(root, sid, source, desk=None):
    """SessionStart: a desktop session that started in the project from scratch, not the initialising one, ends a
    wait for trust. True when this start did."""
    if source != "startup" or not sid or not desk or not os.path.exists(trust_path(root)):
        return False
    with trust_locked(root) as rec:
        if rec.get("state") != TRUST_PENDING or sid == rec.get("initializer") or desk == rec.get("initializer_desk"):
            return False
        rec.update(state=TRUST_DONE, trusted_at=stamp(), session_id=sid, desk=desk)
    log_event(root, {"event": "trusted", "session_id": sid, "desk": desk})
    return True


def note_saved_trust(root, at, log, settings_at):
    """pool.py trust: the app's log (log, a file) has the trust of the project saved at at, after its settings were
    last written at settings_at. Recorded whatever the record said before."""
    with trust_locked(root) as rec:
        for key in ("session_id", "desk"):                    # a session start's, recorded before: this one is the log's
            rec.pop(key, None)
        rec.update(state=TRUST_DONE, trusted_at=stamp(at), log=log, settings_at=stamp(settings_at))
    log_event(root, {"event": "trusted", "log": log, "at": stamp(at)})


# ---------------------------------------------------------------- failed starts (1.2.0)
# The tool that opens a session reports it opened even when the app could not start it (trust_required, say): the
# session stays in the sidebar, marked failed, and holds no claim. The session that initialises looks at the ones it
# opened with get_session, records each that failed (pool.py failed --add, pool_open.py), opens one of the same name in
# its place (for want of trust, once the trust is confirmed), and at hand-over asks the researcher once whether to
# archive them (the researcher 12-17: 交接时问一次); archive_session is called on his yes alone, each one archived is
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
    """The failed starts the hand-over is to ask the researcher about: neither archived nor asked about."""
    return [r for r in failed_starts(root) if not r.get("archived_at") and not r.get("asked_at")]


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
    rows = failed_starts(root)
    marked = [r for r in rows if not r.get("archived_at") and not r.get("asked_at")]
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
    if data.get("version", 1) < POOL_VERSION:
        renamed_1_1_0(data)
    return data, True


def renamed_1_1_0(data):
    """A pool written before 1.1.0, with its sessions as they are called now; whoever next writes pool.json
    under the lock saves it so. A lead keeps its claim under its new name and role (Alg-p2-01, alg-p2: Alg-p1,
    alg-p1), and so do the entry, the router and the scribe; a +0 keeps its name. A session of the middle rank
    sequences had until then has no role any more: its claim goes, and the session is told so as one whose claim
    was released. The work items it held are its lead's."""
    def middle(name):
        m = FORMER_NAME.match(name or "")
        return bool(m) and m.group(2) == "1" and m.group(1).lower() != "pmo"

    def role_now(role):
        return role[:-1] + "1" if (role or "").endswith("-p2") else role

    def entry_now(e):
        e = dict(e)
        for key in ("name", "by", "card_in"):
            if isinstance(e.get(key), str):
                e[key] = current_name(e[key])
        if isinstance(e.get("name"), str):
            e["short"] = short_name(e["name"]) if "short" in e else e.get("short")
        if "role" in e:
            e["role"] = role_now(e["role"])
        return {k: v for k, v in e.items() if not (k == "short" and v is None)}

    claims = {}
    for name, claim in data["claims"].items():
        if middle(name):
            data["tombstones"].append(dict(claim, released_at=stamp(), released_by="1.1.0"))
        else:
            claims[current_name(name)] = entry_now(claim)
    data["claims"] = claims
    for key in ("permits", "pending"):
        data[key] = [entry_now(e) for e in data[key] if not middle(e.get("name"))]
    # a request for another session of a role that is gone (alg-p1 then) is dropped; one for a +0 stays
    data["refills"] = [entry_now(r) for r in data["refills"] if not re.search(r"-p[12]$", r.get("role") or "")]
    data["owners"] = {item: current_name(name) if isinstance(name, str) else name for item, name in data["owners"].items()}
    data["focus"] = {current_name(name): value for name, value in data["focus"].items()}
    data["version"] = POOL_VERSION


@contextlib.contextmanager
def locked(root):
    """Load pool.json under an exclusive lock; save it if the block succeeds."""
    os.makedirs(state_dir(root), exist_ok=True)
    with open(os.path.join(state_dir(root), "pool.lock"), "a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            data, ok = load(root)
            if not ok:
                raise PoolError("读不出 .claude/state/pool.json；请研究员先看这个文件，不要让会话去改它")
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
def current_name(name):
    """A session name as it is written from 1.1.0 on, for one written before: Alg-p2-01 was the lead, now Alg-p1;
    Alg-p1-02 was a session of the middle rank sequences had then, and its work is the lead's now; PMO-p2-01 was
    the entry (PMO-p1), PMO-p1-01 the router (PMO-p0-router), PMO-p0-01 the scribe (PMO-p0-ledger). Any other
    text comes back as it is."""
    name = (name or "").strip()
    m = FORMER_NAME.match(name)
    if m:
        if m.group(2) == "1" and m.group(1).lower() == "pmo":
            return "%s-p0-router" % m.group(1)
        return "%s-p1" % m.group(1)
    if name.lower() == "pmo-p0-01":
        return name[:3] + "-p0-ledger"
    return name


def parse_name(name):
    """(abbreviation as written, rank, rest) of a session name: rest is None for a lead, router or ledger for the
    PMO's fixed members, else a member's slot or work number. None when the text is no session name."""
    m = NAME_RE.match(current_name(name))
    if not m:
        return None
    return (m.group(1), 1, None) if m.group(2) else (m.group(1), 0, m.group(4))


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
    """Alg-p0-01 for alg-p0-01 or ALG-P0-01, Alg-p1 for alg-p1, and for Alg-p2-01 as the lead was called before
    1.1.0; None when the name names no role."""
    role = role_named(policy, name)
    if not role:
        return None
    _, rank, rest = parse_name(name)
    return "%s-p%d%s" % (policy["agents"][role]["abbrev"], rank, "" if rest is None else "-" + rest)


def role_of(policy, name):
    return role_named(policy, name)


def is_slot(name):
    """A lead's name, the router's and the scribe's are pool slots; a +0 name is a slot with two digits
    (Alg-p0-01) and a work name with three or more (Alg-p0-2101, after the work item ID)."""
    parsed = parse_name(name)
    if not parsed:
        return False
    _, rank, rest = parsed
    return rank == 1 or rest in FIXED_WORDS or len(rest) == 2


def work_item_of(name):
    """The work item ID in a +0 work name (Alg-p0-2101 → 2101); None for any other name."""
    parsed = parse_name(name)
    if parsed and parsed[1] == 0 and parsed[2] not in FIXED_WORDS and len(parsed[2]) >= 3:
        return parsed[2]
    return None


def slot_name(pol, n):
    """The name of a role's n-th session: a lead and the PMO's fixed members have one name each."""
    if pol.get("fixed_session"):
        return pol["fixed_session"]
    return "%s-p1" % pol["abbrev"] if pol["rank"] == 1 else "%s-p0-%02d" % (pol["abbrev"], n)


def short_name(name):
    return (name or "").lower()


def resolve(policy, pool, name, item=None):
    """The claim a name in a header or a ledger field stands for: the claim itself, or for a +0
    work name (Alg-p0-2101) the claim that owns that work item. Other names come back canonical."""
    c = canonical(policy, name)
    if not c:
        return name or None
    if c in pool["claims"]:
        return c
    wid = work_item_of(c)
    owner = (pool.get("owners") or {}).get(wid) if wid else None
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
    return policy.get("single_claim_roles") or [policy.get("entry_role", "pmo-p1"), policy.get("scribe_role", "pmo-scribe")]


def role_limit(policy, role):
    pol = policy["agents"].get(role) or {}
    return 1 if role in single_roles(policy) else int(pol.get("limit") or 1)


def opens(policy, role):
    """The roles whose sessions a session of this role opens (1.1.1): the entry the router and the scribe,
    another +1 the +0s of its sequence, a +0 none. Whom a role hands work to is its policy's spawn, and the
    two differ in the project management sequence: the router hands work to every +1 and opens no session."""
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
        return None, "没有角色 %s" % role
    held = claims_of(pool, role)
    if len(held) >= role_limit(policy, role):
        return None, "%s 已有 %d 条认领（%s），上限 %d；要换会话，研究员先 release 旧的" % (
            role, len(held), "、".join(c["name"] for c in held), role_limit(policy, role))
    name, note = permit.get("name"), None
    fixed = pol.get("fixed_session")
    if fixed:
        if name != fixed:
            note = "%s 的会话名固定是 %s" % (role, fixed)
        name = fixed
        if name in pool["claims"]:
            return None, "会话名 %s 已被占用" % name
    elif name in pool["claims"]:                     # 1.1.9: a name that is held is not swapped for a free one
        return None, "会话名 %s 已有认领；要换会话，研究员先 release 旧的；要开新的 +0，换一个空着的会话名" % name
    elif not name:
        n = 1
        while slot_name(pol, n) in pool["claims"]:
            n += 1
        name = slot_name(pol, n)
    claim = {"name": name, "short": short_name(name), "role": role, "session_id": sid,
             "desk": desk or permit.get("desk"), "claimed_at": stamp(at), "via": permit.get("via"),
             "by": permit.get("by")}
    pool["claims"][name] = claim
    # the permit that was used, and any other one for this same session: a +1 opened by the researcher's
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


def reattach(root, name, sid, desk, how, still=None):
    """The claim `name` moves to session sid, its desktop ID kept (1.1.9): after the desktop app cleared the
    context (how desk, at SessionStart; see may_reattach) or when the researcher said so in that session (how
    researcher). Under the lock the claim must still record this desktop ID and another session, sid must hold
    no claim, and still(claim) must hold. Returns the claim, or None and nothing changed."""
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
    log_event(root, {"event": "reattach", "how": how, "name": name, "old_session_id": old, "session_id": sid, "desk": desk})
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
        researcher's own session read "（researcher）" in its prompts)."""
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


def may_reattach(root, claim, data, sid):
    """1.1.9: a claim found by this session's desktop ID alone moves to it at its SessionStart when the claim's
    session is offline and this one started fresh (startup or clear, not resume). The desktop app clears a
    context by stopping the session's process and starting a new one at the next message, with a new session ID
    and the same desktop ID, source startup; the old one's SessionEnd has marked it offline by then. A desktop
    session runs one process at a time, so a second one with its ID while the first runs is one started inside
    it (claude in its Bash), which stays a desk conflict; resumed later, its source is resume. How the old one
    ended is not looked at: the app reports a clear as other."""
    return (data.get("hook_event_name") == "SessionStart" and (data.get("source") or "startup") in ("startup", "clear")
            and claim.get("session_id") != sid and offline(root, claim))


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
    if claim is None:
        other = claim_by_desk(pool, desk)
        if other is not None:
            if promote_permits and may_reattach(root, other, data, sid):
                claim = reattach(root, other["name"], sid, desk, "desk", lambda c: may_reattach(root, c, data, sid))
            if claim is None:
                return Identity("desk_conflict", policy["default_agent"], "desk_conflict", conflict=other.get("name"))
            moved = True
            pool, _ = load(root)
    if claim is None:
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
def opening_permit(root, policy, sid, desk, prompt):
    """The researcher's opening line in a new top-level session: a permit for a +1 role."""
    m = OPENING_RE.match(prompt or "")
    if not m:
        return None, None
    role, name = m.group(1), canonical(policy, m.group(2))
    pol = policy["agents"].get(role)
    if not pol or pol["rank"] != 1 or role_of(policy, name) != role:
        return None, "开局句里的角色 %s 和会话名 %s 对不上，或者不是 +1；只有 +1 能用开局句认领" % (role, m.group(2))
    if pol.get("fixed_session") and name != pol["fixed_session"]:
        return None, "%s 的会话名固定是 %s，开局句写错了；改成“认领 %s（会话名 %s）”再开一个会话" % (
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
    """1.1.9: the researcher's "接回 <会话名>" in a session whose claim did not move to it after a clear, because the
    old process left no end (the app was quit by force, say). The claim moves when this session holds none and
    the claim records this session's desktop ID; whether the old one is offline is not asked: he says so.
    (claim, None), (None, why not) with nothing changed, or (None, None) when text is not that line."""
    m = TAKE_BACK_RE.match(text or "")
    if not m:
        return None, None
    name = canonical(policy, m.group(1)) or m.group(1)
    pl, ok = load(root)
    why = None
    if not ok:
        why = "认领表 .claude/state/pool.json 读不出来，接不回 %s。" % name
    elif claim_by_session(pl, sid):
        why = "本会话已经是 %s，不用接回。" % claim_by_session(pl, sid)["name"]
    elif name not in pl["claims"]:
        why = "认领表里没有 %s：它的认领已经释放，或者名字写错了。要重新开这个角色，照开局句或预登记重新认领。" % name
    elif not desk or pl["claims"][name].get("desk") != desk:
        why = ("%s 的认领记的不是本会话的桌面会话 ID，接不回来：它属于另一个会话。换了新会话的，研究员先运行 pool.py release %s，"
               "再照开局句或预登记重新认领。" % (name, name))
    claim = None if why else reattach(root, name, sid, desk, "researcher")
    if not why and not claim:
        why = "没接上 %s：认领表刚刚变了，用 pool.py show 核对以后再说一次。" % name
    if why:
        log_event(root, {"event": "reattach_refused", "how": "researcher", "name": name, "session_id": sid,
                         "desk": desk or None, "note": why})
    return claim, why


# -------------------------------------------------------------- messages
def header_re(policy):
    names = sorted((policy.get("msg") or {}).values(), key=len, reverse=True)
    return re.compile(r"^\s*(?:\*\*)?(?:[（(【]重发[^）)】]*[）)】]\s*)?【(%s)(?:\s*#(%s))?[^】]*】\s*(?:(%s)\s*(?:→|->)\s*(%s))?" % (
        "|".join(re.escape(n) for n in names), ITEM_IN_TEXT, NAME_IN_TEXT, NAME_IN_TEXT))


def parse_message(policy, text):
    """The message header that starts one of the first non-empty lines: kind, work item ID, sender,
    receiver. A header quoted inside a sentence is not a message. None if there is none. id is the first
    work item the header names and ids all of them; crossref: the text says CROSSREF."""
    if not text or not policy.get("msg"):
        return None
    kinds = {v: k for k, v in policy["msg"].items()}
    rx = header_re(policy)
    lines = [ln for ln in text.splitlines() if ln.strip()][:HEADER_LINES]
    for line in lines:
        m = rx.match(line)
        if not m:
            continue
        p0 = re.search(r"会话名[：:]\s*(%s)" % NAME_IN_TEXT, text)
        named = re.search(r"【%s[^】]*】" % re.escape(m.group(1)), line)       # 【登记回执 #2140 / #2141】: one answer for several items
        return {"kind": kinds[m.group(1)], "id": m.group(2), "ids": re.findall(r"#(%s)" % ITEM_IN_TEXT, named.group(0)) if named else [],
                "from": canonical(policy, m.group(3)) or m.group(3), "to": canonical(policy, m.group(4)) or m.group(4),
                "p0_name": canonical(policy, p0.group(1)) if p0 else None, "line": line.strip()[:200], "crossref": CROSSREF in text}
    return None


# ----------------------------------------------------------------- turns
REMINDER_RE = re.compile(r"\s*<system-reminder(?:\s[^>]*)?>.*?</system-reminder>", re.S)
WRAPPER_RE = re.compile(r"\s*(?:Another Claude session sent a message:\s*)?"
                        r"<cross-session-message\b([^>]*)>(.*?)(?:</cross-session-message>|\Z)", re.S)
ATTR_RE = re.compile(r"""([\w-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')""")
SIDE_EVENT_RE = re.compile(r"<side-sessions-event[\s>]")
STARTED_BY = "Background (from the session that started this one):"
GENERATED = re.compile(r"\s*<[a-z]+(?:-[a-z]+)+[\s>]")     # <task-notification> and other text the app writes
FROM_MY_SESSIONS = "本会话开出的会话"
FROM_MY_OPENER = "开出本会话的会话"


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
    """Is this message addressed to the claim me? A +0 work name of my own role counts as me."""
    to = msg.get("to")
    if not to:
        return True
    if to == me["name"]:
        return True
    return bool(work_item_of(to)) and role_of(policy, to) == me.get("role")


def _matches(policy, spec, role):
    """An end of an edge names a role, or a rank: p1 and p0 stand for the sequences' own roles, and the
    router and the scribe go by their names (orgspec._edge_targets reads the graph the same way)."""
    pol = policy["agents"].get(role)
    return bool(pol) and (spec == role or (spec == "p%d" % pol["rank"] and role == "%s-p%d" % (pol["sequence"], pol["rank"])))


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
        out.append("发出方 %s 不在会话池的认领表里；先用 pool.py show 核对是谁发的" % sender)
    if not addressed_to(policy, pool, msg, me):
        out.append("抬头写的接收方是 %s，不是本会话 %s；确认是不是发错了" % (msg["to"], me["name"]))
    entry_role, hub = policy.get("entry_role"), policy.get("router_role")
    ends = {sender_claim["role"], me["role"]} if sender_claim else set()
    if hub in policy["agents"] and entry_role in ends and not ends <= {entry_role, hub, policy.get("scribe_role")}:
        # 1.1.0: the entry talks to the researcher and the router only
        fixed = policy["agents"][hub].get("fixed_session") or hub
        out.append("入口只和研究员、路由往来，这条越过了路由 %s：%s" % (fixed, (
            "进展、交付和要研究员拍板的事该发给路由，由它改状态包、把里程碑告诉你；这条转给路由，并请发出方以后直接发给它"
            if me["role"] == entry_role else "研究员的话该由入口记成文件交给路由，路由转给你；这条照常处理，回话发给路由，不发入口")))
    elif sender_claim and not kind_allowed(policy, kind, sender_claim["role"], me["role"]):
        out.append("派发图里 %s（%s）不给 %s（%s）发【%s】；照规范该走本序列 +1，跨序列的该由两边的 +1 往来，接不接先和发出方确认" % (
            sender, sender_claim["role"], me["name"], me["role"], names.get(kind, kind)))
    mine = policy["agents"].get(me["role"]) or {}
    routing = sender_claim and sender_claim["role"] == policy.get("entry_role") and me["role"] == policy.get("router_role")
    # 1.2.0: the router hands 运营 +1 the advisor's words for its 导师意见对照. No work item is that lead's to own: with
    # the research task's ID the hook would make it the task's owner
    crossref = (msg.get("crossref") and sender_claim and sender_claim["role"] == hub
                and mine.get("sequence") == "comms" and mine.get("rank") == 1)
    if kind == "assign" and item and not receipt_exists(root, item):
        out.append("#%s 在 .solo-lab/packages/sent/ 里没有登记回执；委托要先登记，先跟委托方确认" % item)
    if kind == "assign" and not item and not routing and not crossref:
        out.append("委托消息没写工作项 ID；先跟委托方确认是否已登记")
    if kind == "assign" and mine.get("rank") == 0 and not mine.get("fixed_session") and not msg.get("p0_name"):
        out.append("委托 +0 的消息要单独写一行“会话名：<简写>-p0-<工作项 ID>”；先按需求包里的工作项 ID 定会话名")
    if kind == "report" and item:
        owner = (pool.get("owners") or {}).get(item)
        if owner and sender and owner != sender:
            owner_claim, above = pool["claims"].get(owner), False
            if owner_claim and sender_claim:
                o, s = policy["agents"].get(owner_claim["role"]) or {}, policy["agents"].get(sender_claim["role"]) or {}
                above = s.get("sequence") == o.get("sequence") and s.get("rank", 0) > o.get("rank", 0)
            # the owner's own +1 passing the result up, and whoever reports to the entry, is the normal
            # way; a report from elsewhere may be a late one from the session the item was taken from
            if not above and me["role"] != policy.get("entry_role"):
                out.append("#%s 的负责会话是 %s，这条交付是 %s 发的；可能是重新委托后旧会话迟到的交付，先核对再用" % (item, owner, sender))
    return out


# ------------------------------------------------------------ open items
def all_open_items(root, owners=None):
    """{name: ({#ID: receiver} assigned and not reported back, {#ID: sender} still owed)} from the
    messages the receivers' hooks saw. One pass over dispatch.jsonl. A session owes an item until it reports
    it: to the session it owes it to, or to another one the dispatch graph lets it report to (in_graph, which
    the receiver's hook writes from 1.0.12 on)."""
    owners = owners or {}
    sent, owed = {}, {}
    for rec in read_events(root):
        if rec.get("event") != "message" or not rec.get("id"):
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
                # delivered to somebody else, along an edge of the graph: a 跨序列需求 the entry passed on before
                # 1.0.12 is answered to the +1 that asked for it, and the entry is owed nothing more
                waiting = theirs.pop(item)
                if sent.get(waiting, {}).get(item) == frm:
                    sent[waiting].pop(item)
    names = set(sent) | set(owed)
    return {n: (sent.get(n, {}), owed.get(n, {})) for n in names}


def open_items(root, name, owners=None):
    """([(#ID, receiver)] assigned by name and not reported back, [(#ID, sender)] name still owes)."""
    sent, owed = all_open_items(root, owners).get(name, ({}, {}))
    return sorted(sent.items()), sorted(owed.items())


# ----------------------------------------------- research tasks of held items
# A session whose context was compacted still knows the work items it holds, not where they sit in their
# research task: which decision the task waits on, which conditions of the experiment are settled, what is
# paused. The task's main document keeps that in its 状态包 (`ledger.py status <研究任务 ID>`; the entry keeps it
# current). So what is injected after a compaction names the research tasks of the items the session holds,
# as far as the registration receipts say (.solo-lab/packages/sent/<ID>.json, written by ledger.py: type, task, source),
# with the command that prints a task's 状态包, given once. Local files only: nothing here calls Feishu, and
# whatever cannot be found becomes one line that says so, never an error. The line shares the injection's
# limit with the role text and the open items, and the entry's role text nearly fills it: the line names the
# tasks, not every item again, and the open items are written by session (items_text).
TASK_TYPE = "research_task"            # the contract's main-line type, as a receipt names it
TASK_HOPS = 5                          # how far up 来源工作项 the receipts are followed
TASKS_SHOWN = 4                        # research tasks named in the line, at most
TASK_ITEMS_SHOWN = 6                   # work items named for one research task, at most
STATUS_CMD = "python3.12 -I .claude/solo-lab/bin/ledger.py status %s"
COMPACTED = "上下文刚压缩过，接着干活之前先读所属研究任务的状态包（规矩照角色说明里“压缩上下文以后”那一条）："
NOTHING_HELD = ("上下文刚压缩过。派发记录里本会话没有未了的工作项：手上确实没有的，说一句“跳过”再继续；"
                "有的，照角色说明里“压缩上下文以后”那一条找到它所属的研究任务，先运行 %s 读状态包。" % (STATUS_CMD % "<研究任务 ID>"))
TASK_UNKNOWN = ("%s 在本地回执里查不到所属研究任务：用 ledger.py get <工作项 ID> 看“所属研究任务”字段，"
                "没有就用 ledger.py trace <工作项 ID> 沿“来源工作项”往上找，找到了%s；找不到就说一句“跳过”再继续")
# 1.2.0 (算法 12-17): a request may hang under no research task; its receipt says 无 (workitem.register)
NO_TASK = "无"
REQUEST_TYPES = ("same_seq", "cross_request")    # the types whose receipt may say 无
UNDER_NO_TASK = ("%s：这件活没挂研究任务，读它自己的需求包", "%s：这几件活没挂研究任务，各读自己的需求包")
EACH_TASK = "逐条运行 %s" % (STATUS_CMD % "<研究任务 ID>")
# The router keeps the 状态包 of every research task that is not archived and the entry answers the researcher from
# them (1.1.0; until then the entry kept them), so both read them all, whatever they hold.
ENTRY_COMPACTED = COMPACTED.replace("所属研究任务的", "研究任务的")
ENTRY_TASKS = ENTRY_COMPACTED + "未了事项属于研究任务 %s；连同其余没归档的（ledger.py query tasks 列出），" + EACH_TASK + "。"
ENTRY_NOTHING = ENTRY_COMPACTED + "用 ledger.py query tasks 列出没归档的研究任务，" + EACH_TASK + "；一条都没有，说一句“跳过”再继续。"
HINT_FAILED = "上下文刚压缩过。没能从本地回执查出手上工作项所属的研究任务（%s）：照角色说明里“压缩上下文以后”那一条自己找，找不到就说一句“跳过”再继续。"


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


AT_REGISTRATION = "登记即执行"   # 1.2.0 (D1): decided_by of a decision its 默认动作 settled as it was registered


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


def research_task_of(root, item_id, files=None, seen=None):
    """The ID of the research task a work item belongs to, by the registration receipts alone: the item
    itself when it is a research task, else the task its receipt names (所属研究任务), else the same for the
    item it came from (来源工作项), TASK_HOPS items up at most. NO_TASK when the item is a request whose receipt
    says it hangs under none; None when the receipts do not say, and when 无 is reached by 来源工作项 (a decision
    on what such a request turned up has no 需求包 of its own to read)."""
    item, walked = str(item_id or "").lstrip("#"), set()
    files = receipt_files(root) if files is None else files
    for hop in range(TASK_HOPS):
        if not re.fullmatch(r"\d+", item) or item in walked:
            return None
        walked.add(item)
        rec = registration_receipt(root, item, files, seen)
        if rec.get("type") == TASK_TYPE:
            return item
        task = str(rec.get("task") or "").lstrip("#")
        if task.isdigit():
            return task
        if task == NO_TASK:
            return NO_TASK if not hop and rec.get("type") in REQUEST_TYPES else None
        item = str(rec.get("source") or "").lstrip("#")
    return None


def listed(ids, shown):
    """#1、#2 … for the first IDs, then how many there are when more."""
    text = "、".join("#%s" % i for i in ids[:shown])
    return text + (" 等 %d 条" % len(ids) if len(ids) > shown else "")


def status_hint(root, items, entry=False):
    """What a session is told once its context was compacted: the research tasks of the work items it holds
    (items: their IDs, the ones it is working on first) and the command that prints a task's 状态包, written
    once: with the task's ID when there is one task, with a placeholder when there are several. For an item
    whose research task the receipts do not give, how to find it and that it may be skipped; for one under no
    research task, that it reads its own request; with no item, that there is nothing to read. The entry (entry)
    keeps the 状态包 of every research task that is not archived: it is told to list those and read each, whatever
    it holds, and its own items are named by their tasks alone (the open items above the line have the IDs). One
    paragraph; never raises."""
    try:
        ids = []
        for i in items or []:
            i = str(i or "").lstrip("#")
            if re.fullmatch(r"\d+", i) and i not in ids:
                ids.append(i)
        tasks, unknown, alone, files, seen = {}, [], [], receipt_files(root) if ids else {}, {}   # the folder is listed once
        for i in ids:
            task = research_task_of(root, i, files, seen)
            if task == NO_TASK:
                alone.append(i)
            elif task:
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
            parts.append("%s研究任务 #%s%s" % ("%s 属于" % listed(held, TASK_ITEMS_SHOWN) if held else "手上的是", task,
                                            "，运行 %s" % (STATUS_CMD % task) if one else ""))
        if len(tasks) > TASKS_SHOWN:
            parts.append("另有 %d 条研究任务，用 ledger.py query tasks 列出" % (len(tasks) - TASKS_SHOWN))
        if not one and tasks:
            parts.append(EACH_TASK)
        if unknown:
            parts.append(TASK_UNKNOWN % (listed(unknown, TASK_ITEMS_SHOWN),
                                         "运行 %s" % (STATUS_CMD % "<研究任务 ID>") if one or not tasks else "照上面的命令读"))
        if alone:
            parts.append(UNDER_NO_TASK[len(alone) > 1] % listed(alone, TASK_ITEMS_SHOWN))
        return (COMPACTED if tasks or unknown else "上下文刚压缩过。") + "；".join(parts) + "。"
    except Exception as e:                           # a hint, never a reason to fail the hook
        return HINT_FAILED % (str(e)[:120] or type(e).__name__)


def reads_every_task(policy, role):
    """The two sessions that read the 状态包 of every research task that is not archived, whatever they hold: the
    router keeps them (1.1.0; until then the entry did), and the entry answers the researcher from them."""
    return role in (policy.get("entry_role"), policy.get("router_role"))


def compaction_hint(root, policy, claim, owners=None, current=None):
    """status_hint for the session that holds claim, from the open items the dispatch log gives it and the item
    its status file names (current). Whatever goes wrong on the way becomes the line that says so."""
    try:
        sent, owed = open_items(root, claim.get("name"), owners)
        return status_hint(root, held_items(sent, owed, current), entry=reads_every_task(policy, claim.get("role")))
    except Exception as e:
        return HINT_FAILED % (str(e)[:120] or type(e).__name__)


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


def describe(policy, claim):
    pol = policy["agents"].get(claim.get("role")) or {}
    return "%s（%s +%s，角色 %s，标签 %s）" % (claim.get("name"), pol.get("sequence_cn") or pol.get("sequence", ""),
                                       pol.get("rank", "?"), claim.get("role"), pol.get("tag", ""))


def items_text(pairs, fmt, more):
    """The first ITEMS_SHOWN of [(#ID, session)], the items of one session written together (#1、#2→X；#3→Y):
    a session that assigned many items to a few others sees them all in little room."""
    groups = {}
    for item, other in pairs[:ITEMS_SHOWN]:
        groups.setdefault(other, []).append("#%s" % item)
    shown = [fmt % ("、".join(ids), other) for other, ids in groups.items()]
    if len(pairs) > ITEMS_SHOWN:
        shown.append(more % (len(pairs) - ITEMS_SHOWN))
    return "；".join(shown)


def held_items(sent, owed, current=None):
    """The IDs of the work items a session holds, the ones it works on first: what it still owes, the item
    its last 【委托】 or 【继续】 named (current), then what it assigned and has not got back."""
    ids = [i for i, _ in owed] + [current] + [i for i, _ in sent]
    return [i for n, i in enumerate(ids) if i and i not in ids[:n]]


def injection(root, policy, claim, reason="", limit=INJECT_LIMIT, owners=None, compacted=False, current=None):
    """Role text injected after a claim, a resume, a compaction or a /clear: the role definition
    without frontmatter, the open items and a pointer, at most limit units (units): what does not fit is cut
    from the end of the role text, with a pointer to the file. After a compaction (compacted) it ends with
    the research tasks of the items the session holds and the command that reads a task's 状态包
    (status_hint); current is the work item the session's status file names."""
    name, role = claim.get("name"), claim.get("role")
    sent, owed = open_items(root, name, owners)
    items = []
    if sent:
        items.append("委托出去还没交付：" + items_text(sent, "%s→%s", "另有 %d 条，用 pool.py show --recover 看全"))
    if owed:
        items.append("还欠交付：" + items_text(owed, "%s（交付给 %s）", "另有 %d 条"))
    head = "%s本会话是 %s。下面的角色说明就是本会话的工作说明。" % (reason, describe(policy, claim))
    tail = "未了事项：%s。账本和状态包是正本：开工前用 ledger.py get 读工作项，找人用 pool.py show。完整说明在 .claude/agents/%s.md，角色说明里点了名的小节，做那件事之前到这个文件里读。" % (
        "；".join(items) or "无", role)
    if compacted:
        tail += "\n\n" + status_hint(root, held_items(sent, owed, current), entry=reads_every_task(policy, role))
    body = role_core(role_body(root, role))
    room = limit - units(head) - units(tail) - 2 * units(JOIN)
    if units(body) > room:
        cut = "……（下文略，见 .claude/agents/%s.md）" % role
        body = clip(body, room - units(cut)) + cut
    return clip(JOIN.join(x for x in (head, body, tail) if x), limit)


def reminder_line(policy, claim):
    pol = policy["agents"].get(claim.get("role")) or {}
    return "你是 %s（%s +%s），标签 %s。委托、交付、登记都发消息，抬头照 CLAUDE.md 的格式；找人先跑 pool.py show。" % (
        claim.get("name"), pol.get("sequence_cn") or pol.get("sequence", ""), pol.get("rank", "?"), pol.get("tag", ""))


# ------------------------------------------------------------------ view
def last_activity(st):
    times = [t for t in (parse_time(st.get("last_tool_at")), parse_time(st.get("status_at"))) if t]
    return max(times) if times else None


def focus_expired(st, at=None):
    """A focus flag lapses once its session has been idle for 30 minutes."""
    at = at or now()
    since = parse_time(st.get("status_at"))
    return st.get("status") in ("idle", "idle_bg", "offline") and bool(since) and at - since > FOCUS_IDLE


def session_view(root, policy, pool, sessions=None, at=None):
    """One row per claim: name, role, status (with uncertain for a busy session gone quiet), work
    items, last activity, desktop ID, permission mode, focus flag, quota pause, status before the end."""
    at = at or now()
    sessions = all_sessions(root) if sessions is None else sessions
    owners = {}
    for item, owner in (pool.get("owners") or {}).items():
        owners.setdefault(owner, []).append(item)
    rows = []
    for name, claim in sorted(pool["claims"].items()):
        st = sessions.get(claim.get("session_id")) or {}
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
        rows.append({"name": name, "short": claim.get("short"), "role": claim.get("role"), "status": status,
                     "work_items": sorted(owners.get(name, [])), "last": stamp(last) if last else None,
                     "desk": claim.get("desk"), "permission_mode": st.get("permission_mode"), "cwd": st.get("cwd"),
                     "version": st.get("version"), "plugin_version": st.get("plugin_version"),
                     "denied": st.get("denied", 0), "focus": focus, "focus_left_min": focus_left,
                     "quota": st.get("quota"), "quota_at": st.get("quota_at"),
                     "prev_status": st.get("prev_status"), "last_message": st.get("last_message")})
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
        head += " 来自 %s" % msg["from"]
    if msg.get("work_item"):
        head += "，工作项 #%s" % msg["work_item"]
    return "- %s：%s" % (head, str(msg.get("text") or "").strip())


def inboxes(root, policy, claim):
    """The inbox files of a session: its own, and its role's when the role has one session. One file where the
    two are the same file: Alg-p1.jsonl and alg-p1.jsonl are, on a file system that does not tell upper case
    from lower (macOS by default), and until 1.1.5 such a session was shown every message twice."""
    box = os.path.join(root, project_paths.HOME, "inbox")
    paths = [os.path.join(box, claim["name"] + ".jsonl")]
    if role_limit(policy, claim.get("role")) == 1:
        by_role = os.path.join(box, claim["role"] + ".jsonl")
        if not (os.path.exists(paths[0]) and os.path.exists(by_role) and os.path.samefile(paths[0], by_role)):
            paths.append(by_role)
    return paths


# What the researcher says to end a focus at once. The note names the first; a session takes either.
FOCUS_OFF = ("谈完了", "结束")
FOCUS_NOTE = ("本会话现在是“研究员在用”：别的会话发来的任务只进收件箱，不会叫起我%s。我空闲满 %d 分钟这个状态自动解除，按现在算是 %s；"
              "你到别的会话说话时我正空着，也会解除。要马上解除，说“%s”。")
FOCUS_IDLE_OUT = "空闲满 %d 分钟" % (FOCUS_IDLE.total_seconds() // 60)
FOCUS_LEFT = "研究员到 %s 说话了"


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
    return FOCUS_NOTE % ("（现在压着 %d 条）" % waiting if waiting else "", FOCUS_IDLE.total_seconds() // 60,
                         until.strftime("%H:%M"), FOCUS_OFF[0])


def focus_over(root, policy, pl, me, at, here=False):
    """[(session name, why)]: the other sessions whose 研究员在用 flag no longer holds, seen from the turn of me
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
        st = load_session(root, claim.get("session_id") or "")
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


ORIGIN_LABEL = {"researcher": "研究员的会话", "desk_conflict": "和已认领会话共用桌面会话 ID 的进程",
                "tombstone": "已释放认领的会话", "permit": "还没转正的会话", "pending": "还没转正的会话",
                "pool_unreadable": "认领表读不出时的会话", "outside": "别的目录的会话"}
# 1.1.9: what a command only the researcher runs says to anyone else who is not a pool session.
RESEARCHER_HERE = "只许研究员做的命令，要在本项目目录里开的会话或终端里运行"


def sender_label(me, origin):
    """Who a message or request is from: the claim's name, or what kind of caller ran the script.
    A process with neither a session ID nor a desktop ID is a plain terminal, not a session."""
    if me:
        return me["name"]
    if origin == "researcher" and not os.environ.get(SESSION_ENV) and not os.environ.get(DESK_ENV):
        return "终端里的进程（没有会话 ID）"
    return ORIGIN_LABEL.get(origin, "未认领的会话")


# ------------------------------------------------------------------ pool
def load_policy(root):
    return load_json(os.path.join(root, ".claude", "hooks", "policy.json"), None)


def caller(root, policy):
    """(claim, origin) of the session running this script, from its Bash environment. A desktop ID whose
    claim belongs to another session counts as a desk conflict, not as that claim: the hook moves a claim to
    the session after a clear, at its SessionStart. A session the project's hooks have never seen (1.1.9: no
    status file of it under .claude/state/sessions/) was opened in another directory and only cd'ed here: it is
    not the researcher's (origin outside). A process without a session ID is a terminal, and is."""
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
    return None, "researcher"


def need_pool(root):
    policy = load_policy(root)
    if not policy:
        raise SystemExit("读不到 .claude/hooks/policy.json：这个目录还没初始化")
    return policy


def open_todos(pl):
    return [t for t in pl.get("todos", []) if isinstance(t.get("n"), int)]


def stale_todo(t):
    """Was this line written before 1.1.6? It has no work item and lacks what a 研究员待办 is made of (why, and
    when it counts as done), so nothing carries it to Feishu: whoever knows the matter writes it again."""
    return not t.get("work_item") and not ((t.get("why") or "").strip() and (t.get("done_when") or "").strip())



def main(argv=None):
    """`pool.py <command>`: the commands are in pool_cmd.py. The hooks load this file on every tool call and
    must not pay for what the commands import."""
    import pool_cmd
    return pool_cmd.main(argv)


if __name__ == "__main__":
    raise SystemExit(main())

