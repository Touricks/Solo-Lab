# Questions for each document

For each section: what to find out, and where to look first. Look before you ask, and ask the researcher only what cannot be found. Which step a document belongs to and who writes it is in the table at the top of `../SKILL.md`.

## Requirements doc

### The problem and who has it

- Who will use the result, how do they manage today, and what does that cost them?
- What happens if nothing is done?
- Look first: the goal and “What is known” in the charter.

### How it is done today

- How long does one round take today, what does it cost, how good is it? Is there a record of these numbers?
- Look first: experiment logs, run records, notes of interviews.

### What counts as success

- What counts as success, as a number or a condition that can be checked? Does it agree with the success criteria of the charter?
- What evidence settles each criterion, and how soon can it be had?
- Look first: the success criteria of the charter.

### What must not change, and when to stop

- What is fixed: the budget, a deadline from outside (what it is and which day), systems or data nobody may touch?
- At what point is nothing more put into it?
- Look first: the scope and the resources in the charter.

### Trying it out

- Who tries it once it is done, and for how long? Which behaviour tells that somebody really uses it?

## Context doc

- What is known about the question, and how sure is it? What did earlier tasks of this project conclude?
- Which code exists, in which commit, and does it run here? What would have to change?
- Is there a run of the baseline of our own? If not, who reproduces it, or where is a published number?
- How much do repeated runs of the baseline differ? How many repeats does the distance to the threshold need?
- What does one run cost, with the evaluation?
- Which data could the eval set be made of?
- Look first: `ledger.py settled`, delivery docs of the task session, run records, the repositories the charter names, publications.

## Experiment spec

### One sentence

- Which hypothesis does the experiment test, which metric does it improve, against which baseline, on what budget?
- Look first: the charter, the requirements doc.

### Success criteria

- Which criteria of the charter hold as they are, and which need a number now that the baseline is known?
- Look first: the charter, the table at the end of the context doc.

### Metric

- What is the metric called, is higher or lower better, on which split is it computed?
- How do several seeds or repeats make one score?
- How much better counts? Which test or confidence interval decides? Are both sides measured on the same version of the eval set?
- Which metrics must not get worse, and by how much may they?
- Which score on dev is watched while debugging? When does the quality team run the official score?
- Look first: what the scoring scripts print, earlier results of the baseline.

### Hypothesis and thresholds, noise estimate

- What claim is tested? Can one evaluation settle it?
- From which official score on is it supported, up to which is it not, and when is it inconclusive?
- What does the baseline score, in which run? Is it one of ours or a published number?
- How much do repeated runs of the baseline differ? How often is each result repeated? How many times the noise is the distance between threshold and baseline?
- Look first: the table at the end of the context doc, the section on repeats and uncertainty in the eval protocol.

### Total budget

- How much may this task use in all, in which unit? Who calls a halt? More budget takes the signature of the researcher.
- Look first: the resources in the charter, quotas of the cluster or the cloud account, time and cost of one run in the run records.

### Baseline

- Which run is it, what is its run ID, on which version of the eval set? Where was a published number published?
- Look first: the delivery doc of the reproduction, the section of the eval protocol on where the data is and in which version.

## Experiment plan

### What may be changed

- Code, configuration, hyperparameters, prompts, or model weights? How far: may the architecture change, may dependencies be added?
- Which files does nobody touch, though they lie in an editable path: scoring scripts, data, lock files, the source of the seeds?
- What is a candidate: a git snapshot, a configuration, a set of weights? What comes with it?
- Which version does it start from, and what does it score by the eval protocol?
- Which dependencies and outside services may be used? Is the network open?
- Look first: the folders of the repository, the entry points of training and evaluation, lock files, the git history, earlier runs.

### What it costs

- What is counted: GPU hours, API fees, tokens, wall-clock time? Does the evaluation count, the tokens of an LLM judge for example?
- What is the most for one candidate, and for one round?
- Who measures and where is it written down? From which step to which does the clock run?
- Who calls a halt?
- Look first: the charter, quotas, how the API is billed, time and cost of one run in the run records.

### Search

- How are candidates made, how is the next one picked, when does it stop?
- How is a failed candidate recorded?
- Look first: search code that exists, and its run records.

### This round

- Which variants run, each against what? Which run is the cheapest that could prove the hypothesis wrong?
- In which order, and what does each stage cost? Do the stages stay within the budget that was signed?
- What has to hold before the next stage begins, and what happens if it does not?
- How often is each result repeated, on which seeds?
- Which result on dev sends a candidate to the quality team? Which one in this round?
- What does Engineering build: the search, the run records, resuming after a stop? What does Infrastructure enforce?
- What did the round before leave behind?
- Look first: the signed spec, run records and conclusions of the round before, the format of the run records in `runs/README.md`.

## Eval protocol

### One sentence

- Which data, how is it scored, who sees what while candidates are improved?

### What the score stands for

- Which question does it answer? For which situations and users does it hold, and for which not?
- Look first: the goal in the charter, the requirements doc.

### Data

- Where does it come from, how much is there, how was it labelled, how good are the labels?
- What is wrong with it as far as anybody knows: noise, duplicates, a shift in the distribution?
- Look first: the number of entries and the fields of the files, notes on the data, the rules for labelling.

### Where it is, and the versions

- Where is each file: a path in the project, or another system? Which copy counts?
- What fixes the version: a checksum of the file, or a version number in that system? What is the version of the whole eval set called?
- Who may change it, and how does it get a new version? A change takes the signature of the researcher.
- Look first: the data folder, checksums (SHA-256 for example), the version history of the system that holds the data.

### Split, and who sees what

- How are dev and test split: by which script, with which seed? By time, by user, at random?
- What does the search see of dev: the total, each entry, nothing?
- Where is test, and can nobody but the quality team read it? How is it recorded that it ran in this round?
- What keeps it from leaking: removing duplicates, a split by time, a check of the training data for eval data?
- Look first: the script that splits, the fields for time and ID, earlier checks for duplicates.

### How a candidate is run

- Which command starts the evaluation?
- When it runs on another system: how are the candidate, the fields, the prompt, the generation settings, concurrency and retries set there?
- Look first: the parameters of the scoring script, configurations that exist.

### Scoring

- How is the metric computed, and how are entries put together?
- With an LLM judge: which model and which version of the prompt? Was it compared with human labels?
- Look first: the scoring code, model and prompt of the judge.

### Repeats and uncertainty

- How often, on which seeds? How is the confidence interval or the standard error computed?
- Look first: the variance of earlier results, the seed parameter of the scoring script.

### Evidence

- What has to come with an official score: run IDs, the output for each entry, the command that repeats it, the versions of eval set and scoring script?
- How is the evaluation itself checked: leaks, holes in the scoring script? How often?
- Look first: the common rules and the part of the quality team in `.solo-lab/org/org.md`.

### Cost

- How long does one full evaluation take, and what does it cost?
- Look first: time and tokens of one evaluation run.

### Run records

- What is written down each time: commit, configuration, version of the data, experiment ID? Where is the output for each entry?
- Look first: the format of the run records in `runs/README.md`.

### Known limits

- What can this protocol not measure? Which biases are known?
