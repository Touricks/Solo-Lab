# The commands of the ledger scripts

The scripts are in `.claude/solo-lab/bin/` of the project, and their originals in `scripts/` of the plugin: `ledger.py`, which reads the ledger (anybody may use it); `docs.py`, which writes documents (anybody may make one; the few things that are for certain sessions only are checked by the script); `workitem.py`, which writes work items (the scribe alone); `todo.py`, which writes researcher to-dos (the session that raises one runs it itself). Run them in the project directory, in the form `python3.12 -I .claude/solo-lab/bin/<script> <subcommand> …`: the permissions of the project let only this form through.

They read these things:

| File | What is in it | Who writes it |
| --- | --- | --- |
| `.solo-lab/feishu/ids.json` | The binding: the project_key, which type, field, role and state of this space each slot of the contract stands for, the knowledge space and its nodes | `space.py feishu --apply`; `ensure-node` adds nodes to it |
| `.solo-lab/feishu/space.json` | The snapshot of how the space is built: the fields and options, roles, states and flows of each type, and the fields required when one is made | `space.py feishu --live --apply`, `space.py snapshot --apply` |
| `.claude/solo-lab/orgspec/` | The rules, the term file, the contract with the slots, and `data.json`, the table of the keys of a data file | Copied from the plugin when the project is set up |

The names of fields and options are turned into the keys of the space by the snapshot. For steps the snapshot is not used: they are read from the work item each time.

## Three ways to run

| Way | How to get it | Reads Feishu | Writes Feishu |
| --- | --- | --- | --- |
| Preview | The default | Yes | No, prints "Would run: …" |
| Apply | Add `--apply` to a write command | Yes | Yes. Each write command is recorded in `.solo-lab/feishu/write-log.jsonl`, with the session that wrote it. A confirmation and a roll-back read the step back after they wrote, and a registration checks the people in the roles |
| Offline | Put `--offline` before the subcommand | No, prints "Would read: …" | No. For tests, and to see the commands without a network |

- Of the write commands of `workitem.py` only `register` is previewed first: check the meegle commands it prints, then add `--apply`. `update`, `comment`, `reply`, `confirm`, `send-back`, `deprecate`, `overturn`, `rollback`, `forward`, `archive` are written with `--apply` right away, and the script checks before it writes all the same. The write commands of `docs.py` are previewed first: check the lark-cli commands they print, then add `--apply`. The lines with results in a preview begin with "Preview: this would …", and the last line is "This is a preview, and nothing was written in Feishu. …". Only a line that begins with "Uploaded: ", "Registered: ", "Revised: ", "Confirmed: ", "Rolled back: ", "Fast-forward: " or "Archived: " means that it was written.
- While a command runs with `--apply` it holds the write lock `.solo-lab/feishu/.ledger.lock`. Only one write command runs at a time, and the next one waits 60 seconds at most.
- Exit codes: 0 is done; 1 is an error, and the output begins with "Error: "; 2 is wrong arguments.

## What all commands have in common

Write the ID of a work item as a number, `2101`, without `#`: a shell takes a word that begins with `#` for a comment. The same goes for `--task`.

`--type <type slot>` is there for confirm, rollback, forward and update. It is needed only when the type of the work item cannot be read, and always in an offline preview. The type slots are `project_task`, `same_seq`, `cross_request`, `decision`.

### How to write the fields

`--set <field>=<value>` is there for register, confirm and update of `workitem.py`, and can be given more than once. There are three ways to write a field:

| Way | Example | Note |
| --- | --- | --- |
| The identifier | `--set main_doc=…`, `--set decided_text=…` | The way to write it in commands: it does not change when the name in Feishu does. For a field of the contract it is the identifier of the slot, see the tables of slots in `structure.md`; for one without a slot, the identifier in the group `field` of the terms `.claude/solo-lab/orgspec/terms.en.json` |
| The name of the field in the space | `--set '<name of the field>=…'` | Goes for each field of this type; when the name has a space in it, put the whole in quotes. When more than one field has the same name it cannot be told which is meant: write the field_key |
| The field_key | `--set <field_key>=…` | Look it up in the table of fields of this type in `.solo-lab/feishu/space.md` |

### How to write the values

| Kind of field | How to write it | Example |
| --- | --- | --- |
| One line of text, several lines of text, link | As it is | `--set run_ids='run-0101, run-0102'` |
| Date | `YYYY-MM-DD`, a date that exists; it is stored as noon UTC of that day | `--set <date field>=2026-12-01` |
| Number | A number, which can have a decimal point and a minus sign | `--set total_budget=120` |
| Switch | “yes” or “no” | `--set <switch field>=yes` |
| Single choice | The identifier of the option, or its name. The identifiers are in `.claude/solo-lab/orgspec/terms.en.json`: those of `conclusion` in the group `option`, those of the teams in the group `seq` (Researcher of `sender` is in the group `role`, with the identifier `researcher`) | `--set conclusion=supported` |
| Multiple choice | The name of the option, one at a time | `--set <multiple-choice field>=<name of the option>` |
| Clear it | Leave the value empty | `--set context_doc=` |
| Read a file | `@file`, looked for in the current directory first, then in the project directory | `--set decided_text=@.solo-lab/packages/drafts/pmo/decided.md` |
| The document of a step | `@file` for a link field: the content is not read, and nothing is uploaded. By the file and its content the script finds the document that `docs.py attach` put up and fills in its link; when it was not put up, or the file changed since, it stops and prints the `attach` command to run. `confirm` and `update` take it, `register` does not | `--set spec_doc=@.solo-lab/spec/spec.md` |

When the `@file` is not found, it stops as long as that looks like a file name (one word, or with a `/`, an extension or a `<placeholder>`); a text with a space in it is written as it is, such as `@Alex has not approved the budget`. To write a text that begins with @, use `@@`. The file has to be UTF-8 text.

## The data file

A request package, a delivery doc, a decision package, a charter, a one-pager and a quick decision are each written as two files of one name in the draft directory of its team, `.solo-lab/packages/drafts/<team>/`. `<draft>.md` is the text, for people. `<draft>.json` beside it is the data file, for the scripts. A command takes the path of the `.md`.

| `kind` | Document | Keys beside `kind` | Example |
| --- | --- | --- | --- |
| `request` | Request package | `title`, `from`, `to`, `source_task`, `raised_by` | `.claude/solo-lab/templates/request.json` |
| `delivery` | Delivery doc | `from`, `answers`, `made` | `.claude/solo-lab/templates/delivery.json` |
| `decision` | Decision package | `title`, `from`, `source_task`, `raised_by`, `channel`, `urgency`, `wanted_by`, `reversible`, `criteria`, `undo_cost`, `default`, `executor`, `researcher_action`, `options`, `frozen`, `supersedes`, `affected`, `signs`, `cites`, `cites_from`, `decided_text` | `.claude/solo-lab/templates/decision.json` |
| `task` | One-pager in the flow General, Charter in the other two | `title`, `short`, `from`, `flow`, `source_task`, `roster`, `skips`, `code_repo` | `.claude/solo-lab/templates/charter.json` |
| `brief` | Quick decision | `title`, `from`, `source_task`, `raised_by`, `options`, `executor`, `promote` | `.claude/solo-lab/templates/brief.json` |

- What each key takes stands in the template beside the example.
- Leave no key out. Where there is none, write `null`, or `[]` in a list, `{}` in `skips` and in the `irreversible` of an option, and `"none"` in `code_repo`. A key that the kind does not have is refused.
- In `roster`, `skips` and `code_repo`, `null` says that it is not decided yet. The three are decided together: write all of them, or `null` in all of them. Only a task of the flow General has them; in the other two flows they stay `null`.
- The scripts write `work_item`, when the draft is registered, and `version`, with each next version. A new draft has neither.
- The scripts write the lines at the top of the document from the `.json`, and the table of the options or of what was decided. Below the text of a decision they write the section “Already settled”. Write none of this in the `.md`, and no title line: the title comes from `title`. The text begins with a heading or a sentence, not with a list or a table.
- Where the text and the `.json` say different things, the `.json` counts.
- To check a draft, run `docs.py upload <draft>` without `--apply`; for a quick decision, `docs.py brief <draft>`. It names everything that is wrong at once, by key. When nothing is, it shows what the document will open with.

A work item keeps what the scripts need of the data file in its field “SoloLab data”, as JSON. Beside the author's keys it has what the scripts add: `version`; `made` in a request, from the delivery that answers it, and `delivered`, the version of that delivery; `decided_by`, `decided_at`, `option`, `sent_back` and `superseded_by` in a decision; `eval_set_version`, `cost_cap_usd`, `input_output`, `how_it_runs`, `passing`, `acceptance` and `environment` in a project task, from `docs.py attach`, and `approved`, from the decision the researcher approved it with; `roster`, `skips` and `code_repo` in a task of the flow General, from the data file of its one-pager, once “Refine idea” is confirmed. The registration receipt `.solo-lab/packages/sent/<ID>.json` has the author's keys under `data`, the scripts' own under `script`, and under `field` the text that was last written into the field. No session edits the field or the receipt by hand.

### Where Feishu and the files here differ

A command looks before its first write. Where Feishu and the files here say different things it writes nothing and shows both.

| It says | What counts | How to go on |
| --- | --- | --- |
| "Nothing was written: … has been edited on the web since it was last written or pulled. …" | What the document says now | Bring each place it lists into the two files: a line above the text into the key it names in the `.json`, any other into the `.md`. Of a place below which it says that the script writes it, “Already settled” for one, bring only what somebody added there. Leave out only what the researcher says is to go. Then run the same command again with `--replace` |
| "Nothing was written: … was not read back after it was last written, …" | What the document says now | Read the document and bring what was edited there into the two files. Then run the same command again with `--replace` |
| "Nothing was written. The field … of #… does not agree with the receipt here: …" | Feishu, when the change was meant | Run `docs.py pull <ID> --apply`: the receipt and the `.json` take the change. The scribe then runs `workitem.py update <ID> --data --apply`, which puts it into the fields that say the same for people, “Urgency” for one. The lines at the top of the document follow with the next version. Then run the same command again |
| "Nothing was written. The field … of #… does not agree with the receipt here: …" | The receipt, when it was not | The scribe runs `workitem.py update <ID> --data --apply`: the field is written back. Then run the same command again |
| "Nothing was written. Who does each step of #…, or which steps are skipped, has been edited on its one-pager, …" | What the researcher says | The coordinator it names puts the change into the `.json`, or leaves the files as they are when it is not to stay. It then runs `docs.py revise <ID> <draft> --note '<what changed>' --replace --apply`, and when the change is to stay, asks the scribe to run `workitem.py update <ID> --data --by <session> --note '<why>' --apply`, with itself as `<session>`: until then the scripts go by the old one. Before “Refine idea” is confirmed that is not needed. Then run the same command again |
| "Nothing was written. Who does each step of #…, or which steps are skipped, was changed in its one-pager, …" | The one-pager, when the change is meant | The coordinator it names asks the scribe to run `workitem.py update <ID> --data --by <session> --note '<why>' --apply`, with itself as `<session>`: the scripts go by the change from then on. When it is not meant, that coordinator puts what it was back into the `.json` and writes the next version. Then run the same command again |
| "Nothing was written: there is no registration receipt of #… in this project, …" | Feishu | Run `docs.py pull <ID> --apply`: it writes the receipt and the two files anew, and names what Feishu does not have. Then run the same command again |
| "Nothing was registered: … or the data file beside it has changed since the upload, and …" | The author's files | The author runs `docs.py upload <draft> --apply`; the link of the document stays. Then register it again |
| "Nothing was registered: the lines at the top of … have been edited on the web since the upload, …" | What the document says now | The author puts what counts into the `.json`, and an edit of the text into the `.md`, and runs `docs.py upload <draft> --replace --apply`. Then register it again |

A command that fails after its first write is another matter: it says what is written, and prints the commands that go on from there. See “When a command fails”.

## Commands that read

### get: read a work item

```bash
python3.12 -I .claude/solo-lab/bin/ledger.py get <work item ID> [--raw]
```

```text
#2105  Same-team request  To start  Request package (Alg-coordinator): Score round 2 again on the held-out set
  From (sender): Algorithm
  Main doc (main_doc): https://<tenant domain>/wiki/<node>
  Source task (task_ref): 2101
```

- The first line has the work item ID, the type, the state and the name; when the type has more than one flow, the name of the flow follows the type, such as “Project task·Formal experiment”.
- Each line below is a field that has a value; those not filled in are not shown. A field of the contract has the identifier of its slot in brackets after it.
- When working notes hang under this work item, there is one more section at the end, "Working notes:", with a line for each: the title, who uploaded it first, which version it is, under which node or document it hangs, the link. It is read from the receipts in `.solo-lab/packages/sent/` of this project.
- Of a project task, a line that begins with "Approved on …" says what the researcher approved: the day, the decision or “on the web page”, and each document with its link and the revision it had in Feishu then. "Not approved yet: …" names documents that are there without an approval. Both are read from Feishu, so any computer says the same. "What the researcher approved cannot be told: …" stands there when somebody left “SoloLab data” in a state that cannot be read: put that right first, by the line on it further down.
- “SoloLab data” is left out: it is for the scripts. When it says something else than the receipt here, a line says so: "… does not agree with the receipt here: …"
- `--raw` prints what meegle returned as it is.

### next: who accepts this step, and what is still missing

```bash
python3.12 -I .claude/solo-lab/bin/ledger.py next <work item ID>
```

For what the output looks like and how to read it, see “Ask the space before you move a step on” in `SKILL.md`. Some special cases:

| Output | What it means |
| --- | --- |
| "no required fields" | The form that finishes this step has no required fields: with `--by` it can be confirmed |
| "none, this is the last one", and the command to move it on is `archive` | It is at the archive step |
| The command is `workitem.py forward <ID> --by <session> --apply`, and under it “The fast-forward keeps “<step>”; passes “Sign off” while nothing that was signed has changed; stops at “<step>”” | The project task went back, and some of the steps after it are not done again: run `forward`. Confirmed one by one, those steps would be done again. Once it has stopped, or when every step is done again, the command is `confirm` |
| “For the scribe: …” on a general task | The whole command for the step, with the coordinator it belongs to and the fields that are still empty. Above it stands what the step takes besides its form. A step that the one-pager leaves out says so, and its command has the ID alone |
| “Which standing documents were updated goes with the request: …” | The last step of a project task before the archive: say in the request which you updated, or why none was |
| "The flow has come to its end." | It is archived |
| "No node is in progress: the work item may have been terminated." | Look at the state with `get` |
| "There are two ways to fill the link fields (…). …" | This step of the project task has link fields that are not filled in: what you wrote yourself goes up with `docs.py attach`, and the registration request has `<field>=@<local file>`; for what was handed to somebody else, use the link of the delivery of the one that took it on. “Eval protocol” and “Code spec” are not in this line. They take only a document that went up with `docs.py attach`, and a line of their own gives the command |
| "waits for the researcher to do it, and has no nodes. …", or "settled already. …" | It was given a researcher to-do, which is a state flow without steps; the output has the command `todo.py done`, `todo.py sync` or `todo.py reopen` |

### settled: what was decided before, and what was concluded

```bash
python3.12 -I .claude/solo-lab/bin/ledger.py settled [--task <project task ID>] [--sequence <team>] [--keyword <word>] [--all]
python3.12 -I .claude/solo-lab/bin/ledger.py settled <the same range> --cards <ID,ID> [--into <draft>.json]
python3.12 -I .claude/solo-lab/bin/ledger.py settled --rules [--task <project task ID>] [--keyword <word>] [--cards <numbers>]
```

It lists work items of two kinds, and nothing that was terminated:

- The decisions whose “Decide” is confirmed and whose “Decision status” is “ACCEPTED” or “SUPERSEDED”. One that waits for the researcher, “PROPOSED”, is not listed, nor one that no longer counts, “DEPRECATED”. “PROPOSED” is also what one says whose “Decide” was finished on the web page, until the next command of the scribe's records it.
- The project tasks that are concluded: a formal experiment that has a “Conclusion”, and a general task that is archived and has a “Delivery doc”. One that only has something in “Next tasks” is not.

| Use | Output |
| --- | --- |
| Without `--cards` | The list: one line each, the newest first. The line of a decision has the ID, how far it is (“To carry out” or “Carried out”), the date it was decided, the name, and the first line of “Decision text”; one that was superseded has “(superseded by #ID) ” at the very front, with `#?` when it cannot be found by which one. The line of a project task has the ID, the state and the name, then the conclusion, or the link of what a general task delivered. The last line has the count |
| `--cards <ID,ID>` | One line on the range, the whole list, then a card for each one that you name, 5 at most at a time, and only for those in the list |
| `--rules` | The rules the researcher set that hold, each with its reason and where that comes from: with `--task` those of the task and of the project, without it those of every task. `--cards R3,P1` prints whole entries, dropped rules too. When Feishu cannot be read it is the copy here, with its date. It ends with the link of the approved spec, whose own rules are not listed. Without `--rules` the last line says how many there are |
| `--cards … --into <draft>.json` | Writes the IDs of the cards into `cites` of a decision's data file, and the range into `cites_from`; nothing else in it changes. The file is one under `.solo-lab/packages/drafts/` or `tasks/`. `docs.py upload`, or `docs.py revise` once the decision is registered, then writes the section “Already settled” of the document: the list and a card for each, as the ledger has them at that time. Without `--cards` it writes `[]`: the range was looked at, and nothing in it is cited |

| Argument | What it means |
| --- | --- |
| `--task` | Only what is under this project task: the task itself, and the decisions that have it as “Source task” |
| `--sequence` | Only what is of this team, given by its identifier or its name |
| `--keyword` | Only what has this word in the name or the content, in capital or small letters |
| `--all` | Without a range, lists all of them even when there are more than 60 |

- The card of a decision: in its title the stage, the day and who decided it (“decided by Researcher”, or “decided at registration” when the default action decided it); “Decision:”, the text of “Decision text”, cut after 600 characters; “Option:”, the one that was picked; which decision superseded it; the link of the main document. A line with nothing to say is left out. No document is opened.
- The card of a project task: in its title the flow, and the conclusion of a formal experiment; “Total budget”, the version of the eval set and “Next tasks”, those that have a value; the links of the main document and of “Conclusion doc”. Of a general task it has the links alone: the one-pager and the document of each step that was not left out.
- The date of a decision and the option come from the registration receipts of this project, `.solo-lab/packages/sent/<ID>.json`. A decision that was registered elsewhere and has no receipt here has no date in the list and no line “Option:” in its card.
- The list is only for seeing which ones there are. To cite a decision, print its card; when the card is not enough, read the original that its last line links to. The script does not judge what an earlier decision means for the matter at hand.
- Without a range, and with more than 60 results, it stops and says to add a range or `--all`.

### query and mql: look things up by a condition

```bash
python3.12 -I .claude/solo-lab/bin/ledger.py query <name of the query> [--sequence <team identifier>] [--json]
python3.12 -I .claude/solo-lab/bin/ledger.py mql <name of the query> [--sequence <team identifier>]
```

| Query | What it finds | Condition |
| --- | --- | --- |
| `queue` | The decision queue: the decisions that wait for the researcher | Decisions in the state “To decide”; also those in the state “To carry out” that the researcher carries out, until they are archived. Who carries it out goes by `executor` of the decision, from the registration receipt |
| `verifying` | What waits to be accepted | Same-team requests in the state “To accept” |
| `open` | The same-team requests in progress | Same-team requests whose state is not “Delivery accepted” or “Archived” |
| `cross` | The cross-team requests in progress | Cross-team requests whose state is not “Delivery accepted” or “Archived” |
| `tasks` | The project tasks that are not archived | Project tasks whose state is not “Archived” |
| `recent` | The same-team requests updated in the last 7 days | Same-team requests updated in the last 7 days, archived ones too |
| `task:<ID>` | The open requests and decisions under a project task | Those of the three types whose “Source task” has this ID, and that are not accepted, archived or terminated. `--sequence` does not go with it |
| `todo` | The researcher to-dos that wait for the researcher to do them by hand | Researcher to-dos whose state is not resolved. For how to read it see “The commands for researcher to-dos” |

- None of the queries has work items that were terminated on the web page (which is not the same as archived).
- `--sequence` filters by the field “From”, given by the identifier or the name of the team: product, alg, rnd, infra, quality, pmo, comms, or a name such as “Algorithm”. Cross-team requests are filtered by “To”. `source:<ID>` does not go with `--sequence`.
- Each line of the output is `#<ID>  <state>  <name>`, and the last is "… in all.". `--json` prints it as JSON; each item has `work_item_id`, `name`, `work_item_status`.
- The state in `queue` says how far the decision is: “To decide”, or “To carry out” (the researcher carries it out, and it is not archived yet). When `--executor` handed it to a session as “Decide” was confirmed, it is listed no longer. A decision that the researcher did not approve reads “To decide, waits for the next version by <session>” and stands after everything that waits for the researcher, until that version is in. Those whose urgency is “Jump the queue” come first, the others by the time of registration, earliest first. Each line also has the version ("version: …"), the urgency, the day it is wanted by, who carries it out, what the researcher has to do and the link of the main document. The version and the last four of these come from `data` and `script` of the registration receipt, and after a revision the version is the new number; in `--json` they are `stage`, `urgency`, `due`, `executor`, `researcher_action`, `doc`, and `version` besides.
- After "… in all.", `queue` lists two more kinds, neither of which counts as a decision in the queue: the quick decisions not settled yet, and the researcher to-dos that wait for the researcher to do them by hand (in the same two parts as `query todo`).
- `open`, `cross` and `task:<ID>` list the item that was registered first on top, and end each line with how long ago that was, `registered 9 days ago`; with `--json` the day is in `registered`.
- Each line of `tasks` has "acceptor: …" after the state: who accepts the step the task is at, written as in `next`. A task with no step in progress does not have it. In `--json` it is `acceptor`.
- There are 50 to a page, and further pages are fetched by themselves, 20 at most. When it did not get to the end it prints "Reminder: …only … were read (50 a page, not read to the end); the full result is on the Feishu project web page.": the result is not complete then, and the rest is to be seen on the web page.
- `mql` only prints the MQL and does not query. `source:<ID>` prints one for each type.

### took: how long work items of the same type really took

```bash
python3.12 -I .claude/solo-lab/bin/ledger.py took <project_task|same_seq|cross_request|decision>
```

Run it before you write a deadline. It lists the last 10 work items of this type that have ended (a project task at “Archived”, the two types of request at “Delivery accepted” and “Archived”, a decision at “To carry out” and “Archived”), each line with the ID, the name, the day it was registered, the day it ended and how long it took; the last line has the shortest, the median and the longest. How long it took is counted from `registered_at` in the registration receipt to the last finished step in Feishu, and for a decision to the time the researcher decided it (`decided_at` in `script` of the receipt); a decision that was decided by its registration is not listed. Less than a day is given in hours or minutes. One without a registration receipt is not listed. While this project has none of the same type that has ended, it prints "This project has no … that has ended yet: estimate by how long the matter itself takes.". It only reads, and does not work out a deadline for you.

### status: read the status block

```bash
python3.12 -I .claude/solo-lab/bin/ledger.py status <work item ID>
```

It prints the section “Status block” of the main document. The router keeps the one of a project task. A session reads it first after its context was compacted, and the router holds a message without an ID against it, and against the names and the fields of the work items.

Of a project task it then prints "… in the requests of this task: …": a line for each thing a session decided within its authority in the requests of the task, `#<request> <team>: <what> (cost to undo: <cost>)`. A line that begins with "[past the threshold]" should have gone to the researcher first. The lines come from the field “SoloLab data” of the requests, where `workitem.py reply` puts what a delivery says; no document is opened. “none” means that no delivery has said anything of the kind yet.

## The commands that write documents (docs.py)

Anybody may make a document; to make it count is up to the scribe. Any session that holds a claim can upload, attach and revise documents and write the work item ID back into one, also draft and revise for another session; the receipt says who uploaded each version. A document counts only once the scribe has put its link into the field and confirmed the step. Once a project task is signed, what is frozen takes no new document (see `attach`). The few named in the table below count as soon as they are written, or speak for somebody else, and only that session may run them: run by another session, they stop with "… cannot …: …", which says who is to run them. A session without a claim can run none of the write commands; in the researcher's own session, and offline, this is not checked. The examples below are without `--apply`, so they are previews; once you have checked them, add `--apply` at the end to carry them out.

| Command | Who can run it |
| --- | --- |
| `upload`: a request package, a delivery doc, a charter, a one-pager, and a decision package with `"channel": "queue"` | Any session that holds a claim; as a rule its author |
| `upload`: a decision package with `"channel": "researcher"` | The coordinator of the team in `from`. Once it is registered, the script prints the command that confirms it with the researcher's words |
| `relink`, `attach`, `page`, `pull` | Any session that holds a claim |
| `revise` | Any session that holds a claim. A decision that waits: only the coordinator of the team in its field “From”, since what is on hold and how urgent it is change at once. A next version whose `from` is of another team, of whatever kind: only the coordinator of the team the work item has now |
| `status-block` | The router, the entry, or the session responsible for this work item |
| `append` | A session that holds a claim, under the tag of its own session alone |
| `brief` | The session in `from`, a coordinator or the entry, uploads it and changes it. The entry or the author writes the researcher's answer back. The author promotes it |
| `ensure-node` | The scribe |

`upload` before the registration, `page`, `brief` and `revise` write a next version in place, block by block; the link stays. `revise` writes only what stands above “Status block”. `attach` makes a new document of each version.

What Feishu holds is what counts. After each write and each `pull`, the script keeps the text of the document as Feishu exports it, in `.solo-lab/packages/sent/base/`. All five commands hold the document against that copy before they write a next version, the lines at its top and its formatting included (heading levels, link addresses, bold). `attach` looks at the version that went up last. An edit on the web stops the command, and nothing is written: "Nothing was written: … has been edited on the web since it was last written or pulled. …" It lists what each place was and what it is now. A comment stops nothing.

1. Bring each edit into the draft: a line above the text of a package into the `.json`, any other into the `.md`. Below a place in what the script writes under the text, such as “Already settled”, it says so: bring only what somebody added there. Leave out only what the researcher says is to go.
2. Run the same command again with `--replace`. It writes the blocks that differ from the draft and leaves the others alone, with their comments. Something may have been edited after the command stopped: `upload`, `page`, `brief` and `revise` list each edit that the draft does not have, under "The document loses these edits made on the web, …". Bring what is to stay into the draft and write it again.

"… was not read back after it was last written, …" means that there is no copy to tell by: read the document, then do the same.

Writing block by block: the script compares what the document exports now with the draft, one top-level block at a time (each heading, paragraph, list item and table is one), and changes only the blocks that were replaced, added or taken away, so in the history in Feishu this version has only these places. When the number of exported blocks does not match the blocks in the document (nested lists, tables and the like), it goes back to comparing section by section, and replaces the sections that changed. When the headings do not match either it writes nothing, and only with `--replace` does it write over the whole. When it writes block by block, the comments on blocks that did not change all stay, and those on blocks that changed come loose from their place, which is what Feishu itself does; when it goes back to sections, a section that changed is written again as a whole, and all comments in it come loose. The output says how many there are: tell the researcher so. In the comparison an indent counts; the numbers of an ordered list, the list signs, the spaces that align a table and the backslashes that the export adds do not.

Where the output of a command has a next step for the scribe, it says for the entry to give it to the router, which has the scribe do it: the entry does not go to the scribe directly. When the entry uploads its own delivery, the next step says to give the router the path of the draft with 【Notice #ID】, and to send no 【Delivery】.

### pull: read Feishu again

```bash
python3.12 -I .claude/solo-lab/bin/docs.py pull <draft|document link>
python3.12 -I .claude/solo-lab/bin/docs.py pull <ID>
```

Pull before you change what the researcher may have edited on the web: nothing is left to bring over by hand then. By its draft or its link, pull a document of `page` or `brief`, or one of `upload` that is not registered yet. Pull a registered work item by its ID. A delivery is not pulled. Without `--apply` it shows what it would write.

- **Two files.** The text goes into the `.md`, the values into the `.json`. What the scripts write stays out: the lines at the top, “Already settled”, “Status block” and “Activity log”. An edit in the lines at the top or below the text is in neither file. The pull shows it, a paragraph somebody wrote between those lines among them: ask the researcher whether it counts, and put it into the `.json` or the `.md`. The next version then goes up with `--replace`, as the command it prints has it.
- **By ID** it also writes the registration receipt anew from the field “SoloLab data”, and names the keys it took from there. When the receipt or the two files are gone, it puts them together again, the links of the nodes of a project task too. A node that is not there is named, and the others keep the links they have. Ask the researcher to put it back on the web, then run the same pull again. As long as the receipt of the upload is here, nothing is missing: it goes along with each version, also with one that the scribe has not put into the work item yet. When that one is gone too, the work item is all there is. What no field has is then `null`, and it names each: "Write into … before the next version; …", or "No field has these. …" when the work item takes no next version now. Of a decision these are `wanted_by`, `criteria`, `undo_cost`, `cites`, `cites_from`, and `approach`, `cost` and `risk` of each option. Where the lines at the top of the document say something else than the fields, it shows both: "The lines above the text do not say what the fields of the work item do: …". Put into the `.json` what counts, since the next version writes these lines from it. A document in a field may have lost its own receipt: "The receipt of …, …, is gone too…" names the command, for whoever wrote it. The session that `confirm --executor` named comes into the `.json` as well. When it took a key, the lines at the top of the document still have the old value: they follow with the next version, also when you change nothing else. The fields that say the same for people follow when the scribe runs `workitem.py update <ID> --data --apply`. A decision that is decided, or a work item that is closed, takes none, and the pull says so.
- **What stands here is not lost.** When the files have changes that did not go up yet, and the document has nothing that is not in there, they stay: "Left as they are: …". Otherwise a copy goes to `.solo-lab/packages/sent/pulled/` first, and the output names it: bring what is to stay into the two files. Files that have changed and do not pass their check stay too, with what is wrong in them: their author puts it right and pulls again. The changed files of a decision stay as well when the pull cannot read from the ledger what it cites, or when `cites` names what is not settled: nothing tells then whether the document has more than they do. The output gives the reason. Once that is over or put right, pull again. The receipt is written all the same, unless the `.json` has to take a value from “SoloLab data”: then nothing is pulled until that is put right.
- **A working note** is one `.md`. The pull writes all of its text there, under the title line that the file has.
- **After a command that stopped halfway,** run the commands it printed last, the pull first (see “When a command fails”). When a registration stopped before its end, the pull says how the scribe goes on with it.
- A pull approves nothing. An edit in the lines at the top still stops the next version, and the next step of a general task.
- A quick decision that the researcher has decided is not pulled: it does not go up again.
- When somebody is editing the document at that moment, nothing is written. Run it again a little later.

### pull and revise: the standing documents

```bash
python3.12 -I .claude/solo-lab/bin/docs.py pull constraints
python3.12 -I .claude/solo-lab/bin/docs.py revise constraints <draft>
```

- The three pages at the top of the knowledge space have a key each: `constraints`, `api_docs` and `releases`. They are no work items.
- `pull` takes no `--apply`. It prints the whole page and keeps a copy in `.solo-lab/standing/<key>.md`. When Feishu cannot be read it prints that copy and says of which day it is: tell the researcher. When the page is not made yet it says so, and you go on without it.
- To change a page, pull it, save a draft of your own from the copy with its first line, and change that. The first line says what the page read when you took it. When somebody has changed the page since, `revise` writes nothing: pull again and bring your change into the new copy.
- `revise` writes only the blocks that differ, so what others wrote on the page and their comments stay. A coordinator, the entry and the researcher's own session may run it. Into “Constraints” goes only what the researcher has agreed to, with their words or the link of the decision.

### upload: a draft becomes a document

```bash
python3.12 -I .claude/solo-lab/bin/docs.py upload <draft> [--doc <document link>|new] [--replace]
```

It first holds the two files against the table of the keys. Whatever is missing or wrong is named at once, and no document is made. The rest goes by `kind`:

| `kind` | Where the document goes | What comes next |
| --- | --- | --- |
| `request`, `decision`, `task` | A request under “Handoffs” and a decision under “Decisions”, two of the nodes of the project task in `source_task`. A project task's own document under “Project tasks”, at the top of the knowledge space. The title has no ID yet, and the line “Work item” says “not registered yet” | Send the scribe the 【Registration request】. A request to another team goes to the router, and so does all that the entry writes. After the 【Registration receipt】 run `relink` |
| `delivery` | Under the main document of the request in `answers`, titled `Delivery doc (<from>): <title of the request>` | Ask the scribe for `workitem.py reply <draft>`, which fills “Delivery doc”, then for the confirmation of “Do the work” |

- The last sentence of the output is the next step, by the session that runs the command and the kind of draft. For an upload of the entry, it says to give the router the path of the draft. For a cross-team request package, it says to have the router look for duplicates and get it registered, to run `relink` once the work item ID is there, and then to assign it directly to the one that is to take it on; when that is PMO, it says instead that the router passes it to the entry after the registration, that you do not assign it yourself, and that the answer of the entry comes back through the router. For a delivery, it says to ask the scribe to fill in the field, and whom to send the 【Delivery】 to once the registration receipt is there: inside a team to the session that assigned it, across teams directly to the one that raised it, and to the router when the entry raised it.
- A quick decision goes up with `docs.py brief`.
- A request within a team comes from its coordinator alone.
- The script takes the node from the registration receipt of the project task in `source_task`, so that task has to be registered in this project. When it is not, nothing is written. One that is archived takes requests and decisions too.
- Once the two files went up, `source_task` stays as it is: the document is in the nodes of that project task, and an upload with another ID stops. When the other one is the right one, save both files under another name and upload those.
- A new main document ends with “Status block”, its three headings empty, and “Activity log”. The document of a decision has “Already settled” before them, with a card for each decision in `cites`, picked from the range in `cites_from` and read from the ledger each time.
- Its receipt is `.solo-lab/packages/sent/upload-<file>.json`: `status` (`created` while the document is not finished, `uploaded` after that), `doc` (the `/wiki/` link), `title`, `data`, `opening` (how the lines at the top read in Feishu) and `by`, the session that ran it. `revise` puts the new `data` and the `version` into it. That of a delivery is `.solo-lab/packages/sent/reply-<request ID>-<file>.json`, with its `version`.
- A session may upload for another one. The sender stays the one in `from`.
- Run again on files that have not changed, it makes no second document. Files that changed before the registration go into the document block by block, with the title, under the same link; an edit on the web stops it, as said above. With `--replace` a draft that has not changed is written back too: that is how what the researcher touched and did not mean to change goes out again. A decision whose cited old decision was superseded or carried out since gets the section “Already settled” written anew by the same command; when that one is no longer settled, the command stops and names it.
- A `.json` that has `work_item` is not uploaded: its next version goes in with `revise`. For a new work item written from a copy, take `work_item` and `version` out of the copy.
- **A delivery handed in again.** When the coordinator did not accept it, change the two files and upload them again. The script counts the version and makes a new document; the earlier one stays where it is. The count goes on also when the receipts of the earlier ones are gone, from the version that the request has. While neither file has changed nothing goes up, and a request that is closed takes no delivery.
- When it is not certain whether the document was made, the next run stops until you have looked on the web page: `--doc <document link>` takes the one that is there, `--doc new` makes one when there is none.
- `--doc <document link>` also takes back a document whose receipt is gone. What the two files say by now goes into it block by block, and an edit on the web stops it, as said above. When no copy of its text was kept, and none is kept of a delivery, it stops as soon as there is something to write: read the document, then add `--replace`. The delivery that is in “Delivery doc” already keeps its version, and is not handed in again.
- A draft whose registration has not come to its end is not uploaded, nor revised: the scribe goes on with it first, by the command in the message. A change is the next version after that.

### relink: write the ID into the document

```bash
python3.12 -I .claude/solo-lab/bin/docs.py relink <work item ID>
```

The author runs this once the scribe has registered the work item; any other session that holds a claim may do it instead. It puts the ID into the line “Work item” at the top of the main document and `#<ID> | ` in front of the title, which is also the title of the node. The document and its link stay. A document that has the ID already is left alone. The line is found by how it read after the upload: when somebody changed it on the web, put it back there and run this again.

### revise: the next version of a main document

```bash
python3.12 -I .claude/solo-lab/bin/docs.py revise <ID> <draft> --note '<what changed>' [--replace]
```

- It takes the next version of a request package, a decision package, a charter or a one-pager. Change the two files the work item was registered from, or a copy of them, and give the path of the `.md`. `--note` says what changed, for “Activity log”.
- Leave `work_item` and `version` in the `.json` as the scripts wrote them: they say which version yours goes on from. The script counts, and writes the new number into the file. Each run that comes to its end is a version, also when neither file changed.
- `kind`, `flow` and `source_task` stay as they were registered, and so does the type: a request within a team does not become one to another team. For any of that, write a new draft. A decision is revised only while it is at “To decide”, any other work item until it is closed.
- The next version of a decision that was sent back (`workitem.py send-back`) makes it wait for the researcher again, and its Feishu task opens again. When `source_task` of a request or a decision is wrong, the researcher ends the work item on the web page (`todo.py add --for <ID>` asks for that), and its author uploads a new draft with the right `source_task`.
- Any session that holds a claim may run it, never the scribe. A decision that waits, and a next version whose `from` is of another team, are for the coordinator of the team in the field “From” alone. Run by another session than the author's, the output has the line "This document is written by …: tell that session about this revision."
- A project task past its first step takes a next version too, and the output says so: "Reminder: #… is past its first step …". The documents of its later steps do not change with it.
- An edit on the web above “Status block” stops it, and nothing is written: see “Where Feishu and the files here differ”.
- It writes, in this order: the blocks above “Status block” that differ, the lines at the top among them, and of a decision “Already settled” as the ledger has it now; the title of the document and its node, when `title` changed; a line at the end of “Activity log”, `[<tag of the session>] Version <N> (<date>): <what changed>`; the receipt, the `.json` and the local decision state. The document and its link stay, and earlier versions are in its history.
- A comment on a block that did not change stays. One on a block that changed is no longer shown in its place; `lark-cli drive +list-comments --solved-status all` still reads it.
- When the two files change while it runs, the document has them as they were at the start. The output says that they go in with the next version.
- When somebody has changed “SoloLab data” on the web, it says so: "Reminder: the field … of #… has been changed since the scripts last wrote it: …". The scribe's command writes the whole field, so ask the researcher which counts. If the change does, run the `docs.py pull` it prints first.

It does not write the work item. What is left for the scribe is printed as commands, each a line of its own. Put them into one 【Registration request】:

- A line that begins with `python3.12 -I .claude/solo-lab/bin/workitem.py update` is there each time: `workitem.py update <ID> --data --apply`. It puts the new version into “SoloLab data”, together with the fields that say the same for people: the name of the work item, “From”, and “To” of a request to another team. When nobody has run it, the scribe's next command that writes this work item puts the version in first; `comment` does not. Once “Refine idea” is confirmed, a next version of a one-pager that changes `roster`, `skips` or `code_repo` has `workitem.py update <ID> --data --by <session> --note '<why>' --apply` there, with the coordinator who opened the task as `<session>`: it puts the version in, and the three with it, see `update`. Write the reason in place of `<why>` before you send it.
- Of a charter or a one-pager a line that begins with `python3.12 -I .claude/solo-lab/bin/workitem.py comment` follows: `workitem.py comment <ID> --text '<Charter or One-pager>, version <N> (<session>): <what changed>' --apply`. It keeps the note as a comment on the project task. That is how a change of conditions within the threshold is recorded, of the budget, the concurrency or the number of steps: it takes a next version and this comment, and no decision. Once the task is signed the total budget is frozen, and changing it takes a roll-back.

The researcher is not told of a revision: `query queue` shows the new version. Of a request to another team, tell the router. A delivery is not revised: change its files and `upload` them again.

### attach: put up the document of a step

```bash
python3.12 -I .claude/solo-lab/bin/docs.py attach <work item ID> <field> <local file> [--replace] [--doc <document link>|new]
python3.12 -I .claude/solo-lab/bin/docs.py attach <project task ID> eval_protocol <file> --eval-set-version <version>
python3.12 -I .claude/solo-lab/bin/docs.py attach <project task ID> code_spec <file> --approves <file> --cost-cap-usd <number> [--input-output '<text>'] [--how-it-runs '<text>'] [--passing '<text>']
python3.12 -I .claude/solo-lab/bin/docs.py attach <project task ID> code_plan <file> [--acceptance <request ID>|'<why none>'] [--environment <request ID>|'<why none>']
```

- What a step hands in as a link (a spec, a requirements doc, an experiment plan, a conclusion doc) is written in a local file. This command puts it up and prints the link. The script picks the place. On a project task that is the node of the field, one of the seven under its main document; a link field the researcher added has none, and its document goes under the main document. The work plan of a request goes under the main document of the request. Any session that holds a claim may run it, a coordinator for its task session too, or ahead of the step; the receipt says who did. Write the field as its identifier, its name or its field_key. A field that takes no link stops the command: the scribe writes its value.
- The title of the document is `<field> (<session name of the author>, version <N>): <title>`. N counts the documents put up for this field of this work item, and the title is the first-level heading of the file as it is, so do not repeat the name of the field in that heading. Without a first-level heading it is the name of the work item.
- The receipt is `.solo-lab/packages/sent/attach-<work item ID>-<field>-<file name>-<digest of the content>.json`, one for each version of the content of a file. It has the link of the document, the session that uploaded it (`by`), which version it is (`version`) and the time (`created_at`). Run again on a file that has not changed, it goes on with the document from the last time; one that changed goes up as a new document with a new link, so a field never changes unnoticed.
- Three documents of a project task go up with more than their file. What is missing is named, and nothing is uploaded.
  - “Eval protocol” takes `--eval-set-version`, the version of the eval set it goes by. It becomes the first line of the document.
  - “Code spec” takes `--approves`, a file of its own with what the researcher approves: what is built, how success is told, what must not change, what may be decided alone. Its headings begin at the third level. The script puts it at the top of the document, under “What approving this means” and the line “Spending cap”. The text of the document begins, under its title line, with a heading of the first or second level.
  - `--cost-cap-usd` is the most the task may spend, 0 when it spends nothing. Give it in the flow General. Leave it out in the other two flows: there the cap is the total budget of the task.
  - `--input-output`, `--how-it-runs` and `--passing` go with the code spec of a general task: what goes in and comes out, how it is run, and what counts as passing. The document has them below what the researcher approves, under “What the teams build against”, so a change of one asks for no new approval.
  - `--acceptance` and `--environment` go with the implementation plan of a general task: the ID of the cross-team request to Quality for the acceptance, and to Infrastructure for the environment, or one sentence on why none is needed. The document opens with them.
  - These five may come with a later version, and the output names those that are missing. “Plan” is not confirmed while one of them is, unless the one-pager leaves out “Write spec”. “Review” is not confirmed while a request named there is not delivered. The output of both says which.
- The receipt keeps these values under `given`. The same file with another value is a new version; an extra line break in the `--approves` file is no change. When the scribe fills the field, the same command writes the version of the eval set or the spending cap into SoloLab data. Neither field takes a link that `attach` did not print for this work item, so no link of a delivery either. A link the researcher puts in on the web page is looked at when the step that requires the field is confirmed, and “Eval protocol” once more at “Sign off”, by `confirm` and `forward` alike: the values of its document then go into SoloLab data, and a link `attach` did not print stops the command. When creating one of these two got no certain answer, delete the receipt it names and run the command again; a document made after all stays unused.
- Once a project task is signed, as long as step 3 “Design experiment” is finished, the two documents that are frozen (the experiment spec, the eval protocol) take no new one: the script stops, uploads nothing, and reports `#<ID> is signed, and “<field>” is frozen`, followed by the command that goes back to step 3. When the file is the same as the document in the field now, it goes through as usual. So does the version they signed, when the field has the one before it.
- `--replace` goes on when the version before this one was edited on the web. When the file itself has not changed and its document was edited, `--replace` puts the file up again as a new document: use it when the researcher did not mean the edit. The edited document stays as an earlier version. Both go on, too, when that document cannot be read any more: it was deleted, or this account has no right to it.
- Once it is up, ask the scribe to write it into the work item. In the registration request write `<field>=@<local file>`, which the scribe puts into `--set` as it is, and the script finds the document by the file and its content; or write `<field>=<document link>`. When the file changed after the upload, the scribe's command stops: have the session that writes it run `attach` again. When the field has another document already, the output has one more sentence: write also what this version changes, which the scribe records as a comment when it puts it in (see “Put in a new version” under `update`).
- When it is the plan of a same-team request, the output says: give the plan to the session that assigned it with 【Notice #ID】; once that has agreed, it asks the scribe to confirm “Agree on plan”; begin only when you get the 【Go ahead #ID】. When the field “Work plan” has another document already, it says to give the new version and what changed to the session that assigned it, which, once it agrees, asks the scribe to replace the field, with a note.
- The document counts once the scribe has filled the field with it. The scribe's command also puts the documents of the field in order: the current version stays where `attach` made it, its other versions and working notes go under that one. Do not delete a version that was replaced.
- When no answer says whether the document was made, the command stops. Look on the web page under the node or the document it names: add `--doc <its link>` when it is there, `--doc new` when it is not. `--doc` takes no other document: the title and the place have to be the ones the command gives. What the file says by now goes into it block by block. When no copy of its text was kept, as after a creation nobody heard back from, it stops as soon as there is something to write: read the document, then add `--replace`.

### page: put up a working note

```bash
python3.12 -I .claude/solo-lab/bin/docs.py page <work item ID> <local file> --note '<what this version says>' [--kind report|handover | --field <field>] [--doc <document link>|new] [--replace]
```

- A working note is material behind something that is handed in, which the researcher is to read or comment on: a baseline write-up, an explanation in plain words, notes of a survey. It goes into no field, is no package and is not the output of a step. What the researcher has to settle goes into a quick decision or a decision package, what they have to do by hand into a researcher to-do; put the link of the working note into it, and do not copy the whole of it. Given the draft of a task package or of a quick decision, it stops and says which command to use.
- The script picks the place, and the output says which it is.
  - On a project task the document goes into “Working notes”. With `--kind report` it goes into “Results”: a report to the researcher, such as the one of a week. With `--kind handover` it goes into “Handoffs”: what somebody needs who takes over the work or checks it.
  - On a request, a decision or a researcher to-do it goes under the main document. `--kind` stops the command there.
  - With `--field <field>` it goes under the document in that field, when `attach` put that one up for this work item. While the field is empty, or holds a delivery or a link written by hand, it goes where `attach` puts the documents of the field. `--field` and `--kind` do not go together.
  - The step the work item is at does not matter, nor whether it is archived. The same file again stays where it went up, whatever `--kind` says: to have it in another place, save it under another name and upload that.
- Any session that holds a claim can run it, and so can the researcher's own session. `--note` is required: say for each version what is in it.
- The title is `Working note (<name of the session that uploaded it first>): <first-level heading of the file>`, and without a first-level heading the file name. When the same work item has a working note of this name already, the file name goes to the end of the title.
- The receipt is `.solo-lab/packages/sent/page-<work item ID>-<file name>.json`, one document for one file: where it hangs, the link, the title, who uploaded it first (`first_by`), and the author, the date and the note of each version (`versions`). A file hangs in one place only: when the last run had `--field` and this one does not, or the field is another, the script stops. To put it elsewhere, save it as another file and upload that.
- Run again on a file that has not changed, it does not upload it again. One that changed is written block by block: only the blocks that changed are replaced, the link stays, the version goes up by 1. When it is the same as what Feishu has now (after a pull, for example, with only empty lines moved), nothing is written, and it does not count as a new version. When somebody edited it on the web it stops, see the beginning of this chapter. An unchanged file with `--replace` is written back over what was edited there, which is no new version either.
- Each version adds a line to the end of “Activity log” in the main document of this work item: the session tag first, then “Working note, version <N> (<date>)”, the title with its link and what this version says; with `--field`, the field is named after the title. For one put up after the project task was signed, “after sign-off” follows the date: a working note goes into no field, so the check of what is frozen does not reach it, and to change a conclusion that others rest on still takes a decision package. When the main document has no “Activity log”, nothing is recorded there.
- When it writes block by block, the comments on blocks that did not change all stay, and those on blocks that changed come loose from their place; when it goes back to sections, a section that changed is written again as a whole, and all comments in it come loose. The output says how many there are: tell the researcher so.
- When it is not certain whether the document was made, it stops. Look on the web page: when it was made, run it again with `--doc <document link>`; when you are sure that it was not, with `--doc new`.
- The end of `ledger.py get <work item ID>` lists the working notes of this work item.

### status-block: replace the status block

```bash
python3.12 -I .claude/solo-lab/bin/docs.py status-block <work item ID> --file <status block file>
```

Replaces the whole of what stands from the heading “Status block” to before the heading “Activity log” in the main document with the content of the file. When the file does not begin with `## Status block`, the script adds this heading. The router keeps the status block of a project task; for any other work item, the session responsible for it writes it.

### append: add to the Activity log

```bash
python3.12 -I .claude/solo-lab/bin/docs.py append <work item ID> --file <file with the entry>
```

The first line of the file has to carry the tag of your own session, such as `[Alg-task]`: each session records only its own handoffs, and with the tag of another it stops. The content goes to the end of the main document, whose last section is “Activity log”.

The coordinator that sent a same-team request writes here what it has against the plan. While “Agree on plan” is open and a plan was attached, the file needs no tag: the script puts a line above the text with the version, the day and who, `[<tag>] Work plan, version <N> (<date>, opinion of <session>):`. It is taken for the version before the last one as long as that one has no opinion, otherwise for the last. Tell the task session afterwards that it is there.

### rule: the rules of the researcher

```bash
python3.12 -I .claude/solo-lab/bin/docs.py rule add --task <project task ID> | --project --rule '<what has to be so>' --proposed-by <researcher, or the session> [--reason '<why>'] --reason-from said|proposal|guess|none [--premise '<what it rests on>'] [--until '<when it no longer holds>'] (--said '<some of their words>' | --at <time>) [--session <name>] [--words '<their words>' --link <where they stand>] [--ask]
python3.12 -I .claude/solo-lab/bin/docs.py rule change <number> [--task <project task ID>] [--rule '<text>'] [--reason '<why>'] [--reason-from <source>] [--premise '<text>'] [--until '<text>'] [--drop] [--pending <link>] --said '<some of their words>'
python3.12 -I .claude/solo-lab/bin/docs.py rule ask <numbers> [--task <project task ID>]
python3.12 -I .claude/solo-lab/bin/docs.py rule checked --task <project task ID> --batch <name> --config <file> [--gap '<gap>'] [--struck '<report>: <why>'] [--answered '<gap>: <number>']
python3.12 -I .claude/solo-lab/bin/docs.py rule store
```

- A rule of a project task is an entry R1, R2 … in “Rules of this task”, under the node “Decisions” of the task; one of the whole project is an entry P1, P2 … in “Constraints”. What is a rule, and when to record one, is in `CLAUDE.md`. Any session with a claim writes those of a task; those of the project a coordinator, the entry or the researcher's own session.
- **Their words** are copied from the transcript: `--said` finds them by some of their words, `--at` by the time, `--session` in another session. One of the two is needed, also for `change`: only their words make a rule or change one. An option they clicked counts. The message they answered is copied with them: one that was finished less than 3 seconds before is put under “Probably not seen”, and the one before it counts. `--words` with `--link` is for what they said elsewhere, such as in a comment.
- `--reason-from`: `said`, they gave the reason; `proposal`, it stood in what they agreed to; `guess`, you think so; `none`, nobody knows, and `--reason` stays out. A confirmed guess: `rule change <number> --reason-from said`.
- `--ask` and `rule ask` note that your reply asks for the reason. Each rule is asked about once, two at a time, and only in a turn the researcher began; otherwise the command stops.
- `change` reads the entry again first, so what was edited on the web stays. `--drop` takes a rule out of force, and it can still be read. `--pending <link>` is for a rule that stands in something signed or approved: it stays as it is, and “Changes so far” says that its change is asked for.
- `checked` records the check before a formal batch (`gap-check.md`), as an entry C1, C2 … Run for the same batch again, it adds to the entry. `workitem.py confirm` refuses “Test” of a formal experiment without one that fits the configuration, the rules and the approved spec as they are now.
- When Feishu cannot be written, `add` keeps the rule here without a number. The next `docs.py rule` of that task stores it, or `rule store` for all.

### lesson: the lessons

```bash
python3.12 -I .claude/solo-lab/bin/docs.py lesson new [--seq <team>]
python3.12 -I .claude/solo-lab/bin/docs.py lesson propose <draft>
python3.12 -I .claude/solo-lab/bin/docs.py lesson revise <number> <draft>
python3.12 -I .claude/solo-lab/bin/docs.py lesson source <number> --text '<source>' [--from <the row it stood in before, by its identifier>]
python3.12 -I .claude/solo-lab/bin/docs.py lesson decide <number> --pass --words '<their words>'
python3.12 -I .claude/solo-lab/bin/docs.py lesson decide <number> --reject thin|wrong --words '<their words>'
python3.12 -I .claude/solo-lab/bin/docs.py lesson withdraw <number> --words '<their words>' | --evidence <link or path>
python3.12 -I .claude/solo-lab/bin/docs.py lesson overturn <number> --evidence <link or path> --words '<their words>'
python3.12 -I .claude/solo-lab/bin/docs.py lesson show [--seq <team>] [--pending] [--rejected] [--index]
python3.12 -I .claude/solo-lab/bin/docs.py lesson list --pending
python3.12 -I .claude/solo-lab/bin/docs.py lesson refresh
```

- The lessons are kept under the node “Lessons” at the top of the knowledge base: one document each for “To approve” and “Rejected”, and for each team one “<team> lessons” with those the researcher approved. Each is made when it is first needed, with the receipt `.solo-lab/packages/sent/lesson-<name>.json`. The document of the node itself is the index, which is written again as a whole each time. What writes takes `--apply`, and queues in the write lock of the ledger.
- An entry is a second-level heading “<number> <title>” with a table of two columns, one row for each field. Numbers go by team, `<short name of the team>-E<two digits>` (such as `Alg-E01`); one is given when the entry is proposed and does not change wherever the entry is moved.
- `new`: the coordinator of each team and the entry write the draft of a candidate into their own draft directory, by the template (`.claude/solo-lab/templates/lesson.md`), and nothing into Feishu; the entry has to give `--seq`.
- `propose`: the coordinator of that team, or the entry (the row “Team” of the draft says which team). It is checked against the template, numbered, and added to “To approve”. One from a coordinator is refused when any of “What we expected”, “What proved it wrong” (with the link of the evidence, the path of a file or a work item ID), “Ask next time” and “Source” is missing. One from the entry goes into “To approve” all the same, in the state “Needs evidence”, and the inbox of that team's coordinator gets a message to complete it. For one with complete evidence, the inbox of the entry gets a message: raise it with the researcher once.
- `revise`: the session that proposed it or the coordinator of that team changes this entry in “To approve”. One in the state “Needs evidence” becomes “To approve” when it is complete, and the entry is reminded again.
- `source`: the session that proposed it or the coordinator of that team writes “Source” into an entry (where this lesson comes from), whether it is in “To approve”, in the lessons or in “Rejected”. It does not take the researcher's words, and “History” gets “source added”. Entries proposed before 1.1.10 do not have this row. When the source stood in another row before, `--from` takes the identifier of that row, `scene`, `triggers`, `expected`, `fact`, `ask`, `check`, `default` or `valid`, and the same text is moved out of there.
- `decide`: the coordinator of that team, or the researcher's own session, records it in the researcher's words. With `--pass` the words have to say “approve”, or the Chinese word for it that `said.pass` in `.claude/solo-lab/orgspec/terms.en.json` lists; the entry is moved into “<team> lessons” and the index is written again. With `--reject` it is moved into “Rejected”, with an identifier for the reason: `thin` is “Too thin”, `wrong` is “Wrong facts”. One in the state “Needs evidence” cannot be decided.
- `withdraw`: the researcher's own session; the coordinator of that team, with their words; or the session that wrote it, with new evidence. It goes back from “Rejected” to “To approve”, and into the lessons only once the researcher has said one of these words again.
- `overturn`: the coordinator of that team, with the evidence and the words in which the researcher confirms it, moves a lesson into “Rejected” with the reason “Overturned”, and the index is written again.
- To move an entry, the original is read from Feishu by its number under the lock, written into the target first and then deleted where it was. When a run that stopped halfway is run again, what the target has already is not written again, only the old place is deleted. When a table was edited on the web page so that its fields cannot be told any more, the command stops, says which one, and does not guess.
- `show` reads Feishu first; when it cannot, it prints the local copy, and says at the top from when that copy is and that it is read-only. `--pending` also lists the researcher's comments on the document “To approve”. `list --pending` reads only the local copy, and prints how many wait to be approved and their titles; `ledger.py query queue` lists them after the decision queue as well. The local copy is in `.solo-lab/lessons/`, and is refreshed each time after Feishu was written. `refresh` makes the index and the local copy anew after the researcher edited the documents in Feishu by hand.

### brief: quick decisions

```bash
python3.12 -I .claude/solo-lab/bin/docs.py brief <draft> [--doc <document link>|new] [--replace]
python3.12 -I .claude/solo-lab/bin/docs.py brief <document link|draft> --words '<their words>' [--promote yes|no]
python3.12 -I .claude/solo-lab/bin/docs.py brief <document link|draft> --package
python3.12 -I .claude/solo-lab/bin/ledger.py query briefs
```

- What turns on the researcher's taste, or on something only they know, and needs no decision package, goes into a quick decision, one matter each. It is a draft in two files, `"kind": "brief"`. The first command holds them against the table of the keys and names all that is wrong: two options or more, a `source_task`, and in `promote` whether you advise to promote it. It then puts the document under “Decisions” of the project task in `source_task` and prints the link. The session in `from` runs it, a coordinator or the entry. A task session writes what it needs decided into its delivery.
- A quick decision is no work item: it is not registered, it is not in the decision queue, and nothing of it happens by default. Its document is titled `<date> | Quick decision (<session>): <title>`. Its receipt `.solo-lab/packages/sent/brief-<file>.json` keeps the data and the text. Run again on files that have not changed, the command uploads nothing, except with `--replace`. Files that changed go into the document block by block under the same link. An edit on the web stops it, as said at the start of this chapter. A document taken back with `--doc <document link>` is written in the same way, since the files may have changed after it went up.
- The second command writes the answer only into the document as you uploaded it. When somebody edited that on the web, an option added by the researcher for example, or when it was not read back, it stops: "Nothing was written: … does not read as the last upload left it, or that could not be read back. …" The author brings the edits into the two files, runs `docs.py brief <draft> --replace --apply`, and then the answer goes in. A run that was cut off after it wrote the answer is run again with the same words: it does not write them twice.
- The second command writes the researcher's answer into the document: a section “What the researcher decided” at the end, with their words copied as they are, the date, who recorded it, and whether it is to be promoted, and “Decided | ” in front of the title. The entry runs it, or its author. Write `--promote` only when the researcher said whether to promote it; without it, it goes by what the author advised. Once it is decided this document does not change any more, and another upload stops.
- The third command promotes a quick decision that is decided, also one that was not to be promoted at first. It writes the two files of a decision package next to the draft: all of the text, `"channel": "researcher"`, the options with a letter each, and the researcher's words in `decided_text`. What the quick decision does not say is `null`, and the command lists what the author has to fill in before the upload: `reversible`, `criteria`, `frozen`, `supersedes`, `affected`, `signs`, `cites`, and `irreversible` of each option. `source_task` and `raised_by` are those of the quick decision, so the package goes under the same “Decisions”, and the quick decision stays where it is. The author then takes the three steps it prints: `docs.py upload`, the request to the scribe to register it and confirm “Decide”, `docs.py relink`. What was edited on the web after the researcher decided is shown, for the author to bring over.
- Once the first command has uploaded it, a Feishu task is made for the researcher in the task list of the project; the second command ticks it when the answer is written, see “Decisions and quick decisions that wait for the researcher”.
- The fourth command lists all quick decisions, one line each: of one not settled what the author advises, of one that is settled the first line of the researcher's answer and whether it was promoted. `ledger.py query queue` lists those not settled after the decision queue. The list reads the local receipts; the Feishu project does not have them.
- As with `upload`, it stops when the project task was not registered in this project, and when `source_task` was changed after the document went up. When you then upload the files under another name, the first quick decision still waits for the researcher: have the researcher told that it no longer counts, and write the answer into it with the second command and `--promote no`. A project task that is archived takes quick decisions too.
- When it is not certain whether the document was made, the next run stops until you have looked under “Decisions” of the project task: `--doc <document link>` takes the one that is there, `--doc new` makes one when there is none.

### ensure-node: make the nodes of the knowledge space

```bash
python3.12 -I .claude/solo-lab/bin/docs.py ensure-node <key>
python3.12 -I .claude/solo-lab/bin/docs.py ensure-node all
```

- The scribe alone runs it. The keys are `project_task`, `constraints`, `api_docs`, `releases`, `lessons`, `todo` and `archive`; `structure.md` shows the tree. `all` makes every one that is missing.
- A node that `.solo-lab/feishu/ids.json` has is left alone. Any other is looked for by its title at the top of the knowledge space, and made only when it is not there. What comes of it is written into `.solo-lab/feishu/ids.json`.
- “Constraints”, “API docs” and “Releases” get a few lines that say who writes on the page and what each entry has. A page that has any text is left as it is, so running the command again changes nothing on it.
- It also keeps the tenant domain, `wiki.tenant_domain` in the same file, which the link of the knowledge space is made of. The answer to a new node has no link, so the command reads the node once for it, and never again once the domain is kept. The output says `The tenant domain … is recorded in .solo-lab/feishu/ids.json`.

## The commands for researcher to-dos (todo.py)

What only takes a hand of the researcher and has no options for them to pick from is recorded as a researcher to-do. It is another type of work item in the Feishu project: it uses the defect type that the space comes with and is a state flow with two states, to do and resolved, without steps, and does not end with an archive. Each has a background document (under the node “Researcher to-dos” of the knowledge base) and a Feishu task assigned to the researcher (in the task list of the project, “<name of the space>: waiting for the researcher”). The session that raises it runs this itself, without the scribe. These commands have no `--apply`: they write when they are run, and what they write is recorded in `.solo-lab/feishu/write-log.jsonl` too. What has options for them to pick from is not recorded as a researcher to-do: write a decision package or a quick decision.

```bash
python3.12 -I .claude/solo-lab/bin/todo.py add --text '<what they have to do>' --why '<why>' --done-when '<how to tell that it is done>' --tried '<what was tried and what stopped it, or why it is theirs alone>' [--for <ID of the work item it is for>] [--body <file with more background>]
python3.12 -I .claude/solo-lab/bin/todo.py push
python3.12 -I .claude/solo-lab/bin/todo.py done <number or work item ID> --note '<their words, or what was found on checking>'
python3.12 -I .claude/solo-lab/bin/todo.py reopen <number or work item ID> --note '<what is missing>'
python3.12 -I .claude/solo-lab/bin/todo.py sync
python3.12 -I .claude/solo-lab/bin/ledger.py query todo
```

### add: record one

- `--text`, `--why`, `--done-when` and `--tried` are all four needed, and it names each that is missing. Write `--text` so that the researcher can do it without looking up anything else: which machine, which directory, which command. `--why` says what gets stuck without it. `--done-when` gives a result that can be checked. `--tried` says what the session ran itself and what stopped it, or why it is the researcher's alone, such as a login or a payment. `--for` says for which work item this was raised, and `--body` takes a local file with more background.
- The script does the following in this order. It writes the draft `.solo-lab/packages/drafts/<team>/YYYYMMDD-researcher-todo-<number>.md` by the template (`.claude/solo-lab/templates/todo.md`), and first records an entry in `.claude/state/pool.json`, with a number. It uploads the draft as a document under the node “Researcher to-dos”. It makes the work item, writes the three fields “From”, “Background doc” and “Related work item”, puts the researcher in as the one who handles it, and reads back that the state is “Unresolved”. It makes the Feishu task: the title is `--text`, the researcher is the one it is assigned to, and the description has why, how to tell that it is done, and the links of the background document and the work item. It writes the link of the Feishu task into the field “Feishu task” of the work item and reads it back. Last, it leaves a message in the inbox of the entry.
- When it worked, it prints "Made the researcher to-do (number …): work item #…, Feishu task …, background document …".
- “From” is a single choice and has the team or the researcher; the entry in `pool.json` has the session name. The researcher's own session (one in the directory of this project that has claimed no role) and a terminal without a session ID are recorded as “Researcher”. A session with a claim, or with a permit that has not become a claim yet, is recorded as its team, and a process that shares the desktop session ID with a session that holds a claim as the team of that session. A session whose claim is released, one whose claims cannot be read, and one opened in another directory have no team that can be told: it stops at once with "Error: … cannot add a researcher to-do: “From” takes a team or the researcher, and nothing here tells which team this is; …." and what to do.
- When the same session has one with the same `--text` that is not resolved, no other is made: it prints "This is recorded already (number …) and was not recorded again.".
- When it cannot be written, it stays local at first: when the space does not have this type turned on yet, the knowledge base does not have the node “Researcher to-dos” yet, the project does not have a task list yet, or Feishu cannot be written for the moment, the script writes only the local entry and the inbox of the entry. It prints "Recorded locally (number …), and the entry has it; Feishu is not complete yet: …", and the exit code is still 0. Once what is missing is there, run `push`.
- When it is urgent, first ask the researcher in the conversation to do it, and run this command at the same time to record it: recording it does not keep them from doing it.
- To ask the researcher to terminate or delete a work item on the web page is a researcher to-do like any other: `--for <work item ID> --text 'Terminate #<work item ID> on the web page' --why '<why it is not wanted any more>' --done-when '#<work item ID> is terminated' --tried 'theirs alone: no script terminates a work item'`.

### push: upload the rest

Goes on with each one that stayed local from the step where it broke off: a document that went up is not uploaded again, a work item that was made is not made again, and an idempotency key keeps the Feishu task from being made a second time. For each it prints "Number … is on Feishu now: …" or "Number … is not on Feishu yet: …"; when all are up it prints "No researcher to-do is kept only locally: all of them are on Feishu.". The to-dos recorded before 1.1.6 have only one line of text, without “Why” and “Done when”, and cannot go up: `push` names them. What is still to be done, record again with `add`, then cross the old one off with `done <number> --note 'recorded again'`.

### done and reopen: settle one, and open it again

- When the researcher says in the conversation that it is done or no longer needed, or when the session that raised it has checked the result, run `done`. `--note` is required, with their words or what was found on checking; for one that is no longer needed, write `--note 'No longer needed: <why>'`.
- Only three kinds of session can run them: the entry, the one that raised it, and the researcher's own session. The one that raised it is the session recorded in its entry in `pool.json`. `done` deletes that entry, and from then on each session of the team in the field “From” counts, so the session that raised it can still run `reopen`. Any other session gets "… cannot change the state of this researcher to-do: …"; when it hears the researcher say that it is done, it tells the entry.
- `done` first writes `--note` as a comment on the work item, with the session tag at the beginning, then turns the work item to resolved (in two moves in a row, by the transitions that the space comes with) and marks the Feishu task complete. Only when both read back right does it print "The researcher to-do #… …: the work item is …". When it is run by another than the one that raised it, the inbox of the one that raised it gets a message to check it against “Done when”: the session recorded in the entry, or, when the entry is deleted, the coordinator of that team. When the researcher raised it, no message is left.
- When the check shows that it did not work out, the session that raised it runs `reopen`: the work item goes back to the state to do, the Feishu task opens again, the researcher sees it in the list again, and the script notifies the entry to tell them once more. The entry written anew in `pool.json` has the coordinator of that team, which gets the message the next time it is done.
- Running it again does no harm: when the work item is resolved already or the Feishu task complete already, only the side that is missing is made up, without a second comment or a second notice. When it failed halfway, put right what stopped it and run the same command again.
- Those not on Feishu yet have only a local entry, which `done <number>` crosses off.

### sync: bring both sides together

At the moment the researcher ticks a Feishu task, no session knows. The entry runs `sync` (the researcher's own session can too; run by any other it stops):

- It reads the completed tasks in the task list and matches them one by one with the researcher to-dos that are still to be done. Only when the field “Feishu task” of the work item points to this task, and the task carries the mark of this work item, so that both ends match, does it turn the work item to resolved, with the comment “The researcher marked the Feishu task done (<time of completion>)” and a message to the one that raised it.
- What does not match is not updated; it prints "Does not match: ", followed by "#… “…”: the task that its field “Feishu task” points to (…) was not made for it; not updated".
- When a work item became resolved elsewhere (when the researcher clicked it on the web page, for example) and the Feishu task is still open, the task is ticked as well.
- At the end it prints "Sync: … researcher to-dos updated; report them to the researcher:" and each of them, which the entry reports as they stand; when there is nothing to update it prints "Sync: nothing to update; everything the researcher ticked in the Feishu tasks is recorded already.". Run again, it does not notify twice.
- The script does not judge whether the thing really worked out: the one that raised it checks that itself once it has the message.

### Looking them up

- `ledger.py query todo` has two parts. Under "Researcher to-dos that wait for the researcher …" there is a line for each: `#<ID>  <name> (from <team>, for #<ID>)`, followed by the command that reports it done. Under "Ticked, and waiting for the sync …" are those that the researcher has ticked in the Feishu tasks and the Feishu project does not have yet, each with the time of completion: when the entry sees this part, it runs `sync`. The last line is "… to do….".
- `ledger.py query queue` lists the same two parts after the decision queue. Both queries only read, and write nothing.
- `ledger.py next <ID of a researcher to-do>` reads no steps, and says right away to use `done`, `sync` or `reopen`. `ledger.py query todo` lists all that are open.
- Those not on Feishu yet are only in `pool.py show`, marked "not on Feishu yet; when what is missing is there, run todo.py push", or "recorded before 1.1.6, cannot go to Feishu: …". `pool.py show --prune` clears only the claims, and does not touch the researcher to-dos.
- Once it is on Feishu, the entry in `pool.json` keeps only the number, the one that raised it, the work item it is for, the work item ID, the links of the Feishu task and the background document, and the `--text` by which a repeat is found. When the one that raised it has been notified that it is resolved, this entry is deleted. What it says goes by Feishu.

### Decisions and quick decisions that wait for the researcher

The Feishu task list of the project is called “<name of the space>: waiting for the researcher”. Besides the researcher to-dos it has the decisions and quick decisions that wait for the researcher to decide, one task each, assigned to the researcher, without a due date. From here the researcher sees outside Claude what else waits for them to decide. These tasks are written along the way by commands that the scribe and the authors run anyway, and no command has to be run for them:

| When | Which command | The Feishu task |
| --- | --- | --- |
| A decision in the decision queue is registered | `workitem.py register` | For one that waits for the researcher, a task “To decide: <matter>” is made. For one that is decided by its registration, or that the researcher started, none is made |
| Its sender writes a new version, and the matter, the urgency, the day it is wanted by or who carries it out changed | `docs.py revise` | The title and the description change |
| “Decide” is confirmed | `workitem.py confirm` | Ticked |
| The researcher does not approve it | `workitem.py send-back` | Ticked. The next version, `docs.py revise`, opens it again |
| The researcher drops it | `workitem.py deprecate` | Ticked |
| It is rolled back to “To decide” | `workitem.py rollback` | Opened again. When there was no task, one is made now: a decision that was rolled back always waits for the researcher |
| It is archived, terminated on the web page, or decided by the researcher on the web page | `workitem.py archive`; the next time the scribe registers or confirms a decision | Ticked |
| A quick decision is uploaded | `docs.py brief` | A task “To decide (quick decision): <question>” is made; when the title changed and it is uploaded again, the title of the task changes too |
| The researcher's answer is written back | `docs.py brief --words` | Ticked |

- The description has the urgency, the day it is wanted by, who carries it out, what the researcher has to do by hand, and the links of the main document and the work item (for a quick decision, the author and the link of the document). The last line is “Ticking this task decides nothing: tell the entry session what you decide.”. When the researcher ticks one of these two, the plugin does not read it, and it does not count as their decision: they still say it in the entry session. `todo.py sync` goes only by researcher to-dos.
- The task is recorded in the receipt, the registration receipt of a decision and the receipt of a quick decision, under the keys `feishu_task` and `feishu_task_link` (`task` in a registration receipt is the project task it belongs to).
- When Feishu cannot be written for the moment, the registration, the confirmation and the upload are finished as usual, and the output has a line "Reminder: the Feishu task of … was not … (…); …". After each command of `workitem.py` and `docs.py` with `--apply` is done and the write lock is released, the script looks through the local receipts and the local decision state: tasks that should have been made are made, those that should have been ticked are ticked, and Feishu is called only when there is something to make up. The idempotency key keeps a second one from being made. So what was not ticked when “Decide” was confirmed is made up at the archive that follows. These lines come after the output of the command itself, and the lines of the command are not printed a second time: find a line you have to act on (such as "Carried out by: …", or the `workitem.py update` command that a revision prints) by the words it begins with, not by its place. A command that did not get the write lock and was not carried out does not touch the Feishu tasks. When Feishu does not answer (a timeout), this round stops and leaves the rest to the next command. A task that the researcher deleted in Feishu is mentioned once and left alone from then on. While the project has no task list, or the open_id of the researcher is missing, this is passed over, and the registration, the confirmation and the upload print a line.
- When `ids.json` has only the identifier of the list and not its name (written by hand), the next script that makes a Feishu task, for a researcher to-do, a decision or a quick decision, renames the list by its identifier once to the name above, and writes the name into `ids.json`. Quick decisions go by the receipt: each without an answer recorded with `--words` counts as waiting. For one that was settled in the conversation and not written back, the entry records it with `docs.py brief <link> --words '<their words>'`, and the task is ticked with it.

### Who writes the Feishu tasks

Only `todo.py`, `workitem.py` and `docs.py` write the tasks in the task list of the project. The hook does not stop the commands of lark-cli that write tasks; it rests on this rule. A direct change no longer matches the local records. Besides, all sessions use the one Feishu account of the researcher: Feishu cannot tell who ticked a task, so a session that could tick one itself could in effect report things done in their place. To remind the researcher that there is something to do is up to the entry; Feishu does not push it to them. `add` notifies the entry, the entry tells them in the conversation, and lists what is not done yet when they come to talk.

## The commands that write work items (workitem.py)

With `--apply` the script asks which session runs it. It takes the scribe by its one valid claim, the researcher's own session in this directory, and a terminal; it refuses everybody else before anything is written. Anybody may run a preview.

The examples below are without `--apply`, so they are previews; once you have checked them, add `--apply` at the end to carry them out.

### register: a draft becomes a work item

```bash
python3.12 -I .claude/solo-lab/bin/workitem.py register <draft> [--set <field>=<value>] [--resume]
```

| The draft | The work item |
| --- | --- |
| `request`, `to` is the team of `from` | Same-team request |
| `request`, `to` is another team | Cross-team request |
| `decision` | Decision |
| `task` | Project task, in the flow of `flow` |

| Parameter | What for |
| --- | --- |
| `--set <field>=<value>` | A field written with the others when the work item is made: one that the space asks for on its page for new items and that no key of the data file fills |
| `--resume` | Goes on with a registration that did not come to its end. It makes no second work item |

What the work item belongs to stands in the `.json`, and no parameter says it. The project task is `source_task`, for “Source task”: a request and a decision always name one. What it came out of is `raised_by`, `null` when it came out of nothing: that stands at the top of the document and in the receipt here, and in no field. The `source_task` of a project task is the one it goes on from; with `null` its “Source task” stays empty, also when only one project task is open. A `--set` for “Source task” is refused.

The script takes these steps:

1. It checks. Whatever does not pass stops it, and nothing is made:
   - The author uploaded the two files, and they are now as they were then. It reads this from the receipt `.solo-lab/packages/sent/upload-<file>.json`. When the draft was not uploaded, or changed since, it prints the `docs.py upload` command that the author runs. Send that back to the one who asked; do not upload in the author's place.
   - The lines at the top of the document read as they did after the upload. When somebody edited them on the web, it lists the places, for the author. An edit of the text stops nothing.
   - The project task in `source_task` of a request or a decision was registered in this project.
   - The decisions in `supersedes` are decided.
   - The two files or a `--set` give a value for each field that the space asks for on its page for new items.
2. For a project task it makes seven nodes under the main document: “Requirements”, “Specs”, “Plans and tasks”, “Decisions”, “Handoffs”, “Working notes” and “Results”. A node that is there under the same title is taken as it is. When this stops before the seventh, there is no work item yet. Run the same command again, without `--resume`: it finds by their titles the nodes that are there and makes the others.
3. It makes the work item: the name by the naming rules, the researcher in each role, the link of the document in “Main doc”, and in the same write the fields that the data fills, “SoloLab data” among them. It reads that field back, and it has to be the same to the character. The receipt `.solo-lab/packages/sent/<ID>.json` is written at once, that of a project task with the links of its seven nodes in `nodes`.
4. It reads the roles back and adds the researcher where one is empty.
5. It leaves a comment that says the work item is registered.
6. It writes a project task that has a `source_task` into “Next tasks” of that one, as `#<ID> (<flow>)` behind the tasks that are there; `None` gives way. It does so at whatever step that task is, archived too. The registration stands without it: when the write fails, the output has a line "Reminder: …" with the command that makes it up.
7. It writes the ID into the `.json` as `work_item` and marks the receipt registered. When the two files changed while it ran, the output has a line "Reminder: …" and the receipt `draft_changed`: put that line into the 【Registration receipt】 for the author.
8. It prints "Tell the sender … in the receipt: run …docs.py relink … --apply to write the work item ID into the line “…” and the title of the document." Put the ID and this sentence into the 【Registration receipt】; the author writes the ID into the document with it.

Then it prints what comes next:

| Registered | What comes next |
| --- | --- |
| Same-team request | It stays at “To start”. The output has the message the sender writes to the task session, addressed to its name, `<team>-<short name of the task>`: put it into the receipt. The task session hands in its plan first. Once the sender accepts it, confirm “Agree on plan”: `confirm <ID> --by <session name of the coordinator of the team that sent it> --set plan_link=@<plan file>` |
| Cross-team request | “Raise” is the sender's own step. All it asks for is filled already, so it is confirmed with the registration, and the request is at “To pick up”. A line "… this receipt goes to the router … too …" follows, here and after each later write on it |
| Decision, `"channel": "queue"`, `default` is the letter of an option | It is decided at once: “Decide” is confirmed too, see “Decided by its registration” |
| Decision, `"channel": "queue"`, `"default": "wait"` | It is at “To decide” and waits for the researcher |
| Decision, `"channel": "researcher"` | The output has the next command, with the words of `decided_text`: `confirm <ID> --by researcher --set decided_text=…` |
| Project task | Run `next <ID>` for what the first step asks for. A line "… this receipt goes to the router … too …" follows, here and after each later write on it |

Some rules:

- “From” is the team of the session in `from`; the session itself is in the name of the work item and in the receipt. `from` is a session, never the researcher: a task they proposed is written by the coordinator that takes it on, and its text says who proposed it. A task of the flow General is opened by a coordinator, of whichever team.
- The name of a work item is `<package> (<from>): <title>`, and the title of its main document, after `relink`, `#<ID> | <package> (<from>): <title>`. The name of a project task is its `title`, and its document is titled `#<ID> | Charter: <title>`, in the flow General `#<ID> | One-pager: <title>`.
- No request has a deadline. When it is wanted by a day, the request says so in its text. Of a decision, its `wanted_by` stays in the data, and `query queue` shows it.
- `executor`, `researcher_action` and `urgency` of a decision stay in “SoloLab data”: the queue, the Feishu task and the messages read them there.
- Outermost the receipt has what the hooks tell a session by: `type`, `flow`, `task`, `source`, `queue`, `urgent`, `registered_at`, `rolled_back_at`, `option` and `decided_by`. Beside these stand what the scripts go on from, such as `draft`, `doc`, `status`, `revisions` and `feishu_task`, and in `field` the text of “SoloLab data”. All else that is said of the work item but `nodes` is in `data` and `script`. `query queue`, `confirm` and `rollback` read it there. It follows each new version.
- Who decided, when, and which option, goes into “SoloLab data” when “Decide” is confirmed, as `decided_by` (`researcher` or `registration`), `decided_at` and `option`; a roll-back to “To decide” takes them out and writes `rolled_back_at` into the receipt. A decision that a new version took out of the queue does not go back into the local decision state when it is rolled back.
- A decision that comes through the decision queue and waits for the researcher is written into the pending decisions of the local decision state `.claude/state/gates.json` as soon as its work item is made. From then on the actions it froze are on hold (each session of the pool sees a line about it in each turn; the hook does not stop them), and a Feishu task is made for the researcher in the task list of the project, see “Decisions and quick decisions that wait for the researcher”. One that is decided by its registration, or that the researcher started, does not go into the pending decisions, and no Feishu task is made.
- A registration uploads no document of a step: `--set <link field>=@file` stops at `register`. Register first, then the session that writes it runs `docs.py attach`.
- `--resume` goes on with what was uploaded, whatever the files hold now: a change is the next version. The `--set` values come from the receipt, an `@file` as it read then; one that you give again counts in its place.
- A draft is registered once.

**Decided by its registration.** A decision in the queue whose `default` is the letter of an option waits for nobody: once it is registered, “Decide” is confirmed too. The upload takes a letter only when the decision is reversible, a session carries it out, the researcher has nothing to do by hand and no approval is asked for.

- The decision text is `Decided at registration: <option>: <what it does>`: by its beginning it is told from what the researcher decided. “SoloLab data” has the letter in `option`, and `decided_by` is `registration`. Its “Decision status” is “ACCEPTED”. It is no approval of the researcher's, so it neither signs a step nor rolls a project task back. It is not among the pending decisions, and it has no Feishu task.
- It prints "Registered and carried out at once: go by the option “…”, and when it is done, ask … to archive it.": that is the scribe, and the router when the entry carries it out. The line that begins with "Carried out by: " is there as usual: notify whoever carries it out by it. The 【Notice】 for them is printed in the output, as when `confirm` confirms “Decide”.
- A preview prints "Preview: after the registration “Decide” is confirmed: the decision is “…”, carried out by …, and no Feishu task is made.".
- When the researcher wants to overturn it, run `overturn <ID> --by researcher --note '<their words>'`: it goes back to “To decide” and waits for the researcher from then on. Then confirm “Decide” again with the option they pick.
- A confirmation that fails stops the registration. `register <draft> --resume` goes on from there and decides the decision by its default action all the same. Until then its receipt does not say that it is decided, it is not among the pending decisions, and it has no Feishu task. When the researcher has decided it otherwise meanwhile, `--resume` leaves that as it is and only ends the registration; for a decision made on the web page it prints the `confirm --node started` that says whom to tell.

**A charter or a one-pager changes** with `docs.py revise`, run by its author: the document and its link stay.

Reminders that may come up at a registration, and are no errors:

| Reminder | What to do |
| --- | --- |
| "Left out: …" | The space does not take the value for a field that may stay empty. Put it right as the reason says and write it with `update` |
| "Reminder: #… does not go into “…” of #…: …" | The new task is registered, and the one it goes on from does not have its ID in “Next tasks”. Put right what the line says, then run the command at its end. When it has `<what it has, if not None>`, fill that in first from the `ledger.py get` in the line |
| "Reminder: the people in the roles of #… cannot be read, so nothing tells whether each node has somebody responsible; check it on the web." | Ask the researcher to look on the web page at the people in the roles of this work item |
| "Not all of the people given with the new work item took effect; the researcher was put in with --role-operate for: …." | It is made up already, nothing to do |
| "Next, read the space again (the scribe runs this and passes it on to nobody): python3.12 -I .claude/solo-lab/bin/space.py snapshot --target . --apply." | Do it. This is the first project task of this flow, and only after the space is read again do `.solo-lab/feishu/space.json` and `.solo-lab/org/phases.md` have its steps; `.solo-lab/feishu/binding.md` is written again by the space as it is now, too. Reading again does not change the binding. When the output reports "Contract check (contract_version …): …" with "… problems", put the table of problems into the receipt |

### reply: put a delivery into its request

```bash
python3.12 -I .claude/solo-lab/bin/workitem.py reply <draft>
```

- It takes a delivery alone. `answers` in its `.json` names the request, within a team or to another one.
- The session that delivers runs `docs.py upload` first, which puts the document under the main document of the request. The scribe's `reply` uploads nothing. It reads the receipt `.solo-lab/packages/sent/reply-<request ID>-<file>.json`, writes the link into “Delivery doc” and in the same write `made` and the version, `delivered`, into “SoloLab data” of the request, and leaves a comment. It makes no work item and confirms no step. When the draft was not uploaded, or changed since, it stops with the command the author runs.
- After it, the session that delivers asks for the confirmation of “Do the work”: `confirm <request ID> --by <session name of the one that took it on>`.
- When it answers a same-team request, the output has a line "Delivery: this receipt goes to the router … too, …": send the same receipt to the router as well, which merges what the delivery says was decided within the authority given into the status block of the project task. For a cross-team request the router gets a copy anyway.
- When something in `made` costs more to undo than the threshold allows, or is `"unsure"`, a line follows that begins with "Copy this line to the router …": send it to the router as it is, with the receipt. The entry has to tell the researcher.
- A delivery that was not accepted is handed in again: the author changes the two files and uploads them, then the scribe runs `reply` once more. “Delivery doc” takes the new link, `made` and `delivered` are replaced, the comment says “Delivery doc received, version <N>”, and the earlier document stays where it is.

### confirm: confirm the step it is at

```bash
python3.12 -I .claude/solo-lab/bin/workitem.py confirm <work item ID> --by <session> [--set <field>=<value>] [--option <option>] [--executor <session>] [--note '<note>'] [--standing <key>,<key> | --no-standing '<why>'] [--node <step>] [--type <type slot>]
python3.12 -I .claude/solo-lab/bin/workitem.py confirm <general task ID>
```

| Argument | What it is for |
| --- | --- |
| `--by <session>` | The session that asks, which has to be the one that accepts this step; `researcher` for what the researcher told you to do. Not needed at a step that the scribe accepts |
| `--set <field>=<value>` | The required fields of this step; fields of steps that are not confirmed yet can go in along with them. What is filled in already does not go in again. The output of steps that are confirmed already is not replaced here: with another value than now the script stops and writes nothing. To put in a new version use `update` with `--by` and `--note`, see “Put in a new version” under `update` |
| `--option <option>` | For “Decide” of a decision, and never required: the option the researcher picked, by its letter, or by letter and name as the first column of the table has it (`--option A`, `--option 'A Docker on this machine'`). `None` when they picked none of them. It is kept as a record |
| `--executor <session>` | Only for the step “Decide” of a decision, and never required: makes this session the one that carries it out |
| `--note '<note>'` | Not required. When the request has a note, it is recorded after the confirmation as a comment on the work item, `“<step>” done (<session>): <note>`. “Agree on plan” and “Accept delivery” of a request: what the sender says goes into “Activity log” of the request package, `[<tag>] Delivery doc, version <N> (<date>, accepted by <session>): <words>`, and the comment only says that it is there. A delivery is not accepted without it; a plan may be agreed to without a word. “Interview” of a general task is not confirmed without it: what the researcher said when they agreed, word for word. When nobody asked them this time, as for a routine weekly report or a change of the rules they have decided, it is what they said when they settled it, and in which decision or rule. On a decision with `signs` it is what the researcher says of the approval once the decision is decided, see below; the first confirmation takes no `--note` |
| `--standing <key>,<key>` | The last step of a project task before “Archive”: “Conclude” of a formal experiment, “Ship” of a general task that does not skip it. Which standing documents of the project were updated: `constraints`, `api_docs`, `releases`. The step is not confirmed without this or the next one |
| `--no-standing '<why>'` | The same step, when none of the three was updated: why |
| `--node <step>` | When several steps are in progress at the same time, says which one to confirm, by the name of the step or the node ID as `ledger.py next` prints it. A step that is confirmed already: the command makes up what a run that stopped had not come to (“When a command fails”), and confirms nothing. With `--by researcher`, a decision that is decided needs no `--node` for that |

The script does the following in this order:

1. It reads the work item and its steps and finds the one in progress. The last step is not confirmed here: it says to use `archive`.
2. It looks whether somebody changed “SoloLab data”, or, on the one-pager of a general task, who does each step or which steps are skipped. Either stops it, see “Where Feishu and the files here differ”. So does a next version that changed one of the two and that nobody has put in with `update --data --by`, and, after “Refine idea”, “SoloLab data” that does not say who does each step because that step was confirmed on the web page. A next version that nobody has put into the work item yet goes in before the first write, and counts from here on. Then it holds `--by` against the acceptor of the step. Of a general task it looks for `--note` on “Interview”, and on “Refine idea” for `roster`, `skips` and `code_repo` in the data file of the one-pager, as it last went up: all three are written, the teams are enabled in this project, the reviewer's is not the maker's, and each step that is skipped says why. They go into “SoloLab data” before the step is confirmed. `code_repo` is kept as a name, and nobody looks for it. `rollback`, `reply`, `update`, `forward` and `archive` look at “SoloLab data” as well; `forward` and `archive` also at the one-pager and at such a next version.
3. It asks the space which required fields this step still lacks, less those given with `--set` this time; when some are still missing it stops and names them.
4. In a formal experiment, once the task is signed `--set` changes none of the frozen fields nor “Sign-off decision”. At “Sign off”, and at the step that asks for “Conclusion”, it holds what the researcher signed against what the task has now: the links of “Experiment spec” and “Eval protocol”, the total budget and the version of the eval set. At the step that asks for “Conclusion” it reads the two documents as well: when they have another revision than the one that was signed, it holds the text line by line against that one. A comment is no change, and neither is one that was taken back. A difference stops it: it prints each as it was and as it is. “Sign off” takes no `--set` for “Sign-off decision”: the confirmation of the decision fills it. For the rules see “What the script checks before a confirmation” in `SKILL.md`.
5. Of a project task it holds what the researcher approved of “Code spec”, which `approved` in “SoloLab data” keeps, against the document that the field has now or that this `--set` puts in. It compares the section “What approving this means” line by line, and in an experiment the total budget as well, which is the spending cap there. A difference stops it: it prints each place as it was and as it is. The rest of the document may change, and a comment is no change. It compares as well when `skips` leaves “Write spec” out. A “Code spec” that the researcher has not approved stops “Write spec” itself in a general task that does not skip it. In a formal experiment it stops the task once it is past “Sign off”, the step at which they approve it.
6. In the step that asks for “Conclusion doc” it writes “Next tasks” as well. The tasks that are there stay, also when `--set` says `None`, and those that `--set` names go behind them. Where there is none, and `--set` names none, it writes `None`.
7. It writes the values of `--set`, confirms the step and reads it back. When it worked, it prints "Confirmed: #…, “…” is done; now at “…”, state “…”.". When the step “Decide” of a decision was confirmed and it is at “To carry out” now, it prints one more line at the end, "Carried out by: ….": the session that `--executor` named, when it was given this time, otherwise by `executor` of the decision; for a decision that was not registered in this project this line is not printed.
8. Of a general task it goes on past the steps that `skips` leaves out, up to the first that is to be done or to “Archive”. For each of them it fills the links that the step requires and nobody has filled with the link of the one-pager, since a link field takes no words. It leaves the comment `“<step>” skipped: <why>` and confirms the step. “Write spec” is skipped like any other.

**Steps of a general task that are skipped.** Nobody asks for them and nobody is told of them: the output has the acceptor and the 【Notice】 of the step where the task stops. `confirm <ID>` with nothing but the ID and `--apply` does item 8 alone, when the step the task is at is one of `skips`. It is for a change of `skips` that leaves out the step in progress, for a roll-back to such a step, and for a run that stopped on the way. On any other step it is an ordinary confirmation, which takes `--by`. An ordinary confirmation of a step that is in `skips`, with `--by` and `--set`, confirms it as done.

The messages to send after a confirmation are printed in the output: send them as they stand, and put those that say so into the receipt:

| What is confirmed | What is printed |
| --- | --- |
| A project task has come to a new step | The 【Notice】 for the coordinator that accepts this step: which step it is at, to run `ledger.py next` first, which section of the role file to read. When this coordinator is the one that asked, put it into the receipt |
| A step of a general task | One 【Notice】 for the coordinator of the step where the task stops: the name of the task, the step, whose it is, the links of the one-pager and of each document that is there already, and `ledger.py next`. At “Archive” it goes to the coordinator who opened the task, with the steps that were skipped: that coordinator asks for the archive, the entry through the router. For the coordinator that asked for the confirmation it goes into the receipt |
| “Decide” of a decision that approves the code spec of a general task at “Write spec”, and then that step | A line that begins with “Next, ” and has the command to run now: `confirm` of “Write spec” after the decision, `archive` of the decision after “Write spec”. Run them in the same request. The 【Notice】 for the author of the decision says that there is nothing left to ask for |
| “Pick up” of a cross-team request | The 【Notice】 that the team it went to sends to its sender: that they take it on, with what `--note` said, or ", as the request package says.". For a request that the entry raised, it goes to the router. When the entry takes it on, what is printed is the 【Notice】 that the router sends to the one that raised it; put it into the receipt for the router: the answer of the entry is passed on by the router, the entry does not send it itself |
| “Decide” of a decision | With something in `affected`: that the router tells the sessions that answer for those work items. When the researcher carries it out: who writes the researcher to-do. The session that waits for the result runs `todo.py add --for <decision ID>` once it can say what is to be done, why, how one tells that it is done, and why it is the researcher's; `researcher_action` alone is no reason to write one ahead. When a session carries it out, the 【Notice】 for it, whose last sentence says to ask the scribe to archive it as soon as it is carried out as decided; when the entry carries it out, the last sentence says instead to ask the router to have it archived once it is done as decided, and not to go to the scribe directly. When this decision has a Feishu task, it is printed after the command is done that it was ticked, further down. Notify whoever carries it out by the line that begins with "Carried out by: ", which is printed once only |

When the decision has a table of options and `--option` was not given this time: a preview lists the table and says to add `--option` as the request has it; after the write, it says to record with a comment which one was picked.

**The option and who carries out a decision.** When the step “Decide” of a decision is confirmed, the decision goes out of the pending decisions in the local decision state, and what it froze is no longer on hold. Its “Decision status” turns to “ACCEPTED” in the write that fills “Decision text”. A decision the researcher does not approve is not confirmed: run `send-back`, below. This step can take two more things, neither of them required:

- `--option <option>` records which option the researcher picked. The script holds it against the options of the decision; a letter or a name that is not among them stops it, and it lists those that are. “SoloLab data” takes the letter as `option`, or `none` for `None`. A comment follows, `Option the researcher picked: <option> (irreversible actions: <category; category>)`, without the brackets when the option names no such action. It is only a record: the hook does not look at it, and stops none of the commands on the list of irreversible actions.
- A decision without options, one that asks for an approval for example, takes no option: leave `--option` out, or write `None`. What the researcher decided goes into `--set decided_text`.
- `--executor <session>` hands the decision to a session: for when `executor` is `"researcher"` and the researcher picked an option that needs nothing done by hand. It takes the coordinator of a team, the entry or the router, as `executor` in the `.json` does. “SoloLab data” and the receipt then have the session as `executor`, and no `researcher_action`. The comment says too: `Carried out by <session> (the package named Researcher); the researcher has nothing to do by hand`. From then on it goes as any decision that a session carries out: the scribe tells the session, which has it archived as soon as it is done, and `query queue` lists it no longer. When the session is the `executor` already, nothing is recorded.
- `--executor` does not take the researcher. For the researcher to carry it out, the author writes the next version, with `"executor": "researcher"` and what they have to do by hand in `researcher_action`, and runs `docs.py revise`; the scribe confirms it after that.
- A decision that takes the place of old ones: once its “Decide” is confirmed, its ID goes into `superseded_by` in the SoloLab data of each old one, and the “Decision status” of that one turns to “SUPERSEDED”, archived or not. `rollback` takes the ID out again; an old one whose place no other decision takes is “ACCEPTED” as before. Their “Decision text” stays as it was. When an old one is still at “To carry out”, the output says to archive it: nobody carries it out any more. An old one that does not take the write stops nothing: the new decision is decided, and a line “Reminder: …” says why and names the commands that make it up. They also work once the new decision is archived.
- A decision with `signs` asks the researcher to approve what documents of the project task in `source_task` say, and its confirmation records on that task what they approved. For `sign_off` and for `code_spec` each, `approved` in its “SoloLab data” takes the decision, the words in “Decision text”, the day, the total budget, and every document by its link and the revision it has in Feishu now. `sign_off` has the version of the eval set as well, and fills “Sign-off decision” in the same write; `code_spec` has the text of the section “What approving this means”. A comment on the task tells it to people. The document of a field is the one that `docs.py attach` put up last. An earlier version counts as put up last once `attach` is run on its unchanged file again, or once the scribe puts it back into the field. When the field holds a link without a receipt of `attach` here, that link counts. Everything is read before the first write: when something cannot be read, neither the decision nor the task is touched. A decision that its registration decides records nothing.
- A decision that is decided takes `confirm <ID> --by researcher` once more, archived or not. Its step stays as it is. Without `--note` the command writes what is missing, on the task as well, and leaves what is there: neither what the documents say by now nor what a later decision approved is changed. With `--note '<their words>'` a decision with `signs` records its approval anew, for when the researcher says that a change is fine, or approves the new text: these words, the day, and the documents, the total budget and the version of the eval set as the task has them now. “Sign-off decision” is filled when it does not name this decision, and the task gets another comment. The command prints once more what other sessions are to be told: send that only when the run before had stopped before it printed it. A decision that is “SUPERSEDED” or “DEPRECATED” stops it.
- When the researcher finishes “Decide” on the web page, the scribe's next `workitem.py` command with `--apply` records it first, as it was at that moment: “ACCEPTED”, the day, what it takes the place of, the approval on its task when it has `signs`, with the version that had gone up by then and what it said, and the 【Notice】 for who carries it out. The output begins with "#… was decided on the web page. It is recorded now, as it was then:"; send what stands under it as usual. It looks at the decisions that were registered more than 10 minutes ago, and before `confirm`, `forward` and `archive` of a project task at all of that task. What does not go in is named in a line "Reminder: not all of it is recorded for #…: …"; the decision stays among the pending ones, and the next command goes on with it. A document that changed after the click is no part of it: the next step stops and shows the difference.
- Which option they picked is not on the web page. `confirm <ID> --by researcher --node started --option <option>` records it with the rest when it is the first to come. `--executor` stops the command then: to change who carries it out, first `rollback <ID> --to started --reason '<why>' --by researcher`, then confirm with `--executor`.
- “Write spec” of a general task that the researcher finishes on the web page approves its “Code spec” as it was then. The next `confirm`, `forward` or `archive` of the task records it, without a decision.
- A decision they end on the web page takes no more writes in Feishu: its “Decision status” stays as it is, and it leaves the pending decisions.

`--by` goes by the names recorded on the work item:

- When the acceptor is `Issuer (<team> coordinator)` or `Assignee (<team> coordinator)`, `--by` takes the coordinator of this team. The field “From” records the team.
- When the acceptor is `Assignee (<session>)`, `--by` has to be the name in the brackets, in capital or small letters; the coordinator of the team this session is in can ask too.
- `Maker (<team> coordinator)`, `Reviewer (<team> coordinator)` and `Publisher (<team> coordinator)`, on “Build”, “Review” and “Ship” of a general task: the coordinator of the team that `roster` in “SoloLab data” names. When it names none, because “Refine idea” was confirmed on the web page for example, `next` and `query tasks` show “Maker (SoloLab data does not say who yet)”, and `confirm` stops until the scribe has run `update <ID> --data --by <session> --note '<why>'`.
- “Do the work” of a same-team request: any task session of the team in “From” may ask, by its name, `<team>-<short name of the task>`; so may the coordinator of that team. A task session of another team may not. Which task session holds the request stands in the claims of the pool, not in the work item.

Required fields can be filled in ahead with `update`, and the step confirmed when its turn comes; a step that is not reached yet cannot be confirmed.

### send-back and deprecate: the researcher does not approve, or drops it

```bash
python3.12 -I .claude/solo-lab/bin/workitem.py send-back <decision ID> --by researcher --note '<their words>'
python3.12 -I .claude/solo-lab/bin/workitem.py deprecate <decision ID> --by researcher --note '<their words>'
```

Both are for decisions alone, and for what the researcher said themselves: `--by` takes `researcher` and nothing else, and `--note` has their words as they said them.

| The researcher says | Command | What it does |
| --- | --- | --- |
| Not like this | `send-back`, only while the decision is at “To decide” | Their words become a comment: `Version <N> was not approved (Researcher): <their words>`. “SoloLab data” keeps that version as `sent_back`. The step and “Decision status”, “PROPOSED”, stay as they are, and what the decision froze stays on hold. The Feishu task is ticked |
| We do not do this | `deprecate`, the decision is at “To decide” | Their words go into “Decision text”, and “Decision status” turns to “DEPRECATED”. Then “Decide” is confirmed and the decision archived. What it froze is free, and the Feishu task is ticked. The decisions in its `supersedes` stay as they are |
| That no longer counts | `deprecate`, the decision is at “To carry out” or archived | “Decision status” turns to “DEPRECATED”, and their words become a comment: `No longer counts (Researcher): <their words>`. The step and “Decision text” stay. What it approved is withdrawn, as with `overturn` |

- After `send-back` the author changes the two files and runs `docs.py revise`. The line of the output that begins with "Put into the receipt: …" has the command. With the next version the decision waits for the researcher again.
- When the researcher approves the same version after all, confirm “Decide” as always. `sent_back` goes with it.
- `ledger.py settled` does not list a decision that is “DEPRECATED”.
- When a decision that was still to be carried out no longer counts, the output says whom to tell to stop, and gives the command to archive it.
- A decision that had taken the place of old ones and no longer counts does not bring them back: they stay “SUPERSEDED”, and the output names them. For one of them to count again, its author writes another decision.
- Either command, run again with the same words, only makes up what is missing.

### overturn: the researcher takes back what they decided

```bash
python3.12 -I .claude/solo-lab/bin/workitem.py overturn <decision ID> --by researcher --note '<their words>'
python3.12 -I .claude/solo-lab/bin/workitem.py overturn <general task ID> --by researcher --note '<their words>'
```

1. What the decision approved is marked as taken back in “SoloLab data” of its project task, with a comment there: `No longer approved (Researcher, <date>, decision #<ID>): <their words>`. From then on `confirm`, `forward` and `archive` of the task stop at the step that needs the approval and at every step after it. The steps before it may be done again.
2. The decision goes back to “To decide”, “PROPOSED”: what it froze is on hold again, and its Feishu task opens. From here on it is as after `rollback <ID> --to started`, which withdraws the approval in the same way.

- The approval counts again once the researcher approves it anew: confirm “Decide” of this decision with their words, or of another one with the same `signs`.
- With the ID of a general task it takes back what they approved by finishing “Write spec” on the web page. The task stays at its step. A click that no command has recorded yet is recorded first.
- A decision that another one took the place of is not taken back: the researcher takes back the one that counts, and the old one counts again. What the old one had approved is approved again with `confirm <old ID> --by researcher --note '<their words>'`.
- When the project task was deleted or terminated on the web page, nothing is written to it.
- A decision that is archived does not go back. What it approved is withdrawn all the same, its “Decision status” turns to “DEPRECATED”, and what it froze is on hold again: every session is told each turn. For another answer its author writes another decision and names this one in `supersedes`. The hold ends when the researcher approves the same on the task, or when that decision is decided. Once it is decided, this one is “SUPERSEDED”.
- `deprecate` of a decision that is decided withdraws what it approved in the same way. So does a decision that takes its place and does not approve the same.
- Overturn the decision that took the place of another, and that one is again what it was before: “ACCEPTED”, or “DEPRECATED”.
- Run again, it makes up what is missing.

### rollback: go back to a step that is done

```bash
python3.12 -I .claude/solo-lab/bin/workitem.py rollback <work item ID> --to <step> --reason '<why>' --by <session> [--type <type slot>]
python3.12 -I .claude/solo-lab/bin/workitem.py rollback <project task ID> --to <step> --reason '<why>' --by <session> --keep '<step>, <step>'
```

| Argument | What it is for |
| --- | --- |
| `--to <step>` | Which finished step to go back to: for the first step the node ID `started`, for any other the name of the step or its node ID. When it is wrong, the script writes nothing and lists the steps of this work item |
| `--reason '<why>'` | Required; it goes into the record of operations |
| `--by <session>` | The session that asks to go back; `researcher` for what the researcher told you to do |
| `--keep '<step>, <step>'` | A project task only: the steps right after the one gone back to that are not done again, because what came out of them still stands. Without it all of them are done again |

Who can ask:

| Case | What is checked |
| --- | --- |
| Any item whose flow still runs, a project task as well | `--by` has to be the one that accepts the step it is at. No decision is needed |
| Only the archive is left | `--by` has to be the one that accepts the step it goes back to |
| It is archived already | Only `--by researcher` |

A delivery that goes back to “Do the work” leaves its `--reason` in “Activity log” of the request package as well: `[<tag>] Delivery doc, version <N> (<date>, returned by <session>): <why>`. An entry that did not go in stops nothing: the output has a line that begins with “Reminder:”, with the entry and the command that puts it there.

When a cross-team request is rolled back while it is still at “To pick up” (the team it went to does not take it on), the output has the 【Notice】 that this team sends to the one that raised it, with the reason. For a request that the entry raised, it goes to the router; when the entry was to take it on, what is printed is the 【Notice】 that the router sends to the one that raised it. Put it into the receipt.

After it went back:

- The step it went back to is in progress, and the steps after it are back to “not started”.
- Of a request or a decision, the required fields of every step from the one gone back to up to the one it was at are cleared; each old value is printed in the output and stays in the record of operations. Fields that the new-item page requires are not cleared.
- A project task does again only what `--keep` does not name. Counted from the step gone back to, “Sign off” is passed over, then come the steps of `--keep`, and the first other one is where the steps are done again from. The required fields of that step and of those after it, up to where the task was, are cleared, and the old values are printed. The step gone back to keeps its values, and so do the steps of `--keep` and “Sign-off decision”. Whoever accepts the step gone back to changes what is to change; what is frozen changes only at step 3. “Next tasks” keeps the tasks in it; a `None` there is cleared when the step that asks for “Conclusion doc” is done again.
- How far it went, and why, stands in `rollback` in the “SoloLab data” of the task (`to`, `keep`, `why`), and in a comment: `Rolled back to “<step>” (<session>). Why go back: <why>. Steps kept: <steps, or None>. Done again from “<step>” on`. The line of the output that begins with "The state is “…” now. " says how to go on: `forward` when there is something to pass over, otherwise `confirm` as always.
- The steps that were cleared have to be done again before they can be confirmed again. Afterwards, look at it once with `get <ID>`: a field that was printed as “cleared” should not be in the output any more. When one still is, put it into the list of exceptions and report it to the router.
- Of a general task the output has a 【Notice】 for the coordinator of the step it went back to: who had it rolled back, from which step, why, and the links of what there is to read. When a review found something, its coordinator first puts the review doc up with `docs.py attach <ID> code_review <file>`, and the reason has its link. When the one-pager leaves out the step it went back to, the output has the command that goes past it again.
- After the work is done again, these fields have only the values of the new round, “Run IDs” for example. The values of the round before are not filled in again; when you need them, copy them from the output of the roll-back or from the record of operations.
- A decision goes back to “To decide”: its “Decision status” goes back to “PROPOSED”, what the receipt has on how it was decided is cleared, and the time of the roll-back is recorded (`rolled_back_at`). One that came through the decision queue goes into the local decision state again, the actions it froze are on hold again, and its Feishu task is opened again (when there was none, one is made now, as for one that was decided by its registration). From then on it waits for the researcher to decide. Who carries it out does not go back when `--executor` changed it at the confirmation; once its sender writes the next version, that version counts.
- A roll-back of a decision that stopped halfway goes on with the commands it prints last, the same `rollback` among them: the decision is back at “To decide” already and waits for the researcher, and the run makes up the rest. It works however often the decision was decided and rolled back before. The same goes for a project task. Of a request the same `rollback` would be refused, and the output says so: write what is missing with `update` and `comment`.

The three usual roll-backs:

| Case | Command |
| --- | --- |
| It is not accepted, its sender has it rolled back | `rollback <request ID> --to '<name of the step “Do the work”>' --reason '<which acceptance criterion it does not meet>' --by <session name of the coordinator of the team that sent it>` |
| A cross-team request that the team it went to does not take on | `rollback <request ID> --to started --reason '<why it is not taken on>' --by <session name of the coordinator of that team>`; the state goes back to “Returned” |
| A project task needs another round | `rollback <project task ID> --to '<step>' --reason '<why>' --by <the coordinator that accepts the step it is at> --keep '<steps that still stand>'`, however many steps it goes back |

### General tasks

`SKILL.md` has the requests of a general task and the commands of each, under “General tasks”. What is different from an experiment:

- `confirm` of “Interview” takes `--note` with the words of the researcher, and stops without it. “Refine idea” puts `roster`, `skips` and `code_repo` from the data file into “SoloLab data” before it is confirmed, and stops while one of them is `null`.
- “Write spec” is not confirmed before the researcher has approved the section “What approving this means” of the code spec. When they finish the step on the web page, that is their approval.
- After each confirmation the script goes past the steps in `skips`. The link fields that such a step requires get the link of the one-pager. When the task is at a step that is left out, `confirm <ID>` without `--by` goes on from there.
- “Build”, “Review” and “Ship” are the coordinator's of the teams in `roster`. The maker and the reviewer are never the same team.

### forward: past the steps that still stand

```bash
python3.12 -I .claude/solo-lab/bin/workitem.py forward <project task ID> --by <session> [--type <slot>]
```

`--by` is the session that asks the scribe for it, mostly the one that accepts the step gone back to; `researcher` when they asked for it.

A project task went back, and whoever accepts that step has changed what was to change. The command then:

1. Reads in `rollback`, in “SoloLab data” of the task, how far it went back, and counts as the roll-back did where the steps are done again from. The task has to be at a step before that one.
2. Checks who asks, by the rules of `confirm`: whoever accepts the step the task is at, or the one it went back to. “Interview” of a general task is not passed over: the researcher agrees again, `confirm` with `--note` takes what they said, and then `forward` runs again. On “Refine idea” it looks at `roster`, `skips` and `code_repo` as `confirm` does, and puts them into “SoloLab data”. It holds “Code spec” against what the researcher approved, as `confirm` does, once before the first step: a document they have not approved stops it when it would confirm a step after the one at which they approve it.
3. Confirms the steps one after the other and stops before the one that is done again, which is in progress then. What a step holds is its output, nothing is handed in again. A step that lacks a required field stops it there, the steps before it confirmed. That step is in progress now: whoever accepts it fills it in with `update`, then the same command goes on from there.
4. At “Sign off” it holds what the researcher signed against what the task has now, as `confirm` does. When nothing changed, the signature stands and the step is confirmed. When something did, the fast-forward stops there and prints it. The researcher approves what the task has now with the `confirm` in the message, in their words, or by a new decision with `"signs": ["sign_off"]`; then run the same `forward` again.
5. At the step that asks for “Conclusion” it holds the same four, and the text of the two documents, against what was signed.
6. Leaves a comment on each step: `“<step>” fast-forwarded: its output from before stands`, and for the step they signed at `“Sign off” fast-forwarded: what was signed in decision #<ID> has not changed`. One that stopped halfway is run again as it is: a comment that is there is not left twice, and at the step that is done again only the last lines are printed once more.

When it worked, each step prints "Fast-forward: #… “…” is done.", and at the end "Fast-forward: #… is at the end point “…”, state “…”; from this step on the work is done again.", then who accepts the step at the end point and the 【Notice】 for that coordinator, to be sent by the rules of `confirm`. In a preview each step prints "Preview: this would confirm #… “…” (…).", and the last line is "Preview: the fast-forward would stop at its end point “…”.".

### archive: archive it

```bash
python3.12 -I .claude/solo-lab/bin/workitem.py archive <work item ID>
```

1. The work item has to be at its last step. One that is “Archived” already is left as it is. A decision that was terminated on the web page needs no archive: it is taken out of the pending decisions here, and that is all. Of a project task it holds “Code spec” against what the researcher approved, as `confirm` does.
2. Of a project task it prints which requests and decisions under it are not closed, a line each with the ID, the type and the state. That stops nothing. Then it moves the main document under “Archived tasks”, and every document in the nodes of the task goes along. The nodes themselves are moved, so every link stays. What goes up for the task after that still goes into its nodes.
3. A request, a delivery doc and a decision stay in the nodes of their project task: nothing of theirs is moved.
4. It confirms the last step and reads back that the state is “Archived”.
5. The session that answers for the work item in `owners` of `.claude/state/pool.json` is taken out, so `pool.py show` lists the item under it no more.

When the documents moved and the step failed, put right what stopped it and run the same command again: it sees where they are and only confirms the step.

Once a decision is archived or terminated it keeps no action on hold any more. One that goes back to “To decide” (`overturn <ID>`, or `rollback <ID> --to started`) is written into the pending decisions again, puts them on hold again, and waits for the researcher to decide.

### update: change a field

```bash
python3.12 -I .claude/solo-lab/bin/workitem.py update <work item ID> --set <field>=<value> [--type <type slot>]
python3.12 -I .claude/solo-lab/bin/workitem.py update <work item ID> --set <field>=@<local file> --by <session> --note '<note>'
python3.12 -I .claude/solo-lab/bin/workitem.py update <work item ID> --data [--type <type slot>]
python3.12 -I .claude/solo-lab/bin/workitem.py update <general task ID> --data --by <session> --note '<why>'
```

| Argument | What it is for |
| --- | --- |
| `--by <session>` | For replacing the output of a step that is confirmed already: the session that asks the scribe to put this version in; `researcher` for what the researcher told you to do |
| `--note '<note>'` | Goes with `--by`: what this version changes, recorded as a comment on the work item |
| `--data` | In place of `--set`: writes “SoloLab data” whole, as the registration receipt has it, and the fields that say the same for people. With `--by` and `--note` also who does each step of a general task and which steps are skipped |

- **`--data`** has two uses. It puts a next version into the work item: `docs.py revise` prints the command. And it writes back what somebody changed in “SoloLab data” on the web and did not mean. With the field go the name of the work item, “From”, and “To” of a cross-team request, each only when it holds something else. It prints every value that changes, as it was and as it is then. So what `--set` gave one of these fields does not last: change it in the `.json`, with the next version. When what Feishu says is what counts, do not run it: `docs.py pull <ID>` takes that into the receipt.
- **`--data --by <session> --note '<why>'`** changes who does each step of a general task, which steps are skipped and the code repository, once “Refine idea” is confirmed. The coordinator who opened the task changes `roster`, `skips` or `code_repo` in the `.json` of the one-pager, writes the next version with `docs.py revise`, which prints this command, and asks the scribe for it. It takes the three from that version, held to the same as on “Refine idea”. `--by` is that coordinator; for what the researcher asked, `researcher`. A comment says what each line was, what it is and why. It is also the way to put them in when the researcher confirmed “Refine idea” on the web page. When the task is at a step that is skipped from then on, the output has the `confirm` that takes it past that step. When the step in progress goes to another team, it has the 【Notice】 for the coordinator of that team. When the command runs again after it stopped halfway and finds the change in, it has that 【Notice】 too, below a line that says when to pass it on. Without `--by`, and in any other command that puts a version in, the three stay as they were, and the next `confirm`, `forward` or `archive` stops when `roster` or `skips` differ. Before “Write spec” goes into `skips`, ask the researcher: the script does not stop it.
- “SoloLab data” takes no `--set`, here or with `register` and `confirm`: a value of the author's changes with the next version.
- “Decision status” takes none either. `register` writes “PROPOSED”, the confirmation of “Decide” writes “ACCEPTED”, and a `rollback` to it “PROPOSED” again. A decision that takes the place of old ones turns them to “SUPERSEDED”, and `deprecate` writes “DEPRECATED”.
- “Source task” of a request or a decision takes none, here or with `register` and `confirm`: the document is in the nodes of that task. What to do about a wrong one stands under `revise`. “Source task” of a project task is the one it goes on from, and `update --set` changes it. “Next tasks” of the two tasks it changes between does not follow: write each with `update --set next_tasks=…`.
- “Next tasks” takes `--set` at any time, also once the step that asks for “Conclusion doc” is confirmed, and without `--by`. What you give replaces all of it.
- It does not touch the steps. The required fields of the step in progress and of steps not reached yet, and fields that no step requires, take only `--set` as before, and who asks is not checked.
- **Put in a new version.** When the field is a required one of a step that is confirmed already and the value is not the one it has now, this puts in a new version of the output of that step: the author puts the new document up with `docs.py attach` as usual, the scribe puts it in with `--by` and `--note`, and the step does not go back. Without `--by` it stops and writes nothing. `--by` takes only two: the author of this document (the session that uploaded it, in the receipt of `attach`), or whoever accepts that step (told in the same way as for `--by` of `confirm`); for what the researcher told you to do, write `researcher`. When the value is no document that `attach` put up (a delivery, a link written by hand, a text), it takes only whoever accepts the step and the researcher. A plan that changes after “Agree on plan” of a same-team request is replaced in this way too.
- Once it is in, a comment is added, `<field> changed to version <N> (<session>): <note>`, where N is the version in the receipt of `attach`. For a value that is no document of `attach` it is `<field> changed to “<value>”`, and for an empty one `<field> cleared`. When several fields are changed at once, they go into one comment.
- When no step requires any of the fields that change (the name or “From”, for example), `--by` and `--note` are not needed, and with them it stops.
- Once a project task is signed, as long as step 3 “Design experiment” is finished, what is frozen (the experiment spec, the eval protocol, the total budget) and “Sign-off decision” itself are neither changed nor cleared: with or without `--by` it stops and writes nothing. The way to change them is to go back: at step 3 they can be changed again; at a step after it they still cannot. The experiment plan, the requirements doc and the like take new versions as above. What the researcher signed them as still goes in: a value somebody changed on the web page goes back this way, with `--by researcher`. The version of the eval set in “SoloLab data”, which comes with the link of “Eval protocol”, is frozen as well.
- When the value is a document that `docs.py attach` put up for this work item, the command then puts the documents of the field in order: the current version where `attach` makes them, its other versions and the working notes given with `--field` under that version. It moves only what is elsewhere, and prints "Put in place: “<field>”. Its current version is under …, its other versions and working notes are under that version. … moved; every link stays the same." The link of a delivery that answers a request, or one written by hand, moves nothing. `confirm` does the same with the link fields it writes.
- When, on putting the documents in their places, it comes to one that is deleted already (an old version that the researcher deleted on the web page, for example), it passes that one over and lists it; that is no failure. When one of them could not be moved, the command stops there. See the output for what is written; once what stopped it is put right, run the command it prints again, and it goes on to move the rest.
- A field that has this value already is not written again, and the same goes for clearing one that is empty; it prints "“…” has this value already, and the field was not written again.", and for a link field it only goes on to put the documents in their places. When there is a comment on this change already, later than the last change of these fields, no other is added. What is compared is the value written in the request: an option by its name, a date by the day. When the command stops halfway, the command it prints leaves out each `--set` whose field had its value before: run that one, so that the comment tells of what changed and of nothing else.

### comment: add a comment

```bash
python3.12 -I .claude/solo-lab/bin/workitem.py comment <work item ID> --text '<text>'
```

When it does not begin with a session tag, the script adds one.

## MQL

```sql
SELECT `work_item_id`, `name`, `work_item_status` FROM `<project_key>`.`<type_key>` WHERE `work_item_status` = 'To decide'
```

- The name of the table is the type_key, or the name the type has now; the system identifier does not go. `ledger.py` uses the type_key that the binding recorded in `.solo-lab/feishu/ids.json`.
- For a field that the space added, the name of the column is the field_key; `ledger.py mql <name of the query>` prints it in this form.
- A view does not show terminated work items by default. MQL does not leave them out by itself: a query has to do so explicitly.
- A condition on time: ``RELATIVE_DATETIME_BETWEEN(`updated_at`, 'past', '7d')`` is the last 7 days.
- “Source task” is one line of text and has the digits of a work item ID; to find what is under a task, use `= '<ID>'`.
- One query returns 50 at most. The answer to the first has a `session_id`; get the next page with `--session-id <session_id>` and `--group-pagination-list '[{"group_id":"1","page_num":2}]'`. `ledger.py query` turns the pages by itself.
- The results are in `data.<group>[].moql_field_list`, and the work item ID is `{key: work_item_id, value: {long_value}}`; an empty result is `data: {}`.
- When you write MQL by hand, pass it in with a quoted heredoc, so that the shell does not interpret the backticks.

## The commands the scripts run

These are the commands that a preview prints. Each meegle command has `--project-key <project_key> --format json` after it, and each lark-cli command `--as user`.

| For | Command | Note |
| --- | --- | --- |
| Make a work item | `meegle workitem create --work-item-type <system identifier of the type> --fields '<JSON>'` | `field_value` is always a string; it has the flow (`template`) and the people in each role (`role_owners`) |
| Change a field | `meegle workitem update --work-item-id <ID> --fields '<JSON>'` | An empty string clears it; to add people to a role use `--role-operate` |
| Read a work item | `meegle workitem get --work-item-id <ID> --fields '["_all"]'` | A field without a value is not there |
| Read the steps | `meegle workflow get-node --work-item-id <ID> --page-num <page>` | 20 steps to a page |
| Ask what a step still lacks | `meegle workflow list-state-required --work-item-id <ID> --state-key <node ID> --mode unfinished` | Lists only the required fields that are not filled in |
| Confirm a step, roll back to one | The node operations of `meegle workflow`, with `--node-id <node ID> --action confirm`, and for a roll-back `--action rollback --rollback-reason <reason>` | The permissions of the project do not let them run directly, only through `workitem.py` |
| Read the record of operations | `meegle workitem list-op-records --work-item-id <ID> --op-record-module field_mod` | 20 to a page |
| Query | `meegle workitem query --mql '<MQL>'` | See the section before this one |
| Comment | `meegle comment add --work-item-id <ID> --content '<text>'` | A run that goes on after one that stopped looks first whether that one left the comment: `meegle comment list --work-item-id <ID> --page-num <page>`, 20 to a page |
| Make a document (`docs.py upload`, `attach`, `page`) | `lark-cli docs +create --parent-token <node> --title '<title>' --doc-format markdown --content -` | The text goes through standard input. What comes back is a docx link; `lark-cli wiki +node-get --node-token <document_id>` turns it into a `/wiki/` link |
| The draft changed after the upload; a new version of a working note or a quick decision; a revision (written block by block) | First read: `lark-cli docs +fetch --doc <link> --detail with-ids` and `lark-cli docs +fetch --doc <link> --doc-format markdown`; then write the blocks that changed: `lark-cli docs +update --doc <link> --command block_replace --start-block-id <block> --end-block-id <block> --doc-format markdown --content -`, `--command block_insert_after --block-id <block> …`, `--command block_delete --start-block-id <block> --end-block-id <block>` | A preview prints only the commands that write. Only when the blocks do not match and `--replace` is given, the whole is replaced with `--command overwrite`; a revision then replaces everything before “Status block” with `--command block_replace` |
| Pull (`docs.py pull`) | `lark-cli docs +fetch --doc <link>` and `lark-cli docs +fetch --doc <link> --doc-format markdown`; with an ID also `meegle workitem get` | Feishu is only read. The two files, the copy of the document and the receipt are written |
| Add to the Activity log | `lark-cli docs +update --doc <link> --command append --doc-format markdown --content -` | |
| Replace the status block, write the work item ID back | The status block: `lark-cli docs +fetch --doc <link> --scope outline --detail with-ids` finds its blocks. The line “Work item”: the whole document is read with `--detail with-ids`. Then `lark-cli docs +update --doc <link> --command block_replace --start-block-id <block> --end-block-id <block> --doc-format markdown --content -` | |
| Move a subtree | `lark-cli wiki +move --node-token <node> --target-parent-token <new parent node>` | The node and its link do not change |
| Put the documents of a field in their places | `lark-cli wiki +node-get --node-token <node>` reads where it hangs now, and when that is not its place `lark-cli wiki +move` follows | After `workitem.py update` and `confirm` have written a link field |
| Change the state of a researcher to-do | `meegle workflow list-state-transitions --work-item-id <ID>` finds where it can go, then `meegle workflow transition-state --work-item-id <ID> --transition-id <transition ID>` | Only for types that are state flows |
| Make a Feishu task | `lark-cli task tasks create --data '<JSON>'` | With an idempotency key: run again, it does not make a second one |
| Read a Feishu task, read the completed ones in the list | `lark-cli task tasks get --task-guid <guid>`, `lark-cli task tasklists tasks --tasklist-guid <guid> --completed --page-all` | |
| Mark a Feishu task complete, open it again | `lark-cli task +complete --task-id <guid>`, `lark-cli task +reopen --task-id <guid>` | Only through `todo.py`, `workitem.py`, `docs.py` |
| Change the title and the description of a Feishu task | `lark-cli task tasks patch --task-guid <guid> --data '{"task":{"summary":"<title>","description":"<description>"},"update_fields":["summary","description"]}'` | When a decision has a new version, or the title of a quick decision changes |
| Rename the task list | `lark-cli task tasklists patch --tasklist-guid <guid> --data '{"tasklist":{"name":"<name>"},"update_fields":["name"]}'` | Once, when `ids.json` does not have the name of the list |
| Make a node | First `lark-cli wiki +node-list --space-id <ID> --page-all` looks for a node of the same name, and only when there is none `lark-cli wiki +node-create --space-id <ID> --obj-type docx --node-type origin --title <title>` | For the nodes of the teams and the seven nodes of a project task, both commands also have `--parent-node-token <node above>` |

lark-cli reads `@file` only in the current directory, `/tmp` and `~/files`, so the ledger scripts make no temporary files: all text goes through standard input. Each command waits 120 seconds at most.

## When a command fails

An error begins with "Error: ". The “…” in the tables stand for what changes from case to case.

A `workitem.py` or `docs.py` command that stopped after its first write says how far it came, below the error. Each thing it writes has a line: a field, a step, a comment, a document, a lesson, the place of a document.

| Heading | What stands under it |
| --- | --- |
| Written | what is in Feishu |
| Not certain | what may be in Feishu: no answer came, or it does not read back as it was written |
| Not written | what was still to come |

Put right what stopped it. Then run the commands that stand last, in their order. `docs.py pull` reads Feishu again, and the same command makes up what is missing: nothing is written twice, and no other step is confirmed. There is no pull among them when nothing was written, or when the command is to go over an edit on the web, with `--replace` or as `update <ID> --data`: a pull would bring that edit into the two files, so do not run one of your own. It does not make up the comment on a step that `forward` had confirmed: leave that one first, see `forward`. `confirm` comes with `--node`: on a step that is confirmed already it only makes up the rest, and it takes the same values as before. Where the output says to look on the web page first, look, and run the commands of the case that you find.

### Any command may meet these

| Error | Cause | What to do |
| --- | --- | --- |
| the Feishu project space of this project is not bound yet | No binding was written yet, or not a single type is bound | Send it back to whoever asked, and have the researcher bind the space by the skill `solo-lab:setup`: preview with `space.py feishu --target <project directory> --live`, and add `--apply` once it is checked. The scribe does not run it for them |
| .solo-lab/feishu/ids.json is a binding of an earlier version (…). … | The binding was made for a space of an older version; this one takes only spaces that use flows of steps | The same: make a space from the template by `solo-lab:setup` and bind again |
| .solo-lab/task.json names the Feishu project space “…”, and the one bound is “…”. … | The task file has another space now, and it was not bound again | The same: have the researcher bind again by `solo-lab:setup` |
| … is not bound to a type of the space yet: … | The slot of this type is not bound | Send it back to whoever asked, and have the researcher arrange for it to be bound again; what does not match is dealt with by the skill `solo-lab:space-bind` |
| …: the field … (…) is not bound yet. … | This field of the contract was not found in the space | The same. Put no other field in its place |
| …: the state “…” is not bound yet: … | This state of the contract was not found in the space | The same |
| … has no field “…”: … | The name of the field is wrong, this type does not have it, more than one field has this name, or the field was added after the snapshot was read | Check the table of fields of this type in `.solo-lab/feishu/space.md`; for a name that more than one has, write the field_key; for a field that was added, read the snapshot again with the skill `solo-lab:space-read` |
| … has no option “…”; the options in the space: … | The value is no option of this field | Write one of the options it lists; when the option was added lately, read the snapshot again |
| … takes a date that exists, YYYY-MM-DD: … | The date is not written right, or there is no such day | Change the value |
| … takes a number: … | The value is of the wrong kind; a switch with another value reports "… takes yes or no: …" | Change the value |
| --set is written as field=value: … | The equals sign is missing | Write it as it should be |
| There is no file … (the @file of --set is looked for in the current directory, then in the project directory) | The file of `@file` is in neither of these directories | Correct the path; to write a text that begins with @, use `@@` |
| The file … is not UTF-8 text; … | `@file` has another encoding | Turn it into UTF-8 |
| A registration uploads no document of a step: … | `register --set <link field>=@file` | Register first, then the session that writes it runs `docs.py attach <work item ID> <field> <file>` |
| “…” takes only a document that docs.py attach put up for it on this work item, and … is none. … | `--set`, or somebody on the web page, gave “Eval protocol” or “Code spec” a link that did not come from `docs.py attach` on this work item. Nothing was written; `forward` names the step it stopped at, and the steps before that one are confirmed | Give the requester the `attach` command in the message; fill the field with the link it prints. At `register` there is no ID to attach to yet: register without this `--set` first |
| … went up … times, each time with other values, and the file does not say which one is meant. … | `--set eval_protocol=@<file>` or `--set code_spec=@<file>`, and the file was uploaded with more than one eval set version, spending cap or `--approves` text | Ask the requester which of the links listed is meant, and write that link |
| … is not uploaded yet, or was changed after the upload, and the scribe uploads no documents. … | `--set <link field>=@file` of the scribe does not find a document that was put up | Give the `docs.py attach` command in the output back to whoever asked, and write it once they have put it up |
| … cannot …: claim the session first (pool.py claim); … | What another session cannot run: the error says why, and who is to run it. Either this command is only for certain sessions (the revision of a decision to be decided, the status block, a quick decision, settling a researcher to-do), or this session has no claim | The error says who is to run it: pass the command on to them. The researcher's own session is not under this limit |
| … cannot write work items: only the scribe … does. Send it a 【Registration request】 with this command in it. A document is yours to write: docs.py upload, docs.py revise. | `workitem.py … --apply` was run by a session that is not the scribe | Send the scribe the 【Registration request】, the whole command in it. Upload and revise your documents yourself |
| … cannot write work items: only the scribe … does. Hand the draft, or what is to be done, to the router …, which asks the scribe. A document is yours to write: docs.py upload, docs.py revise. | The same, run by the entry | Give the router the path of the draft or what is to be done; the entry does not write to the scribe |
| A session opened in another directory cannot write work items: only the scribe … does. The researcher runs it in a session opened in this directory, or in a terminal. | The session was not opened in the project's directory; a `cd` into it does not count | Ask the researcher to run it there |
| This session holds no claim (…), and only the scribe … writes work items. Nothing was written. If the session was rewritten or cleared a moment ago, run the command again next turn; otherwise claim first (pool.py claim), or ask the researcher to check pool.py show. | The session has not claimed yet, its claim was released, or it was rewritten or cleared a moment ago and is not back in its claim | Run it again next turn. Still refused: claim first, or ask the researcher to look at `pool.py show` |
| The claims do not show one scribe: … are held (…). Nothing was written, so that two sessions do not write the ledger at once. The researcher checks with pool.py show and releases all but one. | More than one session holds the scribe's claim, so nobody writes, a terminal neither | Ask the researcher to run `pool.py show`, then `pool.py release <session>` for each claim too many |
| The claims do not show one scribe: .claude/state/pool.json cannot be read. Nothing was written, so that two sessions do not write the ledger at once. The researcher looks at that file first; no session edits it. | The claims table is damaged | Tell the researcher, with the error |
| This process runs inside Claude Code without its session ID, so the script cannot tell which session it is, and wrote nothing. Run the command as it is, without clearing CLAUDE_CODE_SESSION_ID. | The command, or the script that ran it, took the session ID away; `docs.py` says the same | Run the command as it is written here |
| Nothing was written: … has been edited on the web since it was last written or pulled. … | The document of `docs.py upload`, `page`, `brief`, `revise` or `attach` no longer reads as the last write or `pull` left it | Bring each place it lists into the draft, then run the same command again with `--replace` |
| Nothing was written. The field … of #… does not agree with the receipt here: … | Somebody changed “SoloLab data” on the web page, or the receipt is gone. The lines say what each key was and what it is | When Feishu counts, `docs.py pull <ID> --apply`; when the receipt counts, the scribe's `workitem.py update <ID> --data --apply`. Then run the command again |
| Nothing was written: … takes no --set, the scripts write it. … | A `--set` names “SoloLab data” or “Decision status” | Take it out. “SoloLab data”: the author changes the value in the `.json` and runs `docs.py revise`. “Decision status”: confirm “Decide” with the words of the researcher, or roll the decision back to it |
| Nothing was written: … takes no --set on a request or a decision. … | A `--set` names “Source task” | Take it out. When the project task is wrong, send the message back to the one who asked: its last sentence says what to do |
| #…: the field … does not read back as it was written; what differs: … | The space has something else than what was just written | It stands under “Not certain”: run the commands that the output ends with |
| …: write less; the field would hold … bytes, … at most, and this is its longest key | What goes into “SoloLab data” is too long | The author writes less into the key it names |
| Nothing was written: the blocks of … do not line up with the content Feishu exports, … | Neither the blocks nor the sections match, and the script wrote nothing | Only when the researcher agrees to lose the edits on the web and the places of the comments, add `--replace` to write over the whole |
| Nothing was …: somebody was editing … on the web while it was read. … | Between the two reads of the document its text changed | Wait, then run the same command again |
| Nothing was written: … was not read back after it was last written, … | No copy was kept after the last write, so an edit on the web cannot be told | Read the document, bring what was edited there into the draft, then run the same command again with `--replace` |
| The command failed (exit code …): … | `docs.py attach`, and the command is `lark-cli docs +fetch`. The version that went up last cannot be read, so there is nothing to hold this one against: it was deleted, or this account has no right to it | Run the same command again with `--replace`: it leaves the comparison out |
| Nothing was written. Who does each step of #…, or which steps are skipped, has been edited on its one-pager, … | Somebody changed these lines of a general task on the web. `confirm`, `forward` and `archive` go by what the scripts wrote, so they stop | Ask the researcher which counts. The coordinator it names runs the `docs.py revise` it prints, with the change in the `.json` when the page counts, with the files as they are when it does not. When the page counts, that coordinator then asks the scribe for the `workitem.py update` it prints. Then run the command again |
| Nothing was written. Who does each step of #…, or which steps are skipped, was changed in its one-pager, and …, by which the scripts go, still has it as it was: … | The coordinator who opened the task wrote a next version of the one-pager with another `roster` or `skips`, and nobody has had the scribe put that in | The coordinator it names asks the scribe for the `workitem.py update` it prints, with one sentence on why. When the change is not to be, that coordinator writes the next version with what it was. Then run the command again |
| Nothing was written. … of #… does not say who does each step nor which steps are skipped: “…” was confirmed on the web page, … | The researcher confirmed “Refine idea” on the web page, which puts no `roster` and no `skips` into “SoloLab data” | The coordinator it names asks the scribe for the `workitem.py update` it prints, with one sentence on why. When that says that the one-pager does not settle them, the coordinator writes the next version first. Then run the command again |
| Nothing was written. With --data, --by and --note change who does each step of a general task and which steps are skipped, once its “…” is confirmed. … | `update <ID> --data` was given `--by` for a task that has not confirmed “Refine idea”, or for another kind of work item | Leave out `--by` and `--note`: the command puts the version in. On “Refine idea” the confirmation takes who does each step from the `.json` of the one-pager |
| Nothing was written. Who does each step of #… is looked up in its one-pager before the task moves on, and … could not be read: … | Feishu did not answer, or answered without the text of the document | Run the command again; twice in a row, write it into the exception list |
| Nothing was written. The one-pager of #…, …, was not read back after it was last written, … | Nothing here says how these lines read after the last write, so an edit cannot be told | The coordinator it names reads the page and runs the `docs.py revise` it prints. Then run the command again |
| A work item ID is a number, such as 2003 or #2003: … | `--task` or the sign-off decision is no ID of a work item | Write the number |
| The type of #… cannot be read; name it with --type | An offline preview, or the type of the work item is not bound | Add `--type <type slot>` |
| The work item … cannot be read: the output has no work_item_attribute: … | What meegle returned has no work item in it | Check the ID and the space; report the output to the researcher |
| The nodes of #… cannot be read: its type has no flow of nodes, or the work item is not in this space | This work item has no steps | Check whether the ID is of this space |
| “Main doc” of the work item … is empty | The work item has no link of a main document: it was not registered by the three steps, or the link was cleared | Send it back to whoever asked to have it confirmed |
| Another write holds the ledger (…), and … seconds were not enough for it to end. … | Another command with `--apply` is still writing | Wait until it has finished writing and try again; do not delete the lock file |
| A write took longer than 120 seconds: … … | The write command did not return within 120 seconds | It is listed under “Not certain”: go by the commands printed at the end of the output |
| The command took longer than 120 seconds: … | The read command did not return within 120 seconds | Try once more; when that does not help, report it to the researcher |
| … does not run (…); first install it and sign in, … | meegle or lark-cli is not installed properly | Ask the researcher to go through the pre-flight check by `solo-lab:setup` |
| The command failed (exit code …): … | meegle or lark-cli returned an error, and its text follows | Read that text before you act on it. When a login has expired or a permission is missing, ask the researcher. After two failures in a row, stop, and put the command, the text and the logid into the list of exceptions |
| The output of workitem query is not understood, so nothing tells whether there are results: … | What came back has the wrong shape, such as the error text of an expired login; when it was turning pages, "page … (… read before it): " stands in front | Get the MQL with `mql <name of the query>`, run it once by hand to see the output, then report it to the researcher; do not take it for no results |
| The output of meegle user me has no user_key: … | The login or the version of meegle has changed | Look at the output of `meegle user me --format json` and report it to the researcher |

### Uploads, registrations and answers

| Error | Cause | What to do |
| --- | --- | --- |
| Nothing was written: there is no …. A draft is two files, ….md, the text of the document, and ….json beside it, what the scripts need. … | One of the two is not there, or both | Write what is missing: the `.json` with the keys of its kind ([The data file](#the-data-file)). For a work item that is registered, `docs.py pull <ID> --apply` writes both files again |
| Nothing was written: … is the data file of a draft, and the command takes the text beside it. … | The command was given the `.json` | Give the `.md` |
| Nothing was written. Put this right in the two files, … and …, and run the same command again: … | A key of the `.json` is missing, wrong, or does not fit another one; or the text is empty, or begins with a list or a table | The author puts right what each line names. The scribe does not write in a draft |
| … cannot be read: … | The `.json` is no JSON; the message has the line and the column. Or a document cannot be read | Put the `.json` right. A document: run the command again |
| Nothing was written. version: take it out of …; the script counts the versions | A new draft has a `version` | Take it out |
| Nothing was written. from: write …-coordinator; only its coordinator hands a request out within a team | A request within a team comes from a task session | Its coordinator sends it |
| Nothing was written. from: write the name of a coordinator, who opens a task of the flow general: … | A one-pager comes from a task session, the router or the scribe | A coordinator opens it: Product-coordinator as a rule, Comms-coordinator for a weekly report and other material for readers outside. Its first two steps are that coordinator's |
| Nothing was written. cites names what is not settled, or not in the range cites_from gives: … | An ID in `cites` is no settled decision or concluded project task of that range | Pick again: `ledger.py settled <range> --cards <IDs> --into <draft>.json` writes both keys |
| Nothing was written: a quick decision is no work item and is not registered. … | `upload` or `register` was given a quick decision | Its author runs `docs.py brief <draft>` |
| Nothing was written: there is no registration receipt of #… in this project, so nothing here has its … to keep what was decided. … | The request in `answers` has no receipt here: the ID is wrong, or the receipt is gone | Check the ID, then `docs.py pull <request ID> --apply`, and run it again |
| Nothing was uploaded: … says this is work item #…. … | The `.json` has `work_item`: the draft is registered, or is a copy of one that is | `docs.py revise` for the next version. For a new work item, take `work_item` and `version` out |
| Nothing was uploaded: neither file changed since version …, which #… has already: … | A delivery that was taken is uploaded again as it was | Nothing is left to do. To hand it in again, change it first |
| Nothing was uploaded: … is the document of version …, and this is version …. … | `--doc` names the document of an earlier delivery | Give the link of the one made for this version, or `--doc new` when there is none |
| The opening of … could not be read back: … | The document is there, but nothing says how its lines at the top read. A draft is not registered without that | Run the upload again. When it says the same, write what is unusual in the text another way and add `--replace` |
| Nothing was registered: the document and the data of a draft come from the receipt of its upload, … | The author did not upload the draft, or the upload did not come to its end | Send the one who asked the `docs.py upload` command in the message. When it has a second one, with `--doc`, that is the one for a document that is in Feishu already. Register it after that |
| Nothing was registered: … or the data file beside it has changed since the upload, and the document has what was uploaded. … | The author changed a file after the upload | The same. The link of the document stays |
| Nothing was registered: … or the data file beside it has changed since the upload and does not pass its check any more, … | The same, and the files are not right now | Send the lines and the command to the author |
| Nothing was registered: the lines at the top of … have been edited on the web since the upload, … | Somebody changed on the web what the work item is made from | Send the places and the command to the author. Register it after that |
| Nothing was registered: the document … could not be read: … | Feishu did not answer, or answered without the text of the document | Run the command again; twice in a row, write it into the exception list |
| Nothing was registered: “…” takes no --set here, it comes from the data file. … | `--set` names “Source task” | Take it out. When it is to be written, the author puts `source_task` into the `.json` and uploads the draft again |
| Nothing was registered. supersedes: #… is …, and the key names only decisions that are decided. … | `supersedes` has a decision that waits, or no decision | Its author takes the ID out and uploads the draft again. A decision that waits is changed by its own author |
| Nothing was registered: the space asks for these fields when a … is made, and the draft has nothing for them: … | A field on the space's page for new items stays empty | Each line says how: the author writes the key into the `.json`, or register it with `--set <field>=<value>` |
| The acceptor of the step “…” is …, and … cannot ask the scribe to …; send it back to the one that asked: … | “Agree on plan”: the first step of a same-team request is confirmed by the coordinator that sent it: the task session that takes it on hands in the plan and does not confirm it itself | Send it back to whoever asked; once the plan is in, the coordinator asks, with the required field `plan_link=@<plan file>` |
| A … has these flows: …; … | The space has no flow of the name that `flow` stands for, or had none when it was last read | Ask the researcher. When the flow is there by now, read the space again with the skill `solo-lab:space-read` |
| .solo-lab/feishu/space.json has no flow of a …; … | The snapshot does not have this type | Ask the researcher to bind again |
| ids.json has no knowledge base node …; first run ensure-node … | The node “Project tasks”, which the document of a project task goes under, is not there yet | Ask the scribe to run `docs.py ensure-node project_task --apply` |
| Nothing was written. … goes under “…” of project task #…, and no registration receipt in this project has a link of that. … | The receipt of that task is gone, or lacks that node. Where the message begins with `source_task`, the ID may also be that of no project task registered in this project. `attach` and `page` stop here too, and so do `update` and `confirm` when they fill a field with a document of `attach` | Check the ID: `ledger.py get <ID>` says what it is. When it is right, run `docs.py pull <ID> --apply`: it puts the receipt together again, and names a node that is not there. Then run the command again |
| Nothing was written. source_task: #… is a …, no project task. The project task it belongs to is #…: … | `source_task` has the ID of a request or a decision | Write the project task the message names there, and the other ID in `raised_by` when the document comes out of it |
| Nothing was uploaded. …: … went up …. Write … there again, or save both files under another name and upload those: … | `source_task` or `kind` was changed after the upload | Put the first value back and upload again. When the new one is right, save both files under another name and upload those. For a quick decision, the message also has the command that ends the first one: run it with what the researcher says |
| … is an answer and makes no new work item; use reply | `register` was given a delivery | The one that took it on runs `docs.py upload` first, and the scribe uses `reply` |
| A … is registered with register | `reply` was given a request or a decision | Use `register` |
| Nothing was written: the registration of … as #… has not come to its end. … | `upload` or `revise` was given a draft whose registration stopped halfway | Send the scribe the command in the message; the entry hands it to the router. Change the files after that, as the next version |
| This draft is registered already as #… (receipt …); do not register it again. … | This file was registered before, and was given to `register` or `upload` again | Tell whoever asked the work item ID in the receipt; when the content changed, the author uses `docs.py revise` |
| The last run made the work item #… and did not come to its end (it stopped at …). … | A registration failed halfway | Put right what stopped it, then run `register <draft> --resume` |
| There is no registration receipt of this draft: leave --resume out | This draft was never registered | Leave `--resume` out |
| register --existing is gone: … | `register --existing` of 1.0.9 and before was used | Ask the author to run `docs.py revise <work item ID> <revised draft> --note '<what changed>'`, as it says |
| The work item #… of the receipt cannot be read any more (…). … | The work item may have been deleted | Ask the researcher to confirm that. When it was deleted, delete the receipt it names and register again |
| … No answer says whether the document was made. Look under … on the web page, … | `docs.py attach` got no answer, or one without a link, when it made the document: it may be there | The author looks there, then runs the same command again: with `--doc <its link>` when it is there, with `--doc new` when it is not |
| … It is not certain whether … the document … | `upload`, `attach`, `page` or `brief` of `docs.py` timed out while it made a document, or what came back has no link: the document may have been made | The author looks under the node or the main document that it names: when it was made, run it again with `--doc <document link>`; when it is certain that it was not, with `--doc new` |
| --doc takes the /wiki/ or /docx/ link of a document, or new: … | The value of `--doc` is no link of a document | Change it to a link; for `upload` it can be `new` |
| The document is made (…), but its knowledge base node was not found yet | The document was made, but turning its link into the `/wiki/` link did not work | The author runs the same `upload` again |
| …: it was made, but the output has no work item ID: …; look on the web, and do not run this again | What came back when the work item was made has no ID that can be read | Ask the researcher to check on the web page; do not run it again |
| Nothing was written: the document of a delivery comes from the receipt of its upload, … | The session that delivers did not upload the draft, or the upload did not come to its end | Send its author the `docs.py upload` command in the message, the one with `--doc` when the document is in Feishu already. Then run `reply` again |
| Nothing was written: … or the data file beside it has changed since version … went up. … | The author changed the delivery after the upload | The same: the upload makes the next version |
| Nothing was written: … or the data file beside it has changed since the upload and does not pass its check any more, … | The same, and the files are not right now | Send the lines and the command to the author |
| Nothing was written: … (version …) is in #… already | This version is in “Delivery doc” already | Nothing is left to do |
| Nothing was written: #… has version … already, and … is version …. … | The draft went up before the version that is in the field, and nobody took it | Leave it: `reply` puts no earlier version over a later one |
| #… is “…” already: a closed work item takes no … any more | The request is accepted or archived already | It is not taken; to change something more, ask the sender for another request |
| The type of #… is not known here (type_key …); … | The work item ID is wrong, or its type is not bound | Check the ID |
| A delivery answers a same-team request or a cross-team request, and #… is a … | `answers` names no request | The author puts it right and uploads the delivery again |
| The main document of #… is not in the knowledge base, so there is nowhere to hang the answer | The main document of this request is not in the knowledge base | Send it back to whoever asked |
| … The document was …made, and … | The `upload` of a delivery failed halfway: when the document was made it names the receipt, when it was not it says "The document was not made, and nothing was written in Feishu; …" | Put right what stopped it, then run the same command again |

### Revisions, the ID in the document, and pulling

| Error | Cause | What to do |
| --- | --- | --- |
| Nothing was written. The two files are not the next version of #…; for another matter, write a new draft and upload it: … | Each line names a key. `work_item`: the files of another work item. `version`: they go on from an earlier version. `kind`, `flow`, `source_task`, or `from` and `to`: something that stays as it was registered | Put the key back. For `version`, take the files the message names, which have the version the work item is at, and make your change in them. When the registered `source_task` is the wrong one, do what its line says |
| Nothing was written: … is the copy that every pull writes over. … | `revise` of a standing document was given `.solo-lab/standing/<key>.md` itself | Save your draft under another name, with the first line of the copy, and run the command with that |
| Nothing was written: the first line of the draft does not say which version of “…” it was made from. … | The first line of the copy is not at the top of the draft, or it is that of another page | Pull the page, and bring your change into a new draft made from the copy |
| Nothing was written: “…” has changed since the draft was made from it (…). … | Somebody wrote on the page after your pull | The same: pull again, and bring your change into the new copy |
| Nothing was written: the draft has no text | The draft of a standing document has only its first line | Write the whole page into it: what the draft leaves out is taken off the page |
| Nothing was written. There is no “…” yet: the scribe has not made the page | The page is not in the knowledge space | Tell the entry, who has the scribe make it. Keep the draft until then |
| Nothing was written: there is no registration receipt of #… in this project, … | The ID is wrong, the receipt is gone, or another project registered it | Check the ID, then `docs.py pull <ID> --apply`. What another project registered is revised there |
| Nothing was written: a delivery is no main document. … | `revise` was given a delivery | Change its files and `docs.py upload` them again |
| Nothing was written: the line "…" is not in the opening of … any more, … | Somebody changed the line “Work item” on the web before `relink` | Put it back there as the message has it, then run `relink` again |
| Nothing was written: nothing here says how the opening of … reads, … | The receipt of the upload is gone, or the last version was not read back | Look at the document. When the line “Work item” has the ID, nothing is left to do; when not, run the command it prints: `docs.py revise`, or first `docs.py pull` when the registration receipt is gone too |
| Nothing was written: no receipt here has the … of #…. … | `update <ID> --data` finds nothing to write, or `confirm` on “Refine idea” of a general task no roster | `docs.py pull <ID> --apply` makes the receipt from Feishu |
| Nothing was written: … does not read as the last upload left it, or that could not be read back. … | The researcher's answer is to go into a quick decision that was edited on the web | Its author brings the edits into the two files and runs `docs.py brief <draft> --replace --apply`. Then write the answer |
| Nothing was pulled: this is the main document of #…. Pull it by its ID: … | `pull` was given the draft or the link of a registered work item | Run it with the ID |
| Nothing was pulled: the .json has to take … from the work item, and … | Somebody changed “SoloLab data” on the web page, and the two files have changes of their own that do not pass their check. Or nothing tells whether the document has more than they do: the message gives the reason | When they do not pass, their author puts right what each line names, or takes the two files away to have what Feishu says. Otherwise wait until the reason is gone, or put it right. Then pull again |
| Nothing was pulled: a delivery is not pulled. … | `pull` was given the draft or the document of a delivery | Write the two files from what the message names: the receipt has the values, the document the text |
| Nothing was pulled: … is decided and does not go up again. … | The researcher has decided the quick decision | What was edited after that goes into the decision package it is promoted to |
| Nothing was pulled: #… has no registration receipt here, and its field … cannot be read: … | The receipt is gone, and “SoloLab data” was broken or emptied on the web page | Put the field right on the web page; the operation records of the work item have what it was. Then pull again |
| Nothing was pulled: the scripts did not register #…. … | Somebody made the work item on the web page | For the scripts to keep it, write a draft and have it registered. The researcher ends this one on the web page |

### Confirming, going back and archiving

| Error | Cause | What to do |
| --- | --- | --- |
| The acceptor of the step “…” is …: add --by <name of the session that asks>; … | `--by` is missing | Give the name of the session that asks |
| The acceptor of the step “…” is …, and … cannot ask the scribe to …; send it back to the one that asked: … | The session that asks is not the one that accepts it | Send it back to whoever asked, for the one that accepts it to ask. When the entry accepts it and the router asked, the output says that the router asks for it in the place of the entry: change the registration request to “by <session name of the entry>” |
| Nothing was written. “…” of #… goes by what … said, and that did not come with the request: … | `confirm` without `--note`, or with an empty one, on “Interview” of a general task or on “Accept delivery” of a request; or `forward` from “Interview” | Ask the one who sent the request: for the researcher's words on “Interview”, for the sender's on “Accept delivery”. Then run the command in the message, with the words in `--note` |
| Nothing was written. Version … of “…” of #… came after version …, and nothing here says what the sender had against version …. … | `confirm` on “Agree on plan”, when the plan was changed and the version before has no opinion of the coordinator | Send the message to the coordinator that sent the request. They run the `docs.py append` in it, then the same command goes through |
| Nothing was written. What you think of version … of “…” is to stand in …: … | `docs.py append` by the coordinator that sent the request, while its plan waits, with an empty file or with the placeholder | Write the opinion into the file |
| Nothing was written. The one-pager of #… does not settle who does each step, which steps are skipped and the code repository: … | `confirm` or `forward` on “Refine idea” of a general task, or `update <ID> --data --by` after it. Each line names a key of the `.json` that is missing or does not hold: the same team as maker and reviewer, a step skipped without a reason, a team that is not enabled in this project | Send the lines back to the coordinator it names, who changes the `.json` and runs the `docs.py revise` it prints. Then run the command again |
| The acceptor of the node “…” (…) is not in the contract, … | The role of this step is not bound to the contract, or the step has more than one role | Run `python3.12 -I .claude/solo-lab/bin/space.py check --target .` to see the problems, and report them to the researcher |
| Fill in first: … (with --set <field>=<value>) | The required fields of this step are not complete | Get the values of these fields from whoever sent the request, and give them with `--set` |
| The space asks for something else too (…), which the command line cannot fill in: … | What the step wants is no field | Ask the researcher to look at this step on the web page |
| “…” is the last step, and confirm does not take it: run … | `confirm` on the last step | Run `archive <ID>` |
| #… has no node in progress: … | The work item is archived or terminated | Look at the state with `get` and tell whoever asked |
| #… has … nodes in progress at the same time (…): … | The flow has parallel steps | Add `--node <step>` |
| The flow of #… has no node “…”; there are: … | This flow does not have the step given with `--node` or `--to` | Write the name or the node ID of one of the steps it lists |
| Of #…, “…” is …; it is at “…” now | The step given with `--node` is not reached yet | Confirm the step it is at now |
| Nothing was written. With decision #… the researcher approves what documents of #… say, and that cannot be recorded: … | `confirm` of a decision with `signs`. A line for each thing that is in the way: a document that was never attached, that Feishu does not give, or that lacks the section “What approving this means”; a value the task does not have; a `source_task` that is no project task or was terminated on the web page | A document: its author puts it up with `docs.py attach`. The total budget: fill the field of the task with `update`. The version of the eval set: its author puts the eval protocol up again, with `--eval-set-version`. Then confirm again with the same words. "…: write less; the field would hold … bytes, …": the approval does not fit into “SoloLab data”. Do not shorten what the researcher said; ask the author of the code spec to put it up again with a shorter `--approves`, and the researcher to approve that. No project task to record it on: tell the researcher, the decision cannot be approved as it is |
| Nothing was written. What the researcher approved of #… is not what the task has now. … | `confirm`, `forward` or `archive` of a project task. Somebody changed the section “What approving this means” on the web page, the field “Code spec” has another version than the one they approved, or the total budget of an experiment is another one. The lines say what each place was and what it is | Ask the researcher which counts. What they approved: put the lines back on the web page, or the version they approved back into the field with `update <ID> --set code_spec=<link>`, in a general task with `--by <its author> --note '<why>'` as well; the total budget goes back into its field, on the web page once the task is signed. What the task has now: they read it, and the `confirm` in the message takes their words. It records the version that went up last, so that one has to be in the field. Then run the command again |
| Nothing was written. What the researcher approved of #… is looked up in its “…” before the task moves on, and … could not be read: … | Feishu did not answer, or the document was deleted | Run the command again. A document that was deleted: its author puts it up again with `docs.py attach … --replace`, and `update` puts the new link into the field |
| Nothing was written. “…” of #… has …, and nothing on the task says that the researcher approved it. … | `confirm` of “Write spec” in a general task; `confirm`, `forward` or `archive` of another project task that is past the step it names, or would be | Send it to the author of the code spec, who writes the decision. When the researcher has approved it in a decision with `signs` already, on the web page or in a run that stopped before it came to the task, run `confirm <decision ID> --by researcher` once more. A task that writes no new code has no code spec: `update <ID> --set code_spec=` empties the field |
| Nothing was written: #… asks for an approval, and what the researcher said goes in with --set decided_text='<their words>'. … | The first confirmation of a decision with `signs` had a `--note` | Leave it out. The words of the researcher go into `decided_text`; another remark becomes a comment, with `comment` |
| #…: “…” is confirmed already, with something else in …. … | `confirm` on a step that is confirmed, with another value, option or executor than it was confirmed with | Nothing was written. To finish a run that stopped, give the values of that run. A new value goes in with `update --by --note`; what the researcher says now of an approval, with `--note` alone; another executor, after a `rollback` to “Decide” |
| Nothing was written. What the researcher signed of #… is not what the task has now. … | `confirm` of a formal experiment at “Sign off” or at the step that asks for “Conclusion”; from `forward` it begins with "#…: the fast-forward stopped at “…”." The link of “Experiment spec” or “Eval protocol”, the total budget or the version of the eval set is another one than they signed, changed on the web page or, after a roll-back, by the team. Before the conclusion it may be the text of one of the two documents. The lines say what each was and what it is. Feishu may not give the text as it was signed any more; the line says so then | Ask the researcher which counts. What they signed: run the `update` in the message, which puts a field back; the lines of a text go back on the web page. What the task has now: run the `confirm` in the message with their words. Then run the command again |
| Nothing was written. Nothing on #… says that the researcher approved what “…” freezes: … | The same two steps, and no decision with `"signs": ["sign_off"]` was decided for this task | Send it to the session that answers for the step, which writes the decision. When it is decided already, on the web page or in a run that stopped before it came to the task, run `confirm <decision ID> --by researcher` once more |
| Nothing was written. “…” of #… takes the decision by which the researcher signed, #…, and the command fills it in: … | `--set` gave “Sign-off decision” another decision | Leave that `--set` out |
| Nothing was written: #… is signed, and … is frozen. To change it, take the task back to “…” first: … | `update`, `confirm --set` or `docs.py attach` would change something the signature froze, or “Sign-off decision” itself | Send it back with the message. When it has to change, the task goes back with the command in it, asked for by whoever accepts the step the task is at; `forward` then stops at “Sign off”, where the researcher approves the new version |
| The options of #… have no “…”; there are: …. … | `--option` is neither the letter nor the name of an option | Write one of those it lists. When the researcher picked none of them, `--option None`, or leave it out |
| No table of options is recorded for #… …: leave --option out, … | The decision has no options: it asks for an approval, or it was not registered in this project | Leave `--option` out, and write what the researcher decided into `--set decided_text` |
| … goes only with the confirmation of “Decide” of a decision: … | `--option` or `--executor` was given, and the work item is no decision; or “Decide” is confirmed already, and `--by` is not `researcher` | Record the option they picked as a comment with `comment`; to change who carries it out, first `rollback <ID> --to started --reason '<why>' --by researcher`, then confirm with `--executor` |
| Nothing was written. The last step of #… before the archive is not confirmed as long as nobody says which standing documents were updated: … | “Conclude” or “Ship” was asked for without `--standing` and `--no-standing`, with both, with a key that is none of the three or twice, or with an empty reason | Send the request back: the session that made it says which it updated, or why none was |
| Nothing was written: … goes with the last step of a project task before its archive, … | `--standing` or `--no-standing` on another step | Leave it out |
| Nothing was written: … writes down what the researcher said, … | `send-back` or `deprecate` with another `--by` than `researcher`, or with an empty `--note` | Only the researcher says either. Ask for their own words, and run it with `--by researcher` and these in `--note` |
| Nothing was written: #… is no decision, and … is for decisions alone | The ID is that of a request or a project task | Check the ID |
| Nothing was written: #… is at “…”, and only a decision at “…” is sent back. … | The decision is decided, archived or terminated | Ask what the researcher means. They take back what they decided: `overturn`, then `send-back`. It no longer counts: `deprecate` |
| Nothing was written. On #… the researcher took back, on …, what they had approved …: … | `confirm`, `forward` or `archive` of a project task whose approval was withdrawn by `overturn` or `rollback` of the decision | Nothing on the task gets past it. When the decision waits for the researcher, wait for what they say; otherwise its author writes one with the `signs` in the message |
| Nothing was written: overturn writes down what the researcher said, … | `overturn` with another `--by` than `researcher`, or with an empty `--note` | Ask the entry for the researcher's words |
| Nothing was written: the researcher approved nothing of #… on the web page. … | `overturn` was given a project task | Give the ID of the decision that approved it |
| Nothing was written: #… is no decision, and overturn takes back what the researcher decided | `overturn` was given a request | A request goes back with `rollback` |
| Nothing was written: #… is “…”, and a decision does not go back from there. … | `rollback` of a decision that is archived or terminated | The researcher takes it back: `overturn <ID> --by researcher --note '<their words>'` |
| Nothing was written: the scripts did not register #…, so it has no … to say which version was not approved. … | The work item was made on the web page, not by `register` | Leave their words as a comment. For the scripts to follow it, its author writes a draft and has it registered |
| Nothing was written: #… is “…” and does not count any more as it is | `deprecate` of a decision that is “SUPERSEDED”, or `confirm` of a decided one that is “SUPERSEDED” or “DEPRECATED”; or it was terminated on the web page | Nothing is left to do. `archive <ID>` ends what a terminated one still has on hold. When the researcher wants it after all, its author writes another decision |
| --executor takes a session. For the researcher to carry #… out, … | `--executor` was given the researcher | The author writes the next version, with `"executor": "researcher"` and `researcher_action`, and runs `docs.py revise`. Confirm it after that |
| --executor says “…”: … | It is not the session name of a coordinator of a team, the entry or the router | Change it as the error says: for work of somebody below, write the coordinator responsible, who hands it on with a request package |
| …: to put in a new version, add --by <name of the session that asks for it> --note '<note>'. … | `update` gives another value to the output of a step that is confirmed already, without `--by` | Get two things from whoever sent the request, which session asks for the new version and a note on what changed, and run it again with `--by <session> --note '<note>'` |
| …, and is not changed by the confirmation of “…”: take the --set of … out; … | `--set` of `confirm` gives another value than now to the output of a step that is confirmed already | Take these `--set` out and confirm again; to put in a new version, get from whoever sent the request which session asks for it and a note on what changed, and use `update --by <session> --note '<note>'` for it, as a command of its own |
| A new version comes with a sentence on it: … | `update` has only `--by`; with only `--note` it reports "--note goes with --by: …" | Give both |
| …The acceptor of … is …: … cannot ask the scribe to replace “…”; … | `--by` is neither the author of this document nor the one that accepts that step | Send it back to whoever asked, for the author or the one that accepts the step to ask |
| --by and --note are for a new version of the output of a step: … | No step requires any of the fields that change, and none of the values is a document that `docs.py attach` put up | Take `--by` and `--note` out |
| Read back after the confirmation, “…” still is … | The step was not confirmed | Look once more with `next`; put it into the list of exceptions |
| A roll-back says why: … | The reason is empty | Give the reason |
| It can go back only to a node that is done; “…” is … | The step of `--to` is not finished | See with `next` which step it is at now, and change `--to` |
| Nothing was written. --keep names the steps right after “…” whose output stands, … | `--keep` leaves one out in between, names one that is not done, or a step the flow does not have | The message says what is wrong and lists the steps of the flow. Ask whoever wants to go back which steps stand |
| Nothing was written: --keep goes with a project task alone; … | `rollback` of a request or a decision with `--keep` | Leave it out |
| Nothing was written: forward is for a project task that went back, … | The item is no project task | Look at the ID |
| Nothing was written: #… never went back to an earlier step, … | The task was not rolled back | Tell the requester: its steps are confirmed one by one |
| Nothing was written: #… is at “…”, not between “…”, which it went back to, and “…”, from which on the steps are done again. … | It was fast-forwarded already, or the steps were confirmed one by one | Tell the requester: from here on they are confirmed as always |
| #…: the fast-forward stopped at “…”. …. Whoever accepts this step (…) fills it in. … | A required field of the step has no value, for example because the author has not put in the new version; the steps before it are confirmed | Tell the requester what is missing. Whoever accepts the step has it filled in with `update`, then run `forward` again |
| The flow of #… has come to its end, and only the researcher has it opened again: … | A work item that is archived is to go back | Send it back to whoever asked: it takes the word of the researcher |
| Read back after the roll-back, “…” is not in progress | The roll-back did not work | Look once more with `next`; put it into the list of exceptions |
| #… has not come to the last step “…”: it is at “…” now. … | The steps before it are not all confirmed | Wait until the steps before it are done |
| Nothing was written: .solo-lab/feishu/ids.json has no node “…”. Run … first | The node for archived tasks was not made yet | Run `docs.py ensure-node archive --apply`, then `archive` again |
| Nothing was written: “…” of #… is confirmed already, and what was said then stays: … | The last step before the archive was confirmed with other standing documents, or with none | Leave `--standing` and `--no-standing` out, or give the same. What has changed since goes into a comment |
| Nothing was written: #… is at “…”, which its one-pager leaves out. … | `archive` of a general task that has still to go past a step nobody does | Run the `confirm` it prints, with the ID alone, then `archive` again |
| Nothing was written: #… is at “…”, and a decision is archived once it is carried out. … | `archive` of a decision the researcher has not decided yet | Wait for them. When it is not to be made after all, `deprecate` with their words archives it |
| The main document of #… is not in the knowledge base and cannot be moved | The main document is not in the knowledge base | Send it back to whoever asked |
| Read back after the confirmation, the state is “…”, not “…” | The last step was not confirmed | Put right what stopped it, then run the same `archive` again |

### Errors about researcher to-dos

| Error | Cause | What to do |
| --- | --- | --- |
| a researcher to-do says four things: … | `add` lacks one of them | Add it and run again |
| the space has no type “…” yet: … | In front stands "Recorded locally (number …), and the entry has it; Feishu is not complete yet: …", as in the two rows below. The space does not have the defect type turned on, or does not have the four fields | Report it to the researcher, and ask them to complete the space and bind again by `solo-lab:setup`; once that is done run `todo.py push` |
| the knowledge base has no node “…” yet: … | The node is not made yet | Ask the scribe to run `docs.py ensure-node todo --apply`, then run `todo.py push` |
| .solo-lab/feishu/ids.json has no Feishu task list or no open_id of the researcher yet: … | The task list was not made at the binding, most likely because the login lacks the permissions to read and write Feishu tasks | Report it to the researcher; once they have added the permissions and run the binding again, run `todo.py push` |
| Number … was recorded before 1.1.6 (…, from …), without “Why” and “Done when”, and cannot go on Feishu. … | A to-do in the old form, left from before the upgrade | What is still to be done, record again with `todo.py add`, then cross the old one off with `todo.py done <number> --note 'recorded again'` |
| … cannot change the state of this researcher to-do: only the entry, the one that raised it … and the researcher's own session do that. … | Another session ran `done` or `reopen` | When you hear the researcher say that it is done, tell the entry |
| the entry runs the sync (the researcher's own session can too). … | Another session ran `sync` | Nothing to do: when something you raised has a result, a message comes to your inbox |
| --note is required: … | `done` or `reopen` without `--note` | Give the researcher's words, what was found on checking, or what is missing |
| there is no researcher to-do number …; … | The number or the ID is wrong; for an ID of another type it reports "#… is not a researcher to-do…" | Look with `ledger.py query todo` or `pool.py show` |
| #… cannot go to the state … (from here it can go to: …). … | The transitions of the defect type in the space were changed | Report it to the researcher, and ask them to restore them in the configuration of the space |
| #… was moved, and its state reads “…”, not … | What was read back does not match what was written; two others of this kind report "the Feishu task … does not read as it was just marked" and "the field “Feishu task” of #… reads … after it was written, …" | Put right what stopped it, then run the same command again: the side that is changed already is not changed again |
| #… “…”: the task that its field “Feishu task” points to (…) was not made for it; not updated | `sync` found that the work item and the Feishu task do not point to each other | The entry looks at the field “Feishu task” of this work item: when it was really done, settle it with `todo.py done <work item ID> --note …` |

### Documents and nodes of the knowledge base

| Error | Cause | What to do |
| --- | --- | --- |
| The main document lacks the heading “…” or the heading “…” | The main document does not have these two sections; a revision reports "The main document of #… has no heading “…”: …" | Check the work item ID; when they are really missing, ask the researcher to add the headings on the web page |
| There is no content block between “…” and “…” | The script cannot read how the section with the status block is built; the same goes for "The block before “…” (…) has no block id; …" | Ask the researcher to replace the status block on the web page |
| The first line for the activity log has to carry a session tag, such as [Alg-coordinator] | The first line of the file has no tag; with the tag of somebody else it reports "The session tag in the first line for the activity log has to be your own, …" | Change it to the tag of your own session: each session records only its own handoffs |
| “…” is not a link field, so there is nothing to upload: … | The field of `attach` is no link field | Give the value to the scribe, to write into `--set` |
| “…” is not a link field: --field names the document field that this material explains; … | `page --field` names a field that is no link field | Change it to the document field that this explains, or leave `--field` out |
| … is the text of a …: the data file … says so. Upload it with … | `page` or `attach` was given the text of a package or a quick decision | Run the command in the message |
| Nothing was uploaded. Put this right and run the command again: … | `attach` of an “Eval protocol” or a “Code spec” lacks what goes with it, or has what the field does not take | Put right what each line names |
| Nothing was uploaded: --kind is for a document of a project task, … | `page --kind` was given the ID of a request, a decision or a researcher to-do | Leave `--kind` out, or give the ID of the project task when the document belongs to that |
| Nothing was uploaded: there is no file …, … | The file of `--approves` is not there | Write the right path |
| Nothing was uploaded: this would not fit into the field … of the task. … | What the researcher approves is too long for “SoloLab data” | Write less into the file of `--approves` |
| --into writes a draft under .solo-lab/packages/drafts/ or tasks/ alone: … | `ledger.py settled --into` was given another place | Give the data file of the draft |
| …: only a data file with "kind": "decision" says what it cites | `ledger.py settled --into` was given the `.json` of something else | Give that of the decision |
| … went up last time … (receipt …), and this time it is …: a file hangs in one place; … | The same file has another `--field` now | To put it elsewhere, save it as another file and upload that |
| Each version of a working note says what it holds: … | `--note` of `page` is empty | Say what is in this version |
| ids.json has no space_id of a knowledge space; … | The knowledge space is not recorded yet | Ask the researcher to make the knowledge space by `solo-lab:setup` and to bind again |
| Nothing was written: the knowledge base has no node …. Its nodes: … | `ensure-node` was given a key that is none of the seven | Take one of the keys in the message, or `all` |
| The knowledge space has … nodes “…” already (…); … | More than one node has this name | Ask the researcher which one to use, and write it into `wiki.nodes` of `.solo-lab/feishu/ids.json` |
| The output of wiki +node-list is not understood, … | No nodes can be read from what lark-cli returned; when the node that was just made cannot be read, it reports "The node was made, but the output has no node_token: …" | Check on the web page and do not run it again; report the output to the researcher |
| The node “…” may have been made: the answer has no node_token: … | `register` of a project task could not read which node it had made | There is no work item yet. Run the same command again: a node that is there is found by its title |
| “invalid file path … outside the built-in allowlist” | lark-cli was run by hand, and the `@file` is not in the current directory, `/tmp` or `~/files` | Use `docs.py`; when you run it by hand, pass `--content -` with a heredoc |
