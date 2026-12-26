# The Feishu space: contract, binding and snapshot

## Three layers

The Feishu project template and the plugin are released separately. The plugin has no structure of the space built in and reads the space when it runs; what the scripts handle by meaning is agreed beforehand. The two meet in three layers:

| Layer | What it has | Where | Who writes it |
| --- | --- | --- | --- |
| Contract | The slots that the scripts handle by meaning: 5 types, 28 fields, 11 roles, the states each type has to have, the rules for the archive node and for checking what is frozen, how the state flow of researcher to-dos goes, and the link of the reference template | `orgspec/contract.json` of the plugin; the copy in the project is in `.claude/solo-lab/orgspec/` | The plugin |
| Binding | Which type, field, role and state of this space each slot stands for | `.solo-lab/feishu/ids.json` of the project | `space.py feishu --apply`, run only in a session of the researcher |
| Flows and forms | Which flows there are, how their nodes are arranged, who accepts each step and what it requires, what a new item requires | Only in the Feishu space. The snapshot read from it is in `.solo-lab/feishu/space.json` and `.solo-lab/feishu/space.md` | The template |

- Fields that are not slots are read and written by the scripts by name. When the template adds fields, changes a flow or changes what is required, and the slots are all there, the plugin need not change.
- The ledger scripts trust the binding, so there is only one way to write it. A session with a role may read the space and read the snapshot again, and does not write the binding.
- Before it is bound the ledger scripts neither read nor write Feishu.

## Where the project space comes from

Each project has one space, whose name stands in `feishu.meegle_space` of the task file; by default it is the project name.

- The space does not exist: the session that initialises makes it from the template, see `create-space.md`.
- The space is there already: bind it right away. It has to be a space that was made from the template and meets the contract; what does not match is dealt with by the skill `solo-lab:space-bind`.
- Building and changing the template is not part of the initialisation. When the space lacks types, fields, roles or flows, report what is missing to the template maintainer. The description, the structure and the building manual of the template are in the plugin repository, in the directory of the Feishu project template under `docs/`.
- A project space is made by the template as it is at that moment. Whether later changes of the template get into a space that is there already was not verified; proceed as if they do not.

## Binding

```bash
python3.12 -I "$PLUGIN/scripts/space.py" feishu --target <project directory> --live
```

```bash
python3.12 -I "$PLUGIN/scripts/space.py" feishu --target <project directory> --live --apply
```

Without `--apply` it is a preview: it only reads Feishu, writes no file, and prints the whole of `.solo-lab/feishu/binding.md` at the end. There is one exception: when the space does not exist, the preview too records the name it looked for in `.solo-lab/feishu/ids.json` (`meegle.not_found`), and binds nothing. It reads `.solo-lab/task.json` of the project, so `init --apply` has to come first.

**Find the space.** Each time it searches Feishu for exactly the space that the task file names; a name, a simple_name and a project_key all work. When there is none it reports an error with the link of the template; when there is exactly one it uses that; when there are two or more it stops and lists the simple_name and the project_key of each. A name may come to stand for another space, a key does not, so it searches each time.

**A space that the initialisation made.** The command line has no query that only reads and shows whether this account can edit a space (meegle 1.0.27). When the initialisation makes a space from the template, whoever makes it is its administrator, so that is recorded: when the first binding finds the very name that was not found the time before, `ids.json` records `meegle.created_by_init`, and by that the layer "Scribe's writes" of the check reports "Feishu project space: writable, …". It is not recorded when a space that was there already is bound, or when the project changes to another space.

**Read the structure.** It reads the fields and options, the roles, the required fields of a new item, the states and the flows of the types in the contract. For each flow it reads the nodes, who accepts them and the required fields from one work item of that flow. Researcher to-dos use the defect type that is built into the space (system identifier `issue`), which goes through a state flow: it has no nodes, and the snapshot records it as "A state flow, without steps.".

**Fill the slots.** For each slot it looks in the order below, and the slot is bound only when exactly one matches:

1. What `--map` names.
2. The key recorded at the last binding, when the space still has it.
3. The identifier: for a type the system identifier, for a role the role id, for a field the integration identifier. The command line can read the integration identifier only of the fields that the page for a new item requires.
4. The name. States have no identifier to go by, so they are found by name only.

**Check the flows.** Each flow has exactly one last node, and the scribe accepts it; each node has exactly one role of the contract; the signature field and the conclusion field are required at some node; the fields on the freeze list are required at the step of the signature or before it; each node of a project task other than the archiving has a state of the same name (the command line cannot read the rule that calculates the state, so it is not checked). Project tasks have a flow for work that is not an experiment: exactly one of its steps requires “Code spec”, that step is Product's, exactly two steps of the Issuer come before it, and Maker, Reviewer and Publisher have one step each, in this order. No step of the other flows may require “Code spec”. A flow without a work item, whose nodes cannot be read, and a field built into the type that the page for a new item shows (other than the name and the flow type) are only reminders, not problems. For researcher to-dos neither nodes nor archiving are checked, only whether the states that the scripts go through are there; when the space has it configured as a flow of nodes, that is a problem.

**The task list.** It looks for the Feishu task list of the project by “<name of the space>: waiting for the researcher”: when exactly one has this name it is recorded; when there is none, the preview only says so and `--apply` makes it; when there are two or more it does not choose by itself. The Feishu tasks that go with researcher to-dos, and those of the decisions and quick decisions that wait for the researcher, are all made in this list, assigned to the researcher.

**Write.** `--apply` writes these:

| File | What it has |
| --- | --- |
| `.solo-lab/feishu/ids.json` | The project_key, simple_name and name of the space, the key each slot is bound to, the time of the binding `bound_at`, the version of the contract, the open_id of the researcher, the identifier of the Feishu task list, the space_id of the knowledge space |
| `.solo-lab/feishu/space.json`, `.solo-lab/feishu/space.md` | The snapshot of the structure of the space, the former for the scripts, the latter for people |
| `.solo-lab/feishu/binding.md` | The result of the binding, the problems to solve, the reminders, the knowledge base nodes still missing, and the few things that were read back |
| `.solo-lab/org/phases.md` | The nodes of the flows of the project task, who accepts them and the required fields |

- The space meets the contract only when the output has "Contract check (contract_version …): …" "passed" (the version is 5). When there are problems it says "… problems, see “Problems to solve” in .solo-lab/feishu/binding.md".
- It can be written with slots that are not bound yet: a ledger command that uses one stops with an error, and works once it is bound. When not one type is bound, only the space and the open_id are recorded, without a time of the binding, and the ledger scripts still neither read nor write Feishu.
- Types and fields with another name are mapped with `--map`; for how to write it and how to judge see the skill `solo-lab:space-bind`. Roles, states and flows cannot be mapped; for them the space has to change.
- Once the binding is written run `init --apply` again; only then do `CLAUDE.md`, `.solo-lab/feishu/README.md` and the opening list have the identifiers of the space.

## When to read the snapshot again

A flow can be read only from a work item. A new space has no work items, so the binding has the reminder "… has no work item yet, so its steps cannot be read; read the space again once the first one is registered" for each flow.

| When | Who | Command |
| --- | --- | --- |
| The first project task of a flow was registered: the output of the registration says to read the space again next | The scribe, right after the registration | `python3.12 -I .claude/solo-lab/bin/space.py snapshot --target . --apply`, which updates the snapshot, `.solo-lab/org/phases.md` and `.solo-lab/feishu/binding.md` together and does not change the binding |
| The configuration of the space was changed | Any session | The same, see the skill `solo-lab:space-read` |
| A state was renamed | A session of the researcher | Bind again: `space.py feishu --live`, and with `--apply` once it is checked |

When slots are added to the contract or removed from it, `contract_version` goes up by one, and a binding made for an earlier contract is not bound again. This is so for projects made by 1.2.x and earlier versions: the commands that read and write Feishu and `space.py feishu` all stop with "Set up by Solo-Lab 1.2.x or earlier: 1.3.0 does not upgrade it, nothing was written. Initialise a new directory instead.".

When `workitem.py` moves a node on, it reads the nodes of this work item at each step and does not depend on the snapshot. The snapshot serves to turn the names of fields and options into the keys of the space, and to explain the space.

## The knowledge space and its nodes

Each project has one knowledge space, whose name stands in `feishu.wiki_space` of the task file; when it is not there, the project name is used.

- `space.py feishu --live` goes through all knowledge spaces that the researcher can see before it judges. When exactly one has the name, its space_id is recorded; when none has, the preview only says so and `--apply` makes it; when two or more have, it does not choose by itself but stops and asks the researcher to decide.
- The skeleton is 7 nodes, all at the top level: Project tasks, Constraints, API docs, Releases, Lessons, Researcher to-dos, Archived tasks. For each project task that is registered, its own seven nodes are made under the charter as well. The documents of the three nodes Constraints, API docs and Releases themselves are standing documents; when they are made a note is written into them that says who writes this page and what each entry has. One that has text already is left as it is.
- The scribe makes the nodes: `docs.py ensure-node all --apply`, with the result in `.solo-lab/feishu/ids.json`. A node at the top level that has the same title already is used and not made again; running it again makes no duplicates. While it makes the nodes it also records the tenant domain (`wiki.tenant_domain`), which the link of the knowledge space needs: the answer to a new node has no link, so it is got by reading the information of the node once after it is made.
- When a node is there and only its name differs, first ask the researcher to change it to the name in the list on the web page, or another one is made. The command line has no command to rename a node; the title of a node follows the first-level heading of its document.
- Request packages, delivery documents and decision packages go into the nodes of their project task. When a project task is archived, the charter and the documents under it are moved as a whole tree under “Archived tasks”; the nodes themselves are moved, so the links stay the same.

## .env

```bash
python3.12 -I "$PLUGIN/scripts/setup.py" env --target <project directory> --apply
```

It writes two lines into `.env` of the project directory, so that the researcher and other tools can find these two places:

```text
# solo-lab: generated from .solo-lab/feishu/ids.json
FEISHU_PROJECT_URL=https://project.feishu.cn/<simple_name>
FEISHU_WIKI_URL=https://<tenant domain>/wiki/space/<space_id>
```

- Both lines are generated from `.solo-lab/feishu/ids.json`, and the scripts still go only by `ids.json` for the binding. Running it again replaces only these two lines; the other lines of `.env` are not touched and not shown. It writes only links, no tokens and no passwords.
- The tenant domain is recorded in `ids.json` when the scribe makes the knowledge base nodes, so this step comes after the scribe's writes at initialisation.
- The layer "Feishu" of `check.py check` checks whether these two lines are there and match `ids.json`.

## Changing to another space

This is for a project that is already bound and has to change to another project space, for example because the first one was made wrongly. Avoid it while the project is under way: the plugin cannot move work items.

1. **Prepare the new space.** Make it from the template. Before the binding you can check it once with a command that only reads; go on only when the last line is "This space meets the contract: a project space made from it is bound without --map.":

   ```bash
   python3.12 -I "$PLUGIN/scripts/space.py" template --space <name, simple_name or project_key of the new space>
   ```

2. **Change the task file.** Copy `.solo-lab/task.json` to a place outside the project directory and write the new space into `feishu.meegle_space`. When the old and the new space have the same name, write the simple_name or the project_key of the new one, not the name. Once it is changed run `init --task <changed file> --apply`.
3. **Preview.** `space.py feishu --live` prints "Change of space: old space “…” (simple_name …, project_key …) → new space “…” (simple_name …, project_key …); ", and `.solo-lab/feishu/binding.md` gets a section “Change of space” with the name, simple_name and project_key of both spaces and whether the old space still has work items.
4. **When the old space has work items, stop first.** Making them again in the new space gives them other work item IDs, and the IDs in the receipts, the drafts and the session names here all stand for the old space. The old space stays as an archive, and the ledger no longer reads or writes it; whether a work item that is not finished is made again in the new space is for the researcher to decide, one by one. Once the researcher has confirmed, add `--leave-old-items` when you write. When the old space could not be queried, the new binding is written only with this option as well.
5. **Write.** `previous_spaces` in `.solo-lab/feishu/ids.json` records the key and the name of the old space, the time of its binding, the time of the change and the types of the work items that stay in it. Once it is written run `init --apply` again.

- The name in the task file is not found, and it is the very name of the space bound last: it is treated as a space that was renamed in Feishu. The key of the last time stays in use, and it reminds you to change the task file to the new name.
- When the space in the task file is not the one that is bound, the ledger scripts stop until it is bound again.
- Changing the project space does not change the knowledge space, and the knowledge base nodes stay as they are. Whether the old space stays is for the researcher to decide, and only they in person can delete a space.

## The plugin does not configure views

Neither the initialisation nor any role makes, changes or queries views, and which views the space has does not affect whether it is ready. The ledger is read only by the conditional queries of `ledger.py`: `queue`, `todo`, `verifying`, `open`, `cross`, `tasks`, `recent` and `source:<ID>`.

## Pitfalls of the command line

The behaviour below was measured on real spaces. The scripts allow for it already; it helps when you look into a problem by hand:

- A flow has to be read from a work item: `workflow get-node`. Which flows a type has is read from the options of the field `template`; which states it has, from the options of the field `work_item_status`.
- A type with a state flow has no nodes: `workflow get-node` on one of its work items reports that it is not in node mode. `workflow list-state-transitions` shows which states it can change to, and `workflow transition-state` changes the state. The defect type gets from Open to Closed only by way of Resolved, and the completion date of the system is written only when it changes to Closed.
- `workitem meta-fields` has 50 on a page and `workflow get-node` has 20, so reading the structure means going through the pages. `meta-types` also lists the system types that are disabled.
- `meta-fields` reports a multi-line text as text, the same as a single-line text, so the contract check cannot tell the two apart.
- When a work item is made, always pass `field_value` as a string, and a date as the string of a millisecond timestamp; a number is refused. An empty string clears a text, number, link, single-choice or date field.
- Write a date field as noon UTC of the wanted date. The web page shows it in the time zone of whoever looks, and so everybody from UTC-12 to UTC+11 sees the same day.
- When a node is confirmed and required fields are missing, the error of Feishu names only the first one missing. To list them all use `workflow list-state-required --mode unfinished`. A node that is not reached yet cannot be confirmed, but its fields can be filled in beforehand.
- Going back needs a reason. After it the field values filled in are still there, so when `workitem.py` goes back it clears the required fields of the steps that are to be done again: of requests and decisions, those of the steps gone back over; of a project task only those of the steps that are done again, the ones `--keep` does not name; “Sign-off decision” stays.
- The operation log lags: an operation just done cannot be found for a few seconds up to one or two minutes. Reading nodes and work items is immediate.
- The types other than researcher to-do come with two system states of their own, one for started and one for terminated; a researcher to-do has only the terminated one. The scripts know the terminated state by its identifier (`closed`, and `systemEnded` for a researcher to-do) and take what it is called now from the snapshot of the space: when the words it shows were changed in Feishu, run `python3.12 -I .claude/solo-lab/bin/space.py snapshot --target . --apply` to read again. MQL does not leave out terminated work items by itself, so the queries of `ledger.py` all leave them out explicitly. The command line cannot terminate a work item; that is done on the web page.
- As a table name MQL takes the type_key or the name that the type has now, not the system identifier. To test for empty use `IS NOT NULL`; a field that was cleared to an empty string counts as empty.
- The web link of a work item is `https://project.feishu.cn/<simple_name>/<system identifier of the type>/detail/<work item ID>`; the simple_name and the project_key cannot stand for each other.
- “Related work item” and “Source task” hold a work item ID as single-line text.
- lark-cli reads an `@file` only from the current directory, `/tmp` and `~/files`, so the ledger scripts always pass the text through standard input with `--content -`.
- `docs +create` returns only the docx link and the document_id. Use `wiki +node-get` to get the knowledge base node for them; the main document field holds the `/wiki/` link.
- All sessions use the researcher's one Feishu account, and Feishu cannot tell which of them writes: the ledger scripts ask who runs them, and the hook refuses a write typed out past them.

## Not measured, handled on a guess for now

| Assumption | When it does not hold |
| --- | --- |
| A space made from the template passes the contract check, with the same identifiers as the template | See “Not verified” in `create-space.md` |
| `https://<tenant domain>/wiki/space/<space_id>` opens the home page of the knowledge space | Use the link of the root node of the knowledge space instead; the script generates only the former for now |
| When the researcher is not an administrator of the space, a node without an owner can be confirmed as well | It was tested and works when the researcher is one. The space is usually made by the researcher, who is then its administrator |
| Correcting “Related work item” (`docs.py relink`) works on a real space as it should | There are only offline tests: at the first use preview first, then run it on a test item. The other ledger commands that touch Feishu documents were all gone through on a real space: making the main document at the registration, uploading a Delivery doc, moving documents at the archiving, and uploading a local file directly |
