# Request package template (coordinator to the task session of its team, or coordinator to the coordinator of another team)

The sender asks the receiver to get one thing done. The receiver answers with a delivery doc. Two relations use this template. They differ in how much the sender settles for the receiver:

| Relation | From → to | What the receiver does | Work item |
| --- | --- | --- | --- |
| Assigned | coordinator → task session of the same team | Writes a plan first (`plan.md`), and starts once the sender agrees to it | Same-team request |
| Cross-team | coordinator → coordinator of another team | Decides whether to take it on, and how to do it | Cross-team request |

An assigned request settles the goals, the acceptance criteria and what the task session may decide alone. A cross-team request settles what is to be delivered and which constraints come from your side. What two teams usually hand each other is in `interfaces.md`, a reference of the skill `solo-lab:packages`.

## How to write it

Write two files of one name in `.solo-lab/packages/drafts/<team>/`: `<draft>.md`, the text, from the template below, and `<draft>.json` beside it, what the scripts need, from the example `request.json`. Leave out the title, the lines at the top and the sections “Status block” and “Activity log”: the script writes them.

To check the two files, run `python3.12 -I .claude/solo-lab/bin/docs.py upload <draft>.md`. Without `--apply` it writes nothing. It names all that is wrong in the two files, or shows what the document will open with. With `--apply` it uploads them, and the output ends with what comes next.

| Key | What to write | When there is none |
| --- | --- | --- |
| `kind` | `"request"` | required |
| `title` | What is to be done, in a few words that tell this request from every other one | required |
| `from` | Your session, `"RnD-coordinator"` for example. A request comes from a coordinator | required |
| `to` | The team that does it: `"product"`, `"alg"`, `"rnd"`, `"infra"`, `"quality"`, `"pmo"` or `"comms"`. Your own team makes it an assigned request, another team a cross-team request | required |
| `source_task` | The ID of the project task that uses the result, a number. No such task yet: open one first, with the skill `solo-lab:charter` | required |
| `raised_by` | The ID of the work item this came out of, for example a request that you took on | `null` |

Leave `work_item` and `version` alone once the scripts have written them. To change a request that is registered and not closed yet, change the two files and run `docs.py revise <ID> <draft>.md --note '<what changed>' --apply`. The link of the document stays the same.

## Template

```markdown
## In short
<One paragraph: what the receiver is to get done, why now, why they are the ones to do it, and what the result is used for.>

## Goals
<Numbered. The delivery repeats them by number.>

## Acceptance criteria
<One a line, each of them something that can be checked, with the evidence that shows it. The sender accepts the delivery by these.>

## Approach
<Assigned: “The receiver writes a plan.” Cross-team: “The receiver decides.” Nothing more.>

## Authority and limits
- May decide alone:
- Must not touch: <files, data, commands, and anything that goes outside>
- Must report: <written as thresholds>

## Standards of this team
<The templates, quality bars and record formats to follow, as links.>

## Resources and deadline
- Limit:
- Deadline: <only a day fixed from outside, when a cluster closes or a paper is due; otherwise None>
- Provided by: <this team, or the team that provides them>

## Decisions that apply
<What was decided before and the receiver cannot change, each with its source.>

## Inputs
<What the receiver gets from you, and when.>

## Delivery
- When: <a date, or what has to happen first>
- The delivery doc contains:
- Evidence: <the sources and run IDs it has to list; when an official score is needed, that the coordinator asks the Quality team for it in a cross-team request>
- Results go to: <the files or directories agreed on; “read-only” when nothing is written>
- Working files go to: <the directories for drafts, the delivery and the evidence; when nothing may be written, how it is handed over>
- Confirm before starting: yes / no

## References
<Links and IDs only.>
```

## Sections by relation

Keep every section that applies, and write None where there is nothing to say. Drop the ones that say so below. Add none. A section that is not in this table is in both relations.

| Section | Assigned | Cross-team |
| --- | --- | --- |
| Approach | “The receiver writes a plan.” | “The receiver decides.” |
| Authority and limits | All three lines | Drop it: the receiver decides that |
| Standards of this team | Write it | Drop it: the receiver goes by the standards of its own team |
| Decisions that apply | Write it | The constraints from your side. Leave out none that binds the receiver |
| Inputs | As links | Say when each of them comes |
| Confirm before starting | no: the plan has a section on how the request was understood | yes |

## Rules

- Do not say how to do it. That decides for the receiver: a task session has no plan left to write, and another team is told how to do its own work.
- Number the goals. When you ask for a confirmation, the receiver goes through them by number. Work that was handed on and understood differently is the failure agents have most when they share work.
- The acceptance criteria and the section “Delivery” go together: what you look at when you accept it has to be in the delivery doc. Say for each criterion what counts as evidence, so that the receiver can answer it line by line.
- An assigned request has all three lines under “Authority and limits”. With “Must report” alone, the task session reports everything. With “May decide alone” alone, things beyond the limit are done without a word.
- Write what must be reported as a threshold: “one AUC is more than 0.002 away from the mean of the other four”, not “anything unusual”.
- Give the source of each decision that applies: the ID of the decision, or the version of the document that was signed. In a cross-team request hand over every decision that binds the receiver. Otherwise they fill the gap with what they suppose.
- Both relations say where the results and the working files go. For another team this settles where things are put, not how they work or who has access. Do not drop the two lines.
- A rule that binds a team does not reach the others through that team. “The eval protocol is read-only” binds Engineering, so the coordinator of Algorithm sends it to the coordinator of Infrastructure directly.
- A request that came out of what the advisor said gives the link of the Advisor cross-reference and the number of the point under “References”. It does not copy what the ledger has.
- Assigned: there is no confirmation of its own. The sender agrees to the plan, and that is the start.
- Cross-team: the receiving coordinator says how they understood the goals and what they take on, asks the scribe to confirm the step “Pick up”, and tells the sender. `ledger.py next <ID>` shows what the step asks for.
- When a goal goes against the receiver's own standards, they still take the request on, and say which goals they accept, which they do not, and why. When they can take on none of it, they ask the scribe to roll it back to the step “Raise” with the reason, and it is the sender's again. What the two cannot settle goes to the researcher in a decision package.

## What each team writes

### Assigned

| Team | Goals and acceptance criteria | Standards of this team | Authority and limits, as they mostly are | The delivery doc contains |
| --- | --- | --- | --- | --- |
| Product | The research question at hand; the requirements doc covers the users, the state today, what counts as success, when to stop, and the pilot | The template of the requirements doc | May choose whom to study and in which order; reports a change of what counts as success | The draft of the requirements doc, the state today with its evidence, the outcome of the pilot, each with its sources |
| Algorithm | The hypothesis; the version of the experiment spec that was signed | How experiments are designed: the cheapest one that can refute the hypothesis comes first, every variant goes into the ledger | May change direction and add or drop ablations within the resource limit; reports a change of the spec | What was refuted, the mechanism, where it holds, what changed in the judgement, what the spec needs changed |
| Engineering | What is to be built, and which part of the spec each piece answers | The code style, the format of the run records, the list of shared components | May choose how to build it and how to split it; hands a change of the environment to Infrastructure | How the pipeline runs, a sample of the run records, what was used, the technical debt |
| Infrastructure | The quota of the project, the checklist of the precheck before a start | The permission policy that was signed | May change scheduling and caching; reports every change of permissions | What was used, the tool failures by kind, the tool wrappers that were changed, a record of what went beyond its permissions |
| Quality | The eval set to build or to audit, what the eval protocol has to say, the official scores to run | The parts of the eval protocol and of the evidence standard that apply | May score more often and add red-team checks; reports a change of the eval protocol or of the evidence standard | What the audit of the eval set and of the scoring script found, the official scores with the run ID of each |
| PMO | What the structure of the ledger and the routing rules apply to | The field conventions of the work items, the document templates | May choose the order in which things are handed out; a change of fields or templates is a change of the organization's rules | The critical path, what is blocked and how often, the handoffs that failed |
| Comms | What the material is for: a regular update, a decision, or resources; who reads it. For long material also which sections, the outline and the alignment table | The material template, the list of what this reader cares about | May arrange the material; every conclusion is held against the official scores and the conclusions in the ledger | The draft (long material section by section, as planned), the work item behind each conclusion, where the promises to the advisor stand |

### Cross-team

| From | Usually to | Goal | The constraints from your side, under “Decisions that apply” |
| --- | --- | --- | --- |
| Product | Algorithm | What users count as success, for the experiment spec to meet | The thresholds of success in the requirements doc, when to stop, “the change passes a code review” |
| Algorithm | Engineering | The search pipeline, the format of the run records, how often runs are repeated | The version of the experiment spec; the target metric, the total budget, the resources in the experiment plan and the eval protocol must not change |
| Algorithm | Infrastructure | The constraints that the environment has to enforce | The eval protocol is read-only; the resource meter covers the whole run; the outer loop does not see the test set |
| Engineering | Infrastructure | New resources, mounts and tools | The format of the run records; the storage that resuming a run needs |
| Algorithm, Engineering | Quality | Build and freeze the eval set, check the thresholds, run the official scores (the steps “Design experiment” and “Official run” of a formal experiment) | The version of the eval set and of the experiment spec; the official set is run once a round |
| Quality | The team where the problem was found | What follows from it, a change of the spec for example: the split by time moves out of what may be changed | The problem in the audit, and its evidence |
| Comms | PMO | The ledger queries and fields the material needs | The material template |
| Any team | PMO | A new field, a new template, a new ledger query | How this team works |
| Infrastructure | PMO | The work item fields that the precheck before a start reads | The permission policy |

## Before you hand it in

Hold it against the template: every section is there and none was added, each says what it has to in as few words as it can, and no hint in angle brackets is left.
