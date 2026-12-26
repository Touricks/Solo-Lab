# Charter template

A charter is the main document of a Project task in the flow Formal experiment. One project task answers one question. The coordinator that writes it uploads it, and the scribe makes the project task of it.

## How to write it

Write two files of one name in `.solo-lab/packages/drafts/<team>/`: `<draft>.md`, the text, from the template below, and `<draft>.json` beside it, what the scripts need, from the example `charter.json`. Leave out the title, the lines at the top and the sections “Status block” and “Activity log”: the script writes them.

To check the two files, run `python3.12 -I .claude/solo-lab/bin/docs.py upload <draft>.md`. Without `--apply` it writes nothing. It names all that is wrong in the two files, or shows what the document will open with. With `--apply` it uploads them, and the output ends with what comes next.

| Key | What to write | When there is none |
| --- | --- | --- |
| `kind` | `"task"` | required |
| `title` | The name of the task, in a few words that tell it from every other one. Sessions find the task by it | required |
| `short` | What the sessions of the task are called by, in the sidebar and on Feishu: `Quality-<short>`, `Infra-<short>`. 8 Chinese characters or 16 letters at most, no spaces | required |
| `from` | Your session, `"Product-coordinator"` for example: the coordinator that writes this charter. The steps that are the sender's to accept are then accepted by the coordinator of your team. When the researcher proposed the task it is still you; say under “What is known” that they proposed it | required |
| `flow` | `"formal"`. It cannot be changed after the registration | required |
| `source_task` | The ID of the project task this one goes on from, a number | `null` |
| `roster` | Only a task of the flow General says who does each step | `null` |
| `skips` | Only a task of the flow General skips steps | `null` |
| `code_repo` | Only a task of the flow General names its repository here | `null` |

Leave `work_item` and `version` alone once the scripts have written them. To change a charter that is registered, change the two files and run `docs.py revise <ID> <draft>.md --note '<what changed>' --apply`. The link of the document stays the same.

## Template

```markdown
## Goal
<One paragraph: the question this task answers, why now, and who uses the answer. Name the data, the eval sets, the baselines and the versions of the code.>

## Success criteria
<What counts as success, as numbers or as conditions that can be checked, written before there is any result.>

## What is measured, and by what
- Measured: <the method, the model or the configuration in the experiment spec>
- Measured with: <the eval set and its version>
- How we know the measure is right: <what the eval protocol says about scoring, the split and leaks>

## Scope
- Included:
- Not included:
- Stop when: <the point from which on nothing more is put into it>

## Resources
- First estimate of the budget: <a number and its unit, 200 GPU hours for example>
- Result expected by: <run `python3.12 -I .claude/solo-lab/bin/ledger.py took project_task` first: it shows how long the project tasks of this project took. A deadline from outside goes under “Risks and open questions”; do not count back from it>
- When it runs over: <who calls a halt; more budget is for the researcher to decide>
- Execution environment: <“the researcher has yet to confirm it”, or what was decided and the ID of the decision, “Docker on this machine (decision #2140)” for example>
- Computing: <the same: yet to be confirmed, or the ID of the decision>

## What is known
<Where the code, the data, the scoring scripts and the published numbers are that the researcher knows of, and what was tried before. Only the place and a few words on each.>

## Lessons checked
<Run `python3.12 -I .claude/solo-lab/bin/docs.py lesson show` for the lessons of your team, then `docs.py lesson show --index` for those of the others. One line for each that applies: its number, whether you go by it, and why not if you do not. None if none applies.>

## Risks and open questions
<What could make this task fail. What the researcher has not decided yet: “open”, with who settles it and when.>
```

Keep every section, and write None where there is nothing to say. Where the researcher has no answer yet, write “open” and do not fill in one for them.

## Rules

- Write the goal as one paragraph and name what people will mention later: the data, the version of the eval set, the baseline, the numbers of nodes. Then somebody who reads it can tell whether a message without a work item ID belongs to this task.
- A formal experiment answers one question that one frozen evaluation can answer. When the goal turns out to hold two questions, write two charters, with the first task in the `source_task` of the second.
- Write the success criteria before there is any result. They go into the experiment spec at the step “Design experiment”, where the thresholds and the noise estimate are added, and are frozen once the researcher has signed at the step “Sign off”. Here stand their form and the numbers the researcher has settled.
- A baseline is not reproduced in a project task of its own. That is work for one agent: a task session does it and puts the score, the run ID and the version of the scoring script into its delivery doc. When the baseline was reproduced before, the step “Gather context” cites that delivery doc. When it was not, it is mostly handed out at that step, as a same-team request of this task. Write the success criteria relative to the baseline; its run ID and the version of the eval set go into the experiment spec.
- The budget here is a first estimate. The total budget is settled and frozen at the step “Sign off”. The field “Total budget” takes a number alone, so its unit stands here and in the experiment spec.
- The execution environment (this machine, Docker, a cluster) and the computing settle the conditions a paid run depends on. That is criterion 4 of the irreversible actions, and past the threshold it is irreversible. As long as nobody decided it, the coordinator that will use it writes a decision package. Do not narrow it for the researcher here, with “not on the cluster” for example.
- “What is measured, and by what” ties the goal to three documents: what is measured to the experiment spec, what it is measured with to the eval set, and how we know that the measure is right to the eval protocol. They are mostly not written yet: write the question each has to answer.
- “What is known” has only where things are that the researcher knows of. To go through the literature and earlier results is the work of the step “Gather context”.

## Before you hand it in

Hold it against the template: every section is there and none was added, each says what it has to in as few words as it can, and no hint in angle brackets is left.
