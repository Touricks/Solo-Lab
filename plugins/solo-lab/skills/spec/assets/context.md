# Context doc template

The context doc is what step 2 “Gather context” of a formal experiment hands in, as “Context doc”. Alg-coordinator writes it, or has a task session gather the material. It ends with the inputs for the experiment spec, always as the same table, so that whoever writes the spec at step 3 takes the values from there and looks nothing up again.

Write the draft to `.solo-lab/packages/drafts/alg/YYYYMMDD-context-<short name>.md`, put it up with `docs.py attach <project task ID> context_doc <draft> --apply`, then ask the scribe for the step.

## Template

```markdown
# Context: <short name>

## What is known
<What is known about the question, in a few lines each: the finding, how sure it is, and the source with its link.>

## What was tried
<Earlier runs and tasks of this project, and what others report: what they did, what came out, why it does or does not hold here. Run `python3.12 -I .claude/solo-lab/bin/ledger.py settled --keyword <word>` for what was decided and concluded before.>

## Code that can be used
| Code | Where | Used as it is, or what has to change | Checked how |
| --- | --- | --- | --- |
| <…> | <path or repository, with the commit> | <…> | <the command you ran, and what came out> |

## Still open
<What could not be found, and who can say. None if there is nothing.>

## Inputs for the experiment spec
| Input | Suggested value | Where it comes from |
| --- | --- | --- |
| Baseline | <score, run ID, version of the eval set; or the published number> | <the delivery doc of the reproduction, or the publication> |
| Thresholds | <the numbers for Supported, Not supported and Inconclusive> | <what they are measured against, and why this distance> |
| Noise | <the variance of the baseline over how many runs> | <the runs> |
| Number of runs | <how many repeats and seeds for each result> | <worked out from the noise and the thresholds, how> |
| Unit cost | <what one run costs, with the evaluation> | <the run it was measured on, or the price list> |
| Eval set | <which data, how many entries, which version> | <where it is> |
```

Keep the six lines of the last table, also when a value is missing: write “open” and who can say.
