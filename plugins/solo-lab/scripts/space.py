#!/usr/bin/env python3
"""Read a Feishu Project space and bind the plugin's contract to it.

    space.py snapshot --target <project directory> [--apply]      read the project's space: .solo-lab/feishu/space.json, .solo-lab/feishu/space.md,
                                                     and once bound .solo-lab/org/phases.md and .solo-lab/feishu/binding.md,
                                                     with what space.py check finds
    space.py bind     --target <project directory> [--map k=v]    show which object of the space would fill each slot
    space.py check    --target <project directory>                contract check on .solo-lab/feishu/space.json and .solo-lab/feishu/ids.json
    space.py check    --space <name, simple_name or project_key>   read any space (a template) and check it; writes nothing
    space.py show     --target <project directory> [flows|fields|binding|structure]
    space.py show     --snapshot <space.json> structure   the structure without any key of the space
    space.py export   --space <name …> --out <file>         a template maintainer's snapshot of any space, outside every project

The plugin and a template are independent. The plugin carries a contract
(orgspec/contract.json): the types, fields, roles and states its scripts handle by meaning.
A snapshot is what a space really has: types, fields with options, roles, the fields a new
work item must fill, states and, for every flow that already has a work item, the nodes
in order with their roles and required form items. Binding says which object of the space
fills each slot; it matches by --map, then what was bound last time, then the identifier
(api_name, role id, the field alias shown on the new-item page), then the name. The binding
itself (.solo-lab/feishu/ids.json) is written by `space.py feishu --apply` only, which the researcher's
own session runs: every session can read a space, one place changes what the ledger trusts.

Only read-only meegle commands are used. A flow chart can only be read from a work item
of that flow (`workflow get-node`), so a flow nobody has used yet is listed without nodes.
Exit codes: 0 fine; 1 the contract check found problems; 2 the command failed.
Python 3.9 standard library only.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import datetime
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import orgspec  # noqa: E402
import project_paths  # noqa: E402

SNAPSHOT_SCHEMA = "solo-lab/space-v1"
IDS_SCHEMA = "solo-lab/ids-v2"
NOT_WORK_ITEMS = {"chart"}          # listed by meta-types, holds no work items
BUILT_IN_FILLED = {"name", "template"}     # a type's own fields the scripts fill in when they make a work item
FIELD_TYPES = {"select": "single-select", "multi_select": "multi-select", "text": "single-line text", "multi_text": "multi-line text", "date": "date",
               "link": "link", "number": "number", "bool": "yes/no", "user": "person"}
# Field type names a space may report for each contract type. A name outside all of them is not judged.
# meta-fields reports multi-line text as text, the same as single-line text, so text passes for multi_text too.
FIELD_TYPE_ALIASES = {"select": {"select", "radio"}, "multi_select": {"multi_select", "multi-select", "checkbox"},
                      "text": {"text", "multi_text", "multi-text", "multi_pure_text", "multi-pure-text"},
                      "multi_text": {"multi_text", "multi-text", "multi_pure_text", "multi-pure-text", "text"},
                      "date": {"date"}, "link": {"link"}, "number": {"number"}, "bool": {"bool", "switch"},
                      "user": {"user"}}
KNOWN_FIELD_TYPES = set().union(*FIELD_TYPE_ALIASES.values())
MAINTAINER = "Tell the template maintainer"
OLD_PROJECT = "Set up by Solo-Lab 1.2.x or earlier: 1.3.0 does not upgrade it, nothing was written. Initialise a new directory instead."


class SpaceError(Exception):
    pass


def old_binding(ids, contract):
    """OLD_PROJECT when ids.json holds a binding made for an older contract, else None. 1.3.0 (contract 5) changes
    the names, the fields and the flows and upgrades no project of 1.2.x or earlier (contract 4 and before): every
    command that reads or writes such a project's space stops, and so does a binding again, which would write this
    contract's version over it. A binding without a version is none yet: ids-v2 has carried it since 1.0.0."""
    v = ((ids or {}).get("meegle") or {}).get("contract_version")
    return OLD_PROJECT if isinstance(v, int) and v < contract.version else None


# What a command prints when the request never reached the service: the connection dropped, the name did not
# resolve, the handshake timed out. Seen with both tools in one bad quarter of an hour (2026-11-27): four reads
# of a binding failed that way, each a different one. A read is asked again; a write is not, it may have arrived.
NOT_REACHED = re.compile(r'(?:http request|dial tcp|(?:Post|Get) "https?://)[^\n]*(?:EOF|no such host|connection reset|connection refused|'
                         r"i/o timeout|handshake timeout)")
READ_TRIES = 3


def read_again(run):
    """run() gives a finished process. Ask again, twice at most, while what it printed says the request never
    reached the service (NOT_REACHED). Returns the last process."""
    for attempt in range(READ_TRIES):
        p = run()
        if p.returncode == 0 or attempt == READ_TRIES - 1 or not NOT_REACHED.search((p.stderr or "") + (p.stdout or "")):
            return p
        time.sleep(1 + 2 * attempt)


def call(argv, timeout=60):
    """Run one read-only meegle command and parse its JSON. Tests replace this function."""
    cmd = ["meegle", *argv, "--format", "json"]
    try:
        p = read_again(lambda: subprocess.run(cmd, capture_output=True, text=True, timeout=timeout))
    except (OSError, subprocess.TimeoutExpired) as e:
        raise SpaceError("%s cannot be run: %s" % (" ".join(cmd[:3]), e))
    if p.returncode != 0:
        raise SpaceError("%s failed (exit code %s): %s" % (" ".join(cmd[:3]), p.returncode, (p.stderr or p.stdout or "")[-300:]))
    try:
        return json.loads(p.stdout) if p.stdout.strip() else {}
    except ValueError:
        raise SpaceError("the output of %s is not JSON" % " ".join(cmd[:3]))


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


# ------------------------------------------------------------- snapshot
def paged(argv, key="list", limit=40):
    """Every item of a paged meta read: meta-fields holds 50 per page, get-node 20."""
    items, page = [], 1
    while page <= limit:
        data = call(argv + ["--page-num", str(page)])
        batch = data.get(key) or []
        items.extend(batch)
        if not batch or not (data.get("pagination") or {}).get("has_more"):
            return items, data
        page += 1
    raise SpaceError("%s: %d pages were read, and there are more" % (" ".join(argv[:2]), limit))


def field_record(f):
    rec = {"field_key": f.get("field_key"), "name": f.get("field_name"), "field_type": f.get("field_type")}
    if f.get("option"):
        rec["options"] = [{"id": str(o.get("option_id")), "name": o.get("option_name")} for o in f["option"]]
    return rec


def ordered(nodes):
    """Nodes in flow order: each one after the nodes it follows (the flows here are straight lines)."""
    by_key = {n["key"]: n for n in nodes}
    left, out = dict(by_key), []
    while left:
        ready = [k for k, n in left.items() if not [p for p in n["prev"] if p in left]]
        if not ready:                                   # a cycle: keep what the space gave
            out += list(left.values())
            break
        for k in ready:
            out.append(left.pop(k))
    return out


def node_record(n):
    basic, people = n.get("basic") or {}, n.get("assignees") or {}
    forms = [f for f in n.get("form_items") or [] if isinstance(f, dict) and f.get("field_key")]
    return {"key": basic.get("node_key"), "name": basic.get("name"),
            "prev": list(basic.get("pre_node_keys") or []), "next": list(basic.get("next_node_keys") or []),
            "roles": sorted((people.get("role_assignees") or {}).keys()),
            "required": [{"field_key": f["field_key"], "name": f.get("field_name"), "field_type": f.get("field_type")}
                         for f in forms if f.get("is_required")],
            "optional": [{"field_key": f["field_key"], "name": f.get("field_name"), "field_type": f.get("field_type")}
                         for f in forms if not f.get("is_required")]}


def read_flow(key, type_key, flow_name):
    """One flow's nodes, read from the newest work item of that flow; None when it has none yet.

    A work item keeps the version of the flow it was made with: after the flow is changed in the space, only items
    made since (or upgraded on the web page) go by the new one. So the newest item is asked for by name; left to
    itself the query returns them in no particular order (seen on the template space, 2026-11-28). Newest is by
    start_time, the time the item was made (creation time; time raised on the built-in issue type): a query shows only its
    day but sorts by the full time. Work item IDs do not grow with it: on the template space an item made two
    minutes after another had the smaller ID, and sorting by ID read a changed flow from the older one (2026-12-18)."""
    mql = "SELECT `work_item_id` FROM `%s`.`%s` WHERE `template` = '%s' ORDER BY `start_time` DESC LIMIT 1" % (
        key, type_key, flow_name.replace("\\", "\\\\").replace("'", "\\'"))
    data = call(["workitem", "query", "--project-key", key, "--mql", mql])
    groups = data.get("data") if isinstance(data, dict) else None
    item = None
    for group in (groups or {}).values():
        for rec in group or []:
            for f in rec.get("moql_field_list") or []:
                if f.get("key") == "work_item_id":
                    item = (f.get("value") or {}).get("long_value")
    if not item:
        return None
    try:
        nodes, last = paged(["workflow", "get-node", "--project-key", key, "--work-item-id", str(item)])
    except SpaceError as e:
        if re.search(r"NotWorkflowMode|not workflow mode", str(e)):     # a state flow (1.1.6): it has states, no nodes
            return {"read_from": str(item), "mode": "state", "nodes": None}
        raise
    return {"read_from": str(item), "version": (last.get("workflow_template") or {}).get("template_version"),
            "nodes": ordered([node_record(n) for n in nodes])}


def read_type(key, t, state_flow=False):
    type_key = t["type_key"]
    fields, _ = paged(["workitem", "meta-fields", "--project-key", key, "--work-item-type", type_key])
    roles, _ = paged(["workitem", "meta-roles", "--project-key", key, "--work-item-type", type_key])
    create = call(["workitem", "meta-create-fields", "--project-key", key, "--work-item-type", type_key])
    rec = {"name": t.get("name"), "api_name": t.get("api_name"), "fields": [], "roles": [], "create_fields": [],
           "states": [], "flows": {}}
    alias = {}
    for c in create.get("FieldConfList") or []:
        if c.get("field_alias"):
            alias[c.get("field_key")] = c["field_alias"]
        rec["create_fields"].append({"field_key": c.get("field_key"), "name": c.get("field_name"),
                                     "required": c.get("is_required") == 1})
    for f in fields:
        if f.get("field_key") == "work_item_status":
            rec["states"] = [{"id": str(o.get("option_id")), "name": o.get("option_name")} for o in f.get("option") or []]
        elif f.get("field_key") == "template":
            for o in f.get("option") or []:
                rec["flows"][str(o.get("option_id"))] = {"name": o.get("option_name")}
        one = field_record(f)
        if one["field_key"] in alias:
            one["alias"] = alias[one["field_key"]]
        rec["fields"].append(one)
    rec["roles"] = [{"role_id": r.get("role_id"), "role_name": r.get("role_name")} for r in roles]
    for flow in rec["flows"].values():
        got = read_flow(key, type_key, flow["name"])
        # No work item to read it from says nothing of how the type moves: one the contract has as a state flow
        # is taken for one (1.1.6), so that a space made from the template is not told to register an item first.
        flow.update(got or ({"mode": "state", "nodes": None} if state_flow else {"nodes": None}))
    return type_key, rec


def snapshot(project, wanted=None, workers=4, state_flows=()):
    """What the space has. project: {project_key, simple_name, name}. wanted(type) says which
    enabled types to read in full; by default every type that can hold work items. state_flows: the system
    identifiers of the types the contract has as state flows (state_flows_of)."""
    key = project["project_key"]
    types = call(["workitem", "meta-types", "--project-key", key]).get("list") or []
    snap = {"schema": SNAPSHOT_SCHEMA, "project_key": key, "simple_name": project.get("simple_name"),
            "space_name": project.get("name") or project.get("space_name"), "read_at": now(),
            "types": {}, "disabled_types": [], "other_types": []}
    read = []
    for t in types:
        if t.get("is_disable") == 1:
            snap["disabled_types"].append({"name": t.get("name"), "api_name": t.get("api_name"), "type_key": t.get("type_key")})
        elif t.get("type_key") in NOT_WORK_ITEMS or (wanted and not wanted(t)):
            snap["other_types"].append({"name": t.get("name"), "api_name": t.get("api_name"), "type_key": t.get("type_key")})
        else:
            read.append(t)
    with ThreadPoolExecutor(max_workers=workers) as pool:        # independent read-only requests
        snap["types"] = dict(pool.map(lambda t: read_type(key, t, t.get("api_name") in state_flows), read))
    return snap


def wanted_by(contract, maps=None, old=None):
    """Read in full only the types that can fill a type slot: by identifier, name, --map or
    the binding made last time (old)."""
    names = set(contract.types()) | {contract.name("types", t) for t in contract.types()} | {contract.space_type(t) for t in contract.types()}
    names |= {v for k, v in (maps or {}).items() if "." not in k}
    names |= {t.get("type_key") for t in ((old or {}).get("types") or {}).values()}
    names.discard(None)
    return lambda t: bool(names & {t.get("api_name"), t.get("name"), t.get("type_key")})


def state_flows_of(contract):
    """The system identifiers of the space types the contract has as state flows."""
    return {contract.space_type(t) for t in contract.types() if contract.state_flow(t) is not None}


# ---------------------------------------------------------------- lookup
def type_of(snap, type_key):
    return (snap.get("types") or {}).get(type_key) or {}


def field_of(snap, type_key, ref):
    """A field of a type by field_key, alias or name; None when there is none or the name is not unique."""
    fields = type_of(snap, type_key).get("fields") or []
    for attr in ("field_key", "alias", "name"):
        hits = [f for f in fields if f.get(attr) == ref]
        if len(hits) == 1:
            return hits[0]
    return None


def flow_of(snap, type_key, ref=None):
    """(template id, flow) by id or name; the only flow when ref is None and the type has one."""
    flows = type_of(snap, type_key).get("flows") or {}
    if ref is None:
        return next(iter(flows.items())) if len(flows) == 1 else (None, None)
    for tid, flow in flows.items():
        if str(ref) in (tid, flow.get("name")):
            return tid, flow
    return None, None


# --------------------------------------------------------------- binding
def parse_maps(contract, items):
    """--map <type slot>=<type name> / <type slot>.<field slot>=<field name>: what the researcher pointed at by hand."""
    maps = {}
    for item in items or []:
        key, sep, value = item.partition("=")
        key, value = key.strip(), value.strip()
        wid, _, fid = key.partition(".")
        ok = sep and value and wid in contract.types() and (not fid or fid in contract.slots(wid, "fields"))
        if not ok:
            raise SpaceError("--map takes <type slot>=<type name in the space> or <type slot>.<field slot>=<field name in the space>: %s" % item)
        maps[key] = value
    return maps


def bind(contract, snap, old=None, maps=None):
    """Fill the contract's slots from a snapshot. Returns (binding, problems): binding is
    {types, field_keys, roles, states} keyed by slot; problems are [object, problem, what to do] rows.
    A slot is matched by --map, else by what was bound last time while it still exists, else
    by its identifier, else by its name; exactly one object must match."""
    old, maps = old or {}, maps or {}
    space = snap.get("types") or {}
    out = {"types": {}, "field_keys": {}, "roles": {}, "states": {}}
    problems = []
    for wid in contract.types():
        want = contract.name("types", wid)
        asked, kept = maps.get(wid), ((old.get("types") or {}).get(wid) or {}).get("type_key")
        if asked:
            hits = [k for k, t in space.items() if asked in (k, t.get("name"), t.get("api_name"))]
        elif kept in space:
            hits = [kept]
        else:
            hits = [k for k, t in space.items() if t.get("api_name") == contract.space_type(wid)] or \
                   [k for k, t in space.items() if t.get("name") == want]
        if len(hits) != 1:
            off = [t for t in snap.get("disabled_types") or [] if contract.space_type(wid) == t.get("api_name") or want == t.get("name")]
            if off:
                problems.append([want, "this type is disabled in the space", "enable “%s” under the work item management of the space's configuration" % (off[0].get("name") or want)])
            elif hits:
                problems.append([want, "the space has %d types that fit" % len(hits), "say which one with `--map %s=<type_key>`" % wid])
            else:
                problems.append([want, "no type is found as “%s”" % asked if asked else "the space does not have this type",
                                 "%s: the template has to have the type “%s”; when it is there under another name, say so with `--map %s=<type name in the space>`" % (MAINTAINER, want, wid)])
            continue
        t = space[hits[0]]
        out["types"][wid] = {"type_key": hits[0], "api_name": t.get("api_name"), "name": t.get("name")}
        _bind_fields(contract, wid, t, old, maps, out, problems)
        _bind_roles(contract, wid, t, old, out, problems)
        _bind_states(contract, wid, t, old, out, problems)
    return out, problems


def _bind_fields(contract, wid, t, old, maps, out, problems):
    custom = [f for f in t.get("fields") or [] if str(f.get("field_key") or "").startswith("field_")]
    by_key = {f["field_key"]: f for f in custom}
    for slot in contract.slots(wid, "fields"):
        d, name = contract.field(slot), contract.name("fields", slot, wid)
        label = "%s, field “%s”" % (contract.name("types", wid), name)
        asked, kept = maps.get("%s.%s" % (wid, slot)), ((old.get("field_keys") or {}).get(wid) or {}).get(slot)
        if asked:
            hits = [f for f in custom if asked in (f["field_key"], f.get("name"))]
        elif kept in by_key:
            hits = [by_key[kept]]
        else:
            hits = [f for f in custom if f.get("alias") == slot] or [f for f in custom if f.get("name") == name]
        if not hits:
            problems.append([label, "no field is found as “%s”" % asked if asked else "the space does not have it",
                             "%s: this type has to have the %s field “%s”; when it is there under another name, say so with `--map %s.%s=<field name in the space>`" % (
                                 MAINTAINER, FIELD_TYPES.get(d["type"], d["type"]), name, wid, slot)])
            continue
        if len(hits) > 1:
            problems.append([label, "%d fields fit (%s)" % (len(hits), ", ".join(f["field_key"] for f in hits)),
                             "say which one with `--map %s.%s=<field_key>`" % (wid, slot)])
            continue
        f = hits[0]
        got = f.get("field_type")
        if got in KNOWN_FIELD_TYPES and got not in FIELD_TYPE_ALIASES.get(d["type"], {got}):
            problems.append([label, "its type in the space is %s, and the contract has %s" % (got, FIELD_TYPES.get(d["type"], d["type"])),
                             "%s: change it to the right type, or make another field and point to that one" % MAINTAINER])
            continue
        out["field_keys"].setdefault(wid, {})[slot] = f["field_key"]
        have = [o.get("name") for o in f.get("options") or []]
        missing = [o for o in contract.option_names(slot) if o not in have]
        if missing:
            problems.append([label, "options missing: %s" % ", ".join(missing),
                             "%s: add these options in the space; there now: %s" % (MAINTAINER, ", ".join(have) or "none")])


def _bind_roles(contract, wid, t, old, out, problems):
    roles = t.get("roles") or []
    ids = {r.get("role_id") for r in roles}
    for slot in contract.slots(wid, "roles"):
        name, given = contract.name("roles", slot, wid), contract.role_id(wid, slot)
        kept = ((old.get("roles") or {}).get(wid) or {}).get(slot)
        hits = [kept] if kept in ids else ([given] if given in ids else [r["role_id"] for r in roles if r.get("role_name") == name])
        if len(hits) != 1:
            problems.append(["%s, role “%s”" % (contract.name("types", wid), name),
                             "the space does not have it" if not hits else "%d roles have this name" % len(hits),
                             "%s: this type has to have the role “%s” (role id %s)%s" % (
                                 MAINTAINER, name, given, ". It comes with the built-in issue type: do not make a new one, and do not delete it" if given != slot else "")])
            continue
        out["roles"].setdefault(wid, {})[slot] = hits[0]


def _bind_states(contract, wid, t, old, out, problems):
    """A state slot by what was bound last time while its id is still there, else by name: the reference
    template's name first, then the names the state had in earlier templates (Contract.names)."""
    states = t.get("states") or []
    by_id = {s["id"]: s for s in states}
    named = lambda n: [s for s in states if s.get("name") == n]  # noqa: E731
    given = (contract.state_flow(wid) or {}).get("states") or {}    # a state flow names its states by their ids
    for slot in contract.slots(wid, "states"):
        names = contract.names("states", slot)
        kept = (((old.get("states") or {}).get(wid) or {}).get(slot) or {}).get("id")
        if slot in given:
            hits, names = ([by_id[given[slot]]] if given[slot] in by_id else []), [given[slot]]
        else:
            hits = [by_id[kept]] if kept in by_id else next((named(n) for n in names if named(n)), [])
        if len(hits) != 1:
            problems.append(["%s, state “%s”" % (contract.name("types", wid), names[0]),
                             "the space does not have it" if not hits else "%d states have this name" % len(hits),
                             "%s: the flow of this type has to have the state %s; there now: %s" % (
                                 MAINTAINER, " or ".join("“%s”" % n for n in names),
                                 ", ".join(s.get("name") or "" for s in states) or "none")])
            continue
        out["states"].setdefault(wid, {})[slot] = {"id": hits[0]["id"], "name": hits[0].get("name")}


# ----------------------------------------------------------------- check
def check_fields(contract, wid, t, keys):
    """A type of the template has the fields of its slots, by the names of the term file, and no other of its own (1.3.0): what nothing
    reads is nothing to fill in. [(what is different, what the template does about it)]. A slot without a field is a problem of the binding."""
    wanted = {slot: contract.name("fields", slot, wid) for slot in keys}
    own = {f["field_key"]: f["name"] for f in t.get("fields") or [] if str(f.get("field_key") or "").startswith("field_")}
    return [("has the field “%s”, which is no slot of the contract" % name, "take it out") for key, name in own.items() if key not in keys.values()] + [
        ("calls the field “%s” “%s”" % (wanted[slot], own[key]), "give it the name of the glossary") for slot, key in keys.items() if key in own and own[key] != wanted[slot]]


def check(contract, snap, binding, template=False):
    """Problems the binding does not show: what the flows must look like for the scripts to
    drive them. Returns (problems, notes); notes do not fail the check. template: the space is looked at as the template, whose fields
    are those of the contract to the letter. A project may add fields to its space and call them something else: there it is a note."""
    problems, notes = [], []
    arch = contract.flow["archive_node"]
    for wid, slot in (binding.get("types") or {}).items():
        t = type_of(snap, slot["type_key"])
        cn = contract.name("types", wid)
        # 1.2.0: a type's own fields (priority, description, ...) are hidden from its new-item page, but the name and the flow the
        # scripts fill in. The CLI reads the fields the page requires; the others are looked at on the web page.
        own = [c["name"] for c in t.get("create_fields") or []
               if not str(c.get("field_key") or "").startswith("field_") and c.get("field_key") not in BUILT_IN_FILLED]
        if own:
            notes.append("the new-item page of %s shows “%s”, built into the type. %s: hide it on that page" % (cn, "”, “".join(own), MAINTAINER))
        for what, change in check_fields(contract, wid, t, (binding.get("field_keys") or {}).get(wid) or {}):
            if template:
                problems.append([cn, what, "%s: %s" % (MAINTAINER, change)])
            else:
                notes.append("%s %s: the scripts go by the binding" % (cn, what))
        role_ids = set(((binding.get("roles") or {}).get(wid) or {}).values())
        scribe = ((binding.get("roles") or {}).get(wid) or {}).get(arch["role"])
        sf = contract.state_flow(wid)
        if sf is not None:                               # a state flow: the states the scripts move through, nothing of nodes
            have = {s["id"] for s in t.get("states") or []}
            lacking = [s for s in list(sf.get("resolve_via") or []) + [sf.get("reopen_to")] if s and s not in have]
            if lacking:
                problems.append([cn, "the state flow does not have the state %s" % ", ".join(lacking), "%s: this type uses the states and transitions built into the space: do not change or delete them" % MAINTAINER])
            if any(f.get("nodes") is not None for f in (t.get("flows") or {}).values()):     # read from a work item: it has nodes
                problems.append([cn, "this type is a node flow in the space, and a state flow in the contract", "%s: this type has to use a state flow, the scripts move it by its states" % MAINTAINER])
            continue
        if not t.get("flows"):
            problems.append([cn, "no flow could be read", "%s: this type has to use node flows, at least one" % MAINTAINER])
        for tid, flow in (t.get("flows") or {}).items():
            what = "%s, flow “%s”" % (cn, flow.get("name"))
            nodes = flow.get("nodes")
            if nodes is None:
                notes.append("%s has no work item yet, so its steps cannot be read; read the space again once the first one is registered" % what)
                continue
            ends = [n for n in nodes if not n["next"]]
            if len(ends) != 1 or (scribe and ends[0]["roles"] != [scribe]):
                problems.append([what, "exactly one step has to be the last, and its acceptor has to be “%s”" % contract.name("roles", arch["role"]),
                                 "%s: every flow ends with the archive step, which the %s confirms" % (MAINTAINER, contract.name("roles", arch["role"]))])
            for n in nodes:
                unknown = [r for r in n["roles"] if r not in role_ids]
                if unknown:
                    problems.append(["%s, step “%s”" % (what, n.get("name")), "its acceptor %s is not in the contract" % ", ".join(unknown),
                                     "%s: give the step a role of the contract as its acceptor, or add a slot for the role to the contract" % MAINTAINER])
                if len(n["roles"]) != 1:
                    problems.append(["%s, step “%s”" % (what, n.get("name")), "it has to have exactly one acceptor, and has %d" % len(n["roles"]),
                                     "%s: tie one role to each step" % MAINTAINER])
        keys = set(((binding.get("field_keys") or {}).get(wid) or {}).values())
        outside = [c["name"] for c in t.get("create_fields") or []
                   if c.get("required") and str(c.get("field_key") or "").startswith("field_") and c["field_key"] not in keys]
        if outside:
            notes.append("the new-item page of %s requires “%s”, which the contract does not have: pass it by field name with --set when you register" % (cn, "”, “".join(outside)))
    # 1.1.0: a same-team request starts with the plan. The task session it is handed to uploads one, and the coordinator that sent it confirms
    # the first node, whose form requires the plan: this is where the middle rank a sequence no longer has decided the method.
    gate = contract.flow.get("plan_gate") or {}
    held = gate.get("type")
    if held in (binding.get("types") or {}):
        t = type_of(snap, binding["types"][held]["type_key"])
        key = ((binding.get("field_keys") or {}).get(held) or {}).get(gate["field"])
        role = ((binding.get("roles") or {}).get(held) or {}).get(gate["role"])
        for flow in (t.get("flows") or {}).values():
            first = next((n for n in flow.get("nodes") or [] if not n["prev"]), None)
            if key and role and first and (first["roles"] != [role] or key not in [r["field_key"] for r in first["required"]]):
                problems.append(["%s, flow “%s”, first step “%s”" % (contract.name("types", held), flow.get("name"), first.get("name")),
                                 "its acceptor has to be “%s”, and the step has to require “%s” before it can be finished: the session that takes the request on hands in its plan first, and starts only once the sender has confirmed it" % (
                                     contract.name("roles", gate["role"]), contract.name("fields", gate["field"])),
                                 "%s: set the acceptor of this step to “%s”, and make “%s” required in its completion form" % (
                                     MAINTAINER, contract.name("roles", gate["role"]), contract.name("fields", gate["field"]))])
    main = contract.main_line()
    if main in (binding.get("types") or {}):
        t = type_of(snap, binding["types"][main]["type_key"])
        keys = (binding.get("field_keys") or {}).get(main) or {}
        every = list((t.get("flows") or {}).values())
        flows = [f for f in every if f.get("nodes")]
        for rule, slot in (("the freeze after the sign-off", contract.flow["freeze"]["sealed_by"]), ("the check before the conclusion", contract.flow["freeze"]["checked_before"])):
            key = keys.get(slot)
            held = any(key in [r["field_key"] for r in n["required"]] for f in flows for n in f["nodes"])
            if key and flows and not held and len(flows) == len(every):      # a flow not read yet may be the one that holds it
                problems.append(["%s, field “%s”" % (contract.name("types", main), contract.name("fields", slot)),
                                 "no step requires it, so %s cannot be done" % rule,
                                 "%s: make it required in the completion form of its step" % MAINTAINER])
        # 1.2.0: the fields the signature freezes are filled in by the time it is given: once it is, they are changed
        # through a rollback only. A flow without the signature (General) freezes nothing.
        seal = contract.flow["freeze"]["sealed_by"]
        sealed = keys.get(seal)
        for f in flows if sealed else []:
            at = next((i for i, n in enumerate(f["nodes"]) if sealed in [r["field_key"] for r in n["required"]]), None)
            if at is None:
                continue
            before = {r["field_key"] for n in f["nodes"][:at + 1] for r in n["required"]}
            sign = f["nodes"][at].get("name")
            for slot in contract.flow["freeze"].get("fields") or []:
                if keys.get(slot) and keys[slot] not in before:
                    problems.append(["%s, flow “%s”, field “%s”" % (contract.name("types", main), f.get("name"), contract.name("fields", slot)),
                                     "after the %s it can no longer change, so it has to be required at “%s” or at a step before it" % (contract.name("fields", seal), sign),
                                     "%s: make it required in the completion form of “%s” or of a step before it" % (MAINTAINER, sign)])
        # 1.2.0 (Algorithm, 12-18): every step of a project task has a state of the same name. Only the names: which state
        # a node puts an item in (its state rule) is not in what the CLI reads. The archive node has none: while it is
        # in progress the item is finished, and the state it is in once the node is done is a slot, bound by its own name.
        states = {s.get("name") for s in t.get("states") or []}
        for f in flows:
            for n in f["nodes"]:
                if n.get("key") != arch["key"] and n.get("name") not in states:
                    problems.append(["%s, flow “%s”, step “%s”" % (contract.name("types", main), f.get("name"), n.get("name")),
                                     "no state has the same name",
                                     "%s: add a state called “%s”, as the step is, or rename one to it, then point the state rule of this step to it" % (MAINTAINER, n.get("name"))])
        problems += check_relay(contract, keys, (binding.get("roles") or {}).get(main) or {}, flows, len(flows) == len(every))
    return problems, notes


def check_relay(contract, keys, roles, flows, all_read):
    """1.3.0: the General flow, for work that is not an experiment. Scripts know its steps by their forms, roles and places
    (the contract's flow.relay), so a step set wrong on the web page would show only once a task gets there. Held to here:
    one step requires the code spec and is Product's; two steps come before it, the sender's, known by their place alone;
    the three roles of the task's roster have a step each, in order; and the template has such a flow. No other flow may
    require the code spec. keys and roles are the main-line type's in the binding, which names what the space lacks:
    without that nothing is judged."""
    relay = contract.flow["relay"]
    spec, issuer, product = keys.get(relay["spec"]), roles.get("issuer"), roles.get("product")
    roster = [roles.get(slot) for slot in relay["roster"]]
    if not flows or None in (spec, issuer, product, *roster):
        return []
    title, field = contract.name("types", contract.main_line()), "“%s”" % contract.name("fields", relay["spec"])
    role = {rid: "“%s”" % contract.name("roles", slot) for slot, rid in roles.items()}
    names = lambda nodes: ", ".join("“%s”" % n.get("name") for n in nodes)  # noqa: E731
    asks = lambda n: spec in [r["field_key"] for r in n["required"]]  # noqa: E731
    asking = [f for f in flows if any(asks(n) for n in f["nodes"])]
    staffed = [f for f in flows if any(set(n["roles"]) & set(roster) for n in f["nodes"])]
    # The flow meant has both marks. Set up wrong it may lack one: the form's, or else the roles', and then the step is Product's.
    found = [f for f in asking if f in staffed] or staffed or [
        f for f in asking if any(asks(n) and n["roles"] == [product] for n in f["nodes"])]
    problems = []
    for f in asking:
        if f not in found:
            at = names(n for n in f["nodes"] if asks(n))
            problems.append(["%s, flow “%s”, step %s" % (title, f.get("name"), at),
                             "it must not require %s: only the flow for work that is not an experiment does" % field,
                             "%s: make %s optional in the completion form of %s" % (MAINTAINER, field, at)])
    if not found and all_read:                                             # a flow not read yet may be the one
        problems.append([title, "no flow has a step of %s that requires %s: work that is not an experiment has no flow to go through" % (
            role[product], field), "%s: add the flow “%s”" % (MAINTAINER, contract.spec.term("flow", "general"))])
    for f in found:
        nodes, what = f["nodes"], "%s, flow “%s”" % (title, f.get("name"))
        at = [n for n in nodes if asks(n)]
        before = nodes[:nodes.index(at[0])] if at else []
        own = names(n for n in nodes if n["roles"] == [product]) or "the step of %s" % role[product]
        only = "%s: require %s in the completion form of %s, and of no other step" % (MAINTAINER, field, own)
        if len(at) != 1:
            problems.append([what, "exactly one step has to require %s; now: %s" % (field, names(at) or "none"), only])
        elif len(before) != 2 and at[0]["roles"] != [product]:             # the wrong form requires it: the steps are right
            problems.append(["%s, step %s" % (what, names(at)), "it requires %s, which only the step of %s may require" % (field, role[product]), only])
        elif len(before) != 2:
            problems.append(["%s, step %s" % (what, names(at)),
                             "exactly two steps have to come before the step that requires %s; now: %s" % (field, names(before) or "none"),
                             "%s: put the two steps of %s before %s, and no other step" % (MAINTAINER, role[issuer], names(at))])
        else:
            for n, rid in zip(before + at, (issuer, issuer, product)):
                if n["roles"] != [rid]:
                    problems.append(["%s, step %s" % (what, names([n])), "its acceptor has to be %s" % role[rid],
                                     "%s: set the acceptor of %s to %s" % (MAINTAINER, names([n]), role[rid])])
        held = [(n, rid) for n in nodes for rid in n["roles"] if rid in roster]
        if [rid for _, rid in held] != roster:
            problems.append([what, "%s, %s and %s each have to be the acceptor of one step, in this order; now: %s" % (
                *(role[rid] for rid in roster), ", ".join("%s has %s" % (names([n]), role[rid]) for n, rid in held) or "none"),
                "%s: give each of the three one step: the first of the three steps to %s, the second to %s, the third to %s" % (
                    MAINTAINER, *(role[rid] for rid in roster))])
    return problems


def diff(old, new):
    """What changed between two snapshots of a space, as lines for a person."""
    lines = []
    a, b = old.get("types") or {}, new.get("types") or {}
    for key in sorted(set(a) | set(b)):
        name = (b.get(key) or a.get(key)).get("name")
        if key not in b:
            lines.append("the type “%s” is gone (or disabled)" % name)
            continue
        if key not in a:
            lines.append("there is a new type “%s”" % name)
            continue
        for label, attr, ident, show in (("fields", "fields", "field_key", "name"), ("roles", "roles", "role_id", "role_name"),
                                         ("states", "states", "id", "name")):
            x = {i[ident]: i for i in a[key].get(attr) or []}
            y = {i[ident]: i for i in b[key].get(attr) or []}
            gone, more = [x[k][show] for k in x if k not in y], [y[k][show] for k in y if k not in x]
            renamed = ["%s→%s" % (x[k][show], y[k][show]) for k in x if k in y and x[k][show] != y[k][show]]
            if gone:
                lines.append("%s: %s gone: %s" % (name, label, ", ".join(gone)))
            if more:
                lines.append("%s: %s added: %s" % (name, label, ", ".join(more)))
            if renamed:
                lines.append("%s: %s renamed: %s" % (name, label, ", ".join(renamed)))
            if attr == "fields":
                for k in x:
                    if k in y and [o["name"] for o in x[k].get("options") or []] != [o["name"] for o in y[k].get("options") or []]:
                        lines.append("%s: the options of the field “%s” changed" % (name, y[k][show]))
        fa, fb = a[key].get("flows") or {}, b[key].get("flows") or {}
        for tid in sorted(set(fa) | set(fb)):
            fname = (fb.get(tid) or fa.get(tid)).get("name")
            if tid not in fb or tid not in fa:
                lines.append("%s: %s the flow “%s”" % (name, "lost" if tid not in fb else "gained", fname))
                continue
            na, nb = fa[tid].get("nodes"), fb[tid].get("nodes")
            if na is None or nb is None:
                continue
            shape = lambda ns: [(n["key"], n["roles"], sorted(r["field_key"] for r in n["required"])) for n in ns]  # noqa: E731
            if shape(na) != shape(nb):
                lines.append("%s: the steps, the acceptors or the required fields of the flow “%s” changed" % (name, fname))
    return lines


# -------------------------------------------------------------- markdown
def flows_md(snap, binding=None, types=None):
    """The flows as node, acceptor and output tables: what .solo-lab/org/phases.md and space.md show."""
    lines = []
    for type_key, t in (snap.get("types") or {}).items():
        if types is not None and type_key not in types:
            continue
        role_name = {r["role_id"]: r["role_name"] for r in t.get("roles") or []}
        for tid, flow in (t.get("flows") or {}).items():
            title = t["name"] if len(t["flows"]) == 1 else "%s: %s" % (t["name"], flow.get("name"))
            lines += ["### %s" % title, ""]
            if flow.get("mode") == "state":
                lines += ["A state flow, without steps: its states are in the line “States” of this type below.", ""]
                continue
            if flow.get("nodes") is None:
                lines += ["This flow has no work item yet, so its steps cannot be read; read the space again once the first one is registered.", ""]
                continue
            rows = [[str(i), n.get("name"), ", ".join(role_name.get(r, r) for r in n["roles"]) or "none",
                     ", ".join(r.get("name") or r["field_key"] for r in n["required"]) or "none"]
                    for i, n in enumerate(flow["nodes"], 1)]
            lines += [orgspec.md_table(["No.", "Step", "Acceptor", "Required to finish it"], rows), ""]
    return "\n".join(lines)


# .solo-lab/org/phases.md. Kept here and not under scaffold/: the project's copy of space.py writes it as well, and
# scaffold/ is where the plugin is installed only.
PHASES = """# The flows of a project task

> Read from the Feishu space by `space.py snapshot --apply` (reading the space again) and `space.py feishu --apply` (binding). Do not change it by hand: a change is overwritten the next time. What the space says holds: when the flow in the template changed, read it again with `python3.12 -I .claude/solo-lab/bin/space.py snapshot --target . --apply`. At which step a project task is, and what that step still lacks, read with `python3.12 -I .claude/solo-lab/bin/ledger.py next <work item ID>`; the project tasks that are not archived are listed by `ledger.py query tasks`.

{flows}

## How it moves on

{rules}
"""


def phases_md(spec, snap=None, binding=None):
    """.solo-lab/org/phases.md: the flows of the main-line type as the space has them, and the rules for moving a
    project task along. Before the space is bound there is nothing to show; init, `space.py feishu --apply` and
    `space.py snapshot --apply` write it again from the snapshot."""
    main = (((binding or {}).get("types") or {}).get(orgspec.Contract(spec).main_line()) or {}).get("type_key")
    flows = flows_md(snap, types=[main]) if snap and main else ""
    return PHASES.format(
        flows=flows or "The flows in the space are not read yet. Once the Feishu space is bound, the flows of a project task are listed here; the steps of a flow, who accepts them and what they require "
                       "are written in only after its first project task is registered and the scribe has read the space again (`space.py snapshot --apply`).",
        rules=spec.task_rules())


def to_markdown(snap, contract=None, binding=None):
    lines = ["# Structure of the space: %s" % (snap.get("space_name") or snap["project_key"]), "",
             "> Read at %s, by `space.py snapshot`; do not change it by hand. The steps of each flow come from one of its work items; "
             "go by field_key when you write a work item. Read the space again when its configuration has changed." % snap.get("read_at"), ""]
    if snap.get("disabled_types"):
        lines += ["Disabled types: %s." % ", ".join(t["name"] for t in snap["disabled_types"]), ""]
    if contract is not None and binding is not None:
        lines += ["## What the slots of the contract are bound to", "", binding_md(contract, snap, binding), ""]
    lines += ["## Flows", "", flows_md(snap)]
    for type_key, t in (snap.get("types") or {}).items():
        lines += ["## %s (`%s`, `%s`)" % (t["name"], t.get("api_name"), type_key), ""]
        if t.get("roles"):
            lines += ["Roles: " + ", ".join("%s (`%s`)" % (r["role_name"], r["role_id"]) for r in t["roles"]), ""]
        if t.get("states"):
            lines += ["States: " + ", ".join(s["name"] for s in t["states"]), ""]
        must = [c["name"] for c in t.get("create_fields") or [] if c.get("required")]
        lines += ["Required on the new-item page: " + (", ".join(must) or "none"), ""]
        rows = [[f["name"], "`%s`" % f["field_key"], f.get("field_type") or "", ", ".join(o["name"] for o in f.get("options") or [])]
                for f in t.get("fields") or []]
        lines += [orgspec.md_table(["Field", "field_key", "Type", "Options"], rows), ""]
    return "\n".join(lines)


def structure_md(snap):
    """A template's structure for its own documentation: names, identifiers a builder types in
    (system identifier, role id, node id), field types and options; none of the space's keys."""
    lines = []
    for t in (snap.get("types") or {}).values():
        role_name = {r["role_id"]: r["role_name"] for r in t.get("roles") or []}
        lines += ["## %s (system identifier `%s`)" % (t["name"], t.get("api_name")), "",
                  "- Roles: %s" % (", ".join("%s (`%s`)" % (r["role_name"], r["role_id"]) for r in t.get("roles") or []) or "none"),
                  "- States: %s" % ", ".join(s["name"] for s in t.get("states") or []),
                  "- Required on the new-item page: %s" % (", ".join(c["name"] for c in t.get("create_fields") or [] if c.get("required")) or "none"), ""]
        steps = {}
        for flow in (t.get("flows") or {}).values():
            many = len(t["flows"]) > 1
            lines += ["### Flow%s" % (": " + flow["name"] if many else ""), ""]
            if flow.get("mode") == "state":
                lines += ["A state flow, without steps.", ""]
                continue
            if flow.get("nodes") is None:
                lines += ["This flow has no work item yet, so its steps cannot be read.", ""]
                continue
            rows = []
            for i, n in enumerate(flow["nodes"], 1):
                rows.append([str(i), n.get("name"), "`%s`" % n["key"],
                             ", ".join("%s (`%s`)" % (role_name.get(r, r), r) for r in n["roles"]),
                             ", ".join(r.get("name") or "" for r in n["required"]) or "none"])
                for r in n["required"]:
                    steps.setdefault(r["field_key"], []).append((flow["name"] + "·" if many else "") + (n.get("name") or ""))
            lines += [orgspec.md_table(["No.", "Step", "Node ID", "Acceptor", "Required to finish it"], rows), ""]
        must = {c["field_key"] for c in t.get("create_fields") or [] if c.get("required")}
        rows = [[f["name"], f.get("field_type") or "", ", ".join(o["name"] for o in f.get("options") or []),
                 "yes" if f["field_key"] in must else "", ", ".join(steps.get(f["field_key"], []))]
                for f in t.get("fields") or [] if str(f.get("field_key") or "").startswith("field_")]
        lines += ["### Fields", "", orgspec.md_table(["Field", "Type", "Options", "Required on the new-item page", "Required at the step"], rows), ""]
    return "\n".join(lines)


def binding_md(contract, snap, binding):
    rows = []
    for wid in contract.types():
        slot = (binding.get("types") or {}).get(wid)
        counts = ["%d / %d" % (len((binding.get(k) or {}).get(wid) or {}), len(contract.slots(wid, kind)))
                  for k, kind in (("field_keys", "fields"), ("roles", "roles"), ("states", "states"))]
        rows.append([contract.name("types", wid), "%s (`%s`)" % (slot["name"], slot["type_key"]) if slot else "not bound"]
                    + (counts if slot else ["—"] * 3))
    return orgspec.md_table(["Type slot", "Type in the space", "Fields", "Roles", "States"], rows)


def binding_doc(spec, contract, ids, snap, problems=None, notes=(), changes=(), switch=(), seqs=None):
    """.solo-lab/feishu/binding.md: which object of the space fills each slot of the contract, what is
    missing, and the knowledge-base nodes and read-back values the project still needs. space.py feishu
    writes it when it binds (switch: the lines of its change of space section). Binding comes before the scribe builds
    the nodes and before any flow has a work item to be read from, so snapshot --apply writes it again once bound."""
    m = ids.get("meegle") or {}
    lines = ["# Binding and what is missing", "",
             "> Made by `space.py feishu` (binds) and `space.py snapshot --apply` (reads the space again). The types, fields, roles and states the plugin handles by their meaning are in the contract (`.claude/solo-lab/orgspec/contract.json`); "
             "this file says which object of the space each slot is bound to. Flows, steps and required fields are not here: the space decides them, and what was read of them is in `.solo-lab/feishu/space.md`.", ""]
    lines += list(switch)
    lines += ["## Binding", "", binding_md(contract, snap or {}, binding_of(ids)), ""]
    lines += ["## Problems to solve", ""]
    if problems is None:
        lines += ["The space has not been read yet, so nothing can be checked: run `space.py feishu --live` first.", ""]
    else:
        lines += [orgspec.md_table(["What", "Problem", "What to do"], problems) if problems else "None.", ""]
        if problems:
            lines += ["The space is made from the template, so what it lacks has to be added in the template: give the table above to the template maintainer, make or complete the space again once the template is updated, then run `space.py feishu --live` again. "
                      "What the space does have, only under another name, you point to with `--map <type slot>=<type name in the space>` or `--map <type slot>.<field slot>=<field name in the space>`.", ""]
    if notes or changes:
        lines += ["## Reminders", "", "\n".join("- " + n for n in list(notes) + ["the structure of the space is not what was read last time: %s" % c for c in changes]), ""]
    rows = []
    nodes = (ids.get("wiki") or {}).get("nodes") or {}
    renames = lacks = False
    for key in spec.node_keys():
        title, n = spec.term("node", key), nodes.get(key)
        if not n:
            lacks = True
            rows.append([title, "missing", "the scribe makes the node: `docs.py ensure-node %s`" % key])
        elif n.get("title") != title:
            renames = True
            rows.append([title, "called “%s” now" % n.get("title"), "rename it to “%s”" % title])
    lines += ["## Knowledge base nodes", "", orgspec.md_table(["Node", "Now", "To do"], rows) if rows else "No differences.", ""]
    if lacks:
        lines += ["The missing nodes can be made in one go: `docs.py ensure-node all`, first as a preview, then with `--apply`. "
                  "A node of the same name that the knowledge space already has is used, and no other is made. There has to be a knowledge space first: `space.py feishu --live --apply` makes one when it finds none of the name.", ""]
    if renames:
        lines += ["No command renames a knowledge base node; its title follows the first-level heading of its document. Read the document first. When it is empty, a body with only the new title can be written into it: this command becomes a researcher to-do, which the researcher runs in a session of their own (no session writes a document directly): "
                  "`lark-cli docs +update --doc <link of the node> --command overwrite --doc-format markdown --content '# <new title>' --as user`; "
                  "when there is something in it, ask the researcher to change the title on the web page.", ""]
    lark = ids.get("lark") or {}
    wiki = ids.get("wiki") or {}
    readback = [
        ["project_key", "there" if m.get("project_key") else "missing", "run `space.py feishu --live --apply`: it looks for exactly the space name in `.solo-lab/task.json`"],
        ["simple_name", "there" if m.get("simple_name") else "missing", "the same command; links to work items need it"],
        ["open_id of the researcher", "there" if lark.get("researcher_open_id") else "missing", "the same command, which reads it from `lark-cli whoami`; without it no Feishu task can be made for a researcher to-do or for what waits for the researcher"],
        ["Feishu task list", "there" if (lark.get("todo_tasklist") or {}).get("guid") else "missing",
         "the same command: it looks for “%s” and makes it when there is none; the login needs the permissions to read and write Feishu tasks: when they are missing, log in again" % orgspec.text("task.tasklist", space="<name of the space>")],
        ["space_id of the knowledge space", "there" if wiki.get("space_id") else "missing", "look through the knowledge spaces that are there first (the name may differ), make one only when it is sure that there is none, then run `space.py feishu --live --apply` again"],
    ]
    lines += ["## Read back", "", orgspec.md_table(["Item", "Now", "How to get it"], readback), ""]
    return "\n".join(lines)


def problems_md(problems, notes=()):
    out = []
    if problems:
        out += [orgspec.md_table(["What", "Problem", "What to do"], problems)]
    out += ["Reminder: %s." % n for n in notes]
    return "\n".join(out)


# ------------------------------------------------------------------ files
def load_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def load_text(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


def dump_json(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2) + "\n"


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = "%s.%d.tmp" % (path, os.getpid())
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def apply_binding(ids, contract, binding):
    """Put a binding into ids.json's meegle section; the space's own keys stay as they are."""
    ids["schema"] = IDS_SCHEMA
    m = ids.setdefault("meegle", {})
    m.update({k: binding.get(k) or {} for k in ("types", "field_keys", "roles", "states")})
    m["contract_version"] = contract.version
    return ids


def binding_of(ids):
    m = (ids or {}).get("meegle") or {}
    return {k: m.get(k) or {} for k in ("types", "field_keys", "roles", "states")}


def stale(contract, binding, fresh):
    """Problems where .solo-lab/feishu/ids.json records something else than the snapshot now shows:
    any session may re-read the snapshot, the binding is written in one place only, so a
    renamed state or a slot the space has since gained leaves the ledger on old names."""
    rows, fix = [], "run space.py feishu --target <project directory> --live again, check it, then add --apply"
    shown = lambda v: "“%s”" % v.get("name") if isinstance(v, dict) else str(v)
    for wid, new in (fresh.get("types") or {}).items():
        cn, was = contract.name("types", wid), (binding.get("types") or {}).get(wid)
        if not was:
            rows.append([cn, "the space has this type, and the binding does not have it yet", fix])
            continue
        if was != new:
            rows.append([cn, "in the space it is “%s” (%s) now, and in the binding “%s” (%s)" % (
                new.get("name"), new.get("api_name"), was.get("name"), was.get("api_name")), fix])
        for kind, group, label in (("field_keys", "fields", "field"), ("roles", "roles", "role"), ("states", "states", "state")):
            old, now_ = (binding.get(kind) or {}).get(wid) or {}, (fresh.get(kind) or {}).get(wid) or {}
            for slot, value in now_.items():
                what = "%s, %s “%s”" % (cn, label, contract.name(group, slot))
                if slot not in old:
                    rows.append([what, "the space has it, and the binding does not have it yet", fix])
                elif old[slot] != value:
                    rows.append([what, "in the space it is %s now, and in the binding %s" % (shown(value), shown(old[slot])), fix])
    return rows


def check_project(contract, snap, ids):
    """What space.py check says of a project, and snapshot --apply writes into binding.md: the slots the binding
    fills checked against a snapshot, where the binding records something else than the space now shows, and the
    flows. Returns (problems, notes)."""
    binding = binding_of(ids)
    fresh, problems = bind(contract, snap, binding)
    problems += stale(contract, binding, fresh)
    more, notes = check(contract, snap, binding)
    version = (ids.get("meegle") or {}).get("contract_version")
    if version not in (None, contract.version):      # an older one stopped before: a newer plugin's
        problems.append([".solo-lab/feishu/ids.json", "the binding was made for version %s of the contract, and the plugin has version %d now" % (version, contract.version),
                         "run space.py feishu --target <project directory> --live again, check it, then add --apply"])
    return problems + more, notes


def find_project(wanted):
    """The one space whose name, simple_name or project_key equals wanted."""
    data = call(["project", "search", "--project-key", wanted])
    projects = data.get("projects") if isinstance(data, dict) else data
    projects = [p for p in projects or [] if isinstance(p, dict)]
    hits = [p for p in projects if wanted in (p.get("name"), p.get("simple_name"), p.get("project_key"))]
    if len(hits) != 1:
        raise SpaceError("“%s” finds %d Feishu project spaces, and it has to be exactly one" % (wanted, len(hits)))
    return hits[0]


def report(contract, snap, binding, problems, notes):
    print(binding_md(contract, snap, binding))
    print()
    if problems or notes:
        print(problems_md(problems, notes))
        print()
    print("Contract check (contract_version %d): %s" % (
        contract.version, "%d problems" % len(problems) if problems else "passed"))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv and argv[0] in ("feishu", "template"):
        # binding a project and checking a template need what setup_core.py knows about the project; they are in
        # space_cmd.py, which exists where the plugin is installed and not among a project's copies
        try:
            import space_cmd
        except ImportError:
            print("Error: space.py %s runs from where the plugin is installed: python3.12 -I <plugin directory>/scripts/space.py %s …" % (argv[0], argv[0]))
            return 2
        return space_cmd.main(argv)
    ap = argparse.ArgumentParser(description="read the structure of a Feishu project space, and bind the contract of the plugin to it")
    sub = ap.add_subparsers(dest="cmd")
    for name in ("feishu", "template"):           # carried out by space_cmd.py, above; listed here for --help
        sub.add_parser(name)
    p = sub.add_parser("export")
    p.add_argument("--space", required=True, help="the space to read (a template): its name, simple_name or project_key")
    p.add_argument("--out", required=True, help="the file the snapshot is written to")
    for name in ("snapshot", "bind", "check", "show"):
        p = sub.add_parser(name)
        p.add_argument("--target", help="the project directory")
        if name == "snapshot":
            p.add_argument("--apply", action="store_true")
        if name == "bind":
            p.add_argument("--map", action="append", default=[])
        if name == "check":
            p.add_argument("--space", help="leave the project directory aside, read this space (a template) and check it; writes nothing")
        if name == "show":
            p.add_argument("--snapshot", help="leave the project directory aside, read this snapshot file")
            p.add_argument("what", nargs="?", default="flows", choices=("flows", "fields", "binding", "structure"))
    args = ap.parse_args(argv)
    if not args.cmd:
        ap.print_help()
        return 2
    spec = orgspec.OrgSpec()
    contract = orgspec.Contract(spec)
    try:
        if args.cmd == "export":
            snap = snapshot(find_project(args.space), wanted_by(contract), state_flows=state_flows_of(contract))
            write(os.path.abspath(args.out), dump_json(snap))
            binding, _ = bind(contract, snap)
            for note in check(contract, snap, binding)[1]:
                print("Reminder: " + note)
            print("The snapshot of the space “%s” is written to %s. The file has the identifiers of this space; what goes into a repository is the structure without them:\n"
                  "  space.py show --snapshot %s structure" % (snap.get("space_name"), args.out, args.out))
            return 0
        if args.cmd == "check" and args.space:
            snap = snapshot(find_project(args.space), wanted_by(contract), state_flows=state_flows_of(contract))
            binding, problems = bind(contract, snap)
            more, notes = check(contract, snap, binding, template=True)
            print("Space “%s” (simple_name %s, project_key %s). Feishu was only read, and no file was written." % (
                snap.get("space_name"), snap.get("simple_name"), snap["project_key"]))
            print()
            report(contract, snap, binding, problems + more, notes)
            return 1 if problems + more else 0
        if args.cmd == "show" and args.snapshot:
            snap = load_json(args.snapshot)
            if not snap:
                raise SpaceError("the snapshot %s cannot be read" % args.snapshot)
            if args.what == "binding":
                raise SpaceError("a snapshot file has no binding: binding needs --target <project directory>")
            print({"flows": flows_md, "fields": to_markdown, "structure": structure_md}[args.what](snap))
            return 0
        if not args.target:
            raise SpaceError("--target <project directory> is missing")
        root = os.path.abspath(args.target)
        fdir = os.path.join(root, project_paths.HOME, "feishu")
        ids = load_json(os.path.join(fdir, "ids.json")) or {}
        m = ids.get("meegle") or {}
        if old_binding(ids, contract) and (args.cmd != "show" or args.what == "binding"):    # the local snapshot is still shown
            raise SpaceError(OLD_PROJECT)
        if args.cmd == "snapshot":
            if not m.get("project_key"):
                raise SpaceError(".solo-lab/feishu/ids.json has no project_key: run space.py feishu --live --apply first, which finds the project space")
            old, binding = load_json(os.path.join(fdir, "space.json")), binding_of(ids)
            snap = snapshot({"project_key": m["project_key"], "simple_name": m.get("simple_name"), "name": m.get("space_name")},
                            wanted_by(contract, old=binding), state_flows=state_flows_of(contract))
            changes = diff(old, snap) if old else []
            for line in changes:
                print("Changed: " + line)
            files = {os.path.join(fdir, "space.json"): dump_json(snap),
                     os.path.join(fdir, "space.md"): to_markdown(snap, contract, binding) + "\n"}
            # 1.2.0: a flow's nodes are read only once it has a work item, and init registers none; the scribe reads the
            # space again after a flow's first task, so the flows file and the binding's list of what is missing go with
            # the snapshot. Bound as space.py feishu has it: researcher to-do alone, a type every space has, is no binding.
            bound = any(contract.state_flow(w) is None for w in binding["types"])
            problems = []
            if bound:
                problems, notes = check_project(contract, snap, ids)
                seqs = (load_json(os.path.join(project_paths.runtime_dir(root), "manifest.json")) or {}).get("sequences") or None
                files[os.path.join(root, project_paths.HOME, "org", "phases.md")] = phases_md(spec, snap, binding)
                files[os.path.join(fdir, "binding.md")] = binding_doc(spec, contract, ids, snap, problems, notes, changes, seqs=seqs)
            if not args.apply:
                print(flows_md(snap))
            for path, text in files.items():
                current = load_text(path)
                print("[%s] %s" % ("unchanged" if current == text else "new" if current is None else "updated", os.path.relpath(path, root)))
            if bound:
                if problems or notes:
                    print(problems_md(problems, notes))
                print("Contract check (contract_version %d): %s" % (contract.version, "%d problems" % len(problems) if problems else "passed"))
            if args.apply:
                for path, text in files.items():
                    write(path, text)
                print("Written: %s." % ", ".join(os.path.relpath(p, root) for p in files))
            else:
                print("This is a preview. Add --apply to write the files listed above.")
            return 1 if problems else 0
        snap = load_json(os.path.join(fdir, "space.json"))
        if not snap:
            raise SpaceError(".solo-lab/feishu/space.json is not there yet: run space.py snapshot --target <project directory> --apply first")
        if args.cmd == "bind":
            binding, problems = bind(contract, snap, binding_of(ids), parse_maps(contract, args.map))
            more, notes = check(contract, snap, binding)
            report(contract, snap, binding, problems + more, notes)
            print("This is a preview, worked out from the local snapshot. A session of the researcher writes the binding: space.py feishu --target <project directory> --live, then, once it is checked, with --apply.")
            return 1 if problems + more else 0
        binding = binding_of(ids)
        if args.cmd == "check":
            problems, notes = check_project(contract, snap, ids)
            report(contract, snap, binding, problems, notes)
            return 1 if problems else 0
        if args.what == "binding":
            print(binding_md(contract, snap, binding))
        else:
            print({"flows": flows_md, "fields": to_markdown, "structure": structure_md}[args.what](snap))
        return 0
    except (SpaceError, orgspec.OrgSpecError) as e:
        print("Error: %s" % e)
        return 2


if __name__ == "__main__":
    sys.exit(main())
