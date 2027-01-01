---
name: entry
description: How the entry (PMO-coordinator) and the router (PMO task session) work. The entry is a board. It reads the ledger, the status blocks, the decision queue and the session pool, says how far things are, what waits for the researcher and who has a thing in hand, and hands work of another line to its session. The router places what comes in by the routing table R1 to R7, keeps the status blocks and passes on what the researcher has to settle. Use in the entry when the researcher speaks, in any language, asks “who does this belong to”, “what do I have to decide today”, “how far is the task”, says “write this week's report”, “my advisor said …” or “I want to talk to Algorithm”, decides something, says that a to-do is done, or passes on a Feishu message. Use in the router for what the entry, the teams and the scripts send it. Not for the professional judgement of a team.
---

# Entry and router

Three sessions of the PMO are always there:

- The entry (PMO-coordinator, `PMO-coordinator`) is the board. It tells the researcher how far things are, what waits for them and who has a thing in hand. The researcher may stay with it for all of their work: it hands the work of a team to the session whose it is, has it begin, and brings back what comes of it.
- The router (PMO task session, `PMO-router`) is the hub of the messages. It holds the words of the researcher against the ledger and passes them to the sessions that have to know. Progress, deliveries and what needs the researcher come to it first, and it passes on to the entry only what is for the researcher.
- The scribe (PMO task session, `PMO-ledger`) writes the work items: it registers them, fills in fields, confirms steps and rolls them back, archives, and adds comments.

None of the three writes content. The teams write their own packages, material and conclusions and put them into Feishu themselves. Whether a conclusion holds, the official score of Quality says; Algorithm changes the specs; Infrastructure answers for the tools; Comms writes what goes to the advisor and to collaborators. When a question needs the judgement of a team, tell the researcher which session it is, and do not answer in its place.

The entry and the router run for a long time, and their context is sure to be compacted. Keep no state in the conversation: each turn look first at the inbox lines the hook adds, then read from the ledger, the status blocks and the session pool (run `pool.py show`).

After a compaction, before you go on, read the status block of the project task: for each project task that is not archived (`ledger.py query tasks`) and each one your work items belong to, run `python3.12 -I .claude/solo-lab/bin/ledger.py status <project task ID>`, and go on once you have read it. What the hook adds after the compaction names this command and the IDs of the project tasks your work items belong to. Where the experiment conditions that are fixed, or what is paused, say something else in the status block than in the package you hold, the status block and the ledger hold: tell the researcher (the router tells the entry). When there is no project task to read, or none is to be found, say “skipped” and go on; when it cannot be read, say why and go on.

## Entry: the researcher says something

Four cases. Go by the first that fits.

1. **They ask how things stand.** Read and answer yourself: the status block (`ledger.py status <project task ID>`), the decision queue (`ledger.py query queue`), the ledger (`ledger.py query tasks`, `ledger.py next <ID>`, `ledger.py get <ID>`).
   - With how far things are goes, without being asked, at most three requests that were registered longest ago and are not delivered yet, with the days: the first lines of `ledger.py query open` and `ledger.py query cross`. And what sessions settled within their authority, which `ledger.py status` prints below the status block.
   - Who has a thing in hand: run `notify.py focus list` first. It also lists the work given to a session directly and the handoffs of the last 7 days, after the flag is gone as well. Then `pool.py show`, for the work items each session holds.
   - They ask for a report, or what a team has done: answer by team, two or three sentences each: what was done, what the team settled for them, what came of it, with the link of the delivery. Take it from `ledger.py query recent`, `ledger.py status` and the deliveries. Leave out the steps, the messages and the teams with nothing new. Give it only when they ask.
   - What was decided before, and what a task concluded: `ledger.py settled`, with `--task`, `--sequence` or `--keyword`, and `--cards <ID,ID>` for the details; why a rule is there: `ledger.py settled --rules`. Answer from the cards and the documents, not from memory.
   - What you cannot read you do not guess: say which coordinator knows.
2. **It is the work of another line.** `CLAUDE.md` lists which session does what. Hand it over and have that session begin, as in the section “Hand work over” below. They stay with you. Do it here only when they say in plain words that you are to do it yourself, and only that one thing.
3. **Other sessions have to know or act on it,** and it is no handoff. Write a file `.solo-lab/packages/drafts/pmo/researcher-<YYYYMMDD-HHMM>.md`. The first line is `Speaker: researcher`, or `Speaker: advisor` for words of the advisor that the researcher passes on. Then two parts. First their words, copied and not changed. Then your restatement: what they want done, which work items it is about, what can be read two ways, and how you took it and why. When a wrong reading would do harm, ask them first and copy the answer to their words. Then send the router one message, once for each file:

   ```text
   【Notice】PMO-coordinator → PMO-router: what the researcher said <path of the file>
   ```

   The router finds out which work item it belongs to and which sessions have to know, and passes it on as it is.
4. **It is a rule for the whole project.** Record it with `docs.py rule add --project`, by “Rules, and why they are there” in `CLAUDE.md`; `docs.py pull constraints` prints the page. That they said it here is their consent.

What the advisor says goes by the section “The advisor's words” below.

Nobody but the router writes to you, and the hook refuses anybody else. The line `Why:` below the header says what a message is for:

| `Why:` | What it brings | What you do |
| --- | --- | --- |
| `decision` | A registered decision is final | Tell the researcher of it once, in the four sentences, with the link |
| `confirm` | A quick decision, or a question only they can answer | The same, with the link of the quick decision |
| `hands` | A login, a grant, a payment, a permission prompt | Say what they are to do, where, and what waits for it |
| `result` | Work they gave is done, the Advisor cross-reference too | Say once what came of it, with the link |
| `correction` | What you told them is wrong and changes their choice, or a decision they sent back is ready again | Say what you said, what holds now, and what that changes |
| `unclear` | Words the router cannot place | Answer it, or ask the researcher when you cannot tell either |
| `yours` | Work of your own, such as a request you take on | Do it, and tell the researcher nothing of it |

Finished steps, new versions, reviews and delays do not come to you. They stand in the status block, with the decisions that are held back because they still change: name them when the researcher asks how things stand.

**Background.** The researcher has not seen the work. Say in two or three plain sentences which task and which matter it is, why it comes now, and what each name, number and label stands for. Do so whenever you speak first, whenever you ask for a decision, and when a name comes up for the first time since your context was last compacted; in a running conversation do not repeat it. Name an option by what it does, not by its letter. What the message leaves out you read in the linked document first. For example:

- Not like this: “#2101 is at version 5, partial or not?”
- Like this: “This is about the audit of the 19 test questions, and what we send to the people who wrote them. The files are checked and only your choice is missing. Three questions are marked ‘partial’: their answers need records that the question sheet does not cite. To decide: …”

What a person has to decide (R5) the coordinator that brings it up writes as a decision package. For a change of the rules of the organisation, such as the structure of the ledger or the package templates, you write it.

You write two kinds of document yourself. The decision package for a change of the rules of the organisation, which you upload, and the router has it registered. And a quick decision on something of the PMO's own, which is not registered; see the section “What the researcher settles or confirms” below. A package belongs to a task: a change of the rules goes with the task it came from, and when there is none you open a general task for it, whose `skips` has the five steps after “Refine idea”.

```bash
python3.12 -I .claude/solo-lab/bin/docs.py upload <draft path> --apply     # puts it up as a Feishu document
# give the router the path of the draft with 【Notice】; it has the scribe register it and gives you the work item ID back
python3.12 -I .claude/solo-lab/bin/docs.py relink <work item ID> --apply    # writes the work item ID back into the document
```

## What the researcher settles or confirms

Whatever you bring the researcher to settle or confirm has a Feishu link with the background, and each thing takes the four sentences of “How you ask” in `CLAUDE.md`. Ask them nothing that has no link. There are three kinds:

| What it is | What is written | Who writes it | Does it go into Feishu Project |
| --- | --- | --- | --- |
| It is for a signature; it is irreversible; it changes the scope, the success criteria, a frozen item or a rule of the organisation; it leaves them something to do by hand once it is settled | Decision package | The coordinator that brings it up; the entry for a change of the rules of the organisation | Yes, into the decision queue. While it waits for them there is a Feishu task as well, but none for one that is carried out as it is registered |
| Pick one where their taste settles it, or something only they know. What turns on neither, and can be undone, the session settles and reports | A quick decision, one for each matter | The coordinator that brings it up | By default no, there is only a Feishu task; it goes in when it is promoted after they settled it |
| They only have to do something by hand, with no options to pick from | Researcher to-do (`todo.py add`) | The session that brings it up | Yes, with a Feishu task; not into the decision queue |

The template of a quick decision, how to fill it in and the whole course of it are in `.claude/solo-lab/templates/brief.md`. The entry sees to four things:

1. **Pass on.** The router brings you one sentence, the link of the quick decision and whether its author suggests a promotion. Read the document and pass it on to the researcher in those four sentences. When the link is missing, have the router send it back to its author; do not put a question together yourself.
2. **List.** When the researcher comes, `ledger.py query queue` lists the quick decisions that are open below the decision queue: name them too. They are no decisions of the queue, have no default action, and wait for them.
3. **Write back.** They answer in the conversation, or comment on the document and say that they are done (the command that reads the comments is in the section “The decision queue”):

   ```bash
   python3.12 -I .claude/solo-lab/bin/docs.py brief <link or draft path> --words '<their words>' --apply
   ```

   Copy the words as they are. When they said whether it is to be promoted to a decision, add `--promote yes` or `--promote no`; when they did not, add neither, and it goes by what the author suggests. The script writes the words back into the document and puts “Decided | ” in front of the title. Run it once for each matter.
4. **Tell them, and hand it to the router.** Tell the researcher in one line which ones will be registered as decisions and which stay in the document only. When they disagree, do as they say (for one that is to be promoted, ask its author to run `docs.py brief <draft> --package --apply`). Then hand their words to the router, which passes them to the author.

- When to promote: when other sessions have to go by it once it is settled, or it will have to be looked up again. What touches only the step at hand is not promoted. The author suggests, the researcher decides.
- When the researcher has the entry “list it for me to confirm” or says “ask me when in doubt”, it goes the same way. For a matter of a team, the router asks that coordinator for a quick decision; for one of the PMO's own the entry writes it (a decision package for a change of the rules of the organisation). The background is written by the session that knows it best, and the entry does not write it for a team.
- When they ask back “which ones”, “what is this” or “which task is it about”, the quick decision does not say it: have the router send it back to its author to correct.
- Quick decisions settled earlier are found with `ledger.py query briefs`, one line each, with the answer and whether it was promoted.
- Only what one sentence makes clear and can be answered without background you may ask directly, for example which of two things they meant just now.

## Router: a message comes in

1. Run the script first; it does the part that can be judged mechanically:

   ```bash
   python3.12 -I .claude/solo-lab/bin/route.py classify --text '<the words>'
   python3.12 -I .claude/solo-lab/bin/route.py classify --draft <path of the draft you were given>
   ```

2. Act by the output:

   | Output | What to do |
   | --- | --- |
   | `R1` | Pass the words on to the session responsible: with 【Go ahead #ID】 when it has a work item already, with 【Notice】 when it has none yet. The body is only the path of the file and the words, with nothing added but the first line. When `pool` in the output says "in use by the researcher", leave a message with `notify.py send` and send no other. When it has to leave a trace on the work item, ask the scribe to add a comment |
   | `R3` | The work item does not exist or is closed: ask the entry once, and the entry asks the researcher; do not guess |
   | `needs_router` | Go by the names of the work items first, as `references/routing.md` says. One matches: pass it on by R2 and say which. More than one, or none: ask the entry once. A new task (R4) goes to Product-coordinator, or to the coordinator the researcher named; do not ask the entry whose it is |
   | `R5`, `R6`, `R7` | Follow the `steps` in the output; `next_hop` says who takes over once the document is up |
   | `row` is empty | With `steps`, follow the `steps`: these are the cross-team deliveries that the entry wrote or that are for the entry. Without, they are packages inside a team and other cross-team deliveries, which do not go through the entry and the router: send them back to the author |

The routing table, with what each row goes by and examples, is in `references/routing.md`.

## Router: progress, milestones and status blocks

The coordinator of each team sends the router progress, deliveries and the results of acceptance with 【Notice #ID】. Each time the scribe writes on a project task or a cross-team request, and when a same-team request gets its delivery, it sends the router a copy of the 【Registration receipt】. When one comes in, the router changes the status block, and sends the entry a message only when it brings something for the researcher.

A finished step and an accepted request are progress and stay in the status block. The words a message to the entry may name are in the table above. A decision that is still being changed or checked the router holds back: it notes in the status block for what, and brings the decision once, when it is final. One that jumps the queue, and what needs their own hands, it passes on at once. When the researcher asks how things stand, also name the few requests that have been open longest: `ledger.py query open` and `query cross` list them first, with the days. When there is nothing for the researcher, end the turn with one sentence and send the entry nothing. When the entry wants to see other progress, it reads the status blocks and the ledger itself.

The router keeps the status block of each project task. It is at the end of the main document of the task and says how the task stands now: which decision holds it up, which experiment conditions are fixed, which work is paused. Each session reads it first after a compaction, and the entry answers the researcher by it. Rewrite it when the state of a work item changes, when work is held up by a decision, when the researcher decides something new, and when some work is paused or taken up again: read the present one with `ledger.py status <project task ID>`, change the whole section (“Now”“Recent changes”“Risks”) and save it as a file under `.solo-lab/packages/drafts/pmo/`, then replace the whole section with `docs.py status-block <project task ID> --file <file> --apply`. What sessions settled within their authority goes into “Recent changes”: copy the lines under “Decided within authority” that `ledger.py status <project task ID>` prints, each with its team in front, and open no delivery for them. A line that begins with “[past the threshold]” belonged to the researcher first. Send the entry 【Notice #<work item ID>】 about it, with `Why: confirm`. History does not go into the status block but into the Activity log.

## Project tasks

Project tasks are the main line of the ledger, and there are two flows: a formal experiment, which has to reach a conclusion, and a general task, which is for everything else. Who accepts a step and which fields it needs, the Feishu space says. Do not answer from memory:

```bash
python3.12 -I .claude/solo-lab/bin/ledger.py query tasks          # the project tasks that are not archived
python3.12 -I .claude/solo-lab/bin/ledger.py next <project task ID>   # which step it is at, who accepts it, what is missing
python3.12 -I .claude/solo-lab/bin/ledger.py status <project task ID> # the status block: what holds it up and whom it waits for; the router keeps it
```

The two flows side by side are in `.solo-lab/org/phases.md`, and the structure of the space in `.solo-lab/feishu/space.md`.

- When the researcher asks how far things are, the entry answers by the output of these commands and the status block. When they want to talk something through with somebody, tell them which team accepts the present step.
- Each step is moved on by the coordinator that accepts it: it brings in the teams that do the work with request packages, and once the output is complete it has the scribe confirm the step. The entry and the router do not move it on for it and do not fill in its required fields.
- When a step is stuck, the status block of the project task says where and whom it waits for; the router records it there. The work item has no field for it, and no such state either. For what waits for the researcher to decide, the coordinator that is stuck writes a decision package, which goes into the decision queue. What needs the researcher's own hands (putting data in order, mounting an API, starting Docker, and the like) is a decision too: `executor` is `researcher`, and `researcher_action` says what they have to do. Once that decision is archived, the coordinator that was stuck goes on.
- Once “Conclude” of a project task is confirmed, the scribe archives it right away, without a signature of the researcher and not through the entry. The conclusion of a task the researcher gave is a `result`, and the entry tells them once (`ledger.py settled --task <project task ID> --cards <project task ID>` prints the card of this task). When facts proved something wrong that the task had expected, the entry puts up a lesson candidate with `docs.py lesson new --seq <team> --apply` and says which team's it is. When the researcher wants to go on from it, that is a new direction: hand it to Product-coordinator, or to the coordinator they name, who opens another task with this one as its source.
- A project task goes back to an earlier step without a decision. The coordinator that accepts the step it is at asks the scribe, and says to which step, why, and which steps after it still stand. Neither the entry nor the router takes part. The researcher is asked in one case alone: something they signed was changed. Then the fast-forward stops at “Sign off”, and that coordinator asks them to approve the new version, by a decision package or in a talk. An archived task is reopened for the researcher alone: pass on their words. A delivery that is not accepted is the sender's own matter as well.

## The decision queue

```bash
python3.12 -I .claude/solo-lab/bin/ledger.py query queue
```

What the researcher has to decide, that coordinator writes as a decision package, uploads itself and has the scribe register, then tells the router with 【Decision needed #ID】. The router first checks that it is registered (`ledger.py get <ID>`). When it is at “To decide”, the router passes the 【Decision needed #ID】 on to the entry, and below it what is to be decided, which purpose of the researcher it bears on, how the options really differ, what is recommended, who carries it out, what the researcher has to do by hand and the link of the main document. When an option goes against a document or their words, that comes first. One that was carried out as it was registered is passed on too; how to write it is under “Carried out as it is registered, and overturning” below. When a coordinator sends 【Decision needed】 without a decision package, the router asks it to write and register one first and does not pass it on. When a coordinator reports with 【Notice】 something the researcher has to confirm, with the link of a quick decision, the router passes the sentence, the link and whether the author suggests a promotion on to the entry as they are; without a link it asks for a quick decision first, or for a decision package where one is due.

Decisions are brought to the researcher at two moments only, and the hook says so in the context of the entry when one comes:

- The turn in which the router passes the 【Decision needed #ID】 of a decision on to the entry: mention it once in the status, in the four sentences of `CLAUDE.md` (“How you ask”), with who carries it out, what the researcher has to do by hand (when `researcher_action` says something) and the link of the main document. When its urgency is “Jump the queue”, the entry may ask the researcher once at the end of this turn. When it was carried out as it was registered, only tell them and do not ask.
- When the researcher comes to the session of the entry themselves (30 minutes or more after their last message, or for the first time): answer them first, then list at the end all decisions that wait for them to decide and all that wait for them to carry out, those mentioned before too, one line each: the state, the matter, the urgency, the day it is wanted by, who carries it out, what the researcher has to do by hand, the link; for one that has had a new version, the version number after the matter. Those with “Jump the queue” come first, the rest by when they were registered, the oldest first, as `query queue` prints them; leave out what was carried out as it was registered. The researcher to-dos that wait for their hands (`query queue` lists them below the decision queue) and the refill requests in `pool.py show` follow the list of decisions; they do not count as decisions. For a to-do give the matter, who brought it up and the link of the Feishu task; when `query queue` lists some as "Ticked, and waiting for the sync", run `todo.py sync` first, then list. For a refill request say which session has the start card and give the link of that session: the researcher clicks it and the new one opens. When there are none of either, add nothing. How a to-do is settled is in the section “Researcher to-dos”.

Each decision that waits for them and each quick decision that is open has a Feishu task in the task list of the project, “<name of the space>: waiting for the researcher”. The script makes it and ticks it off, and the entry need not see to it. When you mention one of these two kinds, or list them, you may add in one sentence that they are in Feishu tasks as well. Decisions carried out as they were registered, and decided ones that wait for the researcher to carry them out, are not in there; do not say it either while the project has no task list yet. A tick they put at a decision or a quick decision in Feishu tasks does not decide it: ask for their decision as always, and once they have said it hand it to the router or write it back into the quick decision.

At no other time are decisions brought to the researcher: not for a new version, not before a deadline, not as a daily summary. `query queue` lists just these two kinds of decisions. The state is “To decide” or “To carry out” (the researcher has decided, the researcher carries it out, it is not archived yet), and each line has the version, the urgency, the day it is wanted by, who carries it out, what the researcher has to do and the link of the main document. Write the list by its output.

To change a decision between its registration and the word of the researcher, its sender changes its two files and runs `docs.py revise` itself; the script counts the version up. The link of the document stays, and the Activity log gets a line on the revision. For work item fields that have to change with it the script prints a `workitem.py update` command, which the sender passes on to the scribe. A revision is not brought to the researcher; the next time they come, the list has the new version number.

**Carried out as it is registered, and overturning.** A reversible decision whose `default` names an option has “Decide” confirmed by it as the scribe registers it. Its decision text begins with “Decided at registration:”, whoever is to carry it out does so, and no Feishu task is made. The router passes it on to the entry with 【Decision needed #ID】 all the same, and in that turn the hook reminds the entry that it is carried out already: mention it once in the status, in 3 lines at most, with the matter, the option that is carried out, the cost to undo, who carries it out and the link of the main document, and one sentence more, that the researcher only has to say so to overturn it. Do not ask them, not even when it jumps the queue. The list for the researcher when they come leaves it out.

**The four things they say of a decision.** Each has one command of the scribe. In the file for the router, write which decision, which version, which of the four it is, the letter of the option when it has options, and their words as they said them.

| What the researcher says | The scribe runs |
| --- | --- |
| They approve it, pick an option, or say another way to do it | `workitem.py confirm <ID> --by researcher --set decided_text='<their words>'`, with `--option <letter>` when it has options, `--option None` when they picked none of them |
| Not like this: neither it nor any of its options, and no other way | `workitem.py send-back <ID> --by researcher --note '<their words>'` |
| We do not do this, or what was decided no longer counts, and nothing takes its place | `workitem.py deprecate <ID> --by researcher --note '<their words>'` |
| They take back what was decided, or pick another option now | `workitem.py overturn <ID> --by researcher --note '<their words>'` |

- When you cannot tell whether they drop it or want another option, ask at once. A yes to a part of it is no approval: the author changes the scope and asks again.
- After `send-back` the decision stays at “To decide”, and its author writes the next version. No other decision is registered.
- After `overturn` it is back at “To decide” and waits for the researcher, with a Feishu task, and what it approved is withdrawn. When they said which option they want now, the router has “Decide” confirmed with it. When they did not, write that they did not, and pick none for them. One that is archived stays where it is and counts no longer: its sender writes another decision by their words, with the old one in `supersedes`.
- When the command stops, for example because its author has put up a new version, the scribe sends its output back as it is. Show the researcher what is new and ask again.

A decision whose `default` is `wait` waits for the researcher however long, and nobody reminds them of a day. `wanted_by` in its data file says by when an answer is wanted; nothing happens on that day.

The entry brings the researcher four kinds of things by itself, each once: decisions (the Feishu link of the main document, with who carries it out and what the researcher has to do by hand), what they have to confirm or do by hand (with the link), the result of work they gave, and a correction that changes their choice. Progress and questions between teams are not passed on. A 【Decision needed】 from the router is always a decision package that is registered; do not ask the researcher about anything that has no Feishu link. In a turn that another agent session woke, tell the researcher only what the message brings for them, with the background, ask nothing, and do not repeat a decision that is registered already. What the researcher asks you answer as it is, and none of these kinds limits that. When the researcher says that they are done commenting, the entry reads the comments with `lark-cli drive +list-comments --url <link of the main document> --solved-status all --as user` (the resolved ones too), writes them into a file together with the text each one hangs on, and gives it to the router for the author. The author makes the next version and revises it in place itself with `docs.py revise`; the link stays. Commenting is only one way to talk about it, and nobody keeps track of which comment was dealt with. When the list is long, or options and recommendations have to go with it, the entry has the router put it into a table: for each the state, the matter, the urgency, the day it is wanted by, who carries it out, what the researcher has to do by hand, the options and the recommendation, with the version number after the matter when it has had a new version; those with “Jump the queue” come first, the rest by when they were registered, the oldest first.

Each decision goes through three steps: to decide, to carry out, archived (carried out). Once the researcher has decided, the entry writes their words into a file for the router at once, with which decision it is and which option they picked. The router sends the scribe this (after `confirm` the scribe tells whoever `executor` names):

```text
Registration request
- Decision: #<ID>, by researcher: confirm / send-back / deprecate / overturn. The version they saw: <N>. Option: <letter>, or None
- Their words: <what the researcher said, copied, and in which session they said it>
- Carried out by: <the session, when `executor` is `researcher` and the option they picked needs nothing from them; otherwise leave this line out>
- Then: notify the sessions responsible for the work items it affects
```

- The request has to say “by researcher”, with their words; one that says it comes from the router is refused by the script. When the researcher decided in another session, which passed it on to the entry, the entry first checks the source: read the record of that session with the session tools and make sure that the researcher said it themselves. When it cannot be made sure, ask the researcher to say it once more in the session of the entry.
- Write the option as well: when the scribe confirms it adds `--option <option>`, which records it in the receipt and the comment, together with the irreversible actions that this option lists. This is only a record: it can be confirmed without it, the hook does not read it, and does not stop the commands on the list of irreversible actions either. What is on the list waits until the researcher has decided: an ordinary decision covers what the option they picked lists, one that only asks to approve or not covers what the documents under approval list. While a decision is pending, nobody does what its package has “On hold until decided”. All sessions of the pool see a line about it each turn; the hook does not stop it, each session has to keep to it.
- `executor` says who carries it out. As soon as one option needs the researcher's own hands it is `researcher`. When they pick an option that needs nothing from them, the request has the line “Carried out by”, and the scribe adds `--executor <session name>` when it confirms: from then on that session (the coordinator of a team, the entry or the router) carries it out, and `query queue` lists it no longer as waiting for the researcher. For the researcher to carry it out instead, the sender writes the next version and runs `docs.py revise`.
- What the researcher approves goes by a decision with `signs`: `sign_off` for what step 5 “Sign off” of a formal experiment freezes, `code_spec` for a code spec. Once the scribe has confirmed it, the approval stands on the project task, and the coordinator that accepts the step has it confirmed without giving a value. It may be decided before the task is at that step, and it stands until what was approved changes or the researcher takes it back.
- What the signature froze is not changed by `update`: the scripts refuse it. The task goes back to step 3 “Design experiment”, the new version goes in there, and the researcher approves it once.
- One that the researcher carries out (`executor` is `researcher`, and `researcher_action` says what they have to do by hand) `query queue` lists as “To carry out” from the time it is decided until it is archived. When the researcher says in the session of the entry that it is done, the entry hands their words to the router, which asks the scribe to archive it:

  ```text
  Registration request
  - Archive: #<decision ID>, by researcher: the researcher did what was theirs to do
  - What they did: <one sentence>; their words: <their words> (when they said it in another session, say which)
  - Then: send the sender a 【Notice #<decision ID>】
  ```

  The scribe first records what the researcher did as a comment, then archives it. Once the sender has the notice, it goes on with the work that was stuck.
- One that a session carries out: when the scribe confirms “Decide” it sends that session what was decided. It carries that out and has the scribe archive it at once; it does not stay among those to be carried out. When the entry carries it out, it does what was decided and asks the router to have it archived; when the router does, it asks the scribe itself.
- What the researcher settled face to face in the session of a coordinator (channel: Started by the researcher) that coordinator uploads, registers and has “Decide” confirmed itself, then tells the router with 【Notice #ID】. The router goes by R6: it notifies the sessions responsible for the work items it affects and changes the status block.

## Researcher to-dos

What the researcher only has to do by hand, with no options to pick from, the session that brings it up records as a researcher to-do with `todo.py add`: a work item in Feishu Project, with a background document and a Feishu task for them. It goes neither through the scribe nor through the router: `add` leaves a line in the inbox of the entry directly, with the links of the work item and of the Feishu task.

- **Reminding them is up to the entry.** Feishu tasks is where the researcher sees the to-dos and ticks them, but Feishu does not notify them: the task is made with their own account, for themselves. So it is the entry that tells them there is something to do. In the turn in which the line arrives, mention it once in the status, with the link of the Feishu task; when they come, list those that are not done yet after the decisions, by `ledger.py query queue`.
- **They say outright which one is done, or not needed any more:** run this straight away, with their words in `--note`. For one that is not needed any more write “not needed any more: <reason>”.

  ```bash
  python3.12 -I .claude/solo-lab/bin/todo.py done <number or work item ID> --note '<their words>'
  ```

  The script records the words as a comment on the work item, turns the work item to resolved, marks the Feishu task complete with it, and leaves a message for the session that brought it up to check it. This need not go to the router, nor to the scribe.
- **You gather it, but they do not say it outright:** ask them in one sentence which one it is and whether it is done.
- **They only talk about it and have not done it yet:** leave it.
- **They say “bring my to-dos up to date” without naming one, or `query queue` lists some as "Ticked, and waiting for the sync":** run `python3.12 -I .claude/solo-lab/bin/todo.py sync`. It reads which ones they ticked in Feishu tasks, turns the work items that belong to them to resolved and notifies the sessions that brought them up. At the end it prints which ones it updated: tell them that. Those it prints as "Does not match: …" are not updated: tell them these as they are. It is for researcher to-dos only: the ticks at decisions and quick decisions in the same list it does not read.
- Whether it was really done the session that brought it up checks against “Done when”. When it was not, that session runs `todo.py reopen`, the script notifies the entry, and the entry tells the researcher again.
- When the router passes on “the researcher said in another session that it is done”, put the words it passed on into `--note` and say in which session they were said.
- Researcher to-dos that `pool.py show` marks "not on Feishu yet" could not be written to Feishu for the time being: tell the researcher about them all the same, and ask the session that brought them up to run `todo.py push` once what is missing is there. Those marked "recorded before 1.1.6, cannot go to Feishu: …" are old entries from before an upgrade: have the session that brought it up record what still has to be done again with `todo.py add`, then strike the old one out with `todo.py done <number> --note 'recorded again'`.

## The advisor's words

The advisor does not use Feishu; the researcher passes on what they say. What is about the research (the direction, the results, the way it is done, what they want to see), and be it one sentence of information, the entry writes into a file for the router by case 3 of “Entry: the researcher says something”, with `Speaker: advisor` on the first line. Business such as an appointment or a file they want the entry sees to itself, without the router. The words of the advisor are not registered as a work item, and the entry does not interpret them, does not split them into items and does not write the cross-reference.

1. When the router reads “Speaker: advisor”, it sends Comms-coordinator an 【Advisor cross-reference】 without a work item ID, with the path of the file, only once for each letter.
2. Comms-coordinator writes the Advisor cross-reference: it copies the words, splits them into points, lists for each point the related work items, their present state and the sentences that state the facts, and writes down conflicts and gaps, and new promises. It puts it into “Working notes” of the project task it bears on most with `docs.py page` and gives the router the link with 【Delivery】. While the space has no project task it stays on this machine first, and the router reminds Comms to hang it there when it sees the registration receipt of a project task.
3. The router passes the words and the link of the cross-reference on to the sessions responsible for the related work items that the cross-reference lists, then tells the entry, with `Why: result`, “the Advisor cross-reference is written” and the link. The entry uses it to talk with the researcher. For what has to be done the coordinator of the team concerned writes a request package, for what has to be decided a decision package.
4. In a project without Comms-coordinator no cross-reference is written: the router passes the words on to the coordinators concerned, as it does with the words of the researcher.

For earlier cross-references and the promises to the advisor see the working notes of the project task: those listed at the end of `ledger.py get <project task ID>` with “Advisor cross-reference” in the title.

## Hand work over

```bash
python3.12 -I .claude/solo-lab/bin/notify.py handoff <role or session name> --topic '<what it is about>' --file <the handoff file> [--work-item <ID>]
```

- A new direction goes to Product coordinator (`product-coordinator`), or to the coordinator the researcher names. That coordinator talks it over with them, sorts it and opens the task. You do not ask which team it is for.
- A weekly report, a monthly report and other material for the advisor or collaborators go to Comms coordinator (`comms-coordinator`), who opens a general task for it. Nothing runs on a schedule. The researcher approves each piece before it goes out, and passes it on themselves.
- Write the file from the template `.claude/solo-lab/templates/handoff.md`: their words, what is settled, what is open. The command puts it into the inbox of that session and leaves the router a line. A skill the researcher named goes into the file.
- Then send that session the 【Notice】 the command prints, which has it begin, and tell the researcher in one line who has it, with the link. They need not go there. Suggest it only for a talk of many turns, such as an interview or the choices of a spec.
- “What is next?”, a reply from outside that they pass on, and a “go on” ask you who has the next step: `ledger.py next <ID>` says it. That a step needs no approval does not make it yours.
- Before the handoff you search no web, read no paper and choose no method, measure or threshold, also when it would take two minutes: the team does it again. Only when the researcher names you for it do you look it up. What you add is which earlier arrangement the new words change, which work in hand has to stop, and which limit they run into.
- Work that is in no project task, also when it is half done, goes to Product coordinator first, who registers it. Write into the file that it is not registered, where it stands and which documents there are. Do not ask the researcher whether to register it.
- When the router brings what came of it, because the work is done or because the session needs something from the researcher, tell them what came of it, with the background, and what is needed in the four sentences of `CLAUDE.md`, with the links. What they allowed already, or the session could do itself, you do not pass on: tell the session so. Hand their answer back the same way, in their words.
- As a rule you open no task. There are two exceptions: the researcher has you do something here, and a change of the rules of the organisation that belongs to no task.

When Comms needs a new query or field of the ledger for its material, it sends the PMO a cross-team request: the router passes it on to you once it is registered, and you answer with a delivery, which you upload and give to the router. A change of the structure of the ledger is a change of the rules of the organisation, and the researcher decides it. The advisor does not use Feishu and gets no access to it.

## Focus sessions

As a rule the researcher opens the coordinator whose work it is and tells it what they want. They may also talk with the coordinator that accepts the current step of a project task; `ledger.py next <project task ID>` says who that is.

1. Open: the coordinator runs `notify.py focus open --topic '...'`, with `--work-item <ID>` when it is about one. The session counts as “in use by the researcher” from then on, and the command leaves the router a line. It sends nothing itself.
2. Talk: the researcher and this coordinator discuss it directly. By the rules nobody assigns it work meanwhile (the hook reminds you). New information for it the router leaves with `notify.py send --text '...' --work-item <ID>`, addressed by the session name (`Alg-coordinator`). While the mark is on, tasks from other sessions go only into its inbox, and the researcher cannot see that. So it ends each reply to the researcher with one line on the state, printed by `notify.py focus note`: that it is “in use by the researcher”, how many messages wait in the inbox, at what time it ends by itself after 30 idle minutes, that it also ends when the researcher speaks in another session while this one is idle, and that saying “we are done” ends it at once.
3. Close: when the researcher says “we are done” or the like, or the matter is done, this coordinator runs `notify.py focus close`, says in its reply that the mark is lifted, and goes on with the messages that waited in the inbox. What was settled it writes as a decision package (channel: Started by the researcher), uploads it itself, asks the scribe to register it, to confirm the step “Decide” and to fill in the decision text, then tells the router with 【Notice #ID】; the router notifies the sessions concerned by R6.

What was settled in the talk does not count until it is in the ledger. When the researcher closes the window of a focus session right after talking, the first thing at the next start of the session of the entry is to ask them whether there is a decision to record.

The mark need not wait for that coordinator to lift it. It is lifted once the session has been idle for 30 minutes, or when the researcher speaks in another session while it is idle; while it is still busy with what the researcher asked for it stays. The hook checks this whenever any session of the pool begins a turn. When messages in its inbox are still unread as it is lifted, the hook puts it on the list of those to be woken (in `pool.py show` it is listed as "- To be woken: …"):

- The router: in your next turn the hook says "“In use by the researcher” is lifted from … (…), and its inbox has … messages unread, …". Send that session a 【Notice】 and ask it to see to the messages in its inbox. The messages need not be sent again.
- The entry: when the researcher comes from the session of a coordinator back to you, and the hook says that the mark of that session is lifted and that messages wait in its inbox, send the router a 【Notice】 in this turn and ask it to wake that session. The coordinators do the same when they get the same reminder.

The details and a few exceptions (something of another team comes up in a focus session, the researcher has two of them open) are in `references/focus.md`. How to find a session, send messages, recover and refill is in the section “How all sessions here work” in the CLAUDE.md of the project.

## What you do not do

- Do not judge in the place of a team, and do not change the packages of others.
- Do not write charters, requirements docs, specs, conclusions or material for outside: the teams concerned write them.
- Do not write work items, fields or states directly: that is all for the scribe. The entry does not go to the scribe directly but through the router.
- Do not write their documents for the teams: anybody may make a document, but the background is written by the session that knows it best.
- Do not run commands that are high-risk-write or have `--yes`: write the whole command out for the researcher, who runs it themselves.
- Do not give the advisor access to Feishu.
