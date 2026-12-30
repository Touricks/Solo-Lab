#!/usr/bin/env python3
"""researcher to-do: something the researcher is to do by hand and that takes no decision.

    todo.py add --text T --why W --done-when D --tried R [--for ID] [--body FILE]
                                              a background document, a work item of the type researcher to-do and a
                                              Feishu task assigned to the researcher, made by this one command;
                                              a line in pool.json first, and a message in the entry's inbox
    todo.py push                              carry on with what a run could not write to Feishu
    todo.py done <n | ID> --note N            it is done, or no longer needed: the work item resolved, the
                                              researcher's words as a comment, the Feishu task ticked
    todo.py reopen <n | ID> --note N          it turned out not done: both open again
    todo.py sync                              the Feishu tasks the researcher ticked: their work items resolved,
                                              whoever asked told

From 1.1.6 the list is in Feishu (ledger_core, researcher to-do): the work item is what the ledger keeps, the Feishu task
is where the researcher sees and ticks it. pool.json keeps a line only until both exist and whoever asked has
heard that it is resolved. No scribe: a state flow has no step to hold anybody against.

Standard library only.
"""
import argparse
import datetime
import json
import os
import re
import sys
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import orgspec  # noqa: E402
import ledger_core as core  # noqa: E402
import pool  # noqa: E402
import project_paths  # noqa: E402
import space  # noqa: E402

RUN = core.RUN
TODO = core.TODO
TICK = orgspec.text("task.todo_tick")                 # ends every Feishu task
ON_FEISHU = ("text", "by", "at", "n", "item", "work_item", "task", "task_link", "doc")     # what a line keeps once Feishu has it


def short(text, n=60):
    text = re.sub(r"\s+", " ", (text or "").strip())
    return text if len(text) <= n else text[:n - 1] + "…"


def background(entry, title=True):
    """The background document of a researcher to-do as Markdown: the template's header and three sections. Without its
    title line it is the document's text: the title is the document's own."""
    say, names = orgspec.text, orgspec.NAMES
    item = "#%s" % entry["item"] if entry.get("item") else say("nothing")
    lines = (["# " + say("title.todo", title=short(entry["text"])), ""] if title else []) + [
        "- " + say("pair", name=names.term("wi_field", "todo.sender"), value=entry["by"] if core.SESSION_NAME.match(entry["by"]) else entry["sender"]),
        "- " + say("pair", name=names.term("wi_field", "todo.source_item"), value=item), "",
        "## " + say("todo.what"), "", entry["text"].strip(), "", "## " + say("todo.why"), "", entry["why"].strip(), "",
        "## " + say("todo.done_when"), "", entry["done_when"].strip(), "", "## " + say("todo.tried"), "", (entry.get("tried") or say("nothing")).strip(), "", say("todo.close"), ""]
    if (entry.get("more") or "").strip():
        lines += ["## " + say("todo.more"), "", entry["more"].strip(), ""]
    return "\n".join(lines)


def ledger(root):
    """(a Ledger that writes, None) or (None, why this project cannot write a researcher to-do yet)."""
    try:
        lg = core.Ledger(root, "apply")
    except (core.LedgerError, orgspec.OrgSpecError, OSError, ValueError) as e:
        return None, "the ledger cannot be read (%s)" % str(e)[:pool.ERROR_SHOWN]
    m = lg.ids.get("meegle") or {}
    if not (m.get("bound_at") and m.get("types")):
        return None, "the Feishu project space of this project is not bound yet"
    missing = core.todo_missing(lg)
    return (None, missing) if missing else (lg, None)


def entry_of(pl, ref):
    """The line of pool.json a number or a work item ID names; None when there is none."""
    ref = str(ref).strip().lstrip("#")
    return next((t for t in pool.open_todos(pl) if str(t["n"]) == ref or ref and str(t.get("work_item") or "") == ref), None)


def save(root, n, **values):
    """Merge values into line n of pool.json (None takes a key out); the line as it is then, or None."""
    with pool.locked(root) as pl:
        hit = next((t for t in pool.open_todos(pl) if t["n"] == n), None)
        if hit is not None:
            for k, v in values.items():
                if v is None:
                    hit.pop(k, None)
                else:
                    hit[k] = v
        return dict(hit) if hit is not None else None


def strike(root, n):
    with pool.locked(root) as pl:
        pl["todos"] = [t for t in pl.get("todos", []) if t.get("n") != n]


def entry_session(policy):
    return policy["agents"][policy["entry_role"]].get("fixed_session") or "PMO-coordinator"


def tell(root, policy, who, text, item=None):
    """Leave a message in a session's inbox; True when it got there. Who asked may be gone from the pool, and
    the researcher's own session, which has no inbox, hears of its own tasks in the conversation."""
    import notify
    if not core.SESSION_NAME.match(who or ""):
        return False
    try:
        target = notify.notify_target(orgspec.OrgSpec(), root, policy, who)
    except SystemExit as e:
        print("Reminder: the message to %s was not delivered (%s); ask the entry to pass it on." % (who, str(e)[:pool.ERROR_SHOWN]))
        return False
    msg = {"id": uuid.uuid4().hex[:12], "ts": pool.stamp(), "from": pool.sender_label(*pool.caller(root, policy)), "read": False, "text": text}
    if item:
        msg["work_item"] = str(item)
    pool.append_inbox(root, target, msg)
    print("A message was left for %s; wake it: %s" % (target, short(text, 50)))
    return True


def carry(root, policy, lg, n, again=False):
    """Write line n to Feishu from where it stands: the background document, the work item, the Feishu task,
    the task's link in the work item. Each step is kept in pool.json as soon as it is done, so a run that stops
    goes on from there (todo.py push) and makes nothing twice. again: a run before this one may have made the document or the work
    item without hearing of it, so they are looked for first: a document of this title that no work item has yet, and the work item
    that has the document. The Feishu task is told by its token. Returns the line."""
    e = save(root, n)
    made = core.todo_documents(lg) if again and not e.get("work_item") else []
    if not e.get("doc"):
        parent, title = lg.nodes[TODO]["node_token"], orgspec.text("title.todo", title=short(e["text"]))
        there = [lg.wiki_url(d["node_token"]) for d in core.child_nodes(lg, core.wiki_space(lg), parent) if d.get("title") == title] if again else []
        url = next((u for u in there if not any(core.same_doc(u, doc) for _, doc in made)), None) or lg.create_doc(parent, title, background(e, title=False))
        e = save(root, n, doc=url)
    if not e.get("work_item"):
        item = next((i for i, doc in made if core.same_doc(doc, e["doc"])), None) or core.todo_create(
            lg, short(e["text"]), e["doc"], e["sender"], e.get("item"))
        e = save(root, n, work_item=item)
        if core.todo_resolved(lg, lg.item(item) or {}):
            raise core.LedgerError("#%s does not read “Unresolved” after it was made: look on the web at the initial state of this type" % item)
    if not e.get("task"):
        text = orgspec.text("task.todo_says", why=e["why"].strip(), done_when=e["done_when"].strip(), doc=e["doc"],
                            item=lg.item_url(TODO, e["work_item"]) or "#%s" % e["work_item"], tick=TICK)
        guid, link, _ = core.task_create(lg, core.todo_mark(lg, e["work_item"]), e["text"].strip(), text, lg.item_url(TODO, e["work_item"]),
                                         "%s #%s" % (lg.spec.term("wi", TODO), e["work_item"]))
        e = save(root, n, task=guid, task_link=link)
    if not e.get("linked"):
        key = lg.field(TODO, "task_link")["field_key"]
        lg.meegle("workitem", "update", "--work-item-id", str(e["work_item"]), "--fields",
                  json.dumps([lg.entry(TODO, "task_link", e["task_link"])], ensure_ascii=False), write=True)
        back = core.plain(((lg.item(e["work_item"]) or {}).get("fields") or {}).get(key))
        if back != e["task_link"]:
            raise core.LedgerError("the field “Feishu task” of #%s reads %s after it was written, which is not the link of the task" % (e["work_item"], back or "empty"))
        e = save(root, n, linked=True)
    with pool.locked(root) as pl:                      # Feishu has it: the line keeps what later commands need
        hit = next((t for t in pool.open_todos(pl) if t["n"] == n), None)
        if hit is not None:
            for k in [k for k in hit if k not in ON_FEISHU + ("linked", "told")]:
                del hit[k]
        e = dict(hit or e)
    return e


def announce(root, policy, n):
    """Tell the entry once: the researcher hears of his tasks from it, not from Feishu."""
    e = save(root, n)
    if not e or e.get("told"):
        return
    where = "work item #%s, Feishu task %s" % (e["work_item"], e.get("task_link") or e.get("task")) if e.get("linked") else "not on Feishu yet; when what is missing is there, run todo.py push"
    said = "Researcher to-do %d: %s (from %s%s). %s. Tell the researcher once, with the background; when they have done it, or say that it need not be done, run %stodo.py done %d --note '<their words>'." % (
        n, short(e["text"], 80), e["by"], ", for #%s" % e["item"] if e.get("item") else "", where, RUN, n)
    pool.append_inbox(root, entry_session(policy), {"id": uuid.uuid4().hex[:12], "ts": pool.stamp(), "from": e["by"], "read": False, "text": said})
    save(root, n, told=True)


# 1.2.0: a caller whose sender no sequence can be told for, and what to do instead
NO_SEQUENCE = {"tombstone": "its claim is released: claim the session again (pool.py claim) and then add it, or ask the entry to add it",
               "pool_unreadable": "the claims table cannot be read: ask the researcher to check it with pool.py show",
               "outside": "run it in a session or a terminal opened in the directory of this project",
               "no_session": "run it as it is, and do not clear the session ID"}


def proposer(root, policy, me, origin):
    """(the sender a researcher to-do gets for whoever runs todo.py add, None), or (None, why it has none). 1.2.0: the field
    holds one of the seven sequences or Researcher. The researcher's own session and a terminal give Researcher; a claimed
    session, one not through yet (a permit, pending) and a process that shares a claimed session's desktop ID give
    the sequence of that role. A released claim, an unreadable claim table, a session of another directory and a
    process whose session ID was cleared give none: the line in pool.json keeps the session, the field has no option
    for it."""
    if me is None and origin == "researcher":
        return core.RESEARCHER, None
    role = (me or {}).get("role")
    if not role and origin in ("permit", "pending", "desk_conflict"):
        pl, _ = pool.load(root)
        sid, desk = os.environ.get(pool.SESSION_ENV) or "", os.environ.get(pool.DESK_ENV) or ""
        held = pool.claim_by_desk(pl, desk) if origin == "desk_conflict" else \
            pool.permit_for(pl, sid, desk) or next(iter(pool.pending_for(pl, sid)), None)
        role = (held or {}).get("role")
    seq = (policy["agents"].get(role) or {}).get("sequence")
    if seq:
        return orgspec.OrgSpec().term("seq", seq), None
    return None, NO_SEQUENCE.get(origin, "ask the researcher to check the claims table with pool.py show")


def asker(lg, line, side):
    """Who hears that a researcher to-do is settled: the session its line in pool.json names, else the coordinator of the sequence its
    sender field names (side); nobody when that is Researcher, who hears of his own in the conversation."""
    if side == core.RESEARCHER:
        return None
    by = (line or {}).get("by")
    return by if core.SESSION_NAME.match(by or "") else core.lead_named(lg, side)


def add(root, policy, text, why, done_when, tried, item=None, body=None):
    lacking = [flag for flag, v in (("--text", text), ("--why", why), ("--done-when", done_when), ("--tried", tried)) if not (v or "").strip()]
    if lacking:
        print("Error: a researcher to-do says four things: --text what they are to do, --why why (what is stuck if it is not done), --done-when when it counts as done, --tried what you tried yourself and what stopped it, or why it is theirs alone (a login, a payment, a word to somebody outside). When you have not tried it, try it first. Missing: %s." % ", ".join(lacking))
        return 1
    more = None
    if body:
        full = next((p for p in (body if os.path.isabs(body) else os.path.join(base, body) for base in dict.fromkeys((os.getcwd(), root)))
                     if os.path.isfile(p)), None)
        if not full:
            print("Error: there is no file %s for --body (looked for in the current directory, then in the project directory)" % body)
            return 1
        with open(full, encoding="utf-8") as f:
            more = f.read()
    me, origin = pool.caller(root, policy)
    by = pool.sender_label(me, origin)
    side, why_not = proposer(root, policy, me, origin)
    if not side:
        print("Error: %s cannot add a researcher to-do: “From” takes a team or the researcher, and nothing here tells which team this is; %s." % (pool.ORIGIN_LABEL.get(origin, "a session that is not claimed"), why_not))
        return 1
    item = str(item).strip().lstrip("#") if item else None
    with pool.locked(root) as pl:
        same = next((t for t in pool.open_todos(pl) if t.get("by") == by and (t.get("text") or "").strip() == text.strip()), None)
        if not same:
            n = max([t["n"] for t in pool.open_todos(pl)] + [int(pl.get("todo_seq") or 0)]) + 1
            pl["todo_seq"] = n
            pl["todos"].append({"n": n, "text": text.strip(), "why": why.strip(), "done_when": done_when.strip(), "tried": tried.strip(), "item": item,
                                "more": more, "by": by, "sender": side, "at": pool.stamp()})
    if same:
        print("This is recorded already (number %d%s) and was not recorded again." % (same["n"], ", work item #%s" % same["work_item"] if same.get("work_item") else ", not on Feishu yet"))
        return 0
    pool.log_event(root, {"event": "todo", "n": n, "by": by, "item": item, "line": text.strip()[:200]})
    seq = (policy["agents"].get((me or {}).get("role")) or {}).get("sequence") or "pmo"
    draft = os.path.join(project_paths.HOME, "packages", "drafts", seq, "%s-researcher-todo-%d.md" % (datetime.date.today().strftime("%Y%m%d"), n))
    os.makedirs(os.path.dirname(os.path.join(root, draft)), exist_ok=True)
    with open(os.path.join(root, draft), "w", encoding="utf-8") as f:
        f.write(background(save(root, n)))
    save(root, n, draft=draft)
    lg, missing = ledger(root)
    failed = missing
    if lg:
        try:
            with core.write_lock(root):
                e = carry(root, policy, lg, n)
        except (core.LedgerError, orgspec.OrgSpecError, OSError) as err:
            failed = str(err).strip().splitlines()[0][:pool.ERROR_SHOWN]
    announce(root, policy, n)
    if failed:
        print("Recorded locally (number %d), and the entry has it; Feishu is not complete yet: %s.\nWhen what is missing is there, run %stodo.py push: it goes on from the step that stopped and makes nothing twice." % (n, failed, RUN))
        return 0
    print("Made the researcher to-do (number %d): work item #%s, Feishu task %s, background document %s.\nThe entry tells the researcher. When they have done it, or you have checked the result yourself, run %stodo.py done %d --note '<their words, or the result you checked>'." % (
        n, e["work_item"], e.get("task_link") or e["task"], e["doc"], RUN, n))
    return 0


def push(root, policy):
    pl, ok = pool.load(root)
    if not ok:
        print("Error: .claude/state/pool.json cannot be read; ask the researcher to deal with it first.")
        return 1
    waiting = [t for t in pool.open_todos(pl) if not t.get("linked")]
    if not waiting:
        print("No researcher to-do is kept only locally: all of them are on Feishu.")
        return 0
    old = [t for t in waiting if pool.stale_todo(t)]
    waiting = [t for t in waiting if not pool.stale_todo(t)]
    for t in old:                                      # a line of before 1.1.6 is not turned into a task: what it lacks nobody here knows
        print("Number %d was recorded before 1.1.6 (%s, from %s), without “Why” and “Done when”, and cannot go on Feishu. If it is still to be done, record it again with %stodo.py add, "
              "then strike it out with %stodo.py done %d --note 'recorded again'; if it need not be done any more, just strike it out." % (t["n"], short(t.get("text"), 40), t.get("by"), RUN, RUN, t["n"]))
    if not waiting:
        return 1
    lg, missing = ledger(root)
    if not lg:
        print("They cannot go on Feishu yet, and %d stay local: %s." % (len(waiting), missing))
        return 1
    code = 1 if old else 0
    for t in waiting:
        try:
            with core.write_lock(root):
                e = carry(root, policy, lg, t["n"], again=True)
            announce(root, policy, t["n"])
            print("Number %d is on Feishu now: work item #%s, Feishu task %s." % (t["n"], e["work_item"], e.get("task_link") or e["task"]))
        except (core.LedgerError, orgspec.OrgSpecError, OSError) as err:
            print("Number %d is not on Feishu yet: %s" % (t["n"], str(err).strip().splitlines()[0][:pool.ERROR_SHOWN]))
            code = 1
    return code


def may(root, policy, proposer, side=None):
    """(None, who runs it) when the session may say a researcher to-do is done or not: the entry, whoever asked for it,
    and the researcher's own session. Else (why not, who). Whoever asked is the session its line in pool.json names
    (proposer); once that line is gone (side: its sender, a sequence), every session of the sequence: the one that
    asked is told to check and reopen it, and nothing else says which session that was."""
    me, origin = pool.caller(root, policy)
    by = pool.sender_label(me, origin)
    if me is None:
        if origin in (None, "researcher"):
            return None, by
        then = {"outside": pool.RESEARCHER_HERE, "no_session": NO_SEQUENCE["no_session"]}.get(origin, "claim the session first (pool.py claim)")
        return "%s cannot change the state of a researcher to-do: %s" % (pool.ORIGIN_LABEL.get(origin, "a session that is not claimed"), then), by
    seq = (policy["agents"].get(me.get("role")) or {}).get("sequence")
    if me.get("role") == policy.get("entry_role") or core.same_session(me.get("name"), proposer or "") or \
            side and seq and orgspec.OrgSpec().term("seq", seq) == side:
        return None, by
    return "%s cannot change the state of this researcher to-do: only the entry, the one that raised it%s and the researcher's own session do that. When you hear the researcher say that it is done, tell the entry" % (
        me.get("name"), " (a session of %s)" % side if side else " (%s)" % proposer if proposer else ""), by


def found(root, ref):
    """(the line of pool.json or None, the work item ID or None) a number or a work item ID names."""
    pl, _ = pool.load(root)
    e = entry_of(pl or {}, ref)
    ref = str(ref).strip().lstrip("#")
    return e, (e or {}).get("work_item") or (ref if re.fullmatch(r"\d{6,}", ref) else None)


def settle(root, policy, ref, note, resolve):
    """todo.py done and todo.py reopen."""
    note = (note or "").strip()
    if not note:
        print("Error: --note is required: %s" % ("the researcher's words, or the result you checked; when it need not be done any more, write “not needed: <reason>”" if resolve else "what is missing"))
        return 1
    lg, missing = ledger(root)
    e, item = found(root, ref)
    if not e and not item:
        print("Error: there is no researcher to-do number %s; give its number (pool.py show and ledger.py query queue list them) or its work item ID." % ref)
        return 1
    if not item:                                       # never reached Feishu: the line is all there is
        no, by = may(root, policy, e.get("by"))
        if no:
            print("Error: %s." % no)
            return 1
        if not resolve:
            print("Number %d is not on Feishu yet, and it is open already: when what is missing is there, run %stodo.py push." % (e["n"], RUN))
            return 0
        strike(root, e["n"])
        pool.log_event(root, {"event": "todo_done", "n": e["n"], "by": by, "line": note[:200]})
        print("Number %d is struck out (it was not on Feishu yet): %s." % (e["n"], short(e["text"])))
        if by != e.get("by"):
            tell(root, policy, e.get("by"), "The researcher to-do you raised, “%s”, is settled: %s" % (short(e["text"], 40), note))
        return 0
    if not lg:
        print("Error: Feishu cannot be written now (%s)." % missing)
        return 1
    try:
        it = lg.item(item)
        if it is None or it.get("type") != TODO:
            print("Error: #%s is not a researcher to-do%s." % (item, ", it is a %s" % lg.spec.term("wi", it["type"]) if it and it.get("type") else ""))
            return 1
        side = lg.text_of(it, "sender")
        proposer = asker(lg, e, side)
        no, by = may(root, policy, proposer, None if e or side == core.RESEARCHER else side)
        if no:
            print("Error: %s." % no)
            return 1
        was = core.todo_resolved(lg, it)
        if not resolve and not was:                    # open already: nothing to say, nothing to move
            print("The researcher to-do #%s is open already; nothing was changed." % item)
            return 0
        guid = (e or {}).get("task") or core.task_guid(lg.text_of(it, "task_link"))
        said = [bool(resolve), note]
        with core.write_lock(root):
            # the words that settle it, once: not again in a second run, nor in the run that finishes one that stopped
            if (was != resolve or e) and (e or {}).get("said") != said:
                words = orgspec.text("comment.todo_done" if resolve else "comment.todo_reopened", tag=lg.tag, note=note)
                if (e or {}).get("unheard") != said or not any(words in left for left in lg.comments(item)):
                    try:
                        lg.meegle("comment", "add", "--work-item-id", str(item), "--content", words, write=True)
                    except core.WriteMaybeDone:
                        if e:
                            save(root, e["n"], unheard=said)
                        raise
                if e:
                    save(root, e["n"], said=said, unheard=None)
            core.todo_move(lg, item, resolve)
            if guid:
                core.task_set(lg, guid, resolve)
                if (core.task_done_at(core.task_of(lg, guid)) is not None) != resolve:
                    raise core.LedgerError("the Feishu task %s does not read as it was just marked" % guid)
    except (core.LedgerError, orgspec.OrgSpecError, OSError) as err:
        print("Error: %s\nPut it right, then run the same command again: the side that is changed already is not changed again." % str(err).strip())
        return 1
    name = it.get("name") or (e or {}).get("text") or ""
    pool.log_event(root, {"event": "todo_done" if resolve else "todo_reopen", "n": (e or {}).get("n"), "item": item, "by": by, "line": note[:200]})
    if resolve:
        if e:
            strike(root, e["n"])
        print("The researcher to-do #%s %s: the work item is “%s”%s%s." % (
            item, "is settled" if not was else "was settled already", lg.state(TODO, "resolved"), ", the Feishu task is marked as done" if guid else ", it has no Feishu task",
            ", and their words are recorded as a comment" if was != resolve or e else ""))
        if proposer and by != proposer and (not was or e):
            tell(root, policy, proposer, "The researcher to-do you raised, #%s “%s”, is settled: %s. Check it against “Done when”; if it was not achieved, run %stodo.py reopen %s --note '<what is missing>'." % (
                item, short(name, 40), note, RUN, item), item)
        return 0
    with pool.locked(root) as pl:                      # open again: a line again, so that whoever asked hears when it is done
        for t in pool.open_todos(pl):
            if str(t.get("work_item") or "") == str(item):
                t.pop("said", None)
        if not entry_of(pl, item):
            n = max([t["n"] for t in pool.open_todos(pl)] + [int(pl.get("todo_seq") or 0)]) + 1
            pl["todo_seq"] = n
            pl["todos"].append({"n": n, "text": name, "by": proposer or side or by, "at": pool.stamp(), "work_item": str(item), "task": guid,
                                "task_link": lg.text_of(it, "task_link"), "linked": True, "told": True})
    print("The researcher to-do #%s is open again: the work item is back to “Unresolved”%s." % (item, ", and the Feishu task is open again, so the researcher sees it in the list" if guid else ""))
    tell(root, policy, entry_session(policy), "The researcher to-do #%s “%s” is open again: %s. Tell the researcher once more." % (item, short(name, 40), note), item)
    return 0


def sync(root, policy):
    """The Feishu tasks the researcher ticked since: each one's work item resolved, whoever asked told. A task is
    taken for a work item's only when the two name each other: the work item's Feishu task field holds the task, and
    the task carries the work item's mark. A work item resolved some other way has its task ticked, and whoever
    asked hears of it here too. Whether the thing was really done is for whoever asked to check."""
    me, _ = pool.caller(root, policy)
    if me is not None and me.get("role") != policy.get("entry_role"):
        print("Error: the entry runs the sync (the researcher's own session can too). When something you raised has a result, a message comes to your inbox.")
        return 1
    no, _ = may(root, policy, None)                    # with no claim: the researcher's own session alone
    if no:
        print("Error: %s." % no)
        return 1
    lg, missing = ledger(root)
    if not lg:
        print("Error: the sync cannot run now (%s)." % missing)
        return 1
    done, odd, failed = [], [], None
    pl, _ = pool.load(root)
    lines = {str(t.get("work_item")): t for t in pool.open_todos(pl or {}) if t.get("work_item")}
    try:
        ticked = core.tasks_ticked(lg)
        waiting = core.todo_rows(lg)
        with core.write_lock(root):
            for row in waiting:
                guid = core.task_guid(row.get("task"))
                if not guid or guid not in ticked:
                    continue
                if core.task_of(lg, guid).get("extra") != core.todo_mark(lg, row["id"]):
                    odd.append("#%s “%s”: the task that its field “Feishu task” points to (%s) was not made for it; not updated" % (row["id"], short(row["name"], 30), guid))
                    continue
                lg.meegle("comment", "add", "--work-item-id", row["id"], "--content",
                          orgspec.text("comment.todo_ticked", tag=lg.tag, at=ticked[guid]), write=True)
                core.todo_move(lg, row["id"], True)
                done.append((row["id"], row["name"], row.get("by"), "done in the Feishu task at %s" % ticked[guid]))   # by: its sender
            for item, line in lines.items():           # resolved some other way (on the web page): the task follows
                if item in {r["id"] for r in waiting}:
                    continue
                it = lg.item(item)
                if it is None or not core.todo_resolved(lg, it):
                    continue
                guid = line.get("task") or core.task_guid(lg.text_of(it, "task_link"))
                if guid and guid not in ticked:
                    core.task_set(lg, guid, True)
                done.append((item, it.get("name"), lg.text_of(it, "sender"), "the work item was set to resolved elsewhere"))
    except (core.LedgerError, orgspec.OrgSpecError, OSError) as err:
        failed = str(err).strip()
    said = []
    for item, name, side, how in done:                 # what was resolved is resolved, whatever stopped the rest
        line = lines.get(str(item))
        if line:
            strike(root, line["n"])
        who = asker(lg, line, side)
        if who:
            tell(root, policy, who, "The researcher to-do you raised, #%s “%s”, is settled (%s). Check it against “Done when”; if it was not achieved, run %stodo.py reopen %s --note '<what is missing>'." % (
                item, short(name, 40), how, RUN, item), item)
        said.append((item, name, (line or {}).get("by") or side, how))
    if failed:
        print("Error: %s\nThe %d that are updated already are not affected; put it right, then run todo.py sync again." % (failed, len(done)))
    if done:
        print("Sync: %d researcher to-dos updated; report them to the researcher:" % len(done))
        for item, name, by, how in said:
            print("- #%s %s (%s%s)" % (item, short(name), how, ", from %s" % by if by else ""))
    else:
        print("Sync: nothing to update; everything the researcher ticked in the Feishu tasks is recorded already.")
    for line in odd:
        print("Does not match: " + line)
    return 1 if failed else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Researcher to-dos: what the researcher has to do themselves and need not decide", allow_abbrev=False)
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("add")
    p.add_argument("--text", help="what the researcher is to do")
    p.add_argument("--why", help="why")
    p.add_argument("--done-when", help="when it counts as done")
    p.add_argument("--tried", help="what the session tried itself and what stopped it, or why it is the researcher's alone")
    p.add_argument("--for", dest="item", metavar="ID", help="the ID of the work item it belongs to")
    p.add_argument("--body", metavar="FILE", help="a local file with more background")
    sub.add_parser("push")
    for name in ("done", "reopen"):
        p = sub.add_parser(name)
        p.add_argument("ref", nargs="?", help="its number, or its work item ID")
        p.add_argument("--note", help="the researcher's words, or the result you checked")
    sub.add_parser("sync")
    args = ap.parse_args(argv)
    if not args.cmd:
        ap.print_help()
        return 2
    root = core.project_root()
    ids = core.load_json(os.path.join(root, project_paths.HOME, "feishu", "ids.json"), {}) or {}
    if space.old_binding(ids, orgspec.Contract(orgspec.OrgSpec())):    # of 1.2.x or earlier: before pool.json has a line and the entry is told
        print("Error: %s" % space.OLD_PROJECT)
        return 1
    policy = pool.need_pool(root)
    if args.cmd == "add":
        return add(root, policy, args.text, args.why, args.done_when, args.tried, args.item, args.body)
    if args.cmd == "push":
        return push(root, policy)
    if args.cmd == "sync":
        return sync(root, policy)
    if args.ref is None:
        print("Error: todo.py %s takes a number or a work item ID; ledger.py query queue lists them" % args.cmd)
        return 1
    return settle(root, policy, args.ref, args.note, args.cmd == "done")


if __name__ == "__main__":
    sys.exit(main())
