---
name: spec
description: Write and sign the documents of a formal experiment: the requirements doc at step 1 “Clarify requirements” (Product-coordinator), the context doc at step 2 “Gather context”, the experiment spec at step 3 “Design experiment” (Alg-coordinator, with the eval set and the eval protocol of Quality-coordinator), the experiment plan at step 4 “Finalize plan”, the researcher's signature at step 5 “Sign off”, and how things change after it. Use it when the researcher says, in any language, “write the requirements doc”, “write the context doc”, “build the eval set”, “set the eval protocol”, “set the hypotheses and thresholds”, “write the experiment plan”, “how is the metric chosen”, “how is the dataset split”, “how is the eval data versioned”, “can it change after the signature” or “run another round”. “write the spec” goes by the task at hand: this skill for a formal experiment, solo-lab:general-task for a general task. With no task at hand, ask which one is meant. A charter is written with solo-lab:charter.
---

# Requirements, context, experiment spec, eval protocol and experiment plan

A formal experiment is kept honest by its measurement. What counts as success is written down before there is a result, and the researcher signs it. The official score comes from the quality team alone, on the frozen eval set. The conclusion goes by the thresholds that were signed, and by nothing else.

| Step | Name | Accepted by | With | What is written |
| --- | --- | --- | --- | --- |
| 1 | Clarify requirements | Product-coordinator | | The requirements doc, `.solo-lab/spec/requirements.md` |
| 2 | Gather context | Alg-coordinator | | The context doc, from `assets/context.md`. Its last section is a table with the inputs for the spec |
| 3 | Design experiment | Alg-coordinator | Quality-coordinator builds the eval set, writes the eval protocol and checks the thresholds | The experiment spec, `.solo-lab/spec/spec.md`; the eval protocol, `.solo-lab/spec/eval-protocol.md`; the total budget |
| 4 | Finalize plan | Alg-coordinator | | The experiment plan, from `assets/plan.md`. When new code is needed also “Code spec”, “Implementation plan” and “Task list” |
| 5 | Sign off | Alg-coordinator | The researcher signs, once | One decision package |

- What a step requires is what the space says: `python3.12 -I .claude/solo-lab/bin/ledger.py next <project task ID>`. The steps of the flow are in `.solo-lab/org/phases.md` of the project.
- The question, the goal and the first wording of the success criteria are in the charter. These documents refer to it and do not repeat it.
- When another team is needed, the coordinator that accepts the step sends it a cross-team request. A step is not split into parallel ones.
- Write the documents locally. Whoever wrote one puts it up: `python3.12 -I .claude/solo-lab/bin/docs.py attach <project task ID> <field> <file> --apply`. It goes under the charter, and the command prints its link. Then ask the scribe for the step with a 【Registration request】: which step of which task, your session name, and `<field>=@<file>` for each document. A file that was changed since has to be attached again. For work a task session did, give the link of its delivery doc once you have accepted it.

## Who writes, and where

- The coordinator that accepts the step writes with this skill. Quality-coordinator uses it for the eval protocol, once the cross-team request is there.
- The researcher may open the session of that coordinator and talk to it. What they settle there the coordinator writes into a decision package with `"channel": "researcher"`, uploads it, has the scribe register it and confirm “Decide”, and tells the router. What is not in the ledger was not decided.
- In a turn that another session started, ask the researcher nothing. Put the question into a decision package, have it registered, and hand it to the router with 【Decision needed #ID】.

## How to write

The project has a draft of the three documents in `.solo-lab/spec/` from the day it was set up. The context doc and the experiment plan are written anew from `assets/`. Before the requirements doc and the experiment plan, read the lessons: `python3.12 -I .claude/solo-lab/bin/docs.py lesson show` for your own team, `docs.py lesson show --index` for the others. What applies goes into the section on lessons.

1. **Look first, then ask.** Before writing, read what can be read: the charter, the folders and entry points of the code, the scoring scripts, the data files and their size, the git history, earlier runs. For eval data outside the project folder find out which system has it, its ID and its present version. `references/questions.md` says for each section what to find out and where to look.
2. **Write the draft** under the headings of the template. Every number and every claim ends with where it comes from:
   - [confirmed by the researcher]: the researcher said it or confirmed it.
   - [found: <path or command>]: found in the code, the data or the system that holds the data.
   - [guess, to be confirmed]: not found and not asked yet. Do not make it look certain.
3. **Ask only what cannot be found.** Turn the lines marked [guess, to be confirmed] into questions, three to five at a time, each with your guess and the reason for it. No long questionnaire, and nothing the code answers.
4. **Ask for the signature once no line is marked [guess, to be confirmed].**

## Step 1: the requirements doc

Product-coordinator writes `.solo-lab/spec/requirements.md`: the problem and who has it, how it is done today and how well, what counts as success, what must not change, when to stop, how it will be tried out. What counts as success has to agree with the charter; when it changes, the charter changes first.

It is not signed and not frozen: it takes a new version at any time. Ask the scribe for the step with `requirements_doc=@.solo-lab/spec/requirements.md`. A task that goes on from another and needs nothing new gives the link of the earlier one.

## Step 2: the context doc

Alg-coordinator writes it from `assets/context.md`: what is known about the question, what was tried, which code can be used as it is. It ends with a table of six lines, the inputs for the spec: baseline, thresholds, noise, number of runs, unit cost, eval set. Each has a suggested value and where it comes from. A task session may gather the material, by a same-team request.

**The baseline.** It comes from the delivery doc of the task session that reproduced it, with the score, the run ID and the version of the scoring script. To reproduce something is work for one agent and no project task of its own: Alg-coordinator sends a same-team request at this step, with this task as its `source_task`. When it was reproduced before, cite that delivery doc. As long as there is no run of ours, write the published number and where it was published.

Ask the scribe for the step with `context_doc=@<file>`. Alg-coordinator sends the table back when it is of no use for the spec.

## Step 3: the experiment spec, the eval set and the eval protocol

This step settles everything the signature freezes. Alg-coordinator writes the spec and gives the total budget. The eval set and the eval protocol are the work of the quality team.

**Eval set and eval protocol.** Alg-coordinator sends Quality-coordinator a cross-team request for both.

- The eval set has a dev part and a test part. Whoever runs the experiment touches dev alone. The quality team holds test, and runs it once in each round. How it is split stands in the eval protocol.
- The eval protocol, `.solo-lab/spec/eval-protocol.md`, says which data, where it is and in which version, how it is split and who sees what, how a candidate is run, how it is scored, how often, and what evidence an official score needs. What can be a script is a script, or data and configuration in a fixed version; the protocol points to it.
- To freeze is to fix the version: a checksum or a fixed version number for each file, and one version for the whole eval set.
- Quality-coordinator puts the protocol up together with that version: `python3.12 -I .claude/solo-lab/bin/docs.py attach <project task ID> eval_protocol .solo-lab/spec/eval-protocol.md --eval-set-version <version> --apply`. The version goes into “SoloLab data” of the task with the link. Its delivery names both.
- The protocol stays as it is while candidates are improved. The quality team proposes a change, and the researcher signs it.

**The experiment spec.** Alg-coordinator writes `.solo-lab/spec/spec.md` from the table at the end of the context doc. It holds what is frozen, and nothing on how the work is done:

| Section | What it says |
| --- | --- |
| Success criteria | What counts as success, as numbers or as conditions that can be checked. They come from the charter |
| Metric | Which metric, on which split, and how several seeds make one score. As the eval protocol has it |
| Hypothesis and thresholds | The claim this task tests, in one sentence that a single evaluation can settle. The number for Supported, for Not supported and for Inconclusive |
| Noise estimate | The variance of the baseline, or how often each result is repeated. A threshold without it is easily met by chance |
| Total budget | The number and its unit. How it is divided stands in the plan |
| Baseline | The run ID and the version of the eval set it was run on, or the published number and its source |

Every number says where it comes from.

**Quality-coordinator checks the thresholds** and the noise estimate against the eval protocol, on the same request or on one more, and delivers what it found. When the two teams do not agree, the researcher decides, by a decision package.

**Finish the step** with the three things it takes: `spec_doc=@.solo-lab/spec/spec.md`, `eval_protocol=@.solo-lab/spec/eval-protocol.md`, `total_budget=<number>`. A task that goes on with the eval set of an earlier one attaches the same protocol with the same version.

## Step 4: the experiment plan

Alg-coordinator writes it from `assets/plan.md`: how this round is run, inside what the spec fixes. What may be changed, what is paid for and how it is counted, how candidates are found, which variants run against what, in which order, on which seeds, and what has to hold before the next stage begins. The cheapest run that could prove the hypothesis wrong comes first. The stages together cost no more than the total budget.

- When new code has to be written, three more documents go up at this step: `code_spec`, what the code has to do and what the researcher approves of it; `code_plan`, how it is built; `code_tasks`, the list of tasks. Alg-coordinator writes them from the templates of `solo-lab:general-task`, in `tasks/<work item ID>/`. `attach` takes `code_spec` with `--approves <file>` and without a cap: the total budget is the cap. RnD-coordinator reads the code spec before the researcher is asked. One decision at step 5 then approves both specs.
- Write the plan to `.solo-lab/packages/drafts/alg/YYYYMMDD-experiment-plan-<short name>.md` and attach it as `experiment_plan`. Finish the step with `experiment_plan=@<file>`.
- It is not frozen. At any step after this one it takes a new version without a signature: attach it, ask the scribe to put it in with one line on what changed, and tell RnD-coordinator and Infra-coordinator when it concerns them.
- After the signature Alg-coordinator sends the requests the plan calls for, both on the same day, so that the code and the environment are made at the same time; the eval set is frozen by then: to RnD-coordinator the search, the format of the run records and the repeats; to Infra-coordinator the limits the environment has to enforce.
- All runs go into the ledger, those that failed too. The delivery doc lists the result and the run ID of each variant.

## Step 5: the signature

The researcher signs once in a formal experiment, before the compute is spent. Alg-coordinator writes one decision package:

- `source_task` is the project task, and `signs` is `["sign_off"]`. With a code spec it is `["sign_off", "code_spec"]`: the researcher approves both in one go.
- The text lists what is frozen, with links: the spec, the eval protocol, the version of the eval set, the total budget, and the run ID of the baseline.
- Upload it, have the scribe register it, and hand it to the router with 【Decision needed #ID】. It may go out while the task is still at step 4: a signature given early counts.

When the researcher approves, the confirmation of “Decide” keeps what they signed on the task, with the versions of the two documents, and fills in “Sign-off decision”. Then ask the scribe to confirm “Sign off”; it takes no value. The script holds what was signed against what the task has now. When they differ, it stops and prints both.

Once it is signed, Alg-coordinator records each limit under “Limits that can leave something out” of the spec as a rule of the task, with `docs.py rule add`.

## Before each batch of official runs

The session that starts the batch has a new subagent look for cases and checks that will not be done, by `.claude/solo-lab/templates/gap-check.md`, and records it with `docs.py rule checked`. Before the first batch this comes ahead of the step “Test”: the scribe cannot confirm that step while the record is missing, or when the configuration, the rules or the approved spec have changed since. For a later batch the delivery doc names the check, and whoever accepts it looks for it.

## What the signature freezes

Five things: the success criteria, the version of the eval set, the eval protocol, the hypothesis with its thresholds and noise estimate, and the total budget. They are in the spec, in the protocol, in “SoloLab data” and in “Total budget”.

The requirements doc, the context doc and the plan are not frozen. To tell on which side a change falls, look whether it touches a line of the spec. If it does, it is a change of the spec.

Scripts refuse a change to what is frozen as long as step 3 is finished, and print the command that goes back. Nothing can stop an edit on the web page. So before the conclusion is confirmed, the two documents are compared with the versions that were signed, word by word. When a sentence was changed, the step stops and prints it: put the sentence back, or ask the researcher, who may say that it stands or sign anew.

## After the signature: another round, or a change

The first two are asked for by the coordinator that accepts the step the task is at. Neither needs a decision package to go back.

- **Another round.** It is the usual case: steps 4 to 9 run several times. Go back to step 4 “Finalize plan” and name with `--keep` the steps whose output still stands. Change the plan, then `forward`. Nothing that was signed has changed, so nobody asks the researcher.
- **A change to what is frozen.** Go back to step 3 “Design experiment”, with `--keep` for the steps after it that still stand. Attach the new version of the spec or the protocol, or give the new budget, then `forward`. It stops at “Sign off” and prints what is different. The researcher approves the new version once, and the same `forward` goes on.

- **A change of wording alone.** Make it in the local file at once and ask nobody. It changes no question, metric, threshold, number, scope or condition: when you are not sure of that, it is a change to what is frozen. The document on Feishu stays as it was signed, since it is compared word by word before the conclusion; the new wording goes up with the next version that is signed.

The scribe runs the commands for the first two. Tell it the step to go back to, the steps that stand, and why; “Going back” in `solo-lab:ledger` has the details. Or end this task with what is known, and open another one with this one as its `source_task`.

## The conclusion

Alg-coordinator writes it at step 10 “Conclude”: Supported, Not supported or Inconclusive, by the signed thresholds and by the official score of the quality team. Whoever runs the experiment scores on dev to debug, and those scores do not go into the conclusion.

The first section of the conclusion doc is called “Conclusion”. In three to five sentences, 600 characters at most, it can be read alone: which threshold, which official score with how much noise, what follows, and under which conditions it holds. Later decisions cite this document, and their readers see that section first. The course of the work, the figures and the analysis come after it.

## The task file

The hooks and CLAUDE.md go by two entries of `.solo-lab/task.json`, which have to agree with the documents:

- `editable_paths`: what may be changed. Only Engineering writes there.
- `protected_paths`: what the eval protocol reads and nobody changes, such as the scoring scripts and the eval set.

Eval data outside the project folder does not go into the task file. The eval protocol says which system has it, its ID and the fixed version. No hook watches it.

List the entries that have to change in the decision package that asks for the signature. Once the researcher agrees, copy `.solo-lab/task.json` out of the project folder in an ordinary session with `solo-lab:setup`, change the copy and run `init --task <changed file> --apply`. No agent edits `.solo-lab/task.json` itself.

## When in doubt

- The goal or the success criteria are not settled: go back to the charter with `solo-lab:charter`. Do not decide for the researcher in the spec.
- No score for the baseline yet: cite an earlier reproduction, or send your task session a same-team request for one. Until it is back, write the published number and its source.
- No criterion can be written, and the aim is to find a direction: open a general task with `solo-lab:general-task`. Nothing of it is frozen and it has no official score. It ends with hypotheses worth testing.
- The project has no algorithm team: the hook lets no role change `.solo-lab/spec/spec.md`, and the researcher writes the spec. The list of questions helps them too.
- The eval data is only outside the project folder: keep a copy in the project if you can, with version and checksum, and write the ID and the version over there into the eval protocol.
- The system that holds the data cannot tell dev from test: make two data sets of it, or mark the entries, and write the rule into the eval protocol.
