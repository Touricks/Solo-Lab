# Lesson candidate template (the coordinator of each team and the entry → the researcher approves)

The lessons collect what went wrong once and matters beyond one project task: a decision, an estimate or a default assumption was proved wrong by facts with evidence, and one sentence can say what to ask next time. A mere change of preference does not go in; those are in the decision packages. They are at the top of the knowledge base under the node “Lessons”: one document “To approve”, one “Rejected”, one “<team name> lessons” for each team with those that were approved, and the document of the node itself is an index the script makes.

| Step | Who | What they do |
| --- | --- | --- |
| Propose | The coordinator of the team; the entry (which says whose lesson it is) | Make a draft with `docs.py lesson new --seq <team> --apply`, fill it in, then run `docs.py lesson propose <draft> --apply`. When a coordinator proposes and any of “What we expected”, “What proved it wrong” (with the link of the evidence, a file path or a work item ID), “Ask next time” or “Source” is missing, the script refuses; what the entry proposes goes into “To approve” all the same, in the state “Needs evidence”, and the script asks the coordinator of that team to fill it in. A task session does not propose directly: a lesson goes into the deviations of its delivery |
| Fill in | The session that proposed it, the coordinator of the team | Change the draft and run `docs.py lesson revise <number> <draft> --apply`. A lesson that is in the lessons or in “Rejected” already and has no source (those proposed before 1.1.10 have no such line): run `docs.py lesson source <number> --text '<source>' --apply`; when the source stands in another section, add `--from <key of that section>` to move it from there |
| Approve | The researcher | Comments on the document “To approve”, or says it in the conversation. Only an explicit “approved” counts; there is no deadline and no default action. The script reminds the entry to mention it to them once |
| Record | The coordinator of the team | With their words: `docs.py lesson decide <number> --pass --words '<their words>' --apply`, or `--reject thin` (“Too thin”), `--reject wrong` (“Wrong facts”). What the researcher said in the session of the entry, the entry has the router pass on word for word |
| Withdraw | The researcher; the coordinator of the team with their words; the coordinator who wrote it with new evidence | `docs.py lesson withdraw <number> --words '<their words>'` or `--evidence <link or path>`: it goes back to “To approve”, and the researcher has to say “approved” once more |
| Overturn | The coordinator of the team, with the words in which the researcher confirmed it | `docs.py lesson overturn <number> --evidence <link or path> --words '<their words>' --apply` moves it to “Rejected”, with the reason “Overturned” |

Dates are those of this machine, the same as the script writes into “History”.

Before you write a charter, a requirements doc, a spec or an experiment plan, first run `docs.py lesson show` for the lessons of your team, then `docs.py lesson show --index` for those of the others, and write what you found into the section “Lessons checked” of that document.

## Template

```markdown
# Lesson candidate: <what went wrong, in one sentence>

- Team: <team>
- Proposed by: <session>

## When it applies
<Where in the work it is of use: opening a project task, writing the spec, running a batch of experiments, evaluation, jobs on the cluster, …>

## Trigger words
<Specific words to search by, separated by commas>

## What we expected
<Who took what for granted, and in which document>

## What proved it wrong
<What it really is, with the link of the evidence, a file path or a work item ID>

## Ask next time
<A question in one sentence>

## How to check
<A check that can be done as written: which command to run, which file to look at>

## Expect by default
<What to do by default from now on>

## Valid until
<For good / by situation (say what decides) / to be checked again at some time>

## Source
<Where this lesson comes from: which task, which conversation; for one brought over from elsewhere its old number and where it came from>
```
