---
name: setup
description: Initialise a project directory as an agent organisation in the Claude desktop app. The user says one sentence, and the session that initialises does the rest: precheck, login by QR code, project files, a Feishu project space from the template, the binding, the trust of the directory, the session pool (one desktop session per role), the scribe's knowledge base nodes, .env, and a check in four layers. Use it when the user says, in any language, “initialise the organisation”, “initialise this directory with solo-lab”, “check whether the deployment has drifted”, “connect the Feishu space”, “bind the space”, “change the space”, “open the session pool”, “open the pool”, “only open the session pool”, “go on opening the pool”, “sign in again” or “the login has expired”. Claude desktop app only. It does not build or change the Feishu template, configure views, or delete anything in Feishu.
---

# Initialise the agent organisation

The plugin is installed once, and each project is initialised once. The researcher does one thing: open a session in the project directory and say one sentence, “initialise this directory with solo-lab”. This session does all the rest. When auto mode holds back some sessions of the pool, it names them and opens them once the researcher has asked for it here. It is called the initialisation session, and afterwards it stays as the researcher's own session, for logging in again, checks and upgrades.

There are three cases on the way where the researcher has to do something by hand: scan a code once when a command-line login has expired; trust this directory once before the pool opens; click when the app shows a confirmation.

| Step | What to do | Writes Feishu |
| --- | --- | --- |
| 1 | Send the researcher the list of what will be made, start the clock, precheck | No |
| 2 | Login: only when a command-line login has expired | No |
| 3 | Write the task file, generate the project files | No |
| 4 | Find the project space, and make one from the template when there is none | Makes the project space |
| 5 | Bind the project space, find or make the knowledge space | Makes the knowledge space |
| Before the pool | Wait for the researcher to trust this directory, 3 minutes at most | No |
| 6 | Open the pool (writes nothing in Feishu); when all are open the scribe makes the knowledge base nodes | Makes the nodes |
| 7 | Write `.env` | No |
| 8 | Check the four layers | Only reads |
| 9 | Stop the clock, closing walkthrough | No |

## Before you begin

### The plugin directory and the two kinds of scripts

The root of the plugin is two levels above the directory of this skill. First resolve it to an absolute path. In the commands below `$PLUGIN` is this path, and `<project directory>` is the absolute path of the project directory. Put both paths in double quotes when you write them into a command: they often have spaces and square brackets in them.

- The scripts of the plugin itself: `python3.12 -I "$PLUGIN/scripts/<script>" <subcommand>`, where the script is `setup.py`, `check.py`, `space.py`, or `pool.py` for opening the pool. Give the project directory with `--target`; they can be run anywhere.
- The copies in the project: `python3.12 -I .claude/solo-lab/bin/<script>`. They are there only after step 3 generated them. Run them in the project directory exactly in this form, without an environment variable in front and without a pipe behind.

### Where this works

Only the Claude desktop app is supported. This session needs the tool that opens sessions, `start_session`, and the tool that sends messages to other sessions.

- When it has neither, as `claude` in a terminal: stop. Tell the user that this version supports only the Claude desktop app, and ask them to open a new session in the desktop app with the project directory selected and say the sentence again. Do not go another way instead.
- When the tools are there but no session of step 6 opens: take the fallback of step 6.

### The project directory

The project directory is the directory this session is in.

- The home directory and the root directory are not initialised, and neither is a directory that has the organisation of another platform already (`.agent-org/manifest.json`). In both cases `init` stops with an error.
- When the user names another directory: change to it with `change_directory`, end this turn, and ask the user to answer “go on”. The working directory changes only when this turn ends, and the steps that follow have to run in the project directory.

### Default values

Take what the user said in their sentence, and the default for what they did not say; do not stop to ask. The project name is the one exception: without one, ask first.

| Item | Default |
| --- | --- |
| Project name (`name` in the task file) | The name the user gave. When they gave a project name, use it. When they gave none but named the Feishu project space or the knowledge space, use that name, and when they named both, that of the project space. When they gave neither, or only identifiers such as simple_name or project_key, first ask the researcher what this project is called, and do not take the name of the directory instead: the directory the session is in need not have a proper name, and the session may not have been opened in the project directory. This name is also the default name of both spaces and of the sidebar section |
| Description (`description`) | The user's own words; when they said nothing write "To be filled in at the project interview", and mention it at the closing walkthrough |
| Feishu project space (`feishu.meegle_space`) | When the user named a space that exists (by name, simple_name or project_key), write what they said; otherwise it is the project name. It is looked up by the exact name: when there is none, it is made from the template; when there is one, it is used; when there are two or more, stop and list them |
| Knowledge space (`feishu.wiki_space`) | The project name. Judge only after all pages were read: when there is none, make it; when there is one, use it; when there are two or more, stop and list them. When the knowledge space to use has the same name as another, or you want to change to a new one of the same name, add `feishu.wiki_space_id` to the task file with its space_id: when that is there, it is bound by that and not looked up by name |
| Template (`feishu.template_url`) | Leave it out; the link of the reference template in the contract `orgspec/contract.json` is used |
| Session pool | 9 sessions: one coordinator for each of the seven teams, the router and the scribe. No task session is opened with the pool: a coordinator opens one for the task that needs it |
| Models (`models`) | All sessions have opus, the entry (PMO-coordinator) too. This session has to have opus or a higher model: it opens the whole pool, and a session cannot have a higher model than the one that opened it. One that is given a higher model gets the model of this session, and the tool that opens sessions reports no error. The read-back of step 8 reports it as a model that does not match, and it goes into the closing walkthrough. To give one role another model, write the role as a key in `models`, `pmo-coordinator` for the entry |
| Context window | The plugin does not set it; it goes by the default of the account and the model (now 1000000 tokens). For a project that needs a limit, the researcher writes `autoCompactWindow` into `.claude/settings.local.json` of the project in a terminal: the check does not report it as drift, and running `init --apply` again does not write over it. This setting is read only when a session process starts, so after writing it, quit the desktop app and open it again |
| Permission mode | The whole pool has the same as this session: leave the permission mode out when you open sessions. In auto mode the sessions open without a click. Auto mode may hold some back; those open in a second step in this session, as the list of `announce` told the researcher, see step 6. In bypass mode the app has them click once for each session it opens |
| Session titles and sidebar section | The title is `[<name of the Feishu project space>] <session name>`. All sessions go into the section of the same name and are not pinned. In the section they stand beside each other. A task session that is opened later on a refill sits under the coordinator of its team. A title has to be within 60 characters: when the name of the space is too long or has square brackets, give a short name with `pool.label` in the task file |
| Paths that can be written and paths that are read-only (`editable_paths`, `protected_paths`) | Empty; mention it at the closing walkthrough |

### Permission: show the list once, wait for no answer

The opening sentence is the permission. What will be made is worked out by the script and printed once (`setup.py announce` in step 1): the names of both spaces, the number of knowledge base nodes, the number of sessions and the name of the section, the files in the project directory, and what the researcher has to do on the way. This session passes the list on in the researcher's language, with no item left out and none added, and with the names and the button names as they are. It is the first message the user sees. Once it is sent, go on without waiting for an answer. Only when the project name cannot be told, ask for it first, see step 1. This session does not write the list itself: the names and the numbers change with the task file and the teams that are in use.

For any action other than making something new, stop and ask: deleting, writing over, changing something that exists, changing sharing permissions. In these cases stop too, and give the user what the script said:

- There are two or more Feishu project spaces or knowledge spaces of the same name.
- There is a project space of the same name already, and it did not pass the contract check.
- `init --apply` reports that the directory had a file of the same name before, and the new version was written as `.new`.
- The page shows a prompt to upgrade, a paywall, a request for permissions, or a dialog you have not seen before.

### Once the hooks are in force

`init --apply` in step 3 writes the hooks into `.claude/settings.json` of the project. When they begin to take effect in this session was not measured. Once they do, two things matter:

- The project's own scripts run as this skill writes them. Who may write is asked by the scripts themselves: `workitem.py --apply` takes the scribe, `docs.py --apply` a session that holds a claim. Both take the researcher's own session too, which this one is, after the hook has asked the researcher. This session runs neither.
- The scripts in the plugin's directory (`setup.py`, `check.py`, `space.py`, `onboarding.py`, `pool.py open`): the hook does not stop this session from running them, in bypass mode or after an update of the plugin either. It refuses the commands that initialise to a session that holds a role.

### The clock

`onboarding.py` keeps time by stage. Before step 3 the project does not have it yet: use the one in the plugin directory, with `--target`:

```bash
python3.12 -I "$PLUGIN/scripts/onboarding.py" start <stage> --target <project directory>
```

```bash
python3.12 -I "$PLUGIN/scripts/onboarding.py" end <stage> --target <project directory>
```

After step 3 use the copy in the project, and run it in the project directory:

```bash
python3.12 -I .claude/solo-lab/bin/onboarding.py start <stage>
```

```bash
python3.12 -I .claude/solo-lab/bin/onboarding.py end <stage>
```

| Stage | Kind | What it covers | Who times it |
| --- | --- | --- | --- |
| `precheck` | This computer | `check.py precheck` of step 1 | This session |
| `login` | Waiting for a person | Step 2, from showing the QR code to reading back that the login is there | This session |
| `resume` | Waiting for a person | In step 6, from naming the sessions that auto mode held back until the researcher says to open them | This session |
| `init` | This computer | `init --apply` of step 3 and step 5 | This session |
| `project_space` | Feishu | Step 4, from the first look for the space until the preview can read it, with making the space in it | This session |
| `binding` | Feishu | `feishu --live --apply` of step 5 | This session |
| `sessions` | Claude platform | Opening and pre-registering sessions in step 6 | This session |
| `claims` | Claude platform | Waiting for claims and checking them in step 6 | This session |
| `detach` | Claude platform | Moving sessions to the top level in step 6 | This session |
| `section` | Claude platform | Making the section, filing in it and changing titles in step 6 | This session |
| `prompts` | Claude platform | Waiting for the researcher to trust the directory before the pool opens, and clicks on confirmations in the app | This session |
| `nodes` | Feishu | Making the knowledge base nodes | The scribe |
| `env` | This computer | Step 7 | This session |
| `readback` | Feishu | `check --live` of step 8 | This session |

- Use only the names in this table. The script has one more, `wiki_space` (finding and making the knowledge space): that is in the same command as the binding and cannot be told apart, so its time goes into `binding` and it is not timed by itself.
- The same stage can be timed more than once. While the last one has no `end`, it cannot `start` again; different stages can overlap.
- Only the stages of the kind “Feishu” count towards the target of 300 seconds. It is only a target, and does not change the result of step 8.
- An error of a timing command does not stop the initialisation: pass over it and go on.

## Step 1: send the researcher the list, start the clock, precheck

```bash
python3.12 -I "$PLUGIN/scripts/setup.py" announce --target <project directory> --name <project name>
```

This is the first command that this session runs. Run it by itself, not chained with other commands. It reads only local files. The first line of the output is for this session; below it is the list of what will be made.

**Once it has run, first send one message with this list. The list is printed in English: pass it on in the researcher's language, every line of it, and add nothing; copy the names of the spaces, the name of the section, the paths and the button names (“Trust this workspace?”, “Trust workspace”, “Cancel”) as they are, without translating them. This should be the first message the researcher sees.** Do not wait for an answer once it is sent, go on to run the commands below.

- When “Default values” gives no project name (the user said neither a project name nor the name of a space): do not run this command yet. Ask the researcher, in their language, what this project is called, and say that the name is also used for the Feishu project space, for the knowledge space and as the prefix of the session titles; then end this turn. Once they have answered go on from here, and the list is still the first one they see. Without `--name` and without `--task` the script reports "There is no project name yet: …" and does not use the name of the directory.
- When the user's sentence has other settings too (the name of a space, the size of the session pool, the prefix of the titles, models): first write the task file as in step 3, and put `--task <task file>` in place of `--name <project name>`. When only some of the teams are to be used, add `--sequences` as well, the same as for `init` in step 3.
- When the directory was initialised before: the script goes by the task file it has, and prints one more line at the end, "This directory was initialised before: the names and the number of sessions come from its …."
- "Do not initialise in the home directory or the root directory: …" or "The target directory already has the organisation of another platform. …": deal with it as “The project directory” says, and do not go on.
- "The prefix of the session titles is the name of the Feishu project space, …": the name is longer than 40 characters or has square brackets. Write the task file as in step 3, with a short prefix without square brackets in `pool.label`, and use `--task`.

```bash
python3.12 -I "$PLUGIN/scripts/onboarding.py" begin --target <project directory>
```

Running it again does not reset the start. When the last initialisation has ended already, this one is recorded as "repair", apart from the "first".

```bash
python3.12 -I "$PLUGIN/scripts/check.py" precheck
```

Timing: `precheck`. For each item it prints "passed", "reminder", "failed" or "skipped", and the last line is "Precheck: nothing failed." or "Precheck: … failed.".

- "lark-cli user identity" or "meegle login" failed: do step 2.
- A version that is too low, diagnostic reporting and the like, where something has to be upgraded or a setting changed: give the researcher the command to run in person, and do not run it for them.
- "Feishu project permission" is a reminder and says "this account sees no space yet; the initialisation makes one from the template": go on, step 4 makes the project space from the template.
- For what the other items mean and what to do about them see `references/precheck.md`.

## Step 2: login

Skip this step when all logins passed the precheck.

```bash
python3.12 -I "$PLUGIN/scripts/setup.py" login
```

It starts a device-code login for the command line whose login has expired, and one for each when both have. For each command line it prints three lines: "…: ask the researcher to scan the QR code or open the link and authorise it; …", the path of the QR code image, "QR code image: …", and the link, "Link: …". Give the image and the link to the researcher and start timing `login`. The device code is not printed, and this session does not touch passwords, verification codes and tokens.

When the researcher says that they have scanned it, or after a while, read the state of the login back:

```bash
python3.12 -I "$PLUGIN/scripts/setup.py" login --wait
```

| Output | What to do |
| --- | --- |
| "…: logged in." | End the timing of `login` and go on |
| "…: not authorised yet; …" | Remind the researcher to scan the code, then run `login --wait` once more |
| "…: the authorisation timed out, …" | Start again from `setup.py login` |
| "The device-code login of … could not be started …" | Ask the researcher to log in to this command line in their own terminal, and after that run the precheck of step 1 again |

- `--wait` waits 300 seconds at most. When the timeout of the command you run it in is shorter, add `--timeout <seconds>`, and run it once more when the login did not come.
- Do not run `lark-cli auth login` or `meegle auth login` directly: `setup.py login` is the only way to log in. Once the project is initialised, the permissions of the project and the hook refuse them when they are run directly.
- When a session with a role reports “the login has expired” later, come back to this session for this step too. The hook refuses `setup.py login` to a session with a role.

## Step 3: write the task file, generate the project files

Load `start_session` with ToolSearch before anything else in this step. It is called right after `init --apply`, and the researcher waits for it.

The task file has only the few things that the scripts and the hooks need, and nothing of the research. Write it by “Default values” into the temporary directory of this session (such as `$TMPDIR/solo-lab-task-<project name>.json`), not into the project directory: the project keeps only the one that `init` generates, `.solo-lab/task.json`. Below, the path of this file is written as `<task file>`:

```json
{
  "name": "<project name>",
  "description": "<one sentence that describes it>",
  "feishu": {
    "meegle_space": "<name of the Feishu project space>",
    "wiki_space": "<name of the knowledge space>"
  }
}
```

- Required are only `name`, `description` and `feishu.meegle_space`.
- `name` goes by “Default values”: when the user gave only the name of a space, it is that. In `feishu.meegle_space` write the words with which the user named the space; it can be the name, the simple_name or the project_key. `CLAUDE.md` and `.solo-lab/feishu/README.md` show the name the space has in Feishu once it is bound.
- Without `feishu.wiki_space` the project name is used.
- Add other items only when the user gave other settings: `editable_paths`, `protected_paths`, `models`, `pool` (`max_sessions`, `label`), `feishu.template_url`. For the format see `$PLUGIN/scaffold/task.example.json`.
- When the directory was initialised before (it has `.solo-lab/task.json`; this covers upgrades and running again): when no setting is to change, do not write the task file again, and run the second command below, without `--task`. When one is, copy `.solo-lab/task.json` to a place outside the project directory, change it there, and run the first command with the changed file in `--task`.

```bash
python3.12 -I "$PLUGIN/scripts/setup.py" init --target <project directory> --task <task file> --apply
```

When the directory was initialised before:

```bash
python3.12 -I "$PLUGIN/scripts/setup.py" init --target <project directory> --apply
```

Without `--task` the script reads `.solo-lab/task.json`, which is what the last `init` wrote into the project and what is in force now, and the teams in use are those of the last time too; the output begins with a line "Task file: without --task, …". To change settings, copy `.solo-lab/task.json` to a place outside the project directory, change it there, and pass it in with `--task`. A project of 1.1.7 or before also has a `solo-lab.task.json` in its root directory, written at the initialisation. Do not run it again with that one: it did not follow the changes of settings since, and generating by it takes away the writable and read-only paths that were added later.

Timing: `init`. Look at two places:

- The line "Written in … places.". Run again with the same input, the number in it is 0. When a next step in English follows it, go by “Open the trust session right away”.
- The line "In all: …". When it has "changed here, the new version goes to .new" or "content differs, .new already there", the directory had files of the same name before, and the script did not write over them. List these files for the user, stop, and ask them to compare and merge. Before `CLAUDE.md` and `.claude/settings.json` are merged do not open the pool: the sessions cannot read the rules of the organisation, and the hooks are not installed either.

"Reminder: the task file has no editable_paths, …" and "Reminder: the task file has no protected_paths, …" in the output go into the closing walkthrough. "Reminder: this project is not bound to a Feishu space yet. …" is for the next two steps.

### Open the trust session right away

The app starts no session in this directory until the researcher trusts it. While that is awaited, `init --apply` ends with what to do next.

- **It says to merge first.** The settings went into `.claude/settings.json.new`, so the hooks are not in force. Stop and ask the researcher to merge the file, then run `init --apply` again. Open no session.
- **It gives a `start_session` call.** Do these two things, with no other call before or between them. End the `init` timing afterwards.
  1. Call `start_session` with the parameters in the output. If you have already opened that session, use it and open no other. Take only the session ID from the answer: the tool says that the session started even though it could not. In bypass mode the app asks the researcher before it opens any session, this one too: say in one line that they have to click Allow once in this session, and make the call in the same reply. Do not wait for an answer in between.
  2. Run the command in the output with that ID:

     ```bash
     python3.12 -I "$PLUGIN/scripts/pool.py" trust --target <project directory> --session <session ID>
     ```

     It prints what the researcher has to do. Pass it on in their language, and keep the link and the button names as they are. Its 0 says that the steps are printed, not that the directory is trusted. Then go on with step 4. Do not wait for the click here: the wait comes before step 6.

This is the only session opened before the trust. It takes no role and is not recorded with the sessions that failed to start.

A turn that another session's message or report started cannot open sessions. Ask the researcher to say “go on” here, and open the session in that turn.

Step 5 runs `init --apply` again. It prints the same lines if the trust is still awaited. The researcher already has the steps, so go on.

### Do not stop after writing

Do not stop once it is written, go on with step 4; stop only when there is a `.new` to merge as said above. Making the space and binding it in steps 4 and 5 do not need the researcher's trust in this directory. Whether the trust was saved is checked once more before the pool opens, see “Before the pool: ask the researcher to trust this directory”.

Once the hooks are written, any sentence that the researcher sends in this session may bring up the trust dialog: the app keeps the result of its trust check for 5 minutes, and one cannot see when it runs out. From here until the pool opens, whenever you stop for an answer of the researcher (to merge a `.new`, to pick one of several spaces or task lists of the same name in steps 4 and 5, to scan a code or say that they have made the space themselves when it is made from the template, to ask about a dialog you have not seen before), add this to your answer, in their language and with the button names as they are:

> Reminder: when you answer in this session, “Trust this workspace?” may come up. Click “Trust workspace”; “Cancel” is the one selected by default, and when you click it, your message is not sent and you have to send it again.

When they click “Trust workspace” then, the trust is saved, and you do not stop for the trust again before the pool.

To use only some of the teams, give `--sequences`; PMO and Quality have to be in use. To add or take away teams in a directory that was initialised before, write all that are to be in use into `--sequences` when you run `init` again; without it, it goes by the last time. The two role files that a team leaves behind when it is taken away are named by `check` and deleted by the researcher. For which files are generated and what each is for, see `references/mechanisms.md`.

| Error | What to do |
| --- | --- |
| "Do not initialise in the home directory or the root directory: take a directory that holds only this project" | Ask the user to name a project directory |
| "The target directory already has the organisation of another platform. …" | Stop, and ask the user for a directory of its own |
| "The task file has keys nobody knows: …; the ones it can have are …" | Change the task file to the fields it lists |
| "In the task file, mode can only be pool …" | Delete the line `mode` in the task file |

## Step 4: find the project space, make one from the template when there is none

First a preview. It reads the space named in `.solo-lab/task.json`, only reads Feishu, and writes no files:

```bash
python3.12 -I "$PLUGIN/scripts/space.py" feishu --target <project directory> --live
```

Timing: `project_space`, until the preview can read the space. When the contract check finds problems, or when not one type in the space fits, the exit code of this command is 1, for a preview as for a write.

| Output | What it means | What to do |
| --- | --- | --- |
| "There is no Feishu project space called “…”, and nothing was bound. Make one from the template: …" | The space does not exist. The script records this name in `.solo-lab/feishu/ids.json`, and when step 5 binds a space of this name, it is recorded as made by the initialisation | Make it from the template by `references/create-space.md`, then run this command again |
| "“…” finds … Feishu project spaces, and it has to be exactly one. Candidates: …" | More than one space has this name | Stop and list the candidates for the user. Once they have picked one, copy `.solo-lab/task.json` to a place outside the project directory, change `feishu.meegle_space` to the simple_name or project_key they picked, run `init --task <changed file> --apply`, then run this command again |
| "Contract check (contract_version …): …" "passed" (the version is 5) | The space fits the contract | Do step 5 |
| "Contract check (contract_version …): …" "… problems, see “Problems to solve” in .solo-lab/feishu/binding.md", followed by "No type in the space “…” fits the contract of the plugin. The project space has to be made from the template: …. Then copy .solo-lab/task.json to a place outside the project directory," | The space of this name was not made from the template | Stop and ask the user: another name for the space, or do the types in this space only have other names |
| Only "… problems, see “Problems to solve” in .solo-lab/feishu/binding.md", without the sentence after it | The space was recognised, and some slots do not match | Stop. For those that only have another name, propose what they match with the skill `solo-lab:space-bind`; for those that the space really does not have, give the table of problems to the user to pass on to the template maintainer |

At its end the preview prints the whole of `.solo-lab/feishu/binding.md`. A new space has no work items, and the section “Reminders” has some lines "… has no work item yet, so its steps cannot be read; read the space again once the first one is registered". This is as it should be: the space is read again once the first project task is registered, see “After the initialisation”.

The preview also looks for the knowledge space. When it prints "Reminder: … knowledge spaces are called “…” (space_id: …), and none was chosen; copy .solo-lab/task.json to a place outside the project directory,", stop and list these space_ids for the user.

## Step 5: bind

```bash
python3.12 -I "$PLUGIN/scripts/space.py" feishu --target <project directory> --live --apply
```

Timing: `binding`. It reads how the space is built, binds the slots of the contract to this space, and writes `.solo-lab/feishu/ids.json` (the binding), `.solo-lab/feishu/space.json` and `.solo-lab/feishu/space.md` (how the space is built), `.solo-lab/feishu/binding.md` and `.solo-lab/org/phases.md`. When there is no knowledge space of this name, it is made now, and it prints "Knowledge space: there was none called “…”, and it is made.". It also looks for the Feishu task list of the project by the name “<name of the space>: waiting for the researcher” and makes it when there is none; it writes the identifier of the list into `.solo-lab/feishu/ids.json` and prints "Feishu task list: there was none called “…”, and it is made. …". Researcher to-dos, and the decisions and quick decisions that wait for the researcher, become Feishu tasks in this list, assigned to the researcher.

- It is bound only when the last line is "Written: …." and above it stands "Contract check (contract_version …): …" "passed" (the version is 5).
- "Reminder: the new knowledge space came back without a space_id. Look on the web page whether “…” is there, then run this command again: one that is there is found and used.": first look on the web page whether it was made, then run this command again; one that was made is found and used.
- "Reminder: … could not be read back: …" about the knowledge space: most likely the login of lark-cli has expired; do step 2 and run it again.
- "Reminder: lark-cli whoami has no open_id of a user identity; no Feishu task can be made for a researcher to-do or for what waits for the researcher": this does not affect the initialisation; put it into the closing walkthrough.
- "Reminder: … could not be read back: …" about the Feishu task list or the new Feishu task list: most likely the login lacks the permissions to read and write Feishu tasks. Look at the line "Feishu tasks permission" of the precheck in step 1. When they are missing, ask the researcher to run `lark-cli auth login --domain task` in a terminal in person, and run this command again after that. A task list that was not made does not affect the steps that follow: researcher to-dos stay local at first; put it into the closing walkthrough.
- "Reminder: the new Feishu task list came back without a guid. Look in Feishu Tasks whether “…” is there, then run this command again: one that is there is found and used.": first look in Feishu Tasks whether this list was made, then run this command again; one that was made is found and used.
- "Reminder: … Feishu task lists are called “…”, and none was chosen; write the guid of the one to use into lark.todo_tasklist.guid of .solo-lab/feishu/ids.json, then run this again": stop and list them for the researcher. Once they have picked one, write the guid of that list into `lark.todo_tasklist.guid` of `.solo-lab/feishu/ids.json` and run it again.

Once the binding is written, run `init --apply` again, so that `CLAUDE.md` and the opening list have the identifiers and the name of the space (timing: `init`). The directory is initialised by now, so leave out `--task`:

```bash
python3.12 -I "$PLUGIN/scripts/setup.py" init --target <project directory> --apply
```

Then check once:

```bash
python3.12 -I "$PLUGIN/scripts/check.py" check --target <project directory>
```

Now the layer "Local setup" should be "ready", and the layer "Feishu" should have nothing left but "… knowledge base nodes are still missing …", with all 7 missing.

- The layer "Feishu" reports "The Feishu project space is not bound yet: …": the binding was not written; go back to the beginning of this step.
- It reports "There is no knowledge space yet: …": the knowledge space was neither found nor made. Look at the lines "Reminder: …" of the command before, deal with them, and run it again.
- It is as it should be that the layers "Sessions" and "Scribe's writes" have problems now: they are ready only once step 6 is done.

For the three layers of the space, how the binding is matched, and changing to another space, see `references/feishu-space.md`.

## Before the pool: ask the researcher to trust this directory

No session of the pool opens before the trust is saved. The researcher has had the steps since “Open the trust session right away”. Wait for the click in this turn:

1. Run this with a Bash timeout of 240000 ms. Timing: `prompts`, from before the command until it returns 0.

   ```bash
   python3.12 -I "$PLUGIN/scripts/pool.py" trust --target <project directory> --wait 180
   ```

   It looks every 2 seconds and returns as soon as the trust is saved.
2. Go by what it returns:

   | Returns | Meaning | Do |
   | --- | --- | --- |
   | 0 | The trust is saved, or none is awaited | Go on with step 6 in this turn |
   | 1 | Not saved yet | Pass on the paragraph it prints and end your turn. When the researcher says “go on”, run the command again |
   | 2 | `.claude/settings.json` is missing, or `.new` is not merged into it | Do what it prints, then run the command again |

- Leave out `--wait` when nobody has asked the researcher yet: a session of the pool failed with `trust_required`, or the project was moved. The command then looks once, and the paragraph it prints with a 1 asks them.
- After a 1, the report of the trust session can wake you before the researcher comes back. You cannot open sessions in that turn. End it, and wait for “go on”.
- Only the researcher's click counts. “I trusted it” does not replace it. Do not change a settings or trust file for them.

## Step 6: open the pool

### The opening list

```bash
python3.12 -I "$PLUGIN/scripts/pool.py" open --target <project directory>
```

It only reads. The first line is "Opening list: … (… sessions in all, total limit …). The prefix of the session titles, and the name of the sidebar section: …"; for the default pool that is 9 sessions and a limit of 30. Below are the rules for opening, then every session with name, title, model, prompt, background and expect.

This session opens all of them itself. In its first turn each one only claims its role: no session of the pool opens another. In the sidebar they stand beside each other.

Opening the pool does not touch Feishu: at its start each session only claims its role, the scribe too. When the whole pool is open, the scribe's writes at initialisation are done by themselves, see “The scribe's writes at initialisation”.

While the directory waits for the researcher's trust, the command returns 2 and lists no session. Go back to “Before the pool”, and run it again when `pool.py trust` returns 0.

When the list begins with "Note: this session is in bypass mode. …": in bypass mode the app has the researcher confirm each session that is opened, and the card comes up here. The app keeps this confirmation on purpose; do not work around it. Do as the list says:

- When it gives two ways: do not open the pool yet. Tell the researcher both ways in their language, with nothing left out, and end this turn to wait for their choice. When they choose to change to auto mode, this session ends here, and the new session goes on from opening the pool; when they choose to stay in this session, go on opening.
- When it says "… so go on opening in this session. …": some sessions are open already, so do not change the mode. Tell the researcher that they have to click once here for each session that opens, then go on opening.
- Until the researcher has clicked, this session stands still.

### The usual way: this session opens them all

Open them in a turn that the researcher began. Then two things hold:

- The app has two limits for sessions that sessions open by themselves: 5 at the same time, 10 after each message of the researcher. They do not count here.
- Auto mode checks each `start_session`, and it goes by the researcher's own words in the session that opens. They are in this one.

In a turn that another session began, the app opens none, with “Start sessions only on the user's own words to you here…”.

Go through the list in its order, four sessions at a time. A session waits one minute for its pre-registration and then gives up, and opening one takes about three seconds. So do things 1 to 3 for four sessions, then for the next four:

1. **Open the sessions** (timing: `sessions`). Call `start_session` for each. `initiation` is `user_asked`, `context` is `fresh`, `use_worktree` is `false`, and the permission mode is left out; `name`, `title`, `model`, `prompt` and `background` go in exactly as the list has them. The tool refuses a `background` of fewer than 80 characters; those in the list are long enough, do not shorten them.
2. **Move them to the top level** (timing: `detach`). Call `detach_session` at once for each, which puts them on the level of this session. A session that stays under this one is archived together with it, and wakes this one each time it ends a turn.
3. **Pre-register them** (timing: `sessions`). With the session IDs that thing 1 returned, run the expect of each in the list:

   ```bash
   python3.12 -I .claude/solo-lab/bin/pool.py expect <session name> --role <role> --desk <session ID returned when it was opened>
   ```

   When the output is "… is pre-registered, …. It is promoted when that session runs pool.py claim.", it is registered.

### When all are open

Do four more things, then “The scribe's writes at initialisation”:

4. **File them in the section** (timing: `section`). Look in `list_sections` for the one whose name is the section name, and when there is none make it with `create_section`. Call `move_sessions` once, with the IDs of all sessions of the pool and `self` in `session_ids` and the ID of the section in `section_id`. In the default permission mode the researcher has to click once to confirm that other sessions are moved. When `move_sessions` fails or is refused: send each session a message to file itself (`self`) in this section with `move_sessions`; moving oneself needs no confirmation.
5. **Wait until all have claimed** (timing: `claims`). Give Bash a timeout of 300000 ms:

   ```bash
   python3.12 -I "$PLUGIN/scripts/pool.py" open --target <project directory> --wait 240
   ```

   It looks at the claims every 5 seconds, returns only when all sessions of the list have claimed and their first turns are over, and does not look at Feishu. When it returns 0 the first line is "The pool is open: … of … claimed." (9 of 9 for the default pool), followed by the next step, the scribe's writes at initialisation; for a project that is not bound to Feishu yet it says "… When only the pool was to be opened, this is the end; …". When it returns 1, go by the output:

   | Output | What to do |
   | --- | --- |
   | "… sessions have not claimed: …" | Those that auto mode held back open in the second step, see below. For the others do thing 6 |
   | "Their first turns are not over: …" | Run this command again and go on waiting |
   | "Stopped at a confirmation that the researcher has to give: …" | Ask the researcher to open them from the sidebar and deal with it; the time counts as `prompts`. Once that is done run this command again |

6. **Find those that did not start** (timing: `sessions`). `start_session` may report a session as open that did not start (when the directory is not trusted, for example): it stays in the sidebar, marked as failed, without a claim. Call `get_session` for each one that has not claimed, with the session ID returned when it was opened.
   - `state` is `failed`, or it has `error` or `errorCategory`: it cannot start. Record each one, with the value of `errorCategory` in `--reason`; when `error` is “This workspace isn't trusted” write `trust_required`, and when it has neither write the value of `state`:

     ```bash
     python3.12 -I "$PLUGIN/scripts/pool.py" failed --target <project directory> --add <session ID> --name <session name> --reason <errorCategory>
     ```

     Once it is recorded, go by the reason:
     - `trust_required`: the directory is not trusted, and another session would not start either. Do not replace it now and open nothing more. The command that records it puts the directory back to waiting for the trust: run `pool.py trust` as in “Before the pool”, without `--wait`, and do what it prints. When it returns 0, open another session of the same name for each one that is recorded and has not claimed, by the next line, and go on opening.
     - Any other reason: open another of the same name at once to replace it: open the session, move it to the top level and run its expect with the new session ID, as in things 1 to 3; the new pre-registration takes the place of the old one. Then run `--wait` of thing 5 again.

     When the replacement does not start either, record it too, and do not open a third one. Do not click Try again on a session that did not start, and do not archive it now either: at the closing walkthrough ask the researcher once whether to archive it, see step 9.
   - `isArchived` is true: it is no longer in the sidebar and need not be recorded; open another of the same name to replace it as above.
   - Neither: it is still starting; go by the output of thing 5.
7. **Change the title.** The title of this session was given by the app: change it to `[<section name>] Initialization` with `set_session_title`; leave one that the user gave as it is. This is the session that initialises, used from now on only to log in again, check and upgrade; the researcher goes straight to the coordinator whose work it is, and to `PMO-coordinator` to see how things stand.

### When auto mode holds a session back

`start_session` then returns the reason and no session ID. Do not try that session again in this turn, and do not have another session open it. Go on with the others, up to thing 5. Then open the missing ones in a second step, in this session:

1. Run `python3.12 -I .claude/solo-lab/bin/onboarding.py start resume`, to time the wait for the researcher's answer.
2. Tell the researcher in their language how many sessions are open, which ones are missing, by name, and that auto mode held those back. Ask them to tell you here to open them, and give them the sentence with the names in it, such as “Open RnD-coordinator and PMO-router too”. Auto mode goes by their words, so a bare “go on” may not be enough. End this turn.
3. When they have said it, run `python3.12 -I .claude/solo-lab/bin/onboarding.py end resume`, then `pool.py open` again, and open the ones with "not claimed" as in things 1 to 6.
4. When one is held back once more, the researcher opens it by hand, see “The fallback”.

The answer “Not started: …” of the app goes the same way.

### Other cases

| Case | What to do |
| --- | --- |
| No session opens at all | Take the fallback |
| `start_session` reports another error for one, and does not say that it opened | Note the name, go on with the others, and report them all to the user at the end |
| `detach_session` fails | This session stays under the one that initialises; pre-register it as usual. At the closing walkthrough tell the researcher not to archive this session, since sessions still hang under it |
| `model` does not go in | Leave it out, and once they are open tell the user which ones need another model |
| After a minute or two a session still stands in the line "- To be promoted: …" | Send it a message to run the claim command in its prompt again. A session waits 60 seconds at most for the pre-registration, and after that reports Error: "no permit was found for this session to claim …" |
| A session shows “Couldn't start: This workspace isn't trusted” | The directory is not trusted yet. Do as `trust_required` in thing 6 says: record it, do not replace it, open nothing more, and open another once the trust is certain. Do not have the researcher click Try again in the session that failed; at the closing walkthrough ask them once whether to archive the failed ones |
| A session answers that the claim command was refused by the permission check | Its name is in the claims because the hook recorded it, and it has not got its role text. Record this as a researcher to-do (the knowledge base nodes are not made yet, so it stays local at first, listed at the end of `pool.py show`): ask the researcher to say in the window of that session that it is allowed, or to run that command in a terminal themselves. Do not run it for them, and do not have another session run it |
| A session stands at a permission confirmation | Ask the researcher to open it from the sidebar and deal with it; the time counts as `prompts` |

To see whether each session is busy now, run `python3.12 -I .claude/solo-lab/bin/pool.py show`. To see the whole picture again, run `pool.py open --target <project directory>` without `--wait`: it ends with "Now: … of … claimed; …" (when the default pool is all open, 9 of 9 claimed, 1 entry, 1 scribe, 0 permits to be promoted).

A name in the claims does not mean that the session has got its role text: a claim can be completed by the hook. When the researcher to-dos at the end of `pool.py show` have one with “in the window of …, say that this command may run”, ask the researcher to deal with it by the table above.

### The scribe's writes at initialisation

Do this when the whole pool is open; this session sends it to the scribe. When the project is not bound to a Feishu space yet, leave this step for later.

```bash
python3.12 -I "$PLUGIN/scripts/pool.py" open --target <project directory> --writes
```

It prints the session name of the scribe, its desktop session ID and the text to send. Send this text to the scribe exactly as it is with the session tool `send_message`. The scribe runs `docs.py ensure-node all --apply`, which makes 7 nodes in the knowledge space; a node of the same name that is there already is used and not made again. Along the way it records the tenant domain, which the link of the knowledge space needs: the answer to a new node has no link, so once the first node is made it reads the information of that node once to get it. This is all that the scribe writes at the initialisation; no project task is registered, see “After the initialisation”.

It times this with `nodes`. Once the text is sent wait for it to finish (timing: `claims`), with a Bash timeout of 300000 ms:

```bash
python3.12 -I "$PLUGIN/scripts/pool.py" open --target <project directory> --writes --wait 240
```

It returns only when this turn of the scribe is over, all knowledge base nodes are there and the link of the knowledge space is recorded. When it returns 0 it says "The scribe's writes at initialization are done: …".

This session does not write for the scribe: only the one scribe that holds the claim can make the knowledge base nodes. To see what it answered, read its session with the session tool `list_events`.

| Output of `--writes` | What to do |
| --- | --- |
| "The scribe's writes at initialization wait until Feishu is bound: …" | Go back to step 5, and do this step after the binding. When only the session pool is to be opened, leave this step out |
| "The scribe has not claimed yet: …" | First do “When all are open”, and come back when all are |
| "The scribe's writes at initialization are done already: …" | Go on with step 7 |
| "… this turn of the scribe is not over (status: …), …" | Run the command with `--wait` again and go on waiting |
| "The scribe has stopped at a confirmation and waits for the researcher: …" | Ask the researcher to open it from the sidebar and deal with it; the time counts as `prompts`. Once that is done run it again |
| "… the scribe is not running, and something is still missing: …" | When the text was not sent yet, send it first; when it was, read what the scribe answered and go by the table below |

| What the scribe may answer | What to do |
| --- | --- |
| "the Feishu project space of this project is not bound yet" or "ids.json has no space_id of a knowledge space" | Go back to step 5, and once that is done send it the text again |
| "The information of the node … has no link, …", or the command that reads the information of a node failed | Have it run `docs.py ensure-node all --apply` again: nodes that are made are not made again, only the information of a node is read once |
| The login has expired, or a permission is missing | Do step 2, then have it go on |
| It got the text and did nothing | Send it once more; the text is in the output of `pool.py open --writes`, and also in `scribe_writes` of `.claude/solo-lab/pool-plan.json` |

### The fallback: the researcher opens sessions by hand

For when this session cannot open sessions, for example because a message of another session started this turn, and for one that auto mode held back twice.

1. Print how to open the pool by hand:

   ```bash
   python3.12 -I "$PLUGIN/scripts/pool.py" open --target <project directory> --manual
   ```

2. Ask the researcher to do as it says, for each line with "not claimed": make a new session in the desktop app, with this project as the directory, without a worktree, with the model given in the brackets, and send the line as the first message. By this line the hook claims the role. The session then changes its title and files itself in the section.
3. When the whole pool is open, do “The scribe's writes at initialisation”; when this session cannot send messages, ask the researcher to open the session of the scribe and paste in the text that `pool.py open --writes` prints.
4. The check with `--sessions` in step 8 lists the sessions that did not file themselves; ask the researcher to tell that session, in its own window, to change its title and file itself in the section.

Checking is done with `pool.py open` here too: when the number of claims is the number of sessions in the list, all are open.

## Step 7: write .env

Write it only when the scribe's writes at initialisation are done. The link of the knowledge space needs the tenant domain, which the scribe writes into `.solo-lab/feishu/ids.json` when it makes the knowledge base nodes.

```bash
python3.12 -I "$PLUGIN/scripts/setup.py" env --target <project directory> --apply
```

Timing: `env`. It writes two lines into `.env` of the project directory, `FEISHU_PROJECT_URL` and `FEISHU_WIKI_URL`, both made from `.solo-lab/feishu/ids.json`. The other lines of `.env` are neither changed nor shown; it writes only links, no tokens and no passwords.

- When it worked it prints "Written: .env."; when both lines are there already, ".env is already like this; nothing was changed.".
- "the link of the knowledge space cannot be put together yet: …": the tenant domain is not recorded yet. Ask the scribe to run `docs.py ensure-node all --apply` again (when all nodes are there it only reads the information of a node once), and run this once it is recorded.
- The form of the link of the knowledge space was not tested. At the closing walkthrough ask the researcher to click it; when it does not open, note that and report it to the plugin maintainer.

## Step 8: check the four layers

Timing: `readback`, around `check` of this step.

First get the list of sessions: call `list_sessions` with `include_archived` `true` and `limit` 200. Save the JSON array that comes back exactly as it is in a file, in the temporary directory of the system and not in the project directory.

Then read back the model, the reasoning effort and the window that each session really uses. For each session of the list whose working directory is the project directory and that is not archived, call `get_session` once and `get_usage` once, with its `sessionId` in `session_id`; do the same once for this session, with `self` in `session_id`. All these calls only read; for 19 sessions there are 38. Take `model` and `effort` from `get_session`, and `contextWindow` from `context` in `get_usage`; when `context.status` is not `ok` or the call failed, write `null` for that item. Save it as a read-back file next to the list of sessions:

```json
{"self": {"model": "claude-opus-5-6", "effort": "xhigh", "contextWindow": 1000000},
 "sessions": [{"sessionId": "local_...", "model": "claude-opus-5-5", "effort": "xhigh", "contextWindow": 1000000}]}
```

```bash
python3.12 -I "$PLUGIN/scripts/check.py" check --target <project directory> --live --sessions <file with the list of sessions> --readback <read-back file>
```

It reports in four layers, one line for each, "ready" or "… problems", with "Reminder: …" and "Problem: …" below. When all four are ready the last line has "all four layers are ready" and the exit code is 0; with problems the exit code is 1. `--live` reads back from Feishu and only reads. With `--readback` it also prints a read-back table before the last line: one line for this session and one for each session that has claimed, with the model in the opening list, the real model, the reasoning effort and the window, and "not read" for what was not read.

| Layer | What is checked | Usual problems and what to do |
| --- | --- | --- |
| "Local setup" | The project files match the plugin, the rules and the binding of now | "The current plugin, rules or .solo-lab/feishu/ids.json generate something other than at the initialisation …": run `init --apply` of step 3 again. "To be merged: ….new": ask the user to merge |
| "Feishu" | The binding, the knowledge space, the 7 nodes, the two lines of `.env`, the Feishu task list; with `--live` also how the space is built and each node, read back | "… knowledge base nodes are still missing …": have the scribe run `docs.py ensure-node all --apply`. "The .env of the project directory does not have the links of the Feishu project space and the knowledge space yet, …": do step 7. "There is no Feishu task list yet: …": run the binding command of step 5 again; when it cannot be made look at the line "Feishu tasks permission" of the precheck, and when the permission is missing ask the researcher to run `lark-cli auth login --domain task` in a terminal in person. "Space structure: …, …. …": the configuration of the space was changed, deal with it with the skill `solo-lab:space-bind`. "Knowledge base nodes that cannot be read or are not in this knowledge space (…): …": the knowledge space was deleted. This version does not support bringing it back: stop and tell the researcher, do not clear `.solo-lab/feishu/ids.json` yourself, and do not make the knowledge space again; to go on, initialise again in a new directory |
| "Sessions" | All sessions of the list have claimed, with one entry and one scribe, no pre-registration left, permission modes of one kind, and the project directory as working directory; with `--sessions` also that the sessions are still there, not archived, and all in the section; with `--readback` also that the models are of the tier in the list and the windows not smaller than that of this session | "The session pool is not complete: …": go back to step 6 and open the rest. "… pre-registrations have not been promoted: …": send that session a message to claim again. "Sessions that were opened, did not start and are recorded as unable to start: …": step 6 opened another once and it did not start either; do not open more and do not send it a message, and put it into the closing walkthrough as it stands. "Claimed sessions that are not in the client's list of sessions: …": first get the list once more with a larger `limit`. "Sessions that are not in the sidebar section …": file them in the section again. "Sessions whose model is not of the tier in the opening list: …": ask the researcher to switch the models of those sessions in the app by the read-back table; when a session should have a higher model than this one, put it into the closing walkthrough. "Sessions whose window is smaller than that of this session …": look at `autoCompactWindow` in the user settings, the project settings and the local project settings, and at the environment variable `CLAUDE_CODE_AUTO_COMPACT_WINDOW`; the researcher changes the settings, then quits the desktop app and opens it again, and you read back once more |
| "Scribe's writes" | The knowledge base: the link of the knowledge space is recorded. When the scribe made a node with `docs.py ensure-node`, it reports "Knowledge base: writable, …"; when all nodes were there before, it reports a reminder, and this is verified at the first upload of a document. The Feishu project: the command line has no read-only query that shows whether this account can edit the space. When the space was made from the template in this initialisation (step 4 did not find it, and step 5 recorded that at the binding) or this directory has registered a work item in it, it reports "Feishu project space: writable, …"; when a space that existed was bound it reports a reminder, and this is verified at the first registration of a work item | "The scribe's writes of the initialisation are not finished: …": do “The scribe's writes at initialisation” of step 6. "The link of the knowledge space is not recorded yet: …": have the scribe run `docs.py ensure-node all --apply` again |

"Reminder: …" is no problem. One example is "… has no work item yet, so its steps cannot be read; …": the initialisation registers no project task, a new space has no work item at all, and each flow gives this reminder. Titles and pins that do not match, a reasoning effort other than that of this session, and a session whose model or window was not read are only reminders too. "Sessions that did not start and are still in the sidebar: …" is a reminder as well; at the closing walkthrough in step 9 ask the researcher whether to archive them.

When there are problems, deal with them by the table and run the check once more. What you cannot deal with goes into the closing walkthrough as it stands.

## Step 9: stop the clock, closing walkthrough

First put the researcher to-dos that stayed local while the pool was opened onto Feishu (the node “Researcher to-dos” of the knowledge base was not made yet then):

```bash
python3.12 -I .claude/solo-lab/bin/todo.py push
```

When it prints "No researcher to-do is kept only locally: all of them are on Feishu.", there is nothing left to put up. When it prints "Number … is not on Feishu yet: …" or "They cannot go on Feishu yet, …", put the reason into the closing walkthrough as it stands.

```bash
python3.12 -I .claude/solo-lab/bin/onboarding.py finish
```

It prints how long it took in all and for each of the four kinds. The line that begins with "Feishu" says "met" or "exceeded", which is whether the target of 300 seconds was reached, and when it was exceeded the 3 slowest stages are listed. When it reports "Stages that have not ended: …; end them first", `end` those stages and run it again.

Then list the sessions that did not start when the pool was opened and are still in the sidebar:

```bash
python3.12 -I "$PLUGIN/scripts/pool.py" failed --target <project directory>
```

- It returns 0: there is nothing to ask, and the closing walkthrough does not ask about archiving.
- It returns 1: it lists the session name, the session ID and the reason of each. List them in the report of the closing walkthrough as they are, and ask the researcher only once whether to archive them: ask with the closing tool, marked as waiting for the researcher (blocked), with two reply buttons, `Archive` and `Keep them for now`.
- They answer `Archive`: call `archive_session` once for each session. When the app asks for a confirmation, ask them to click it; when a call reports an error, change it as the error says and call once more. For each that is archived run `python3.12 -I "$PLUGIN/scripts/pool.py" failed --target <project directory> --done <session ID>`; list those that could not be archived and ask them to archive those by hand in the sidebar.
- They answer `Keep them for now`, or do not agree: archive none, and tell them that these sessions stay in the sidebar and that they can archive them there themselves when they want them gone.
- Whatever they answer, run `python3.12 -I "$PLUGIN/scripts/pool.py" failed --target <project directory> --asked` after it: those not archived are recorded as asked about, and later walkthroughs and checks do not raise them again.
- Without this answer of theirs do not call `archive_session`: the archive tool may be called only after the researcher has clearly agreed to archive these particular sessions, and the opening sentence does not count as that.

At the closing walkthrough tell the user:

- **The result.** What each layer of the four-layer check came to. For a layer that is not ready, list the problems and who is to do something about them.
- **The read-back table.** Copy the read-back table that `check` of step 8 printed, with its headings in the researcher's language; list the sessions that were not read, and those whose reasoning effort is not that of this session, as the reminders do.
- **What was made and what was there before.** The project space, the knowledge space, the number of nodes, the Feishu task list, the number of sessions, the name of the section, `.env`.
- **How long it took.** Pass the output of `finish` on in the researcher's language with the numbers copied, and add how many times the researcher scanned a code and how many confirmations they clicked.
- **What is not as the default.** Models that were lowered, sessions that were not opened, whether the fallback was taken, sessions that were not moved to the top level.
- **Sessions that did not start.** When `pool.py failed` returned 1, list the session name, the session ID and the reason as it has them, and ask once whether to archive them, see above.
- **What is still empty.** The description is "To be filled in at the project interview"; `editable_paths` and `protected_paths` are not there, so the Engineering team cannot change code and the evaluation files have no read-only protection; no task session is open: a coordinator does the work of its team itself, and opens one for a task that needs it, up to 5 in a team. Comms-coordinator writes the weekly report, the monthly report and the Advisor cross-reference itself, and opens one for long material, such as a chapter of a thesis or a stage report.
- **What the researcher is asked to do.** Read through the arrangements that the plugin settled in `.solo-lab/org/decisions.md`; when one is to be overturned, tell the entry, which writes it into Constraints in the knowledge base. Click the two links in `.env`.
- **How to begin.** With something to do, open the coordinator of the matching team directly and say it: `[<section name>] Product-coordinator` for a new idea, Alg-coordinator for how to do something, Comms-coordinator for a weekly report. To see how things stand, to see what waits for them to decide, and to ask who has a thing in hand, `[<section name>] PMO-coordinator`. This session stays; do not archive it.

## After the initialisation

The initialisation registers no project task. What follows is not done in the initialisation:

- The researcher opens the coordinator whose work it is and says what they want to do, `Product-coordinator` for something new. It sorts the work, interviews the researcher, writes the charter or the one-pager with the skill `solo-lab:charter` or `solo-lab:general-task` and asks the scribe to register it. The first project task of the project is opened in this way.
- Once the first project task is registered, the scribe goes on to read the space again itself (`space.py snapshot --apply`). A flow can be read only from a work item, so only then do its steps, who accepts them and the required fields go into `.solo-lab/feishu/space.md` and `.solo-lab/org/phases.md`, and `.solo-lab/feishu/binding.md` is written again by the space as it is now. When the other flow (General or formal experiment) is registered for the first time, the scribe reads once more.
- The writable paths and the read-only paths are settled in the design stage by Alg-coordinator and Quality-coordinator with `solo-lab:spec`. When the researcher has agreed, copy `.solo-lab/task.json` to a place outside the project directory in this session, change it there, and run `init --task <changed file> --apply`.

## Only one part of it

| What the user wants | What to do |
| --- | --- |
| Check whether the deployment has drifted | `check` of step 8; to look only at the local records leave out `--live` |
| Log in again; a session with a role reports “the login has expired” | Step 2 |
| Connect the Feishu space; read it again after its configuration was changed | Steps 4 and 5 |
| Change to another project space | “Changing to another space” in `references/feishu-space.md` |
| Open the pool; open the sessions that are missing | “Before the pool” and step 6. When the directory is not waiting for the trust `pool.py trust` returns 0: do not stop, open right away. Afterwards ask once, by `pool.py failed` of step 9, whether to archive the sessions that did not start |
| Open only the session pool, without a Feishu space (to try it, or to look into a problem with it) | The precheck of step 1, step 3, “Before the pool”, and step 6 up to the end of “When all are open”; then ask once, by `pool.py failed` of step 9, whether to archive the sessions that did not start. Leave out steps 2, 4, 5 and 7 and the scribe's writes at initialisation; in step 8 look only at the layers Local setup and Sessions. To save usage, write the cheapest model everywhere in `models` of the task file, and add `--sequences pmo,quality` to `init` to open only 5 sessions |
| The researcher says “go on with the pool”, or to open the ones that are missing | Run `pool.py open --target <project directory>`, and open the ones with "not claimed" as in step 6 |
| Refill; a session is lost; upgrade the plugin | “The session pool” in `references/mechanisms.md` |
| Change settings such as models and paths | Copy `.solo-lab/task.json` to a place outside the project directory, change it there, and run `init --task <changed file> --apply`, which is the first command of step 3 |

This later run is timed too, from `begin` in step 1 to `finish` in step 9, and recorded as "repair".

## What you do not do

- This session starts a login and the researcher completes it by scanning the code. Do not run the login commands of the command lines directly, and do not touch passwords, verification codes and tokens.
- Making the project space from the template is the default and is not confirmed separately. Building and changing the template is for the template maintainer: report to them what the space lacks, and do not change the configuration of the space on the web page.
- The session that initialises deletes nothing in Feishu. Only the researcher in person can delete a space, a type, a field or a work item. Terminating a work item is left to the researcher too, who does it on the web page. The same goes for the documents of the knowledge base: the session that finds one that is to be deleted records it as a researcher to-do, and the researcher deletes it on the web page.
- Do not configure views: neither the initialisation nor any role makes, changes or queries views. The ledger is read only by the conditional queries of `ledger.py`.
- Do not turn on Feishu permissions, do not upgrade the command-line tools, and do not change the setting for the diagnostic reporting of meegle. For these give the researcher the command to run in person.
- Do not write the ledger for the scribe, and do no research interviews and hand out no work in the initialisation.
- Do not decide yourself to archive a session: those that did not start are archived only after the researcher has agreed at the closing walkthrough, and the sessions of the pool are not archived.
- Do not run the development tests of the plugin.
