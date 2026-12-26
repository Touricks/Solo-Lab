# Implementation plan template

How the code is built, what else was weighed, and why this way. It is not the experiment plan: that one says which conditions are run, in which order and what each part costs. An experiment without new code has no implementation plan.

## How to write it

Write `tasks/<work item ID>/plan.md`, then store it:

```bash
python3.12 -I .claude/solo-lab/bin/docs.py attach <ID> code_plan tasks/<ID>/plan.md --acceptance <request ID> --environment <request ID>
```

As it stands it writes nothing and names what is wrong; with `--apply` at the end it stores the document.

- `--acceptance` is the request to Quality for the acceptance, `--environment` the one to Infrastructure for the environment. Send both once the plan is written, see “Three teams start together” in the skill, then store the plan with their IDs. For a team that has nothing to prepare write one sentence on why instead of the ID. The document opens with the two. A formal experiment leaves them out.
- Read the code spec and the code it touches first. What the spec already says is not said again here.
- The table under “Architecture decisions” is the record of the project of why a thing is the way it is: whoever comes later reads it before choosing again. It holds the choices that are costly to change, not every small one. A choice that replaces one of an earlier task names that task under “Why”.
- The researcher does not approve this document. Where a choice is on the “Ask first” list of the spec, write the decision package and wait for the answer before you hand the plan in; then put the ID of the decision under “Why”.
- When the plan turns out not to work during “Build”, Alg-coordinator changes it and stores the next version. The maker says what is wrong and does not rewrite it.

## Template

```markdown
## How it works
<The parts, what goes from one to the next, and where in the code each one is. Which piece is tried first, because it is the least certain.>

## Architecture decisions
| What was chosen | What else was weighed | Why | Cost of changing it later |
| --- | --- | --- | --- |
| <the choice> | <the others, one of them often “leave it as it is”> | <what settled it> | <what has to be done again> |

## Commands, structure, style and tests
- Commands: <the full commands that build, run and check it>
- Structure: <the full path of the repository or directory, and what goes where>
- Style: <what the code around it does; one short example says more than rules>
- Tests: <where they are, how one of them is run by itself, what is tested by hand>
```

## Before you hand it in

Every section is there. One without anything to say has one sentence on why, such as “No choice here is costly to change”. No hint in angle brackets is left.
