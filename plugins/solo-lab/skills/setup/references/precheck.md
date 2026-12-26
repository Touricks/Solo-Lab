# Precheck and login

## What the script checks

`check.py precheck` prints "passed", "reminder", "failed" or "skipped" for each item. When an item failed, the last line is "Precheck: … failed." and the exit code is 1. Deal with the failed items first. When something has to be upgraded or a setting changed, give the command to the researcher, who runs it in a terminal in person; a login is started by the session that initialises, and the researcher scans the code.

| Item | What it checks | When it does not pass |
| --- | --- | --- |
| "Feishu client" | Whether macOS has Lark.app or Feishu.app | Only a reminder: the web version works too |
| lark-cli version | `lark-cli --version` is 1.0.96 or later | The researcher in person runs `lark-cli update` to upgrade. It makes a number of symbolic links under `~/.claude/skills/`; tell the researcher beforehand |
| meegle version | `meegle version` is 1.0.23 or later | The researcher in person upgrades it globally with npm, by the official installation guide |
| claude version | `claude --version` is 2.1.219 or later | A version below the limit is reported as failed: upgrade Claude Code. When the command `claude` is not found it is only a reminder: with only the desktop app installed it is not there, and that does not affect the initialisation |
| lark-cli doctor | The configuration file, the app, the identities of the bot and the user, the connection to the open platform | Look at the checks it lists as not passed. When it is the user identity, do as “Login” below says |
| "lark-cli user identity" | The user identity in `lark-cli auth status` can be used. An expired access token with a renewal credential that is still valid passes too: the next call renews it by itself | Do as “Login” below says |
| "Feishu tasks permission" | The user identity in `lark-cli auth status` has the permissions to read and write tasks and task lists (`task:task:read`, `task:task:write`, `task:tasklist:read`, `task:tasklist:write`). A researcher to-do needs them to make a Feishu task | Only a reminder that lists which are missing: without them a researcher to-do cannot get a Feishu task and stays local only. The researcher in person runs `lark-cli auth login --domain task` in a terminal to add them; the session does not run it for them. When the command line does not report which permissions the login has, it says "not checked" |
| "meegle login" | `meegle auth status` has exit code 0 | Do as “Login” below says |
| "Feishu project permission" | `meegle project search` can see at least one space | When it sees none, that is only a reminder: the initialisation makes the project space from the template, so go on. It has failed only when the note says "the output of project search is not JSON …"; then look first at the items meegle version and "meegle login" |
| "meegle telemetry" | `meegle telemetry status` | When it is on, remind the researcher to decide whether to turn it off; the researcher in person runs `meegle telemetry disable` |
| Python | 3.12, with `python3.12` on the command line (the first line of `check.py precheck`). The scripts use only the standard library | Install it, for example with `brew install python@3.12`; the `python3` that comes with the system need not change |
| skill lark-doc, lark-wiki, meegle | Whether they are under `~/.claude/skills` or `~/.agents/skills` | Only a reminder: the scribe uses the ledger scripts and does not depend on them; they help when a person looks into a problem |

The three lowest versions stand in `MIN_VERSIONS` of `check.py`; go by that.

## What the script cannot check and the session confirms itself

- **Where it runs.** Whether this session has the tool `start_session` to open sessions and the tool to send messages to other sessions. When it does not, stop and say that this version supports only the Claude desktop app.
- **The tool for work in the interface.** It is needed only when the project space does not exist, so look when you get to that step; for the order see `create-space.md`.
- **The permission to make a space.** The account of the researcher has to be able to make a space from the template in Feishu Project. Whoever makes a space is its administrator. The script cannot check this; it shows only when making the space fails.

## Login

There is only one way to log in, and the session that initialises runs it:

```bash
python3.12 -I "$PLUGIN/scripts/setup.py" login
```

- It first looks at the login state of both command lines, and starts a device-code login for the one whose login is not valid. When both are valid it prints "lark-cli and meegle are both logged in; there is nothing to do.".
- For each command line that has to log in it prints three lines: how long it is valid, the path of the QR code picture, and the link. The session gives the picture and the link to the researcher, who scans the code or opens the link to authorise.
- The QR code pictures and the record of the logins that wait are under `/tmp/solo-lab-login-<user number>/`, a directory that only this user can read and write, deleted when the login ends. The device code is only in this record and is not printed. The session does not touch passwords, verification codes and tokens.

Once the researcher has authorised, read the state back:

```bash
python3.12 -I "$PLUGIN/scripts/setup.py" login --wait
```

| Output | Meaning |
| --- | --- |
| "…: logged in." | The login worked |
| "…: not authorised yet; …" | The researcher has not scanned the code yet; exit code 1 |
| "…: the authorisation timed out, …" | The QR code has expired; exit code 1 |
| "No login is pending: run setup.py login first." | No login was started, or it was read back already; exit code 2 |

- `--wait` waits 300 seconds at most by default, and `--timeout <seconds>` changes that. When it did not come in time run it once more; as long as the QR code is valid you can go on waiting.
- The way in which the session starts a device-code login and the researcher completes it by scanning has not been gone through in a real initialisation. When it cannot be started the script reports "The device-code login of … could not be started …": ask the researcher to log in to this command line in their own terminal, and run the precheck again after that.
- A session with a role starts no login. When it runs `setup.py login` the hook refuses it, with the reason "A session of the researcher starts the login (setup.py login), and the researcher scans the code: report “the login has expired” to the researcher.".
- A session does not run the login and logout commands of the command lines themselves, and does not change their configuration or their setting for diagnostic reporting: the project permissions and the hook both refuse it.
