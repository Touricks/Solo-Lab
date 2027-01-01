#!/usr/bin/env python3
"""Write package documents (Feishu Docs). The commands print what they would do first; nothing is
written without --apply. Every session may run this script. From 1.1.6 any claimed session creates a
document and the receipt keeps who did: a document takes effect when the scribe puts its link into a field,
and a field the signature froze takes no new document once its task is signed (1.2.0). What takes effect
at once is still held against its owner (ledger_core.must_be): a decision that is waiting, a sheet that
changes its sender, a quick decision, a Status block. Nothing here writes a work item: what a new version changes on its
work item is printed as the request to send to the scribe. The next step upload, revise and brief print
goes by the session that ran them (1.1.8): the entry hands to the router what the others send to the scribe.

    docs.py upload <draft>                  the document of a new work item, before the scribe registers it:
                                            a package under a node of its project task, a project task's own at
                                            the top (1.3.0); its link is kept in an upload receipt. A draft
                                            is two files (1.3.0): <draft>.md, the text, and <draft>.json, what
                                            the scripts need and write the opening of the document from
    docs.py relink <ID>                     once the item exists: its ID into the line Work item and the title of
                                            its main document
    docs.py upload <delivery package draft>            a delivery: hung under the main document of the request it answers;
                                            the scribe's `workitem.py reply` fills the request's delivery package field. Each
                                            changed version is a new document
    docs.py attach <ID> <field> <file>      a step's output document for one of the item's link fields, under a node
                                            of the project task or the item's main document (1.3.0); an eval
                                            protocol takes --eval-set-version, a code spec --approves <file> and, in
                                            the flow General, --cost-cap-usd (1.3.0)
    docs.py page <ID> <file> --note N       a process document (1.1.6): material that backs a deliverable and
                                            that the researcher reads. Of a project task it goes into “Working
                                            notes”, with --kind report into “Results”, with --kind handover into
                                            “Handoffs” (1.3.0), of another item under its main document, and with
                                            --field under that field's document; replaced in place
    docs.py revise <ID> <draft> --note N    the next version of a request package, a decision package or a charter: the main
                                            document's opening up to Status block replaced in place, a line in Activity log.
                                            The script counts the version (1.3.0)
    docs.py status-block <ID> --file F      replace the Status block section (block_replace)
    docs.py append <ID> --file F            append to Activity log (first line carries the session tag); from the
                                            coordinator that sent a request, while its plan waits to be agreed to: what it
                                            thinks of the plan, the words alone (1.3.0)
    docs.py pull <draft|link>               the document's text as Feishu has it now, into the local draft (1.1.11):
                                            Feishu is the source of truth; edit what was pulled, then upload again
    docs.py pull constraints|api_docs|releases      a standing document of the project (1.3.0), printed and copied here; no --apply
    docs.py revise <the same> <draft> [--apply]     a draft made from that copy goes back into it, block by block
    docs.py pull <ID>                       of a registered work item (1.3.0): its SoloLab data and its
                                            text read again, its receipt and the two files written from them. Files that
                                            have all that the document says, and changes of their own, stay
    docs.py brief <draft>                   a quick decision (1.1.2): one decision the researcher is asked for, with its
                                            background, under a node of its project task (1.3.0); no work item
    docs.py brief <draft|link> --words W    his answer, written back into the document (--promote yes|no)
    docs.py brief <draft|link> --package    the decision package a decided one is promoted with, as a draft its author completes
    docs.py ensure-node <key> | all         create knowledge-base nodes such as constraints or lessons; the first
                                            keeps the tenant domain the knowledge space's link needs (1.2.0)
    docs.py lesson <action> ...             the lessons library (1.1.9): candidates, the researcher's decisions on them, the
                                            sequences' lessons and their index; see lessons.py
    docs.py rule <action> ...               the researcher's rules with their reasons, and the check before a formal batch
                                            (1.3.9); see rulebook.py

Work items are written with workitem.py, the ledger is read with ledger.py; what the three share is in
ledger_core.py.
"""
import datetime
import html
import itertools
import json
import os
import re
import shutil
import sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import orgspec  # noqa: E402
import project_paths  # noqa: E402
import space  # noqa: E402
import ledger  # noqa: E402
import ledger_core as core  # noqa: E402
import lessons  # noqa: E402
import rulebook  # noqa: E402
import doc_blocks  # noqa: E402
import item_data  # noqa: E402

RUN = "python3.12 -I .claude/solo-lab/bin/"


def is_entry(lg):
    """Is the session that runs the script the entry? The entry talks to the researcher and the router alone
    (1.1.0): what another session sends the scribe as a registration request, the entry hands to the router, which asks the
    scribe. What the script prints as the next step says so (1.1.8); `docs.py brief` tells its two readers apart
    by the same role."""
    return (lg.caller or {}).get("role") == lg.spec.rules["entry"]["role"]


def router_name(lg):
    return lg.spec.rules["naming"]["fixed_sessions"][lg.spec.rules["entry"]["router"]]


def asks_scribe(lg):
    """The words before what the scribe is to do, for the session that runs the script: any session asks the
    scribe itself, the entry hands the matter to the router, which asks (is_entry). For the lines that named the
    scribe to every session alike (1.1.8)."""
    return "Give this to the router %s, which asks the scribe" % router_name(lg) if is_entry(lg) else "Ask the scribe"


def place_of(lg, d, rec, rel):
    """The node that the document of a draft goes under (ledger_core.package_home). One that went up is where its kind and the project task
    it named then put it: with another of the two in the data file it stops. rec: its upload receipt. A quick decision waits for the researcher from
    its upload on, so the one left behind has to be ended: the error says how."""
    was, now = rec.get("data") or d.data, d.data
    key = next((key for key in ("kind", "source_task") if was[key] != now[key]), None)
    if key == "kind" or key and not d.kind:            # a project task's own source task is the one it goes on from, and no place hangs on it
        end = ""
        if d.pid == "brief" and rec.get("doc"):
            end = (". It still waits for the researcher: have the researcher told that it no longer counts, and write the answer into it with "
                   "%sdocs.py brief %s --words '<what the researcher says>' --promote no --apply" % (RUN, rec["doc"]))
        why = {"kind": "as a %s, and its document is where those go, not where a %s goes",
               "source_task": "for project task #%s, and its document belongs in the nodes of that task, not of #%s"}[key] % (was[key], now[key])
        raise core.LedgerError("Nothing was uploaded. %s: %s went up %s. Write %s there again, or save both files under another name and upload those: "
                               "they get a document of their own, and the first one stays where it is%s" % (key, rel, why, json.dumps(was[key]), end))
    return core.package_home(lg, d)


def upload(lg, path, doc=None, replace=False):
    """Create the document of a new work item, before the work item exists (1.1.0: a document is written by
    the session that answers for it; the scribe registers the item afterwards and puts the link into it).

    The draft is held against the table of the keys first (ledger_core.package); any claimed session uploads it, but a
    decision made on the spot only the coordinator of its sender's sequence. The document goes under its node (ledger_core.package_home), titled
    without a work item ID, its line Work item still saying that there is none: `docs.py relink` fills both once the item
    exists. The receipt also keeps the data, the day the opening gives its version and the opening as it reads in Feishu.
    A decision ends with what was settled before it (ledger.settled_section), read from the ledger each time.
    The receipt .solo-lab/packages/sent/upload-<draft file>.json keeps the link and a digest of what was
    uploaded: the same command run again creates no second document; when the draft, or an old decision it cites, has
    changed since and it is not registered yet, the document takes the draft's text and its title, block by block
    (1.1.11: unless somebody edited it on the web since, write_back; --replace writes all the same, and an unchanged
    draft too), the link stays. With another source_task it stops (place_of).
    When docs +create timed out or answered without a link, the next run stops until --doc says what to do:
    --doc <link> takes over the document found on the web, --doc new creates another one. One that is taken over is written
    like any that is known: the draft may have changed since it went up. Returns the /wiki/ link."""
    spec = lg.spec
    d = core.package(spec, path)
    kind = d.kind
    if not kind and d.pid == "delivery":
        return upload_delivery(lg, d, path, doc, replace)
    wid = kind or core.work_item_type(lg, d)
    rel = os.path.relpath(path, lg.root)
    if d.linked:
        raise core.LedgerError("Nothing was uploaded: %s says this is work item #%s. Its next version goes in with %sdocs.py revise %s %s --note '<what changed>' --apply. "
                               "If it is a new work item, written from a copy of that one, take work_item and version out of that file" % (
                                   os.path.basename(core.data_file(path)), d.linked, RUN, d.linked, rel))
    core.check_new(d)
    names, owner_seq, owner = core.doc_owner(lg, None, d)
    # 1.1.6: any claimed session uploads; the scribe's register makes it a work item, whose sender is the draft's.
    # One is still its sender's: a decision the researcher made on the spot (once it is registered the script prints
    # the confirm that writes decision text for him).
    if wid == "decision" and d.data["channel"] == "researcher":
        core.must_be(lg, "upload this document", names=names, seq=owner_seq, why="the draft is from %s; ask that session to upload it" % owner)
    else:
        core.must_be(lg, "upload this document", any_claim=True)
    registered = core.find_receipt(lg, path) if lg.mode != "offline" else None
    if registered and registered.get("work_item_id"):
        core.refuse_unfinished(lg, registered)
        raise core.LedgerError(core.ALREADY_REGISTERED % (registered["work_item_id"], registered["_file"], registered["work_item_id"]))
    core.new_item_sequence(lg, d, wid)                 # who may send it
    rpath, rec = core.upload_receipt(lg, path) if lg.mode != "offline" else (None, {})
    parent = place_of(lg, d, rec, rel)
    day = rec.get("day") or core.now()[:10]
    title, body = core.new_document(spec, d, kind, day)
    digest = core.text_digest(title, body)
    opening = item_data.opening(spec, d.data, day)
    show_opening(lg, opening)

    def remember(**kw):
        rec.update({k: v for k, v in kw.items() if v is not None}, data=d.data, day=day)
        if lg.mode == "apply":
            rec.update(draft=rel, updated_at=core.now(),
                       by=(lg.caller or {}).get("name") or core.RESEARCHER)
            rec.setdefault("status", "created")
            os.makedirs(core.sent_dir(lg), exist_ok=True)
            core.save_json(rpath, rec)

    then = upload_next(lg, d, wid, rel)
    cards = None
    if wid == "decision":
        settled = ledger.settled_section(lg, d.data)
        body = core.new_document(spec, d, kind, day, settled)[1]
        cards = core.text_digest("", ledger.cards_in(settled))      # not the list above them, which grows with the ledger
    given = doc and doc.strip().lower() != "new"
    if given:
        rec.pop("sha256", None)                       # what went up in this one is not known: until it is written, register stops
        core.main_document(lg, dict(rec), doc, "the node %s" % parent, None, remember, (parent, title, rpath))
        remember(title=title, parent=parent, type=wid)
    known = rec.get("doc") if given or not doc else None
    same = rec.get("sha256") == digest and rec.get("data") == d.data
    if known and same and rec.get("cards") == cards and not replace:
        if not rec.get("opening"):                    # the read after the upload had failed
            remember(opening=opening_read(lg, known, opening, OPENING_NEEDED))
        print("This draft went up already and was not uploaded again: %s\n%s" % (known, then))
        return known
    if known:                                         # the document follows the draft, and the old decisions it cites
        renamed, lg.reread = rec.get("title") != title, None if replace else rel
        lg.announce(*([TITLE_DUE] if renamed else []))
        done = write_back(lg, known, body, "this document", rel, replace)
        if renamed:
            retitle(lg, known, title)
        remember(status="uploaded", sha256=digest, title=title, cards=cards, **read_back(lg, known, opening, OPENING_NEEDED))
        if not done["writes"] and not renamed:
            print("%s says what Feishu says now, and nothing was written: %s\n%s" % (rel, known, then))
            return known
        print("%s\n%s" % (rewritten(lg, rel, same, known, done), then))
        return known

    def create():
        return lg.create_doc(parent, title, body, created=lambda x: remember(docx=x, doc_unknown=False))

    try:
        url = core.main_document(lg, dict(rec), doc, "the node %s" % parent, create, remember, (parent, title, rpath))
    except core.WriteMaybeDone as e:
        raise core.WriteMaybeDone("%s\nIt is not certain whether the document was made. First look on the web under the node %s. If it is there, run docs.py upload %s --doc <document link> --apply; "
                                  "if you are sure that it is not, run docs.py upload %s --doc new --apply" % (e, parent, rel, rel))
    remember(status="uploaded", sha256=digest, title=title, parent=parent, type=wid, cards=cards, **read_back(lg, url, opening, OPENING_NEEDED))
    print(("Uploaded: the document is under the node %s: %s\n%s" if lg.mode == "apply" else "Preview: the document would go under the node %s (%s).\n%s") % (parent, url, then))
    return url


def rewritten(lg, rel, same, url, done):
    """What a command prints of a document it has written again under its link. same: the draft is as it went up, and the document
    was not (--replace), or an old decision that the draft cites is not."""
    if same:
        said = ("%s has not changed since it went up. Its document has been brought in line again, under the same link: %s" if lg.mode == "apply"
                else "Preview: %s has not changed since it went up. Its document would be brought in line again, under the same link: %s") % (rel, url)
    else:
        said = ("The draft changed after it went up: the document has the new text now, under the same link: %s" if lg.mode == "apply" else "Preview: the draft changed after it went up; the document would take the new text, under the same link: %s") % url
    return "%s\n%s" % (said, written(done))


def show_opening(lg, opening):
    """In a preview, what the scripts write above the text of a draft."""
    if lg.mode != "apply":
        print("The data file is right. The document opens with:\n%s" % "\n".join(line for _, line in opening))


def upload_next(lg, d, wid, rel):
    """The step after the document of a new work item is uploaded, as the session that ran it has to take it
    (1.1.8). The entry hands the draft's path to the router and never asks the scribe. A cross-team request goes to the
    router too, which looks for duplicates and conflicts before the scribe registers it; its sender then hands it
    to the coordinator that takes it on, without the entry or the router in between. One the entry is to take on (receiver
    PMO-coordinator) is not handed over by its sender: the entry hears from the router alone, so the router passes the
    request on, and the entry's answer back. Anything else is sent to the scribe."""
    spec = lg.spec
    relink = "%sdocs.py relink <work item ID> --apply" % RUN
    if is_entry(lg):
        return "Next, give the draft path %s to the router %s, which asks the scribe to register it; you do not go to the scribe. Once the router has given you the work item ID, run %s to write the work item ID into the document.%s" % (
            rel, router_name(lg), relink, " Once this request is registered, the router assigns it to the team that takes it on; you send no assignment yourself." if wid == "cross_request" else "")
    if wid == "cross_request":
        to_router = ("Next, send a 【%s】 with the draft path %s to the router %s, not to the scribe: it checks the ledger for duplicates and conflicts, then asks the scribe to register it. "
                     "Once the router has given you the work item ID, run %s to write the work item ID into the document" % (
                         spec.term("msg", "notice"), rel, router_name(lg), relink))
        if d.receiver_seq == "pmo":
            return to_router + ". %s takes this request on: once it is registered, the router passes it on to the entry. You send no assignment yourself, and the answer of the entry comes back through the router." % spec.term("seq", "pmo")
        return to_router + ", then send %s, which takes it on, a 【%s #<work item ID>】 yourself." % (
            spec.lead(d.receiver_seq), spec.term("msg", "assign"))
    return "Next, send the scribe a 【%s】 with the draft %s; once its registration receipt is in, run %s to write the work item ID into the document." % (
        spec.term("msg", "register_request"), rel, relink)


def delivery_next(lg, parent_id, it, rel):
    """The step after a delivery to a work item is uploaded (1.1.8: said here, when it is due): who has the scribe
    fill the request's delivery package field, and whom the delivery is reported to once the receipt is in. A same-team request
    goes back to the session that handed it out. A cross-team request goes straight to the coordinator that sent it, past the
    entry and the router; one the entry sent goes to the router, the only session the entry hears from. Nothing
    is added for the session that handed the request out and uploads the delivery itself. The entry's own
    delivery goes to the router whole, and as a 【Notice】: the dispatch rules have no 【Delivery】 from the entry to the
    router, and the inbox hook says so of one. it: the request as item() read it, None offline."""
    spec = lg.spec
    fixed = spec.rules["naming"]["fixed_sessions"]
    reply = "%sworkitem.py reply %s --apply" % (RUN, rel)
    if is_entry(lg):
        return "Next, send a 【%s #%s】 with the draft path %s to the router %s, not to the scribe: it asks the scribe to run %s, which fills the field “Delivery doc”, and to confirm the step “Do the work”; then it passes the delivery on to the session that sent the request." % (
            spec.term("msg", "notice"), parent_id, rel, router_name(lg), reply)
    then = "Next, send the scribe a 【%s】: ask it to run %s, which fills the field “Delivery doc”, then to confirm the step “Do the work”." % (spec.term("msg", "register_request"), reply)
    receipt, report = spec.term("msg", "register_receipt"), "【%s #%s】" % (spec.term("msg", "report"), parent_id)
    if it is None:
        return then + " Once the 【%s】 is in, send the session that sent the request a %s; for a cross-team request, send it straight to the one that raised it, past the entry and the router." % (receipt, report)
    # 1.2.0: From is a sequence, a cross-team request's its sending team; the coordinator of it hears of the delivery
    sender = core.lead_named(lg, lg.text_of(it, "from_sequence" if it.get("type") == "cross_request" else "sender")) or ""
    if sender and core.same_session((lg.caller or {}).get("name"), sender):
        return then
    if it.get("type") != "cross_request":
        return then + " Once the 【%s】 is in, send the session that sent the request%s a %s." % (receipt, ", %s," % sender if sender else "", report)
    if sender.lower() == fixed[spec.rules["entry"]["role"]].lower():      # however the name is typed, as route.py and workitem.py take it
        return then + " Once the 【%s】 is in, send the router %s a %s: the entry raised this request, so the delivery goes back to the router, not straight to the entry." % (receipt, router_name(lg), report)
    return then + " Once the 【%s】 is in, send the one that raised the request%s a %s yourself, past the entry and the router." % (receipt, ", %s," % sender if sender else "", report)


def upload_delivery(lg, d, path, doc=None, replace=False):
    """Hang a delivery package under the main document of the request it answers; the session that delivers runs it,
    and the scribe's `workitem.py reply` puts the link into the request's delivery package field afterwards.

    The parent node is worked out before anything is written; the receipt .solo-lab/packages/sent/reply-<ID>-<file>.json
    lets a rerun reuse the document instead of creating a second one, and keeps the version handed in. The script counts
    the version (1.3.0): as long as neither file changed since the last upload it is that one's, and its document is named
    again; changed, it is a new document with the next number, whether the scribe has taken the earlier one or not, and
    whatever was edited in that on the web. One taken over with --doc is written like any other document, and its receipt has
    the link only then: reply goes by that. The one that the request has already keeps its version, and is not handed in again."""
    spec = lg.spec
    core.must_be(lg, "upload this delivery", any_claim=True)    # 1.1.6: it takes effect when the scribe fills the field
    parent_id = d.linked
    rel = os.path.relpath(path, lg.root)
    rpath = core.receipt_file(lg, ["reply-%s-%s" % (parent_id, core.safe_name(path))], path)
    rec = (core.load_json(rpath, {}) or {}) if lg.mode != "offline" else {}
    rec = rec if isinstance(rec, dict) else {}
    it = lg.item(parent_id)                            # read once: whom the delivery goes to, then where it hangs
    then = delivery_next(lg, parent_id, it, rel)
    found, has = core.doc_from_link(lg, doc, given=True) if doc and doc.strip().lower() != "new" else None, 0
    if not core.same_delivery(d, rec):
        if found and core.same_doc(found, lg.text_of(it, "delivery_link")):      # the one the request has, its receipt gone: no version after it
            has = core.delivered(lg, parent_id)
        d.version = has or core.last_delivery(lg, parent_id) + 1
        rec = {"data": d.data, "sha256": core.text_digest("", d.text),
               "earlier": rec.get("earlier", []) + ([{"version": rec.get("version") or 1, "doc": rec.get("doc")}] if rec else [])}
    elif rec["status"] == "registered":
        print("Nothing was uploaded: neither file changed since version %d, which #%s has already: %s" % (rec["version"], parent_id, rec["doc"]))
        return rec["doc"]
    else:
        d.version = rec["version"]
    again = d.version > 1                              # not the first delivery of this request
    if rec.get("status") == "uploaded" and rec.get("doc") and not doc:
        print("This %s (version %d) went up already and was not uploaded again: %s\n%s" % (spec.pkg(d.pid), d.version, rec["doc"], then))
        return rec["doc"]
    if it is not None and not it.get("type"):
        raise core.LedgerError("The type of #%s is not known here (type_key %s); check that the work item ID is right, or first run space.py feishu --live --apply to read the types again" % (
            parent_id, it.get("type_key")))
    wid = (it and it.get("type")) or "same_seq"
    if wid not in ("same_seq", "cross_request"):       # not by the slot: a project task has a Delivery doc of its own
        raise core.LedgerError("A delivery answers a same-team request or a cross-team request, and #%s is a %s" % (parent_id, spec.term("wi", wid)))
    if it is not None and it["state"] in core.closed_states(lg):
        raise core.LedgerError("#%s is “%s” already: a closed work item takes no %s any more" % (parent_id, it["state"], spec.pkg(d.pid)))
    node = lg.node_of(lg.doc_url(parent_id, it))
    if not node:
        raise core.LedgerError("The main document of #%s is not in the knowledge base, so there is nowhere to hang the answer" % parent_id)
    title = orgspec.text("title.package", package=spec.pkg(d.pid), author=d.author, task=core.answered(lg, parent_id)["data"]["title"])
    opening = item_data.opening(spec, dict(d.data, version=d.version), core.now()[:10])
    show_opening(lg, opening)
    body = "%s\n\n%s\n" % ("\n".join(line for _, line in opening), d.text.strip())
    past = [e for r in [rec, *core.receipts(lg, "reply-%s-" % parent_id)] for e in r.get("earlier") or []]
    was = next((e for e in past if core.same_doc(e.get("doc"), found)), None)      # every version has the same title and place: given_document takes it
    if was:
        raise core.LedgerError("Nothing was uploaded: %s is the document of version %s, and this is version %d. Write the link of the one made for this version, "
                               "or --doc new when there is none" % (doc, was["version"], d.version))

    def remember(**kw):
        rec.update({k: v for k, v in kw.items() if v is not None})
        if lg.mode == "apply":
            rec.update(draft=rel, parent=parent_id, version=d.version, updated_at=core.now(), author=d.author,
                       by=(lg.caller or {}).get("name") or core.RESEARCHER)      # by: who uploaded it, not always its author
            rec.setdefault("status", "created")
            os.makedirs(core.sent_dir(lg), exist_ok=True)
            core.save_json(rpath, rec)

    def create():
        return lg.create_doc(node, title, body, created=lambda x: remember(docx=x, doc_unknown=False))

    under = "the main document of #%s" % parent_id
    if found:
        core.given_document(lg, found, under, node, title, rpath)
        done = write_back(lg, found, body, "this %s" % spec.pkg(d.pid), rel, replace)
        remember(doc=found, doc_unknown=False)
        print(written(done))
    try:
        link = core.main_document(lg, dict(rec), None if found else doc, under, create, remember)
    except core.LedgerError as e:
        receipt = os.path.relpath(rpath, lg.root)
        if rec.get("doc_unknown") and not (rec.get("doc") or rec.get("docx")):
            raise core.LedgerError("%s\nIt is not certain whether the document was made (receipt %s). First look on the web whether the main document of #%s has this %s under it. If it has, run this again with --doc <document link>; if you are sure that it has not, with --doc new" % (
                e, receipt, parent_id, spec.pkg(d.pid)))
        if rec.get("doc") or rec.get("docx"):
            raise core.LedgerError("%s\nThe document was made, and its receipt is %s; put this right and run the same command again: it goes on with this document and makes no other" % (e, receipt))
        raise core.LedgerError("%s\nThe document was not made, and nothing was written in Feishu; put this right and run the same command again" % e)
    remember(status="registered" if has else "uploaded")
    if has:
        print(("Version %d of the delivery, which #%s has already, has its receipt again: %s" if lg.mode == "apply" else
               "Preview: version %d of the delivery, which #%s has already, would have its receipt again: %s") % (has, parent_id, link))
        return link
    print(("Uploaded: %s%s, under the main document of #%s: %s%s\n%s" if lg.mode == "apply" else "Preview: %s%s would go under the main document of #%s (%s)%s.\n%s") % (
        spec.pkg(d.pid), " (version %d)" % d.version if again else "", parent_id, link, "; the document of the version before stays where it is" if again else "", then))
    return link


TAKES = {"eval_set_version": "the version of the eval set that the protocol goes by",
         "approves": "a file with what the researcher approves: what is built, how success is told, what must not change, what may be decided alone",
         "cost_cap_usd": "the most that may be spent, a number in USD, 0 when nothing is",
         "input_output": "what goes in and what comes out, in one or two sentences with an example",
         "how_it_runs": "the command that runs it, or where it is opened, and what has to be there for it",
         "passing": "the result that counts as passing, for each success criterion",
         "acceptance": "the ID of the request to Quality for the acceptance, or one sentence on why none is needed",
         "environment": "the ID of the request to Infrastructure for the environment, or one sentence on why none is needed"}


def given_with(lg, item_id, it, slot, label, rel, body, given):
    """What goes with the document of one link field beside its file, as its receipt keeps it: {} for most fields, what the
    table lists under given for two (orgspec/data.json). given holds the parameters as typed, None for one that was not;
    body is the file without its title line. LedgerError names everything that is missing or wrong."""
    spec, lines = lg.spec, []
    kinds, asked = spec.data_table()["given"].get(slot, {}), core.given_keys(lg, slot, it)
    if given["approves"] is not None:
        full = core.find_file(lg, given["approves"])
        if not full:
            raise core.LedgerError("Nothing was uploaded: there is no file %s, looked for in the current directory and in the project directory" % given["approves"])
        # an editor's trailing spaces and blank lines are no change of what he approves
        given["approves"] = "\n".join(line.rstrip() for line in core.read_text_file(lg, full).split("\n")).strip("\n")
    given["eval_set_version"] = given["eval_set_version"] and given["eval_set_version"].strip()
    late = core.late_keys(lg)
    for key in late:
        if isinstance(given[key], str):
            asked_for = re.fullmatch(r"#?(\d+)", given[key].strip()) if key in lg.contract.flow["relay"]["beside"] else None
            given[key] = int(asked_for[1]) if asked_for else core.one_line(given[key])

    def tops(text):
        return [kind == "heading" and not head.startswith("###") for kind, head in doc_blocks.md_blocks(text)]
    for key, value in given.items():
        flag = core.flag_of(key)
        if key not in asked and value is not None:
            lines.append("%s: leave it out; %s" % (flag, "“%s” does not take it" % label if key not in kinds else "only a general task takes it" if key in late else
                                                   "the spending cap of this task is its total budget"))
        elif key in asked and not (value is None and key in late) and item_data.wrong(spec, kinds[key].removesuffix("?"), value, flag):
            lines.append("%s: write %s" % (flag, TAKES[key]))
    if "approves" in kinds:
        if any(tops(given["approves"] or "")):
            lines.append("--approves: begin its headings at the third level; the next one of the first or second level ends what the researcher approves")
        if tops(body)[:1] != [True]:
            lines.append("%s: under its title line, begin with a heading of the first or second level; what the researcher approves goes above it and ends there" % rel)
    if lines:
        raise core.LedgerError("Nothing was uploaded. Put this right and run the command again:\n  %s" % "\n  ".join(lines))
    given = {key: given[key] for key in kinds if key not in late or given[key] is not None}
    # what the field SoloLab data will hold: these values, and the text once the researcher has approved it
    script = (core.receipt_of(lg, item_id).get("script") or {}) | given
    if "approves" in given:
        # with room for what is kept beside it then: the decision, the researcher's words, the day, the documents and the total budget
        script["approved"] = (script.get("approved") or {}) | {"code_spec": {"approves": given["approves"], "words": "x" * 800}}
    lines = item_data.too_long(item_data.view(spec, {"kind": "task"}, script)) if given else []
    if lines:
        raise core.LedgerError("Nothing was uploaded: this would not fit into the field %s of the task. %s" % (spec.field_name("script_data"), lines[0]))
    return given


def attach(lg, item_id, field, path, replace=False, doc=None, **given):
    """Upload a local file as the document of one of an item's link fields, in the place of that field
    (ledger_core.field_home); return its link. Any claimed session runs it (1.1.6; until then the session that answers for the step in
    progress, which made a coordinator upload for its task session and stopped a document drafted ahead of its step): the receipt
    keeps who did, and the document counts once the scribe's --set <field>=@<file> finds it by the file and its
    content, or takes the link as it is.

    One receipt per file and content (.solo-lab/packages/sent/attach-<ID>-<field>-<file>-<hash>.json): a rerun with the same
    content uses the document it made, a changed file becomes a new document with a new link, so a field
    cannot change unnoticed. A field the signature froze takes no new document at all once the task is signed
    (1.2.0): that goes by a roll-back, and the upload stops before it makes anything. The versions of one field
    hang as a tree once the scribe fills the field (workitem.tidy, 1.1.6), so the title says which version
    this is and whose: the count of the field's receipts so far, kept in the receipt with the time it was made.

    1.3.0: three documents of a project task go up with values the scripts need (given_with, by the keys of core.GIVEN_FLAGS). The document opens with
    them, the receipt keeps them under given, and the scribe's command that fills the field takes them into SoloLab
    data from there (workitem.given_data). The same file with other values is another version.

    When nobody heard whether the document was made, --doc says so on the next run: its link, or new.

    1.3.0: a new version stops when the one that went up last has been edited on the web (refuse_edited). --replace goes
    on, and makes a new document also of a file that has not changed when its own has been edited, or cannot be read any
    more: that is how a session puts back what the researcher touched and did not mean to change. One taken over with --doc
    is written like any other document: the file may have changed since it went up."""
    item_id = core.item_id_of(item_id)
    it, wid = core.typed_item(lg, item_id)
    try:
        f = lg.field(wid, field)
    except (KeyError, orgspec.OrgSpecError) as e:
        raise core.LedgerError("%s (.solo-lab/feishu/space.md lists the fields of a %s)" % (e, lg.spec.term("wi", wid)))
    key, label, ref = f["field_key"], f.get("name") or field, lg.identifier(wid, field)
    if f.get("field_type") != "link":
        raise core.LedgerError("“%s” is not a link field, so there is nothing to upload: %s --set %s=<value>" % (
            label, "give the value to the router %s, which asks the scribe to write it with" % router_name(lg) if is_entry(lg) else "ask the scribe to write the value with", ref))
    full = core.find_file(lg, path[1:] if path.startswith("@") else path)
    if not full:
        raise core.LedgerError("There is no file %s (looked for in the current directory, then in the project directory)" % path)
    refuse_package(lg, full)
    core.must_be(lg, "upload for #%s the document “%s”" % (item_id, label), any_claim=True)
    text = core.read_text_file(lg, full)
    rel = os.path.relpath(full, lg.root)
    if not text.strip():
        raise core.LedgerError("The file %s is empty" % rel)
    body = core.without_title_line(text)
    given = given_with(lg, item_id, it, f.get("slot"), label, rel, body, dict.fromkeys(core.GIVEN_FLAGS) | given)
    if given:
        body = "%s\n\n%s" % (item_data.given_opening(lg.spec, f["slot"], given), body)
    rpath, rec = core.attach_receipt(lg, item_id, label, full, text, given) if lg.mode != "offline" else (None, {})
    receipt = os.path.relpath(rpath, lg.root) if rpath else ""
    by_file = "" if given else "--set %s=@%s (as long as the file does not change, this document is used), or " % (ref, rel)      # the file alone does not say what was given with it
    then = "%s to write it into the work item: %s--set %s=<the link above>." % (asks_scribe(lg), by_file, ref)
    left = [core.flag_of(k) for k in core.given_keys(lg, f.get("slot"), it) if k in core.late_keys(lg) and k not in given]
    if left:
        then += " Not given yet: %s. “%s” is not done without them, because the teams that build it, prepare the acceptance and set up the environment start together." % (
            ", ".join(left), lg.spec.term("step", "plan"))
    held, spent = core.plain(((it or {}).get("fields") or {}).get(key)), None
    if replace and rec.get("status") == "registered" and not as_left(lg, rec["doc"]):
        spent, rec = rec, {}
    if not (held and rec.get("doc") and core.same_doc(rec["doc"], held)):     # another document than the field holds
        core.refuse_frozen(lg, item_id, wid, it, {key: rec.get("doc")})         # 1.2.0: none for a frozen field once signed
        if held:
            # 1.2.0: a new version of what a step was confirmed with goes in with a note, which becomes a comment
            then += " There is a document in “%s” already: add a sentence on what this version changes, which the scribe records as a comment on the work item when it puts the new one in." % label
    if f.get("slot") == "plan_link":
        # 1.1.0: the task session hands its plan to the coordinator that sent the request, which has the scribe confirm “Agree on plan” with it and
        # then tells the task session to go on. 1.1.8: said here. A field that holds a plan already was confirmed with it: this
        # file is that plan (nothing to hand in), or its next version, which the scribe puts into the field.
        notice, pair = "【%s #%s】" % (lg.spec.term("msg", "notice"), item_id), "%s=@%s" % (ref, rel)
        if held and rec.get("doc") and core.same_doc(rec["doc"], held):
            then = "This document is in the field “%s” already; there is nothing to hand in." % label
        elif held:
            then = "With a %s, hand the new version of the plan to the session that sent the request, with the file path %s and what this version changes; once that session agrees, it asks the scribe to put the new one into the field “%s” (a change of a field: it writes %s and a sentence on the change, which the scribe records as a comment)." % (
                notice, rel, label, pair)
        else:
            then = "With a %s, hand the plan to the session that sent the request, with the file path %s; once that session agrees, it asks the scribe to confirm the step “Agree on plan” (required field: %s). Start only when you have the 【%s #%s】." % (
                notice, rel, pair, lg.spec.term("msg", "resume"), item_id)
    if rec.get("status") == "registered" and rec.get("doc"):
        core.put_up_again(lg, rpath)
        print("%s has not changed; the document that went up last time is used: %s\n%s" % (rel, rec["doc"], then))
        return rec["doc"]
    earlier = [r for r in core.field_documents(lg, item_id, label) if r["_file"] != receipt]
    if earlier and not replace:
        last = earlier[-1]["doc"]
        refuse_edited(edits(lg, last), last, "%s (what stands above its text comes from what you give with it)" % rel if given else rel)
    node, where = core.field_home(lg, item_id, it, wid, f)
    if not node:
        raise core.LedgerError("The main document of #%s is not in the knowledge base, so there is nowhere to hang “%s”" % (item_id, label))
    me = (lg.caller or {}).get("called") or core.RESEARCHER
    version = rec.get("version") or len(core.field_documents(lg, item_id, label)) + 1
    name = core.title_of(text) or (it or {}).get("name") or "#%s" % item_id
    title = orgspec.text("title.field", field=label, author=me, version=version, title=name)

    def remember(**kw):
        rec.update({k: v for k, v in kw.items() if v is not None})
        if lg.mode == "apply":
            rec.update(draft=rel, parent=str(item_id), field=label, updated_at=core.now(), by=me, version=version, **({"given": given} if given else {}))
            rec.setdefault("created_at", core.now())
            rec.setdefault("status", "created")
            os.makedirs(core.sent_dir(lg), exist_ok=True)
            if spent:                                   # still a version of the field; the file is found by the receipt of the new one
                core.save_json("%s-v%d.json" % (rpath[:-len(".json")], spent["version"]), spent)
            core.save_json(rpath, rec)

    def create():
        return lg.create_doc(node, title, body, created=lambda x: remember(docx=x, doc_unknown=False))

    found = core.doc_from_link(lg, doc, given=True) if doc and doc.strip().lower() != "new" else None
    if found:                                          # the receipt has its link once it says what the file says
        core.given_document(lg, found, where, node, title, rpath)
        print(written(write_back(lg, found, body, "this document", rel, replace)))
        remember(doc=found, doc_unknown=False)
    try:
        link = core.main_document(lg, dict(rec), None if found else doc, where, create, remember)
    except core.WriteMaybeDone as e:
        raise core.WriteMaybeDone("%s\nNo answer says whether the document was made. Look under %s on the web page, then run the same command again: "
                                  "with --doc <its link> when it is there, with --doc new when it is not" % (e, where))
    read_back(lg, link)
    remember(status="registered")
    print(("Uploaded “%s”: %s\n%s" if lg.mode == "apply" else "Preview: “%s” would be uploaded (%s).\n%s") % (title, link, then))
    return link


def refuse_package(lg, full):
    """Stop when a file given as a document of its own is the text of a package: the data file beside it has one of the
    kinds. Another .json beside it, the results a note is about, is no data file."""
    beside = core.data_file(full)
    data = core.load_json(beside) if beside else None
    kind = data.get("kind") if isinstance(data, dict) else None
    if isinstance(kind, str) and kind in lg.spec.data_table()["file"]:
        rel = os.path.relpath(full, lg.root)
        raise core.LedgerError("%s is the text of a %s: the data file %s says so. Upload it with %sdocs.py %s %s" % (
            rel, kind, os.path.basename(beside), RUN, "brief" if kind == "brief" else "upload", rel))


# ------------------------------------------------------------- working notes (1.1.6)
# Material that backs a deliverable and that the researcher reads or comments on: a baseline write-up, an
# explanation in plain words, notes of a survey. It goes into no field, so it is neither a package nor a step's
# document: it hangs in a node of its project task or under the document it backs, and is replaced in place, its link
# staying what the decision package or quick decision that cites it wrote down. What he is asked to decide is a quick decision or a decision package,
# what he is asked to do a researcher to-do; a rule for the plugin is no document at all.
PAGE_HINT = "A working note holds only supporting material: what the researcher is to decide goes into a quick decision or a decision package, and what they are to do into a researcher to-do; put this link in there."
PAGE_SIGNED = ("This project task is signed off and frozen: the line of this version in the activity log is marked “%s”. To change a conclusion in what was signed, write a decision package as always."
               % orgspec.text("log.signed").strip(", "))
PAGE_REVISED = "To change a conclusion that a decision rests on, write a decision package as always."
NO_ANSWER = "%s\nIt is not certain whether the document was made. First look on the web under %s. If it is there, run this again with --doc <document link>; if you are sure that it is not, with --doc new"


def page(lg, item_id, path, note, field=None, doc=None, replace=False, kind=None):
    """Hang a local file under a work item as a process document, or put its next version in place; return its
    link. Any claimed session runs it, and the researcher's own.

    Of a project task it goes into one of the task's nodes, by kind: report, handover or none (1.3.0). Of any other
    item it hangs under the main document. With --field it hangs under that field's document when the field holds one
    this item's `docs.py attach` made, and otherwise where attach would put one (the field is empty, or holds a delivery
    or a link written by hand). The item's state is not asked: material is hung under what it backs, decided and archived
    items included. The same file again stays where it is: --kind and the place are looked at the first time alone.

    The receipt .solo-lab/packages/sent/page-<ID>-<file>.json is the document's: where it hangs, its link and title, the
    draft's own title line, who uploaded it first, every version with its author, day and note, a digest of the file. The
    same file again uploads nothing, with --replace it is written back over what was edited on the web, which is no new
    version; a changed file goes into the document under the same link block by block, unless
    somebody edited the text on the web since (1.1.11, write_back; --replace writes all the same). One taken over with --doc
    is written like that too. Every version adds a line to the item's Activity log, marked “after sign-off” once the task is signed (ledger_core.sealed): the freeze cannot
    see a process document change."""
    spec = lg.spec
    note = (note or "").strip()
    if not note:
        raise core.LedgerError("Each version of a working note says what it holds: --note '<what this version says>', which goes into the activity log")
    item_id = core.item_id_of(item_id)
    full = core.find_file(lg, path[1:] if path.startswith("@") else path)
    if not full:
        raise core.LedgerError("There is no file %s (looked for in the current directory, then in the project directory)" % path)
    text = core.read_text_file(lg, full)
    rel = os.path.relpath(full, lg.root)
    if not text.strip():
        raise core.LedgerError("The file %s is empty" % rel)
    heading = core.title_of(text)
    refuse_package(lg, full)
    core.must_be(lg, "hang a working note under #%s" % item_id, any_claim=True)
    it, wid = core.typed_item(lg, item_id)
    if kind and wid != lg.contract.main_line():
        raise core.LedgerError("Nothing was uploaded: --kind is for a document of a project task, and #%s is a %s. Leave --kind out: "
                               "the document goes under the main document of #%s" % (item_id, spec.term("wi", wid), item_id))
    f = label = ref = None
    if field:
        try:
            f = lg.field(wid, field)
        except (KeyError, orgspec.OrgSpecError) as e:
            raise core.LedgerError("%s (.solo-lab/feishu/space.md lists the fields of a %s)" % (e, spec.term("wi", wid)))
        label, ref = f.get("name") or field, lg.identifier(wid, field)
        if f.get("field_type") != "link":
            raise core.LedgerError("“%s” is not a link field: --field names the document field that this material explains; when it explains none, leave --field out" % label)
    rpath = core.receipt_file(lg, ["page-%s-%s" % (item_id, core.safe_name(full))], full)
    rec = core.load_json(rpath, {}) if os.path.exists(rpath) else {}
    rec = rec if isinstance(rec, dict) else {}
    receipt = os.path.relpath(rpath, lg.root)
    if rec and (rec.get("field") or None) != label:
        raise core.LedgerError("%s went up last time %s (receipt %s), and this time it is %s: a file hangs in one place; for another place, save the file under another name and upload that one" % (
            rel, "under the field “%s”" % rec["field"] if rec.get("field") else "without --field", receipt, "under the field “%s”" % label if label else "without --field"))
    main, under = lg.doc_url(item_id, it), core.page_node(lg, item_id, it, {**rec, "field": label})
    if not under and f:
        under = core.field_home(lg, item_id, it, wid, f)[0]
    elif not under and wid == lg.contract.main_line():
        under = core.task_home(lg, item_id, spec.task_node("page", kind or "default"), "This document")
    under = under or lg.node_of(main)
    if not under:
        raise core.LedgerError("The main document of #%s is not in the knowledge base, so there is nowhere to hang a working note" % item_id)
    where = core.page_place(lg, item_id, it, under, label)
    me = (lg.caller or {}).get("called") or core.RESEARCHER
    first_by = rec.get("first_by") or me
    title = orgspec.text("title.process", author=first_by, title=heading or os.path.splitext(os.path.basename(full))[0])
    suffixed = bool(rec.get("suffixed")) or any(r.get("title") == title and r.get("draft") != rel for r in core.page_receipts(lg, item_id))
    if suffixed:                                       # two files of one item under one heading: told apart by the file
        title = orgspec.text("title.same_name", title=title, file=os.path.basename(full))
    lines = text.splitlines()
    head = next((i for i, l in enumerate(lines) if l.startswith("# ")), None)
    body = "\n".join(l for i, l in enumerate(lines) if i != head).strip() + "\n"
    digest = core.text_digest(title, body)
    version, today, signed = int(rec.get("version") or 0), datetime.date.today().isoformat(), core.sealed(lg, item_id, wid, it)

    def remember(**kw):
        rec.update({k: v for k, v in kw.items() if v is not None})
        if lg.mode == "apply":
            rec.update(draft=rel, heading=heading, parent=str(item_id), field=label, field_ref=ref, first_by=first_by,
                       type="page", updated_at=core.now(), by=me)
            rec.setdefault("status", "created")
            os.makedirs(core.sent_dir(lg), exist_ok=True)
            core.save_json(rpath, rec)

    def this_version(n):
        return [v for v in rec.get("versions") or [] if v.get("version") != n] + [
            {"version": n, "by": me, "date": today, "note": note, "after_signing": True if signed else None}]

    known = rec.get("doc") if not doc else None
    again = bool(known and rec.get("status") == "uploaded")
    heads = core.heading_ids(lg, main) if lg.mode != "offline" else []
    logs, line_due = any(t == orgspec.LOG for _, t in heads), "the line on the working note in %s of the main document" % orgspec.LOG
    if again and rec.get("sha256") == digest:           # nothing to upload; the line in Activity log may still be owed
        url, wrote, done = known, None, None
        if replace:
            done = write_back(lg, known, body, "this working note", rel, replace)
            read_back(lg, known)
        if done and done["writes"]:
            print(rewritten(lg, rel, True, known, done))
        elif rec.get("logged") == version:
            print("%s has not changed and was not uploaded again: %s" % (rel, known))
        if rec.get("logged") == version:
            return known
    elif again:
        lg.reread = None if replace else rel
        lg.announce(*([TITLE_DUE] if rec.get("title") != title else []), *([line_due] if logs else []))
        try:
            done = write_back(lg, known, body, "this working note", rel, replace)
        except core.LedgerError:
            if lg.done or lg.unsure:                   # the next run may find all of it there: it is a new version still
                rec.pop("sha256", None)
                remember()
            raise
        if rec.get("title") != title:
            retitle(lg, known, title)
        elif not done["writes"] and rec.get("sha256"):     # what went up last, but for the spaces: no new version
            remember(sha256=digest, **read_back(lg, known))
            print("%s says what Feishu says now: nothing was written, and it does not count as a new version: %s" % (rel, known))
            return known
        url, version, wrote = known, version + 1, "revised"
        remember(sha256=digest, title=title, version=version, versions=this_version(version), suffixed=suffixed or None,
                 **read_back(lg, known))
    else:
        def create():
            return lg.create_doc(under, title, body, created=lambda x: remember(docx=x, doc_unknown=False))

        found = core.doc_from_link(lg, doc, given=True) if doc and doc.strip().lower() != "new" else None
        lg.announce(*([line_due] if logs and not (found and revision_logged(lg, main, heads, 1, link=found)) else []))
        rec["under"] = under                           # kept with whatever comes of it: the next run goes on there
        if found:                                      # as in attach
            core.given_document(lg, found, where, under, title, rpath)
            print(written(write_back(lg, found, body, "this working note", rel, replace)))
            remember(doc=found, doc_unknown=False)
        try:
            url = core.main_document(lg, dict(rec), None if found else doc, where, create, remember)
        except core.WriteMaybeDone as e:
            raise core.WriteMaybeDone(NO_ANSWER % (e, where))
        version, wrote = 1, "created"
        remember(status="uploaded", sha256=digest, title=title, version=1, versions=this_version(1), suffixed=suffixed or None,
                 **read_back(lg, url))
    line = orgspec.text("log.process", tag=lg.tag, version=version, date=today, signed=orgspec.text("log.signed") if signed else "",
                        link="[%s](%s)" % (title, url), under=orgspec.text("log.under", field=label) if label else "", note=note) + "\n"
    if logs and not revision_logged(lg, main, heads, version, link=url):
        lg.lark("docs", "+update", "--doc", main, "--command", "append", "--doc-format", "markdown", "--content", "-", write=[line_due], stdin=line)
    remember(logged=version)
    log = ("Activity log: a line would be added" if lg.mode != "apply" else "Activity log: a line was added") if logs else "Activity log: the main document of this work item has none, so nothing was recorded"
    if lg.mode != "apply":
        print("Preview: the working note “%s” would %s (%s). %s.%s" % (
            title, "become version %d under the same link" % version if wrote == "revised" else "go under %s" % where, url, log,
            "\n" + written(done) if wrote == "revised" else ""))
        return url
    if wrote == "revised":
        print("Revised: the working note “%s” is now version %d, under the same link: %s\n%s\n%s. %s" % (title, version, url, written(done), log, PAGE_SIGNED if signed else PAGE_REVISED))
    elif wrote == "created":
        print("Uploaded: the working note “%s”, under %s: %s\n%s.\n%s%s" % (title, where, url, log, PAGE_HINT, "\n" + PAGE_SIGNED if signed else ""))
    else:
        print("The document of this version went up last time: %s\n%s." % (url, log))
    return url



# ------------------------------------------------------------- quick decision (1.1.2)
# What the researcher is asked to decide or confirm reaches him with its background. What has to be on the
# ledger from the start (a signature, an irreversible step, a change of scope or of the rules, something he
# does by hand) is a decision package. The rest is a quick decision: one decision, one document in the nodes of its project task
# (1.3.0), written from a template and checked against it, no work item. His answer is written back into
# the document; when the decision is one others will have to follow or look up later, it is promoted: the script
# writes a decision package from it, which is registered as a decision already made (channel: Started by the researcher). The Feishu
# project keeps what is worth indexing, the knowledge base keeps the rest with its answer.
BRIEF_DECIDED = orgspec.text("section.decided")
YES_NO = {"yes": True, "no": False, "y": True, "n": False}
DECIDED_TITLE = re.compile(orgspec.text_re("title.decided", title="(.*)"))


def brief_draft(lg, full):
    """(the draft of a quick decision, the opening the script writes above its text, the text of its document)."""
    d = core.package(lg.spec, full)
    if d.pid != "brief":
        refuse_package(lg, full)
    opening = item_data.opening(lg.spec, d.data, core.now()[:10])
    return d, opening, "%s\n\n%s\n" % ("\n".join(line for _, line in opening), d.text.strip())


def brief_of(lg, ref):
    """(receipt path, receipt, draft path) of the quick decision a draft path or a document link names. The receipt is
    {} when the draft was not uploaded; a link nobody uploaded stops here."""
    full = core.find_file(lg, ref) if not re.match(r"https?://", ref or "") else None
    if full:
        rpath, rec = core.upload_receipt(lg, full, "brief") if lg.mode != "offline" else (None, {})
        return rpath, rec, full
    for rec in core.brief_receipts(lg):
        if rec.get("doc") and rec["doc"].split("?")[0].rstrip("/") == (ref or "").split("?")[0].rstrip("/"):
            return os.path.join(lg.root, rec["_file"]), rec, os.path.join(lg.root, rec.get("draft") or "")
    raise core.LedgerError("There is no %s: write the draft path of a quick decision (looked for in the current directory, then in the project directory), or the link of its document once it is uploaded" % ref)


def brief(lg, ref, doc=None, words=None, promote=None, package=False, replace=False):
    """`docs.py brief <draft>` uploads a quick decision; with --words it writes the researcher's answer back into the
    document; with --package it writes the decision package a decided one is promoted with."""
    if package:
        return brief_package(lg, ref)
    if words is not None:
        return brief_decide(lg, ref, words, promote)
    if promote is not None:
        raise core.LedgerError("--promote goes with --words: it says whether to promote the decision when the researcher's answer is recorded")
    return brief_upload(lg, ref, doc, replace)


def brief_upload(lg, path, doc=None, replace=False):
    """Upload a quick decision under its node of the project task it names (place_of); return its /wiki/ link. No work item, no
    place in the decision queue, nothing for the scribe. The decision package it may be promoted with goes under the same node, and it stays.

    The session it is from runs it, a coordinator or the entry; a task session writes what it needs decided into its
    delivery. The receipt .solo-lab/packages/sent/brief-<file>.json keeps the link, the day and a digest: the same command
    run again creates no second document, a changed file replaces the document's text under the same link,
    and only the session that uploaded it may do that, block by block (1.1.11, write_back): text somebody edited on the
    web since is not replaced without --replace. Once the researcher has decided it is not changed.

    The receipt also keeps the data, for a quick decision has no work item whose field could, the author's text and the opening;
    what the researcher answers and what is promoted go by these.
    --replace writes the document anew also when the draft is as it was. One taken over with --doc is written like any that is
    known, as upload does."""
    rpath, rec, full = brief_of(lg, path)
    rel = os.path.relpath(full, lg.root)
    d, opening, body = brief_draft(lg, full)
    author, me = d.author, lg.caller or {}
    if rec.get("by"):
        core.must_be(lg, "change this quick decision", names=[rec["by"]], why="%s uploaded it; ask that session to change it" % rec["by"])
    else:
        core.must_be(lg, "upload a quick decision", seq=me.get("sequence"), why="quick decisions are written by the coordinator of each team and by the entry; a task session writes what the researcher is to decide into its delivery, and the coordinator of its team raises it")
    core.must_be(lg, "upload a quick decision", names=[author], why="the draft is from %s; ask that session to upload it" % author)
    if rec.get("status") == "decided":
        raise core.LedgerError("The researcher decided this quick decision on %s, and it is not changed any more: %s\nIf they have changed their mind, or things have changed, write a new one." % (
            (rec.get("decided_at") or "")[:10], rec.get("doc")))
    parent = place_of(lg, d, rec, rel)
    where = "#%s, its node “%s”" % (d.task_ref, lg.spec.term("task_node", lg.spec.task_node("brief")))
    day = rec.get("day") or core.now()[:10]
    title = orgspec.text("title.brief", day=day, author=author, title=d.task)
    digest = core.text_digest(title, body)
    show_opening(lg, opening)

    def remember(**kw):
        rec.update({k: v for k, v in kw.items() if v is not None}, data=d.data, text=d.text)
        if lg.mode == "apply":
            rec.update(draft=rel, updated_at=core.now(), by=author, day=day, heading=d.task, suggested=d.data["promote"])
            rec.setdefault("status", "created")
            os.makedirs(core.sent_dir(lg), exist_ok=True)
            core.save_json(rpath, rec)

    notice = lg.spec.term("msg", "notice")
    advice = "its author %s" % ("advises to promote it to a decision" if d.data["promote"] else "advises not to promote it")
    if me.get("role") == lg.spec.rules["entry"]["role"] or not me:
        then = "Give the researcher the link, with the four sentences of “How you ask” in CLAUDE.md; %s. Once they have decided, run %sdocs.py brief %s --words '<their words>' --apply to write it back into the document." % (advice, RUN, rel)
    else:
        then = "Next, send the router %s a 【%s】: the researcher is to confirm <one sentence> <the link above>; %s. The router passes it on to the entry. A quick decision is not registered and does not go into the decision queue." % (
            lg.spec.rules["naming"]["fixed_sessions"]["pmo-router"], notice, advice)
    given = doc and doc.strip().lower() != "new"
    if given:
        rec.pop("sha256", None)                          # what went up in this one is not known
        core.main_document(lg, dict(rec), doc, where, None, remember, (parent, title, rpath))
        remember(title=title, parent=parent, type=d.pid)
    known = rec.get("doc") if given or not doc else None
    same = rec.get("sha256") == digest
    if known and same and not replace:
        if core.base_of(lg, known) is None:              # brief_decide would stop at it
            then = ("It was not read back after it was last written, so the researcher's answer cannot go into it yet. Read it, bring what was edited there into "
                    "the draft, then run %sdocs.py brief %s --replace --apply, which prints what comes next." % (RUN, rel))
        print("This quick decision went up already and was not uploaded again: %s\n%s" % (known, then))
        return known
    if known:
        renamed, lg.reread = rec.get("title") != title, None if replace else rel
        lg.announce(*([TITLE_DUE] if renamed else []))
        done = write_back(lg, known, body, "this quick decision", rel, replace)
        if renamed:
            retitle(lg, known, title)
        remember(status="uploaded", sha256=digest, title=title, **read_back(lg, known, opening))
        core.tasks_after(lg)                             # 1.1.12: its Feishu task, renamed with it
        if not done["writes"] and not renamed:
            print("%s says what Feishu says now, and nothing was written: %s\n%s" % (rel, known, then))
            return known
        print("%s\n%s" % (rewritten(lg, rel, same, known, done), then))
        return known

    def create():
        return lg.create_doc(parent, title, body, created=lambda x: remember(docx=x, doc_unknown=False))

    try:
        url = core.main_document(lg, dict(rec), doc, where, create, remember)
    except core.WriteMaybeDone as e:
        raise core.WriteMaybeDone("%s\nIt is not certain whether the document was made. First look on the web under %s. If it is there, run docs.py brief %s --doc <document link> --apply; "
                                  "if you are sure that it is not, run docs.py brief %s --doc new --apply" % (e, where, rel, rel))
    remember(status="uploaded", sha256=digest, title=title, parent=parent, type=d.pid,
             **read_back(lg, url, opening))
    core.tasks_after(lg)                                 # 1.1.12: a Feishu task for the researcher, in the project's tasklist
    print(("Uploaded: the quick decision is under %s: %s\n%s" if lg.mode == "apply" else "Preview: the quick decision would go under %s (%s).\n%s") % (where, url, then))
    return url


def brief_decide(lg, ref, words, promote=None):
    """Write the researcher's answer back into a quick decision: his words as he said them, the day, who wrote them
    down, and whether the decision is promoted to a work item (--promote yes|no; left out, as its author
    advised). The document's title says “Decided” from then on and the document is not changed again. The entry
    runs it, having heard him, or the session that wrote the quick decision. Whether it is answered already is
    in its receipt alone. A run that stopped before it wrote that is run again and goes on; whatever else has come into the document
    since the upload stops it."""
    rpath, rec, full = brief_of(lg, ref)
    rel = rec.get("draft") or os.path.relpath(full, lg.root)
    url = rec.get("doc")
    if not url:
        raise core.LedgerError("%s is not uploaded yet: first run %sdocs.py brief %s --apply" % (rel, RUN, rel))
    core.must_be(lg, "record the researcher's answer to this quick decision", names=[rec["by"]], roles=(lg.spec.rules["entry"]["role"],),
                 why="the entry records it, or %s, which wrote it" % rec["by"])
    said = [l.rstrip() for l in (words or "").strip().splitlines()]
    if not any(said):
        raise core.LedgerError("--words takes the researcher's words, copied and not reworded")
    if promote is not None and promote not in YES_NO:
        raise core.LedgerError("--promote is yes or no: what the researcher said about promoting it to a decision. When they said nothing about it, leave it out, and the author's advice holds")
    if rec.get("status") == "decided":
        raise core.LedgerError("The researcher's decision on this quick decision was recorded on %s (%s): %s\nIt is not changed any more. If they have changed their mind, write a new one; if it is only to be promoted to a decision, run %sdocs.py brief %s --package --apply" % (
            (rec.get("decided_at") or "")[:10], rec.get("gist") or "", url, RUN, rel))
    up = YES_NO[promote] if promote is not None else bool(rec.get("suggested"))
    why = orgspec.text("brief.he_said" if promote is not None else "brief.as_advised")
    today, who = core.now()[:10], (lg.caller or {}).get("called") or core.RESEARCHER
    section = "\n## %s\n\n%s\n\n- %s\n- %s\n" % (
        BRIEF_DECIDED, "\n".join("> " + l if l else ">" for l in said), orgspec.text("brief.recorded", date=today, by=who),
        orgspec.text("brief.promote", answer=orgspec.text("yes" if up else "no"), why=why))
    found = edits(lg, url)
    there = bool(found) and all_in(lg, url, export_of(lg, url), core.base_of(lg, url) + section)
    if found != [] and not there:
        raise core.LedgerError("Nothing was written: %s does not read as the last upload left it, or that could not be read back. Either somebody edited it "
                               "on the web, or a run of this command that wrote something else was cut off. Have %s bring what was edited there "
                               "into the two files, without the answer, and run %sdocs.py brief %s --replace --apply; then run this command again.%s" % (
                                   url, rec["by"], RUN, rel, listed(found, rec.get("opening"))))
    title = rec.get("title") or ""
    renamed = bool(title) and not DECIDED_TITLE.match(title)
    lg.announce(*([TITLE_DUE] if renamed else []))
    if there:                                        # written by a run that stopped before its receipt: not again
        print("The document has the section “%s” already (the last run stopped halfway): it was not written again, and only the title and the receipt were completed." % BRIEF_DECIDED)
    else:
        lg.lark("docs", "+update", "--doc", url, "--command", "append", "--doc-format", "markdown", "--content", "-",
                write=["what the researcher answered, at the end of the text"], stdin=section)
    if renamed:
        title = orgspec.text("title.decided", title=title)
        retitle(lg, url, title)
    if lg.mode == "apply":
        rec.pop("_file", None)
        rec.update(status="decided", decided_at=core.now(), decided_by=who, words="\n".join(said), gist=next(l for l in said if l.strip()).strip()[:80],
                   promote=up, promote_why=why, title=title, **read_back(lg, url))
        core.save_json(rpath, rec)
        core.tasks_after(lg)                             # 1.1.12: its Feishu task ticked
    author = rec["by"]
    if up:
        then = ("This one is promoted to a decision (%s): ask its author %s to run %sdocs.py brief %s --package --apply, which makes the decision package, and to upload and register it by the steps it prints. "
                "Tell the researcher in one line that it will be registered as a decision, then give their words and this line to the router." % (why, author, RUN, rel))
    else:
        then = "This one is not promoted (%s), and the answer stays in this document. Tell the researcher in one line, then give their words to the router, to pass on to %s." % (why, author)
    print("%s the researcher's answer into the document, with the title “%s”: %s\n%s" % (
        "Wrote" if lg.mode == "apply" else "Preview: this would write", orgspec.text("title.decided", title="…"), url, then))
    return url


def promoted_data(spec, rec):
    """The data file of the decision a quick decision is promoted with: what it says itself, the researcher's
    words, and null for each key it says nothing of, which is its author's to write."""
    said, keys = rec["data"], spec.data_table()["file"]["decision"]
    options = [dict.fromkeys(spec.data_table()["types"]["option"]) | {"key": chr(ord("A") + n), "name": o["name"], "approach": o["consequence"]}
               for n, o in enumerate(said["options"])]
    return {"kind": "decision", **dict.fromkeys(keys), **{k: v for k, v in said.items() if k in keys},
            "channel": "researcher", "options": options, "decided_text": rec["words"]}


def brief_package(lg, ref):
    """Write the decision package a decided quick decision is promoted with: a draft next to it, all of its text and the data
    (promoted_data) with the researcher's words, the channel being that he decided it himself. It goes up once its author
    has filled in the keys that are null; the author has the scribe register it and confirm Decide, and writes the item's ID
    into it, as with any decision the researcher made in a conversation (R6). Returns the draft's path.

    It is made from the receipt, which has what the researcher answered to; what was edited on the web after that is said,
    for its author to bring over."""
    rpath, rec, full = brief_of(lg, ref)
    rel = rec.get("draft") or os.path.relpath(full, lg.root)
    if rec.get("status") != "decided":
        raise core.LedgerError("%s is not decided yet, and it is promoted only once it is. When the researcher has decided, first run %sdocs.py brief %s --words '<their words>' --apply" % (rel, RUN, rel))
    found, me = edits(lg, rec["doc"]), lg.caller or {}
    core.must_be(lg, "promote this quick decision to a decision", names=[rec["by"]], why="%s, which wrote this quick decision, uploads the decision package" % rec["by"])
    today, gist = core.now()[:10], " ".join(l.strip() for l in rec["words"].splitlines() if l.strip())
    data = promoted_data(lg.spec, rec)
    text = "%s\n\n%s\n" % (rec["text"].strip(), orgspec.text("pair", name=lg.spec.term("page_kind", "brief"), value=rec["doc"]))
    names = ["%s %s" % (o["key"], o["name"]) for o in data["options"]]
    # named by its title, cut to what a file name takes; another quick decision may have the same one
    stem = os.path.join(os.path.dirname(rel), "%s-decision-%s" % (today.replace("-", ""), re.sub(r"\W+", "_", data["title"]).strip("_")[:40]))
    others = [r.get("package") for r in core.brief_receipts(lg) if r["doc"] != rec["doc"]]
    out = rec.get("package") or next(name for name in (stem + end + ".md" for end in itertools.chain([""], ("-%d" % n for n in itertools.count(2)))) if name not in others)
    target = os.path.join(lg.root, out)
    kept, beside = os.path.exists(target) and lg.mode != "offline", os.path.splitext(out)[0] + ".json"
    if kept:
        print("The draft of the decision package is there already and was not written again: %s" % out)
    elif lg.mode == "apply":
        core.save_json(os.path.join(lg.root, beside), data)      # first: the .md is what says that there is a draft
        with open(target, "w", encoding="utf-8") as f:
            f.write(text)
    if lg.mode == "apply":
        rec.pop("_file", None)
        if not rec.get("promote"):                     # the researcher, or its author, changed his mind about it later
            line = "\n- %s\n" % orgspec.text("brief.promoted_later", date=today, by=me.get("name") or core.RESEARCHER)
            if found and all_in(lg, rec["doc"], export_of(lg, rec["doc"]), core.base_of(lg, rec["doc"]) + line):      # written by a run that stopped
                found = []
            else:
                lg.lark("docs", "+update", "--doc", rec["doc"], "--command", "append", "--doc-format", "markdown", "--content", "-",
                        write=["the line below what the researcher answered, that it is promoted"], stdin=line)
            read_back(lg, rec["doc"])                  # its own line: no edit of the web's
        rec.update(promote=True, package=out)
        core.save_json(rpath, rec)
    scribe, router = (lg.spec.rules["naming"]["fixed_sessions"][k] for k in ("pmo-scribe", "pmo-router"))
    reg = lg.spec.term("msg", "register_request")
    asked = "make a new work item, then confirm the step “Decide”, by researcher, required field: decided_text=%s, their words copied as they are; option: <the one of %s that the researcher took, copied as it is; None when it is none of them>." % (
        gist, ", ".join("“%s”" % n for n in names))
    if is_entry(lg):                                   # 1.1.8: the entry's own quick decision: the router has the scribe register it
        steps = ("2. Give the draft path %s to the router %s, not to the scribe: ask it to have the scribe %s\n"
                 "3. Once the router has given you the work item ID, run %sdocs.py relink <work item ID> --apply." % (out, router, asked, RUN))
    else:
        steps = ("2. Send the scribe %s a 【%s】: the draft is %s; %s\n"
                 "3. Once you have the work item ID, run %sdocs.py relink <work item ID> --apply, then send a 【%s #ID】 to the router %s." % (
                     scribe, reg, out, asked, RUN, lg.spec.term("msg", "notice"), router))
    print("%s: %s" % ("The draft of the decision package is made" if lg.mode == "apply" else "Preview: this would make the draft of the decision package", out))
    if found != []:
        print("The document has been edited on the web since the researcher decided, or could not be read back then: read %s and bring what was edited "
              "into the two files, %s and %s%s" % (rec["doc"], out, beside, listed(found, rec.get("opening"))))
    if not kept:
        print("First write into %s what the quick decision does not say. Until then the upload stops on these:\n  %s\n"
              "Every other key that is null there says that there is none: change it where that is wrong." % (
                  beside, "\n  ".join(item_data.check(lg.spec, data))))
    print("Next, treat it as something the researcher has decided in person:\n"
          "1. %sdocs.py upload %s --apply\n%s" % (RUN, out, steps))
    return out


TITLE_DUE = "the title of the document"               # what a rename goes by in the lists of a command that stops halfway


def retitle(lg, url, title, whole=None):
    """Give a document, and with it its node in the knowledge space, this title: the title is a block of its
    own whose id is the document's. One that has it already is left alone."""
    whole = lg.lark("docs", "+fetch", "--doc", url, "--detail", "with-ids") if whole is None else whole
    if whole is None:                                 # a preview, or offline
        return
    doc_id, current = title_block(whole)
    if current is not None and current.strip() == title:
        lg.due = [name for name in lg.due if name != TITLE_DUE]
        return
    if not doc_id or current is None:
        print("Reminder: the title block of the document cannot be read, so the title was not changed; change it to “%s” on the web." % title)
        return
    lg.lark("docs", "+update", "--doc", url, "--command", "block_replace", "--block-id", doc_id,
            "--doc-format", "xml", "--content", "-", write=[TITLE_DUE], stdin="<title>%s</title>" % html.escape(title, quote=False))
    print("Renamed: the title of the main document and of its knowledge base node, from “%s” to “%s”." % (current.strip(), title))


# ------------------------------------------------------------- writing back and pulling, block by block (1.1.11)
# Feishu is the source of truth (the researcher, 12-06, problem 56): what was edited there on the web goes into the draft
# before the next version is written, and a change goes in block by block (doc_blocks.py). upload before the registration,
# page, brief and revise write that way. After every write the document's text is kept as Feishu exports it
# (ledger_core.base_file), and the next version is held against that copy, by attach too (1.3.0): an edit stops the command,
# --replace goes on.
EDITED = ("Nothing was written: %s has been edited on the web since it was last written or pulled. What it says there now counts: bring each of "
          "these into %s, or leave out what the researcher says is to go. Then run the same command again with --replace.%s")
UNKNOWN = ("Nothing was written: %s was not read back after it was last written, so nothing here tells whether somebody has edited it on the web since. "
           "Read it, bring what was edited there into %s, then run the same command again with --replace.")
LEFT_OUT = "The document loses these edits made on the web, which this version does not have. Bring what is to stay into the draft and write it again.%s"
OURS = "\n     the script writes this part itself: put into the .md only what somebody added there and is to stay"
NOT_ALIGNED = ("Nothing was written: the blocks of %s do not line up with the content Feishu exports, and neither do its headings, so it can be written neither by block nor by section. To write over the whole document, add --replace: "
               "what was changed on the web is then lost, and no comment stays attached to the text.")
BUSY = "Nothing was written: somebody was editing %s on the web while it was read. Run this again after a while."
PULLED = (("page-", "page"), ("upload-", "upload"), ("brief-", "brief"))


def edits(lg, url, now=None, part=lambda text: text):
    """[(what it was, what it is now)]: where a document no longer reads as the last write or pull left it (doc_blocks.changed);
    None when no copy of that was kept, [] in a run that reads nothing. now is its export when the caller has read it, part
    what of the two is compared."""
    if lg.mode == "offline":
        return []
    base = core.base_of(lg, url)
    if base is None:
        return None
    return doc_blocks.changed(part(base), part(export_of(lg, url) if now is None else now))


def as_left(lg, url):
    """Does a document read as the last write or pull left it? False too when it cannot be read any more: it was deleted, or this account
    has no right to it."""
    try:
        return edits(lg, url) == []
    except core.LedgerError:
        return False


def export_of(lg, url):
    """A document's text as Feishu exports it now, without the title."""
    return doc_blocks.without_title(core.doc_content(lg.lark("docs", "+fetch", "--doc", url, "--doc-format", "markdown")))


def listed(found, opening=None, ours=()):
    """What edits found, for the session to bring over: some lines under a message, "" when it found or could tell nothing. opening:
    how the lines the script wrote above the text read ([{key, text}], from the receipt), to name the key a place comes from; the
    keys the script writes itself have none. ours: the places below the text, which come from no file (below_edits)."""
    keys = {doc_blocks.skeleton(line["text"]): line["key"] for line in opening or () if line["key"] not in ("work_item", "version")}

    def shown(text):
        return text.replace("\n", "\n          ") or "(nothing)"

    def key_of(was):
        said = dict.fromkeys(keys[text] for text in (doc_blocks.md_skeleton(*block) for block in doc_blocks.md_blocks(was)) if text in keys)
        return "\n     change %s in the .json" % " and ".join(said) if said else ""
    return "".join("\n%3d. was: %s\n     now: %s%s" % (n, shown(was), shown(now), OURS if (was, now) in ours else key_of(was)) for n, (was, now) in enumerate(found or [], 1))


def below_edits(lg, kind, url, now, part):
    """The edits below the author's text, in what a script writes there anew with each version (around)."""
    base = core.base_of(lg, url)
    return doc_blocks.changed(*(around(lg.spec, kind, part(text))[2] for text in (base, now))) if base is not None else []


def refuse_edited(found, url, draft, opening=None, ours=()):
    """Stop the next version when edits found something, or could not tell. draft says where the session brings it over to."""
    if found is None:
        raise core.LedgerError(UNKNOWN % (url, draft))
    if found:
        raise core.LedgerError(EDITED % (url, draft, listed(found, opening, ours)))


def above_status(text):
    """What a main document, or the draft of one, says above its last two sections."""
    m = re.search(r"^##? (?:%s|%s)\s*$" % (re.escape(orgspec.STATUS), re.escape(orgspec.LOG)), text, re.M)
    return text[:m.start()] if m else text


def write_back(lg, url, body, what, rel, replace=False, end=None, read=None):
    """Put body in place of a document's text; return what was written: {how ("blocks", "sections" or "whole"), writes,
    replaced, inserted, deleted, comments (on the blocks written over, None when not known)}.

    The document is read first, as XML with ids (read, when the caller has done so) and as Markdown. It has to read as
    the last write or pull left it, marks included: otherwise nothing is written, and the message says what each place
    was and is (refuse_edited). With no copy to tell by, it goes on only when there is nothing to write. --replace does
    not stop: it prints the edits that body does not have, and does so before the first write, since the run after one
    that was cut off finds them gone. Nor does a run with it that was cut off lead to a pull (lg.reread), which would bring the
    edits into the draft. Then only the blocks that differ from body are written, or the sections when the
    blocks do not line up. When the sections do not either, --replace writes it over whole, as does a run with nothing to
    read (offline). end is the id of the heading of the Status block in a registered item's main document: only what stands above
    it is compared and written."""
    read = read or lg.lark("docs", "+fetch", "--doc", url, "--detail", "with-ids")
    content = core.doc_content(read)

    def whole():
        command = ["overwrite"]
        if end:
            first, last = opening_blocks(whole_document(content), end) if read is not None else ("<block_id of the first block of the main document>", "<block_id of the block before the status block>")
            command = ["block_replace", "--start-block-id", first, "--end-block-id", last]
        lg.lark("docs", "+update", "--doc", url, "--command", *command, "--doc-format", "markdown", "--content", "-", write=["the text of the document"], stdin=body)
        return {"how": "whole", "writes": 1, "replaced": 0, "inserted": 0, "deleted": 0, "comments": None}
    if read is None:
        return whole()
    now = export_of(lg, url)
    if core.remote_digest(lg, url) != core.body_digest(content):          # edited between the two reads
        raise core.LedgerError(BUSY % what)
    part = above_status if end else lambda text: text
    web, beside = edits(lg, url, now, part), core.data_file(os.path.join(lg.root, rel))
    up = next((r for r in core.receipts(lg, "") if r.get("opening") and core.same_doc(r.get("doc"), url)), None) if web and beside else None
    opening, ours = (up["opening"], below_edits(lg, up["data"]["kind"], url, now, part)) if up else (None, ())
    feishu = doc_blocks.xml_blocks(content)
    if end:                                            # none above it: a new one would have no block to go by, and land at the end of the document
        feishu = list(itertools.takewhile(lambda block: block["id"] != end, feishu or ())) or None
    found = doc_blocks.plan(part(now), body, feishu) if feishu is not None else None
    if replace:
        if lost := doc_blocks.left_out(web or [], part(now), body):
            print(LEFT_OUT % listed(lost, opening, ours))
    elif web is not None or not found or found[3]:
        refuse_edited(web, url, "%s (what stands above its text comes from %s)" % (rel, os.path.basename(beside)) if beside else rel, opening, ours)
    if found is None and replace:
        return whole()
    if found is None:
        raise core.LedgerError(NOT_ALIGNED % what)
    how, units, fresh, changes = found
    steps = doc_blocks.writes(units, fresh, changes)
    places = ["the text of the document, place %d of %d, counted from its end" % (n, len(steps)) for n in range(1, len(steps) + 1)]
    lg.due[:0] = places
    try:
        for place, (command, flags, text) in zip(places, steps):
            args = ["docs", "+update", "--doc", url, "--command", command] + [x for kv in flags.items() for x in kv]
            if text is not None:
                args += ["--doc-format", "markdown", "--content", "-"]
            answer = lg.lark(*args, write=[place], stdin=text)
            result = ((answer or {}).get("data") or {}).get("result") if isinstance(answer, dict) else None
            if result not in (None, "success"):
                lg.doubt([place])
                raise core.WriteMaybeDone("Feishu answered %s" % result)
    except core.LedgerError:
        if not lg.reread and not replace and places[0] not in lg.due:      # no pull goes before the next run, which takes these for edits on the web
            lg.again = ["--replace"]
        raise
    gone = doc_blocks.touched(units, changes)
    replaced, inserted, deleted = doc_blocks.counts(changes)
    return {"how": how, "writes": len(changes), "replaced": replaced, "inserted": inserted, "deleted": deleted,
            "comments": sum(1 for b in doc_blocks.comment_blocks(read) if b in gone)}


OPENING_NEEDED = ("A draft is not registered without it. Run the upload again; if it says the same, write what is unusual in the text another way "
                  "and add --replace")


def opening_read(lg, url, opening, then=""):
    """[{key, text}] the opening of a document as it reads in Feishu: its first blocks, one for each line written
    (item_data.opening). LedgerError when they cannot be told apart, ending with then, how to go on: relink would not find its line."""
    try:
        blocks = doc_blocks.xml_blocks(core.doc_content(lg.lark("docs", "+fetch", "--doc", url, "--detail", "with-ids")))
        why = "a block has no ID in what Feishu answers, or the answer is no XML or has no text"
    except core.LedgerError as e:
        blocks, why = None, core.reason(e)
    if not blocks:
        raise core.LedgerError(("The opening of %s could not be read back: %s. %s" % (url, why, then)).strip())
    return [{"key": key, "text": block["text"]} for (key, _), block in zip(opening, blocks)]


def read_back(lg, url, opening=(), then=""):
    """After a write: the document as it reads now is the copy the next version is held against (edits). Returns what its
    receipt takes: with the lines the script wrote on top of it, how they read (opening_read), [] when it could not be
    read; then is said with that. Nothing in a preview."""
    if lg.mode != "apply":
        return {}
    lines, kept = [], False
    try:
        core.keep_base(lg, url, export_of(lg, url))
        kept = True
        lines = opening_read(lg, url, opening, then) if opening else []
    except core.LedgerError as e:                    # the write is done; the copy from before it is no longer what the document reads
        if kept:
            print("Note: %s" % str(e).splitlines()[-1])
        else:
            if os.path.exists(core.base_file(lg, url)):
                os.remove(core.base_file(lg, url))
            print("Note: %s was written, and could not be read back: %s. The next command that changes it stops, and says how to go on." % (url, core.reason(e)))
    return {"opening": lines} if opening else {}


def written(done):
    """One line on what write_back wrote, for the session to pass on."""
    if done["how"] == "whole":
        return "The whole document was written over: what was changed on the web is gone, and no comment is attached to the text any more. Tell the researcher."
    if not done["writes"]:
        return "The text is what Feishu has now, and no block was changed."
    unit = "blocks" if done["how"] == "blocks" else "sections"
    parts = [("changed %d " % done["replaced"]) + unit if done["replaced"] else "", ("added %d " % done["inserted"]) + unit if done["inserted"] else "",
             ("deleted %d " % done["deleted"]) + unit if done["deleted"] else ""]
    line = "Written back in %s: %s; the other %s were not touched." % (unit, ", ".join(p for p in parts if p), unit)
    if done["how"] == "sections":
        line += " The blocks do not line up with the exported content, so it was written by section."
    if done["comments"]:
        line += " The changed %s had %d comments, which come loose from their place (Feishu itself does that): tell the researcher." % (unit, done["comments"])
    return line


def pulled_draft(lg, ref):
    """(kind, receipt path, receipt) of the uploaded document a draft path or a document link names: a process
    document (page), a document not registered yet (upload) or a quick decision (brief)."""
    link = bool(re.match(r"https?://", ref or ""))
    full = None if link else core.find_file(lg, ref)
    if not link and not full:
        raise core.LedgerError("There is no %s: write the path of a draft (looked for in the current directory, then in the project directory), or the link of its document once it is uploaded" % ref)
    rel = os.path.relpath(full, lg.root) if full else None
    found = []
    sent = core.sent_dir(lg)
    for name in sorted(os.listdir(sent)) if os.path.isdir(sent) else []:
        kind = next((k for prefix, k in PULLED if name.startswith(prefix) and name.endswith(".json")), None)
        rec = core.load_json(os.path.join(sent, name), {}) if kind else None
        if isinstance(rec, dict) and rec.get("doc") and (core.same_doc(rec["doc"], ref) if link else rec.get("draft") == rel):
            found.append((kind, os.path.join(sent, name), rec))
    if not found:
        up = next((r for r in core.receipts(lg, "reply-") if r.get("doc") and (core.same_doc(r["doc"], ref) if link else r.get("draft") == rel)), None)
        if up:
            raise core.LedgerError("Nothing was pulled: a delivery is not pulled. What its .json said is in %s under data, and its text is in %s: write the "
                                   "two files from these" % (up["_file"], up["doc"]))
        raise core.LedgerError("%s was never uploaded, so there is nothing to pull: docs.py pull takes the documents that docs.py page, upload and brief put up" % ref)
    if len(found) > 1:
        raise core.LedgerError("%s went up as %d documents: %s. Write the link of the one to pull" % (ref, len(found), ", ".join(r["doc"] for _, _, r in found)))
    kind, rpath, rec = found[0]
    if kind == "upload":
        registered = core.find_receipt(lg, os.path.join(lg.root, rec.get("draft") or ""))
        if registered:
            raise core.LedgerError("Nothing was pulled: this is the main document of #%s. Pull it by its ID: %sdocs.py pull %s --apply" % (
                registered["work_item_id"], RUN, registered["work_item_id"]))
    return kind, rpath, rec


def pulled_digest(rec, text):
    """The digest page takes of a draft (text_digest of its title and the body it sends): a pulled draft that is not
    edited again uploads nothing."""
    return core.text_digest(rec.get("title") or "", core.without_title_line(text))


def again_command(kind, rec, rel):
    if kind == "page":
        return "%sdocs.py page %s %s%s --note '<what this version says>'" % (RUN, rec.get("parent"), rel, " --field %s" % rec["field_ref"] if rec.get("field_ref") else "")
    return "%sdocs.py %s %s" % (RUN, kind, rel)


def exported_now(lg, url):
    """A document's text as Feishu exports it now, without the title; None when nothing is read (offline). LedgerError when
    somebody changed it between two reads."""
    read = lg.lark("docs", "+fetch", "--doc", url)
    exported = lg.lark("docs", "+fetch", "--doc", url, "--doc-format", "markdown")
    if exported is None or read is None:
        return None
    if core.remote_digest(lg, url) != core.body_digest(core.doc_content(read)):
        raise core.LedgerError("Nothing was pulled: somebody was editing this document on the web while it was read. Run this again after a while.")
    return doc_blocks.without_title(core.doc_content(exported))


def set_aside(lg, path):
    """Keep a copy of a file that a pull is about to write over; its path from the project."""
    kept = os.path.join(core.sent_dir(lg), "pulled", "%s.%s%s" % (core.safe_name(path), core.now()[:19].replace(":", ""), os.path.splitext(path)[1]))
    os.makedirs(os.path.dirname(kept), exist_ok=True)
    shutil.copyfile(path, kept)
    return os.path.relpath(kept, lg.root)


def split_opening(text):
    """(what stands above the author's text in the document of a draft, all that follows), told apart by the place alone: the
    list items at the top, and a table right under them. upload takes no text that begins with one of these."""
    blocks = doc_blocks.md_blocks(text)
    end = sum(1 for _ in itertools.takewhile(lambda block: block[0] == "item", blocks))
    if end and blocks[end:] and blocks[end][0] == "table":
        end += 1
    return doc_blocks.joined(blocks[:end]), doc_blocks.joined(blocks[end:])


def whole_opening(above, text, stood):
    """(above, text) of split_opening, told apart again by what stood there before (stood, as around gives it): somebody wrote a paragraph
    between the lines at the top, and those under it are still the script's. One that the author's own text had as well is left to it."""
    was, still, own = ({doc_blocks.key(*block) for block in doc_blocks.md_blocks(part)} for part in (stood[0], above, stood[1]))
    blocks = doc_blocks.md_blocks(text)
    end = max((n for n, block in enumerate(blocks, 1) if doc_blocks.key(*block) in was - still - own), default=0)
    return (doc_blocks.joined(doc_blocks.md_blocks(above) + blocks[:end]), doc_blocks.joined(blocks[end:])) if end else (above, text)


def around(spec, kind, text):
    """(above, the author's text, below) of the document of a draft. What stands above and below, scripts write: the opening; in a
    decision what was settled before it, and then the status sections, which a note for the researcher does not have."""
    above, text = split_opening(text)
    end = len(text if kind == "brief" else above_status(text))
    if kind == "decision":                                  # the last of that name: the author may have one of their own
        end = max([m.start() for m in re.finditer(r"^## %s\s*$" % re.escape(spec.term("data", "settled")), text[:end], re.M)], default=end)
    return above, text[:end].strip() + "\n", text[end:]


def all_in(lg, url, now, body, part=lambda text: text):
    """Does body have everything the document has taken since its last copy was kept? A command that writes body and stopped halfway leaves
    it so; so does a document that nobody has touched. Without a copy it has to say just what body does. part is as in edits."""
    base = core.base_of(lg, url)
    if base is None:
        return not doc_blocks.changed(part(now), body)
    return not doc_blocks.left_out(doc_blocks.changed(part(base), part(now)), part(now), body)


def written_from(lg, kind, rec, full):
    """The text that the command behind an upload receipt writes from the files as they are here."""
    if kind == "page":
        return core.without_title_line(core.read_text_file(lg, full))
    if kind == "brief":
        return brief_draft(lg, full)[2]
    d = core.package(lg.spec, full)
    settled = ledger.settled_section(lg, d.data) if d.pid == "decision" else ""
    return core.new_document(lg.spec, d, d.kind, rec.get("day"), settled)[1]


def stays(lg, url, now, rel, body, again, part=lambda text: text):
    """A pull where the files here have changes that did not go up, and the document has nothing that they do not have (all_in): after a
    command that stopped halfway, or before one. The files stay, and what the document says now is the copy the command goes on from.
    body() is what it writes from them. The lines for the session; None when the pull has something to bring."""
    if not all_in(lg, url, now, body(), part):
        return None
    if lg.mode == "apply":
        core.keep_base(lg, url, now)
    return ["Left as they are: %s. The document has nothing that is not in there already, and the changes in there have not gone up yet, or not all of them: %s" % (
        rel, url), "To bring them up: %s --apply" % again]


def pull_files(lg, url, path, was, data, again, part=lambda text: text, body=None, top="", says=None):
    """Write the two files of a document as Feishu has it: its text into the .md at path, data into the .json beside it. Return the
    text, lines for the session and the command that writes the next version, which is again; None offline. body() is what that
    command writes from the files here: where they have all that the document says they stay, and the text is None (stays). So it is where they
    have changed and do not pass their check: their author is at work on them, and the pull may be another session's. So it is where body()
    raises LedgerError: nothing tells then what they have. top is how the scripts write the opening now: relink may have put the work item
    in, and stopped before the copy had it. A file that says something that may not have gone up is kept aside first; was is all that the
    .json may say and has gone up, or was pulled: [the author's keys], the last ones first. The document's text is the copy the next version
    is held against from now on. What scripts write above and below it is not: an edit there is in neither file, so it is shown, and stops
    the next version until --replace. says is given when the data are put together from the fields of the work item: the lines the scripts
    would write above the text from them, by those that stand there; where they differ both are shown. part is what of a document that
    version writes, as in edits."""
    now, base = exported_now(lg, url), core.base_of(lg, url)
    if now is None:
        return None
    kind, beside, rel = data["kind"], os.path.splitext(path)[0] + ".json", os.path.relpath(path, lg.root)
    above, text, below = around(lg.spec, kind, now)
    stood = around(lg.spec, kind, base) if base is not None else None
    above, text = whole_opening(above, text, stood) if stood else (above, text)
    name, kept, aside = os.path.basename(beside), [], []

    def blocks(markdown):
        return [doc_blocks.key(*block) for block in doc_blocks.md_blocks(markdown)]

    def authors(keys):
        return {k: v for k, v in keys.items() if k not in lg.spec.data_table()["written_back"]} if isinstance(keys, dict) else None
    here, held = blocks(core.read_text_file(lg, path)) if os.path.isfile(path) else None, core.load_json(beside)
    went_up, was = blocks(stood[1]) if stood else None, [authors(keys) for keys in was]
    if here is not None and os.path.isfile(beside) and (here != went_up or authors(held) not in was):
        more = what = None
        try:
            core.package(lg.spec, path)
        except core.LedgerError as e:
            what = "%s and %s have changed since they went up and do not pass their check:\n  %s" % (rel, name, str(e).split("\n  ", 1)[-1])
            then = "%s puts that right; then run this pull again. To have what Feishu says in their place, take the two files away first." % data["from"]
        else:
            try:
                more = stays(lg, url, now, "%s and %s" % (rel, name), body, again, part) if body else None
            except core.LedgerError as e:                   # of a decision body reads the ledger: it did not answer, or cites names what is not settled
                what = "%s and %s have changed since they went up, and nothing tells whether the document has something that is not in there: %s." % (
                    rel, name, core.reason(e))
                then = "Once that is over or put right, run this pull again."
        if what:
            new = [k for k, v in authors(data).items() if v != was[0].get(k)] if was else []
            if new:                                         # in the receipt alone they would be gone with the next version, which goes by the .json
                raise core.LedgerError("Nothing was pulled: the .json has to take %s from the work item, and %s\n%s" % (", ".join(new), what, then))
            return None, ["Left as they are: " + what], then
        if more:
            return None, more[:1], more[1]
    new_text, new_data = here != blocks(text), held != data
    if here and new_text and here != went_up:
        aside.append(path)
    if os.path.isfile(beside) and new_data and (held is None or authors(held) not in [*was, authors(data)]):
        aside.append(beside)
    opening = doc_blocks.left_out(doc_blocks.changed(stood[0], above), above, top) if stood else []
    ending = doc_blocks.changed(part(stood[2]), part(below)) if stood else []
    if lg.mode == "apply":
        kept = [set_aside(lg, f) for f in aside]
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if new_data:
            core.save_json(beside, data)
        if new_text:
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
        core.keep_base(lg, url, "\n".join((stood[0], text, stood[2])) if opening or ending else now)
    said = [("Pulled: %s and %s say what Feishu has now: %s" if lg.mode == "apply" else
             "Preview: with --apply, %s and %s say what Feishu has now: %s") % (rel, name, url)]
    if aside:
        said.append("What stood here may not have gone up: %s. Bring what is to stay into the two files." % (
            "it is kept in " + ", ".join(kept) if kept else "a copy is kept first of " + ", ".join(os.path.relpath(f, lg.root) for f in aside)))
    out = "If one of these lines stands at the top of the .md now, take it out."      # something was written between them on the web
    if opening:
        said.append("The lines above the text have been edited on the web. The script writes them from %s, and the edits are not in there. Ask the researcher which "
                    "count, and put those into it, or into the .md what is the value of no key. %s%s" % (name, out, listed(opening)))
    if ending:
        said.append("What stands below the text has been edited on the web. The script writes that part anew with the next version, and the edits are not in %s. "
                    "Ask the researcher which are to stay, and put those into it.%s" % (rel, listed(ending)))
    if says and (unlike := doc_blocks.changed(says(above), above)):
        said.append("The lines above the text do not say what the fields of the work item do: an edit on the web, a version that nobody has put into the work item, "
                    "or what no field has. The next version writes these lines from %s: put into it what counts.%s" % (name, listed(unlike)))
    elif not says and not stood:
        said.append("Nothing here tells whether the lines above the text have been edited on the web: read them and hold them against %s. %s" % (name, out))
    if not stood and part(below).strip():
        said.append("Nothing here tells whether what stands below the text has been edited on the web, and the script writes it anew with the next version: "
                    "read it, and put into %s what is to stay." % rel)
    return text, said, "After your changes: " + again + (" --replace" if opening or ending else "") + " --apply"


def started_at(lg, item_id):
    """When a work item's first step began, as an ISO time: when it was created. None when unknown."""
    try:
        nodes = lg.flow_nodes(item_id) or []
    except core.LedgerError:
        return None
    ms = nodes[0].get("started_at") if nodes else None
    return datetime.datetime.fromtimestamp(ms / 1000).astimezone().isoformat(timespec="seconds") if ms else None


def receipts_gone(lg, item_id, it):
    """[line] for each document in a field of a work item whose own receipt is gone: no field has what that one keeps, so whoever wrote the
    document has to run a command again."""
    wid, out = it["type"], []
    if wid == lg.contract.main_line():
        for slot in lg.spec.data_table()["given"] if not core.sealed(lg, item_id, wid, it) else ():      # signed, they take no other document, and need none
            label, link = lg.label(wid, lg.key_of(wid, slot)), lg.text_of(it, slot)
            if link and not any(core.same_doc(r["doc"], link) for r in core.field_documents(lg, item_id, label)):
                out.append("The receipt of what “%s” has, %s, is gone too, and no step is confirmed with a document that has none. Whoever wrote it puts it up "
                           "once more, and the scribe puts in the link that prints: %s" % (label, link, core.attach_command(lg, item_id, it, slot)))
    elif link := lg.text_of(it, "delivery_link"):
        if not any(core.same_doc(e.get("doc"), link) for r in core.receipts(lg, "reply-%s-" % item_id) for e in [r, *(r.get("earlier") or [])]):
            out.append("The receipt of the delivery, %s, is gone too. Whoever delivered it takes it back: %sdocs.py upload <its draft> --doc %s --apply" % (
                link, RUN, link))
    return out


def pull_item(lg, item_id):
    """`docs.py pull <ID>`: what a registered work item says in Feishu now, the field SoloLab data and the text of its main document,
    goes into its registration receipt, the copy the next version is held against, and the two files. A session runs it after a
    write that stopped halfway (ledger_core.halted), when the field was changed on the web page, or where the files are not there. A receipt that is
    gone is written anew (ledger_core.reread); when nobody heard that the work item was made, the registration goes on from it
    with --resume. The opening the upload receipt keeps stays as it was, or is not known: it is what the researcher approved, which
    what the document reads now may not be (ledger_core.refuse_edited_roster)."""
    core.must_be(lg, "pull a document", any_claim=True)
    it = lg.item(item_id)
    if it is None:                                          # offline
        return
    spec, rec = lg.spec, core.receipt_of(lg, item_id)
    up = next((r for r in core.receipts(lg, "upload-") if r.get("data") and core.same_doc(r.get("doc"), lg.text_of(it, "main_doc"))), {})
    new = core.reread(lg, item_id, it, up)
    url, data = lg.doc_url(item_id, it), new["data"]
    draft = (rec.get("revisions") or [rec])[-1].get("draft") or up.get("draft") or os.path.join(
        project_paths.HOME, "packages", "drafts", item_data.session_of(spec, data["from"])[0], "%s.md" % item_id)
    path = os.path.join(lg.root, draft)
    name = os.path.splitext(path)[0] + ".json"
    if rec:
        unfinished = rec.get("status") != "registered"
    else:                                                   # register ends by writing the ID into the .json, relink then writes it into the document
        named = [line["text"] for line in up.get("opening") or [] if line["key"] == "work_item"]
        unfinished = bool(named) and "#%s" % item_id not in named[0] and "work_item" not in (core.load_json(name) or {})
    written = data | ({} if unfinished else {"work_item": int(item_id), "version": new["script"]["version"]})

    def body():
        d = core.package(spec, path)
        d.data = d.data | {"work_item": int(item_id), "version": new["script"]["version"] + 1}
        return revision_body(lg, d, lg.item_url(it["type"], item_id), core.now()[:10])
    link, day = lg.item_url(it["type"], item_id), (rec.get("revisions") or [{}])[-1].get("date") or up.get("day")
    keys = spec.rules["docs_tree"]["task_nodes"] if it["type"] == lg.contract.main_line() else []
    nodes = rec.get("nodes") or {}
    if len(nodes) < len(keys):                              # the receipt is gone, or a node was when it was put together
        nodes = core.nodes_there(lg, url) | nodes           # a link it has is good, whatever title the node has by now
    absent = [spec.term("task_node", key) for key in keys if key not in nodes]

    def top(day):
        return "\n".join(line for _, line in item_data.opening(spec, written, day, link))

    def says(above):                                        # no field has the day of the version, which is the first one that stands there
        return top((re.search(r"\d{4}-\d\d-\d\d", above) or [""])[0])
    was = [keys for keys in (rec.get("data"), None if new["pieced"] else up.get("data")) if keys]      # confirm --executor changes the first alone
    done = pull_files(lg, url, path, was, written,
                      "%sdocs.py revise %s %s --note '<what changed>'" % (RUN, item_id, core._quote(draft)), above_status,
                      None if unfinished or spec.data_table()["file"][data["kind"]].keys() & set(new["taken"]) else body,
                      top(day) if rec.get("data") and day else "", says if new["pieced"] else None)
    if done is None:
        return
    if lg.mode == "apply":
        parts = {"doc": url, "data": data, "script": new["script"], "field": new["field"]} | ({"nodes": nodes} if keys else {})
        if rec:
            core.update_receipt(lg, item_id, **parts)
        else:
            core.save_receipt(lg, path, item_id, "created" if unfinished else "registered", registered_at=started_at(lg, item_id), **parts)
        if not up:                                          # revise puts the opening into it, which relink and confirm go by
            core.save_json(core.upload_receipt(lg, path)[0], {"draft": draft, "doc": url, "type": it["type"], "data": data,
                                                              "version": new["script"]["version"], "day": core.now()[:10], "status": "uploaded"})
        if new["taken"] and str(item_id) in core.load_gates(lg.root)["pending"]:
            core.hold(lg, item_id, core.decision_receipt(lg, item_id))
    (_, said, then), field, name = done, spec.field_name("script_data"), os.path.basename(name)
    more = [] if rec else ["Its registration receipt was gone and is put together from Feishu."]
    if absent and not unfinished:                           # register --resume makes them again
        there, it_, that = ("are no nodes", "them", "these titles") if len(absent) > 1 else ("is no node", "it", "that title")
        more.append("Under the main document there %s %s, which documents of this task go into. Ask the researcher to put %s back on the web, directly under the main "
                    "document and with %s, then run %sdocs.py pull %s --apply again." % (there, ", ".join("“%s”" % title for title in absent), it_, that, RUN, item_id))
    if new["taken"]:
        more.append("Taken from the field %s, which says something else than the receipt did: %s." % (field, ", ".join(new["taken"])))
    over = it["state"] in core.closed_states(lg) or it["type"] == "decision" and it["state"] != lg.state("decision", "pending")      # as revise has it
    if not over and set(new["taken"]) & spec.data_table()["file"][data["kind"]].keys():
        more.append("The lines at the top of the document still say what they said before. They follow with the next version, also when you change nothing else.")
    if new["unread"]:
        more.append("Nothing was taken from the field %s: %s. The receipt and %s keep the values they had.%s" % (
            field, new["unread"], name, " The scribe writes them back: %sworkitem.py update %s --data --apply" % (RUN, item_id) if new["field"] else ""))
    more += [] if over else receipts_gone(lg, item_id, it)
    wrong = item_data.check(spec, written) if done[0] and not over else []
    wrong += ["%s: write %s" % (k, item_data.how(spec, t, k)) for k, t in new["lacking"].items() if done[0] and not any(line.startswith(k + ":") for line in wrong)]
    if over:
        then = "#%s is at “%s”: it takes no next version%s." % (
            item_id, it["state"], "" if done[0] else ", and nothing goes by the two files until it does: they can stay as they are")
        if wrong:
            said.append("No field has these. Null stands for them in %s, and the document may still say them in words. Should it go back to a step where it takes a next "
                        "version, write them in first:\n  %s" % (name, "\n  ".join(wrong)))
    elif wrong:
        said.append("Write into %s before the next version; null stands for what no field has, and the document may still say it in words:\n  %s" % (
            name, "\n  ".join(wrong)))
    if unfinished:
        then = "The registration did not come to its end. The scribe %s goes on with it: %sworkitem.py register %s --resume --apply" % (
            spec.rules["naming"]["fixed_sessions"]["pmo-scribe"], RUN, core._quote(draft))
    print("\n".join([said[0], *more, *said[1:], then]))


def pull(lg, ref):
    """`docs.py pull <draft|link|ID>`: the document's text as Feishu has it now goes into the local draft and is the copy the
    next upload is held against (edits); of a process document, one .md, under the title line it has there. Any claimed
    session runs it, and the researcher's own. Of a draft see pull_files, of a registered work item pull_item."""
    if re.fullmatch(r"#?\d+", ref):
        return pull_item(lg, core.item_id_of(ref))
    kind, rpath, rec = pulled_draft(lg, ref)
    core.must_be(lg, "pull a document", any_claim=True)
    url, rel = rec["doc"], rec.get("draft") or ""
    full = os.path.join(lg.root, rel)
    if rec.get("status") == "decided":                       # a quick decision the researcher has answered: its receipt has what he answered to
        found = edits(lg, url)
        raise core.LedgerError("Nothing was pulled: %s is decided and does not go up again. %s%s" % (
            rel, "Bring what was edited at %s into the draft that %s --package --apply writes" % (url, again_command(kind, rec, rel)) if found != [] else
            "Nobody has edited its document since it was last written", listed(found)))
    if kind != "page":
        done = pull_files(lg, url, full, [rec["data"]], rec["data"], again_command(kind, rec, rel), body=lambda: written_from(lg, kind, rec, full))
        if done and done[0] and kind == "brief" and lg.mode == "apply":   # the decision it may be promoted to takes the text from here
            core.save_json(rpath, rec | {"text": done[0]})
        if done:
            print("\n".join([*done[1], done[2]]))
        return
    body = exported_now(lg, url)
    if body is None:
        return
    old = core.read_text_file(lg, full) if os.path.isfile(full) else ""
    if old and pulled_digest(rec, old) != rec.get("sha256"):
        touched, more = edits(lg, url, body) != [], stays(lg, url, body, rel, lambda: written_from(lg, kind, rec, full), again_command(kind, rec, rel))
        if more:
            if touched and lg.mode == "apply":            # the digest is not of what stands there any more, which page takes for a version
                core.save_json(rpath, {k: v for k, v in rec.items() if k != "sha256"})
            print("\n".join(more))
            return
    head = next((l for l in old.splitlines() if l.startswith("# ")), None)
    if not head:
        head = "# %s" % (rec.get("heading") or os.path.splitext(os.path.basename(rel))[0])
    text = "%s\n\n%s" % (head, body)
    old_body = "\n".join(l for l in old.splitlines() if l != head)
    before = [doc_blocks.key(k, t) for k, t in doc_blocks.md_blocks(old_body)]
    after = [doc_blocks.key(k, t) for k, t in doc_blocks.md_blocks(body)]
    differ = sum(max(i2 - i1, j2 - j1) for tag, i1, i2, j1, j2 in
                 doc_blocks.difflib.SequenceMatcher(None, before, after, autojunk=False).get_opcodes() if tag != "equal")
    again = again_command(kind, rec, rel)
    if lg.mode != "apply":
        print("Preview: %s would take what Feishu has now (%s), which differs from the local file in %d blocks." % (rel, url, differ))
        return
    kept = None
    if old and old != text and pulled_digest(rec, old) != rec.get("sha256"):   # changed here and not uploaded: kept aside
        kept = set_aside(lg, full)
    if old != text:
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(text)
    core.keep_base(lg, url, body)
    rec.update(sha256=pulled_digest(rec, text), pulled_at=core.now(), pulled_by=(lg.caller or {}).get("name") or core.RESEARCHER)
    core.save_json(rpath, rec)
    if old == text:
        print("%s says what Feishu says now, and the local file was not changed; the version Feishu has now is recorded. After your changes, upload it again with the command used before: %s" % (rel, again))
    else:
        print("Pulled: %s now has what Feishu has (%s), which differs from the old local file in %d blocks. Make your changes in it, then upload it again with the command used before, first as a preview and then with --apply: %s" % (
            rel, url, differ, again))
    if kept:
        print("The local file had changes that had not gone up; the old file is kept as %s: merge those changes into what was pulled, then upload it again." % kept)


SCRIBE_ROLE = "pmo-scribe"                    # the skeleton of knowledge-base nodes is the scribe's: no session's document
STATUS_ROLES = ("pmo-router", "pmo-coordinator")       # who keeps a project task's Status block, besides the document's owner


# 1.3.0 (PD3, PD4): the standing documents are read and written like any other, but have no draft that is anybody's: each session
# saves its own from the copy. The first line of the copy says what the document read then, so that a draft made from it is held
# against that, and not against what the last pull of some other session found.
STANDING_HEAD = "<!-- “%s” as it read at %s, %s, digest %s. Keep this line in your draft: docs.py revise goes by it. -->"
STANDING_LINE = re.compile(r"\A<!-- .*? as it read at (\S+), (\S+), digest ([0-9a-f]{64})\. .*-->\n+")
NOT_MADE = "There is no “%s” yet: the scribe has not made the page. Go on without it and ask nobody for it."


def standing_file(lg, key):
    """The copy here of a standing document, which every pull writes over."""
    return os.path.join(lg.root, project_paths.HOME, "standing", key + ".md")


def standing_url(lg, key):
    """The link of a standing document; None when the node is not made yet."""
    token = (lg.nodes.get(key) or {}).get("node_token")
    return lg.wiki_url(token) if token else None


def standing_digest(text):
    return core.text_digest("", text.strip())


def keep_standing(lg, key, url, text):
    """Write the copy of a standing document; what it says. A reader never sees half of it."""
    path, whole = standing_file(lg, key), "%s\n\n%s\n" % (STANDING_HEAD % (lg.spec.term("node", key), core.now(), url, standing_digest(text)), text.strip())
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open("%s.%d.tmp" % (path, os.getpid()), "w", encoding="utf-8") as f:
        f.write(whole)
    os.replace(f.name, path)
    return whole


def pull_standing(lg, key):
    """`docs.py pull <key>`: a standing document as it reads now, printed whole and kept here. Any session runs it, without --apply and
    without waiting for the write lock. When Feishu cannot be read it is the copy, with its date, for the session to say so."""
    title, path = lg.spec.term("node", key), standing_file(lg, key)
    if not (lg.nodes.get(key) or {}).get("node_token"):
        print(NOT_MADE % title)
        return
    try:
        url = standing_url(lg, key)
        now = exported_now(lg, url)
        why = "this run reads nothing (--offline)"
    except core.LedgerError as e:
        now, why = None, core.reason(e)
    if now is not None:
        print("“%s” as Feishu has it now: %s\n" % (title, url))
        print(keep_standing(lg, key, url, now).split("\n", 2)[2])
        print("The copy is in %s. To change the page, save a draft of your own from it, first line included, then run %sdocs.py revise %s <draft>." % (
            os.path.relpath(path, lg.root), RUN, key))
        return
    held = core.read_text_file(lg, path) if os.path.isfile(path) else ""
    head = STANDING_LINE.match(held)
    if not head:
        raise core.LedgerError("“%s” cannot be read: %s. There is no copy here either. Tell the researcher that you have not seen it" % (title, why))
    print("“%s” cannot be read: %s. This is the copy of %s. Tell the researcher that you go by it, and its date.\n" % (title, why, head[1][:16].replace("T", " ")))
    print(held[head.end():])


def revise_standing(lg, key, path, replace=False):
    """`docs.py revise <key> <draft>`: the draft takes the place of a standing document, block by block (write_back). The digest in its
    first line has to be of what the document says now: whatever somebody wrote there since, on the web or from another session, stops it."""
    title = lg.spec.term("node", key)
    must = "a standing document is written by a coordinator, the entry or the researcher's own session. A task session tells its coordinator"
    core.must_be(lg, " change “%s”" % title, seq=(lg.caller or {}).get("sequence"), why=must)
    url, again = standing_url(lg, key), "Run %sdocs.py pull %s, bring your change into a new draft made from it, then run this again" % (RUN, key)
    if not url:
        raise core.LedgerError("Nothing was written. There is no “%s” yet: the scribe has not made the page" % title)
    if os.path.exists(standing_file(lg, key)) and os.path.samefile(path, standing_file(lg, key)):
        raise core.LedgerError("Nothing was written: %s is the copy that every pull writes over. Save your draft under another name, first line included" % (
            os.path.relpath(path, lg.root)))
    text = core.read_text_file(lg, path)
    head = STANDING_LINE.match(text)
    if not head or not core.same_doc(head[2], url):
        raise core.LedgerError("Nothing was written: the first line of the draft does not say which version of “%s” it was made from. %s" % (title, again))
    body = text[head.end():].strip()
    if not body:
        raise core.LedgerError("Nothing was written: the draft has no text")
    now = exported_now(lg, url)
    if now is not None:
        if standing_digest(now) != head[3]:
            raise core.LedgerError("Nothing was written: “%s” has changed since the draft was made from it (%s). %s" % (title, head[1][:16].replace("T", " "), again))
        core.keep_base(lg, url, now)                      # write_back goes by it: what the draft was made from
    done = write_back(lg, url, body, "“%s”" % title, os.path.relpath(path, lg.root), replace)
    if lg.mode != "apply":
        return
    print("%s\n%s" % (written(done), url))
    read_back(lg, url)
    if base := core.base_of(lg, url):
        keep_standing(lg, key, url, base)


def last_block_before(xml, end_id):
    """Id of the last top-level block before end_id in a range fragment.

    --start-block-id and --end-block-id must be siblings. Lists come back as a
    <ul>/<ol> without an id around <li id=...>, so a list ends at its last <li>;
    an <excerpt top-block-id=...> wrapper stands for its top-level block.
    """
    root = ET.fromstring(xml)
    children = list(root)
    idx = next((i for i, c in enumerate(children) if c.get("id") == end_id or c.get("top-block-id") == end_id), None)
    if not idx:
        raise core.LedgerError("There is no content block between “%s” and “%s”" % (orgspec.STATUS, orgspec.LOG))
    prev = children[idx - 1]
    if prev.get("top-block-id"):
        return prev.get("top-block-id")
    if prev.get("id"):
        return prev.get("id")
    items = [c for c in prev if c.get("id")]
    if prev.tag in ("ul", "ol") and items:
        return items[-1].get("id")
    raise core.LedgerError("The block before “%s” (<%s>) has no block id; replace the status block on the web" % (orgspec.LOG, prev.tag))


def status_block(lg, item_id, path):
    it = lg.item(item_id)
    names, seq, owner = core.doc_owner(lg, it)
    core.must_be(lg, "replace the status block of #%s" % item_id, names=names, roles=STATUS_ROLES, seq=seq, why="the status block is written by %s, the router or the entry" % owner)
    url = lg.doc_url(item_id, it)
    with open(path, encoding="utf-8") as f:
        content = f.read()
    if not content.lstrip().startswith("## " + orgspec.STATUS):
        content = "## %s\n\n%s" % (orgspec.STATUS, content)
    heads = core.heading_ids(lg, url)
    start = next((b for b, t in heads if t == orgspec.STATUS), None)
    end_head = next((b for b, t in heads if t == orgspec.LOG), None)
    if lg.mode == "offline":
        start, end = start or "<block_id of the heading of the status block>", "<block_id of the block before the activity log>"
    else:
        if not start or not end_head:
            raise core.LedgerError("The main document lacks the heading “%s” or the heading “%s”" % (orgspec.STATUS, orgspec.LOG))
        rng = lg.lark("docs", "+fetch", "--doc", url, "--scope", "range", "--start-block-id", start,
                      "--end-block-id", end_head, "--detail", "with-ids")
        end = last_block_before(core.doc_content(rng), end_head) if rng is not None else "<block_id of the block before the activity log>"
    lg.lark("docs", "+update", "--doc", url, "--command", "block_replace", "--start-block-id", start,
            "--end-block-id", end, "--doc-format", "markdown", "--content", "-", write=["the section %s" % orgspec.STATUS], stdin=content)


def whole_document(content):
    """The answer to a read of a whole document as one element: lark-cli gives the title and the top-level
    blocks side by side, with nothing around them."""
    return content if content.lstrip().startswith("<fragment") else "<fragment>%s</fragment>" % content


def opening_blocks(xml, end_id):
    """(first block, last block before end_id) of a document read whole (whole_document): the blocks
    `docs.py revise` replaces. A list is its <li> blocks; an <excerpt> stands for its top block."""
    root = ET.fromstring(xml)
    children = [c for c in root if c.tag != "title"]
    if not children or children[0].get("id") == end_id or children[0].get("top-block-id") == end_id:
        raise core.LedgerError("The main document has no content block before the heading “%s”" % orgspec.STATUS)
    head = children[0]
    first = head.get("top-block-id") or head.get("id")
    if not first and head.tag in ("ul", "ol"):
        first = next((c.get("id") for c in head if c.get("id")), None)
    if not first:
        raise core.LedgerError("The first block of the main document (<%s>) has no block id; replace the opening of the main document on the web" % head.tag)
    return first, last_block_before(xml, end_id)


def title_block(whole):
    """(block id, text) of the title of a document read whole. The title is a block of its own whose id is the
    document's; replacing it renames the document and, with it, its node in the knowledge space."""
    m = re.search(r"<title(?:\s+[^>]*?\bid=\"([^\"]+)\")?[^>]*>(.*?)</title>", core.doc_content(whole), re.S)
    found = core._find(whole, ("document_id",)) if isinstance(whole, dict) else None
    return (m.group(1) if m and m.group(1) else found), (html.unescape(m.group(2)) if m else None)


def revision_body(lg, d, link, day):
    """What the next version writes of a main document: what upload writes of the draft, with what was settled before a decision
    as the ledger has it now, and nothing from Status block on (the document keeps its own Status block and Activity log); day is the day of this
    version."""
    body = core.new_document(lg.spec, d, d.kind, day, ledger.settled_section(lg, d.data) if d.pid == "decision" else "", link)[1]
    return above_status(body).rstrip("\n") + "\n"


def refuse_files(lg, d, item_id, rec):
    """Two files are the next version of a work item when they are its own, go on from the version it has, and keep the kind, the
    flow, the source task and the type it was registered with (rec, its receipt). LedgerError names each key that says otherwise."""
    said, was, version, lines = d.data, rec["data"], (rec.get("script") or {}).get("version") or 1, []
    if said.get("work_item") != int(item_id):
        lines.append("work_item: it says %s; write %s, if these are the files of #%s" % (json.dumps(said.get("work_item")), item_id, item_id))
    if d.version != version:
        lines.append("version: these files go on from version %d, and #%s is at version %d, written from %s. Put into them what that version "
                     "says, then write %d" % (d.version, item_id, version, (rec.get("revisions") or [rec])[-1]["draft"], version))
    for key in ("flow", "source_task") if said["kind"] == was["kind"] else ("kind",):
        if said.get(key) != was.get(key):
            line = "%s: write %s, as #%s was registered" % (key, json.dumps(was.get(key)), item_id)
            if key == "source_task":
                line += ("; the scribe changes which task it goes on from: %sworkitem.py update %s --set task_ref=<ID> --apply" % (RUN, item_id) if was["kind"] == "task" else
                         "; its document is in the nodes of that task. " + core.OTHER_TASK)
            lines.append(line)
    wid = item_data.item_type(lg.spec, said)
    if said["kind"] == was["kind"] and wid != rec["type"]:
        lines.append("from, to: they make it a %s, and #%s is a %s" % (lg.spec.term("wi", wid), item_id, lg.spec.term("wi", rec["type"])))
    if lines:
        raise core.LedgerError("Nothing was written. The two files are not the next version of #%s; for another matter, write a new draft and upload it:\n  %s" % (
            item_id, "\n  ".join(lines)))


def revise(lg, item_id, path, note, replace=False):
    """Put the next version of a package in place: the main document's opening, up to its Status block heading,
    becomes the draft, block by block (write_back), and Activity log gets a line
    “<tag> Version N (date): <what changed>”. The document keeps its link and identity; earlier versions stay in
    the document's history. Checked first: the two files are the work item's own, the same ones or copies, and go on from the
    version it has (refuse_files), a decision is still To decide and any other item is not
    closed. Any claimed session revises (1.1.6), under its own tag; two revisions stay the owner's (doc_owner):
    of a decision, which is revised only while it waits and whose frozen actions and urgency follow at once, and
    of a draft that names another sender, which hands the sender's part on. The opening is not
    written when somebody edited it on the web since it was last written; --replace writes all the same. Then the document's
    opening is replaced and the line is added to Activity log, unless it is there already; the receipt and the local decision
    state follow last. A step that
    fails says what is already written; the same command run again goes on from there and adds no second
    line. A sheet's note is printed as a `workitem.py comment` for the scribe (1.2.0): the task keeps why its sheet changed, a
    change of conditions within the threshold among them. Nothing is sent to the researcher: the queue shows the new version
    when they come.

    The script counts the version and writes it into the data file (1.3.0). The receipt takes the author's new keys as data;
    of script, the scripts' own keys, the version alone changes. The work item is not written here (1.1.0: only the scribe
    writes work items): both go into it, with its name and the teams on it, by the one command printed for the
    scribe, `workitem.py update <ID> --data`, or with the scribe's next write of the item. Once Refine idea of a general task is
    confirmed, who does each step, which steps are skipped and the code repository go in by that command alone, with --by and --note:
    it is printed with them while the one-pager and the scripts' own keys differ in one of the three."""
    spec = lg.spec
    if not (note or "").strip():
        raise core.LedgerError("A revision says what it changes: --note '<what changed>', which goes into the activity log")
    item_id = core.item_id_of(item_id)
    rec, rel = core.receipt_of(lg, item_id), os.path.relpath(path, lg.root)
    if rel.endswith(".json"):
        raise core.LedgerError("Nothing was written: %s is the data file of a draft, and the command takes the text beside it. Run %sdocs.py revise %s %s.md "
                               "--note '<what changed>' --apply" % (rel, RUN, item_id, os.path.splitext(rel)[0]))
    if not rec:
        raise core.LedgerError("Nothing was written: there is no registration receipt of #%s in this project, so nothing here tells which version two files would "
                               "go on from. Check the ID. Registered here, and the receipt is gone: run %sdocs.py pull %s --apply first; one that "
                               "another project registered is revised there" % (item_id, RUN, item_id))
    core.refuse_unfinished(lg, rec)
    d = core.package(spec, path)
    sheet = d.kind
    if d.pid == "delivery":
        raise core.LedgerError("Nothing was written: a delivery is no main document. Run %sdocs.py upload %s --apply: once one of its files has changed it goes "
                               "up as the next version, in a document of its own" % (RUN, rel))
    refuse_files(lg, d, item_id, rec)
    wid = sheet or core.work_item_type(lg, d)
    core.new_item_sequence(lg, d, wid)                 # who may send it stands for each version
    it = lg.item(item_id)
    names, seq, owner = core.doc_owner(lg, it, d)
    sender = "from_sequence" if wid == "cross_request" else "sender"
    new_sender = it is not None and (lg.text_of(it, sender) or "").strip() != spec.term("seq", d.sender_seq)
    if it is None:                                     # nothing is known of an item that cannot be read
        core.must_be(lg, "revise the main document of #%s" % item_id, names=names, seq=seq, why="this document is written by %s; ask that session to revise it" % owner)
    elif wid == "decision":
        core.must_be(lg, "revise the main document of #%s" % item_id, names=names, seq=seq,
                     why="a decision that waits to be decided is revised only by its author %s: a change to it changes the actions on hold and the urgency too" % owner)
    elif new_sender:
        core.must_be(lg, "revise the main document of #%s" % item_id, names=names, seq=seq,
                     why="this version names another sender, which hands the document over, and only %s, which writes it now, does that" % owner)
    else:
        core.must_be(lg, "revise the main document of #%s" % item_id, any_claim=True)
    me = lg.caller or {}
    mine = not me or any(core.same_session(me.get("name"), n) for n in names) or bool(seq) and me.get("sequence") == seq and me.get("rank") == 1
    nodes = []
    if it is not None:
        pending = lg.state("decision", "pending")
        if wid == "decision" and it["state"] != pending:
            raise core.LedgerError("#%s is “%s” now: a decision can be revised only while it is “%s”; to change what the researcher has decided, write another decision" % (item_id, it["state"], pending))
        if it["state"] in core.closed_states(lg):
            raise core.LedgerError("#%s is “%s” already: a closed work item is not revised any more" % (item_id, it["state"]))
        nodes = lg.flow_nodes(item_id) if sheet else []
        if nodes and nodes[0]["status"] != "doing":          # allowed from 1.0.10 on; the researcher answers for it
            at = next((n["name"] for n in nodes if n["status"] == "doing"), None)
            print("Reminder: #%s is past its first step “%s”%s: the documents settled in the later steps do not follow when the charter changes." % (
                item_id, nodes[0]["name"], " and is at “%s” now" % at if at else ""))
    d.version, date = d.version + 1, datetime.date.today().isoformat()
    title = orgspec.text("title.with_item", id=item_id, title=core.naming(spec, d, sheet)[1])
    as_read = {"data": d.data, "day": date, "sha256": core.text_digest(*core.new_document(spec, d, d.kind, date))}      # for write_back_data
    d.data = d.data | {"work_item": int(item_id), "version": d.version}
    kinds = core.receipt_kind(spec, wid, d)
    link = lg.item_url(wid, item_id)
    body = revision_body(lg, d, link, date)
    opening = item_data.opening(spec, d.data, date, link)
    show_opening(lg, opening)
    url = lg.doc_url(item_id, it)
    heads = core.heading_ids(lg, url)
    status = next((b for b, t in heads if t == orgspec.STATUS), None)
    retitle_to, whole = None, None
    if lg.mode == "offline":
        status = status or "<block_id of the heading of the status block>"
    else:
        if not status:
            raise core.LedgerError("The main document of #%s has no heading “%s”: revise replaces only a main document with a status block" % (item_id, orgspec.STATUS))
        # The whole document, not a range that names only its end: lark-cli (1.0.98) answers such a range with the
        # end block alone, and the id of the first block is known from no smaller read.
        whole = lg.lark("docs", "+fetch", "--doc", url, "--detail", "with-ids")
        doc_id, doc_title = title_block(whole) if whole is not None else (None, None)
        retitle_to = title if doc_id and doc_title is not None and doc_title.strip() != title else None
    logged, line_due = revision_logged(lg, url, heads, d.version, date), "the line on version %d in %s" % (d.version, orgspec.LOG)
    # a pull reads into that draft, not into a copy
    lg.reread = item_id if not replace and rel == (rec.get("revisions") or [rec])[-1].get("draft") else None
    lg.announce(*([TITLE_DUE] if retitle_to else []), *([] if logged else [line_due]))
    done = write_back(lg, url, body, "the opening of the main document of #%s" % item_id, rel, replace, status, whole)
    kept = read_back(lg, url, opening, "relink, and the next step of a general task, go by it: run %sdocs.py revise %s %s --note '<what changed>' --apply "
                     "once more, with the files as they are. It counts one version more" % (RUN, item_id, rel))
    up = next((r for r in core.receipts(lg, "upload-") if r.get("data") and core.same_doc(r.get("doc"), url)), None) if kept else None
    if up:                                        # the upload receipt has the opening as it reads now, for relink
        up_path = os.path.join(lg.root, up.pop("_file"))
        core.save_json(up_path, up | kept)
    if retitle_to:                                # the document's title, and its node's: one block, the document's own
        retitle(lg, url, retitle_to, whole)
    if not logged:
        lg.lark("docs", "+update", "--doc", url, "--command", "append", "--doc-format", "markdown", "--content", "-", write=[line_due],
                stdin=orgspec.text("log.revision", tag=lg.tag, version=d.version, date=date, note=note.strip()) + "\n")
    if lg.mode == "apply":
        revisions = list(rec.get("revisions") or []) + [{"version": d.version, "date": date, "note": note.strip(), "draft": rel, "at": core.now()}]
        # also one that a new version took out of the queue: it waits there until it is confirmed
        queue = kinds["queue"] or item_id in core.load_gates(lg.root)["pending"]
        authors = {k: v for k, v in d.data.items() if k not in spec.data_table()["written_back"]}
        core.update_receipt(lg, item_id, data=authors, script=(rec.get("script") or {}) | {"version": d.version}, revisions=revisions)
        if up:                                    # and the version: with the registration receipt gone a pull goes by it
            core.save_json(up_path, up | kept | {"data": authors, "version": d.version, "day": date})
        if wid == "decision" and queue:
            core.hold(lg, item_id, dict(kinds, queue=queue), rec.get("registered_at"), rec.get("rolled_back_at"))
        drifted = core.write_back_data(spec, path, as_read, item_id, d.version)      # the draft now names its item: it is not registered again
        if drifted:
            core.update_receipt(lg, item_id, draft_changed=True)
            print("Reminder: " + drifted)
        print("Revised: the opening of the main document of #%s is now version %d (under the same link); %s.%s\n%s" % (
            item_id, d.version, "the activity log has the line of this version already, and no other was added" if logged else "a line was added to the activity log",
            " The local state of the decision follows the new version." if wid == "decision" and queue else "", written(done)))
        if not mine:
            print("This document is written by %s: tell that session about this revision." % owner)
    else:
        print("Preview: the opening of the main document of #%s would become version %d, and a line would be added to the activity log." % (item_id, d.version))
    edited, ways = core.edited_data(lg, item_id, it) if it is not None else ([], "")
    if edited:                                        # the command below writes the field whole, and nobody would have been asked
        print("Reminder: the field %s of #%s has been changed since the scripts last wrote it:\n  %s\n%s" % (
            spec.field_name("script_data"), item_id, "\n  ".join(edited), ways))
    # 1.2.0: a sheet's note becomes a comment on its task, which the scribe writes like the fields: a change of
    # conditions within the threshold (budget, concurrency, steps) is such a revision, and takes no decision
    script, put_in = rec.get("script") or {}, "%sworkitem.py update %s --data --apply" % (RUN, item_id)
    if any(d.data.get(key) != script.get(key) for key in item_data.DECIDED_LATER) and core.settled_step(lg, wid, nodes):
        put_in = core.roster_command(item_id, d.data["from"])
    commands = [put_in] + (["%sworkitem.py comment %s --text %s --apply" % (
        RUN, item_id, core._quote(orgspec.text("comment.sheet_revised", sheet=spec.term("data", "sheet." + d.data["flow"]),
                                               version=d.version, by=me.get("name") or core.RESEARCHER, note=core.one_line(note))))] if sheet else [])
    what = "This version changes what is recorded on the work item" + (", and what the revision changed is to be recorded as a comment on the work item" if sheet else "")
    these, run = "this command" if len(commands) == 1 else "these two commands", "\n".join(commands)
    if is_entry(lg):                                   # 1.1.8: the entry asks the scribe through the router
        print(("%s. Only the scribe writes work items: give %s below to the router %s, which asks the scribe to run what you give; you do not go to the scribe.\n%s" if lg.mode == "apply"
               else "Preview: %s. After the revision, give %s below to the router %s, which asks the scribe to run what you give:\n%s") % (what, these, router_name(lg), run))
    else:
        print("%s. Only the scribe writes work items: send the scribe a 【%s】 and ask it to run %s below.\n%s" % (what, spec.term("msg", "register_request"), these, run)
              if lg.mode == "apply" else "Preview: %s. After the revision, ask the scribe to run this (send it a 【%s】):\n%s" % (what, spec.term("msg", "register_request"), run))
    return d.version


def revision_logged(lg, url, heads, version, date=None, link=None):
    """Does Activity log already have the line of this revision (“<tag> Version N (date): …”)? A run that failed
    after the line was added, or whose answer never came, is run again: the line is not added twice. Only the
    line revise writes counts: one that starts with the scribe's tag, at the start of a line or of a block
    (the answer may be Markdown or blocks in tags). Another session's note that names the version
    (“[Infra-coordinator] getting Version 2 ready (date): …”) is no such line. False when the section cannot be read, offline included.
    A process document's line (1.1.6, link) is “<tag> Working note, version N (date): [title](link)…”: several
    documents of one item have a version N, so the line is known by the document's link, whatever its day."""
    log = next((b for b, t in heads if t == orgspec.LOG), None)
    if not log or lg.mode == "offline":
        return False
    try:
        data = lg.lark("docs", "+fetch", "--doc", url, "--doc-format", "markdown", "--scope", "section", "--start-block-id", log)
    except core.LedgerError:
        return False
    tag = "".join(("\\\\?" if c in "[]+" else "") + re.escape(c) for c in lg.tag)      # a Markdown export may escape the brackets
    if link:
        token, some = re.search(r"/(?:wiki|docx)/([A-Za-z0-9]+)", link), r"[^\n]*"
        line = orgspec.text_re("log.process", tag=tag, version=str(version), date=r"[^\uff09)\n]*", signed="",
                               link=some + re.escape(token.group(1) if token else link) + some, under="", note="")
    else:
        line = orgspec.text_re("log.revision", tag=tag, version=str(version), date=re.escape(date), note="")
    return bool(re.search(r"(?:^|>)[ \t>*-]*" + line, core.doc_content(data), re.M))


def plan_at_hand(lg, item_id, it, me):
    """The receipt of the plan that what session me appends to a request is about: me is the coordinator that sent it, and is to agree to a plan that went up. It
    is the last one, or the one before when that has no answer yet: the step is not confirmed without it (workitem.check_opinion). None anywhere else."""
    wid = it and it.get("type")
    if wid != "same_seq":
        return None
    made, nodes = core.field_documents(lg, item_id, lg.label(wid, lg.key_of(wid, "plan_link"))), lg.flow_nodes(item_id)
    at = next((n for n in nodes if n["status"] == "doing"), None)
    if not made or not at or core.request_step(lg, wid, nodes, at) != "plan" or not core.responsible(lg, wid, it, at)[1](me):
        return None
    before = core.version_before(made, made[-1]["version"])
    return before if before and not before.get("said") else made[-1]


def append(lg, item_id, path):
    """Put the lines of a file at the end of a work item's main document, under Activity log. A session writes lines of its own there, the first with its
    tag. What the coordinator that sent a request thinks of the plan goes in with a line above it that the script writes (1.3.0): the version, the day, who."""
    with open(path, encoding="utf-8") as f:
        content = f.read()
    core.must_be(lg, "add to the activity log of #%s" % item_id, any_claim=True)
    it, me = lg.item(item_id), (lg.caller or {}).get("name") or core.RESEARCHER
    plan, line = plan_at_hand(lg, item_id, it, me), None
    if plan:
        lacks = item_data.before_confirm(lg.spec, "returned", {}, content)
        if lacks:
            raise core.LedgerError("Nothing was written. What you think of version %d of “%s” is to stand in %s:\n  %s" % (plan["version"], plan["field"], path, lacks[0]))
        line = orgspec.text("log.opinion", tag=lg.tag, document=plan["field"], version=plan["version"], date=core.now()[:10], by=me)
        content = "%s\n\n%s\n" % (line, content.strip())
    else:
        first = next((l for l in content.splitlines() if l.strip()), "")
        if not re.search(core.SESSION_TAG, first):
            raise core.LedgerError("The first line for the activity log has to carry a session tag, such as [Alg-coordinator]")
        mine = (lg.caller or {}).get("tag")
        if mine and mine not in first:
            raise core.LedgerError("The session tag in the first line for the activity log has to be your own, %s: a session records only its own handoffs" % mine)
    url, lines = lg.doc_url(item_id, it), "the lines in %s" % orgspec.LOG
    try:
        lg.lark("docs", "+update", "--doc", url, "--command", "append", "--doc-format", "markdown",
                "--content", "-", write=[lines], stdin=content)
    except core.WriteMaybeDone:
        lg.look = lines, [], None
        core.keep_said(lg, plan, line)                  # when it is there, the command is not to run again
        raise
    core.keep_said(lg, plan, line)
    if plan:
        print(("What you think of version %d of “%s” is in “%s” of #%s. Tell the session that wrote the plan to read it there." if lg.mode == "apply" else
               "Preview: with --apply this goes into “%s” of #%s as what you think of version %d of “%s”.") % (
                   (plan["version"], plan["field"], orgspec.LOG, item_id) if lg.mode == "apply" else (orgspec.LOG, item_id, plan["version"], plan["field"])))


def item_line(up, content, line):
    """The block of the work item's line in a main document: among as many blocks as the opening had, the one
    that reads as it did after the upload (the receipt up), or as line, what relink writes there: a run whose read back
    failed is run again. None when neither is there."""
    was = next(e["text"] for e in up["opening"] if e["key"] == "work_item")
    blocks = (doc_blocks.xml_blocks(content) or [])[:len(up["opening"])]
    return next((b for b in blocks if b["text"] == was or doc_blocks.plain(b["text"]) == doc_blocks.plain(line[2:])), None)


def item_in(markdown, line):
    """The list item of an exported document that says what line does, as it is written there; None when there is none."""
    says = doc_blocks.md_skeleton("item", line)
    return next((text for kind, text in doc_blocks.md_blocks(markdown) if kind == "item" and doc_blocks.md_skeleton(kind, text) == says), None)


def relink(lg, item_id):
    """Put the work item into its main document: its ID with the link to it into the line Work item, and
    “#<ID> | ” in front of the title. The author runs it once the scribe has registered the item (the
    document is uploaded before the item exists, so it carries neither); the next revision does the same for a
    document nobody relinked. The block is replaced in place: the document keeps its identity and link. The line is known
    by the opening its upload receipt keeps, not by its name (item_line), and the receipt then has what the line reads
    now. So does the copy the next version is held against, and only that line of it:
    what somebody has edited in the document since it went up is still found then."""
    item_id = core.item_id_of(item_id)
    it = lg.item(item_id)
    core.must_be(lg, "change the main document of #%s" % item_id, any_claim=True)      # 1.1.6: it writes an ID the ledger already has, nothing else
    url = lg.doc_url(item_id, it)
    data, name = lg.lark("docs", "+fetch", "--doc", url, "--detail", "with-ids"), lg.spec.term("data", "work_item")
    if data is None:
        lg.lark("docs", "+update", "--doc", url, "--command", "block_replace", "--start-block-id", "<block_id of the line “%s”>" % name,
                "--end-block-id", "<the same block_id>", "--doc-format", "markdown", "--content", "-", write=True,
                stdin="- %s\n" % orgspec.text("opening.line", name=name, value="#%s" % item_id))
        return
    link = lg.item_url(it["type"], item_id) if it.get("type") else None
    up = next((r for r in core.receipts(lg, "upload-") if r.get("opening") and core.same_doc(r.get("doc"), url)), None)
    if not up:                                         # a revision was not read back, or the upload receipt is gone
        rec = core.receipt_of(lg, item_id)
        raise core.LedgerError("Nothing was written: nothing here says how the opening of %s reads, so its line “%s” cannot be told from the text. If that line "
                               "has #%s already, nothing is left to do; if not, %s" % (url, name, item_id, "%sdocs.py revise %s %s --note '<what changed>' --apply writes it" % (
                                   RUN, item_id, (rec.get("revisions") or [rec])[-1]["draft"]) if rec else "run %sdocs.py pull %s --apply first" % (RUN, item_id)))
    was = next(e for e in up["opening"] if e["key"] == "work_item")
    fixed = dict(item_data.opening(lg.spec, dict(up["data"], work_item=int(item_id)), up["day"], link))["work_item"]
    hit = item_line(up, core.doc_content(data), fixed)
    if not hit:
        raise core.LedgerError('Nothing was written: the line "%s" is not in the opening of %s any more, somebody changed it on the web. '
                               "Put it back there, then run this command again" % (was["text"], url))
    block, done = hit["id"], doc_blocks.plain(hit["text"]) == doc_blocks.plain(fixed[2:])
    _, current = title_block(data)
    renamed = current is not None and not re.fullmatch(orgspec.text_re("title.with_item", id="#?%s" % item_id, title=".*"), current.strip())
    lg.reread = item_id
    lg.announce(*([TITLE_DUE] if renamed else []))
    if done:
        print("The main document of #%s has its ID already; nothing was changed." % item_id)
    else:
        lg.lark("docs", "+update", "--doc", url, "--command", "block_replace", "--start-block-id", block, "--end-block-id", block,
                "--doc-format", "markdown", "--content", "-", write=["the line “%s” in the text of the document" % name], stdin=fixed + "\n")
        print(("Wrote #%s into the line “%s” of the main document." if lg.mode == "apply" else "Preview: this would write #%s into the line “%s” of the main document.") % (item_id, name))
    kept = core.base_of(lg, url) if lg.mode == "apply" else None
    if kept:                                           # the line in it as Feishu exports it now, and nothing else
        old, new = item_in(kept, was["text"]), item_in(export_of(lg, url), fixed)
        if old and new:
            core.keep_base(lg, url, kept.replace(old, new, 1))
    if lg.mode == "apply":
        if not done:
            hit = item_line(up, core.doc_content(lg.lark("docs", "+fetch", "--doc", url, "--detail", "with-ids")), fixed) or hit
        was["text"] = hit["text"]
        core.save_json(os.path.join(lg.root, up.pop("_file")), up)
    if renamed:
        retitle(lg, url, orgspec.text("title.with_item", id=item_id, title=core.bare_title(current.strip())), data)


def keep_tenant(lg, node, out=None):
    """1.2.0: the tenant domain the knowledge space's link is made of (ids.json wiki.tenant_domain), kept while the
    scribe builds the knowledge-base nodes; until then it came from the first document, the project task init
    registered, and init registers none now. +node-create answers without a link (lark-cli 1.0.98) and so does
    +node-get, so the node's metadata is read once for one: drive metas batch_query with with_url answers with the
    tenant's own host (drive +inspect rebuilds www.feishu.cn, 2026-12-17). Nothing is read once the domain is
    known, nor outside --apply."""
    if lg.tenant or lg.mode != "apply":
        return
    got = out
    link = core._find(out, ("url",)) if out else None
    if not link:
        got = lg.lark("drive", "metas", "batch_query", "--data", json.dumps(
            {"request_docs": [{"doc_token": node, "doc_type": "wiki"}], "with_url": True}))
        link = core._find(got or {}, ("url",))
    if not re.match(r"https?://[^/\s]+/", link or ""):
        raise core.LedgerError("The information of the node %s has no link, so the link of the knowledge space is not recorded yet (it needs the tenant domain). Run %sdocs.py ensure-node all --apply again: "
                               "when all nodes are there, it only reads the information of one node. Feishu answered: %s" % (node, RUN, json.dumps(got, ensure_ascii=False)[:300]))
    lg.remember_tenant(link)
    print("The tenant domain %s is recorded in .solo-lab/feishu/ids.json: the link of the knowledge space is https://%s/wiki/space/%s." % (
        lg.tenant, lg.tenant, (lg.ids.get("wiki") or {}).get("space_id") or "<space_id>"))


def opening(lg, key):
    """What a standing document says about itself (1.3.0): who writes on the page, and what each entry has. Appended when the document has no text yet;
    one with a word in it is somebody's, and is left alone."""
    title, token = lg.spec.term("node", key), (lg.nodes.get(key) or {}).get("node_token")
    if not (token and lg.tenant):                          # a preview of a node that is not there yet
        return
    url, due = lg.wiki_url(token), "the opening of “%s”" % title
    if export_of(lg, url).strip():
        return
    with open(orgspec.template_path(key + ".md"), encoding="utf-8") as f:
        lg.lark("docs", "+update", "--doc", url, "--command", "append", "--doc-format", "markdown", "--content", "-", write=[due], stdin=f.read())
    print("%s: %s" % ("Written, %s" % due if lg.mode == "apply" else "Preview: with --apply, %s is written" % due, url))


def ensure_node(lg, key):
    """Make a node at the top of the knowledge space, or take the one that is there. One of the standing documents also gets its opening."""
    make_node(lg, key)
    if key in lg.spec.rules["docs_tree"]["standing"]:
        opening(lg, key)


def make_node(lg, key):
    core.must_be(lg, "make knowledge base nodes", roles=(SCRIBE_ROLE,), why="the scribe makes the nodes of the knowledge base")
    if (lg.nodes.get(key) or {}).get("node_token"):
        print("The node %s is there: %s" % (key, lg.nodes[key].get("node_token")))
        keep_tenant(lg, lg.nodes[key]["node_token"])
        return
    if key not in lg.spec.node_keys():
        raise core.LedgerError("Nothing was written: the knowledge base has no node %s. Its nodes: %s" % (key, ", ".join(lg.spec.node_keys())))
    title, space, parent = lg.spec.term("node", key), core.wiki_space(lg), None
    found = core.existing_node(lg, space, parent, key, title)
    if found:                                          # the space already has it: record it, do not create a second
        token, current = found
        record = {"title": current or title, "node_token": token, "obj_token": None}
        out = None
        print("The knowledge space has the node %s already (%s); it is used, and no other is made." % (key, token))
    else:
        out = core.create_node(lg, space, parent, title)
        record = None
    if lg.mode == "apply":
        if record is None:
            token = core._find(out, ("node_token",))
            if not token:
                raise core.LedgerError("The node was made, but the output has no node_token: %s; look at it on the web, and do not run this again" % json.dumps(out, ensure_ascii=False)[:300])
            record = {"title": title, "node_token": token, "obj_token": core._find(out, ("obj_token",))}
        path = os.path.join(lg.root, project_paths.HOME, "feishu", "ids.json")
        ids = core.load_json(path, {})
        ids.setdefault("wiki", {}).setdefault("nodes", {})[key] = record
        core.save_json(path, ids)
        lg.nodes[key] = record                         # a child created next in the same run finds it
        cache = getattr(lg, "_node_listing_cache", None)
        if cache is not None and out is not None and (space, parent) in cache:
            cache[(space, parent)].append(record)
        if out is not None:
            print("The node %s is made: %s, recorded in .solo-lab/feishu/ids.json." % (key, record["node_token"]))
        else:
            print("Recorded in .solo-lab/feishu/ids.json.")
        keep_tenant(lg, record["node_token"], out)


def ensure_all_nodes(lg):
    """The whole node skeleton. Nodes already recorded, or already in the space under the same title, are kept."""
    lg._node_listing_cache = {}  # One listing per parent, only within this locked transaction.
    try:
        for key in lg.spec.node_keys():
            ensure_node(lg, key)
    finally:
        del lg._node_listing_cache


def number(text):
    value = float(text)
    return int(value) if value.is_integer() else value     # 5 in the document, not 5.0


REPLACE = "write although the document has been edited on the web: only the blocks that differ from the draft"


def main(argv=None):
    ap, sub = core.parser("Write the package documents of the agent organisation")
    p = sub.add_parser("upload"); p.add_argument("draft")
    p.add_argument("--doc", help="when it is not certain whether the last run made the document: the link of the one that was made, or new to make another")
    p.add_argument("--replace", action="store_true", help=REPLACE)
    p.add_argument("--apply", action="store_true")
    p = sub.add_parser("attach"); p.add_argument("id"); p.add_argument("field"); p.add_argument("file")
    p.add_argument("--eval-set-version", help="with an eval protocol: " + TAKES["eval_set_version"])
    p.add_argument("--approves", help="with a code spec: " + TAKES["approves"])
    p.add_argument("--cost-cap-usd", type=number, help="with a code spec, in the flow General: " + TAKES["cost_cap_usd"])
    for key, what in (("input_output", "a code spec"), ("how_it_runs", "a code spec"), ("passing", "a code spec"), ("acceptance", "an implementation plan"), ("environment", "an implementation plan")):
        p.add_argument(core.flag_of(key), help="with %s, in the flow General: %s" % (what, TAKES[key]))
    p.add_argument("--replace", action="store_true", help="go on although the version before this one has been edited on the web")
    p.add_argument("--doc", help="when nobody heard whether the document was made: its link, or new to make it")
    p.add_argument("--apply", action="store_true")
    p = sub.add_parser("page"); p.add_argument("id"); p.add_argument("file")
    place = p.add_mutually_exclusive_group()
    place.add_argument("--field", help="the document field that this material explains: its identifier, name or field_key")
    place.add_argument("--kind", choices=("report", "handover"), help="of a project task: a report goes into “Results”, what somebody takes over from "
                       "into “Handoffs”; without it the document goes into “Working notes”")
    p.add_argument("--note", required=True, help="what this version says, for the activity log")
    p.add_argument("--doc", help="when it is not certain whether the last run made the document: the link of the one that was made, or new to make another")
    p.add_argument("--replace", action="store_true", help=REPLACE)
    p.add_argument("--apply", action="store_true")
    p = sub.add_parser("revise"); p.add_argument("id"); p.add_argument("draft")
    p.add_argument("--note", help="what this version changes, for the activity log; of a charter it is also recorded as a comment on the work item. A standing document takes none")
    p.add_argument("--replace", action="store_true", help=REPLACE)
    p.add_argument("--apply", action="store_true")
    for name in ("status-block", "append"):
        p = sub.add_parser(name); p.add_argument("id"); p.add_argument("--file", required=True); p.add_argument("--apply", action="store_true")
    p = sub.add_parser("relink"); p.add_argument("id"); p.add_argument("--apply", action="store_true")
    p = sub.add_parser("brief"); p.add_argument("file", help="the draft path of the quick decision; with --words and --package also the link of its document once it is uploaded")
    p.add_argument("--doc", help="when it is not certain whether the last run made the document: the link of the one that was made, or new to make another")
    p.add_argument("--words", help="the researcher's words, written back into the document")
    p.add_argument("--promote", help="goes with --words: yes or no")
    p.add_argument("--package", action="store_true", help="make the draft of the decision package for the promotion")
    p.add_argument("--replace", action="store_true", help=REPLACE)
    p.add_argument("--apply", action="store_true")
    p = sub.add_parser("pull"); p.add_argument("ref", help="a draft that was uploaded, by its path or the link of its document, or the ID of a registered work item, "
                                         "or a standing document: constraints, api_docs, releases, which needs no --apply")
    p.add_argument("--apply", action="store_true")
    p = sub.add_parser("ensure-node"); p.add_argument("key"); p.add_argument("--apply", action="store_true")
    lessons.add_parser(sub)
    rulebook.add_parser(sub)
    return core.run(ap, argv, run_command)


def run_command(lg, args):
    standing = lg.spec.rules["docs_tree"]["standing"]
    if args.cmd == "pull" and args.ref in standing:
        pull_standing(lg, args.ref)
    elif args.cmd == "revise" and args.id in standing:
        revise_standing(lg, args.id, args.draft, args.replace)
    elif args.cmd == "upload":
        upload(lg, args.draft, args.doc, args.replace)
    elif args.cmd == "pull":
        pull(lg, args.ref)
    elif args.cmd == "attach":
        attach(lg, args.id, args.field, args.file, args.replace, args.doc, **{key: getattr(args, key) for key in core.GIVEN_FLAGS})
    elif args.cmd == "page":
        page(lg, args.id, args.file, args.note, args.field, args.doc, args.replace, args.kind)
    elif args.cmd == "revise":
        revise(lg, args.id, args.draft, args.note, args.replace)
        if lg.mode == "apply" and core.receipt_of(lg, str(args.id).lstrip("#")).get("type") == "cross_request":
            print("Cross-team request: tell the router %s about this revision (unless the router made it)." % lg.spec.rules["naming"]["fixed_sessions"]["pmo-router"])
    elif args.cmd == "status-block":
        status_block(lg, args.id, args.file)
    elif args.cmd == "append":
        append(lg, args.id, args.file)
    elif args.cmd == "relink":
        relink(lg, args.id)
    elif args.cmd == "brief":
        brief(lg, args.file, args.doc, args.words, args.promote, args.package, args.replace)
    elif args.cmd == "lesson":
        lessons.run(lg, args)
    elif args.cmd == "rule":
        rulebook.run(lg, args)
    elif args.cmd == "ensure-node":
        if args.key == "all":
            ensure_all_nodes(lg)
        else:
            ensure_node(lg, args.key)


if __name__ == "__main__":
    sys.exit(main())
