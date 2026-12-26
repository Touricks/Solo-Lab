# Task list template

The pieces the work is done in, for the maker. They stay in this file: none of them becomes a work item in Feishu.

## How to write it

Write `tasks/<work item ID>/todo.md`, then store it:

```bash
python3.12 -I .claude/solo-lab/bin/docs.py attach <ID> code_tasks tasks/<ID>/todo.md
```

As it stands it writes nothing and names what is wrong; with `--apply` at the end it stores the document.

- One section for each task, titled with its number and what there is once it is done. The four lines under it are hints, not a form: leave out the one that says nothing, add what the maker needs.
- After each task the whole still runs, and one can tell by that task alone whether it was done. A title that joins two results is two tasks.
- Put what is least certain first, and what others build on before them. Two to five tasks that belong together are a group: the maker has each group checked, then sums it up.
- The researcher does not approve this document. A task that comes up against the “Ask first” list of the spec names the decision it waits for, under “Dependencies”.

## Template

```markdown
## Task 1: <what there is once it is done>
<What to do, in one or two sentences.>

- Acceptance criteria: <what is true afterwards, seen from outside>
- Verification: <the command to run, or what to look at>
- Dependencies: <which tasks this one builds on, by number. None when it stands alone>
- Files likely touched: <paths>
```

The maker adds a line “Done: <commit, or where the result is>” once a task has been checked.
