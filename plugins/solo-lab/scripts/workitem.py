#!/usr/bin/env python3
"""Write work items (Feishu Project). For the scribe only: with --apply the script asks who runs it (may_write).
The commands print what they would do first; nothing is written without --apply.

    workitem.py register <draft> [--set f=v ...] [--resume]
                                            request package / decision package / charter: work item + main document; a
                                            decision whose default action names an option is decided at once; a
                                            project task gets seven nodes under its main document first, and
                                            goes into Next tasks of the one it goes on from
    workitem.py reply <draft>               delivery package: document under the request it answers, delivery package field;
                                            handed in again after changes, its version one higher
    workitem.py confirm <ID> --by <session name> [--set f=v ...] [--option OPTION] [--executor SESSION] [--note N] [--node NODE]
                                            finish the step the item is at; on a decision's Decide step,
                                            --option records the option picked and --executor hands the
                                            decision to a session in place of the executor its draft names;
                                            --note becomes a comment; what the sender of a request says of the plan it
                                            agrees to or the delivery it accepts goes into Activity log of the request
                                            package, and a delivery is not accepted without it (1.3.0); the
                                            first step of a general task takes what the researcher said in it,
                                            and from Refine idea on it goes past the steps the one-pager leaves out;
                                            one that asks for an approval leaves on its source task what was
                                            approved;
                                            --node with a step that is confirmed makes up what a run that stopped
                                            halfway had not come to; a decision that is decided needs no --node for
                                            it, and when it asks for an approval, --note with what the researcher
                                            says now records the approval anew
    workitem.py confirm <ID>                take a general task past the step it is at, one that its one-pager leaves
                                            out, and past those after it: nobody asks for them
    workitem.py send-back <ID> --by researcher --note '<their words>'
                                            the researcher does not approve a decision: it waits for its author's next version
    workitem.py overturn <ID> --by researcher --note '<their words>'
                                            the researcher takes back what they decided: what the decision approved
                                            is withdrawn, then it waits for them again; of a project task, what
                                            they approved by finishing Write spec on the web page
    workitem.py deprecate <ID> --by researcher --note '<their words>'
                                            the researcher drops a decision, or says that one they made no longer counts
    workitem.py rollback <ID> --to <node> --reason R --by <session name> [--keep <step,step>]
    workitem.py forward <ID> --by <session name>  after a project task's roll-back, confirm the steps from the one it
                                            is at up to the fast-forward point, with what they hold
    workitem.py archive <ID>                move the main document subtree to “Archived tasks”/<team>, then finish the last step
    workitem.py update <ID> --set f=v [...] [--by <session name> --note N]
                                            an empty value clears a field; the output of a step already
                                            confirmed takes --by and --note, and the note becomes a comment
    workitem.py update <ID> --data          put its next version (docs.py revise) into the item, or put back what
                                            somebody changed in SoloLab data: what the receipt has goes in whole.
                                            With --by <session name> --note N also who does each step of a general task
                                            and which steps are skipped, once Refine idea is confirmed
    workitem.py comment <ID> --text T

Every command names what it is about to write before its first write goes out, and stops at the first one that fails: core.run
then says what is in Feishu, what may be and what is not, and which commands go on from there (ledger_core.halted).

`confirm` asks the space what the current node still lacks, writes the --set values, confirms the
node and reads it back. A link field may be given a local file, --set spec_doc=@.solo-lab/spec/spec.md: confirm and
update upload it as a document under the work item's main document and write its link.
Four checks are the scripts' own. A step whose form requires the signature is confirmed once the task keeps
what the researcher approved with it, and the command fills the signature in. Once a task is signed, confirm and
update change none of the fields the contract freezes, nor the signature (1.2.0); the web page
cannot be stopped, so at that step and before the one that requires the conclusion the two documents, the version of the
eval set and the total budget are held against that approval (ledger_core.signature_due, 1.3.0).
Refine idea of a general task puts who does each step, which steps are skipped and the code repository into its SoloLab data,
once they hold (roster_due, 1.3.0). They may be edited on its one-pager too, so confirm, forward and archive
read those lines first and stop when they are not what the scripts wrote, or go by (1.3.0). So does every command that writes
an item's fields or moves it on, when somebody changed its field SoloLab data (up_to_date).
A roll-back is asked for by whoever accepts the step the item is at. Of a project task it says which steps after the one
gone back to are not done again (--keep), and that stays in its SoloLab data (1.3.0): the required fields of the steps
to be done again are cleared, and a comment says why; elsewhere those of every step it undoes. forward then
confirms the steps whose output stands, the signature's too while nothing that was signed has changed.

Package documents are written with docs.py, the ledger is read with ledger.py; what the three share is
in ledger_core.py.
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
import pool  # noqa: E402
import space  # noqa: E402
import rulebook  # noqa: E402
import ledger_core as core  # noqa: E402
import item_data  # noqa: E402
import project_paths  # noqa: E402

NODE_STATUS = {"doing": "in progress", "finished": "done", "not_started": "not started"}
ASKED_BY_RESEARCHER = "researcher"                     # --by for what the researcher asked, whatever the term file calls them


def created_id(out, what):
    """The work item id in a `workitem create` answer; stop if there is none.

    Only work_item_id (anywhere), or an id at the top level or directly under data:
    a nested id may belong to the template or the project.
    """
    item_id = core._find(out, ("work_item_id",))
    if item_id in (None, "") and isinstance(out, dict):
        data = out.get("data") if isinstance(out.get("data"), dict) else {}
        item_id = out.get("id") or data.get("id")
    if item_id in (None, ""):
        raise core.WriteMaybeDone("%s: it was made, but the output has no work item ID: %s; look on the web, and do not run this again" % (
            what, json.dumps(out, ensure_ascii=False)[:300]))
    return str(item_id)
EXISTING_GONE = ("register --existing is gone: a charter is revised in place, as a package is, and the link of the document stays. Run "
                 "docs.py revise %s <revised draft> --note '<what changed>' --apply")


def check_receipt(lg, path, resume):
    """The receipt to continue from with --resume; None for a fresh registration."""
    rec = core.find_receipt(lg, path)
    if not rec:
        if resume:
            raise core.LedgerError("There is no registration receipt of this draft: leave --resume out")
        return None
    item_id = rec.get("work_item_id")
    if rec.get("status") == "registered":
        raise core.LedgerError(core.ALREADY_REGISTERED % (item_id, rec["_file"], item_id))
    if not resume:
        raise core.LedgerError("The last run made the work item #%s and did not come to its end (it stopped at filling in the fields and the registration comment). Put right what stopped it, then add --resume to go on; no second one is made" % item_id)
    try:
        it = lg.item(item_id)
    except core.LedgerError as e:
        raise core.LedgerError("The work item #%s of the receipt cannot be read any more (%s). If it was deleted, delete the receipt %s and register again" % (
            item_id, str(e)[:pool.ERROR_SHOWN], rec["_file"]))
    if rec.get("field"):                                # without it the data never read back as written: it is written again
        core.refuse_edited_data(lg, item_id, it)
    return rec


def decision_options(lg, item_id):
    """A decision's options as registered or revised: the local decision state first, then the receipt.
    None when neither has them (registered in another project)."""
    entry = core.load_gates(lg.root)["pending"].get(str(item_id))
    if entry and entry.get("options") is not None:
        return entry["options"]
    return core.decision_receipt(lg, item_id).get("options")


def chosen_option(options, option, item_id):
    """The option --option names, checked against the decision's options table; {"name": "None"} when the
    researcher picked none of them; None when --option is left out. One is also named by
    its letter alone, its key, which is what the field SoloLab data takes. The option is a record only: it goes
    into the receipt and a comment, and nothing is released by it."""
    if option is None:
        return None
    option = option.strip()
    if option == orgspec.NOTHING:
        return {"key": "none", "name": orgspec.NOTHING, "approach": "", "irreversible": []}
    hit = next((o for o in options or [] if option in (o.get("name"), o.get("key"))), None)
    if hit:
        return hit
    if not options:
        raise core.LedgerError("No table of options is recorded for #%s (the package says that there are none, or it was not registered in this project): leave --option out, and write what the researcher decided into --set decided_text"
                          % item_id)
    raise core.LedgerError("The options of #%s have no “%s”; there are: %s. When the researcher took none of the table, write --option None, or leave --option out" % (
        item_id, option, ", ".join(o.get("name", "") for o in options)))


def changed_executor(lg, value, item_id):
    """The session `confirm --executor` hands a decision to (orgspec.read_executor): a sequence's coordinator, the entry or the
    router. Researcher is refused: what the researcher is to do by hand has to be in the draft, so that takes a new version."""
    if value is None:
        return None
    who, why = orgspec.read_executor(lg.spec, value)
    if who == core.RESEARCHER:
        raise core.LedgerError('--executor takes a session. For the researcher to carry #%s out, ask its author for the next version, with "executor": "researcher" '
                               "and what the researcher has to do by hand in researcher_action; confirm it after that" % item_id)
    if not who:
        raise core.LedgerError("--executor says “%s”: %s" % (value, why))
    return who


# The keys a decision has in SoloLab data once the researcher has decided it or sent it back, for one that waits for them: put_data takes them out.
UNDECIDED = {"decided_by": None, "decided_at": None, "option": None, "sent_back": None, "dropped": None}


def new_data(lg, item_id, data, script):
    """The keys of script that the field SoloLab data does not have yet; None when there is nothing to write into it: no such key and no
    data, or an item the scripts did not register, of which nothing is kept there."""
    rec = core.receipt_of(lg, item_id) if script or data else {}
    held = rec.get("script") or {}
    new = {key: value for key, value in script.items() if held.get(key) != value}
    return new if rec.get("data") and (new or data) else None


def fields_due(lg, item_id, wid, fields, data=None, **script):
    """What write_fields, given the same, goes by in the lists of a command that stops halfway."""
    keys = [f["field_key"] for f in fields]
    return core.fields_named(lg, wid, keys if new_data(lg, item_id, data, script) is None else [*keys, lg.key_of(wid, "script_data")])


def write_fields(lg, item_id, wid, fields, data=None, **script):
    """Write fields of a work item, in one command with the keys of the scripts' own for its field SoloLab data (script) that
    are not in it yet, None taking one out, and with the keys of the author's a command changes (data)."""
    new = new_data(lg, item_id, data, script)
    if new is not None:
        core.put_data(lg, item_id, fields, data, **new)
    elif fields:
        lg.meegle("workitem", "update", "--work-item-id", str(item_id), "--fields", json.dumps(fields, ensure_ascii=False),
                  write=fields_due(lg, item_id, wid, fields))


def told_by_data(lg, wid, data):
    """{field: value} of the fields that repeat what the author's keys say, for people, for the queries and for who may ask for a step.
    A next version changes them together with SoloLab data."""
    spec, sender = lg.spec, lg.spec.term("seq", item_data.session_of(lg.spec, data["from"])[0])
    if wid == "project_task":
        return {"name": data["title"], "sender": sender}
    told = {"name": orgspec.text("title.package", package=spec.pkg(data["kind"]), author=data["from"], task=data["title"])}
    if wid == "cross_request":
        return told | {"from_sequence": sender, "to_sequence": spec.term("seq", data["to"])}
    told["sender"] = sender
    return told


def next_data(lg, item_id, it, wid, **script):
    """What update <ID> --data writes: SoloLab data whole, as the registration receipt has it, with these keys of the scripts' own, and each field
    of told_by_data that holds something else. (the other fields, a line for each thing that changes, the item as it reads after that)."""
    rec = core.receipt_of(lg, item_id)
    text = core.data_text(lg.spec, rec["data"], rec["script"] | script)
    fields, lines = [], core.data_changes(lg.text_of(it, "script_data"), text)
    after = dict(it, fields=it["fields"] | {lg.key_of(wid, "script_data"): text})
    for ref, value in told_by_data(lg, wid, rec["data"]).items():
        if not lg.key_of(wid, ref):                      # a space without it
            continue
        f = lg.field(wid, ref)
        if core.holds(it, f, value):
            continue
        try:
            fields.append(lg.entry(wid, ref, value))
        except core.LedgerError as e:
            print("Left out: %s" % e)
            continue
        named = f["field_key"] == "name"
        was = it["name"] if named else core.plain(it["fields"].get(f["field_key"]))
        lines.append("%s: %s -> %s" % (f["name"], was or "(nothing)", value or "(nothing)"))
        (after if named else after["fields"])[f["field_key"]] = value
    return fields, lines, after


NO_RECEIPT = "Nothing was written: no receipt here has the %s of #%s. Run %sdocs.py pull %s --apply, which makes one from Feishu"
UNSETTLED = ("Nothing was written. The one-pager of #%s does not settle who does each step, which steps are skipped and the code repository:\n  %s\n"
             "%s puts it right in the .json and writes the next version: %s --apply. Then run this command again.")


def roster_due(lg, item_id):
    """{roster, skips, code_repo} for the SoloLab data of a general task, as the data file of its one-pager has them (1.3.0). The scripts go by them
    from Refine idea on, so they are held to all of it here: the upload looked at the file, and not at the teams this project has, nor at
    what a pull took over from the web page."""
    rec, spec = core.receipt_of(lg, item_id), lg.spec
    data = rec.get("data")
    if not data:
        raise core.LedgerError(NO_RECEIPT % (spec.field_name("script_data"), item_id, core.RUN, item_id))
    lines = item_data.before_confirm(spec, "idea", data, None) or item_data.check(spec, data)
    if not lines:
        manifest = core.load_json(os.path.join(project_paths.runtime_dir(lg.root), "manifest.json"), {})
        enabled = manifest.get("sequences") or [s for s, _, _ in spec.sequences()]
        lines = ["roster.%s: %s is not enabled in this project; write one of %s" % (role, seq, item_data.quoted(enabled))
                 for role, seq in data["roster"].items() if seq not in enabled]
    if lines:
        raise core.LedgerError(UNSETTLED % (item_id, "\n  ".join(lines), data["from"], core.revise_command(item_id, rec)))
    given = {key: data[key] for key in item_data.DECIDED_LATER}
    return given | {"cost_cap_usd": 0} if "spec" in data["skips"] else given          # nothing says what may be spent, and nobody approved it


NO_ROSTER = ("Nothing was written. With --data, --by and --note change who does each step of a general task and which steps are skipped, once its “%s” is "
             "confirmed. #%s is not there: that confirmation takes them from the .json of the one-pager. To put a next version in, or a change back, run %sworkitem.py update %s --data --apply")
NOW_SKIPPED = "#%s is at “%s”, which is skipped now. To take the task past it, run %sworkitem.py confirm %s --apply"
ROSTER_IN = "An earlier run had put in who does each step of #%s. Pass on what follows only when that change gave “%s” to another team, which has not been told yet."
ROSTER_LEFT = "%s of #%s did not go in with it. After “%s” the scribe puts them in when the coordinator who opened the task asks for it, or the researcher: %s"


def write_data(lg, item_id, wid_hint=None, by=None, note=None):
    """update <ID> --data (next_data). A change somebody made there stops nothing here: this is the command that puts it back. So it goes
    on without a pull, which would take the change in. It also puts a next version in, but who does
    each step of a general task, which steps are skipped and the code repository stay as they were unless by asks for it, who may confirm
    Refine idea: held to the same as on that step (roster_due), with a comment that says what changed and why (note)."""
    by, note = who_and_why(by, note)
    it, wid = core.typed_item(lg, item_id, wid_hint)
    rec, spec, script = core.receipt_of(lg, item_id), lg.spec, {}
    if not rec.get("field"):
        raise core.LedgerError(NO_RECEIPT % (spec.field_name("script_data"), item_id, core.RUN, item_id))
    if by:
        nodes = lg.flow_nodes(item_id)
        idea = core.settled_step(lg, wid, nodes)
        if it is not None and not idea:
            raise core.LedgerError(NO_ROSTER % (spec.term("step", "idea"), item_id, core.RUN, item_id))
        script = roster_due(lg, item_id)
    left = [] if by else [key for key in item_data.DECIDED_LATER if rec["data"].get(key) != rec["script"].get(key)]
    if left and not core.settled_step(lg, wid, lg.flow_nodes(item_id)):
        left = []                                       # the confirmation of Refine idea is still to take them
    fields, lines, after = next_data(lg, item_id, it, wid, **script) if it is not None else ([], [], None)
    if by and it is not None:
        check_by(lg, wid, after, idea, by, "change who does what")
    changes, key = core.roster_changes(spec, rec["data"], core.settled_of(lg, it), script) if by else [], lg.key_of(wid, "script_data")
    named = core.fields_named(lg, wid, [*(f["field_key"] for f in fields), key], rec["script"]["version"])
    if changes:                                         # the comment first: once the field is written, nothing here has what it was
        said = orgspec.text("comment.changed", by=by, note=note, changes=orgspec.text("comma").join(
            orgspec.text("comment.new_line", was=was, now=now) for was, now in changes))
        lg.announce(comment_due(said), *named)
        leave_note(lg, item_id, said, said, last_written(lg, item_id, {key}))
    core.put_data(lg, item_id, fields, named=named, **script)
    if it is not None:
        print(("Put version %s into #%s, as the receipt here has it:\n  %s" if lg.mode == "apply" else
               "Preview: with --apply, version %s goes into #%s, as the receipt here has it:\n  %s") % (
                   rec["script"]["version"], item_id, "\n  ".join(lines) or "nothing differs"))
    if left:
        print(ROSTER_LEFT % (", ".join(left), item_id, spec.term("step", "idea"), core.roster_command(item_id, rec["data"]["from"])))
    at = next((n for n in nodes if n["status"] == "doing"), None) if by and lg.mode == "apply" else None
    if at and core.relay_step(lg, wid, nodes, at) in script["skips"]:
        print(NOW_SKIPPED % (item_id, at["name"], core.RUN, item_id))
    elif at:
        # a run that stopped may have put the roster in and told nobody: whose the step was before, nothing here knows any more
        again = not changes and core.role_slot(lg, wid, at) in script["roster"]
        if again:
            print(ROSTER_IN % (item_id, at["name"]))
        if again or core.lead_session(lg, wid, it, at) != core.lead_session(lg, wid, after, at):      # the step in progress is another team's now
            for line in step_notice(lg, wid, after, item_id, nodes, at, by):
                print(line)


def version_waits(lg, item_id):
    """Is there a next version (docs.py revise) that nobody has put into the work item yet?"""
    rec = core.receipt_of(lg, item_id)
    return bool(rec.get("field")) and json.loads(rec["field"])["version"] != rec["script"]["version"]


def up_to_date(lg, item_id, it):
    """The work item a command is about to write or move on. Each command calls this once, before it looks at who asks. It
    stops when somebody changed SoloLab data (core.refuse_edited_data). With a next version that nobody has put in yet, it is the item as it
    reads once that is in (begin): who may ask for the step goes by what the document says now."""
    if it is None:                                       # offline
        return it
    core.refuse_edited_data(lg, item_id, it)
    return next_data(lg, item_id, it, it["type"])[2] if version_waits(lg, item_id) else it


def begin(lg, item_id, *names):
    """Each command that writes a work item calls this once its checks are done, before its first write: with the names of all it is about
    to write, in order. A next version that waits (up_to_date) goes in first."""
    if core.receipt_of(lg, item_id).get("data"):
        lg.reread = item_id
    lg.announce(*names)
    if version_waits(lg, item_id):
        write_data(lg, item_id)


def settle(lg, item_id):
    """After Decide is confirmed: the decision leaves the pending decisions. How it was decided is in its receipt already."""
    def change(gates):
        gates["pending"].pop(str(item_id), None)
        if not (gates["returned"].get(str(item_id)) or {}).get("signs"):          # one that approves something is free once that is on its task (keep_approval)
            gates["returned"].pop(str(item_id), None)
    core.save_gates(lg, change, keep=item_id)


def superseded_decisions(lg, ids):
    """The decisions the key supersedes of a decision's data names, checked before its work item is created: each is a
    decision the researcher has made."""
    for old in ids or []:
        it = lg.item(old)
        if it is None:
            continue                                       # offline
        settled = it.get("state") in (lg.state("decision", "decided"), lg.state("decision", "archived"))
        if not (it.get("type") == "decision" and settled):
            what = "“%s”, not decided yet" % it.get("state") if it.get("type") == "decision" else "no decision"
            raise core.LedgerError("Nothing was registered. supersedes: #%s is %s, and the key names only decisions that are decided. The author of this draft "
                                   "puts that right in its .json and uploads it again" % (old, what))


def superseded_due(lg, olds, new=None):
    """What the writes of mark_superseded go by in the lists of a command that stops halfway. new: the decision that takes their place."""
    out = []
    for old in olds or []:
        out += ["the field “%s” of #%s" % (lg.spec.field_name(ref), old) for ref in ("decision_status", "script_data")]
        try:
            out += (replaced(lg, old, new) or ([],))[0] if new else []
        except core.LedgerError:                           # mark_superseded comes to it again, and says so
            pass
    return out


def replaced(lg, old, new):
    """The withdrawal of what an old decision had approved and the one that takes its place (new) does not approve; None when there is none.
    LedgerError when the task cannot be read or somebody changed its data: the approval stands then, and nobody may take it for withdrawn."""
    was, now = (core.receipt_of(lg, item_id).get("data") or {} for item_id in (old, new))
    if not was.get("signs"):
        return None
    again = now.get("signs") or [] if now.get("source_task") == was["source_task"] else []
    return withdrawal(lg, str(was["source_task"]), core.RESEARCHER, orgspec.text("comment.replaced", decision=new), old, but=again)


def task_that_goes_on(lg, task):
    """A project task as the space has it; None when it was deleted or terminated there: it takes no writes, and nothing of it is on hold."""
    try:
        it = lg.item(task)
    except core.LedgerError as e:
        if core.deleted(e):
            return None
        raise
    return None if it is not None and it["state"] in core.system_states(lg.spec, lg.space_type(it["type"]), it["type"]) else it


def hold_again(lg, item_id):
    """What a decision had on hold is on hold again, though it does not wait for the researcher: every session is told each turn
    (core.load_gates, returned)."""
    rec = core.receipt_of(lg, item_id)
    data = rec.get("data") or {}
    if lg.mode != "apply" or not data.get("frozen"):
        return
    if data.get("signs"):                                  # approved again since: the command is run once more
        lg.reread = str(data["source_task"])
        task = task_that_goes_on(lg, lg.reread)
        if task is None or all(core.approval(lg, task, sign) for sign in data["signs"]):
            return

    def change(gates):
        gates["returned"][str(item_id)] = {"id": str(item_id), "title": data["title"], "task": str(data["source_task"]), "returned_at": core.now(),
                                           "frozen": data["frozen"], "signs": data.get("signs") or []}
    core.save_gates(lg, change, keep=item_id)
    print("What #%s froze is on hold again: %s." % (item_id, "; ".join(data["frozen"])))


def refuse_ended(lg, item_id, it, *statuses):
    """Stop a command on a decision that does not count any more: its Decision status is one of these, or it was terminated on the web page."""
    wid, status = "decision", core.status_of(lg, it)
    if status in statuses or it["state"] in core.system_states(lg.spec, lg.space_type(wid), wid):
        raise core.LedgerError("Nothing was written: #%s is “%s” and does not count any more as it is" % (
            item_id, lg.spec.term("decision_status", status) if status in statuses else it["state"]))


def given_up(lg, old, new):
    """Another decision has taken the place of an old one: what that approved and the new one does not is withdrawn, and stays on hold; else its hold ends."""
    back = replaced(lg, old, new)
    if back:
        back[1]()
        hold_again(lg, old)
    else:
        core.release(lg, lambda e: e["id"] == str(old), "#%s takes its place" % new)


def mark_superseded(lg, item_id, undo=None):
    """A decision that is decided goes into superseded_by, in the SoloLab data of each decision it takes the place of, whose Decision
    status is SUPERSEDED from then on: `ledger.py settled` goes by the two. undo: the reason of the roll-back to To decide that takes it out
    again; an old one whose place nothing takes any more is what it was before: ACCEPTED, or DEPRECATED when the researcher had dropped it. What an
    old one had approved, and the new one does not approve as well, is withdrawn on its task. The command goes on without an old one
    that does not take the write, since what the researcher said stands either way. It says so, and what to run: the same step once
    more (confirm_step, rollback), which then writes only what is missing. True when nothing is."""
    if lg.mode != "apply":
        return True
    new, field, whole = int(item_id), lg.spec.field_name("script_data"), True
    again = "rollback %s --to started --reason %s" % (new, core._quote(undo)) if undo else "confirm %s --node started" % new
    for old in core.decision_receipt(lg, item_id).get("supersedes") or []:
        due, rec, lines = superseded_due(lg, [old]), core.receipt_of(lg, old), []
        held = (rec.get("script") or {}).get("superseded_by") or []
        left = [i for i in held if i != new]
        try:
            it, wid = core.typed_item(lg, old)
            status = core.status_of(lg, it)
            then = "superseded" if not undo else status if status != "superseded" or left else "proposed" if it["state"] == lg.state(wid, "pending") else "deprecated" if (rec.get("script") or {}).get("dropped") else "accepted"
            lines, ways = core.edited_data(lg, old, it)
            passed = None
            if it["state"] in core.system_states(lg.spec, lg.space_type(wid), wid):
                passed = "#%s was terminated on the web page and takes no more writes: its %s stays as it is." % (old, field)
            elif not lines and not rec.get("data"):
                passed = "The scripts did not register #%s: it has no %s to say that #%s takes its place." % (old, field, new)
            if passed or not lines and (new in held) != bool(undo) and status == then:
                lg.due = [name for name in lg.due if name not in due]
                if passed:
                    print(passed)
                elif not undo:
                    given_up(lg, old, new)
                continue
            if lines:
                raise core.LedgerError("its %s does not agree with the receipt here: %s" % (field, "; ".join(lines)))
            fields = next_data(lg, old, it, wid)[0] if version_waits(lg, old) else []
            core.put_data(lg, old, [*fields, lg.entry(wid, "decision_status", then)], named=due, superseded_by=left or None if undo else [*left, new])
            print("#%s: its %s %s that #%s takes its place. %s: %s." % (old, field, "no longer says" if undo else "says now", new,
                                                                        lg.spec.field_name("decision_status"), lg.spec.term("decision_status", then)))
            if undo:
                if then == "deprecated":
                    hold_again(lg, old)
                elif then == "proposed":                   # it waited before it was replaced
                    reopen(lg, old, core.now())
            else:
                given_up(lg, old, new)
            if not undo and it["state"] == lg.state(wid, "decided"):
                print("#%s is still at “%s”: nobody carries it out any more. Archive it: %sworkitem.py archive %s --apply" % (old, it["state"], core.RUN, old))
            elif not undo and it["state"] == lg.state(wid, "pending"):
                settle(lg, old)
                print("#%s was at “%s” again and waits for nobody now. It cannot be archived: %stodo.py add --for %s --text 'Terminate #%s on the web page' --why "
                      "'#%s takes its place' --done-when '#%s is terminated' --tried 'theirs alone: no script terminates a work item'" % (old, it["state"], core.RUN, old, old, new, old))
        except core.LedgerError as e:
            whole = False
            # one that may have got there is in the space and not in the receipt, and would read as somebody's edit
            task, name = str((rec.get("data") or {}).get("source_task")), "the field “%s” of #%s"
            first = ways + " Then run " if lines else "Once that is put right, run " + "".join(
                "%sdocs.py pull %s --apply, then " % (core.RUN, one) for one, at in ((old, due[0]), (task, name % (field, task))) if at in lg.unsure)
            why = core.without_stop(core.one_line(str(e).split("\n", 1)[-1])[:pool.ERROR_SHOWN])    # of a command that failed, without the command
            print("Reminder: #%s %s, but #%s %s that #%s takes its place: %s. %s%sworkitem.py %s --by %s --apply. It writes only what is missing%s." % (
                new, "is back at “To decide”" if undo else "is decided", old, "still says" if undo else "does not say", new, why, first, core.RUN, again,
                ASKED_BY_RESEARCHER, "" if undo else "; do not send again what it prints for other sessions"))
    return whole


def with_next(held, tasks):
    """What Next tasks of a project task reads with these tasks in it, {ID: "#<ID> (<flow>)"}: what it has (held) stays, a task it has is not
    written again, and None gives way."""
    there = re.findall(r"#(\d+)", held or "")
    more = [text for item_id, text in tasks.items() if item_id not in there]
    return orgspec.text("comma").join(([held] if held and held != orgspec.text("nothing") else []) + more)


def next_due(lg, source):
    """What the write of link_next goes by in the lists of a command that stops halfway."""
    return ["the field “%s” of #%s" % (lg.spec.field_name("next_tasks"), source)]


def link_next(lg, item_id, source, flow):
    """A project task that is registered goes into Next tasks of the one it goes on from (source), at whatever step that is, archived too.
    The registration stands without it: what keeps it out is said in one line, with the command that writes it."""
    main, field, due = lg.contract.main_line(), lg.spec.field_name("next_tasks"), next_due(lg, source)
    new = "#%s (%s)" % (item_id, flow)
    then = "Once that is put right, see what it has with %sledger.py get %s, then run %sworkitem.py update %s --set %s --apply" % (
        core.RUN, source, core.RUN, source, core._quote("next_tasks=<what it has, if not None>, " + new))
    try:
        it, wid = core.typed_item(lg, source, main)
        if wid != main:
            then = "A project task goes on from a project task or from nothing. Put the right one in: %sworkitem.py update %s --set task_ref=<ID> --apply" % (core.RUN, item_id)
            raise core.LedgerError("#%s is a %s" % (source, lg.spec.term("wi", wid)))
        held = lg.text_of(it, "next_tasks")
        value = with_next(held, {str(item_id): new})
        if value == held:
            lg.due = [name for name in lg.due if name not in due]
            return
        then = "Once that is put right, run %sworkitem.py update %s --set %s --apply" % (core.RUN, source, core._quote("next_tasks=" + value))
        lg.meegle("workitem", "update", "--work-item-id", source, "--fields", json.dumps([lg.entry(wid, "next_tasks", value)], ensure_ascii=False), write=due)
        if lg.mode == "apply":
            print("#%s: “%s” has %s now." % (source, field, new))
    except core.LedgerError as e:
        print("Reminder: #%s does not go into “%s” of #%s: %s. The registration goes on without it. %s" % (
            item_id, field, source, core.without_stop(core.one_line(str(e).split("\n", 1)[-1])[:pool.ERROR_SHOWN]), then))


def report_sets(lg, it, wid, node, sets):
    """sets for the step that asks for the Conclusion doc of a project task: Next tasks keeps the tasks it has (link_next), whatever --set
    says, and reads None when there is none."""
    keys, key = lg.field_keys.get(wid) or {}, lg.key_of(wid, "next_tasks")
    given = next((v["field_value"] for _, v in sets if v["field_key"] == key), "")
    if not key or keys.get("conclusion_doc") not in {r["field_key"] for r in node["required"]}:
        return sets
    held = lg.text_of(it, "next_tasks")
    named = {item_id: re.sub(r"[ ,;\uff0c\uff1b\u3001]+$", "", text) for text, item_id in re.findall(r"(#(\d+)[^#]*)", given)}
    value = with_next(held, named) if re.search(r"#\d", held or "") else given or held or orgspec.text("nothing")
    if given and value != given:
        print("“%s” keeps the tasks it has: %s" % (lg.label(wid, key), value))
    return [(ref, v) for ref, v in sets if v["field_key"] != key] + ([("next_tasks", lg.entry(wid, "next_tasks", value))] if value != held else [])


NO_STANDING = ("Nothing was written. The last step of #%s before the archive is not confirmed as long as nobody says which standing documents were updated:\n  %s\n"
               "Send the request back to the session that made it, and do not write that yourself. It adds one of the two: --standing <key>,<key> with the "
               "ones it updated (%s), or --no-standing '<why none was>'")


def standing_documents(lg, item_id, wid, nodes, node, by, named, why, rerun):
    """(the keys for SoloLab data, the comment) of what a request says of the standing documents of the project (1.3.0, PD5): which were updated, or why
    none was. The step before the archive is not confirmed without it: Conclude of an experiment, Ship of a general task that does not leave it out. (None, None)
    at every other step, which does not take it, and when a run that stopped is made up and says nothing."""
    asked = wid == lg.contract.main_line() and nodes.index(node) == len(nodes) - 2
    given, spec = [flag for flag, value in (("--standing", named), ("--no-standing", why)) if value is not None], lg.spec
    if not asked and given:
        raise core.LedgerError("Nothing was written: %s goes with the last step of a project task before its archive, and #%s is at “%s”" % (given[0], item_id, node["name"]))
    if not asked or rerun and not given:
        return None, None
    held = core.task_data(lg, lg.item(item_id)).get("standing") if rerun else None
    known = spec.rules["docs_tree"]["standing"]
    keys = None if named is None and why is None else [key.strip() for key in (named or "").split(",")] if why is None else []
    lines = item_data.before_confirm(spec, "conclude", {"standing": keys}, None)
    if len(given) == 2:
        lines = ["--standing and --no-standing were both given"]
    elif why is not None and not why.strip():
        lines = ["--no-standing has no reason"]
    elif keys and (len(set(keys)) < len(keys) or not set(keys) <= set(known)):
        lines = ["--standing %s: each key once, and none but these" % core._quote(named)]
    if lines:
        raise core.LedgerError(NO_STANDING % (item_id, "; ".join(lines), ", ".join(known)))
    if held is not None and set(held) != set(keys):
        raise core.LedgerError("Nothing was written: “%s” of #%s is confirmed already, and what was said then stays: %s. Say what has changed since with %sworkitem.py comment "
                               "%s --text '<text>' --apply" % (node["name"], item_id, ", ".join(held) or "none was updated", core.RUN, item_id))
    if why is not None:
        return [], orgspec.text("comment.no_standing", by=by, reason=core.one_line(why))
    return keys, orgspec.text("comment.standing", by=by, names=orgspec.text("comma").join(spec.term("node", key) for key in keys))


def drop_pending(lg, item_id):
    """Take a decision out of the pending decisions (archived, terminated); True when it was there: its freeze ended."""
    if lg.mode != "apply" or str(item_id) not in core.load_gates(lg.root)["pending"]:
        return False
    settle(lg, item_id)
    return True


def drop_owner(lg, item_id):
    """Take a finished work item out of the pool's table of who answers for it (pool.json owners), so that
    `pool.py show` stops listing it under a session; True when it was there. The table is written by the inbox
    hook when a session is handed the item and by nothing else, so until 1.0.8 it only grew. A project without
    a pool, or a pool.json that cannot be read, stops no archive: pool.py show --prune takes it out later."""
    if lg.mode != "apply":
        return False
    try:
        data, ok = pool.load(lg.root)
        if not ok or str(item_id) not in (data.get("owners") or {}):
            return False
        with pool.locked(lg.root) as held:
            held["names"].pop(str(item_id), None)
            return held.get("owners", {}).pop(str(item_id), None) is not None
    except (pool.PoolError, OSError):
        return False


def owner_note(lg, item_id):
    return "#%s is taken out of the claims table of the session pool." % item_id if drop_owner(lg, item_id) else ""



def resolved_pairs(lg, pairs):
    """--set pairs with @file replaced by the file's text, as kept in a receipt: a --resume
    writes the same values even if the file has moved or changed."""
    out = []
    for pair in pairs or []:
        fid, eq, raw = pair.partition("=")
        if not eq:
            raise core.LedgerError("--set is written as identifier=value: %s" % pair)
        value = set_value(lg, raw)
        out.append("%s=%s" % (fid, "@" + value if value.startswith("@") else value))
    return out


def merge_pairs(*lists):
    """Later --set pairs win over earlier ones for the same field."""
    merged = {}
    for pairs in lists:
        for pair in pairs or []:
            merged[pair.partition("=")[0]] = pair
    return list(merged.values())


def ensure_roles(lg, wid, item_id):
    """After create, check that every role of the item has the researcher in it; add where it
    does not. Returns "ok", "added", "unknown" (could not tell) or None (not checked)."""
    if lg.mode != "apply":
        return None
    try:
        data = lg.get(item_id, ["_all"])
        members = ((data or {}).get("work_item_attribute") or {}).get("role_members")
        if not isinstance(members, list):
            print("Reminder: the people in the roles of #%s cannot be read, so nothing tells whether each node has somebody responsible; check it on the web." % item_id)
            return "unknown"
        me = lg.me()
    except core.LedgerError as e:
        print("Reminder: the people in the roles of #%s were not checked: %s" % (item_id, str(e)[:pool.ERROR_SHOWN]))
        return "unknown"
    empty = [r.get("key") for r in members if isinstance(r, dict) and r.get("key")
             and me not in json.dumps(r.get("members") or [], ensure_ascii=False)]
    if not empty:
        return "ok"
    lg.meegle("workitem", "update", "--work-item-id", str(item_id), "--role-operate",
              json.dumps([{"op": "add", "role_key": r, "user_keys": [me]} for r in empty]), write=["the researcher in the roles"])
    print("Not all of the people given with the new work item took effect; the researcher was put in with --role-operate for: %s." % ", ".join(empty))
    return "added"


def flow_entry(lg, wid, name=None):
    """The `template` field of workitem create: which flow the new item follows."""
    tid, flow = space.flow_of(lg.snap, (lg.types.get(wid) or {}).get("type_key"), name)
    if not tid:
        if lg.mode == "offline":
            return {"field_key": "template", "field_value": "<flow ID>"}
        flows = ", ".join(f.get("name") or "" for f in (lg.space_type(wid).get("flows") or {}).values())
        if not flows:
            raise core.LedgerError(".solo-lab/feishu/space.json has no flow of a %s; first run space.py feishu --live --apply" % lg.spec.term("wi", wid))
        raise core.LedgerError("A %s has these flows: %s; %s" % (lg.spec.term("wi", wid), flows,
                                               "there is no “%s”" % name if name else "say which one it takes"))
    return {"field_key": "template", "field_value": str(tid)}


def first_step_is_the_senders(lg, wid, nodes):
    """The first node only records that the sender put the item in (the “Raise” of a cross-team request): its
    role is the issuer and everything it requires is filled in when the item is created."""
    first = next((n for n in nodes or [] if n["status"] == "doing"), None)
    if not first or first["prev"] or len(nodes) < 3:
        return None
    created = {c["field_key"] for c in lg.space_type(wid).get("create_fields") or [] if c.get("required")}
    issuer = (lg.roles.get(wid) or {}).get("issuer")
    if first["roles"] == [issuer] and first["required"] and all(r["field_key"] in created for r in first["required"]):
        return first
    return None



def register(lg, path, pairs=None, resume=False):
    """Register a draft: a work item whose main document is the document its author uploaded.

    request package → same-team request or cross-team request; decision package → decision; charter → project task.
    From 1.1.0 the scribe creates no document: the author runs `docs.py upload` first, and the link is read
    from the upload receipt (.solo-lab/packages/sent/upload-<draft file>.json). A draft that was
    not uploaded, or that changed after it was, stops here with the command its author runs. The values of a draft
    are the upload receipt's (uploaded_files); what scripts need of them goes into the field SoloLab data
    with the other fields (ledger_core.data_text), and the item's ID into the data file. Everything that
    can fail is checked before the work item exists: the two files, the fields the new-item page requires, the
    document. The seven nodes of a project task are made next (1.3.0, ledger_core.task_nodes), and their links go into
    its receipt. The item is created with the link in its main document field; the author's `docs.py relink` writes the
    item's ID into the document afterwards. A sheet or a package that is registered already takes its
    next version through `docs.py revise`, which keeps the document and its link. A decision whose default action names
    an option is decided by the same command (decide_at_registration, 1.2.0); any other decision of the queue waits
    for the researcher in the local decision state.
    """
    spec, broken = lg.spec, None
    try:
        d = core.package(spec, path)
    except core.LedgerError as e:                      # files that passed when they went up: uploaded_files says what to do
        data = core.upload_receipt(lg, path)[1].get("data") if lg.mode != "offline" and os.path.isfile(path) else None
        if not data:
            raise
        d, broken = core.Draft(spec, path, data), str(e)
    wid = d.kind or core.work_item_type(lg, d)
    rec = check_receipt(lg, path, resume) if lg.mode != "offline" else None
    if rec and rec.get("existing"):
        raise core.LedgerError(EXISTING_GONE % rec.get("work_item_id"))
    url = "<link of the main document>"
    if lg.mode != "offline":
        d, up = uploaded_files(lg, path, d, rec, broken)
        wid, url = d.kind or core.work_item_type(lg, d), up["doc"]
    if rec:
        pairs = merge_pairs(rec.get("pairs"), resolved_pairs(lg, pairs))   # rewritten with the main document
    name, title = core.naming(spec, d, d.kind)
    seq = core.new_item_sequence(lg, d, wid)

    fields = [{"field_key": "name", "field_value": name}, flow_entry(lg, wid, d.flow)]
    required = []
    # 1.2.0: From is the author's sequence and the field Sequence is gone; a cross-team request has no From, its sending team says it
    if "sender" in lg.contract.slots(wid, "fields"):
        required.append(("sender", spec.term("seq", seq)))
    if wid == "cross_request":
        required += [("from_sequence", spec.term("seq", d.sender_seq)), ("to_sequence", spec.term("seq", d.receiver_seq))]
    # the task a new task goes on from is in the field of the task that any other item belongs to
    links = [("task_ref", d.source)] if wid == lg.contract.main_line() else [("task_ref", d.task_ref)]
    for ref, raw in required + [(ref, raw) for ref, raw in links if raw]:
        fields.append(lg.entry(wid, ref, raw))
    kinds = core.receipt_kind(spec, wid, d)
    if wid == "decision":
        superseded_decisions(lg, kinds["supersedes"])
        fields.append(lg.entry(wid, "decision_status", "proposed"))
    keys = {lg.key_of(wid, "task_ref"): "source_task"}      # what the work item belongs to is said in the file alone
    sets = parse_sets(lg, wid, pairs, {                # on --resume, all values are written again
        key: "Nothing was registered: “%s” takes no --set here, it comes from the data file. %s writes %s in the .json and uploads the draft again" % (
            lg.label(wid, key), d.author, own) for key, own in keys.items()})
    if any("upload" in v for _, v in sets):
        raise core.LedgerError("A registration uploads no document of a step: register first, then the session responsible for this step uploads it with docs.py attach <work item ID> <field> <file> and gives the link to the scribe")
    if not rec:
        fields += [v for _, v in sets]
    doc_key = lg.field(wid, "main_doc")["field_key"]
    fields = [f for f in fields if f["field_key"] != doc_key] + [{"field_key": doc_key, "field_value": url}]
    given = given_data(lg, rec["work_item_id"] if rec else None, {"flow": d.flow}, wid, sets)     # a new item has no document yet
    script = {"version": d.version} | given
    data_text = core.data_text(spec, d.data, script)
    fields.append(lg.entry(wid, "script_data", data_text))
    have = {f["field_key"] for f in fields if f.get("field_value") not in (None, "")}
    lacking = [c for c in lg.space_type(wid).get("create_fields") or [] if c.get("required") and c["field_key"] not in have]
    if lacking and not rec:
        raise core.LedgerError("Nothing was registered: the space asks for these fields when a %s is made, and the draft has nothing for them:\n  %s" % (
            spec.term("wi", wid), "\n  ".join("%s: %s" % (c["name"], "%s writes %s in the .json and uploads the draft again" % (
                d.author, keys[c["field_key"]]) if c["field_key"] in keys else "register it with --set %s=<value>" % lg.identifier(wid, c["field_key"])) for c in lacking)))
    owners = lg.role_owners(wid)
    if owners:
        fields.append(owners)
    core.package_home(lg, d)                            # it stops when the task the draft names was not registered here

    at_once = default_choice(kinds) if wid == "decision" else None
    theirs = bool(rec and at_once) and decided_meanwhile(lg, rec["work_item_id"], at_once)
    decides_it = at_once and not theirs
    made, noted = "the work item “%s”" % name, "the comment that says it is registered"
    # the first step as it will be, by the space's snapshot: the registration confirms the sender's own, and Decide of one it decides
    flow = space.flow_of(lg.snap, (lg.types.get(wid) or {}).get("type_key"), d.flow)[1] or {}
    nodes = [dict(n, status="not_started" if n["prev"] else "doing") for n in flow.get("nodes") or []]
    steps = [step_due(n) for n in nodes if n["status"] == "doing" and (decides_it or first_step_is_the_senders(lg, wid, nodes))]
    decides = core.fields_named(lg, wid, [lg.key_of(wid, ref) for ref in ("decided_text", "decision_status", "script_data")]) if decides_it else []
    goes_on = wid == lg.contract.main_line() and d.source
    due, homes = [*([] if rec else [made]), noted, *decides, *steps, *(superseded_due(lg, kinds["supersedes"]) if decides_it else []),
                  *(next_due(lg, d.source) if goes_on else [])], None
    if wid == lg.contract.main_line():                 # before the work item, which cannot be deleted from the command line
        homes = core.task_nodes(lg, url, due)
    else:
        lg.announce(*due)
    lg.again = [] if resume else ["--resume"]
    if rec:
        item_id = rec["work_item_id"]
        print("Going on with #%s of the last run." % item_id)
        core.save_receipt(lg, path, item_id, "created", pairs=pairs, doc=url, nodes=homes)   # values given on --resume too
    else:
        try:
            created = lg.meegle("workitem", "create", "--work-item-type", lg.api(wid), "--fields",
                                json.dumps(fields, ensure_ascii=False), write=[made])
            item_id = created_id(created, spec.term("wi", wid)) if created is not None else "<ID of the new work item>"
        except core.WriteMaybeDone:
            if made not in lg.unsure:
                lg.doubt([made])
            lg.look, lg.reread = (made, [], ["--resume"]), "<ID>"
            raise
        except core.LedgerError:                       # there is no work item to go on with
            lg.again = []
            raise
        authors = {k: v for k, v in d.data.items() if k not in spec.data_table()["written_back"]}
        core.save_receipt(lg, path, item_id, "created", pairs=resolved_pairs(lg, pairs), registered_at=core.now(), doc=url, nodes=homes, data=authors)
    lg.reread = item_id
    if wid == "decision" and kinds.get("queue") and not at_once:      # frozen from the moment the work item exists
        core.hold(lg, item_id, kinds, (rec or {}).get("registered_at") or core.receipt_of(lg, item_id).get("registered_at"))
    title = orgspec.text("title.with_item", id=item_id, title=title)
    if owners:
        ensure_roles(lg, wid, item_id)
    if rec:                                            # who decided is taken out again, when the run that stopped had written it and it was the researcher
        undone = UNDECIDED if theirs and (rec.get("script") or {}).get("decided_by") == core.AT_REGISTRATION else {}
        core.put_data(lg, item_id, [{"field_key": doc_key, "field_value": url}] + [v for _, v in sets], **script | undone)
    else:
        with lg.reading_back([made]):
            core.keep_data(lg, item_id, data_text, script)
    told = orgspec.text("comment.registered", tag=lg.tag, title=title, url=url)
    add_comment(lg, item_id, told, noted, rec and told)
    print(("Registered: %s #%s, main document %s." if lg.mode == "apply" else "Preview: this would register a %s (#%s), main document %s.") % (
        spec.term("wi", wid), item_id, url))
    if lg.mode == "apply":
        print("Tell the sender %s in the receipt: run python3.12 -I .claude/solo-lab/bin/docs.py relink %s --apply to write the work item ID into the line “%s” and the title of the document." % (
            d.author, item_id, spec.term("data", "work_item")))
    after_register(lg, wid, d, item_id)
    if theirs:
        leave_decided(lg, item_id)
    elif at_once:
        decide_at_registration(lg, item_id, kinds, at_once)
    if goes_on:
        link_next(lg, item_id, d.source, d.flow)
    if lg.mode == "apply":                             # last: until then --resume goes on with it
        drifted = core.write_back_data(spec, path, up, item_id)
        core.save_receipt(lg, path, item_id, "registered", doc=url, draft_changed=True if drifted else None)
        if drifted:
            print("Reminder: " + drifted)
    return item_id


def uploaded_files(lg, path, d, rec, broken):
    """(the draft with the data its author uploaded, the upload receipt that keeps them). Files changed since
    then stop here, since the document would say something else than the work item; broken is what their check says when
    they do not pass it any more. A registration that goes on (rec) keeps to what was uploaded, whatever the files hold:
    its work item exists, and a change is its next version."""
    rel = os.path.relpath(path, lg.root)
    _, up = core.upload_receipt(lg, path)
    if rec and not up.get("opening"):                  # gone since: its own receipt has what it goes on with. relink says what to do without the opening
        up = {"data": rec["data"], "doc": rec["doc"]}
    again = "Ask %s to run %sdocs.py upload %s --apply, then register it" % (d.author, core.RUN, rel)
    if not rec and not up.get("opening"):              # without the opening relink would not find its line
        raise core.LedgerError("Nothing was registered: the document and the data of a draft come from the receipt of its upload, and %s has none, "
                               "or an unfinished one. %s%s" % (rel, again, "" if up.get("doc") else ". " + take_over(rel)))
    if broken and not rec:
        # the lines alone: the sentence above them tells the one who runs the command to put the files right, here the scribe
        what = broken.split("\n  ", 1)[-1] if core.data_file(path) else "%s.json is gone" % os.path.splitext(rel)[0]
        raise core.LedgerError("Nothing was registered: %s or the data file beside it has changed since the upload and does not pass its check any more, "
                               "which is for its author to put right:\n  %s\n%s. The link of the document stays." % (rel, what, again))
    if not rec and not core.as_uploaded(lg.spec, d, up):
        raise core.LedgerError("Nothing was registered: %s or the data file beside it has changed since the upload, and the document has what was uploaded. "
                               "%s. The link of the document stays." % (rel, again))
    if not rec:
        refuse_edited_opening(lg, d.author, rel, up)
    return core.Draft(lg.spec, path, up["data"]), up


def refuse_edited_opening(lg, author, rel, up):
    """Stop a registration when somebody edited the lines above the text since the upload (up, its receipt): the work item is made from the
    data, and people would read something else in its document. An edit of the text stops nothing: no field repeats it."""
    try:
        found = core.edited_opening(lg, up["doc"], up["opening"])
    except core.LedgerError as e:
        raise core.LedgerError("Nothing was registered: the document %s could not be read: %s. Run this command again; it looks first whether somebody has edited the "
                               "lines at its top" % (up["doc"], core.reason(e)))
    if found:
        raise core.LedgerError("Nothing was registered: the lines at the top of %s have been edited on the web since the upload, and the work item would say what they "
                               "were:%s\n%s puts into the .json what counts, and into the .md what was edited in the text, and runs %sdocs.py upload %s --replace --apply. Then "
                               "register it" % (up["doc"], core.numbered(found), author, core.RUN, rel))


def take_over(rel):
    """Said beside the upload that a draft without a receipt needs: its document may be there and the receipt gone."""
    return "When the document is in Feishu already, the command is %sdocs.py upload %s --doc <link> --apply" % (core.RUN, rel)


def work_name(lg, d, item_id):
    """The name the task session of a request goes by (Quality-google-auth): its team, and the short name of the task the
    request belongs to, from its receipt or else from Feishu. pool.json keeps it, so that the name leads back to the work
    item. A task whose short name cannot be read gives its ID: the request is registered by now and needs a name."""
    task = str(d.data["source_task"])
    short = (core.receipt_of(lg, task).get("data") or {}).get("short")
    if not short:
        try:
            short = core.task_data(lg, lg.item(task)).get("short")
        except core.LedgerError:
            pass
    short = short or "t" + task
    abbrev = lg.spec.term("abbrev", d.sender_seq)
    if lg.mode != "apply":
        return pool.new_name(pool.load(lg.root)[0], abbrev, short, item_id)
    with pool.locked(lg.root) as held:
        held["names"][str(item_id)] = name = pool.new_name(held, abbrev, short, item_id)
    return name


def after_register(lg, wid, d, item_id):
    """What follows a registration: the sender's own first step is confirmed at once; for the
    rest, the command that comes next is printed."""
    spec = lg.spec
    if lg.mode == "apply":
        first = first_step_is_the_senders(lg, wid, lg.flow_nodes(item_id))
        if first:
            lg.meegle("workflow", "transition", "--work-item-id", str(item_id), "--node-id", first["key"],
                      "--action", "confirm", write=[step_due(first)])
            print("“%s” is the sender's own step and was confirmed with the registration." % first["name"])
    if wid == "decision":
        if d.data["channel"] == "researcher":
            print("The researcher raised this decision; next, confirm it: workitem.py confirm %s --by researcher --set %s" % (
                item_id, core._quote("decided_text=" + d.data["decided_text"])))
    elif wid == "same_seq":
        print("Next, the sender assigns it to a task session, which first hands in a plan (docs.py attach %s plan_link <plan file>); the sender agrees and then asks you to confirm the first step. "
              "Until then the request stays at “%s”. What this step needs: ledger.py next %s" % (item_id, spec.term("state", "queued"), item_id))
        if lg.mode == "apply":
            # 1.1.8: the message that hands a request to a task session, as it is to be written
            print("Tell the sender %s in the receipt: the message that assigns the request is written like this, and its receiver is the name of the task session from then on:\n%s: %s %s" % (
                d.author, core.message_head(lg, "assign", item_id, d.author, work_name(lg, d, item_id)), spec.pkg(d.pid), os.path.relpath(d.path, lg.root)))
    elif wid == lg.contract.main_line():
        print("Next, look at what this step needs: ledger.py next %s" % item_id)
        # 1.2.0: init registers no project task, so a flow's nodes can be read from the space only after its first
        # task. The scribe reads the space again itself (Algorithm, 2026-12-17): space.py snapshot --apply writes phases.md too.
        _, flow = space.flow_of(lg.snap, (lg.types.get(wid) or {}).get("type_key"), d.flow)
        if lg.mode == "apply" and flow and not flow.get("nodes") and flow.get("mode") != "state":
            print("Next, read the space again (the scribe runs this and passes it on to nobody): python3.12 -I .claude/solo-lab/bin/space.py snapshot --target . --apply. "
                  "The first work item of the flow “%s” was just registered (#%s), and the local snapshot does not have the nodes of this flow; .solo-lab/org/phases.md has them only after the space is read again." % (flow.get("name"), item_id))


# 1.2.0 (D1, the researcher 12-18): a reversible decision whose default action names an option is carried out as soon as it
# is registered, and the researcher hears of it afterwards; he may overturn it (a rollback to To decide, then his own
# option). Until then it waited 24 hours for him and then took its default, which made nothing happen sooner. The check
# of the data file lets an option be named only where a session carries the decision out, nothing is for the researcher
# to do by hand and undoing it costs no more than the threshold; a choice left to him says wait, and waits.
def default_choice(kinds):
    """The option a decision of the queue is decided by as it is registered, from its receipt kinds: its default action
    names one of its table, it is reversible, a session carries it out and nothing is for the researcher to do by
    hand. None otherwise."""
    if not kinds.get("queue") or kinds.get("reversible") is not True or kinds.get("researcher_action") \
            or kinds.get("executor") in (None, core.RESEARCHER) or not kinds.get("default_option"):
        return None
    return next((o for o in kinds.get("options") or [] if o.get("name") == kinds["default_option"]), None)


def text_at_registration(picked):
    """The decision text of a decision its registration decides, with the option its default names."""
    choice = orgspec.text("pair", name=picked["name"], value=picked["approach"]) if picked.get("approach") else picked["name"]
    return orgspec.text("decision.at_registration", choice=choice)


def decided_meanwhile(lg, item_id, picked):
    """Did the researcher decide a decision that its registration was to decide (picked), before that went on?"""
    return lg.flow_nodes(item_id)[0]["status"] == "finished" and not core.holds(
        lg.item(item_id), lg.field("decision", core.DECIDED_TEXT), text_at_registration(picked))


def leave_decided(lg, item_id):
    """What they decided then stays, and the registration comes to its end without a word on it."""
    print("#%s: “%s” is confirmed already, with something else than its default. That stays as it is." % (item_id, lg.flow_nodes(item_id)[0]["name"]))
    if (core.receipt_of(lg, item_id).get("script") or {}).get("decided_by") != core.BY_RESEARCHER:      # not through the scribe, who was told then what follows
        print("It was decided on the web page. For whom to tell of it, run %sworkitem.py confirm %s --node started --by %s --apply" % (core.RUN, item_id, ASKED_BY_RESEARCHER))


def decide_at_registration(lg, item_id, kinds, picked):
    """Confirm Decide with the option the package names, in the command that registered the decision (A10): decision text
    starts with “Decided at registration:”, the receipt records the option and that the registration decided it,
    it never waits in the local decision state, so no Feishu task is made, and the last line names the executor as
    any confirmation's does. A preview says what it would write. One that fails stops the registration, which goes on from
    there with --resume; until then nothing says that the decision waits for the researcher."""
    content = text_at_registration(picked)
    if lg.mode != "apply":
        print("Preview: after the registration “Decide” is confirmed: the decision is “%s”, carried out by %s, and no Feishu task is made." % (content, kinds.get("executor")))
        return
    confirm_step(lg, item_id, core.RESEARCHER, ["%s=%s" % (core.DECIDED_TEXT, content)], "started", "decision", at_registration=picked)


def reply(lg, path):
    """Put the link of a delivery package its author uploaded into the delivery package field of the request it answers.

    From 1.1.0 the scribe creates no document: the session that delivers runs `docs.py upload` on the draft,
    which hangs the document under the request's main document and keeps the link in the receipt
    .solo-lab/packages/sent/reply-<ID>-<file>.json (the version, and the earlier versions of a delivery handed in again).
    This command reads that receipt, writes the field and a comment, and marks
    the receipt registered. A draft that was not uploaded stops here with the command its author runs; one
    that is registered already is not written twice. What a delivery says was decided within
    authority goes into the request's SoloLab data with the link.
    """
    spec = lg.spec
    d = delivery_draft(lg, path)
    if d.pid != "delivery":
        raise core.LedgerError("A %s is registered with register" % spec.term("wi", d.kind or core.work_item_type(lg, d)))
    parent_id = d.linked
    rel = os.path.relpath(path, lg.root)
    rpath = core.receipt_file(lg, ["reply-%s-%s" % (parent_id, core.safe_name(path))], path)
    rec = (core.load_json(rpath, {}) or {}) if lg.mode != "offline" else {}
    rec = rec if isinstance(rec, dict) else {}
    if lg.mode != "offline":
        d.version = uploaded_version(d, rel, rec)
    newest = max([r["version"] for r in core.receipts(lg, "reply-%s-" % parent_id) if r.get("status") == "registered" and r["parent"] == parent_id], default=0)
    if rec.get("doc") and d.version < newest:                     # uploaded before the one that was taken, and left over
        raise core.LedgerError("Nothing was written: #%s has version %d already, and %s is version %d. An earlier version does not go over a later one: "
                               "leave it; its author changes the draft and uploads it again to hand it in as the next" % (parent_id, newest, rel, d.version))
    it = lg.item(parent_id)
    if it is not None and not it.get("type"):
        raise core.LedgerError("The type of #%s is not known here (type_key %s); check that the work item ID is right, or first run space.py feishu --live --apply to read the types again" % (
            parent_id, it.get("type_key")))
    wid = (it and it.get("type")) or "same_seq"
    if wid not in ("same_seq", "cross_request"):          # not by the slot: a project task has a Delivery doc of its own
        raise core.LedgerError("A delivery answers a same-team request or a cross-team request, and #%s is a %s" % (parent_id, spec.term("wi", wid)))
    link_key = lg.field(wid, "delivery_link")["field_key"]
    again = d.version > 1                                             # not the first delivery of this request
    if it is not None and it["state"] in core.closed_states(lg):
        raise core.LedgerError("#%s is “%s” already: a closed work item takes no %s any more" % (parent_id, it["state"], spec.pkg(d.pid)))
    if lg.mode == "offline":
        link = "<link of the Delivery doc>"
    elif rec.get("doc"):
        link = rec["doc"]
    else:
        raise core.LedgerError("Nothing was written: the document of a delivery comes from the receipt of its upload, and %s has none, or an unfinished one. "
                               "%s. %s" % (rel, ask_upload(d.author, rel), take_over(rel)))
    core.answered(lg, parent_id)
    up_to_date(lg, parent_id, it)
    filled, made = [{"field_key": link_key, "field_value": link}], {"made": d.data["made"], "delivered": d.version}
    told = orgspec.text("comment.delivered_again" if again else "comment.delivered", tag=lg.tag, package=spec.pkg("delivery"), version=d.version, url=link)
    begin(lg, parent_id, *fields_due(lg, parent_id, wid, filled, **made), comment_due(told))
    write_fields(lg, parent_id, wid, filled, **made)
    held = it is not None and core.holds(it, lg.field(wid, link_key), link)          # run again: what it wrote is there
    add_comment(lg, parent_id, told, comment_due(told), held and told)
    if lg.mode == "apply":
        rec.update(draft=rel, parent=parent_id, version=d.version, doc=link, status="registered", updated_at=core.now())
        os.makedirs(core.sent_dir(lg), exist_ok=True)
        core.save_json(rpath, rec)
    print("The delivery%s hangs under #%s, and its field “%s” is filled%s. Next, the team that took the request on asks the scribe to confirm this step: workitem.py confirm %s --by <session name of the team that took it on>" % (
        " (version %d)" % d.version if again else "", parent_id, lg.label(wid, link_key),
        "; the document of the version before stays where it is" if again else "", parent_id))
    past = [m for m in d.data["made"] if item_data.past_threshold(spec, m["undo_cost"])]
    if past and lg.mode == "apply":
        limit = spec.irreversible()["threshold"]
        print("Copy this line to the router %s: decided within authority in #%s and past the threshold (over %s USD or %s hours of machine time to undo, "
              "or not sure), so the entry has to tell the researcher: %s" % (
                  spec.rules["naming"]["fixed_sessions"]["pmo-router"], parent_id, limit["usd"], limit["hours"], "; ".join(
                      "%s (%s)" % (core.one_line(m["what"]), item_data.worded(spec, "undo_cost", m["undo_cost"])) for m in past)))
    return link


def delivery_draft(lg, path):
    """The draft at path. Files that no longer pass their check, though they did when they went up, go back to their
    author: the scribe does not write in them."""
    try:
        return core.package(lg.spec, path)
    except core.LedgerError as e:
        rel = os.path.relpath(path, lg.root)
        up = next((r for r in core.receipts(lg, "reply-") if r.get("draft") == rel and r.get("data")), None)
        if not up or not os.path.isfile(path):
            raise
        # as in uploaded_files: the lines alone, the sentence above them is for the one who puts the files right
        what = str(e).split("\n  ", 1)[-1] if core.data_file(path) else "%s.json is gone" % os.path.splitext(rel)[0]
        raise core.LedgerError("Nothing was written: %s or the data file beside it has changed since the upload and does not pass its check any more, "
                               "which is for its author to put right:\n  %s\n%s" % (rel, what, ask_upload(up["author"], rel)))


def ask_upload(author, rel):
    return "Ask %s to run %sdocs.py upload %s --apply, then run reply again" % (author, core.RUN, rel)


def uploaded_version(d, rel, rec):
    """The version of the delivery that its author uploaded, by the receipt of that (rec). What was decided is
    taken from the files, so they have to be the ones that went up."""
    if rec.get("doc") and not core.same_delivery(d, rec):
        raise core.LedgerError("Nothing was written: %s or the data file beside it has changed since version %d went up. %s" % (
            rel, rec.get("version") or 1, ask_upload(d.author, rel)))
    if rec.get("status") == "registered":
        raise core.LedgerError("Nothing was written: %s (version %d) is in #%s already" % (rel, rec["version"], d.linked))
    return rec.get("version") or 1


def set_value(lg, raw):
    """--set key=@file reads the file (relative to the current directory, then the project);
    @@text keeps a literal @text.

    When no such file exists, the value stops the command if it could be a file name:
    one word, or anything with a /, a .ext ending or a <placeholder>. Only text with a
    space and none of those (@somebody has not approved it) is kept as it is.
    """
    if raw.startswith("@@"):
        return raw[1:]
    if not raw.startswith("@") or len(raw) == 1:
        return raw
    name = raw[1:]
    full = core.find_file(lg, name)
    if full:
        return core.read_text_file(lg, full).strip()
    if not re.search(r"\s", name) or re.search(r"/|<|>|\.[A-Za-z0-9]{1,5}$", name):
        raise core.LedgerError("There is no file %s (the @file of --set is looked for in the current directory, then in the project directory); for text that begins with @, write @@" % name)
    return raw


DATA_BY_HAND = ("Nothing was written: %s takes no --set, the scripts write it. A value of the author's changes with the next version, docs.py revise <ID>; "
                "workitem.py update <ID> --data then puts it in")
STATUS_BY_HAND = ("Nothing was written: %s takes no --set, the scripts write it. What the researcher says of a decision goes in with workitem.py confirm <ID>, "
                  "or with workitem.py overturn <ID> when they take it back")
TASK_BY_HAND = ("Nothing was written: %s takes no --set on a request or a decision. It is the source_task of the draft, and the document is in the nodes of "
                "that task. %s")


def parse_sets(lg, wid, pairs, refused=None):
    """[(ref, field entry)] of --set pairs; refused has the fields the command does not take, each with what it says.
    SoloLab data is refused (1.3.0): it is written whole, from the receipt. So is the Decision status: a signature goes by it. And so is the Source task of what hangs in that task's nodes; a project task's own
    is the one it goes on from."""
    out = []
    for pair in pairs or []:
        if "=" not in pair:
            raise core.LedgerError("--set is written as field=value: %s" % pair)
        ref, raw = pair.split("=", 1)
        try:
            f = lg.field(wid, ref)
            if f["field_key"] in (refused or {}):
                raise core.LedgerError(refused[f["field_key"]])
            if f["field_key"] == lg.key_of(wid, "script_data"):
                raise core.LedgerError(DATA_BY_HAND % lg.spec.field_name("script_data"))
            if f["field_key"] == lg.key_of(wid, "decision_status"):
                raise core.LedgerError(STATUS_BY_HAND % lg.spec.field_name("decision_status"))
            if wid != lg.contract.main_line() and f["field_key"] == lg.key_of(wid, "task_ref"):
                raise core.LedgerError(TASK_BY_HAND % (lg.spec.field_name("task_ref"), core.OTHER_TASK))
            if f.get("field_type") == "link" and raw.startswith("@") and not raw.startswith("@@") and len(raw) > 1:
                # a link field given a local file: the file becomes a document when the values are written
                full = core.find_file(lg, raw[1:])
                if not full:
                    raise core.LedgerError("There is no file %s (the @file of --set is looked for in the current directory, then in the project directory)" % raw[1:])
                out.append((ref, {"field_key": f["field_key"], "field_value": "@" + os.path.relpath(full, lg.root), "upload": full}))
                continue
            out.append((ref, lg.entry(wid, ref, set_value(lg, raw))))
        except (orgspec.OrgSpecError, KeyError) as e:
            raise core.LedgerError("--set %s: %s (.solo-lab/feishu/space.md lists the fields of a %s)" % (ref, e, lg.spec.term("wi", wid)))
    return out


def attached(lg, item_id, it, wid, key, path):
    """The link of the document a session uploaded for a link field given as a local file (`docs.py attach`).

    From 1.1.0 the scribe uploads nothing: the session that answers for the step uploads the file, and the
    scribe's --set <field>=@<file> finds that document by the file and its content (the receipt
    .solo-lab/packages/sent/attach-<ID>-<field>-<file>-<hash>.json). A file that was not uploaded, or that changed after it
    was, stops here with the command to run: a field frozen by a signature cannot change unnoticed."""
    text = core.read_text_file(lg, path)
    rel, label, ref = os.path.relpath(path, lg.root), lg.label(wid, key), lg.identifier(wid, key)
    if not text.strip():
        raise core.LedgerError("The file %s is empty" % rel)
    if lg.mode == "offline":
        return "<link of the document of “%s”>" % label
    made = [core.attach_receipt(lg, item_id, label, path, text, r.get("given"))[1] for r in core.field_documents(lg, item_id, label)]
    found = {r["doc"]: r for r in made if r.get("status") == "registered" and r.get("doc")}
    if len(found) > 1:                                 # one text, given to attach with several values
        raise core.LedgerError("%s went up %d times, each time with other values, and the file does not say which one is meant. Write its link: --set %s=<link>, one of:\n  %s" % (
            rel, len(found), ref, "\n  ".join(found)))
    if found:
        link, rec = found.popitem()
        print("%s: the document that %s uploaded is used: %s" % (rel, rec.get("by") or "its author", link))
        return link
    by_link = "" if core.given_keys(lg, ref, it) else "; with the link of the document at hand, write --set %s=<document link>" % ref      # given_data takes none typed by hand
    raise core.LedgerError("%s is not uploaded yet, or was changed after the upload, and the scribe uploads no documents. Ask the session that wrote it to run %s, then run this command again%s" % (
        rel, core.attach_command(lg, item_id, it, ref, rel), by_link))


def attach_documents(lg, item_id, it, wid, sets):
    """--set pairs with every local file given for a link field replaced by the link of the document its
    session uploaded (attached)."""
    return [(ref, {"field_key": v["field_key"], "field_value": attached(lg, item_id, it, wid, v["field_key"], v["upload"])}
             if "upload" in v else v) for ref, v in sets]


def given_data(lg, item_id, it, wid, sets, node=None):
    """{key: value} of SoloLab data that goes in with the links of sets (1.3.0): what docs.py attach was given with the
    documents they name, from its receipts; None for the keys of a field that is emptied. A document of such a field that
    did not go up with attach is refused: nothing says which eval set it goes by, or what of it the researcher approves.
    item_id is None for an item that is not registered yet, which has none of these.
    node is the step about to be confirmed. The links the item holds in the fields its form requires count like those of
    sets: the researcher may have put one in on the web page."""
    table, out = lg.spec.data_table(), {}
    if node:
        keys = lg.field_keys.get(wid) or {}
        asked = {r["field_key"] for r in node["required"]} - {v["field_key"] for _, v in sets}
        sets = sets + [(slot, {"field_key": keys[slot], "field_value": lg.text_of(it, slot)}) for slot in table["given"] if keys.get(slot) in asked]
    for _, v in sets if lg.mode != "offline" else ():
        slot, link = lg.field(wid, v["field_key"])["slot"], v["field_value"]
        if not core.given_keys(lg, slot, it):
            continue
        rec = version_of(lg, item_id, wid, v["field_key"], link)[0] if link else {}
        if rec is None:
            then = ("Ask its author to run %s, then write the link it prints" if item_id else
                    "Register it without this --set first. Its author then runs %s, and update puts in the link that prints") % (
                        core.attach_command(lg, item_id or "<its ID>", it, slot))
            raise core.LedgerError("“%s” takes only a document that docs.py attach put up for it on this work item, and %s is none. %s" % (
                lg.label(wid, v["field_key"]), link, then))
        out |= {key: (rec.get("given") or {}).get(key) for key in table["given"][slot] if key in table["field"]["task"]}
    return out


# ------------------------------------------------------------- the versions of a link field (1.1.6)
# A step's document is a new document with every version (docs.py attach), so a field that changed version
# leaves the earlier ones beside the current one, and nothing says which counts. When the scribe writes a link
# field, the field's documents are put in their places: the version the field now holds where attach makes them
# (ledger_core.field_home), the field's other versions and the process documents that explain it
# (docs.py page --field) directly under that version, one level deep. Where a document belongs follows from
# the receipts and the field's value alone, and only a document that is elsewhere is moved, so the same command
# run again finishes what a failed run left. Moving a node keeps its token: no link changes, and what
# hangs under it goes along.
GONE = re.compile(r"13101[23]|has been deleted|not found|token is invalid", re.I)


def misplaced(lg, item_id, it, wid, sets):
    """([(a document, its node, the node it belongs under, the field, what to call the place of the field, the receipt of a version the
    field goes back to, that of a process document)], [a line]) for the link fields among the values a command writes: the documents that
    are not where those values say they belong, and what to say of those that were deleted on the web page. A value that is no document
    this item's `docs.py attach` made moves nothing: a delivery, which lives in another item's tree and is archived with it, or a link
    written by hand."""
    out, said = [], []
    for key, value in ((v["field_key"], v["field_value"]) for _, v in sets) if lg.mode != "offline" else ():
        try:
            f = lg.field(wid, key)
        except (KeyError, orgspec.OrgSpecError, core.LedgerError):
            continue
        label = lg.label(wid, key)
        versions = core.field_documents(lg, item_id, label) if f.get("field_type") == "link" and value else []
        current = next((r for r in versions if core.same_doc(r["doc"], value)), None)
        if not current:
            continue
        (home, where), top = core.field_home(lg, item_id, it, wid, f), lg.node_of(current["doc"])
        if not home or not top:
            continue
        # the current version first: after a return to an earlier version it hangs under the one it replaces, and
        # that one cannot be moved under its own child
        wanted, gone = [(current, home)] + [(r, top) for r in versions if r is not current] + [
            (r, top) for r in core.page_receipts(lg, item_id) if r.get("field") == label], []
        for rec, target in wanted:
            node = lg.node_of(rec["doc"])
            try:
                data = lg.lark("wiki", "+node-get", "--node-token", node)
            except core.LedgerError as e:
                if not GONE.search(str(e)):
                    raise
                gone.append(rec["doc"])                # deleted on the web page: nothing to place, and no failure
                continue
            if core._find(data, ("parent_node_token",)) != target:
                out.append((rec["doc"], node, target, label, where, rec["_file"] if rec is current else None,
                            rec["_file"] if rec.get("type") == "page" else None))
        if gone:
            said.append("Of “%s”, %d documents are deleted already and were left out: %s" % (label, len(gone), ", ".join(gone)))
    return out, said


def place_due(url):
    """What a move goes by in the lists of a command that stops halfway."""
    return "the place of %s" % url


def tidy(lg, moves, said):
    """Put documents where they belong (misplaced)."""
    for url, node, target, *_, back, page in moves:
        if page and lg.mode == "apply":                 # before the move: one that went through without an answer is not made again
            path = os.path.join(lg.root, page)
            core.save_json(path, core.load_json(path) | {"under": target})
        lg.lark("wiki", "+move", "--node-token", node, "--target-parent-token", target, write=[place_due(url)])
        if back:
            core.put_up_again(lg, os.path.join(lg.root, back))
    for label, where in dict.fromkeys(move[3:5] for move in moves):
        print(("Put in place: “%s”. Its current version is under %s, its other versions and working notes are under that version. "
               "%d moved; every link stays the same." if lg.mode == "apply" else
               "Preview: “%s” would be put in place. Its current version goes under %s, its other versions and working notes go under that version. "
               "%d to move.") % (label, where, sum(move[3] == label for move in moves)))
    for line in said:
        print(line)


def step_due(node):
    """What the confirmation of a step goes by in the lists of a command that stops halfway."""
    return "the step “%s”" % node["name"]


def current_node(nodes, item_id, wanted=None):
    """The node an item is at. Flows are straight lines, so one node is in progress."""
    doing = [n for n in nodes if n["status"] == "doing"]
    if wanted:
        hit = next((n for n in nodes if wanted in (n["key"], n["name"])), None)
        if not hit:
            raise core.LedgerError("The flow of #%s has no node “%s”; there are: %s" % (item_id, wanted, ", ".join("%s (%s)" % (n["name"], n["key"]) for n in nodes)))
        if hit["status"] != "doing":
            raise core.LedgerError("Of #%s, “%s” is %s; it is at “%s” now" % (
                item_id, hit["name"], NODE_STATUS.get(hit["status"], hit["status"]), ", ".join(n["name"] for n in doing) or "the flow has come to its end"))
        return hit
    if not doing:
        raise core.LedgerError("#%s has no node in progress: the flow has come to its end, or the work item was terminated" % item_id)
    if len(doing) > 1:
        raise core.LedgerError("#%s has %d nodes in progress at the same time (%s): say with --node which one to confirm" % (
            item_id, len(doing), ", ".join("%s (%s)" % (n["name"], n["key"]) for n in doing)))
    return doing[0]


def finish_step(lg, item_id, node):
    """Confirm a step and read the flow back: its nodes as they are then, None in a preview."""
    step = step_due(node)
    lg.meegle("workflow", "transition", "--work-item-id", str(item_id), "--node-id", node["key"], "--action", "confirm", write=[step])
    if lg.mode != "apply":
        return None
    with lg.reading_back([step]):
        nodes = lg.flow_nodes(item_id)
        done = next(n for n in nodes if n["key"] == node["key"])
        if done["status"] != "finished":
            raise core.LedgerError("Read back after the confirmation, “%s” still is %s" % (node["name"], NODE_STATUS.get(done["status"], done["status"])))
    return nodes


def skips_ahead(lg, item_id, wid, it, nodes, start, skips, given=()):
    """The steps a general task goes past from nodes[start] on, up to the first that is to be done: those its one-pager leaves out (skips, {step:
    why}). [{node, said: the comment, fields: the links its form requires and nobody has filled}]. given: the fields the command writes before
    that. A link field takes no words (the space refuses them, 2026-12-24), so it gets the link of the one-pager."""
    filled, ahead = it["fields"] | {f["field_key"]: f["field_value"] for f in given}, []
    for node in nodes[start:]:
        why = skips.get(core.relay_step(lg, wid, nodes, node))
        if not why:
            break
        ahead.append({"node": node, "said": orgspec.text("comment.skipped", step=node["name"], reason=why), "fields": [
            lg.entry(wid, f["field_key"], lg.doc_url(item_id, it)) for f in node["required"]
            if f["field_type"] == "link" and not core.plain(filled.get(f["field_key"]))]})
    return ahead


def skip_due(lg, item_id, wid, ahead):
    """What skip does, in the lists of a command that stops halfway."""
    return [name for one in ahead for name in (*fields_due(lg, item_id, wid, one["fields"]), comment_due(one["said"]), step_due(one["node"]))]


def skip(lg, item_id, wid, nodes, ahead, by):
    """Take a general task past the steps ahead (skips_ahead), and say whose the one after them is: nobody is told of a step that is left out. The
    comment goes out before the step is confirmed: a run that goes on starts from the step the task is at then, and would not look back for one."""
    for one in ahead:
        node, said = one["node"], one["said"]
        write_fields(lg, item_id, wid, one["fields"])
        leave_note(lg, item_id, said, node["status"] == "doing" and said, node["started_at"])     # an earlier run may have come as far as the first
        nodes = finish_step(lg, item_id, node) or nodes
    applied = lg.mode == "apply"
    if ahead:
        print(("#%s went past %s, as its one-pager says." if applied else "Preview: with --apply #%s goes past %s, as its one-pager says.") % (
            item_id, ", ".join("“%s”" % one["node"]["name"] for one in ahead)))
    if applied or not ahead:
        say_whose(lg, wid, lg.item(item_id), item_id, nodes, by)


def refuse_alone(lg, item_id, it, cur, place, known):
    """Plan of a general task ends when Engineering, Quality and Infrastructure can start on it together, and Review when what the other two
    prepared is there (1.3.0, the researcher 12-26)."""
    if place not in ("plan", "review"):
        return
    held = core.task_data(lg, it) | known
    lines = core.start_lacks(lg, item_id, held) if place == "plan" else core.awaited(lg, item_id, held)
    if lines:
        raise core.LedgerError("Of #%s, “%s” cannot be confirmed yet:\n  %s" % (item_id, cur["name"], "\n  ".join(lines)))


def is_scribes(lg, wid, node):
    return lg.contract.role(core.role_slot(lg, wid, node))["who"] == "scribe"


def check_by(lg, wid, it, node, by, what):
    label, allowed = core.responsible(lg, wid, it, node)
    if is_scribes(lg, wid, node):
        return label
    if not by:
        raise core.LedgerError("The acceptor of the step “%s” is %s: add --by <name of the session that asks>; for what the researcher asked for, --by researcher" % (node["name"], label))
    if not allowed(by):
        # 1.1.8: a step of the entry's is asked for by the router in its place (the entry asks the scribe for nothing),
        # under the entry's name. Named as its own, the router was sent to "the session the step belongs to".
        entry, router = core.fixed_session(lg, "pmo-coordinator"), core.fixed_session(lg, "pmo-router")
        how = ("the router asks for it in the place of the entry, and the registration request says “by %s”" % entry if by.lower() == router.lower() and allowed(entry)
               else "have the acceptor ask for it")
        raise core.LedgerError("The acceptor of the step “%s” is %s, and %s cannot ask the scribe to %s; send it back to the one that asked: %s" % (node["name"], label, by, what, how))
    return label


NOT_AGREED = ("Nothing was written. “%s” of #%s goes by what %s said, and that did not come with the request:\n  %s\n"
              "Ask for it where the request came from, and do not write it yourself. Then run %sworkitem.py confirm %s --by %s --node %s --note '<what %s said>' --apply")
WHOSE_WORDS = {"interview": "the researcher", "accept": "the sender"}


def check_agreed(lg, wid, item_id, nodes, node, by, words):
    """Two steps end with what somebody says, which comes with the request and is kept, so that a later session can look it up (1.3.0). Interview, the
    first step of a general task: the researcher agrees to what is wanted. A fast-forward has nothing to go by there. Accept delivery of a request: its
    sender has held the delivery against the acceptance criteria."""
    step = core.relay_step(lg, wid, nodes, node) or core.request_step(lg, wid, nodes, node)
    whose = WHOSE_WORDS.get(step)
    lacks = item_data.before_confirm(lg.spec, step, {}, words) if whose else []
    if lacks:
        raise core.LedgerError(NOT_AGREED % (node["name"], item_id, whose, lacks[0], core.RUN, item_id, by, node["key"], whose))


NO_OPINION = ("Nothing was written. Version %d of “%s” of #%s came after version %d, and nothing here says what the sender had against version %d. The coordinator that sent the "
              "request writes it into a file, or that the plan was changed without a word from them, and runs %sdocs.py append %s --file <file> --apply. Then run this command again.")


def check_opinion(lg, item_id, it, wid, link):
    """A plan that was changed is agreed to once the version before has its answer: a coordinator that said it in a message alone left nothing in Feishu."""
    label, version = lg.label(wid, lg.key_of(wid, "plan_link")), core.handed_in(lg, item_id, it, wid, "plan_link", link)[1]
    before = core.version_before(core.field_documents(lg, item_id, label), version)
    if before and item_data.before_confirm(lg.spec, "returned", {}, before.get("said")):
        raise core.LedgerError(NO_OPINION % (version, label, item_id, before["version"], before["version"], core.RUN, item_id))


def verdict(lg, item_id, it, wid, kind, by, words, day, link=None):
    """The entry for Activity log on what a request's sender says of its plan (kind agreed) or of its delivery (accepted, returned): {rec, url, due, line},
    due being what it goes by in the lists of a command that stops halfway."""
    slot = "plan_link" if kind == "agreed" else "delivery_link"
    (rec, version), label = core.handed_in(lg, item_id, it, wid, slot, link), lg.label(wid, lg.key_of(wid, slot))
    return {"rec": rec, "url": lg.doc_url(item_id, it), "due": "the line on version %d of “%s” in %s" % (version, label, orgspec.LOG),
            "line": orgspec.text("log." + kind, tag=lg.tag, document=label, version=version, date=day, by=by, note=words or orgspec.text("log.no_words"))}


NOT_LOGGED = ("Reminder: %s did not go in: %s. #%s went on without it. Write what stands below into a file as it is, and run "
              "%sdocs.py append %s --file <file> --apply:\n  %s")
MAYBE_LOGGED = ("Reminder: nobody heard whether %s went in: %s. #%s went on. Look at the end of its main document. When it is not there, write what stands below into a "
                "file as it is, and run %sdocs.py append %s --file <file> --apply:\n  %s")


def log_verdict(lg, item_id, one):
    """Write an entry (verdict). The step it is of stands: when the entry does not go in, the command goes on, and prints it for the session to put there."""
    line, due = one["line"], one["due"]
    try:
        lg.lark("docs", "+update", "--doc", one["url"], "--command", "append", "--doc-format", "markdown", "--content", "-", write=[due], stdin=line + "\n")
        print(("Written into “%s” of #%s: %s" if lg.mode == "apply" else "Preview: with --apply this goes into “%s” of #%s: %s") % (orgspec.LOG, item_id, line))
    except core.LedgerError as e:
        why = core.without_stop(core.one_line(str(e).split("\n", 1)[-1])[:pool.ERROR_SHOWN])               # of a command that failed, without the command
        print((MAYBE_LOGGED if due in lg.unsure else NOT_LOGGED) % (due, why, item_id, core.RUN, item_id, line.replace("\n", "\n  ")))
        lg.due, lg.unsure = ([name for name in names if name != due] for names in (lg.due, lg.unsure))        # said here: no other run writes it
    core.keep_said(lg, one["rec"], line)


def stamp(ms):
    """A time of Feishu's as the scripts write one."""
    return datetime.datetime.fromtimestamp(ms / 1000).astimezone().isoformat(timespec="seconds")


def clock(ms):
    return datetime.datetime.fromtimestamp(ms / 1000).astimezone().strftime("%Y-%m-%d %H:%M:%S")


def confirm(lg, item_id, by=None, pairs=None, node=None, wid_hint=None, option=None, executor=None, note=None, standing=None, no_standing=None):
    """Finish the step a work item is at.

    The space says what the step still lacks; --set values are written first. The
    scripts' own checks come before anything is written: who asks, the signature a
    required field refers to, a --set that would change a frozen field of a signed task,
    and, before the step that requires the conclusion, whether a frozen field was changed
    after it was signed.
    On a decision's Decide step two things may be said, both optional. option is the option the
    researcher picked (“none” for none of the table): a record, kept in the receipt and a comment;
    nothing is released by it. executor hands the decision to a session in place of the executor its
    draft names, for when that is Researcher and the researcher picked an option that needs
    nothing done by hand: the executor its receipt keeps becomes the session, with no researcher_action, the
    space's two fields and SoloLab data follow where it has them, and from then on the decision goes as one
    a session carries out, also once it is rolled back.
    Who decided a decision, when and which option go into its SoloLab data with the decision text. What the researcher approves with
    one that has signs goes into the SoloLab data of its source task, last of all (approval_asked, 1.3.0).
    node is the step meant, by its key or its name: the one in progress, or one that is confirmed already (1.3.0). Then a run
    that stopped halfway is run again, with the same values: nothing is confirmed, and what that run had not come to is made up. Without node
    that is also what the researcher's command does on a decision that is decided. When it asks for an approval, note is then what they say
    of it now, and is recorded in place of what they said before (approval_asked).
    A general task then goes past the steps its one-pager leaves out, each with a comment that says why (skip, 1.3.0); given the ID
    alone, on such a step, the command does nothing else.
    note (1.2.0) becomes a comment once the step is confirmed, "“<node>” done (<session name>): <note>": what the session that
    asked wants kept with it. The first step of a general task is not confirmed without it (check_agreed). What the coordinator that sent a request
    says of the plan it agrees to and of the delivery it accepts goes into Activity log of the request package (verdict, 1.3.0), and the comment says no more
    than that. The plan may be agreed to without a word, and is an entry all the same.
    """
    return confirm_step(lg, item_id, by, pairs, node, wid_hint, option, executor=executor, note=note, standing=standing,
                        no_standing=no_standing)


def decided_note(choice, executor=None, packaged=None):
    """What a comment records about how Decide was confirmed: the option picked with the irreversible actions it
    lists (choice, from --option), and the session the decision was handed to in place of the executor its draft names
    (executor, from --executor; packaged is the one before). "" when neither was said."""
    parts = []
    if choice and choice.get("name") == orgspec.NOTHING:
        parts.append(orgspec.text("comment.option_none"))
    elif choice:
        listed = orgspec.text("semicolon").join(a.get("text") or a.get("name") or "" for a in orgspec.option_actions(choice))
        parts.append(orgspec.text("comment.option_does" if listed else "comment.option", option=choice["name"], actions=listed))
    if executor:
        parts.append(orgspec.text("comment.executor", name=executor, before=packaged or orgspec.text("comment.executor_blank")))
    return orgspec.text("semicolon").join(parts)


# 1.1.8: what a session is to do next is said where it does it. The role text injected into a context is short
# now, and a step that only the role text named was the one a session left out: it did the step when the output
# of the command it had just run named it. So a confirmation prints the message that follows from it, as it is to
# be sent, for the scribe to send or to put into the 【Registration receipt】; the receipt is how anything the scribe is told
# reaches the session that asked.
def step_notice(lg, wid, it, item_id, nodes, node, by):
    """Lines for the scribe once a project task has come to a step: the 【Notice】 for the coordinator the step belongs to,
    which names the section of its role file that says how a step is carried. That coordinator asked for this
    confirmation itself (by) when the step before was its own too: then the sentence goes into the receipt.
    Nothing for a step of the scribe or the researcher, and nothing on other work items. The entry's role file
    has no such section, so its notice names none. The notices of a general task are other ones (general_notice), and its last step
    has one too: for the coordinator who opened the task, whose the first step was."""
    if wid != lg.contract.main_line():
        return []
    step = core.relay_step(lg, wid, nodes, node)
    lead = core.lead_session(lg, wid, it, nodes[0] if step == "archive" else node)
    if not lead:
        return []
    if step:
        said = general_notice(lg, wid, it, item_id, nodes, node, lead)
    else:
        said = "The project task has come to “%s”, and your team is the acceptor of this step. First run %sledger.py next %s to see the required fields" % (node["name"], core.RUN, item_id)
        if lead.lower() != core.fixed_session(lg, "pmo-coordinator").lower():
            said += "; before you fill in fields, hang up supporting material or ask the scribe to confirm the node, read the section “%s” of your role file" % core.pool.STEP
        said += "."
    how = ("%s is the one that asked: write the sentence below into the receipt, and send no other message." % lead if core.same_session(by, lead) else
           "Send %s this 【%s】:" % (lead, lg.spec.term("msg", "notice")))
    return [how, "%s: %s" % (core.message_head(lg, "notice", item_id, core.fixed_session(lg, "pmo-scribe"), lead), said)]


def general_notice(lg, wid, it, item_id, nodes, node, lead):
    """What lead is told of a general task that has come to a step: no request package goes from step to step, so this has the links of what there
    is to read. A step that was skipped holds the link of the one-pager (skips_ahead), which is no document of its own."""
    pager = lg.doc_url(item_id, it)
    links = {lg.spec.term("data", "sheet.general"): pager}
    for f in (f for n in nodes for f in n["required"] if f["field_type"] == "link"):
        url = core.plain(it["fields"].get(f["field_key"]))
        if url and url != pager:
            links[lg.label(wid, f["field_key"])] = url
    listed = ", ".join("%s: %s" % link for link in links.items())     # a semicolon after a link would be taken for a part of it
    at = "“%s” has come to “%s”" % (core.one_line(it["name"]), node["name"])
    if core.is_last(node):
        skips = core.settled_of(lg, it).get("skips") or {}
        left = ["“%s”" % n["name"] for n in nodes if core.relay_step(lg, wid, nodes, n) in skips]
        return "%s. %s %s %s. To close it, %s." % (at, core.page_first(node), "Skipped: %s." % ", ".join(left) if left else "No step was skipped.", listed, (
            "have the router %s get it archived" % core.fixed_session(lg, "pmo-router") if carried_by_entry(lg, lead) else
            "ask the scribe %s to archive it" % core.fixed_session(lg, "pmo-scribe")))
    return "%s. The step is yours, as %s. %s %s. Go on with %sledger.py next %s, which says what the step requires." % (
        at, core.responsible(lg, wid, it, node)[0], core.page_first(node), listed, core.RUN, item_id)


def back_notice(lg, wid, it, item_id, nodes, target, left, by, reason):
    """Lines for the scribe once a general task went back (1.3.0): the 【Notice】 for the coordinator of the step it is at now, with who had it rolled back, from which
    step and why. What the reason links to, a review doc for one, stands in it. A step that the one-pager leaves out is nobody's to do: the command goes past it."""
    if core.relay_step(lg, wid, nodes, target) in (core.settled_of(lg, it).get("skips") or {}):
        return ["“%s” is left out by the one-pager. Next, to go past it again: %sworkitem.py confirm %s --apply" % (target["name"], core.RUN, item_id)]
    lead = core.lead_session(lg, wid, it, target)
    if not lead:
        return []
    said = "%s had it rolled back%s: %s. %s" % (by, " from “%s”" % left if left else "", core.without_stop(core.one_line(reason)), general_notice(lg, wid, it, item_id, nodes, target, lead))
    how = ("%s is the one that asked: write the sentence below into the receipt, and send no other message." % lead if core.same_session(by, lead) else "Send %s this 【%s】:" % (lead, lg.spec.term("msg", "notice")))
    return [how, "%s: %s" % (core.message_head(lg, "notice", item_id, core.fixed_session(lg, "pmo-scribe"), lead), said)]


def say_whose(lg, wid, it, item_id, nodes, by):
    """Whose the step in progress is, for the scribe to tell them. It is read off the item as it is now: the session a field names may have been
    written with the step before."""
    for node in nodes:
        if node["status"] == "doing":
            print("The acceptor of the step “%s”: %s." % (node["name"], core.responsible(lg, wid, it, node)[0]))
            for line in step_notice(lg, wid, it, item_id, nodes, node, by):
                print(line)


def cross_answer(lg, item_id, it, by, note=None, reason=None):
    """Lines for the scribe once the receiving coordinator has answered a cross-team request: taken on (reason None), with what it
    said of that (note, when it said something), or handed back, with why. They are the 【Notice】 that coordinator sends to the coordinator the request came
    from, for the receipt. A request the entry sent is answered to the router: the entry talks to the researcher
    and the router only, and the inbox hook says so of a message that goes past the router. For the same reason
    the answer to a request the entry is to take on is the router's to pass on: the router asked for the step in
    the entry's place and has the receipt, so the 【Notice】 is the one it sends to the coordinator the request came from."""
    wid, notice = "cross_request", lg.spec.term("msg", "notice")
    taker = (orgspec.executor_of(lg.spec, by) or by) if core.SESSION_NAME.match(by or "") else (       # alg-coordinator as Alg-coordinator
        core.lead_named(lg, lg.text_of(it, "to_sequence")) or "<session name of the coordinator that takes it on>")
    sender = core.lead_named(lg, lg.text_of(it, "from_sequence")) or "<session name of the coordinator that raised it>"     # 1.2.0: no From on it
    entry, router = core.fixed_session(lg, "pmo-coordinator"), core.fixed_session(lg, "pmo-router")
    entrys = sender.lower() == entry.lower()
    taken_by_entry = taker.lower() == entry.lower()
    to = router if entrys else sender
    whom = "the router %s" % to if entrys else "the one that raised it, %s," % to
    via = " (the entry raised this request: the answer goes to the router, not straight to the entry)" if entrys else ""
    told, tell, taken, back = taker, "tell", "taken on", "this request is not taken on"
    if taken_by_entry:                                    # the router passes the entry's answer on
        told, tell, taken, back = router, "pass on to", "the entry %s takes it on" % entry, "the entry %s does not take this request on" % entry
        via = " (the entry takes this request on: its answer goes to the router, which passes it on to the one that raised it; the entry does not send it itself)"
    head = core.message_head(lg, "notice", item_id, told, to)
    if reason is not None:
        return ["Write in the receipt for %s: after it is rolled back, %s %s that the request is not taken on, and why, with this 【%s】%s." % (told, tell, whom, notice, via),
                "%s: %s; it was rolled back. Reason: %s" % (head, back, core.one_line(reason))]
    return ["Write in the receipt for %s: once it is taken on, %s %s that it is taken on, with this 【%s】%s." % (told, tell, whom, notice, via),
            "%s: %s%s" % (head, taken, ". " + core.one_line(note) if note else ", as the request package says.")]


def decided_lines(lg, item_id, rec, executor=None):
    """Lines for the scribe once Decide is confirmed, from what the registration receipt keeps of the draft: the
    work items it names as affected, whose sessions the router tells; and, when the researcher carries it out (1.1.12),
    who writes the researcher to-do of the step he takes, and when. All go into the receipt. Nothing for a decision
    registered elsewhere."""
    lines, notice = [], lg.spec.term("msg", "notice")
    affected = rec.get("affected") or []
    if affected:
        lines.append("Work items affected: %s. Put this line into the receipt: the router %s tells the sessions responsible for these work items with a 【%s #%s】; when the router is not the one that asked, the one that asked passes it on to the router with a 【%s #%s】." % (
            ", ".join("#%s" % i for i in affected), core.fixed_session(lg, "pmo-router"), notice, item_id, notice, item_id))
    if executor == core.RESEARCHER:                   # A11: no to-do from the draft; the session waiting on the step writes it
        lines.append("The researcher carries it out. As soon as the step that they have to do by hand can be written down (what, why, when it counts as done, and why it is theirs), the session that waits for its result runs todo.py add --for %s; "
                     "when that can be written now, do it now. Put this line into the receipt." % item_id)
    return lines


# 1.3.0: what the researcher approves with a decision that has signs is kept on its source task (core.approval).
NOT_KEPT = ("Nothing was written. With decision #%s the researcher approves what documents of #%s say, and that cannot be recorded:\n  %s\n"
            "Put it right, then run the same command again.")


def approved_later(lg, task, kept, item_id, day, since):
    """Is kept, an approval a task has, from another decision than item_id or from the web page, and one given after that was decided, on day, at since (ms)?
    An approval says the day alone. On one day the steps of the two decisions tell; one that was taken back since has no time, and stays."""
    if not kept or kept["decision"] == int(item_id):
        return False
    if kept["at"] != day:
        return kept["at"] > day
    if kept["decision"]:
        finished = lg.flow_nodes(kept["decision"])[0]["finished_at"]
    else:                                                  # the step they finished there (ticked_spec)
        nodes = lg.flow_nodes(task)
        finished = next((n["finished_at"] for n in nodes if core.relay_step(lg, lg.contract.main_line(), nodes, n) == "spec"), None)
    return not finished or finished > since


def approval_asked(lg, item_id, rec, by, words, day, since=None, anew=False):
    """What a decision with signs writes on its source task: {task, fields, approved, script, said, due, names}, approved None when the comment alone is
    missing there; None when nothing is, and for a decision that asks for no approval. All that it takes is read here, so that a document that
    cannot be read stops the command before its first write. since: when (ms) the decision was decided, if that was before this run. What was
    recorded then stays as it is, whatever the documents say by now, and so does what a later decision approved, unless the researcher
    approves anew, in these words. What was not recorded then is taken as it was at that time: the version that had gone up, and what it said.
    item_id is None for a step of the source task that the researcher finished on the web page (ticked_spec); words is its name then."""
    signs = (rec.get("data") or {}).get("signs")
    if not signs:
        return None
    task, spec = str(rec["data"]["source_task"]), lg.spec
    it, wid = core.typed_item(lg, task)
    it, held = up_to_date(lg, task, it), core.receipt_of(lg, task)
    held_there = {sign: core.approval(lg, it, sign, any_state=True) for sign in item_data.SIGNED}
    # one of this decision that they took back is to be recorded anew; one of a later decision keeps an earlier one out also then
    was = {sign: None if kept and kept["withdrawn"] and item_id and kept["decision"] == int(item_id) else kept for sign, kept in held_there.items()}
    now = {"decision": item_id and int(item_id), "words": words, "at": day, "withdrawn": None}

    def tell(kept, documents=()):
        if not item_id:
            return orgspec.text("comment.approved_ticked", by=by, date=day, step=words,
                                documents="\n".join(orgspec.text("pair", name=name, value=url) for name, url in documents))
        return orgspec.text("comment.approved", by=by, date=kept["at"], decision=item_id, note=kept["words"],
                            documents="\n".join(orgspec.text("pair", name=name, value=url) for name, url in documents))
    if since and not anew and item_id:
        signs = [sign for sign in signs if not approved_later(lg, task, was[sign], item_id, day, since)]
        if not signs:
            return None
        # The comment goes last. Once it is there nothing is missing. One that is older than since tells of an approval the researcher
        # took back, and so does what is recorded with it.
        mine = [sign for sign in signs if (was[sign] or {}).get("decision") == int(item_id)]
        last = was[mine[0]] if mine else now
        if is_left(lg, task, tell(last), since):
            return None
        if mine and not is_left(lg, task, tell(last)):
            documents = [(spec.term("data", slot), doc["url"]) for sign in mine
                         for slot, doc in zip(core.signed_documents(lg, sign), was[sign]["documents"])]
            return {"task": task, "fields": [], "approved": None, "names": documents, "due": [], "said": tell(last, documents), "script": {}}
    if it["state"] in core.system_states(spec, lg.space_type(wid), wid):       # Feishu refuses every write to it
        raise core.LedgerError(NOT_KEPT % (item_id, task, "#%s was terminated on the web page" % task))
    script, budget = held.get("script") or {}, lg.text_of(it, "total_budget")

    def newest(slot):
        """What went up last, though the scribe may not have put it into the field yet; but a link the field holds that attach did not print."""
        link, uploads = lg.text_of(it, slot), core.field_documents(lg, task, lg.field(wid, slot)["name"])
        if core.same_doc(link, lg.text_of(it, "main_doc")):      # from when Write spec was left out (skips_ahead): no spec
            link = ""
        if since and not anew:
            there = [r for r in uploads if core.parse_stamp(r["created_at"]).timestamp() * 1000 <= since]
            link = "" if any(core.same_doc(r["doc"], link) for r in uploads) else link
            uploads = there
        return uploads[-1] if uploads and (not link or any(core.same_doc(r["doc"], link) for r in uploads)) else {"doc": link, "given": script}
    approved, lines, documents, version = dict(held_there), [], [], {}
    for sign in signs:
        kept = approved[sign] = now | {"documents": [], "total_budget": json.loads(budget) if budget else None}
        if sign == "sign_off":
            up, before = newest("eval_protocol"), core.signed_values(lg, it)
            kept["eval_set_version"] = (up.get("given") or {}).get("eval_set_version")
            if core.same_doc(up["doc"], before.get("eval_protocol")):        # signed before: what the task says of it by now counts
                kept["eval_set_version"] = script.get("eval_set_version") or kept["eval_set_version"]
            if core.same_doc(up["doc"], lg.text_of(it, "eval_protocol")):    # with a link put in on the web page no command brought it along
                version = {"eval_set_version": kept["eval_set_version"]}
        lines += ["%s: the task has none" % spec.term("data", slot) for slot in item_data.SIGNED[sign] if slot in kept and kept[slot] is None]
        for slot in core.signed_documents(lg, sign):
            name, url = spec.term("data", slot), newest(slot)["doc"]
            if not url:
                lines.append("%s: no document was attached, and the field is empty" % name)
                continue
            try:
                text, revision = core.reads_then(lg, url, since) if since and not anew else core.reads_now(lg, url)
            except core.LedgerError as e:
                lines.append("%s: %s could not be read: %s" % (name, url, core.one_line(str(e).split("\n", 1)[-1])[:pool.ERROR_SHOWN]))
                continue
            kept["documents"].append({"url": url, "revision_id": revision})
            documents.append((name, url))
            if sign == "code_spec":
                kept["approves"] = core.approved_section(lg, text)
                if not kept["approves"]:
                    lines.append("%s: %s has no section “%s”, which docs.py attach writes on top of it" % (name, url, spec.term("data", "approves")))
    lines = lines or item_data.wrong(spec, "approved", approved, "approved") or item_data.too_long(
        item_data.view(spec, held["data"], script | {"approved": approved}))
    if lines:
        raise core.LedgerError(NOT_KEPT % (item_id, task, "\n  ".join(lines)))
    seal, said = lg.contract.flow["freeze"]["sealed_by"], tell(now, documents)
    fields = [lg.entry(wid, seal, item_id)] if "sign_off" in signs and not core.holds(it, lg.field(wid, seal), item_id) else []
    changed = bool(fields) or approved != held_there or any(script.get(key) != value for key, value in version.items())
    if since and not changed and is_left(lg, task, said, since):
        return None
    keys = [*(f["field_key"] for f in fields), lg.key_of(wid, "script_data")] if changed else []
    return {"task": task, "fields": fields, "approved": approved if changed else None, "names": documents,
            "due": ["the field “%s” of #%s" % (lg.label(wid, key), task) for key in keys], "said": said, "script": version}


def keep_approval(lg, given):
    """Write what approval_asked put together: SoloLab data and, of a signature, its field in one write, then the comment, which is for people.
    A decision the researcher had taken back holds nothing any more once all it had approved on the task is approved again."""
    begin(lg, given["task"])
    if given["approved"]:
        core.put_data(lg, given["task"], given["fields"], named=given["due"], approved=given["approved"], **given["script"])
    add_comment(lg, given["task"], "%s %s" % (lg.tag, given["said"]), comment_due(given["said"]))
    print("%s on #%s what the researcher approved: %s." % (
        "Recorded" if lg.mode == "apply" else "Preview: with --apply, recorded", given["task"], ", ".join("“%s” %s" % pair for pair in given["names"])))
    held = core.task_data(lg, lg.item(given["task"])).get("approved") or {} if lg.mode == "apply" else {}
    counts = {sign for sign, kept in held.items() if kept and not kept["withdrawn"]}
    core.release(lg, lambda e: e.get("task") == given["task"] and e.get("signs") and set(e["signs"]) <= counts, "the researcher approved that again")


def withdrawal(lg, task, by, note, decision=None, but=()):
    """What takes back what the researcher approved of a project task in a decision, or by finishing Write spec on the web page (None): (the
    names of its writes, what writes them); None when nothing was approved that way. From then on the task does not get past the step that
    needs it. It is written before the decision goes back, so that the task has stopped wherever the command does. but: the signs that stay."""
    it, day = task_that_goes_on(lg, task), core.now()[:10]
    held = {sign: core.approval(lg, it, sign, any_state=True) for sign in item_data.SIGNED} if it is not None else {}
    mine = [sign for sign, kept in held.items() if sign not in but and kept and kept["decision"] == (decision and int(decision))]
    if not mine:
        return None
    it, left = up_to_date(lg, task, it), [sign for sign in mine if not held[sign]["withdrawn"]]
    said = orgspec.text("comment.withdrawn" if decision else "comment.withdrawn_ticked", by=by, date=day if left else held[mine[0]]["withdrawn"], note=note, decision=decision)
    due = ["the field “%s” of #%s" % (lg.spec.field_name("script_data"), task)] if left else []

    def write():
        begin(lg, task)
        if left:
            now = {sign: core.approval(lg, lg.item(task), sign, any_state=True) for sign in item_data.SIGNED}
            core.put_data(lg, task, named=due, approved=now | {sign: held[sign] | {"withdrawn": day} for sign in left})
            print("%s on #%s: %s." % ("Taken back" if lg.mode == "apply" else "Preview: with --apply, taken back", task, ", ".join(
                "“%s”" % lg.spec.term("data", slot) for sign in left for slot in item_data.SIGNED[sign])))
        add_comment(lg, task, "%s %s" % (lg.tag, said), comment_due(said), not left and said)
    return [*due, comment_due(said)], write


def overturn(lg, item_id, by, note):
    """The researcher takes back what they decided (1.3.0): what it approved is withdrawn, and the decision waits for them again, with what it had
    on hold. Run again, it goes on from where it stopped. Given a project task, it takes back what they approved on the web page."""
    note = (note or "").strip()
    if by != core.RESEARCHER or not note:
        raise core.LedgerError("Nothing was written: overturn writes down what the researcher said, and goes with --by researcher and --note '<their words>'")
    it = lg.item(item_id)
    if it is not None and it["type"] == lg.contract.main_line():
        back = withdrawal(lg, item_id, by, note)
        if not back:
            raise core.LedgerError("Nothing was written: the researcher approved nothing of #%s on the web page. What they approved in a decision is taken back with "
                                   "the ID of that decision, which %sledger.py get %s names" % (item_id, core.RUN, item_id))
        begin(lg, item_id, *back[0])
        back[1]()
        return
    if it is not None and it["type"] != "decision":
        raise core.LedgerError("Nothing was written: #%s is no decision, and overturn takes back what the researcher decided" % item_id)
    if it is not None and core.finished(lg, it["state"], "decision"):
        deprecate(lg, item_id, by, note)                   # its steps stay: what counts from now on is another decision
        hold_again(lg, item_id)
        print("#%s is “%s” and does not wait again. For another answer its author writes another decision, with %s in supersedes." % (item_id, it["state"], item_id))
        return
    rollback(lg, item_id, "started", note, by)


def aside(lg, work):
    """Do something the command was not asked for, before it: what is written, or fails, is in none of its lists. The reason when it fails."""
    kept = {name: getattr(lg, name) for name in ("done", "due", "unsure", "again", "reread", "look", "spare", "tried") if hasattr(lg, name)}
    for name in ("done", "due", "unsure"):
        setattr(lg, name, [])
    try:
        work()
    except core.LedgerError as e:
        return core.without_stop(core.one_line(str(e).split("\n", 1)[-1])[:pool.ERROR_SHOWN])
    finally:
        for name, value in kept.items():
            setattr(lg, name, value)
    return None


def catch_up(lg, cmd, item_id=None):
    """Record what the researcher did on the web page, before a command of the scribe's writes (1.3.0). A pending decision whose Decide is
    finished there is confirmed as it was at that moment: its status, what it takes the place of, what it approves on its task, and the notice
    for who carries it out. One that was registered minutes ago is looked at only when the command moves its task on. One that does not
    take it stays pending, and the next command goes on with it. So is the code spec of a general task whose Write spec they finished there."""
    if lg.mode != "apply":
        return
    pending, moves = core.load_gates(lg.root)["pending"], cmd in ("confirm", "forward", "archive")
    ids = [i for i in pending if i in core.long_pending({"pending": pending}) or moves and str(
        (core.receipt_of(lg, i).get("data") or {}).get("source_task")) == str(item_id)]
    over = core.system_states(lg.spec, lg.space_type("decision"), "decision") if ids else ()
    for i, it in core.left_waiting(lg, [i for i in ids if i != str(item_id)]).items():
        node = (lg.flow_nodes(i) or [{}])[0] if it and it["state"] not in over else {}
        if node.get("status") != "finished":
            continue                                       # terminated or deleted there: prune_pending
        print("#%s was decided on the web page. It is recorded now, as it was then:" % i)
        why = aside(lg, lambda: confirm_step(lg, i, core.RESEARCHER, node=node["key"]))
        if why:
            print("Reminder: not all of it is recorded for #%s: %s. It stays among the pending decisions, and the next command goes on with it." % (i, why))
    if item_id and (moves or cmd == "overturn"):           # a click that is taken back is recorded first, or the next command would take it for good
        ticked_spec(lg, item_id)


def ticked_spec(lg, task):
    """The researcher finished Write spec of a general task on the web page: that approves its code spec as it was then."""
    it = lg.item(task)
    if it is None or it["type"] != lg.contract.main_line() or not core.receipt_of(lg, task).get("data"):
        return
    nodes = lg.flow_nodes(task) or []
    step = next((n for n in nodes if core.relay_step(lg, it["type"], nodes, n) == "spec"), None)
    if (step is None or step["status"] != "finished" or core.edited_data(lg, task, it)[0] or core.approval(lg, it, "code_spec", any_state=True)
            or "spec" in (core.settled_of(lg, it).get("skips") or {}) or not lg.text_of(it, "code_spec")):
        return
    at = step["finished_at"]
    if any(is_left(lg, task, orgspec.text(key, step=step["name"], reason="", by="", note=""), step["started_at"])
           for key in ("comment.skipped", "comment.step_done", "comment.forwarded")):
        return                                             # a command of the scribe's went past it, which says so there

    def record():
        keep_approval(lg, approval_asked(lg, None, {"data": {"signs": ["code_spec"], "source_task": int(task)}}, core.RESEARCHER, step["name"], clock(at)[:10], at))
    why = aside(lg, record)
    if why:
        print("Reminder: “%s” of #%s was finished on the web page, and what that approves could not be recorded: %s" % (step["name"], task, why))


def carried_by_entry(lg, executor):
    """Is the session that carries a decision out the entry? Every session has the scribe archive the decision once
    it has carried it out, but the entry: it asks the scribe for nothing, and the router has it archived, as the
    entry's role file says of a decision it carries out itself."""
    return (executor or "").lower() == core.fixed_session(lg, "pmo-coordinator").lower()


def then_write_spec(lg, rec):
    """The command that follows once the researcher approved the code spec of a general task (1.3.0): Write spec has waited for that, and the scribe
    confirms it in one go with the decision, then archives the decision (then_archive). None when the task is at another step. rec: the
    decision's receipt."""
    data = rec.get("data") or {}
    task = str(data.get("source_task") or "")
    it = lg.item(task) if "code_spec" in (data.get("signs") or []) else None
    held = core.approval(lg, it, "code_spec") if it is not None else None
    if not held or held["decision"] != int(rec["work_item_id"]):
        return None
    wid, nodes = it["type"], lg.flow_nodes(task)
    step = next((n for n in nodes if n["status"] == "doing" and core.relay_step(lg, wid, nodes, n) == "spec"), None)
    return step and "%sworkitem.py confirm %s --by %s --set code_spec=%s --apply" % (
        core.RUN, task, core.lead_session(lg, wid, it, step), held["documents"][0]["url"])


def then_archive(lg, it):
    """The command that follows Write spec: the decision that approved the spec is carried out with it. None when it is archived already, or when the
    researcher approved the spec on the web page. it: the task."""
    held = core.approval(lg, it, "code_spec")
    did = held and held["decision"]
    decision = lg.item(did) if did else None
    return "%sworkitem.py archive %s --apply" % (core.RUN, did) if decision is not None and decision["state"] == lg.state("decision", "decided") else None


def executor_notice(lg, item_id, executor, it, done=False):
    """Lines for the scribe once a decision a session carries out is decided: the 【Notice】 that tells that session
    what was decided. Who asked for the confirmation is known to the scribe alone (--by researcher): when the
    executor asked, the sentence goes into the receipt. The entry has the router archive the decision, any other
    session the scribe (carried_by_entry). done: the scribe goes on by itself and archives it (then_write_spec)."""
    notice = lg.spec.term("msg", "notice")
    text = core.without_stop(core.one_line(lg.text_of(it, core.DECIDED_TEXT)))
    then = "The scribe confirms the step that waited for it and archives the decision: there is nothing to ask for." if done else (
            "When it is done as decided, ask the router %s to have it archived; do not go to the scribe." % core.fixed_session(lg, "pmo-router")
            if carried_by_entry(lg, executor) else "When it is carried out as decided, ask the scribe at once to archive it.")
    return ["Send %s, which carries it out, this 【%s】; when that is the one that asked, put it into the receipt and send no other message." % (executor, notice),
            "%s: decision #%s is decided, and you carry it out. %s. %s" % (
                core.message_head(lg, "notice", item_id, core.fixed_session(lg, "pmo-scribe"), executor), item_id,
                "What was decided: %s" % text if text else "What was decided stands on the work item (ledger.py get %s)" % item_id, then)]


def executor_lines(lg, item_id, who, it, done=False):
    """The last lines once a decision is decided: the 【Notice】 for the session that carries it out (executor_notice),
    then who carries it out, the line the scribe goes by. who: the executor confirm --executor gave, else the receipt's."""
    carried = who or core.decision_receipt(lg, item_id).get("executor")
    lines = executor_notice(lg, item_id, carried, it, done) if carried and carried != core.RESEARCHER else []
    return lines + (["Carried out by: %s." % carried] if carried else [])


def registration_settled(lg, item_id, picked, it):
    """What follows Decide confirmed at registration, as lines for the scribe: it waits no more (settle), the decisions it
    supersedes are marked, then who archives it once carried out (the router has the entry's archived), what the draft
    names as affected, the 【Notice】 for the executor and the
    executor last. confirm_step does it after its transition; decide_at_registration again when a step after the
    transition failed. it: the decision as read after the transition."""
    settle(lg, item_id)
    mark_superseded(lg, item_id)
    rec = core.decision_receipt(lg, item_id)
    executor = rec["executor"]
    return (["Registered and carried out at once: go by the option “%s”, and when it is done, ask %s to archive it." % (picked["name"], "the router" if carried_by_entry(lg, executor) else "the scribe")]
            + decided_lines(lg, item_id, rec, executor) + executor_lines(lg, item_id, None, it))


def check_step(lg, item_id, it, wid, nodes, cur, pairs, sets):
    """What confirm holds a step against before it writes: what the space still asks for, the frozen fields and the output
    of the steps before. Returns sets with their documents (attach_documents)."""
    given, signature = {v["field_key"]: v["field_value"] for _, v in sets}, [key for _, key in core.sign_slots(lg, wid, cur)]
    lacking = [f for f in lg.unfinished(item_id, cur["key"]) or [] if f.get("key") not in signature]      # signature_due fills that in
    missing = [lg.label(wid, f.get("key")) for f in lacking if f.get("class") == "field" and given.get(f.get("key"), "") == ""]
    missing += [lg.label(wid, key) for key in sorted(core.stand_ins(lg, wid, it, nodes, cur)) if key not in given]
    missing += [lg.label(wid, k) for k, v in given.items() if v == "" and k in {r["field_key"] for r in cur["required"]}
                and lg.label(wid, k) not in missing]
    other = sorted({str(f.get("class")) for f in lacking if f.get("class") != "field"})
    if missing or other:
        parts = []
        if missing:
            parts.append("Fill in first: %s (with --set <field>=<value>)" % ", ".join(missing))
        if other:
            parts.append("The space asks for something else too (%s), which the command line cannot fill in: ask the researcher to look at this node on the web" % ", ".join(other))
        raise core.LedgerError("Of #%s, “%s” cannot be confirmed yet. %s" % (item_id, cur["name"], "; ".join(parts)))
    sets = attach_documents(lg, item_id, it, wid, sets)         # local files: the documents their sessions uploaded
    shown = given_values(lg, wid, pairs, sets)                   # 1.2.0: a signed task's frozen fields stay as they are
    core.refuse_frozen(lg, item_id, wid, it, {k: v for k, v in shown.items() if not core.holds(it, lg.field(wid, k), v)})
    earlier_outputs(lg, item_id, it, wid, nodes, cur, pairs, sets)
    return sets


def check_rerun(lg, item_id, it, wid, cur, pairs, sets, who, choice, signs):
    """confirm on a step that is finished: its values have to be the ones the step was confirmed with, since none is written any more.
    Returns sets with their documents (attach_documents)."""
    sets = attach_documents(lg, item_id, it, wid, sets)
    other = [lg.label(wid, key) for key, value in given_values(lg, wid, pairs, sets).items() if not core.holds(it, lg.field(wid, key), value)]
    data, handed = core.data_keys(lg.text_of(it, "script_data")) or {}, False
    if who and data.get("executor") != json.dumps(who):
        other, handed = other + ["--executor"], True
    if choice and "decided_by" in data and data.get("option") != json.dumps(choice.get("key")):
        other.append("--option")
    if other:
        then = "A new value goes in with %sworkitem.py update %s --set <field>=<value> --by <session> --note '<why>'" % (core.RUN, item_id)
        if handed:
            then = "For another session to carry it out, first run %sworkitem.py rollback %s --to started --by %s --reason '<why>'" % (core.RUN, item_id, ASKED_BY_RESEARCHER)
        elif signs:
            then = "What the researcher says of the approval now goes into --note '<their words>', without --set"
        raise core.LedgerError("#%s: “%s” is confirmed already, with something else in %s. On such a step the command only makes up what a run that "
                               "stopped halfway had not come to. %s" % (item_id, cur["name"], ", ".join(other), then))
    return sets


def confirm_step(lg, item_id, by=None, pairs=None, node=None, wid_hint=None, option=None, at_registration=None,
                 executor=None, note=None, standing=None, no_standing=None):
    """confirm, and the confirmation a registration does (at_registration: the option the draft's default action names,
    decide_at_registration)."""
    it, wid = core.typed_item(lg, item_id, wid_hint)
    note = (note or "").strip() or None
    spec = lg.spec
    sets = parse_sets(lg, wid, pairs)
    nodes = lg.flow_nodes(item_id)
    if nodes and not node and wid == "decision" and by == core.RESEARCHER and nodes[0]["status"] == "finished":     # node: see confirm
        node = nodes[0]["key"]
    rerun = next((n for n in nodes or [] if node in (n["key"], n["name"]) and n["status"] == "finished"), None)
    since = rerun and rerun["finished_at"]                      # a comment the step got when it was confirmed before is another one
    pending = ((lg.states.get("decision") or {}).get("pending") or {}).get("name")
    deciding = wid == "decision" and it is not None and (rerun is nodes[0] if rerun else bool(pending) and it.get("state") == pending)
    if deciding:
        refuse_ended(lg, item_id, it, "superseded", *["deprecated"] * bool(rerun))
    if it is not None and not deciding:                 # offline nothing can be read: commands only
        for flag, value, how in (("--option", option, "record the option that was picked in a comment, with workitem.py comment"),
                                 ("--executor", executor, "to change who carries it out, first run workitem.py rollback %s --to started --reason '<reason>' --by researcher, "
                                                          "then confirm “Decide” with --executor" % item_id)):
            if value is not None:
                raise core.LedgerError("%s goes only with the confirmation of “Decide” of a decision: #%s is a %s, and is “%s” now%s" % (
                    flag, item_id, spec.term("wi", wid), it["state"],
                    "; this step is confirmed already (the researcher may have decided on the web): " + how if wid == "decision" else ""))
    if deciding:                                        # without the receipt no option would be known, and that is what has to be said
        core.refuse_edited_data(lg, item_id, it)
    options = decision_options(lg, item_id) if deciding else None
    choice = at_registration or (chosen_option(options, option, item_id) if deciding else None)
    # 1.1.8: the decision has an options table and nothing says which option was picked. A preview lists the table,
    # so that the scribe adds --option before it applies; applied without it, the output says how to add the record.
    unpicked = ", ".join(o.get("name") or "" for o in options or []) if deciding and choice is None and not (
        rerun and core.receipt_of(lg, item_id).get("option")) else ""
    stage = None                                        # of a request (core.request_step); offline nobody can tell
    who = changed_executor(lg, executor, item_id)
    rec = core.decision_receipt(lg, item_id) if deciding else {}
    signs = (rec.get("data") or {}).get("signs")
    if signs and note and not rerun:                    # run again, the command would take it for what they say later
        raise core.LedgerError("Nothing was written: #%s asks for an approval, and what the researcher said goes in with --set decided_text='<their words>'. "
                               "Leave --note out; anything else goes in with %sworkitem.py comment %s --text '<text>'" % (item_id, core.RUN, item_id))
    anew, note = (note, None) if signs else (None, note)
    packaged = rec.get("executor")
    if who and who == rec.get("executor"):
        who = None                                      # the one it has already: nothing changes
    record = decided_note(choice, who, packaged) if not at_registration else ""
    said = lambda name: orgspec.text("comment.step_logged" if stage in ("plan", "accept") else "comment.step_done" if by else "comment.step_done_by_nobody",     # noqa: E731
                                     step=name, by=by, note=note, log=orgspec.LOG)
    if nodes is None:                                   # offline: nothing can be read, show the commands
        if sets:
            sets = attach_documents(lg, item_id, it, wid, sets)
            lg.meegle("workitem", "update", "--work-item-id", str(item_id), "--fields",
                      json.dumps([v for _, v in sets], ensure_ascii=False), write=True)
        lg.meegle("workflow", "transition", "--work-item-id", str(item_id), "--node-id", node or "<current node>",
                  "--action", "confirm", write=True)
        if note:
            leave_note(lg, item_id, said(node or "<current node>"))
        return
    cur = rerun or current_node(nodes, item_id, node)
    if core.is_last(cur) and len(nodes) > 1:
        raise core.LedgerError("“%s” is the last step, and confirm does not take it: run %sworkitem.py archive %s --apply" % (cur["name"], core.RUN, item_id))
    it, place, stage = up_to_date(lg, item_id, it), core.relay_step(lg, wid, nodes, cur), core.request_step(lg, wid, nodes, cur)
    skips = core.settled_of(lg, it).get("skips") or {}
    at = next((n for n in nodes if n["status"] == "doing"), None) if rerun else cur
    ahead = skips_ahead(lg, item_id, wid, it, nodes, nodes.index(at), skips) if at else []        # with rerun, what the run that stopped had still to skip
    if not rerun or ahead:
        core.refuse_edited_roster(lg, item_id, it, core.relay_step(lg, wid, nodes, at))  # before who asks is looked at, which goes by it
    lg.again = lg.again or ([] if node else ["--node", cur["key"]])
    if place in skips and not (by or pairs or option or executor or note):               # nobody asks for a step that is left out
        if ahead:
            core.refuse_unapproved(lg, item_id, it, nodes, ahead[-1]["node"])
        begin(lg, item_id, *skip_due(lg, item_id, wid, ahead))
        skip(lg, item_id, wid, nodes, ahead, by)
        return
    check_by(lg, wid, it, cur, by, "confirm this step")
    check_agreed(lg, wid, item_id, nodes, cur, by, note)
    if place in skips and not rerun:                    # a trace that a command did it, and no click of the researcher's (ticked_spec)
        note = note or orgspec.text("comment.left_out")
    roster, known, signature = roster_due(lg, item_id) if place == "idea" and not rerun else {}, {}, []
    sets = report_sets(lg, it, wid, cur, sets)
    if rerun:
        sets = check_rerun(lg, item_id, it, wid, cur, pairs, sets, who, choice, signs)
        if ahead:
            core.refuse_unapproved(lg, item_id, it, nodes, ahead[-1]["node"])
    else:
        sets = check_step(lg, item_id, it, wid, nodes, cur, pairs, sets)
        given = {v["field_key"]: v["field_value"] for _, v in sets}
        known = given_data(lg, item_id, it, wid, sets, cur)
        ahead = skips_ahead(lg, item_id, wid, it, nodes, nodes.index(cur) + 1, roster.get("skips", skips), [v for _, v in sets])      # and on past those after it
        core.refuse_unapproved(lg, item_id, it, nodes, ahead[-1]["node"] if ahead else cur, given)
        core.refuse_frozen(lg, item_id, wid, it, new_data(lg, item_id, None, known) or {})
        if wid == lg.contract.main_line() and "test" not in skips and lg.key_of(wid, "smoke_run_id") in {r["field_key"] for r in cur["required"]}:
            rulebook.refuse_unchecked(lg, str(item_id), it)
        refuse_alone(lg, item_id, it, cur, place, known)
        signature = core.signature_due(lg, item_id, it, nodes, cur, given | known)
    updated, told_of = standing_documents(lg, item_id, wid, nodes, cur, by, standing, no_standing, bool(rerun))
    clicked = deciding and rerun and core.status_of(lg, it) == "proposed" and bool(rec.get("data"))      # on the web page: nothing says it yet
    entry = None
    if stage in ("plan", "accept"):
        plan = next((v["field_value"] for _, v in sets if v["field_key"] == lg.key_of(wid, "plan_link")), None)
        if stage == "plan" and not rerun:
            check_opinion(lg, item_id, it, wid, plan)
        entry = verdict(lg, item_id, it, wid, "agreed" if stage == "plan" else "accepted", by, note, (clock(since) if rerun else core.now())[:10], plan)
        if rerun and entry["rec"] and entry["rec"].get("said") == entry["line"]:
            entry = None                                # the run before got as far as that
    decided = UNDECIDED | {"decided_by": core.AT_REGISTRATION if at_registration else core.BY_RESEARCHER,
                           "decided_at": stamp(since) if clicked else core.now(),
                           "option": (choice or {}).get("key")} if deciding else {}
    moved = {"executor": who, "researcher_action": None} if who else {}
    approval = None
    if deciding:
        given = {v["field_key"]: v["field_value"] for _, v in sets}
        words = anew or given.get(lg.key_of(wid, core.DECIDED_TEXT)) or lg.text_of(it, "decided_text")
        day = (rec.get("decided_at") or clock(since)) if rerun and not anew else decided["decided_at"]
        approval = approval_asked(lg, item_id, rec, by, words, day[:10], since, bool(anew))
    accepted = [lg.entry(wid, "decision_status", "accepted")] if deciding else []
    updated = {} if updated is None else {"standing": updated}
    fields, data = [v for _, v in sets] + accepted + signature, decided if clicked else updated if rerun else decided | roster | known | updated
    (moves, gone), step = misplaced(lg, item_id, it, wid, sets), step_due(cur)
    told = [*([comment_due(said(cur["name"]))] if note else []), *([comment_due(told_of)] if told_of else []), *(superseded_due(lg, rec.get("supersedes"), item_id) if deciding else []), *([comment_due(record)] if record else []),
            *([*approval["due"], comment_due(approval["said"])] if approval else [])]
    before = fields_due(lg, item_id, wid, accepted, **data) if clicked else fields_due(lg, item_id, wid, [], **data) if rerun else [*fields_due(lg, item_id, wid, fields, moved, **data), step]
    begin(lg, item_id, *before, *told, *(place_due(url) for url, *_ in moves), *([entry["due"]] if entry else []), *skip_due(lg, item_id, wid, ahead))
    after = nodes
    if not rerun:
        write_fields(lg, item_id, wid, fields, moved, **data)
        after = finish_step(lg, item_id, cur)
    else:                                               # what the web page has no place for: how it was decided, which standing documents were updated
        write_fields(lg, item_id, wid, accepted if clicked else [], **data)
    if lg.mode == "apply":
        if rerun:
            print("#%s: “%s” was confirmed before. This run makes up what is still missing." % (item_id, cur["name"]))
        it_after = lg.item(item_id) or {}
        state = it_after.get("state")
        doing = [n for n in after if n["status"] == "doing"]
        print("Confirmed: #%s, “%s” is done; now at “%s”, state “%s”." % (
            item_id, cur["name"], ", ".join(n["name"] for n in doing) or "end of the flow", state))
        if deciding and not at_registration and not rerun:            # first, and local: whatever fails after it, the decision waits for nobody
            settle(lg, item_id)
        if note:
            leave_note(lg, item_id, said(cur["name"]), rerun and said(cur["name"]), since)
        if told_of:
            leave_note(lg, item_id, told_of, rerun and told_of, since)
        if place in skips and not rerun:
            print("Reminder: the one-pager leaves “%s” out, and it was confirmed as done. When nothing was done for it, say so with %sworkitem.py comment %s --text '<text>' --apply" % (
                cur["name"], core.RUN, item_id))
        if not ahead:
            say_whose(lg, wid, it_after, item_id, after, by)
        if stage == "take":                                # a cross-team request taken on: its sender hears of it
            for line in cross_answer(lg, item_id, it_after, by, note):
                print(line)
        if deciding and at_registration:
            for line in registration_settled(lg, item_id, choice, it_after):
                print(line)
        elif deciding:
            whole = mark_superseded(lg, item_id)
            if record:                                     # the record of the choice: the receipt has it, a comment says it
                add_comment(lg, item_id, "%s %s" % (lg.tag, record), comment_due(record), rerun and record, since)
                print("%s. Recorded in %sthe comments." % (record, "the receipt and " if rec else ""))      # registered elsewhere: no receipt here
            if who and rec:                                # last: a run that goes on has to know who had it before
                core.update_receipt(lg, item_id, data=rec["data"] | moved)
            if approval:
                keep_approval(lg, approval)
            if rerun and whole:                            # last: until then the next command goes on with it (catch_up)
                settle(lg, item_id)
            if unpicked:
                print("Reminder: this decision has a table of options (%s), and without --option it is not recorded which one was picked. If the request says it, add a comment: "
                      "%sworkitem.py comment %s --text '%s' --apply." % (
                          unpicked, core.RUN, item_id, orgspec.text("comment.option", option="<option>")))
        if wid == "decision" and state == lg.state(wid, "decided") and not at_registration:   # and the executor what was decided
            follows = then_write_spec(lg, rec)
            for line in decided_lines(lg, item_id, rec, who or packaged) + executor_lines(lg, item_id, who, it_after, bool(follows)):
                print(line)
            if follows:
                print("Next, for the step that waited for this: %s" % follows)
        follows = then_archive(lg, it_after) if place == "spec" else None
        if follows:
            print("Next, since the decision is carried out with this: %s" % follows)
    else:
        print("Preview: “%s” of #%s is confirmed already; with --apply the command makes up what is still missing." % (cur["name"], item_id) if rerun else
              "Preview: this would confirm #%s “%s” (%s)." % (item_id, cur["name"], cur["key"]))
        if record:
            add_comment(lg, item_id, "%s %s" % (lg.tag, record), comment_due(record))
        if note:
            leave_note(lg, item_id, said(cur["name"]))
        if told_of:
            leave_note(lg, item_id, told_of)
        if approval:
            keep_approval(lg, approval)
        if unpicked:
            print("This decision has a table of options: %s. When the request says which one the researcher picked, add --option '<option>' accordingly before you run it; when it says “%s”, add --option %s." % (
                unpicked, orgspec.NOTHING, orgspec.NOTHING))
    tidy(lg, moves, gone)                                  # 1.1.6: a link field's versions, each where the new value puts it
    if entry:                                              # last: nothing stops with it
        log_verdict(lg, item_id, entry)
    if ahead:
        skip(lg, item_id, wid, after or nodes, ahead, by)


def researcher_said(lg, cmd, item_id, by, note):
    """What send-back and deprecate begin with: (the decision, the researcher's words)."""
    note = (note or "").strip()
    if by != core.RESEARCHER or not note:
        raise core.LedgerError("Nothing was written: %s writes down what the researcher said, and goes with --by researcher and --note '<their words>'" % cmd)
    it = lg.item(item_id)
    if it is not None and it["type"] != "decision":
        raise core.LedgerError("Nothing was written: #%s is no decision, and %s is for decisions alone" % (item_id, cmd))
    return it, note


def send_back(lg, item_id, by, note):
    """The researcher does not approve a decision that waits for them (1.3.0). It stays at To decide, PROPOSED, with what it froze: only
    sent_back, in its SoloLab data, says which version they did not approve, and a comment has their words. As long as that is the version
    it has, it waits for its author (core.sent_back): its Feishu task is ticked, and the next version (docs.py revise) opens it again.
    What a confirmation that stopped before the step had written is taken out."""
    it, note = researcher_said(lg, "send-back", item_id, by, note)
    wid, pending = "decision", lg.state("decision", "pending")
    if it is not None and it["state"] != pending:
        raise core.LedgerError(
            "Nothing was written: #%s is at “%s”, and only a decision at “%s” is sent back. When the researcher takes back what they decided, run %sworkitem.py "
            "overturn %s --by researcher --note '<their words>' --apply first. When it no longer counts: %sworkitem.py deprecate %s --by "
            "researcher --note '<their words>' --apply" % (item_id, it["state"], pending, core.RUN, item_id, core.RUN, item_id))
    it, rec = up_to_date(lg, item_id, it), core.receipt_of(lg, item_id)
    if not rec.get("data"):
        raise core.LedgerError("Nothing was written: the scripts did not register #%s, so it has no %s to say which version was not approved. Leave the "
                               "researcher's words with %sworkitem.py comment %s --text '<their words>' --apply" % (
                                   item_id, lg.spec.field_name("script_data"), core.RUN, item_id))
    version, again = rec["script"]["version"], core.sent_back(rec)
    fields = [lg.entry(wid, core.DECIDED_TEXT, "")] if lg.text_of(it, "decided_text") else []
    if core.status_of(lg, it) != "proposed":
        fields.append(lg.entry(wid, "decision_status", "proposed"))
    keys, said = UNDECIDED | {"sent_back": version}, orgspec.text("comment.sent_back", version=version, by=by, note=note)
    begin(lg, item_id, *fields_due(lg, item_id, wid, fields, **keys), comment_due(said))
    write_fields(lg, item_id, wid, fields, **keys)
    leave_note(lg, item_id, said, again and said)
    core.tasks_after(lg)
    print("%s: the researcher did not approve version %d of #%s. It stays at “%s”, and what waits for it keeps waiting." % (
        "Sent back" if lg.mode == "apply" else "Preview: with --apply, sent back", version, item_id, pending))
    print("Put into the receipt: %s changes the two files as the researcher said and runs %sdocs.py revise %s <draft>.md --note '<what changed>' --apply. "
          "Then it waits for the researcher again, and its Feishu task opens again." % (rec["data"]["from"], core.RUN, item_id))


def deprecate(lg, item_id, by, note):
    """The researcher says that a decision is not to be made, or that one they made no longer counts (1.3.0): DEPRECATED, and `ledger.py
    settled` lists it no more. One that waits is decided by their words and goes through both of its steps to the archive: what it froze
    is free, and it takes the place of no other. One that is decided keeps its step and what was decided, and a comment has their words: it is
    left first. Run again, the command goes on from where it stopped: a decision that has these words for its Decision text, and in no such
    comment, was waiting."""
    it, note = researcher_said(lg, "deprecate", item_id, by, note)
    wid, spec, rec, status = "decision", lg.spec, core.decision_receipt(lg, item_id), core.status_of(lg, it)
    pending, decided = lg.state(wid, "pending"), lg.state(wid, "decided")
    state, applied = it["state"] if it is not None else pending, lg.mode == "apply"
    superseded, dropped = (spec.term("decision_status", name) for name in ("superseded", "deprecated"))
    if it is not None:
        refuse_ended(lg, item_id, it, "superseded")
    it, mark = up_to_date(lg, item_id, it), lg.entry(wid, "decision_status", "deprecated")
    steps = lg.flow_nodes(item_id) or [{"key": "started", "name": spec.term("step", "decide")}, {"name": spec.term("step", "archive")}]      # offline
    said, since = orgspec.text("comment.deprecated", by=by, note=note), steps[0].get("started_at")      # an older comment is of a time before it was taken back
    if state == pending:
        fields, step = [lg.entry(wid, core.DECIDED_TEXT, note), mark], step_due(steps[0])
        keys = UNDECIDED | {"decided_by": core.BY_RESEARCHER, "decided_at": core.now()}
        begin(lg, item_id, *fields_due(lg, item_id, wid, fields, **keys), step, step_due(steps[-1]))
        write_fields(lg, item_id, wid, fields, **keys)
        lg.meegle("workflow", "transition", "--work-item-id", str(item_id), "--node-id", steps[0]["key"], "--action", "confirm", write=[step])
        if applied:
            with lg.reading_back([step]):
                now = lg.item(item_id)["state"]
                if now != decided:
                    raise core.LedgerError("#%s is at “%s” after its step “%s” was confirmed, not at “%s”" % (item_id, now, steps[0]["name"], decided))
            archive(lg, item_id)                         # takes it out of the pending decisions as well
        else:
            print("Preview: with --apply, #%s is archived after that." % item_id)
    elif status == "deprecated" and core.holds(it, lg.field(wid, core.DECIDED_TEXT), note) and not is_left(lg, item_id, said, since):
        archive(lg, item_id)
    else:
        fields = [] if status == "deprecated" else [mark]
        own, keys = rec.get("data") or {}, {"dropped": (rec.get("script") or {}).get("dropped") or core.now()[:10]} if rec.get("data") else {}
        back = withdrawal(lg, str(own["source_task"]), by, note, item_id) if own.get("signs") else None
        begin(lg, item_id, *(back[0] if back else []), comment_due(said), *fields_due(lg, item_id, wid, fields, **keys))
        if back:                                           # first: the task has stopped then
            back[1]()
            lg.reread = item_id
        leave_note(lg, item_id, said, said, since)       # before the status: without it a run that goes on would take the decision for one that waited
        write_fields(lg, item_id, wid, fields, **keys)
        if back:
            hold_again(lg, item_id)
        drop_pending(lg, item_id)                        # one decided on the web page may still be there
        for old in rec.get("supersedes") or []:
            if int(item_id) in ((core.receipt_of(lg, old).get("script") or {}).get("superseded_by") or []):
                print("#%s stays %s. For it to count again, its author writes another decision." % (old, superseded))
        if state == decided:
            if rec.get("executor") not in (None, core.RESEARCHER):
                print("Tell %s to stop what is not done of #%s." % (rec["executor"], item_id))
            print("#%s is still at “%s”: nobody carries it out any more. Archive it: %sworkitem.py archive %s --apply" % (item_id, state, core.RUN, item_id))
    print("%s#%s no longer counts: %s is %s." % ("" if applied else "Preview: with --apply, ", item_id, spec.field_name("decision_status"), dropped))
    for line in decided_lines(lg, item_id, rec):
        print(line)


def rollback(lg, item_id, to, reason, by=None, keep=None, wid_hint=None):
    """Send a work item back to a step it has finished.

    Who asks for it: whoever is responsible for the step the item is at (the sender who does not accept a delivery, the
    receiver who hands a request back). When the item only waits for the scribe to archive it, whoever is responsible for
    the step it goes back to; once it is archived, the researcher. The space keeps the values of the undone steps, so their
    required fields are cleared: the steps have to be done again before they can be confirmed again. Fields the new-item
    page requires are the item's own and stay. When a request goes back past the step that accepts its delivery, the reason goes into
    the activity log of the request package as well (verdict, 1.3.0). A project task says how far (1.3.0): the steps named in keep, right after
    the one gone back to, are not done again and keep their values, as that one does. to, keep and the reason go into its
    SoloLab data before the step changes, so that the same command run again makes up what a run that stopped had not come to.

    A decision that is back at To decide already: the command run again makes up what a run that stopped had not come to (1.3.0).
    """
    it, wid = core.typed_item(lg, item_id, wid_hint)
    if item_data.before_confirm(lg.spec, "returned", {}, reason):
        raise core.LedgerError("A roll-back says why: --reason <why it goes back>")
    nodes = lg.flow_nodes(item_id)
    if nodes is None:
        lg.meegle("workflow", "transition", "--work-item-id", str(item_id), "--node-id", to, "--action", "rollback",
                  "--rollback-reason", reason, write=True)
        return
    target = next((n for n in nodes if to in (n["key"], n["name"])), None)
    if not target:
        raise core.LedgerError("The flow of #%s has no node “%s”; there are: %s" % (item_id, to, ", ".join("%s (%s)" % (n["name"], n["key"]) for n in nodes)))
    main = wid == lg.contract.main_line()
    way = {"to": target["name"], "keep": keep_names(lg, wid, nodes, keep), "why": core.one_line(reason)} if main else None
    if keep and not main:
        raise core.LedgerError("Nothing was written: --keep goes with a project task alone; the steps of #%s are all done again" % item_id)
    waits = wid == "decision" and lg.key_of(wid, core.DECIDED_TEXT) in {r["field_key"] for r in target["required"]}    # back at Decide
    if waits:
        refuse_ended(lg, item_id, it, "superseded")
    # it was decided, by what is still there or by the receipt: one that never was has no way back
    rerun = waits and target["status"] == "doing" and bool(lg.text_of(it, "decided_text") or core.receipt_of(lg, item_id).get("rolled_back_at"))
    rerun = rerun or main and target["status"] == "doing" and core.task_data(lg, it).get("rollback") == way
    if target["status"] != "finished" and not rerun:
        raise core.LedgerError("It can go back only to a node that is done; “%s” is %s" % (target["name"], NODE_STATUS.get(target["status"], target["status"])))
    it = up_to_date(lg, item_id, it)
    doing = [n for n in nodes if n["status"] == "doing"]
    start = nodes.index(target)
    end = max([nodes.index(n) for n in doing] or [len(nodes) - 1])
    left = core.receipt_of(lg, item_id).get("went_back_from") if rerun else "”, “".join(n["name"] for n in doing) or nodes[-1]["name"]
    if rerun:
        end = len(nodes) - 1                               # who asks was checked by the run that stopped
    elif doing:
        check_by(lg, wid, it, target if is_scribes(lg, wid, doing[0]) else doing[0], by, "roll it back")
    elif by != core.RESEARCHER:
        raise core.LedgerError("The flow of #%s has come to its end, and only the researcher has it opened again: add --by researcher" % item_id)
    if main:
        end = len(nodes) - 1                               # steps after the one it is at may hold what an earlier way back kept
    plan = steps_again(lg, wid, item_id, nodes, target, end, way, by) if main else None
    kept = {c["field_key"] for c in lg.space_type(wid).get("create_fields") or [] if c.get("required")}
    clear = {}
    for n in nodes[start:end + 1]:
        for r in n["required"]:
            old = core.plain(it["fields"].get(r["field_key"]))
            if r["field_key"] not in kept and old is not None and (not plan or r["field_key"] in plan["clears"]):
                clear[r["field_key"]] = (r.get("name") or r["field_key"], old)
    nexts, old = lg.key_of(wid, "next_tasks"), lg.text_of(it, "next_tasks")
    clear.pop(nexts, None)                                 # the tasks that go on from this one stay, whatever is done again; None is the report's
    if old == orgspec.text("nothing") and plan and lg.key_of(wid, "conclusion_doc") in plan["clears"]:
        clear[nexts] = (lg.label(wid, nexts), old)
    writes = [{"field_key": k, "field_value": ""} for k in clear]
    if waits and core.status_of(lg, it) != "proposed":
        writes.append(lg.entry(wid, "decision_status", "proposed"))
    if waits and core.finished(lg, it["state"], wid):
        raise core.LedgerError("Nothing was written: #%s is “%s”, and a decision does not go back from there. What the researcher takes back goes in with "
                               "%sworkitem.py overturn %s --by researcher --note '<their words>'" % (item_id, it["state"], core.RUN, item_id))
    own = core.receipt_of(lg, item_id).get("data") or {}
    task_due, take_back = (waits and own.get("signs") and withdrawal(lg, str(own["source_task"]), by, reason.strip(), item_id)) or ([], None)
    taken_out, back = UNDECIDED if waits else {}, [] if rerun else ["the way back to “%s”" % target["name"]]
    returned = any(core.request_step(lg, wid, nodes, n) == "accept" for n in nodes[start + 1:end + 1])        # what was delivered is not accepted
    entry = verdict(lg, item_id, it, wid, "returned", by, reason.strip(), core.now()[:10]) if returned else None
    record = {"rollback": way} if main else {}
    begin(lg, item_id, *task_due, *fields_due(lg, item_id, wid, [], **record), *back, *([entry["due"]] if entry else []), *fields_due(lg, item_id, wid, writes, **taken_out), *([comment_due(plan["note"])] if plan else []),
          *superseded_due(lg, core.decision_receipt(lg, item_id).get("supersedes") if waits else []))
    if take_back:                                          # first: the task has stopped then, wherever this command does
        take_back()
        lg.reread = item_id
    if main:
        write_fields(lg, item_id, wid, [], **record)
        if not rerun and lg.mode == "apply":
            core.update_receipt(lg, item_id, went_back_from=left)      # for the notice of a run that goes on after this one stopped
    if not rerun:
        lg.meegle("workflow", "transition", "--work-item-id", str(item_id), "--node-id", target["key"], "--action", "rollback",
                  "--rollback-reason", reason, write=back)
    applied = lg.mode == "apply"
    if not waits and not main:
        lg.again = None                                    # the step is in progress now, and is not gone back to twice
    elif waits and applied:                                          # first, and local: whatever fails after it, the decision waits for the researcher
        reopen(lg, item_id, core.receipt_of(lg, item_id)["rolled_back_at"] if rerun and not clear else core.now())
    if entry:                                              # before the fields: when one of those fails, the same command would be refused
        log_verdict(lg, item_id, entry)
    write_fields(lg, item_id, wid, writes, **taken_out)
    if rerun:
        print(("#%s is back at “%s” already. This run makes up what is still missing." if applied else
               "Preview: #%s is back at “%s” already; with --apply the command makes up what is still missing.") % (item_id, target["name"]))
    else:
        print(("Rolled back: #%s went back to “%s”, reason: %s" if applied else "Preview: this would roll #%s back to “%s”, reason: %s") % (item_id, target["name"], reason))
    for name, old in clear.values():
        print("  %s %s, it was: %s" % ("cleared" if applied else "would clear", name, old if len(old) <= 120 else old[:120] + "…"))
    if plan:
        leave_note(lg, item_id, plan["note"], there=plan["note"] if rerun else None, since=target.get("started_at"))
    if lg.mode == "apply":
        after = lg.flow_nodes(item_id)
        if next(n for n in after if n["key"] == target["key"])["status"] != "doing":
            raise core.LedgerError("Read back after the roll-back, “%s” is not in progress" % target["name"])
        now = lg.item(item_id) or {}
        state = now.get("state")
        print("The state is “%s” now. %s" % (state, plan["next"] if plan else "Do the steps it went back over again, then have them confirmed."))
        if main and core.relay_step(lg, wid, after, target):
            for line in back_notice(lg, wid, now, item_id, after, target, left, by, reason):
                print(line)
        if waits:
            mark_superseded(lg, item_id, undo=reason)
        waiting = ((lg.states.get("cross_request") or {}).get("waiting") or {}).get("name")
        if wid == "cross_request" and it and waiting and it.get("state") == waiting:   # not taken on: its sender hears why
            for line in cross_answer(lg, item_id, it, by, reason=reason):
                print(line)


KEEP = ("Nothing was written. --keep names the steps right after “%s” whose output stands, one after the other, with commas between them. "
        "What is wrong with it: %s. The steps of the flow: %s")


def keep_names(lg, wid, nodes, keep):
    """The steps of --keep, 'Build, Review', by their names. The one the task is signed at is passed over anyway."""
    names, seal = {n["key"]: n["name"] for n in nodes}, (lg.field_keys.get(wid) or {}).get(lg.contract.flow["freeze"]["sealed_by"])
    signs = {n["name"] for n in nodes if seal in {r["field_key"] for r in n["required"]}}
    given = [part.strip() for part in re.split(r"[,\uff0c]", keep or "")]
    return [names.get(name, name) for name in given if name and names.get(name, name) not in signs]


# 1.2.0 (problems 63, 64), 1.3.0 (FC9): a project task does not do every step again. From the step gone back to on, the
# one it is signed at is passed over, and the steps of --keep are counted in turn: the first one not named is where the
# steps are done again from. Their required fields are cleared and nothing else: the signature stays, and Sign off holds
# what was signed against what the task has by then. The step gone back to keeps its values, and its acceptor changes what is to change.
def steps_again(lg, wid, item_id, nodes, target, end, way, by):
    """What a project task's roll-back does: {clears: the field_keys it empties, note: the comment, next: the line for the
    scribe}. Refused when the steps of --keep are not the ones after the step gone back to in turn, and finished. way is what is kept
    of the roll-back."""
    order, start, problems = [n["name"] for n in nodes], nodes.index(target), []
    back = core.way_back(lg, wid, nodes, way)
    kept, point, sign = back["kept"], back["point"], back["sign"]
    for name in way["keep"]:
        if name not in order:
            problems.append("there is no step “%s”" % name)
        elif order.index(name) <= start:
            problems.append("“%s” is not after “%s”" % (name, target["name"]))
        elif point and order.index(name) > nodes.index(point):
            problems.append("“%s” is named, and “%s” before it is not" % (name, point["name"]))
        elif target["status"] == "finished" and nodes[order.index(name)]["status"] != "finished":
            problems.append("“%s” is not done yet" % name)
    if not problems and point is None:
        problems.append("it leaves no step to do again")
    if problems:
        raise core.LedgerError(KEEP % (target["name"], "; ".join(problems), ", ".join(order)))
    clears = {r["field_key"] for n in nodes[nodes.index(point):end + 1] for r in n["required"]}
    clears.discard((lg.field_keys.get(wid) or {}).get(lg.contract.flow["freeze"]["sealed_by"]))
    listed = ", ".join(way["keep"]) or orgspec.text("nothing")
    then = "Once it is changed there, " + (
        "run %sworkitem.py forward %s --by <session> --apply: it confirms the steps up to “%s”, from which on they are done again." % (core.RUN, item_id, point["name"])
        if kept or sign else "it is confirmed as always, and the steps from “%s” on are done again." % point["name"])
    return {"clears": clears, "next": then, "note": orgspec.text("comment.rolled_back", step=target["name"], by=by, why=core.without_stop(way["why"]), kept=listed, point=point["name"])}


# 1.2.0 (problems 63, 64): once the acceptor of the step gone back to has changed what is to change, the scribe
# fast-forwards. From the step the task is at, each step up to the one that is done again is confirmed with what it holds,
# its output from before (nothing is handed in again), and leaves a comment. Who asks is checked on the first step alone,
# as a confirmation is. How far it goes was said when the task went back (rollback in its SoloLab data, core.went_back). At
# Sign off the signature stands as long as what was signed is what the task has (ledger_core.signature_due, 1.3.0); else the
# researcher approves what it has now. A step that lacks a required field stops the fast-forward on it, the steps before it
# confirmed; it goes on from there once the field is filled. So does one whose document did not go up with the values the
# scripts need (given_data). The comment goes in before its step is confirmed, and once: run again, the command finds it there.
def forward(lg, item_id, by, wid_hint=None):
    """workitem.py forward <ID> --by <session>: confirm the steps of a project task from the one it is at up to the one its last
    roll-back has done again."""
    it, wid = core.typed_item(lg, item_id, wid_hint)
    if it is None:
        raise core.LedgerError("forward reads the task and its steps first, which cannot be done offline")
    if wid != lg.contract.main_line():
        raise core.LedgerError("Nothing was written: forward is for a project task that went back, and #%s is a %s" % (item_id, lg.spec.term("wi", wid)))
    nodes = lg.flow_nodes(item_id)
    back = core.went_back(lg, wid, it, nodes)
    if not back:
        raise core.LedgerError("Nothing was written: #%s never went back to an earlier step, so nothing is passed over. Its steps are confirmed one by one" % item_id)
    target, point, sign, seal = back["target"], back["point"], back["sign"], lg.key_of(wid, lg.contract.flow["freeze"]["sealed_by"])
    cur = current_node(nodes, item_id)
    keys = [n["key"] for n in nodes]
    if not point or not keys.index(target["key"]) <= keys.index(cur["key"]) <= keys.index(point["key"]):
        raise core.LedgerError("Nothing was written: #%s is at “%s”, not between “%s”, which it went back to, and “%s”, from which on the steps are done again. "
                               "Its steps are confirmed one by one" % (item_id, cur["name"], (target or {}).get("name"), (point or {}).get("name")))
    it, place = up_to_date(lg, item_id, it), core.relay_step(lg, wid, nodes, cur)
    core.refuse_edited_roster(lg, item_id, it, place)
    if not core.responsible(lg, wid, it, target)[1](by or ""):       # they asked for the run that stopped on the way
        check_by(lg, wid, it, cur, by, "fast-forward it")
    try:
        if cur is not point:                               # there already: the lines at the end alone are printed again
            check_agreed(lg, wid, item_id, nodes, cur, by, None)
    except core.LedgerError as e:
        raise core.LedgerError("%s. Then run forward again" % e)
    roster = roster_due(lg, item_id) if place == "idea" and cur is not point else {}
    applied = lg.mode == "apply"
    ahead, told = nodes[keys.index(cur["key"]):keys.index(point["key"])], "the comment that “%s” is fast-forwarded"
    skips = roster.get("skips") or core.settled_of(lg, it).get("skips") or {}
    if ahead:
        core.refuse_unapproved(lg, item_id, it, nodes, ahead[-1])
    begin(lg, item_id, *(name for n in ahead for name in (told % n["name"], step_due(n))))
    for key in [n["key"] for n in ahead]:
        n = next(x for x in nodes if x["key"] == key)
        signing, stopped = sign is not None and key == sign["key"], "#%s: the fast-forward stopped at “%s”." % (item_id, n["name"])
        lacking = lg.unfinished(item_id, key) or []
        missing = [lg.label(wid, f.get("key")) for f in lacking if f.get("class") == "field" and f.get("key") != seal]
        missing += [lg.label(wid, field) for field in sorted(core.stand_ins(lg, wid, it, nodes, n))]
        other = sorted({str(f.get("class")) for f in lacking if f.get("class") != "field"})
        if missing or other:
            parts = (["%s is empty" % ", ".join("“%s”" % name for name in missing)] if missing else []) + (
                ["the space asks for something no command fills in (%s): the researcher looks at this step on the web page" % ", ".join(other)] if other else [])
            raise core.LedgerError("#%s: the fast-forward stopped at “%s”. %s. Whoever accepts this step (%s) fills it in. Then run forward again" % (
                item_id, n["name"], "; ".join(parts), core.responsible(lg, wid, it, n)[0]))
        said = orgspec.text("comment.forwarded", step=n["name"])
        if nodes.index(n) == len(nodes) - 2 and core.relay_step(lg, wid, nodes, n) not in skips and core.task_data(lg, it).get("standing") is None:
            raise core.LedgerError("%s It is the last step before the archive, and nothing says which standing documents were updated. Its coordinator says so, and it is confirmed with that: "
                                   "%sworkitem.py confirm %s --by <session> --standing <key>,<key> --apply, or --no-standing '<why none was>'" % (stopped, core.RUN, item_id))
        try:                                               # of a step that is left out nothing is handed in
            data = {} if core.relay_step(lg, wid, nodes, n) in skips else given_data(lg, item_id, it, wid, [], n)
        except core.LedgerError as e:
            raise core.LedgerError("%s %s" % (stopped, e))
        try:
            fields = core.signature_due(lg, item_id, it, nodes, n)
        except core.LedgerError as e:                      # the steps before it are confirmed
            raise core.LedgerError("%s %s" % (stopped, str(e).split(". ", 1)[1]))
        if signing:
            signed = core.signed_values(lg, it)[lg.contract.flow["freeze"]["sealed_by"]]
            said = orgspec.text("comment.forwarded_signed", step=n["name"], signed=signed)
        write_fields(lg, item_id, wid, fields, **data | (roster if key == cur["key"] else {}))
        text = "%s %s" % (lg.tag, said)
        if add_comment(lg, item_id, text, told % n["name"], there=text, since=n.get("started_at")):
            print("Recorded as a comment: %s" % said)
        nodes = finish_step(lg, item_id, n) or nodes
        if applied:
            print("Fast-forward: #%s “%s” is done." % (item_id, n["name"]))
        else:
            print("Preview: this would confirm #%s “%s” (fast-forward)." % (item_id, n["name"]))
        if applied:
            it = lg.item(item_id) or it
    if not applied:
        print("Preview: the fast-forward would stop at its end point “%s”." % point["name"])
        return
    now = next(x for x in nodes if x["key"] == point["key"])
    if core.relay_step(lg, wid, nodes, now) in (core.settled_of(lg, it).get("skips") or {}):
        print("Fast-forwarded: #%s is at “%s”, which its one-pager leaves out. Next, to go past it: %sworkitem.py confirm %s --apply" % (
            item_id, point["name"], core.RUN, item_id))
        return
    print("Fast-forward: #%s is at the end point “%s”, state “%s”; from this step on the work is done again." % (item_id, point["name"], it.get("state")))
    print("The acceptor of the step “%s”: %s." % (point["name"], core.responsible(lg, wid, it, now)[0]))
    for line in step_notice(lg, wid, it, item_id, nodes, now, by):
        print(line)


def reopen(lg, item_id, stamp):
    """A decision back at To decide. Its receipt keeps when it came back (stamp, as rolled_back_at); the rollback takes how it was
    decided out of its data (UNDECIDED); an executor the confirmation had changed (confirm --executor) stays. One from the
    decision queue waits again in the local decision state, with its options and frozen actions from the receipt, marked
    rolled_back_at, and gets its Feishu task: from now on it waits for the researcher, also one the registration had
    decided by its default action (1.2.0: that is how he overturns it)."""
    rec = core.decision_receipt(lg, item_id)
    queued = bool(rec.get("queue"))
    if queued:
        def change(gates):
            gates["returned"].pop(str(item_id), None)
            old = gates["pending"].get(str(item_id)) or {}
            gates["pending"][str(item_id)] = core.pending_entry(item_id, rec, old.get("registered_at") or rec.get("registered_at") or stamp, stamp)
        core.save_gates(lg, change, keep=item_id)
    core.update_receipt(lg, item_id, rolled_back_at=stamp)
    if not queued:
        hold_again(lg, item_id)
    if queued:
        print("Local decision state: #%s is back to waiting to be decided, what it froze is on hold again, and it waits for the researcher." % item_id)


def who_and_why(by, note):
    """--by and --note of update, which go together: who asks the scribe for the change, and why."""
    by, note = (by or "").strip() or None, (note or "").strip() or None
    if by and not note:
        raise core.LedgerError("A new version comes with a sentence on it: add --note '<note>', which is recorded as a comment on the work item")
    if note and not by:
        raise core.LedgerError("--note goes with --by: --by is the name of the session that asks the scribe for this version; for what the researcher asked for, researcher")
    return by, note


def update(lg, item_id, pairs, wid_hint=None, by=None, note=None):
    """Write field values. A link field's documents are put in their places afterwards (misplaced, tidy, 1.1.6). A
    field that holds the value already is not written again, a link field only tidied: the same value given
    again (a run repeated after a timeout) is no new version.

    1.2.0: a new value for the output of a step already confirmed (a new version of its document, as a rule)
    says who asks for it and why, and the step stays confirmed. by is the document's author, as its attach
    receipt has it, or the acceptor of that step; note becomes a comment on the item (new_versions). The step in
    progress, and those not reached, are filled as before, with neither."""
    by, note = who_and_why(by, note)
    it, wid = core.typed_item(lg, item_id, wid_hint)
    sets = attach_documents(lg, item_id, it, wid, parse_sets(lg, wid, pairs))
    it = up_to_date(lg, item_id, it)
    shown = given_values(lg, wid, pairs, sets)
    held = [(ref, v) for ref, v in sets if it is not None and str(v["field_key"]).startswith("field_")
            and core.holds(it, lg.field(wid, v["field_key"]), shown[v["field_key"]])]
    for ref, v in held:
        print("“%s” has this value already, and the field was not written again." % lg.label(wid, v["field_key"]))
    given = [(ref, v) for ref, v in sets if (ref, v) not in held]
    write = [v for _, v in given]
    core.refuse_frozen(lg, item_id, wid, it, {v["field_key"]: shown[v["field_key"]] for v in write})     # 1.2.0: before --by is asked for
    data = given_data(lg, item_id, it, wid, sets)
    core.refuse_frozen(lg, item_id, wid, it, new_data(lg, item_id, None, data) or {})
    # run again, it finds its values there: the comment and the places of the documents are what may still be missing
    changes = new_versions(lg, item_id, it, wid, shown, sets, write or [v for _, v in sets], by) if write or by else ""
    said = changes and orgspec.text("comment.changed", changes=changes, by=by, note=note)
    # a confirmation that failed may have left who decided, and ACCEPTED, beside the Decision text: they go together
    waits = wid == "decision" and it is not None and it.get("state") == lg.state(wid, "pending")
    left = waits and lg.key_of(wid, core.DECIDED_TEXT) in {v["field_key"] for _, v in sets}
    data = data | (UNDECIDED if left else {})
    proposed = [lg.entry(wid, "decision_status", "proposed")] if left and core.status_of(lg, it) != "proposed" else []
    (moves, gone), (later, lost) = (misplaced(lg, item_id, it, wid, some) for some in (held, given))
    begin(lg, item_id, *(place_due(url) for url, *_ in moves), *fields_due(lg, item_id, wid, write + proposed, **data), *([comment_due(said)] if said else []),
          *(place_due(url) for url, *_ in later))
    tidy(lg, moves, gone)
    if write:                                           # nothing is left to do for the others: run again without them, it says the same of these
        lg.spare = [pair for pair, one in zip(pairs, sets) if one in held]
    write_fields(lg, item_id, wid, write + proposed, **data)
    if said:
        there = None if write else changes
        leave_note(lg, item_id, said, there, there and last_written(lg, item_id, {v["field_key"] for _, v in sets}))
    tidy(lg, later, lost)


def last_written(lg, item_id, keys):
    """When (ms) the last change of these fields was made that the operation records have; None when they have none. A comment from before it
    tells of an earlier change to the same value. A record takes a while to show up: until then this is the change before."""
    return max((rec.get("operation_time") or 0 for rec in lg.op_records(item_id, "field_mod") or [] for c in rec.get("record_contents") or []
                if isinstance(c, dict) and (c.get("object") or {}).get("object_value") in keys), default=None)


# 1.2.0: the output of a step already confirmed gets a new version and the step stays where it is: the author
# uploads it as before (docs.py attach), and the scribe puts it in with update --by <session name> --note '<note>'. Who
# may ask is the author of the document, as its attach receipt has it, or the acceptor of the step whose form
# requires the field (the researcher always); the note is a comment that says what changed, which version, and
# who asked. Until 1.2.0 update asked nobody and left no word of a new version on the item.
def outputs_of(lg, item_id, it, wid, keys):
    """{field_key: [the nodes whose form requires it]} for those of keys that are a step's output; None when the
    nodes cannot be read (offline), {} for a type without nodes."""
    if it is None:
        return None
    if lg.contract.state_flow(wid):
        return {}
    out = {}
    for n in lg.flow_nodes(item_id) or []:
        for r in n["required"]:
            if r["field_key"] in keys:
                out.setdefault(r["field_key"], []).append(n)
    return out


def version_of(lg, item_id, wid, key, value):
    """(the attach receipt of the document value names among this item's versions of the field, its number); (None,
    None) for any other value: a delivery, a link written by hand, a text."""
    versions = core.field_documents(lg, item_id, lg.label(wid, key)) if value else []
    rec = next((r for r in versions if core.same_doc(r["doc"], value)), None)
    return (rec, rec.get("version") or versions.index(rec) + 1) if rec else (None, None)


def given_values(lg, wid, pairs, sets):
    """{field_key: the value as given} for the --set values sets has made of pairs: a link field's link (a local
    file's, once attached), an @file's text, an option's name (also when its identifier was given), a date
    YYYY-MM-DD. core.holds compares these with the item, and a comment shows them."""
    raw = {lg.field(wid, pair.split("=", 1)[0])["field_key"]: pair.split("=", 1)[1] for pair in pairs or []}
    fields = {v["field_key"]: lg.field(wid, v["field_key"]) for _, v in sets}
    return {v["field_key"]: v["field_value"] if fields[v["field_key"]].get("field_type") == "link"
            else lg.option_name(fields[v["field_key"]], set_value(lg, raw.get(v["field_key"], ""))) for _, v in sets}


def earlier_outputs(lg, item_id, it, wid, nodes, cur, pairs, sets):
    """Confirming a step writes no new value into the output of a step confirmed before it: that is a new
    version, which update --by --note puts in, saying who asked and why (1.2.0). The same value given again passes."""
    mine, shown = {r["field_key"] for r in cur["required"]}, given_values(lg, wid, pairs, sets)
    done = []
    for _, v in sets:
        key = v["field_key"]
        steps = [n for n in nodes if n["status"] == "finished" and key in {r["field_key"] for r in n["required"]}]
        if steps and key not in mine and not core.holds(it, lg.field(wid, key), shown[key]):
            done.append("“%s” is the output of %s, confirmed already" % (lg.label(wid, key), ", ".join("“%s”" % n["name"] for n in steps)))
    if done:
        raise core.LedgerError("%s, and is not changed by the confirmation of “%s”: take the --set of %s out; to put in a new version, use workitem.py update %s --set <field>=<value> "
                               "--by <name of the session that asks for it> --note '<note>'" % (", ".join(done), cur["name"], "them" if len(done) > 1 else "it", item_id))


def new_versions(lg, item_id, it, wid, shown, sets, write, by):
    """What update writes into the output of a step: checked, and what the comment on it says of the fields ("<field> changed to
    version N"), "" when there is nothing to say. Without by a confirmed step's output stops here. shown: given_values. A document
    no step requires, a code spec of a formal experiment for one, goes in either way: with by its comment says what changed.
    Next tasks is nobody's output: tasks go on from this one long after its report (link_next)."""
    outputs = outputs_of(lg, item_id, it, wid, {v["field_key"] for _, v in sets} - {lg.key_of(wid, "next_tasks")})
    documents = {v["field_key"] for _, v in sets if version_of(lg, item_id, wid, v["field_key"], v["field_value"])[0]} if by else set()
    if outputs is not None:
        done = [(v, nodes) for v in write for nodes in [outputs.get(v["field_key"]) or []] if any(n["status"] == "finished" for n in nodes)]
        if done and not by:
            raise core.LedgerError("%s: to put in a new version, add --by <name of the session that asks for it> --note '<note>'. --by is the author of this document or the acceptor of that step; for what the researcher asked for, researcher. "
                                   "The note is recorded as a comment on the work item, and the nodes do not go back" % "; ".join("“%s” is the output of %s, confirmed already" % (
                                       lg.label(wid, v["field_key"]), ", ".join("“%s”" % n["name"] for n in nodes)) for v, nodes in done))
        if by and not outputs and not documents:
            raise core.LedgerError("--by and --note are for a new version of the output of a step: %s is not the output of any step, and is changed without the two" % ", ".join(
                "“%s”" % lg.label(wid, v["field_key"]) for _, v in sets))
    if not by:
        return ""
    parts = []
    for v in write:
        key, value = v["field_key"], v["field_value"]
        if outputs is not None and key not in outputs and key not in documents:
            continue                                  # not a step's output: written, nothing to say of it
        rec, n = version_of(lg, item_id, wid, key, value)
        if key in (outputs or {}):
            check_new_version(lg, item_id, wid, it, key, outputs[key], rec, by)
        text = core.one_line(shown[key])
        parts.append(orgspec.text("comment.cleared" if value == "" else "comment.new_version" if n else "comment.new_value",
                                  field=lg.label(wid, key), version=n, value=text if len(text) <= 120 else text[:120] + "…"))
    return orgspec.text("comma").join(parts)


def check_new_version(lg, item_id, wid, it, key, nodes, rec, by):
    """May by ask for a new value of a step's output? The author of the document it names (rec, its attach
    receipt), or the acceptor of a step whose form requires the field; the researcher always."""
    author = (rec or {}).get("by")
    if author and core.same_session(author, by):
        return
    whos = [core.responsible(lg, wid, it, n) for n in nodes]
    if any(allowed(by) for _, allowed in whos):
        return
    label, owner = lg.label(wid, key), (core.receipt_of(lg, item_id).get("data") or {}).get("from")
    nobody = owner and any(lg.contract.role(core.role_slot(lg, wid, n))["who"] == "roster" for n in nodes) and not core.roster_of(lg, it)
    raise core.LedgerError("%sThe acceptor of %s is %s: %s cannot ask the scribe to replace “%s”; send it back to the one that asked: %s asks for it%s" % (
        "The one of “%s” that is there was uploaded by %s. " % (label, author) if author else "", ", ".join("“%s”" % n["name"] for n in nodes),
        " or ".join(dict.fromkeys(w for w, _ in whos)), by, label, "its author or the acceptor" if author else "the acceptor",
        ". %s asks the scribe to put that in: %s" % (owner, core.roster_command(item_id, owner)) if nobody else ""))


def comment_due(text):
    """What a comment goes by in the lists of a command that stops halfway."""
    text = core.one_line(text)
    return "the comment: %s" % (text if len(text) <= 160 else text[:160] + "…")


def is_left(lg, item_id, text, since=None):
    """Does a comment on a work item, one left from since (ms) on, have these words in it?"""
    words = lambda said: " %s " % " ".join(re.findall(r"\w+", said))  # Feishu ends a text with a line break  # noqa: E731
    return any(words(text) in words(said) for said in lg.comments(item_id, since))


def add_comment(lg, item_id, text, named, there=None, since=None):
    """Leave a comment, and say whether it was left. there: an earlier run of the command got as far as this and may have left it; a
    comment that has these words in it, from since (ms) on, is not left twice."""
    if there and lg.mode == "apply" and is_left(lg, item_id, there, since):
        lg.due = [name for name in lg.due if name != named]
        return False
    lg.meegle("comment", "add", "--work-item-id", str(item_id), "--content", text, write=[named])
    return lg.mode == "apply"


def leave_note(lg, item_id, text, there=None, since=None):
    """A comment the scribe was asked to leave (--note) on what it has just written, under its own tag (add_comment)."""
    if add_comment(lg, item_id, "%s %s" % (lg.tag, text), comment_due(text), there, since):
        print("Recorded as a comment: %s" % text)


SESSION_TAG = re.compile(r"\s*" + core.SESSION_TAG)


def comment(lg, item_id, text):
    if not SESSION_TAG.match(text):
        text = "%s %s" % (lg.tag, text)
    try:
        add_comment(lg, item_id, text, comment_due(text))
    except core.WriteMaybeDone:
        lg.look = comment_due(text), [], None
        raise


def still_open(lg, task):
    """Lines that name the requests and decisions of a project task that are not closed. The task is archived all the same (1.3.0): its documents
    move as one tree, and a document that goes up later goes into the nodes of the task where they are by then."""
    try:
        rows = [(wid, row) for wid, mql in zip([w for w in core.OPEN_UNDER_A_TASK if w in lg.types], core.mql_text(lg, "task:%s" % task))
                for row in core.query_all(lg, mql)]
    except core.LedgerError as e:
        return ["Reminder: what is still open under #%s could not be looked up: %s" % (task, core.one_line(str(e))[:pool.ERROR_SHOWN])]
    return ["Still open under #%s, which is archived all the same:" % task] * bool(rows) + [
        "  #%s  %s  %s  %s" % (row.get("work_item_id"), lg.spec.term("wi", wid), row.get("work_item_status", ""), core.one_line(row.get("name", ""))) for wid, row in rows]


def archive(lg, item_id):
    """Finish the last step of the flow. The documents of a project task are moved under “Archived tasks” before that, all of them with its main
    document (1.3.0); those of any other work item are in the nodes of its task and stay there. Run again after a failure, the
    command sees that they have moved and only finishes the step."""
    it = lg.item(item_id)
    url = lg.doc_url(item_id, it)
    wid = it.get("type") if it else None
    task = wid == lg.contract.main_line()
    last, archived = None, None
    if it is not None:
        if not wid:
            raise core.LedgerError("The type of #%s is not known here (type_key %s); first run space.py feishu --live --apply to read the types again" % (item_id, it.get("type_key")))
        archived = lg.state(wid, lg.contract.flow["archive_node"]["state"])
        if wid == "decision" and it["state"] in core.system_states(lg.spec, lg.space_type(wid), wid):  # terminated on the web page
            gone = drop_pending(lg, item_id)
            print("#%s is “%s” and needs no archiving. %s%s" % (item_id, it["state"], "It is taken out of the local decision state, and what it froze is released. " if gone else "",
                                              owner_note(lg, item_id)))
            return
        if it["state"] == archived:
            if wid == "decision" and drop_pending(lg, item_id):
                print("#%s is taken out of the local decision state, and what it froze is released." % item_id)
            print("#%s is “%s” already and need not be archived again. %s" % (item_id, archived, owner_note(lg, item_id)))
            return
        nodes = lg.flow_nodes(item_id)
        last = next((n for n in nodes if core.is_last(n)), None)
        if wid == "decision" and (not last or last["status"] != "doing"):
            raise core.LedgerError("Nothing was written: #%s is at “%s”, and a decision is archived once it is carried out. When it is not to be made after all, the researcher "
                                   "says so, and this archives it: %sworkitem.py deprecate %s --by researcher --note '<their words>' --apply" % (
                                       item_id, it["state"], core.RUN, item_id))
        now = next((n for n in nodes if n["status"] == "doing"), None)
        if now and core.relay_step(lg, wid, nodes, now) in (core.settled_of(lg, it).get("skips") or {}):
            raise core.LedgerError("Nothing was written: #%s is at “%s”, which its one-pager leaves out. To go past it: %sworkitem.py confirm %s --apply. Then run this command again" % (
                item_id, now["name"], core.RUN, item_id))
        if not last or last["status"] != "doing":
            # A work item made by mistake, or withdrawn before its work began, is not archived, and its steps are
            # not confirmed to get it there: the researcher terminates it on the web page (the researcher,
            # 2026-11-20). The message says how to ask, since this is where a session learns that it must.
            raise core.LedgerError("#%s has not come to the last step “%s”: it is at “%s” now. Have the steps before it confirmed, then archive it.\nIf this work item was made by mistake, or is not to be done any more, do not confirm the steps before it just to archive it, "
                              "and write no decision package: run %stodo.py add --for %s --text 'terminate #%s on the web page' --why '<why it is not wanted any more>' --done-when '#%s is terminated' --tried 'theirs alone: no script terminates a work item', "
                              "which records a researcher to-do, and the researcher terminates it on the web" % (
                item_id, (last or {}).get("name") or lg.spec.term("step", "archive"), ", ".join(n["name"] for n in nodes if n["status"] == "doing") or "no node of the flow",
                core.RUN, item_id, item_id, item_id))
        it = up_to_date(lg, item_id, it)
        core.refuse_edited_roster(lg, item_id, it, core.relay_step(lg, wid, nodes, last))
        core.refuse_unapproved(lg, item_id, it, nodes, last)
    step, place, moves = step_due(last or {"name": lg.spec.term("step", "archive")}), lg.spec.term("node", "archive"), False
    if task:
        target, node = (lg.nodes.get("archive") or {}).get("node_token"), lg.node_of(url)
        if not target:
            raise core.LedgerError("Nothing was written: .solo-lab/feishu/ids.json has no node “%s”. Run %sdocs.py ensure-node archive --apply first" % (place, core.RUN))
        if not node:
            raise core.LedgerError("The main document of #%s is not in the knowledge base and cannot be moved" % item_id)
        moves = core._find(lg.lark("wiki", "+node-get", "--node-token", node), ("parent_node_token",)) != target
        print("".join(line + "\n" for line in still_open(lg, item_id)), end="")
    begin(lg, item_id, *([place_due(url)] if moves else []), step)
    if moves:
        lg.lark("wiki", "+move", "--node-token", node, "--target-parent-token", target, write=[place_due(url)])
    lg.meegle("workflow", "transition", "--work-item-id", str(item_id), "--node-id", last["key"] if last else "<last node>",
              "--action", "confirm", write=[step])
    if lg.mode == "apply":
        with lg.reading_back([step]):
            state = (lg.item(item_id) or {}).get("state")
            if state != archived:
                raise core.LedgerError("Read back after the confirmation, the state is “%s”, not “%s”" % (state, archived))
    if lg.mode == "offline":
        print("Preview: of a project task, the documents are moved under “%s” first." % place)
    if lg.mode != "apply":
        print("Preview: with --apply, %sthe last step of #%s is confirmed." % ("the documents are moved under “%s”, then " % place if moves else "", item_id))
    else:
        print("Archived: #%s. %s" % (item_id, "Its documents are under “%s”, and their links are the same." % place if task else "Its document stays in the nodes of its project task."))
    if wid == "decision" and drop_pending(lg, item_id):
        print("#%s is taken out of the local decision state, and what it froze is released." % item_id)
    note = owner_note(lg, item_id)
    if note:
        print(note)


def main(argv=None):
    ap, sub = core.parser("Write the work items of the agent organisation")
    for name in ("register", "reply"):
        p = sub.add_parser(name); p.add_argument("draft"); p.add_argument("--apply", action="store_true")
        if name == "register":
            p.add_argument("--set", action="append", help="field=value; the field by identifier, name or field_key, and for a single choice the identifier or the name of an option")
            p.add_argument("--resume", action="store_true")
            p.add_argument("--existing", metavar="ID", help=argparse.SUPPRESS)      # gone with 1.0.10: EXISTING_GONE
    p = sub.add_parser("confirm"); p.add_argument("id")
    p.add_argument("--by", help="the name of the session that asks the scribe to confirm this step; for what the researcher asked for, researcher")
    p.add_argument("--set", action="append"); p.add_argument("--node", help="the step meant, when several are in progress; or one that is confirmed already, to make up what a run that stopped had not come to")
    p.add_argument("--option", help="for “Decide” of a decision: the name of the option the researcher picked, recorded in the receipt and in a comment; when they picked none of the table, None")
    p.add_argument("--executor", metavar="session name", help="for “Decide” of a decision: have this session carry it out instead")
    p.add_argument("--note", help="a note, recorded as a comment on the work item after the confirmation")
    p.add_argument("--standing", metavar="KEYS", help="the last step of a project task before its archive: which standing documents were updated, constraints,api_docs")
    p.add_argument("--no-standing", metavar="WHY", help="the same step, when none was: why")
    p.add_argument("--type"); p.add_argument("--apply", action="store_true")
    for name in ("send-back", "deprecate", "overturn"):
        p = sub.add_parser(name); p.add_argument("id"); p.add_argument("--apply", action="store_true")
        p.add_argument("--by", required=True, help="researcher: this takes down what the researcher said")
        p.add_argument("--note", required=True, help="the researcher's own words")
    p = sub.add_parser("rollback"); p.add_argument("id")
    p.add_argument("--to", required=True, help="which node that is done to go back to: started for the first step, else its name or node ID")
    p.add_argument("--reason", required=True)
    p.add_argument("--by", help="the name of the session that asks the scribe for the roll-back; for what the researcher asked for, researcher")
    p.add_argument("--keep", help="a project task: the steps right after that one that are not done again, 'Build, Review'")
    p.add_argument("--type"); p.add_argument("--apply", action="store_true")
    p = sub.add_parser("forward"); p.add_argument("id")
    p.add_argument("--by", required=True, help="the name of the session that asks the scribe for the fast-forward; for what the researcher asked for, researcher")
    p.add_argument("--type"); p.add_argument("--apply", action="store_true")
    p = sub.add_parser("update"); p.add_argument("id")
    what = p.add_mutually_exclusive_group(required=True)
    what.add_argument("--set", action="append")
    what.add_argument("--data", action="store_true", help="write SoloLab data, and the name and the teams with it, as the receipt here has them")
    p.add_argument("--by", metavar="session name", help="the name of the session that asks the scribe for this version; for what the researcher asked for, researcher")
    p.add_argument("--note", help="a note, recorded as a comment on the work item")
    p.add_argument("--type"); p.add_argument("--apply", action="store_true")
    p = sub.add_parser("comment"); p.add_argument("id"); p.add_argument("--text", required=True); p.add_argument("--apply", action="store_true")
    p = sub.add_parser("archive"); p.add_argument("id"); p.add_argument("--apply", action="store_true")
    return core.run(ap, argv, run_command)


UNSURE_SCRIBE = "The claims do not show one scribe: %s. Nothing was written, so that two sessions do not write the ledger at once. The researcher %s."
ONLY_THE_SCRIBE = "%s cannot write work items: only the scribe %s does. %s"
NO_CLAIM = ("This session holds no claim (%s), and only the scribe %s writes work items. Nothing was written. If the session was rewritten or "
            "cleared a moment ago, run the command again next turn; otherwise claim first (pool.py claim), or ask the researcher to check "
            "pool.py show.")


def refusal(lg, policy):
    """Why the session running the script may not write work items. None for the scribe, by its one valid claim, and for
    the researcher: their own session in this directory, or a terminal."""
    claims, ok = pool.load(lg.root)
    if not ok:
        return UNSURE_SCRIBE % (".claude/state/pool.json cannot be read", "looks at that file first; no session edits it")
    held = sorted(c["name"] for c in pool.claims_of(claims, orgspec.SCRIBE))
    if len(held) > 1:
        return UNSURE_SCRIBE % ("%d are held (%s)" % (len(held), ", ".join(held)), "checks with pool.py show and releases all but one")
    found = core.barred(lg, roles=(orgspec.SCRIBE,))
    if found is None:
        return None
    if found == "no_session":
        return core.NO_SESSION
    scribe = core.fixed_session(lg, orgspec.SCRIBE)
    if found == "outside":
        return ONLY_THE_SCRIBE % ("A session opened in another directory", scribe,
                                  "The researcher runs it in a session opened in this directory, or in a terminal.")
    if found != "claim":                    # it may be the scribe, rewritten a moment ago: the old process still holds the claim
        return NO_CLAIM % (found, scribe)
    if lg.caller["role"] == orgspec.ENTRY:
        then = "Hand the draft, or what is to be done, to the router %s, which asks the scribe." % core.fixed_session(lg, orgspec.ROUTER)
    else:
        then = "Send it a 【%s】 with this command in it." % policy["msg"]["register_request"]
    return ONLY_THE_SCRIBE % (lg.caller["name"], scribe, then + " A document is yours to write: docs.py upload, docs.py revise.")


def may_write(lg):
    """Stop a command that writes (--apply) when the session running it may not (1.3.0). The script asks because the hook
    sees only what a command types out, not what a script runs. A preview is anybody's; a directory nobody initialised
    (no policy.json) has nobody to ask about."""
    policy = pool.load_policy(lg.root)
    why = refusal(lg, policy) if lg.mode == "apply" and policy else None
    if why:
        lg.tasks_due = None                 # refused, it writes nothing: run leaves the Feishu tasks alone as well
        raise core.LedgerError(why)


def run_command(lg, args):
    may_write(lg)
    if getattr(args, "by", None) == ASKED_BY_RESEARCHER:
        args.by = core.RESEARCHER
    catch_up(lg, args.cmd, getattr(args, "id", None))
    if args.cmd == "register":
        if args.existing:
            raise core.LedgerError(EXISTING_GONE % core.item_id_of(args.existing))
        core.also_to_router(lg, register(lg, args.draft, args.set, args.resume))
    elif args.cmd == "reply":
        reply(lg, args.draft)
        core.also_to_router(lg, core.package(lg.spec, args.draft).linked, delivery=True)
    elif args.cmd == "confirm":
        confirm(lg, args.id, args.by, args.set, args.node, args.type, args.option, args.executor, args.note, args.standing, args.no_standing)
        core.also_to_router(lg, args.id)
    elif args.cmd == "send-back":
        send_back(lg, args.id, args.by, args.note)
    elif args.cmd == "deprecate":
        deprecate(lg, args.id, args.by, args.note)
    elif args.cmd == "overturn":
        overturn(lg, args.id, args.by, args.note)
        core.also_to_router(lg, args.id)
    elif args.cmd == "rollback":
        rollback(lg, args.id, args.to, args.reason, args.by, args.keep, args.type)
        core.also_to_router(lg, args.id)
    elif args.cmd == "forward":
        forward(lg, args.id, args.by, args.type)
        core.also_to_router(lg, args.id)
    elif args.cmd == "update" and args.data:
        write_data(lg, args.id, args.type, args.by, args.note)
    elif args.cmd == "update":
        update(lg, args.id, args.set, args.type, args.by, args.note)
    elif args.cmd == "comment":
        comment(lg, args.id, args.text)
    elif args.cmd == "archive":
        archive(lg, args.id)
        core.also_to_router(lg, args.id)


if __name__ == "__main__":
    sys.exit(main())
