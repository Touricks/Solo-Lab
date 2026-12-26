# Experiment plan template

The experiment plan is what step 4 “Finalize plan” of a formal experiment hands in, as “Experiment plan”. Alg-coordinator writes it. It says how the work is done inside what the spec fixes. It is not frozen and takes a new version after the signature too, so whatever has to be frozen belongs into the spec.

Write the draft to `.solo-lab/packages/drafts/alg/YYYYMMDD-experiment-plan-<short name>.md`, put it up with `docs.py attach <project task ID> experiment_plan <draft> --apply`, then ask the scribe to fill in the field. Every number says where it comes from, as in the spec. What to find out for each section, and where to look first, is under “Experiment plan” in `../references/questions.md`.

## Template

```markdown
# Round <N>: <short name>

## What may be changed
<Which modules, configurations, hyperparameters or prompts. Files nobody touches though they lie in an editable path. What a candidate is, a git snapshot for example. The version the search starts from, and its score. Which dependencies and outside services may be used. The hook goes by `editable_paths` in `.solo-lab/task.json`; here stands why the line is drawn there, and what about the cases at its edge.>

## What it costs
<What is counted: GPU hours, API fees, tokens, wall-clock time, and the evaluation itself. The most one candidate may use. Who measures and where it is written down. Who calls a halt.>

## Search
<How candidates are made, how the next one is picked, when it stops, how a failed one is recorded.>

## From the requirements doc
<The lines of the requirements doc that limit how it is done, one each. None if there is none.>

## Variants
<What runs in this round, each against what. The cheapest one that could prove the hypothesis wrong comes first.>

## Stages
| Stage | What runs | Budget | What has to hold before the next stage begins |
| --- | --- | --- | --- |
| 1 | <…> | <number and unit> | <a number or a condition that can be checked, and what happens if it does not hold> |

<The stages together stay within the total budget of the spec.>

## Repeats and seeds
<How often each result is repeated and on which seeds, as the spec and the eval protocol have it.>

## Official score
<Which result on dev sends a candidate to the quality team, and which one it is in this round. The test part runs once in each round.>

## Run records
<Where the runs are recorded. All of them, those that failed too. The delivery doc lists the result and the run ID of each variant.>

## Lessons checked
<Run `python3.12 -I .claude/solo-lab/bin/docs.py lesson show` for the lessons of your team, then `docs.py lesson show --index` for those of the others. One line for each that applies: its number, whether you go by it, and why not if you do not. None if none applies.>
```
