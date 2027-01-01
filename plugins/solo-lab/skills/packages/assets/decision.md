# Decision package template (the coordinator of any team to the researcher)

What the researcher has to decide, sign or approve goes into a decision package, one matter in each. The coordinator that writes it uploads it, and the scribe makes a Decision of it. Write one for whatever changes how other sessions work: another goal, other acceptance criteria, another spec, resources used, a new constraint. What changes only how your own session works needs none. Two things are written elsewhere:

- What follows can be undone, and their taste or something only they know settles it: a quick decision (`brief.md`). When neither does, and only your own work changes, do what you would recommend and report it. A change of the scope, of the success criteria, of what is frozen or of the organization's rules stays a decision package.
- They only have to do something by hand, with nothing to choose, for example connect to a cluster again, download data or sign in to a VPN: a researcher to-do (`todo.py add`).

| Channel | When | After the registration |
| --- | --- | --- |
| Decision queue | You ran into something beyond your authority | It stays at “To decide”. Send the router 【Decision needed #ID】 once it is final and its checks have passed; the router tells the entry, and the entry the researcher |
| Started by the researcher | The researcher decided it in your session, in a talk with you | The scribe confirms the step “Decide” with the researcher's words. Then tell the router with 【Notice #ID】 |

A decision goes from “To decide” to “To carry out” to “Archived”. Once it is decided, the scribe confirms the step “Decide” and tells the session that carries it out what was decided. That session does it and asks for the archive at once. When the researcher carries it out, they say in the entry session that it is done, and the router asks the scribe for the archive.

While it waits:

- Nobody decides it in the researcher's place, and nobody does what `frozen` lists. No hook stops these actions: every session keeps to it by itself.
- Preparation that fits every option goes on: read code, write the parts that depend on no option, test against local stubs.
- Whatever is on the list of irreversible actions (`.solo-lab/org/org.md`) is done only after the researcher decided on it: the option they picked names it, or, where they were only asked to approve, the documents they approved say what is done and up to what amount.

## How to write it

Write two files of one name in `.solo-lab/packages/drafts/<team>/`: `<draft>.md`, the text, from the template below, and `<draft>.json` beside it, what the scripts need, from the example `decision.json`. Leave out the title, the lines at the top, the table of the options and the sections “Already settled”, “Status block” and “Activity log”: the script writes them.

To check the two files, run `python3.12 -I .claude/solo-lab/bin/docs.py upload <draft>.md`. Without `--apply` it writes nothing. It names all that is wrong in the two files, or shows what the document will open with. With `--apply` it uploads them, and the output ends with what comes next.

| Key | What to write | When there is none |
| --- | --- | --- |
| `kind` | `"decision"` | required |
| `title` | What is to be decided, in a few words that tell this decision from every other one | required |
| `from` | Your session, `"Alg-coordinator"` for example | required |
| `source_task` | The ID of the project task it belongs to, a number | required |
| `raised_by` | The ID of the work item this came out of, for example a request | `null` |
| `channel` | `"queue"`, or `"researcher"` when they decided it in a talk with you | required |
| `urgency` | Its place in the queue: `"jump"`, `"today"`, `"week"` or `"later"`. With `"jump"` the entry may ask the researcher as soon as it hears of it | `null`, in the channel `"researcher"` alone |
| `wanted_by` | The day by which you would like to have it, `"2026-11-28"` for example. `ledger.py took decision` shows how long decisions took so far. Nothing happens when the day passes | `null` |
| `reversible` | `true` or `false`, see “Can it be undone” | required |
| `criteria` | The numbers of the criteria it meets, at least one when it is irreversible, see “Can it be undone” | `[]` |
| `undo_cost` | What it costs to undo it or to do another option instead: `{"usd": 30, "hours": 0}`, the hours being machine time, or `"unsure"`. In the queue it is needed for whatever is reversible, and for what is irreversible by criterion 1 or 4 alone. A decision with `signs` needs none | `null` |
| `default` | In the queue the letter of the option it goes by, or `"wait"`, see “Default action” | `null`, in the channel `"researcher"` alone |
| `executor` | Who carries it out: `"researcher"` as soon as one of the options needs something done by their own hand; otherwise a session, mostly yours. It can be the coordinator of a team, the entry or the router. What a task session is to do, the coordinator hands on with a request | required |
| `researcher_action` | What the researcher has to do by hand once it is decided, for example prepare data, connect an API or start Docker, and with which option | `null`, when a session carries it out |
| `options` | The ways to do it, two or more in the queue, see “Options” | `[]`, when they are only asked to approve, or compared nothing in the talk |
| `frozen` | What nobody does until it is decided, one entry each: a category of irreversible actions with a few words on what it is, or one sentence. Every session of the pool is shown these in each turn | `[]` |
| `supersedes` | The IDs of the earlier decisions that no longer count once this one is decided, see “What was decided before” | `[]` |
| `affected` | The IDs of all work items for which it changes something. The router tells their sessions by this list; whoever is missing does not hear of it | `[]` |
| `signs` | What the researcher approves: `"sign_off"`, `"code_spec"` or both, see “Sign and approve” | `[]` |
| `cites` | The IDs of the earlier decisions it is held against. `ledger.py settled` writes them, see “What was decided before” | `[]` |
| `cites_from` | The range they were picked from, written by the same command | `null` |
| `decided_text` | In the channel `"researcher"` what they decided, in their words | `null` |

Leave `work_item` and `version` alone once the scripts have written them. To change a decision that is still at “To decide”, change the two files and run `docs.py revise <ID> <draft>.md --note '<what changed>' --apply`. The link of the document stays the same, and the output has the command for the scribe. Nobody tells the researcher of the change: the queue shows them the new version.

## Template

```markdown
## In short
<What the researcher has to decide, or has decided already, and which purpose of theirs it bears on: one sentence. When an option goes against a document or something they said, one more in front of it: which one, and the reason that stood there.>

## Background
<Three to five sentences, only what it takes to decide.>

## Options not listed
<The ways you know of and did not list, each with the reason. None if there are none.>

## Where the constraints come from
<For each constraint that limits the options: which document has it, who set it, and whether the researcher confirmed it. None if there are none.>

## Recommendation
<Which option, and why.>

## Work already done for one option
<What was done that favors one of the options, and what time, computing or money went into it. None if there is none.>

## If nothing is decided
<What happens then, and from when on.>

## How it was decided
- Reason:
- Where: <the session and the date>

## References
<Links and IDs only.>
```

Keep every section, and write None where there is nothing to say. “How it was decided” is for the channel “Started by the researcher” alone: drop it in the queue, where the researcher's words go into the work item.

## Can it be undone

It is irreversible when it meets one of these criteria:

1. It spends money or uses up a quota.
2. It changes permissions, an identity or the system state of a machine.
3. Something leaves this machine or the organization: material for the advisor or partners, a publication, data for an outside service.
4. It settles the conditions a paid run depends on: the execution environment, the model and its generation settings, the data split, the budget.
5. It destroys or moves data.

- Criteria 1 and 4 go by what it costs to undo: it is irreversible when that is more than 20 USD, or more than 3 hours of machine time to run it again. Exactly 20 USD or 3 hours is reversible, and `"unsure"` is irreversible. To find out, you may make a smoke run first, at most 15 minutes and 20 USD. `.solo-lab/org/org.md` has the numbers that count.
- The list of irreversible actions is the least that has to be called irreversible; whatever is not on it you judge by the criteria. An option that does something on the list makes the decision irreversible. `spend` and `paid_run_conditions` are the exception: they go by the cost.
- What is signed or approved is irreversible.

## Options

- Each option is `{"key": "A", "name": "…", "approach": "…", "cost": "…", "risk": "…", "irreversible": {}}`: a letter, a name of a few words, what is done, what it costs, what may go wrong. `cost` and `risk` are `null` when there is none.
- `irreversible` says which irreversible actions this option takes, by category, with a few words on each: `{"privileged_app": "start Docker Desktop"}`, or `{}` for none. The categories are `admin`, `privileged_app`, `system`, `permission`, `docker_resources`, `send_out`, `protected`, `spend`, `paid_run_conditions`; `.solo-lab/org/org.md` says what each covers.
- When an option leaves a case, a check or an output out of the result, `approach` begins with that: what is missing, who will mind, and what it costs to close the gap. An option that sets a limit also says why, and when the limit would not hold.
- List only ways to do it. “Do not approve” is no option: the researcher can always say so. To go on as now is a way too: say what stays as it is.
- In the channel `"researcher"` list the ways you compared in the talk. Do not make any up afterwards.

## Default action

With the letter of an option nobody waits: the registration decides it by that option, the session in `executor` goes ahead, and the entry tells the researcher. They can still overturn it: then it goes back to “To decide” and waits for them. With `"wait"` it waits for the researcher from the start, however long that takes. Write `"wait"` in these five cases:

- it is irreversible;
- the researcher carries it out, or has something to do by hand;
- they are asked to sign or approve;
- it changes the scope, the success criteria, what is frozen or the organization's rules;
- they have to choose between several directions that all make sense.

The upload checks the first three. The last two are yours to judge, and such a decision may well be reversible.

## Sign and approve

| What they approve | `signs` | Who writes it, and when |
| --- | --- | --- |
| The experiment spec, the eval protocol with the version of its eval set, and the total budget | `["sign_off"]` | The coordinator of Algorithm, when a formal experiment is at the step “Sign off” |
| The same and a code spec, in one go | `["sign_off", "code_spec"]` | The same |
| A code spec | `["code_spec"]` | In the flow General the coordinator of Product, at the step “Write spec”. In a formal experiment the coordinator of Algorithm, when the code spec was written after the signature or the part they approved has changed |

- They only approve or not, so `options` is `[]`, `reversible` is `false` and `default` is `"wait"`. When there are several ways to choose from, have that decided first, in a decision of its own.
- `criteria` goes by what the documents allow you to do. For a code spec that allows nothing irreversible it is `[4]`.
- Link what they are to approve under “References”, in the version the task has now.
- Somebody reads a code spec before you ask: the coordinator of Algorithm in the flow General, the coordinator of Engineering in the other two. They say whether it is complete, whether it can be done and whether the cap is enough. Write under “Background” who read it, what they brought up and what became of it, and where you still disagree, what each of you says. Write there, too, what the spec leaves open and what you assumed.
- When they do not approve, or approve only a part, the decision stays at “To decide”, and what is on hold stays on hold. Do not write another one. Change what they asked for in the documents and in the two files, and run `docs.py revise` as above: they are asked again about the same decision.

## What was decided before

The researcher sees next to your question what was decided before. The script writes the section “Already settled” from `cites` and `cites_from`, each time the document goes up.

1. See what there is: `python3.12 -I .claude/solo-lab/bin/ledger.py settled --task <project task ID>`, or `--sequence <team>`, or `--keyword <word>`. It lists the decisions that were made and the project tasks that have a conclusion.
2. Pick those that bear on this matter directly, five at most, and run the same command with `--cards <ID,ID> --into <draft>.json`. It writes `cites` and `cites_from`.

- What they mean for this decision no script says: you do, under “Recommendation”. Refer only to those that have a card. Where a card is not precise enough, read the original by the link at its end.
- Whatever is in `supersedes` gets a card, too. Say under “Background” which parts of the earlier decision still hold: once this one is decided, only this one counts.
- A decision that holds for the whole project also goes into “Constraints”, once it is decided: you add it there, with the researcher's words or the link of this decision.

## More rules

- What tells the options apart comes first in `approach`, not what they have in common. Take no name for an option that means something else in the task, such as a group of the experiment.
- “Background” has only what it takes to decide, and it can be read by itself: no “as above”, nothing about how you came here. Later decisions link to it. The details go under “References”.
- A constraint that nobody confirmed narrows the choice without the researcher knowing. “Not on the cluster” in a charter, for example, may be what its sender supposed.
- After the registration do nothing more that favors one of the options.
- When the researcher carries it out and picks an option that needs nothing from them, the scribe confirms the step “Decide” with `--executor <session>`, and that session goes on with it. The other way round takes a next version.
- When it holds up other work, tell the router where that is stuck as you hand it over. The work goes on once the decision is archived.

## What each team often has to have decided

| Team | Matters |
| --- | --- |
| Product | A code spec of the flow General; another idea of what counts as success; whether to widen the pilot; a change in the choice of topics |
| Algorithm | The sign-off of a formal experiment; the code spec of a formal experiment; a change of direction beyond its authority |
| Engineering | More budget; a change of a shared component that affects the schedule of the project |
| Infrastructure | The permission policy and the identities; more quota |
| Quality | A change of the eval protocol or of the evidence standard after the freeze; what it cannot settle with another team |
| PMO | A change of the organization's rules, of the ledger structure or the package templates for example |
| Comms | Material for the advisor or for partners, before it goes out; a change of the material templates |

## Before you hand it in

Hold it against the template: every section is there and none was added, “Background” has three to five sentences, and no hint in angle brackets is left.
