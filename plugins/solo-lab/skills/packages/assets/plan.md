# Work plan template (an assigned request: the task session that took it on → the coordinator of its team)

A request package of the relation Assigned settles only the goals, the acceptance criteria and what may be decided alone; how it is done is up to the task session that takes it on. Before starting, it writes a plan of how it will do the work and hands it to the one that assigned the work, who agrees to it at the step “Agree on plan” of the same-team request. Only then is it carried out. A plan is no task package: no work item is made for it. It hangs under the main document of the request, and its link is in the field “Work plan” of the work item. It is for a same-team request alone: whoever takes on “Build” of a project task writes no plan.

| Who | What they do |
| --- | --- |
| The task session that took it on | Writes it by the template below, uploads it with `docs.py attach <work item ID> plan_link <plan file> --apply`, then gives the path of the file to the one that assigned the work with 【Notice #ID】 |
| The coordinator that assigned it | Holds two things against the request package: whether the acceptance criteria can be met this way, and whether the resources are enough. If so, asks the scribe to confirm “Agree on plan” (required fields: `plan_link=@<plan file>`), then tells the task session to begin with 【Go ahead #ID】. If it has to change, says what to change and does not confirm |
| The scribe | Confirms the step “Agree on plan” and puts the link of the plan into the field “Work plan” |

What a plan says differs by team. Engineering writes an architecture plan, Infrastructure a maintenance plan for the experiment environment, Quality a plan for splitting the test set, Algorithm an experiment plan, Product a research plan, Comms the outline of the material; long material goes by sections, and each section goes to the one that assigned the work with 【Notice #ID】 once it is written. What each team has to state is in `.solo-lab/org/org.md`, on the line of the task session of your team, and in your role text.

## Template

```markdown
# <name of the task>

- Work item: #<work item ID of the assigned request>
- Author: <team> task session (session name)
- Version: 1 (<YYYY-MM-DD>)

## How I understand the request
<In your own words, what is to come out of it and when it counts as done. Where the request package can be read two ways, say so here; the one that assigned the work answers it when agreeing to the plan.>

## How it is done
<What a plan of your team has to state, in enough detail for the one that assigned the work to judge whether the acceptance criteria can be met this way.>

## Lessons checked
<First run `python3.12 -I .claude/solo-lab/bin/docs.py lesson show` for the lessons of your team, then `docs.py lesson show --index` for those of the others. One line for each that applies: its number, whether you do what it expects by default or not, and why not if you do not; “None” if none applies>

## Resources and deadline
- How much it will probably take:
- When it will be delivered: <date, YYYY-MM-DD. First run `python3.12 -I .claude/solo-lab/bin/ledger.py took same_seq` to see how long requests of this kind really took in this project, and go by that pace; when there are none, estimate by how long the work itself takes. Do not reckon back from a hard deadline outside>

## What is left out, and risks
<What is not done this time; which step is the most likely not to work out, and what to do then.>
```

## How to fill it in

- Do not start before the plan is agreed to. Reading code, looking things up and trying the smallest possible example are fine; spending compute and changing shared files are not.
- “How it is done” goes as far as is needed to judge it, and is no manual. When you cannot write it, most likely the goals or the acceptance criteria of the request package are not clear: first ask the one that assigned the work.
- You do the work yourself and pass it to no other task session of your team. What needs another team goes into the delivery, and the coordinator of your team sees to it.
- Once the plan is agreed to, this document is not changed any more. Adjustments within bounds you decide yourself and record under “Changes to the plan” of the delivery. To change the goals or the acceptance criteria, or to go beyond the limit on resources or beyond the plan, stop and tell the one that assigned the work. Once it agrees, you write the next version (version number plus 1) and upload it again, and it asks the scribe to put the new link into the field “Work plan”, with one sentence on what this version changed, which the scribe records as a comment.
- When it cannot be done, write a plan as well: what is missing and what you suggest. The one that assigned the work changes the request by it, or brings a decision to the researcher.

## Example: a research plan by Product task session

The request is the first package in `references/examples.md` (#2001, the requirements doc for the code optimizer).

```markdown
# Requirements doc for the code optimizer

- Work item: #2001
- Author: Product-cost-report
- Version: 1 (2026-10-20)

## How I understand the request
A requirements doc that can be signed, with the answer to two questions: whether a code optimizer is worth building, and what counts as success. Acceptance criterion 2, “The state today is backed by experiment logs or interview notes”, I take to ask for both: the logs give the numbers, the interviews explain them.

## How it is done
- Whom to ask: the four engineers of the recommendation team who iterate on the model.
- What to collect: how many changes they try a week, how long a change takes from the idea to the merge, and where it gets stuck.
- Outline of the interviews: first the last change that was not merged, then what they look at in a review.
- The state today: count the changes a week in the experiment logs of the last quarter, and check the numbers in the interviews.
- Pilot: two engineers use it for four weeks, to see whether they use it without being reminded.

## Lessons checked
None: Product lessons has no entries yet.

## Resources and deadline
- How much it will probably take: three interviews of one hour each.
- When it will be delivered: 2026-11-02 (the last 4 requests of this kind took 9 to 14 days, which matches the date the request package asks for).

## What is left out, and risks
How the algorithm of the optimizer works is not looked into. Risk: the engineers may not find the time, and only two interviews may take place; if two are enough to get through the outline, there is no third.
```
