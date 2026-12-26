---
name: space-read
description: Understand the Feishu project space this project is bound to. Run space.py snapshot to read the structure of the space again, then explain which types of work item there are, which flow each goes through, who accepts each step, what has to be handed in when it is done, and what a new item requires. Use it when a session with a role starts, when it gets a type of work item it does not know, and after the configuration or the template of the space was changed; when the user asks, in any language, “which flows does this space have”, “whose step is this”, “how does this kind of work item go”, “which fields have to be filled in” or says “read the space again”; and when a template maintainer checks a template space. It only reads Feishu and does not change the configuration of the space. A flow can be read only from a work item, so the steps of a flow without one cannot be read. When a slot is not bound or a name does not match, use space-bind instead.
---

# Understanding the space

The plugin has no flows built in. Which types of work item this project has, how each goes, who accepts each step and what has to be handed in all stand in the Feishu project space. `space.py snapshot` reads the structure of the space into two files: `.solo-lab/feishu/space.json` for the scripts, `.solo-lab/feishu/space.md` for people. This skill does two things: it brings the snapshot up to date, and then explains the space by the snapshot.

To know only which step a work item is at and what is still missing, do not use this skill; run `python3.12 -I .claude/solo-lab/bin/ledger.py next <work item ID>`.

## First read it again

Run in the project directory:

```bash
python3.12 -I .claude/solo-lab/bin/space.py snapshot --target .           # preview: reads Feishu, writes no file
python3.12 -I .claude/solo-lab/bin/space.py snapshot --target . --apply   # writes .solo-lab/feishu/space.json, space.md, binding.md and .solo-lab/org/phases.md
```

The preview runs only meegle commands that read. It prints what changed against the last snapshot, each change beginning with "Changed: "; the tables of the flows; and which files would change (`[unchanged]`, `[new]`, `[updated]`). Once the project is bound, a contract check stands at the end as well. It checks the same as `space.py check` below, against the structure just read. `--apply` also writes `.solo-lab/org/phases.md` and `.solo-lab/feishu/binding.md` again. The problems the check finds go into “Problems to solve” of `binding.md`, and the binding does not change. Go by the changes for what to do next:

| What the preview shows | What to do |
| --- | --- |
| No line "Changed: ", and there is a snapshot here already | The snapshot is up to date. There is nothing to write; explain right away |
| There is no snapshot here yet | Add `--apply` to write it |
| Fields, options or roles were added, removed or renamed; "…: the steps, the acceptors or the required fields of the flow “…” changed" | Add `--apply` to write it, then run the contract check. When a flow or a role changed, tell the entry what changed |
| "…: … renamed: …", and what is renamed is states | Add `--apply` to write it, then run the contract check, which reports "in the space it is … now, and in the binding …". Report it to the entry, and ask the researcher to bind again. Until then the ledger queries by state still use the old name and find nothing |
| "the type “…” is gone (or disabled)" | Do not write yet, and report it to the entry: this type was deleted in the space, or disabled. Bind again with the skill `solo-lab:space-bind` |

Once it is written run the contract check. It looks only at the snapshot and the binding here and does not read Feishu:

```bash
python3.12 -I .claude/solo-lab/bin/space.py check --target .
```

When the last line ends with "passed", go on to explain. When it lists problems, report them to the entry, which has them dealt with by the skill `solo-lab:space-bind`.

When the pool opens, the sessions all start at the same time, and not every one has to read the space again. The time of reading stands at the top of `.solo-lab/feishu/space.md`; when it was read today, explain by it as it is.

When a command did not run through, its output begins with "Error: " and the exit code is 2:

| Output | What to do |
| --- | --- |
| ".solo-lab/feishu/ids.json has no project_key: run space.py feishu --live --apply first, which finds the project space" | The project is not bound to a space yet. Report it to the entry, and ask the researcher to bind it by the skill `solo-lab:setup` |
| ".solo-lab/feishu/space.json is not there yet: run space.py snapshot --target <project directory> --apply first" | There is no snapshot here yet; first run `snapshot --target . --apply` |
| "--target <project directory> is missing" | Add `--target .` |
| "… cannot be run: …", "… failed (exit code …): …" | meegle is not installed properly, the login has expired, or a permission is missing. Try once more; when it still does not work, report the text to the researcher word for word |

## Then explain it

What you explain rests on the snapshot. See it with the commands below, or read `.solo-lab/feishu/space.md` directly:

```bash
python3.12 -I .claude/solo-lab/bin/space.py show --target . flows     # one table for each flow: step, node, who accepts it, required when it is done
python3.12 -I .claude/solo-lab/bin/space.py show --target . fields    # the whole structure: the flows, and for each type the roles, the states, what a new item requires and the table of fields
python3.12 -I .claude/solo-lab/bin/space.py show --target . binding   # which type each slot of the contract is bound to, and how many fields, roles and states are bound
```

Explain in this order:

1. The name of the space, and when the snapshot was read.
2. The types in use, and which flows each has. Mention the disabled types in a sentence.
3. Each flow by its table: the number of the step, what the node is called, who accepts it, what is required when it is done. The script read the table from the space: explain by it, do not change the names of the nodes, and add nothing from memory.
4. Whoever accepts a step signs it off, and brings in the teams that do the work with request packages. For which session an acceptor in the table stands for, see the table below.
5. What a new item of each type requires. Before a draft is registered, all of this has to be readable from the draft.
6. Say plainly what cannot be read, for example which flow has no work item yet.

| Acceptor in the table | Who that is |
| --- | --- |
| The name of a team, such as Product, Algorithm or PMO | The coordinator of this team |
| Issuer | The coordinator of the team that the field “From” of the work item names |
| Assignee | For a same-team request the task session or the coordinator of the team that the field “From” names; for a cross-team request the coordinator of the team that takes it on |
| Researcher | The researcher in person; it needs a decision of theirs |
| Scribe | The scribe, which does the “Archive” at the end of each flow |

A step whose required fields have the signature field “Sign-off decision” needs a decision that the researcher has approved first; the ID of that decision goes into the field.

Choose what to stress by who listens:

| Who listens | What to stress |
| --- | --- |
| The researcher | Which types of work item there are and how many steps each has; which steps need their decision or signature |
| The coordinator of a team | The steps its own team accepts, and what each requires when it is done; for the requests it sends and the requests it takes on, at which step it is its turn |
| A task session | Which steps the request in its hands goes through, which of them are its own, and what to hand in when it is done: the first step of an assigned request is “Agree on plan”, for which it hands in the plan and the sender confirms it |
| The scribe | What a new item of each type requires; the last step of each flow is the archiving |

## What the snapshot does not show

- A flow can be read only from a work item. For each flow the script looks for a work item that goes through it and reads the nodes from that one. When the flow has no work item yet, its nodes cannot be read, and in the place of the table stands "This flow has no work item yet, so its steps cannot be read; read the space again once the first one is registered." Then you can explain only the fields, the roles, the states and the required fields of a new item of this type; do not put a flow from elsewhere in its place.
- What is read is the flow of that one work item. To move a particular work item on, go by `ledger.py next <work item ID>`, which reads the nodes of this very work item at that moment.
- Which state a work item shows while a node is under way is not in the snapshot. How states and nodes go together is a calculation rule in the space that the command line cannot read; the snapshot only lists which states each type has.
- Only the types that match the contract by name or system identifier are read in full. Of the others only the name is recorded, and the disabled types are listed apart.
- The snapshot is the structure at the moment of reading. When the configuration of the space changes, the snapshot does not change with it; read the space again.
- `.solo-lab/org/phases.md` is the table of the flows of the project task, and `snapshot --apply` writes it again by the snapshot just read. When the flow of the project task changed, tell the entry what changed once it is written.

## For the template maintainer

To check whether a template space meets the contract no project directory is needed. This command only reads Feishu and writes nothing:

```bash
python3.12 -I <plugin directory>/scripts/space.py check --space <space name, simple_name or project_key>
```

Exit code 0 means it passed, 1 means there are problems, listed one by one, and 2 means the command did not run through. A flow can be read only with a work item, so check when each flow has one sample work item.

To write the description of the structure for a template, first read the template space into a snapshot file, then generate the description from it. The snapshot file has the keys of the space in it, so keep it outside the repository; the generated description has no keys:

```bash
python3.12 -I <plugin directory>/scripts/space.py export --space <space name> --out <space.json>
```

```bash
python3.12 -I <plugin directory>/scripts/space.py show --snapshot <space.json> structure
```

`<plugin directory>` is the root directory of the plugin, two levels up from the directory of this skill.

## What you do not do

- Do not change the configuration of the space. This skill only reads.
- Do not fill in a flow that cannot be read. A flow guessed from the reference template may differ from the one in this space.
- Do not deal with the binding. When a slot is not bound or a name does not match, use the skill `solo-lab:space-bind`.
