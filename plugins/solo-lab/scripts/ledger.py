#!/usr/bin/env python3
"""Read the task ledger (Feishu Project). For every session; nothing here writes.

    ledger.py get <ID> [--raw]              type, state, flow, name and the fields that have a value; of a project task
                                            also what the researcher approved, and when
    ledger.py next <ID>                     the step the item is at: its acceptor, what is still to fill in
    ledger.py query <name> [--sequence s]   queue | verifying | open | cross | tasks | recent | task:<ID>;
                                            queue: the decisions waiting on the researcher, each with its stage
                                            (To decide, or To carry out while the researcher, its executor, has still to
                                            carry it out; last those sent back, which wait for their
                                            authors) and urgency, with the main document, reply-by date, executor
                                            and what the researcher has to do kept in the registration receipt;
                                            open and cross, and task:<ID>, the requests and decisions still open
                                            under a project task, with how long ago each was registered, the oldest first;
                                            tasks with the acceptor of the step each task is at
    ledger.py took <type>                   the last ten items of a type (project_task, same_seq, cross_request, decision) that
                                            ended, each from its registration to its end, and the shortest, median
                                            and longest of them: what a session looks at before it writes a deadline
    ledger.py mql <name> [--sequence s]     print the MQL only
    ledger.py status <ID>                   print the Status block section of the main document; of a project task also what the
                                            sessions decided within their authority in its requests
    ledger.py settled [--task ID] [--sequence s] [--keyword w] [--all]
    ledger.py settled --rules [--task ID] [--keyword w] [--cards R3,P1]     the rules the researcher set, with their reasons (1.3.9)
                      [--cards ID,ID] [--into <draft>.json]
                                            what is settled: the decisions that count or were superseded, by their
                                            Decision status, and the project tasks that have a conclusion, a line
                                            each; with --cards, a card for each ID named, from the fields of the
                                            work items; with --into, the cards named and the range go into the data
                                            file of a decision, cites and cites_from, from which `docs.py upload`
                                            writes the section Already settled (a local file: nothing is written to
                                            the space)

Package documents are written with docs.py, work items with workitem.py; what the three share is in
ledger_core.py.
"""
import datetime
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import orgspec  # noqa: E402
import pool  # noqa: E402
import ledger_core as core  # noqa: E402
import item_data  # noqa: E402
import project_paths  # noqa: E402
import lessons  # noqa: E402
import rulebook  # noqa: E402

def step_lines(lg, wid, it, node, nodes, item_id="<task ID>"):
    """What `next` shows for the node an item is at. 1.1.8: a step of a project task that still lacks a link
    field says the two ways such a field is filled, the document its coordinator wrote and the delivery of what it handed
    down, and names the section of the role file that has the rest: the role text no longer carries them."""
    label, _ = core.responsible(lg, wid, it, node)
    lines = ["  This step: %s (%s), acceptor: %s" % (node["name"], node["key"], label)]
    links, stand_ins = [], core.stand_ins(lg, wid, it, nodes, node)
    for r in node["required"]:
        filled = r["field_key"] not in stand_ins and (core.plain(it["fields"].get(r["field_key"])) is not None or r.get("value") not in (None, "", []))
        lines.append("    %s %s (%s)" % ("filled" if filled else "to fill", r.get("name") or r["field_key"], lg.identifier(wid, r["field_key"])))
        if not filled and r.get("field_type") == "link":
            links.append(r)
    links = links if wid == lg.contract.main_line() else []
    given = [ref for ref in (lg.identifier(wid, r["field_key"]) for r in links) if core.given_keys(lg, ref, it)]     # 1.3.0: these have one way alone
    links = [r for r in links if lg.identifier(wid, r["field_key"]) not in given]
    if links:
        field = lg.identifier(wid, links[0]["field_key"]) if len(links) == 1 else "<field>"
        lines.append("    There are two ways to fill the link fields (%s). What you wrote yourself: run %sdocs.py attach %s %s <local file> --apply to upload it, "
                     "and write %s=@<local file> in the registration request. What you had somebody do: take the link of their delivery; it is in the field “Delivery doc” of that same-team request. "
                     "Before you do it, read the section “%s” of your role file." % (", ".join(r.get("name") or r["field_key"] for r in links), core.RUN, item_id, field, field, core.pool.STEP))
    for ref in given:
        lines.append("    %s takes only a document that went up with %s, no link of a delivery.%s" % (
            lg.spec.field_name(ref), core.attach_command(lg, item_id, it, ref), "" if links else " Read the section “%s” of your role file first." % core.pool.STEP))
    if not node["required"]:
        lines.append("    no required fields")
    for slot, _ in core.sign_slots(lg, wid, node):
        lines.append("    The confirmation of the decision by which the researcher signs fills “%s”: no --set" % lg.spec.field_name(slot))
    after = [n["name"] for n in nodes if n["key"] in node["next"]]
    lines.append("  Next step: %s" % (", ".join(after) if after else "none, this is the last one"))
    return lines


NO_PACKAGES = "No request package goes from one step to the next. Help from outside the task is asked for with one, as ever."


def general_lines(lg, wid, it, node, nodes, item_id):
    """(what the step of a general task takes besides its form, the command that confirms it, ready to run) (1.3.0). A step that the one-pager leaves
    out takes nothing: the command with the ID alone goes past it."""
    place, held = core.relay_step(lg, wid, nodes, node), core.settled_of(lg, it)
    why = (held.get("skips") or {}).get(place)
    command, by = "%sworkitem.py confirm %s" % (core.RUN, item_id), core.lead_session(lg, wid, it, node) or "<session>"
    if why:
        return ["    The one-pager leaves this step out: %s. Nothing is done for it" % why], command + " --apply"
    sets = "".join(" --set %s=@<file>" % ref for ref, r in ((lg.identifier(wid, r["field_key"]), r) for r in node["required"])
                   if core.plain(it["fields"].get(r["field_key"])) is None or r["field_key"] in core.stand_ins(lg, wid, it, nodes, node))
    lines, more = [], ""
    if place == "interview":
        lines, more = ["What is wanted is settled with the researcher and written into the one-pager. The step ends with what they said when they agreed"], " --note '<what the researcher said>'"
    elif place == "idea":
        data = core.receipt_of(lg, item_id).get("data") or {}
        lacks = [key for key in item_data.DECIDED_LATER if data.get(key) is None]
        lines = ["Still to be decided, in the .json of the one-pager: %s. Then %sdocs.py revise %s <draft>.md --note '<what changed>' --apply puts the next version up" % (
            ", ".join(lacks), core.RUN, item_id)] if lacks else ["The one-pager says who makes, reviews and publishes, which steps are left out and which code repository it is"]
    elif place == "spec":
        try:
            approved = core.approval(lg, it, "code_spec", any_state=True)
        except core.LedgerError as e:
            lines = ["What the researcher approved cannot be told: %s" % e]
        else:
            if approved and not approved["withdrawn"]:
                lines = ["The researcher approved it on %s %s" % (approved["at"], core.approved_in(approved))]
            else:
                lines = [("The researcher took their approval back on %s" % approved["withdrawn"] if approved else "The researcher has not approved it yet") + (
                    ". The step waits for that: a decision asks for it, with \"source_task\": %s and \"signs\": [\"code_spec\"] in its .json" % item_id)]
    elif place in ("plan", "review"):
        try:
            data = core.task_data(lg, it)
            lines = core.start_lacks(lg, item_id, data) if place == "plan" else core.awaited(lg, item_id, data)
        except core.LedgerError as e:
            lines = [str(e)]
    return ["    " + line for line in lines], command + " --by %s%s%s --apply" % (by, sets, more)


def fast_forward(lg, wid, it, node, nodes, item_id):
    """(the forward command for the scribe line, what it passes and where it stops), while a project task is between the step it went back to and the one that is done again,
    and there is something to pass; else None. Counted as forward counts it (core.went_back)."""
    if wid != lg.contract.main_line():
        return None
    try:
        back = core.went_back(lg, wid, it, nodes)
    except core.LedgerError:                               # what somebody wrote into the data: forward stops at it, and says so
        return None
    if not back or not back["point"] or not (back["kept"] or back["sign"]):
        return None
    at = nodes.index(node)
    if not nodes.index(back["target"]) <= at < nodes.index(back["point"]) or core.relay_step(lg, wid, nodes, node) == "interview":
        return None                                        # Interview ends with the researcher's words, which forward has no place for
    kept = ["“%s”" % n["name"] for n in back["kept"] if nodes.index(n) >= at]
    parts = (["keeps " + ", ".join(kept)] if kept else []) + (
        ["passes “%s” while nothing that was signed has changed" % back["sign"]["name"]] if back["sign"] and nodes.index(back["sign"]) >= at else [])
    return "forward %s --by <session>" % item_id, "    The fast-forward %s" % "; ".join([*parts, "stops at “%s”" % back["point"]["name"]])


def next_step(lg, item_id):
    """`ledger.py next`: where an item is and what its step still needs. Reads only."""
    it, wid = core.typed_item(lg, item_id)
    if it is None:
        return None
    if lg.contract.state_flow(wid) is not None:         # 1.1.6: researcher to-do has no step and nobody to ask for one
        done = core.todo_resolved(lg, it)
        return "#%s  %s  %s  %s\n  %s" % (item_id, lg.spec.term("wi", wid), it["state"], it["name"], (
            "settled already. If it was not achieved, the one that raised it runs %stodo.py reopen %s --note '<what is missing>'." % (core.RUN, item_id) if done else
            "waits for the researcher to do it, and has no nodes. When they have done it, or say that it need not be done, the entry or the one that raised it runs %stodo.py done %s --note '<their words, or the result you checked>'; "
            "when they ticked the Feishu task, the entry runs %stodo.py sync." % (core.RUN, item_id, core.RUN)))
    nodes = lg.flow_nodes(item_id)
    lines = ["#%s  %s%s  %s  %s" % (item_id, lg.spec.term("wi", wid), "·" + it["flow"] if it.get("flow") and len(lg.space_type(wid).get("flows") or {}) > 1 else "",
                                  it["state"], it["name"])]
    doing = [n for n in nodes if n["status"] == "doing"]
    if not doing:
        lines.append("  The flow has come to its end." if all(n["status"] == "finished" for n in nodes) else "  No node is in progress: the work item may have been terminated.")
    for node in doing:
        lines += step_lines(lg, wid, it, node, nodes, item_id)
        general, ahead = core.relay_step(lg, wid, nodes, node), fast_forward(lg, wid, it, node, nodes, item_id)
        said, ready = general_lines(lg, wid, it, node, nodes, item_id) if general and not core.is_last(node) else ([], None)
        lines[-1:-1] = said                                # above the step that comes next
        standing = wid == lg.contract.main_line() and nodes.index(node) == len(nodes) - 2 and not (general and general in (core.settled_of(lg, it).get("skips") or {}))
        if standing:
            lines[-1:-1] = ["    Which standing documents were updated goes with the request: --standing %s, those that were, or --no-standing '<why none was>'" % ",".join(
                lg.spec.rules["docs_tree"]["standing"])]
        if ready and not ahead:
            lines.append("  For the scribe: %s" % (ready.replace(" --apply", " --standing <key>,<key> --apply") if standing else ready))
        else:
            cmd = "archive %s" % item_id if core.is_last(node) else ahead[0] if ahead else "confirm %s --by %s" % (item_id, "<session name>" + " --standing <key>,<key>" * standing)
            if wid == "decision" and not core.is_last(node):
                cmd = "confirm %s --by researcher --set decided_text='<their words>'" % item_id
            lines += ["  The scribe moves it on: %sworkitem.py %s --apply" % (core.RUN, cmd), *(ahead[1:] if ahead else ())]
        if general:
            lines += ["  " + core.page_first(node), "  %s: %s" % (lg.spec.term("data", "sheet.general"), lg.doc_url(item_id, it)), "  " + NO_PACKAGES]
    return "\n".join(lines)
SHOWN = (*((key, orgspec.NAMES.term("data", name)) for key, name in (("urgency", "urgency"), ("due", "wanted_by"), ("executor", "executor"),
                                                                         ("researcher_action", "researcher_action"))), ("doc", orgspec.NAMES.field_name("main_doc")))
# A decision goes through three stages (the researcher, 2026-11-16): To decide; To carry out (the scribe confirms Decide as soon as the researcher decides and tells
# the executor, so every session knows the choice); archive, which means it was carried out. Its
# executor carries it out: the researcher, or a session, which asks the scribe to archive it as soon as it is
# done. query queue shows the stage in place of the state: every decision To decide, and a decided one only
# while the researcher has still to carry it out. 1.2.0 (D1): no decision expires; the queue lists those that jump
# it (jumping the queue) first, then the rest by when they were registered, the oldest first.
STAGES = {slot: orgspec.NAMES.term("state", slot) for slot in ("pending", "decided")}


def acceptor(lg, wid, item_id):
    """The acceptor of the step an item is at, in the words `next` uses; None when no step is in progress. Every session
    shares the researcher's Feishu account, so the people on a node do not say which sequence it is (1.2.0). The item
    itself is read only for a role that a field of it (a general task's From) or its roster names: a call each for the other tasks."""
    try:
        doing = [n for n in lg.flow_nodes(item_id) or [] if n["status"] == "doing"]
        if not doing:
            return None
        named = lg.contract.role(core.role_slot(lg, wid, doing[0]))["who"] in ("field", "roster")
        it = lg.item(item_id) if named else None
        return core.responsible(lg, wid, it, doing[0])[0]
    except core.LedgerError:
        return None


def shown_fields(lg, name, rows):
    """Rows of a named query with their extra cells: open, cross and task:<ID> the day each was registered; tasks the acceptor;
    queue what the registration receipt kept: urgency, the main document's link, a decision's reply-by date, its executor, what the researcher has to do (none when the receipt says null) and its stage (STAGES); nothing of one
    that was not registered here. A decided one that a session carries out is left out of queue. The space gives
    the rows the oldest first (core.OLDEST_FIRST); those that jump the queue are put first and those that wait for their
    authors (core.sent_back) last, the order kept within."""
    if name in core.AGED or name.startswith("task:"):   # 1.3.0: how long it has been open; no request has a deadline
        for r in rows:
            made, at = day_of(r.pop("start_time", None)), aware(pool.parse_time(core.receipt_of(lg, r.get("work_item_id")).get("registered_at")))
            day = at.astimezone().date() if at else made    # the space shows the day it was in China; the receipt has the time
            if day:
                r["registered"] = day.isoformat()
        return sorted(rows, key=lambda r: r.get("registered", ""))      # of the three types under a task, one after the other
    if name == "tasks":                                 # 1.2.0: who signs off the step each task is at
        for r in rows:
            who = acceptor(lg, core.QUERIES[name][0], r.get("work_item_id"))
            if who:
                r["acceptor"] = who
        return rows
    if name != "queue":
        return rows
    decided = lg.state("decision", "decided")
    out, revised = [], []
    for r in rows:
        rec = core.decision_receipt(lg, r.get("work_item_id"))
        for key in ("urgency", "due", "doc"):
            if rec.get(key):
                r[key] = rec[key]
        who = rec.get("executor")
        if r.get("work_item_status") == decided and (who != core.RESEARCHER or (rec.get("script") or {}).get("dropped")):       # dropped: nobody carries it out
            continue
        r["stage"] = STAGES["decided" if r.get("work_item_status") == decided else "pending"]
        back = core.sent_back(rec) and r.get("work_item_status") != decided
        if back:
            r["stage"] += ", waits for the next version by %s" % rec["sender"]
        if rec.get("version"):                             # a revision is not pushed: the list shows its number
            r["version"] = rec["version"]
        if who:
            r["executor"] = who
        if "researcher_action" in rec:
            r["researcher_action"] = rec["researcher_action"] or orgspec.NOTHING
        (revised if back else out).append(r)
    in_turn = lambda r: r.get("urgency") != core.URGENT                     # noqa: E731
    return sorted(out, key=in_turn) + sorted(revised, key=in_turn)                      # stable: the oldest first within


def brief_lines(lg, pending=False):
    """One line for each quick decision this project uploaded, the oldest first: what the researcher is asked, who wrote
    it, since when, its link; a decided one with the first line of his answer and whether it was promoted to a
    work item. They are read from the upload receipts (.solo-lab/packages/sent/brief-*.json): a quick decision is no work item
    and the space knows nothing of it. pending keeps the ones he has not decided."""
    out = []
    for rec in core.brief_receipts(lg):
        decided = rec.get("status") == "decided"
        if pending and decided:
            continue
        head = "%s  %s  %s (%s)" % ("decided" if decided else "to decide", rec.get("day") or "", rec.get("heading") or rec.get("title") or "", rec.get("by") or "?")
        if decided:
            item = (core.find_receipt(lg, os.path.join(lg.root, rec["package"])) or {}).get("work_item_id") if rec.get("package") else None
            up = "promoted to decision #%s" % item if item else "to be promoted, and the decision package %s is not registered yet" % rec["package"] if rec.get("package") else \
                "to be promoted, and there is no decision package yet" if rec.get("promote") else "not promoted"
            head += "  Decided (%s): %s  %s" % ((rec.get("decided_at") or "")[:10], rec.get("gist") or "", up)
        else:
            head += "  its author %s" % ("advises to promote it" if rec.get("suggested") else "advises not to promote it")
        out.append("%s  %s" % (head, rec.get("doc")))
    return out


def todo_lines(lg):
    """(the researcher to-dos that wait for the researcher, those he ticked in Feishu whose work item does not say so
    yet), as lines. Reads only: the ticked ones are resolved by `todo.py sync`, which the entry runs."""
    if lg.mode == "offline" or core.TODO not in lg.types or not (lg.field_keys.get(core.TODO) or {}).get("task_link"):
        return [], []
    rows = core.todo_rows(lg)
    ticked = core.tasks_ticked(lg) if rows else {}
    waiting, done = [], []
    for r in rows:
        line = "#%s  %s (from %s%s)" % (r["id"], r["name"], r.get("by") or "?", ", for #%s" % r["source"] if r.get("source") else "")
        guid = core.task_guid(r.get("task"))
        if guid in ticked:
            done.append("%s  done at %s" % (line, ticked[guid]))
        else:
            waiting.append("%s  when it is done, run: %stodo.py done %s --note '<their words>'" % (line, core.RUN, r["id"]))
    return waiting, done


def print_todos(lg, alone=False):
    waiting, ticked = todo_lines(lg)
    if waiting:
        print("%sResearcher to-dos that wait for the researcher (they are no decisions; in a talk with the researcher they come after the decisions, with the link of the Feishu task):\n%s" % ("" if alone else "\n", "\n".join(waiting)))
    if ticked:
        print("\nTicked, and waiting for the sync (the researcher marked them done in Feishu tasks, and the Feishu project does not have it yet): the entry runs %stodo.py sync.\n%s" % (core.RUN, "\n".join(ticked)))
    if alone:
        print("%d to do%s." % (len(waiting), ", %d ticked and waiting for the sync" % len(ticked) if ticked else ""))
    return waiting, ticked


def query(lg, name, sequence=None, as_json=False):
    if name == "briefs":                               # no work items: the quick decisions, decided or not
        lines = brief_lines(lg)
        print("\n".join(lines + ["%d quick decisions, %d to decide." % (len(lines), len(brief_lines(lg, pending=True)))]))
        return lines
    if name == "todo":                                 # 1.1.6: what the researcher is to do by hand
        waiting, ticked = print_todos(lg, alone=True)
        return waiting + ticked
    rows = []
    for mql in core.mql_text(lg, name, sequence):
        rows += core.query_all(lg, mql)
    rows = shown_fields(lg, name, rows)
    if as_json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    else:
        for r in rows:
            extra = "  version: %s" % r["version"] if r.get("version") else ""
            extra += "".join("  %s: %s" % (label, core.one_line(r[key] if isinstance(r[key], str) else core.plain(r[key])))
                             for key, label in SHOWN if r.get(key) not in (None, "", [], {}))    # an item a line, whatever a text field holds
            if r.get("registered"):
                days = (datetime.date.today() - datetime.date.fromisoformat(r["registered"])).days
                extra += "  registered %s" % ("today" if days < 1 else "%d day%s ago" % (days, "s" * (days > 1)))
            print("#%s  %s%s  %s%s" % (r.get("work_item_id"), r.get("stage") or r.get("work_item_status", ""),
                                       "  acceptor: %s" % r["acceptor"] if r.get("acceptor") else "", r.get("name", ""), extra))
        if lg.mode != "offline":
            print("%d in all." % len(rows))
        waiting = brief_lines(lg, pending=True) if name == "queue" else []
        if waiting:                                    # 1.1.2: what waits for the researcher without being a work item
            print("\nQuick decisions to decide (they are no work items and not in the decision queue; in a talk with the researcher they come after the decisions):\n" + "\n".join(waiting))
        if name == "queue":                            # 1.1.6: and what he is to do by hand
            print_todos(lg)
            waiting = lessons.pending_lines(lg.root)
            if waiting:                                # 1.1.9: the lessons library candidates waiting for his approval, from the local copy
                print("\nLesson candidates to approve (they are no work items; one goes into the lessons library only when the researcher clearly says “approve”, and in a talk with the researcher they come last):\n" + "\n".join(waiting))
    return rows


def day_of(value):
    """The day a date field holds: the space gives it in milliseconds, or as text. Read in this machine's time zone:
    the scripts write UTC noon, the web page the midnight of the account's zone, which is the researcher's."""
    text = str(value or "").strip()
    if text.isdigit():
        return datetime.datetime.fromtimestamp(int(text) / 1000).date()
    m = re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})", text)
    try:
        return datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None
    except ValueError:
        return None


# 1.1.9, problem 40: a deadline is written from what the project's items of the kind took, not from a figure in an
# example (the researcher, 2026-11-30: guide the model, do not fix what it expects). `took` lists facts and works
# nothing out: the ten items of a type that ended last, each from its registration (the receipt's registered_at)
# to the last node finished in the space, a decision to the time the researcher decided (decided_at). Which ten
# ended last goes by updated_at, the time the space last changed an item, and the space sorts by it: a query shows
# only the day of it, and work item IDs do not grow with time (template space, 2026-12-18).
TOOK = {"project_task": ("archived",), "same_seq": ("accepted", "archived"), "cross_request": ("accepted", "archived"),
        "decision": ("decided", "archived")}
TOOK_SHOWN = 10


def took_type(lg, kind):
    names = {lg.spec.term("wi", wid): wid for wid in TOOK}
    wid = names.get(kind) or (kind if kind in TOOK else None)
    if not wid:
        raise core.LedgerError("There is no type “%s”; write one of %s" % (kind, ", ".join(TOOK)))
    return wid


def ended_at(lg, wid, item_id, rec):
    """When an item ended: a decision when the researcher decided, a node flow when its last node was finished. None
    for a decision its registration decided (1.2.0): nobody took any time over it."""
    if wid == "decision":
        return None if rec.get("decided_by") == core.AT_REGISTRATION else aware(pool.parse_time(core.decision_facts(lg.spec, rec).get("decided_at")))
    try:
        nodes = lg.flow_nodes(item_id) or []
    except core.LedgerError:
        return None
    done = [int(n["finished_at"]) for n in nodes if n.get("status") == "finished" and str(n.get("finished_at") or "").isdigit()]
    return datetime.datetime.fromtimestamp(max(done) / 1000).astimezone() if done else None


def aware(at):
    return at.astimezone() if at and at.tzinfo is None else at


def span(seconds):
    if seconds < 3600:
        return "%d min" % max(1, round(seconds / 60))
    if seconds < 86400:
        return "%d h" % round(seconds / 3600)
    return ("%.1f" % (seconds / 86400)).rstrip("0").rstrip(".") + " days"


def took(lg, kind):
    """`ledger.py took <type>`: what the items of a type that ended last took. Reads only."""
    wid = took_type(lg, kind)
    cn = lg.spec.term("wi", wid)
    states = [lg.state(wid, s) for s in TOOK[wid]]
    mql = core._select(lg, wid, "`work_item_status` IN (%s)" % ", ".join("'%s'" % s for s in states))
    mql += " ORDER BY `updated_at` DESC"
    if lg.mode == "offline":
        print(mql)
        return []
    out = []
    for r in core.query_all(lg, mql):
        if len(out) >= TOOK_SHOWN:
            break
        rec = core.receipt_of(lg, r.get("work_item_id"))
        start = aware(pool.parse_time(rec.get("registered_at")))
        end = ended_at(lg, wid, r.get("work_item_id"), rec) if start else None
        if start and end:
            out.append((end, start, r))
    if not out:
        print("This project has no %s that has ended yet: estimate by how long the matter itself takes." % cn)
        return []
    out.sort(key=lambda x: x[0], reverse=True)
    print("The last %d of the type %s that ended in this project (from the registration to %s):" % (len(out), cn, "the researcher's decision" if wid == "decision" else "the end of the last node"))
    seconds = []
    for end, start, r in out:
        sec = max(0, (end - start).total_seconds())
        seconds.append(sec)
        print("#%s  %s  registered %s  ended %s  took %s" % (r.get("work_item_id"), r.get("name", ""), start.date().isoformat(), end.date().isoformat(),
                                                    span(sec)))
    seconds.sort()
    mid = seconds[len(seconds) // 2] if len(seconds) % 2 else (seconds[len(seconds) // 2 - 1] + seconds[len(seconds) // 2]) / 2
    print("Shortest %s, median %s, longest %s." % (span(seconds[0]), span(mid), span(seconds[-1])))
    return [r for _, _, r in out]


def approval_lines(lg, it):
    """What the researcher approved of a project task, a line for each sign: the day, the decision and the documents. One whose documents
    are there and that they have not approved has its line too."""
    lines, no_spec = [], "spec" in (core.settled_of(lg, it).get("skips") or {})
    for sign in item_data.SIGNED:
        slots = core.signed_documents(lg, sign)
        try:
            held = core.approval(lg, it, sign, any_state=True)
        except core.LedgerError as e:
            return ["  What the researcher approved cannot be told: %s" % e]
        names = [lg.spec.term("data", slot) for slot in slots]
        if held:
            lines.append(("  Taken back on %s, approved on %%s %%s: %%s" % held["withdrawn"] if held["withdrawn"] else "  Approved on %s %s: %s") % (held["at"], core.approved_in(held), ", ".join(
                "%s %s (revision %d)" % (name, doc["url"], doc["revision_id"]) for name, doc in zip(names, held["documents"]))))
        elif any(lg.text_of(it, slot) for slot in slots) and not (no_spec and sign == "code_spec"):      # without a spec the field holds the one-pager
            lines.append("  Not approved yet: %s" % ", ".join(names))
    return lines


def digest(lg, item_id):
    """`ledger.py get`: type, state, flow, name and the fields that have a value, by their names
    in the space; a field the contract names shows its slot too."""
    it = lg.item(item_id)
    if it is None:
        return None
    wid = it["type"]
    flows = lg.space_type(wid).get("flows") or {} if wid else {}
    lines = ["#%s  %s%s  %s  %s" % (item_id, lg.spec.term("wi", wid) if wid else "?",
                                  "·" + it["flow"] if it.get("flow") and len(flows) > 1 else "", it["state"], it["name"])]
    skips = core.settled_of(lg, it).get("skips") if wid == lg.contract.main_line() else None
    if skips:                                            # the link fields of these hold the one-pager, which is no document of theirs
        lines.append("  Steps left out: %s" % "; ".join("%s (%s)" % (lg.spec.term("step", step), why) for step, why in skips.items()))
    if wid:
        slots = {k: s for s, k in (lg.field_keys.get(wid) or {}).items()}
        fields = [f for f in lg.space_type(wid).get("fields") or [] if str(f.get("field_key")).startswith("field_")]
        if not fields:                                   # no snapshot: at least the slots
            fields = [{"field_key": k, "name": lg.spec.field_name(s)} for k, s in slots.items()]
        data = lg.key_of(wid, "script_data")             # for scripts: a line only when somebody changed it
        for f in fields:
            text = core.plain(it["fields"].get(f["field_key"]))
            if text and f["field_key"] != data:
                lines.append("  %s%s: %s" % (f["name"], " (%s)" % slots[f["field_key"]] if f["field_key"] in slots else "", text))
        if wid == lg.contract.main_line():
            lines += approval_lines(lg, it)
        edits, ways = core.edited_data(lg, item_id, it)
        if edits:
            lines.append("  %s does not agree with the receipt here: %s. %s" % (lg.spec.field_name("script_data"), "; ".join(edits), ways))
    pages = core.page_receipts(lg, item_id)              # 1.1.6: what backs its documents, from this project's receipts
    if pages:
        lines.append("  Working notes:")
        for r in pages:
            lines.append("    %s (first uploaded by %s, version %s, under %s): %s" % (
                r.get("title") or r.get("draft"), r.get("first_by") or "?", r.get("version") or 1,
                core.page_place(lg, item_id, it, core.page_node(lg, item_id, it, r), r.get("field")), r["doc"]))
    return "\n".join(lines)


def status(lg, item_id):
    """The Status block section, found by its heading in the outline. The router matches
    messages without a work item ID against it, the item's name and its fields. After that of a project task, what
    the sessions decided for the researcher (made_lines)."""
    it = lg.item(item_id)
    url = lg.doc_url(item_id, it)
    heads = core.heading_ids(lg, url)
    start = next((b for b, t in heads if t == orgspec.STATUS), None)
    if lg.mode == "offline":
        start = start or "<block_id of the heading of the status block>"
    if not start:
        raise core.LedgerError("The main document has no heading “%s”" % orgspec.STATUS)
    data = lg.lark("docs", "+fetch", "--doc", url, "--doc-format", "markdown", "--scope", "section",
                   "--start-block-id", start)
    if data is not None:
        print(core.scoped_markdown(data) or json.dumps(data, ensure_ascii=False, indent=2))
    if it and it["type"] == lg.contract.main_line():
        print("\n%s in the requests of this task:\n%s" % (lg.spec.term("data", "made"), "\n".join(made_lines(lg, item_id)) or "none"))


def made_lines(lg, task):
    """A line for each small thing a session decided within its authority in the requests of a project task: which request,
    whose, what, what undoing it costs. One past the threshold should have gone to the researcher first and is marked. From
    the field SoloLab data, where `workitem.py reply` puts it: no delivery is opened. A request that has none delivered
    yet has nothing to say."""
    lines = []
    for mql, whose, key in core.made_mql(lg, core.item_id_of(task)):
        for r in core.query_all(lg, mql):
            head = "#%s" % r["work_item_id"]
            try:
                for m in json.loads(r.get(key) or "{}").get("made") or []:
                    lines.append("%s%s %s: %s (cost to undo: %s)" % (
                        "[past the threshold] " if item_data.past_threshold(lg.spec, m["undo_cost"]) else "", head, r.get(whose),
                        core.one_line(m["what"]), item_data.worded(lg.spec, "undo_cost", m["undo_cost"])))
            except (ValueError, AttributeError, KeyError, TypeError):          # edited on the web
                lines.append("%s: its %s is not what the scripts wrote; open the request" % (head, lg.spec.field_name("script_data")))
    return lines


# ------------------------------------------------------------ what is settled
# list of what is settled (the researcher, 2026-11-21): what was decided and concluded before, for a session that writes a decision
# package or opens a project task, and for the entry when the researcher asks. Three layers. The index: a line for
# every settled decision and concluded project task of a range, from the work items' fields; it is for picking, and
# says nothing more. A card, for the few picked (CARDS_MAX at a time): what a decision says, who decided it, the option
# they picked and what took its place; of a project task its conclusion, what it had to go by and what goes on from it. The document: the link every card ends with, and nothing here opens
# it (1.3.0). Nothing here says what a settled thing means for the question at hand: the session that reads it does.
SETTLED_MAX, CARDS_MAX, CUT = 60, 5, 600
DECIDED, CARRIED_OUT = STAGES["decided"], orgspec.text("settled.carried_out")


def cut(text, limit):
    text = (text or "").strip()
    return text if len(text) <= limit else orgspec.text("settled.cut", text=text[:limit].rstrip())


def superseded_by(lg, status, text, rec):
    """The IDs of the decisions that took the place of one (workitem.mark_superseded), when its Decision status says that some did: from its
    SoloLab data in the space, or from its receipt when somebody broke or emptied the field there. ["?"] when neither has them."""
    if status != lg.spec.term("decision_status", "superseded"):
        return []
    held = core.data_keys(text) or core.data_keys(rec.get("field")) or {}
    return re.findall(r"\d+", held.get("superseded_by", "")) or ["?"]


def with_ids(key, ids):
    """A sentence of the term file that names decisions in the place of one."""
    return orgspec.text(key, id=(orgspec.text("comma") + "#").join(ids))


def settled_rows(lg, task=None, sequence=None, keyword=None):
    """What is settled, the newest first: [{id, kind (decision or task), state, name, gist, text, date, made,
    superseded_by ([ID])}]. A decision's text is its decision text, its gist the first line of it, its date the day it was
    decided (from its receipt, '' when this project has none); a project task's gist is its conclusion, or what a general task delivered. made
    is the day the work item was made, all a query shows of the time: each query comes sorted by the full time,
    and the rows of the queries are put together by the day, keeping that order within a day. Not by ID: IDs do
    not grow with the time an item was made. keyword keeps the rows whose name or text has it, case aside."""
    decided = lg.state("decision", "decided") if "decision" in lg.types else None
    rows, delivered = {}, lg.key_of("project_task", "delivery_link")
    for kind, mql, cols in core.settled_mql(lg, task, sequence):
        for r in core.query_all(lg, mql):
            item_id = str(r.get("work_item_id"))
            got = {what: r.get(key) for key, what in cols.items()}
            got = {k: v if isinstance(v, str) else core.plain(v) for k, v in got.items()}
            if delivered in cols and not got["delivery_link"]:
                continue                                 # a general task that delivered nothing
            row = rows.setdefault(item_id, {"id": item_id, "kind": kind, "name": r.get("name") or "", "text": "", "date": "",
                                            "made": str(r.get("start_time") or "")})
            if kind == "decision":
                text, rec = (got.get("text") or "").strip(), core.decision_receipt(lg, item_id)
                row.update(state=DECIDED if r.get("work_item_status") == decided else CARRIED_OUT, text=text,
                           gist=next((l.strip() for l in text.splitlines() if l.strip()), ""),
                           date=(rec.get("decided_at") or "")[:10], superseded_by=superseded_by(lg, got.get("status"), got.get("data"), rec))
            else:
                said = [orgspec.text("pair", name=lg.spec.field_name(what), value=got[what]) for what in ("conclusion", "delivery_link") if got.get(what)]
                row.update(state=r.get("work_item_status") or "", gist=orgspec.text("semicolon").join(filter(None, [row.get("gist")] + said)))
    out = [r for r in rows.values() if not (task and r["kind"] == "task" and r["id"] != str(task))]
    if keyword:
        out = [r for r in out if keyword.lower() in ("%s\n%s\n%s" % (r["name"], r["text"], r.get("gist") or "")).lower()]
    return sorted(out, key=lambda r: r["made"], reverse=True)              # stable: a day keeps the queries' order


# say in the functions below writes a value of a work item out: as it is, or for a document as Markdown that reads as it
# is (item_data.literal).
def index_line(lg, row, say=str):
    if row["kind"] == "decision":
        gone = with_ids("settled.superseded", row["superseded_by"]) if row["superseded_by"] else ""
        return "#%s  %s  %s%s  %s  →  %s%s" % (row["id"], lg.spec.term("wi", "decision"), row["state"],
                                              "  " + row["date"] if row["date"] else "", say(row["name"]), gone, say(cut(row["gist"], 60)))
    return "#%s  %s  %s  %s  →  %s" % (row["id"], lg.spec.term("wi", "project_task"), row["state"], say(row["name"]), say(row["gist"]))


def decision_card(lg, item_id, it, say=str):
    decided, archived = lg.state("decision", "decided"), lg.state("decision", "archived")
    if it["state"] not in (decided, archived):
        raise core.LedgerError("#%s is “%s” now, and not decided yet: cards are made only of what is decided" % (item_id, it["state"]))
    rec = core.decision_receipt(lg, item_id)
    text = (lg.text_of(it, core.DECIDED_TEXT) or "").strip()
    how = [DECIDED if it["state"] == decided else CARRIED_OUT]
    if rec.get("decided_at"):
        how.append("%s %s" % (rec["decided_at"][:10], orgspec.text("settled.at_registration") if rec.get("decided_by") == core.AT_REGISTRATION
                              else orgspec.text("settled.decided_by", who=core.RESEARCHER)))
    lines = ["### #%s %s" % (item_id, orgspec.text("settled.card", name=say(it["name"]), how=orgspec.text("semicolon").join(how))), "",
             orgspec.text("pair", name=orgspec.text("settled.decision"), value=say(cut(text, CUT))), ""][:4 if text else 2]
    if rec.get("option"):
        lines.append(orgspec.text("settled.option", option=say(rec["option"])))
    gone = superseded_by(lg, lg.text_of(it, "decision_status"), lg.text_of(it, "script_data"), rec)
    if gone:
        lines.append(with_ids("settled.now_counts", gone))
    lines.append(orgspec.text("settled.source", links=lg.doc_url(item_id, it)))
    return "\n".join(lines)


def general_card(lg, item_id, it, say=str):
    """The card of a general task that is archived: the links of its one-pager and of the documents of its steps. None of them is opened, and a step that
    was left out has none (its field holds the link of the one-pager)."""
    pager, name = lg.doc_url(item_id, it), lg.spec.field_name
    if it["state"] != lg.state("project_task", "archived") or not lg.text_of(it, "delivery_link"):
        raise core.LedgerError("#%s is a general task that is not archived yet, or has no “%s”: there is no card of it" % (item_id, name("delivery_link")))
    links = [(lg.spec.term("data", "sheet.general"), pager)] + [(name(slot), lg.text_of(it, slot)) for slot in ("code_spec", "code_plan", "code_tasks", "delivery_link", "code_review")]
    named = orgspec.text("pair", name=lg.spec.term("wi", "project_task"), value=say(it["name"]))
    return "\n".join(["### #%s %s" % (item_id, orgspec.text("settled.card", name=named, how=it["flow"])), "", orgspec.text("settled.source", links=orgspec.text(
        "semicolon").join("%s %s" % pair for n, pair in enumerate(links) if pair[1] and (not n or pair[1] != pager)))])


def task_card(lg, item_id, it, say=str):
    wid, name = "project_task", lg.spec.field_name
    if it.get("flow") == lg.spec.term("flow", "general"):
        return general_card(lg, item_id, it, say)
    said = lg.text_of(it, "conclusion")
    if not said:
        raise core.LedgerError("#%s has no conclusion yet: a card is of a formal experiment with a “%s”, or of a general task that is archived" % (item_id, name("conclusion")))
    how = orgspec.text("semicolon").join([it["flow"], orgspec.text("pair", name=name("conclusion"), value=say(said))])
    lines = ["### #%s %s" % (item_id, orgspec.text("settled.card", name=orgspec.text("pair", name=lg.spec.term("wi", wid), value=say(it["name"])), how=how)), ""]
    try:
        version = core.task_data(lg, it).get("eval_set_version")
    except core.LedgerError:                               # somebody changed it on the web page
        version = None
    for label, value in ((name("total_budget"), lg.text_of(it, "total_budget")), (lg.spec.term("data", "eval_set_version"), version), (name("next_tasks"), lg.text_of(it, "next_tasks"))):
        if value:
            lines.append(orgspec.text("pair", name=label, value=say(cut(value, 200))))
    links = [(name("main_doc"), lg.doc_url(item_id, it)), (name("conclusion_doc"), lg.text_of(it, "conclusion_doc"))]
    lines += ["", orgspec.text("settled.source", links=orgspec.text("semicolon").join("%s %s" % pair for pair in links if pair[1]))]
    return "\n".join(lines)


def card(lg, item_id, say=str):
    it, wid = core.typed_item(lg, item_id)
    if wid == "decision":
        return decision_card(lg, item_id, it, say)
    if wid == "project_task":
        return task_card(lg, item_id, it, say)
    raise core.LedgerError("#%s is a %s: cards are made only of decisions and project tasks" % (item_id, lg.spec.term("wi", wid)))


def settled_text(lg, rows, cited, task=None, sequence=None, keyword=None, say=str):
    """What is settled in a range, rows, as Markdown: what was looked at and when, a line for each row, a card for each ID cited."""
    looked = orgspec.text("comma").join(filter(None, [
        orgspec.text("settled.of_task", id=task) if task else "",
        orgspec.text("settled.of_sequence", name=lg.spec.term("seq", sequence)) if sequence else "",
        orgspec.text("settled.with_word", word=say(keyword)) if keyword else ""])) or orgspec.text("settled.whole_project")
    lines = [orgspec.text("settled.found", range=looked, count=len(rows), date=datetime.date.today().isoformat()), ""] + ["- " + index_line(lg, r, say) for r in rows]
    return "\n\n".join(["\n".join(lines)] + [card(lg, i, say) for i in cited])


def settled_section(lg, data):
    """The section of a decision's document that says what was settled before it, from its data: a card for each old
    decision it cites, after the list they were picked from, as the ledger has them now. LedgerError names what it cites
    that is not settled, or not in that range."""
    body = lg.spec.term("data", "values.none")
    if data["cites"] and lg.mode != "offline":
        looked, cited = data["cites_from"] or {}, [str(i) for i in data["cites"]]
        rows = settled_rows(lg, **looked)
        stray = [i for i in cited if i not in {r["id"] for r in rows}]
        if stray:
            raise core.LedgerError("Nothing was written. cites names what is not settled, or not in the range cites_from gives: %s. See what is with "
                                   "%sledger.py settled <range>, then run it again with --cards <IDs> --into <this draft>.json" % (
                                       ", ".join("#" + i for i in stray), core.RUN))
        body = settled_text(lg, rows, cited, say=item_data.literal, **looked)
    return "\n## %s\n\n%s\n" % (lg.spec.term("data", "settled"), body)


def cards_in(section):
    """The cards of a section that settled_section wrote, without the list above them."""
    return section.partition("\n### ")[2]


def write_cites(lg, path, cited, looked):
    """Put what a decision cites into its data file, and the range it was picked from; nothing else in it changes. The
    file is one under .solo-lab/packages/drafts/ or tasks/. Returns the ID of its work item, None before it has one."""
    real = os.path.realpath(path)
    folders = [os.path.realpath(os.path.join(lg.root, *parts)) for parts in ((project_paths.HOME, "packages", "drafts"), ("tasks",))]
    if not any(real.startswith(folder + os.sep) for folder in folders):
        raise core.LedgerError("--into writes a draft under .solo-lab/packages/drafts/ or tasks/ alone: %s" % path)
    try:
        data = item_data.read(real)
    except item_data.DataError as e:
        raise core.LedgerError(str(e))
    if not isinstance(data, dict) or data.get("kind") != "decision":
        raise core.LedgerError('%s: only a data file with "kind": "decision" says what it cites' % path)
    core.save_json(real, dict(data, cites=[int(i) for i in cited], cites_from=looked))
    return data.get("work_item")


def settled(lg, task=None, sequence=None, keyword=None, cards=None, into=None, everything=False):
    task = core.item_id_of(task) if task else None
    ids = list(dict.fromkeys(core.item_id_of(i) for i in re.split(r"[,\uff0c\u3001\s]+", cards or "") if i))
    if len(ids) > CARDS_MAX:
        raise core.LedgerError("At most %d cards at a time, and there are %d here: pick only those that bear directly on what is to be decided now" % (CARDS_MAX, len(ids)))
    rows = settled_rows(lg, task, sequence, keyword)
    if lg.mode == "offline":
        return rows
    if len(rows) > SETTLED_MAX and not (task or sequence or keyword or everything):
        raise core.LedgerError("There are %d settled decisions and concluded project tasks, more than %d: narrow it down with --task, --sequence or --keyword; "
                               "to list them all, add --all" % (len(rows), SETTLED_MAX))
    stray = [i for i in ids if i not in {r["id"] for r in rows}]
    if stray:
        raise core.LedgerError("%s in --cards is not in the range of this run: cards are made only of what is in the list. First look at the list without --cards, or widen the range" % (
            ", ".join("#" + i for i in stray)))
    if not ids and not into:
        print("\n".join([index_line(lg, r) for r in rows] + ["%d in all." % len(rows)]))
        if not sequence and rulebook.count(lg.root, task):
            print("Rules with their reasons: %d. See them with %sledger.py settled --rules%s" % (rulebook.count(lg.root, task), core.RUN, " --task %s" % task if task else ""))
        return rows
    looked = {"task": int(task) if task else None, "sequence": core.sequence_id(lg, sequence) or None, "keyword": keyword or None}
    if into:
        beside, draft = (os.path.splitext(into)[0] + end for end in (".json", ".md"))
        item = write_cites(lg, beside, ids, looked)
        then = "revise %s %s --note '<what changed>'" % (item, draft) if item else "upload %s" % draft
        print("Wrote cites (%d) and cites_from into %s; the range has %d. Next: %sdocs.py %s --apply writes the section “%s” of the document from them." % (
            len(ids), beside, len(rows), core.RUN, then, lg.spec.term("data", "settled")))
    else:
        print(settled_text(lg, rows, ids, **looked))
    return rows


def main(argv=None):
    ap, sub = core.parser("Read the ledger of the agent organisation")
    p = sub.add_parser("get"); p.add_argument("id"); p.add_argument("--raw", action="store_true")
    p = sub.add_parser("next"); p.add_argument("id")
    p = sub.add_parser("query"); p.add_argument("name"); p.add_argument("--sequence"); p.add_argument("--json", action="store_true")
    p = sub.add_parser("mql"); p.add_argument("name"); p.add_argument("--sequence")
    p = sub.add_parser("status"); p.add_argument("id")
    p = sub.add_parser("took"); p.add_argument("kind", help="the identifier of a type of work item: %s" % ", ".join(TOOK))
    p = sub.add_parser("settled")
    p.add_argument("--task", help="only what is under this project task: it, and the decisions that belong to it")
    p.add_argument("--sequence", help="only those of this team, by identifier or name")
    p.add_argument("--keyword", help="only those with this word in their name or content")
    p.add_argument("--all", action="store_true", help="list all, also when there are more than 60 without a range")
    p.add_argument("--cards", help="the IDs of the work items to make cards of, with commas between them, at most 5")
    p.add_argument("--rules", action="store_true", help="the rules the researcher set, each with its reason; --cards then takes their numbers")
    p.add_argument("--into", help="the data file of a decision, <draft>.json: it takes the cards named, cites, and the range, cites_from")
    return core.run(ap, argv, run_command)


def run_command(lg, args):
    if args.cmd == "get":
        if args.raw:
            print(json.dumps(lg.get(args.id, ["_all"]), ensure_ascii=False, indent=2))
        else:
            print(digest(lg, args.id) or "")
    elif args.cmd == "next":
        print(next_step(lg, args.id) or "")
    elif args.cmd == "query":
        query(lg, args.name, args.sequence, args.json)
    elif args.cmd == "mql":
        print("\n".join(core.mql_text(lg, args.name, args.sequence)))
    elif args.cmd == "status":
        status(lg, args.id)
    elif args.cmd == "settled" and args.rules:
        if args.sequence or args.into or args.all:
            raise core.LedgerError("--rules goes with --task, --keyword and --cards alone")
        rulebook.show(lg, args.task, args.keyword, args.cards)
    elif args.cmd == "settled":
        settled(lg, args.task, args.sequence, args.keyword, args.cards, args.into, args.all)
    elif args.cmd == "took":
        took(lg, args.kind)


if __name__ == "__main__":
    sys.exit(main())
