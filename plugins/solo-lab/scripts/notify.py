#!/usr/bin/env python3
"""Messages between sessions: inboxes and focus sessions.

    notify.py send <role or session name> --text T [--work-item ID]
    notify.py handoff <role or session name> --topic T --file F [--work-item ID]
    notify.py focus open [<role or session>] --topic T [--work-item ID] | focus close [<role or session>] | focus list
    notify.py focus note                      the line a session the researcher is using ends its replies to him with

Standard library only.
"""
import argparse
import datetime
import os
import sys
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import orgspec  # noqa: E402
import ledger_core  # noqa: E402
import pool  # noqa: E402

# What a handoff leaves in the receiver's inbox and in the router's, and what the session that hands over reads.
HANDOFF_NOTE = ("Handoff: %s. Read %s before you answer the researcher: it has their words, what is settled and what is open. "
                "Do not ask them to say it again.")
HANDOFF_ROUTER = "Handoff to %s: %s. File: %s. There is nothing for you to pass on."
HANDOFF_OWED = " When %s reports it done, pass the result on to %s once, with `Why: result`; what it needs from the researcher you pass on at once."
HANDOFF_SAY = ("Handed over to %s. It has not been woken: it reads the handoff at the start of its next turn.%s\n"
               "Tell the researcher this, in their language, and keep the link as it is: this is the work of %s, which has what was said "
               "here. Open that session and send one message; nothing has to be said again.")
# The entry's handoff has the receiver begin: the researcher stays with the entry (their words of 2026-12-27).
HANDOFF_BEGIN = (" The researcher stays with %s: begin now, and do not wait for them to come. Send the router %s, not %s, a 【%s】 when the work is done and when you need something "
                 "from them, with the links: what came of it, and what you need in the four sentences of “How you ask” in CLAUDE.md. Steps on the way go into the status block alone.")
HANDOFF_SEND = ("Handed over to %s.%s\n"
                "1. %s\n"
                "2. Tell the researcher in one line, in their language, who has it, and keep the link as it is: %s. When the answer of the tool is queued, say that it is delivered and begins when the turn that session is in is over, not that the session cannot take it. They can stay here: you bring them what comes of it.")
HANDOFF_WAKE = "Send this to %s now, so that it begins:\n   【%s%s】%s → %s: begin on “%s”, %s"
HANDOFF_IN_USE = "Send it nothing: the researcher is using %s, and it reads the handoff at the start of its next turn."
# What a session that marks itself leaves for the router, and a task session for its coordinator as well; what focus list shows of the last days.
DIRECT = "The researcher came straight to %s, about: %s."
DIRECT_SAY = "%s a line about it. Send nothing yourself."
RECENT_DAYS, RECENT_ROWS = 7, 20


def notify_target(spec, root, policy, role):
    """The inbox a notify goes to: a session's; a role's only when the role can have one session or
    has exactly one claim; a work name (Alg-google-auth) goes to the claim that answers for its work item. SystemExit says why there is none."""
    roles = agent_roles(spec)
    pl, ok = pool.load(root)
    if role in roles:
        if pool.role_limit(policy, role) == 1:
            return role
        held = sorted(c["name"] for c in pool.claims_of(pl, role)) if ok else []
        if len(held) == 1:
            return held[0]
        raise SystemExit("%s may have several sessions; claimed now: %s. Write a session name, like %s." % (
            role, ", ".join(held) or "none", pool.slot_name(policy["agents"][role], 1)))
    name = pool.resolve(policy, pl, role) if ok else pool.canonical(policy, role)
    if not name or not pool.canonical(policy, name):
        raise SystemExit("There is no role or session %s. `%spool.py show` lists the sessions." % (role, ledger_core.RUN))
    if pool.is_work_name(name) and name not in pl["claims"]:
        r = pool.role_of(policy, name)
        held = sorted(c["name"] for c in pool.claims_of(pl, r)) if ok else []
        raise SystemExit("No session works as %s now. Write the name of its seat; %s has: %s." % (name, r, ", ".join(held) or "none"))
    return name


def notify(spec, root, role, text, work_item=None, sender=None):
    """Leave a message in a session's inbox (a role's when the role has one session)."""
    policy = pool.load_policy(root) or {}
    target = notify_target(spec, root, policy, role)
    me, origin = pool.caller(root, policy)               # the sender is whoever runs this, not --from
    leave(root, target, pool.sender_label(me, origin), text, work_item)
    print("A message is left for %s: %s" % (target, text[:60]))


def leave(root, target, sender, text, work_item=None):
    msg = {"id": uuid.uuid4().hex[:12], "ts": pool.stamp(), "from": sender, "text": text, "read": False}
    if work_item:
        msg["work_item"] = str(work_item).lstrip("#")
    pool.append_inbox(root, target, msg)


def handoff(spec, root, role, topic, path, work_item=None):
    """Hand what the researcher said here to the session whose work it is (1.3.0): a message with the file in its inbox, a
    line for the router when it is neither of the two, a record in the dispatch log, and the sentence with the link for the
    researcher. It sends no message and wakes nobody: to the entry, which
    keeps the researcher, it prints the message that has a team's session begin. Every check comes before the first write."""
    policy = pool.need_pool(root)
    me, origin = pool.caller(root, policy)
    if not me and origin != "researcher":
        raise SystemExit("Nothing was handed over: the script cannot tell which session runs it (%s). Run it in a session that has "
                         "claimed a role, or in the researcher's own session in this project, with its environment as it is." % origin)
    pl, _ = pool.load(root)
    try:
        target = notify_target(spec, root, policy, role)      # a role that can have one session comes back as the role
    except SystemExit as e:
        raise SystemExit("Nothing was handed over. %s" % e)
    claim = pl["claims"].get(target) or next(iter(pool.claims_of(pl, target)), None)
    if not claim:
        raise SystemExit("Nothing was handed over: no session has claimed %s. `%spool.py show` lists the claimed sessions." % (
            target, ledger_core.RUN))
    full = os.path.realpath(path)
    rel = os.path.relpath(full, os.path.realpath(root))
    if rel.split(os.sep)[0] == os.pardir:
        raise SystemExit("Nothing was handed over: %s is outside the project. Write the file in your drafts folder." % path)
    if not os.path.isfile(full):
        raise SystemExit("Nothing was handed over: there is no such file as %s." % path)
    with open(full, encoding="utf-8", errors="replace") as f:
        if not f.read().strip():
            raise SystemExit("Nothing was handed over: %s is empty. Write it from the template .claude/solo-lab/templates/handoff.md." % path)
    name, sender = claim["name"], pool.sender_label(me, origin)
    router = pool.fixed_name(policy, policy["router_role"])
    notice = policy["msg"]["notice"]
    begins = bool(me) and me.get("role") == policy["entry_role"] and policy["agents"][claim["role"]]["sequence"] != "pmo"
    leave(root, name, sender, HANDOFF_NOTE % (topic, rel) + (HANDOFF_BEGIN % (me["name"], router, me["name"], notice) if begins else ""), work_item)
    tell = router not in (name, (me or {}).get("name"))
    if tell:
        leave(root, router, sender, HANDOFF_ROUTER % (name, topic, rel) + (HANDOFF_OWED % (name, me["name"]) if begins else ""), work_item)
    pool.log_event(root, {"event": "handoff", "from": sender, "to": name, "topic": topic, "file": rel,
                          "work_item": work_item.lstrip("#") if work_item else None})
    link = "[%s](#%s)" % (name, claim["desk"]) if claim.get("desk") else name       # one claimed in a terminal has no page to open
    if begins:
        busy = name in (pl.get("focus") or {})
        wake = HANDOFF_IN_USE % name if busy else HANDOFF_WAKE % (
            claim.get("desk") or name, notice, " #" + work_item.lstrip("#") if work_item else "", me["name"], name, topic, rel)
        print(HANDOFF_SEND % (name, " The router has a line about it." if tell else "", wake, link))
        return
    print(HANDOFF_SAY % (name, " The router has a line about it." if tell else "", link))


def agent_roles(spec):
    out = []
    for s, _, _ in spec.sequences():
        out += [role for role, _ in spec.roles_of(s)]
    return out


def focus(spec, root, action, role=None, topic=None, offline=False, work_item=None):
    return pool_focus(spec, root, pool.load_policy(root) or {}, action, role, topic, work_item)


def tell_of_direct_work(root, policy, claim, topic, work_item):
    """The names told that the researcher gave this session work: the router, which the entry asks who has it, and the coordinator of a task session.
    The entry, the router and the scribe tell nobody."""
    pol = policy["agents"].get(claim.get("role")) or {}
    if pol.get("sequence") in (None, "pmo"):
        return []
    told = [pool.fixed_name(policy, policy["router_role"])]
    if pol["rank"] == 0:
        told += [other["fixed_session"] for other in policy["agents"].values() if other["sequence"] == pol["sequence"] and other["rank"] == 1]
    for name in told:
        leave(root, name, claim["name"], DIRECT % (claim["name"], topic or "not said"), work_item)
    return told


def recent_direct(root, pl):
    """The lines of focus list on who was given what of late: work the researcher gave a session, and handoffs. Read from the
    dispatch log, so a flag that is off again takes nothing away."""
    since = pool.now() - datetime.timedelta(days=RECENT_DAYS)
    seen = [rec for rec in pool.read_events(root) if rec.get("event") in ("focus_open", "handoff")
            and (at := pool.parse_time(rec.get("ts"))) and at >= since][::-1]
    lines = []
    for rec in seen[:RECENT_ROWS]:
        item = ", #%s" % rec["work_item"] if rec.get("work_item") else ""
        if rec["event"] == "handoff":
            what = "%s, handed over by %s: %s%s, file %s" % (rec.get("to"), rec.get("from"), rec.get("topic"), item, rec.get("file"))
        else:
            what = "%s, straight from the researcher: %s%s, %s" % (rec.get("name"), rec.get("topic") or "not said", item,
                                                                  "still marked" if rec.get("name") in pl["focus"] else "no longer marked")
        lines.append("- %s %s" % (rec["ts"][:16].replace("T", " "), what))
    if not lines:
        return "Nobody was given work directly in the last %d days." % RECENT_DAYS
    more = "\n- %d earlier ones are in .claude/logs/dispatch.jsonl" % (len(seen) - RECENT_ROWS) if len(seen) > RECENT_ROWS else ""
    return "Work given directly and handoffs of the last %d days, the newest first:\n%s%s" % (RECENT_DAYS, "\n".join(lines), more)


def settled_hint(spec, policy, me, name):
    """Where what the researcher settled in a session goes, said when that session closes its own flag (1.1.8).
    The coordinator of a sequence writes a decision package and has it registered; a task session writes it into its delivery, and
    its coordinator takes it from there. Nothing for a session that closes another one's flag, nor for the entry, the
    router and the scribe: what the researcher says to them goes the way their role texts say."""
    if not me or me.get("name") != name or me.get("role") in (policy.get(k) for k in ("entry_role", "router_role", "scribe_role")):
        return ""
    if (policy["agents"].get(me.get("role")) or {}).get("rank") == 1:
        return ("Write what was settled as a decision package (channel: %s), upload it yourself, ask the scribe to register it and to confirm “Decide”, then tell the router; what is not in the ledger does not count."
                % spec.term("channel", "researcher"))
    return "Write what was settled into your delivery, and the coordinator of your team sees to it; what is not in the ledger does not count."


def pool_focus(spec, root, policy, action, target, topic, work_item=None):
    """Mark a session as the researcher's for now; pool.py show will not suggest it. One that marks itself has told the router by it."""
    if action == "list":
        pl, _ = pool.load(root)
        rows = [r for r in pool.session_view(root, policy, pl) if r["focus"]]
        for r in rows:
            left = ", lapses after %d idle minutes" % r["focus_left_min"] if r["focus_left_min"] is not None else ""
            print("%s: in use by the researcher (%s, since %s%s)" % (r["name"], r["focus"].get("topic"), r["focus"].get("opened_at"), left))
        if not rows:
            print("No session is in use by the researcher.")
        print(recent_direct(root, pl))
        return
    me = pool.caller(root, policy)[0]
    pl, _ = pool.load(root)
    if action == "note":
        claim = pl["claims"].get(pool.resolve(policy, pl, target)) if target else me
        if not claim:
            raise SystemExit("It is not known which session this is: in a pool session, run it without a name")
        print(pool.focus_note(root, policy, pl, claim) or "%s is not marked “in use by the researcher”; no reminder of the status goes into the reply." % claim["name"])
        return
    name = None
    if target:
        if target in policy["agents"]:
            held = [c for c in pl["claims"].values() if c.get("role") == target]
            name = held[0]["name"] if len(held) == 1 else None
        else:
            name = pool.resolve(policy, pl, target)
    name = name or (me or {}).get("name")
    if not name:
        raise SystemExit("It is not known which session this is: in a pool session, run it without a name; elsewhere, give the session name, such as Alg-coordinator")
    with pool.locked(root) as pl:
        if name not in pl["claims"]:
            raise SystemExit("%s is not in the claims table" % name)
        if action == "close":
            pl["focus"].pop(name, None)
        else:
            pl["focus"][name] = {"topic": topic or "", "opened_at": pool.stamp()}
        sid = pl["claims"][name].get("session_id") or ""
    if action != "close":                               # an old lapse note no longer applies
        pool.update_session(root, sid, lambda st: st.pop("focus_lapsed", None))
    own = bool(me) and me.get("name") == name
    told = tell_of_direct_work(root, policy, me, topic, work_item) if own and action == "open" else []
    event = {"event": "focus_" + action, "name": name, "topic": topic}
    if action == "open":
        event.update(work_item=work_item.lstrip("#") if work_item else None, told=told)
    pool.log_event(root, event)
    if action == "close":
        print("Closed: %s. %s" % (name, settled_hint(spec, policy, me, name)))
        if own:                                         # its own flag: the researcher hears that it is off, and what waited is done now
            waiting = [(p, pool.inbox_unread(p)) for p in pool.inboxes(root, policy, me)]
            count = sum(len(msgs) for _, msgs in waiting)
            print("Tell the researcher in your reply: “in use by the researcher” is lifted, and other sessions can wake this one again%s. Replies after this one carry no reminder of the status." % (
                "; the %d messages held in the inbox are dealt with now" % count if count else ""))
            for path, msgs in waiting:
                if msgs:
                    print("\n".join(pool.inbox_line(m) for m in msgs))
                    pool.inbox_mark_read(path, {pool.inbox_key(m) for m in msgs})
    else:
        print("Marked: the researcher uses %s (%s). It lapses by itself after 30 idle minutes; until then pool.py show does not suggest this session. Find %s in the sidebar." % (
            name, topic or "not written", name))
        if told:
            print(DIRECT_SAY % (" and ".join(told) + (" has" if len(told) == 1 else " have")))
        if own:
            print("The researcher cannot see this mark: in this turn and in every later one, before you reply to them, run %snotify.py focus note and put the line it prints at the end of your reply, complete and in their language. "
                  "When they say “%s”, run notify.py focus close." % (ledger_core.RUN, "” or “".join(policy["said"]["focus_off"])))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Leave a message in the inbox of a session; mark a session as in use", allow_abbrev=False)
    ap.add_argument("--offline", action="store_true")
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("send")
    p.add_argument("role", help="a role (alg-coordinator) or a session name of the pool (Alg-coordinator)")
    p.add_argument("--text", required=True)
    p.add_argument("--work-item")
    p.add_argument("--from", dest="sender")
    p = sub.add_parser("handoff", help="hand what the researcher said here to the session whose work it is")
    p.add_argument("role", help="a role (alg-coordinator) or a session name (Alg-coordinator)")
    p.add_argument("--topic", required=True, help="what it is about, in one sentence")
    p.add_argument("--file", required=True, help="the handoff file, from .claude/solo-lab/templates/handoff.md")
    p.add_argument("--work-item")
    p = sub.add_parser("focus")
    p.add_argument("action", choices=["open", "close", "list", "note"])
    p.add_argument("role", nargs="?")
    p.add_argument("--topic")
    p.add_argument("--work-item", help="with open: the work item it is about")
    args = ap.parse_args(argv)
    spec = orgspec.OrgSpec()
    root = ledger_core.project_root()
    if args.cmd == "send":
        notify(spec, root, args.role, args.text, args.work_item, args.sender)
        return 0
    if args.cmd == "handoff":
        handoff(spec, root, args.role, args.topic, args.file, args.work_item)
        return 0
    if args.cmd == "focus":
        focus(spec, root, args.action, args.role, args.topic, args.offline, args.work_item)
        return 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
