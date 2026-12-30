#!/usr/bin/env python3
"""Mechanical part of the routing: where a message or a package goes, and what the sessions did.

    route.py classify --text '<message>'      rows R1/R3 by work item ID or session name; else needs_router
    route.py classify --draft <path>          rows R5/R6/R7 for a package handed back to the entry;
                                              a package the entry wrote, or is to take on, goes by the router,
                                              and so does a delivery it wrote or one that is handed to it
    route.py audit                            the soft-rule hits, questions the hooks took out of turns
                                              other sessions woke, wrap-ups that asked by who started the
                                              turn, headers without the app's wrapper, stale work and
                                              claim anomalies
    route.py cross [<ID>] [--days N]          the cross-sequence requests with traffic in the last days and the
                                              latest line of each; with an ID, all the traffic of that request

classify walks the routing table in orgspec/rules.json and stops at the first row
it can decide without judgement. Matching a message to work by the work item's
name, fields and Status block (R2) is left to the router agent: the script answers
needs_router instead of guessing. --offline skips the ledger lookups.

The session pool is pool.py, inboxes and focus sessions are notify.py, the researcher's to-dos todo.py.
Standard library only.
"""
import argparse
import datetime
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import orgspec  # noqa: E402
import item_data  # noqa: E402
import ledger  # noqa: E402
import ledger_core  # noqa: E402
import pool  # noqa: E402

ID_RE = re.compile(r"#(\d{3,})|(?<![\d-])(\d{9,12})(?!\d)")      # #2101, or a bare ID as Feishu gives it
SESSION_RE = re.compile(r"(?<![\w-])(%s)(?![\w-])" % pool.SEAT_IN_TEXT)
# guard.jsonl's agent_turn_gate: what guard.py did to a question in a turn another session woke
AGENT_TURN_GATES = ("stripped", "denied", "allowed_urgent")
PMO = "pmo"                            # the entry's sequence: a request to PMO-coordinator is the entry's to take on
# 1.2.0 (D3): a decision package whose default action names an option is decided as it is registered (workitem.register)
SETTLED = "A decision with a default option is carried out as soon as it is registered; any other stops at “To decide”"


def role_of_session(spec, session):
    """The role a session name belongs to, without a project's policy: by its abbreviation and its rank."""
    named = pool.parse_name(session)
    if not named:
        return None
    seq = next((s for s, _, a in spec.sequences() if a.lower() == named[0].lower()), None)
    if not seq:
        return None
    if seq == "pmo" and named[1] == 0:
        return {"router": orgspec.ROUTER, "ledger": orgspec.SCRIBE}.get(named[2])
    return pool.role_id(seq, named[1])


def fixed_session(spec, root, role):
    """The one session of the entry, the router or the scribe: by the project's policy, else by the rules."""
    policy = pool.load_policy(root)
    return (pool.fixed_name(policy, role) if policy else None) or spec.rules["naming"]["fixed_sessions"][role]


# ------------------------------------------------------------- classify
def classify_text(spec, root, text, offline):
    rows = {r["id"]: r for r in spec.rules["routing"]}
    ids = [a or b for a, b in ID_RE.findall(text)]
    sessions = SESSION_RE.findall(text)
    names = pool.load(root)[0].get("names") or {}                 # Quality-google-auth stands for the work item it was given for
    for wid, name in sorted(names.items(), key=lambda x: -len(x[1])):
        if name.lower() in text.lower():
            sessions.append(name)
            ids += [wid] * (wid not in ids)
            break
    if ids or sessions:
        lg = None if offline else ledger_core.Ledger(root, "preview")
        for item_id in ids:
            if lg is None:
                return result(spec, "R1", "comes with the work item ID #%s (offline, not checked that it exists)" % item_id, work_item=item_id)
            try:
                it = lg.item(item_id)
            except ledger_core.LedgerError as e:
                return result(spec, "R3", "#%s was not found: %s" % (item_id, str(e)[:pool.ERROR_SHOWN]), work_item=item_id)
            if it["state"] in ledger_core.closed_states(lg):
                return result(spec, "R3", "#%s is “%s” already and cannot be taken up again as it is" % (item_id, it["state"]), work_item=item_id)
            owner = owner_of(root, item_id)
            return result(spec, "R1", "#%s exists, its status is “%s”" % (item_id, it["state"]), work_item=item_id,
                          session=owner, pool=pool_info(root, owner, item_id))
        for s in sessions:
            role = role_of_session(spec, s)
            if role:
                return result(spec, "R1", "comes with the session name %s" % s, session=s, role=role, pool=pool_info(root, s))
    out = result(spec, None, "No work item ID and no session name. Go by the names of the work items first (R2, R3), then by whether it is a new task (R4) or something the researcher has to decide (R5)")
    out["needs_router"] = True
    out["candidates"] = [rows[k]["id"] for k in ("R2", "R3", "R4", "R5") if k in rows]
    return out


def classify_draft(spec, root, path):
    """Where a package goes. From 1.1.0 its author uploads it, the scribe only builds the work item, and what the
    researcher is to decide goes through the router to the entry; a request to another sequence is checked and
    registered by the router and then goes between the two coordinator (1.0.12).

    1.1.8: a package the entry wrote has steps of its own, those of the section packages the entry writes itself in the router's role
    file. The entry talks to the researcher and the router alone: the router has the scribe register the package
    and hands the work item's ID back, and a request the entry sent is handed on by the router, which gets the
    answer and the delivery. Until then the steps were those of any coordinator (it asks the scribe, it hands the request
    to the coordinator that takes it on), and the router and the entry waited for each other. A request the entry is to
    take on is passed on by the router likewise, and so is the entry's answer. So are the two deliveries the
    entry has a part in, the one it wrote and the one that answers a request it sent: they had the answer of any
    delivery between two coordinator (past the entry and the router, back to its author).

    1.3.0: a delivery names the request it answers and no more: whom it goes to is in the receipt of that request's
    registration."""
    def refused(errors):
        return {"row": None, "reason": "The draft did not pass the check", "errors": errors, "action": "send it back to its author to change"}
    try:
        d = ledger_core.package(spec, path)
    except ledger_core.LedgerError as e:               # a sentence on what to do, then a line for each thing that is wrong
        return refused([line.strip() for line in str(e).splitlines()[1:]] or [str(e)])
    if d.kind or d.pid == "brief":
        raise ledger_core.LedgerError("%s is no package: it is not handed on. Its author uploads it with %sdocs.py %s" % (
            os.path.basename(path), ledger_core.RUN, "upload" if d.kind else "brief"))
    rel, to_seq = d.rel, d.receiver_seq
    if d.pid == "delivery":
        asked = pool.registration_receipt(root, d.linked).get("data") or {}
        if asked.get("kind") != "request":
            return refused(["answers: #%s is no request registered in this project; write the ID of the request this delivery is for" % d.linked])
        to_seq = item_data.session_of(spec, asked["from"])[0]
        rel = "assign" if asked["to"] == to_seq else "cross"
    notice, decide = spec.term("msg", "notice"), spec.term("msg", "decide")
    upload = "docs.py upload <path of the draft> --apply"
    entry = fixed_session(spec, root, orgspec.ENTRY)
    mine = d.author == entry                       # the entry wrote it
    handed = "The entry uploads it itself (%s) and gives the path of the draft to the router; it does not turn to the scribe" % upload
    back = "with the work item ID, send the entry a 【%s #ID】, and the entry writes it back into the document (docs.py relink)"
    if d.pid == "decision":
        who = ledger_core.executor_named(d.data)
        carry = ("the researcher carries it out; when they say that it is done, the router asks the scribe to archive it" if who == orgspec.RESEARCHER
                 else "the scribe sends what was decided to %s, which carries it out; when that is done, it asks the router to have it archived and does not turn to the scribe itself" % who if who == entry
                 else "the scribe sends what was decided to %s, which carries it out and, as soon as that is done, asks the scribe to archive it" % who)
        if d.data["channel"] == "researcher":
            tell = "The router sends a 【%s #ID】 to the sessions responsible for the work items in “Affects”, for them to change their status blocks; for one that shows “in use by the researcher”, it leaves a message with notify.py send instead" % notice
            settle = "confirms the step “Decide” and fills in what was decided (the registration request says “by researcher” and has their words); "
            if mine:
                return result(spec, "R6", "A decision package that the entry wrote itself, channel: %s" % spec.term("channel", "researcher"), next_hop="pmo-router",
                              steps=[handed, "The router asks the scribe to register it (register); after that the scribe " + settle + back % notice, carry, tell])
            return result(spec, "R6", "A decision package that the researcher raised", next_hop="pmo-router",
                          steps=["The session that talked with the researcher uploads the decision package itself (%s)" % upload,
                                 "It asks the scribe to register it (register); after that the scribe " + settle +
                                 "with the work item ID, the session writes it back into the document with docs.py relink, then tells the router with a 【%s #ID】" % notice,
                                 carry, tell])
        first = ([handed, "The router asks the scribe to register it (register; %s); " % SETTLED + back % decide] if mine else
                 ["The author uploads it itself (%s) and asks the scribe to register it (register; %s); with the work item ID, it writes it back into the document with docs.py relink" % (upload, SETTLED),
                  "The author sends the router a 【%s #ID】; the router checks that it is registered and passes it on to the entry" % decide])
        return result(spec, "R5", "A decision package that the entry wrote itself, channel: %s" % spec.term("channel", "queue") if mine else "A decision package from the decision queue", next_hop="pmo-router",
                      steps=first + [
                          "In the turn in which the router passes it on, the entry mentions it once in its status, in the four sentences of “How you ask” in CLAUDE.md, with who carries it out, what the researcher has to do by hand (when `researcher_action` has something), the link of the main document; "
                          "when the urgency is “%s”, it may ask the researcher once at the end of that turn; for one that is carried out as it is registered, it writes which option was carried out, what undoing it costs and how to overturn it (say that it is to be overturned), and does not ask the researcher" % spec.term("data", "values.jump"),
                          "When the researcher comes to talk, the entry lists it for them, with the other decisions to be decided and those that wait for the researcher to carry them out",
                          "When the researcher has decided, the entry gives their words to the router, and the router asks the scribe to confirm the step “Decide”, which takes the decision to “To carry out”; " + carry])
    route = next((r for r in spec.rules["package_routes"] if r["pkg"] == d.pid and (r["rel"] or None) == d.rel), None)
    if d.pid == "request" and d.rel == "cross":
        check = "The router holds it against the ledger for repeats and conflicts: ledger.py query cross, ledger.py query open --sequence <the team that takes it on>; and against the frozen fields of its project task and the “On hold until decided” of the decisions to be decided"
        register = "asks the scribe to register it (register; “Raise” is confirmed with the registration, and it stops at “%s”)" % spec.term("state", "waiting")
        if mine:
            taker = spec.lead(to_seq)
            steps = [handed, check,
                     "When nothing is wrong: the router %s; %s. The entry does not assign it: the router sends %s, which takes it on, a 【%s #ID】, and its answer and its delivery both come back to the router" % (
                         register, back % notice, taker, spec.term("msg", "assign")),
                     "When it repeats work in progress or touches something frozen or on hold: do not register it, and tell the entry which one it is"]
        else:
            # the entry asks the scribe for nothing: the router asks for pick-up in its place, under the entry's name
            passed = ("; the entry takes it on (%s): after the registration the router passes it on in a 【%s #ID】 with `Why: yours` to the entry %s; the one that raised it does not assign it itself, and the answer of the entry comes back by the router. "
                      "When the router passes it on, it asks the entry whether it takes it on: with one sentence when it does so on a condition or takes only some of the items, and with the reason when it does not. After the answer of the entry, the router sends the scribe a 【%s】 (write “by %s”: when the entry takes the request on, confirm the step, with the sentence if there is one; "
                      "when the entry does not, roll it back to “Raise”, with the reason). The output of the scribe has the 【%s】 that the router sends to the one that raised it: send it as it is" % (
                          spec.term("seq", PMO), notice, entry, spec.term("msg", "register_request"), entry, notice)
                      if to_seq == PMO else ", and to assign it directly to %s-coordinator" % to_seq)
            steps = ["The coordinator that raises it uploads the request package itself (%s) and sends the path of the draft to the router in a 【%s】" % (upload, notice), check,
                     "When nothing is wrong: %s, and send the work item ID back to the one that raised it in a 【%s #ID】, for it to write it back into the document (docs.py relink)%s" % (register, notice, passed),
                     "When it repeats work in progress or touches something frozen or on hold: do not register it, and tell the one that raised it which one it is; pass on to the entry what the researcher has to decide"]
        return result(spec, "R7", "%s (%s → %s)" % (spec.pkg(d.pid) + " (%s)" % spec.term("rel", d.rel),
                                                  route["from"] if route else "?", route["to"] if route else "?"),
                      next_hop="pmo-router", steps=steps)
    if d.pid == "delivery" and rel == "cross":
        # The two deliveries the entry has a part in go by the router, as docs.py upload says to whoever uploads one
        # (delivery_next). No row of the routing table is theirs; the steps tell the router what is its to do.
        filled = "to run workitem.py reply <path of the draft> --apply, which fills in the field “Delivery doc” and confirms the step “Do the work”"
        receipt = spec.term("msg", "register_receipt")
        if mine:                                   # the entry answers a request it took on
            asked = spec.lead(to_seq)
            # with a 【Notice】, as docs.py upload tells the entry: the dispatch rules have no 【Delivery】 from the entry to the router
            return result(spec, None, "A cross-team %s that the entry wrote itself (for a request it took on), not in the routing table: it is delivered by the router to the one that raised the request" % spec.pkg(d.pid),
                          next_hop=orgspec.ROUTER,
                          steps=["The entry uploads it itself (%s) and gives the path of the draft to the router in a 【%s #ID】; it does not turn to the scribe" % (upload, notice),
                                 "The router asks the scribe %s; the registration request says “by %s”" % (filled, entry),
                                 "With the 【%s】, the router passes the delivery on in a 【%s #ID】 to %s, which raised the request; the entry does not deliver it itself" % (receipt, notice, asked)])
        if to_seq == PMO:                          # the entry sent the request: its delivery comes back the way it went
            return result(spec, None, "A cross-team %s for the entry (for a request the entry raised), not in the routing table: the router passes it on to the entry" % spec.pkg(d.pid),
                          next_hop=orgspec.ROUTER,
                          steps=["The one that took the request on uploads its reply itself (%s) and asks the scribe %s" % (upload, filled),
                                 "With the 【%s】, it sends the router a 【%s #ID】, and nothing to the entry itself" % (receipt, spec.term("msg", "report")),
                                 "The router passes the delivery on in a 【%s #ID】 with `Why: yours` to the entry %s" % (notice, entry)])
        return result(spec, None, "A cross-team %s does not go through the entry and the router: the one that took the request on uploads its reply itself (%s), asks the scribe to fill in the field “Delivery doc” and to confirm “Do the work”, "
                                  "then delivers it itself to the coordinator that raised the request" % (spec.pkg(d.pid), upload), next_hop=None)
    return result(spec, None, "A %s within a team does not go through the entry and the router: it passes between the levels of that team" % spec.pkg(d.pid), next_hop=None)


def result(spec, row, reason, **extra):
    out = {"row": row, "reason": reason}
    if row:
        r = next(x for x in spec.rules["routing"] if x["id"] == row)
        out.update({"when": r["when"], "action": r["action"], "detail": spec.render(r["detail"])})
    out.update({k: v for k, v in extra.items() if v is not None})
    return out


def owner_of(root, item_id):
    """The session that holds a work item, by the claims of the pool (1.3.0: no field says it); "" when none does."""
    pl, ok = pool.load(root)
    return (pl.get("owners") or {}).get(str(item_id), "") if ok else ""


def pool_info(root, session=None, item_id=None):
    """Where the owner session stands (desktop ID, status, the researcher using it). A task session
    work name such as Alg-google-auth stands for the claim that owns the item."""
    policy = pool.load_policy(root)
    if not policy:
        return None
    pl, ok = pool.load(root)
    if not ok:
        return None
    name = pool.resolve(policy, pl, session) if session else None
    if (not name or name not in pl["claims"]) and item_id:
        name = (pl.get("owners") or {}).get(str(item_id)) or name
    row = next((r for r in pool.session_view(root, policy, pl) if r["name"] == name), None)
    if not row:
        return {"session": name, "claimed": False}
    return {"session": name, "claimed": True, "desk": row["desk"], "status": row["status"],
            "researcher_using": bool(row["focus"])}


def audit_cmd(spec, root, hours=24):
    policy = pool.need_pool(root)
    if not policy:
        return 0
    pl, ok = pool.load(root)
    if not ok:
        print("Error: .claude/state/pool.json cannot be read")
        return 1
    hits, gates, asked = {}, {}, {}
    try:
        with open(os.path.join(root, ".claude", "logs", "guard.jsonl"), encoding="utf-8") as f:
            for line in f:
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if isinstance(rec, dict):
                    who = rec.get("session_name") or rec.get("role") or "?"
                    for h in rec.get("soft_hits") or []:
                        hits.setdefault(who, []).append(h)
                    if rec.get("agent_turn_gate") in AGENT_TURN_GATES:
                        gates.setdefault(who, dict.fromkeys(AGENT_TURN_GATES, 0))[rec["agent_turn_gate"]] += 1
                    if rec.get("asked") is True and rec.get("origin") == "claim":     # a pool session's wrap-up asked
                        n = asked.setdefault(who, dict.fromkeys(("agent", "left", "urgent", "researcher", "system", "unknown"), 0))
                        origin = rec.get("turn_origin")
                        if origin == "agent":
                            n["agent"] += 1
                            gate = rec.get("agent_turn_gate")
                            n["left"] += gate != "stripped"
                            n["urgent"] += gate == "allowed_urgent"
                        else:
                            n[origin if origin in ("researcher", "system") else "unknown"] += 1
    except OSError:
        pass
    events = pool.read_events(root)
    for rec in events:
        for h in rec.get("soft_hits") or []:
            hits.setdefault(rec.get("seen_by") or "?", []).append(h)
    print("Soft rules that applied (a reminder only, nothing was held back):")
    for who, hs in sorted(hits.items()):
        print("- %s: %d times; the last one: %s" % (who, len(hs), hs[-1][:100]))
    if not hits:
        print("- None")
    print("Questions to the researcher in turns that another agent session woke (handled by the hook):")
    for who, n in sorted(gates.items()):
        print("- %s: %d questions taken out at the end of a turn, %d AskUserQuestion refused, %d urgent decisions let through" % (
            who, n["stripped"], n["denied"], n["allowed_urgent"]))
    if not gates:
        print("- None")
    print("Turns of pool sessions that ended with a question, by who started the turn (“started by the researcher” while the researcher was away may mean that the desktop app changed the wrapping of its messages):")
    for who, n in sorted(asked.items()):
        print("- %s: started by another agent %d, questions kept %d (of these %d urgent decisions let through); started by the researcher %d; started by the app %d%s" % (
            who, n["agent"], n["left"], n["urgent"], n["researcher"], n["system"],
            "; started by an unknown side %d" % n["unknown"] if n["unknown"] else ""))
    if not asked:
        print("- None")
    bare = {}
    for rec in events:
        if rec.get("event") in ("message", "message_misaddressed") and rec.get("wrapped") is False:
            bare.setdefault(rec.get("seen_by") or "?", []).append(str(rec.get("line") or ""))
    print("Messages with a heading of the plugin and without the wrapping of the desktop app (many of them may mean that the wrapping changed; by their heading they still count as woken by another agent session):")
    for who, lines in sorted(bare.items()):
        print("- %s: %d times; the last one: %s" % (who, len(lines), lines[-1][:100]))
    if not bare:
        print("- None")
    claimed = {r.get("name") for r in events if r.get("event") in ("claim", "reattach")}
    odd = [n for n in pl["claims"] if n not in claimed]
    if odd:
        print("In the claims table without a claim in the log: %s (it may have been changed by hand; ask the researcher to check)" % ", ".join(odd))
    scribes = pool.claims_of(pl, policy.get("scribe_role"))
    if len(scribes) > 1:
        print("Problem: the scribe has %d claims, and all writes to the ledger have stopped." % len(scribes))
    conflicts = sorted({r.get("name") for r in events if r.get("event") == "desk_conflict"})
    if conflicts:
        print("Claims that share their desktop session ID with another process: %s (either a claude process that was started from these sessions, or a session that did not take its claim back after its context was cleared or a message was edited and sent again; "
              "for the second, ask the researcher to send “%s <session name>” in that session, as a message of its own)" % (", ".join(conflicts), policy["said"]["take_back"][0]))
    rows = pool.session_view(root, policy, pl)
    stale = [r["name"] for r in rows if r["status"] == "uncertain"]
    if stale:
        print("Marked busy, with no tool call for 15 minutes: %s" % ", ".join(stale))
    at = pool.now()
    sent_times = {}
    for rec in events:
        if rec.get("event") == "message" and rec.get("kind") == "assign" and rec.get("id"):
            sent_times[(rec.get("from"), rec["id"])] = pool.parse_time(rec.get("ts"))
    late = []
    for name, (sent, _) in pool.all_open_items(root, pl.get("owners")).items():
        for item, to in sent.items():
            t = sent_times.get((name, item))
            if t and at - t > datetime.timedelta(hours=hours):
                late.append("#%s (%s → %s)" % (item, name, to))
    if late:
        print("Assigned %d hours ago or more and not delivered: %s" % (hours, ", ".join(sorted(late))))
    mixed = pool.mixed_modes(rows)
    if mixed:
        print("The permission mode is of another kind than that of most sessions: %s" % ", ".join(mixed))
    cards = settled_use(root)
    if cards:
        print("Section “%s” of the decision packages: %d registered, %d with cards (%d cards in all), %d with “None” or only the list." % (
            orgspec.NAMES.term("data", "settled"), len(cards), sum(1 for n in cards if n), sum(cards), sum(1 for n in cards if not n)))
    return 0


def settled_use(root):
    """How many old decisions each registered decision cites, each with a card in its section on what was settled
    before, from the registration receipts (.solo-lab/packages/sent/<ID>.json): the key cites of its data."""
    out = []
    for path in sorted(p for paths in pool.receipt_files(root).values() for p in paths):
        try:
            with open(path, encoding="utf-8") as f:
                rec = json.load(f)
        except (OSError, ValueError):
            continue
        cited = (rec.get("data") or {}).get("cites") if isinstance(rec, dict) else None      # null in a receipt docs.py pull put together
        if isinstance(cited, list):
            out.append(len(cited))
    return out


CROSS_DAYS = 7                 # route.py cross lists the requests that had traffic within this many days
CROSS_QUIET_HOURS = 48         # and says so when the last message about one is older than this
CROSS_RECORD = ".solo-lab/packages/drafts/pmo/cross-team-record.md"
CROSS_SKIP = ("register_request", "register_receipt")     # the scribe's traffic: the ledger has what it wrote


def cross_cmd(root, item=None, days=CROSS_DAYS):
    """What the sessions said to each other about the cross-team request, from the dispatch log: one line a request, or
    every message of one. Read-only, and nothing is asked of Feishu. From 1.0.12 the two coordinator of such a request
    talk to each other without the entry or the router in between, so this is where the router (and the entry,
    when the researcher asks) sees what went on: the log keeps the first line of each message, the rest is in
    the package the line names. Which items are cross-team requests is read from the registration receipts
    (.solo-lab/packages/sent/<ID>.json); their state and deadline are the ledger's (ledger.py query cross)."""
    if not pool.need_pool(root):
        return 0
    files = pool.receipt_files(root)
    seen = {}

    def receipt(key):
        return pool.registration_receipt(root, key, files, seen)

    def title(key):
        name = os.path.basename(str(receipt(key).get("draft") or ""))
        return re.sub(r"^\d{8}-|\.md$", "", name) or " (no registration receipt here)"
    talk = {}
    for rec in pool.read_events(root):
        if rec.get("event") in ("message", "message_misaddressed") and rec.get("id") and rec.get("kind") not in CROSS_SKIP:
            talk.setdefault(str(rec["id"]), []).append(rec)

    def line(rec):
        at = pool.parse_time(rec.get("ts"))
        return "%s %s" % (at.strftime("%m-%d %H:%M") if at else "?", str(rec.get("line") or "")[:160])
    if item:
        key = str(item).lstrip("#")
        rows = talk.get(key, [])
        kind = "" if receipt(key).get("type") == "cross_request" else " (by its registration receipt it is no cross-team request)"
        print("#%s %s%s: %d messages (without the registration requests and receipts to and from the scribe)." % (key, title(key), kind, len(rows)))
        for rec in rows:
            print("- " + line(rec))
        return 0
    at = pool.now()
    since = at - datetime.timedelta(days=days)
    rows = []
    for key, recs in talk.items():
        last = pool.parse_time(recs[-1].get("ts"))
        if receipt(key).get("type") == "cross_request" and last and last >= since:
            rows.append((last, key, recs))
    print("In the last %d days, %d cross-team requests had messages (for their status and due date see ledger.py query cross):" % (days, len(rows)))
    for last, key, recs in sorted(rows, reverse=True):
        asked = next((r for r in recs if r.get("kind") == "assign"), None)
        who = "%s → %s, " % (asked.get("from") or "?", asked.get("seen_by") or asked.get("to") or "?") if asked else ""
        quiet = int((at - last).total_seconds() // 3600)
        print("- #%s %s: %s%d messages%s; the last one: %s" % (
            key, title(key), who, len(recs), ", none for %d hours" % quiet if quiet >= CROSS_QUIET_HOURS else "", line(recs[-1])))
    if not rows:
        print("- None")
    print("All messages of one request: route.py cross <work item ID>. The log has only the first line of each message; what it says is in the package that the first line names.")
    print("Coordination record of the router: %s%s" % (CROSS_RECORD, "" if os.path.isfile(os.path.join(root, CROSS_RECORD)) else " (not there yet)"))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="The mechanical routing of the entry, the audit of the dispatch rules and the messages between teams", allow_abbrev=False)
    ap.add_argument("--offline", action="store_true")
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("classify")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--text")
    g.add_argument("--draft")
    p = sub.add_parser("audit")
    p.add_argument("--hours", type=int, default=24)
    p = sub.add_parser("cross")
    p.add_argument("id", nargs="?", help="only this work item, with all its messages")
    p.add_argument("--days", type=int, default=CROSS_DAYS, help="without a work item: list the cross-team requests that had messages in the last days")
    args = ap.parse_args(argv)
    spec = orgspec.OrgSpec()
    root = ledger_core.project_root()
    if args.cmd == "classify":
        try:
            out = classify_text(spec, root, args.text, args.offline) if args.text else classify_draft(spec, root, args.draft)
        except ledger_core.LedgerError as e:           # the ledger cannot be made (a project of 1.2.x or earlier)
            print("Error: %s" % e)
            return 1
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "audit":
        return audit_cmd(spec, root, args.hours)
    if args.cmd == "cross":
        return cross_cmd(root, args.id, args.days)
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
