#!/usr/bin/env python3
"""Move a project from the layout it had until 1.1.7 into the one 1.1.8 keeps: setup.py init --migrate.

Until 1.1.7 init made the organisation's five directories at the project's root, and a project had two task
files: the one the initialising session wrote at the root, and init's copy of it. From 1.1.8 the five sit in
project_paths.HOME and one task file is left, the one init writes. Moving the directories is not enough. A
receipt keeps the path of its draft from the project's root and a draft is found again by comparing the two, and
the manifest's keys are such paths: moved and not rewritten, every stored path of a real project led nowhere, an
upload made a second document in Feishu and the next init wrote a .new beside each file it had made itself.

setup.py carries a migration out: a backup, then the move and the rewriting here, then the usual init, in one
process. check.py asks `residue` what came back at the root afterwards. Nothing else in the plugin knows the old
layout, and what it was is said here, once.

This command goes when the projects in use have been migrated, not at a version number. What stays is init's
refusal of a project that was not migrated (setup_core.old_layout_keys).
Python 3.12 standard library only.
"""
import collections
import datetime
import fcntl
import fnmatch
import json
import os
import re
import shlex
import shutil
import tarfile

import ledger_core
import pool
import project_paths
import setup_core

HOME = project_paths.HOME
# The layout until 1.1.7. The five directories stood at the project's root under the names they keep inside HOME;
# the task file in effect was init's copy among the signed documents, and the file the initialising session wrote
# stood at the root.
OLD_TOPS = project_paths.TOPS
OLD_TASK = ("spec", "task.json")
ROOT_TASK = "solo-lab.task.json"
OLD_DRAFTS, OLD_SENT, OLD_INBOX = ("packages", "drafts"), ("packages", "sent"), "inbox"
# What the plugin itself kept in them, by file name: what `residue` looks for at the root of a migrated project.
OLD_FILES = dict(project_paths.OLD_FILES, feishu=("ids.json",))
# Everything the plugin made at the top of each of the five, by name, held against the code that writes there
# (init, space.py, the ledger, the hooks, notify.py) and against two projects in use. * is a session's or a
# role's name. A directory is moved whole, so what else lies at its top would go with it: `strangers`.
# routing-log.md is no file init made, so it is not among project_paths.OLD_FILES: the entry skill until 1.1.7
# had a session append what was said and how it was routed to a file of that name beside the rules as text, and
# since 1.1.8 it names that file inside HOME. Left out here, a project that had done as the skill said was
# refused and told to move the file away.
MADE = {"feishu": ("README.md", "ids.json", "space.json", "space.md", "binding.md", "write-log.jsonl", ".ledger.lock"),
        "inbox": ("README.md", "*.jsonl"),
        "org": project_paths.OLD_FILES["org"] + ("routing-log.md",),
        "packages": ("README.md", "drafts", "sent"),
        "spec": project_paths.OLD_FILES["spec"] + (OLD_TASK[1],)}
# ...and beside one of them: a version init left to be merged, the lock a file is written under, and what a
# write through a temporary file leaves behind when it is killed. Finder's own file is nobody's.
BESIDE_MADE = re.compile(r"(\.new|\.lock|(\.\d+)?\.tmp)$")
LITTER = (".DS_Store",)
# The sequences 1.1.8 gave another id. A manifest written until 1.1.7 names the old one among the sequences it
# enabled, and the init that follows the move goes by that list. Only the migration reads this table.
RENAMED = {"liaison": "comms"}

# The keys under which a receipt keeps a path from the project's root, at whatever depth: draft (every receipt;
# a registration's revisions[] and a local task's deliveries[] have one each) and package (the 决策包 a 简版决策
# was promoted with). Held against ledger_core.save_receipt, docs.py, workitem.py and todo.py, and against what
# the test suites write: no other key takes a path.
PATH_KEYS = ("draft", "package")
OLD_PATH = re.compile(r"(?:%s)/\S+" % "|".join(OLD_TOPS))                   # a whole value that reads like one
# one inside a code span of a memory file: the directory, the name at its top, the rest of the path. A name
# ends where no character of a file's name or of a pattern follows: at a quote, a bracket, a colon, a full stop
# of the text around it
NAME = r"[\w.*?\[\]{}~+%@-]*"
IN_CODE = re.compile(r"(?<![\w./-])(%s)/(%s)((?:/%s)*)" % ("|".join(OLD_TOPS), NAME, NAME))
FENCE = re.compile(r"(^[ \t]*```.*?^[ \t]*```[^\n]*$)", re.S | re.M)
SPAN = re.compile(r"(?<!`)(`{1,2})(?!`)([^`\n]+)\1(?!`)")

BACKUP = ".solo-lab-backup-"
ARCHIVE, HOWTO, STAGE = "backup.tar.gz", "还原说明.txt", "restoring"
BESIDE = ("CLAUDE.md", ".claude")                # what a backup holds besides the five directories and the root task file
NOT_KEPT = ("logs",)                             # of .claude: the logs are not backed up, and nothing here writes them
NOT_TRIED = NOT_KEPT + ("worktrees",)            # of .claude, in the copy a preview works on: nothing here reads a session's checkout
STILL = {"busy": "在忙", "idle_bg": "后台任务在跑", "waiting_researcher": "等研究员批准"}


def manifest_path(root):
    return os.path.join(project_paths.runtime_dir(root), "manifest.json")


def marker(root):
    """.claude/state/migrated.json: the project was moved here from the old layout, when, and what was rewritten."""
    return os.path.join(pool.state_dir(root), "migrated.json")


def sent_dir(root):
    return os.path.join(root, project_paths.HOME, "packages", "sent")


def new_path(rel):
    """Where a path from the project's root is after the move; the path as it is when it does not move."""
    parts = tuple(rel.split("/"))
    if parts == OLD_TASK:
        return "%s/%s" % (HOME, OLD_TASK[1])
    return "%s/%s" % (HOME, rel) if len(parts) > 1 and parts[0] in OLD_TOPS else rel


# ------------------------------------------------------------ may it run
def backups(root):
    return sorted(n for n in os.listdir(root) if n.startswith(BACKUP) and os.path.isdir(os.path.join(root, n)))


def backup_time(name):
    """When a backup was made, read from its directory's name; "" for a name of another shape."""
    m = re.match(re.escape(BACKUP) + r"(\d{4})(\d\d)(\d\d)-(\d\d)(\d\d)(\d\d)", name)
    return "%s-%s-%s %s:%s:%s" % m.groups() if m else ""


def made(top, name):
    """Is the entry of this name at the top of one of the five directories the plugin's own: one of MADE, or
    what stands beside one (BESIDE_MADE)?"""
    return any(fnmatch.fnmatchcase(n, known) for n in (name, BESIDE_MADE.sub("", name)) for known in MADE[top])


def strangers(root):
    """What lies at the top of the five directories and is not the plugin's, by name; a directory ends in /.
    Until 1.1.7 init mixed its files into directories of these names that a repository had already, and the
    migration moves a directory whole: the user's code would go into the hidden directory with it."""
    found = []
    for top in OLD_TOPS:
        folder = os.path.join(root, top)
        for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
            if name not in LITTER and not made(top, name):
                found.append("%s/%s%s" % (top, name, "/" if os.path.isdir(os.path.join(folder, name)) else ""))
    return found


def whose(rel):
    """Whose is what a path or a pattern from the project's root points at, where a person wrote it down: in a
    task file, in a project memory? "ours": an entry of the plugin's in the five directories, which moves.
    "theirs": another name in them. `strangers` let the migration through, so nothing of that name is there now:
    it is the project's own, moved out for the migration and free to come back, since the names at the root are
    the project's afterwards. "both": the directory itself, or a pattern in place of the name, which takes in
    either. None: it does not point into the five directories. Told by the name at the top, as `strangers`
    tells them. The paths the plugin itself stored (receipts, the manifest, the state files) are not asked
    about: `new_path`."""
    parts = rel.split("/")
    if len(parts) < 2 or parts[0] not in OLD_TOPS:
        return None
    if not parts[1] or re.search(r"[*?\[]", parts[1]):
        return "both"
    return "ours" if made(parts[0], parts[1].rstrip(".")) else "theirs"


def busy_sessions(root):
    """[(name, what it is at)] of the sessions that are in the middle of something: a turn, a question to the
    researcher, a background task, a pause that ends by itself when the quota is back. From the status files the
    hooks keep (.claude/state/sessions/), as pool.py reads them. A session of the pool counts whenever its file
    says so; one outside it (the researcher's own) only while the file is fresh, as a session closed in the
    middle of a turn leaves "busy" behind for good. The session that runs this command is not counted."""
    table, ok = pool.load(root)
    if not ok:
        raise setup_core.SetupError("读不出 .claude/state/pool.json，分不清哪些会话还在忙，不迁移；请研究员先看这个文件")
    own = os.environ.get(pool.SESSION_ENV) or ""
    names = {c.get("session_id"): name for name, c in table["claims"].items()}
    at, out = pool.now(), []
    for sid, st in sorted(pool.all_sessions(root).items()):
        status = str(st.get("status") or "")
        resumes = status.startswith("failed") and str(st.get("quota") or "").startswith("quota_auto_resume")
        if sid == own or not (status in ("busy", "idle_bg") or status.startswith("waiting") or resumes):
            continue
        last = pool.last_activity(st)
        if sid not in names and not (last and at - (last if last.tzinfo else last.astimezone()) <= pool.STALE_BUSY):
            continue
        out.append((names.get(sid) or "会话 %s" % sid[:8], "额度恢复后会自己续上" if resumes else STILL.get(status, status)))
    return out


def due(root):
    """Is there a project of the old layout to move? False for one that is in the new layout already: nothing is
    moved twice. SetupError where a migration is refused: no project of this plugin's, both layouts at once, a
    link where the backup needs the files themselves, something of the user's own in the five directories, a
    session still at work."""
    m = setup_core.load_json_file(manifest_path(root))
    if not isinstance(m, dict) or m.get("plugin") != "solo-lab":
        raise setup_core.SetupError("%s 不是 Solo-Lab 项目（没有 .claude/solo-lab/manifest.json）：--migrate 只迁已经初始化过的项目，"
                                    "新项目的 init 不带它" % root)
    if not setup_core.old_layout_keys(root):
        return False
    keys = list(m.get("files") or {}) + list(m.get("pending_new") or [])
    if os.path.lexists(os.path.join(root, HOME)) or any(k.startswith(HOME + "/") for k in keys):
        # A backup is named only where the place looks like a run that was cut off: a directory inside HOME and
        # gone from the root. A run that failed and put the project back leaves its backup too, and what was done
        # since is not in it: named after every refusal, it was the way to lose the work of the days between.
        cut = [t for t in OLD_TOPS if os.path.isdir(os.path.join(root, HOME, t)) and not os.path.lexists(os.path.join(root, t))]
        left = backups(root)
        raise setup_core.SetupError(
            "新旧两套目录同时存在，不迁移：manifest 记的还是 1.1.7 以前的布局，%s/ 却已经在了，脚本分不清哪边的文件是新的。"
            "先看 %s/ 里是什么：会话提前写进去的，核对后并回项目根目录的旧位置；手工搬过目录的，搬回根目录。%s/ 不在了再重跑。%s" % (
                HOME, HOME, HOME, "%s 已经在 %s/ 里、根目录没有了，像是上次迁移断在一半：照 %s/%s 还原。那份备份是 %s 做的，那以后项目里的改动不在里面。" % (
                    "、".join("%s/" % t for t in cut), HOME, left[-1], HOWTO, backup_time(left[-1]) or "那次迁移开始时") if cut and left else ""))
    linked = [n for n in OLD_TOPS + BESIDE if os.path.islink(os.path.join(root, n))]
    if linked:                                     # a backup holds the link, not what is behind it, and both are written to
        raise setup_core.SetupError("%s 是符号链接，不迁移：备份里只会有链接本身，没有它指向的文件，迁移出错时还原不了。换成真实的目录或文件再重跑。" % "、".join(linked))
    own = strangers(root)
    if own:
        raise setup_core.SetupError(
            "项目根目录的 %s 里有 %d 个不是插件建的文件或目录，不迁移：%s%s。迁移是把这五个目录整个搬进 %s/，它们会跟着搬走，"
            "项目里指向它们的路径就都对不上了。先把它们挪到这五个目录以外，再重跑。迁移完成以后可以挪回原处：根目录的这五个名字那时归项目自己。" % (
                "、".join("%s/" % t for t in OLD_TOPS), len(own), "、".join(own[:12]), "等" if len(own) > 12 else "", HOME))
    busy = busy_sessions(root)
    if busy:
        raise setup_core.SetupError(
            "有会话还没停下，不迁移：%s。迁移会搬走它们在读写的目录：等它们做完这一轮、停掉后台任务再重跑。状态停着不动的，"
            "请研究员在侧栏点开它说一句话，让它结束这一轮；会话已经不在的，运行 pool.py release <会话名>；"
            "不在会话池里的会话（写作“会话”加 ID 的开头）%d 分钟没有动静就不再算。" % (
                "、".join("%s（%s）" % row for row in busy), pool.STALE_BUSY.total_seconds() // 60))
    return True


# ------------------------------------------------------- backup, restore
def kept(root):
    """The names at the project's root a backup holds: the five directories, the task file there, CLAUDE.md and
    .claude (without its logs)."""
    return [n for n in OLD_TOPS + (ROOT_TASK,) + BESIDE if os.path.lexists(os.path.join(root, n))]


def not_the_logs(name):
    return not any(name == ".claude/%s" % n or name.startswith(".claude/%s/" % n) for n in NOT_KEPT)


def rehearsal_copy(root, dest):
    """A copy of the project to try the migration on: what a backup holds is copied, everything else at the root
    is a link to the project's own, since nothing writes there. A preview is this copy migrated; nothing in the
    project is touched. A link inside what is copied becomes the file or the directory it points at, so that
    nothing written to the copy can reach the project through it."""
    os.makedirs(dest)
    held = kept(root)
    for name in sorted(os.listdir(root)):
        src, dst = os.path.join(root, name), os.path.join(dest, name)
        if name not in held:
            if not name.startswith(BACKUP):
                os.symlink(src, dst)
        elif os.path.isdir(src):
            skip = NOT_TRIED if name == ".claude" else ()
            shutil.copytree(src, dst, ignore_dangling_symlinks=True,
                            ignore=lambda folder, names, src=src, skip=skip: [n for n in names if folder == src and n in skip])
        else:
            shutil.copy2(src, dst)
    return dest


def backup(root):
    """Pack what the migration and the init after it change into <root>/.solo-lab-backup-<time>/: (the directory's
    name, files packed). One archive and a note on how to put it back, so that no second copy of a draft lies
    about for a session's grep to find. The script never deletes it."""
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    for n in range(1, 100):                        # a second run within the second: an earlier backup is never written over
        name = BACKUP + stamp + ("-%d" % n if n > 1 else "")
        folder = os.path.join(root, name)
        try:
            os.mkdir(folder)
            break
        except FileExistsError:
            if n == 99:
                raise
    held = kept(root)
    try:
        with tarfile.open(os.path.join(folder, ARCHIVE), "w:gz") as tar:
            for top in held:
                tar.add(os.path.join(root, top), arcname=top, filter=lambda info: info if not_the_logs(info.name) else None)
            count = sum(1 for info in tar.getmembers() if not info.isdir())
    except BaseException:                          # half an archive is no backup: nothing was moved yet, so it just goes
        shutil.rmtree(folder, ignore_errors=True)
        raise
    with open(os.path.join(folder, HOWTO), "w", encoding="utf-8") as f:
        f.write("这是 setup.py init --migrate 搬目录以前做的备份（%s）。\n\n%s 里是项目根目录的 %s（.claude 不含日志）。\n"
                "迁移确认无误以后，由研究员删掉这个目录；脚本不删它。\n\n要退回迁移以前的样子，先确认没有会话在跑，再在终端里运行：\n\n"
                "    cd %s\n    rm -rf %s %s\n    find .claude -mindepth 1 -maxdepth 1 ! -name %s -exec rm -rf {} +\n    tar -xzf %s/%s\n" % (
                    pool.stamp(), ARCHIVE, "、".join(held), shlex.quote(root), HOME, " ".join(h for h in held if h != ".claude"),
                    " ! -name ".join(NOT_KEPT), name, ARCHIVE))
    return name, count


def remove(path):
    if os.path.isdir(path) and not os.path.islink(path):
        shutil.rmtree(path)
    elif os.path.lexists(path):
        os.remove(path)


def restore(root, name):
    """Put the project back as the backup has it: what the migration made goes, what it moved or changed comes
    back. The archive is unpacked beside itself first and then moved into place, so a restore that cannot read
    the archive changes nothing."""
    folder = os.path.join(root, name)
    stage = os.path.join(folder, STAGE)
    remove(stage)
    with tarfile.open(os.path.join(folder, ARCHIVE)) as tar:
        tar.extractall(stage, filter="fully_trusted")           # our own archive, a moment old: links and modes as they were
    remove(os.path.join(root, HOME))
    for top in OLD_TOPS + (ROOT_TASK, "CLAUDE.md"):
        remove(os.path.join(root, top))
        if os.path.lexists(os.path.join(stage, top)):
            os.rename(os.path.join(stage, top), os.path.join(root, top))
    claude = os.path.join(root, ".claude")
    for entry in os.listdir(claude) if os.path.isdir(claude) else []:
        if entry not in NOT_KEPT:
            remove(os.path.join(claude, entry))
    for entry in os.listdir(os.path.join(stage, ".claude")) if os.path.isdir(os.path.join(stage, ".claude")) else []:
        os.makedirs(claude, exist_ok=True)
        os.rename(os.path.join(stage, ".claude", entry), os.path.join(claude, entry))
    remove(stage)


# ---------------------------------------------------------- stored paths
def path_values(obj, trail=()):
    """(holder, key, label) for every text under one of PATH_KEYS in a receipt, at any depth: label is
    "draft", "revisions.draft", "deliveries.draft", "package"."""
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key in PATH_KEYS and isinstance(value, str):
                yield obj, key, ".".join(trail + (key,))
            else:
                yield from path_values(value, trail + (key,))
    elif isinstance(obj, list):
        for value in obj:
            yield from path_values(value, trail)


def other_old_paths(obj, trail=()):
    """(label, value) for a text under any other key that reads, whole, like a path into one of the five
    directories: nothing known writes one, so it is shown and left as it is."""
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key not in PATH_KEYS and key != "_file":
                yield from other_old_paths(value, trail + (key,))
    elif isinstance(obj, list):
        for value in obj:
            yield from other_old_paths(value, trail)
    elif isinstance(obj, str) and OLD_PATH.fullmatch(obj):
        yield ".".join(trail), obj


def stored_paths(root, sent=None):
    """Every path the receipts keep, with whether it leads to a file: [{file, key, path, found, registration}].
    registration: the draft of a registration receipt, which a draft is held against before it is registered."""
    sent, out = sent or sent_dir(root), []
    for name in sorted(os.listdir(sent)) if os.path.isdir(sent) else []:
        rec = ledger_core.load_json(os.path.join(sent, name)) if name.endswith(".json") else None
        if isinstance(rec, dict):
            for holder, key, label in path_values(rec):
                out.append({"file": name, "key": label, "path": holder[key], "found": os.path.exists(os.path.join(root, holder[key])),
                            "registration": label == "draft" and not name.startswith(ledger_core.OTHER_RECEIPTS)})
    return out


def memory_text(text):
    """(text, places changed, the paths left as they are): a project memory with the old paths in its code spans
    and code blocks written as they are now. Only what stands between backticks is a path somebody will type
    again; prose is left alone. A path to something in the five directories that is not the plugin's (`whose`)
    did not move: it is left, and returned for the run to name."""
    count, left = 0, []

    def place(m):
        nonlocal count
        top, name = m.group(1, 2)
        # a name with something written right behind it, a Chinese character or a closing bracket, is told by the
        # part a file's name is made of: taken whole it matched nothing of the plugin's, and its path was left
        # Only where the path ends with it: before a further segment the name is whole, and one that merely
        # begins like an entry of the plugin's is the project's own (the refusal named it so)
        lead = name if m.group(3) else re.match(r"[A-Za-z0-9._~-]*", name).group(0)
        if whose("%s/%s" % (top, name)) == "theirs" and (lead == name or whose("%s/%s" % (top, lead)) != "ours"):
            left.append(m.group(0))
            return m.group(0)
        count += 1
        return "%s/%s" % (HOME, m.group(0))

    def moved(code):
        nonlocal count
        # what follows the task file's name: a Chinese character may, and the full stop of a sentence; a further
        # extension (.bak) or a tilde makes it another file
        code, n = re.subn(r"(?<![\w./-])%s((?:\.new)?)(?![A-Za-z0-9_~-]|\.[A-Za-z0-9_~-])" % re.escape("/".join(OLD_TASK)),
                          lambda m: "%s/%s%s" % (HOME, OLD_TASK[1], m.group(1)), code)
        count += n
        return IN_CODE.sub(place, code)
    parts = FENCE.split(text)
    for i, part in enumerate(parts):
        parts[i] = moved(part) if i % 2 else SPAN.sub(lambda m: m.group(1) + moved(m.group(2)) + m.group(1), part)
    return "".join(parts), count, left


# ------------------------------------------------------------- the move
def carry_out(root):
    """Move a project of the old layout into the new one and rewrite what keeps a path into the five directories.
    Returns what was done, for `lines`. The caller has asked `due`, and has a backup when root is the project
    and not a rehearsal copy. SetupError when a stored path that led to a file before no longer does.
    The manifest is written last: until then its keys say the project is not migrated, so a run that is cut off
    anywhere before leaves a project the next run refuses (both layouts) and the backup's note puts back, never
    one that passes for migrated with receipts half rewritten. The marker is written just before it: the other
    way round, a run cut off between the two left a project that passed for migrated and never got its marker,
    and the guard and the check, which go by the marker, did not look at the old places again."""
    home = os.path.join(root, HOME)
    m = setup_core.load_json_file(manifest_path(root))
    before = stored_paths(root, os.path.join(root, *OLD_SENT))
    done = {"moved": [], "task_file": None, "root_task": False, "values": collections.Counter(), "others": [], "unread": []}
    enabled = m.get("sequences") if isinstance(m.get("sequences"), list) else []
    done["renamed"] = [(s, RENAMED[s]) for s in enabled if s in RENAMED]
    os.mkdir(home)
    for top in OLD_TOPS:
        src = os.path.join(root, top)
        if os.path.lexists(src):
            done["moved"].append((top, sum(len(names) for _, _, names in os.walk(src))))
            os.rename(src, os.path.join(home, top))
    for suffix in ("", ".new"):                    # the task file in effect, and a version of it waiting to be merged
        src = os.path.join(home, *OLD_TASK) + suffix
        if os.path.isfile(src):
            os.rename(src, os.path.join(home, OLD_TASK[1] + suffix))
            done["task_file"] = "/".join(OLD_TASK)
    if os.path.isfile(os.path.join(root, ROOT_TASK)):       # in the backup; a project keeps the one init writes
        os.remove(os.path.join(root, ROOT_TASK))
        done["root_task"] = True

    files = {new_path(key): digest for key, digest in (m.get("files") or {}).items()}
    pending = [new_path(key) for key in m.get("pending_new") or []]
    done["keys"] = sum(1 for key in m.get("files") or {} if new_path(key) != key)
    done["pending"] = sum(1 for key in m.get("pending_new") or [] if new_path(key) != key)
    done["task_paths"] = task_paths(os.path.join(home, OLD_TASK[1]), files)

    sent, changed = sent_dir(root), 0
    for name in sorted(os.listdir(sent)) if os.path.isdir(sent) else []:
        if not name.endswith(".json"):
            continue
        rec = ledger_core.load_json(os.path.join(sent, name))
        if not isinstance(rec, dict):
            done["unread"].append(name)
            continue
        hits = 0
        for holder, key, label in path_values(rec):
            if new_path(holder[key]) != holder[key]:
                holder[key] = new_path(holder[key])
                done["values"][label] += 1
                hits += 1
        done["others"] += [(name, label, value) for label, value in other_old_paths(rec)]
        if hits:
            ledger_core.save_json(os.path.join(sent, name), rec)
            changed += 1
    done["receipts"] = changed
    done["todos"] = todo_drafts(root)
    done["edits"] = edit_records(root)
    done["memory_files"], done["memory"], done["memory_left"] = memories(root)

    after = stored_paths(root)
    lost = [b for b, a in zip(before, after) if a["path"] != new_path(b["path"]) or b["found"] and not a["found"]]
    if lost or len(after) != len(before):
        raise setup_core.SetupError("迁移以后回执里存的路径对不上：迁移以前 %d 个，以后 %d 个，其中 %d 个原来找得到、现在找不到%s。脚本没料到这种写法，不往下做：把这一行原样报给插件的维护者" % (
            len(before), len(after), len(lost), "（比如 %s 里的 %s）" % (lost[0]["file"], lost[0]["path"]) if lost else ""))
    regs = [a for a in after if a["registration"]]
    done.update(paths=len(after), gone_before=sum(1 for b in before if not b["found"]),
                registrations=len(regs), registrations_found=sum(1 for a in regs if a["found"]))
    record = {"migrated_at": pool.stamp(), "from_plugin_version": m.get("plugin_version"), "moved": [top for top, _ in done["moved"]],
              "receipts": changed, "receipt_paths": sum(done["values"].values()), "manifest_keys": done["keys"] + done["pending"],
              "memory_places": done["memory"]}
    pool.save_json(marker(root), record)
    m.update(files=files, pending_new=pending)
    if done["renamed"]:                                # the init that follows enables what was enabled, under today's ids
        m["sequences"] = list(dict.fromkeys(RENAMED.get(s, s) for s in enabled))
    pool.save_json(manifest_path(root), m)             # as setup_core.dump_json writes it; in one step
    return done


RULES_COPY = ".claude/solo-lab/orgspec/"          # the project's copy of the rules, the terms and the contract


def runs_the_project(rel):
    """Is this one of the files a project runs by: a hook script or its policy, the confirmation rules, a script
    the sessions call, the copy of the rules those scripts read? Their versions until 1.1.7 read and write the
    five directories at the project's root. And the rules of 1.1.7 name a sequence by an id the scripts of today
    do not know: with rules.json left as it was, notify.py send stopped on that id, after a run that had ended
    on 迁移完成."""
    return (rel in setup_core.HOOK_CODE + setup_core.GUARD_PAIR + (".claude/settings.json",)
            or rel.startswith((".claude/solo-lab/bin/", RULES_COPY)))


def held_back(acts, command):
    """Why the init after the move would leave the project running by files of the old layout; None when it
    would not. acts: what that init does, worked out on the copy. A file that is not as the last init wrote it
    is never written over: the new version goes beside it as .new, and the files that go with it are held back
    too. In an upgrade the new rules just wait to be merged. After a move the old hooks read an inbox that is
    gone and protect paths where nothing lies any more, and the run ended on 迁移完成 all the same.
    CLAUDE.md, a role or a file of the organisation left as .new stops nothing: it is listed, as in any init.
    command: this preview as a command line that runs from any directory. Of the three ways out the last is to
    move the file out of the project. With a hook script or policy.json gone, the hook that settings.json names
    ends on exit code 2, which turns down every tool call of a session in this directory: the session that was
    told to run the preview again could not. So where such a file is among them, the two commands are printed
    for the researcher's terminal."""
    mine = [(kind, rel) for kind, rel, _ in acts if kind in ("new", "pending", "paired") and runs_the_project(rel)]
    if not mine:
        return None
    changed, paired = [rel for kind, rel in mine if kind != "paired"], [rel for kind, rel in mine if kind == "paired"]
    text = ("hook、确认规则、脚本或规则副本里有 %d 个文件和上次 init 生成的不一样（本地改过，或者上次升级的 .new 还没合并），init 不覆盖，新版只能写成 .new，不迁移：%s。%s"
            "旧版的 hook、确认规则和脚本按项目根目录的旧路径工作，目录搬进 %s/ 以后对不上：留言进了新的收件箱，旧 hook 读不到；签字文档和任务文件换了位置，旧规则管不到。"
            "规则副本（%s 下的文件）留着旧版的，新脚本读到的序列标识还是旧的，会直接报错。"
            "项目没有动，没有备份，也没有搬目录。请研究员在 Claude 以外的终端里把这 %d 个文件改回上次 init 生成的样子，本地改动另存到项目目录以外，迁移完再合并；"
            "旁边有 .new 的，那份就是上次生成的，换上它。改不回去的，把文件连同它的 .new 挪到项目目录以外，迁移时照新版新建。" % (
                len(changed), "、".join(changed), "配套的 %d 个跟着也写成 .new，它们不用动：%s。" % (len(paired), "、".join(paired)) if paired else "",
                HOME, RULES_COPY, len(changed)))
    if not any(rel.startswith(".claude/hooks/") for rel in changed):
        return text + "处理完由跑这条命令的会话重跑预览。"
    return text + ("挪走的是 .claude/hooks/ 下的脚本或 policy.json 时，这个目录里的会话在迁移做完以前不能用，预览和 --apply 由研究员在挪文件的那个终端里自己跑，"
                   "先跑第一条，核对后跑第二条：\n  %s\n  %s --apply\n没挪这些文件的，处理完由跑这条命令的会话重跑预览。" % (command, command))


def sorted_patterns(paths):
    """The path patterns of a task file by what they point at (`whose`): {"ours", "both", "theirs"}, each a list
    of (the pattern as written, the same after the move). A pattern that does not point into the five
    directories is in none of them."""
    out = {"ours": [], "both": [], "theirs": []}
    for p in paths:
        bare = p if isinstance(p, str) else ""
        while bare.startswith("./"):
            bare = bare[2:]
        kind = whose(bare)
        if kind:
            out[kind].append((p, new_path(bare)))
    return out


def task_paths(path, files):
    """The task file's editable and protected paths that point at the plugin's files in the five directories,
    written as they are now: the hook holds a file against them, and a pattern left at the root would protect
    nothing. A pattern in place of the name at the top (all of one directory, say) may take in the project's own
    files as well: it stays, and the same pattern inside HOME is added after it. One that points at the
    project's own files stays as it is: rewritten, it took the read-only rule off an evaluation set that was
    moved back to where it was.
    Returns {"moved": how many were rewritten, "both": [(as written, added)], "left": [as written]}. The
    manifest's hash follows when the file was as init wrote it, so that init still updates it."""
    done = {"moved": 0, "both": [], "left": []}
    try:
        text = setup_core.read_text(path)
        raw = json.loads(text)
    except (OSError, ValueError):
        return done
    for key in ("editable_paths", "protected_paths"):
        paths = raw.get(key) if isinstance(raw, dict) else None
        if not isinstance(paths, list):
            continue
        kinds = sorted_patterns(paths)
        ours, both = dict(kinds["ours"]), dict(kinds["both"])
        fresh = []
        for p in paths:
            mine = isinstance(p, str)
            fresh.append(ours[p] if mine and p in ours else p)
            if mine and p in both and both[p] not in paths + fresh:
                fresh.append(both[p])
        raw[key] = fresh
        done["moved"] += len(kinds["ours"])
        done["both"] += kinds["both"]
        done["left"] += [p for p, _ in kinds["theirs"]]
    if done["moved"] or done["both"]:
        rel, changed = "%s/%s" % (HOME, OLD_TASK[1]), setup_core.dump_json(raw)
        with open(path, "w", encoding="utf-8") as f:
            f.write(changed)
        if files.get(rel) == setup_core.sha256(text):
            files[rel] = setup_core.sha256(changed)
    return done


def given_task_notes(path):
    """What an init says of a task file given with --task whose editable and protected paths still point where
    the five directories were: that file is the researcher's to change, so they are named and not rewritten.
    Two kinds, and what to do with them differs: those that need HOME in front, and those that point at the
    project's own files and need nothing."""
    try:
        raw = json.loads(setup_core.read_text(path))
    except (OSError, ValueError):
        return []
    kinds = sorted_patterns([p for key in ("editable_paths", "protected_paths") for p in ((raw.get(key) if isinstance(raw, dict) else None) or [])])
    old, both, left = [p for p, _ in kinds["ours"] + kinds["both"]], [p for p, _ in kinds["both"]], [p for p, _ in kinds["theirs"]]
    notes = []
    if old:
        notes.append("提醒：--task 的任务文件里有 %d 条路径还指向搬走的目录（%s）。搬完以后它们管不到 %s/ 里的文件：要继续管，前面加上 %s/ 再传%s。" % (
            len(old), "、".join(old[:6]), HOME, HOME,
            "；其中 %s 的第二段是通配符，项目自己的文件也可能管到，原样的一条留着，带前缀的另加一条" % "、".join(both) if both else ""))
    if left:
        notes.append("提醒：--task 的任务文件里%s有 %d 条路径指向项目自己的文件（%s），不是插件建的，不用加 %s/：迁移完把文件挪回原处的，这几条照旧管得到；"
                     "留在别处的，挪到哪就改成哪。" % ("另" if old else "", len(left), "、".join(left), HOME))
    return notes


def todo_drafts(root):
    """A 研究员待办 that is not on Feishu yet keeps the path of its background draft in pool.json. No script reads
    it back; it is rewritten all the same, so that no state file names a place that is gone."""
    def stale(table):
        return [t for t in table.get("todos") or [] if isinstance(t, dict) and isinstance(t.get("draft"), str)
                and new_path(t["draft"]) != t["draft"]]
    table, ok = pool.load(root)
    if not ok or not stale(table):
        return 0
    with pool.locked(root) as table:
        hits = stale(table)
        for t in hits:
            t["draft"] = new_path(t["draft"])
    return len(hits)


def edit_records(root):
    """The guard reminds two sessions that changed one file within 30 minutes, from .claude/state/edits.json,
    whose keys are paths from the project's root. The records of files that moved are dropped: how many."""
    path = os.path.join(pool.state_dir(root), "edits.json")
    if not os.path.isfile(path):
        return 0
    with open(path + ".lock", "a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            edits = pool.load_json(path, {})
            gone = [k for k in edits if new_path(k) != k or k == ROOT_TASK] if isinstance(edits, dict) else []
            if gone:
                pool.save_json(path, {k: v for k, v in edits.items() if k not in gone})
            return len(gone)
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def memories(root):
    """(files changed, places changed, [(file, path)] left as they are) under .claude/agent-memory: a +1 reads
    its memory before it starts, and a path it wrote down there is one it goes back to."""
    files, places, left = 0, 0, []
    folder = os.path.join(root, ".claude", "agent-memory")
    for base, dirs, names in os.walk(folder):
        dirs.sort()
        for name in sorted(names):
            path = os.path.join(base, name)
            try:
                with open(path, encoding="utf-8", newline="") as f:
                    text = f.read()
            except (UnicodeDecodeError, OSError):
                continue
            fresh, count, kept = memory_text(text)
            left += [(os.path.relpath(path, folder).replace(os.sep, "/"), p) for p in kept]
            if count:
                with open(path, "w", encoding="utf-8", newline="") as f:
                    f.write(fresh)
                files, places = files + 1, places + count
    return files, places, left


def lines(done, given=False):
    """What a migration did, or what its preview would do: the table of old and new paths, then the counts.
    given: a task file was handed in with --task. The init that follows puts it in place of the one in effect, so
    what was rewritten in that one is not said: read as done, none of it was in the files the run left. What the
    file that was handed in needs is said by given_task_notes."""
    out = ["迁移：1.1.7 以前放在项目根目录的组织文件收进 %s/。新旧路径对照：" % HOME]
    out += ["  %s/ → %s/%s/（%d 个文件）" % (top, HOME, top, count) for top, count in done["moved"]]
    if done["task_file"]:
        out.append("  %s → %s" % (done["task_file"], new_path(done["task_file"])))
    if done["root_task"]:
        out.append("  %s → 删掉，备份里留着。项目里只留 %s 这一份：要改设置，把它复制到项目目录以外改好，再用 --task 传给 init" % (
            ROOT_TASK, new_path("/".join(OLD_TASK))))
    out.append("  不搬：CLAUDE.md、.claude/、.env、runs/ 和项目自己的其他目录。")
    out.append("  飞书文档的正文、写入日志、会话记录和 runs/ 里提到旧路径的文字没有改，照这张表找。")
    values = "、".join("%s %d" % kv for kv in sorted(done["values"].items()))
    out.append("改写：回执 %d 份里的路径 %d 个%s；manifest 的键 %d 个%s；项目记忆 %d 个文件里 %d 处。" % (
        done["receipts"], sum(done["values"].values()), "（%s）" % values if values else "",
        done["keys"] + done["pending"], "，其中待合并的 %d 个" % done["pending"] if done["pending"] else "",
        done["memory_files"], done["memory"]))
    if done["renamed"]:
        out.append("序列：manifest 记的启用序列里 %s，1.1.8 改了标识；接下来的初始化照改好的启用。" % "、".join("%s 换成 %s" % pair for pair in done["renamed"]))
    task = {"moved": 0, "both": [], "left": []} if given else done["task_paths"]
    more = [text % n for text, n in (("任务文件里指向这五个目录的路径 %d 条", task["moved"]), ("研究员待办的草稿路径 %d 个", done["todos"])) if n]
    if more:
        out.append("另外改写：%s。" % "，".join(more))
    if task["both"]:
        out.append("任务文件里有 %d 条路径的第二段是通配符，插件搬走的文件和项目自己的文件都可能管到，原样的一条留着，带 %s/ 的另加了一条：%s。" % (
            len(task["both"]), HOME, "、".join("%s 加 %s" % pair for pair in task["both"])))
    if task["left"]:
        out.append("任务文件里有 %d 条路径指向项目自己的文件（不是插件建的），没有改：%s。迁移完把文件挪回原处的，这几条照旧管得到；"
                   "留在别处的，挪到哪就改成哪：把 %s 复制到项目目录以外改好，用 --task 传给 init。" % (
                       len(task["left"]), "、".join(task["left"]), new_path("/".join(OLD_TASK))))
    if done["memory_left"]:
        out.append("项目记忆里有 %d 处路径指向项目自己的文件（不是插件建的），没有改：%s。文件挪回原处的不用动；留在别处的，挪到哪就改成哪。" % (
            len(done["memory_left"]), "、".join("%s 里的 %s" % row for row in done["memory_left"])))
    if done["edits"]:
        out.append("清掉 30 分钟内的编辑记录 %d 条（记的是搬走的文件）。" % done["edits"])
    out.append("核对：回执里存的路径 %d 个，迁移以前找得到的 %d 个，迁移以后找不到 0 个%s。登记回执 %d 份，草稿找得到 %d 份。" % (
        done["paths"], done["paths"] - done["gone_before"],
        "；另外 %d 个迁移以前就找不到（草稿删了或者挪了），路径照样改写" % done["gone_before"] if done["gone_before"] else "",
        done["registrations"], done["registrations_found"]))
    if done["others"]:
        out.append("提醒：回执里另有 %d 个值像旧路径，不在存路径的键（%s）里，没有改：%s。" % (
            len(done["others"]), "、".join(PATH_KEYS), "；".join("%s 的 %s=%s" % row for row in done["others"][:5])))
    if done["unread"]:
        out.append("提醒：%d 份回执不是 JSON 对象，没有动：%s。" % (len(done["unread"]), "、".join(done["unread"][:5])))
    return out


# ------------------------------------------------- after a migration
def residue(root):
    """The plugin's own files back at the root of a project that was migrated, by name: drafts under a
    sequence's directory, receipts, the three signed documents, the four files of the organisation, inboxes, the
    Feishu IDs. A session that still has the old paths in its context writes there with a shell command, which
    the guard does not see, and so does a process started before the migration. Other files in directories of
    these names are the project's own and are not looked at; a project that was never migrated is not either."""
    if not project_paths.migrated(root):
        return []
    found = []
    drafts = os.path.join(root, project_paths.HOME, "packages", "drafts")
    for seq in sorted(os.listdir(drafts)) if os.path.isdir(drafts) else []:
        for base, _, names in os.walk(os.path.join(root, *OLD_DRAFTS, seq)):
            found += [os.path.relpath(os.path.join(base, n), root) for n in names if not n.startswith(".")]
    for parts, end in ((OLD_SENT, ".json"), ((OLD_INBOX,), ".jsonl")):
        folder = os.path.join(root, *parts)
        found += [os.path.join(*parts, n) for n in (os.listdir(folder) if os.path.isdir(folder) else [])
                  if n.endswith(end) and os.path.isfile(os.path.join(folder, n))]
    for top, names in OLD_FILES.items():
        found += [os.path.join(top, n) for n in names if os.path.isfile(os.path.join(root, top, n))]
    return sorted(found)
