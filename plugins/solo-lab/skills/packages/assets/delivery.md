# Delivery doc template (the receiver of a request to its sender)

A delivery doc answers a request, within a team or from another one. How much it explains goes by how much the request left open. To its coordinator, a task session explains why the conclusion holds, what changed in the judgement, what the coordinator has to decide and what became of the plan. To another team, a coordinator says what changed in the judgement, where the result differs from the request and what limits its use. Both list what was decided within authority.

| Relation | From → to | What the reader does with it |
| --- | --- | --- |
| Assigned | task session → its coordinator | Decides what comes next: go on, change direction, stop, or turn to another team or the researcher |
| Cross-team | The coordinator that took it on → the coordinator that asked | Accepts it |

Write the conclusions against the acceptance criteria, and list all the evidence: the sources, and the result and the run ID of every variant, those that failed too. The scores of whoever runs the experiment are development scores, for debugging only. The official score, the one that goes into the conclusion of a project task, is run by the Quality team alone, on the frozen eval set.

## How to write it

Write two files of one name in `.solo-lab/packages/drafts/<team>/`: `<draft>.md`, the text, from the template below, and `<draft>.json` beside it, what the scripts need, from the example `delivery.json`. Leave out the title, the lines at the top and the table of what was decided within authority: the script writes them.

To check the two files, run `python3.12 -I .claude/solo-lab/bin/docs.py upload <draft>.md`. Without `--apply` it writes nothing. It names all that is wrong in the two files, or shows what the document will open with. With `--apply` it uploads them, and the output ends with what comes next: the scribe puts the link into the field “Delivery doc” of the request and confirms the step “Do the work”, and you tell the sender.

| Key | What to write | When there is none |
| --- | --- | --- |
| `kind` | `"delivery"` | required |
| `from` | Your session, `"Infra-coordinator"` for example | required |
| `answers` | The ID of the request this answers, a number. The title and the place of the document come from it | required |
| `made` | What you decided yourself within your authority, one entry each: `what` was decided, `why`, and `undo_cost`, what it costs to undo it or to do it the other way: `{"usd": 0, "hours": 1}`, the hours being machine time, or `"unsure"` | `[]` |

When the delivery is not accepted, the request goes back to the step “Do the work” with the reason. Change the two files and upload them again. The script counts the version and makes a new document, the earlier one stays where it is, and the scribe puts the new link into the request.

## Template

```markdown
## In short
<The conclusion first: done, done in part or not possible. Then what the reader has to decide.>

## Acceptance criteria, one by one
| Acceptance criterion | Result | Evidence (run ID, link) |
| --- | --- | --- |

## Evidence and sources
<The sources, the result and the run ID of every variant, those that failed too. Say of each score whether it is a development score or the official one; the official one comes with the score record of the Quality team.>

## Conclusion and mechanism
- Conclusion: <against the acceptance criteria; with a score, where it comes from>
- Why it holds:
- Where it holds:

## What changed in the judgement
<What you now see differently in the problem or in the request, since the last delivery or since you took it on, and what made you.>

## Beyond my authority
<What the coordinator has to decide, each with the options, what they cost and what you recommend.>

## Changes to the plan
<What you did otherwise within the plan after it was agreed to, one a line: what, and why. None if there is nothing.>

## Deviations and limits
- Deviations: <where it differs from the request, and why>
- Limits of use:

## If it could not be done
- What was tried:
- Where it got stuck:
- What is missing: <computing, time, data, permissions, or the method itself>
- What would solve it:

## Feedback on the standards
<Where a template or a standard of the team falls short.>

## Resources
- Used:
- Still needed:

## Where things stand
<Three short parts: how it is now; what changed lately, the latest in most detail; what may go wrong.>

## References
<Links and IDs only.>
```

## Sections by relation

Keep every section that applies, and write None where there is nothing to say. Drop the ones that say so below. Add none. A section that is not in this table is in both relations.

| Section | Assigned | Cross-team |
| --- | --- | --- |
| Conclusion and mechanism | Write it | Drop it |
| Beyond my authority | Write it | Drop it |
| Changes to the plan | Write it | Drop it |
| Deviations and limits | Drop it | Write it |
| Feedback on the standards | Write it | Drop it |
| Where things stand | Write all three parts | Drop it: the sender keeps the “Status block” of the request |

## Rules

- Begin with the conclusion. The reader decides by it what comes next.
- Answer the acceptance criteria of the request, and no others.
- Say of every score where it comes from. An official score gives the score record of the Quality team; one you ran yourself is called a development score. Raw data stays out of the text: link it under “References”.
- “What changed in the judgement” is also the place for what you noticed outside the request. State it, and leave it at that.
- `made` has every decision you took within your authority, the small ones too: the entry answers the researcher from it. More than 20 USD or 3 hours to undo, or `"unsure"`, belongs in a decision package before it is done (`.solo-lab/org/org.md` has the threshold that counts). If it is done already, write it as it is. The upload goes through, and the router tells the entry of each such decision.
- Write what is beyond your authority as options, so that the coordinator can pick one. What needs another team stands there too: the coordinator decides whether to send it a request.
- Another team gets what the request asked for and nothing on top. Anything else you found goes under “What changed in the judgement”.
- When it could not be done, say what is missing and what you suggest. A clear “not possible” is a delivery that counts.
- When you find that the spec can be got around, or that something is wrong with the data, write it under “What changed in the judgement” with the steps to reproduce it. Do not fix it yourself.

## What each team writes

### Assigned

| Team | Conclusion and mechanism | What changed in the judgement, an example | What the coordinator often has to decide |
| --- | --- | --- | --- |
| Product | The draft of the requirements doc, the state today with its evidence, the outcome of the pilot | Engineers seemed to care most about speed; the interviews show that they care more about whether they understand the change | Whether what counts as success has to change; whether to widen the pilot |
| Algorithm | What was refuted, the mechanism, where it holds | The gain seemed to come from the search strategy; after the ablation most of it seems to come from averaging several evaluations | Whether the spec needs a change; whether to run at full scale |
| Engineering | The pipeline, a sample of the run records, what can be reproduced | The cache seemed to save most repeated evaluations; an official one has to be run for real, so it saves little | Whether to turn it into a shared component; when to pay back technical debt |
| Infrastructure | What was used, the tool failures by kind, the tool wrappers that were changed | Tools seemed to fail mostly at rate limits; the count shows that most calls had arguments in the wrong format | Whether to ask for more quota; whether the permission policy has to change |
| Quality | What the audit of the eval set and of the scoring script found, the official scores with their records | The gain seemed to come from the method; the red-team check found that part of it comes from leaked data | Whether the eval protocol needs a change |
| PMO | The critical path, what is blocked and how often, the handoffs that failed | Work seemed to wait mostly for resources; the count shows that it mostly waits for somebody to decide | Whether the decision queue has to be gone through more often |
| Comms | The draft of the material, the work item behind each conclusion, where the promises to the advisor stand | Readers seemed to care about progress; their questions show that they care more about the comparison with the human baseline | Whether the material template has to change |

### Cross-team

| Taken on by | To make sure of when taking it on | What is delivered |
| --- | --- | --- |
| Algorithm, for Product | How the constraints in the requirements doc become part of the experiment spec | The spec, signed, with each criterion of the requirements doc answered |
| Engineering, for Algorithm | What is to be built, and which part of the spec each piece answers | A pipeline that can be run again, a sample of the run records, where it differs from the spec |
| Infrastructure, for Algorithm or Engineering | Which constraints the environment can enforce and which it cannot | The resources and the environment, ready to use; the test that shows the constraints hold |
| Quality, for Algorithm or Engineering | The eval set to build or to use, the eval protocol, the official scores to run | The version of the eval set and the eval protocol, the outcome of the threshold check, the official scores with the run ID of each |
| Algorithm or another team, for Quality | What has to be revised, and what that does to earlier results | The new version of the spec, and what becomes of the results it affects |
| PMO, for any team | Which fields, templates or ledger queries change, and whether that is a change of the organization's rules | The fields, the template or the query in use, and since when |
| Comms, for PMO | What the material is for, who reads it and what they care about | The material, signed by the researcher before it goes out |
| Product, seldom | As in the sections above | As in the sections above |

## Before you hand it in

Hold it against the template: every section is there and none was added, each says what it has to in as few words as it can, and no hint in angle brackets is left.
