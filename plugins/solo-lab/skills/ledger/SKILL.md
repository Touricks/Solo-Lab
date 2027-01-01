---
name: ledger
description: Read and write the ledger of the agent organisation (the Feishu project) and the documents of the task packages (Feishu documents). Anybody reads it with ledger.py. Any session that holds a claim writes documents with docs.py: uploads of packages and deliveries, the work item ID, revisions, the documents of a step, working notes, status blocks, the Activity log. Only the scribe writes work items, with workitem.py: registering, confirming, rolling back and forward, archiving, fields and comments. The session that raises a researcher to-do writes it with todo.py. Use it to see the decision queue, what waits to be accepted, requests in progress, project tasks that are not archived and what the researcher has to do by hand; to trace a work item back to its source; to find out which step it is at and who moves it on; to upload or revise a document; to ask the scribe to register, confirm or roll back; to raise or settle a researcher to-do; and when a ledger command reports an error.
---

# The ledger

The Feishu project records which step a matter is at, the Feishu documents record what it says. Under `.claude/solo-lab/bin/` in the project there are four scripts, all run in the project directory:

- `ledger.py` reads the ledger. Anybody may use it.
- `docs.py` writes documents. Anybody may make one: any session that holds a claim can put packages, charters, deliveries, the documents of each step and the working notes behind them into Feishu documents, and revise them. The receipt says who uploaded each version. To make a document count (its link put into a field, a step confirmed) is up to the scribe.
- `workitem.py` writes work items. Only the scribe `PMO-ledger` can run it: make work items, fill in fields, confirm and roll back steps, archive, comment. With `--apply` the script asks which session runs it and refuses any but the scribe and the researcher's own; anybody may run a preview.
- `todo.py` writes researcher to-dos. The session that raises one runs it itself, without the scribe.

The scribe uploads, revises and deletes no document. The other sessions do not write the four types of work item that go through a flow; to have one written, they send the scribe a 【Registration request】.

The four types (project task, same-team request, cross-team request, decision) are all flows of steps, and each flow ends with the step “Archive”, which the scribe confirms. Which flows there are, how the steps are ordered, who accepts each step and which fields it requires is as the Feishu space has it: the scripts read it when they run, and the rule files do not say it. So before you move a step on, ask the space, and do not go by the flow as you remember it.

A researcher to-do is of another kind: it uses the defect type that the space comes with, is a state flow without steps, and does not end with an archive. It has two states only, to do and resolved, and `todo.py` moves it between them, see “Researcher to-dos”.

- The arguments, the output and the errors of each command: `references/commands.md`.
- The types of work item and their main documents, the slots, the node tree of the knowledge base, and where to look up the flows and fields of this project: `references/structure.md`.

## Reading: for everybody

```bash
python3.12 -I .claude/solo-lab/bin/ledger.py get <work item ID>        # type, flow, state, name and the fields that have a value
python3.12 -I .claude/solo-lab/bin/ledger.py next <work item ID>       # which step it is at, who accepts this step, what is still missing
python3.12 -I .claude/solo-lab/bin/ledger.py query queue               # the decision queue: the decisions to be decided, and those that the researcher has decided, that they carry out and that are not archived yet (marked “To carry out”); those that jump the queue first, the others by the time of registration, earliest first; each line has the version, the urgency, the day it is wanted by, who carries it out, what the researcher has to do and the link of the main document; after the queue, the quick decisions not settled yet and the researcher to-dos that wait for the researcher to do them by hand
python3.12 -I .claude/solo-lab/bin/ledger.py query todo                # the researcher to-dos that wait for the researcher to do them by hand; those ticked in the Feishu tasks and not synced yet stand by themselves
python3.12 -I .claude/solo-lab/bin/ledger.py query verifying           # the same-team requests that wait to be accepted
python3.12 -I .claude/solo-lab/bin/ledger.py query open --sequence alg # the open same-team requests of one team, the one registered first on top; each line of open and cross says how many days ago that was
python3.12 -I .claude/solo-lab/bin/ledger.py query cross               # the cross-team requests in progress
python3.12 -I .claude/solo-lab/bin/ledger.py query tasks               # the project tasks not archived, each line with the step it is at and who accepts it
python3.12 -I .claude/solo-lab/bin/ledger.py took same_seq             # look at this before you write a deadline: how long each of the last 10 work items of the same type that ended in this project took, with the shortest, the median and the longest
python3.12 -I .claude/solo-lab/bin/ledger.py query recent              # the same-team requests updated in the last 7 days
python3.12 -I .claude/solo-lab/bin/ledger.py query task:<task ID>        # the open requests and decisions under a project task
python3.12 -I .claude/solo-lab/bin/ledger.py status <work item ID>     # the status block of the main document; of a project task, after it, what sessions decided for the researcher within their authority
python3.12 -I .claude/solo-lab/bin/ledger.py mql queue                 # only prints the MQL, does not query
python3.12 -I .claude/solo-lab/bin/ledger.py settled --rules --task <project task ID>   # the rules the researcher set, each with its reason; docs.py rule records one
python3.12 -I .claude/solo-lab/bin/ledger.py settled --task <project task ID>   # the decisions that were settled and the project tasks that have a conclusion, one line each; --cards prints cards, --into writes into the data file of a decision which of them it cites
```

- Write the work item ID in a command as digits, without `#`: the shell takes a word that begins with `#` for a comment.
- None of these queries has work items that were terminated on the web page (which is not the same as archived). There are 50 to a page, and further pages are fetched by themselves. When the output cannot be read it stops with an error, and does not take it for an empty result.
- `--sequence` takes the identifier or the name of a team: product, alg, rnd, infra, quality, pmo, comms, or a name such as “Algorithm”. It filters by “From”; for cross-team requests by “To”, so what it finds is what this team is to take on.
- Read a document with `lark-cli docs +fetch --doc <link> --as user`. To save context, read the outline first (`--scope outline --detail with-ids`) for the block IDs, then only the section you need (`--scope section --start-block-id <ID>`).

## Ask the space before you move a step on

```bash
python3.12 -I .claude/solo-lab/bin/ledger.py next 2101
```

```text
#2101  Project task·Formal experiment  Sign off  What retrieval augmentation adds
  This step: Sign off (freeze), acceptor: Alg-coordinator
    to fill Sign-off decision (freeze_signoff)
    The confirmation of the decision by which the researcher signs fills “Sign-off decision”: no --set
  Next step: Build
  The scribe moves it on: python3.12 -I .claude/solo-lab/bin/workitem.py confirm 2101 --by <session> --apply
```

This is the output for a formal experiment at step 5. The steps and the fields are as your space has them.

- The first line has the work item ID, the type and the flow, the state and the name.
- "This step: … (…), acceptor: …" is the step in progress and who accepts it. Each line below it is a field that has to be filled in to finish it, marked "filled" or "to fill". In brackets after it stands its identifier, which is what you write in `--set`: a field of the contract has the identifier of its slot, one without a slot the identifier in the group `field` of the terms `.claude/solo-lab/orgspec/terms.en.json`, and one that has neither its field_key.
- "The scribe moves it on: …" is the write command to run next; at the last step it says `archive`. After a project task went back, it names `forward` as long as there are steps to pass over, and says under it which ones and where it stops: run that, do not `confirm` them one by one.

Whoever accepts a step signs that it passes, and is therefore also the one who may ask the scribe to move it on; they bring in the teams that do the work with request packages. `--by` takes the name of the session that asks, and the script holds it against who accepts the step. The field “From” of a work item records the team. The first step of a same-team request, “Agree on plan”, is asked for by its sender: `--by` takes the session name of the coordinator of the team that sent it:

| Who accepts it, as `next` says | Who asks |
| --- | --- |
| `<team> coordinator`, such as “Alg-coordinator” | The coordinator session of this team, such as `Alg-coordinator` |
| `Issuer (<team> coordinator)`, `Assignee (<team> coordinator)` | The coordinator session of this team |
| `Assignee (<session>)` | The session in the brackets, or the coordinator of its team |
| `Maker (<team> coordinator)`, `Reviewer (<team> coordinator)`, `Publisher (<team> coordinator)` | The coordinator of that team, whom the one-pager of a general task names |
| `Maker (…)`, `Reviewer (…)`, `Publisher (…)` without a team | “SoloLab data” does not say who yet, and nobody confirms the step. First put it in: `update <ID> --data --by <the coordinator who opened the task> --note '<why>'` |
| `Researcher` | Only the researcher: write `--by researcher` |
| `… (the work item does not say who yet)` | The script does not stop it; write the name of the session that asks |
| `Scribe` | The scribe does it itself, without `--by` |

For what the researcher told you to do, `--by researcher` goes at any step.

A session that is not the scribe writes no work item. When you are the one that accepts this step, get its output ready (a document whose link goes into a field first goes up with `docs.py attach`, see “Writing documents: anybody makes them, the scribe makes them count”), then send the scribe `PMO-ledger` a 【Registration request】:

```text
Registration request
- Confirm the step: #<work item ID>, by <your session name>, required fields: <field>=<value>; a link field can have <field>=@<local file>
```

When the output of a step that is confirmed already is to be replaced with a new version, the step does not go back: the author of the document or whoever accepts that step puts the new document up and asks the scribe “Change a field: #<work item ID>, by <your session name>, <field>=@<local file>”, with one sentence on what this version changes, which the scribe records as a comment on the work item. Once a project task is signed, what is frozen (the success criteria, the version of the eval set, the eval protocol, the spec, its version, the noise estimate, the total budget) is not replaced this way: the scripts stop both the upload of a new document and the change of the field. To change it, first go back to step 3, see “Going back”.

## Writing documents: anybody makes them, the scribe makes them count

The commands of `docs.py` write only with `--apply`; without it they are a preview. Any session that holds a claim can upload, revise and attach documents, also draft and revise for another session; the receipt says who uploaded each version. A document counts only once the scribe has put its link into the field and confirmed the step. Once a project task is signed, what is frozen takes no new document. The few that name somebody under “Who runs it” in the table below count as soon as they are written, or speak for somebody else, and only that session may run them: run by another session, they stop and say who is to run them.

A package, a charter, a one-pager and a quick decision are each written as two files of one name: `<draft>.md`, the text, and `<draft>.json`, what the scripts need. The script writes the lines at the top of the document from the `.json`; where the text says something else, the `.json` counts. Which keys each kind has, and where the examples are, stands in `references/commands.md` under “The data file”. To check a draft, run its command without `--apply`.

| What to do | Who runs it | Command | What it does |
| --- | --- | --- | --- |
| Upload a request package, a decision package, a charter or a one-pager | Any session that holds a claim, as a rule its author. A decision with `"channel": "researcher"`: only the coordinator of the team in `from`. `from` is a session, never the researcher: a task they proposed is written by the coordinator that takes it on | `upload <draft> [--doc <document link>\|new] [--replace]` | Checks the two files, makes the Feishu document, adds “Status block” and “Activity log”, and keeps a receipt in `.solo-lab/packages/sent/upload-<file>.json`. Files that did not change are not uploaded twice. Files that changed before the registration go into the document block by block, under the same link |
| Upload a delivery doc | Any session that holds a claim, as a rule the one that delivers | `upload <draft> [--doc <document link>\|new]` | Puts it under the main document of the request in `answers`. Changed files go up again as the next version, in a document of its own; the script counts |
| Write the ID into the document | Any session that holds a claim, as a rule its author | `relink <work item ID>` | After the registration: the ID goes into the line “Work item” of the main document and into its title. The document and its link stay |
| Write the next version of a registered request package, decision package, charter or one-pager | Any session that holds a claim. A decision that waits, and a next version whose `from` is of another team: only the coordinator of the team the work item has in “From” | `revise <ID> <draft> --note '<what changed>' [--replace]` | See “Revise” |
| Upload the document of a step | Any session that holds a claim, as a rule the one that wrote it | `attach <ID> <field> <file> [--replace]` | Puts it into the node of its field under the project task, on a request under the main document. Its title is `<field> (<session>, version <N>): <title>`; the command prints the link. The scribe fills the field with `--set <field>=@<file>`: the script finds the document by the file. The task session that takes on a request within a team puts its plan up like this: `attach <ID> plan_link <file>` |
| Upload a working note, a report or handoff notes | Any session that holds a claim | `page <ID> <file> --note '<what it says>' [--kind report\|handover \| --field <field>] [--doc <document link>\|new] [--replace]` | For what goes into no field and the researcher reads or comments on: a baseline write-up, an explanation in plain words, notes of a survey. On a project task it goes into “Working notes”, with `--kind report` into “Results”, with `--kind handover` into “Handoffs”. On any other work item it goes under the main document. With `--field` it goes under the document in that field. A changed file goes into the document block by block, under the same link, and “Activity log” gets a line. The receipt is `.solo-lab/packages/sent/page-<ID>-<file>.json` |
| Replace the status block | The router, the entry, or the session responsible for this work item | `status-block <ID> --file <file>` | Replaces the whole of what stands between “Status block” and “Activity log” in the main document |
| Add to the Activity log | Each session for itself | `append <ID> --file <file>` | The first line has to carry the tag of your own session; it goes to the end of the document |
| Read Feishu again | Any session that holds a claim | `pull <ID>`. Before the registration, and for a quick decision or a working note: `pull <draft or document link>` | Writes the two files as Feishu has them now, of a working note its one `.md`, and of a registered work item its receipt too. Run it before you change what the researcher may have edited on the web, when files or receipt are gone, and after a command that stopped halfway |
| Upload a quick decision | The session in `from`: a coordinator or the entry | `brief <draft> [--doc <document link>\|new] [--replace]` | Checks the two files and puts the document under “Decisions” of the project task in `source_task`. It is no work item and not in the decision queue, and the scribe has nothing to do |
| Write the researcher's answer into a quick decision | The entry, or its author | `brief <link or draft> --words '<their words>' [--promote yes\|no]` | Writes their words into the document and puts “Decided \| ” in front of the title; the document does not change after that |
| Promote a quick decision that is decided | Its author | `brief <link or draft> --package` | Writes the two files of a decision package (`"channel": "researcher"`), names the keys its author still has to fill in, and prints the three steps: upload, register, write the ID back |
| Make the nodes at the top of the knowledge space | The scribe | `ensure-node <key>`, `ensure-node all` | Takes a node that is there under the same title, makes the ones that are not, and writes them into `.solo-lab/feishu/ids.json` |

- What Feishu holds is what counts. `upload` before the registration, `page`, `brief` and `revise` write a next version block by block: comments on the blocks that did not change stay. Where the blocks do not line up, a section that changed is written whole and its comments lose their place. The output counts the comments that did; tell the researcher.
- Before they write a next version, these four and `attach` look whether somebody has edited the document on the web since the last write or `pull`. An edit stops the command: "Nothing was written: … has been edited on the web since it was last written or pulled. …", with what each place was and is now. Bring each into the draft, a line above the text into the `.json`, then run the same command again with `--replace`. Leave out only what the researcher says is to go. A comment stops nothing.
- Do not delete the earlier versions of a document in a field. When the scribe fills the field with the link of the next one, the script puts them under it, with the working notes given with `--field`. Every link stays the same.
- Working notes hold supporting material only. What the researcher has to settle goes into a quick decision or a decision package, what they have to do by hand into a researcher to-do; put the link of the working note into it, and do not copy the whole of it.

### A registration takes three steps

From the draft to the work item, a package goes through two sessions and three steps:

```bash
python3.12 -I .claude/solo-lab/bin/docs.py upload .solo-lab/packages/drafts/alg/20261103-request-ablation-A.md --apply        # 1. the author uploads it
python3.12 -I .claude/solo-lab/bin/workitem.py register .solo-lab/packages/drafts/alg/20261103-request-ablation-A.md --apply  # 2. the scribe makes the work item
python3.12 -I .claude/solo-lab/bin/docs.py relink 2103 --apply                                                     # 3. the author writes the work item ID into the document
```

- The last sentence of the output of step 1 says what to send the scribe next; the receipt of step 2 has the work item ID and the command of step 3.
- The scribe makes no document. When the draft was not uploaded, or changed since, `register` stops and prints the `docs.py upload` command that the author is to run: give it back to whoever asked, and do not upload for them.
- A cross-team request package first goes to the router, which looks for duplicates and asks the scribe to register it; a package that the entry wrote itself goes to the router too. For any other package the author asks the scribe directly.

### A request handed down starts with a plan

A team has two levels only, coordinator and task session. A request that a coordinator hands down to a task session sets only the goal and the acceptance criteria. How it is done, the task session that takes it on writes as a plan, and it is carried out only once the coordinator has confirmed that. The first step of a same-team request is “Agree on plan”:

1. The task session that takes it on writes the plan by `assets/plan.md` of the task package skill, runs `docs.py attach <work item ID> plan_link <plan file> --apply`, and tells the coordinator that sent it the path of the file with 【Notice #ID】.
2. When the coordinator has read it and agrees, it sends the scribe a registration request: “Confirm the step: #<ID>, by <session name of the coordinator>, required fields: plan_link=@<plan file>”. When something is to change, it tells the task session what, and does not confirm.
3. The scribe runs `workitem.py confirm <ID> --by <session name of the coordinator> --set plan_link=@<plan file> --apply`, and the request goes from “To start” to “In progress”; the coordinator tells the task session to begin with 【Go ahead #ID】.

Only the sender can ask for this step: when the task session that takes it on asks the scribe to confirm it, the script stops. When the plan is to be replaced after it was confirmed, the task session hands in the next version, and the coordinator asks the scribe to replace the field with `workitem.py update <ID> --set plan_link=@<new plan file> --by <session name of the coordinator> --note '<what changed>' --apply`; the note is recorded as a comment.

## Writing work items: the scribe alone

The commands of `workitem.py` write only with `--apply`, and only the scribe can run them so. Without `--apply` they are a preview and write nothing. Only `register` is first run without `--apply`: check the meegle commands it prints, then run it with `--apply`, since the command line cannot delete a work item once it is made; the researcher has to delete it on the web page. The other ten (`update`, `comment`, `reply`, `confirm`, `send-back`, `deprecate`, `overturn`, `rollback`, `forward`, `archive`) are written with `--apply` right away: who accepts the step, the required fields, the signature, the names of the options and the grounds for going back are checked by the script before it writes all the same, and when something does not match it writes nothing.

| What to do | Command | What it does |
| --- | --- | --- |
| Register a request package, a decision package, a charter or a one-pager | `register <draft> [--set <field>=<value>] [--resume]` | Takes the values from the receipt of the author's upload. It stops when the draft was not uploaded or changed since, when somebody edited the lines at the top of its document on the web, or when the space asks for a field that nothing fills. For a project task it first makes seven nodes under the main document. It makes the work item, with the researcher in each role, the link in “Main doc” and what the scripts need in “SoloLab data”, and leaves a comment. A decision whose `default` is the letter of an option is decided at once: “Decide” is confirmed too, see “Confirm a step” |
| Put a delivery into its request | `reply <draft>` | Takes the link from the receipt of the upload and writes it into “Delivery doc” of the request, with what was decided within authority in its “SoloLab data”. It makes no work item and uploads nothing. When a delivery is handed in again, the author uploads it anew and you run `reply` once more: the field takes the new link, the earlier document stays |
| Confirm the step it is at | `confirm <ID> --by <session> [--set <field>=<value>] [--option <option>] [--executor <session>] [--note '<note>']` | See “Confirm a step” |
| The researcher does not approve a decision | `send-back <ID> --by researcher --note '<their words>'` | It stays at “To decide”, and what it froze stays on hold. Their words become a comment, and the Feishu task is ticked. The line of the output "Put into the receipt: …" says what the author does next |
| The researcher says that a decision is not to be made, or no longer counts | `deprecate <ID> --by researcher --note '<their words>'` | “Decision status” turns to “DEPRECATED”. One at “To decide” is archived with their words as “Decision text”, and what it froze is free. One that is decided keeps its step, and their words become a comment |
| The researcher takes back what they decided | `overturn <ID> --by researcher --note '<their words>'` | What the decision approved is withdrawn on its project task, whose next step then stops. The decision is back at “To decide” and waits for them, with what it froze. With the ID of a general task it takes back what they approved by finishing “Write spec” on the web page |
| Back to a step that is done | `rollback <ID> --to <step> --reason '<why>' --by <session>`; a project task also takes `--keep '<step>, <step>'` | See “Going back” |
| A project task that went back, on to the first step that is done again | `forward <ID> --by <session>` | It confirms the steps in between with what they hold. The signature stands while nothing that was signed has changed. See “Going back” |
| Archive | `archive <ID>` | See “Archive” |
| Change a field | `update <ID> --set <field>=<value> [--by <session> --note '<note>']` | An empty value clears the field. A field that has this value already is not written again, and of a link field only its documents are put in their places. To replace the output of a step that is confirmed already, `--by` and `--note` are needed, see “Put in a new version” |
| Put a next version into the work item, or write “SoloLab data” back | `update <ID> --data` | Writes “SoloLab data” whole, as the receipt has it, and with it the name of the work item and the fields that say the same for people. `docs.py revise` prints this command. It is also the way to undo a change that somebody made in “SoloLab data” on the web |
| Change who does each step of a general task, or which steps are skipped | `update <ID> --data --by <session> --note '<why>'` | For the coordinator who opened the task, or the researcher, once “Refine idea” is confirmed. That coordinator first changes the `.json` of the one-pager and writes the next version; `docs.py revise` then prints this command. A comment says what it was, what it is and why. Before “Write spec” is skipped, the researcher is asked |
| Comment | `comment <ID> --text '<text>'` | A session tag is added when the text does not begin with one |

### Confirm a step

```bash
python3.12 -I .claude/solo-lab/bin/workitem.py confirm 2101 --by Alg-coordinator --set experiment_round=1 --set experiment_plan=<document link>
```

- `--by` takes the name of the session that asks, which has to be the one that accepts this step. For what the researcher told you to do, write `--by researcher`. “Agree on plan” of a same-team request is asked for by its sender: write the session name of the coordinator of the team that sent it.
- Required fields go in with `--set`. What `update` or `reply` filled in before does not go in again; what is still missing the script lists, once it has asked the space. With `--set <field>=@<local file>` for a link field the content of the file is not read: the script finds the document that `docs.py attach` put up for this file and fills in its link. When it was not put up, or the file changed since, the script stops: give the `docs.py attach` command in the output back to whoever asked. Once a link field is written, the script goes on to put the documents of this field in their places (the current version under the main document, earlier versions and its working notes under the current version); documents that were deleted are passed over and listed. When one of them could not be moved, the command stops there with the field written already: go on moving with the command printed at the end of the output.
- `--set` does not replace the output of steps that are confirmed already: when it gives them another value than they have now, the script stops and writes nothing. Leave these `--set` out and confirm again; to put in a new version, use `update` for it (see “Put in a new version”). A value that is the same as now goes through as usual. Once a project task is signed, what is frozen is not replaced at any step, see “What the script checks before a confirmation”.
- The script first makes all its checks, then writes the fields and confirms the step, then reads it back: the step has to be finished. It prints which step the item is at now and in which state.
- When the request has a note, add `--note '<note>'`: after the confirmation it is recorded as the comment `“<step>” done (<session>): <note>`. What the sender of a request says of the plan or of the delivery goes into “Activity log” of the request package instead, and “Accept delivery” is not confirmed without it. When the plan was changed, “Agree on plan” waits until the version before has an opinion of the coordinator, written with `docs.py append`.
- The last step does not take `confirm` but `archive`.
- When the step “Decide” of a decision is confirmed, the output has a line "Carried out by: …." with Researcher or a session name, taken from the `executor` of the decision; when this confirmation had `--executor`, it is the session that this names. The scribe then notifies whoever carries it out. When a session does, send it what was decided, and ask it to carry that out and to have the scribe archive it as soon as it is done; when it is the one that asked this time, write it into the receipt and send nothing else. When the entry carries it out, it does not go to the scribe: the last sentence of the 【Notice】 to it says to do as decided and to have the router get it archived; send it as the output has it. When the researcher carries it out, send nothing: the entry lists it for the researcher in its list.
- Each write on a cross-team request or a project task (registering, filling in the delivery, confirming, going back, archiving), and filling in the delivery of a same-team request, adds a line to the output, "… this receipt goes to the router … too …": send the same receipt to the router as well, unless the router is the one that asked. The router goes by this receipt to change the status block. On a cross-team request the two coordinator deal with each other directly, and each sends its own registration requests; a new one is brought by the router, and so is a package that the entry wrote itself. When the entry takes one on, the registration requests for taking it on, rolling it back and delivering are brought by the router too, with “by <session name of the entry>”.
- When “Decide” of a decision is confirmed, `--option` can say which option the researcher picked (its letter, such as `--option A`, or the whole name in the first column of the table of options, in quotes); when they picked none in the table, write `--option None`. It is only a record: the script checks the name of the option, writes it into `option` of the receipt, and adds a comment with the irreversible actions that this option lists. It can be confirmed without it too. The hook does not look at it, and stops none of the commands on the list of irreversible actions.
- With “Decide” you may add `--executor <session>`: it hands the decision to a session, for when `executor` is `"researcher"` and the researcher picked an option that needs nothing done by hand. It takes the coordinator of a team, the entry or the router. For the opposite, the author writes the next version with `docs.py revise`, and you confirm after that. From then on “SoloLab data” and the receipt have the session and no action of the researcher, a comment says so, and `query queue` lists the decision no longer. A roll-back to “To decide” leaves the session in place; the author's next version says who it is from then on.
- Decided by its registration: when `default` is the letter of an option (the decision is reversible, a session carries it out, and the researcher has nothing to do by hand), `register` goes on to confirm “Decide”, waits for nobody and makes no Feishu task. The text of the decision is “Decided at registration: <option>: <what is done>”, and `decided_by` in “SoloLab data” has `registration`; the output is as when “Decide” is confirmed: find the line that begins with "Carried out by: " and notify whoever carries it out by it. When the researcher wants to overturn it, roll it back to “To decide” and confirm it again with the option they pick. One with `"default": "wait"` stops at “To decide” after the registration.

### Put in a new version

```bash
python3.12 -I .claude/solo-lab/bin/workitem.py update 2101 --set requirements_doc=@.solo-lab/spec/prd.md --by Product-01 --note 'The eval set now has the long-tail classes'
```

- When the output of a step that is confirmed already is to be replaced with a new version, the step does not go back: the author puts the new document up with `docs.py attach` as usual, and the scribe puts it in with `update`, with `--by` and `--note`. When a required field of a confirmed step gets another value without `--by`, the script stops and writes nothing; `--set` of `confirm` does not replace it either.
- `--by` takes only the author of this document (the session recorded in the receipt of `attach`) or whoever accepts that step, and `researcher` for what the researcher told you to do. When the value is no document that `attach` put up (a delivery, a link written by hand, a text), it takes only whoever accepts the step and the researcher. `--note` is required.
- Once it is in, a comment is added, `<field> changed to version <N> (<session>): <note>`, where N says which version of this field this document is. A value that is the same as now is not written again, and when there is a comment on this change already no other is added; so when it is run again as it was after a timeout, there is no second one.
- For the step in progress and the steps not reached yet, required fields are filled in with `--set` alone, without these two arguments. A document that no step requires, such as the code spec of a formal experiment, takes them for its next version, and goes in without them too.
- Once a project task is signed, as long as step 3 “Design experiment” is finished, what is frozen is not replaced with a new version: the script stops with or without `--by` and writes nothing, see “What the script checks before a confirmation”. What is not frozen, such as the experiment plan and the requirements doc, is replaced as usual.

### Revise

```bash
python3.12 -I .claude/solo-lab/bin/docs.py revise 2140 .solo-lab/packages/drafts/infra/20261122-decision-isolation.md --note 'The same-account sandbox is out: its rules take no end of tuning'
```

- The scribe does not run it. Change the two files the work item was registered from, or a copy, and leave `work_item` and `version` in the `.json` as they are: the script counts the version. Any session that holds a claim may write the next version; run by another than the author, the output says whom to tell. A decision that waits, and a next version whose `from` is of another team, are for the coordinator of the team in “From” alone.
- It stops, and writes nothing, when the files do not pass their check, go on from an earlier version, or change what stays as it was registered (`kind`, `flow`, `source_task`, the type); when a decision is not at “To decide” any more, or another work item is closed; and when somebody edited the document above “Status block” on the web.
- It writes the blocks above “Status block” that changed, and a line in “Activity log”: `[<tag of the session that runs it>] Version <N> (<date>): <what changed>`. The document and its link stay. A project task past its first step may be revised; the documents of its later steps do not change with it. A delivery is not revised: change its files and upload it again.
- It does not write the work item. There is a line in the output that begins with `python3.12 -I .claude/solo-lab/bin/workitem.py update`, the command `workitem.py update <ID> --data --apply`: put it into a 【Registration request】, and the scribe runs it as it stands. When a one-pager changes who does each step after “Refine idea”, the command has `--by` and `--note '<why>'` in it: write the reason in place of `<why>` first. Of a charter or a one-pager a second line follows that begins with `python3.12 -I .claude/solo-lab/bin/workitem.py comment`; the scribe runs it too, and the note stays as a comment on the project task. That is how a change of the budget, the concurrency or the number of steps within the threshold is recorded.
- When nobody has run the first command, the scribe's next command that writes this work item puts the new version in first; `comment` does not.
- When it stops halfway, run the commands that the output ends with. The line in “Activity log” is not written twice.
- A revision is not pushed to the researcher: the next time they come to talk, its line in `query queue` shows the new version number.

### The local decision state

`.claude/state/gates.json` has only the decisions that come through the decision queue and are still to be decided: the matter, the urgency, the time of registration, who carries it out, the day it is wanted by, the table of options, the actions on hold, and of one that was rolled back also when. The rest is in the registration receipts. One is written into it when it is registered and revised, and taken out when “Decide” is confirmed, when it is archived and when it is terminated; one that is rolled back to “To decide” is written into it again, with a note that it was rolled back, but not when its new version has left the decision queue. A decision that is decided by its registration is not written into it at registration. A decision that was sent back stays in it, since what it froze stays on hold. `workitem.py` and `docs.py revise` write it when run with `--apply`. By it, the inbox hook gives the sessions of the pool a line in each turn on what is on hold. The guard hook does not read it, and the hooks stop neither the actions on hold nor the commands on the list of irreversible actions: each session has to keep to the rules by itself. The records of permission in files that 1.0.4 and 1.0.5 wrote are ignored when it is read and dropped when it is next written. A decision that the researcher started does not go into the pending decisions, and neither does a refill request.

### Going back

```bash
python3.12 -I .claude/solo-lab/bin/workitem.py rollback 2103 --to '<name of the step “Do the work”>' --reason 'Nothing shows that criterion 2 holds' --by Product-coordinator
python3.12 -I .claude/solo-lab/bin/workitem.py rollback 2101 --to '<name of the step “Design experiment”>' --reason 'The spec needs a second baseline' --by RnD-coordinator --keep '<step>, <step>'
python3.12 -I .claude/solo-lab/bin/workitem.py forward 2101 --by Alg-coordinator
```

- `--to` takes a step that is finished: for the first step write the node ID `started`, for any other the name of the step or its node ID. For the names of the steps see the section “Flows” of `.solo-lab/feishu/space.md`, or run `python3.12 -I .claude/solo-lab/bin/space.py show --target . flows`. When the name is not in the flow, the script writes nothing and lists the steps of this work item. `--reason` is required, and goes into the record of operations.
- No decision is needed, in none of the flows. Whoever accepts the step the item is at asks for it, and `--by` is checked as in a confirmation. A delivery that is not accepted goes back to “Do the work”, asked for by its sender. A cross-team request nobody takes on goes back to “Raise”, asked for by the team it went to. When only the archive is left, whoever accepts the step it goes back to asks.
- An item that is archived is reopened for the researcher alone: `--by researcher`.
- Of a request or a decision, the required fields of every step from the one gone back to are cleared, all but those the new-item page requires. The old values are in the output and in the record of operations. These steps are done again.
- Of a project task, `--keep` names the steps right after the one gone back to that are not done again, one after the other, with commas between them. “Sign off” is passed over without being named. The first step that is not named is where the steps are done again from: their required fields are cleared. The step gone back to keeps its values, and so do the kept steps and “Sign-off decision”. A step left out in between, or one that is not done yet, is refused, and nothing is written.
- How far it went, and why, stands in “SoloLab data” of the task and in a comment on it. Whoever accepts the step gone back to changes what is to change. What the signature froze changes at step 3 “Design experiment” alone, so another round goes back to step 4, and a new version of the spec or the protocol to step 3.
- Then the same coordinator asks for `forward <project task ID> --by <session>`. It confirms the steps up to the first one that is done again, with what they hold. At “Sign off” nothing is asked while what was signed has not changed. When it has, the fast-forward stops there and prints what was and what is: the researcher approves that version, then the same command goes on. A step with an empty required field stops it too, until the field is filled in.
- When a decision is rolled back to “To decide”: one that came through the decision queue goes into the local decision state again, the actions it froze are on hold again, and its Feishu task is opened again (of one that was decided by its registration it is made now). From then on it waits for the researcher to decide. Who carries it out does not go back when `--executor` changed it at the confirmation.

### General tasks

A general task is a project task in the flow “General”: work that is no experiment and hands something over. The coordinator who opens it writes a one-pager. Its data file says who makes, reviews and publishes (`roster`), which steps are left out and why (`skips`), and which code repository it is. Each request to the scribe is one message; the scribe runs its commands one after the other, and the output of each names what comes next.

| Request | From | Commands |
| --- | --- | --- |
| The task is settled with the researcher | The coordinator who opens it | `register <draft>`, then `confirm <ID> --by <session> --note '<what the researcher said>'` for “Interview”, then `confirm <ID> --by <session>` for “Refine idea” |
| A decision that asks for the approval of the code spec | Product-coordinator | `register <draft>` |
| The researcher approved it | The router, with their words | `confirm <decision ID> --by researcher --set decided_text='<their words>'`, then `confirm <ID> --by <session> --set code_spec=<link>` for “Write spec”, then `archive <decision ID>` |
| “Plan” | Alg-coordinator | `confirm <ID> --by <session> --set code_plan=<link> --set code_tasks=<link>` |
| “Build” | The coordinator of the maker | `confirm <ID> --by <session> --set delivery_link=<link>` |
| “Review” | The coordinator of the reviewer | `confirm <ID> --by <session> --set code_review=<link>` |
| “Ship” | The coordinator of the publisher | `confirm <ID> --by <session> --standing <key>,<key>`, or `--no-standing '<why>'` |
| The archive | The coordinator who opened it | `archive <ID>` |

That is seven requests when “Ship” is left out. A small piece of work without a spec and a plan takes four: the first, “Build”, “Review” and the archive. When only the requirements are wanted, all five steps from “Write spec” to “Ship” are left out, and there are two: the first and the archive. A task that is registered while it is still being talked over takes two more, since “Interview” and “Refine idea” are asked for on their own.

- **Leaving steps out.** The scripts go past the steps in `skips` by themselves, with a comment that says why, and tell only the coordinator of the step where the task stops. Before “Write spec” goes into `skips`, the coordinator who opens the task asks the researcher, and writes it there only once they have agreed. No script stops it: the comment is all that is left.
- **Another roster later.** The coordinator who opened the task, or the researcher, changes it: the next version of the one-pager, then the command that `docs.py revise` prints. A step that stops because the one-pager and “SoloLab data” differ has two ways on: the scribe runs that command, or the version after it says again what the one before said.
- **No packages between steps.** The next coordinator gets one message with the links of what there is to read. A request package is for help from outside the task.
- **Going back.** `rollback <ID> --to <step> --reason '<why>' --by <session>`, without a decision. When a review finds something wrong, Quality puts the review doc up first and has its link in the reason; the maker is told. What the researcher approved is not asked for again while it is the same.
- **When a write fails halfway**, run what the output ends with, then read the task with `ledger.py next <ID>` before anything else.

### Archive

```bash
python3.12 -I .claude/solo-lab/bin/workitem.py archive 2103
```

- The work item has to be at its last step: the line "The scribe moves it on: …" of `next` says `archive`.
- Of a project task the documents are moved first: the main document goes under “Archived tasks” with everything in its nodes, and every link stays. The output names the requests and decisions under it that are still open. That stops nothing.
- Of a request or a decision nothing is moved: its document stays in the nodes of its project task.
- When the documents moved and the step failed, run the same command again once that is put right: it only confirms the step.
- A decision that is archived has been carried out. When a session carries it out, it asks for the archive as soon as it has done so. When the entry carries it out, it asks the router to have it archived, and the router brings the registration request. When the researcher carries it out (`executor` of the decision is `"researcher"`), the registration request for the archive has to say “by researcher”, with the words in which they said that it is done; before you archive it, record with `comment` what they did.
- When a decision is archived, or is terminated on the web page, the script takes it out of the pending decisions in the local decision state, and what it froze is no longer on hold.

## Researcher to-dos: the session that raises one writes it

What only takes a hand of the researcher and has no options for them to pick from (bring the connection to the cluster back, download data, connect the VPN, run a command that only they can run, and the like) is recorded as a researcher to-do. Each is a work item in the Feishu project, with a background document and a Feishu task assigned to the researcher: the Feishu task is where they see the to-do and tick it, the work item is the ledger. The session that raises it runs `todo.py` itself and sends no registration request. These commands have no `--apply`: they write when they are run.

| What to do | Who runs it | Command | What it does |
| --- | --- | --- | --- |
| Record one | A session that holds a claim | `todo.py add --text '<what they have to do>' --why '<why, and what gets stuck without it>' --done-when '<how to tell that it is done>' --tried '<what was tried and what stopped it, or why it is theirs alone>' [--for <ID of the work item it is for>] [--body <file with more background>]` | All four are needed. The script writes the background document and puts it under the node “Researcher to-dos” of the knowledge base, makes the work item and the Feishu task, writes the link of the task into the work item, then notifies the entry. “From” of the work item has the team of the session that runs it, and “Researcher” for one that the researcher adds. A session whose team cannot be told (its claim is released, or the claims cannot be read) stops at once. When the same session has one with the same `--text` that is not resolved, no other is made |
| Upload the rest | A session that holds a claim | `todo.py push` | When Feishu cannot be written for the moment, or the space or the knowledge base is not ready yet, that one stays local at first; once what is missing is there, this goes on from the step where it broke off, and makes nothing twice |
| It is done, or no longer needed | The entry, the session that raised it, the researcher's own session | `todo.py done <number or work item ID> --note '<their words, or what was found on checking>'` | The words are recorded as a comment on the work item, the work item becomes resolved, the Feishu task is marked complete, and the session that raised it gets a message to check it. For one that is no longer needed, write `--note 'No longer needed: <why>'` |
| It did not work out: reopen | The same | `todo.py reopen <number or work item ID> --note '<what is missing>'` | The work item goes back to the state to do, the Feishu task opens again, and the entry is notified to tell the researcher once more |
| Sync | The entry, or the researcher's own session | `todo.py sync` | For those that the researcher ticked in the Feishu tasks, the work item becomes resolved and the session that raised it is notified. For those whose work item became resolved elsewhere, the Feishu task is ticked as well. It goes only by a work item and a Feishu task that point to each other; what does not match is listed and left alone |

- It counts as resolved when the researcher ticks the Feishu task, or says in the conversation that it is done or no longer needed. No session knows at the moment they tick it: the session that raised it is notified only once the entry has synced. When a session is waiting for it, ask them to say a word in the entry.
- To remind the researcher that there is something to do is up to the entry; Feishu does not push it. `add` notifies the entry, the entry tells them in the conversation, and lists what is not done yet when they come to talk. When it is urgent, first ask them in the conversation to do it, and record it at the same time.
- Whether it worked out is checked by the session that raised it, against “Done when”; the script only checks that the two sides match. Another session that hears the researcher say that it is done tells the entry, and does not run `done` itself.
- A work item that was made by mistake, or whose work was dropped, cannot be archived. Ask the researcher to terminate it on the web page, and record that as a researcher to-do too: `--for <work item ID> --text 'Terminate #<work item ID> on the web page'`.
- To look: `ledger.py query todo` lists what waits for them, each line with the command that reports it done. Those they have ticked and the Feishu project does not have yet stand by themselves under "Ticked, and waiting for the sync …". `ledger.py query queue` lists them after the decision queue too. A query only reads, and writes nothing. Those not on Feishu yet are only in `pool.py show`.
- Record what the researcher has to do by hand only when you can write what to do, why, how to tell that it is done, and what you tried yourself; `--for` takes the decision that it came from. Do not make one ahead from the `researcher_action` of a decision.
- The same task list (“<name of the space>: waiting for the researcher”) also has the decisions and the quick decisions that wait for the researcher to decide. `workitem.py` and `docs.py` make, tick and reopen them along the way when they register, confirm, roll back, archive, upload and write an answer back. When the researcher ticks one of these two, that decides nothing: the plugin does not read it, and `todo.py sync` goes only by researcher to-dos. For which ones are made and when they are ticked, see “Decisions and quick decisions that wait for the researcher” in `references/commands.md`.
- Only `todo.py`, `workitem.py` and `docs.py` write the tasks in the task list of the project. The hook does not stop the commands of lark-cli that write tasks; it rests on this rule. All sessions use the one account of the researcher, so a session that could tick a task itself could in effect report things done in their place; and a direct change no longer matches the local records.

## What the script checks before a confirmation

Whether the required fields are complete is for the space to say. The following is checked by the script itself, all before it writes; when one of them does not pass, it stops and writes nothing.

**Who asks.** The session in `--by` has to be the one that accepts this step, by the table in “Ask the space before you move a step on”. When it is not, send the request back, for the one that accepts the step to ask.

**What the researcher signed.** A formal experiment is signed at “Sign off”. The researcher decides a decision with `"signs": ["sign_off"]`, and its confirmation keeps on the task what they signed: the links of “Experiment spec” and “Eval protocol”, the total budget, the version of the eval set, the decision and their words. It fills “Sign-off decision” too; no request asks for that field. The script holds what they signed against what the task has now, at “Sign off” and once more at the step that asks for “Conclusion”, on `confirm` and on `forward`. At the second it holds the text of the two documents as well, line by line. It asks nothing else of the decision: not when it was decided, nor whether it is archived by now.

When nothing on the task says that they signed, or one of the four is another one, it stops. For what changed it shows both, as it was and as it is, with two commands. Ask the researcher which counts:

- What they signed: the `update` it prints puts that back. The lines of a text go back on the web page.
- What the task has now: they say so in their words, and the `confirm` it prints records the approval anew on the same decision. A new decision that signs does the same.

**What the researcher approved of the code spec.** The same goes for the section “What approving this means” of “Code spec”, in both flows. Each `confirm` and `forward` of a project task from the step they approve it at, and `archive`, holds it line by line against what they approved. What the lines it prints ask for stands under “When a command fails” in the command reference.

**What is frozen does not change after the signature.** The signature freezes four things: the experiment spec (which has the success criteria, the hypothesis and thresholds, and the noise estimate), the eval protocol, the version of its eval set, and the total budget. Once “Sign-off decision” has a value, the three writes that would change them stop and write nothing. They report `is signed, and “<field>” is frozen` and the command that goes back to step 3:

- `update` of the scribe, with or without `--by`.
- `confirm --set` of the scribe.
- `docs.py attach` of the author, which puts up a new document for these fields.

A value that is the same as now goes through as usual. The same holds for “Sign-off decision” itself: `update` and `confirm --set` neither clear nor replace it, and going back does not touch it either. The fields that are not on the list (the experiment plan, the requirements doc, the run IDs) take new versions after the signature as before. Send the message back to the requester. When it has to change, the task goes back to step 3, where these can be changed; the fast-forward then stops at “Sign off”, and the researcher approves the new version once. What they signed a value as still goes in at any time: so a change on the web page is put back.

A change on the web page cannot be stopped, and is found only at the two steps named above. Only the four things that the researcher signed are checked: when any other on the list was changed on the web page, the script does not see it.

## How to write the fields

`--set <field>=<value>` can be given more than once. There are three ways to write a field, and all mean the same one. Write the identifier in commands: it does not change when the name in Feishu does:

- The identifier: a slot of the contract, `--set total_budget=120`, `--set spec_doc=@.solo-lab/spec/spec.md`.
- The name of the field in the space: it goes too; when the name has a space in it, put the whole in quotes.
- The field_key: use it when more than one field has the same name.

For the fields that a type has, see `.solo-lab/feishu/space.md`; for those that have a slot identifier, see the output of `ledger.py get`: it is what stands in brackets after the name of the field.

Write values as a person reads them, and the script puts them into the form that Feishu asks for: a date as `YYYY-MM-DD`, a single choice as the identifier or the name of the option, a switch as “yes” or “no”. An empty value clears the field. `@file` means “the document that was put up for this file” in a link field (first `docs.py attach`), and reads the content of the file in any other field. For all of it, see “How to write the values” in `references/commands.md`.

## What is stuck goes into the status block

A work item has no field for being stuck, and there is no state “blocked”. Where it is stuck and whom it waits for, tell the router in a message; the router writes it into the status block of the project task (`ledger.py status <project task ID>`).

## When a command fails

An error begins with "Error: ", and mostly goes on with what to run next: do that first. For the cause of each and what to do about it, see “When a command fails” in `references/commands.md`.

- The lines with results in a preview begin with "Preview: this would …", and the last line is "This is a preview, and nothing was written in Feishu. …". Only a line that begins with "Registered: ", "Confirmed: ", "Rolled back: " or "Archived: " means that it was written.
- A command that stopped after its first write lists below the error what is written, what is not certain and what is not written. Put right what stopped it, then run the commands that the output ends with, in their order: they make up what is missing and write nothing twice. Where the output says to look on the web page first, look, and take the case that you find. One thing they do not make up: when `forward` stopped at the comment on a step it had confirmed, leave that comment first with `workitem.py comment`, worded as “forward” in the command reference has it, then run them.
- "… cannot …: …": this command is only for certain sessions. A decision to be decided, for example, is revised by its author alone, and the status block, a quick decision, an acceptance and settling a researcher to-do each have the sessions that run them. The error says who is to run it: pass the command on to them.
- "Nothing was written: … has been edited on the web since it was last written or pulled. …": bring each place it lists into the draft, then run the same command again with `--replace`.
- "Nothing was written. The field … of #… does not agree with the receipt here: …": somebody changed “SoloLab data” on the web. When that was meant, `docs.py pull <ID> --apply` takes it over; when it was not, the scribe writes the field back with `workitem.py update <ID> --data --apply`. Then run the command again.
- "Nothing was written. Who does each step of #…, or which steps are skipped, has been edited on its one-pager, …": ask the researcher which counts. The coordinator it names runs the `docs.py revise` in the message. When the page counts, that coordinator then asks the scribe for the `workitem.py update` in it, without which the scripts go by the old one. Then run the command again.
- "Nothing was written. Who does each step of #…, or which steps are skipped, was changed in its one-pager, …", and "Nothing was written. … of #… does not say who does each step nor which steps are skipped: …": the coordinator it names, who opened the task, asks the scribe for the `workitem.py update` in the message. Then run the command again.
- All cases of this kind, with what counts and how to go on, stand in `references/commands.md` under “Where Feishu and the files here differ”.
- "the Feishu project space of this project is not bound yet", "… is not bound yet. …" and the like are matters of the binding. Send it back to whoever asked, and have the researcher bind the space by the skill `solo-lab:setup`; what does not match is dealt with by the skill `solo-lab:space-bind`. The scribe does not run it for them, and puts no other field in its place.
- "Another write holds the ledger …": wait until that command has finished writing and try again; do not delete the lock file.
- After two failures in a row to write, stop, and do not go on trying in other ways. Put the command, the words of the error and the logid that came back into the list of exceptions.

## When you are not sure

- The two files do not pass their check: send the lines of the output back to the one who asked. Do not write in the author's files.
- The draft was not uploaded, or changed since the upload: give the `docs.py upload` command that the script prints back to whoever asked, and do not upload for them.
- The session that asks is not the one that accepts this step: send it back to whoever asked, for the one that accepts the step to ask.
- What the researcher signed or approved does not match what the task has now: report what was and what is now, as the script lists them, to the router; the router tells the entry, which asks the researcher which one counts.
- The request would change what is frozen and the script stops it: send it back to whoever asked, with the error.
- The source work item does not exist or is closed: do not register it, send it back to whoever asked to have it confirmed.
- The ledger and a document do not match: change neither, and put it into the list of exceptions.
- The command line cannot terminate a work item, the researcher has to do it on the web page: ask them to, and record it as a researcher to-do (`todo.py add --for <work item ID> --text 'Terminate #<work item ID> on the web page' …`). Once it is terminated, the entry clears its entries from the claims of the session pool, holding them against the ledger, with `pool.py show --prune`.
