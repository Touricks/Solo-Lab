# Solo-Lab

English | [简体中文](README.zh.md)

Solo-Lab is a Claude plugin that draws on the ideas of [Claude Projects](https://code.claude.com/docs/en/claude-projects) and [Agent Skills](https://github.com/addyosmani/agent-skills) to solve the problem of developer fatigue caused by frequent task switching in multi-agent collaboration, improving the developer experience.

Imagine a project with several Claude sessions open at the same time: one is writing the implementation code, one is writing the acceptance tests, and another is setting up the test environment. The user has to switch back and forth between these sessions to check on their progress. When a requirement changes, only the user knows how the pieces from the different layers of development fit together. Once the user can no longer keep up, the work can easily drift from the requirements, and finished work has to be redone. With Solo-Lab, each kind of work has its own session. Both the user and the agents check Feishu (known internationally as Lark) to see how far each task has progressed, what has been decided, and which documents have been written, and they all see the same record.

Watch the promo video:

[![Solo-Lab promo video cover](docs/images/promo-cover.jpg)](https://www.github.com/user-attachments/assets/d6a187f1-a93a-49ff-9a5e-e49183876abf)

## What problems it solves

**The user cannot tell exactly which session is doing what.** In the internet industry, taking a customer request from submission to final delivery usually requires the following steps: clarifying the requirements, writing the PRD, writing the technical design and development plan, writing the application code, maintaining the environment the code depends on, and preparing the test plan, test data, and delivery materials. This work has to be done whether or not a team is involved, and a developer working alone has no less of it. Based on the kind of work an agent needs to focus on, Solo-Lab defines seven groups, called teams, such as RnD, Quality, and Infra. During initialization, the plugin creates nine Claude sessions: seven are called coordinators, one for each team, and the other two are the router, which manages multi-agent collaboration, and the ledger, which manages the assets in Feishu. In a design modeled on Claude Projects, the user only has to assign tasks in one place, the single PMO session, and the plugin moves the tasks along from there. When it hands a task over, the PMO session copies the user's own words and writes its own understanding in a separate section. The session that takes over can see what the user actually said, and the user does not have to repeat it. When the development plan for a task is complete, the RnD, Quality, and Infra teams open separate task sessions for it, each named with the team name plus a short task description (for example, `Quality-google-auth`), so the user can tell from the second half of the names in the sidebar which sessions are working on the same task. After a session's context is compacted, the plugin reminds the session of its role and tells it to read the current state of its task in Feishu before going on. After the computer restarts, the user says "recover" to the PMO session, which finds the unfinished work and has each session pick it up again.

**The user does not know how far a task has progressed.** Each task has a record in Feishu Project, called a work item, and all the work items together make up the task ledger. Tasks move through a fixed workflow set up in Feishu Project, and the design of its steps draws on ideas from the Agent Skills project. If anything required by the current step has not been filled in, the plugin's scripts do not let the task move on to the next step. After a handoff, the new user can open this record and see how the task is progressing and where to pick it up. The user can also edit the documents directly on the Feishu web page. Before an agent writes the next version, the plugin checks for such edits. If it finds any, it stops and lists what each place said before and what it says now, so that the agent merges them before writing. It normally replaces only the paragraphs that changed, so comments on the other paragraphs stay where they are.

## How it works

![Diagram of how work is divided among the sessions](docs/diagrams/architecture.en.svg)

Each team has one session that is always open, called the coordinator. It splits the work, sets the acceptance criteria and accepts the result. What has to be made, such as code or a document, goes to a separate task session, which is opened only when needed; checks and searches go to subagents. The user goes directly to whichever team is responsible:

| Team | Session name | Type of work it handles |
| --- | --- | --- |
| Product | `Product` | What to do: discusses the development requirements and defines the development scope |
| Algorithm | `Alg` | How to do it: writes the technical design and the development plan |
| Engineering | `RnD` | Writes the application code |
| Infrastructure | `Infra` | Maintains the development environment, test environment, and data interfaces |
| Quality | `Quality` | Maintains the test specs and the test data |
| Comms | `Comms` | Writes weekly reports, monthly reports, and client-facing materials |
| Project management | `PMO` | Serves as the developer's point of contact and coordinates progress across the project |

Take adding Google sign-in to a web page as an example:

1. When a new request comes in, Product interviews the user, finds out what the user really wants, and refines the ideas that are still vague.
2. Algorithm draws up the development plan: it defines a build spec for the task, which serves as the technical design, then breaks that design into several subtasks that can each be verified and presents them as a development plan.
3. Engineering writes the application code, Quality writes the acceptance tests according to the build spec, and Infrastructure sets up the development and test environments, all at the same time.
4. Once the test data and the test environment are both ready, Quality starts the review. If, for example, the spec states that the existing password login must not be affected but the review finds that it is broken, the ledger session rolls back the task's progress in Feishu Project so that Engineering can fix the bug.
5. Once the work passes review and the code is released, the task is complete, and its work item is archived along with its documents.

If the user changes the requirements along the way, steps 1 and 2 are repeated, and once Algorithm has updated the task's spec document, the teams that work from that spec are notified. Between these steps, a session comes to the user only when it runs into something it cannot decide on its own or something the user has to do personally.

**The PMO session comes to the user in only four cases.** There is a decision to make, there is something to confirm or do by hand, work the user asked for is done, or something the user was told is wrong and affects their choice. A decision that is still being changed or checked is held back and raised once, when it is final, unless it is urgent. When the user comes back after 30 minutes or more, the PMO session answers them first, then lists everything still undecided, each item with a Feishu link and the urgent ones first. Progress, such as a finished step or a new version of a document, is not reported unasked; the user hears about it when they ask.

**Every message comes with its background.** When the PMO session speaks first, asks for a decision, or mentions a name for the first time, it explains in two or three sentences which task and which matter this is, why it is coming up now, and what the names and numbers stand for. It does not repeat this in a running conversation.

**Things only the user can do go into Feishu Tasks.** Examples are signing in or making a payment. Each one comes with a short background document: what to do, why, what counts as done, and what the agent has already tried and where it got stuck. The user can tick it off in Feishu or just say so in the chat.

Academic research questions have a separate task workflow, called the "formal experiment," whose core requirement is to form a hypothesis first and then test it. Unlike the general workflow, the formal experiment workflow requires the user to start preparing the test specs and test data once the PRD is complete; before the technical design is written, the user must sign off on the experiment's success criteria, evaluation set, evaluation protocol, and total budget, which freezes them. After the sign-off, the plugin does not allow any of these to be replaced unless the user signs off again.

**Lessons carry over to later tasks.** When the facts prove an expectation wrong, the responsible session writes a lesson: what was expected, what the evidence shows, and what to ask first next time. Once the user approves it, the lesson goes into a library in Feishu, and sessions check that library before they write a requirements document or an experiment plan.

## What it learned from Claude Projects

**Open a separate session only when there is a specific task.** In Claude Projects, a thread is opened only when there is a task. A thread is a session opened just for that task, and the user can click into it and correct its course at any time. Solo-Lab's task sessions are likewise opened only when there is a specific task, and the user can click into them and correct their course in the same way. When a session finishes a task, it takes a new name and moves on to the team's next task. Each team can open at most five separate task sessions, a cap that takes into account both the user's limited attention and the plugin's performance.

**Design around coordinator sessions.** Claude Projects has only one coordinator, which is responsible for handing out the work of the whole project. In Solo-Lab, every team has its own coordinator, and a user with a question can go through the entry session or straight to the coordinator responsible for it. While the user is talking with a coordinator, that coordinator is marked as in use, and tasks from other sessions wait in its inbox. When the user says "we are done," it turns to those tasks.

## What it learned from Agent Skills

Agent Skills is a set of working methods for coding agents, written by Anthropic engineer Addy Osmani. Solo-Lab's general workflow follows the same order: interview, refine the idea, write the spec, plan, build, review, ship. It also incorporates the following design ideas:

- Before the interview ends, the agent has to sum up what the user wants, and the interview is finished only when the user explicitly agrees.
- A one-pager states clearly which direction was chosen, what will not be done, and why.
- Planning and building start only after the spec has been written and the user has approved it.
- The plan is split into small tasks, each with acceptance criteria and a way to check it.
- The review lists required changes and suggested changes separately.

Solo-Lab records who is responsible for each step and what was delivered, so the work can continue even after the context is compacted or a different session takes over. Agent Skills is not installed with the plugin, but it goes into more detail on testing, security, and performance, and it provides guidance on specific technical areas, such as managing CI/CD automation, so the two can be used together.

## Compared with Claude Projects

### Where Solo-Lab is stronger

| | Claude Projects | Solo-Lab |
| --- | --- | --- |
| How far a task has progressed | Threads are grouped by status, such as "Working," "Waiting on you," and "Ready for review"; when the user asks, Claude reports on the status of each thread | Every task shows which step it has reached and what is still missing at that step |
| What the user has approved | Approved in the thread or on the PR, and the record stays there too | Stored on the task along with the version at the time of approval; if an approved part is changed, the task cannot move forward |
| What was decided before | Kept in project memory, which every new cloud thread reads when it starts | Each registered decision has its own record, with a status and a link to the document |
| Checking the finished work | Threads can be told how to check their own work; if a check on a PR fails, the thread keeps making changes, and it also responds to review comments | Reviewed against the spec by a session from another team; skipping this step requires a written reason |

### Where Claude Projects is stronger

| | Claude Projects | Solo-Lab |
| --- | --- | --- |
| Starting a task | Claude opens threads on its own and can also start work on a schedule | An idle task session gets the work without a click. A new one opens at once when the user asks for the work in that coordinator's window; otherwise it takes a click on a start card. When the user is away, or leaves the card alone and writes in no window for 30 minutes, a background subagent does the work |
| Getting started | Included with paid Claude plans and still being rolled out; writing code requires a repository on github.com with the Claude GitHub App installed | Requires a Feishu account and access to Feishu Project |
| Other project management tools | Threads can use the connectors on the user's claude.ai account, such as Jira | Sessions can use these connectors too, but tasks and documents must be kept in Feishu |

## Install

### 1. Prepare the software

Solo-Lab runs on macOS.

| Software | Tested version | Purpose |
| --- | --- | --- |
| Claude Desktop | 19.39161.1 | Runs the sessions |
| Claude CLI | 2.1.257 | Installs the plugin |
| [lark-cli](https://github.com/larksuite/cli) | 1.0.98 | Reads and writes the Feishu wiki |
| [meegle-cli](https://github.com/larksuite/meegle-cli) | 1.0.27 | Reads and writes Feishu Project |
| Python | 3.12.13 | Runs the plugin |

### 2. Install the plugin

```bash
claude plugin marketplace add https://github.com/Touricks/Solo-Lab.git
claude plugin install solo-lab@solo-lab
```

### 3. Start initialization

In Claude Desktop, choose an empty directory and open a new session, with the permission mode set to auto and the model set to Opus or Fable. This session is called the initialization session, and it opens all the other sessions. Then send the following sentence, preferably including the project name:

```text
Use Solo-Lab to initialize this project, with project name "My-Project"
```

### 4. Sign in and trust the directory

Because the plugin needs to install hooks in the working directory, Claude's auto mode requires the user to verify that the hooks are trusted. When this kind of request appears, click Trust workspace.

Install it and try it on a real task. If it proves useful, please star the repository.
