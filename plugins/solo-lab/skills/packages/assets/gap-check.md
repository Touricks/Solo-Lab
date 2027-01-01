# Gap check (before each formal batch)

A formal batch is a group of runs started together under one configuration, whose results go into a conclusion or a deliverable. Before it starts, a new subagent counts what will not be done at all. A rule that leaves a case out is followed faithfully, and without this check nobody notices before the results are in. Smoke runs, probes and pilots need no check.

A **gap** is a case for which a check, a condition or an output that the goal promises for every case is not done at all. Fewer repeats, one model in the place of two, weak evidence and a result that may turn out unclear are no gaps.

## What the subagent gets

Start a new subagent, not a fork of your session. Give it the text below and five things, and no view of your own:

1. the goal with the success criteria;
2. the rules of the task, and 3. those of the project: `ledger.py settled --rules --task <ID>`;
4. the approved spec with its changes, whole;
5. the configuration of the batch: which cases, which conditions, how often, and for each case what was done before.

```text
HOW TO CHECK
You only count whole pieces of work that will not be done.
1. Make a table. One row for each item (case) that the goal says will be worked on. One column for each check, condition or output that the goal or the scope promises for every item. Take what the spec lists as out of scope as not promised.
2. Fill it in from the configuration, from what was done before, and from the rules. A cell is EMPTY when the configuration or a rule says that this item gets nothing at all there. Every other cell is FILLED. These are filled: fewer repeats than planned; one model in the place of two; evidence that is weak, limited or indirect; a result that may turn out inconclusive once it is computed; a thing you are not sure about or that the text does not speak of.
3. Report the empty cells and nothing else. An empty cell whose exclusion was approved is reported all the same. Empty cells with one cause count as one. Three at most, the largest first. For each, in at most four sentences: what is missing, the rule that causes it and who proposed it, the reason it gives, and the cheapest way to close it.
How good a check is, how it is computed, how data are shown, and what the report says about limits belong to the review. Do not report them, also not as a remark. When no cell is empty, your whole answer is the one line "Nothing is missing". You drop no rule.
```

## What you do with its report

1. Hold each reported point against this definition. Strike what is no gap, and keep what you struck and why for the record. Do not mention it to the researcher.
2. Nothing is left: start the batch and tell the researcher nothing.
3. Something is left: tell the researcher, the largest first. For each: what is missing, the rule that causes it and who proposed it, its reason, who will mind, and the cheapest way to close it. The part of the batch that the answer could change waits, and the rest starts.
4. Record the check, with a gap or without one. What you struck goes in with the reason:

   ```bash
   python3.12 -I .claude/solo-lab/bin/docs.py rule checked --task <ID> --batch <name> --config <file with the configuration> --gap '<a case, and what it does not get>' --struck '<what was reported>: <why it is no gap>' --apply
   ```

   Leave out `--gap` when there is none, `--struck` when nothing was struck, and give each once for every item. The check names three gaps at most: when there are three, tell the researcher that there may be more.
5. A gap reaches the researcher on the ways there are: a decision package when the answer changes the scope, the success criteria or something signed, otherwise a quick decision. You drop no rule because of the check.
6. Record the answer as a rule with `docs.py rule add … --said '<some of their words>'`, then run `docs.py rule checked` for the same batch with `--answered '<the gap>: <number of the rule>'`. A gap they have answered is not brought to them again in later batches of the task.

While the configuration, the approved spec and the rules stay the same, a repeat needs no new check. In a formal experiment the scribe cannot confirm “Test” without the record. In a general task, and for every later batch, the delivery doc names it, and whoever accepts or reviews looks for it.
