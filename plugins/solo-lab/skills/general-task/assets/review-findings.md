# Code review doc template

What the reviewer found when they held what was made against the spec. It is stored whether the work passes or not.

## How to write it

Write `tasks/<work item ID>/review.md`, then store it:

```bash
python3.12 -I .claude/solo-lab/bin/docs.py attach <ID> code_review tasks/<ID>/review.md
```

As it stands it writes nothing and names what is wrong; with `--apply` at the end it stores the document.

- Under “Must fix” goes what breaks the spec: a success criterion that is not met, something under “What must not change” that did change, a thing the spec rules out. One row there and the work does not pass.
- A formal batch without a recorded check before it (`gap-check.md`) goes under “Must fix”: look for the record in “Rules of this task”. So does a gap the researcher was not told of.
- Everything else is “Suggested”, a fault that was there before included. Suggestions alone do not hold the work back.
- Material that people read or watch is also held against its reader, apart from the check of the facts: name each statement that the reader has no use for, by “What goes into material for a person” in `CLAUDE.md`. It is “Suggested”, unless a success criterion on the reader is not met. Do not ask for a detail or a disclaimer to be put back only because it is true.
- Say what you saw and what has to be true for it to pass. How to get there is up to the maker, and you change nothing yourself. That you would have done it another way is no finding.
- When nothing is wrong, say so and leave both sections at None. The evidence in “What was reviewed” then shows what you looked at.
- Without a code spec you hold it against the one-pager: “Success”, “Constraint” and “Out of scope” of its first section, and “Not doing (and why)”.

## Template

```markdown
## What was reviewed
- What: <the commit and the branch, or the thing and its link, as the delivery doc has them>
- Held against: <the code spec or the one-pager, with its link>

| Point of the spec | Met | Evidence |
| --- | --- | --- |
| <every success criterion, and every point under “What must not change”, one row each> | <yes or no> | <what you ran or read, and what came out> |

## Verdict
<Passed or Not passed, and why in one sentence.>

## Must fix
| Point of the spec | What was seen | Passes when |
| --- | --- | --- |
| <the point> | <where, and what happens there> | <what has to be true> |

## Suggested
- <What was seen, and what it would be good for>
```

An empty section says None.

## When it does not pass

Store the document all the same, with the command above and `--apply`: it prints the link and leaves the field “Code review doc” of the task empty, which only the confirmation of “Review” fills. Then send the scribe a request to take the task back, with the link in the reason. The scribe runs:

```bash
python3.12 -I .claude/solo-lab/bin/workitem.py rollback <ID> --to <step> --by <session of the reviewer> --reason "<what is wrong, in one sentence>, see <the link>"
```

Here `<step>` is “Build”, or “Plan” when the way it is built is what cannot meet the spec. No decision is needed. Whoever has that step gets the reason and the link. The next review is a new document. When it is put into the field, the script moves the one that did not pass under it.
