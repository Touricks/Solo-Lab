#!/usr/bin/env python3
"""Bind a project to its Feishu space, and check a space against the contract. Run as space.py feishu and
space.py template, where the plugin is installed: they need what setup_core.py knows about the project, and
space.py itself is loaded by the ledger scripts.

    python3.12 -I scripts/space.py feishu --target DIR [--map ID=NAME ...] [--live] [--apply]
    python3.12 -I scripts/space.py template [--space NAME] [--target DIR]

feishu binds the project to the space .solo-lab/task.json names. With --live it reads the
space's structure (space.py snapshot), fills the slots of the contract
(orgspec/contract.json) by --map, else what was bound last time, else identifier, else
name, and checks that the flows can be driven. It writes .solo-lab/feishu/ids.json (the binding),
.solo-lab/feishu/space.json and space.md (the structure), .solo-lab/feishu/binding.md (what is missing) and
.solo-lab/org/phases.md (the flows of the main-line type). It only reads Feishu; the ledger
refuses to touch Feishu until a binding has been applied. When no type matches, it
points to creating the space from the template, and --apply records the space without
a binding time. When there is no space of the name at all it points there too, and keeps the
name in ids.json even in a preview (meegle.not_found, nothing bound): the binding that then
finds a space of that name records it as one init made (meegle.created_by_init, 1.2.0).

template runs the same contract check on any space, such as the one a template is
published from (--space, or feishu.template_space in the task file). It only reads
Feishu and writes nothing.
Python 3.12 standard library only.
"""
import argparse
import datetime
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import orgspec  # noqa: E402
import ledger_core  # noqa: E402
import pool as pool_state  # noqa: E402
import space  # noqa: E402
import setup_core  # noqa: E402
import project_paths  # noqa: E402

def old_owners_out(target):
    """A project that moved to another space: the work items its sessions answer for (pool.json owners) are
    the old space's, and the ledger reads none of them any more. `pool.py show --prune` stops when it cannot
    read an item, so they could never be taken out; the switch takes them out, and writes them into the log.
    Returns what it took out, {} when there was nothing or the file cannot be read."""
    try:
        with pool_state.locked(target) as pl:
            left = dict(pl.get("owners") or {})
            pl["owners"] = {}
    except (pool_state.PoolError, OSError):
        return {}
    if left:
        pool_state.log_event(target, {"event": "owners_out", "why": "space_switch", "owners": left})
    return left


# -------------------------------------------------------------- feishu
def normalise_ids(raw):
    """ids.json as this version writes it. Any other shape starts empty: bind again with --live.
    A binding time without a single bound type counts as not bound."""
    if raw.get("schema") == space.IDS_SCHEMA:
        m = raw.get("meegle") or {}
        if m.get("bound_at") and not m.get("types"):
            m.pop("bound_at")
            return raw, [".solo-lab/feishu/ids.json has a binding time and not one bound type: taken as not bound"]
        return raw, []
    notes = [".solo-lab/feishu/ids.json is not in the format of this version: taken as not bound. Bind again, --apply writes over it"] if raw else []
    return {"schema": space.IDS_SCHEMA, "lark": {}, "meegle": {}, "wiki": {}}, notes


def cli_json(cmd, timeout=60):
    code, out, err = setup_core.run(cmd, timeout)
    if code != 0:
        raise setup_core.SetupError("%s failed (exit code %s): %s" % (" ".join(cmd[:4]), code, (err or out or "")[-300:]))
    try:
        return json.loads(out)
    except ValueError:
        raise setup_core.SetupError("the output of %s is not JSON" % " ".join(cmd[:4]))


def search_hits(data, wanted):
    """The projects in a `meegle project search` answer, and those whose name, simple_name or
    project_key equals wanted."""
    projects = data.get("projects") if isinstance(data, dict) else data
    if not isinstance(projects, list):
        projects = [d for d in ledger_core._walk(data) if isinstance(d, dict) and d.get("project_key")]
    projects = [p for p in projects if isinstance(p, dict)]
    return projects, [p for p in projects if wanted in (p.get("name"), p.get("simple_name"), p.get("project_key"))]


def find_project(data, wanted, fix=None):
    """The one project in `meegle project search` whose name, simple_name or project_key equals wanted."""
    projects, hits = search_hits(data, wanted)
    if len(hits) != 1:
        cands = "; ".join("%s (simple_name %s, project_key %s)" % (p.get("name"), p.get("simple_name"), p.get("project_key"))
                          for p in projects or []) or "none"
        raise setup_core.SetupError("“%s” finds %d Feishu project spaces, and it has to be exactly one. Candidates: %s. %s" % (wanted, len(hits), cands, fix or (
            "Copy .solo-lab/task.json to a place outside the project directory, write the exact simple_name or project_key into feishu.meegle_space, run init --task <changed file> --apply"
            " (when .solo-lab/task.json was changed by hand, init writes .solo-lab/task.json.new: compare and merge the two), then run this command again")))
    return hits[0]


def optional_read(what, fn):
    """Run one optional read-back step; a failure becomes a reminder, not an abort."""
    try:
        return fn()
    except setup_core.SetupError as e:
        print("Reminder: %s could not be read back: %s" % (what, e))
        return None


def old_space_items(spec, project_key, old, snap):
    """What a space the project is leaving still holds, for the types its binding had: (types
    with any work item, open work items as lines, types that could not be checked). snap is the snapshot of it."""
    held, open_items, unchecked = [], [], []
    for wid, t in (old.get("types") or {}).items():
        tkey = t.get("type_key")
        if not tkey:
            continue
        name = spec.term("wi", wid) if wid in spec.terms["wi"] else t.get("name") or wid
        done = [s["name"] for slot, s in ((old.get("states") or {}).get(wid) or {}).items() if slot == "archived" and s.get("name")]

        def query(mql):
            return ledger_core.query_rows(cli_json(["meegle", "workitem", "query", "--project-key", project_key,
                                               "--mql", mql, "--format", "json"]))
        try:
            done += ledger_core.system_states(spec, space.type_of(snap, tkey), wid)
            rows = query("SELECT `work_item_id`, `name`, `work_item_status` FROM `%s`.`%s` WHERE %s LIMIT 20" % (
                project_key, tkey, ledger_core._not_in(done)))
            anything = rows or query("SELECT `work_item_id` FROM `%s`.`%s` LIMIT 1" % (project_key, tkey))
        except (setup_core.SetupError, ledger_core.LedgerError) as e:
            print("Reminder: %s could not be looked up in the old space: %s" % (name, e))
            unchecked.append(name)
            continue
        if anything:
            held.append(name)
        open_items += ["%s #%s %s (%s)" % (name, r.get("work_item_id"), r.get("name") or "", r.get("work_item_status") or "")
                       for r in rows]
    return held, open_items, unchecked


def template_hint(contract, task_feishu, name):
    """How to make the project space from the template; the link is the task file's, else the contract's."""
    url = (task_feishu or {}).get("template_url") or contract.template.get("url")
    if not url:
        return "make the space from the reference template as the setup skill says, and name it “%s”" % name
    return "open the template %s, choose to use it, name the space “%s”, keep the views ticked under the instance data, and leave the rest as the page has it" % (url, name)


def read_back(spec, contract, ids, task_feishu, maps, switch=None, old_snap=None, create=False):
    """Find the project's space, read its structure, bind the contract to it, and read open_id,
    space_id and node titles. Returns (snapshot, problems, notes, changes since the last
    snapshot). The space the task file names is looked up every time: a name can come to mean
    another space, a key cannot. When it is not the space bound last time, the old binding is
    dropped and `switch` gets both spaces and what the old one still holds."""
    m = ids["meegle"]
    wanted = str(task_feishu.get("meegle_space") or "").strip() or m.get("project_key")
    if not wanted:
        raise setup_core.SetupError("ids.json has no project_key, and .solo-lab/task.json names no Feishu project space. When this directory is not initialised yet, run init --task <task file> --apply first"
                                    " (feishu.meegle_space is the name of the space); when it is, copy .solo-lab/task.json to a place outside the project directory, fill it in there,"
                                    " and run init --task <changed file> --apply. Then run this command again")
    data = cli_json(["meegle", "project", "search", "--project-key", wanted, "--format", "json"])
    if not search_hits(data, wanted)[1] and not m.get("project_key"):
        m["not_found"] = wanted                    # 1.2.0: kept by feishu(), a preview too; see created_by_init below
        raise setup_core.SetupError("There is no Feishu project space called “%s”, and nothing was bound. Make one from the template: %s; then run this command again." % (
            wanted, template_hint(contract, task_feishu, wanted)))
    if not search_hits(data, wanted)[1] and m.get("project_key") and wanted == m.get("space_name"):
        print("Reminder: no space is found as “%s”; it may have been renamed in Feishu. The space bound last time stays in use (simple_name %s, project_key %s). "
              "Copy .solo-lab/task.json to a place outside the project directory, change feishu.meegle_space to the new name or the simple_name, "
              "and run init --task <changed file> --apply" % (wanted, m.get("simple_name"), m["project_key"]))
        hit = {"project_key": m["project_key"], "simple_name": m.get("simple_name"), "name": m.get("space_name")}
    else:
        hit = find_project(data, wanted)
    same = not m.get("project_key") or hit.get("project_key") == m["project_key"]
    if not same:
        print("Reminder: the space “%s” of the task file is not “%s”, which was bound last time. This is a change of space: the new one is bound from the start, and the old binding no longer counts" % (
            wanted, m.get("space_name") or m["project_key"]))
        held, open_items, unchecked = old_space_items(spec, m["project_key"], m, old_snap or {})
        if switch is not None:
            switch.update({"old": {k: m[k] for k in ("project_key", "simple_name", "space_name", "bound_at") if m.get(k)},
                           "new": {"project_key": hit.get("project_key"), "simple_name": hit.get("simple_name"),
                                   "space_name": hit.get("name")},
                           "bound_types": len(m.get("types") or {}), "held": held, "open": open_items, "unchecked": unchecked})
        for k in ("types", "field_keys", "roles", "states", "bound_at", "contract_version", "created_by_init"):
            m.pop(k, None)
    # 1.2.0 (problem 65): no read-only meegle command tells whether this account may edit a space (1.0.27). Init makes
    # the space from the template when the name it looks for has none, its maker the admin: the first binding, which
    # finds a space by that name, records it, and check.py says this account may write there.
    if m.pop("not_found", None) == wanted and not m.get("project_key"):
        m["created_by_init"] = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    m.update({"project_key": hit.get("project_key"), "simple_name": hit.get("simple_name"),
              "space_name": hit.get("name") or m.get("space_name")})
    snap, binding, problems, notes = setup_core.read_space(
        contract, {"project_key": m["project_key"], "simple_name": m.get("simple_name"), "name": m.get("space_name")},
        maps, space.binding_of(ids))
    space.apply_binding(ids, contract, binding)
    changes = space.diff(old_snap, snap) if same and old_snap and old_snap.get("project_key") == snap["project_key"] else []
    lark = ids.setdefault("lark", {})
    if not lark.get("researcher_open_id"):
        who = optional_read("the open_id of the researcher", lambda: cli_json(["lark-cli", "whoami"]))
        who = who if isinstance(who, dict) else {}
        on_behalf = who.get("onBehalfOf") if isinstance(who.get("onBehalfOf"), dict) else {}
        oid = on_behalf.get("openId") if who.get("identity") == "user" else None
        if oid:
            lark["researcher_open_id"] = oid
        else:
            print("Reminder: lark-cli whoami has no open_id of a user identity; no Feishu task can be made for a researcher to-do or for what waits for the researcher")
    # 1.1.6: the Feishu task list the researcher's tasks go into, one for the project. Found by its name, made
    # when there is none; a run that made it without getting its guid back finds it the next time.
    name = orgspec.text("task.tasklist", space=m.get("space_name") or wanted)   # 1.1.12: what waits for the researcher, his to-dos among it
    if not (lark.get("todo_tasklist") or {}).get("guid"):
        found = optional_read("the Feishu task list", lambda: cli_json(["lark-cli", "task", "+tasklist-search", "--query", name, "--page-all", "--as", "user"]))
        hits = list({d["guid"]: d for d in ledger_core._walk(found or {}) if d.get("guid") and d.get("name") == name}.values())
        if len(hits) == 1:
            lark["todo_tasklist"] = {"guid": hits[0]["guid"], "name": name, "url": hits[0].get("url")}
        elif found is not None and not hits and create:
            made = optional_read("the new Feishu task list", lambda: cli_json(["lark-cli", "task", "+tasklist-create", "--name", name, "--as", "user"]))
            guid = ledger_core._find(made or {}, ("guid",))
            if guid:
                lark["todo_tasklist"] = {"guid": guid, "name": name, "url": ledger_core._find(made, ("url",))}
                print("Feishu task list: there was none called “%s”, and it is made. Researcher to-dos, and the decisions and quick decisions that wait for the researcher, become tasks in it, with the researcher as the owner." % name)
            elif made is not None:
                print("Reminder: the new Feishu task list came back without a guid. Look in Feishu Tasks whether “%s” is there, then run this command again: one that is there is found and used." % name)
        elif found is not None and not hits:
            print("Feishu task list: there is none called “%s”; with --apply one is made." % name)
        elif len(hits) > 1:
            print("Reminder: %d Feishu task lists are called “%s”, and none was chosen; write the guid of the one to use into lark.todo_tasklist.guid of .solo-lab/feishu/ids.json, then run this again" % (len(hits), name))
    wiki = ids.setdefault("wiki", {})
    want_wiki = task_feishu.get("wiki_space")
    want_id = str(task_feishu.get("wiki_space_id") or "").strip()
    if want_id:
        # The knowledge space by its ID (1.0.10). By name alone a project could not move to a space named as its
        # old one: the same name was not looked up again, and two spaces of one name are not chosen between.
        if str(wiki.get("space_id") or "") != want_id or not wiki.get("space_name"):
            data = optional_read("the knowledge space", lambda: cli_json(
                ["lark-cli", "wiki", "+space-list", "--as", "user", "--page-all", "--page-limit", "0"], 120))
            hit = next((d for d in ledger_core._walk(data or {}) if str(d.get("space_id") or "") == want_id), None)
            if hit:
                if wiki.get("space_id") and str(wiki["space_id"]) != want_id:
                    print("Reminder: the knowledge space is now “%s” (space_id %s); the nodes recorded before no longer count, and the scribe makes them again in the new space" % (hit.get("name") or "", want_id))
                    wiki.pop("nodes", None)
                wiki.update({"space_id": hit["space_id"], "space_name": hit.get("name") or want_wiki or ""})
            elif data is not None:
                print("Reminder: all pages were read, and no knowledge space has the space_id %s; the binding of the knowledge space was not touched. Check feishu.wiki_space_id in the task file" % want_id)
    elif want_wiki and (not wiki.get("space_id") or wiki.get("space_name", want_wiki) != want_wiki):
        data = optional_read("the knowledge space", lambda: cli_json(
            ["lark-cli", "wiki", "+space-list", "--as", "user", "--page-all", "--page-limit", "0"], 120))
        hits = list({d["space_id"]: d for d in ledger_core._walk(data or {})
                     if d.get("name") == want_wiki and d.get("space_id")}.values())
        if len(hits) == 1:
            if wiki.get("space_id") and hits[0]["space_id"] != wiki["space_id"]:
                print("Reminder: the knowledge space is now “%s”; the nodes recorded before no longer count, and the scribe makes them again in the new space" % want_wiki)
                wiki.pop("nodes", None)
            wiki.update({"space_id": hits[0]["space_id"], "space_name": hits[0]["name"]})
        elif data is not None and not hits and create:
            made = optional_read("the new knowledge space", lambda: cli_json(
                ["lark-cli", "wiki", "+space-create", "--name", want_wiki, "--as", "user"], 120))
            new = [d for d in ledger_core._walk(made or {}) if d.get("space_id")]
            if new:
                wiki.pop("nodes", None)
                wiki.update({"space_id": new[0]["space_id"], "space_name": want_wiki})
                print("Knowledge space: there was none called “%s”, and it is made." % want_wiki)
            elif made is not None:
                print("Reminder: the new knowledge space came back without a space_id. Look on the web page whether “%s” is there, then run this command again: one that is there is found and used." % want_wiki)
        elif data is not None and not hits:
            print("Knowledge space: all pages were read, and none is called “%s”; with --apply one is made." % want_wiki)
        elif len(hits) > 1:
            print("Reminder: %d knowledge spaces are called “%s” (space_id: %s), and none was chosen; copy .solo-lab/task.json to a place outside the project directory, "
                  "write the space_id of the one to use into feishu.wiki_space_id, run init --task <changed file> --apply, then run this command again" % (
                      len(hits), want_wiki, ", ".join(str(h["space_id"]) for h in hits)))
    for key, n in (wiki.get("nodes") or {}).items():
        if n.get("node_token"):
            got = optional_read("the title of the node %s" % key,
                                lambda tok=n["node_token"]: cli_json(["lark-cli", "wiki", "+node-get", "--node-token", tok, "--as", "user"]))
            title = ledger_core._find(got or {}, ("title",))
            if title:
                n["title"] = title
    return snap, problems, notes, changes


def switch_md(switch):
    """The change of space section of binding.md: both spaces, what the old binding loses and what the
    old space still holds."""
    o, n = switch["old"], switch["new"]
    rows = [["Old space", o.get("space_name", ""), o.get("simple_name", ""), o.get("project_key", "")],
            ["New space", n.get("space_name") or "", n.get("simple_name") or "", n.get("project_key") or ""]]
    lines = ["## Change of space", "",
             "The space the task file names is not the one bound last time. The new one is bound from the start, and the old binding no longer counts. The knowledge base does not change with it.", "",
             orgspec.md_table(["", "Name", "simple_name", "project_key"], rows), ""]
    if switch["held"]:
        lines += ["The old space still holds work items: %s. The plugin cannot move them. They stay in the old space as an archive, and the ledger no longer reads or writes them; "
                  "whether an unfinished one is made again in the new space, the researcher decides one by one. Once the researcher has confirmed, add `--leave-old-items` when you write." % ", ".join(switch["held"]), ""]
        if switch["open"]:
            lines += ["Unfinished (at most 20 of each type):", "", setup_core.bullets(switch["open"]), ""]
    if switch["unchecked"]:
        lines += ["Whether the old space holds any %s could not be looked up. Once it is sure that the old space is deleted, or that its work items can stay where they are, add `--leave-old-items` when you write."
                  % ", ".join(switch["unchecked"]), ""]
    if not switch["held"] and not switch["unchecked"]:
        lines += ["The old space holds no work items: you can write at once." if switch["bound_types"] else
                  "The old binding had not one bound type, so the ledger recorded nothing in the old space: you can write at once.", ""]
    lines += ["When you write, `previous_spaces` in `.solo-lab/feishu/ids.json` records the old space and when it was left, so that an old work item ID in the local records can still be told to its space; "
              "the work items of the old space are taken out of the claims of the session pool as well, which is logged in `.claude/logs/dispatch.jsonl`. "
              "Whether the old space is kept is for the researcher to decide, and only the researcher can delete a space.", ""]
    return lines


def feishu(target, maps, live, apply, leave_old=False):
    """Bind the project to its space: find the space, read its structure, fill the contract's
    slots, check the flows. Writes .solo-lab/feishu/ids.json, space.json, space.md and binding.md, and
    .solo-lab/org/phases.md from the flows it read."""
    stale = setup_core.old_layout_keys(target)
    if stale:                                      # 1.1.8: binding a project that was not migrated would start a second set of files
        raise setup_core.SetupError(setup_core.not_migrated(stale))
    spec = orgspec.OrgSpec()
    contract = orgspec.Contract(spec)
    whole = setup_core.load_json_file(os.path.join(target, project_paths.HOME, "task.json")) or {}
    task = dict(whole.get("feishu") or {})
    task.setdefault("wiki_space", whole.get("name"))          # the knowledge space is named after the project
    try:
        maps = space.parse_maps(contract, maps)
    except space.SpaceError as e:
        raise setup_core.SetupError(str(e))
    fd_dir = os.path.join(target, project_paths.HOME, "feishu")
    ids_path = os.path.join(fd_dir, "ids.json")
    raw = setup_core.load_json_file(ids_path) or {}
    ids, notes = normalise_ids(raw)
    if space.old_binding(ids, contract):           # bound again, it would pass every command that stops on it
        raise setup_core.SetupError(space.OLD_PROJECT)
    snap = setup_core.load_json_file(os.path.join(fd_dir, "space.json"))
    problems, space_notes, changes, switch = None, [], [], {}
    if live:
        looked = (ids.get("meegle") or {}).get("not_found")
        try:
            snap, problems, space_notes, changes = read_back(spec, contract, ids, task, maps, switch, snap, create=apply)
        except setup_core.SetupError:
            missing = ids["meegle"].get("not_found")
            if missing and missing != looked:          # 1.2.0: the name with no space yet; nothing is bound
                os.makedirs(fd_dir, exist_ok=True)
                with open(ids_path, "w", encoding="utf-8") as fh:
                    fh.write(setup_core.dump_json(ids))
            raise
        except Exception as e:                       # an output shape nobody expected
            raise setup_core.SetupError("the read-back met an output nobody expected (%s: %s); nothing was written" % (type(e).__name__, e))
        if switch and apply and not leave_old and (switch["held"] or switch["unchecked"]):
            why = ("the old space “%s” still holds work items (%s)" % (switch["old"].get("space_name", ""), ", ".join(switch["held"]))
                   if switch["held"] else "whether the old space holds any %s could not be looked up" % ", ".join(switch["unchecked"]))
            raise setup_core.SetupError(why + ": nothing was written. The plugin cannot move work items: after the change they stay in the old space, and the ledger no longer reads or writes them. Take out --apply for a preview first, "
                             "and read “Change of space” in binding.md; once the researcher has confirmed that these work items can stay in the old space, write with --leave-old-items")
    else:
        moved = ledger_core.other_space({"feishu": task}, ids.get("meegle") or {})
        if moved:
            raise setup_core.SetupError("the Feishu project space of the task file is “%s”, and the one bound last time is “%s”: add --live to read the space, then bind again" % (
                moved, ids["meegle"]["space_name"]))
        if snap is not None:
            binding, problems = space.bind(contract, snap, space.binding_of(ids), maps)
            more, space_notes = space.check(contract, snap, binding)
            problems += more
            space.apply_binding(ids, contract, binding)
        elif maps:
            raise setup_core.SetupError("the space has not been read yet, so --map cannot be checked: run space.py feishu --live first")
    bound = (ids.get("meegle") or {}).get("types") or {}
    blank = snap is not None and not any(contract.state_flow(w) is None for w in bound)
    if blank and bound:                              # researcher to-do alone: a built-in type every space has is no binding
        for k in ("types", "field_keys", "roles", "states"):
            ids["meegle"][k] = {}
    stamp = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    if apply and snap is not None:
        if blank:                                    # nothing bound: the ledger keeps refusing
            ids["meegle"].pop("bound_at", None)
        else:
            ids["meegle"]["bound_at"] = stamp
    if switch and apply:
        ids["meegle"].setdefault("previous_spaces", []).append(dict(switch["old"], left_at=stamp, items_left=switch["held"]))
    for n in notes:
        print("Reminder: " + n)
    if switch:
        old, new = switch["old"], switch["new"]
        print("Change of space: old space “%s” (simple_name %s, project_key %s) → new space “%s” (simple_name %s, project_key %s); "
              "see “Change of space” in .solo-lab/feishu/binding.md." % (old.get("space_name", ""), old.get("simple_name", ""),
                                                    old.get("project_key", ""), new.get("space_name"),
                                                    new.get("simple_name"), new.get("project_key")))
    binding_path = os.path.join(fd_dir, "binding.md")
    files = {ids_path: setup_core.dump_json(ids),
             binding_path: space.binding_doc(spec, contract, ids, snap, problems, space_notes, changes,
                                            switch_md(switch) if switch else (), setup_core.enabled_sequences(target))}
    if snap is not None:
        files[os.path.join(fd_dir, "space.json")] = space.dump_json(snap)
        files[os.path.join(fd_dir, "space.md")] = space.to_markdown(snap, contract, space.binding_of(ids)) + "\n"
        if not blank:
            files[os.path.join(target, project_paths.HOME, "org", "phases.md")] = space.phases_md(spec, snap, space.binding_of(ids))
    for p, content in files.items():
        current = setup_core.read_text(p) if os.path.isfile(p) else None
        state = "unchanged" if current == content else ("new" if current is None else "updated")
        print("[%s] %s" % (state, os.path.relpath(p, target)))
    if problems is None:
        print("The space has not been read yet, so nothing can be bound: add --live to read it.")
    else:
        print("Contract check (contract_version %d): %s" % (contract.version, "passed" if not problems else
                                                "%d problems, see “Problems to solve” in .solo-lab/feishu/binding.md" % len(problems)))
    for c in changes:
        print("Changed: " + c)
    if blank:
        named = (ids.get("meegle") or {}).get("space_name") or task.get("meegle_space") or ""
        print("No type in the space “%s” fits the contract of the plugin. The project space has to be made from the template: %s. Then copy .solo-lab/task.json to a place outside the project directory, "
              "change feishu.meegle_space to the name of the new space, run init --task <changed file> --apply, and run this command again. "
              "When the space does have these types, only under other names, say which they are with --map." % (named, template_hint(contract, task, "<name of the new space>")))
    if not apply:
        print("This is a preview. Check the binding, then add --apply to write it; the ledger scripts work only once the binding is written.")
        if not blank:                                # a blank space gets the hint, not the whole list
            print()
            print(files[binding_path])
        return 1 if problems or blank else 0
    os.makedirs(fd_dir, exist_ok=True)
    for p, content in files.items():
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(content)
    print("Written: %s." % ", ".join(os.path.relpath(p, target) for p in files))
    if switch:
        left = old_owners_out(target)
        if left:
            print("%d work items of the old space were taken out of the claims of the session pool (%s): they stay in the old space, and the ledger no longer reads or writes them." % (
                len(left), ", ".join("#%s" % i for i in sorted(left))))
    if blank:
        print("Not one type is bound: only the space and the open_id were recorded, without a binding time, so the ledger scripts still neither read nor write Feishu.")
    return 1 if problems or blank else 0                 # a space that fails the contract check stops an initialisation


def check_template(target, name):
    """Check a space as a template: read its structure, fill the contract's slots, check the
    flows. Reads Feishu, writes nothing."""
    spec = orgspec.OrgSpec()
    contract = orgspec.Contract(spec)
    if not name:
        task = (setup_core.load_json_file(os.path.join(target, project_paths.HOME, "task.json")) or {}).get("feishu") or {} if target else {}
        name = str(task.get("template_space") or "").strip()
    if not name:
        raise setup_core.SetupError("which space is to be checked: give its name, simple_name or project_key with --space")
    hit = find_project(cli_json(["meegle", "project", "search", "--project-key", name, "--format", "json"]), name,
                       "give the exact name, simple_name or project_key of the space with --space")
    snap, binding, problems, notes = setup_core.read_space(contract, hit, {})
    held = []
    for wid, slot in binding["types"].items():
        mql = "SELECT `work_item_id` FROM `%s`.`%s` LIMIT 1" % (hit.get("project_key"), slot["type_key"])
        try:
            rows = ledger_core.query_rows(cli_json(["meegle", "workitem", "query", "--project-key", hit.get("project_key"),
                                               "--mql", mql, "--format", "json"]))
        except (setup_core.SetupError, ledger_core.LedgerError) as e:
            print("Reminder: whether there is any %s could not be looked up: %s" % (spec.term("wi", wid), e))
            continue
        if rows:
            held.append(spec.term("wi", wid))
    if held:
        notes = list(notes) + ["the space holds work items (%s): the steps of the flows were read from them; before it is published as a template, the template maintainer decides whether these examples stay" % ", ".join(held)]
    print("Space “%s” (simple_name %s, project_key %s). Feishu was only read, and no file was written." % (
        hit.get("name"), hit.get("simple_name"), hit.get("project_key")))
    print()
    space.report(contract, snap, binding, problems, notes)
    if problems:
        print("%d problems are left: solve them in the space, then run this again." % len(problems))
        return 1
    print("This space meets the contract: a project space made from it is bound without --map.")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="space.py", description="bind a project to its Feishu space, and check a space against the contract")
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("feishu")
    p.add_argument("--target", required=True)
    p.add_argument("--map", action="append", default=[],
                   help="which type or field of the space is meant, when its name differs: <type slot>=<type name> or <type slot>.<field slot>=<field name or field_key>; can be given more than once")
    p.add_argument("--live", action="store_true")
    p.add_argument("--apply", action="store_true")
    p.add_argument("--leave-old-items", action="store_true",
                   help="when the old space still holds work items at a change of space: write only once the researcher has confirmed that they stay there and that the ledger no longer reads or writes them")
    p = sub.add_parser("template")
    p.add_argument("--space", help="the space to check: its name, simple_name or project_key; without it, feishu.template_space of the task file")
    p.add_argument("--target", help="the project directory: feishu.template_space is read from its .solo-lab/task.json")
    args = ap.parse_args(argv)
    try:
        setup_core.need_python()
        if args.cmd == "feishu":
            return feishu(os.path.abspath(args.target), args.map, args.live, args.apply, args.leave_old_items)
        if args.cmd == "template":
            return check_template(os.path.abspath(args.target) if args.target else None, args.space)
    except (setup_core.SetupError, ValueError, OSError) as e:
        print("Error: %s" % e)
        return 2
    ap.print_help()
    return 2


if __name__ == "__main__":
    # the commands are space.py's: run directly, this file did nothing and said nothing (operations, 2026-12-18)
    print("space_cmd.py does not run on its own: use python3.12 -I <plugin directory>/scripts/space.py feishu|template …")
    sys.exit(2)
