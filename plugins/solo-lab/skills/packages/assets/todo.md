# Background document of a researcher to-do (any session → the researcher)

What the researcher only has to do by hand, with no options to pick from, is recorded as a researcher to-do. The background document is not written by hand: run the command below, and the script makes the draft with the structure on this page, puts it under the node “Researcher to-dos” of the knowledge base, makes the work item in Feishu Project and a Feishu task for the researcher, and then tells the entry.

```bash
python3.12 -I .claude/solo-lab/bin/todo.py add --text '<what they are to do>' --why '<why>' --done-when '<how to tell that it is done>' --tried '<what you tried and what stopped it, or why it is theirs alone>' [--for <ID of the work item it belongs to>] [--body <more background.md>]
```

What they have to choose is not recorded here: write a quick decision (`brief.md`) or a decision package (`decision.md`).

## Structure of the document

```markdown
# Researcher to-do: <what they are to do, in one sentence>

- From: <name of the session that runs the command>
- Related work item: #<work item ID> (“None” if there is none)

## What you need to do
<--text. Write commands out in full: in which directory, in which window.>

## Why
<--why. What is stuck without it; links to the background: the Activity log, working notes, decisions.>

## Done when
<--done-when. How to check it.>

## What was tried
<--tried. What the session did itself, and what stopped it.>

## More background
<What the --body file has in it; without one this section is left out.>
```

## How to fill it in

- `--text` is something the researcher can act on without opening anything else: which machine, which directory, which command.
- `--why` says what is stuck without it, and until when.
- `--done-when` is a result that can be checked, such as “`echo $WANDB_API_KEY` prints something on the cluster”. Once the researcher reports it done, the session that asked checks against it.
- `--tried` says what you ran and what came back, the refusal word for word. What only a person can do needs no try: a login or a verification code, a payment, a word to somebody outside, something at a device, a click in Feishu that no script has. Say which it is. “The rules are cleaner when they do it” is no reason: see “How far a limit goes” in `CLAUDE.md`.
- Something urgent, such as a command that was stopped and needs their approval: ask them in the conversation first, and run this command at the same time to record it. Recording it does not keep them from doing it.
- Whether the researcher ticks it in Feishu tasks or tells the entry, it is settled. The entry or the session that asked runs `todo.py done <number or work item ID> --note '<their words, or what the check showed>'`; when the check shows that it was not done, the session that asked runs `todo.py reopen <number or work item ID> --note '<what is missing>'`.
