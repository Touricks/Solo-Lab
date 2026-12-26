---
name: space-bind
description: Deal with what does not match when the contract of the plugin is bound to a Feishu project space. When the contract check reports missing items, a type or field that has another name in the space, or fewer slots bound than there should be, propose by the snapshot of the space what fills each slot (--map <type slot>=<type name in the space>, --map <type slot>.<field slot>=<field name>) and write it once the researcher has confirmed; for what the space really lacks, write a list of missing items for the template maintainer. Use it when the session that initialises binds the space, after the template was exchanged or changed a lot, when a ledger command reports that the space is not bound yet, and when space.py check lists problems. Do not change the configuration of the space on the web page and do not put another field in the place of one that is missing; space.py feishu --live is a preview, and --apply is added only after the researcher has checked it.
---

# Binding the space

The types, fields, roles and states that the scripts handle by meaning are called slots, and are listed in the contract file `orgspec/contract.json`. Binding means to name one object of this space for each slot; the result is recorded in `.solo-lab/feishu/ids.json` of the project. In a space made from the reference template all slots match, and the binding needs no attention. This skill deals with the other cases: a slot is not bound, or a name in the space is not the one in the contract.

First see which slots are not bound. For those with another name, propose what fills them and ask the researcher to confirm; for what the space really lacks, write a list of missing items for the template maintainer.

The binding is written only by `space.py feishu --apply`, which runs in the researcher's own session, that is, the one that does the initialisation. The sessions with a role in the pool may read the space and try out what would fill a slot; they do not write the binding.

`<plugin directory>` below is the root directory of the plugin, two levels up from the directory of this skill. The whole table of slots is in `references/structure.md` of the skill `solo-lab:ledger`.

## First look at the result of the check

```bash
python3.12 -I <plugin directory>/scripts/space.py feishu --target <project directory> --live
```

This is a preview: it only reads Feishu and writes no file. It reads the structure of the space that the task file names, looks for the object of each slot, and then checks whether the scripts can move the flows on. Look at three places of the output:

- The line that begins with "Contract check (contract_version …): …" and has "passed" or "… problems" at its end.
- The table “Binding”: which type of the space each type slot is bound to, and how many of its fields, roles and states are bound, written as “bound / wanted by the contract”. For a type that is not bound it has "not bound".
- The table “Problems to solve”: what it is about, the problem, and what to do, one line for each problem.

When it passed: add `--apply` and write it right away if nothing was mapped with `--map`; if something was, ask the researcher to check the result of the binding before you add it. Nothing below is needed then. When the preview says that no type of the space matches, make a space from the template by the skill `solo-lab:setup`. Go on to map only when the researcher has confirmed that the space does have these types and only their names differ.

## What to do about each problem

| In the column “Problem” | What the matter is | What to do |
| --- | --- | --- |
| "the space does not have this type", "the space does not have it" (about a field) | Perhaps only the name differs | Look for a candidate in the snapshot. When there is one, propose it; when there is none, it goes into the list of missing items |
| "no type is found as “…”", "no field is found as “…”" | The space does not have the name written in `--map` | Check the name; to map a type, `--live` is needed |
| "the space has … types that fit", "… fields fit (…)" | Several have the same name | Ask the researcher which one to use, and write its type_key or field_key as the value of `--map` |
| "this type is disabled in the space" | The configuration of the space has to change | It goes into the list of missing items |
| "its type in the space is …, and the contract has …" | The type of the field is wrong | It goes into the list of missing items |
| "options missing: …" | A single-choice field lacks options that the scripts need | It goes into the list of missing items |
| It is about a role or a state: "the space does not have it", "… roles have this name", "… states have this name" | `--map` cannot map roles and states | It goes into the list of missing items |
| "no flow could be read", "exactly one step has to be the last, and its acceptor has to be “…”", "its acceptor … is not in the contract", "it has to have exactly one acceptor, and has …", "no step requires it, so … cannot be done", "after the … it can no longer change, so it has to be required at “…” or at a step before it", "no state has the same name", "exactly one step has to require …", "it requires …, which only the step of … may require", "it must not require …", "exactly two steps have to come before the step that requires …", "its acceptor has to be …", "… each have to be the acceptor of one step, in this order …", "no flow has a step of … that requires …" | The flow does not meet the contract | It goes into the list of missing items |

The lines after the table that begin with "Reminder: …" are not problems. "… has no work item yet, so its steps cannot be read; read the space again once the first one is registered": read it again once the first one is registered. "the new-item page of … requires “…”, which the contract does not have: pass it by field name with --set when you register": this is a field that the template added itself; tell the scribe to pass it by field name with `--set` when it registers. "the new-item page of … shows “…”, built into the type. …: hide it on that page": report it to the template maintainer, who hides it on the page for a new item; until it is hidden, the scribe passes it by field name with `--set` too when it registers this type.

## Propose what fills the slots

**Look for candidates.** They come from the snapshot:

- Types: `other_types` at the end of `.solo-lab/feishu/space.json` lists the types that were not read in full, with name, system identifier and type_key; `disabled_types` has the disabled types.
- Fields: the table of fields in the section of this type in `.solo-lab/feishu/space.md` has the field name, the field_key, the type and the options. Only custom fields can be mapped.

When there is no snapshot of this space here yet, first ask the researcher to look at the preview, and when they agree add `--apply` to write things as they are now. This step writes only files of the project and does not change Feishu. Slots that are bound can be used; for a slot that is not bound, the ledger commands that use it stop with an error.

**Judge whether it is the same thing.** Propose it only when all three match:

- The type matches. For the type of field that the contract wants see the table of slots; when a slot is mapped to a field of the wrong type, the check reports a problem all the same.
- The options are enough. The candidate field has to have all “Options the scripts need” of the table of slots.
- The meaning is the same. Look at the name, and also at which step requires it.

When you are not sure, do not propose it; ask the researcher directly. Do not put a field with another meaning in its place.

**Ask the researcher to confirm.** Put the proposal into a table, one line for each slot, and have the researcher confirm it line by line:

```text
| Slot | Name in the contract | Candidate in the space | Grounds | Argument |
| --- | --- | --- | --- | --- |
| decision.decision_status | Decision status, single choice, options PROPOSED, ACCEPTED, SUPERSEDED, DEPRECATED | “Verdict”, single choice, the same options | Type and options are the same, and only decisions have it | --map decision.decision_status=Verdict |
| project_task | Project task, main line | “Study”, system identifier topic | It has two flows: formal experiment and General | --map project_task=Study |
```

**Preview, then write.** Once the researcher has confirmed, run the preview again with `--map`. When there are fewer problems and all are bound, add `--apply`:

```bash
python3.12 -I <plugin directory>/scripts/space.py feishu --target <project directory> --live --map project_task=Study --map decision.decision_status=Verdict
python3.12 -I <plugin directory>/scripts/space.py feishu --target <project directory> --live --map project_task=Study --map decision.decision_status=Verdict --apply
```

It writes `.solo-lab/feishu/ids.json` (the binding), `.solo-lab/feishu/space.json` and `.solo-lab/feishu/space.md` (the snapshot), `.solo-lab/feishu/binding.md` (the result of the binding and what is still missing) and `.solo-lab/org/phases.md` (the table of the flows of the project task). Once it is written, check once in the project directory: the last line ends with "passed", or the problems left are all in the list of missing items already:

```bash
python3.12 -I .claude/solo-lab/bin/space.py check --target .
```

## How to write --map

| Form | What it maps | What the value may be |
| --- | --- | --- |
| `--map <type slot>=<value>` | A type | The type name in the space, its system identifier or its type_key |
| `--map <type slot>.<field slot>=<value>` | A field of this type | The field name in the space or its field_key |

- You can give several. When a name has a space in it, put the whole argument in quotes.
- Writing a mapping once is enough: the binding records the type_key and the field_key, so a later reading without `--map` keeps it, and it does not break when the type or the field is renamed in the space.
- To see which types were mapped, look at `meegle.types` in `.solo-lab/feishu/ids.json`: when the `api_name` recorded for a slot is not the identifier of the slot and the `name` is not the name in the contract either, it was mapped.
- To map only fields, Feishu need not be read. Run `python3.12 -I .claude/solo-lab/bin/space.py bind --target . --map <type slot>.<field slot>=<field name>` in the project directory: it works from the snapshot here, prints only the result of the binding and the problems, and writes no file.
- Roles, states, system fields and flows cannot be mapped; for them the space has to change.

## Write the list of missing items for the template maintainer

The space is made from the template, so what is missing has to be added in the template. Give the list to the researcher, who passes it on to the template maintainer. Once the template is updated and the space is made again or completed, run `space.py feishu --live` again.

Write the list like this:

1. At the top the name of the space, the version of the contract (`contract_version` in the output of the check) and the date.
2. Copy in the lines of the table “Problems to solve” that mapping cannot solve, with the three columns What, Problem and What to do as they are, not reworded.
3. Add a separate part “Mapped already, no change of the space needed” with the `--map` arguments that were used.
4. Remind the template maintainer: fill in the system identifier of a type and the id of a role by the identifier of the slot, and write the name as it is in the contract. The binding goes by identifiers first and by names second; a space made like this needs no mapping at the next binding.

Do not write the list into `.solo-lab/feishu/binding.md`: that file is generated again at each binding and each time the space is read again.

## After the template was exchanged or changed a lot

- The template changed flows, forms, fields or options, and the slots are all still there: no new mapping is needed. Run `space.py feishu --live` again, with the same `--map` as before when types were mapped. The lines of the preview that begin with "Changed: " are the changes of the structure; when the check passes, add `--apply`.
- `space.py check` reports "the binding was made for version … of the contract, and the plugin has version … now": the plugin that made this binding is newer than the one running now.
- When the binding was made for an earlier contract, the project was made by 1.2.x or an earlier version: snapshot, bind, check and feishu of `space.py` and the ledger commands all stop with "Set up by Solo-Lab 1.2.x or earlier: 1.3.0 does not upgrade it, nothing was written. Initialise a new directory instead.". Such a project is not bound again: `space.py feishu` refuses both the preview and `--apply`. To see its earlier records, read Feishu and the local files directly.
- The project changes to another space: the preview prints a line that begins with "Change of space: …", and `.solo-lab/feishu/binding.md` gets a section “Change of space”. The work items of the old space cannot be moved over; add `--leave-old-items` to write only after the researcher has confirmed that they stay in the old space. For the steps go by the skill `solo-lab:setup`.

## What you do not do

- Do not change the configuration of the space on the web page: do not make, change or delete types, fields, roles, states and flows, and do not enable a disabled type. Report what is missing to the template maintainer.
- Do not put another field in the place of one that is missing, and do not map an object with another meaning just to make the check pass.
- When the binding uses `--map` and the researcher has not checked the preview, do not add `--apply`.
- Delete nothing in Feishu.
