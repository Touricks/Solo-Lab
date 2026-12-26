#!/usr/bin/env python3
"""What ledger.py, docs.py and workitem.py share: the binding to the space, reading and writing Feishu,
package drafts, receipts and the write lock. Not run by itself.

Decisions from the decision queue are mirrored in a local decision state, .claude/state/gates.json
(shape and timing above save_gates): the decisions still waiting, with what each freezes and how it may
end. Only the scribe's --apply writes it; the inbox hook reads it (the guard hook does not, and nothing
is released to any hook: 1.0.6).

Document bodies go to lark-cli on stdin (`--content -`): lark-cli only reads @files
under the working directory, /tmp or ~/files. The shapes parsed here are the ones
recorded from a real space (tests/fixtures/feishu/). --offline prints every command
without calling Feishu (used by tests). Every --apply holds an exclusive lock on
.solo-lab/feishu/.ledger.lock (waiting up to 60 seconds), so two writers never interleave; ids.json
and receipts are replaced atomically.

Every work item type has node flows. Which flows there are, how the nodes follow each
other, who is responsible for a step and what it requires is read from the space, never
kept here. What the scripts must find by meaning (the main-line type, the main document
field, the role that signs ...) is the contract, orgspec/contract.json; .solo-lab/feishu/ids.json
binds each slot to this project's space and .solo-lab/feishu/space.json is the space's structure as
`space.py snapshot` read it.

A field is named by its slot (main_doc), its name in the space (Main doc) or its field_key; an option by its identifier (supported) or its name.
Values go to meegle as strings: dates as UTC noon in milliseconds, numbers as digits.
Standard library only.
"""
import argparse
import contextlib
import datetime
import difflib
import fcntl
import glob
import hashlib
import html
import itertools
import json
import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import doc_blocks  # noqa: E402
import item_data  # noqa: E402
import orgspec  # noqa: E402
import pool  # noqa: E402
import project_paths  # noqa: E402
import space  # noqa: E402

# name: (type slot, state slots to keep or None, state slots to leave out, extra condition or None, description)
QUERIES = {
    "queue": ("decision", ["pending", "decided"], [], None, "Decision queue: the decisions still to be decided, and the decided ones that the researcher carries out and that are not archived yet"),
    "verifying": ("same_seq", ["verifying"], [], None, "Same-team requests to accept"),
    "open": ("same_seq", None, ["accepted", "archived"], None, "Same-team requests in progress"),
    "cross": ("cross_request", None, ["accepted", "archived"], None, "Cross-team requests in progress"),
    "tasks": ("project_task", None, ["archived"], None, "Project tasks that are not archived"),
    "recent": ("same_seq", None, [], "RELATIVE_DATETIME_BETWEEN(`updated_at`, 'past', '7d')", "Same-team requests updated in the last 7 days"),
}
OPEN_UNDER_A_TASK = {"same_seq": ("accepted", "archived"), "cross_request": ("accepted", "archived"), "decision": ("archived",)}      # and what each is closed in
READ_COMMANDS = ("get", "next", "query", "mql", "status", "settled", "took")
TRUE_WORDS = {"y", "true", "True", "1", "yes", "on"}
FALSE_WORDS = {"n", "false", "False", "0", "no", "off"}
RESEARCHER = orgspec.RESEARCHER
RESEARCHER_TAG = "[%s]" % RESEARCHER                # what the researcher's own session writes under (1.1.6)
GENERAL_PAGE = ".claude/solo-lab/general-task.md"            # the page on the steps of a general task, copied from its skill
RUN = "python3.12 -I .claude/solo-lab/bin/"         # how a message names one of the project's own scripts
# Alg-coordinator, PMO-router; a task session's seat and its work name: Alg-01, Alg-google-auth
SESSION_NAME = pool.NAME_RE


class LedgerError(Exception):
    pass


class WriteMaybeDone(LedgerError):
    """A write whose outcome is unknown (a timeout, an answer without the expected ID): it may be in Feishu."""


def reason(e):
    """The last line of what an error says, without its full stop: a sentence goes on after it."""
    return without_stop(str(e).splitlines()[-1])


def project_root():
    return project_paths.project_root()


def load_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save_json(path, obj):
    """Write JSON through a temporary file and os.replace, so a reader never sees half a file."""
    tmp = "%s.%d.tmp" % (path, os.getpid())
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


LOCK_WAIT = 60


@contextlib.contextmanager
def write_lock(root, wait=None):
    """Hold .solo-lab/feishu/.ledger.lock for one --apply run. The file names the holder (session and pid)."""
    wait = LOCK_WAIT if wait is None else wait
    path = os.path.join(root, project_paths.HOME, "feishu", ".ledger.lock")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a+", encoding="utf-8") as f:
        deadline = time.monotonic() + wait
        while True:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    f.seek(0)
                    holder = f.read().strip() or "unknown"
                    raise LedgerError("Another write holds the ledger (%s), and %d seconds were not enough for it to end. Wait until it is done, then try again; do not delete the lock file" % (holder, wait))
                time.sleep(0.5)
        try:
            f.seek(0)
            f.truncate()
            f.write("session %s, pid %d, since %s" % (os.environ.get("CLAUDE_CODE_SESSION_ID") or "terminal", os.getpid(), now()))
            f.flush()
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def other_space(task, meegle):
    """The space .solo-lab/task.json names when it is not the bound one; None when they agree or
    the binding does not record a space name to compare with."""
    fs = task.get("feishu") if isinstance(task, dict) else None
    wanted = str(fs.get("meegle_space") or "").strip() if isinstance(fs, dict) else ""
    known = [meegle.get(k) for k in ("project_key", "simple_name", "space_name") if meegle.get(k)]
    return wanted if wanted and meegle.get("space_name") and wanted not in known else None


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def utc_noon_ms(text):
    m = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", text or "")
    if not m:
        return None
    try:
        d = datetime.datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), 12, tzinfo=datetime.timezone.utc)
    except ValueError:
        return None
    return str(int(d.timestamp() * 1000))


def item_id_of(value):
    """A work item id given as 2003 or #2003; LedgerError for anything else."""
    text = str(value or "").strip().lstrip("#")
    if not text.isdigit():
        raise LedgerError("A work item ID is a number, such as 2003 or #2003: %r" % value)
    return text


def system_states(spec, t, wid):
    """The name of the state every type has of its own for an item terminated on the web page, terminated, in a list. It is
    known by its id; what it is called is Feishu's to say, so that comes from the snapshot: t is the type wid in it. Without
    it a query would list terminated items, or be no MQL at all, so a snapshot that lacks it is an error."""
    found = [s["name"] for s in t.get("states") or [] if s["id"] in spec.rules["feishu"]["system_states"]]
    if not found:
        raise LedgerError(".solo-lab/feishu/space.json does not say what the state of a terminated %s is called. Read the space again "
                          "first: %sspace.py snapshot --target . --apply. If this comes back, the type is missing from the space or "
                          "disabled: tell the researcher." % (spec.terms["wi"].get(wid, wid), RUN))
    return found


def closed_states(lg):
    """Names of the states in which new information no longer resumes a work item: the
    contract's closed states as this space calls them, and the system state terminated."""
    out = set()
    for wid, states in lg.states.items():
        out.update(system_states(lg.spec, lg.space_type(wid), wid))
        out.update(s["name"] for slot, s in states.items() if slot in lg.contract.flow.get("closed", []) and s.get("name"))
    return out


def plain(value):
    """A field value read back by `workitem get`, as plain text (None when empty).

    select {label, value} -> label; date {iso_time, timestamp} -> iso_time;
    related work item {id, name} -> id; roles [{label, value}] -> labels; text, link,
    number and bool come back as strings already.
    """
    if value is None or value == "" or value == []:
        return None
    if isinstance(value, list):
        parts = [plain(v) for v in value]
        return ", ".join(p for p in parts if p) or None
    if isinstance(value, dict):
        if "label" in value:
            return value.get("label")
        if "iso_time" in value:
            return value.get("iso_time")
        if "id" in value:
            return str(value["id"])
        if "name" in value:
            return value.get("name")
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def holds(it, f, raw):
    """Does the work item hold this value in this field already? raw is the value as a session gives it (an
    option by its name, a date YYYY-MM-DD, a link); compared as the text `workitem get` shows, a date by its day."""
    current = it.get("name") if f["field_key"] == "name" else (it.get("fields") or {}).get(f["field_key"])
    if f.get("field_type") == "date" and isinstance(current, dict) and current.get("timestamp") is not None:
        return str(current["timestamp"]) == str(utc_noon_ms(str(raw)))
    return (plain(current) or "") == str(raw).strip()


def moql_value(v):
    """One cell of `workitem query` output: data.<group>[].moql_field_list[].value."""
    if not isinstance(v, dict):
        return v
    for k in ("long_value", "string_value", "double_value", "bool_value"):
        if k in v:
            return v[k]
    labels = v.get("key_label_value_list")
    if labels:
        return ", ".join(str(x.get("label") or x.get("key")) for x in labels)
    one = v.get("key_label_value")
    if isinstance(one, dict):
        return one.get("label") or one.get("key")
    return v.get("value", v)


# ------------------------------------------------------------- context
class Ledger:
    def __init__(self, root, mode):
        self.root, self.mode = root, mode          # mode: apply | preview | offline
        self.tasks_due = None                      # 1.1.12: run sets False, a write of what waits for the researcher True (tasks_after)
        self.spec = orgspec.OrgSpec()
        self.contract = orgspec.Contract(self.spec)
        self.ids = load_json(os.path.join(root, project_paths.HOME, "feishu", "ids.json"), {}) or {}
        if space.old_binding(self.ids, self.contract):    # of 1.2.x or earlier: in every mode, before anything is read
            raise LedgerError(space.OLD_PROJECT)
        self.snap = load_json(os.path.join(root, project_paths.HOME, "feishu", "space.json"), {}) or {}
        m = self.ids.get("meegle") or {}
        self.key = m.get("project_key") or "<project_key>"
        self.simple_name = m.get("simple_name")
        self.types = m.get("types") or {}
        self.field_keys = m.get("field_keys") or {}
        self.roles = m.get("roles") or {}
        self.states = m.get("states") or {}
        wiki = self.ids.get("wiki") or {}
        self.nodes = wiki.get("nodes") or {}
        self.tenant = wiki.get("tenant_domain")
        self.caller, self.origin = who(root)        # the session that runs the script; None for the researcher's own
        # the researcher's own session of a pooled project signs as itself (1.1.6: it was taken for the scribe), and a
        # session that holds no claim as what it is (1.1.9: one opened in another directory signed as the scribe)
        own = "[PMO-ledger]"
        if self.caller is None and self.origin in pool.ORIGIN_LABEL:
            own = RESEARCHER_TAG if self.origin == "researcher" else "[%s]" % pool.ORIGIN_LABEL[self.origin]
        self.tag = (self.caller or {}).get("tag") or os.environ.get("SOLO_LAB_TAG", own)
        self.planned = []
        # A command that writes names each thing it puts into Feishu, in words (announce, noted): what a run that stops halfway
        # says of it, and how it goes on from there (halted).
        self.due, self.done, self.unsure, self.tried = [], [], [], False
        self.reread, self.again, self.spare, self.look = None, [], [], None
        self._me = None

    # names and keys
    def bound_type(self, wid):
        t = self.types.get(wid) or {}
        if not t.get("type_key"):
            raise LedgerError("%s is not bound to a type of the space yet: first run space.py feishu --live, check it, then add --apply" % self.spec.term("wi", wid))
        return t

    def api(self, wid):
        """The type's system identifier in this space (work item links use it)."""
        t = self.bound_type(wid)
        return t.get("api_name") or t["type_key"]

    def type_ref(self, wid):
        """What MQL accepts as a table name: the type_key bound for this space."""
        return self.bound_type(wid)["type_key"]

    def wid_of(self, key):
        """Type slot from the type_key, api_name or name bound for this space, or from the slot
        itself (what --type takes)."""
        if not key:
            return None
        for wid, t in self.types.items():
            if key in (t.get("type_key"), t.get("api_name"), t.get("name")):
                return wid
        return key if key in self.contract.types() else None

    def space_type(self, wid):
        """What the snapshot holds for a bound type; {} when there is no snapshot of it."""
        return space.type_of(self.snap, (self.types.get(wid) or {}).get("type_key"))

    def field(self, wid, ref):
        """A field of a type, named by its slot, its name in the space, its alias or its field_key:
        {field_key, name, field_type, options, slot}."""
        bound, type_key = self.field_keys.get(wid) or {}, (self.types.get(wid) or {}).get("type_key")
        key = bound.get(ref)
        found = space.field_of(self.snap, type_key, key or ref)
        if found is None and key:                  # bound, but not in the snapshot: go by the contract
            found = {"field_key": key, "name": self.spec.field_name(ref), "field_type": self.contract.field(ref)["type"]}
        if found is None:
            if ref in self.contract.data["fields"]:
                raise LedgerError("%s: the field %s (%s) is not bound yet. Tell the maintainer of the template to add it, or name the field that stands for it with --map; then run space.py feishu --live --apply again" % (
                    self.spec.term("wi", wid), ref, self.spec.field_name(ref)))
            raise LedgerError("%s has no field “%s”: write the name of the field, its identifier or its field_key; .solo-lab/feishu/space.md lists the fields of this type. A field added to the "
                              "space since it was last read is not in there yet: run %sspace.py snapshot --target . --apply" % (
                                  self.spec.term("wi", wid), ref, RUN))
        slot = ref if key else next((s for s, k in bound.items() if k == found["field_key"]), None)
        return dict(found, slot=slot)

    def option_name(self, f, raw):
        """An option of a field given by its identifier, as its name: supported is holds. Any other value as given."""
        names = self.contract.options(f["slot"]) if f.get("slot") else {}
        for ref, options in self.spec.terms["option"].items():
            if ref == f.get("slot") or self.spec.field_name(ref) == f.get("name"):
                names.update(options)
        return names.get(raw.strip(), raw)

    def key_of(self, wid, ref):
        try:
            return self.field(wid, ref)["field_key"]
        except (LedgerError, orgspec.OrgSpecError, KeyError):
            return None

    def label(self, wid, key):
        """What a field_key is called in the space."""
        f = space.field_of(self.snap, (self.types.get(wid) or {}).get("type_key"), key)
        return (f or {}).get("name") or key

    def identifier(self, wid, key):
        """What a printed command calls a field: its slot, or its field_key when it has none. Not its name: one with a space in it would break the command."""
        try:
            f = self.field(wid, key)
        except LedgerError:                        # a node may require a field that is newer than the snapshot
            return key
        return f["slot"] or f["field_key"]

    def state(self, wid, slot):
        """The name of a state slot in this space."""
        s = (self.states.get(wid) or {}).get(slot)
        if not s or not s.get("name"):
            raise LedgerError("%s: the state “%s” is not bound yet: first run space.py feishu --live --apply" % (
                self.spec.term("wi", wid), self.spec.term("state", slot)))
        return s["name"]

    def me(self):
        """user_key of the account every agent runs as (the researcher's)."""
        if self._me is None:
            if self.mode == "offline":
                self._me = "<user_key of the researcher>"
            else:
                data = self.run(["meegle", "user", "me", "--format", "json"], False)
                key = _find(data, ("user_key", "userkey", "userKey")) if data else None
                if not key:
                    raise LedgerError("The output of meegle user me has no user_key: %s" % json.dumps(data, ensure_ascii=False)[:300])
                self._me = str(key)
        return self._me

    def value(self, wid, ref, raw):
        """Convert a human value to the STRING protocol meegle expects. An empty value clears the field."""
        f = self.field(wid, ref)
        kind, name = f.get("field_type"), f.get("name") or ref
        raw = str(raw).strip()
        if raw == "":
            return ""
        if kind == "date":
            ms = utc_noon_ms(raw)
            if not ms:
                raise LedgerError("%s takes a date that exists, YYYY-MM-DD: %s" % (name, raw))
            return ms
        if kind == "number":
            if not re.fullmatch(r"-?\d+(\.\d+)?", raw):
                raise LedgerError("%s takes a number: %s" % (name, raw))
            return raw
        if kind in ("bool", "switch"):
            if raw in TRUE_WORDS:
                return "true"
            if raw in FALSE_WORDS:
                return "false"
            raise LedgerError("%s takes yes or no: %s" % (name, raw))
        if kind in ("select", "radio", "multi_select", "multi-select", "checkbox", "_work_item_template"):
            options, raw = f.get("options") or [], self.option_name(f, raw)
            hit = next((o.get("id") for o in options if raw in (o.get("name"), o.get("id"))), None)
            if hit is None:
                if self.mode == "offline" and not options:
                    return "<ID of the option %s>" % raw
                raise LedgerError("%s has no option “%s”; the options in the space: %s" % (
                    name, raw, ", ".join(o.get("name", "") for o in options) or "none (first run space.py snapshot)"))
            return json.dumps([{"option_id": hit}]) if kind in ("multi_select", "multi-select", "checkbox") else hit
        return raw

    def entry(self, wid, ref, raw):
        return {"field_key": self.field(wid, ref)["field_key"], "field_value": self.value(wid, ref, raw)}

    def role_owners(self, wid):
        """role_owners entry for workitem create: every role of the type is the researcher's
        account, so every node has someone who may finish it. None when no role is known."""
        roles = [r["role_id"] for r in self.space_type(wid).get("roles") or []] or sorted(set((self.roles.get(wid) or {}).values()))
        if not roles:
            print("Reminder: the roles of a %s cannot be read, so the people of its roles stay empty" % self.spec.term("wi", wid))
            return None
        return {"field_key": "role_owners", "field_value": json.dumps([{"role": r, "owners": [self.me()]} for r in roles])}

    # how far a command that writes has come
    def announce(self, *names):
        """What a command has still to write, in order, said before its first write goes out."""
        self.due += [name for name in names if name not in self.due]

    def noted(self, write, send):
        """Send one command. write is False for a read, and for a write what it puts into Feishu, a list of names; a write that is given
        as True has none and is in no list: a run that fails there makes it up by itself."""
        if not isinstance(write, list):
            return send()
        self.tried = True
        self.done = [name for name in self.done if name not in write]        # written once more, with something else
        self.due = [name for name in write if name not in self.due] + self.due
        try:
            answer = send()
        except WriteMaybeDone:
            self.sent(write, self.unsure)
            raise
        self.sent(write, self.done)
        return answer

    def sent(self, names, to):
        self.due = [name for name in self.due if name not in names]
        to += names

    def doubt(self, names):
        """What was just written has no usable answer, or does not read back as it should."""
        self.done = [name for name in self.done if name not in names]
        self.unsure += names

    @contextlib.contextmanager
    def reading_back(self, names):
        """What was just written is not certain until it has been read back."""
        try:
            yield
        except LedgerError:
            self.doubt(names)
            raise

    def run(self, argv, write, stdin=None):
        shown = " ".join(_quote(a) for a in argv)
        if stdin is not None:
            shown += "  # the text comes from standard input, %d characters" % len(stdin)
        if write and self.mode != "apply" or self.mode == "offline":
            self.planned.append(shown)
            print(("Would run: " if write else "Would read: ") + shown)
            return None
        return self.noted(write, lambda: self.send(argv, write, stdin, shown))

    def send(self, argv, write, stdin, shown):
        ask = lambda: subprocess.run(argv, capture_output=True, text=True, timeout=120, input=stdin)
        try:
            p = ask() if write else space.read_again(ask)      # a read that never reached the service is asked again
        except subprocess.TimeoutExpired:
            if write:
                self.log(argv, "timeout", "")
                raise WriteMaybeDone("A write took longer than 120 seconds: %s\nIt may be in Feishu already. First look on the web, then decide whether to run it again." % shown)
            raise LedgerError("The command took longer than 120 seconds: %s" % shown)
        except OSError as e:
            raise LedgerError("%s does not run (%s); first install it and sign in, see check.py precheck" % (argv[0], e))
        out = p.stdout.strip()
        if write:
            self.log(argv, p.returncode, out[-2000:])
        if p.returncode != 0:
            said = (p.stderr or out)[-800:]
            # Feishu refused it, unless the tool says nothing at all or that the connection broke: then a write may have arrived
            unheard = write and (not said.strip() or space.NOT_REACHED.search(said))
            raise (WriteMaybeDone if unheard else LedgerError)("The command failed (exit code %s): %s\n%s" % (p.returncode, shown, said))
        try:
            return json.loads(out) if out else {}
        except ValueError:
            return {"_text": out}

    def meegle(self, *args, write=False):
        return self.run(["meegle", *args, "--project-key", self.key, "--format", "json"], write)

    def lark(self, *args, write=False, stdin=None):
        return self.run(["lark-cli", *args, "--as", "user"], write, stdin)

    def log(self, argv, code, out):
        path = os.path.join(self.root, project_paths.HOME, "feishu", "write-log.jsonl")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        ids = sorted(set(re.findall(r'"(?:work_item_id|node_token|obj_token|document_id|url)"\s*:\s*"?([^",}\s]+)', out)))
        rec = {"ts": now(), "tool": "ledger.py", "session": self.tag,
               "argv": [a if len(a) < 300 else a[:300] + "…" for a in argv], "exit": code, "ids": ids[:10]}
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    # reads
    def get(self, item_id, field_keys=None):
        args = ["workitem", "get", "--work-item-id", str(item_id)]
        if field_keys:
            args += ["--fields", json.dumps(field_keys)]
        return self.meegle(*args)

    def item(self, item_id):
        """{type, type_key, state, flow, flow_id, name, fields{field_key: raw value}}; None offline.

        Shape of `workitem get --fields '["_all"]'`: work_item_attribute holds the
        type {key: type_key, name}, the state {key, name}, the flow {id, name} and
        work_item_name; work_item_fields lists {key, name, value}. Fields without a
        value are left out. One page holds 100 fields; the types here have under 60.
        """
        data = self.get(item_id, ["_all"])
        if data is None:
            return None
        attr = data.get("work_item_attribute")
        if not isinstance(attr, dict):
            raise LedgerError("The work item %s cannot be read: the output has no work_item_attribute: %s" % (
                item_id, json.dumps(data, ensure_ascii=False)[:300]))
        tkey = (attr.get("work_item_type") or {}).get("key")
        fields = {}
        for f in data.get("work_item_fields") or []:
            if isinstance(f, dict) and f.get("key"):
                fields[f["key"]] = f.get("value")
        flow = attr.get("template") or {}
        return {"type": self.wid_of(tkey), "type_key": tkey,
                "state": (attr.get("work_item_status") or {}).get("name"),
                "state_key": (attr.get("work_item_status") or {}).get("key"),
                "flow": flow.get("name"), "flow_id": str(flow["id"]) if flow.get("id") is not None else None,
                "name": attr.get("work_item_name"), "fields": fields}

    def flow_nodes(self, item_id):
        """The item's flow as it stands, in order: each node's key, name, status (doing,
        finished, not_started), when it last began and finished (ms), roles and form items with
        their values. None offline. One page of `workflow get-node` holds 20 nodes."""
        raw, page = [], 1
        while True:
            data = self.meegle("workflow", "get-node", "--work-item-id", str(item_id), "--page-num", str(page))
            if data is None:
                return None
            batch = data.get("list") or []
            raw += batch
            if not batch or not (data.get("pagination") or {}).get("has_more"):
                break
            page += 1
        nodes = []
        for n in raw:
            rec = space.node_record(n)
            rec["status"] = (n.get("basic") or {}).get("status")
            rec["started_at"] = (n.get("schedule") or {}).get("actual_begin_time")
            rec["finished_at"] = (n.get("schedule") or {}).get("actual_finish_time")
            values = {f.get("field_key"): f.get("value") for f in n.get("form_items") or [] if isinstance(f, dict)}
            for f in rec["required"] + rec["optional"]:
                f["value"] = values.get(f["field_key"])
            nodes.append(rec)
        if not nodes:
            raise LedgerError("The nodes of #%s cannot be read: its type has no flow of nodes, or the work item is not in this space" % item_id)
        return space.ordered(nodes)

    def unfinished(self, item_id, node_key):
        """What the space says a node still lacks before it can be confirmed: [{class, key, ...}]."""
        data = self.meegle("workflow", "list-state-required", "--work-item-id", str(item_id),
                           "--state-key", node_key, "--mode", "unfinished")
        if data is None:
            return None
        return [f for f in data.get("form_items") or [] if isinstance(f, dict) and not f.get("finished")]

    def op_records(self, item_id, module, start=None):
        """The item's operation records of one module (node_mod, field_mod ...), oldest first,
        from `start` (ms) on. A page holds 20; --start only works together with --end."""
        args = ["workitem", "list-op-records", "--work-item-id", str(item_id), "--op-record-module", module]
        if start is not None:
            args += ["--start", str(int(start)), "--end", str(int(time.time() * 1000) + 60000)]
        out, token = [], None
        for _ in range(60):
            data = self.meegle(*(args + (["--start-from", token] if token else [])))
            if data is None:
                return None
            out += data.get("op_records") or []
            token = data.get("start_from")
            if not data.get("has_more") or not token:
                return out
        raise LedgerError("60 pages of the operation records of #%s were read, and that is not the end" % item_id)

    def comments(self, item_id, since=None):
        """The texts of the comments on a work item, those left from since (ms) on. A page holds 20."""
        args = ["comment", "list", "--work-item-id", str(item_id)] + (["--start-time", str(since)] if since else [])
        out, page = [], 1
        while True:
            data = self.meegle(*args, "--page-num", str(page))
            out += [c.get("content") or "" for c in data.get("comments") or []]
            if page >= ((data.get("pagination") or {}).get("total_pages") or 0):
                return out
            page += 1

    def text_of(self, it, ref):
        """Plain text of a field on a work item read with item(); None if empty or absent.

        When the item's type cannot be read, shared fields (main_doc, sender,
        source_item ...) are still found through any type that has them.
        """
        if not it:
            return None
        wids = [it["type"]] if it.get("type") else list(self.contract.types())
        for wid in wids:
            key = self.key_of(wid, ref)
            if key and key in it["fields"]:
                return plain(it["fields"].get(key))
        return None

    def doc_url(self, item_id, it=None):
        it = it if it is not None else self.item(item_id)
        if it is None:
            return "<link of the main document of #%s>" % item_id
        url = self.text_of(it, "main_doc")
        if not url:
            raise LedgerError("“Main doc” of the work item %s is empty" % item_id)
        return url

    def node_of(self, url):
        """Wiki node token of a document link: /wiki/<node> directly, /docx/<id> via wiki +node-get."""
        if self.mode == "offline" and (url or "").startswith("<"):
            return "<node of %s>" % url.strip("<>")
        m = re.search(r"/wiki/([A-Za-z0-9]+)", url or "")
        if m:
            return m.group(1)
        m = re.search(r"/docx/([A-Za-z0-9]+)", url or "")
        if not m:
            return None
        data = self.lark("wiki", "+node-get", "--node-token", m.group(1))
        if data is None:
            return "<node of %s>" % m.group(1)
        return _find(data, ("node_token",))

    def remember_tenant(self, link):
        """Keep the tenant domain of a link in ids.json (wiki.tenant_domain): the knowledge space's link in .env is
        made of it, and a --resume that only has a document_id needs it to build the /wiki/ link. 1.2.0: kept while
        the scribe builds the knowledge-base nodes (docs.keep_tenant); until then from the first document, which was
        the project task init registered."""
        m = re.match(r"https?://([^/\s]+)/", link or "")
        if not m or self.tenant:
            return
        self.tenant = m.group(1)
        if self.mode == "apply":
            path = os.path.join(self.root, project_paths.HOME, "feishu", "ids.json")
            ids = load_json(path, {})
            if isinstance(ids, dict) and not (ids.get("wiki") or {}).get("tenant_domain"):
                ids.setdefault("wiki", {})["tenant_domain"] = self.tenant
                save_json(path, ids)

    def wiki_url(self, node, near=None):
        m = re.match(r"https?://([^/]+)/", near or "")
        host = m.group(1) if m else self.tenant
        if not host:
            raise LedgerError("The tenant domain is not known: wiki.tenant_domain in ids.json is empty")
        return "https://%s/wiki/%s" % (host, node)

    def item_url(self, wid, item_id):
        """Canonical work item link /{simple_name}/{api_name}/detail/{id}; None without simple_name."""
        if not self.simple_name:
            return None
        host = (self.ids.get("meegle") or {}).get("host") or "project.feishu.cn"
        return "https://%s/%s/%s/detail/%s" % (host, self.simple_name, self.api(wid), item_id)

    # writes on documents
    def create_doc(self, parent, title, body, created=None):
        """Create a document under a wiki node; return its /wiki/ link.

        docs +create answers with a /docx/ link and document_id only, so the node
        token is looked up with wiki +node-get before the link is stored anywhere.
        created(docx_link_or_id) is called as soon as the document exists, so a
        failed lookup can be resumed without creating a second document.
        """
        named = ["the document “%s”" % title]
        out = self.lark("docs", "+create", "--parent-token", parent, "--title", title, "--doc-format", "markdown",
                        "--content", "-", write=named, stdin=body)
        if out is None:
            return "<knowledge base link of the new document>"
        docx = _find(out, ("url",))
        doc_id = _find(out, ("document_id", "obj_token"))
        if not (docx or doc_id):
            self.doubt(named)
            raise WriteMaybeDone("The answer of docs +create has neither a document link nor a document_id: %s\nThe document may be there already" % (
                json.dumps(out, ensure_ascii=False)[:300]))
        if created:
            created(docx or doc_id)
        return self.doc_link(docx, doc_id)

    def doc_link(self, docx=None, doc_id=None):
        """/wiki/ link of a document known by its /docx/ link or document_id."""
        node = self.node_of(docx) if docx else None
        if not node and doc_id:
            got = self.lark("wiki", "+node-get", "--node-token", doc_id)
            node = _find(got, ("node_token",)) if got else None
        if not node:
            raise LedgerError("The document is made (%s), but its knowledge base node was not found yet" % (docx or doc_id))
        return self.wiki_url(node, docx)


def _quote(a):
    return a if re.fullmatch(r"(?!=)[\w@%+=:,./-]+", a) else "'" + a.replace("'", "'\\''") + "'"


def _walk(v):
    if isinstance(v, dict):
        yield v
        for x in v.values():
            yield from _walk(x)
    elif isinstance(v, list):
        for x in v:
            yield from _walk(x)


def _find(data, keys):
    for d in _walk(data):
        for k in keys:
            if k in d and d[k] not in (None, ""):
                return d[k]
    return None


def doc_content(data):
    """The XML string of a docs +fetch answer: data.document.content."""
    if not isinstance(data, dict):
        return ""
    doc = (data.get("data") or {}).get("document") or data.get("document") or {}
    return doc.get("content") or data.get("_text") or ""


SCOPED = re.compile(r"\A\s*<fragment\b[^>]*>(.*)</fragment>\s*\Z", re.S)


def scoped_markdown(data):
    """The Markdown of a `docs +fetch --scope … --doc-format markdown` answer: lark-cli wraps what it read in
    <fragment mode=… requested-…>…</fragment>; only that outer pair goes."""
    content = doc_content(data)
    m = SCOPED.match(content)
    return (m.group(1) if m else content).strip()


# --------------------------------------------------------------- drafts
def title_of(text):
    return next((l[2:].strip() for l in text.splitlines() if l.startswith("# ")), "")


CHANGED_SINCE = ("the two files have changed since they went up. The document has what went up; the changes stay in the files and go in "
                 "with the next version (docs.py revise %s).")


def write_back_data(spec, path, up, item_id, version=None):
    """The data file beside a draft gets its work item, "work_item", and after a revision its "version"; nothing else in it
    changes, and the .md is not written. Both files are read again: what their author wrote while the command ran stays.
    Returns a note when they are not what went up (up, as the upload receipt keeps it), "" otherwise; files that no longer
    pass their check are left alone and the note says so."""
    ours = {"work_item": int(item_id)} | ({"version": version} if version else {})
    try:
        d = package(spec, path)
    except (LedgerError, OSError):
        return "the two files are being edited and do not pass their check, so neither was written: write %s into the .json." % json.dumps(ours)[1:-1]
    save_json(data_file(path), d.data | ours)
    # with the receipt of the upload gone nothing is known of the text: up has the data alone then (workitem.uploaded_files)
    same = as_uploaded(spec, d, up) if up.get("sha256") else all(d.data.get(k) == v for k, v in up["data"].items())
    return "" if same else CHANGED_SINCE % item_id


def as_uploaded(spec, d, up):
    """Is a draft what its author uploaded? up is the upload receipt."""
    return d.data == up.get("data") and text_digest(*new_document(spec, d, d.kind, up.get("day"))) == up.get("sha256")


class Draft:
    """What a work item, a delivery or a quick decision is made from: <draft>.md, the text, and <draft>.json beside it, what
    the scripts need (item_data)."""

    def __init__(self, spec, path, data):
        self.path, self.data = path, data
        with open(path, encoding="utf-8") as f:
            self.text = f.read()
        self.kind = "project_task" if data["kind"] == "task" else None
        self.flow = spec.term("flow", data["flow"]) if self.kind else None
        self.pid, self.task, self.author = None if self.kind else data["kind"], data.get("title"), data["from"]    # a delivery takes the title of its request
        self.sender_seq, self.receiver_seq = item_data.session_of(spec, self.author)[0], data.get("to")
        self.rel = None if self.pid != "request" else "assign" if self.sender_seq == self.receiver_seq else "cross"
        ref = {key: str(data[key]) if data.get(key) else None for key in ("answers", "work_item", "raised_by", "source_task")}
        # the task a new task goes on from is its source; any other item hangs under its task and may come from an item
        self.source, self.task_ref = (ref["source_task"], None) if self.kind else (ref["raised_by"], ref["source_task"])
        self.linked = ref["answers"] or ref["work_item"]                            # a delivery names the request it answers
        self.version = data.get("version") or 1


def data_file(path):
    """The data file beside a draft, <draft>.json; None when there is none."""
    beside = os.path.splitext(path)[0] + ".json"
    return beside if beside != path and os.path.isfile(beside) else None


def package(spec, path):
    """The draft at path, its .md. LedgerError names everything the two files lack or have wrong."""
    beside, name = os.path.splitext(path)[0] + ".json", os.path.splitext(os.path.basename(path))[0]
    if path.endswith(".json"):
        raise LedgerError("Nothing was written: %s.json is the data file of a draft, and the command takes the text beside it. Run it again with %s.md" % (name, name))
    missing = [os.path.basename(file) for file in (path, beside) if not os.path.isfile(file)]
    if missing:
        raise LedgerError("Nothing was written: there is no %s. A draft is two files, %s.md, the text of the document, and %s.json beside it, what the scripts "
                          "need. The command takes the .md, once both are there" % (" and no ".join(missing), name, name))
    try:
        data = item_data.read(beside)
    except item_data.DataError as e:
        raise LedgerError(str(e))
    lines = item_data.check(spec, data)
    with open(path, encoding="utf-8") as f:
        first = doc_blocks.md_blocks(f.read().strip())[:1]
    if not first:
        lines.append("%s: it is empty; write the text of the document, which goes below the lines the script writes" % os.path.basename(path))
    elif first[0][0] in ("item", "table"):                  # where the opening ends is told by its blocks alone
        lines.append("%s: begin with a heading or a sentence. The script writes a list above this text, sometimes with a table under it; "
                     "a list or a table at the start of the text would read as part of them" % os.path.basename(path))
    if lines:
        raise LedgerError("Nothing was written. Put this right in the two files, %s and %s, and run the same command again:\n  %s" % (
            os.path.basename(path), os.path.basename(beside), "\n  ".join(lines)))
    return Draft(spec, path, data)


# ------------------------------------------------------------- receipts
# Receipts in .solo-lab/packages/sent/ that are not a registration's: a delivery, an upload before its registration, a
# step's output document, a note for the researcher (1.1.2), a document of the lessons library (1.1.9). <ID>.json and its like are
# registrations.
OTHER_RECEIPTS = ("reply-", "upload-", "attach-", "brief-", "page-", "lesson-")


def brief_receipts(lg):
    """The receipts of the quick decisions this project uploaded (.solo-lab/packages/sent/brief-*.json), the oldest first; each
    carries _file, its path from the project directory."""
    d, out = sent_dir(lg), []
    if os.path.isdir(d):
        for name in sorted(os.listdir(d)):
            if name.startswith("brief-") and name.endswith(".json"):
                rec = load_json(os.path.join(d, name))
                if isinstance(rec, dict) and rec.get("doc"):
                    rec["_file"] = ".solo-lab/packages/sent/%s" % name
                    out.append(rec)
    return sorted(out, key=lambda r: (r.get("day") or "", r["_file"]))


def sent_dir(lg):
    return os.path.join(lg.root, project_paths.HOME, "packages", "sent")


UNFINISHED = ("Nothing was written: the registration of %s as #%s has not come to its end. The scribe %s goes on with it: "
              "%sworkitem.py register %s --resume --apply. A change goes in after that, as the next version: docs.py revise")
ALREADY_REGISTERED = "This draft is registered already as #%s (receipt %s); do not register it again. If its content has changed, replace the main document with docs.py revise %s <new draft> --note '<what changed>'"


def refuse_unfinished(lg, rec):
    """Stop what would write the next version of a work item whose registration (rec, its receipt) is not done: register --resume goes on
    with the first one, and would put that over the next."""
    if rec["status"] != "registered":
        raise LedgerError(UNFINISHED % (rec["draft"], rec["work_item_id"], lg.spec.rules["naming"]["fixed_sessions"]["pmo-scribe"], RUN, _quote(rec["draft"])))


def receipts(lg, prefix):
    """The receipts .solo-lab/packages/sent/<prefix>*.json, by file name; each carries _file, its path from the project."""
    d, out = sent_dir(lg), []
    for name in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if name.startswith(prefix) and name.endswith(".json"):
            rec = load_json(os.path.join(d, name))
            if isinstance(rec, dict):
                rec["_file"] = ".solo-lab/packages/sent/%s" % name
                out.append(rec)
    return out


def page_receipts(lg, item_id):
    """The process documents hung under a work item (1.1.6, docs.py page): the receipts page-<ID>-<file>.json
    that have a document."""
    return [r for r in receipts(lg, "page-%s-" % item_id) if str(r.get("parent")) == str(item_id) and r.get("doc")]


def field_documents(lg, item_id, label):
    """The documents `docs.py attach` made for one link field of a work item: the versions of that field, the one that
    went up last at the end (put_up_again); of two in one second, the one whose receipt was written last. From the receipts
    attach-<ID>-…json that have a link."""
    made = [r for r in receipts(lg, "attach-%s-" % item_id) if str(r.get("parent")) == str(item_id) and r.get("field") == label and r.get("doc")]
    return sorted(made, key=lambda r: (r.get("updated_at") or "", r.get("created_at") or "", os.stat(os.path.join(lg.root, r["_file"])).st_mtime_ns))


def page_node(lg, item_id, it, rec):
    """The node a process document is under, by its receipt: the one it went up in, or that workitem.tidy moved it to since. For one
    that never went up, the document in the field it explains, when `docs.py attach` made that one. None when neither is there."""
    label = rec.get("field")
    if label and not rec.get("under"):
        held = lg.text_of(it, label)
        if held and any(same_doc(r["doc"], held) for r in field_documents(lg, item_id, label)):
            return lg.node_of(held)
    return rec.get("under")


def page_place(lg, item_id, it, node, label):
    """What to call that node: one of a project task, the main document, or else a document of the field. A task whose receipt lacks the link
    of a node (docs.pull_item) does not tell which one it is."""
    links = receipt_of(lg, item_id).get("nodes") or {}
    key = next((key for key, link in links.items() if lg.node_of(link) == node), None)
    if key:
        return "#%s, its node “%s”" % (item_id, lg.spec.term("task_node", key))
    if label and node != lg.node_of(lg.text_of(it, "main_doc")):
        return "#%s, the document of its field “%s”" % (item_id, label)
    if it and it.get("type") == lg.contract.main_line() and node != lg.node_of(lg.text_of(it, "main_doc")):
        return "a node of #%s (the registration receipt does not have its link; first run %sdocs.py pull %s --apply)" % (item_id, RUN, item_id)
    return "the main document of #%s" % item_id


def put_up_again(lg, path):
    """Of a field's versions the one of this receipt is from now on the one that went up last: its author ran attach on the unchanged file
    again, or the field went back to it."""
    if lg.mode == "apply":
        save_json(path, load_json(path) | {"updated_at": now()})


def same_doc(a, b):
    """Do two document links name one document? Compared by what follows /wiki/ or /docx/."""
    token = lambda u: (re.search(r"/(?:wiki|docx)/([A-Za-z0-9]+)", u or "") or [None, None])[1]      # noqa: E731
    return bool(token(a)) and token(a) == token(b)


def receipt_holding(lg, url, skip=None):
    """The receipt (its path from the project) that already keeps this document's link; None when no receipt
    does. skip is the receipt of the command that asks."""
    for rec in receipts(lg, ""):
        if os.path.join(lg.root, rec["_file"]) != skip and same_doc(rec.get("doc"), url):
            return rec["_file"]
    return None


def find_receipt(lg, path):
    rel = os.path.relpath(path, lg.root)
    d = sent_dir(lg)
    if not os.path.isdir(d):
        return None
    for name in sorted(os.listdir(d)):
        if name.endswith(".json") and not name.startswith(OTHER_RECEIPTS):
            rec = load_json(os.path.join(d, name))
            if isinstance(rec, dict) and rec.get("draft") == rel:
                rec["_file"] = ".solo-lab/packages/sent/%s" % name
                return rec
    return None


def receipt_file(lg, stems, path):
    """.solo-lab/packages/sent/<stem>.json for the first stem (then <stem>-2.json, -3 ...) that is free
    or already belongs to this draft: a receipt is never taken over by another draft."""
    rel = os.path.relpath(path, lg.root)
    for stem in stems:
        for k in range(1, 100):
            full = os.path.join(sent_dir(lg), "%s.json" % stem if k == 1 else "%s-%d.json" % (stem, k))
            rec = load_json(full, {}) if os.path.exists(full) else {}
            if isinstance(rec, dict) and (not rec or rec.get("draft") == rel):
                return full
            if stem == stems[0] and len(stems) > 1:
                break
    raise LedgerError("There are too many receipts of the same name in .solo-lab/packages/sent/: %s" % stems[-1])


def safe_name(path):
    return re.sub(r"[^\w.-]", "_", os.path.basename(path))


def receipt_path(lg, path, item_id):
    """.solo-lab/packages/sent/<ID>.json, or <ID>-<draft file>.json when another draft already holds <ID>.json
    (the same draft file name registered again)."""
    return receipt_file(lg, [str(item_id), "%s-%s" % (item_id, safe_name(path))], path)


URGENT = orgspec.NAMES.term("data", "values.jump")      # the urgency of a decision that jumps the queue
# 1.2.0 (D1): who decided a decision, as its receipt has it: its default action as it was registered, or the researcher
AT_REGISTRATION, BY_RESEARCHER = pool.AT_REGISTRATION, "researcher"


def receipt_kind(spec, wid, d):
    """What the registration receipt of a draft says it is, worked out from its data (item_data.top): the type, whether a
    decision waits in the decision queue and whether it jumps it; of a decision with decision_facts."""
    kinds = item_data.top(spec, d.data, {})
    return decision_facts(spec, dict(kinds, data=d.data, script={"version": d.version})) if wid == "decision" else kinds


def decision_facts(spec, rec):
    """The registration receipt of a decision with what its draft says of it, for the queue, the local decision state, the
    Feishu task, the cards and the scribe's commands: the author's keys, in data, and the scripts' own, in script, are put
    in the words a person reads."""
    data, script, options = rec["data"], rec.get("script") or {}, []
    ids = lambda key: [str(i) for i in data[key]]                     # noqa: E731
    for o in data["options"]:
        does = [{"category": c, "name": spec.term("data", "cat." + c), "qualifier": what} for c, what in o["irreversible"].items()]
        options.append({"key": o["key"], "name": item_data.option_label(o), "approach": o["approach"],
                        "irreversible": [dict(a, text=orgspec.text("pair", name=a["name"], value=a["qualifier"])) for a in does]})
    return dict(rec, title=data["title"], sender=data["from"], version=script.get("version"), decided_at=script.get("decided_at"),
                urgency=spec.term("data", "values." + data["urgency"]) if data["urgency"] else None, due=data["wanted_by"],
                executor=executor_named(data), researcher_action=data["researcher_action"],
                reversible=data["reversible"], criteria=data["criteria"], default=data["default"],
                default_option=next((o["name"] for o in options if o["key"] == data["default"]), None), options=options,
                frozen=data["frozen"], supersedes=ids("supersedes"), affected=ids("affected"))


def decision_receipt(lg, item_id):
    """receipt_of a decision, with decision_facts; {} when there is none: it was not registered here."""
    rec = receipt_of(lg, item_id)
    return decision_facts(lg.spec, rec) if rec else rec


def executor_named(data):
    """Who carries a decision out, as a message or a list has it."""
    return RESEARCHER if data["executor"] == "researcher" else data["executor"]


def save_receipt(lg, path, item_id, status, **extra):
    """.solo-lab/packages/sent/<ID>.json: written right after the work item exists, updated as steps finish.

    Keeps what a --resume needs: the source, the --set pairs, and the document as
    soon as it exists (docx), then its /wiki/ link (doc). register also writes the data, from which
    the outermost keys are worked out (hook_keys). The inbox hook, `query queue` and `confirm` read it.
    """
    if lg.mode != "apply":
        return
    os.makedirs(sent_dir(lg), exist_ok=True)
    target = receipt_path(lg, path, item_id)
    rec = load_json(target, {}) or {}
    rel = os.path.relpath(path, lg.root)
    if not isinstance(rec, dict) or rec.get("draft") != rel:
        rec = {}
    rec.update({"draft": rel, "work_item_id": item_id, "status": status, "updated_at": now()})
    rec.update({k: v for k, v in extra.items() if v is not None})
    save_json(target, hook_keys(lg, rec))


def hook_keys(lg, rec):
    """A registration receipt about to be saved, its outermost keys as data and script have them now (item_data.top): every
    write goes through here, so none of them is left behind when one of the two changes. Until a registration has come to its end nobody is
    told that it decided the decision: what it is to be decided by is in script before the step is confirmed."""
    keys = item_data.top(lg.spec, rec["data"], rec.get("script") or {})
    return dict(rec, **keys | ({"decided_by": None} if keys.get("decided_by") and rec.get("status") != "registered" else {}))


def receipt_file_of(lg, item_id):
    """(path, receipt) of a work item's registration receipt; (None, {}) when there is none."""
    num = str(item_id)
    folder = glob.escape(sent_dir(lg))
    for path in sorted(glob.glob(os.path.join(folder, num + ".json"))) + sorted(glob.glob(os.path.join(folder, num + "-*.json"))):
        rec = load_json(path, {})
        if isinstance(rec, dict) and str(rec.get("work_item_id")) == num:
            return path, rec
    return None, {}


def update_receipt(lg, item_id, **values):
    """Merge values into a work item's registration receipt (apply only); False when it has none."""
    if lg.mode != "apply":
        return False
    path, rec = receipt_file_of(lg, item_id)
    if not path:
        return False
    rec.update(values, updated_at=now())
    save_json(path, hook_keys(lg, rec))
    return True


# ---------------------------------------------------------- SoloLab data
# From 1.3.0 the field SoloLab data of a work item the scripts registered holds what they need of it, as JSON
# (orgspec/data.json). The registration receipt keeps the parts it is put together from: data, the author's keys;
# script, the scripts' own; field, the whole text as it was last written.
def data_text(spec, data, script):
    """The text for the field. One that is too long stops the command here, before it writes."""
    text = item_data.view(spec, data, script)
    lines = item_data.too_long(text)
    if lines:
        raise LedgerError("%s was not written. %s" % (spec.field_name("script_data"), lines[0]))
    return text


def fields_named(lg, wid, keys, version=None):
    """What a write of these fields goes by in the lists of a command that stops halfway (Ledger.noted): a name for each; version when
    it puts a next version in, which may write a field the command writes as well."""
    return ["the field “%s”%s" % (lg.label(wid, key), " (version %d)" % version if version else "") for key in keys]


def sent_back(rec):
    """Does a decision that is not made yet wait for its author's next version, since the researcher did not approve the one it
    has (workitem.send_back)? By its registration receipt."""
    script = rec.get("script") or {}
    return "sent_back" in script and script["sent_back"] == script["version"]


def put_data(lg, item_id, fields=(), data=None, named=None, **script):
    """Write keys of the scripts' own into an item's SoloLab data, None taking one out, in one command with the other fields a command
    writes ([{field_key, field_value}]), and read it back: the item as it reads then, None in a preview. data: keys of the author's that a
    command changes, with their new values; the receipt takes them from the command, once what they go with is done (confirm_step).
    named: what the write goes by in place of fields_named."""
    rec = receipt_of(lg, item_id)
    script = {key: value for key, value in ((rec.get("script") or {}) | script).items() if value is not None}
    text = data_text(lg.spec, rec["data"] | (data or {}), script)
    fields = [*fields, lg.entry(rec["type"], "script_data", text)]
    named = named or fields_named(lg, rec["type"], [f["field_key"] for f in fields])
    lg.meegle("workitem", "update", "--work-item-id", str(item_id), "--fields", json.dumps(fields, ensure_ascii=False), write=named)
    with lg.reading_back(named):
        return keep_data(lg, item_id, text, script)


def keep_data(lg, item_id, text, script):
    """The receipt takes the text just written and the scripts' keys in it, once the field reads back the same to the
    character: meegle answers a write with nothing to tell by."""
    if lg.mode != "apply":
        return None
    it = lg.item(item_id)
    held = lg.text_of(it, "script_data")
    if held != text:
        raise LedgerError("#%s: the field %s does not read back as it was written; what differs: %s" % (
            item_id, lg.spec.field_name("script_data"), ", ".join(changed_keys(text, held)) or "the spacing or the order of its keys"))
    update_receipt(lg, item_id, script=script, field=text)
    return it


def data_keys(text):
    """{key: its value as JSON} of a text of the field; None when it is no JSON object."""
    try:
        return {k: json.dumps(v, ensure_ascii=False) for k, v in json.loads(text or "{}").items()}      # as text: True is no 1
    except (ValueError, AttributeError):
        return None


def changed_keys(was, held):
    """The keys whose values differ between two texts of the field; all of them when one is no JSON object any more."""
    a, b = data_keys(was) or {}, data_keys(held) or {}
    return [k for k in a | b if a.get(k) != b.get(k)]


def data_changes(was, held):
    """[line] on how a text of the field differs from another, each key with what it was and what it is; [] when they are the same."""
    if was == held:
        return []
    a, b = data_keys(was) or {}, data_keys(held)
    if b is None:
        return ["it is no JSON object any more"]
    lines = ["%s: %s -> %s" % (k, a.get(k, "(nothing)"), b.get(k, "(nothing)")) for k in changed_keys(was, held)]
    return lines or ["the spacing or the order of its keys"]


def edited_data(lg, item_id, it):
    """([line], what to run): how the field SoloLab data of a work item differs from what its registration receipt says the scripts
    wrote there last, and the ways out. No line when it does not, or when neither has any: the scripts did not register it."""
    was, held = receipt_of(lg, item_id).get("field"), lg.text_of(it, "script_data")
    pull, over = "%sdocs.py pull %s --apply" % (RUN, item_id), "%sworkitem.py update %s --data --apply" % (RUN, item_id)
    if held and not was:
        return ["no receipt here has it"], "Run %s, which makes one from Feishu." % pull
    return data_changes(was, held), "If what Feishu says now counts, run %s. If what the receipt has counts, the scribe writes it back: %s." % (pull, over)


def refuse_edited_data(lg, item_id, it):
    """Stop a command before it writes a work item whose SoloLab data somebody changed (edited_data): it would go over the change
    without a word, or go by values the space no longer has. A query goes on: it reads the receipt."""
    lines, ways = edited_data(lg, item_id, it)
    if lines:
        raise LedgerError("Nothing was written. The field %s of #%s does not agree with the receipt here:\n  %s\n%s Then run this command again." % (
            lg.spec.field_name("script_data"), item_id, "\n  ".join(lines), ways))


# ------------------------------------------------- what the researcher approves (1.3.0)
# A decision with signs asks them to approve what documents of its source task say. Its confirmation keeps that under approved in the
# task's SoloLab data (workitem.approval_asked): the documents by link and revision, and of a code spec the approved section itself.
def signed_documents(lg, sign):
    """The link fields whose documents the researcher approves with a sign, in the order in which an approval keeps them."""
    return [slot for slot in item_data.SIGNED[sign] if (lg.contract.data["fields"].get(slot) or {}).get("type") == "link"]


def task_data(lg, it):
    """What the field SoloLab data of a project task holds. It is read from the work item, not from a receipt, so that every computer says
    the same. LedgerError when it cannot be read."""
    text = lg.text_of(it, "script_data")
    try:
        return item_data.read_field(lg.spec, "task", text) if text else {}
    except item_data.DataError as e:
        raise LedgerError("%s cannot be read: %s" % (lg.spec.field_name("script_data"), e))


def approval(lg, it, kind, any_state=False):
    """What the researcher approved of a project task with the sign kind, as orgspec/data.json has it under approved; None when they have not,
    or have taken it back. any_state: that one too."""
    held = (task_data(lg, it).get("approved") or {}).get(kind)
    return None if held and held["withdrawn"] and not any_state else held


def reads_now(lg, url, revision=None):
    """(the text of a document as Feishu exports it now, without the title; its revision_id), from one read, so that the two belong together.
    revision: as it was then."""
    data = lg.lark("docs", "+fetch", "--doc", url, "--doc-format", "markdown", *(("--revision-id", str(revision)) if revision else ()))
    revision = _find(data, ("revision_id",))
    if not revision:
        raise LedgerError("Feishu answered without a revision")
    return doc_blocks.without_title(doc_content(data)), revision


def reads_then(lg, url, ms):
    """The same for how it read at a time (ms), by the edit history of the document."""
    page = ()
    while True:
        data = lg.lark("docs", "+history-list", "--doc", url, "--page-size", "20", *page)
        for entry in _find(data, ("entries",)) or []:                     # the last edit first
            at = parse_stamp(entry.get("edit_time"))
            if at and at.timestamp() * 1000 <= ms:
                return reads_now(lg, url, entry["revision_id"])
        token = _find(data, ("page_token",))
        if not token:
            raise LedgerError("its history has no version from before that time")
        page = ("--page-token", token)


def approved_section(lg, text):
    """What the text of a code spec says under the heading that docs.py attach writes on top of it, up to the next heading of the first or
    second level; None without that heading."""
    title, blocks = doc_blocks.skeleton(lg.spec.term("data", "approves")), doc_blocks.md_blocks(text)
    start = next((n for n, (kind, head) in enumerate(blocks, 1) if kind == "heading" and doc_blocks.heading_text(head) == title), None)
    if start is None:
        return None
    return doc_blocks.joined(list(itertools.takewhile(lambda block: block[0] != "heading" or block[1].startswith("###"), blocks[start:]))).strip()


# The kind of the two files a work item is registered from, by its type.
KINDS = {"same_seq": "request", "cross_request": "request", "decision": "decision", "project_task": "task"}


def reread(lg, item_id, it, up):
    """The parts of a work item's registration receipt once its field SoloLab data is read again: {data, script, field}. Beside
    them "taken", the keys that differ from the text the receipt says was written last, "lacking", {what Feishu does not have: its
    type}, and "unread", why nothing was taken from the field; the parts are the receipt's own then. A receipt that is gone is
    put together from the receipt of the upload (up), which goes along with each version, or, when that is gone too or behind the
    field, from the work item (told_by, "pieced"). LedgerError when neither the field nor a receipt has the data."""
    spec, rec, kind = lg.spec, receipt_of(lg, item_id), KINDS.get(it.get("type"))
    field, text, held, unread = spec.field_name("script_data"), lg.text_of(it, "script_data") if kind else None, None, "it is empty"
    if text:
        try:
            held = item_data.read_field(spec, kind, text)
        except item_data.DataError as e:
            unread = str(e)
    if not held and rec.get("data"):
        return {"data": rec["data"], "script": rec.get("script") or {}, "field": rec.get("field"), "taken": [], "lacking": {}, "pieced": False, "unread": unread}
    if not held and (text or up):
        raise LedgerError("Nothing was pulled: #%s has no registration receipt here, and its field %s cannot be read: %s. Put the field right on the web page, "
                          "the operation records of the work item have what it was; then run this command again" % (item_id, field, unread))
    if not held:
        raise LedgerError("Nothing was pulled: the scripts did not register #%s. Its field %s is empty, and no receipt here has its data. For the scripts to keep it, "
                          "a session writes a draft and has it registered as a new work item, and the researcher ends this one on the web page" % (item_id, field))
    taken, lacking = changed_keys(rec.get("field"), text), {}
    last, at = {k: v for k, v in up.get("data", {}).items() if k not in spec.data_table()["written_back"]}, up.get("version") or 1
    pieced = not rec.get("data") and (not last or at < held["version"])
    if pieced:
        data, lacking = told_by(lg, it, kind, held)
    else:
        data = rec.get("data") or last
    if rec.get("data") and held.get("decided_by") and "decided_by" in taken:
        # a confirmation that stopped wrote it: who carries the decision out changes with its last step, and it has to say who had it before
        taken = [key for key in taken if key not in ("executor", "researcher_action")]
    data, script = item_data.take_in(spec, kind, taken, held, data, rec.get("script") or {})
    if not rec.get("data") and not pieced and at > held["version"]:      # nobody has put it into the work item yet: the field has the version before
        data, script = last, script | {"version": at}
    return {"data": data, "script": script, "field": text, "taken": taken if rec.get("data") else [], "lacking": lacking, "pieced": pieced, "unread": None}


def told_by(lg, it, kind, held):
    """(data, lacking): the author's keys as a work item has them in its name and its other fields, null in all others, and
    {key: type} of those that are not in its SoloLab data (held) either: only its document has them, for people to read."""
    spec, table, name = lg.spec, lg.spec.data_table(), (it.get("name") or "").strip()

    def number(ref):
        m = re.fullmatch(r"#?(\d+)", (lg.text_of(it, ref) or "").strip())
        return int(m[1]) if m else None
    author, title = None, name
    if kind != "task":                                      # as naming words it
        m = re.fullmatch(orgspec.text_re("title.package", package=re.escape(spec.pkg(kind)), author="(.*?)", task="(.*)"), name)
        author, title = m.groups() if m else (None, name)
    told = {"title": title or None, "from": author if item_data.session_of(spec, author) else doc_owner(lg, it)[2], "source_task": number("task_ref")}
    if kind == "request":
        to = lg.text_of(it, "to_sequence") if it["type"] == "cross_request" else spec.term("seq", item_data.session_of(spec, told["from"])[0])
        told["to"] = next((s for s, named, _ in spec.sequences() if named == to), None)
    if kind == "task":
        told["flow"] = next((flow for flow, named in spec.terms["flow"].items() if named == it.get("flow")), None)
        if told["flow"] != "general":
            told |= dict.fromkeys(item_data.DECIDED_LATER)
    if kind == "decision":                                  # one that waits in the queue has no such text in its data
        told["decided_text"] = lg.text_of(it, "decided_text") if held["channel"] == "researcher" else None
    known = told.keys() | held.keys() | {k for k, t in table["field"][kind].items() if t == "file"}
    lacking = {k: t for k, t in table["file"][kind].items() if k not in known}
    if kind == "decision":
        lacking |= {"options[%d].%s" % (n, k): t for n in range(len(held["options"])) for k, t in table["types"]["option"].items() if k not in table["kept"]["options"]}
    return {"kind": kind, **dict.fromkeys(table["file"][kind]), **told}, lacking


# ---------------------------------------------------- local decision state
# .claude/state/gates.json, next to the claims table and
# guarded like it: only ledger.py run by the scribe with --apply writes it (atomically, under the ledger's
# write lock); the inbox hook only reads it, the guard hook not at all. Shape (GATES_VERSION 4, from 1.3.0):
#   {"version": 4, "updated_at": ISO,
#    "pending": {"<ID>": {
#        "id", "title" (what it is about), "urgency", "registered_at" (ISO, the registration; a revision keeps it),
#        "rolled_back_at" (ISO, only on a decision that was decided and rolled back to To decide),
#        "executor" (Researcher or a session), "due" (reply-by date, reference only),
#        "options" [{"key" (its letter), "name", "approach", "irreversible": [{"category" (id in
#                    orgspec/irreversible.json), "name", "qualifier" (the note after the category, "" when none), "text"}]}],
#        "frozen" [an action, as its author wrote it]}},
#    "returned": {"<ID>": {"id", "title", "task" (ID of the project task it belongs to), "returned_at" (ISO), "frozen" (as above)}}}
# pending: decisions from the decision queue while they wait for the researcher. Written when one is registered
# (from the moment its work item exists) and revised; removed when Decide is confirmed, when it is archived or found
# terminated, and when another write finds it no longer waiting in the space; put back, marked rolled_back_at,
# when a decided one is rolled back to To decide. One whose default action names an option is decided as it is registered
# (1.2.0, workitem.decide_at_registration) and is never written here.
# returned: what stays frozen for a project task by a decision that the researcher took back and that does not wait for them again:
# it is archived, or was no matter of the queue, or took approvals with it (workitem.hold_again, 1.3.0). A hold ends when the researcher
# approves on the task what the decision had approved, when a decision that takes its place is decided, when the task is archived, terminated or deleted, and when the decision itself waits again.
# What else a decision says is in its registration receipt (decision_receipt).
# Nothing else is kept, and nothing is released: no hook reads this file to let a command pass. Whatever else the
# file holds is gone the next time it is written.
GATES_VERSION = 4
PRUNE_AFTER = datetime.timedelta(minutes=10)


def deleted(e):
    """Does this LedgerError say the space no longer has the work item (deleted on the web page)? A ledger that did
    not answer says something else, and what was asked of it stays as it is."""
    return "WorkItemNotFound" in str(e)


def gates_path(root):
    return os.path.join(root, ".claude", "state", "gates.json")


def load_gates(root):
    """The local decision state: the decisions still waiting and those returned. An empty one when the file is
    missing or unreadable; what is no record of a decision is not read. A state as 1.0.4 or 1.0.5 wrote it is
    not converted (1.1.6: no backward compatibility)."""
    data = load_json(gates_path(root), {})
    data = data if isinstance(data, dict) else {}
    pending = {str(k): v for k, v in (data.get("pending") or {}).items() if isinstance(v, dict)} \
        if isinstance(data.get("pending"), dict) else {}
    returned = {str(k): v for k, v in (data.get("returned") or {}).items() if isinstance(v, dict)} \
        if isinstance(data.get("returned"), dict) else {}
    return {"version": GATES_VERSION, "updated_at": data.get("updated_at"), "pending": pending, "returned": returned}


def now_at():
    return datetime.datetime.now().astimezone()


def parse_stamp(text):
    try:
        at = datetime.datetime.fromisoformat(str(text))
    except (TypeError, ValueError):
        return None
    return at if at.tzinfo else at.astimezone()


def pending_entry(item_id, kinds, registered_at, rolled_back_at=None):
    """The local decision state's record of a decision waiting for the researcher, from decision_facts.
    rolled_back_at: when it was decided and then rolled back to To decide."""
    entry = {"id": str(item_id), "title": kinds.get("title"), "urgency": kinds.get("urgency"), "registered_at": registered_at,
             "executor": kinds.get("executor"), "due": kinds.get("due"),
             "options": [dict(o, irreversible=orgspec.option_actions(o)) for o in kinds.get("options") or []],
             "frozen": kinds.get("frozen") or []}
    if rolled_back_at:
        entry["rolled_back_at"] = rolled_back_at
    return entry


def left_waiting(lg, ids):
    """{ID: the decision, None for one that was deleted} of the pending decisions among ids that the space no longer has waiting: ended or
    decided on the web page. One query; when it fails, or one cannot be read, that is said and the decision is left out."""
    if not ids or "decision" not in lg.types:
        return {}
    try:
        rows = query_all(lg, _select(lg, "decision", "`work_item_status` = '%s'" % lg.state("decision", "pending")))
    except (LedgerError, orgspec.OrgSpecError, KeyError) as e:
        print("Reminder: nothing here tells whether the pending decisions of the local decision state still wait to be decided (%s); all of them stay for now" % str(e)[:pool.ERROR_SHOWN])
        return {}
    waiting, out = {str(r.get("work_item_id")) for r in rows}, {}
    for i in ids:
        if i in waiting:
            continue
        try:
            out[i] = lg.item(i)
        except LedgerError as e:
            if deleted(e):
                out[i] = None
            else:
                print("Reminder: #%s does not wait to be decided in the space any more, but it cannot be read (%s); it stays for now" % (i, str(e)[:pool.ERROR_SHOWN]))
    return out


def long_pending(gates):
    """The pending decisions that were registered longer than PRUNE_AFTER ago."""
    old = now_at() - PRUNE_AFTER
    return [i for i, e in gates["pending"].items() if (parse_stamp(e.get("registered_at")) or now_at()) < old]


def prune_pending(lg, gates, keep=None):
    """Drop pending decisions that were terminated or deleted on the web page. One that was decided there stays until the scribe's next command has
    recorded that (workitem.catch_up). Entries younger than PRUNE_AFTER and the item being written are left alone."""
    for i, it in left_waiting(lg, [i for i in long_pending(gates) if i != str(keep)]).items():
        if it is None:
            del gates["pending"][i]
            print("Local decision state: #%s is not in the space any more (it was deleted on the web), and what it froze is released." % i)
        elif it["state"] in system_states(lg.spec, lg.space_type("decision"), "decision") and it["state"] != lg.state("decision", "decided"):
            del gates["pending"][i]
            print("Local decision state: #%s does not wait to be decided in the space any more (it was terminated or archived), and what it froze is released." % i)


def prune_returned(lg, gates):
    """Drop the holds of project tasks that are over (archived, or terminated on the web page): no signature of
    theirs is waited for any more, nor of one deleted on the web page. One read per hold older than PRUNE_AFTER; a hold
    whose task the ledger does not answer for stays."""
    old = now_at() - PRUNE_AFTER
    for i, e in list(gates["returned"].items()):
        if (parse_stamp(e.get("returned_at")) or now_at()) >= old:
            continue
        try:
            t = lg.item(e.get("task"))
            over = t is not None and finished(lg, t.get("state"), t.get("type"))
        except LedgerError as err:
            if deleted(err):
                del gates["returned"][i]
                print("Local decision state: the project task #%s is not in the space any more, and what #%s, which was sent back at sign-off, froze is released." % (e.get("task"), i))
            continue
        if over:
            del gates["returned"][i]
            print("Local decision state: the project task #%s is “%s”, and what #%s, which was sent back at sign-off, froze is released." % (e.get("task"), t.get("state"), i))


def release(lg, ends, why):
    """End the holds of the decisions the researcher took back for which ends(entry) is true."""
    if lg.mode != "apply" or not any(ends(e) for e in load_gates(lg.root)["returned"].values()):
        return

    def change(gates):
        for old in [i for i, e in gates["returned"].items() if ends(e)]:
            del gates["returned"][old]
            print("What #%s had on hold is free: %s." % (old, why))
    save_gates(lg, change)


def save_gates(lg, change, keep=None):
    """Apply change(gates) to the local decision state and write it: only with --apply, which only the
    scribe can run."""
    if lg.mode != "apply":
        return None
    gates = load_gates(lg.root)
    prune_pending(lg, gates, keep)                     # first: what was decided on the web page came before this write
    prune_returned(lg, gates)
    change(gates)
    gates["updated_at"] = now()
    path = gates_path(lg.root)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    save_json(path, gates)
    tasks_after(lg)                                    # 1.1.12: the Feishu tasks of what waits for the researcher follow it
    return gates


def hold(lg, item_id, kinds, registered_at=None, rolled_back_at=None):
    """Put a decision from the decision queue into the local decision state (or refresh it), keeping the
    registration time it already has, and that it was rolled back to To decide."""
    def change(gates):
        old = gates["pending"].get(str(item_id)) or {}
        gates["pending"][str(item_id)] = pending_entry(item_id, kinds, old.get("registered_at") or registered_at or now(),
                                                       old.get("rolled_back_at") or rolled_back_at)
    return save_gates(lg, change, keep=item_id)


def status_of(lg, it):
    """The Decision status of a decision, by its identifier: proposed, accepted, superseded or deprecated. The scripts write it, with what
    they write anyway: a registration, a confirmation of Decide, a roll-back to it, what takes the place of another, and the researcher
    dropping it. It is written before the step is confirmed, so whatever asks whether a decision counts looks at its state as well. One with
    nothing there was not registered by the scripts: nobody is known to have accepted it."""
    held = lg.text_of(it, "decision_status")
    return next((status for status, name in lg.contract.options("decision_status").items() if name == held), "proposed")


def finished(lg, state, wid):
    """Is this the state of a work item no session answers for any more: archived, or terminated on the web page?"""
    archived = (lg.states.get(wid, {}).get("archived") or {}).get("name")
    return bool(state) and state in system_states(lg.spec, lg.space_type(wid), wid) + [archived]


def work_item_type(lg, draft):
    if draft.pid == "request":
        return "cross_request" if draft.rel == "cross" else "same_seq"
    if draft.pid == "decision":
        return "decision"
    if draft.pid == "brief":
        raise LedgerError("Nothing was written: a quick decision is no work item and is not registered. Its author uploads it with %sdocs.py brief %s" % (
            RUN, os.path.relpath(draft.path, lg.root)))
    raise LedgerError("%s is an answer and makes no new work item; use reply" % orgspec.NAMES.term("pkg", draft.pid))


# ------------------------------------------------------------ node flows
def typed_item(lg, item_id, wid_hint=None):
    it = lg.item(item_id)
    wid = (it and it.get("type")) or wid_hint
    if not wid:
        raise LedgerError("The type of #%s cannot be read; name it with --type" % item_id)
    return it, wid


# ------------------------------------------------- documents of new work items
# From 1.1.0 the document comes first and the work item second: the author runs `docs.py upload`, which creates
# the document and keeps a receipt (.solo-lab/packages/sent/upload-<draft file>.json); the scribe's `workitem.py register`
# reads the draft's data file and that receipt and creates the work item with the link in its main document field; the
# author's `docs.py relink` writes the item's ID into the document. What the two scripts share is here.
def with_status_sections(body):
    """Main documents end with Status block and then Activity log; add whichever the draft lacks."""
    has_status = re.search(r"^## %s\s*$" % re.escape(orgspec.STATUS), body, re.M)
    has_log = re.search(r"^## %s\s*$" % re.escape(orgspec.LOG), body, re.M)
    if has_status and has_log:
        return body
    parts = ["### " + orgspec.text("section." + part) for part in ("now", "recent", "risks")]
    status, log = "\n\n".join(["## " + orgspec.STATUS] + parts) + "\n", "\n## %s\n" % orgspec.LOG
    if has_log:
        return body[:has_log.start()] + status + "\n" + body[has_log.start():]
    if has_status:
        return body.rstrip("\n") + "\n" + log
    return body + "\n" + status + log


def doc_from_link(lg, link, given=False):
    """/wiki/ link of a document known by a /wiki/ or /docx/ link or a document_id.
    given=True checks a link typed with --doc before using it."""
    link = (link or "").strip()
    if given and not re.match(r"https?://[^/\s]+/(?:wiki|docx)/[A-Za-z0-9]{6,}$", link):
        raise LedgerError("--doc takes the /wiki/ or /docx/ link of a document, or new: %s" % link)
    if "/wiki/" in link:
        return link
    return lg.doc_link(link if link.startswith("http") else None, None if link.startswith("http") else link)


def given_document(lg, url, where, parent, title, own=None):
    """Stop unless the document named with --doc is the one this command would have made (1.1.6): under the node
    the command creates it under, titled as the command titles it, and in no receipt yet. --doc is for the
    document a run made without getting its link back; without the check any session could name a signed main
    document or a frozen field's document and replace its text in place."""
    m = re.search(r"/(?:wiki|docx)/([A-Za-z0-9]+)", url or "")
    try:
        data = lg.lark("wiki", "+node-get", "--node-token", m.group(1)) if m else None
    except LedgerError as e:
        raise LedgerError("The document given with --doc cannot be read, %s: %s" % (url, str(e).splitlines()[-1]))
    if data is None:                                   # offline: nothing is read and nothing written
        return
    wrong = []
    if parent and _find(data, ("parent_node_token",)) != parent:
        wrong.append("it is not under %s" % where)
    is_titled = (_find(data, ("title",)) or "").strip()
    if title and is_titled != title:
        wrong.append("its title is “%s”, and the document this command makes is called “%s”" % (is_titled, title))
    held = receipt_holding(lg, url, own)
    if held:
        wrong.append("the receipt %s has it already" % held)
    if wrong:
        raise LedgerError("The document given with --doc cannot be taken over: %s. --doc is only for the one that the last run made without getting its link; if you are sure that none was made, make it again with --doc new" % "; ".join(wrong))


def main_document(lg, rec, doc, where, create, remember, expect=None):
    """The /wiki/ link of the draft's document: given with --doc, kept in the receipt, or created now.

    create() makes the document and calls remember(docx=...) as soon as it exists;
    remember(**kw) updates the receipt. When docs +create timed out or answered
    without a link, the receipt keeps doc_unknown and the next run stops until --doc
    says what to do: --doc <link> takes over the document found on the web, --doc new
    creates another one. expect is (parent node, title, this command's receipt file): a document named with
    --doc is held against them (given_document).
    """
    if doc and doc.strip().lower() != "new":
        url = doc_from_link(lg, doc, given=True)
        if expect:
            given_document(lg, url, where, *expect)
        remember(doc=url, doc_unknown=False)
        return url
    if rec.get("doc"):
        return rec["doc"]
    if rec.get("docx"):
        url = doc_from_link(lg, rec["docx"])
        remember(doc=url)
        return url
    if rec.get("doc_unknown") and (doc or "").strip().lower() != "new":
        raise LedgerError("It is not certain whether the last run made the document; it may be there already, under %s. First look on the web: if it is there, run this again with --doc <document link>; if you are sure that it is not, with --doc new" % where)
    try:
        url = create()
    except WriteMaybeDone:
        remember(doc_unknown=True)
        lg.look, lg.reread = (lg.unsure[-1], ["--doc", "new"], ["--doc", "<link>"]), None
        raise
    remember(doc=url, doc_unknown=False)
    return url


# Said where a command refuses to change the project task of a registered request or decision.
OTHER_TASK = ("If the work item belongs to another project task, the researcher terminates it on the web page, which todo.py add --for <ID> asks for, and its "
              "author uploads a new draft with the right source_task, for the scribe to register")


def task_home(lg, task_id, key, what):
    """One of the nodes of a project task. Only its registration receipt has the links of those. A task that is archived has them
    still: they moved with it. what: the document that goes there, as the error names it."""
    link = (receipt_of(lg, task_id).get("nodes") or {}).get(key)
    if not link:
        raise LedgerError("Nothing was written. %s goes under “%s” of project task #%s, and no registration receipt in this project "
                          "has a link of that. Check the ID: it has to be a project task that was registered here. When it is right, run "
                          "%sdocs.py pull %s --apply, which looks for the node, then this command again" % (
                              what, lg.spec.term("task_node", key), task_id, RUN, task_id))
    return lg.node_of(link)


def package_home(lg, d):
    """The node that the main document of a new work item goes under, or a quick decision. A project task's is at the top of the
    knowledge space; the others go into the project task they name (source_task), under the one of its nodes that docs_tree.task_placement
    says."""
    if d.kind:
        n = lg.nodes.get(d.kind)
        if not n or not n.get("node_token"):
            raise LedgerError("ids.json has no knowledge base node %s; first run ensure-node %s" % (d.kind, d.kind))
        return n["node_token"]
    named = receipt_of(lg, d.task_ref)
    if named.get("type") not in (None, lg.contract.main_line()):
        raise LedgerError("Nothing was written. source_task: #%s is a %s, no project task. The project task it belongs to is #%s: write that one there, and #%s in "
                          "raised_by when this comes out of it" % (d.task_ref, lg.spec.term("wi", named["type"]), named["data"]["source_task"], d.task_ref))
    key = lg.spec.task_node("brief") if d.pid == "brief" else lg.spec.task_node("package", d.pid)
    return task_home(lg, d.task_ref, key, "source_task: this document")


def field_home(lg, item_id, it, wid, f):
    """(the node that the documents of a link field go under, what to call it): one of the nodes of a project task when
    docs_tree.task_placement has a row for the field (f, as Ledger.field gives it), the item's main document otherwise. The node is
    None when the main document is not in the knowledge space."""
    key = lg.spec.task_node("field", f["slot"]) if wid == lg.contract.main_line() else None
    if not key:
        return lg.node_of(lg.doc_url(item_id, it)), "the main document of #%s" % item_id
    return (task_home(lg, item_id, key, "The document of “%s”" % f["name"]),
            "“%s” of project task #%s" % (lg.spec.term("task_node", key), item_id))


def wiki_space(lg):
    """The space_id of the project's knowledge space; offline a stand-in when there is none."""
    space_id = (lg.ids.get("wiki") or {}).get("space_id")
    if not space_id and lg.mode != "offline":
        raise LedgerError("ids.json has no space_id of a knowledge space; first make the knowledge space, then run space.py feishu --live --apply")
    return space_id or "<space_id>"


def child_nodes(lg, space_id, parent):
    """What the knowledge space lists directly under a node, at its top when parent is None; [] offline, where nothing is looked up."""
    cache = getattr(lg, "_node_listing_cache", None)
    if cache is not None and (space_id, parent) in cache:
        return cache[(space_id, parent)]
    data = lg.lark("wiki", "+node-list", "--space-id", space_id, "--page-all", *(["--parent-node-token", parent] if parent else []))
    if data is None:
        return []
    nodes = (data.get("data") or {}).get("nodes") if isinstance(data, dict) and isinstance(data.get("data"), dict) else None
    if not isinstance(nodes, list):
        raise LedgerError("The output of wiki +node-list is not understood, so nothing tells whether this node is there already: %s" % json.dumps(data, ensure_ascii=False)[:300])
    nodes = [n for n in nodes if isinstance(n, dict) and n.get("node_token")]
    if cache is not None:
        cache[(space_id, parent)] = nodes
    return nodes


def existing_node(lg, space_id, parent, key, title):
    """(node_token, title) of a node already in the space for this key of ids.json: directly under parent, titled with
    the node's name. None when there is none."""
    hits = [n for n in child_nodes(lg, space_id, parent) if (n.get("title") or "").split(":")[0].strip() == title]
    if len(hits) > 1:
        raise LedgerError("The knowledge space has %d nodes “%s” already (%s); say which one to use in wiki.nodes.%s of .solo-lab/feishu/ids.json" % (
            len(hits), title, ", ".join(n["node_token"] for n in hits), key))
    return (hits[0]["node_token"], hits[0].get("title")) if hits else None


def create_node(lg, space_id, parent, title):
    """Make a node, an empty document, in the knowledge space; what lark-cli answers."""
    return lg.lark("wiki", "+node-create", "--space-id", space_id, "--obj-type", "docx", "--node-type", "origin", "--title", title,
                   *(["--parent-node-token", parent] if parent else []), write=["the node “%s”" % title])


# From 1.3.0 a project task has seven nodes under its main document, which its documents go into (docs_tree.task_placement).
# Their links stand in its registration receipt, not in ids.json.
def nodes_there(lg, url):
    """{identifier: link} of those of the seven that are under the main document of a project task (url). They are told by their
    whole title; of two with the same one the first counts."""
    listed = {n.get("title"): n["node_token"] for n in reversed(child_nodes(lg, wiki_space(lg), lg.node_of(url)))}
    titles = {key: lg.spec.term("task_node", key) for key in lg.spec.rules["docs_tree"]["task_nodes"]}
    return {key: lg.wiki_url(listed[title], url) for key, title in titles.items() if title in listed}


def task_nodes(lg, url, then):
    """nodes_there, with those that are missing made. then: what the command writes after them (announce). Nothing here records
    how far a run came that stopped: the next one finds what it made by the titles."""
    nodes, space_id, parent = nodes_there(lg, url), wiki_space(lg), lg.node_of(url)
    missing = {key: lg.spec.term("task_node", key) for key in lg.spec.rules["docs_tree"]["task_nodes"] if key not in nodes}
    lg.announce(*("the node “%s”" % title for title in missing.values()), *then)
    for key, title in missing.items():
        out = create_node(lg, space_id, parent, title)
        if out is None:                                # nothing is written
            continue
        token = _find(out, ("node_token",))
        if not token:
            lg.doubt(["the node “%s”" % title])
            raise WriteMaybeDone("The node “%s” may have been made: the answer has no node_token: %s" % (title, json.dumps(out, ensure_ascii=False)[:300]))
        nodes[key] = lg.wiki_url(token, url)
    return nodes


def find_file(lg, name):
    """The file an @name of --set points at: looked for under the current directory, then the project."""
    for base in dict.fromkeys((os.getcwd(), lg.root)):
        full = name if os.path.isabs(name) else os.path.join(base, name)
        if os.path.isfile(full):
            return full
    return None


def read_text_file(lg, full):
    try:
        with open(full, encoding="utf-8") as f:
            return f.read()
    except UnicodeDecodeError:
        raise LedgerError("The file %s is not UTF-8 text; turn it into UTF-8, then upload it" % os.path.relpath(full, lg.root))


def delivered(lg, parent_id):
    """The version of the delivery that a request has, by its SoloLab data; 0 when it has none."""
    return (receipt_of(lg, parent_id).get("script") or {}).get("delivered") or 0


def last_delivery(lg, parent_id):
    """The number of the last version of a delivery that was uploaded for a request, taken by the scribe or not; 0 when none
    was. Each is a document of its own, so none gets the number of another, also when the receipts of the earlier ones are gone."""
    return max([r.get("version") or 1 for r in receipts(lg, "reply-%s-" % parent_id) if str(r.get("parent")) == str(parent_id)] + [delivered(lg, parent_id)])


def same_delivery(d, rec):
    """Is a delivery what its author uploaded last? rec is its receipt."""
    return rec.get("data") == d.data and rec.get("sha256") == text_digest("", d.text)


def answered(lg, item_id):
    """The registration receipt of the request that a delivery answers: what the delivery says was decided goes into the
    request's SoloLab data."""
    rec = receipt_of(lg, item_id)
    if not rec:
        raise LedgerError("Nothing was written: there is no registration receipt of #%s in this project, so nothing here has its %s to keep what was decided. "
                          "Check the ID. Registered here, and the receipt is gone: run %sdocs.py pull %s --apply first" % (
                              item_id, lg.spec.field_name("script_data"), RUN, item_id))
    return rec


GIVEN_FLAGS = {"eval_set_version": "--eval-set-version <version>", "approves": "--approves <file>", "cost_cap_usd": "--cost-cap-usd <number>",
               "input_output": "--input-output '<what goes in, what comes out>'", "how_it_runs": "--how-it-runs '<how it is run>'", "passing": "--passing '<what counts as passing>'",
               "acceptance": "--acceptance <ID, or why none is needed>", "environment": "--environment <ID, or why none is needed>"}


def given_keys(lg, slot, it):
    """What docs.py attach is to be given with the document of a link field, beside its file; [] for most fields. A
    spending cap is asked for in the flow General alone: in the other two it is the total budget of the task. So is what the
    teams need that start together once the plan is there (late_keys)."""
    general = bool(it) and it.get("flow") == lg.spec.term("flow", "general")
    return [key for key in GIVEN_FLAGS if key in lg.spec.data_table()["given"].get(slot, ()) and (general or key not in ["cost_cap_usd", *late_keys(lg)])]


def late_keys(lg):
    """What a document may go up without, and Plan is not done without (1.3.0, the researcher 12-26): the three things a code spec
    says so that the teams can start together, and the request to each team that prepares something while it is built."""
    relay = lg.contract.flow["relay"]
    return [*relay["agreed"], *relay["beside"]]


def flag_of(key):
    return "--" + key.replace("_", "-")


def requested(lg, task, key, item_id):
    """(the request, None), or (None, what is wrong with it): the request that a plan names for what a team prepares while the task is
    built has to be a cross-team request to that team, on this task, and still stand."""
    team = lg.spec.term("seq", lg.contract.flow["relay"]["beside"][key])
    try:
        it, wid = typed_item(lg, item_id)
    except LedgerError as e:
        return None, "#%s cannot be read: %s" % (item_id, one_line(str(e))[:pool.ERROR_SHOWN])
    if wid != "cross_request" or lg.text_of(it, "to_sequence") != team or (lg.text_of(it, "task_ref") or "").strip().lstrip("#") != str(task):
        return None, "#%s is no %s to %s on this task" % (item_id, lg.spec.term("wi", "cross_request"), team)
    if it["state"] in system_states(lg.spec, lg.space_type(wid), wid):
        return None, "#%s was terminated" % item_id
    return it, None


def start_lacks(lg, task, held):
    """What Plan of a general task still lacks before the teams can start together, a line each: held is its SoloLab data. A task without a
    code spec has nothing that they could go by together, and names a request only when it has one."""
    relay, spec, lines, no_spec = lg.contract.flow["relay"], lg.spec, [], "spec" in (held.get("skips") or {})
    missing = [key for key in relay["agreed"] if not held.get(key)]
    if missing and not no_spec:
        lines.append("The %s does not say: %s. The one who wrote it puts its next version up with %s, and the scribe writes that into the field" % (
            spec.field_name(relay["spec"]).lower(), ", ".join("“%s”" % spec.term("data", key) for key in missing), ", ".join(map(flag_of, missing))))
    for key, team in relay["beside"].items():
        value, name = held.get(key), "“%s” (%s)" % (spec.term("data", key), spec.term("seq", team))
        if value is None and not no_spec:
            lines.append("%s: the plan names no request. Send %s one on this task, then put the plan up with %s <its ID>, or with one sentence on why none is needed" % (
                name, spec.term("seq", team), flag_of(key)))
        elif isinstance(value, int):
            wrong = requested(lg, task, key, value)[1]
            lines += ["%s: %s. Put the plan up with %s and the right ID" % (name, wrong, flag_of(key))] if wrong else []
    return lines


def awaited(lg, task, held):
    """What Review of a general task still waits for, a line each: the requests of the plan that are not delivered yet."""
    lines = []
    for key, team in lg.contract.flow["relay"]["beside"].items():
        if isinstance(held.get(key), int):
            it, wrong = requested(lg, task, key, held[key])
            name = "“%s” (%s)" % (lg.spec.term("data", key), lg.spec.term("seq", team))
            if wrong:
                lines.append("%s: %s. The author of the plan puts it up with %s and another ID, or one sentence on why none is needed" % (name, wrong, flag_of(key)))
            elif it["state"] not in [lg.state("cross_request", slot) for slot in ("verifying", "accepted", "archived")]:
                lines.append("%s: #%s is at “%s” and not delivered yet" % (name, held[key], it["state"]))
    return lines


def attach_command(lg, item_id, it, ref, file="<file>"):
    return " ".join(["%sdocs.py attach %s %s %s" % (RUN, item_id, ref, file)] + [GIVEN_FLAGS[key] for key in given_keys(lg, ref, it)] + ["--apply"])


def attach_receipt(lg, item_id, label, path, text, given=None):
    """(path, receipt) of the upload of a local file for one of an item's link fields: one receipt per file
    and content (.solo-lab/packages/sent/attach-<ID>-<field>-<file>-<hash>.json), what was given with the file being content
    too. A rerun with the same content finds the document it made; a changed file has no receipt yet and becomes a new
    document with a new link."""
    digest = hashlib.sha256((text + (json.dumps(given, sort_keys=True) if given else "")).encode("utf-8")).hexdigest()[:8]
    target = receipt_file(lg, ["attach-%s-%s-%s-%s" % (item_id, safe_name(label), safe_name(path), digest)], path)
    rec = load_json(target, {}) if os.path.exists(target) else {}
    return target, rec if isinstance(rec, dict) else {}


# ------------------------------------------------------------- researcher to-do (1.1.6)
# Something the researcher is to do by hand and that takes no decision. It is a work item of the space's built-in
# issue type, which is a state flow: two states that matter, no node, no form, no hand-over, so nothing for the
# scribe to hold a step against, and todo.py writes it for the session that asks. Each one is paired with a
# Feishu task assigned to the researcher: the task is where he sees what waits for him and ticks it off, the
# work item is what the ledger keeps. The work item's Feishu task field holds the task's link, the task carries the
# work item's ID (todo_mark), each written once when they are made. He does not touch the work item: its state
# follows what he says to the entry, what the session that asked finds done, or the task he ticked (todo.py sync).
TODO = "todo"
TASK_GUID = re.compile(r"[?&]guid=([0-9A-Fa-f-]{8,})")


def todo_missing(lg):
    """What this project still lacks to write a researcher to-do, in words; None when it can."""
    cn = lg.spec.term("wi", TODO)
    rebind = "run space.py feishu --target <project directory> --live, check it, then add --apply"
    if TODO not in lg.types:
        return "the space has no type “%s” yet: turn on the built-in defect type in the work item management of the space, give it the four fields %s, then %s" % (
            cn, ", ".join(lg.contract.name("fields", f, TODO) for f in lg.contract.slots(TODO, "fields")), rebind)
    lacking = [lg.contract.name("fields", f, TODO) for f in lg.contract.slots(TODO, "fields") if f not in (lg.field_keys.get(TODO) or {})]
    if lacking or sorted(lg.states.get(TODO) or {}) != sorted(lg.contract.slots(TODO, "states")):
        return "the binding of “%s” is not complete (%s): %s" % (cn, "fields missing: " + ", ".join(lacking) if lacking else "the states do not match", rebind)
    if not (lg.nodes.get(TODO) or {}).get("node_token"):
        return "the knowledge base has no node “%s” yet: ask the scribe to run %sdocs.py ensure-node %s --apply" % (lg.spec.term("node", TODO), RUN, TODO)
    lark = lg.ids.get("lark") or {}
    if not (lark.get("todo_tasklist") or {}).get("guid") or not lark.get("researcher_open_id"):
        return ".solo-lab/feishu/ids.json has no Feishu task list or no open_id of the researcher yet: %s" % rebind
    return None


def todo_mark(lg, item_id):
    """What the Feishu task of a researcher to-do carries (its extra, and its idempotency token): the space and the item."""
    return "solo-lab:%s:%s" % (lg.key, item_id)


def todo_resolved(lg, it):
    """Is a researcher to-do resolved? In its resolved state, or in a state on the way there (the built-in flow goes
    Resolved, then Closed; one left at Resolved, by hand or by a run that stopped, counts)."""
    sf = lg.contract.state_flow(TODO)
    return it.get("state_key") in [sf["states"]["resolved"]] + list(sf.get("resolve_via") or [])


def todo_move(lg, item_id, resolve=True):
    """Take a researcher to-do to its resolved state, or back to waiting, along the transitions the space's flow has.
    Resolving passes through the contract's resolve_via: the space writes completion date only in the last state.
    Returns the item read back, None offline."""
    sf = lg.contract.state_flow(TODO)
    it = lg.item(item_id)
    if it is None:                                     # offline: the commands only
        lg.meegle("workflow", "transition-state", "--work-item-id", str(item_id), "--transition-id", "<transition ID>", write=True)
        return None
    if resolve:
        path = list(sf.get("resolve_via") or []) + [sf["states"]["resolved"]]
        path = path[path.index(it["state_key"]) + 1:] if it["state_key"] in path else path
    else:
        path = [sf["reopen_to"]] if todo_resolved(lg, it) else []
    for step in path:
        got = lg.meegle("workflow", "list-state-transitions", "--work-item-id", str(item_id), "--work-item-type", lg.api(TODO),
                        "--user-key", lg.me())
        ways = {t.get("state_key"): t.get("id") for t in (got or {}).get("transition") or [] if isinstance(t, dict)}
        if step not in ways:
            raise LedgerError("#%s cannot go to the state %s (from here it can go to: %s). “%s” uses the states and transitions that come with the space; do not delete or change them, and if they were changed, put them back in the configuration of the space" % (
                item_id, step, ", ".join(str(k) for k in ways) or "none", lg.spec.term("wi", TODO)))
        lg.meegle("workflow", "transition-state", "--work-item-id", str(item_id), "--transition-id", str(ways[step]), write=True)
    after = lg.item(item_id) if lg.mode == "apply" else it
    # read back: a run that resolves ends in the resolved state itself (one that stops on the way is an error
    # here, though whoever reads the item later takes it for resolved); one that reopens ends in none of them
    reached = after.get("state_key") == sf["states"]["resolved"] if resolve else not todo_resolved(lg, after)
    if lg.mode == "apply" and not reached:
        raise LedgerError("#%s was moved, and its state reads “%s”, not %s" % (item_id, after.get("state"), sf["states"]["resolved"] if resolve else sf["reopen_to"]))
    return after


def todo_create(lg, title, doc, sender, source=None):
    """Create a researcher to-do with its three fields, the researcher in its roles; return its ID. sender is the option its
    sender field takes (1.2.0): a sequence's name, or Researcher."""
    tid, _ = space.flow_of(lg.snap, lg.bound_type(TODO)["type_key"])
    fields = [{"field_key": "name", "field_value": title}] + ([{"field_key": "template", "field_value": str(tid)}] if tid else [])
    fields += [lg.entry(TODO, "sender", sender), lg.entry(TODO, "main_doc", doc)]
    if source:
        fields.append(lg.entry(TODO, "source_item", str(source)))
    owners = lg.role_owners(TODO)
    if owners:
        fields.append(owners)
    out = lg.meegle("workitem", "create", "--work-item-type", lg.api(TODO), "--fields", json.dumps(fields, ensure_ascii=False), write=True)
    if out is None:
        return "<ID of the new work item>"
    item_id = _find(out, ("work_item_id",))
    if item_id in (None, ""):
        raise WriteMaybeDone("The researcher to-do is made, but the output has no work item ID: %s" % json.dumps(out, ensure_ascii=False)[:300])
    return str(item_id)


def todo_rows(lg):
    """The researcher to-dos of the space that still wait, as [{id, name, state, by, doc, source, task}]; by is its sender, a
    sequence's name or Researcher."""
    keys = lg.field_keys.get(TODO) or {}
    states = {s.get("name"): s.get("id") for s in lg.space_type(TODO).get("states") or []}
    sf = lg.contract.state_flow(TODO)
    done = [sf["states"]["resolved"]] + list(sf.get("resolve_via") or [])
    cond = "`work_item_status` NOT IN ('%s')" % lg.state(TODO, "resolved")
    rows = query_all(lg, _select(lg, TODO, cond, [keys[f] for f in ("sender", "main_doc", "source_item", "task_link") if f in keys]))
    out = [{"id": str(r.get("work_item_id")), "name": r.get("name"), "state": r.get("work_item_status"),
            "resolved": states.get(r.get("work_item_status"), r.get("work_item_status")) in done,
            "by": r.get(keys.get("sender")), "doc": r.get(keys.get("main_doc")), "source": r.get(keys.get("source_item")),
            "task": r.get(keys.get("task_link"))} for r in rows]
    return [r for r in out if not r["resolved"]]


def todo_documents(lg):
    """[(ID, the link of its background document)] of every researcher to-do of the space, resolved ones too."""
    key = lg.field(TODO, "main_doc")["field_key"]
    return [(str(r.get("work_item_id")), r.get(key)) for r in query_all(lg, _select(lg, TODO, "`%s` IS NOT NULL" % key, [key]))]


def task_guid(link):
    """The guid of a Feishu task, from its applink (…/client/todo/detail?guid=…) or as it is."""
    m = TASK_GUID.search(link or "")
    return m.group(1) if m else ((link or "").strip() if re.fullmatch(r"[0-9A-Fa-f-]{8,}", (link or "").strip()) else None)


def task_create(lg, mark, summary, description, link=None, link_title=None):
    """A Feishu task assigned to the researcher, in the project's tasklist: (guid, link, is it ticked). mark is its extra and its
    idempotency token (todo_mark for a researcher to-do and a decision, brief_mark for a quick decision): a run that never got the
    answer makes no second task, and gets the first one as it is by now. link, titled link_title, is where the task leads back to."""
    lark = lg.ids.get("lark") or {}
    body = {"summary": summary[:300], "description": description, "members": [{"id": lark.get("researcher_open_id"), "role": "assignee"}],
            "tasklists": [{"tasklist_guid": tasklist_guid(lg)}], "client_token": task_token(mark), "extra": mark}
    if link:
        body["origin"] = {"platform_i18n_name": {"zh_cn": "Solo-Lab", "en_us": "Solo-Lab"}, "href": {"url": link, "title": link_title or link}}
    out = lg.lark("task", "tasks", "create", "--data", json.dumps(body, ensure_ascii=False), write=True)
    if out is None:
        return "<guid of the Feishu task>", "<link of the Feishu task>", False
    task = ((out.get("data") or {}).get("task") or {}) if isinstance(out, dict) else {}
    if not task.get("guid"):
        raise WriteMaybeDone("The Feishu task is made, but the output has no guid: %s; run the same command again: the idempotency key keeps it from making a second one" % json.dumps(out, ensure_ascii=False)[:300])
    return task["guid"], task.get("url") or "https://applink.feishu.cn/client/todo/detail?guid=%s" % task["guid"], bool(task_done_at(task))


def task_of(lg, guid):
    """A Feishu task read by its guid: {guid, summary, completed_at, extra, …}; {} offline."""
    out = lg.lark("task", "tasks", "get", "--task-guid", guid)
    return ((out.get("data") or {}).get("task") or {}) if isinstance(out, dict) else {}


def task_done_at(task):
    """When a Feishu task was completed, as an ISO time; None while it is open."""
    ms = str((task or {}).get("completed_at") or "0")
    if not ms.isdigit() or int(ms) == 0:
        return None
    return datetime.datetime.fromtimestamp(int(ms) / 1000).astimezone().isoformat(timespec="seconds")


def task_set(lg, guid, done):
    """Tick a Feishu task, or open it again; either twice is no error."""
    lg.lark("task", "+complete" if done else "+reopen", "--task-id", guid, write=True)


def tasks_ticked(lg):
    """{guid: completed-at ISO} of the tasks in the project's tasklist that are completed; {} offline."""
    guid = ((lg.ids.get("lark") or {}).get("todo_tasklist") or {}).get("guid")
    if not guid:
        return {}
    out = lg.lark("task", "tasklists", "tasks", "--tasklist-guid", guid, "--completed", "--page-all", "--page-limit", "0")
    items = ((out.get("data") or {}).get("items") or []) if isinstance(out, dict) else []
    return {t["guid"]: task_done_at(t) for t in items if isinstance(t, dict) and t.get("guid") and task_done_at(t)}


def task_token(mark):
    """The idempotency token of a task: its mark, or a digest of it when the mark (a quick decision's file name) is longer
    than the 100 bytes a token takes."""
    return mark if len(mark.encode("utf-8")) <= 100 else "solo-lab:" + hashlib.sha1(mark.encode("utf-8")).hexdigest()


def task_update(lg, guid, summary, description):
    lg.lark("task", "tasks", "patch", "--task-guid", guid, "--data", json.dumps(
        {"task": {"summary": summary[:300], "description": description}, "update_fields": ["summary", "description"]}, ensure_ascii=False), write=True)


def task_why(e):
    """What a reminder of the Feishu tasks says went wrong: for an answer that did not come, a fixed reason, not the
    advice Ledger.run gives with it (check the web page, maybe run the command again: the next --apply checks)."""
    if getattr(e, "unsent", False):
        return str(e)
    if isinstance(e, WriteMaybeDone):
        return "Feishu did not answer, and it may be written already"
    return (str(e).strip().splitlines() or [type(e).__name__])[-1]


def task_gone(e):
    """Does this LedgerError say Feishu no longer has the task (the researcher deleted it)? Only what lark-cli answered
    is read (the lines after the command line, which carries the title); a call that got no answer or failed for
    another reason says something else, and is tried again."""
    if isinstance(e, WriteMaybeDone):
        return False
    answer = str(e).split("\n", 1)[1] if "\n" in str(e) else ""
    return "1470404" in answer or bool(re.search(r"task\W*(?:is\s+)?(?:not found|deleted)", answer, re.I))


# --------------------------------------- what waits for the researcher, as Feishu tasks (1.1.12)
# Problem 58: outside Claude the researcher could not see what waited for him. Every decision of the queue that
# waits for him (each one in the local decision state's pending) and every quick decision not decided has a
# Feishu task in the project's tasklist, next to the researcher to-do: the scripts make it, tick it once it is decided, open
# it again when it waits again. Ticking it is no decision ("the task is only a reminder", the researcher, 12-08): nothing reads that
# tick, and the entry still asks him. What a task is recorded under: feishu_task, feishu_task_link, feishu_task_title
# and feishu_task_closed in the decision's registration receipt or the quick decision's receipt (the registration receipt's
# task is its project task already).


def tasklist_guid(lg):
    """The guid of the project's tasklist, named once as binding names one (“<name of the space>: waiting for the researcher”) when
    ids.json has no name for it (a guid written in by hand): the list holds what waits for the researcher, his to-dos
    among it. The name goes into ids.json. A rename is tried once a run; one that fails is said, and tried again by the
    next run that makes a task."""
    tl = (lg.ids.get("lark") or {}).get("todo_tasklist") or {}
    guid, space = tl.get("guid"), (lg.ids.get("meegle") or {}).get("space_name")
    want = orgspec.text("task.tasklist", space=space) if space and not tl.get("name") else None
    if guid and want and lg.mode == "apply" and not getattr(lg, "renamed_tasklist", False):
        lg.renamed_tasklist = True
        try:
            lg.lark("task", "tasklists", "patch", "--tasklist-guid", guid, "--data",
                    json.dumps({"tasklist": {"name": want}, "update_fields": ["name"]}, ensure_ascii=False), write=True)
        except LedgerError as e:
            print("Reminder: the Feishu task list was not renamed to “%s” (%s); the next Feishu task that is made tries again." % (want, task_why(e)))
            if isinstance(e, WriteMaybeDone):              # no answer: the task would wait as long, and the round ends
                stop = WriteMaybeDone("renaming the tasklist got no answer, and nothing was made this time")
                stop.unsent = True
                raise stop
        else:
            def put():
                path = os.path.join(lg.root, project_paths.HOME, "feishu", "ids.json")
                ids = load_json(path, {}) or {}
                ids.setdefault("lark", {}).setdefault("todo_tasklist", {})["name"] = want
                save_json(path, ids)
            outside_lock(lg, put)
            lg.ids.setdefault("lark", {}).setdefault("todo_tasklist", {})["name"] = want
            print("The Feishu task list is now called “%s”: the decisions and quick decisions that wait for the researcher go into it too." % want)
    return guid


def outside_lock(lg, write):
    """Run a local write: under the write lock when the Feishu tasks are brought in line after the command let it go
    (finish_tasks), as it is otherwise (the command holds it, or a test calls the function directly)."""
    if getattr(lg, "tasks_due", None) is None:
        return write()
    with write_lock(lg.root):
        return write()


def brief_mark(lg, rec):
    """What the Feishu task of a quick decision carries: the space and its receipt's file name."""
    return "solo-lab:%s:brief:%s" % (lg.key, os.path.basename(rec.get("_file") or ""))


def decision_receipts(lg):
    """The registration receipts in .solo-lab/packages/sent/ that carry a Feishu task of a decision, each with _file."""
    d, out = sent_dir(lg), []
    for name in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if name.endswith(".json") and not name.startswith(OTHER_RECEIPTS):
            rec = load_json(os.path.join(d, name), {})
            if isinstance(rec, dict) and rec.get("feishu_task") and rec.get("work_item_id"):
                rec["_file"] = ".solo-lab/packages/sent/%s" % name
                out.append(rec)
    return out


def decision_task_text(lg, item_id, entry, rec):
    """(title, description, link) of a waiting decision's Feishu task, from its entry in the local decision state."""
    link, nothing = lg.item_url("decision", item_id), orgspec.text("nothing")
    says = {key: entry.get(key) or rec.get(key) or nothing for key in ("urgency", "due", "executor")}
    return (orgspec.text("task.decision", title=entry.get("title") or rec.get("title") or "#%s" % item_id),
            orgspec.text("task.decision_says", doc=rec.get("doc") or nothing, item=link or "#%s" % item_id,
                         researcher_action=(rec.get("data") or {}).get("researcher_action") or nothing, **says), link)


def brief_task_text(rec):
    return (orgspec.text("task.brief", title=rec.get("heading") or os.path.basename(rec["_file"])),
            orgspec.text("task.brief_says", author=rec.get("by") or orgspec.text("nothing"), doc=rec.get("doc")), rec.get("doc"))


def waiting_tasks(lg, gates=None, quiet=False):
    """Bring the Feishu tasks of what waits for the researcher in line with the local state: make the task a waiting
    decision or quick decision lacks, tick it once it no longer waits (decided, archived, terminated or decided on the web
    page and pruned, or sent back to its author), open it again when it waits again (rolled back to To decide, or the next
    version of one sent back), and rewrite its title and description when what it says changed (a revision). Reads
    local receipts and the local decision state only, and calls Feishu only for what is to be done, so every --apply
    command can end with it (finish_tasks): what a run could not write the next one does. A write that fails is said in one line, and nothing here stops the command; an answer that did
    not come (a timeout) ends the round, the rest is left to the next. A task the researcher deleted in Feishu is said
    once and left alone. A decision decided as it is registered never waits, and gets none (1.2.0).
    quiet: the command wrote nothing that waits, so a project without a tasklist is not told so again."""
    if lg.mode != "apply":
        return
    work = []                                              # (how, kind, label, title, description, link, receipt)
    pending = (gates or load_gates(lg.root))["pending"]
    for item_id, entry in sorted(pending.items()):
        path, rec = receipt_file_of(lg, item_id)
        if not path or rec.get("feishu_task_gone") or sent_back(rec):
            continue
        rec["_file"] = os.path.relpath(path, lg.root)
        title, text, link = decision_task_text(lg, item_id, entry, rec)
        label = "Decision #%s" % item_id
        if not rec.get("feishu_task"):
            work.append(("make", "decision", label, title, text, link, rec))
        elif rec.get("feishu_task_closed"):
            work.append(("open", "decision", label, title, text, link, rec))
        elif (rec.get("feishu_task_title"), rec.get("feishu_task_text")) != (title, text):
            work.append(("update", "decision", label, title, text, link, rec))
    for rec in decision_receipts(lg):
        if (str(rec["work_item_id"]) not in pending or sent_back(rec)) and not rec.get("feishu_task_closed"):
            work.append(("tick", "decision", "Decision #%s" % rec["work_item_id"], rec.get("feishu_task_title"), None, None, rec))
    for rec in brief_receipts(lg):
        if rec.get("feishu_task_gone"):
            continue
        title, text, link = brief_task_text(rec)
        label = "Quick decision %s" % os.path.basename(rec.get("draft") or rec["_file"])
        if rec.get("status") == "decided":
            if rec.get("feishu_task") and not rec.get("feishu_task_closed"):
                work.append(("tick", "brief", label, rec.get("feishu_task_title") or title, None, None, rec))
        elif not rec.get("feishu_task"):
            work.append(("make", "brief", label, title, text, link, rec))
        elif rec.get("feishu_task_closed"):
            work.append(("open", "brief", label, title, text, link, rec))
        elif (rec.get("feishu_task_title"), rec.get("feishu_task_text")) != (title, text):
            work.append(("update", "brief", label, title, text, link, rec))
    lark = lg.ids.get("lark") or {}
    if any(w[0] == "make" for w in work) and not ((lark.get("todo_tasklist") or {}).get("guid") and lark.get("researcher_open_id")):
        if not quiet:
            print("Reminder: .solo-lab/feishu/ids.json has no Feishu task list or no open_id of the researcher yet, and %d that wait for the researcher have no Feishu task; "
                  "once these are bound (space.py feishu --live --apply), the --apply commands after that make the tasks." % sum(1 for w in work if w[0] == "make"))
        work = [w for w in work if w[0] != "make"]
    for n, (how, kind, label, title, text, link, rec) in enumerate(work):
        values = {}
        try:
            if how == "make":
                if kind == "decision":
                    mark, back = todo_mark(lg, rec["work_item_id"]), "%s #%s" % (lg.spec.term("wi", "decision"), rec["work_item_id"])
                else:
                    mark, back = brief_mark(lg, rec), lg.spec.term("page_kind", "brief")
                guid, task_link, ticked = task_create(lg, mark, title, text, link, back)
                if ticked:                                 # it had one, and its receipt was gone: it waits again
                    task_set(lg, guid, False)
                values = {"feishu_task": guid, "feishu_task_link": task_link, "feishu_task_title": title, "feishu_task_text": text,
                          "feishu_task_closed": False}
                said = "Feishu task: made “%s” (%s), in the tasklist of the researcher." % (title, label)
            elif how == "tick":
                task_set(lg, rec["feishu_task"], True)
                values = {"feishu_task_closed": True}
                said = "Feishu task: ticked “%s” (%s)." % (title, label)
            else:
                if how == "open":
                    task_set(lg, rec["feishu_task"], False)
                    values["feishu_task_closed"] = False
                if (rec.get("feishu_task_title"), rec.get("feishu_task_text")) != (title, text):
                    task_update(lg, rec["feishu_task"], title, text)
                    values.update(feishu_task_title=title, feishu_task_text=text)
                said = ("Feishu task: opened “%s” (%s) again; it waits for the researcher again." if how == "open" else "Feishu task: that of %s is now “%s”, and its description follows.") % (
                    (title, label) if how == "open" else (label, title))
        except LedgerError as e:
            why = task_why(e)
            if how != "make" and task_gone(e):             # deleted in Feishu: said once, then left alone
                values.update(feishu_task_gone=True, feishu_task_closed=True)
                said = "Feishu task: that of %s is not in Feishu any more (the researcher probably deleted it); it is left alone from now on." % label
            else:
                if values:                                 # opened, then the rename failed: keep what was done
                    put_receipt(lg, rec, values)
                print("Reminder: the Feishu task of %s was not %s (%s); the --apply commands after this one check and make up for it. This command goes on as always and need not be run again." % (
                    label, {"make": "made", "tick": "ticked", "open": "opened again", "update": "changed"}[how], why))
                if isinstance(e, WriteMaybeDone) and n + 1 < len(work):
                    print("The Feishu tasks stop here for this round: %d are left to the --apply commands after this one." % (len(work) - n - 1))
                    break
                continue
        put_receipt(lg, rec, values)
        print(said)


def put_receipt(lg, rec, values):
    path = os.path.join(lg.root, rec["_file"])

    def put():
        disk = load_json(path, {}) or {}
        disk.update(values)
        save_json(path, disk)
    outside_lock(lg, put)


def tasks_after(lg):
    """After a write of the local decision state or of a quick decision's receipt: the Feishu tasks follow once the command
    is done and has let go of the write lock (finish_tasks), or at once when the command is called directly."""
    if lg.mode != "apply":
        return
    if getattr(lg, "tasks_due", None) is None:
        waiting_tasks(lg)
    else:
        lg.tasks_due = True


def finish_tasks(lg):
    """What run does after an --apply command, outside the write lock: the Feishu tasks brought in line with the local
    state. Every --apply command does it, so a tick that failed when a decision was decided is tried again by the
    archive that follows; nothing here changes how the command ended."""
    if lg.mode != "apply" or getattr(lg, "tasks_due", None) is None:
        return
    try:
        waiting_tasks(lg, quiet=not lg.tasks_due)
    except (LedgerError, OSError) as e:
        print("Reminder: the Feishu tasks were not brought in line this time (%s); the --apply commands after this one do it, and this command need not be run again." % task_why(e))


def check_new(d):
    """A draft of a new work item is its first version."""
    if d.version != 1:
        raise LedgerError("Nothing was written. version: take it out of %s; the script counts the versions" % os.path.basename(data_file(d.path)))


def new_item_sequence(lg, d, wid):
    """The sequence of a new work item's From, a cross-team request's sending team.
    A same-team request is a coordinator's (1.1.0: the task session hands in a plan first), and so is a general task, whose first two steps are its sender's."""
    lead = item_data.session_of(lg.spec, d.author)[1] == 1
    if wid == "same_seq" and not lead:
        raise LedgerError("Nothing was written. from: write %s-coordinator; only its coordinator hands a request out within a team" % lg.spec.term("abbrev", d.sender_seq))
    if d.data.get("flow") == "general" and not lead:
        raise LedgerError("Nothing was written. from: write the name of a coordinator, who opens a task of the flow general: %s-coordinator as a rule, "
                          "%s-coordinator for a weekly report and other material for readers outside" % (lg.spec.term("abbrev", "product"), lg.spec.term("abbrev", "comms")))
    return d.sender_seq


def new_document(spec, d, kind, day=None, settled="", link=None):
    """(title, body) of the document a draft of a new work item becomes: the title without the item's ID,
    which `docs.py relink` puts in front once the item exists; the lines of its data, day being the day of its version
    and link the address of its work item once it has one, then all of its text, with Status block and Activity log at its end.
    settled is what goes after that text in a decision, the section ledger.settled_section writes. A digest of a draft is
    taken without it: it changes with the ledger."""
    lines = [line for _, line in item_data.opening(spec, d.data, day, link)]
    return naming(spec, d, kind)[1], "%s\n\n%s" % ("\n".join(lines), with_status_sections(d.text.strip() + "\n" + settled))


def without_title_line(text):
    lines = text.splitlines()
    head = next((i for i, l in enumerate(lines) if l.startswith("# ")), None)
    return "\n".join(l for i, l in enumerate(lines) if i != head).strip() + "\n"


def text_digest(title, body):
    return hashlib.sha256(("%s\n%s" % (title, body)).encode("utf-8")).hexdigest()


def body_digest(content):
    """A digest of what a document says, from a docs +fetch answer's content: the title, every tag and all
    white space left out. A comment anchored in the text adds a <span> and raises the document's revision
    (measured 2026-11-27) but changes no word, so it changes nothing here; an edit of the text does."""
    text = re.sub(r"<title\b[^>]*>.*?</title>", "", content or "", flags=re.S)
    text = html.unescape(re.sub(r"<[^>]+>", "", text))
    return hashlib.sha256(re.sub(r"\s+", "", text).encode("utf-8")).hexdigest()


def remote_digest(lg, url):
    """body_digest of a document as it reads now; None when it cannot be read (offline, a preview's new link)."""
    if lg.mode == "offline" or not re.match(r"https?://", url or ""):
        return None
    data = lg.lark("docs", "+fetch", "--doc", url)
    return body_digest(doc_content(data)) if data is not None else None


def base_file(lg, url):
    """Where the copy of a document's text is kept: what Feishu exported after the last write or pull (docs.py), under the
    token in the document's link, so that every command that writes the document finds the same one."""
    return os.path.join(sent_dir(lg), "base", re.search(r"/(?:wiki|docx)/([A-Za-z0-9]+)", url)[1] + ".md")


def base_of(lg, url):
    """That copy; None when there is none: the document was not read back after it was written."""
    path = base_file(lg, url)
    return read_text_file(lg, path) if os.path.isfile(path) else None


def keep_base(lg, url, text):
    os.makedirs(os.path.dirname(base_file(lg, url)), exist_ok=True)
    with open(base_file(lg, url), "w", encoding="utf-8") as f:
        f.write(text)


def upload_receipt(lg, path, stem="upload"):
    """(path, receipt) of a draft's upload receipt .solo-lab/packages/sent/upload-<draft file>.json; the receipt is {}
    when the draft was not uploaded. A note for the researcher keeps its own under brief-<draft file>.json."""
    target = receipt_file(lg, ["%s-%s" % (stem, safe_name(path))], path)
    rec = load_json(target, {}) if os.path.exists(target) else {}
    return target, rec if isinstance(rec, dict) else {}


def is_last(node):
    return not node["next"]


def page_first(node):
    """The sentence that sends whoever a step of a general task has come to, to its row on the page (GENERAL_PAGE)."""
    return "Read the row “%s” in %s first." % (node["name"], GENERAL_PAGE)


def relay_step(lg, wid, nodes, node):
    """Which of the eight steps of a general task a node is: interview, idea, spec, plan, build, review, ship or archive; None in any
    other flow. The contract's flow.relay tells them by what a form requires, whose step it is and where it stands (space.check_relay
    holds the space to that): the IDs and the names of the nodes are the template's to choose."""
    relay, keys, roles = lg.contract.flow["relay"], lg.field_keys.get(wid) or {}, lg.roles.get(wid) or {}

    def requires(n, *slots):
        return {keys.get(slot) for slot in slots} <= {r["field_key"] for r in n["required"]}
    spec = next((i for i, n in enumerate(nodes) if requires(n, relay["spec"])), None)
    if spec is None:
        return None
    place = [n["key"] for n in nodes].index(node["key"]) - spec
    if place <= 0:
        return {0: "spec", -1: "idea", -2: "interview"}.get(place)
    if is_last(node):
        return "archive"
    if requires(node, *relay["plan"]):
        return "plan"
    return next((step for step, slot in zip(("build", "review", "ship"), relay["roster"]) if node["roles"] == [roles.get(slot)]), None)


def request_step(lg, wid, nodes, node):
    """Which of the steps around the work on a request a node is, told by which form requires the delivery: plan, where the sender agrees to the plan
    of a same-team request; take, where the other team takes a cross-team request on; accept, where the sender accepts the delivery. None anywhere else."""
    if wid not in ("same_seq", "cross_request"):
        return None
    keys = [n["key"] for n in nodes]
    work = next((i for i, n in enumerate(nodes) if lg.key_of(wid, "delivery_link") in {r["field_key"] for r in n["required"]}), None)
    return None if work is None else {-1: "plan" if wid == "same_seq" else "take", 1: "accept"}.get(keys.index(node["key"]) - work)


# What the coordinator that sent a request says of its plan and of its delivery goes to the end of the request package, under Activity log, an entry each. The
# receipt of the version it is of keeps the first line of the last one (said): whether a version has its answer is looked up there.
def handed_in(lg, item_id, it, wid, slot, link=None):
    """(the receipt, the version) of the plan or the delivery of a request: the document that its field slot holds, or that a command is about to
    write there (link). Without a receipt, a delivery has the version the request keeps, and a plan whose link was written by hand is the next one."""
    link = link or lg.text_of(it, slot)
    plan = slot == "plan_link"
    made = field_documents(lg, item_id, lg.label(wid, lg.key_of(wid, slot))) if plan else receipts(lg, "reply-%s-" % item_id)
    rec = next((r for r in made if same_doc(r.get("doc"), link)), None)
    return rec, rec["version"] if rec else len(made) + 1 if plan else delivered(lg, item_id) or 1


def version_before(made, version):
    """Of the documents of a field (field_documents) the one handed in before this version; None for the first."""
    return max((r for r in made if r["version"] < version), key=lambda r: r["version"], default=None)


def keep_said(lg, rec, line):
    """The receipt of a version takes what was said of it. Which version went up last stays as it was: updated_at is not touched."""
    if lg.mode == "apply" and rec:
        path = os.path.join(lg.root, rec["_file"])
        save_json(path, load_json(path) | {"said": line})


def settled_step(lg, wid, nodes):
    """The node Refine idea of a general task once it is confirmed, from when on roster_command changes who does each step; None before
    that, and on any other work item."""
    return next((n for n in nodes or [] if n["status"] == "finished" and relay_step(lg, wid, nodes, n) == "idea"), None)


# ------------------------------------------------------------- who runs the script
# From 1.1.0 a document is written by the session that answers for it, the work items by the scribe alone. Every
# session may run docs.py; the script holds the session it runs in against the document's owner. The session is
# read from the Bash environment and the pool's claims. The hook refuses a command that types out a change of those
# variables; a script that clears the session ID alone is nobody's (pool.caller). One that clears CLAUDECODE as well, or
# puts in another session's ID, passes for a terminal or for that session, and nothing stops it.
def who(root):
    """(caller, origin). caller is {name, role, tag, called, sequence, rank} of the claim the session holds, called being what people know it by; None for
    the researcher's own session, a plain terminal and a project without a session pool (origin "researcher" or
    None). A session that holds no claim gives (None, origin) with what it is: pool.ORIGIN_LABEL."""
    try:
        policy = pool.load_policy(root)
        if not policy:
            return None, None
        claim, origin = pool.caller(root, policy)
    except (pool.PoolError, OSError, ValueError, KeyError):
        return None, "pool_unreadable"
    if not claim:
        return None, origin
    pol = (policy.get("agents") or {}).get(claim.get("role")) or {}
    return {"name": claim.get("name"), "role": claim.get("role"), "tag": pool.tag_of(policy, claim), "called": pool.called(claim),
            "sequence": pol.get("sequence"), "rank": pol.get("rank")}, origin


def doc_owner(lg, it=None, d=None):
    """Who writes an item's main document: (session names, sequence, words). 1.2.0: the coordinator of the sequence its
    From names (a cross-team request's sending team), PMO's being the entry; PMO where it names none (Researcher).
    Before the item exists, or offline, the draft's sender says it."""
    by_cn = {cn: s for s, cn, _ in lg.spec.sequences()}
    ref = "from_sequence" if (it or {}).get("type") == "cross_request" else "sender"
    seq = by_cn.get((lg.text_of(it, ref) or "").strip()) if it else None
    seq = seq or (getattr(d, "sender_seq", None) if d else None) or "pmo"
    lead = lead_named(lg, lg.spec.term("seq", seq))
    return [lead], seq, lead


NO_SESSION = ("This process runs inside Claude Code without its session ID, so the script cannot tell which session it is, and "
              "wrote nothing. Run the command as it is, without clearing CLAUDE_CODE_SESSION_ID.")


def barred(lg, names=(), roles=(), seq=None, any_claim=False):
    """None when the session running the script is one of the sessions in names, a session of one of the roles, the
    coordinator of seq, any session that holds a claim (any_claim), or the researcher's own. Else what it is: pool.caller's
    origin, "claim" for another session of the pool."""
    me = lg.caller
    if me is None:
        return None if lg.origin in (None, "researcher") else lg.origin
    if any_claim or any(same_session(me.get("name"), n) for n in names) or me.get("role") in roles \
            or seq and me.get("sequence") == seq and me.get("rank") == 1:
        return None
    return "claim"


def must_be(lg, what, names=(), roles=(), seq=None, why="", any_claim=False):
    """Stop unless the session running the script may do `what` (barred says who may). why says whose it is, for
    the message. Offline nothing is written and nothing is asked."""
    found = None if lg.mode == "offline" else barred(lg, names, roles, seq, any_claim)
    if found is None:
        return
    if found == "claim":
        raise LedgerError("%s cannot %s%s." % (lg.caller.get("name"), what, ": " + why if why else ""))
    if found == "no_session":
        raise LedgerError(NO_SESSION)
    if found == "outside":                             # 1.1.9: a session opened in another directory
        raise LedgerError("%s cannot %s: run it in a session or a terminal opened in the directory of this project." % (pool.ORIGIN_LABEL[found], what))
    raise LedgerError("%s cannot %s: claim the session first (pool.py claim); if there is any doubt about the claims table, ask the researcher to check it with pool.py show." % (
        pool.ORIGIN_LABEL.get(found, "a session that is not claimed"), what))


# [Alg-coordinator], [Alg-google-auth]; the PMO's fixed members: [PMO-router], [PMO-ledger]; the researcher's own session: [Researcher]
SESSION_TAG = r"\[(?:(?:%s)-[^\s\[\]]+|%s)\]" % (pool.TEAMS, re.escape(RESEARCHER))


def same_session(mine, name):
    """Is the session `mine` (a claim's name) the one a package or a field names? A task session goes by two names: its
    seat (Alg-01) in the claims, and everywhere else a work name after its task (Alg-google-auth). A seat takes one task
    after another, so a work name stands for the task sessions of its team, as it does where a step's owner is checked
    (responsible)."""
    if (mine or "").lower() == (name or "").lower():
        return True
    held, named = pool.parse_name(mine), pool.is_work_name(name) and pool.parse_name(name)
    return bool(held and named) and held[1] == 0 and held[2] not in pool.FIXED_WORDS and held[0].lower() == named[0].lower()


def seq_of_session(lg, name):
    """The sequence a session name such as Alg-coordinator belongs to, by its abbreviation; None for other text."""
    if not SESSION_NAME.match(name or ""):
        return None
    head = name.split("-", 1)[0].lower()
    return next((s for s, _, abbrev in lg.spec.sequences() if abbrev.lower() == head), None)


def is_lead_of(lg, name, seq):
    """Is this session name the lead (coordinator) of the sequence?"""
    named = pool.parse_name(name or "")
    return bool(named) and named[1] == 1 and seq_of_session(lg, name) == seq


def is_task_of(lg, name, seq):
    named = pool.parse_name(name or "")
    return bool(named) and named[1] == 0 and named[2] not in pool.FIXED_WORDS and seq_of_session(lg, name) == seq


def role_slot(lg, wid, node):
    """The contract's role slot a node belongs to."""
    slots = {rid: slot for slot, rid in (lg.roles.get(wid) or {}).items()}
    slot = slots.get(node["roles"][0]) if len(node["roles"]) == 1 else None
    if not slot:
        raise LedgerError("The acceptor of the node “%s” (%s) is not in the contract, so nothing tells who may move this step on: first run space.py check" % (
            node["name"], ", ".join(node["roles"]) or "none"))
    return slot


def settled_of(lg, it):
    """{roster, skips, code_repo} of a general task, from its SoloLab data, where the confirmation of Refine idea puts them (1.3.0);
    {} when they are not there, or cannot be read."""
    try:
        held = item_data.read_field(lg.spec, "task", lg.text_of(it, "script_data") or "{}")
    except item_data.DataError:
        return {}
    return {key: held[key] for key in item_data.DECIDED_LATER if key in held}


def roster_of(lg, it):
    """{maker, reviewer, publisher: a sequence} of a general task (settled_of); {} when nothing says."""
    return settled_of(lg, it).get("roster") or {}


def responsible(lg, wid, it, node):
    """(who is responsible for a node, in words; test(by) -> bool): the node's role decides
    who may ask the scribe to finish or undo the step. The researcher may always."""
    slot = role_slot(lg, wid, node)
    rule = lg.contract.role(slot)
    who, cn = rule["who"], lg.contract.name("roles", slot)
    if who == "scribe":
        return cn, lambda by: True
    if who == "researcher":
        return RESEARCHER, lambda by: by == RESEARCHER
    if who == "sequence":
        return lg.spec.lead(slot), lambda by: by == RESEARCHER or is_lead_of(lg, by, slot)
    if who == "roster":
        seq = roster_of(lg, it).get(slot)
        if not seq:                                     # not everybody's, as with an empty field: the maker would review its own work
            return "%s (%s does not say who yet)" % (cn, lg.spec.field_name("script_data")), lambda by: by == RESEARCHER
        return "%s (%s)" % (cn, lg.spec.lead(seq)), lambda by: by == RESEARCHER or is_lead_of(lg, by, seq)
    value = (lg.text_of(it, rule["field"][wid]) or "").strip()
    by_cn = {cn_: s for s, cn_, _ in lg.spec.sequences()}
    if value in by_cn:
        if wid in rule.get("by_task", []):                   # 1.3.0: the work is a task session's, and its coordinator may ask as well; which task session holds the item is in the pool
            return "%s (a task session or the coordinator of %s)" % (cn, value), lambda by: by == RESEARCHER or is_lead_of(lg, by, by_cn[value]) or is_task_of(lg, by, by_cn[value])
        return "%s (%s)" % (cn, lg.spec.lead(by_cn[value])), lambda by: by == RESEARCHER or is_lead_of(lg, by, by_cn[value])
    if SESSION_NAME.match(value):
        seq = seq_of_session(lg, value)
        # a task session goes by two names: its seat (Alg-01) in the pool, and a work name after its task on the work item
        task = is_task_of(lg, value, seq)
        return "%s (%s)" % (cn, value), lambda by: by == RESEARCHER or by.lower() == value.lower() or bool(seq) and (
            is_lead_of(lg, by, seq) or task and is_task_of(lg, by, seq))
    if value == RESEARCHER:
        return "%s (%s)" % (cn, RESEARCHER), lambda by: by == RESEARCHER
    return "%s (the work item does not say who yet)" % cn, lambda by: bool(by)


def lead_named(lg, value):
    """The coordinator a field's value names, as a session name: the coordinator of the sequence it names (Algorithm gives
    Alg-coordinator; PMO gives the entry), or the coordinator's own session name written there. None for anything else
    (Researcher, a task session, nothing)."""
    value = (value or "").strip()
    seq = next((s for s, cn, _ in lg.spec.sequences() if cn == value), None)
    if seq:
        return "%s-coordinator" % lg.spec.term("abbrev", seq)
    seq = seq_of_session(lg, value)
    return value if seq and is_lead_of(lg, value, seq) else None


def lead_session(lg, wid, it, node):
    """The session of the coordinator a node belongs to: the coordinator of the sequence its role is (Alg-coordinator; the entry for PMO) or the task's
    roster names for it, or the coordinator the item's field for that role names (the From of a project task). None for a step of the scribe
    or the researcher, of one that is a task session's, and where the roster or the field names no coordinator."""
    slot = role_slot(lg, wid, node)
    rule = lg.contract.role(slot)
    seq = slot if rule["who"] == "sequence" else roster_of(lg, it).get(slot) if rule["who"] == "roster" else None
    if seq:
        return "%s-coordinator" % lg.spec.term("abbrev", seq)
    return lead_named(lg, lg.text_of(it, rule["field"][wid])) if rule["who"] == "field" and wid not in rule.get("by_task", []) else None


def fixed_session(lg, role):
    """The session name of one of the three fixed roles: pmo-coordinator (the entry), pmo-router, pmo-scribe."""
    return lg.spec.rules["naming"]["fixed_sessions"][role]


def message_head(lg, kind, item_id, sender, receiver):
    """The heading of a message as the project's CLAUDE.md writes it: 【Notice #2101】PMO-ledger → Alg-coordinator."""
    return "【%s #%s】%s → %s" % (lg.spec.term("msg", kind), item_id, sender, receiver)


def without_stop(text):
    """The text without the full stops at its end, those of Chinese text included: a sentence goes on after it."""
    return re.sub(r"[.\u3002]+$", "", text)


def one_line(text):
    """A field's text on one line, for a message a session copies: line breaks and runs of blanks become one blank."""
    return " ".join(str(text or "").split())


def sign_slots(lg, wid, node):
    """[(slot, field_key)] of the signature fields a node's form requires."""
    keys = lg.field_keys.get(wid) or {}
    required = {r["field_key"] for r in node["required"]}
    return [(s, keys[s]) for s in lg.contract.signatures() if keys.get(s) in required]


# 1.2.0: what the signature freezes is the contract's list (flow.freeze.fields): the experiment spec, which has the success criteria and the
# hypotheses with their thresholds and noise estimate, the eval protocol and the total budget; and the version of the eval set, in the SoloLab data. Once the task's sealed_by field holds a
# value and the step that requires them is finished (sealed), the scribe's update and confirm --set and the author's docs.py attach refuse a change to one of them, and to
# the sealed_by field itself. What the researcher signed them as still goes in (1.3.0). Until
# 1.2.0 every field the steps up to the signature required was frozen and nothing stopped a write: only the check before the
# conclusion saw it, and a decision could accept it there.
FROZEN = ("Nothing was written: #%s is signed, and %s is frozen. To change it, take the task back to “%s” first: %sworkitem.py rollback %s --to %s "
          "--reason '<why>' --by <session>")


def signed_off(lg, wid, it):
    """Does the contract's sealed_by field of this project task name a signing decision?"""
    slot = (lg.contract.flow.get("freeze") or {}).get("sealed_by")
    return bool(slot and it and slot in lg.contract.slots(wid, "fields") and (lg.text_of(it, slot) or "").strip())


def sealed(lg, item_id, wid, it):
    """The step a signed task goes back to before something frozen changes, None while nothing is frozen. The contract's sealed_by field names the signing decision, and the last step before
    the signature that requires something frozen is finished. A roll-back leaves the field alone: once that step is in progress again,
    what it requires may change, and the confirmation of the signing step holds it against what was signed (signature_due, 1.3.0)."""
    if not signed_off(lg, wid, it):
        return None
    keys, freeze = lg.field_keys.get(wid) or {}, lg.contract.flow["freeze"]
    frozen, last = {keys.get(s) for s in freeze.get("fields") or []}, None
    for n in lg.flow_nodes(item_id) or []:
        required = {r["field_key"] for r in n["required"]}
        if keys[freeze["sealed_by"]] in required:
            break
        last = n if required & frozen else last
    return last if last and last["status"] == "finished" else None


def frozen_keys(lg, wid):
    """{field_key: name} of the fields the signature freezes, in the contract's order, and last the sealed_by field
    itself: emptied, the task would take writes to the others again. Empty on another type."""
    keys, freeze = lg.field_keys.get(wid) or {}, lg.contract.flow.get("freeze") or {}
    return {keys[s]: lg.label(wid, keys[s]) for s in (freeze.get("fields") or []) + [freeze.get("sealed_by")] if keys.get(s)}


def signed_values(lg, it):
    """What the researcher signed a formal experiment as, from the approval on it: {slot: value} of the two documents, the version of the eval
    set, which is a key of SoloLab data, and the total budget, and the ID of the decision under the sealed_by field. {} before they have."""
    held = approval(lg, it, "sign_off")
    if not held:
        return {}
    links = dict(zip(signed_documents(lg, "sign_off"), (doc["url"] for doc in held["documents"])))
    return {lg.contract.flow["freeze"]["sealed_by"]: str(held["decision"])} | {slot: links.get(slot) or held[slot] for slot in item_data.SIGNED["sign_off"]}


def as_signed(slot, was, now):
    """Is now what the researcher signed this as? A link by the document it leads to, an amount as a number."""
    if slot == "total_budget":
        return now not in (None, "") and float(was) == float(now)
    return was == now or same_doc(was, now)


def refuse_frozen(lg, item_id, wid, it, values):
    """Stop a write that changes a frozen field of a signed task, its signature among them, or the version of the eval set in its SoloLab data.
    values: {field_key, or that key: what it is to hold}. What the researcher signed it as goes in: so the version they read gets into a
    field that has the one before, and what somebody changed on the web page goes back."""
    if not signed_off(lg, wid, it):
        return
    signed = {key: (slot, was) for slot, was in signed_values(lg, it).items() for key in (slot, lg.key_of(wid, slot))}
    frozen = frozen_keys(lg, wid) | {"eval_set_version": lg.spec.term("data", "eval_set_version")}
    hit = [name for key, name in frozen.items() if key in values and not (key in signed and as_signed(*signed[key], values[key]))]
    step = sealed(lg, item_id, wid, it) if hit else None
    if step:
        raise LedgerError(FROZEN % (item_id, ", ".join("“%s”" % n for n in hit), step["name"], RUN, item_id, step["key"]))


# 1.3.0 (SD5): who makes, reviews and publishes, and which steps are left out, stands at the top of a general task's
# one-pager and, once Refine idea is confirmed, in the task's SoloLab data, which the scripts go by. The researcher may
# edit it on the web page, and no script can tell what they meant.
ROSTER_LINES = ("roster", "skips")
ROSTER_EDITED = ("Nothing was written. Who does each step of #%s, or which steps are skipped, has been edited on its one-pager, %s:%s\n"
                 "The researcher says which counts. If it is what the page says now, %s puts it into the .json of the one-pager and writes the next version: %s. %s"
                 "If it is what it was, the same command from the unchanged files writes it back. Then run this command again.")
ROSTER_NEXT = "It then asks the scribe to put that into %s, by which the scripts go: %s. "
ROSTER_WAITS = ("Nothing was written. Who does each step of #%s, or which steps are skipped, was changed in its one-pager, and %s, by which the scripts go, "
                "still has it as it was:%s\n"
                "%s asks the scribe to put the change in: %s. If it is not to be, it puts what it was back into the .json and writes the next version: %s. "
                "Then run this command again.")
ROSTER_OPEN = ("Nothing was written. %s of #%s does not say who does each step nor which steps are skipped: “%s” was confirmed on the web page, which puts nothing in. "
               "%s asks the scribe to put it in, from the .json of the one-pager: %s. Then run this command again.")
ROSTER_UNREAD = ("Nothing was written. Who does each step of #%s is looked up in its one-pager before the task moves on, and %s could not be read: %s. "
                 "Run this command again.")
ROSTER_UNKNOWN = ("Nothing was written. The one-pager of #%s, %s, was not read back after it was last written, so nothing here tells whether somebody has edited "
                  "who does each step on the web since. %s reads it and writes its next version: %s. Then run this command again.")


def edited_opening(lg, url, opening, keys=None):
    """[(what it was, what it is)] for the lines the script wrote above the text of a document, held against how they read after the last
    write (opening, from the upload receipt). keys: the places of these alone, and once a line of theirs is gone the others that have
    something new, since it may stand there with other words. LedgerError when the document cannot be read."""
    blocks = doc_blocks.xml_blocks(doc_content(lg.lark("docs", "+fetch", "--doc", url, "--detail", "with-ids")))
    if not blocks:
        raise LedgerError("a block has no ID, or the answer is no XML or has no text")
    was, now, places = [line["text"] for line in opening], [block["text"] for block in blocks], []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, was, now, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        if i2 == len(was):                                  # what follows on the page is its text, which begins with no list and no table (package)
            j2 = next((j for j in range(j1, j2) if blocks[j]["tag"] not in ("li", "table")), j2)
        # shown together, not line by line: with a line added or deleted beside it, which one became which cannot be told
        gone = "(the same, in another place)" if set(was[i1:i2]) <= set(now) else "(nothing)"
        if i1 < i2 or j1 < j2:
            places.append((keys is None or any(line["key"] in keys for line in opening[i1:i2]),
                           *("\n".join(lines).replace("\n", "\n" + " " * 10) or none for lines, none in ((was[i1:i2], "(nothing)"), (now[j1:j2], gone)))))
    lost = any(mine and reads == "(nothing)" for mine, _, reads in places)
    return [(stood, reads) for mine, stood, reads in places if mine or lost and reads != "(nothing)"]


def numbered(places):
    return "".join("\n%3d. was: %s\n     now: %s" % (n, *place) for n, place in enumerate(places, 1))


def revise_command(item_id, rec):
    """The command that writes the next version of a work item's main document, from the files of the last one, without --apply."""
    return "%sdocs.py revise %s %s --note '<what changed>'" % (RUN, item_id, _quote((rec.get("revisions") or [rec])[-1]["draft"]))


def roster_command(item_id, by):
    """The command of the scribe that changes who does each step, or which steps are skipped, once Refine idea is confirmed. by: who asks."""
    return "%sworkitem.py update %s --data --by %s --note '<why>' --apply" % (RUN, item_id, by)


def roster_changes(spec, data, was, now):
    """[(line, line)] of who does each step, which steps are skipped and the code repository where was and now ({roster, skips, code_repo})
    differ, as the one-pager with this data has them, without the marks of Markdown."""
    said = [[doc_blocks.plain(text.removeprefix("- ")) for key, text in item_data.opening(spec, data | dict.fromkeys(item_data.DECIDED_LATER) | held, None)
             if key in item_data.DECIDED_LATER] for held in (was, now)]
    return [(a, b) for a, b in zip(*said) if a != b]


def refuse_edited_roster(lg, item_id, it, step):
    """Stop a command that moves a general task on when who does each step, or which steps are skipped, is not what the scripts go by: it no longer
    reads on the one-pager as they wrote it, or a next version changed it and nobody has put that into SoloLab data (roster_command). Nor does a
    task go on past Refine idea while nothing says who does what: that step was ticked on the web page. step: the one the task is at (relay_step).

    The page is held against the opening its upload receipt keeps, not against the copy of the document, which a pull may have made anew.
    The other lines may change. A command calls this once, before it writes, and after it has held SoloLab data against the registration
    receipt (workitem.up_to_date)."""
    rec, held = receipt_of(lg, item_id), settled_of(lg, it)
    data = rec.get("data")
    if not data or not held.get("roster") and step in (None, "interview", "archive"):
        return
    url, owner, revise, field = lg.doc_url(item_id, it), data["from"], revise_command(item_id, rec), lg.spec.field_name("script_data")
    put_in = roster_command(item_id, owner)
    if step in ("interview", "idea"):                       # the confirmation of Refine idea takes the latest version
        then = ""
    elif not held.get("roster"):
        raise LedgerError(ROSTER_OPEN % (field, item_id, lg.spec.term("step", "idea"), owner, put_in))
    elif any(data[key] != held.get(key) for key in ROSTER_LINES):
        raise LedgerError(ROSTER_WAITS % (item_id, field, numbered(roster_changes(lg.spec, data, held, data)), owner, put_in, revise + " --apply"))
    else:
        then = ROSTER_NEXT % (field, put_in)
    opening = next((r["opening"] for r in receipts(lg, "upload-") if r.get("opening") and same_doc(r.get("doc"), url)), None)
    if not opening:
        raise LedgerError(ROSTER_UNKNOWN % (item_id, url, owner, revise + " --apply"))
    try:
        found = edited_opening(lg, url, opening, ROSTER_LINES)
    except LedgerError as e:
        raise LedgerError(ROSTER_UNREAD % (item_id, url, reason(e)))
    if found:
        raise LedgerError(ROSTER_EDITED % (item_id, url, numbered(found), owner, revise + " --replace --apply", then))


# 1.3.0 (FC6): what the researcher approved of a code spec holds until they approve something else.
APPROVED_CHANGED = ("Nothing was written. What the researcher approved of #%s is not what the task has now. They approved it on %s %s, as it stood in "
                    "%s. The field “%s” has %s:%s\n"
                    "The researcher says which counts. If it is what they approved, it goes back to that%s. If it is what the task has now, they read it and approve it: "
                    "%s. Then run this command again.")
PUT_BACK = "%sworkitem.py update %s --set code_spec=%s --by <session> --note '<why>' --apply"
APPROVED_ANEW = "%sworkitem.py confirm %s --by researcher --note '<their words>' --apply"
TICKED = "the author of the document writes a decision that asks for it, with \"source_task\": %s and \"signs\": [\"code_spec\"], for them to approve"
APPROVED_UNREAD = ("Nothing was written. What the researcher approved of #%s is looked up in its “%s” before the task moves on, and %s could not be read: %s. "
                   "Run this command again.")
NOT_APPROVED = ("Nothing was written. “%s” of #%s has %s, and nothing on the task says that the researcher approved it. The task does not go on past “%s” before they have. "
                "The author of the document writes a decision that asks for it, with \"source_task\": %s and \"signs\": [\"code_spec\"] in the .json, and has it registered. "
                "Once the researcher approves: %sworkitem.py confirm <decision ID> --by researcher --set decided_text='<their words>' --apply. Then run this command again. "
                "When a decision with these signs is decided already and only its approval is not on the task, confirm that one once more, with --by researcher alone.")


WITHDRAWN = ("Nothing was written. On #%s the researcher took back, on %s, what they had approved %s: %s. The task goes on once they approve that again. When the "
             "decision waits for them, that is with its confirmation. When it is decided and counts, because what had taken its place was overturned, it is confirmed once more "
             "with --note '<their words>' in place of --set. Otherwise the author writes a decision that asks for it, with \"source_task\": %s and "
             "\"signs\": [\"%s\"] in the .json. Once they have: %sworkitem.py confirm <decision ID> --by researcher --set decided_text='<their words>' --apply. "
             "Then run this command again.")


def approved_in(held):
    """Where the researcher gave an approval that a task keeps: in a decision, or by finishing the step on the web page."""
    return "in decision #%s" % held["decision"] if held["decision"] else "on the web page"


def changed_lines(was, now):
    """[(what it was, what it is)]: the lines in which two exports of one text differ, "(nothing)" where only one of them has any."""
    a, b = ([line.rstrip() for line in text.split("\n") if line.strip()] for text in (was, now))
    places = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag != "equal" and i2 - i1 == j2 - j1:           # as many lines as before: each is a place of its own
            places += zip(a[i1:i2], b[j1:j2])
        elif tag != "equal":
            places.append(tuple("\n          ".join(lines) or "(nothing)" for lines in (a[i1:i2], b[j1:j2])))
    return places


def refuse_unapproved(lg, item_id, it, nodes, step, given=None):
    """Stop a command that moves a project task on when what the researcher approved of its code spec has changed, or when there is a code spec
    that they have not approved. step: the last step the command confirms. given: {field_key: value} that goes in with it.

    An approval is held against the document as long as the task keeps one, also when the roster skips Write spec. In an experiment the total budget
    is held as well: the spending cap in that section says no more than that this is it. Without an approval a general task does not get Write
    spec confirmed, and another one gets as far as the step at which the researcher gives it: the signature. A command calls this once,
    before it writes, after it has held SoloLab data against the registration receipt (workitem.up_to_date)."""
    wid = it["type"]
    if wid != lg.contract.main_line():
        return
    flow, name = lg.contract.flow, lg.spec.field_name("code_spec")

    def value(slot):
        key = lg.key_of(wid, slot)
        return given[key] if key in (given or {}) else lg.text_of(it, slot)
    gate = next((n for slot in (flow["relay"]["spec"], flow["freeze"]["sealed_by"], "experiment_plan") for n in nodes
                 if lg.key_of(wid, slot) in {r["field_key"] for r in n["required"]}), None)
    general = relay_step(lg, wid, nodes, step) is not None
    past = gate is not None and nodes.index(step) >= nodes.index(gate) + (not general)      # Write spec is there for their approval: it waits for it itself
    for sign, at in (("sign_off", next((n for n in nodes if lg.key_of(wid, flow["freeze"]["sealed_by"]) in {r["field_key"] for r in n["required"]}), None)),
                     ("code_spec", gate)):
        gone = approval(lg, it, sign, any_state=True)
        if gone and gone["withdrawn"] and at is not None and nodes.index(step) >= nodes.index(at):      # a step before it may be done again
            raise LedgerError(WITHDRAWN % (item_id, gone["withdrawn"], approved_in(gone), ", ".join(lg.spec.term("data", slot) for slot in item_data.SIGNED[sign]),
                                           item_id, sign, RUN))
    held, url = approval(lg, it, "code_spec"), value("code_spec")
    if not held:
        if url and past and not (general and "spec" in (settled_of(lg, it).get("skips") or {})):
            raise LedgerError(NOT_APPROVED % (name, item_id, url, gate["name"], item_id, RUN))
        return
    if not url and not past:                                # not filled in yet, or emptied by a roll-back: held once it goes in
        return
    try:
        now = approved_section(lg, reads_now(lg, url)[0]) if url else None
    except LedgerError as e:
        raise LedgerError(APPROVED_UNREAD % (item_id, name, url, reason(e)))
    places, was, budget = changed_lines(held["approves"], now or ""), held["total_budget"], value("total_budget") or None
    if not general and was != (budget and float(budget)):
        places.append(tuple("%s: %s" % (lg.spec.field_name("total_budget"), "none" if usd is None else usd) for usd in (was, budget)))
    if places:
        raise LedgerError(APPROVED_CHANGED % (item_id, held["at"], approved_in(held), held["documents"][0]["url"], name, url or "no document", numbered(places),
                                              "" if url else ": " + PUT_BACK % (RUN, item_id, held["documents"][0]["url"]),      # emptied by a roll-back
                                              APPROVED_ANEW % (RUN, held["decision"]) if held["decision"] else TICKED % item_id))


# 1.3.0 (FC10): so does what they signed of a formal experiment.
SIGNED_CHANGED = ("Nothing was written. What the researcher signed of #%s is not what the task has now. They signed it on %s in decision #%s:%s\n"
                  "The researcher says which counts. If it is what they signed, it goes back to that: %s. If it is what the task has now, they say so, or approve it: "
                  "%sworkitem.py confirm %s --by researcher --note '<their words>' --apply. Then run this command again.")
NOT_SIGNED = ("Nothing was written. Nothing on #%s says that the researcher approved what “%s” freezes: %s. The session that answers for that step writes a decision that asks for it, "
              "with \"source_task\": %s and \"signs\": [\"sign_off\"] in the .json, and has it registered. Once the researcher approves: "
              "%sworkitem.py confirm <decision ID> --by researcher --set decided_text='<their words>' --apply. Then run this command again.")
OTHER_SIGNATURE = ("Nothing was written. “%s” of #%s takes the decision by which the researcher signed, #%s, and the command fills it in: leave the --set for it out, "
                   "then run it again.")


def signed_texts(lg, it, names):
    """[(what it was, what it is)]: where the documents of a signature do not say what they said when the researcher signed. names: {slot: what
    to call it}, those whose link is still the one that was signed. A comment is no change, and neither is one that was taken back."""
    places = []
    for slot, doc in zip(signed_documents(lg, "sign_off"), approval(lg, it, "sign_off")["documents"]):
        if slot not in names:
            continue
        try:
            text, revision = reads_now(lg, doc["url"])
        except LedgerError as e:
            places.append(("the text that was signed", "cannot be read: %s" % reason(e), names[slot]))
            continue
        if revision == doc["revision_id"]:
            continue
        try:
            lines = changed_lines(reads_now(lg, doc["url"], doc["revision_id"])[0], text)
        except LedgerError as e:
            lines = [("as it was signed it cannot be read any more, so what changed is not shown: %s" % reason(e), "another text")]
        places += [(was, now, names[slot]) for was, now in lines]
    return [("%s: %s" % (name, was), "%s: %s" % (name, now)) for was, now, name in places]


def signature_due(lg, item_id, it, nodes, step, given=None):
    """The field with the decision by which the researcher signed a formal experiment, for the confirmation of the step they sign it at, as
    [entry]; [] where the field has it. That step, and the one that requires the conclusion, are not confirmed when nothing says that they
    signed, or when the documents, the version of the eval set or the total budget are not what they signed. Before the conclusion the texts
    of the two documents are held as well (1.3.0, FC8). Every other step: [].
    given: {field_key, or a key of SoloLab data: value} that goes in with the step."""
    wid, freeze, given = it["type"], lg.contract.flow["freeze"], given or {}
    seal = lg.key_of(wid, freeze["sealed_by"])

    def asked(node, slot):
        return lg.key_of(wid, slot) in {r["field_key"] for r in node["required"]}
    gate = next((n for n in nodes if asked(n, freeze["sealed_by"])), None)
    if gate is None or step["key"] != gate["key"] and not asked(step, freeze["checked_before"]):
        return []
    names, signed = {slot: lg.spec.term("data", slot) for slot in item_data.SIGNED["sign_off"]}, signed_values(lg, it)
    if not signed:
        raise LedgerError(NOT_SIGNED % (item_id, gate["name"], ", ".join(names.values()), item_id, RUN))
    did = signed[freeze["sealed_by"]]
    if given.get(seal, did) != did:
        raise LedgerError(OTHER_SIGNATURE % (lg.label(wid, seal), item_id, did))
    now = {slot: given.get(lg.key_of(wid, slot), lg.text_of(it, slot)) for slot in names}
    now["eval_set_version"] = given.get("eval_set_version", task_data(lg, it).get("eval_set_version"))
    changed = [slot for slot in names if not as_signed(slot, signed[slot], now[slot])]
    texts = signed_texts(lg, it, {slot: name for slot, name in names.items() if slot not in changed}) if asked(step, freeze["checked_before"]) else []
    if changed or texts:
        back = dict.fromkeys("eval_protocol" if slot == "eval_set_version" else slot for slot in changed)      # its version goes in with the document
        ways = ["%sworkitem.py update %s %s --by researcher --note '<their words>' --apply" % (
            RUN, item_id, " ".join("--set %s=%s" % (slot, signed[slot]) for slot in back))] if back else []
        raise LedgerError(SIGNED_CHANGED % (
            item_id, approval(lg, it, "sign_off")["at"], did,
            numbered([("%s: %s" % (names[slot], signed[slot]), "%s: %s" % (names[slot], now[slot] or "none")) for slot in changed] + texts),
            "; ".join(ways + ["the lines of the text are put back on the web page"] * bool(texts)), RUN, did))
    return [lg.entry(wid, seal, did)] if step["key"] == gate["key"] and seal not in given and not holds(it, lg.field(wid, seal), did) else []


HEADING = re.compile(r'<h([1-9])\b[^>]*?\bid="([^"]+)"[^>]*>(.*?)</h\1>', re.S)


def heading_ids(lg, url):
    """[(block_id, heading text)] from `docs +fetch --scope outline --detail with-ids`."""
    data = lg.lark("docs", "+fetch", "--doc", url, "--scope", "outline", "--max-depth", "2", "--detail", "with-ids")
    if data is None:
        return []
    return [(m.group(2), re.sub(r"<[^>]+>", "", m.group(3)).strip()) for m in HEADING.finditer(doc_content(data))]


def naming(spec, d, kind):
    """(the work item's name, its main document's title without the item's ID) for a draft: a package, or a sheet
    of the given kind."""
    if kind == "project_task":
        return d.task, orgspec.text("title.sheet", sheet=spec.term("data", "sheet." + d.data["flow"]), task=d.task)
    name = orgspec.text("title.package", package=spec.pkg(d.pid), author=d.author or "", task=d.task)
    return name, name


def bare_title(title):
    """A main document's title without the item's ID that `docs.py relink` puts into it."""
    m = re.fullmatch(orgspec.text_re("title.with_item", id=r"#?\d+", title="(.*)"), title, re.S)
    return m.group(1) if m else title


# ---------------------------------------------------------------- reads
def _not_in(states):
    return "`work_item_status` NOT IN (%s)" % ", ".join("'%s'" % s for s in states)


def mql_text(lg, name, sequence=None):
    """MQL for a named query. Every query leaves out the system state terminated:
    views hide terminated items by default, MQL does not."""
    terminated = lambda w: system_states(lg.spec, lg.space_type(w), w)
    sequence = sequence_id(lg, sequence)
    if name.startswith("task:"):
        task = item_id_of(name.split(":", 1)[1])
        if sequence:
            raise LedgerError("task:<ID> lists what is open under one project task, of every team: leave --sequence out")
        return [_select(lg, w, "`%s` = '%s' AND %s" % (lg.field(w, "task_ref")["field_key"], task, _not_in([lg.state(w, s) for s in closed] + terminated(w))),
                        ["start_time"]) + OLDEST_FIRST for w, closed in OPEN_UNDER_A_TASK.items() if w in lg.types]
    if name not in QUERIES:
        raise LedgerError("There is no query %s; take one of: %s, task:<ID>" % (name, ", ".join(QUERIES)))
    wid, keep, leave, cond, _ = QUERIES[name]
    parts = [cond] if cond else []
    if keep:
        parts.append("`work_item_status` IN (%s)" % ", ".join("'%s'" % lg.state(wid, s) for s in keep) if len(keep) > 1
                     else "`work_item_status` = '%s'" % lg.state(wid, keep[0]))
    else:
        parts.append(_not_in([lg.state(wid, s) for s in leave] + terminated(wid)))
    if sequence:
        parts.append(_of_sequence(lg, wid, sequence))
    return [_select(lg, wid, " AND ".join(parts), ["start_time"] * (name in AGED)) + (OLDEST_FIRST if name == "queue" or name in AGED else "")]


def sequence_id(lg, sequence):
    """The id of the sequence --sequence names, by its id or its name; None when it names none."""
    names = {s: cn for s, cn, _ in lg.spec.sequences()}
    if sequence and sequence not in names:
        hit = [s for s, cn in names.items() if cn == sequence]
        if not hit:
            raise LedgerError("There is no team “%s”; --sequence takes an identifier or a name: %s" % (sequence, ", ".join("%s (%s)" % kv for kv in names.items())))
        sequence = hit[0]
    return sequence


def _of_sequence(lg, wid, sequence):
    """What --sequence matches, 1.2.0: the From (the field Sequence is gone); a cross-team request has none and matches by its
    receiving team, the sequence that has it to take on, as that field had it."""
    ref = "to_sequence" if wid == "cross_request" else "sender"
    return "`%s` = '%s'" % (lg.field(wid, ref)["field_key"], lg.spec.term("seq", sequence))


# What is settled (list of what is settled, 1.1.0): the decisions the researcher made, To carry out and archive, whose Decision status says that they
# count or were superseded (1.3.0), and the project tasks that are concluded: a formal experiment that has a Conclusion, a
# general task that is archived with what it delivered. Next tasks says nothing of that: a task that goes on from it is in there at once.
# Each query is sorted by start_time, the time an item was made (creation time), the newest first: the space shows only
# the day of it but sorts by the full time, and work item IDs do not grow with it (template space, 2026-12-18).
DECIDED_TEXT = orgspec.NAMES.field_name("decided_text")
NEWEST_FIRST = " ORDER BY `start_time` DESC"
OLDEST_FIRST = " ORDER BY `start_time` ASC"         # queue, open, cross, task:<ID>: the oldest registration first


def settled_mql(lg, task=None, sequence=None):
    """[(kind, MQL, {column: what it is})] of what is settled: kind is decision or task. task: only the
    decisions of that project task (the task itself is picked out of the rows afterwards); sequence: only
    that sequence's. Every query also reads start_time and is sorted by it, the newest first."""
    sequence = sequence_id(lg, sequence)
    out = []
    d, r = "decision", "project_task"
    if d in lg.types:
        status = lg.field(d, "decision_status")["field_key"]
        cols = {k: v for k, v in ((lg.key_of(d, DECIDED_TEXT), "text"), (lg.key_of(d, "task_ref"), "task"), (status, "status"),
                                  (lg.key_of(d, "script_data"), "data")) if k}
        parts = ["`work_item_status` IN ('%s', '%s')" % (lg.state(d, "decided"), lg.state(d, "archived")),
                 "`%s` IN ('%s', '%s')" % (status, *(lg.spec.term("decision_status", counts) for counts in ("accepted", "superseded")))]
        if task:
            parts.append("`%s` = '%s'" % (lg.field(d, "task_ref")["field_key"], task))
        if sequence:
            parts.append(_of_sequence(lg, d, sequence))
        out.append((d, _select(lg, d, " AND ".join(parts), list(cols) + ["start_time"]) + NEWEST_FIRST, cols))
    if r in lg.types:
        ended = system_states(lg.spec, lg.space_type(r), r)
        for ref, cond in (("conclusion", ["`%s` IS NOT NULL" % lg.key_of(r, "conclusion"), _not_in(ended)]),
                          ("delivery_link", ["`template` = '%s'" % lg.spec.term("flow", "general"), "`work_item_status` = '%s'" % lg.state(r, "archived")])):
            key = lg.key_of(r, ref)
            parts = cond + ([_of_sequence(lg, r, sequence)] if sequence else [])
            out.append(("task", _select(lg, r, " AND ".join(parts), [key, "start_time"]) + NEWEST_FIRST, {key: ref}))
    return out


def made_mql(lg, task):
    """[(MQL, the key of the column that says whose, the key of the SoloLab data)] of the requests of a project task, one
    for each type of them. The sequence that delivers is a cross-team request's receiver, a same-team request's own."""
    out = []
    for wid, whose in (("same_seq", "sender"), ("cross_request", "to_sequence")):
        cols = [lg.field(wid, ref)["field_key"] for ref in (whose, "script_data")]
        out.append((_select(lg, wid, "`%s` = '%s' AND %s" % (
            lg.field(wid, "task_ref")["field_key"], task, _not_in(system_states(lg.spec, lg.space_type(wid), wid))), cols), *cols))
    return out


def _select(lg, wid, cond, extra=()):
    return "SELECT `work_item_id`, `name`, `work_item_status`%s FROM `%s`.`%s` WHERE %s" % (
        "".join(", `%s`" % k for k in extra), lg.key, lg.type_ref(wid), cond)


# open, cross and task:<ID> show how long ago each item was registered, the oldest first (1.3.0): no request has a deadline.
AGED = ("open", "cross")


# Problem 67: where a rolled-back project task fast-forwards to is counted here, once, for the roll-back, the
# fast-forward and `ledger.py next` (which names forward in place of confirm while there are steps to pass over).
def way_back(lg, wid, nodes, held):
    """How far a roll-back goes, from what is kept of it (rollback in the SoloLab data of a project task): {target: the step gone back to,
    kept: the steps after it whose output stands, point: the first one that is done again, None when there is none, sign: the step the
    researcher signed at, when it lies in between}. That step is passed by itself: it stands while what was signed has not changed."""
    seal = (lg.field_keys.get(wid) or {}).get(lg.contract.flow["freeze"]["sealed_by"])
    target = next((n for n in nodes if held["to"] in (n["name"], n["key"])), None)
    kept, point, sign = [], None, None
    for n in nodes[nodes.index(target) + 1:] if target else []:
        if seal in {r["field_key"] for r in n["required"]}:
            sign = n
        elif n["name"] in held["keep"]:
            kept.append(n)
        else:
            point = n
            break
    if target and seal in {r["field_key"] for r in target["required"]}:
        sign = target
    return {"target": target, "kept": kept, "point": point, "sign": sign}


def stand_ins(lg, wid, it, nodes, node):
    """The required fields of a step that have the link of the one-pager, which a general task that went past the step put there
    (workitem.skips_ahead), while the step is to be done by now: they count as empty. {field_key}."""
    place = relay_step(lg, wid, nodes, node)
    if not place or place in (settled_of(lg, it).get("skips") or {}):
        return set()
    main = lg.text_of(it, "main_doc")
    return {r["field_key"] for r in node["required"] if r.get("field_type") == "link" and same_doc(plain(it["fields"].get(r["field_key"])), main)}


def went_back(lg, wid, it, nodes):
    """way_back of the last roll-back of a project task; None when it never went back."""
    held = task_data(lg, it).get("rollback")
    return way_back(lg, wid, nodes, held) if held else None


def receipt_of(lg, item_id):
    """The registration receipt of a work item: .solo-lab/packages/sent/<ID>.json, or <ID>-<draft file>.json; {} when none."""
    num = str(item_id)
    folder = glob.escape(sent_dir(lg))
    for path in sorted(glob.glob(os.path.join(folder, num + ".json"))) + sorted(glob.glob(os.path.join(folder, num + "-*.json"))):
        rec = load_json(path, {})
        if isinstance(rec, dict) and str(rec.get("work_item_id")) == num:
            return rec
    return {}


def query_rows(data):
    """Rows of `workitem query --format json`: data.<group>[].moql_field_list[{key, value}].

    Anything else (an error text, a JSON object without data, other shapes)
    stops with LedgerError: an empty list would read as "nothing is waiting".
    """
    bad = LedgerError("The output of workitem query is not understood, so nothing tells whether there are results: %s" % json.dumps(data, ensure_ascii=False)[:300])
    groups = data.get("data") if isinstance(data, dict) else None
    if not isinstance(groups, dict):
        raise bad
    rows = []
    for group in groups.values():
        if group is None:
            continue
        if not isinstance(group, list):
            raise bad
        for rec in group:
            fl = rec.get("moql_field_list") if isinstance(rec, dict) else None
            if not isinstance(fl, list) or not all(isinstance(f, dict) for f in fl):
                raise bad
            for f in fl:
                labels = f.get("value", {}).get("key_label_value_list") if isinstance(f.get("value"), dict) else None
                if labels is not None and not (isinstance(labels, list) and all(isinstance(x, dict) for x in labels)):
                    raise bad
            rows.append({f.get("key"): moql_value(f.get("value")) for f in fl})
    return rows


def past_the_end(data):
    """The recorded answer for a page after the last one: every item null, no error."""
    return isinstance(data, dict) and bool(data) and all(v is None for v in data.values())


def query_count(data):
    info = data.get("list")[0] if isinstance(data.get("list"), list) and data.get("list") else None
    count = info.get("count") if isinstance(info, dict) else None
    if isinstance(count, bool):
        return None
    if isinstance(count, int):
        return count
    if isinstance(count, float) and count.is_integer():
        return int(count)
    if isinstance(count, str) and count.isdigit():
        return int(count)
    return None


QUERY_PAGE, QUERY_MAX_PAGES = 50, 20


def query_all(lg, mql):
    """Every row of one MQL query. The first answer holds 50 rows at most, with the
    total in list[0].count; the rest are read page by page with its session_id."""
    data = lg.run(["meegle", "workitem", "query", "--project-key", lg.key, "--mql", mql, "--format", "json"], False)
    if data is None:
        return []
    rows = query_rows(data)
    count = query_count(data)
    if count is None and len(rows) < QUERY_PAGE or count is not None and count <= len(rows):
        return rows                                    # a short first page is complete
    info = data["list"][0] if isinstance(data.get("list"), list) and data["list"] else {}
    groups = info.get("group_infos") if isinstance(info, dict) else None
    group = next((g.get("group_id") for g in groups or [] if isinstance(g, dict) and g.get("group_id")), "1")
    session = data.get("session_id")
    last = min(-(-count // QUERY_PAGE), QUERY_MAX_PAGES) if count is not None else QUERY_MAX_PAGES
    page = 1
    while session and page < last:
        page += 1
        more = lg.run(["meegle", "workitem", "query", "--project-key", lg.key, "--session-id", str(session),
                       "--group-pagination-list", json.dumps([{"group_id": group, "page_num": page}]), "--format", "json"], False)
        if past_the_end(more):
            break
        try:
            got = query_rows(more)
        except LedgerError as e:
            raise LedgerError("page %d (%d read before it): %s" % (page, len(rows), e))
        rows += got
        if count is None and len(got) < QUERY_PAGE:
            break
    if count is not None and len(rows) < count or count is None and (page >= QUERY_MAX_PAGES or not session):
        print("Reminder: %sonly %d were read (50 a page, not read to the end); the full result is on the Feishu project web page." % (
            "of %d in all, " % count if count is not None else "", len(rows)))
    return rows


def also_to_router(lg, item_id, delivery=False):
    """One more line for the scribe once it has written on a cross-team request: the receipt goes to the router too. From
    1.0.12 the two coordinator of such a request talk to each other and ask the scribe themselves, the entry is not in
    between; the router keeps the record of who waits for whom, and a receipt is what wakes it. The type is
    read from the registration receipt (.solo-lab/packages/sent/<ID>.json): nothing more is asked of the space.
    `delivery`: the write was a `reply`; from 1.2.0 the router reads every delivery, of a same-team request too."""
    rec = receipt_of(lg, str(item_id).lstrip("#")) if lg.mode == "apply" and item_id else {}
    kind = rec.get("type")
    router = lg.spec.rules["naming"]["fixed_sessions"]["pmo-router"]
    if kind == "cross_request":
        print("Cross-team request: this receipt goes to the router %s too (not when the router is the one that asked)." % router)
    elif kind == "project_task":                     # 1.1.0: the router keeps the task's Status block and tells the entry the milestones
        print("Project task: this receipt goes to the router %s too, which changes the status block and tells the entry the milestones (not when the router is the one that asked)." % router)
    elif kind == "same_seq" and delivery:             # 1.2.0 (problem 65): what the sequence decided within its authority
        print("Delivery: this receipt goes to the router %s too, which takes “Decided within authority” over into the status block of the project task." % router)


def parser(description):
    """(parser, subparsers) of an entry script: --offline and the subcommands the script adds."""
    ap = argparse.ArgumentParser(description=description)
    ap.add_argument("--offline", action="store_true", help="do not call Feishu, only print the commands")
    return ap, ap.add_subparsers(dest="cmd")


def halted(lg, script, argv):
    """What a command that stopped after its first write went out prints last: what of it is in Feishu, what may be and what is not, and
    the commands that go on from there: a pull (lg.reread, when the item or the draft can be pulled; with nothing written there is nothing to
    read again) and the command as it was, without the --set pairs in lg.spare and with lg.again added; None when it would be refused.
    "" when it stopped before that: then nothing was written.
    Where the web page has to be asked first, lg.look is (what to look for, what to add to the command when it is not there, and when it is:
    None when it is not to run again)."""
    if not lg.tried:
        return ""
    lines = []
    for heading, names in (("Written", lg.done or ["nothing"]), ("Not certain", lg.unsure), ("Not written", lg.due)):
        lines += [heading + ":", *("  " + name for name in names)] if names else []
    pull = ["  %sdocs.py pull %s --apply" % (RUN, _quote(str(lg.reread)))] if lg.reread and (lg.done or lg.unsure) else []
    kept = []
    for arg in argv:
        if arg in lg.spare and kept[-1:] == ["--set"]:
            kept.pop()
        elif arg not in ["--set=" + pair for pair in lg.spare]:
            kept.append(arg)

    def again(added):
        return "  %s%s %s" % (RUN, script, " ".join(_quote(a) for a in [*kept, *added]))
    if lg.again is None:
        return "\n".join([*lines, "The same command would be refused now. A value that is not written goes in with workitem.py update, a comment with workitem.py comment."])
    if not lg.look:
        return "\n".join([*lines, "Once what stopped it is put right, run:", *pull, again(lg.again)])
    what, absent, present = lg.look
    lines += ["Look on the web page whether %s is there." % what, "If it is not, run:", again(absent)]
    if present is None:
        return "\n".join([*lines, "If it is, do not run the command again: that would make a second one."])
    return "\n".join([*lines, "If it is, run, with its own in place of %s:" % ("<ID>" if pull else "<link>"), *pull, again(present)])


def run(ap, argv, command):
    """What every entry script does around its own commands: read the binding, hold the write lock while
    it applies, turn an error into one line. `command(lg, args)` carries out the subcommand."""
    args = ap.parse_args(argv)
    if not args.cmd:
        ap.print_help()
        return 2
    mode = "offline" if args.offline else ("apply" if getattr(args, "apply", False) else "preview")
    try:
        lg = Ledger(project_root(), mode)
    except LedgerError as e:
        print("Error: %s" % e)
        return 1
    m = lg.ids.get("meegle") or {}
    if mode != "offline" and not (m.get("bound_at") and m.get("types")):  # a binding time with no type is no binding
        print("Error: the Feishu project space of this project is not bound yet. First run space.py feishu --target <project directory> --live, look at the binding, then add --apply; "
              "until then the ledger scripts neither read nor write Feishu.")
        return 1
    if mode != "offline" and lg.ids.get("schema") != space.IDS_SCHEMA:
        print("Error: .solo-lab/feishu/ids.json is a binding of an earlier version (%s). This version takes only a space that uses flows of nodes: make the space from the template as the setup skill says, "
              "then bind it again with space.py feishu --target <project directory> --live --apply." % (lg.ids.get("schema") or "no schema"))
        return 1
    moved = other_space(load_json(os.path.join(lg.root, project_paths.HOME, "task.json"), {}), m)
    if mode != "offline" and moved:
        print("Error: .solo-lab/task.json names the Feishu project space “%s”, and the one bound is “%s”. Run space.py feishu --target <project directory> --live again, check it, "
              "then add --apply; until then the ledger scripts neither read nor write Feishu." % (moved, m["space_name"]))
        return 1
    lock = write_lock(lg.root) if mode == "apply" else contextlib.nullcontext()
    try:
        with lock:
            if mode == "apply":
                lg.tasks_due = False                   # 1.1.12: the Feishu tasks follow once the command is done
            command(lg, args)
    except (LedgerError, orgspec.OrgSpecError, space.SpaceError, ET.ParseError, OSError) as e:
        print("Error: %s" % e)
        finish_tasks(lg)                               # what the command wrote before it stopped (none without the lock)
        left = halted(lg, os.path.basename(command.__code__.co_filename), sys.argv[1:] if argv is None else argv)
        if left:
            print(left)
        return 1
    finish_tasks(lg)                                   # problem 69: its lines follow the command's, and no line is said twice
    if mode == "preview" and lg.planned:
        print("This is a preview, and nothing was written in Feishu. Check it, then add --apply to do it.")
    return 0
