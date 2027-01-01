# Code spec template: a change of what is in use

For a change of code or a document that is in use, also when most of the work is new. For something that is not there yet take `code-spec.md`.

## How to write it

Write two files in `tasks/<work item ID>/`: `approves.md` from the first block, what the researcher approves, and `spec.md` from the second, everything else. Then store them as one document:

```bash
python3.12 -I .claude/solo-lab/bin/docs.py attach <ID> code_spec tasks/<ID>/spec.md --approves tasks/<ID>/approves.md --cost-cap-usd <number> --input-output '<text>' --how-it-runs '<text>' --passing '<text>'
```

As it stands it writes nothing and names what is wrong; with `--apply` at the end it stores the document. The document then opens with the heading “What approving this means”, the line “Spending cap” and your `approves.md`; below them comes `spec.md`.

- What the researcher approves stands in `approves.md` alone, and one can read it without anything else: no numbers of other documents, no names that are explained elsewhere. `spec.md` does not say it a second time.
- Under “Limits that can leave something out” goes every limit of the spec that can take data, cases, models or a result out, also one that seems to touch nothing today. Once the spec is approved, its author records each as a rule, with the session as the one who proposed it: `docs.py rule add … --reason-from proposal`.
- The spending cap is the number after `--cost-cap-usd`, 0 when nothing is spent. A formal experiment leaves it out: the line then says that it is the total budget of the task.
- Engineering, Quality and Infrastructure start on this document together, before there is any code, so it says three things in a sentence or two each: `--input-output`, what goes in and what comes out, with an example; `--how-it-runs`, the command, or where it is opened, and what has to be there; `--passing`, the result that counts as passing, for each success criterion. They stand under “What the teams build against”, below what the researcher approves. A formal experiment leaves them out.
- After the approval, any other word in `approves.md` and any other cap is asked for again. The rest of the document may change; store the next version.
- Commands, directories, code style and how to test belong into the implementation plan.
- “What must not change” has at least one line. Look for them in the tests there are, in the commands and file formats others use, and in what other sessions are working with.

## Template

`approves.md`:

```markdown
### What we build
<What there is when it is done, in one or two sentences.>

### Success criteria
- <A result one can see>. Seen by: <the command, the test or the file that shows it>

### What must not change
- <What stays as it is>. Proved by: <a test, a command, a comparison>. Meant to change: <the exception, or none>

### Limits that can leave something out
- <A limit that can take data, cases, models or a result out>. Why: <the reason>. It rests on: <what has to be true>. Missing because of it: <what, who will mind, and what closing the gap costs>. None when there is none

### May decide alone
- <A thing the sessions settle without asking, within the cap. None when there is none>
```

`spec.md`:

```markdown
## Objective
<Why it is changed, and who gains what.>

## Current behavior
- <How the part that is touched works now, with the file and the line>

## New behavior
- <The same input: what came out before, and what comes out afterwards>

## Boundaries
- Always: <what holds all through this task>
- Ask first: <what needs a decision of the researcher before it is done, a new dependency for example>
- Never: <what is not done at all>

## Open questions
- <What is not settled, who settles it, and by which step>
```

## Before you hand it in

Hold it against the template: every section is there and none was added, each says what it has to in as few words as it can, and no hint in angle brackets is left.
