#!/usr/bin/env python3
"""UserPromptSubmit hook: tell a pool session who started its turn, and show it the
messages waiting in its inbox.

Messages live in .solo-lab/inbox/<role>.jsonl, one JSON object per line, written with
`notify.py send`. Each message is shown once and marked read only after the text
is built; what does not fit in the context budget stays unread for the next prompt.

The hook also:
- tells who started the turn (pool.turn_origin): another agent session (its
  message, the report of a session this one opened, the first turn the session
  that opened this one wrote), the researcher (also with the app's
  <system-reminder> blocks in front), or the app (<task-notification> ..., or
  nothing but reminders). It writes turn_origin into the session's status file,
  researcher_at for a turn the researcher started, and ask_ok, which it clears
  every turn; guard.py reads them;
- in a turn another agent session started, tells a pool session not to ask the
  researcher anything (guard.py takes the question out of the wrap-up and denies
  AskUserQuestion), and in the report of a session it opened, not to pass on that
  the session waits on the researcher. The entry tells
  the researcher what the line `Why:` of the router's message is for, and nothing
  else; when the turn is the first 【Decision needed】 addressed to it for a decision that
  went into the decision queue (1.1.0: the router carries it on once the scribe
  has registered it; its receipt in .solo-lab/packages/sent/ says type decision and queue
  true), it mentions that decision this once, and may ask about it in the wrap-up
  when it jumps the queue (urgent: ask_ok is set to its ID). One its default action
  settled as it was registered (1.2.0: the receipt's decided_by is
  pool.AT_REGISTRATION) is mentioned as carried out, with how the researcher
  overturns it, and never asked about. The mention is
  logged as decision_announced in .claude/logs/dispatch.jsonl, so a later message
  about the same decision mentions nothing;
- when the researcher writes to the entry with no earlier message of theirs on
  record in this session, or after 30 minutes or more (pool.FOCUS_IDLE), asks it
  to list after its answer the decisions waiting on the researcher (`ledger.py
  query queue`: to be decided, or decided and carried out by the researcher, not
  archived yet), each with who carries it out and what the researcher must do by
  hand, a revised one with its version, and the refill requests after them (they
  are no decisions). A register
  receipt for a decision that was revised (its receipt has revisions) is no
  registration: a revision is never mentioned to the researcher;
- reads the local decision state .claude/state/gates.json (ledger.py writes it,
  this hook only reads it): every pool session gets one line a turn with what the
  decisions still waiting freeze (1.0.4). No hook stops those actions (1.0.6): the
  line and the rules are what keeps them, and the line says so. No decision expires
  (1.2.0): one its default action settles is decided as it is registered, any other waits
  for the researcher, and nobody is reminded of how long;
- turns the researcher's opening line in a new top-level session
  ("claim <coordinator role> (session name …)", also after <system-reminder> blocks) into a claim
  and injects the role text;
- marks the session busy and records its permission mode;
- recognises a message header at the start of one of the first lines of the
  message (inside the app's wrapper, 【Assignment #ID】A → B …), records it in
  .claude/logs/dispatch.jsonl (its time is the receipt; wrapped says whether it came
  inside the app's wrapper, which route.py audit counts), makes the receiver the
  work item's owner on 【Assignment】 addressed to it, and adds reminders where the
  message breaks the dispatch norms; a task session's work name (Alg-google-auth) stands for the
  claim that owns that work item. The work item in hand, which the hint after a
  compaction goes by, is the one an 【Assignment】 or a 【Go ahead】 names, or the
  general task the scribe writes about (1.3.0; the router gets copies, and holds none);
- tells a coordinator that is handed a cross-team request (【Assignment】 for a work item whose receipt
  in .solo-lab/packages/sent/ says type cross_request) to take it on before it works on
  it: what to ask the scribe for, whom to tell once the
  receipt is back, how to send it back, and the section of its role file (1.1.8);
- reads .solo-lab/inbox/<session name>.jsonl (and .solo-lab/inbox/<role>.jsonl for one-session roles)
  and adds one line saying who this session is;
- in a turn the researcher started in a session that carries the flag “in use by the researcher”,
  tells it to end its reply with the line `notify.py focus note` prints (1.1.6);
- takes the flag “in use by the researcher” off the other sessions it no longer holds for
  (pool.focus_over: idle for 30 minutes, or idle while the researcher types here),
  and has those with messages unread woken: the router is told to, the entry and a
  coordinator are told to ask the router (1.1.6).
What a turn adds comes before the inbox and counts against the same context
budget, pool.CONTEXT_LIMIT: all the hook injects in a turn, the blank lines
between its paragraphs included, counted as Claude Code counts it (pool.units;
1.1.8). In the turn that opens a session the role text is left pool.ROLE_FLOOR
of it at least and the other paragraphs make way from the end (pool.fit_parts).
The researcher's own session reads no inbox. This hook never blocks:
problems go to stderr and the prompt goes through.
Python 3.9 standard library only.
"""
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pool  # noqa: E402
import project_paths  # noqa: E402

MAX_SHOWN = 20


key_of, peek_unread, mark_read = pool.inbox_key, pool.inbox_unread, pool.inbox_mark_read     # notify.py reads the inbox too


def take_unread(path):
    """Return unread messages in path and mark them read (kept for callers that show them all)."""
    msgs = peek_unread(path)[:MAX_SHOWN]
    mark_read(path, {key_of(m) for m in msgs})
    return msgs


describe = pool.inbox_line


UNSEEN = "%s: %d more messages unread, shown in the next turn."
SHOWN = "%s: %d messages, %s:"
MORE = "\n(%d more, shown in the next turn)"
CUT = "… (the whole text is in .solo-lab/inbox/%s, id %s)"
CUT_ROOM = 400                        # a message is not cut to less than this: it waits for the next turn


def inbox_text(sources, used, budget=pool.CONTEXT_LIMIT, counts_only=False):
    """(text parts, {path: keys to mark read}) for the inboxes in sources [(path, title, action)],
    fitting what is left of the budget; with counts_only, just say how many wait and leave them unread.
    used is the length of what the turn injects besides, its blank lines included (pool.units of the whole);
    each part made here costs its own length and the blank line before it, and an inbox leaves room for the
    line that says how many wait in each of the inboxes after it. A message too long for the room that is left
    is cut when it is the first of its inbox, and the cut says where the whole of it is."""
    unread = [(path, title, action, peek_unread(path)) for path, title, action in sources]
    unread = [row for row in unread if row[3]]
    cost = lambda text: pool.units(text) + pool.units(pool.JOIN)
    parts, marks = [], {}
    for n, (path, title, action, msgs) in enumerate(unread):
        if counts_only:
            parts.append(UNSEEN % (title, len(msgs)))
            continue
        later = sum(cost(UNSEEN % (t, len(m))) for _, t, _, m in unread[n + 1:])
        # the heading and the last line at their longest
        room = budget - used - later - cost(SHOWN % (title, min(len(msgs), MAX_SHOWN), action)) - pool.units(MORE % len(msgs))
        lines, keys = [], set()
        for m in msgs[:MAX_SHOWN]:
            line = describe(m)
            left = room - 1                          # the line break before it
            if pool.units(line) > left:
                if lines or left < CUT_ROOM:
                    break
                cut = CUT % (os.path.basename(path), m.get("id", "?"))
                line = pool.clip(line, left - pool.units(cut)) + cut
            lines.append(line)
            keys.add(key_of(m))
            room -= pool.units(line) + 1
        if lines:
            more = len(msgs) - len(lines)
            text = SHOWN % (title, len(lines), action) + "\n" + "\n".join(lines) + (MORE % more if more else "")
            marks[path] = keys
        else:
            text = UNSEEN % (title, len(msgs))
        parts.append(text)
        used += cost(text)
    return parts, marks


INBOX = "see to them before you answer the researcher"
# What a turn adds before the inbox; see pool.turn_origin.
ENTRY_WOKEN = ("Another agent session woke this turn%s, and the researcher is probably away. Ask nothing, do not mark anything as “waiting for the researcher's answer”, "
               "and do not repeat decisions that are registered already; the hook takes out a question at the end of the turn. "
               "Tell them only what the message brings for them, with the background your role text asks for: which task and matter, why now, what each name and number stands for. When it brings nothing for them, write one short sentence and no news.")
# 2026-12-27: the researcher stays with the entry, and a day after it had named the owner of every step it did one of them itself.
ENTRY_TALK = ("When what they say leads to the work of a team (anything that has to be looked up outside the project, the choice of a method, a measure or a threshold, code, a spec, a plan, a run, a review, a page or a document), do not do it here, nor a first part of it: find whose step it is (`ledger.py next <ID>`, or the table in CLAUDE.md), "
              "run notify.py handoff, send the 【%s】 it prints, and tell them who has it. That a step needs no approval does not make it yours. Only when they say in plain words that you are to do it yourself, do that one thing here.")
# What the line `Why:` of a message of the router asks of the entry (orgspec/rules.json has the words); `decision` has the texts below.
WHY = {"confirm": "It waits for a word of the researcher: put it to them in the four sentences of “How you ask” in CLAUDE.md, with the link, as a statement. What they allowed already do not pass on: tell the router so.",
       "hands": "It needs their own hands: say what they are to do, where, and what waits for it.",
       "result": "It is the result of work they gave: tell them once what came of it, with the link.",
       "correction": "Something you told them is wrong, or a decision is ready again: say what you said, what holds now, and what that changes for their choice.",
       "unclear": "The router cannot place their words. Answer it when you can tell; when you cannot, say what you will ask them.",
       "yours": "It is work of your own: do it, and tell the researcher nothing of it."}
POOL_WOKEN = "Another agent session woke this turn%s: ask the researcher nothing, and write what has to be decided into a package, by the rules; the hook takes out a question at the end of the turn."
QUEUED = " Still to be decided, and passed on to you in this turn: #%s. Tell the researcher of it once, now, in the four sentences of “How you ask” in CLAUDE.md, with who carries it out, what the researcher has to do by hand (when `researcher_action` has something) and the link of the main document."
URGENT = " It jumps the queue: you may ask the researcher once at the end of this turn."
# 1.2.0 (D1): a decision its default action settled as it was registered is carried out already; the researcher hears of it
# once and may overturn it by saying so (the entry hands his words to the router, which has it rolled back)
EXECUTED = (" Carried out by default at registration, and passed on to you in this turn: decision %s. Tell the researcher of it once, now, with the matter, the option carried out, what undoing it costs (it is in the main document), who carries it out and the link of the main document, "
            "and add that the researcher only has to say so to overturn it; do not ask the researcher.")
URGENT_AMONG = " Of these, marked to jump the queue: #%s. You may ask the researcher once at the end of this turn."
# The app reports a session this one opened from the wrap-up as the model wrote it, before guard.py
# took the question out (seen 2026-11-15).
SIDE_REPORT = " When a report says that its session waits for the researcher, with a question, do not pass that on to the researcher: in a turn that another agent session woke, the hook has taken the question out."
FIRST_TALK = "The researcher has come to talk. "           # no earlier message of theirs on record, in a new session or one from before 1.0.3
BACK_AFTER = "The researcher is back after %d minutes. "
LIST_DUE = ("Answer the researcher first, then run python3.12 -I .claude/solo-lab/bin/ledger.py query queue "
            "and add the decisions to be decided, and those that wait for the researcher to carry them out, at the end, one line each: the state, the matter, the urgency, the day it is wanted by, who carries it out, what the researcher has to do by hand, the link, "
            "with the version after the matter when it was revised. List with them the researcher to-dos of the same command and the refill requests of pool.py show, which are no decisions: for a to-do the matter, who raised it and the link of its Feishu task "
            "(when the output has \"Ticked, and waiting for the sync …\", run todo.py sync first), for a refill request the session that has the start card. When there is nothing of all this, add nothing.")
# 1.1.6: a session the researcher is using says so at the end of every reply to him. The line is notify.py's, with
# the clock and the count of that moment: the hook runs before the turn, the reply comes at its end.
FOCUS_NOTE = ("This session is marked “in use by the researcher”, and the researcher cannot see it. Before you answer the researcher, run python3.12 -I .claude/solo-lab/bin/notify.py focus note "
              "and put the line it prints at the end of your reply, complete and in their language, in every turn while the mark is on. When the researcher says “%s”, run notify.py focus close and reply by its output.")
# 1.1.6: a flag is over once its session has been idle for 30 minutes, or is idle while the researcher types in
# another session. What waited in its inbox waits for a turn: the router gives it one.
RETITLE = "You work as %s from now on: write that name in documents, in messages and in “by”. Before anything else set the title of this session to “%s” with the session tool set_session_title (session_id self)."
WAKE = "“In use by the researcher” is lifted from %s (%s), and its inbox has %d messages unread, which wait until somebody wakes it: send it a 【%s】 now and ask it to see to the messages in its inbox."
WAKE_VIA = "“In use by the researcher” is lifted from %s (%s), and its inbox has %d messages unread, which wait until somebody wakes it: in this turn, send the router %s a 【%s】 and ask it to wake %s."
SOURCE_SHOWN = 80                     # characters of the sender's title shown
# 1.1.8: a coordinator takes a cross-team request on before it works on it. Its role text says so in one line and keeps the steps
# under a heading that is not injected; the hook says them in the turn such a request is handed to it.
CROSS_TYPE = "cross_request"          # the contract's type, as a registration receipt names it
CROSS_ASSIGNED = ("#%(id)s is a cross-team request, so take it on before you work on it: send %(scribe)s a 【%(request)s】 that says “Confirm the step: #%(id)s, by %(me)s”"
                  ", with one sentence when you take it on with a condition, take only some of its items, or found the request to be wrong; once you have the 【%(receipt)s】, tell the session it came from%(sender)s in a 【%(notice)s #%(id)s】, and copy that sentence into it. "
                  "When you do not take it on: ask the scribe “Roll back: #%(id)s to Raise”, with the reason, then tell the session it came from. When you have taken it on already, do not confirm the step again. "
                  "Before you do it, read the section “%(section)s” of .claude/agents/%(role)s.md.")
# The local decision state ledger.py keeps (1.0.4): the decisions still waiting, with what each of them freezes.
GATES_FILE = "gates.json"
FROZEN = "Actions that decisions still to be decided have frozen: until the decision, nobody does them (the hook does not stop you, keep to it yourself); preparations that favour no option go on as usual. Actions on hold: %s."
FROZEN_SHOWN = 700                    # characters of the frozen line at most
RETURNED = "withdrawn by the researcher, frozen until it is approved again on project task #%s"
MORE_FROZEN = "… (for the whole text see the decision packages that python3.12 -I .claude/solo-lab/bin/ledger.py query queue lists)"


# 1.3.6: work that stands still because the researcher stopped its session (pool.stopped). Said once for each stop.
STOPPED_SELF = ("The researcher stopped this session at %s and has not written in its window since. With it stands still: %s. Before anything else in this turn, tell whoever assigned it%s, with 【%s #ID】 each: what stands still, since when, "
                "and that it goes on once the researcher writes “%s” in this window. What another session passes on of their words does not end the stop. Work assigned to you since then goes on as usual.")
STOPPED_HUB = "%s was stopped by the researcher at %s, and nobody has been told that this stands still: %s. Tell whoever assigned it with 【%s #ID】, and write it into the status block: standing still, since when, and that the researcher has to write “%s” in the window of %s."
STOPPED_ENTRY = "The researcher stopped %s at %s, and this stands still since: %s. Say so in this reply, once, with the link of the window ([%s](#%s)) and what to write there: “%s”. You cannot pass that on for them. Do not call this work in progress."


CARD_WAITS = ("The researcher writes to you here, and work waits for a session: the start card of %s (task_id %s). They need not click it: call dismiss_task for it. When it is withdrawn, run python3.12 -I .claude/solo-lab/bin/pool.py refill %s --withdrawn %s, "
              "then pool.py show --place %s, and open the session in this turn. When it is no longer pending, the session was started already.")


def stop_lines(root, policy, pl, me, sid, at, back):
    """What this turn is told about stops: a stopped session, in a turn that they did not begin, about itself; the router about others,
    and the entry when the researcher writes there, both after half an hour. Who was told of which stop is kept with the stopped session."""
    hub, entry = me["role"] == policy.get("router_role"), me["role"] == policy.get("entry_role")
    notice, out = policy["msg"]["notice"], []
    names = [me["name"]] if not back else []
    if hub or entry and back:
        names += [n for n in sorted(pl["claims"]) if n != me["name"]]
    for name in names:
        its = pl["claims"][name].get("session_id") or ""
        st = pool.load_session(root, its)
        found = pool.stopped(root, name, st, pl.get("owners"))
        if not found or found[0] != "stopped" or not found[2]:
            continue
        when, mine = pool.stamp(found[1].astimezone()), name == me["name"]
        mark = "stop_told_entry" if entry and not mine else "stop_told"
        if st.get(mark) == when or not mine and at - found[1] < pool.FOCUS_IDLE:
            continue
        items, go = pool.stands_still(found[2]), "; ".join(pool.GO_ON % i for i in sorted(found[2]))
        if mine:
            router = pool.fixed_name(policy, policy.get("router_role"))
            out.append(STOPPED_SELF % (when[:16], items, "" if hub or not router else " and the router %s" % router, notice, go))
        elif hub:
            out.append(STOPPED_HUB % (name, when[:16], items, notice, go, name))
        else:
            out.append(STOPPED_ENTRY % (name, when[:16], items, name, pl["claims"][name].get("desk") or "", go))
        pool.update_session(root, its, lambda s, mark=mark, when=when: s.update({mark: when}))
    return out


def queued_decision(root, item_id):
    """The receipt of work item item_id when it is a decision that went into the decision queue:
    workitem.py register writes type, queue and urgent into .solo-lab/packages/sent/<ID>.json (or
    <ID>-<draft file>.json) from 1.0.3 on. None for anything else, an older receipt included."""
    if not item_id:
        return None
    sent, key = os.path.join(root, project_paths.HOME, "packages", "sent"), glob.escape(str(item_id))
    for path in pool.files_in(sent, key + ".json") + pool.files_in(sent, key + "-*.json"):
        try:
            with open(path, encoding="utf-8") as f:
                rec = json.load(f)
        except (OSError, ValueError):
            continue
        if isinstance(rec, dict) and rec.get("type") == "decision" and rec.get("queue") is True:
            return rec
    return None


def announced(root, item_id):
    """Was the entry told about this queued decision already? Only the first 【Decision needed #ID】 the router
    carries to it counts: a later one about the same decision (a reminder, a re-send) is nothing new."""
    return any(r.get("event") == "decision_announced" and str(r.get("id")) == str(item_id) for r in pool.read_events(root))


def note_message(root, policy, pl, msg, me, sid, mine=True, **more):
    """Write a message this session has seen into the dispatch log: who owes what is read from there (pool.all_open_items)."""
    sender = pl["claims"].get(msg["from"]) if msg["from"] else None
    pool.log_event(root, dict({"event": "message" if mine else "message_misaddressed", "kind": msg["kind"],
                               "id": msg["id"], "from": msg["from"], "to": me["name"] if mine else msg.get("to"),
                               "header_to": msg.get("to"), "seen_by": me["name"], "session_id": sid, "line": msg["line"],
                               # does the dispatch graph let the sender send this to me (pool.all_open_items)
                               "in_graph": bool(sender) and pool.kind_allowed(policy, msg["kind"], sender["role"], me["role"])}, **more))


def note_inbox(root, policy, pl, me, sid, marks):
    """The same for the messages of the inbox that this turn shows. A session the researcher is using gets its work there, and
    until 1.3.5 an assignment that came that way was owed by nobody, and a delivery left its author with work in hand: in the test
    project, 2026-12-31, a task session that had delivered counted as not free."""
    for path, keys in marks.items():
        for left in peek_unread(path):
            msg = pool.parse_message(policy, left.get("text") or "") if key_of(left) in keys else None
            if not msg:
                continue
            msg["from"] = pool.resolve(policy, pl, left.get("from") or msg["from"])        # the script wrote that name, not the author
            if not pool.addressed_to(policy, pl, msg, me):
                continue
            note_message(root, policy, pl, msg, me, sid, inbox=True)
            if msg["kind"] == "assign" and msg.get("id"):
                with pool.locked(root) as locked_pool:
                    locked_pool["owners"][msg["id"]] = me["name"]


def cross_assigned(root, policy, msg, me):
    """What a coordinator of a sequence is told when a cross-team request is handed to it: msg is a 【Assignment #ID】 addressed to me, and
    the item's registration receipt says it is one. None for any other item and any other session: the entry's
    role file has no such section."""
    mine = policy["agents"].get(me["role"]) or {}
    if mine.get("rank") != 1 or me["role"] == policy.get("entry_role"):
        return None
    if pool.registration_receipt(root, msg["id"]).get("type") != CROSS_TYPE:
        return None
    names, scribe = policy["msg"], pool.fixed_name(policy, policy.get("scribe_role"))
    return CROSS_ASSIGNED % {
        "id": msg["id"], "me": me["name"], "role": me["role"], "section": pool.CROSS,
        "scribe": "the scribe %s" % scribe if scribe else "the scribe",
        "sender": " %s" % msg["from"] if msg.get("from") else "",
        "request": names["register_request"], "receipt": names["register_receipt"], "notice": names["notice"]}


def general_task(root, policy, msg):
    """The general task that a message of the scribe is about, None for any other message (1.3.0). Its steps change hands with no 【Assignment】:
    a 【Notice】 of the scribe says whose the step is, and a 【Registration receipt】 answers the coordinator who asked."""
    if msg["kind"] not in ("notice", "register_receipt") or msg["from"] != pool.fixed_name(policy, policy.get("scribe_role")):
        return None
    return next((item for item in msg["ids"] if pool.registration_receipt(root, item).get("flow") == "general"), None)


def executed(rec):
    """Was this decision settled by its default action as it was registered? A rollback to To decide takes decided_by off again."""
    return rec.get("decided_by") == pool.AT_REGISTRATION


def woken_text(source, entry, fresh=()):
    """A turn another agent session started: nobody to ask. The entry also mentions, this once, the
    decisions the router carried to it in this turn (fresh: (ID, receipt) each), and may ask about
    one that jumps the queue; one carried out as it was registered is mentioned as such, and never asked about.
    The report of a session this one opened may still say it waits on the researcher."""
    sender = " (from %s)" % source[:SOURCE_SHOWN] if source else ""
    side = SIDE_REPORT if source == pool.FROM_MY_SESSIONS else ""
    if not entry:
        return POOL_WOKEN % sender + side
    text = ENTRY_WOKEN % sender + side
    waiting = [(item, rec) for item, rec in fresh if not executed(rec)]
    if waiting:
        text += QUEUED % ", #".join(str(item) for item, _ in waiting)
        urgent = [str(item) for item, rec in waiting if rec.get("urgent") is True]
        if urgent:
            text += URGENT if len(waiting) == 1 else URGENT_AMONG % ", #".join(urgent)
    done = [(item, rec) for item, rec in fresh if executed(rec)]
    if done:
        text += EXECUTED % ", ".join("#%s (option “%s”)" % (item, rec.get("option") or "default") for item, rec in done)
    return text


def back_text(prev, at):
    """The entry, in a turn the researcher started: their first message on record in this session, or
    the first after pool.FOCUS_IDLE or more, asks for what waits on them. None for any other message.
    A session from before 1.0.3 has no researcher_at either, so the text does not say it is the first."""
    last = pool.parse_time(prev.get("researcher_at"))
    if last is None:
        return FIRST_TALK + LIST_DUE
    if last.tzinfo is None:
        last = last.astimezone()
    gap = at - last
    if gap < pool.FOCUS_IDLE:
        return None
    return BACK_AFTER % int(gap.total_seconds() // 60) + LIST_DUE


def load_pending(root, key="pending", since="registered_at"):
    """The decisions still waiting in the local decision state (.claude/state/gates.json, which only
    ledger.py writes), by ID, in the order they were registered; {} when there is none or it cannot be read.
    key="returned", since="returned_at": the signing decisions sent back whose freeze holds."""
    try:
        with open(os.path.join(pool.state_dir(root), GATES_FILE), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    pending = data.get(key) if isinstance(data, dict) else None
    if not isinstance(pending, dict):
        return {}
    rows = [(str(k), v) for k, v in pending.items() if isinstance(v, dict)]
    return dict(sorted(rows, key=lambda kv: (str(kv[1].get(since) or ""), kv[0])))


def frozen_text(pending, returned=None):
    """One line: what each decision still waiting freezes, each action as its author wrote it. None when nothing
    is frozen."""
    rows = []
    for item_id, entry in list((returned or {}).items()) + list(pending.items()):   # holds first: query queue does not list them
        texts = []
        for text in entry.get("frozen") if isinstance(entry.get("frozen"), list) else []:
            if isinstance(text, str) and text.strip() and text not in texts:
                texts.append(text)
        if texts:
            label = "; ".join(x for x in (entry.get("title"), RETURNED % entry.get("task") if entry.get("returned_at") else None) if x)
            rows.append("#%s%s: %s" % (item_id, " (%s)" % label if label else "", "".join("“%s”" % t for t in texts)))
    if not rows:
        return None
    text = FROZEN % "; ".join(rows)
    if len(text) > FROZEN_SHOWN:
        text = text[:FROZEN_SHOWN - len(MORE_FROZEN)] + MORE_FROZEN
    return text


def pool_prompt(data, policy, root):
    sid = data.get("session_id") or ""
    if not sid:
        return [], {}
    desk = os.environ.get(pool.DESK_ENV) or ""
    prompt = data.get("prompt") or ""
    origin, source = pool.turn_origin(policy, prompt)
    body, wrapper = pool.unwrap(pool.strip_reminders(prompt))     # without the app's reminders and wrapper
    parts = []
    prev = pool.load_session(root, sid)
    opened, opening = False, None
    if not prev.get("prompts") and origin == "researcher":  # only the researcher's own words open a session
        claim, note = pool.opening_permit(root, policy, sid, desk, body)
        if claim:
            pl, _ = pool.load(root)
            opening = (claim, pl.get("owners"), "Claimed by the opening line. ")
            parts.append(None)                       # the role text: filled in last, with what the rest leaves of the budget
            opened = True
        if note:
            parts.append("The claim: " + note)
    if origin == "researcher" and not opened:        # 1.1.9: his "take back <session name>", in any turn, injected as an opening
        claim, note = pool.take_back(root, policy, sid, desk, body)
        if claim:
            pl, _ = pool.load(root)
            opening = (claim, pl.get("owners"), "The claim was taken back, as the researcher said. ")
            parts.append(None)
            opened = True
        if note:
            parts.append("Taking it back: " + note)

    def finish(out):
        """What the hook injects this turn, fitted into the limit (pool.fit_parts; main joins the parts with blank
        lines). In the turn that opens a session the role text takes what the other parts leave of
        pool.INJECT_LIMIT, pool.ROLE_FLOOR at least: they make way for it from the end."""
        if not opening:
            return pool.fit_parts(out)[0]
        out, room = pool.fit_parts(out, pool.INJECT_LIMIT, pool.ROLE_FLOOR)
        text = pool.injection(root, policy, opening[0], opening[2], limit=room, owners=opening[1])
        return [text if x is None else x for x in out]
    who = pool.identify(data, policy, root)
    msg = pool.parse_message(policy, body) if who.origin == "claim" else None
    entry = who.origin == "claim" and who.role == policy.get("entry_role")
    pl, ok = pool.load(root)
    fresh = []                                          # (ID, receipt) of the decisions this message is the first word of
    # 1.1.0: a decision reaches the entry from the router, as 【Decision needed #ID】, once its coordinator has uploaded it and the scribe
    # has registered it (until then the scribe's 【Registration receipt】 to the entry was that first word)
    if entry and ok and origin == "agent" and msg and msg["kind"] == "decide" and pool.addressed_to(policy, pl, msg, who.claim):
        waits = load_pending(root)
        # every item the header names: one message may carry several, 【Decision needed #A / #B】
        for item in msg.get("ids") or [msg.get("id")]:
            rec = queued_decision(root, item)
            # a later message about it is nothing new. One that was revised while the router held it back is: they have not heard of it
            if rec and not announced(root, item) and item not in [i for i, _ in fresh]:
                # one that waits was decided by nobody: its data may say that its registration did, written before that failed
                fresh.append((item, dict(rec, decided_by=None) if str(item) in waits else rec))
    ask_ok = next((item for item, rec in fresh if rec.get("urgent") is True and not executed(rec)), None)
    told = general_task(root, policy, msg) if msg and who.role != policy.get("router_role") else None      # the router gets a copy of each receipt
    at = pool.now()
    stamp = pool.stamp(at)
    stop = None                                          # the researcher stopped the turn before this one: later the mark is out of reach
    if origin != "researcher" and data.get("transcript_path") and not prev.get("stopped_at"):
        try:
            stop = pool.last_stop(data["transcript_path"], pool.parse_time(prev.get("researcher_at")))
        except OSError:
            pass

    def change(st):
        before = st.get("status", "")
        st.update({"status": "busy", "status_at": stamp, "prompts": st.get("prompts", 0) + 1, "turn_origin": origin})
        # when this turn began. A message that comes in the middle of one (a subagent's report) begins none
        if origin == "researcher" or not st.get("turn_at") or not str(before).startswith(("busy", "waiting")):
            st["turn_at"] = stamp
            for mark in ("long_told", "code_told"):
                st.pop(mark, None)
        for k in ("quota", "quota_at", "prev_status", "prev_status_at", "ask_ok") + pool.WAIT_KEYS:
            st.pop(k, None)
        if data.get("transcript_path"):
            st["transcript"] = data["transcript_path"]
        if origin == "researcher":
            st.pop("stopped_at", None)               # their own words in this window end a stop, and nothing else does
        elif stop and not st.get("stopped_at"):
            st["stopped_at"] = pool.stamp(stop)
        if origin == "researcher" and not opened:   # the opening line starts the session, it is no talk yet
            st["researcher_at"] = stamp
        if ask_ok:
            st["ask_ok"] = ask_ok
        if data.get("permission_mode"):
            st["permission_mode"] = data["permission_mode"]
        if who.name and who.origin == "claim":
            st["name"] = who.name
        if msg and msg.get("id") and msg["kind"] in ("assign", "resume"):
            st["work_item"] = msg["id"]
        elif told:
            st["work_item"] = told
    pool.update_session(root, sid, change)
    if who.origin in ("permit", "pending"):
        return finish(parts + ["This session has a permit to claim %s and is not promoted yet: run pool.py claim, as the opening line says." % who.role]), {}
    if who.origin != "claim":
        return finish(parts), {}
    me = who.claim
    pending = load_pending(root)
    hub = who.role == policy.get("router_role")
    if origin == "agent":
        parts.append(woken_text(source, entry, fresh))
        for item, rec in fresh:
            pool.log_event(root, {"event": "decision_announced", "id": item, "urgent": rec.get("urgent") is True,
                                  "seen_by": me["name"], "session_id": sid})
    elif origin == "researcher" and entry and not opened:
        text = back_text(prev, at)
        if text:
            parts.append(text)
        parts.append(ENTRY_TALK % policy["msg"]["notice"])
    if ok and origin == "researcher":
        parts += [CARD_WAITS % (p["name"], p["card"], p["role"], p["name"], p["role"]) for p in pl["permits"] if p.get("via") == "card" and p.get("card") and p.get("by") == me["name"]]
    if ok:
        parts += stop_lines(root, policy, pl, me, sid, at, origin == "researcher")
    if entry and origin == "agent" and msg and pool.why_of(body) in WHY:
        parts.append(WHY[pool.why_of(body)])
    back = origin == "researcher"                   # the researcher typed this prompt
    if ok and me["name"] in (pl.get("focus") or {}) and pool.focus_expired(pool.after_stop(prev)):
        with pool.locked(root) as locked_pool:
            if back:                                # the researcher came back to this session
                locked_pool["focus"][me["name"]]["opened_at"] = pool.stamp()
            else:
                locked_pool["focus"].pop(me["name"], None)
        pool.log_event(root, {"event": "focus_renewed" if back else "focus_expired", "name": me["name"]})
        if not back:                                # say so when the researcher comes back
            pool.update_session(root, sid, lambda st: st.update({"focus_lapsed": True}))
    elif prev.get("focus_lapsed") and back and me["name"] not in (pl.get("focus") or {}):
        parts.append("The mark “in use by the researcher” is lifted (you were idle for 30 minutes, or idle while the researcher spoke in another session). When the researcher goes on talking with you, first run notify.py focus open --topic '…' again.")
        pool.update_session(root, sid, lambda st: st.pop("focus_lapsed", None))
    if ok and back and me["name"] in (pl.get("focus") or {}):     # 1.1.6: the researcher is told the state in every reply
        parts.append(FOCUS_NOTE % "” or “".join(policy["said"]["focus_off"]))
    if ok:                                          # 1.1.6: a flag that no longer holds is taken off by whoever's turn it is
        hub_name = pool.fixed_name(policy, policy.get("router_role"))
        ended = pool.end_focus(root, policy, me, pool.focus_over(root, policy, pl, me, at, back and not opened))
        if me["name"] in (pl.get("wake") or {}):    # this session is awake now: its inbox is shown below
            with pool.locked(root) as locked_pool:
                locked_pool.get("wake", {}).pop(me["name"], None)
        if hub:                                     # the router wakes them; it is asked once for each
            with pool.locked(root) as locked_pool:
                for gone in [n for n in locked_pool.get("wake", {}) if n not in locked_pool["claims"]]:
                    del locked_pool["wake"][gone]    # released since: nobody to wake
                waiting = [(n, w) for n, w in sorted(locked_pool.get("wake", {}).items()) if n != me["name"] and not w.get("asked")]
                for _, w in waiting:
                    w["asked"] = True
            parts += [WAKE % (n, w.get("why"), w.get("unread") or 0, policy["msg"]["notice"]) for n, w in waiting]
        elif (entry or policy["agents"].get(me["role"], {}).get("rank") == 1) and hub_name:
            parts += [WAKE_VIA % (n, why, unread, hub_name, policy["msg"]["notice"], n) for n, why, unread in ended if unread]
    if msg and ok:
        msg["from"] = pool.resolve(policy, pl, msg["from"]) if msg.get("from") else None
        mine = pool.addressed_to(policy, pl, msg, me)
        hits = pool.receive_checks(policy, root, pl, msg, me)
        note_message(root, policy, pl, msg, me, sid, mine, wrapped=wrapper is not None, soft_hits=hits)
        taken = msg["kind"] == "assign" and msg.get("id") and mine
        if taken:
            with pool.locked(root) as locked_pool:
                locked_pool["owners"][msg["id"]] = me["name"]
                if pool.is_work_name(msg.get("to")):         # its name from now on, on Feishu and in the sidebar
                    locked_pool["names"][msg["id"]] = msg["to"]
                    renamed = pool.called(me) != msg["to"]       # opened for this task, it has the title already
                    me = locked_pool["claims"][me["name"]] = dict(locked_pool["claims"][me["name"]], works_as=msg["to"])
                    if renamed:
                        parts.append(RETITLE % (msg["to"], pool.title_of(root, me)))
        if hits:
            parts.append("In some points this message does not go with the rules (a reminder only, nothing is held back):\n" + "\n".join("- " + h for h in hits))
        first = cross_assigned(root, policy, msg, me) if taken else None
        if first:                                   # 1.1.8: a request from another sequence is taken on first
            parts.append(first)
    frozen = frozen_text(pending, load_pending(root, "returned", "returned_at"))
    if frozen:                                      # every pool session, every turn
        parts.append(frozen)
    sources = list(zip(pool.inboxes(root, policy, me), ("In the inbox", "In the inbox of the role"), (INBOX, INBOX)))
    reminder = pool.reminder_line(policy, me)
    used = pool.units(pool.JOIN.join([p for p in parts if p] + [reminder]))
    more, marks = inbox_text(sources, used, counts_only=opened)
    out = finish(parts + more + [reminder])
    if any(m not in out for m in more):             # an inbox made way for what came before it: nothing of it was shown
        marks = {}
    if ok:
        note_inbox(root, policy, pl, me, sid, marks)
    return out, marks


def main():
    try:
        data = json.load(sys.stdin)
        with open(os.path.join(HERE, "policy.json"), encoding="utf-8") as f:
            policy = json.load(f)
        if data.get("agent_id"):
            return 0
        root = os.path.normpath(os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or os.getcwd())
        parts, marks = pool_prompt(data, policy, root)
        if parts:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                                     "additionalContext": pool.JOIN.join(parts)}}, ensure_ascii=False))
            sys.stdout.flush()
        for path, keys in marks.items():          # only what was shown is marked read
            mark_read(path, keys)
    except Exception as e:  # never block the prompt
        sys.stderr.write("[inbox] the inbox could not be read: %s\n" % e)
    return 0


if __name__ == "__main__":
    sys.exit(main())
