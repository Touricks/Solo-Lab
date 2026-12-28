---
name: charter
description: Sort new work before a project task is opened (formal experiment, general task, or a same-team request for what one agent can finish), then write the charter of a formal experiment, upload it and ask the scribe to register it. For the coordinator that opens the task, in its own session; the entry, the router and the scribe write no charter. Use it when the researcher says, in any language, “open a task”, “start a new task”, “open another direction”, “look into this first”, “put this hypothesis to the test”, “open one that follows the last” or “set this up as a project task”. The one-pager of a general task is in solo-lab:general-task; requirements doc, eval set, experiment spec and experiment plan are in solo-lab:spec.
---

# Open a project task

A project task is the main line of the ledger. It answers one question, and its goal, success criteria, budget, requirements doc, spec and conclusion are all recorded on it; the charter is its main document. This skill goes as far as the registration: find out which question the researcher wants answered, write the charter, upload it yourself, and ask the scribe to register it. After that, who accepts each step and what it requires is as the Feishu space has it: read it with `ledger.py next <work item ID>`.

Before you open one, look at the project tasks the space already has. When one that is not archived has the same question, go on with that one and open no second:

```bash
python3.12 -I .claude/solo-lab/bin/ledger.py query tasks
python3.12 -I .claude/solo-lab/bin/ledger.py settled --keyword <keyword of this question>
```

The second command lists the decisions that are settled and the project tasks that have a conclusion. For those that bear on the new task, print the cards with `--cards <ID,ID>` and read them. A question that has a conclusion is not opened again; when it has to be, the charter says how this task differs from that conclusion. When an earlier decision binds this task (the version of the eval set, the budget, what is left out), write its work item ID under “What is known”.

## Who writes it

- Product-coordinator leads the talk on requirements by default; Comms-coordinator does for outward-facing material such as a weekly report. Whoever leads the talk opens the task and is its sender.
- The researcher says which coordinator writes a formal experiment. When they have not said, it is Product-coordinator: “Clarify requirements”, the first step, is Product's to accept.
- The entry hands a new direction to the coordinator it belongs to, or the researcher opens the session of that coordinator and talks there. The entry, the router and the scribe pass things on and register; what a charter says is not theirs to write. The initialization registers no project task: the first one of a project is opened in this way too.

## Sort the work first

Before the interview, see which of the three it is. Take the first row that fits.

| What it is for | Way | Who opens it, and what is written |
| --- | --- | --- |
| It has to reach a conclusion, and the criteria can be written down now: test a hypothesis | A formal experiment, `"flow": "formal"` | The coordinator named under “Who writes it”; a charter, with this skill |
| One agent can finish it and a project task uses the result: reproduce a baseline | A same-team request, no task of its own | The coordinator, to its own task session; a request package, with `solo-lab:packages` |
| Everything else that is a task of its own: it hands something over, a tool, a cut video, a document, a report across several tasks; or it only looks for a direction, reading code, trying something small, looking at wrong samples | A general task, `"flow": "general"` | The coordinator that leads the talk on requirements; a one-pager, with `solo-lab:general-task` or `.claude/solo-lab/general-task.md` in the project |

- **You cannot tell yet:** open a general task and do only its first two steps, “Interview” and “Refine idea”. When it turns out to need an experiment, open that one with the ID of this task as its `source_task`.
- **Work one agent can finish.** Whether it is that is for you to judge. The request belongs to the project task that uses the result: its ID goes into `source_task`. No task uses it yet: open the one that will, because a request always names a task. The result goes into the delivery doc of the task session. The common case is a reproduction at the step “Gather context” of an open formal experiment: the delivery doc has the score, the run ID and the version of the scoring script, and the step “Design experiment” writes the run ID of the baseline and the version of the eval set into the spec. Product and Algorithm open the pool without a task session: ask for one as your role file says, the researcher clicks to open it.
- **Formal experiment or general task?** When the researcher cannot say, ask two things: does it have to end in “supported” or “not supported”, and can the criteria be written down now? Both make a formal experiment, one missing makes a general task. A look for a direction is a general task: see “When the task looks for a direction” in `solo-lab:general-task`.
- A formal experiment answers one question that one frozen evaluation can answer. Several questions take several tasks: the `source_task` of each later one is the one it goes on from.
- A general task reaches no conclusion. When one is wanted, open a formal experiment with the ID of that task as its `source_task`.
- Material that only one project task needs, a figure or a section, is a request of that task. Material across several tasks is a general task.

| Flow | Steps | What comes out |
| --- | --- | --- |
| Formal experiment | Clarify requirements → Gather context → Design experiment → Finalize plan → Sign off → Build → Review and deploy → Test → Official run → Conclude → Archive. The researcher signs once, at “Sign off”, before computing is paid for | A conclusion: Supported, Not supported or Inconclusive |
| General | Interview → Refine idea → Write spec → Plan → Build → Review → Ship → Archive. The five in the middle can be left out, with a reason. The researcher approves the spec | The thing itself or what was found, and a delivery doc |

Who accepts each step and what it requires is in `.solo-lab/org/phases.md` of the project. The rest of this skill is about the charter of a formal experiment.

## Ask first, then write

Only what passes “What you ask the researcher” in `CLAUDE.md` is a question; for the rest write what you recommend, and list it once at the end. Ask one question at a time. “Up to you” is an answer, except on the goal and the success criteria. What the researcher cannot answer is written as “open”; do not make it up for them. What the code base, the data and the run records can tell you, look up first and do not ask.

1. Goal: which question is to be answered, why now, and who uses the result.
2. Success criteria: what counts as success, as a number or a condition that can be checked. They are written down before there are results, because criteria set afterwards tend to drift toward the results. When it is compared with a baseline that has not been measured yet, write it relative to the baseline, for example 2 points above it. The reproduction goes to a task session as “Sort the work first” above says, and the baseline it measures goes into the spec at step 3.
3. What is measured, and by what: what is measured, what it is measured with, and how we know that the measure is right. The three belong to the experiment spec, the eval set and the eval protocol. They are mostly not written yet: write the question each has to answer, or “open”.
4. Scope: what is included, what is explicitly left out, and at what point nothing more is put in.
5. First value of the resource limit: the number and unit of the total budget, the deadline, and who calls a halt when it is exceeded. For the deadline first run `ledger.py took project_task` to see how long earlier project tasks of this project really took, and go by that. A hard deadline outside (the cluster is taken away, a submission closes) goes under “Risks and open questions”; do not reckon back from it. The total budget of a formal experiment is settled and frozen only at the signature at step 5, so this is a first value. The execution environment and the computing (on this machine, in Docker or on the cluster, on how many cards) settle the conditions for runs that cost money. When the researcher has decided them already, note the decision ID; when not, write “the researcher has yet to confirm it” and set no limit for them.
6. What is known: where the code, the data, the evaluation scripts and the published numbers that the researcher knows of are, and what was tried before.
7. Risks and open questions: what could keep this task from working out, and who settles what is still open, and when.
8. Does it go on from an earlier task? If so, note the ID of that one: it goes into `source_task`.

## Write the charter

First read the lessons of your team with `python3.12 -I .claude/solo-lab/bin/docs.py lesson show`, then look for those of the others with `docs.py lesson show --index`. The ones that apply go under “Lessons checked”.

A charter is two files of one name in `.solo-lab/packages/drafts/<team>/`: `YYYYMMDD-charter-<short name>.md`, the text, for people, and the `.json` beside it, the data file, for the scripts. Copy the template in `assets/charter.md` and the example `assets/charter.json`, and fill in both. The title and the lines at the top of the document are not in the text: the script writes them from the data file. Where the two say different things, the data file counts.

- `title` tells at a glance which task this is, in a few words that fit no other one. Sessions find the task by it.
- `from` is you, `"Product-coordinator"` for example. When the researcher proposed the task it is still you: say under “What is known” that they proposed it. The field “From” of the work item keeps your team, and the steps that are the sender's to accept are accepted by its coordinator.
- `flow` is `"formal"`. It cannot be changed after the registration.
- `source_task` is the ID of the task this one goes on from, `null` when there is none.
- `roster`, `skips` and `code_repo` are `null` in this flow.

The text always has “Goal”: by it one can tell whether a message without a work item ID belongs to this task.

“Execution environment” and “Computing” under “Resources” say “the researcher has yet to confirm it”, or what was decided and the ID of the decision, “Docker on this machine (decision #2140)” for example. The two settle the conditions a paid run depends on. That is criterion 4 of the irreversible actions, irreversible when undoing it costs more than the threshold, so they go into the decision queue: as long as nobody decided them, the coordinator that will use them writes a decision package. No script reminds you when one of them is written in without its decision.

Upload the charter and have it registered first. Then give the researcher the Feishu link of the main document: they comment there and read no local files. The first step of a project task is this charter, so the work item waits at that step until the researcher confirms it. When they do not want the task, they terminate the work item on the web page.

## Upload it and ask the scribe to register it

You upload the document yourself, the scribe makes the work item. There are three steps:

```bash
python3.12 -I .claude/solo-lab/bin/docs.py upload .solo-lab/packages/drafts/<team>/<file>.md --apply    # 1. puts it under the node “Project tasks” of the knowledge base and adds the status block and the Activity log
```

2. Send the scribe `PMO-ledger` a 【Registration request】:

```text
Registration request
- Draft: .solo-lab/packages/drafts/<team>/<file>.md (put up already with docs.py upload)
- Action: Create the work item
```

The scribe runs `workitem.py register <draft>.md`. It makes a Project task in the flow that `flow` names, with the document you uploaded as its main document, and writes the ID into the data file as `work_item`.

```bash
python3.12 -I .claude/solo-lab/bin/docs.py relink <work item ID> --apply                           # 3. once the registration receipt has come, writes the work item ID into the document
```

Before step 1 run the same command without `--apply`: it writes nothing, and names all that is wrong in the two files or shows what the document will open with. When the upload or the registration stops, it says what is wrong, for example a key with a value it does not take, or files that changed after the upload. Put it right, upload again, and ask the scribe once more. What the text says no script judges: hold it against the template, as “Before you hand it in” there says.

## After the registration

```bash
python3.12 -I .claude/solo-lab/bin/ledger.py next <work item ID>
```

This command says which step the task is at, who accepts that step, and which required fields are still missing. The coordinator that accepts it gets the output ready, then sends the scribe a registration request to confirm the step:

```text
Registration request
- Confirm the step: #<project task ID>, by <your session name>, required fields: <field>=<value>
```

- “Clarify requirements”, the first step of a formal experiment, is moved on by Product-coordinator and requires the requirements doc. Before it is confirmed Product-coordinator reads “What is measured, and by what” in the charter: each of the three has to say something, or “open”. The section “Success criteria” of the charter goes into the experiment spec at step 3, “Design experiment”. An output document whose link has to be filled in you first upload yourself with `docs.py attach`. For the requirements doc, the context doc, the spec, the eval set and the experiment plan use `solo-lab:spec`.
- Work of a supporting team is asked for by the coordinator that accepts this step, with a cross-team request package; `solo-lab:packages` says how to write one.

## Ask the researcher to read it

Once it is registered, give the researcher the Feishu link of the main document: directly when they are in your session; when they are not, send the router a 【Notice】, and the router tells the entry. The researcher comments on the document. When they say they are done, read the comments (the resolved ones too; each comes with the text it hangs on):

```bash
lark-cli drive +list-comments --url <link of the main document> --solved-status all --as user
```

Change the two files by the comments and run `docs.py revise <ID> <draft>.md --note '<what changed>' --apply` yourself. When the researcher edited the document itself, run `docs.py pull <ID> --apply` first: it brings the edits into the two files. A revision is made in place and the link of the document stays. At the end the script prints the commands for the scribe (`workitem.py update`, which changes fields, and `workitem.py comment`, which records the `--note` as a comment on the project task): send them on to the scribe. Commenting is only one way to talk about it, and what became of each comment need not be recorded; when you are done, tell the researcher what you changed.

A project task that is past its first step can be revised this way too. The documents that later steps have settled do not follow, so before you change anything see whether they have to change with it.

## Changing the goal, the success criteria or the scope after the registration

- Changing one of these three changes what other sessions do, so the researcher has to decide it: the coordinator that proposes it writes a decision package; when the researcher settled it on the spot, the data file says `"channel": "researcher"`. Once it is approved, change the two files of the document that has them and run `docs.py revise` yourself: the aim and the scope are in the charter, the success criteria in the experiment spec. When the output prints a `workitem.py update` command for the scribe, for example for the total budget, send it on.
- A change of conditions such as the budget, the concurrency or the number of steps takes no decision when the cost to undo it is within the threshold: change the charter, revise it in place yourself with `docs.py revise`, and say in `--note` what changed; the scribe records that as a comment on the project task. Above the threshold write a decision package, by the rules for what is irreversible.
- Once a formal experiment is signed at step 5, the success criteria and the total budget are frozen (`solo-lab:spec` lists what is); concurrency and the number of steps are not among them and are changed as the item above says. To change what is frozen, a session has the task rolled back to step 3, “Design experiment”, puts in the new version and fast-forwards, and at the signature the researcher approves it once, see `solo-lab:spec`; or end this task and open another.
