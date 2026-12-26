# Filled-in packages

Four packages of one project task, #2000: a code optimizer. It is given the training code of a recommendation model and searches for changes that raise the offline AUC, within a budget and with the eval protocol as it is. The names, the numbers and the IDs are made up.

Each package is two files of one name, shown here one after the other: `<draft>.json`, the data file, then `<draft>.md`, the text. The text has no title and none of the lines that the document opens with: the script writes both from the data file. What each key takes, and which sections go with which relation, stands in the template in `assets/`.

## Request package: Product-coordinator to Product task session

`to` is the team of `from`, so this is an assigned request. It settles the goals, the acceptance criteria and what the task session may decide alone. How it is done is left to the task session, which answers with a plan: the example at the end of `assets/plan.md` is the plan for this request.

In a request to another team, `to` names that team. “Authority and limits” and “Standards of this team” are dropped, “Approach” says “The receiver decides.”, and “Confirm before starting” says yes.

```json
{
  "kind": "request",
  "title": "Requirements doc for the code optimizer",
  "from": "Product-coordinator",
  "to": "product",
  "source_task": 2000,
  "raised_by": null
}
```

```markdown
## In short
The recommendation team tunes its model by hand and tries about 6 changes a week. Find out whether a code optimizer is worth building and what would count as success, and write it down as the requirements doc of #2000. The Algorithm team writes the experiment spec from it, so it comes first.

## Goals
1. Draft the requirements doc for the code optimizer.

## Acceptance criteria
1. It covers the users, the state today, what counts as success, when to stop, and the pilot.
2. The state today is backed by experiment logs or interview notes.
3. Everything that counts as success can be checked within a pilot of four weeks.

## Approach
The receiver writes a plan.

## Authority and limits
- May decide alone: whom to interview, and in which order
- Must not touch: promises to the recommendation team about what will be built
- Must report: fewer than two engineers agree to an interview; a criterion of success that does not follow from the question of #2000

## Standards of this team
The sections of the draft in `.solo-lab/spec/requirements.md`.

## Resources and deadline
- Limit: three interviews of one hour each
- Deadline: None
- Provided by: the Product team

## Decisions that apply
- The question is how well the recommendation team can tune its model by hand (decision #1990).

## Inputs
- [The topics that were considered](https://example.feishu.cn/wiki/wikExampleTopics)

## Delivery
- When: 2026-11-02; the last four requests of this kind took 9 to 14 days
- The delivery doc contains: the draft of the requirements doc, the state today with its evidence, the questions that are still open
- Evidence: where each piece of material comes from and how it was collected
- Results go to: `.solo-lab/spec/requirements.md`
- Working files go to: `.solo-lab/packages/drafts/product/` and `runs/product/evidence/`
- Confirm before starting: no

## References
- Project task #2000
- Decision #1990
```

## Delivery doc: Product task session to Product-coordinator

The answer to the request above. The request says what is to be done and what the task session may decide; the delivery says how it stands, what changed in the judgement and what the coordinator has to decide. `answers` is the ID that the request got when it was registered. What was decided within authority stands in `made` alone: the script writes the table.

A delivery to another team drops “Conclusion and mechanism”, “Beyond my authority”, “Changes to the plan”, “Feedback on the standards” and “Where things stand”, and has “Deviations and limits” instead.

```json
{
  "kind": "delivery",
  "from": "Product-cost-report",
  "answers": 2001,
  "made": [
    {
      "what": "The second interview was moved up to the first week",
      "why": "The numbers from the logs had to be confirmed before anything was built on them",
      "undo_cost": {"usd": 0, "hours": 0}
    },
    {
      "what": "The second interview was held with two engineers who review changes, not with one who writes them",
      "why": "The first interview showed that the reviewers decide what is merged",
      "undo_cost": {"usd": 0, "hours": 0}
    }
  ]
}
```

```markdown
## In short
Done: the draft of the requirements doc is complete and all three acceptance criteria are met. One criterion of success is new, “the change passes a code review”. The coordinator has to decide whether it goes into the request to the Algorithm team.

## Acceptance criteria, one by one
| Acceptance criterion | Result | Evidence (run ID, link) |
| --- | --- | --- |
| 1. Covers the users, the state today, what counts as success, when to stop, and the pilot | Met | [Requirements doc, draft 3](https://example.feishu.cn/wiki/wikExampleRequirements) |
| 2. The state today is backed by logs or interview notes | Met | Experiment logs of July to September 2026; notes of two interviews |
| 3. Everything that counts as success can be checked within four weeks | Met | Requirements doc, draft 3, “Pilot” |

## Evidence and sources
14 pieces of material, each with where it comes from and how it was collected: [list](https://example.feishu.cn/wiki/wikExampleMaterial). The state today comes from the experiment logs of July to September 2026. No scores are cited.

## Conclusion and mechanism
- Conclusion: the team tries about 6 changes a week by hand, each takes half a day, and together they raised the offline AUC by about 0.003 in the last quarter
- Why it holds: three months of logs, and both interviews name the same numbers
- Where it holds: the offline AUC alone, no online metric

## What changed in the judgement
Engineers seemed to care most about speed. The interviews show that they care more about whether they understand a change: one they do not understand is not merged.

## Beyond my authority
Does “the change passes a code review” go into the request to the Algorithm team?
- Yes: the experiment spec asks for a note with every change. One more step for each change
- No: the pilot shows it. The engineers may then turn down what the optimizer finds
- Recommended: yes

## Changes to the plan
- Two interviews instead of three: the second covered the review as well, and the questions for the third had nothing new.

## If it could not be done
None.

## Feedback on the standards
The requirements doc has no section on what it takes for a change to be merged. One should be added.

## Resources
- Used: two interviews of one hour
- Still needed: None

## Where things stand
- Now: the draft is complete, and every piece of material names its source.
- Recent changes: this week “the change passes a code review” was added after the second interview. Last week the numbers for the state today were counted from the logs.
- Risks: the recommendation team may change its eval set. The state today then has to be measured again.

## References
- [Requirements doc, draft 3](https://example.feishu.cn/wiki/wikExampleRequirements)
- [Material](https://example.feishu.cn/wiki/wikExampleMaterial)
```

## Decision package with options: Infra-coordinator to the researcher

Several ways make sense, so `options` lists them, and each says what it does that cannot be undone. The decision is irreversible, so `default` is `"wait"`: the registration decides nothing. The researcher has nothing to do by hand with any of the options, so `executor` is a session and `researcher_action` is `null`. Two earlier decisions bear on it: `ledger.py settled --task 2000 --cards 2060,2110 --into <draft>.json` wrote them into `cites` and `cites_from`.

Until the researcher decides, every session of the pool sees what is in `frozen` in each turn. Once they pick option A, the scribe confirms the step “Decide” with `--option A` and tells Infra-coordinator, which starts Docker, builds the images and then asks for the archive.

```json
{
  "kind": "decision",
  "title": "Where the code that the optimizer writes runs: in Docker, in a sandbox or on the cluster",
  "from": "Infra-coordinator",
  "source_task": 2000,
  "raised_by": null,
  "channel": "queue",
  "urgency": "today",
  "wanted_by": "2026-11-09",
  "reversible": false,
  "criteria": [1, 2, 3, 4],
  "undo_cost": {"usd": 0, "hours": 12},
  "default": "wait",
  "executor": "Infra-coordinator",
  "researcher_action": null,
  "options": [
    {
      "key": "A",
      "name": "Docker on gpu-01",
      "approach": "Start Docker Desktop and run each candidate in a container that has its own working directory and nothing else",
      "cost": "The first start installs a component with admin rights",
      "risk": "Memory is short: two candidates at a time at most",
      "irreversible": {
        "privileged_app": "Start Docker Desktop",
        "paid_run_conditions": "The official run uses the containers too"
      }
    },
    {
      "key": "B",
      "name": "Sandbox on gpu-01",
      "approach": "Limit with sandbox-exec what a candidate can read and write, under the account we have",
      "cost": "About a day to write the rules and test them one by one",
      "risk": "One rule too few, and a candidate can read the eval set",
      "irreversible": {"paid_run_conditions": "The official run uses the sandbox too"}
    },
    {
      "key": "C",
      "name": "The campus cluster",
      "approach": "Pack each candidate as a job, send it with scp and submit it over ssh",
      "cost": "About 10 minutes to transfer each job",
      "risk": "The jobs count against the researcher's quota, and the access ends on 2026-12-31",
      "irreversible": {
        "send_out": "The training code and the jobs go to the cluster by scp and ssh",
        "paid_run_conditions": "The official run uses the cluster too"
      }
    }
  ],
  "frozen": [
    "Privileged app: start Docker Desktop",
    "`docker build`",
    "Send code or jobs to the cluster",
    "Set up the experiment platform for one of the three ways"
  ],
  "supersedes": [],
  "affected": [2000, 2101],
  "signs": [],
  "cites": [2060, 2110],
  "cites_from": {"task": 2000, "sequence": null, "keyword": null},
  "decided_text": null
}
```

```markdown
## In short
The researcher has to decide where the code that the optimizer writes runs: in Docker on gpu-01, in a sandbox on gpu-01, or on the campus cluster.

## Background
Project task #2000 is at “Design experiment”. A model writes the candidates, so they must run where they can read neither the eval set nor any credentials. The number of candidates that run at a time, and with it the budget, depends on where that is. gpu-01 has 16 GiB of memory; Docker Desktop is installed there and was never started. A smoke run takes 20 candidates of about 6 minutes each.

## Options not listed
- A system account of its own for the candidates: decision #2110 allows no new accounts on gpu-01.

## Where the constraints come from
- No new system accounts on gpu-01: the researcher decided it in #2110.
- “No Docker, no cluster” stood in an earlier charter, #1995. The coordinator of Algorithm had supposed it, and the researcher never confirmed it. It does not count here.

## Recommendation
Option A. A container keeps the candidates apart most reliably, and with two at a time the smoke run is done in an hour. It needs no new account, so #2110 stands. It spends nothing at the model service, so the daily cap in #2060 is not touched.

## Work already done for one option
A task session of Infrastructure wrote two Dockerfiles for option A, about 3 hours. No image was built.

## If nothing is decided
The experiment spec cannot name its environment, and #2000 stays at “Design experiment” from 2026-11-09 on.

## References
- [Memory and disk of gpu-01](https://example.feishu.cn/wiki/wikExampleMachine)
- [Rules of the campus cluster](https://example.feishu.cn/wiki/wikExampleCluster)
- Project task #1995
```

## Decision package that asks for an approval: Alg-coordinator to the researcher

The researcher approves the documents or does not, so `options` is `[]`, and `signs` says what they approve. It went into the queue once #2000 had come to the step “Sign off”. When they approve, the scribe confirms that step by this decision. When they do not, it stays at “To decide”: Alg-coordinator changes what they asked for and runs `docs.py revise` on the same two files.

```json
{
  "kind": "decision",
  "title": "Sign off the experiment spec, the eval protocol and the budget of the code optimizer",
  "from": "Alg-coordinator",
  "source_task": 2000,
  "raised_by": null,
  "channel": "queue",
  "urgency": "today",
  "wanted_by": "2026-11-18",
  "reversible": false,
  "criteria": [1, 4],
  "undo_cost": {"usd": 120, "hours": 60},
  "default": "wait",
  "executor": "Alg-coordinator",
  "researcher_action": null,
  "options": [],
  "frozen": [
    "Spending: any run that calls a paid model or uses up the budget of #2000"
  ],
  "supersedes": [],
  "affected": [2000],
  "signs": ["sign_off"],
  "cites": [2120],
  "cites_from": {"task": 2000, "sequence": null, "keyword": null},
  "decided_text": null
}
```

```markdown
## In short
The researcher has to approve version 2 of the experiment spec, version 1 of the eval protocol with eval set v1, and a total budget of 400 GPU hours for project task #2000.

## Background
The experiment asks whether the code optimizer raises the AUC on the held-out set by at least 0.003, what the recommendation team reached by hand in a quarter. The baseline ran three times, with a standard deviation of 0.0004, so the threshold is more than seven times the noise. The coordinator of Quality checked the threshold and asked for five seeds instead of three; the experiment spec has five now. Generated code runs in Docker on gpu-01, as decided in #2120.

## Options not listed
None.

## Where the constraints come from
- 400 GPU hours: the estimate in the charter of #2000, which the researcher gave on 2026-10-19.
- The official set is run once a round: the eval protocol, section 3. The Quality team wrote it, and the researcher has not confirmed it before.

## Recommendation
Approve. The threshold is clear of the noise, and the budget covers three rounds of search and one official run of each. The environment is the one the researcher chose in #2120.

## Work already done for one option
The three runs of the baseline, 12 GPU hours. No candidate was run.

## If nothing is decided
Nothing is built and nothing is run. #2000 stays at “Sign off”.

## References
- [Experiment spec, version 2](https://example.feishu.cn/wiki/wikExampleSpec)
- [Eval protocol, version 1](https://example.feishu.cn/wiki/wikExampleProtocol)
- Runs base-0001, base-0002 and base-0003
- Project task #2000
```
