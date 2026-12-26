#!/usr/bin/env python3
"""Keep the pool sessions' state (.claude/state/pool.json and sessions/<id>.json, through pool.py).

- SessionStart ends a wait for the researcher's trust (1.1.11, pool.note_trusted: the first
  session that starts in the project after init wrote its hooks there for the first time, the
  initialising session aside), records the session's desktop ID and Claude Code version, turns a
  waiting permit into a claim, re-attaches a claim after the context was cleared or a turn was
  rewritten and re-sent (the session's desktop ID, its old process ended; pool.may_reattach), and injects the
  role text with the open items on startup, resume, compaction and /clear. After
  a compaction (source compact) the text ends with the project tasks of the work
  items the session holds and the command that reads each task's Status block
  (pool.status_hint): the session reads it before it goes on (1.0.6).
- SessionEnd marks the session offline and keeps its claim.
- Stop, StopFailure, Notification, PermissionRequest and PermissionDenied keep the
  session's status (idle, idle_bg, failed, waiting_researcher) and counters;
  PostCompact keeps the compaction summary in .claude/logs/compact/<name>.jsonl
  and prints that same line about the project tasks: the log has it, and whoever
  reads the session's transcript sees what the session was told. The line reaches
  the model through SessionStart, the event whose output is added to the context.
- SubagentStart tells a subagent that it is not a pool session: it signs as the
  session that started it and has no Feishu write.

This hook never blocks: SubagentStart cannot block, and exit 2 on SubagentStop
would keep the subagent running, so every error exits 0.
Python 3.9 standard library only.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pool  # noqa: E402



# ------------------------------------------------------------- sessions
WAITING = ("permission_prompt", "elicitation_dialog", "elicitation_url_dialog", "agent_needs_input")


def emit(event, text):
    if text:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}},
                         ensure_ascii=False))


def claude_version():
    m = re.search(r"(\d+\.\d+\.\d+)", os.environ.get("CLAUDE_CODE_EXECPATH") or "")
    return m.group(1) if m else None


UNCLAIMED = ("Only a session whose first message says “Claim <role> (session name …)” claims: run pool.py claim as that line says, and read the role text in its output. "
             "A session without that line is one of the researcher's own: do not claim a role, and do not do the work of a role of the pool; find a session with pool.py show.")
UNREADABLE = ("The claims table .claude/state/pool.json cannot be read. Go on in the role you had, do not claim again, and do not change this file; "
              "tell the researcher that the claims table is broken. Until it is put right, everything the hard rules cover, such as writing the ledger, is refused.")
AGENT_FLAG = ("This is a session the researcher opened in the terminal with claude --agent %s, outside the session pool: work by the text of this role, but without the right to write to Feishu and the ledger; "
              "to assign work, send a message to a session of the pool (find it with pool.py show), and write what was settled as a draft of a decision package for the coordinator of your team in the pool, which uploads it and asks the scribe to register it.")
# 1.1.9: what it cannot do, said as it is (problem 44); and how the researcher takes a claim back when the old
# process left no end (the app quit by force, say) or ended too late.
DESK_CONFLICT = ("This process holds no role. It shares its desktop session ID with %(name)s, and that claim belongs to another "
                 "process%(open)s. Either it was started from inside that session, or it is %(name)s itself after its context was "
                 "cleared or a turn was rewritten and re-sent, and the old process ended late or left no end (the app was quit by "
                 "force, say). It cannot write Feishu work items or the ledger, cannot upload documents and does not read the inbox "
                 "of %(name)s; a to-do it adds for the researcher is filed under “%(label)s”. In the second case, ask the "
                 "researcher to send “%(word)s %(name)s” in this session, alone, as one message. Tell the researcher this first "
                 "in your reply.")
STILL_OPEN = ", which has no end on record"


def desk_conflict_text(policy, root, name):
    pl, ok = pool.load(root)
    claim = pl["claims"].get(name) if ok else None
    return DESK_CONFLICT % {"name": name, "open": "" if claim and pool.offline(root, claim) else STILL_OPEN,
                            "label": pool.ORIGIN_LABEL["desk_conflict"], "word": policy["said"]["take_back"][0]}


def pool_start(data, policy, root, sid, desk):
    source = data.get("source") or "startup"
    try:                                           # 1.1.11: a desktop session started here: the app trusts the directory
        pool.note_trusted(root, sid, source, desk)
    except Exception as e:                         # the role text below matters more than this record
        sys.stderr.write("[instances] the trust of the directory could not be recorded: %s\n" % e)
    prev = pool.load_session(root, sid)
    stamp = pool.stamp()

    def change(st):
        st.setdefault("started_at", stamp)
        if source not in ("compact", "resume"):    # these go on with the session ID: what began it stays (pool.not_reattached)
            st["source"] = source
        st.setdefault("source", source)
        st.update({"version": claude_version(), "cwd": data.get("cwd"),
                   "desktop_app": os.environ.get("CLAUDE_CODE_DESKTOP_APP_VERSION")})
        if source != "compact":                    # an automatic compaction can happen in the middle of a turn
            st.update({"status": "idle", "status_at": stamp})
        if source == "clear":
            st.pop("prev_status", None)
        if desk:
            st["desk"] = desk
    pool.update_session(root, sid, change)
    who = pool.identify(data, policy, root)
    if who.origin == "claim" and desk and who.claim.get("desk") != desk:
        keep_desk(root, who.name, sid, desk)
    if who.origin != "claim":
        if who.origin == "tombstone":
            emit("SessionStart", "The claim this session had is released, and it stands for no role now. " + UNCLAIMED)
        elif who.origin in ("permit", "pending"):
            emit("SessionStart", "This session has a permit to claim %s and is not promoted yet: run pool.py claim, as the opening line says." % who.role)
        elif who.origin == "pool_unreadable":
            emit("SessionStart", UNREADABLE)
        elif who.origin == "agent_flag":
            emit("SessionStart", AGENT_FLAG % who.role)
        elif who.origin == "desk_conflict":
            pool.log_event(root, {"event": "desk_conflict", "name": who.conflict, "source": source, "session_id": sid,
                                  "desk": desk or None})
            emit("SessionStart", desk_conflict_text(policy, root, who.conflict))
        else:
            emit("SessionStart", UNCLAIMED)
        return 0
    current = pool.manifest_version(root)
    seen = prev.get("plugin_version")
    reason = "The rules were updated (plugin %s → %s); go by the role text below. " % (seen, current) if seen and current and seen != current else ""
    if who.reattached:
        reason = "Claim re-attached after the context was cleared or a turn was rewritten and re-sent. " + reason
    pool.update_session(root, sid, lambda st: st.update({"plugin_version": current, "name": who.name}))
    pl, _ = pool.load(root)
    emit("SessionStart", pool.injection(root, policy, who.claim, reason, owners=pl.get("owners"),
                                        compacted=source == "compact", current=prev.get("work_item")))
    return 0


def keep_desk(root, name, sid, desk):
    """A claim made in a terminal (no desktop ID) and continued in the desktop app, or one whose
    desktop ID changed: record the ID the session has now, unless another claim holds it."""
    with pool.locked(root) as pl:
        claim = pl["claims"].get(name)
        other = pool.claim_by_desk(pl, desk)
        if not claim or claim.get("session_id") != sid or (other and other.get("name") != name):
            return
        old, claim["desk"] = claim.get("desk"), desk
    pool.log_event(root, {"event": "desk_updated", "name": name, "session_id": sid, "old": old, "desk": desk})


def pool_event(data, event, policy, root):
    sid = data.get("session_id") or ""
    if not sid:
        return 0
    if data.get("agent_id"):
        if event == "PermissionRequest":           # a subagent's prompt: the Notification after it shows the wait
            pool.update_session(root, sid, lambda st: st.update({"waiting_agent_id": data["agent_id"]}))
        return 0
    desk = os.environ.get(pool.DESK_ENV) or ""
    if event == "SessionStart":
        return pool_start(data, policy, root, sid, desk)
    if event == "SessionEnd":
        reason = data.get("reason") or ""

        def ended(st):
            if st.get("status") != "offline":
                st["prev_status"], st["prev_status_at"] = st.get("status"), st.get("status_at")
            st.update({"status": "offline", "status_at": pool.stamp(), "ended_reason": reason})
        pool.update_session(root, sid, ended)
        return 0
    if event == "Stop":
        msg = data.get("last_assistant_message") or ""
        pool.set_status(root, sid, "idle_bg" if data.get("background_tasks") else "idle", last_message=msg[:200])
        parsed = pool.parse_message(policy, msg)
        if parsed:
            pl, ok = pool.load(root)
            claim = pool.claim_by_session(pl, sid) if ok else None
            pool.log_event(root, {"event": "sent", "kind": parsed["kind"], "id": parsed["id"], "from": parsed["from"],
                                  "to": parsed["to"], "by": (claim or {}).get("name"), "session_id": sid,
                                  "line": parsed["line"]})
        return 0
    if event == "StopFailure":
        pool.set_status(root, sid, "failed:%s" % (data.get("error") or "unknown"),
                        last_message=(data.get("last_assistant_message") or "")[:200])
        return 0
    if event == "PermissionRequest":
        pool.set_status(root, sid, "waiting_researcher", waiting_for=data.get("tool_name"),
                        waiting_tool_use_id=data.get("tool_use_id"), waiting_self=True)
        return 0
    if event == "Notification":
        kind = data.get("notification_type") or ""
        if kind in WAITING:
            def wait(st):
                if not str(st.get("status", "")).startswith("waiting"):
                    st["status_before_wait"] = st.get("status")
                st.update({"status": "waiting_researcher", "status_at": pool.stamp(), "waiting_for": kind})
            pool.update_session(root, sid, wait)
        elif kind in ("elicitation_response", "elicitation_complete"):
            def answered(st):
                if str(st.get("status", "")).startswith("waiting"):
                    st["status"] = st.get("status_before_wait") or "busy"
                    st["status_at"] = pool.stamp()
                    for k in pool.WAIT_KEYS:
                        st.pop(k, None)
            pool.update_session(root, sid, answered)
        elif kind == "idle_prompt":
            if not str(pool.load_session(root, sid).get("status", "")).startswith("failed"):
                pool.set_status(root, sid, "idle")
        elif kind.startswith("quota_auto_resume"):
            pool.update_session(root, sid, lambda st: st.update({"quota": kind, "quota_at": pool.stamp()}))
        return 0
    if event == "PermissionDenied":
        pool.update_session(root, sid, lambda st: st.update({"denied": st.get("denied", 0) + 1,
                                                             "last_denied": (data.get("reason") or "")[:200]}))
        return 0
    if event == "PostCompact":
        pl, ok = pool.load(root)
        claim = pool.claim_by_session(pl, sid) if ok else None
        name = (claim or {}).get("name") or "session-" + sid[:8]
        hint = None
        if claim:                                  # a pool session: which project tasks' Status block it reads next
            hint = pool.compaction_hint(root, policy, claim, pl.get("owners"), pool.load_session(root, sid).get("work_item"))
        path = os.path.join(root, ".claude", "logs", "compact", re.sub(r"[^A-Za-z0-9_.-]", "_", name) + ".jsonl")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": pool.stamp(), "session_id": sid, "trigger": data.get("trigger"),
                                "summary": data.get("compact_summary"), "status_hint": hint}, ensure_ascii=False) + "\n")
        if hint:
            print(hint)
        return 0
    return 0


POOL_EVENTS = ("SessionStart", "SessionEnd", "Stop", "StopFailure", "Notification", "PermissionRequest",
               "PermissionDenied", "PostCompact")


def main():
    try:
        data = json.load(sys.stdin)
        event = data.get("hook_event_name")
        agent_type = data.get("agent_type") or ""
        agent_id = data.get("agent_id") or ""
        with open(os.path.join(HERE, "policy.json"), encoding="utf-8") as f:
            policy = json.load(f)
        root = os.path.normpath(os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or os.getcwd())
        if event in POOL_EVENTS:
            return pool_event(data, event, policy, root)
        pol = policy["agents"].get(agent_type)
        if not pol or not agent_id or event not in ("SubagentStart", "SubagentStop"):
            return 0
        if event == "SubagentStart":             # pool names belong to sessions; a subagent signs as its parent
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "SubagentStart", "additionalContext": (
                "You are a %s subagent that the session which opened you started for one piece of work, not a session of the pool: you have no session name of your own and no right to write to Feishu. "
                "Do not sign with the name of a pool slot such as %s; packages, comments and deliveries carry the name of the session that started you, and your result goes to it." % (
                    agent_type, pool.slot_name(pol, 1)))}}, ensure_ascii=False))
        return 0
    except Exception as e:  # never block
        sys.stderr.write("[instances] the instance could not be recorded: %s\n" % e)
    return 0


if __name__ == "__main__":
    sys.exit(main())
