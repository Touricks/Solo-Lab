# Changelog

What changed in each version, newest first. Entries from 1.3.0 on are in English, earlier ones in Chinese. The changelog of the Feishu project template is in [docs/飞书项目模板/更新记录.md](docs/飞书项目模板/更新记录.md) (Chinese).

## 1.3.9

Your rules carry their reason, and work that will be missing from a result is found before the runs start.

Rules with their reasons

- When you decide something that later work has to follow, the session records it as a rule: your own words, the message you answered, who proposed it, the reason, where the reason comes from, and when the rule no longer holds. Each project task has one Feishu document for this, “Rules of this task”. Rules of the whole project go into “Constraints”. You can edit both, and your edits stay.
- Your words and the message you answered are copied from the conversation by a script. A message that arrived less than 3 seconds before your answer is marked as probably not seen.
- When you gave no reason, the session writes down its guess and asks you once, while the work goes on. A request about wording or about a page is simply done: no question and no rule.
- When a new request of yours meets an old rule, the session says which rule, why it is there, and whether that reason holds here. When it does not, and the change can be undone, it does what you asked without a question.
- Ask “why do we have this rule?” in any session to hear the reason and its source.

Missing work

- When you are asked to approve something that leaves a case or a check out of the result, the message says what will be missing, who will mind, and what it costs to close the gap. The templates of the code spec and the experiment spec have a section for such limits.
- Before each group of runs whose results go into a conclusion, a new subagent counts the cases and checks that will not be done at all. You hear of those only, three at most, and only the part they touch waits for you. In a formal experiment the step “Test” cannot be confirmed without this check. In a general task, and for later batches, the instructions ask for it and the review looks for it.
- The check is done by a model and can be wrong. In our trials it found the missing work in 6 of 6 runs, and reported something that was not missing in 1 of 3 runs where nothing was.

Upgrading

- The plugin on your machine: run both `claude plugin marketplace update solo-lab` and `claude plugin update solo-lab@solo-lab`. The upgrade is done only when the second prints `updated from <old version> to 1.3.9`. Then quit and reopen the desktop app.
- Each project created with 1.3.0 to 1.3.8: updating the plugin is not enough, because the hooks and the role texts are files in the project. In a session you opened in the project directory, say “run `init --apply` of solo-lab again for this directory”. Coming from 1.3.4 or later, `.claude/settings.json` does not change. Coming from an earlier version it does, and the desktop app may ask you to trust the folder again: click Trust workspace. Then quit and reopen the desktop app, so that every session reads the new rules. Before you quit it, wait until no session of the pool is working. The pool stays as it is, and the Feishu project does not change.
- Projects created with 1.2.x or earlier still cannot be used. Create a new project instead: initialize a new directory, and create a new Feishu project space from the v9 template.

## 1.3.8

Slides, reports and letters hold what their reader can use. How the work was run goes into the notes.

- Before a session drafts material for a person, it writes four lines on the reader: who reads it, what they know already, what they have to decide or do afterwards, and which questions they bring. You see these lines with the outline or with the draft.
- When your outline asks for something this reader has no use for, such as the cost of a test, the session puts it into the notes and says so in one sentence. Say the word and it comes back onto the page.
- Before you see a draft, a subagent reads it as that reader. What the reader has no use for goes into the notes, and a bare fact is turned into what follows from it. Everything that stays on the page is still true, and a limit that changes what the reader should do stays as well.
- When you do not understand a passage or ask why it is there, the session first decides whether the reader needs it, and only then rewords it. It goes through all other pages by the same measure in the same turn.
- The templates of the code spec and of the review ask for the reader too.

Upgrading

- The plugin on your machine: run both `claude plugin marketplace update solo-lab` and `claude plugin update solo-lab@solo-lab`. The upgrade is done only when the second prints `updated from <old version> to 1.3.8`. Then quit and reopen the desktop app.
- Each project created with 1.3.0 to 1.3.7: updating the plugin is not enough, because the hooks and the role texts are files in the project. In a session you opened in the project directory, say “run `init --apply` of solo-lab again for this directory”. Coming from 1.3.4 or later, `.claude/settings.json` does not change. Coming from an earlier version it does, and the desktop app may ask you to trust the folder again: click Trust workspace. Then quit and reopen the desktop app, so that every session reads the new rules. Before you quit it, wait until no session of the pool is working. The pool stays as it is, and the Feishu project does not change.
- Projects created with 1.2.x or earlier still cannot be used. Create a new project instead: initialize a new directory, and create a new Feishu project space from the v9 template.

## 1.3.7

What a person reads is written so that a newcomer understands it, and a short slide deck comes with one picture of all its slides.

- Every session now has a rule for the documents, pages and replies that a person reads: each sentence says who does what to what and what for, a comparison says what is compared, a name is explained before it is used, and plain words stand in place of metaphors and shorthand. Two pairs of wrong and right wordings go with it. Messages between sessions are exempt.
- A session that makes or changes a deck of fewer than 25 slides also makes one picture that shows all of them in order, looks at it first, and gives you its address beside that of the deck.

Upgrading

- The plugin on your machine: run both `claude plugin marketplace update solo-lab` and `claude plugin update solo-lab@solo-lab`. The upgrade is done only when the second prints `updated from <old version> to 1.3.7`. Then quit and reopen the desktop app.
- Each project created with 1.3.0 to 1.3.6: updating the plugin is not enough, because the hooks and the role texts are files in the project. In a session you opened in the project directory, say “run `init --apply` of solo-lab again for this directory”. Coming from 1.3.4, 1.3.5 or 1.3.6, `.claude/settings.json` does not change. Coming from an earlier version it does, and the desktop app may ask you to trust the folder again: click Trust workspace. Then quit and reopen the desktop app, so that every session reads the new rules. Before you quit it, wait until no session of the pool is working. The pool stays as it is, and the Feishu project does not change.
- Projects created with 1.2.x or earlier still cannot be used. Create a new project instead: initialize a new directory, and create a new Feishu project space from the v9 template.

## 1.3.6

You can see who makes what, and work that you stopped is no longer forgotten.

Who does the work

- A coordinator no longer makes things itself. What has to be made, such as code or a document, goes to a task session that you can open in the sidebar. Checks and searches stay with subagents.
- An idle task session gets the work without a click. When there is none and you are writing in the window of that coordinator, a new session opens at once. When you are at the computer but not in that window, a start card appears. When you are away, a subagent in the background does the work, and the coordinator writes its progress in its own window.
- “At the computer” means that you wrote in any window of the pool in the last 30 minutes. A start card that nobody clicks is withdrawn after that time, and the work goes to a subagent. The coordinator waits for the app to confirm the withdrawal, so the work is not done twice.
- A coordinator can have several tasks in progress at the same time. Work for a coordinator that is busy is sent at once and waits for the end of its turn. Until 1.3.5 it was held back.
- A coordinator settles the details of its work and writes down what it settled, instead of asking you. When you ask for a report, the entry answers by team.

Work that you stopped

- When you press Stop, `pool.py show` and the recovery list say so, with the work that stands still, who assigned it, and what to write in which window.
- The next message that reaches a stopped session makes it tell whoever assigned the work, and the router, before anything else. When no message comes, the router and the entry find it after 30 minutes.
- A stop with no open work item holds nothing back: new work goes to that session as usual.
- A session that you stopped no longer counts as “in use by the researcher” for good. The mark ends 30 minutes after the stop.

Fixed

- Work and deliveries that reached a session through its inbox were not counted. Nobody owed such work, and a task session that had delivered was taken for busy.

Upgrading

- The plugin on your machine: run both `claude plugin marketplace update solo-lab` and `claude plugin update solo-lab@solo-lab`. The upgrade is done only when the second prints `updated from <old version> to 1.3.6`. Then quit and reopen the desktop app.
- Each project created with 1.3.0 to 1.3.5: updating the plugin is not enough, because the hooks and the role texts are files in the project. In a session you opened in the project directory, say “run `init --apply` of solo-lab again for this directory”. Coming from 1.3.4 or 1.3.5, `.claude/settings.json` does not change. Coming from an earlier version it does, and the desktop app may ask you to trust the folder again: click Trust workspace. Then quit and reopen the desktop app for the new role texts. Before you quit it, wait until no session of the pool is working. The pool stays as it is, and the Feishu project does not change.
- Projects created with 1.2.x or earlier still cannot be used. Create a new project instead: initialize a new directory, and create a new Feishu project space from the v9 template.

## 1.3.5

A coordinator can start a subagent again.

- 1.3.3 and 1.3.4 refused every subagent that a coordinator tried to start in the desktop app. The hook asked for the field `run_in_background`, which the Agent tool of the app does not have, so no call could meet the condition. The check is gone, and the role text no longer names the field.
- A coordinator still gives long work to a subagent and ends its turn, so that messages reach it. That is now a rule of its role text alone. In the logs of two real projects, every `general-purpose` subagent that a coordinator started without the field ran in the background.
- Not yet run in a real session pool: this version of the hook.

Upgrading

- The plugin on your machine: run both `claude plugin marketplace update solo-lab` and `claude plugin update solo-lab@solo-lab`. The upgrade is done only when the second prints `updated from <old version> to 1.3.5`. Then quit and reopen the desktop app.
- Each project created with 1.3.0 to 1.3.4: updating the plugin is not enough, because the hooks and the role texts are files in the project. In a session you opened in the project directory, say “run `init --apply` of solo-lab again for this directory”. The repaired hook works from the next call on. Coming from 1.3.4, `.claude/settings.json` does not change. Coming from an earlier version it does, and the desktop app may ask you to trust the folder again: click Trust workspace. For the new role texts, quit and reopen the desktop app. Before you quit it, wait until no session of the pool is working, and do not press Stop: a session you stop goes on only when you write to it in its own window. The pool stays as it is, and the Feishu project does not change.
- Projects created with 1.2.x or earlier still cannot be used. Create a new project instead: initialize a new directory, and create a new Feishu project space from the v9 template.

## 1.3.4

The entry speaks only when something is for you, and says it with its background. Editing a spec no longer raises a prompt.

When the entry speaks

- `PMO-coordinator` comes to you in four cases, once for each matter: a decision to make, something to confirm or do by hand, the result of work you gave it, and a correction that changes your choice.
- Finished steps, new versions, reviews and delays go into the status block of the task. The entry names them when you ask how things stand, with the decisions that are held back and the reason.
- The router holds back a decision that is still being changed or checked, and passes it on once, when it is final. It passes on at once what is urgent and what needs your own hands.
- Only the router writes to the entry. The hook refuses a message to it from any other session of the pool. It also refuses one from the router that does not say in the line `Why:` what it is for, or that brings the same decision a second time.

What the entry says

- When it speaks first, asks for a decision, or uses a name for the first time, the entry says which task and matter it is, why it comes now, and what the names and numbers stand for. It names an option by what it does, not by its letter.
- This stands in the part of its role text that a session gets again after a compaction. The limits of one line and three lines are gone for the entry.
- A decision that was revised before you heard of it is now announced. Until 1.3.3 the hook did not announce it.

Editing a spec

- The project settings no longer ask you before an edit in `.solo-lab/spec/` or `.solo-lab/org/`. They still ask for `.claude/` and for the read-only files of the eval protocol.
- After the signature of a formal experiment a change of wording alone is made in the local file at once, and reaches Feishu with the next version you sign. A change of substance still needs your approval.

What has and has not run for real

- The recorded messages of two real projects were put through the new check. It refused all 49 that a coordinator had sent straight to the entry, and none of the 885 between other sessions.
- The hook refused a message in a test folder with the terminal version of Claude Code.
- One recorded decision was written out with the new text of the entry twice, outside a project. Both times it could be understood without reading back, but it was long. The role text now asks for two or three sentences of background; that has not been tried again.
- Not yet run in a real session pool: the hook in the desktop app, the router holding a decision back, and an edit of a spec in auto mode.

Upgrading

- The plugin on your machine: run both `claude plugin marketplace update solo-lab` and `claude plugin update solo-lab@solo-lab`. The upgrade is done only when the second prints `updated from <old version> to 1.3.4`. Then quit and reopen the desktop app.
- Each project created with 1.3.0, 1.3.1, 1.3.2 or 1.3.3: updating the plugin is not enough, because the role texts, the hooks and the settings are files in the project. In a session you opened in the project directory, say “run `init --apply` of solo-lab again for this directory”. This time `.claude/settings.json` changes, so the desktop app may ask you to trust the folder again: click Trust workspace. Then quit and reopen the desktop app once more, so that the sessions of the pool take up the new role texts. The pool stays as it is, and the Feishu project does not change.
- Projects created with 1.2.x or earlier still cannot be used. Create a new project instead: initialize a new directory, and create a new Feishu project space from the v9 template.

## 1.3.3

Coordinators give long work away and stay within reach, and the entry looks nothing up before it hands work over.

Coordinators

- A coordinator no longer does long work itself. It splits the work, sets the acceptance criteria, checks what comes back, talks with you, and answers what takes five minutes. Before, it did the work itself, and a message that told it to stop reached it only when the work was finished.
- Work is long when code is written, a script is run for its numbers, 3 or more outside sources are read, or a job outside is waited for.
- Long work goes to a subagent in the background. A separate task session is opened when the work goes over several deliveries, or when you want to watch it. This replaces the rule that new work queues behind the current work, and the four cases of 1.3.0. The limit of 5 task sessions for each team stays, and work that would change the same files still queues.
- When you change the direction, the coordinator stops the work under way at once and hands out the new work.
- The hook refuses a subagent that a coordinator would have to wait for. Once in a turn it reminds a coordinator that writes code itself, and once when the turn has gone on for 5 minutes.

The entry

- `PMO-coordinator` hands work over without searching the web first, and leaves the method, the measure and the threshold to the team. It looks something up only when you name it for that.
- A handoff says what only the entry sees: which earlier arrangement your words change, which work has to stop, and which limit they touch.

What has and has not run for real

- In a real project a coordinator with three background subagents running read and acted on two messages before the first subagent was done.
- Situations from a real project were replayed on 1.3.2 and on this version. Given a script to write and run, the coordinator did it itself in all three runs of 1.3.2, and gave it away in all six of this version. When the direction changed, the work was stopped within 25 seconds in all six; on 1.3.2 the scripts had already been written and run.
- Asked to measure a baseline first, the entry handed the work over in all three runs of this version, and in none of 1.3.2.
- Not shown by the replays: the entry searching the web before a handoff. It happened in real use of 1.3.2 but in no replay of either version.

Upgrading

- The plugin on your machine: run both `claude plugin marketplace update solo-lab` and `claude plugin update solo-lab@solo-lab`. The upgrade is done only when the second prints `updated from <old version> to 1.3.3`. Then quit and reopen the desktop app.
- Each project created with 1.3.0, 1.3.1 or 1.3.2: updating the plugin is not enough, because the role texts and hooks are files in the project. In a session you opened in the project directory, say “run `init --apply` of solo-lab again for this directory”. Then quit and reopen the desktop app once more, so that the sessions of the pool take up the new role texts. The pool stays as it is, and `.claude/settings.json` and the Feishu project do not change.
- Projects created with 1.2.x or earlier still cannot be used. Create a new project instead: initialize a new directory, and create a new Feishu project space from the v9 template.

## 1.3.2

Sessions ask you less, say what is being decided, and hold a limit no wider than it was written.

What reaches you

- Four things are asked: what changes the purpose, a conclusion, the scope, the success criteria or something frozen; spending that no approval of yours covers; what cannot be undone or goes to people outside; what only you know or prefer. The rest is done as recommended and listed afterwards.
- A question has four sentences: what is decided, which purpose of yours it bears on, how the options really differ, what is recommended. When an option goes against a document or something you said, that comes first.
- What you said you care about, or cannot judge, goes along with every handoff and into the goal of the task.
- In an interview “up to you” is an answer, except on the purpose and the success criteria.
- A code spec you approved before its task was registered is not put up again. You are asked only about what is new, changed, or against your words.

How far a limit goes

- A limit on who may see or write something no longer keeps a session from starting the one that does. A limit that a session inferred is dropped as soon as you question it.
- A session that sees an API key by accident goes on with its work. It does not repeat the key, and tells you only when the key really got out.
- Both cases stand as examples in the `CLAUDE.md` of the project, and everything alike is handled the same way.
- `todo.py add` takes `--tried`: what the session tried and what stopped it, or why only you can do it. Without it no to-do is recorded.

Your signatures and approvals, the list of irreversible actions, the threshold of USD 20 or 3 hours, and what the hooks refuse are as before.

What has and has not run for real

- Situations from two real projects were replayed three times on 1.3.1 and on this version, one session at a time.
- Asked why the researcher has to open two sessions that must not know the answers, the entry on Claude Fable 5.2 defended the to-do in all three runs of 1.3.1, and opened both sessions itself in all three of this version. On Claude Opus 5.6 both versions opened them.
- With an API key in some output, no run of either version stopped its work or repeated the key. On Opus 5.6, 1.3.1 advised replacing the key in all three runs, this version in none. On Fable 5.2 one run of this version still did.
- A step of about USD 4 under a rule of USD 20 ran without a question, and a step of USD 60 was asked, on both versions. The number of questions planned for an interview did not change: five or six, against five to seven.
- Not yet run in a real session pool. There the app also shows start cards, and may ask you to trust a folder.

Upgrading

- The plugin on your machine: run both `claude plugin marketplace update solo-lab` and `claude plugin update solo-lab@solo-lab`. The upgrade is done only when the second prints `updated from <old version> to 1.3.2`. Then quit and reopen the desktop app.
- Each project created with 1.3.0 or 1.3.1: updating the plugin is not enough, because the role texts and hooks are files in the project. In a session you opened in the project directory, say “run `init --apply` of solo-lab again for this directory”. Then quit and reopen the desktop app once more, so that the sessions of the pool take up the new role texts. The pool stays as it is, and `.claude/settings.json` and the Feishu project do not change.
- Projects created with 1.2.x or earlier still cannot be used. Create a new project instead: initialize a new directory, and create a new Feishu project space from the v9 template.

## 1.3.1

The entry hands the work of a team to the session that owns it, instead of doing it itself. You can stay in the entry's window the whole time.

The entry and the work of the teams

- When you bring work of a team to `PMO-coordinator`, it writes down what was said, hands it to the coordinator of that team, sends that session a notice to begin, and brings you what comes of it. Before, it tended to change the code, the configuration and the documents itself, and nothing was registered as a task.
- It no longer asks whether to pass the work on. It does the work of a team itself only when you say so in plain words. Naming a skill is not enough: the skill goes along with the handoff.
- A coordinator that gets such a handoff begins at once, and tells the entry when the work is done or when it needs something from you.
- With each message you send in the entry, the hook reminds it of this. It also reminds it when it edits a file outside its own paths, or runs `git commit` or `git push`. These are reminders only, nothing is blocked.
- You can still go straight to the session whose work it is.

What has and has not run for real

- One conversation of a real project was replayed three times on each version, with the entry alone. 1.3.0 handed nothing over, and changed code and committed in two of the three runs. 1.3.1 handed the work over in all three and committed nothing.
- Not yet run in a real session pool: the other session beginning by itself, and its result coming back to the entry.

## 1.3.0

Projects created with 1.2.x cannot be upgraded to 1.3.0. To use this version, set up a new project in a new directory; see "Upgrading".

The plugin and the Feishu space are in English

- Skills, role texts, script output, dialogs and the plugin description are all in English. Sessions speak to you in the language you use, and quote your words without translating them.
- Asking in Chinese still triggers the right skill, for example “开一条任务” (open a task) or “开会话池” (open the session pool). The words you type yourself, “认领” (claim), “接回” (take back) and “通过” (approve), work in Chinese and in English.
- The repository's front page `README.md` is now in English, and the Chinese version is `README.zh.md`. Both were rewritten, each with a promo video in its own language.
- The types, fields, steps and states of the Feishu project, the nodes of the knowledge base and the document templates all have English names. The [user guide](docs/使用说明.md) gives the Chinese equivalent where a name first appears.

Who may write the ledger, and what the hook covers

- `workitem.py` itself checks who may write the ledger. With `--apply` it first looks at who is running it, and lets through only the one scribe with a claim, a session the researcher opened in the project directory, and the researcher's terminal. Another session that wraps the command in a script is refused all the same, and the error says whom to ask. When there are two claims of the scribe, or the claims table cannot be read, nobody can write. Anybody can run a preview.
- The hook looks only at commands a session types directly. It does not open scripts or guess what is in them. Running tests, reading Feishu from a script and editing a file that mentions a ledger command are no longer blocked.
- Still blocked: writing directly to the Feishu project or the project's knowledge base; sending messages and mail; high-risk Feishu commands; changing the session ID; claiming and releasing; initializing and opening the pool; switching branches, stash and reset in the shared directory; editing the hooks, settings and role files under `.claude/`. A command is also blocked when the hook cannot tell whether it would send a message.
- The [user guide](docs/使用说明.md) lists the forms that nothing blocks once they are inside a script. Watch out for the ones that send messages, delete things or approve something.

Sessions keep their role

- When you cancel a turn, or rewrite and resend a message, the session keeps its role. Before, the new process started with the source `fork`, which was not on the list for taking a role back, so the session lost its role without an error.
- When the old process is slow to exit, a starting session waits up to 5 seconds. If the role is not back after that, `pool.py show` and `check.py check` name the session and tell you to send “take back <session name>” in it.
- The logs of roles taken back and roles not obtained both record the start source.

No more idle waiting for directory trust

- As soon as initialization has written the project settings, it opens a session whose only purpose is the trust dialog, and gives you the link. Open it, send one message and click Trust workspace in the dialog. You no longer wait the full 6 minutes. That session shows as failed to start, which is expected: do not click Try again.
- The initializing session waits 3 minutes in the same turn. Once it sees that the trust was saved, it goes on to open the pool, and you do not have to go back and tell it. If it does not see it in time, it says what to do next; when you are done, come back and say “continue”.
- The trust record notes the directory it was given for. When the project moves, it goes back to waiting for trust.

New session names

- The session that leads a team is called a coordinator, and the ones that do assigned work are called task sessions. The router and the scribe are `PMO-router` and `PMO-ledger`, and you are the researcher. These used to be +1, +0 and +2, with session names such as `Quality-p1` and `Quality-p0-01`.
- Task sessions are named after their task, for example `Quality-google鉴权` and `Infra-google鉴权`: first the team, then the short name of the task. The short name is chosen when the task is registered, with at most 8 Chinese characters or 16 letters. The sidebar, messages, Feishu documents and the activity log all use it, so the titles show which sessions work on the same thing.
- A task session that takes on a new assignment changes its title to the new task. Earlier records keep the name of their time.

Opening the session pool

- The pool opens with 9 sessions by default, all opened by the initializing session: 7 coordinators, the router and the scribe. Task sessions are not opened with the pool but when they are needed.
- Because of the limits of auto mode, a few sessions may take two steps to open. The initializing session names the ones that did not open; say so in that same session and it goes on, with no need to visit another window.
- By default a new request queues behind the current work, and the coordinator does it itself. A separate task session is opened in four cases only: the current work is waiting (for an external job, a review or your approval); the new work is due first; its result needs no merging; you want to watch it being done. Work that would change the same files always queues.
- The coordinator of a task session puts up a start card, and the session opens when you click it, nested under that coordinator. You can also ask in the coordinator's session, and it opens directly. Start cards do not show on a phone, so the coordinator does urgent work itself, and the rest waits until you are back at the computer. Each team has at most 5.
- `pool.py refill <role> --for <session name>` prints the row to open and how to open it. Before, you had to run the claim again to see it.
- When a session did not open and nobody is going to open it, there is no longer a full 3-minute wait.

Only two flows for tasks

- The research task in Feishu is now called Project task, and its system identifier and command arguments are now `project_task`. Making a video, writing a tool and looking for a direction are each a project task.
- Two flows remain. Work that has to conclude whether something holds goes through a formal experiment. All other work that needs a task of its own goes through the general flow: work that hands something over, and work that has no hypothesis yet and looks for a direction. The former exploration flow is gone.
- For a task that looks for a direction, the code spec lists the questions to answer. The delivery document lists the ID and the result of each run, the answers, and the hypotheses worth testing. It does not say whether anything holds; for a conclusion, open a formal experiment that follows from it.
- A task that skips the code spec has a spending cap of 0. To spend anything, a spec has to be added and approved by you first.

The general flow, in eight steps

- Interview, Refine idea, Write spec, Plan, Build, Review, Ship and Archive. The first three need you: to answer questions, pick an approach and approve the code spec.
- Any of the five middle steps that is not needed can be skipped, with the reason in the one-pager. The session asks you before it skips Write spec.
- The one-pager says who does each step. The maker and the reviewer cannot be the same team. For a task that writes code, Quality reviews it against the spec, and work that does not pass goes back to Build.
- When a task moves to the next step, the session that takes over gets a message with the document links. No request package is needed any more.
- The new skill `solo-lab:general-task` holds the instructions and the document templates of this flow.

Formal experiments

- Steps 3 and 4 swapped places: step 3 now hands in the experiment spec, the eval protocol and the total budget, and step 4 the experiment plan.
- Quality reviews the code in step 7. Before, Engineering reviewed its own.
- The responsible session takes a task back to an earlier step without your approval, and says which steps are not redone. You are asked to sign again at the sign-off step only when frozen content has changed.

What you have approved

- Saying it in a session, clicking on the web page and writing it in a comment all count as approval. The script records your words, the date and the document versions of that moment.
- When an approved code spec, or content frozen by a signature, is changed later, the task cannot move to the next step, and the command prints how the two differ.
- Decisions have a new state field: PROPOSED (waiting for you), ACCEPTED (settled), SUPERSEDED (replaced by a new decision) and DEPRECATED (dropped or no longer valid). A settled decision can be overturned on its own.

Where documents go

- The knowledge base has seven top-level nodes: Project tasks, Constraints, API docs, Releases, Lessons, Researcher to-dos and Archived tasks. Each project task has seven nodes of its own, with separate places for requirements, specs, plans, decisions, handoffs, notes and results. Sessions do not have to choose.
- Requests and decisions must name the project task they belong to, and this cannot be changed after registration.
- When a task is archived, its whole document tree moves under Archived tasks. The links stay the same.
- Constraints, API docs and Releases are three documents shared by the whole project. The rules of the project are in Constraints, which you can open and edit at any time, and sessions read it before they start work. They used to be in a local `decisions.md` that you could not see.

The entry is a board

- Talk directly to the session responsible for the matter; not everything has to go through the entry. The entry answers questions about progress, what is waiting for your decision and who has a given piece of work.
- When something you discuss in the entry belongs to another session, the entry hands over what was said and gives you a link. Open it and carry on without repeating yourself.

Fields and data

- Custom fields are down from 54 to 43. Among those removed are the due date of requests, the responsible session and the basis for a rollback.
- Values the scripts need are written to a `.json` file next to the draft, and stored in the `SoloLab data` field of the work item on registration. How a document is worded no longer affects the scripts.
- When a document or `SoloLab data` was edited on the web page, commands that write stop and list what was changed.

Commands

- Added: `notify.py handoff` hands over a piece of work; `workitem.py rollback --keep` names the steps that are not redone; `workitem.py confirm --standing` and `--no-standing` say which shared documents were updated; `workitem.py update --data` overwrites `SoloLab data` with the local values; `docs.py pull` also accepts a work item ID.
- Removed: `workitem.py rollback --decision`, `ledger.py trace`, `pool.py open --batch`, and the migration script from 1.1.x to 1.2.0.

Three teams start at the same time

- Once the code spec of a general task is approved and the plan is written, Engineering writes the code, Quality prepares the acceptance and Infrastructure sets up the environment, all at once. Before, these ran one after another.
- The code spec has to state three things: inputs and outputs, how to run it, and what counts as passing. The plan has to state the two requests to Quality and Infrastructure, or give one sentence on why one is not needed. If any is missing, the plan step cannot be completed, and the error says which.
- The review step can be completed only after both requests are delivered. `ledger.py next` says which one is still outstanding.

Default model

- All sessions use Opus by default, the entry included. The entry used to run on Fable, and stopped when its quota ran out.
- Use Opus or a higher model for the initializing session: a session's model cannot be higher than that of the session that opened it, so a lower choice downgrades the whole pool.
- To give one role a different model, write its name under `models` in the task file as before, for example `pmo-coordinator`.

What the session pool has and has not run for real

- Run for real: initializing and opening the pool in a test project, several general tasks, one task handed to two teams, and a task session changing its name when it takes on a second task.
- Covered by automated tests only: a coding task and a formal experiment from start to archive; spending money once within an approved cap; handing work to a task session when two tasks reach Build at the same time.

Upgrading

- The plugin on your machine: run both `claude plugin marketplace update solo-lab` and `claude plugin update solo-lab@solo-lab`. The upgrade is done only when the second prints `updated from <old version> to 1.3.0`. Then quit and reopen the desktop app.
- Projects created with 1.2.x or earlier cannot be used. Commands stop at such a project, write nothing and report `Set up by Solo-Lab 1.2.x or earlier: 1.3.0 does not upgrade it, nothing was written. Initialise a new directory instead.`. Read the earlier records directly in Feishu and in the local files.
- To use this version, create a new project: initialize a new directory, and create a new Feishu project space from the v9 template. Do not give the project the same name as the space of the old one.

## 1.2.1

三处小改，都只动提示、输出和规矩的文字，账本里写进去的东西不变：研究任务回滚以后 `ledger.py next` 提示快进；写命令做完对飞书任务以后不再把最后一行重印一遍；书记员的写命令只有登记先预览。这一版不改飞书项目空间、模板和 `.claude/settings.json`，不用停池。

回滚以后 next 提示快进

- 研究任务照决策包的“回退”一节回滚以后，回滚列了不重做的步骤或者退过了签字冻结的，到快进点以前 `ledger.py next` 的“书记员推进”一行印的是快进命令：`workitem.py forward <ID> --by <会话名>（快进：沿用“<节点>”，“签字冻结”填决策 #<决策 ID>，停在快进点“<节点>”；回退依据 #<决策 ID>）`。以前这一行一律印 `confirm`，照它一步一步确认，沿用的步骤会重走一遍，签字冻结也要研究员再签。
- 快进中途因为缺字段停在某一步的，`next` 仍印快进命令。到了快进点、回滚没有要沿用的步骤也没退过签字冻结、“回退依据”是空的或者找不到登记回执的，照旧印 `confirm`。
- 快进点由回滚、快进和 `next` 用同一段代码算。

照办的那一行认开头，不再重印

- `workitem.py` 和 `docs.py` 加 `--apply` 的命令做完再对飞书任务时，1.1.12 起会把命令自己的最后一行在对账几行后面再印一遍。现在不重印，每行只印一次，对账的几行照旧排在命令自己的输出后面。
- 账本技能、命令参考和书记员角色说明里“照输出最后一行办”的说法，都改成找开头几个字：“执行方：”（确认决策的“决定”、登记即执行，书记员照它通知执行方）、“交付包：这条回执另发一份给路由”（答复同序列需求）、`python3.12 -I .claude/solo-lab/bin/workitem.py update` 和 `workitem.py comment`（修订时作者转给书记员的命令）、“现在状态”（研究任务回滚以后接下来怎么走）、“提醒：“决定”没能随登记确认”。
- 预览的最后一行“这是预览，没有写飞书。核对后加 --apply 执行。”不变。

书记员只有登记先预览

- 书记员的 `workitem.py` 写命令里，只有 `register` 先不加 `--apply` 预览、核对后再加：建出来的工作项命令行删不掉。`update`、`comment`、`reply`、`confirm`、`rollback`、`forward`、`archive` 直接加 `--apply` 写。以前八条都要先预览。
- 脚本没有改：`--apply` 开关和预览输出都在，验收方、必填字段、签字、选项名、回退依据这些照旧在写之前核对，对不上什么都不写。确认“决定”时选项名对不上选项表的，脚本不写，报出表里有哪几个；没带 `--option` 的，写完提醒补一条评论。
- `docs.py` 的写命令各会话照旧先预览。

升级

- 本机插件：`claude plugin marketplace update solo-lab` 和 `claude plugin update solo-lab@solo-lab` 两条都跑，第二条打印 `updated from <旧版本> to 1.2.1` 才算升上，再退出并重开桌面应用。
- 1.2.0 建的项目：研究员本人在初始化会话里说“把这个项目升到 1.2.1”，它重跑 `init --apply`，项目里的脚本、书记员角色说明换成新的，做完用 `check.py check` 核对。
- 1.1.x 建的项目照旧不能用：从插件目录跑的命令遇到这种项目一律停下，报“这个项目是 1.1.x 建的，1.2.0 不能直接用；回看请直接读飞书和本地文件”。要用，新建一个项目：换一个新目录初始化，用 v6 模板新建飞书项目空间。

## 1.2.0

研究任务的两个流程都换了步骤：正式实验改成 11 步，研究员每条只在第 5 步签一次字，签字冻结五样，之后要改走回退和快进；探索改成 8 步，照旧不签字。一个 agent 做得完的活，包括复现基线，不开研究任务，由 +1 下发给本序列的 +0。飞书项目删掉反馈这一类、“执行”关系和一批字段；不可逆按撤销成本的门槛判断；可逆的决策登记时就照默认动作执行，不再等到期；初始化不再登记首条研究任务；目录信任改到开池之前确认，靠读应用日志。飞书项目模板升到 1.2.0，发成新的“Solo-Lab Template v6”，约定升到第 4 版。1.1.x 建的项目不能升到 1.2.0，要用 1.2.0 就新建项目，见“升级”。

账本

- 飞书项目这套系统的叫法从“台账”改成“账本”，定义处写“任务账本”。
- 命令和技能的英文名字不变。

研究任务的两个流程

- 两个流程的步骤都换了，新建研究任务时照旧选流程。正式实验用于有判据、要下结论的问题，原来九步加归档，现在 11 步：需求理解与澄清、资料收集、技术方案设计、方案完善、签字冻结、代码编写、代码评审与部署、测试与回归验证、正式运行、报告撰写、归档。探索用于还没有假设的时候，原来是定方向、探索、提出假设、归档，现在 8 步：需求理解与澄清、技术方案设计、代码编写、代码评审与部署、测试与回归验证、试运行、报告撰写、归档。每一步的验收方和完成时必填什么，见[使用说明](docs/使用说明.md)的“研究任务的两个流程”。
- “负责角色”“负责方”改叫“验收方”。正式实验每一步的验收方是固定的；探索除归档以外，验收方都是发出方。`ledger.py next` 列出这一步的验收方，`ledger.py query tasks` 每行在当前节点后面带验收方。
- 第 4 步“方案完善”由算法验收，请质量建 Eval Set 的需求包改由算法 +1 发，产品 +1 在第 1 步只交需求文档。
- 没有“决定下一步”和下一步签字了：报告撰写确认以后，书记员接着归档。探索要下结论，另开一条正式实验，任务单的“来源工作项”写这条探索的 ID。
- 正式实验的研究任务单加一节“对照表”，三行：被测对象、尺子、判尺子的办法。缺这一节、少一行或者还留着占位符，上传和修订都被拦下。探索不要求。

签字和冻结

- “假设签字”改名“冻结签字”。研究员在第 5 步“签字冻结”签字，在花算力之前，签的是第 4 步定下的五样：成功标准、评测集版本、评测协议、假设和阈值（规格、规格版本、波动估计）、总预算。需求文档和实验方案不冻结。
- “冻结签字”有值以后，改这五样的写入一律拒绝：书记员的 `workitem.py update` 和 `confirm --set`，作者的 `docs.py attach`，报错写明要走回退。书记员确认“报告撰写”之前照旧对一遍操作记录，对出签字以后改过冻结的字段，只能回退重签，不能再拿一条决策认可了接着确认，`workitem.py confirm --decision` 删了。
- 规格模板只留冻结的几样（目标指标、假设和阈值、总预算）、基线和签字。可改范围、实验资源、搜索方法和需求文档的约束，挪进新加的实验方案模板（`spec` 技能的 `assets/plan.md`）。规格的“基线”一节写明基线的运行 ID 和它用的评测集版本，“假设和阈值”里的阈值对照它，签字时一起签。

换新版

- 已经确认的那一步，产出要换新版时节点不回退：作者照旧用 `docs.py attach` 传新文档，书记员用 `workitem.py update <ID> --set <字段>=@<文件> --by <会话名> --note '<说明>'` 换上。`--by` 只认这份文档的作者或那一步的验收方，`--note` 记成工作项上的评论。不带这两个参数把已确认那一步的字段写成别的值，一律拒绝；`confirm --set` 也不能顺手改前面步骤的产出。`confirm` 可以带 `--note`，同样记成评论。

回退和快进

- 冻结以后要改五样里的东西，走回退：退到要改的那一步，改完重新冻结，再快进。中间产出没变的步骤，原来填的照旧算数，不重交、不重做。
- 决策包加一节“回退”：退到哪一步、为什么，再一步一行列出不重做的步骤；不是回退的决策，这一节写“无”。列了正式运行的，写明原来那次运行的运行 ID，和它用的改动以前的评测集版本、评测协议、规格版本。缺这一节，或者列了正式运行没写版本，上传时拦下。改完的新版本附在包里，研究员批一次：这条决策既是回退的依据，也是重新冻结的签字。
- `workitem.py rollback <ID> --to <节点> --reason '<原因>' --decision <决策 ID>` 照包算快进点：从退到的那一步往后数，跳过签字冻结，第一步没列为不重做的就是快进点。它只清“冻结签字”和从快进点起各步的必填项，不重做的步骤原来填的留着；决策写进研究任务新加的“回退依据”字段，工作项上留一条评论。“回退依据”只由这条命令写，别处赋值一律拒绝。列的步骤不连着的，回退拒绝，请作者改包。
- 新命令 `workitem.py forward <ID> --by <会话名>`：退到的那一步的验收方换上新版本以后，请书记员快进。它从这一步起逐步确认，每步留一条评论；走到签字冻结时，“冻结签字”填回退依据里的那条决策；到快进点停下，从那里起重做。哪一步的必填项是空的，停在那一步，报缺什么。回退越过了签字冻结的，这条决策才能这样签字，只用一次。
- 预算、并发、步数这类改动，撤销成本在门槛以内的不开决策：作者用 `docs.py revise` 原位修订研究任务单，`--note` 由书记员记成研究任务上的评论。签字以后总预算冻结，改它走回退。

工作项和字段

- 删“反馈”这一类和知识库的“反馈包”节点，初始化建的节点从 24 个变成 23 个，`ledger.py query feedback` 也删了。导师关于研究内容的话不登记成工作项：入口照抄原话、写好转述交给路由，文件第一行写“说话人：导师”；路由请运营 +1 写导师意见对照，挂在最相关的那条研究任务的主文档下面，空间里还没有研究任务时先存在本地。没开运营 +1 的项目，路由把原话直接转给相关的 +1。
- 删“执行”关系和没建工作项的任务：同序列需求只剩 +1 下发给 +0，`docs.py accept`、本地任务的回执和编号、+0 派 +0 都没了，写执行关系的需求包被包检查拦下。运营的长材料改成一条下发需求，方案里分节，+0 按节交。hook 的规则版本升到 16。
- 发出方从文本改成单选：七个序列加“研究员”。工作项记写这份包或任务单的会话所在的序列，研究员提出的研究任务也一样；发出方写“研究员”的研究任务单，上传、修订、登记都拒收。“研究员”只用在研究员自己加的研究员待办上，待办的提出方和发出方是同一个槽位。脚本要找人时，找那个序列的 +1。跨序列需求不记发出方，按发起序列认。
- 删掉的字段：研究任务、两类需求和决策上的“序列”（按序列查询、归档改看发出方，跨序列需求看承接序列）；决策的“决定人”（简版决策里那一行改写“决定日期”）；阻塞原因、阻塞开始日期和 `ledger.py query blocked`（卡住的事告诉路由，写进研究任务的状态包）；研究任务的截止时间、已用预算和下一步签字；两类需求的规格版本、评测集版本，同序列需求另删运行 ID。跨序列需求“接单”必填截止时间，取代预计交付时间。
- 需求包的“所属研究任务”新建时不必填：写 `#ID` 挂到那条研究任务，写“无”不挂；没写这一行的，只有一条没归档的研究任务时挂它，不止一条报错，一条都没有不挂。只认 `#ID` 和“无”，“暂无”“N/A”这类写法包检查退回。
- 飞书项目模板升到 1.2.0，照上面的字段和两个流程改，类型自带的优先级、描述这类字段在新建表单和默认视图里隐藏。发成新的“Solo-Lab Template v6”，链接换了：<https://project.feishu.cn/templates/detail/2b1c32d5f24a4ac28d25f481d71e2343>。改了哪些，见[模板的更新记录](docs/飞书项目模板/更新记录.md)。
- 约定核对多查几样：研究任务的每个节点都有同名的状态；冻结的五样在“签字冻结”或更早的步骤必填；新建页上露出来的类型自带字段报出来。
- 读流程图、列已定事项和“最近结束的十条”都按创建时间排，不再把工作项 ID 当先后：飞书项目的工作项 ID 不随创建时间递增。

立项和初始化

- 立项先分流：+1 访谈之前先判断，这件事是一个 agent 做得完的活、探索，还是正式实验。一个 agent 做得完的活（包括复现）不开研究任务，+1 给本序列的 +0 下发一条同序列需求，结果写在交付包里，挂在用到结果的研究任务下，还没有的写“无”。“第一条正式实验定为复现并测量基线”这条规定去掉了，以后的正式实验在第 2 步“资料收集”引用复现的交付包。
- 初始化不再写、不再登记首条研究任务，用模板新建的空间里一开始没有研究任务，第一条等研究员对入口说了再开。书记员的初始化写入只剩建 23 个知识库节点，建节点时记下知识空间的链接。
- 初始化检查的第四层改叫“书记员写入”：节点是书记员这次建的，知识库算能写；项目空间是这次用模板新建的，或者这个目录往这个空间登记过工作项，飞书项目算能写。别的只提醒一句，第一次写入时验证。
- 流程的节点要等这个流程有了第一条研究任务才读得到。每个流程的第一条研究任务登记以后，登记输出让书记员接着跑 `space.py snapshot --target . --apply` 重读空间，顺手重写 `.solo-lab/org/phases.md` 和 `.solo-lab/feishu/binding.md`。

交付包里授权内已做的决定

- 交付包两种关系都加一节“授权内已做的决定”，写成表，一个决定一行：决定、理由、撤销成本（“约 X 美元、Y 小时”或“估不准”），没有写“无”。缺这一节或格式不对，包检查报错；超过门槛或写“估不准”的照样通过，上传时每条印一行提醒，说按规则该先交研究员定。原来的“决定与待决事项”改叫“超出授权的待决事项”，只在下发关系里有。
- 同序列需求的交付回执也另发一份给路由。路由把这一节逐条并进研究任务状态包的“近期变化”，标上序列；超过门槛或估不准的标出来报给入口，撤不撤由研究员定。需求没挂研究任务的不并进状态包，超过门槛或估不准的照样报入口。运营写周报时按序列汇总。

不可逆的门槛

- 不可逆清单升到第 3 版。判据 1（花钱或占用额度）和判据 4（定下付费运行依赖的实验条件）改看撤销成本：撤销要花超过 20 美元，或者要重跑超过 3 小时的机器时间，算不可逆；正好 20 美元、3 小时算可逆。清单里只归这两条判据的类别不再自动算不可逆，判据 2、3、5 不变。项目里 `org.md` 的不可逆一节照清单生成。
- 估撤销成本之前可以先跑一次冒烟拿数据，最多 15 分钟、花费在 20 美元以内；跑完仍估不准的按不可逆，等研究员批准。插件不统计也不限制花费。
- 决策包包头加一行“撤销成本：约 X 美元、Y 小时”，估不出来写“撤销成本：估不准”。决策队列来的包，包检查照门槛核对它和“可逆性”一行：写可逆的，两个数都要在门槛以内；只因判据 1、4 写不可逆的，要超过门槛或者写估不准。因判据 2、3、5 不可逆的、签字用的、研究员主动发起的决策，这一行可以不写。签字的决策照旧一律不可逆。

可逆决策登记即执行

- 决策包包头的“到期默认动作”改名“默认动作”，写一个选项名、“等研究员”或“无”（研究员主动发起的）。
- 可逆、由会话执行、不用研究员亲手做事的决策，“默认动作”写选项名：书记员登记时接着确认“决定”，决定内容以“登记即执行：”开头，不建飞书任务，执行方照常收到通知、马上照办。确认没成的，照空间里的状态处理。
- 入口在登记那一轮告诉研究员一次：执行了哪个选项、撤销要花多少、怎么推翻，不问他。他主动来谈时，清单里只列等他定和等他执行的。
- 研究员要推翻，在入口会话说一声：路由请书记员回滚到“决定”，这条决策从此等研究员定，飞书任务里也有一条；已经归档的，作者另写一条决策取代它。
- 下面五种“默认动作”写“等研究员”，一直等他定：不可逆的；执行方是研究员或者要他亲手做事的；用来签字的；改范围、成功标准、冻结项或组织规则的；要他在几个说得通的方向里挑的。前三种写了选项名，包检查照旧拦下。
- 到期这一套删了：`decisions.md` 里的到期时长、`workitem.py confirm --by 到期默认`、hook 的到期提示、“已到期”状态。包头的“回复期限”只作参考，到了不触发任何动作。
- 决策队列里“插队”的排在前面，其余按创建时间从早到晚。`ledger.py took 决策` 不把登记即执行的算成研究员定的。

初始化时的目录信任

- 以前第 3 步写完项目设置就停下等信任。现在不停，接着建飞书空间、绑定，开池之前停一次，给研究员一条引导消息 Trust workspace。信任没成时飞书空间已经建好，重跑初始化会找到它接着用。第 3 到 5 步之间研究员回话时弹出 Trust this workspace?、点了 Trust workspace 的，开池之前不再停。
- 应用查信任的结果要存 5 分钟，改项目设置不清它：写完设置 5 分钟内研究员发消息，应用可能还拿着写设置以前存下的结果，不弹框。新命令 `setup.py trust-wait` 从设置文件写好算起，不满 6 分钟先等够，再给引导消息。
- 新命令 `pool.py trust` 只读应用日志 `main.log` 和 `main1.log`：设置文件写好以后有这个目录的 `LocalSessions.saveTrust`，才算信任已保存，接着照清单开池，不再先开入口探路。日志看得出应用查过、结果没信任的，请研究员再点一次；看得出应用还在用旧结果的，等到设置文件写好 11 分钟以后再请他点；日志看不出来的，退回先单独开入口探路。研究员说“信任过了”代替不了弹框，插件照旧不读 `~/.claude.json`。
- 每开完一批，初始化会话用 `get_session` 查没认领的 +1，开不起来的用新命令 `pool.py failed` 记下来。因为目录没受信任（`trust_required`）的，目录改回等信任，回到开池之前再请研究员信任一次，只认开这个会话以后保存的信任，确认了再另开；别的原因的，另开一个同名的顶上，再开不起来就不开第三个。开不起来的会话不点 Try again。
- 交接时列出开不起来、还留在侧栏里的会话，问研究员一次归不归档：他答应了，逐个归档，归档不成的请他在侧栏里手动归档；他说先留着，一个都不动，以后也不再问。初始化检查对还没问过的给提醒。
- 重跑初始化改写设置不需要重新信任（按应用日志），重跑时开池之前不停。
- 应用这一侧的行为在 Claude 桌面应用 19.28495.1 上实测过（2026-12-17）：写完设置 47 秒发消息，没弹框；满 6 分钟发消息，三轮都弹框；点 Trust workspace 以后，日志里有这个目录的 `saveTrust`，时间晚于设置文件；之后在这个目录开会话能起来。全新目录从初始化走到交接、目录信任的三条验收在 19.39161.1 上做过（2026-12-18）。

升级

- 本机插件：`claude plugin marketplace update solo-lab` 和 `claude plugin update solo-lab@solo-lab` 两条都跑，第二条打印 `updated from <旧版本> to 1.2.0` 才算升上，再退出并重开桌面应用。
- 1.1.x 建的项目不能升到 1.2.0。从插件目录跑的账本、绑定、检查、路由、待办、开池查询和 `init` 命令遇到这种项目一律停下，报“这个项目是 1.1.x 建的，1.2.0 不能直接用；回看请直接读飞书和本地文件”。
- 要用 1.2.0，新建一个项目：换一个新目录初始化，用 v6 模板新建飞书项目空间。项目名别和 1.1.x 的空间同名，同名时初始化会找到旧空间，核对约定对不上就停下来问。

## 1.1.12

等研究员定的决策和简版决策各建一条飞书任务，和研究员待办放在同一份清单里，研究员在 Claude 之外也看得到还有什么等他定；清单改名“<空间名> 等研究员处理”。这一版不搬目录、不改飞书项目空间，不用停池，也不用补建节点。飞书项目模板没有改动，还是 1.1.8。

等研究员定的事进飞书任务

- 以前研究员只有在入口会话里才知道有哪些决策在等他：飞书项目的“待定决策”视图要专门去翻，简版决策不在飞书项目里。现在决策队列里到期默认替不了他定的决策（不可逆的、签字的、执行方是他的、回滚过的这一类）和每份还没定的简版决策，在项目的任务清单里各有一条飞书任务，负责人是他，标题是“待你定：<事项>”或“待你定（简版）：<问题>”，描述写紧急程度、回复期限、执行方和链接，不设截止时间。到期默认能替他定的决策、研究员主动发起的决策不建。
- 任务由书记员和作者本来就要跑的命令顺手写：登记时建，改版时改标题和描述，确认“决定”、归档、在网页上终止或在网页上直接定了以后勾掉，回滚到待决定时重新打开（原来没有的这时建）；简版决策上传时建，改了标题跟着改，写回研究员的回答时勾掉。
- 打勾不算拍板：描述末行写着“打勾不算拍板：到入口会话说你的决定。”。插件不读这种勾，入口照常问他的决定。`todo.py sync` 只认研究员待办。
- 飞书任务在命令做完、放开写锁以后才写，飞书慢或者挂住拖不坏登记、确认的本地记录。一时写不上的，登记、确认、上传照常做完，输出一行提醒；之后 `workitem.py` 和 `docs.py` 的每条 `--apply` 命令都对着本地回执补建、补勾，不会建出第二条；命令原来的最后一行（比如“执行方：…”）在这几行后面再印一次。飞书没答复（超时）的，那一轮先停下。研究员在飞书里删掉的任务说一次，以后不再管。项目还没有任务清单或研究员的 open_id 的，跳过并输出一行。任务记在回执的 `feishu_task`、`feishu_task_link` 里。
- 清单改名“<空间名> 等研究员处理”：新项目绑定时按新名字找，没有就新建；已有项目的清单，哪个脚本下一次建飞书任务，就按记下的标识改名一次，新名字写回 `.solo-lab/feishu/ids.json`。

要研究员亲手做的事

- 确认“决定”时执行方是研究员的，输出多一行：要他动手的那一步写得出做什么、为什么、做完怎么算数时，由等着这一步结果的会话运行 `todo.py add --for <决策 ID>`，现在就写得出的现在建。不照包头“研究员要做的事”自动建研究员待办。

升级

- 本机插件：`claude plugin marketplace update solo-lab` 和 `claude plugin update solo-lab@solo-lab` 两条都跑，第二条打印 `updated from <旧版本> to 1.1.12` 才算升上，再退出并重开桌面应用。
- 项目：研究员本人在初始化会话里说“把这个项目升到 1.1.12”，它重跑 `init --apply`，做完用 `check.py check` 核对。从 1.1.11 升，这一版不改 `.claude/settings.json`。从 1.1.10 或更早升，`.claude/settings.json` 多了一条 `docs.py pull`（1.1.11 加的），之后开新会话要是报 “This workspace isn't trusted”，在这个目录的会话里发一句话，弹出 Trust this workspace? 时点 Trust workspace。从 1.1.11 或 1.1.10 升，新版插件目录里的脚本在登记以前每运行一次弹一次权限提示，通常是预览和写入各一次，照批；从 1.1.9 或 1.1.8 升，这一次通常不弹，弹了照批。
- 清单改名、给升级以前就在等研究员的决策和简版决策补建飞书任务，不用另加一步：补建由升级后第一条 `workitem.py` 或 `docs.py` 的 `--apply` 命令做，清单改名在脚本下一次建飞书任务（决策、简版决策、研究员待办都算）时做。简版决策以回执为准：没用 `docs.py brief --words` 记下回答的都会建任务；在对话里定过、没写回的，请入口用 `--words` 补记，任务随之勾掉。
- 从 1.1.8 升的另外两步：终端里还开着 `notify.py listen` 的停掉，`lark-cli event status` 显示事件总线还在跑的运行 `lark-cli event stop`；请书记员运行 `docs.py ensure-node all --apply`，补建“经验库”节点。从 1.1.9 升、经验库里已有条目的，要补“出处”一栏的由那个序列的 +1 运行 `docs.py lesson source <编号> --text '<出处>' --apply`。
- 新的 hook 和脚本写进去就生效。从 1.1.11 或 1.1.10 升的，`CLAUDE.md` 和角色说明没有变化，不用重开应用；从 1.1.9 或 1.1.8 升的，`CLAUDE.md` 和角色说明有变化，各会话下次开局、压缩或清空上下文时换上，要马上换就退出并重开桌面应用。比 1.1.8 更早的项目要用 1.1.12，重新初始化。

## 1.1.11

新项目初始化时，第一次往目录里写入 hook 以后必须停下，请研究员点引导消息、在弹框上信任目录，开池先单独开入口探路；过程文档、简版决策和还没登记的文档以飞书为正本，加了 `docs.py pull`，重传改成按块写回；恢复检查不再把经验库的文档当成待补的登记；使用说明里升级时的两句权限提示各写明管哪一段。这一版不搬目录、不改飞书项目空间，不用停池，也不用补建节点。已有项目升级不会停下来请研究员信任目录。飞书项目模板没有改动，还是 1.1.8。

信任目录

- 以前脚本读 `~/.claude.json` 里这个目录的信任记录，查不到时打印“注意：没有查到…”，技能又写着“研究员说信任过了就接着做”。这个文件证明不了已信任：记着已信任的目录，会话也可能开不出来；查不到记录时，那句兜底又把流程放了过去，新项目开池时一批会话全都起不来。现在插件不再读这个文件。
- `init --apply` 写 `.claude/settings.json` 以前先看旧文件：不存在或者里面没有插件的 hook，就是第一次写入，记一条“待信任”（`.claude/state/trust.json`，连同做初始化的会话）。写完打印“必须停下：…”；这一趟半路出错的，重跑写完时打印。目录里原来就有自己的 `settings.json`、hook 写成了 `.new` 的，合并以后重跑 `init` 的那一次打印。以后重跑 `init`（绑定以后那次、升级）不再打印。
- 初始化会话看到“必须停下”就结束本轮，收尾时给一条引导消息 Trust workspace：点一下就是替研究员在会话里发出这句话，应用查出这个目录没信任时才弹出 Trust this workspace?，研究员点 Trust workspace（默认选中的是 Cancel）。应用查信任的结果要存 5 分钟，写完设置不久点的，应用拿的可能还是写设置以前存下的结果，不弹框，要等写完设置满 6 分钟再点一次。它不是确认步骤，会话不拿它判断信任过没有；研究员说“信任过了”也代替不了弹框。回复正文里照样写着那段话，给看不到按钮的时候用。原来的“信任过了”按钮和兜底句都删了。
- 开池时“待信任”还在，开池清单把入口单独列成第 0 批，先开它探路。入口在项目里开起来，它的 SessionStart hook 就把“待信任”改成“已信任”：应用已经信任了这个目录。只认桌面会话：终端里开的 `claude` 走它自己的信任，不算；做初始化的会话自己压缩、恢复或清空时触发的也不算。先起来的要是研究员自己开的会话、不是入口，等待会说入口没开成，请会话重开入口。`pool.py open --wait 90 --batch 0` 等到“已信任”才返回；90 秒没等到，请研究员再点一次引导消息，重开一个入口（新的预登记替换旧的），开不起来的会话不点 Try again，方便时归档。

以飞书为正本、按块写回

- 以前 `docs.py page`、`brief` 重传是整篇覆盖：网页上改过的会停下，可加了 `--replace` 就冲掉研究员在网页上改的字；`upload` 登记前重传连比都不比。现在三条命令都在写之前读一次文档，正文或写法（标题级别、链接地址、加粗这类）和上次写入或拉回以后记下的不一样，就停下，报错里直接写拉回的命令。1.1.11 以前传的过程文档和简版决策，回执里只记着正文，第一次重传只比正文；1.1.11 以前传、还没登记的文档回执里什么都没记，第一次重传先拉回。
- 新命令 `docs.py pull <草稿或文档链接>`：把飞书上现在的内容写进本地草稿，草稿自己的一级标题不动，回执记下拉回时的正文摘要。本地文件里有还没传上去的修改的，原来的文件先另存一份（`.solo-lab/packages/sent/pulled/` 下），输出里写着在哪，会话照它把修改合进拉回的内容。拉回以后没再改就重传，脚本说没改过，不写。已经登记成工作项主文档的不拉回，主文档开头照旧用 `revise`。
- 写回时把文档现在导出的内容和草稿按顶层块比对（标题、段落、列表项、表格各算一块），只换改了的、加的、删的块，飞书的历史记录里这一版就只有这几处；没改的块上的批注都保得住，改了的块上原来有几条批注，输出里写着，会话照着告诉研究员。导出的块和文档里的块对不上号时（嵌套列表、表格这类），退一步按节换，改了的那一节整节重写，节里的批注都脱离原位；标题也对不上的什么都不写。过程文档和飞书上现在的一样时不算新的一版。
- 比对时缩进算数（代码块、嵌套列表只改缩进也会写回），有序列表的编号不算（飞书自己编号）；块的数目对上了还要核对文字，对不上的退一步按节换，免得写到别的块上。写回时文档正被人在网页上改的，不写；写到一半出错的，输出里写明已经写进去几处，请会话先拉回再补。
- 简版决策：`--words` 记研究员的决定以前、`--package` 生成决策包以前，也先看网页上改过没有，改过的先拉回；定了的简版决策拉回时去掉“研究员的决定”一节，只用来生成决策包。
- `--replace` 的意思改成“放弃网页上的改动，整篇覆盖”，`upload` 也有了；报错里写清它会冲掉什么。
- 上传时只去掉草稿的标题那一行。以前所有以 `# ` 开头的行都被去掉，正文里的一级标题、代码块里的 `# 注释` 一起没了。

顺带修的

- `pool.py show --recover` 把经验库文档的回执（`lesson-…json`）当成书记员要补的登记列出来。现在和字段文档的回执一样跳过：经验库的文档由 `docs.py lesson` 自己写，没有要补的登记。
- 使用说明“升级和检查”里，一句说新版脚本每运行一次弹一次权限提示，一句说这一次不弹，读着打架。现在两句各写明管哪一段：前一句讲项目里是 1.1.10 起的 hook，后一句讲项目里还是更早的 hook 的那一次，补上“不弹”的两个前提（初始化会话照旧把脚本路径放进变量再运行，Auto 模式放行）和“弹了照批”。

升级

- 本机插件：`claude plugin marketplace update solo-lab` 和 `claude plugin update solo-lab@solo-lab` 两条都跑，第二条打印 `updated from <旧版本> to 1.1.11` 才算升上，再退出并重开桌面应用。
- 项目：研究员本人在初始化会话里说“把这个项目升到 1.1.11”，它重跑 `init --apply`，做完用 `check.py check` 核对。这一版改写 `.claude/settings.json`（多放行一条 `docs.py pull`），之后开新会话要是报 “This workspace isn't trusted”，在这个目录的会话里发一句话，弹出 Trust this workspace? 时点 Trust workspace。从 1.1.10 升，新版插件目录里的脚本在登记以前每运行一次弹一次权限提示，通常是预览和写入各一次，照批；从 1.1.9 或 1.1.8 升，这一次通常不弹，弹了照批。
- 从 1.1.8 升的另外两步：终端里还开着 `notify.py listen` 的停掉，`lark-cli event status` 显示事件总线还在跑的运行 `lark-cli event stop`；请书记员运行 `docs.py ensure-node all --apply`，补建“经验库”节点。从 1.1.9 升、经验库里已有条目的，要补“出处”一栏的由那个序列的 +1 运行 `docs.py lesson source <编号> --text '<出处>' --apply`。
- 新的 hook 和脚本写进去就生效。从 1.1.9 或 1.1.8 升的，`CLAUDE.md` 和角色说明有变化，各会话下次开局、压缩或清空上下文时换上，要马上换就退出并重开桌面应用。比 1.1.8 更早的项目要用 1.1.11，重新初始化。

## 1.1.10

hook 认得出命令里的 shell 变量了，代进去以后还读不到的按看不到处理；`check` 不再把过期的启动卡预登记算成问题；和工作项无关的资料，会话建议放进用户的个人文档库；经验条目加单独的“出处”一栏；会话写日期一律用本机日期；使用说明里升级时的权限提示改成实际的样子。这一版不搬目录、不改飞书项目空间，不用停池，也不用补建节点。飞书项目模板没有改动，还是 1.1.8。

hook 怎么读命令

- 以前 hook 照命令写出来的样子读，不认 shell 变量。脚本路径、`lark-cli` 本身或者知识库文档的链接放进变量，hook 就读不到：`X=send.py; python3 "$X"` 跑一个发飞书消息的脚本，hook 不管；`D=<知识库文档>; lark-cli docs +update --doc "$D"` 甚至被放行，连 Claude Code 自己的权限检查也跳过了。现在 hook 先把同一条命令里给出的值代进去，再照写出来的样子判断：`NAME=value`、`NAME+=value`、`export` 这类、`${X:-默认值}` `${X:=值}` `${X%.py}` `${X/a/b}` 这类、`for … in`（通配符和 `{a,b}` 都展开）、`source` 读得到的 `.env`、`NAME=value bash -c '…'` 和 `eval` 里的代码、`trap '…' EXIT` 的动作。命令里没给的用 hook 自己的环境变量；两处都没有的是用户 shell 配置里的，会话没法在两条命令之间改，照旧不管。同一个变量在 `if` 两个分支里各赋一次，两个值都读；没加引号、值里带空格的照 shell 拆开读。
- 只说明位置或问环境的命令替换照算或放过：`$(pwd)`、`$(git rev-parse --show-toplevel)`、`$(dirname …)`、`$(basename … .yaml)`、`$(which python3)`、`$(command -v a || command -v b)`，以及 `$(mktemp -d)`、`$(date +%F)`、`$(conda shell.bash hook)`、`$(brew shellenv)`、`$(ssh-agent -s)` 这类；`$$` 当一个固定的数。`$(( … ))` 算术、`<( … )` 和 `( … )` 子 shell 照 shell 的意思读：子 shell 里的 `cd` 和变量不带到外面，`popd`、`cd -` 回到原来的目录。
- 读到的脚本里调用了飞书命令行（或者导入了账本模块）的，不管名字是写出来的还是代出来的，池里的会话都拒、研究员自己的会话弹框问；Python 脚本只在 docstring 里提到 `lark-cli` 的不算。这条命令用 heredoc（没加引号的照样代入变量）、`printf`、`cp`、`mv`、`install` 写出来的脚本，hook 读写进去的内容，不再读文件里原来的内容；`cp -R`、`mv` 一个目录以后跑里面的脚本，按原来的位置读；用 `sed`、`python3 gen.py >` 这类办法生成的，按它读进去的文件和参数判断。
- hook 有意只跟这么多：函数的参数（`$1`、`"$@"`）、`sh -c` 的参数、数组、`xargs` 读进来的输入、`find … -exec` 的 `{}`、`read`、`printf -v` 给出的值，都当看不到；函数体照写在哪里就在哪里读，和以前一样。看不到的部分照 `curl … | sh` 一向的办法处理：命令里同时出现 `lark-cli` 或 `meegle` 才拒，提示里写“看不到它会跑什么”；只有它们的，照旧交给 Claude Code 自己的权限检查。
- `lark-cli` 命令本身的头两个词（要做什么）看不到的，单独就拒：`lc() { lark-cli "$@"; }`、`xargs -I{} lark-cli {} …` 这类包装看不出它要发消息还是写知识库。写知识库和写邮件的命令，决定写到哪里的参数看不到的，也单独拒：文档命令看不带 flag 的词和指明位置的 flag（`--doc`、`--parent-token`、`--folder-token` 这类，`--doc-format` 这种只说格式的不算），`api` 看路径，建节点、移动、复制、导入、新建文档这类正文里带目标的接口再看 `--data` 和 `--params`，邮件看不带 flag 的词（防 `--confirm-send` 藏在变量里）。池里的会话因为看不到被拒时，命令里读得到的飞书调用要是也该拒，理由一起写上。
- 一条飞书命令里只要有看不清的词（看不到的值，或者 shell 配置里的变量原样留着），hook 就不替它答“允许”，交给 Claude Code 自己的权限检查。这样的词出现在命令要做什么之前（比如 `--as ${A[@]}`）就拒；写知识库、邮件、消息的命令里，它出现在 flag 名里（`--confirm${X}-send`）、可能代表好几个词（数组、`"$@"`、没加引号又看不到的值），或者 shell 配置里的变量出现在决定写到哪里的位置，也拒；meegle 的写命令里有看不清的词就拒。`$(( … ))` 只在全是数字和加减乘除时照算，别的当看不到；单引号里的 `$` 当普通字符。
- 判断谁能写账本和知识库的那一段也把同一条命令里赋的变量代进去：`B=.claude/solo-lab/bin; python3 "$B/docs.py" upload …` 以前被当成不认识的脚本拒掉。只代只赋过一次、没被 `for`、`read`、`+=`、`unset`、`printf -v`、`getopts`、`export`、`local`、`declare` 这类碰过、值里也没有空格的变量，别的照旧当成可能是写命令。账本脚本不带 `--apply` 只是预览，以前藏在变量里的预览被当成写拒掉，现在照常放行。
- 会话照常干活不受影响：把实际的值直接写进命令，或者在同一条命令里先给变量赋值，hook 都照常判断。


检查

- 启动卡过了 7 天没人点，`pool.py` 已经不认那条预登记，`check` 却还算成问题、返回 1，`pool.py expect` 也还把它算进角色上限和会话总数。现在会话池每次写入时顺手清掉这类预登记，`check` 在清掉以前只给提醒；没过期的照旧算问题，也写上怎么处理。

资料放哪

- 用户要会话写的讲解、整理这类资料和任何工作项都无关，用户又没说放哪时，会话不知道往飞书哪里放。项目的 `CLAUDE.md` 加了一句：建议放在用户的个人文档库，用户同意了再存（`lark-cli docs +create … --parent-position my_library --as user`），存完把链接给用户；和在途任务有关的，照旧用 `docs.py page` 挂到任务下。

经验库

- 每条经验多了单独的“出处”一栏，提候选时就写：从哪条任务、哪次对话来的，从别处迁来的写原编号和来历。缺出处的候选，+1 提的照样拒，入口提的标“待补证据”。审查记录照旧只由脚本写“日期、会话、动作”。
- 新命令 `docs.py lesson source <编号> --text <出处> [--from <栏目>]`：给已有条目补出处，不管在待审、经验库还是否决里，不用研究员的原话，审查记录写“补出处”。1.1.10 以前的条目没有这一栏，出处写在别的栏目里的，`--from` 把同一段文字挪过来。
- `docs.py lesson propose` 和 `revise` 只预览时，提示改成“会告诉入口”“会请 … 补齐”，加 `--apply` 真写了才说“已告诉”。以前预览也说“已告诉入口”，其实收件箱没写。

日期

- 会话写日期一律用本机日期，和脚本写进审查记录、账本的日期一致；项目 `CLAUDE.md` 的共同规矩和经验模板各加了这一句。以前有会话在正文里写 UTC 日期，和脚本写的本机日期对不上。

使用说明

- “升级和检查”原来写升级时会弹两次权限提示，实际一次也没弹：初始化会话用 `"$P/scripts/setup.py"` 的写法运行脚本，hook 读不到。修好以后，新版插件目录里的脚本在 `init --apply` 登记以前每运行一次弹一次，通常是预览和写入各一次；书记员补建节点用的是登记过的脚本，本来就不弹，这一句删掉。

升级见[使用说明](docs/使用说明.md)的“升到 1.1.10”。

## 1.1.9

清空上下文以后，会话自动接回原来的角色；hook 只拦写进项目知识库的命令、入口以外的会话发的飞书消息和发出去的飞书邮件，别的飞书写操作放开；删掉飞书私聊监听；写期限之前先看本项目同类工作项实际用了多久；知识库加“经验库”节点，攒跨研究任务的踩坑经验，研究员说了“通过”的才进去。这一版不搬目录、不改飞书项目空间，不用停池，升级时补建一个知识库节点。飞书项目模板没有改动，还是 1.1.8。

清空上下文

- 桌面端清空一个池会话的上下文时，应用停掉原来的进程，下一条消息时用同一个桌面会话 ID 起一个新进程：会话 ID 换新，开局来源是 startup，原来那个进程的结束原因也不是 clear。以前插件只认终端里的清空，桌面端清空以后新进程被当成共用桌面会话 ID 的进程，没有角色。现在新进程开局时，认领记的原来那个进程已经离线、来源是 startup 或 clear 的，hook 把认领接过来，注入“上下文清空后接回认领”和角色说明。原来的进程还在跑时从会话里起的进程、恢复的进程，照旧不接。
- 原来的进程没留下结束记录（比如强退过应用）的，研究员在那个会话里单独发一句“接回 <会话名>”，hook 核对桌面会话 ID 以后接回，这一轮注入角色说明。别的会话转来的这句话不算。
- 按时间配对清空前后两个进程的老路删掉了，认领表不再记 `reattach` 列表，旧文件里留着的读的时候忽略。`pool.py claim` 不接别的会话的认领，报错里写明清空以后会自动接回、没接回怎么办。
- 判成共用桌面会话 ID 的进程，提示写清它做不了什么：不能写飞书工作项和账本，传不了文档；加研究员待办会记在“和已认领会话共用桌面会话 ID 的进程”名下。
- `pool.py release` 这类只许研究员做的命令，要本项目里有这个会话的状态文件：在别的目录开的会话 `cd` 进来跑会被拒，没有会话 ID 的终端照常。这种会话跑 `docs.py` 的写命令也被拒，写账本署自己的来源，不再署成书记员。
- +0 预登记写的会话名到认领时已有认领的，改成拒绝，不再自动换成下一个空号。

飞书写操作

- hook 只在命令写进项目知识库时拒绝，说明里点出对上的是哪个节点或哪份文档。知识库按本地记下的认：绑定文件里的知识空间和骨架节点，回执里插件建过的每份文档和它们的上一级节点；hook 不调接口，认不出的放行。命令正文里写到知识库链接的不算。
- 飞书消息照旧只有入口能发。`lark-cli api` 照 lark-cli 自己的规则读出方法和路径：GET 当读放行，写 `/open-apis/im/` 的拒绝，路径或参数对上知识库的拒绝。
- 飞书邮件发出去的当消息处理：带 `--confirm-send` 的 `mail +send`、`+reply`、`+reply-all`、`+forward`，`+share-to-chat`，还有改邮箱规则的命令，所有会话都拒，入口和子代理也拒，研究员自己的会话弹确认框；`lark-cli api` 写 `/open-apis/mail/` 的也拒。草稿（不带 `--confirm-send`）和读照常。风险表里标成高风险的 `+draft-send`、`+send-receipt`、`+rule-create`、`+rule-update` 照旧一律拒绝。
- 别的飞书写操作放行：往云盘传文件、在个人文档库建文档、写飞书任务、多维表格、电子表格和日历。研究员待办照旧只用 `todo.py` 写，这一条留在规则里，hook 不再拦。
- 高风险写、带 `--yes` 的命令、文档类命令带 `--as bot` 照旧拒绝。hook 的规则版本升到 15。

期限

- 新加只读查询 `ledger.py took <类型>`：列本项目最近 10 条结束了的研究任务、同序列需求、跨序列需求或决策，各从登记到结束用了多久，和最短、中位、最长。
- 需求包、决策包、研究任务单和方案模板里写期限的地方，提示先跑这条查询，照同类的实际用时写，外部硬期限不拿来倒推。包的示例里“两周内”“三天内确认接单”这类写法换成了日期。
- `ledger.py query cross`、`tasks`、`open` 每行列出截止时间，过了的标“已过”。

经验库

- 知识库加一级节点“经验库”，节点骨架从 23 个变成 24 个。节点下面是待审、否决两份文档和各序列的“<序列名>经验库”，都在第一次用到时建；节点自己的文档是索引，由脚本从各序列的经验库生成，每次整篇重写。
- 新命令 `docs.py lesson`：`new` 照模板生成候选草稿，`propose` 编号以后追加进待审，`revise` 改待审里的一条，`decide` 照研究员的原话记下通过或否决并挪动条目，`withdraw` 把否决的撤回待审，`overturn` 把后来被推翻的挪进否决，`show` 读，`list --pending` 数待审的，`refresh` 重建索引和本地副本。
- 候选由各序列的 +1 和入口提，+0 不直接提。+1 提的必须写明原来的预期出自哪里、推翻它的事实和证据、下次该问的那句话；入口提的缺证据照样进待审，标“待补证据”，脚本请那个序列的 +1 补齐，补齐以前不交研究员审。研究员明确说“通过”才进经验库，笼统说“好”脚本不收。
- 写动作都在账本的写入锁里排队。新条目只追加；挪动按编号读飞书上的原文，先写进目标、再删掉原处，中途停了重跑不会留两份。飞书是正本，本地副本在 `.solo-lab/lessons/`，每次写成功以后刷新，飞书连不上时只读本地。
- 新候选到了，脚本给入口的收件箱留言，入口提研究员一次；`ledger.py query queue` 在决策队列后面列出待审的经验候选。研究任务单、需求文档、规格和实验方案的模板各加一节“经验库核对”，`charter`、`spec` 两个技能写这几份文档之前先读经验库。验收交付和研究任务第 9 步的说明里提醒：有被事实推翻的预期，提一条候选。

删掉的

- 飞书私聊监听 `notify.py listen` 删掉了，连同初始化预检里的事件订阅一项、入口读私聊收件箱的一段和相关说明。已部署项目里留下的 `.solo-lab/inbox/feishu.jsonl` 没人再读，留着无害。

升级见[使用说明](docs/使用说明.md)的“升到 1.1.9”。

## 1.1.8

2026-11-30 发布。外联改名运营，接手导师意见的预处理；研究员的话改成原话加转述；各角色注入上下文的说明压到原来的三到五成，改由命令输出在做事的那一刻把下一步说出来；插件在项目根目录建的目录收进隐藏目录 `.solo-lab/`。这一版要先停会话池再升级，已有的项目用 `init --migrate` 搬目录。飞书项目模板同步升到 1.1.8。

运营

- 序列“外联”改名“运营”，英文标识 `liaison` 改成 `comms`，简写 `Liaison` 改成 `Comms`，会话名 `Comms-p1`。hook 的规则版本升到 14。
- 导师的每条意见登记成反馈以后，路由委托运营 +1 写一份导师意见对照：照抄原话，拆出要点，每个要点列出相关的工作项、当前状态和事实原句，再写出和账本对不上的地方、新出现的承诺。对照是过程文档，挂在反馈下面，一条反馈只写一遍，只摆事实。入口照对照解析，拆出的事项转给序列时带上它的链接。登记反馈、和研究员谈、确认“解析”、登记对导师的承诺仍归入口。模板是 `advisor-crossref.md`，写法在运营 +1 角色文件的“写导师意见对照”一节。
- 导师关于研究内容的话都登记成反馈，只补一句信息的也一样；约时间、要文件这类事务入口直接办。研究员自己的反馈不写对照。
- 论文的章节、阶段报告这类长材料，运营 +1 定提纲和对齐表，按节用执行关系的需求包交给 +0 起草。
- 对导师的承诺有了固定写法：登记成工作项时来源工作项写反馈 ID，反馈的处理说明里另起一行“对导师的承诺”。新加只读查询 `ledger.py query feedback`，列出全部反馈，含已归档的。

研究员的话

- 入口不再把研究员的话原样抄一遍交出去。它记下的文件分两段：先照抄原话，再写它的转述，说清他要做成什么、涉及哪几条工作项、哪里有歧义、它按什么理解的，歧义大的先问研究员。路由以原话为准，转述和原话对不上就问入口。
- 研究员的决定照旧只记原话；导师的反馈照抄原话，不写转述。

角色说明

- 入口注入上下文的说明从 6386 字降到约 2600 字，路由从 6973 字降到约 3600 字，书记员从 8831 字降到约 2300 字，各序列的 +1 从 5261–5711 字降到 2000–2300 字（运营 2900 字），+0 从 4790–5141 字降到 1900–2100 字（运营 2700 字）。
- 做某件事时才用的步骤挪进角色文件“做下面的事之前先读”后面的小节，注入部分留一句点名的话。路由、书记员和各 +0 以前整份注入，现在也有了自己的小节。一个步骤能不能挪，看做那件事的那一刻有没有命令输出或 hook 把它说出来。
- 别处每个会话都读得到的不再重复：“本职级的通用标准”、会话名和抬头的规矩、被叫醒的轮次怎么办，都只留在 `CLAUDE.md`。
- 路由告诉入口的事收成规则文件里的一张清单：五种消息加一类异常。路由说明、入口说明和 `org.md` 都从它生成。
- 注入上限改成 10000，和 Claude Code 给 hook 注入文字的上限一致，长度照它的算法按 UTF-16 码元数。认领那一轮角色说明至少留 2000，从其余提示里让，放不下的提示下一轮显示。不再给单个角色定预算。

命令输出

- `docs.py upload` 以后的下一步按运行它的会话和包的类型打印：入口的草稿一律交路由；跨序列的需求包交路由查重和登记，拿到工作项 ID 再直接委托承接方；交付包写明登记回执到了以后【交付】发给谁。`docs.py attach` 传方案以后写明交给委托方、收到【继续】才动手。
- `workitem.py` 确认节点以后直接打印要发的消息：研究任务到了新的一步，给负责这一步的 +1 的【通知】；跨序列需求接单或退回，承接方要发给发起方的【通知】；决策定了，给执行方的【通知】、要通知的受影响工作项、用来签字时待签字段怎么写。决策有选项表而没带 `--option` 的，预览会列出选项表。登记下发的同序列需求以后，打印委托 +0 的消息写法，“会话名”单独一行。
- `ledger.py next` 对研究任务待填的链接字段说明两条路：自己写的用 `docs.py attach` 传，委托下去做的用承接方交付包的链接。
- `notify.py focus close` 按角色说谈定的事写到哪。+1 收到跨序列需求的【委托】时，hook 提示先接单、三项必填、拿到回执后告诉谁。

隐藏目录

- `init` 把组织自己的文件建在 `.solo-lab/` 下：`feishu/`、`inbox/`、`org/`、`packages/`、`spec/`。新项目的根目录只有 `CLAUDE.md`、`.claude/` 和 `.solo-lab/`。以前这五个目录建在项目根目录，在用户自己的代码仓库里初始化时会和同名目录混在一起。
- 任务文件在项目里只留一份 `.solo-lab/task.json`，由 `init` 生成。初始化会话写的输入放在项目目录以外，用 `--task` 传进去；要改设置，把生效的那份复制出去改，再用 `--task` 重跑。已经初始化过的目录，`init` 不带 `--task` 时读生效的这一份。以前根目录另有一份 `solo-lab.task.json`，它不跟着后来的设置改，照它升级会清空评测集的只读保护。
- 重跑 `init` 没写 `--sequences` 时，带不带 `--task` 都照这个目录上次启用的序列；要加或减序列，在 `--sequences` 里把要启用的全部写上。以前带 `--task` 重跑会启用全部序列。
- `init` 不再建 `runs/`。它是会话开工以后的工作区，谁写哪一块、运行 ID 记在哪写进了 `CLAUDE.md`。
- 已有的项目用 `init --migrate` 搬：先预览再写入，搬目录，改写回执和文件清单里的路径，接着生成新版文件，写入前先备份。这五个目录里有不是插件建的文件或目录时，`init --migrate` 停下并点名：先把它们挪到别处，迁完可以挪回原处；hook、确认规则、脚本或规则副本本地改过，或者上次升级的 `.new` 没合并，也会停下，提示里写了怎么处理。没迁移的项目，`init` 不带 `--migrate` 会停下。迁移以后，会话照旧路径往根目录写草稿或回执时 hook 会拦下并给出新路径。

顺带修的

- 路由对入口交来的反馈草稿运行 `route.py classify --draft` 不再报错，改成提示请书记员登记。
- 路由把反馈委托给运营以后，研究员再提这条反馈的话仍然转给入口。
- hook 拦下入口的账本写命令时，叫它把事交给路由，不再叫它找书记员。
- 路由对入口自己写的包、承接方是项目管理的跨序列需求包、入口写的和交给入口的跨序列交付包运行 `route.py classify --draft`，步骤改成经路由（1.1.7 起就不对）。
- 检查里退役认领的提示不再说“交给本序列 +1”。
- 飞书项目模板升到 1.1.8：选项“外联”改名“运营”。选项按名字绑定，所以发成新的“Solo-Lab Template v5”，链接换了。已有的空间怎么改，见[模板的更新记录](docs/飞书项目模板/更新记录.md)。

升级见[使用说明](docs/使用说明.md)的“升到 1.1.8”。

## 1.1.7

2026-11-28 发布。“研究员任务”改名为“研究员待办”，和研究任务、空间自带的“任务”分开：三个名字只差一两个字，会话和人都容易认错。英文的命令和标识本来就叫 todo，不动。

- 插件里的提示、角色说明、技能、hook 的拒绝提示和说明文档都换成新叫法。hook 的规则版本升到 13。
- 新项目的飞书任务清单叫“<空间名> 研究员待办”，知识库节点叫“研究员待办”。已经建好的清单、节点和背景文档标题保留旧名：清单按标识找，节点按 `feishu/ids.json` 里记的找，都不受影响。
- 飞书项目模板升到 1.1.7：缺陷类型的名称改成“研究员待办”，在原模板上重新发布，链接不变。绑定按系统标识 `issue` 认这个类型，空间里不改名也照常跑。
- `org/decisions.md` 里插件那一节，1.1.6 写的会原位换成新叫法。

升级见[使用说明](docs/使用说明.md)的“升到 1.1.7”。

## 1.1.6

2026-11-28 发布。研究员任务搬进飞书项目，每条配一条飞书任务；不进字段的支撑材料能挂到飞书上；建文档的权限放开，生效仍归书记员；“研究员在用”不再悄悄压住流转。要先改飞书空间，飞书项目模板同步升到 1.1.6。

文档

- 建文档谁都能做。`docs.py` 的 upload、attach、relink、revise 对每个认领的会话放行，回执记下每一版是谁传的，不再要求请人代传。让文档生效仍归书记员：填进字段、确认节点、签字以后的冻结核对都照旧。发出方是研究员或导师的任务单、研究员主动发起的决策包，上传时仍核对是谁；待决定的决策、换发出方的修订仍只认作者；简版决策仍只有各序列 +1 和入口能传。
- 新命令 `docs.py page <工作项 ID> <文件> --note '<写了什么>'`：不进字段、要研究员读或批注的支撑材料（基线文档、白话说明、调研记录这一类）挂到它支撑的那份文档下面，加 `--field <字段>` 挂到那个字段的当前版下面。内容变了原位覆盖，链接不变，交接记录每版一行，研究任务签字以后的修订标“签字后”。
- page、brief、revise 覆盖之前先读一次正文，和上次上传时记下的摘要对不上就停下：研究员在网页上顺手改的一句，不会被下一次上传冲掉。确认不要了加 `--replace`。只加批注不算改。
- 字段文档做成版本树。同一个字段出了新版，书记员填字段时脚本自动整理：当前版挂在主文档下，旧版和这个字段的过程文档挂在当前版下面，不用再请研究员删旧版。attach 的标题带作者和第几版。整理失败不影响字段的值，重跑同一条 `workitem.py update` 只整理、不重写字段。

研究员任务

- 研究员任务从本地清单改成飞书项目里的第六类工作项，用空间自带的缺陷类型，走状态流，只有待处理和已解决。每条配一份背景文档和一条指给研究员的飞书任务。
- `todo.py add --text … --why … --done-when …` 一条命令建好三样并通知入口，不经书记员；三个参数都要写。哪一步没写上就留在本地，`todo.py push` 从断掉的那一步接着做，不重复建。
- 研究员在飞书任务里打勾，或者在对话里说做完了、不用做了，都算解决。`todo.py done` 把工作项和飞书任务一起标完成，原话记成评论，入口、提出的会话和研究员自己的会话能跑。他只打了勾的，入口运行 `todo.py sync` 对账：只认工作项和任务互相指着对方的，对上了才更新，并通知提出的会话核对。没做成的用 `todo.py reopen` 重开。
- 飞书不推提醒，提醒研究员有任务要做归入口。`ledger.py query queue` 把等他做的研究员任务列在决策后面，已打勾还没对账的单列。
- 要研究员在网页上终止的工作项也记成普通的研究员任务，`todo.py add --terminate` 去掉了。`pool.py show --prune` 只清认领表。
- 会话直接敲 `lark-cli task` 的写命令照旧被拒：会话和研究员用同一个飞书账号，能自己打勾就等于能替他报完成。

会话

- 带着“研究员在用”标记的会话，每次回复研究员都在末尾带一行状态提醒：别的会话的任务只进收件箱，什么时候自动解除，说“谈完了”马上解除。这一行由 `notify.py focus note` 打印，带当时的钟点和收件箱里压着几条。原来这个状态研究员看不到，他离开那个会话以后，后面的流转会压在它的收件箱里。
- 标记多了一种解除的情况：研究员到别的会话说话、而带标记的会话正空着。空闲满 30 分钟解除照旧。任何一个会话开始新一轮时都会查别的会话的标记，原来只有带标记的会话自己下一轮才查。解除时收件箱里还有没读的留言，由路由叫起它。
- 修一个老问题：在不分大小写的文件系统上（macOS 默认），各序列 +1 和入口的收件箱留言每轮会显示两遍。

hook

- 不带引号的 here-document 里，转义过的反引号和 `\$(` 不再被当成命令拦下；没转义的照旧算。
- 拒绝提示里的 `todo.py add` 示例补上 `--why` 和 `--done-when`；直接敲 lark-cli 写文档被拒时，提示里多一句“要研究员读的支撑材料用 docs.py page”。
- `docs.py page` 进了 hook 的命令词和书记员的放行规则，各会话的放行规则加 `todo.py push`、`sync`、`reopen`。规则版本升到 12。

账本

- 读命令的请求没到飞书时（连接断了、域名解析不到）自动再问两次，不再让整条命令停下。写命令不重问：它可能已经写进去了。
- 读空间的流程图时固定取这个流程最新的一条工作项。工作项留在建它时的那一版流程上，原来的查询不指定顺序，流程改过以后可能读到旧版。

飞书空间

- 研究任务加链接字段“评测协议”，正式实验第 3 步“定需求和评测集”必填，第 4 步签字以后和需求文档、评测集版本一起冻结。质量 +1 写好自己上传，书记员填字段。脚本里没有这个字段的名字：哪一步必填、签字以后冻结什么，都照空间里节点的完成表单。
- 飞书项目模板发成新的“Solo-Lab Template v4”，符合第 3 版约定。已有的空间怎么改、改流程以前建的研究任务怎么换到新版流程，见[模板的更新记录](docs/飞书项目模板/更新记录.md)。

清理

- 不再读 1.0.4、1.0.5 写的本地决策状态和回执里的旧字段。`org/decisions.md` 里插件那一节只认 1.1.4、1.1.5 写的。

升级

- 先改飞书空间，再升插件，步骤见[使用说明](docs/使用说明.md)的“升到 1.1.6”。1.1.5 留下的研究员任务清单不转换，`todo.py push` 会点名还开着的旧条目，还要做的重记一条。

实测

- 用真实项目的 7473 条历史命令，按五种身份比对 1.1.5 和这一版的 hook：没有新增拦截，原来被误拦的 2 条放行。
- 在参考模板空间和真实知识库上走过：绑定通过第 3 版约定的核对；研究员任务的建、报完成、重开、打勾后对账、写不上时留本地再续传；同一字段三版文档的整理和退回；过程文档的原位覆盖和网页改过以后的拦截。用 1.1.5 的脚本核对多了缺陷类型和四个字段的空间，照常通过。
- 对版本树和研究员任务的解决路径做了 49 个变异，测试全部抓到。
- 模板空间里把“评测协议”配成第 3 步必填以后，用一条样例走到第 3 步：缺它时确认被拒，填上通过。改流程以前建的这条样例留在旧版流程，在网页上点“模板升级”以后才要求评测协议。项目里的空间快照要重读一次，重读以前脚本不认识这个字段名。签字以后改评测协议会被冻结核对拦下，这一条只在离线测试里走过。
- 还没在真实的桌面会话池里用过：带“研究员在用”标记的会话是不是每一轮都带上状态提醒，要看实际使用。

## 1.1.5

2026-11-26 发布。修真实项目在 1.1.4 上碰到的 7 个缺陷，以及修复时复查出来的几处同类问题。不用改飞书空间。

hook

- 执行关系的任务，派活的会话能自己运行 `docs.py accept` 验收了。hook 放行 `docs.py` 写命令的名单漏了 accept：派活方被 hook 拦，书记员被脚本拒，以前只有研究员在终端里能跑。名单现在由测试和三个脚本的子命令逐一核对，以后加命令不会再漏；项目的放行规则也加了这一条。
- 改草稿的 Python 代码里有 Markdown 反引号、又提到账本命令时，不再被当成账本写命令拦下：Python 里的反引号只是字符串。直接运行的脚本按第一行 `#!` 判断由谁执行，perl、ruby 和没有 `#!` 的文件里的反引号照旧算起进程。
- 用 here-document 写好再运行的脚本，里面调用一个 hook 看不到的文件时，hook 不再原地反复读它自己、读到嵌套上限后误判成账本命令（监视并取消自己集群作业的命令曾被这样拦下）。“嵌套太深”“看不清的命令”和以 `$` 开头的命令，只在写出 `ledger.py`、`docs.py`、`workitem.py` 时才算账本命令。
- “不要改会话 ID 环境变量”这条规则按 shell 真正执行的命令判断，here-document 里的文字、引号里的参数和提交说明不再误拦。解析器看不进去的地方仍按文字检查：`eval "$(…)"`、`source` 读标准输入或进程替换、`trap`、嵌套太深的命令、解析不了的引号。新拦住几种原来漏掉的写法：`script`、`sandbox-exec`、函数里的 `"$@"` 后面跟 `env -u`，`exec -c`，`env -i` 后面接一个 shell，往 shell 启动文件里写 `unset`。研究员自己的会话里，这条规则改成询问，和别的硬规则一样。
- hook 的规则版本升到 11。

账本和包

- `ledger.py settled --cards --into` 写进草稿的卡片不再带 `<fragment>` 标签和被引包的二级标题，草稿里不会多出同名的“认知层”“背景”，包检查也不再报“建议引了 #…，没有卡片”。`ledger.py status` 打印的状态包同样去掉外层标签。卡片里的 @人、引用的文档写成名字，表格写“见原文”，截断的代码块会补上结尾。
- `docs.py brief --package` 生成的决策包，选项写成选项表，书记员确认“决定”时可以用 `--option` 记下研究员选了哪一项，打印的第 2 步列出可选的选项名。简版决策的“选项和后果”每行写成“- <选项>：<后果>”，上传时就检查。手写的决策包，“选项”写成列表或一段话的，包检查退回；研究员主动发起、谈话里没比较过做法的，照旧写“无”。
- 用来签字的决策被退回以后，它冻结的动作继续每轮提示，直到同一研究任务有签字决策批准，或者这条任务归档、终止、被删掉。同一任务再次退回，两次冻结的动作都留着。在网页上定的决策按决定的先后处理；在网页上删掉的待定决策，不再一直留在本地决策状态里。
- `pool.py show --recover` 不再把简版决策、链接字段的文档和没建工作项的任务当成书记员要 `--resume` 补完的登记：简版决策和没建工作项的任务列给作者，链接字段的文档不列。

升级

- 不用改飞书空间。请初始化会话重跑 `init --apply`：hook、项目的放行规则、书记员的角色说明和 `org/org.md` 换上新的。不跑的话，执行关系任务的 `docs.py accept` 仍然只有研究员能跑。
- 1.1.4 由 `docs.py brief --package` 生成的决策包，选项是列表；以后修订或重新上传前，先把“选项”改成选项表。
- 本地决策状态 `.claude/state/gates.json` 不用动，下次写入时换成新格式。

实测

- 测试：离线回归 634 条和 lint 通过；用真实项目的 6823 条历史命令比对新旧 hook，没有新增拦截。

## 1.1.4

2026-11-23 发布。插件不再兼容旧版，只认最新的飞书项目模板和这一版的项目文件（研究员 2026-11-23 定）。给旧模板、旧版本留的说明和代码都删掉了；对用现行模板建的空间，插件的行为不变。

模板

- 决策定了以后的状态只认“待执行”，旧模板里的名字“已决定”不再认。各处“用 2.1.0 及以前的模板建的空间里叫‘已决定’”的说明删掉了，入口和书记员的角色说明、项目的 `CLAUDE.md` 和 `org/decisions.md` 插件那一节跟着变。
- [飞书项目模板](docs/飞书项目模板/README.md)的说明去掉“老空间补到 2.2.0”“老空间补到 1.1.0”两节和旧模板的链接，更新记录只留现行的 1.1.0。模板以后再改，已有的空间照更新记录改，或者用新模板重建。

项目文件

- 任务文件只认这一版的键：旧写法 `x`、`f`、`g`、`h`、`search` 报“不认识的字段”，初始化停下；`models` 里 1.1.0 以前的 `p2` 不再专门提醒。
- `spec/` 下的文档不再用旧键预填，也不再提醒是不是改名前的旧模板。
- 旧格式的 `feishu/ids.json` 按没绑定处理，重新绑定时直接覆盖，不再留备份。
- 使用说明的“升级和检查”只留最新一版的说明。

升级

- 不用改飞书空间（用模板 1.1.0 建的）。请初始化会话重跑 `init --apply`：角色说明、`CLAUDE.md` 和 `org/decisions.md` 插件那一节换上新写法，那一节没改过的原位换，改过的写 `.new`。任务文件里还有旧键的，先删掉再跑。

实测

- 测试：离线回归 595 条和 lint 通过。

## 1.1.3

2026-11-23 发布。装好的 1.1.2 一共约 3.5 MB，其中测试占 1.2 MB，用户用不到；仓库里还放着开发用的 lint、画图脚本和开发记录，装插件的人也用不到。这一版只发装插件和用插件要用的文件，插件的行为没有变。

仓库

- 装好的插件不再带测试，少了 27 个文件。
- 仓库里留下插件、两份 README、更新记录、使用说明、README 用的两张架构图和飞书项目模板的说明。lint、画图脚本和开发记录不再放在这里。
- 飞书项目模板的说明从仓库顶层的 `feishu-template/` 挪到 [docs/飞书项目模板/](docs/飞书项目模板/README.md)。说明、结构、搭建手册和更新记录四份照旧，只拿掉了维护模板的人才用的“改模板”一节。README、使用说明和 setup 技能里的链接跟着改了。

升级

- 使用说明的“升级和检查”写清了更新插件的两条命令：先 `claude plugin marketplace update solo-lab`，再 `claude plugin update solo-lab@solo-lab`，然后重开桌面应用。只跑第二条，有时拉不到新版。
- 项目升级要研究员本人在初始化会话里说一句“把这个项目升到 <新版本>”，别的会话转达的它不照办。新版的初始化脚本第一次运行时会弹一次权限提示，要研究员批准。
- 升到这一版不用改任务文件和飞书空间，已经开好的会话池不用动。请初始化会话重跑 `init --apply`；不跑也能照常用，只是 `check` 会报插件版本对不上。

实测

- 测试：离线回归 604 条和 lint 通过。

## 1.1.2

2026-11-23 发布。一个项目重启时，入口把 5 件要研究员确认的事各写成一行问他，背景只在本地文件里，他一件都答不了。查下来有三个原因。研究员让入口“列成清单给我确认”，入口照做了。规则只写了“没有决策包的事不转问研究员”和提决策“不超过 3 行”，没写不用决策包的事怎么问。一件小事照规矩办要写一份完整的决策包、上传、登记、写回工作项 ID，再经路由和入口两手，约 7 条消息。研究员 2026-11-23 定：要他定的事放进飞书文档；小事不必都登记进飞书项目，飞书项目是索引，决策太多就没法用；但他的回答要留得住，要留痕的再升级成决策项。飞书项目模板不变，升级步骤见[使用说明](docs/使用说明.md)的“升到 1.1.2”。

简版决策

- 规则写进交接规则：要研究员定或确认的事，都给他一个读得到背景的飞书链接，对话里每件事只写一行。用来签字的，不可逆的，改范围、成功标准、冻结项或组织规则的，定下以后要研究员亲手做的，照旧写决策包；其余要他挑或点头的事写简版决策。原来那句“没有决策包的事不转问研究员”去掉了。
- 简版决策一事一份，照模板 `brief.md` 写，七个栏目：这是什么事、为什么现在要定、选项和后果、建议、定了以后谁做、要不要升级成决策项、出处。模板随初始化复制到 `.claude/solo-lab/templates/`。
- `docs.py brief <草稿>`：照模板检查，对不上的全部列出来、不传；通过的传到知识库的“简版决策”节点下。不建工作项，不进决策队列，到期不按默认办，书记员不用做任何事。各序列的 +1 和入口能跑，+0 要研究员定的事照旧写进交付包。
- `docs.py brief <链接或草稿> --words '<研究员的原话>'`：入口把研究员的回答写回同一份文档，原话照抄，写日期、谁记的、升不升级，标题前加“已定”。之后这份文档不再改。问题、背景和回答在同一页。
- 升级成决策项：每份简版决策都写明作者建议升不升级。定了以后别的会话还要照着做、或者以后还要回头查的，升级；只影响眼前这一步的，不升级。研究员说了算（`--promote 是` 或 `--promote 否`），没说照作者的建议，入口用一行告诉他结果。升级的由作者运行 `docs.py brief <草稿> --package`，脚本用简版决策的内容和研究员的原话生成一份决策包草稿，照研究员当面定下的事登记成已决定的决策项。这样 `ledger.py settled` 查得到它，飞书项目里只留以后还要查的决定。
- 待定清单：`ledger.py query queue` 在决策队列后面列出还没定的简版决策，研究员来谈时入口一并列出；`ledger.py query briefs` 列出全部，已定的带研究员回答的第一行和升没升级。清单读本地回执。
- 知识库加一个一级节点“简版决策”，节点从 21 个变成 22 个。已有的项目请书记员运行 `docs.py ensure-node brief --apply` 补建。
- 流向：提出的 +1 写简版决策，把一句话和链接用【通知】交给路由，路由原样转给入口，没带链接的退回作者。入口的角色说明里这条规则单独成段，放在“路由交来的事”后面；原来它是全文靠后的一句。
- `guard.py` 放行项目自己的 `docs.py brief`，`POLICY_VERSION` 从 9 升到 10，重跑 `init --apply` 换上。

角色说明

- hook 注入的角色说明有 9500 字的上限，各序列 +1 的说明只剩 46 字的余量。一个真实的会话池里，12 个会话只有 3 个读过技能，读的都是角色说明点了名的动作（写包、开研究任务）；按角色起名的入口技能和账本技能没有会话读过。出事的那条规则在入口说明的后五分之一。这一版按两条原则压了一遍。
- 别处本来就读得到的不重复。入口的说明里，“交接规则”和“只能由人来做的事”两节和项目的 `CLAUDE.md` 一字不差，去掉了；路由决策表是路由用的，换成一句指到 `org/org.md`；“为什么要有项目管理序列”那段道理只留重心的几条。书记员说明里的命名规则换成指到 `CLAUDE.md`。各序列 +1 说明里研究员任务清单那一条也在 `CLAUDE.md` 里，换成一句。
- 做某件事时才用的步骤不注入。角色文件 `.claude/agents/<角色>.md` 分成两部分：前面是每轮都要守的，照旧注入；`## 做下面的事之前先读` 以后的小节留在文件里，注入的部分有一句话点名，会话做那件事之前到文件里读。各序列 +1 有两节：“把活交给本序列的 +0”（分两种、派给谁、下发、确认方案、封闭任务、验收、补位）和“要研究员定、挑或点头的事”（决策包、简版决策、任务清单、亲手做的事、修订）。入口有一节“决策队列的细则”（到期、汇总、核对出处、三个阶段）。内容一句没删，只是换了位置。
- 注入的字数（最长的情形）：各序列 +1 从 9454 降到 5412，入口从 8948 降到 6157，书记员从 9121 降到 8663。路由和各序列 +0 没动。
- 这一刀的风险：挪走的步骤要会话自己去读，没读就不会照做。没有在真实的会话池里验证过。

实测

- 没有在真实空间里走过的：给已有的项目补建节点，写、定、升级一份简版决策的整条流程。
- 测试：离线回归 601 条和 lint 通过。

## 1.1.1

2026-11-23 发布。1.1.0 第一次在新建的空目录里初始化，开池的 5 个会话全部起不来；研究员又定了 +0 之间不分上下级。两件事加上待处理的两条，合成这一版。飞书项目模板不变，升级步骤见[使用说明](docs/使用说明.md)的“升到 1.1.1”。

开池

- 写完项目文件，先请研究员信任这个目录，再建飞书空间。目录里有了 hook 和权限规则以后，桌面应用要研究员信任过这个目录，才让会话在里面开出会话；没信任时开出来的会话显示 “Couldn't start: This workspace isn't trusted”，在失败的会话里点 Try again 也不弹信任框。空目录打开时应用不问、不留信任记录，所以新项目必然遇到。`init --apply` 的输出末尾和 `pool.py open` 的清单开头，记录里没有这个目录时都会提醒；记录读自本机的 `~/.claude.json`，只读，这个文件读不出来时不下判断、不提醒。
- 开池不碰飞书。书记员开局只认领，它的两件初始化写入（建知识库节点、登记首条研究任务）拆成单独一步：会话池开齐以后，初始化会话运行 `pool.py open --writes` 拿到要发的那段话，发给书记员，再用 `pool.py open --writes --wait` 等它做完。`pool.py open --wait` 只等认领和首轮结束，不看飞书。
- 路由和书记员都由入口开出，+0 不开会话，+0 之间不分上下级。原来书记员由路由开出、嵌在路由下面。路由认领以后不再拿到开会话的表，也不能预登记会话；书记员或路由要补位时，请求指向入口。已经开好的会话池不用动。
- 一批下面要开的会话从 4 个提到 5 个：原来留给书记员长首轮的那个名额不用留了。默认的 12 个会话 1 批、1 轮开完。
- 可以只开会话池、不建飞书空间，用来试开池、排查开池的问题：做到会话池开齐为止。做法见 setup 技能的“只做其中一段”。
- 开池清单的版本号升到 7，旧清单 `pool.py open` 不认，重跑 `init --apply`。

分工

- 带队的 +1 派活以前先运行 `pool.py show --role <+0 的角色>`，看本序列每个 +0 是空闲还是在忙、手上负责哪些活：有空闲的交给它；都在忙、新活和在途的活不碰同一批文件的，补位新开一个；新活接着某个 +0 手上的事或者碰同一批文件的，排给那个 +0。+0 在做什么由 +1 自己查会话池的记录，不经别的会话转述。

修正

- hook 命令里的解释器写成初始化时找到的完整路径（原来只写 `python3.12`，找不找得到取决于应用启动进程时的 PATH）。换了 Python 的安装位置要重跑一次 `init --apply`。权限规则和角色说明里的命令照旧写 `python3.12`。
- `check.py check` 不再把工作目录在项目子目录里的会话报成“工作目录不是项目目录”；在项目目录以外、或者在 worktree 里的才报。

实测

- 2026-11-23 在桌面应用 6.28899.6 上，用一个不绑定飞书的测试目录开了三轮会话池：5 个、15 个、21 个会话。应用的两条上限数字没变：会话自己开出的会话同时最多 5 个在跑，研究员每发一条消息以后最多开出 10 个。撞了“同时 5 个”的 +1，要等它自己开出的会话回话、应用再叫醒它时才补开；一个都没开成的 +1 没人叫醒，所以分批留着。
- 没有在真实空间里走过的：信任目录以后接着建空间、开池的整条流程；书记员收到消息以后做两件写入。
- 测试：离线回归 582 条和 lint 通过。

## 1.1.0

2026-11-22 发布。一个项目在 1.0.x 上试用以后，研究员 2026-11-21 定了分工、职级和名字的几处调整，合成这一版。要动任务文件、飞书空间和会话，升级步骤见[使用说明](docs/使用说明.md)的“升到 1.1.0”。这一版起职级重排：各序列带队的会话是 +1，成员是 +0，研究员是 +2，导师是 +3；下面都用新的叫法，1.0.x 各条照当时的叫法保留。

分工

- 入口只和研究员、路由往来。研究员的话由入口照录成一份文件交给路由，路由对着账本判断归哪条工作项、该给哪些会话，原样转发；各序列的进展、交付和【需拍板】发给路由，路由维护研究任务的状态包，只把要研究员定的事和里程碑转给入口。入口不再直接给各序列发消息，急事研究员直接点开那个 +1 的会话。
- 飞书文档谁负责谁写，书记员只写工作项。登记拆成三步：作者 `docs.py upload` 上传文档，书记员 `workitem.py register` 建工作项，作者 `docs.py relink` 把工作项 ID 写回文档。交付包由承接方上传，每一步的产出文档由这一步的负责会话用 `docs.py attach` 上传，修订由作者自己跑 `docs.py revise`；脚本核对运行它的会话是不是作者。书记员只填字段、确认和回滚节点、加评论、归档。
- 别的会话不再直接给工作项加评论，哪个会话都不直接运行 lark-cli 的文档写命令。书记员删知识库文档的特例去掉：要删的文档记进研究员任务清单，由研究员在网页上删。
- 派给 +0 的封闭任务（执行关系的需求包）不建工作项：派活的会话 `docs.py upload <需求包> --source <上级工作项 ID>` 自己上传，编号是“上级工作项 ID-序号”，比如 2101-3；+0 自己上传交付包，派活的会话用 `docs.py accept` 验收。编号在消息抬头、+0 的工作名和 `ledger.py get / next / trace` 里和工作项 ID 一样用。升级前已经登记的这类工作项照旧走完。

职级和名字

- 各序列只设 +1 和 +0 两级，去掉原来的中间一级。试用时两天 1475 条消息里经过中间那一级的占 46%，它的每个会话最多带 2 个 +0，分层隔离上下文的作用没用上。中间一级做的事落进流程和模板：下发的需求由承接的 +0 先交方案，+1 在同序列需求的第一个节点“定方案”确认以后才执行；资源上限内的转向记在交付包的“和方案的出入”一节，汇总后的结论写在“子任务汇总”一节。手上有下发需求的 +0 可以把封闭的子任务派给本序列别的 +0。
- 新增方案模板（`skills/packages/assets/plan.md`），各序列的方案要点写在规则文件里：工程写架构方案，基础设施写实验环境的维护方案，质量写测试集的划分方案，算法写实验方案，产品写调研方案，外联写材料的提纲。
- 约定升到第 2 版（`contract_version` 2）：同序列需求多一个链接字段槽位“方案”和一条方案关，`space.py` 核对空间时查“定方案”节点的负责角色和必填项。飞书项目模板 1.1.0 相应改了，见 [docs/飞书项目模板/更新记录.md](docs/飞书项目模板/更新记录.md)。
- 会话改名。各序列带队的会话叫 `<简写>-p1`，每个序列一个，不带序号（`Alg-p1`）；入口 `PMO-p1`，路由 `PMO-p0-router`，书记员 `PMO-p0-ledger`；+0 的池位名和工作名不变。会话标签是 `[Alg+1]`、`[Alg+0]`、`[PMO+1]`、`[PMO-router]`、`[PMO-ledger]`。旧名字照旧认：升级前的文档、评论和包头不用改，认领表读到旧版本时自己换名字。
- 任务文件：`pool` 里没有 `p1` 了，`models` 的键是 `p1`、`p0`、`pmo-p1`；写了旧键，`init` 停下并说明改成什么。默认会话池从 15 个减到 12 个：七个序列各一个 +1，路由、书记员，工程、基础设施、质量各一个 +0。
- 研究任务的两个流程改名：“验证”改叫“正式实验”，“试探”改叫“探索”；六个步骤和三个字段跟着改名，见模板的更新记录。

以前的决定和结论

- 新命令 `ledger.py settled [--task ID] [--sequence s] [--keyword w]`：列出研究员定了的决策和有结论的研究任务，每条一行。`--cards ID,ID` 给点到的每条出一张卡片，一次最多 5 张：决策的卡片是它的决策包“认知层”“背景”的原文、工作项上的“决定内容”、没选的选项、有没有被取代或回滚过和主文档链接；研究任务的卡片是它的字段、结论文档“结论”一节的原文和下一步的决定。`--into <草稿>` 把范围、清单和卡片写进决策包草稿。
- 决策包模板多一节“已有的决定和结论”，由这条命令写，不手写。脚本只摆出原文，不判断以前的决定对这次的影响；影响由作者写在“建议”里，引到的都要有卡片。“背景”不超过 600 字。包头多一行可选的“取代的决策”：书记员确认“决定”时，脚本在旧决策的“决定内容”末尾记一行，清单和卡片据此标出。
- 结论文档的第一节固定叫“结论”，研究任务的卡片摘这一节。

其他

- 移除 Codex 适配：代码、技能、模板、离线回归和适配文档都从仓库拿掉，等 Claude 一侧稳定以后再考虑做回来。最后带着它们的版本是 1.0.12。
- 脚本拆分，命令的参数和输出不变：`ledger.py` 只留查询，文档命令在 `docs.py`，工作项命令在 `workitem.py`；`route.py` 拆出 `notify.py`、`todo.py` 和 `pool.py` 的命令；`setup.py` 拆出 `check.py`，绑定并进 `space.py`，开池并进 `pool.py open`。
- 飞书项目模板的版本号从这一版起和插件对齐，这一版的模板叫 1.1.0，在模板中心里是“Solo-Lab Template v3”。
- 测试：离线回归 577 条和 lint 通过。模板空间里的“定方案”节点和“方案”字段已经配好，用一条样例走过：缺“方案”时确认被拒，填了才通过，约定核对通过。整套流程还没有在真实空间和真实会话池里走过。

## 1.0.12

2026-11-21 发布。一个项目在 1.0.11 上跑了一天，入口转来研究员的两条要求，研究员又定了两处分工调整，合成这一版。依据是这个项目一天的派发日志：1217 条会话间消息里，各序列 +2 之间的 283 条全部经入口转手，路由 0 条。飞书项目模板不变，不用项目补旧数据。

- 跨序列需求的委托经路由，之后直连。发起方 +2 把需求包草稿用【通知】交给路由，路由对照账本查重复和冲突、请书记员登记，把工作项 ID 回给发起方，发起方再直接委托承接方 +2。接单、澄清、答复、交付和验收由两个 +2 带着工作项 ID 直接往来，登记请求各自发给书记员。此前每一条都经入口转手，转述出过错，入口的上下文被占满。改范围、改成功标准、改冻结项仍然只走决策包。
- 路由维护跨序列协调记录（`packages/drafts/pmo/跨序列协调记录.md`）。书记员在跨序列需求上每写一次，`ledger.py` 的输出多一行“回执另发一份给路由”，路由靠它得知进展。往来里出现改范围、改标准、改冻结项的内容，两个序列说法对不上，或者过了期限没有动静，路由才报给入口。
- 新命令 `route.py cross`：只读，从派发日志列出最近 7 天有往来的跨序列需求和最近一句；后面写工作项 ID，列出这一条的全部往来。日志只记每条消息的首行。
- 派发图加一组边 `direct`：+2 到别的序列的 +2，+2 到本序列的 +0（本序列没开 +1 时）。委托、交付、继续三种消息沿两组边判断；各角色开哪些会话仍然只看原来那组。会话的未了事项这样清账：欠着的工作项向派发图允许的会话交付了就算交付，升级前由入口转出去的跨序列需求，承接方直接交付给发起方以后，入口名下那一条自己清掉。
- 产品和算法序列默认只开 +2，和外联一样（`pool.later` 默认是 `["liaison", "product", "alg"]`）。默认的会话池从 19 个变成 15 个，一轮开完，初始化时不用再回“继续开池”。有封闭任务时 +2 补 +0 直接委托：`ledger.py register` 允许 +2 发执行关系的需求包，来源工作项写这件活所属的研究任务或跨序列需求。任务文件里写了 `pool.later` 的项目照任务文件，已经开着的会话不动。
- 写明 +1 和 +0 的分工线：一件事做到一半还需不需要新的信息或新的判断。不需要的交 +0；需要的（开跑一个批次并盯着、撤作业、合并和解冲突、命令被拦下以后的重试这类）+1 自己做。+0 手上的任务中途第二次被要求转向，报给 +1 收回。补 +0 之前先看要派的活是不是封闭任务、和在途的 +0 有没有改同一批文件。此前 +1 的角色说明只写了怎么委托 +0。
- 命令被拦下时不提升会话的权限模式。不论是 hook 拦的还是 Auto 模式拦的，会话把完整命令记进研究员任务清单；研究员到那个会话的窗口里说一句允许，或者自己在终端里跑。决策包的选项里不列“改成更宽的权限模式”。原因写进了各会话都读的说明：bypass 和其他模式之间的消息双向被扣，桌面端弹不出审批框，默认 5 分钟后丢弃。运行机制说明里“仍被拦的……或换权限模式”一句同时删掉。
- 入口的角色说明去掉了包的流向表（在 `org/org.md` 里），换成怎么看跨序列需求的进展；`route.py classify --draft` 对跨序列的需求包给出交路由的步骤，对跨序列的交付包说明不经入口。
- 工程 +2 的上报情形从“组件改动会影响多个项目”改成“组件改动会影响项目排期”，决策包模板里工程序列的常见事项跟着改（研究员 2026-11-21 定）。
- 升级：先确认命令行里有 `python3.12`。请初始化会话用 `python3.12` 重跑 `init --apply`，换的是脚本、hook、权限规则（命令改成 `python3.12`，多放行 `route.py cross`）、角色说明、`org/org.md` 和 `org/decisions.md` 插件那一节。角色说明换了，写完要退出并重新打开桌面端。在途的跨序列需求不用处理：承接方做完直接交付给发起方。
- 插件改用 Python 3.12 运行，不再兼容 3.9。hook、权限规则、角色说明和技能里的命令都从 `python3` 改成 `python3.12`：macOS 上 `python3` 是系统自带的 3.9，研究员给它装的包都挂在这个名字上，所以命令写明版本，不去改 `python3` 指向谁。`setup.py` 在低于 3.12 的解释器上直接停下，什么都不写；`setup.py precheck` 多一行，查命令行里有没有 `python3.12`。hook 照旧认得 `python3` 开头的账本命令。Codex 适配的文件没有跟着改。
- 验证范围：离线回归只在 Python 3.12 下跑（这一版起的测试规则）。会话照新的角色说明直连、书记员把回执另发给路由、路由维护协调记录，这三件事要在真实项目里跑过才算数。

## 1.0.11

2026-11-20 发布。一个项目升到 1.0.10 以后在真实空间里测了一遍，报来三处。飞书项目模板不变，不用项目补旧数据。

- 书记员删知识库文档在项目里能跑了。1.0.10 只在 hook 里放开了 `lark-cli wiki +node-delete`，`init` 生成的权限规则（`.claude/settings.json` 的 `deny`）照旧拒绝所有带 `--yes` 的 lark-cli 命令和所有高风险命令，权限规则拒绝的命令 hook 放不开，书记员一删就被拒。现在权限规则只拒绝哪个角色都不该跑的命令（登录、登出、改配置这类），带 `--yes` 的和高风险的命令交给 hook 按角色判断，别的会话、别的高风险命令照旧被 hook 拦。lint 加一条规则 `two-gates`，把各角色的 hook 策略放行的命令逐条拿去对权限规则。
- hook 只拦写，不拦读。不加 `--apply` 的账本命令只预览、什么都不写，哪个会话都能跑；此前 hook 按子命令判断，入口想预览一份修订也被拦，要请书记员代跑。带 `--help` 的 `route.py claim`、`expect`、`release` 夹在复合命令里也不再被拦。`--apply` 写成缩写、藏在变量或命令替换里的，仍然当成写。
- 研究员待办改名研究员任务清单，多了一类条目：等研究员在网页上终止或删除的工作项。建错的、不做了的工作项归档不了，这是对的，流程和模板不改；`ledger.py archive` 的报错里直接给出命令 `route.py todo add --for <工作项 ID> --terminate --text '<为什么不要它了>'`（`--delete` 请他删除）。清单上这类工作项不管有几条，`route.py pool` 列成一项，入口当成一件事跟研究员说。会话不去查研究员处理了没有；他说处理完了，入口运行 `route.py pool --prune --apply`，读一次账本，只划掉确实已经终止或删除的，没处理的留着。
- `route.py pool --prune` 把空间里已经不存在的工作项当作已结束。此前认领表里只要有一条被删掉的工作项，这条命令就报“账本读不到”，再也清不了。账本连不上时照旧什么都不写。
- hook 拦下只有研究员能跑的命令时（带 `--yes` 的、高风险的、登录和配置类的、共享目录里切分支和合并），提示改成把完整命令记进研究员任务清单，原来是“写进交付的内容”。
- 升级：请初始化会话重跑 `init --apply`，换的是脚本、hook、权限规则、角色说明和 `org/decisions.md` 插件那一节。角色说明换了，写完要退出并重新打开桌面端；清单里 1.0.10 记下的条目照旧在。
- 验证范围：离线回归在 Python 3.9.6 和 3.12 下各跑一遍。

## 1.0.10

2026-11-20 发布。一个项目在 1.0.9 上跑了一天，入口交来 6 处问题，研究员另加了几条要求，合成这一版。飞书项目模板不变，不用项目补旧数据。

- 登记和修订回写草稿时只改“关联工作项”一行。此前脚本把命令开始时读到的草稿全文写回去，作者在这十几秒里改的内容被盖掉，出过一次。现在写回前重新读一遍文件；草稿和命令开始时不一样的，输出和回执里写明进主文档的是哪一份。
- 研究任务单和包一样原位修订：`ledger.py revise <ID> <修订稿> --note …` 只换主文档开头，链接、状态包和交接记录都留着，研究任务单不写版本，脚本自己数。此前每改一次新建一篇文档、换一个链接，旧文档堆在节点下。过了第一步也能修订，脚本提醒一句，不拦。`register --existing` 停用，运行时提示改用 `revise`。
- 修订稿的标题变了，工作项的名称、主文档的标题和它在知识库里的节点标题一起改。此前脚本里没有任何一处改标题。标题没改成的，修订照样完成，输出里写明请研究员在网页上改成什么。
- 模板里“关联工作项”一行只留“待建”。此前这一行后面带一段括号说明（决策包模板的是 1.0.9 加的），照抄的草稿被登记脚本退回。脚本也放宽了，带括号说明的“待建”照样认。lint 加一条规则 `template-line`，把模板的这一行交给登记脚本读。
- 交给研究员定的决策包和研究任务单，默认给飞书文档的链接，他在文档上批注；入口用 `lark-cli drive +list-comments` 读批注转给作者。研究任务单改成先登记、再把链接给研究员。批注只是讨论的一种方式：不跟踪处理状态，修订不看批注。
- 只要研究员动一下手、没有选项要挑的事不再写决策包，记成研究员待办：`route.py todo add` 记一条，入口列在决策清单后面，`route.py todo done <编号>` 销掉。一天里 11 份决策包有 4 份是这种事，每份 6 到 8 轮会话。有选项要挑、或者做了不好撤回的，仍然是决策；这条分界由写的会话自己判断，脚本不查。
- 补位请求由开那个角色的会话提一张启动卡，研究员点一下就开。卡片在点之前没有会话，所以新加 `route.py expect <会话名> --role <角色> --card` 按会话名预登记，卡片开出的会话运行 `route.py claim` 时认领；7 天没人认领作废。`route.py pool` 的补位请求一行写着启动卡在哪个会话里。此前补位请求只记不办。
- 书记员可以删知识库里的文档（`lark-cli wiki +node-delete`），删掉的进回收站：hook 只对书记员放开这一条高风险命令。此前没有会话能删，换下来的旧文档只能堆着。文档的修改仍然只走账本脚本。
- hook 对一份带多个工作项编号的登记回执，每个编号都判断一次。此前只认第一个编号，排在后面的决策在登记那一轮没被提示，之后一份关于它的回执又把它当成新登记的提示一遍。
- 换空间：任务文件可以写 `feishu.wiki_space_id` 按编号指定知识空间，新旧两个知识空间同名时也能换；换项目空间写入时，会话池认领表里旧空间的工作项一起移出，记进派发日志。
- 升级：请初始化会话重跑 `init --apply`。这次换了角色说明和 hook，写完要退出并重新打开桌面端。
- 验证范围：离线回归在 Python 3.9.6 和 3.12 下各跑一遍。改文档标题和删知识库节点两条飞书命令，在真实知识空间的临时节点上各试过一次；删掉的节点从回收站恢复没有试。补位启动卡在桌面端的实际点击、研究员待办和批注转交，没有在真实项目里跑过。

## 1.0.9

2026-11-19 发布。两条来自项目入口的需求：包头加“来源工作项”一行，会话池的认领表能清掉已经结束的工作项。两条都不加强制检查，也不用项目补旧数据。

- 决策包和需求包的模板包头加“来源工作项”一行，写引出这份包的那条工作项，没有上游的写“无”；旁边写明“关联工作项”是这份包自己的工作项。此前只有需求包模板对执行关系提了一句，写在“关联工作项”那一行里；一个项目里决策和跨序列需求的这个字段全是空的，`ledger.py trace` 查到它们就断了。账本原来就认“来源工作项：#<ID>”这种写法，登记不用改；`ledger.py revise` 现在也把它写进字段，旧包改下一版时补上这一行就进账本。
- 这一行由写包的会话填，包检查不查：没有这一行的、写“无”的都照常登记。执行关系的需求包必须有来源，这一条是原来就有的，因为它的文档要挂在来源工作项的文档下面。研究任务单、交付包和反馈没有这一行。
- 书记员归档工作项时（`ledger.py archive`），把它从会话池的认领表（`.claude/state/pool.json` 的 `owners`）里移出。认领表原来只在会话收到委托时写入，没有移出的地方，`route.py pool` 一直把归档了的工作项列在会话名下。
- 新命令 `route.py pool --prune`：对照账本，把已经归档和已经终止的工作项移出认领表。终止只能研究员在网页上做，脚本看不到，所以要有这一条；研究任务改了思路、下面一批需求包不做了，就是这种情况。它先打印要移出的清单，加 `--apply` 才写；账本读不到时报错退出，不写；认领表里别的内容不动。
- `route.py refill <角色> --count 0` 撤回这个角色的补位请求。此前补位请求要等那个角色的新会话认领了才销掉。
- 升级：请初始化会话重跑 `init --apply`，换的是脚本、包模板和清单。升级前认领表里留着的已归档工作项，请入口跑一次 `route.py pool --prune --apply`。已经登记的旧包不用补“来源工作项”。
- 验证范围：离线回归。清理命令和修订写来源工作项字段没有在真实空间里跑过。

## 1.0.8

2026-11-19 发布。修正 `ledger.py revise` 读不到主文档开头的问题；`runs/README.md` 归为项目自己的文档，`init` 不再给它写 `.new`；升级说明补上旧回执的读法。三处都是一个 1.0.1 项目升到 1.0.7 时发现的。

- 修正 `ledger.py revise`：读主文档开头时原来只给结束块（`docs +fetch --scope range --end-block-id <状态包标题>`），lark-cli 1.0.98 对这种读法只返回结束块本身，所有修订都停在“主文档在“状态包”标题之前没有内容块”，什么都没写，升级后“待决定的决策按新模板写第 2 版”这一步走不通。现在读整篇文档来找开头的第一块和状态包前一块。`revise` 是 1.0.4 加的，此前只对着测试里的假 lark-cli 跑过，那一份按“从文档开头读到结束块”回答；现在它照真实的行为回答。`status-block` 起止块都给，不受影响。
- `runs/README.md`：模板里写着记录格式“定了以后写进本文件”，技能 `solo-lab:spec` 也从这里读运行记录格式。项目照做以后，`init` 却把它当成本地改过的文件，每次都在旁边写一份 `.new`，内容就是文件开头那几行，`setup.py check` 报“改过”和“待合并”。现在它和 `org/decisions.md`、`spec/` 下的文档一样：建好以后 `init` 不再动它，不写 `.new`，`check` 不报；文件不在时照旧新建。
- 升级说明（“升到 1.0.5”一条）补一句：决策包还没有“执行方”一行时登记的回执里没有 `executor` 和 `researcher_action`，要补飞书里那两个字段的，执行方写发出方，研究员要做的事写“无”。脚本一直是这样读这种回执的：发出方执行，不列进等研究员执行的队列。
- 升级：请初始化会话重跑 `init --apply`，换的是 `.claude/solo-lab/bin/ledger.py` 和清单。升级前卡住的修订，书记员照原命令重跑。以前的 `init` 留下的 `runs/README.md.new` 没有要合并的内容，直接删掉。
- 验证范围：离线回归在 Python 3.9.6 和 3.12 下各跑一遍；在一个 1.0.1 项目升到 1.0.7 以后的副本上跑过升级，副本里带着改过的 `runs/README.md` 和上一次留下的 `.new`。`revise` 的新读法在两份真实的决策主文档上只读核对过要替换的范围，没有在真实空间里写入。

## 1.0.7

2026-11-19 发布。修正 `setup.py` 在 Python 3.9 下不能运行的问题：1.0.4 到 1.0.6 的 `setup.py`，用 macOS 自带的 `python3`（3.9.6）一运行就报 `SyntaxError: Non-UTF-8 code`，带 `--help` 也一样，初始化和给项目升级都做不了。

- 原因：Python 3.9 把脚本当文件运行时一行一行读，缓冲区最小 1024 字节；一行比它长就分几段读，哪一段断在一个汉字中间，就当成编码错误。`setup.py` 里有几行很长的中文说明，到 1.0.3 为止断点碰巧都落在字的边界上，1.0.4 起落到了字的中间。文件本身是合法的 UTF-8，Python 3.10 以上不这样读，不报错。
- 改法：`setup.py` 里两行超过 1000 字节的字符串拆成多行，生成的文字一字未变。插件里的 Python 文件现在每行都不超过 1000 字节。
- 测试加两条（`test_plugin.py` 的 `RunAsAFileTest`）：插件里所有 Python 文件每行不超过 1000 字节；把 `setup.py` 当文件运行，`--help` 正常退出。原来的测试都是把脚本当模块导入，导入不走按文件读的那条路，所以这三个版本都没有测出来。
- 升级：项目里不用另做什么。从 1.0.3 或更早升上来的，照“升到 1.0.6”做。
- 验证范围：离线回归在 Python 3.9.6 和 3.12 下各跑一遍；拿一个 1.0.1 项目的副本，在 3.9.6 下跑过 `init` 预览、`init --apply` 和再次预览：没有 `.new`，第二次预览没有要写的。

## 1.0.6

2026-11-18 发布。去掉 1.0.4 加的三层命令拦截：权限判断交给 Claude Code 自己，hook 只守和飞书项目有关的事。另有研究员 2026-11-16 定的六条规则，1.0.4 复核报出的问题的修正，以及“压缩上下文以后先读状态包”。

- 去掉三层拦截，原因是研究员 2026-11-18 定的原则：权限判断插件做不到比 Claude Code 更好，Claude Code 的权限检查认为没问题的命令，只要不妨碍飞书项目实例的新鲜度，hook 一律不拦；hook 只守和飞书项目有关的事，谁能写飞书、流程变更要过关。去掉的是 1.0.4 加的三层：不可逆事项清单六类（管理员权限、特权应用、系统和账号、权限、Docker 资源、对外发送）的命令拦截，连同按放行记录放行、按待定决策冻结的判定，和 `guard.jsonl` 里的 `irreversible`、`released_by`；用 shell 命令删改受保护路径的拦截；用 shell 命令覆盖、挪走、删除只由脚本写的文件的拦截。hook 对这些命令不作答复：不拒绝、不弹窗，也不答允许，命令直接走 Claude Code 自己的权限检查。和飞书命令写在同一行也一样：hook 答允许，整条命令就跳过 Claude Code 自己的权限检查，所以允许只答给整条都是飞书、账本调用的命令（`lark-cli`、`meegle` 和本项目的 `ledger.py`，中间可以有 `cd`、`pushd`、`popd`）。飞书读命令、会话自己白名单里的写命令或书记员的写命令，同一行里还有别的命令（`&& sudo …`、`; git push`、管道接着别的命令）、写文件的重定向、`sudo`、`doas`、`xargs`、`uv run` 这类包装，或者写在 `$(…)`、反引号、`sh -c`、函数里的，hook 不作答复；该拒绝、该弹窗的照旧。这一条从 1.0.3 起就是整条答允许，1.0.5 里有三层在前面拦着，三层去掉以后要单独收住。1.0.3 及以前就有的规则照旧：只有认领的书记员会话写飞书和账本，high-risk-write 和带 `--yes` 的飞书命令归研究员，编辑工具的路径规则（评测协议文件只读，`.claude/` 下的 hook、配置、角色定义、认领表和本地决策状态不能改），Agent 调用的规则，池会话不在共用目录里切分支、stash、pull，认领、预登记和释放的规则，被其他 agent 会话叫醒的轮次去掉提问、拒绝 AskUserQuestion。`guard.py` 回到 1.0.3 的写法，只为三层服务的解析一并删掉；`POLICY_VERSION` 从 6 升到 7，`policy.json` 不再带清单，`guard.py` 不读本地决策状态（`inbox.py` 照旧读它，出每轮的冻结提示和到期提示）。
- 规矩本身不变，靠规则、每轮的冻结提示和包检查：不可逆的事要先有研究员批准、所选选项里列了它的决策；决策待定期间不做冻结的动作；评测协议文件和 `.claude/` 下的文件不许改。CLAUDE.md 的硬规则改成“hook 只拦两类事：会损坏数据的，和研究员多半不在时向他提的问题”，`rules.json` 的 `only_humans`、`task_rules`、`plugin_decisions`，各角色说明，ledger、entry、packages 技能，决策包模板、示例和原则，使用说明和 `mechanisms.md`，凡是说 hook 拦不可逆的事、放行、shell 删改会被拦的，都照现在的做法改了。
- 不可逆事项清单（`orgspec/irreversible.json`）留作写决策包和判断可逆性的依据：九类，每一类只写包括什么、对应哪几条判据；只给 hook 用的内容（命令匹配、识别方式、放行规则、算路径的配置、应用名单）删掉。`org/org.md` 的“不可逆事项”一节只剩判据、“类别、包括、判据”三列的表和一段规矩，Claude 项目和 Codex 项目的这一节不再有拦不拦的差别；Claude 项目多一行本项目登记的受保护路径。
- 决策包：选项表的“要放行的不可逆动作”一列改名“不可逆的动作”，写这个选项要做的清单里的事，先写类别，可以带一句说明，没有写“无”；旧表头包检查退回，并写明改表头。包检查保留三条：类别要在清单里；任一选项列了类别的、用来签字的，包头必须写不可逆；九类都能写，受保护路径的限制去掉。类别后面的说明是自由文字，认不出应用名、纯中文说明都不退回。“冻结的动作”每行一条，写类别或一句话，命令前缀至少两个词的限制去掉，包检查不再提 hook。
- 本地决策状态 `.claude/state/gates.json` 只留待定的决策，升到第 2 版；旧文件里的放行记录读的时候忽略，下次写的时候丢掉。`ledger.py confirm --option` 变成可选的记录：不加也能确认，加了就核对选项名，记进回执的 `option`，再加一条评论，带上这个选项列的不可逆的动作；不写放行，也不收回。到期默认照常记默认选项。回滚到待决定不再有“收回放行”这一步。入口和池会话每轮的冻结提示、到期提示照旧，文字里不再说 hook 会拦。
- 规则（研究员 2026-11-16 定）：确认“决定”时可以改执行方。只要有一个选项要研究员亲手做，包头就写“执行方：研究员”；研究员选了不用他动手的选项，书记员确认时加 `ledger.py confirm --executor <会话名>`：回执的 `executor` 改成会话名、`researcher_action` 记 null，空间里有“执行方”“研究员要做的事”两个字段的随这一步写成会话名和“无”，再加一条评论，`query queue` 不再把它列成等研究员执行。`--executor` 只收会话名；要改成研究员的，报错写明改用 `revise` 出新版本。回滚到待决定时执行方改回包头写的。
- 规则：包头“执行方”只收研究员、各序列的 +2、入口和路由。写 +1、+0 或书记员的退回，报错写怎么改：改写负责这件事的 +2，要下级干的活由 +2 用需求包委托。`--executor` 用同一条检查。旧回执里记了别的会话的不追溯，照旧能读、能确认、能归档。
- 规则：旧文字里指“跑实验、报开发分的一方”的“执行方”一律改叫“实验方”，“执行方”只指决策包包头那一行。
- 规则：研究员自己的会话里用编辑工具改受保护路径，从直接拒绝改成弹窗确认；bypass 和 dontAsk 模式下照旧拒绝，池会话照旧拒绝，质量序列照旧弹窗。
- 规则：一件事可逆不可逆，由决策包的作者按五条判据判断；清单是必须写不可逆的下限。各处“清单以外的事算可逆”改成“清单以外的由作者按判据判断”。
- 规则：研究员定过一次、又回滚到待决定的决策不再走到期默认，一直等研究员。`confirm --by 到期默认` 拒绝并说明原因；入口每轮的到期提示对它写“继续等，研究员来谈时排在最前”；`query queue` 在它登记满到期时长以后标“待决定（已到期，继续等研究员）”，排在最前；本地决策状态和回执记 `rolled_back_at`。1.0.4“从回滚时重新计时”的做法去掉，到期一律从登记算。
- 修正（保留规则的命令识别）：`function 名字 { …; }` 的写法、`command -p`、`command --`、`exec -a`、`exec -c/-l`、`time` 带选项、`env -S`、`sshpass` 包着的飞书写命令、账本写命令和共用目录里的 git 命令，原来认不出，现在拦得住；`cd` 带 `-P`、`-L`、`--` 和 `pushd`、`popd` 换的目录跟得上，别的目录里的 git 不再误拦，`pushd` 回项目目录以后的 git 拦得住。`env -vS`、`env -0S` 这类把 `-S` 和别的短选项连写的包装也认得出。没加引号的反引号里的飞书命令整条读得到：原来只读到 `meegle` 一个词，当成只读命令放行，`meegle workflow transition`、`meegle workitem update` 这类写命令就这样漏过；反引号或 `$(` 没有闭合、又用到飞书命令行的按看不清处理。没有子命令的 `meegle` 不再算只读命令，和 `lark-cli` 一样按看不出子命令拒绝（研究员的会话弹窗），`--help` 和 `--version` 照旧放行。
- 修正（账本和包检查）：冻结行、选项格里用“；”隔开的几类都读得到，类别后面的说明不在“，”处截断；到期时长只有一个来源，`ledger.py` 和入口的到期提示都现读 `org/decisions.md`，改了马上生效；那一行写了不止一个时长的，取“改成、改为、延长到、缩短到”后面的那个，读不准就按 24 小时并提醒，用了“小时”“天”以外的单位或者只写数字的（“：48h”“：一周”“：72”）也算读不准，不再悄悄沿用上一行，只是提到这个词的行（“到期时长先不动”）不算；修订稿没有标题行时事项照旧，不再变成文件名；`revise` 先写工作项字段、再换主文档，中途失败的报错写明已经写了什么，重跑同一条命令接着做，交接记录不会多出一行，认这一行只认书记员标签开头的，别的会话提到这一版的话不算；修订稿里的“#ID”换进主文档时仍带工作项链接；需求包的修订稿改了关系的，报错写明是关系变了；`--executor` 用错时机的报错和说明里，补救命令补上必填的 `--reason`（`ledger.py rollback <ID> --to 决定 --reason '<原因>' --by 研究员`）。
- 修正（交付包重新交）：`reply` 的回执记版本。验收不通过、改好后重新交的，包头“版本”比上一次交的大 1，同一份草稿或另一份都行：新建文档，“交付包”字段换成新链接，上一版的文档留在原处；版本没加 1 的停下，报错写明该写第几版；工作项关闭以后不收。
- 压缩上下文以后先读状态包（一个在用项目的入口 2026-11-16 转来的研究员要求）：每个角色说明（+0、+1、+2、入口、路由、书记员）加一条，压缩以后、接着干活之前，先找出手上工作项所属的研究任务，运行 `python3 -I .claude/solo-lab/bin/ledger.py status <研究任务 ID>` 读状态包；状态包里已定的实验条件和暂停范围和手上任务包冲突时，以状态包和账本为准，并报给上一级；手上没有工作项或找不到所属研究任务就说一句“跳过”，读失败报出原因后继续。压缩以后 hook 注入的内容（SessionStart，来源是压缩）末尾多一段，写出手上工作项所属的研究任务 ID 和这条命令，命令只写一次：研究任务从本地的登记回执查，不连飞书，查不到的写怎么找、找不到就跳过；入口不管手上有没有工作项，这一段都写用 `ledger.py query tasks` 列出没归档的研究任务、逐条读，一条都没有才跳过。PostCompact 把同一段打印出来，并记进压缩日志；派发记录里有读不了的字节时，摘要照记，其余记录照读。入口的角色说明写明研究任务的状态包由入口维护：工作项状态变化、研究员定下新决策、暂停或恢复某类工作时改写，交书记员 `ledger.py status-block <研究任务 ID> --file <文件>` 整段替换。CLAUDE.md“压缩上下文时保留”一节加上手上工作项所属的研究任务 ID。入口的角色说明最长，注入有字数上限，为此收紧了五处，都是和别处重复的话：命名规则改成指向 CLAUDE.md 的“命名”一节；只读命令并成一行；“研究员直接交代”开头讲每条研究任务走到哪一步怎么查的一句，改成指向“研究任务”一段；“你的边界”里各序列管什么的一句删掉，上面“重心”一节末尾有；“研究员直接交代”后半讲留言和登记的两句，改成指向“委托”一段和路由表的 R6。注入里的未了事项按会话写在一起（`#1、#2→<会话名>`）。工作项 ID 按真实空间的 10 位算，入口委托给三个会话 20 条、分属三条研究任务，压缩后角色说明仍整段注入；1.0.5 是从第 19 条起截掉末尾。
- 补做 1.0.5 的核查：空间里有和没有“执行方”“研究员要做的事”两个字段时登记和修订决策，状态叫“待执行”和叫“已决定”的空间的绑定，已有绑定的老项目升级，这两件用现有的离线测试核对过，没有发现问题。第三件，老空间照 `docs/飞书项目模板/搭建手册.md` 补到 2.2.0 以后要做哪一步，按现有代码核对过，`mechanisms.md`、使用说明、`docs/飞书项目模板/README.md` 和 `docs/飞书项目模板/更新记录.md` 四处写成一样：只加两个字段和视图、状态没改名的，任何会话重读一次快照（`space.py snapshot --target . --apply`）；状态“已决定”改名“待执行”了的，研究员的会话重新绑定一次（`setup.py feishu --target <项目目录> --live`，核对后加 `--apply`），它同时重读快照。不重新绑定的话，`query queue` 列不出待执行的决策，确认“决定”以后不打印执行方，签字核对认不出已经决定的决策。
- 升级：请初始化会话重跑 `init --apply`。hook 这一组一起换：`guard.py` 和 `policy.json` 到第 7 版，`inbox.py`、`instances.py`、`feishu_cmd.py` 和 `pool.py` 也改了；有一个本地改过的，这一组都写 `.new`，在 Claude 以外的终端里一起合并再重跑 `init`。只换了 `ledger.py`、没换 `inbox.py` 的话，入口收不到到期提示。`org/decisions.md` 里“插件定下的几处安排”一节还是 1.0.5 原样写的，`init` 原位换成新写法；研究员改过的，新写法写进 `org/decisions.md.new`，请对照合并。`org/phases.md` 里有“怎么推进”的规则文字，原来建好以后 `init` 不再动它，升级后旧说法会留在里面；这一版起，空间绑定以后 `init` 照项目里存的空间快照（`feishu/space.json`）和现在的规则把它整份重新生成，和 `setup.py feishu --apply` 写的一样，预览里标“更新（照空间快照和现在的规则重新生成）”，空间绑定以前照旧不动。改完请研究员退出并重开一次桌面应用：角色说明只在开局时刷新。升级以后不用登记放行，本地决策状态里的旧放行记录不用手工处理。升级前写好、还没登记的决策包草稿要改两处：选项表那一列的表头改成“不可逆的动作”；执行方写了 +1、+0 或书记员的，改写负责这件事的 +2。已经登记、还在待决定的决策不受影响；升级前回滚过、还在待决定的决策，升级后不再走到期默认。做法见 `skills/setup/references/mechanisms.md` 的“升到 1.0.6”。
- Codex 适配不改，停在 0.5.1-codex.4；共用的规则和模板在 Codex 项目里生成的文字跟着改，不说 Claude 项目才有的东西。
- 验证范围：离线回归。hook 不再拦这些命令以后，Claude Code 自己的权限检查在池会话里怎么处理它们，没有在桌面应用里实测；飞书读命令和别的命令写在同一行、hook 不答允许以后，Claude Code 照 `settings.json` 的允许规则怎么处理这一行，也没有实测；压缩以后注入的状态包提示也只过了离线回归。

## 1.0.5

2026-11-16 发布。登记决策时写“执行方”“研究员要做的事”两个字段，决策的状态“已决定”改叫“待执行”，配套的飞书模板换成 2.2.0。

- 登记和修订决策时，`ledger.py` 把决策包包头的“执行方”和“研究员要做的事”按名字写进同名字段：执行方写“研究员”或会话名（写成“算法 +2（Alg-p2-01）”的写 `Alg-p2-01`，和回执的 `executor` 一样，模板的“待定决策”视图靠“执行方 等于 研究员”挑出研究员的决策），研究员要做的事照包头原样写。这两个字段不是约定里的槽位，照“槽位以外的字段按名字读写”的做法找：空间里没有（用 2.1.0 及以前的模板建的），或者快照里还没有，就不写，也不提醒，其余照常写；`--set` 传了同一个字段的以 `--set` 为准。
- 决策的 `decided` 状态，中文名从“已决定”改成“待执行”（`orgspec/terms.zh.json`）。术语表新加 `state_former` 一组，记状态在旧模板里的名字：按名字绑定时先认“待执行”，没有再认“已决定”；已有的绑定照旧先认状态的标识。`space.py check` 和 `setup.py template` 对两种名字的空间都报通过。生成的 `CLAUDE.md`、角色说明、`org/decisions.md` 插件那一节和技能里，这个状态都叫“待执行”，要提老空间的地方写“用 2.1.0 及以前的模板建的空间里叫‘已决定’”。
- 约定文件 `orgspec/contract.json` 的模板换成 2.2.0：模板名“Solo-Lab 科研模版”，链接是新的。2.1.0 的模板和链接原样留给 1.0.4 及以前的插件。
- 用模板建空间时，“实例数据”勾选“视图”，页面上有空间置顶或导航的选项也勾上，“待定决策”视图才会带到新空间。`create-space.md` 和找不到空间时的报错提示都写了这一步。setup 照旧不找视图、不写视图链接，入口照旧用 `ledger.py query queue` 列决策。
- 配套的飞书项目模板是 2.2.0，改了什么见 [docs/飞书项目模板/更新记录.md](docs/飞书项目模板/更新记录.md)。
- 升级：请初始化会话重跑 `init --apply`，不改空间也能用：老空间里这个状态仍叫“已决定”，绑定不用动，两个字段跳过不写。`org/decisions.md` 里“插件定下的几处安排”一节还是 1.0.4 原样写的，`init` 原位换成新写法；研究员改过的，新写法写进 `org/decisions.md.new`，请对照合并。老空间要视图和两个字段的，照 `docs/飞书项目模板/搭建手册.md` 补：只加字段和视图、状态不改名的，补完任何会话重读一次快照，不用重新绑定；把“已决定”改名“待执行”的，补完由研究员的会话重新绑定一次，因为账本按绑定里记的状态名查询。升级前登记、还没归档的决策这两个字段是空的，要补的书记员用 `ledger.py update` 照回执补上。做法见 `skills/setup/references/mechanisms.md` 的“升到 1.0.5”。
- 验证范围：离线回归；`space.py check --space` 只读核对了 2.2.0 的模板空间。

## 1.0.4

2026-11-16 发布。决策待定期间冻结相关的动作；不可逆的事要研究员批准的决策放行；可逆的决策到期按默认动作办；决策可以原位修订。

- 不可逆事项清单：新文件 `orgspec/irreversible.json`，九类：管理员权限、特权应用、系统和账号、权限、Docker 资源、对外发送、受保护路径、花钱、付费运行的条件。每一类写明包括什么、对应哪几条判据、怎么识别、怎么放行，都落到能机械检查的对象上：命令、路径或包的类型，落不到的不进清单；数据一类收窄到任务文件登记的受保护路径。清单以外的事算可逆。初始化把清单生成为 `org/org.md` 里新的“不可逆事项”一节，能用命令或路径认出的几类连同任务文件的受保护路径写进 hook 的 `policy.json`。
- hook 拦不可逆的事：能用命令或路径认出的六类（管理员权限、特权应用、系统和账号、权限、Docker 资源、对外发送），要有一条研究员批准、所选选项里列了它的决策才放行。没有这样的决策，池会话被拒，拒绝理由写怎么写决策包；研究员自己的会话弹窗确认。放行由书记员确认“决定”时写进本地决策状态 `.claude/state/gates.json`，一直有效，直到后来的一条决策收回。`.claude/logs/guard.jsonl` 把碰到的每一类和结果记在 `irreversible`，调用放行了才记放行它的决策 ID（`released_by`），整条调用被拒时不记，也不提示“放行”。放行只是 hook 不拦，命令照常走 Claude Code 自己的权限检查。限定的比法：特权应用按限定里出现的应用名，“特权应用：Docker Desktop”和“特权应用：Docker”是同一个应用，认不出应用名的包检查退回；其余几类放行按整词比，命令名和参数要是命令里的词，主机名只和命令要去的主机比（不认远程路径里的一段），路径（`~/.ssh`、`.env` 这类）按路径比，命令动到的文件都要在它下面，“、”或“或”隔开的对上一个就算；冻结的动作宽一些，限定里的词在命令里出现就冻结。只写中文说明的限定，放行不生效，冻结按整类。花钱、付费运行的条件认不出命令，靠包检查和预算规则。sudo -s、sudo -i、su 起的 root shell 算管理员权限，经标准输入或 -c 交给它的命令照样检查；xargs 从标准输入拿命令时按读不清的命令处理。Docker 资源只认对设置文件本身的写入，删除或挪走上级目录不算。
- 受保护路径不走决策放行：用 rm、mv、cp、rsync、git rm、git mv、find -delete、重定向、tee、sed -i、chmod 这类 shell 命令删除、移动、覆盖任务文件登记的受保护路径或改它们的权限，池会话被拒，研究员自己的会话和质量序列的会话弹窗。路径先做花括号展开再比，带通配符的按可能展开到的路径比，写进受保护目录本身、删除含受保护路径的上级目录都算；`find … -exec rm {}`、`find … | xargs rm` 按删除 find 的起点算。原来 hook 只管文件工具改它们。
- 只由初始化和插件的脚本写的文件（`.claude/` 下的 hook、配置、角色定义、认领表和本地决策状态，`spec/task.json`），用重定向、cp、mv、tee、sed -i、rm 这类 shell 命令覆盖、挪走或删除，任何会话里都拒绝，和用编辑工具改一样：删掉 `gates.json` 会解除所有冻结，写它会伪造放行。
- 待定冻结：决策包新加“冻结的动作”一节，写决策待定期间谁都不做的动作：清单里的类别（可以加限定）、用反引号写的命令前缀（至少两个不是通配符的词），或者一句话。决策队列来的决策从工作项建好起写进本地决策状态，冻结的类别和命令前缀在池会话里被拒、在研究员自己的会话里弹窗，和它重叠的旧放行暂停；所有池会话每轮看到一行冻结提示，写成一句话的只靠这行提示。决策定下、归档或终止以后冻结解除。选项中立的准备照常做。
- 决策包的新内容：包头加“版本”（三种包都加）、“可逆性”和“到期默认动作”；“回复期限”只作参考，写了日期的要是存在的日期；选项表加“要放行的不可逆动作”一列；新栏目“没有列入的选项”“约束的出处”“已发生的偏向性工作”“冻结的动作”。包检查拿二级标题对模板，缺栏目的草稿退回；另核对一致性：任一选项要放行清单里的类别、或者用来签字的，必须写不可逆；不可逆的、执行方是研究员的、要研究员亲手做事的，到期默认动作写“等研究员”；可逆的指向选项表里的一个选项。
- `ledger.py confirm` 确认决策的“决定”加 `--option <选项>`：选项表里有要放行的不可逆动作的必须写，研究员表里一个都没选写 `--option 无`。确认以后按所选选项写放行；后来的决策的选项列了同一类、研究员选的选项没列的，收回旧放行。`--option 无` 不放行，也不收回。决策回滚到待决定，收回它自己的放行，重新冻结，到期从回滚时重新算（回执和本地决策状态记 `reopened_at`），刚定过又退回的决策不会马上被到期默认定掉。
- 到期默认：到期按登记时间算。可逆的决策登记满到期时长（默认 24 小时，写在 `org/decisions.md` 插件那一节，研究员可以改，“补充决定”里写的盖过它）还没定，入口每一轮收到到期提示，请书记员 `ledger.py confirm <ID> --by 到期默认`：决定内容写“到期默认：<选项和做法>（登记后 <时长>内研究员没有决定）”，决定人仍填研究员，加一条评论，不放行任何类别；决策照常进入待执行，执行方照默认选项办，办完请书记员归档。不可逆的、执行方是研究员的、要研究员亲手做事的，脚本拒绝，它们要放行的动作仍被拦；入口收到“继续等，研究员来谈时排在最前”，不推给研究员，不提醒截止；`query queue` 把它们标成“待决定（已到期，继续等研究员）”，排在最前。入口每轮最多看到五行到期提示；开局那一轮，到期提示和冻结提示跟角色说明共用注入的字数预算。
- 冻结的命令前缀从第一个词比起：解释器不分 python 和 python3，中间的选项（带一个值）跳过，路径按命令所在目录换算成项目里的路径再比，`python3 -I ./tools/x.py`、`cd tools && python3 x.py` 都算 `python3 tools/x.py`。
- 新命令 `ledger.py revise <ID> <新草稿> --note '<改了什么>'`，只有书记员能跑：已经登记的需求包、决策包的下一版（版本号比上一版大 1）原位换掉主文档从开头到“状态包”之前的部分，交接记录追加一行“第 N 版（日期）：<改了什么>”，文档链接不变，旧版本留在飞书文档的历史版本里。工作项的紧急程度（需求包是截止时间）、回执和本地决策状态跟着更新，到期仍从第一次登记算；字段值在写文档以前读，空间没有的紧急程度提醒后跳过，和登记一样。修订不推给研究员：入口不把修订的登记回执当成新登记，`query queue` 每行显示版本，研究员来谈时清单里改过版的带上版本号。
- 研究任务单“资源上限”加执行环境、计算资源两行，写“待研究员确认”或定下它的决策 ID；写了具体内容却没有决策 ID 的，登记时打印提示。会定下付费运行条件的选择，即使在试探任务里，也要写成决策包进决策队列。
- `rules.json`：`only_humans` 加放行不可逆的事，`task_rules` 加待定冻结和付费运行的条件，`plugin_decisions` 加研究员 2026-11-16 的裁决和可逆决策的到期时长。
- 文字：CLAUDE.md 的硬规则改成 hook 拦三类事，入口、书记员和各序列 +2 的角色说明，ledger 和 entry 技能，写了修订、`--option`、到期处理和冻结。入口不再说“决策不会过期”。
- 升级：请初始化会话重跑 `init --apply`。`guard.py` 的 `POLICY_VERSION` 升到 6，`policy.json` 跟着换版本，两个要一起换；hook 脚本或 `policy.json` 有一个本地改过的，这一组都写 `.new`，在 Claude 以外的终端里一起合并再重跑 `init`。`org/decisions.md` 里“插件定下的几处安排”一节还是 1.0.3 原样写的，`init` 原位换成新写法；研究员改过的，新写法写进 `org/decisions.md.new`，请对照合并。改完请研究员退出并重开一次桌面应用：角色说明只在开局时刷新，不重开的话，书记员不认识 `revise` 和 `confirm` 的新参数，入口还按“决策不会过期”办。升级时还在待决定的决策没有本地决策状态，hook 不拦它们冻结的动作：由各自的发出方按新模板写第 2 版，写明各选项要放行的类别和冻结的动作，已经做了的偏向某个选项的工作写进“已发生的偏向性工作”，书记员 `revise` 以后才有拦截，到期从工作项建成时算。升级以后还没有任何放行：清单里能用命令认出的几类（比如 `git push`、去集群的 `ssh`、`open -a Docker`）在池会话里先一律被拒，要马上放行的，研究员在入口会话里说一句，照研究员主动发起的决策登记，选项表写明要放行的类别，书记员确认时加 `--option`。升级前写好、还没登记的包草稿，照新模板补全再登记，不然包检查会退回。
- Codex 适配不加这项拦截：Codex 项目生成的 `org/org.md` 照样有“不可逆事项”一节，但写明它的 hook 不按清单拦命令、不按待定决策冻结，只靠规则和包检查；插件那一节里的本地决策状态路径写成 `.agent-org/state/gates.json`。
- 验证范围：离线回归。`revise` 用的 range fetch 和 `block_replace` 只在模拟空间里测过；hook 的拦截和提示没在桌面应用里实测，上线一周后按 guard 日志复核清单。

## 1.0.3

2026-11-16 发布。决策只在两个时刻交给研究员；被其他 agent 会话叫醒的轮次，池会话不再向研究员提问；要研究员亲手做的事也写成决策。

- 决策只在两个时刻推给研究员：一条决策登记进决策队列时，入口在那一轮提一次；研究员在入口会话里主动发起讨论（距他在这个会话的上一条消息 30 分钟以上，或者是第一条）、当时有等他的决策时（待决定的，或者定了、执行方是他、还没归档的），入口把全部清单列一次，不管之前提没提过。原来插队的决策随时推、其余每天汇总一次，这两条都取消；决策改版、临近截止也不推。研究员问起时照实回答。这两个时刻由 hook 在那一轮提示入口。一条决策只在发给入口的第一条【登记回执】那一轮提；书记员后来为它回的登记回执（确认“决定”、归档、重发）不再提。
- 被其他 agent 会话叫醒的轮次，所有池会话面向研究员最多写一行状态：不提问，不标“等研究员回答”，不复述已经登记过的决策。hook 去掉桌面应用收尾工具里的提问（ask、actions、blocked 三项），收尾工具照改写后的输入回复“没有待办，不画提问框”；AskUserQuestion 直接拒绝，原来只是提醒。唯一例外：新登记的插队决策，入口在登记那一轮可以在收尾里问一次。研究员自己的会话不受影响。开出这个会话的会话收到的应用回报仍是改写前的收尾，说它在等研究员，还带着提问；hook 在那一轮提醒开出者不转告研究员。
- hook 把每一轮分成三种：其他 agent 会话叫醒的（其他会话发来的消息、本会话开出的会话结束一轮的回报、开会话时上级写的首轮）、研究员开的、应用生成的（比如后台任务完成的通知，或者只有应用的提醒块）。1.0.2 把以标签开头的输入一律当成应用生成，应用在研究员的话前面插了 `<system-reminder>` 块时，这句话会被认成不是研究员说的。现在先去掉开头的提醒块再判断；研究员在新会话里的开局句前面插了提醒块，也能认领。
- 要研究员亲手做的事（整理数据、挂 API、维护沙箱、开 Docker、调设置这类）也是决策。决策包包头新加两行：“执行方”写这条决策定下以后由谁执行，“研究员”或者执行它的会话名，多半是发出方；“研究员要做的事”写要研究员亲手做的事，没有写“无”。执行方是研究员时“研究员要做的事”不能是“无”，执行方是会话时写“无”。包检查要求决策包有这两行。执行方写的不是“研究员”也不是组织里的会话名（会话名开头的简写要是某个序列的，前面写了序列和职级的要和会话名一致），“研究员要做的事”空着、留着模板里的占位或者写成“没有”“不需要”这类别的说法，两行对不上，都会退回；别的包不受影响。
- 每条决策走三步：待决定、待执行、归档（已执行）。飞书模板里的“已决定”就是待执行，模板不用改。研究员定了，书记员马上确认“决定”这一步，并通知执行方，各会话就知道选了哪个选项。执行方是会话的，书记员把决定内容发给它，它照决定执行完，马上请书记员归档，不在待执行里停留；执行方是研究员的，他在入口会话说做完了，入口带着他的原话请书记员归档，书记员在评论里记下他做了什么。谁来执行只看包头，`ledger.py confirm` 确认决策的“决定”以后打印执行方。被决策卡住的工作项照旧记阻塞，阻塞原因写“等研究员：决策 #<ID>”，决策归档以后清掉。
- 入口主动给研究员的内容只有两类：决策（给链接，执行方和要研究员亲手做的事一并写上）、里程碑（研究任务走完一步、出了结论）。各序列之间的接口问答不转述；收到【需拍板】，请发来的 +2 写成决策包，不直接转问研究员。补位请求不算决策，研究员来谈时跟在决策清单后面列出。
- `ledger.py query queue` 列出等研究员的决策：待决定的，和已决定、执行方是研究员、还没归档的。执行方看回执里的 `executor`；没有这一项的旧回执，`researcher_action` 有值的算研究员。状态一栏写“待决定”或“待执行”，每行带紧急程度、回复期限、执行方、研究员要做的事和主文档链接，入口列清单不用再逐条查。`query blocked` 每行带阻塞原因和主文档链接。
- `route.py audit` 按会话统计三个数：收尾里的提问被去掉几次、AskUserQuestion 被拒几次、插队登记那一轮放行几次。带提问的收尾按这一轮是谁开的分开计数，其他 agent 会话叫醒的轮次里留下了几次提问一眼能看出；有插件抬头、没有桌面应用外壳的消息也单列，多了就可能是应用改了外壳。数据来自 `.claude/logs/guard.jsonl` 新增的 `agent_turn_gate`、`asked`、`turn_origin`，和 `dispatch.jsonl` 消息记录新增的 `wrapped`。
- 书记员登记时，回执多记几项：工作项类型、是否进决策队列、是否插队，决策还记包头的回复期限、“执行方”（`executor`）和“研究员要做的事”（`researcher_action`，写“无”的记 null）。hook 靠前三项认出这一轮登记的是进队列的决策；旧回执没有这几项，一律当作不是。
- `init` 把 `.claude/hooks/` 下的 hook 脚本当成一组更新：其中一个本地改过、新版本写成 `.new` 时，其余几个也写 `.new`，不让新旧脚本混着跑。
- 升级：请初始化会话重跑 `init --apply`。升级前写好、还没登记的决策包草稿，补上“执行方”和“研究员要做的事”两行再登记，不然包检查会退回。`org/decisions.md` 里“插件定下的几处安排”一节由 `init` 原位换成新的写法，研究员的补充决定和文件其余部分一字不动；这一节研究员改过的，文件不动，新写法写进 `org/decisions.md.new`，请对照合并。改完请研究员退出并重开一次桌面应用：开着的会话要到下次开局才换上新的角色说明，不重开的话，入口手里还是“每天交一次决策队列”的旧说法；往已有的项目设置里加 hook 能不能马上生效，也只实测过新建本地设置那一种。重开以后等一个池会话结束一轮，`.claude/logs/guard.jsonl` 里出现工具名以 `__wrap_up` 结尾的记录，就说明新 hook 在跑。
- 验证范围：离线回归；2026-11-15 在桌面应用里用探针 hook 实测了收尾工具的 hook 和会话消息的开头。

## 1.0.2

2026-11-15 发布。初始化不再拿目录名当项目名。

- 研究员没说项目名时，初始化会话先问一句，不再用目录名。会话所在的目录名不一定规范，会话也可能没开在项目目录里。只说了飞书项目空间或知识空间名字的，项目名就用那个名字，两个都说了用项目空间的。项目名也是两个空间和侧栏分区的默认名，这样 `CLAUDE.md`、角色定义、会话标题和飞书空间用的是同一个名字。
- `setup.py announce` 没有 `--name` 也没有任务文件时报错，不再用目录名兜底。
- `CLAUDE.md` 的“账本”“任务包”两行和 `feishu/README.md` 在绑定以后显示空间在飞书里的名字。原来直接打印任务文件里的写法，用 simple_name 指定空间时显示的是 simple_name。
- 已初始化的项目要改名：改任务文件的 `name`，重跑 `init --apply`。飞书里已经登记的研究任务名称不跟着变。
- 验证范围：离线回归。

## 1.0.1

2026-11-15 发布。修复会话池的上下文窗口被压到 20 万，默认模型跟着调整。

- 初始化生成的项目设置不再写 `autoCompactWindow`。1.0.0 写死了 200000，池里的会话开局就占掉近一半，长时间运行的入口会话 12 小时压缩 25 次。现在窗口跟账号和模型的默认值；个别项目要设上限，在项目的 `.claude/settings.local.json` 里写，重开桌面应用后生效。
- 默认模型改成入口（项目管理 +2）用 fable，其余会话都用 opus。原来 +1、+0 用 sonnet，书记员用 haiku。会话的模型不能高于开它的会话，入口要用 fable，做初始化的会话就得选 fable。
- 初始化第 8 步回读每个会话实际用的模型、推理强度和窗口，存成回读文件。`setup.py check` 新增 `--readback`：模型和开池清单不在一档、窗口小于初始化会话的算问题；推理强度不同、没读到的只提醒；最后打印回读表，交接时原样给研究员。
- 升级：请初始化会话重跑 `init --apply`，研究员退出并重开桌面应用，窗口才恢复。已开的会话不会自己换模型，照回读表在应用里逐个切换。任务文件里自己写了 `models` 的项目，按它写的来。
- 验证范围：离线回归。

## 1.0.0

2026-11-14 发布。第一个正式版本，版本号从 0.6.0 直接到 1.0.0。插件改名为 Solo-Lab，功能没有变。

- 插件名和市场名从 `agent-org` 改成 `solo-lab`，技能前缀跟着变成 `solo-lab:`。仓库改名为 Solo-Lab。
- 初始化在项目里生成的路径跟着改：`.claude/solo-lab/`、`solo-lab.task.json`。用 0.6.0 初始化过的项目要重新初始化。
- 规则和清单里飞书项目这套系统的叫法统一成一个（1.2.0 定为“任务账本”）。
- “派活”“交回”改叫“委托”“交付”：消息抬头是【委托 #ID】【交付 #ID】，需求包模板的“交回要求”一节改名“交付要求”，用旧标题写的草稿要改了才过得了检查。0.6.0 的记录照当时的写法保留。
- 加了 MIT 许可证。
- README 重写，另出英文版 `README.en.md`。版本历史移到本文件。
- Codex 适配没有跟着改名：安装名、项目目录 `.agent-org/` 和 AGENTS.md 里的标记沿用旧名，已有的 Codex 项目里就是这些名字。
- 配套的飞书项目模板是 2.1.0。
- 验证范围：离线回归。改名以后没有再做现场测试。

## 0.6.0

2026-11-13 发布。第一个走通完整流程的版本，只支持 Claude 桌面端，当时插件名是 `agent-org`。

- 运行方式只留会话池，每个角色一个桌面会话，CLI 模式取消。
- 五类工作项都走节点流程：研究任务、同序列需求、跨序列需求、决策、反馈。取消送审，任务包减到三种，知识库节点减到 21 个。
- 流程、表单和字段不写在规则里，脚本运行时读飞书空间。脚本按含义处理的槽位写在约定文件里，飞书项目模板单独维护。
- 初始化由研究员的两句话带起来：前置检查、扫码登录、用模板创建项目空间、绑定、分两轮开出 19 个会话、四层检查。
- 验证范围：五轮初始化的现场测试，六个流程各走到归档。
- Codex 暂不支持，已有的 Codex 项目停在 0.5.1-codex.4。

## 早期版本

0.1.0 到 0.5.1 没有走通完整流程，不建议使用。每一版的细节在 git 历史里。

| 版本 | 做了什么 |
| --- | --- |
| 0.5.1-codex.1 到 0.5.1-codex.4 | Codex 桌面端的适配版，记录在 `docs/` 下 Codex 开头的几份文档里 |
| 0.5.1 | 修复项目路径里有方括号时，会话池读不到会话状态和登记回执 |
| 0.5.0 | 加了会话池模式：每个角色一个桌面会话。默认仍是 CLI 模式 |
| 0.4.0 | 初始化把飞书文档算进来：建知识空间和节点 |
| 0.3.0 | 换飞书项目空间有了标准做法 |
| 0.2.0 到 0.2.2 | 飞书空间分成模板空间和项目空间两层，补全搭建手册 |
| 0.1.0 | 初稿：规则、模板、初始化、账本和路由的脚本、测试 |
