# How the ledger is built

> Which flows there are, how their steps are ordered, who accepts each step, which fields it requires and which fields there are: all that is in the Feishu space, the scripts read it when they run, and it is not copied here. Here is only what does not change with the space: the types of work item and the main document of each, the slots, the node tree of the knowledge base. The table under “Types of work item” and the beginning of “Where documents go” are made by `orgspec.py show work-items` and `orgspec.py show docs-tree`. The tables of slots are listed from the contract `orgspec/contract.json` and the terms `orgspec/terms.en.json`; when the contract changes, the contract counts.

## Types of work item

| Work item type | Main doc | Answers that hang under it | Who creates it |
| --- | --- | --- | --- |
| Project task | The charter | none | Scribe |
| Same-team request | Request package | Delivery doc | Scribe |
| Cross-team request | Request package | Delivery doc | Scribe |
| Decision | Decision package | none | Scribe |
| Researcher to-do | The background doc of the researcher to-do | none | The session that raises it (todo.py) |

- One package is one work item. To register a request package, a decision package or a charter is to make a new work item of the matching type, and the document its author put up is its main document. A delivery is an answer and makes no work item: its link goes into the field “Delivery doc” of the request it answers. Each of them is written as two files, the text and the data file; which work item a draft becomes goes by the data file (`commands.md`, “The data file” and “register”).
- Project tasks are the main line, and a space can have several. A type can have more than one flow, picked when the work item is made; in the reference template a project task has two, formal experiment and General, and the other three types have one each. A task of the flow “General” is called a general task here.
- A request or a decision points to a project task with “Source task”. What a request or a decision came out of (`raised_by`) stands at the top of its document alone. A project task's own “Source task” is the project task it goes on from, empty when there is none.
- All four types are flows of steps. Each flow ends with the step “Archive”, which the scribe confirms, and “Archived” is the only normal last state. The state for terminated work items that Feishu itself has is no step: the command line cannot do it, the researcher has to do it on the web page.
- There is no state “blocked” and no field to record one. Where something is stuck and whom it waits for goes into the status block of the project task and into messages; the router keeps the status block.

## Where to look up the flows and fields of this project

| What you want to know | Where to look |
| --- | --- |
| Which step a work item is at now, who accepts it, what is still missing | `python3.12 -I .claude/solo-lab/bin/ledger.py next <work item ID>`. It reads Feishu when it runs, and it is what counts |
| Which steps each flow has, with who accepts each and what it requires | The section “Flows” of `.solo-lab/feishu/space.md`, or `python3.12 -I .claude/solo-lab/bin/space.py show --target . flows` |
| Which fields and options, roles and states a type has, and what is required when one is made | The section of this type in `.solo-lab/feishu/space.md`, or `python3.12 -I .claude/solo-lab/bin/space.py show --target . fields` |
| How the flows of a project task compare, and the rules for moving it on | `.solo-lab/org/phases.md` |
| Which object of the space each slot of the contract is bound to, and what is missing | `.solo-lab/feishu/binding.md`, or `python3.12 -I .claude/solo-lab/bin/space.py show --target . binding` |
| When the snapshot was read | The time of reading at the top of `.solo-lab/feishu/space.md` |

- `.solo-lab/feishu/space.md` and `space.py show` both read the snapshot `.solo-lab/feishu/space.json`. After the configuration of the space changed it has to be read again, with the skill `solo-lab:space-read`.
- A flow can be read only from a work item. While a flow has none, the snapshot does not have its steps: read the space again once the first is registered. `ledger.py next` does not have this limit, it reads the steps of the work item itself.

## Slots

What the scripts have to handle by its meaning is called a slot: which type is the main line, which field has the link of the main document, who accepts this step, which state counts as archived. The slots are listed in the contract `orgspec/contract.json`, with a copy in the project at `.claude/solo-lab/orgspec/contract.json`, by their identifiers in English alone. Which type, field, role and state of this space each slot stands for is recorded in `.solo-lab/feishu/ids.json` of the project; that is called the binding.

Fields that are no slots the scripts read and write by their name in the space; flows and steps are read each time. So the template can add fields and change flows and required fields without a change to the plugin, as long as the slots are all there. When slots are added or taken away, `contract_version` goes up by one.

In commands write the identifier of the slot, such as `--set main_doc=…`; the name of the field in the space goes too, and means the same field.

### Slots for types

| Slot | Name | Field slots | Role slots | State slots |
| --- | --- | --- | --- | --- |
| `project_task` | Project task, the main line | 21 | 9 | 1 |
| `same_seq` | Same-team request | 6 | 3 | 5 |
| `cross_request` | Cross-team request | 6 | 3 | 6 |
| `decision` | Decision | 6 | 2 | 3 |

### Slots for fields

| Slot | Name | Kind | Options the scripts need | Types that have it | What the scripts do with it |
| --- | --- | --- | --- | --- | --- |
| `sender` | From | single choice | Product, Algorithm, Engineering, Infrastructure, Quality, PMO, Comms, Researcher | Project task, Same-team request, Decision, Researcher to-do | Filled with the team of the sender at registration; the session name is only in the receipt. The role “Issuer” is the coordinator of this team. `--sequence` filters queries by it. “Researcher” is used only for the researcher to-dos that the researcher adds |
| `main_doc` | Main doc | link |  | all four | The link of the main document that the author put up, filled in at registration; reading the status block, adding to the Activity log and archiving all find the document by it |
| `source_item` | Related work item | one line of text |  | Researcher to-do | The work item that the to-do holds up, written when it is made |
| `task_ref` | Source task | one line of text |  | Project task, Same-team request, Cross-team request, Decision | To check whether the decision that approves a roll-back is one of this project task. On a project task: the one it goes on from, written at registration when its `source_task` names one; `trace` follows it |
| `delivery_link` | Delivery doc | link |  | Project task, Same-team request, Cross-team request | Once the one that took it on has put the delivery up, `reply` writes its link here. `reply` never writes the one of a project task |
| `from_sequence` | From | single choice | Product, Algorithm, Engineering, Infrastructure, Quality, PMO, Comms | Cross-team request | Filled with the team of the sender at registration; the role “Issuer” of a cross-team request goes by it |
| `to_sequence` | To | single choice | Product, Algorithm, Engineering, Infrastructure, Quality, PMO, Comms | Cross-team request | The role “Assignee” of a cross-team request goes by it; `--sequence` filters by it |
| `eval_protocol` | Eval protocol | link |  | Project task | On the list of what is frozen: no script changes it after the signature |
| `spec_doc` | Experiment spec | link |  | Project task | On the list of what is frozen: no script changes it after the signature |
| `total_budget` | Total budget | number |  | Project task | On the list of what is frozen: no script changes it after the signature |
| `freeze_signoff` | Sign-off decision | one line of text, the signature field |  | Project task | The decision by which the researcher signed; its confirmation fills it. Once it has a value, as long as step 3 is finished, the scripts change neither it nor the fields on the list of what is frozen. Going back does not touch it |
| `conclusion` | Conclusion | single choice |  | Project task | Before the step that asks for it is confirmed, what the researcher signed is held against what the task has now |
| `requirements_doc` | Requirements doc | link |  | Project task | The document of a step, filled when the step is confirmed |
| `context_doc` | Context doc | link |  | Project task | Same |
| `experiment_plan` | Experiment plan | link |  | Project task | Same. Not frozen: a new version can replace it after the signature |
| `smoke_run_id` | Smoke run ID | one line of text |  | Project task | Filled when the step that requires it is confirmed |
| `run_ids` | Run IDs | one line of text |  | Project task | Same |
| `conclusion_doc` | Conclusion doc | link |  | Project task | The document of a step. The card `settled` prints links to it |
| `next_tasks` | Next tasks | one line of text |  | Project task | The project tasks that go on from this one |
| `code_spec` | Code spec | link |  | Project task | The document that says what the code must do |
| `code_plan` | Implementation plan | link |  | Project task | How the code will be written, and why that way |
| `code_tasks` | Task list | link |  | Project task | The code work, one small task after another |
| `code_review` | Code review doc | link |  | Project task | What the review of the code found |
| `decided_text` | Decision text | several lines of text |  | Decision | The researcher's words, written when “Decide” is confirmed; `settled` prints them |
| `decision_status` | Decision status | single choice | PROPOSED, ACCEPTED, SUPERSEDED, DEPRECATED | Decision | Whether the decision still counts. The scripts alone write it. A decision that signs has to be “ACCEPTED” |
| `script_data` | SoloLab data | several lines of text |  | Project task, Same-team request, Cross-team request, Decision | What only the scripts read, as JSON: the keys of the data file that they need later, and what they add (`commands.md`, “The data file”). They write it whole; it takes no `--set` |

For a single-choice field with nothing under “Options the scripts need”, the options are as the space has them.

### Slots for roles

The role of a step is who accepts it and signs that it passes. It has to be one of the eleven below, exactly one for each step. By it, the scripts tell who may ask the scribe to confirm or roll back the step.

| Slot | Name | Who it stands for | Types that have it |
| --- | --- | --- | --- |
| `product` | Product | The coordinator of the Product team | Project task |
| `alg` | Algorithm | The coordinator of the Algorithm team | Project task |
| `rnd` | Engineering | The coordinator of the Engineering team | Project task |
| `infra` | Infrastructure | The coordinator of the Infrastructure team | Project task |
| `issuer` | Issuer | The coordinator of the team in the field “From” of the work item | Project task, Same-team request, Cross-team request |
| `assignee` | Assignee | Of a same-team request a task session or the coordinator of the team in “From”, of a cross-team request the coordinator of the team in “To” | Same-team request, Cross-team request |
| `maker` | Maker | The coordinator of the team that does the work of a General task, as the task's roster names it | Project task |
| `reviewer` | Reviewer | The same, for the team that reviews it: never the Maker's | Project task |
| `publisher` | Publisher | The same, for the team that ships it | Project task |
| `researcher` | Researcher | The researcher in person | Decision |
| `scribe` | Scribe | The scribe | all four |

### Slots for states

The queries have to know which states count as to be decided, to be accepted and archived, so these few are bound by name. Any other state the scripts only show by its name in the space.

| Type | State slots |
| --- | --- |
| Project task | Archived (`archived`) |
| Same-team request | To start (`queued`), In progress (`doing`), To accept (`verifying`), Delivery accepted (`accepted`), Archived (`archived`) |
| Cross-team request | Returned (`returned`), To pick up (`waiting`), In progress (`doing`), To accept (`verifying`), Delivery accepted (`accepted`), Archived (`archived`) |
| Decision | To decide (`pending`), To carry out (`decided`), Archived (`archived`) |

### The rules for flows in the contract

| Rule | What it says |
| --- | --- |
| The archive step | Each flow has exactly one last step; the scribe accepts it, and once it is finished the state is “Archived” |
| The signature | What the researcher signed is kept in “SoloLab data” of the task (`approved.sign_off`): the links of “Experiment spec” and “Eval protocol”, the total budget, the version of the eval set, the decision and their words. “Sign off” is confirmed when the task has the same now |
| What is frozen | The list: the experiment spec, the eval protocol, the total budget, and the version of the eval set in “SoloLab data”. When “Sign-off decision” has a value and step 3 “Design experiment” is finished, `update`, `confirm --set` and `docs.py attach` do not change them, nor “Sign-off decision”; to change them, first go back to step 3. Before the step that requires “Conclusion” is confirmed, the four that were signed are held against what is there now once more, and what was changed on the web page stops here |
| Going back | Any flow, without a decision: `rollback --to <step> --reason <why> --by <session>`, for a project task with `--keep` for the steps that are not done again. Their values stay, those of the steps done again are cleared, “Sign-off decision” stays. Then `forward` confirms up to the first step that is done again, and stops at “Sign off” when something that was signed has changed |
| Closed states | “Delivery accepted”, “Archived”, and the state for terminated work items that Feishu itself has. By it the router tells whether a message can still go on under this work item |

## Where documents go

The knowledge space of a project has 7 nodes at the top: “Project tasks”, “Constraints”, “API docs”, “Releases”, “Lessons”, “Researcher to-dos”, “Archived tasks”.

Each project task has 7 of its own under its main document: “Requirements”, “Specs”, “Plans and tasks”, “Decisions”, “Handoffs”, “Working notes”, “Results”.

A session puts its documents up itself, and the script picks the place:

| Document | Under |
| --- | --- |
| One-pager or Charter | “Project tasks”, at the top |
| Request package | “Handoffs” |
| Delivery doc | “Handoffs”, under the request that it answers |
| Decision package | “Decisions” |
| Quick decision | “Decisions” |
| “Requirements doc” of a project task | “Requirements” |
| “Context doc” of a project task | “Requirements” |
| “Experiment spec” of a project task | “Specs” |
| “Code spec” of a project task | “Specs” |
| “Eval protocol” of a project task | “Specs” |
| “Experiment plan” of a project task | “Plans and tasks” |
| “Implementation plan” of a project task | “Plans and tasks” |
| “Task list” of a project task | “Plans and tasks” |
| “Code review doc” of a project task | “Handoffs” |
| “Delivery doc” of a project task | “Results” |
| “Conclusion doc” of a project task | “Results” |
| Working note | “Working notes” |
| Report | “Results” |
| Handoff notes | “Handoffs” |
| Background of a Researcher to-do | “Researcher to-dos”, at the top. It stays there |
| Lesson | “Lessons”, at the top |

- What turns on the researcher's taste, or on something only they know, and takes no Decision package, goes into a quick decision, one for each matter, under “Decisions” of the project task it names. It is no work item and not in the decision queue. The researcher's answer is written into the same document. Only one that is promoted afterwards is registered as a Decision: its Decision package goes under the same node, and the quick decision stays where it is.
- What one project task learned and the others can use goes under Lessons: “To approve” and “Rejected”, and for each team that has one “<team> lessons”. The document of the node itself is an index that a script writes. `docs.py lesson` writes the entries. One goes in only after the researcher has said so, and none is a work item.
- When a project task is archived, its main document moves under Archived tasks with everything below it. The nodes themselves are moved, so every link stays. Requests and decisions are in the nodes of their task: archiving one of them moves nothing.
- One Request package covers one set of acceptance criteria, not one run. Runs are told apart by their run IDs.

On a request the work plan (`docs.py attach`) and working notes (`docs.py page`) go under its main document, and so do working notes on a decision. With `--field` a working note goes under the document in that field. Once the scribe has filled a field with a next version, the version before it goes under the one in the field. An advisor cross-reference is a working note of the project task that it is closest to.

The title of a main document is `<kind> (<session>): <title>`. After the registration its author runs `docs.py relink`, which makes it `#<ID> | <kind> (<session>): <title>`.

The keys below are what `docs.py ensure-node <key>` takes and what `.solo-lab/feishu/ids.json` has. The nodes of a project task have no key: its registration makes them and keeps their links in its receipt.

```text
Knowledge space
├─ Project tasks      project_task
├─ Constraints         constraints
├─ API docs            api_docs
├─ Releases            releases
├─ Lessons             lessons
├─ Researcher to-dos   todo
└─ Archived tasks      archive
```
