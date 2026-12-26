# Advisor cross-reference template (Comms-coordinator → the router)

When a letter of the advisor comes, the entry copies the words into a file (“Speaker: advisor” on the first line) and gives it to the router, which gives it to Comms-coordinator for one Advisor cross-reference. It splits the words into points, lists for each point the related work items in the ledger, their present state and the sentences that state the facts, and then says where the words and the ledger do not match. It goes into “Working notes” of the project task it bears on most. The router passes the words and the link of the cross-reference on to the coordinators of the teams concerned, who cite the cross-reference in their packages and need not look things up in Feishu Project again, and the entry uses it to talk with the researcher.

A cross-reference only sets out facts. It is no task package: no work item is made for it. Whether the advisor is right, which experiment to do, which team should get it and whether to change the ledger do not go in.

## Where to look

Each command is written as `python3.12 -I .claude/solo-lab/bin/ledger.py <subcommand>`.

| What you look for | Command |
| --- | --- |
| The words of the advisor | The file named in the 【Advisor cross-reference】 of the router; read it in the project directory |
| The project tasks, and the step each has come to | `query tasks`, `next <project task ID>`, `status <project task ID>` |
| Decisions that are settled, tasks with a conclusion, and the conclusions word for word | `settled --task <project task ID>` or `settled --keyword <word>`; for the words themselves add `--cards <ID,ID>` |
| Pending decisions | `query queue` |
| Frozen items | The experiment conditions that are fixed, in `status <project task ID>`; the fields of the signature, in `get <project task ID>` |
| Requests under way | `query open`, `query cross` |
| What is still open under one task | `query task:<task ID>`: the open requests and decisions under it |
| Earlier cross-references, and the promises to the advisor | Among the working notes listed at the end of `get <project task ID>`, those with “Advisor cross-reference” in the title: read their “New promises”. For a promise that a work item is seeing to, `get <ID>` says how far it is |

## Template

```markdown
# Advisor cross-reference: <the letter in one sentence>

- File with the words: <path of the file the router gave you>
- Project task: #<project task ID> (the cross-reference goes into its “Working notes”; while the space has no project task write “none yet, kept locally”, and put the task here before you hang it there)
- Ledger read on: <YYYY-MM-DD HH:MM>

## The words

<Copied from the file, not a word changed. When the researcher passed them on, say “passed on by the researcher” and the date.>

## Points

1. <One sentence, in the advisor's terms>. The words: “<the sentence of theirs that it comes from>”
2. <the same>

## Point by point

### Point 1

| Work item | State now | Link |
| --- | --- | --- |
| <type> #<ID>: <name> | <For a project task the number of the step it is at and the team that accepts it; for a decision the first sentence of what was decided; for a request its state and deadline> | <link of the main document or the conclusion doc> |

- “<the sentence that states the fact>” (<where it stands: the conclusion doc, the status block or the decision text of #ID>)
- Promises to the advisor: <promises about this point that earlier cross-references recorded, each with the cross-reference it comes from; one that a work item is seeing to also with its ID and how far it is; “None” if there is none>

### Point 2

<The same. When nothing is found write “Not found in the ledger”, and put the commands you looked with into the next section.>

## Conflicts and gaps

- Point <N>: the advisor says “<the words>”, <which place of #ID> says “<its sentence>”.
- Point <N>: <what> was not found in the ledger; looked with `<command>`.

<“None” when there are neither.>

## New promises

- “<the words>”: what is to be handed over, and when. Whether the ledger has one like it (#ID).

<“None” if there is none.>
```

## How to fill it in

- Copy the words as they are. For each point quote the sentence it comes from and do not put it in words of your own; when one sentence has several matters in it, make several points.
- At most 5 work items for each point, the most related first.
- Take the sentences with the facts from the source, in quotation marks, and say where they stand. Do not sum them up and do not comment on them.
- A conflict is only where the facts do not match: numbers, dates, a design that is settled, a frozen item, a promise that was made. Write it as “the advisor says …, #ID says …”, with the sentence and its source on both sides. Do not write who is right, nor what to do about it.
- A gap is something the advisor mentions that has no source in the ledger, such as data, a document or an agreement they speak of.
- What the advisor asks for, with a deliverable or a time to it, goes into “New promises” as they said it. A promise that an earlier cross-reference recorded goes under the point it is about, with the cross-reference it comes from; one that a work item is seeing to also has the ID and its present state.
- Suggest no experiment design, do not say which team should get it, do not change the ledger, and send no request package to another team to ask how things are.
- One letter gets only one. When a link or a state in it is wrong, correct it in place as version 2: change the file, then run the same `docs.py page` command again, with what you changed in `--note`. New questions that the entry or the Product team has later they look up themselves.
- Put it into “Working notes” of the project task it bears on most: `docs.py page <project task ID> <file> --note 'Advisor cross-reference' --apply`. While the space has no project task, keep the file in `.solo-lab/packages/drafts/comms/`; once the first project task is registered the router reminds you to hang the cross-reference under it.
- The ledger keeps changing: “Ledger read on” is the time at which you read it.
- The title begins with “Advisor cross-reference:”.

## Example

The project, the work items and the numbers below are made up and only show how to write one.

```markdown
# Advisor cross-reference: the conclusion on data augmentation, and the next round

- File with the words: .solo-lab/packages/drafts/pmo/researcher-20260314-2030.md
- Project task: #3050
- Ledger read on: 2026-03-14 20:40

## The words

Passed on by the researcher, after the group meeting of 2026-03-14:
“I have looked at the augmentation round. The validation set went up by 0.4 points, but the three seeds already vary by 0.5, so this does not count as working. In the next round run cropping and color jitter apart, or nobody can say which of them did it. Give me a learning curve before the end of the month.”

## Points

1. The gain is smaller than the variation between seeds and does not count as working. The words: “The validation set went up by 0.4 points, but the three seeds already vary by 0.5, so this does not count as working.”
2. Run cropping and color jitter apart. The words: “In the next round run cropping and color jitter apart, or nobody can say which of them did it.”
3. A learning curve before the end of the month. The words: “Give me a learning curve before the end of the month.”

## Point by point

### Point 1

| Work item | State now | Link |
| --- | --- | --- |
| Project task #3001: what data augmentation does to the accuracy on the validation set | Archived, conclusion “Supported” | https://example.feishu.cn/wiki/wikExample3001 |

- “The accuracy on the validation set is 91.2, 91.5 and 91.7 for the three seeds, on average 0.4 above the baseline.” (the conclusion doc of #3001)
- “Threshold: an average gain of no less than 0.3 points.” (the spec of #3001, section “Hypothesis and thresholds”, signed by the researcher on 02-20)
- Promises to the advisor: None

### Point 2

| Work item | State now | Link |
| --- | --- | --- |
| Project task #3050: what each augmentation contributes (general task) | Step 5, “Build”, accepted by Algorithm | https://example.feishu.cn/wiki/wikExample3050 |
| Cross-team request #3070: make each augmentation a switch in the configuration | In progress, taken on by Engineering, due 03-18 | https://example.feishu.cn/wiki/wikExample3070 |

- “This batch runs two conditions: no augmentation, and cropping together with color jitter.” (the status block of #3050)
- Promises to the advisor: None

### Point 3

| Work item | State now | Link |
| --- | --- | --- |
| Project task #3050 | The delivery doc is due 03-28 | https://example.feishu.cn/wiki/wikExample3050 |

- A learning curve was not found in the ledger.
- Promises to the advisor: “One page for the advisor within a week after the results of each round.” (recorded in the cross-reference of 02-20; #3090 is seeing to it, the page for #3001 was handed over on 03-05)

## Conflicts and gaps

- Point 1: the advisor says that a gain of 0.4 does not count as working. The spec of #3001 has the threshold “an average gain of no less than 0.3 points”, and the conclusion doc says “Supported” by that threshold; the spec does not say how to take the variation between seeds into account.
- Point 2: the advisor says to run cropping and color jitter apart. The status block of #3050 says “This batch runs two conditions: no augmentation, and cropping together with color jitter”; no condition has only one of them.
- Point 3: a learning curve was not found in the ledger; looked with `settled --task 3050` and `query task:3050`.

## New promises

- “Give me a learning curve before the end of the month”: one learning curve, before the end of month 3 (March). The ledger has none like it.
```
