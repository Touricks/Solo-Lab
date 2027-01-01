# Delivery doc template of a general task

What the maker hands over at the end of “Build”. The reviewer and the researcher open it and see where the thing is, that it runs, and what is missing. The answer to a request package has a template of its own, `delivery.md`.

## How to write it

Write `tasks/<work item ID>/delivery.md`, then store it:

```bash
python3.12 -I .claude/solo-lab/bin/docs.py attach <ID> delivery_link tasks/<ID>/delivery.md
```

As it stands it writes nothing and names what is wrong; with `--apply` at the end it stores the document.

- Keep it to one screen. The checks of the single tasks are in the task list; here is only what holds for the whole.
- Go through the whole thing from start to finish before you write the second section. The review opens with that section; without evidence in it there is nothing to hold against the spec, and the work does not pass.
- “Runs” is there when anything was run to find something out: each run with its ID and its result, failed ones too. “What was found” is there when the task looked for a direction. Leave out the one that does not apply.
- When there was a formal batch, “Runs” names the check before each one, by its number in “Rules of this task” (`gap-check.md`).
- After a review that did not pass, write the document anew. The one before it stays below the new one.

## Template

```markdown
## What was delivered
- <A thing>: <where it is: the repository, the branch and the commit, or a full path, or a link>
- How to take it back: <what to undo, for whoever publishes it>

## End-to-end run
<What was run or opened, from start to finish, and what came out.>

- Evidence: <the file with the output, or a link>

## Runs
- <run ID>: <what was tried>, <what came out>. When nothing was run, one sentence on why
- Check before batch <name>: <its number, and the gaps with what the researcher said of each>. None when there was no formal batch

## What was found
- <An answer to a question of the spec>, by <run ID or source>
- Worth testing: <a hypothesis>, because <what points to it>. It is no conclusion: a formal experiment tests it

## Not done and why
- <What the spec asks for and is not there>: <why>. None when everything is there
```

## Before you hand it in

“What was delivered”, “End-to-end run” and “Not done and why” are there, and the other two where they apply; every place it names can be opened, and no hint in angle brackets is left.
