# Quick decision template (the coordinator of any team to the researcher)

Whatever the researcher has to decide or confirm reaches them as a link to a Feishu document that has the background. In the conversation each matter takes the four sentences of “How you ask” in `CLAUDE.md`. First see which document it is:

| What they have to do | What to write | Work item |
| --- | --- | --- |
| Sign or approve; decide what cannot be undone, or what changes the scope, the success criteria, what is frozen or the organization's rules; decide what takes something done by their own hand afterwards | A decision package (`decision.md`) | A Decision, in the decision queue |
| Nothing: it can be undone, and spending stays within what they allowed | Nothing. Do what you would recommend, and list it in your next summary or delivery | None |
| Pick one where their taste settles it, or something only they know | A quick decision, one for each matter | None. It gets one when they decided and it is promoted |
| Do something by hand, with nothing to choose | A researcher to-do (`todo.py add`) | A Researcher to-do |

A quick decision is no task package. It is not registered, it is not in the decision queue, nothing of it happens by default: it waits until the researcher decides. The script writes their answer into the same document. Feishu Project keeps only the decisions that are looked up again later, so each quick decision says whether you advise to promote it.

| Step | Who | What |
| --- | --- | --- |
| Write and upload | The coordinator that needs it decided, or the entry | Write it as below, run `docs.py brief <draft>.md --apply`, then send the router a 【Notice】: what the researcher has to confirm in one sentence, the link, and whether you advise to promote it |
| Pass it on | Router and entry | The router passes the sentence and the link on to the entry as they are; without a link it goes back to the author. The entry gives both to the researcher |
| Decide | The researcher | They answer in the conversation, or comment on the document and say that they are done. Whether it is promoted is theirs to say. When they say nothing about it, your advice counts |
| Write it back | Entry | `docs.py brief <link or draft> --words '<their words>' --apply`, with `--promote yes` or `--promote no` when they said so. It puts their words into the document and “Decided \| ” in front of its title. The entry tells them in one line whether it is promoted, and gives their words to the router, who passes them on to the author |
| Promote | The author | When it is promoted, `docs.py brief <draft>.md --package --apply` writes the two files of a decision package from the quick decision and the researcher's words. Fill in the keys it names, then take the steps it prints: upload it, have the scribe register it and confirm the step “Decide”, write the ID into the document |

`ledger.py query briefs` lists all quick decisions, those that wait and those that are decided. `ledger.py query queue` has those that wait below the decision queue.

## How to write it

Write two files of one name in `.solo-lab/packages/drafts/<team>/`: `<draft>.md`, the text, from the template below, and `<draft>.json` beside it, what the scripts need, from the example `brief.json`. Leave out the title, the lines at the top and the table of the options: the script writes them.

To check the two files, run `python3.12 -I .claude/solo-lab/bin/docs.py brief <draft>.md`. Without `--apply` it writes nothing. It names all that is wrong in the two files, or shows what the document will open with. With `--apply` it uploads them, and the output ends with what comes next.

| Key | What to write | When there is none |
| --- | --- | --- |
| `kind` | `"brief"` | required |
| `title` | What is to be decided, as one question that can be told from every other one | required |
| `from` | Your session, `"Alg-coordinator"` for example: a coordinator or the entry. A task session writes what it needs decided into its delivery doc | required |
| `source_task` | The ID of the project task it belongs to, a number. The document goes under “Decisions” of that task: do not change the ID after the upload | required |
| `raised_by` | The ID of the work item this came out of | `null` |
| `options` | The ways to do it, two or more, each `{"name": "…", "consequence": "…"}`: a name of a few words; what happens then, what time or money it takes, whether it can be undone | required |
| `executor` | The session that carries it out once it is decided, mostly yours | required |
| `promote` | `true` when you advise to promote it, otherwise `false` | required |

To change it before the researcher decided, change the two files and run the same command again: the link stays the same. An edit of the researcher on the web stops the command, which lists what each place was and is now. Bring the edits into the two files and add `--replace`. Once they decided it is not changed any more: when things have changed, write a new one.

## Template

```markdown
## What this is about
<In words that somebody who read none of the material understands: what is to be decided, and which purpose of the researcher it bears on. When an option goes against a document or their words, begin with that and the reason that stood there.>

## Why now
<What is held up as long as this is not decided, and until when.>

## Recommendation
<Which option, and why. Why you advise to promote it, or not to.>

## References
<Links to Feishu documents. Material of a few lines stands here in full.>
```

## Rules

- Before you write one, see whether it has to be asked at all: “What you ask the researcher, and how far a limit goes” in `CLAUDE.md`.
- One matter in each. Several matters are several quick decisions, and the entry lists them line by line.
- The researcher can answer without looking anything up. Whatever name, number or list comes up is explained under “What this is about”: what it is, where it is, where it comes from. Write a list out, not “those ten” or “the four that are running”.
- When an option leaves a case, a check or an output out of the result, it begins with that: what is missing, who will mind, and what it costs to close the gap. An option that sets a limit also says why, and when the limit would not hold.
- List only ways to do it. “Do not approve” is no option: the researcher can always say so. To go on as now is a way too: say what stays as it is.
- When an option cannot be undone, needs something done by the researcher's hand, or changes the scope or the rules, write a decision package instead.
- Advise to promote it when other sessions go by it later or somebody will look it up again: it adds or lifts a constraint, puts something off until a certain point, or picks one of two ways on which later work is built. Advise against it when it concerns this one step alone and is over with it.
- The researcher cannot open a path on this machine. Hang long material they have to read under the work item it belongs to, with `docs.py page`, and give the link.

## Before you hand it in

Hold it against the template: every section is there and none was added, each says what it has to in as few words as it can, and no hint in angle brackets is left.
