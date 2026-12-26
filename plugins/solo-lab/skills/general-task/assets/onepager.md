# One-pager template (general task)

The one-pager is the main document of a general task, one and the same from the registration to the archive. The coordinator that leads the talk on requirements writes it.

## How to write it

Write two files of one name in `.solo-lab/packages/drafts/<team>/`: `<draft>.md`, the text, from the template below, and `<draft>.json` beside it, what the scripts need, from the example `onepager.json`. Leave out the title, the lines at the top and the sections “Status block” and “Activity log”: the script writes them.

- **To register it** the first section alone is enough, with `null` for `roster`, `skips` and `code_repo`; the check at the end of this page is for the version of “Refine idea”. What you have not asked yet is “open”.
- **Before the researcher agrees** read the six lines of the first section to them, one by one. What they said when they agreed goes into the request word for word.
- **At “Refine idea”** write the other sections and the three keys, then run `docs.py revise <ID> <draft>.md --note '<what changed>' --apply`.
- **When it was clear from the start** write all of it at once: one request then has the registration and the first two steps.

To check the two files, run `python3.12 -I .claude/solo-lab/bin/docs.py upload <draft>.md`. Without `--apply` it writes nothing. It names all that is wrong in the two files, or shows what the document will open with. With `--apply` it uploads them, and the output ends with what comes next.

| Key | What to write | When there is none |
| --- | --- | --- |
| `kind` | `"task"` | required |
| `title` | What is handed over in the end, in a few words that tell it from every other task | required |
| `short` | What the sessions of the task are called by, in the sidebar and on Feishu: `Quality-<short>`, `Infra-<short>`. 8 Chinese characters or 16 letters at most, no spaces | required |
| `from` | Your session, `"Product-coordinator"` for example. The first two steps and the archive are yours | required |
| `flow` | `"general"`. It cannot be changed after the registration | required |
| `source_task` | The ID of the project task this one goes on from, a number | `null` |
| `roster` | The teams that make, review and publish: `{"maker": "rnd", "reviewer": "quality", "publisher": "comms"}`. The maker and the reviewer are two teams. The words are `product`, `alg`, `rnd` (Engineering), `infra`, `quality` and `comms`. All three are named, also when a step is left out | `null` as long as it is not decided |
| `skips` | The steps left out, each with the reason: `spec`, `plan`, `build`, `review`, `ship`. `{}` leaves none out. The researcher is asked before `spec` is. When only the requirements are wanted, all five with one and the same reason | `null` as long as it is not decided |
| `code_repo` | The name of the code repository, as the researcher calls it, a new one included; its full path goes into the implementation plan. `"none"` when the task has none | `null` as long as it is not decided |

## Template

```markdown
## Confirmed intent
- Outcome: <what there is in the end>
- User: <who uses it>
- Why now: <what it is needed for, and by when>
- Success: <how one can tell that it is done>
- Constraint: <what leaves the least room: time, money, a rule>
- Out of scope: <what they do not want>

## Problem statement
<The problem in one sentence, as a question.>

## Recommended direction
<The way the researcher picked, and why not the others.>

## Key assumptions to validate
- <What has to be true for this to work, and how it is checked>

## MVP scope
<What is made this time: just enough to find out about the assumption at the top of the list.>

## Not doing (and why)
- <What is left out, and why>

## Open questions
- <What is not settled, who settles it, and by which step>

## Steps and owners
<Why the steps are split up this way. Who does each stands at the top.>
```

Write None where there is nothing to say.

## Before you hand it in

Hold it against the template: every section is there and none was added, each says what it has to in as few words as it can, and no hint in angle brackets is left.
