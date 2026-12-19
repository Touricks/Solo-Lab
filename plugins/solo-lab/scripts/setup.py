#!/usr/bin/env python3
"""Initialise a project directory for the agent organisation (the plugin's init step).

    python3.12 -I scripts/setup.py announce --target DIR [--name NAME | --task task.json] [--sequences ...]
    python3.12 -I scripts/setup.py init --target DIR [--task task.json] [--sequences product,alg,...] [--apply]
    python3.12 -I scripts/setup.py init --target DIR --migrate [--task task.json] [--apply]
    python3.12 -I scripts/setup.py trust-wait --target DIR
    python3.12 -I scripts/setup.py login [--wait]
    python3.12 -I scripts/setup.py env --target DIR [--apply]

What the project should look like is setup_core.py's. The checks are check.py (precheck, check), the binding
to the Feishu space is space.py (feishu, template), the list of sessions to open is pool.py open.

announce says what an initialisation is about to create: the project space and the knowledge
space by name, the knowledge-base nodes, the sessions and the files in the project directory (1.2.0:
no research task, the first one is opened when the researcher tells the entry what to do), and what he
is to do on the way (1.2.0: the click that trusts the directory before the pool, where init will wait for it).
It reads local files only and writes nothing.

init renders agents, project settings (permissions and hooks), CLAUDE.md, .solo-lab/org/,
.solo-lab/packages/, .solo-lab/inbox/, .solo-lab/spec/ and a copy of the plugin's scripts and rules into
.claude/solo-lab/. Without --apply it only previews. Existing files are never
overwritten: a different version goes next to them as <file>.new. Running it
twice with the same inputs writes nothing. In a directory that was initialised
before, init without --task goes by the task file in effect, the one the last
init wrote into the project (.solo-lab/task.json)
(1.1.8: the task file the project was first set up from may have fallen behind,
and an upgrade run from it took the read-only paths off the evaluation set).
The sequences are the ones enabled then unless --sequences names them, with --task
or without: a changed task file is no wish for more sequences.

init --migrate moves a project of the layout until 1.1.7 (the five directories at the project's root, two
task files) into .solo-lab/ and goes on with the init in the same process: what it does is migrate.py's. A project
of that layout is refused by init without it, preview and --apply alike, and nothing is written. announce
refuses it too. 1.2.0 upgrades no project of 1.1.x: init and announce refuse one bound for an older contract,
in either layout and before anything else (setup_core.old_project).

Every role runs as a desktop session the researcher can see (the session pool): init adds
the pool hooks and .claude/solo-lab/pool-plan.json. A task file may say "mode": "pool"; any
other mode is refused.

trust-wait is run before the pool is opened in a directory that waits for the researcher's trust (init wrote the
plugin's hooks into it for the first time): it waits until 6 minutes have passed since .claude/settings.json last
changed (a merge by mv counts), then says that the initialising session stops and leaves the researcher the
guidance message. 1.2.0: until then init itself stopped right after it wrote the hooks, before the Feishu space
was made.

login starts a device-code login of the command-line tool whose login is gone and prints a
QR code and a link for the researcher; --wait reads the login back. No device code, password
or token is printed. env writes the links of the project space and the knowledge space into
the project's .env and touches no other line of it.
Python 3.12 standard library only (1.0.12: until then 3.9, the python3 macOS ships).
"""
import argparse
import contextlib
import datetime
import difflib
import io
import json
import os
import re
import shlex
import shutil
import stat
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import orgspec  # noqa: E402
import setup_core  # noqa: E402
import project_paths  # noqa: E402
import migrate  # noqa: E402
import pool  # noqa: E402

def load_task(path):
    return setup_core.load_task(path)


def project_dir(path):
    """The directory to initialise, as an absolute path: not the home directory, not the root."""
    target = os.path.abspath(path)
    if os.path.realpath(target) in (os.path.realpath(os.path.expanduser("~")), os.path.realpath(os.sep)):
        raise setup_core.SetupError("不在家目录或根目录里初始化：换一个只放这个项目的目录")
    return target


# what init writes into the project directory, by top-level name
LOCAL_TOPS = ("CLAUDE.md", ".claude/", "%s/" % project_paths.HOME)      # 1.1.8: runs/ is the sessions' own, init makes none
TASK_IN_EFFECT = ".solo-lab/task.json"      # the task file init writes into the project: what its policy and texts came from
FROM_EFFECT = "任务文件：没写 --task，照这个目录上次初始化生效的 %s%%s。" % TASK_IN_EFFECT
SAME_SEQUENCES = "；启用的序列也照上次的"
KEPT_SEQUENCES = "启用的序列：没写 --sequences，照这个目录上次初始化启用的 %s。"
FEWER_SEQUENCES = "启用的序列：--sequences 里没有上次启用的 %s，这次不再启用。要留着的，也写进 --sequences。"
NOT_YET = "这个目录还没初始化过，没有生效的任务文件：第一次初始化用 --task 指明任务文件"
PREVIEW = "这是预览，没有写任何文件。"


class SaidOnStderr(setup_core.SetupError):
    """An error that was written to stderr where it was raised: main does not write it there a second time."""


gone = None                                        # the stdout whose reader went away, once one has


def emit(text=""):
    """Print, and take a reader that went away (init ... | head) for what it is: no failure of the command. The
    lines of a run that has changed the project go through here, and what is said of one that failed.
    stdout then points nowhere, so that the flush when Python ends does not turn the exit code either.
    Returns whether the text was written. False from the first line that was not: what is printed after that
    goes nowhere, so nothing more is tried. False too where there is no stdout (closed before the command
    started, >&-): this raised until the review of 1.1.8, after the backup of a migration was made. main goes
    by the answer when it has an error to say."""
    global gone
    out = sys.stdout
    if out is None or out is gone:
        return False
    try:
        print(text)
        out.flush()
        return True
    except BrokenPipeError:
        reader_gone(out)
        return False


def reader_gone(out):
    """The reader of this stdout went away: remember it, and point the descriptor nowhere, so that what is still
    buffered does not raise again when Python ends and turn the exit code."""
    global gone
    gone = out
    try:
        fd = out.fileno()
    except (AttributeError, OSError, ValueError):
        return
    null = os.open(os.devnull, os.O_WRONLY)
    os.dup2(null, fd)
    os.close(null)


def previewed(show):
    """Print a preview. A reader that went away while it was printed (init ... | head) is no failure of it:
    nothing was to be written, and the lines that were read are the ones the reader wanted. Left to main, this
    was said as an error on stderr after the review of 1.1.8 had errors go there when stdout is gone, and a
    preview that had gone well read as one that had not."""
    try:
        show()
        if sys.stdout is not None:                     # what is left in the buffer too, here where the error is caught:
            sys.stdout.flush()                         # written as Python ended, it turned the exit code to 120
    except BrokenPipeError:
        reader_gone(sys.stdout)


def tell(said):
    """Print in one piece what a run kept back while it was writing to the project."""
    if said.getvalue().strip():
        emit(said.getvalue().rstrip("\n"))


def in_effect(target):
    """The task file a directory that was initialised before goes by when a command names none: the one init
    wrote into it. None for a directory that was not initialised."""
    known = os.path.join(target, *TASK_IN_EFFECT.split("/"))
    return known if os.path.isfile(known) else None


def enabled_before(target):
    """The sequences the last init enabled here, as --sequences takes them, from the manifest; None for a
    directory that was not initialised, where every sequence is enabled. A command goes by them whenever
    --sequences names none. Until the review of 1.1.8 only one without --task did: a project of two sequences
    that was given a changed task file, which is how a setting is changed, came out with all seven."""
    return ",".join(setup_core.enabled_sequences(target) or []) or None


def announce(target, name=None, task_path=None, seq_arg=None):
    """`setup.py announce`: what the researcher's opening sentence lets this initialisation create,
    said once before anything is made. The counts come from the rules and the pool plan, the names
    from the task file when there is one, else from the project's name. Reads local files only.
    A project that was not migrated is refused as init refuses it: taken for a directory nobody initialised,
    it was told a list of spaces and sessions to create anew. A project bound by 1.1.x is refused before that (1.2.0)."""
    old = setup_core.old_project(target)
    if old:
        raise setup_core.SetupError(old)
    stale = setup_core.old_layout_keys(target)
    if stale:
        raise setup_core.SetupError(setup_core.not_migrated(stale))
    spec = orgspec.OrgSpec()
    known = in_effect(target)
    again = not task_path and bool(known)
    if task_path or again:                         # initialised before and no file named: the settings it was initialised with
        task = load_task(task_path or known)
        seq_arg = seq_arg or enabled_before(target)
    else:
        setup_core.refuse_other_runtime(target)
        name = (name or "").strip()
        if not name:                               # a directory's name is no project's name: it may not follow any rule
            raise setup_core.SetupError("还没有项目名：先问研究员这个项目叫什么，再用 --name 传进来。研究员只说了飞书项目空间或知识空间的名字的，"
                             "就用那个名字。它会用作项目名、两个空间的名字和会话标题的前缀，不拿目录名代替")
        task = setup_core.parse_task({"name": name, "description": "待立项访谈补充", "feishu": {"meegle_space": name}})
    setup_core.refuse_other_runtime(target)
    seqs = setup_core.pick_sequences(spec, seq_arg)
    policy = setup_core.build_policy(spec, task, seqs)
    setup_core.settle_later(spec, task, seqs, own=again)
    ids = setup_core.load_ids(target)
    plan = setup_core.pool_plan(spec, task, policy, seqs, ids)
    later = "、".join(spec.term("seq", s) for s in task["pool"]["later"])
    rounds = len(plan["rounds"])
    asks = []
    if rounds == 2:
        asks.append("会话分 2 轮开，第 1 轮开完回一句“%s”" % setup_core.RESUME_WORDS)
    elif rounds > 2:
        asks.append("会话分 %d 轮开，每两轮之间回一句“%s”，共 %d 次" % (rounds, setup_core.RESUME_WORDS, rounds - 1))
    asks.append("飞书命令行的登录失效时扫码")
    if not setup_core.has_plugin_hooks(target) or pool.trust_pending(target):   # init will wait for his trust (I1)
        asks.append("开池之前点一次引导消息 %s，在弹出的 Trust this workspace? 上点 Trust workspace（默认选中的是 Cancel），"
                    "信任这个目录" % setup_core.GUIDANCE)
    asks.append("应用弹出确认框时点一下")
    print("把下面的清单原样发给研究员，一个字不改；发出去以后再运行下一条命令。")
    print("")
    print("\n".join([
        "将要新建（已经有的直接沿用，不重复建）：",
        "- 飞书项目空间 1 个：%s，用模板创建" % setup_core.space_names(task, ids)[0],
        "- 飞书知识空间 1 个：%s" % setup_core.space_names(task, ids)[1],
        "- 知识库节点 %d 个" % len(spec.node_keys(seqs)),
        "- 桌面会话 %d 个%s，侧栏分区 1 个：%s" % (plan["total"], "（%s只开 +1）" % later if later else "", plan["label"]),
        "- 项目目录 %s 里的 %s，以及 .env 里的两行链接" % (target, "、".join(LOCAL_TOPS)),
        "中途要你做的：%s。" % "；".join(asks),
        "权限模式：本会话用 auto 模式时，开池不用你点。用 bypass 模式时，应用每开一个会话都要你点一次确认，这个池共 %d 次。" % plan["total"],
        "新建以外的动作（删除、覆盖、改已有的对象、改分享权限）会先停下问你。"]))
    if again:
        print("这个目录已经初始化过：名字和会话数照它的 %s。" % TASK_IN_EFFECT)
    return 0


LABELS = {"create": "新建", "same": "相同，跳过", "chmod": "补可执行权限", "update": "更新（上次生成后没人改过）",
          "new": "本地改过，新版本写 .new", "paired": "和改过的那个文件配套，新版本也写 .new",
          "pending": "内容不同，.new 已存在", "kept": "已有，研究员维护，不动",
          "regen": "更新（照空间快照和现在的规则重新生成）"}


def manifest_text(plan, acts):
    m = dict(plan.manifest)
    m["pending_new"] = sorted(rel for kind, rel, _ in acts if kind in ("new", "pending", "paired"))
    files = dict(m["files"])
    for kind, rel, current in acts:                  # a paired file keeps its old hash: once its partner is
        if kind == "paired" and current is not None:  # merged, the next init updates it in place
            files[rel] = setup_core.sha256(current)
    m["files"] = files
    return setup_core.dump_json(m)


def report(target, plan, acts, apply, at=None, head=True, brief=False, held=False):
    """What an init changes in target. at: the directory the plan was held against when that is not target
    itself but a copy of it (the preview of init --migrate), whose hook and policy are then the ones read.
    brief: the run was previewed (init --migrate --apply), so of the files only those left to be merged are
    named, and no diff is shown; the notes and the totals stay. held: the preview of a migration that --apply
    refuses (migrate.held_back). Nothing will be left as .new there, so how to merge one is not said."""
    at = at or target
    if head:
        print("目标目录：%s" % target)
    for n in plan.notes:
        print(n)
    counts = {}
    for kind, rel, current in acts:
        counts[kind] = counts.get(kind, 0) + 1
        if kind in ("same", "kept") or brief and kind not in ("new", "pending", "paired"):
            continue
        print("  [%s] %s" % (LABELS[kind], rel))
        if kind in ("new", "update", "paired", "regen") and not brief:
            diff = difflib.unified_diff((current or "").splitlines(True), plan.files[rel][0].splitlines(True),
                                        rel, rel + ".new", n=1)
            print("".join("      " + line for line in list(diff)[:60]), end="")     # print: nothing where there is no stdout
    print("合计：" + "，".join("%s %d" % (LABELS[k], v) for k, v in sorted(counts.items())))
    paired = set() if held else {rel for kind, rel, _ in acts if kind == "paired"}
    if paired.intersection(setup_core.HOOK_CODE):
        print("提醒：.claude/hooks/ 下的 hook 脚本共用 pool.py，要换就一起换：本地改过的那个合并好，其余几个 .new 一起换上，再重跑 init；"
              "只换一部分，新旧脚本混着跑，收件箱的 hook 可能每一轮都出错。")
    on_disk = setup_core.disk_policy_version(at)
    if paired.intersection(setup_core.GUARD_PAIR) and on_disk is not None and on_disk != setup_core.POLICY_VERSION:
        print("提醒：guard.py 和 policy.json 要成对更新。两个 .new 一起合并以后再重跑 init；只合并 guard.py.new，hook 会全部拒绝；"
              "只合并 policy.json.new，旧 guard 会按新规则跑，部分硬规则悄悄变样。")
    problem = setup_core.pair_problem(at)
    if problem:
        print("提醒：" + problem)
    if not apply:
        print(PREVIEW + ("加 --apply 会被拒绝：先照开头说的处理，再重跑预览。" if held else "加 --apply 才会写。"))


def apply_plan(target, plan, acts):
    written = 0
    for kind, rel, _ in acts:
        path = os.path.join(target, rel)
        if kind in ("create", "new", "update", "paired", "regen"):
            content, executable, _ = plan.files[rel]
            dest = path + ".new" if kind in ("new", "paired") else path
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "w", encoding="utf-8") as fh:
                fh.write(content)
            if executable:
                os.chmod(dest, os.stat(dest).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
            written += 1
        elif kind == "chmod":
            os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
            written += 1
    mpath = os.path.join(target, ".claude", "solo-lab", "manifest.json")
    text = manifest_text(plan, acts)
    if not (os.path.isfile(mpath) and setup_core.read_text(mpath) == text):
        os.makedirs(os.path.dirname(mpath), exist_ok=True)
        with open(mpath, "w", encoding="utf-8") as fh:
            fh.write(text)
        written += 1
    print("已写入 %d 处。" % written)
    return written


def plan_for(target, task_arg, seq_arg):
    """(plan, what it changes) of an init in target. With no task file named, the one in effect (1.1.8: an
    upgrade goes by what is in effect). With no sequences named, the ones the last init enabled, whether a
    task file is named or not; every sequence in a directory that was not initialised. Sequences that are named
    are the whole list, not ones to add: those enabled before and not named now are said by name, since a run
    that followed one error after another to "--sequences product,pmo,quality" dropped a fourth without a word."""
    task_path = task_arg or in_effect(target)
    if not task_path:
        raise setup_core.SetupError(NOT_YET)
    before = enabled_before(target)
    plan = setup_core.build_plan(target, task_path, seq_arg or before, own=not task_arg)
    head = []
    if not task_arg:
        head.append(FROM_EFFECT % ("" if seq_arg else SAME_SEQUENCES))
    elif before and not seq_arg:
        head.append(KEPT_SEQUENCES % before.replace(",", "、"))
    dropped = [s for s in (before or "").split(",") if s and s not in plan.manifest["sequences"]] if seq_arg else []
    if dropped:
        head.append(FEWER_SEQUENCES % "、".join(dropped))
    plan.notes[:0] = head
    return plan, setup_core.actions_for(target, plan)


def init_cmd(target, task_arg, seq_arg, apply, migrating=False):
    """`setup.py init`. A project still in the layout until 1.1.7 is moved first when --migrate says so, and is
    refused otherwise, before anything is read or written: this refusal stays when --migrate is gone.
    With --apply nothing is printed until the files are written, as in a migration: what there is to say is kept
    and said afterwards, in one piece, to a reader that may have gone. Printed as it went, the diffs of an
    upgrade filled the pipe of `init --apply | head`, the error that came back ended the run before a file was
    written, and nothing on the screen or in the exit code of the pipe said so. All of it is still said, the
    files and their diffs too: the skill runs --apply without a preview, and this is the one place they show.
    1.2.0 upgrades no project of 1.1.x: one bound for an older contract is refused first, in either layout, before
    anything is read or written and before a migration's rehearsal; it would come out half upgraded."""
    old = setup_core.old_project(target)
    if old:
        raise setup_core.SetupError(old)
    if migrating and migrate.due(target):
        return migrate_then_init(target, task_arg, seq_arg, apply)
    stale = setup_core.old_layout_keys(target)
    if stale:
        raise setup_core.SetupError(setup_core.not_migrated(stale))
    plan, acts = plan_for(target, task_arg, seq_arg)
    if migrating:
        plan.notes.insert(0, "布局：这个项目已经在 %s/ 里，没有要迁的；下面照常初始化。" % project_paths.HOME)
    if not apply:
        previewed(lambda: report(target, plan, acts, False))
        return 0
    said = io.StringIO()
    try:
        with contextlib.redirect_stdout(said):
            report(target, plan, acts, True)
            if not setup_core.has_plugin_hooks(target):    # 1.1.11: the hooks go into this directory for the first time;
                pool.await_trust(target, os.environ.get(pool.SESSION_ENV), os.environ.get(pool.DESK_ENV))  # before the files: a run
            apply_plan(target, plan, acts)                 # that fails halfway still waits (1.2.0: the stop is trust-wait's)
    finally:                                               # a run that failed: what it did until then, before the error
        tell(said)
    return 0


def migrate_then_init(target, task_arg, seq_arg, apply):
    """`setup.py init --migrate` on a project of the layout until 1.1.7: back it up, move it, rewrite what keeps
    a path (migrate.py), then the usual init, all in this one process, so that no session meets a project that
    is moved and not yet regenerated. The whole of it is tried on a copy first: that is the preview, and with
    --apply it is what stops a run that would fail before the project is touched. A run that fails after that
    puts the project back from the backup and says so, on stderr as well. The backup is never deleted here.
    A project whose hooks, confirmation rules or scripts the init would leave as they are is not moved
    (migrate.held_back): the preview says so first, --apply refuses.
    While the project is being changed nothing is printed: what there is to say is kept and said afterwards, to
    a reader that may have gone (init ... --apply | head). Printed as it went, the diff of every file filled the
    pipe, the error that came back was taken for a failed run, and a migration that was done was undone.
    This command goes when the projects in use have been migrated, not at a version number."""
    def planned(where, task):
        plan, acts = plan_for(where, task, seq_arg)
        plan.notes += migrate.given_task_notes(task) if task else []
        return plan, acts

    # this run as a command line for a terminal outside Claude, whatever directory it is in (migrate.held_back)
    command = " ".join(["%s -I" % setup_core.PYTHON, shlex.quote(os.path.abspath(__file__)), "init --target", shlex.quote(target), "--migrate"]
                       + (["--task", shlex.quote(os.path.abspath(task_arg))] if task_arg else [])
                       + (["--sequences", shlex.quote(seq_arg)] if seq_arg else []))
    with tempfile.TemporaryDirectory(prefix="solo-lab-migrate-") as tmp:
        task = None
        if task_arg:                                   # it may lie where the migration moves or deletes: read it now
            try:
                task = shutil.copyfile(task_arg, os.path.join(tmp, "task.json"))
            except OSError as e:
                raise setup_core.SetupError("读不到研究任务 %s：%s" % (task_arg, e))
        try:
            trial = migrate.rehearsal_copy(target, os.path.join(tmp, "project"))
            done = migrate.carry_out(trial)
            plan, acts = planned(trial, task)
        except setup_core.SetupError as e:
            # the sentence without the way to enable a sequence (setup_core.LaterOff): in a migration the sequences
            # are the last init's, and a list for --sequences beside "不用写 --sequences" read as two ways on
            renamed = "、".join("%s 换成 %s" % pair for pair in migrate.RENAMED.items())
            raise setup_core.SetupError("%s\n这是在项目的副本上预演时出的错，项目没有动。是任务文件的问题的话：把生效的那份 %s 复制到项目目录以外改好（pool.later 里的 %s，没启用的序列去掉），"
                                        "用 --task 传进来。启用的序列照上次的，不用写 --sequences。" % (getattr(e, "plain", e), "/".join(migrate.OLD_TASK), renamed))
        held = migrate.held_back(acts, command)
        # the file handed in takes the place of the one in effect, unless that one was changed by hand since the
        # last init: then it stays, the new one goes beside it as .new, and what the move rewrote in it is said
        given = bool(task) and not any(rel == TASK_IN_EFFECT and kind in ("new", "pending", "paired") for kind, rel, _ in acts)
        if held and apply:
            raise setup_core.SetupError(held)
        if not apply:
            def show():
                print("目标目录：%s" % target)
                if held:
                    print(held)
                for line in migrate.lines(done, given=given):
                    print(line)
                report(target, plan, acts, False, at=trial, head=False, held=bool(held))
                if not held:
                    print("加 --apply 时：先把要动的文件打包备份到项目根目录的 %s<时间>/，再搬目录、改写，接着写上面这些文件；中途出错就从备份还原。" % migrate.BACKUP)
            previewed(show)
            return 1 if held else 0
        emit("目标目录：%s" % target)
        backup, count = migrate.backup(target)
        emit("备份：%s/%s（%d 个文件）。脚本不删它，迁移确认无误以后由研究员删。" % (backup, migrate.ARCHIVE, count))
        said = io.StringIO()
        try:
            with contextlib.redirect_stdout(said):
                for line in migrate.lines(migrate.carry_out(target), given=given):
                    print(line)
                plan, acts = planned(target, task)
                report(target, plan, acts, True, head=False, brief=True)
                apply_plan(target, plan, acts)
        except BaseException as e:
            try:                                       # first of all, and before anything is said: saying it may fail too
                migrate.restore(target, backup)
                put_back, result = True, "已从备份还原：项目回到迁移以前的样子。备份留在 %s/，修好以后重跑。" % backup
            except Exception as again:
                put_back, result = False, "从备份还原也没做完（%s）：项目现在停在搬了一半的样子。请研究员照 %s/%s 手工还原，再重跑。" % (again, backup, migrate.HOWTO)
            tell(said)
            if put_back and not isinstance(e, (setup_core.SetupError, ValueError, OSError)):
                emit(result)                           # a bug or an interrupt: put back, and it still shows as what it is
                print(result, file=sys.stderr)
                raise
            print("出错：%s\n%s" % (e, result), file=sys.stderr)
            raise SaidOnStderr("%s\n%s" % (e, result))
    tell(said)
    emit("迁移完成。备份在 %s/，确认无误以后由研究员删掉；要退回迁移以前，照里面的“%s”做。" % (backup, migrate.HOWTO))
    return 0


# --------------------------------------------------------------- trust-wait
# 1.2.0 (problem 61): the guidance message comes no sooner than pool.TRUST_WAIT after the project settings were written
# (pool.settings_written; the app's cache of the old trust is why, see there). The space and the binding, which need no
# trust, use most of it, and the rest is waited here, not counted by the session. No session is opened before he has
# clicked: one started in its own directory gets no dialog, it fails.
NOT_AWAITED = "这个目录不在等研究员信任（升级、重跑，或者信任已经确认过）：不用停，也不用确认信任，直接照开池清单开。"


def trust_wait(target):
    """`setup.py trust-wait`: before the pool is opened in a directory that waits for the researcher's trust
    (pool.trust_pending), sleep out what is left of pool.TRUST_WAIT since the project settings were written, then say
    the stop and the guidance message. Nothing is waited for in a directory that does not wait for trust."""
    if not pool.trust_pending(target):
        print(NOT_AWAITED)
        return 0
    if not setup_core.has_plugin_hooks(target):        # written as settings.json.new: not in force, its time says nothing
        print("出错：项目设置 .claude/settings.json 里还没有插件的 hook，多半是写成了 settings.json.new 还没合并："
              "请研究员合并，重跑 init --apply，再运行这条命令。")
        return 2
    age = int(time.time() - pool.settings_written(target))
    wait = min(pool.TRUST_WAIT, max(0, pool.TRUST_WAIT - age))  # whole seconds, rounded so that it never falls short
    if wait:
        emit("设置文件 .claude/settings.json 写好 %d 秒。应用查信任的结果要存 5 分钟，存着的可能还是写设置以前的“已信任”，"
             "这时研究员发消息不一定弹框：先等 %d 秒，满 %d 分钟再给引导消息。" % (max(0, age), wait, pool.TRUST_WAIT // 60))
        time.sleep(wait)
    else:
        emit("设置文件 .claude/settings.json 写好已经满 %d 分钟，不用等。" % (pool.TRUST_WAIT // 60))
    emit(setup_core.MUST_STOP)
    return 0


# --------------------------------------------------------------- login
LOGIN_WAIT = 300
MEEGLE_HOSTS = {"feishu": "project.feishu.cn", "lark": "project.larksuite.com"}


def needs_login():
    """(tools whose login is gone, the meegle host this tenant uses)."""
    out = []
    code, text, _ = setup_core.run(["lark-cli", "auth", "status"])
    try:
        doc = json.loads(text)
    except ValueError:
        doc = {}
    if not setup_core.lark_user_ready(doc)[0]:
        out.append("lark-cli")
    code, _, _ = setup_core.run(["meegle", "auth", "status"])
    if code != 0:
        out.append("meegle")
    return out, MEEGLE_HOSTS.get(doc.get("brand"), MEEGLE_HOSTS["feishu"])


def login_state():
    """(a directory of this user's own under /tmp, the file of pending logins). lark-cli auth
    qrcode only writes under the current directory, /tmp or ~/files. Device codes stay in that
    file, readable by the user only, and go when the login ends."""
    d = "/tmp/solo-lab-login-%d" % os.getuid()
    try:
        os.mkdir(d, 0o700)
    except FileExistsError:
        pass
    st = os.lstat(d)
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid() or stat.S_IMODE(st.st_mode) & 0o077:
        raise setup_core.SetupError("%s 不是只有本人能读写的目录，登录用的临时文件不往里放：删掉它再重试" % d)
    return d, os.path.join(d, "pending.json")


def start_login(cli, host):
    """Start a device-code login: {url, expires_at, the codes the poll needs}. What the tool
    prints goes nowhere else."""
    if cli == "lark-cli":
        cmd, keys, links = ["lark-cli", "auth", "login", "--no-wait", "--json"], ("device_code",), ("verification_url",)
    else:
        cmd = ["meegle", "auth", "login", "--device-code", "--phase", "init", "--host", host, "--format", "json"]
        keys, links = ("device_code", "client_id"), ("verification_uri_complete", "verification_uri")
    code, out, _ = setup_core.run(cmd, 60)
    try:
        doc = json.loads(out) if code == 0 else {}
    except ValueError:
        doc = {}
    url = next((doc[k] for k in links if doc.get(k)), None) if isinstance(doc, dict) else None
    if not url or not all(doc.get(k) for k in keys):
        raise setup_core.SetupError("%s 的设备码登录没发起成（退出码 %s）：研究员在终端里运行它的 auth login 看原因" % (cli, code))
    until = datetime.datetime.now().astimezone() + datetime.timedelta(seconds=int(doc.get("expires_in") or 600))
    return dict({k: doc[k] for k in keys}, url=url, expires_at=until.isoformat(timespec="seconds"))


def poll_login(cli, info, seconds):
    """Wait for the researcher to authorise; the answer is read back from auth status, not from here."""
    if cli == "lark-cli":
        setup_core.run(["lark-cli", "auth", "login", "--device-code", info["device_code"]], seconds)
    else:
        setup_core.run(["meegle", "auth", "login", "--device-code", "--phase", "poll", "--device-code-value", info["device_code"],
             "--client-id", info["client_id"], "--expires-in", str(max(int(seconds), 5)), "--interval", "5", "--format", "json"],
            seconds + 10)


def save_pending(path, pending):
    if not pending:
        if os.path.lexists(path):
            os.remove(path)
        return
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(pending, f)


def login(wait=False, timeout=LOGIN_WAIT):
    """Log meegle and lark-cli in by device code: this starts the login and prints a QR code
    and a link for the researcher; `--wait` polls until he has authorised. The session never
    sees a password, a verification code or a token, and no device code is printed."""
    d, path = login_state()
    pending = setup_core.load_json_file(path) or {}
    left = lambda info: (datetime.datetime.fromisoformat(info["expires_at"]) - datetime.datetime.now().astimezone()).total_seconds()
    if not wait:
        need, host = needs_login()
        if not need:
            save_pending(path, {})
            print("lark-cli 和 meegle 都已登录，不用再登录。")
            return 0
        for cli in need:
            info = start_login(cli, host)
            png = os.path.join(d, "%s.png" % cli)
            code, _, _ = setup_core.run(["lark-cli", "auth", "qrcode", info["url"], "-o", png])
            info["qrcode"] = png if code == 0 and os.path.isfile(png) else None
            pending[cli] = info
            save_pending(path, pending)
            print("%s：请研究员扫码或打开链接授权，%d 分钟内有效。" % (cli, (max(left(info), 0) + 59) // 60))
            print("  二维码图片：%s" % (info["qrcode"] or "没生成出来，用链接"))
            print("  链接：%s" % info["url"])
        print("把二维码图片和链接发给研究员。他授权以后运行 setup.py login --wait，读回登录状态。")
        return 0
    if not pending:
        print("没有在等的登录：先运行 setup.py login。")
        return 2
    deadline = time.monotonic() + timeout
    for cli, info in pending.items():
        budget = min(deadline - time.monotonic(), left(info))
        if budget > 0:
            poll_login(cli, info, budget)
    still, _ = needs_login()
    code = 0
    for cli in list(pending):
        info = pending[cli]
        if cli not in still:
            print("%s：已登录。" % cli)
        elif left(info) <= 0:
            print("%s：授权超时，这次的二维码作废；重新运行 setup.py login。" % cli)
            code = 1
        else:
            print("%s：还没授权，二维码还有 %d 分钟有效；研究员授权以后再运行 setup.py login --wait。" % (cli, (left(info) + 59) // 60))
            code = 1
            continue
        if info.get("qrcode") and os.path.isfile(info["qrcode"]):
            os.remove(info["qrcode"])
        del pending[cli]
    save_pending(path, pending)
    return code


# ----------------------------------------------------------------- env
ENV_HEAD = "# solo-lab：由 .solo-lab/feishu/ids.json 生成"
ENV_HEAD_LINE = re.compile(r"^# solo-lab：由 \S*ids\.json 生成$")       # ours wherever ids.json sat: one line, not two after a migration
ENV_OURS = re.compile(r"^\s*(?:export\s+)?(?:FEISHU_PROJECT_URL|FEISHU_WIKI_URL)\s*=")


def env_text(current, values):
    """A .env with our lines set. Every other line stays as it was and where it was."""
    kept = [line for line in (current or "").split("\n") if not ENV_HEAD_LINE.match(line.strip()) and not ENV_OURS.match(line)]
    while kept and not kept[-1].strip():
        kept.pop()
    return "\n".join(kept + ([""] if kept else []) + [ENV_HEAD] + ["%s=%s" % kv for kv in values.items()]) + "\n"


def env_cmd(target, apply):
    """Write the two links into the project's .env. Only these lines are shown or changed."""
    stale = setup_core.old_layout_keys(target)
    if stale:                                      # 1.1.8: the binding of a project that was not migrated is not where it is read
        print("出错：%s" % setup_core.not_migrated(stale))
        return 1
    values, missing = setup_core.env_values(target)
    if missing:
        print("出错：%s。" % "；".join(missing))
        return 1
    current = setup_core.read_env(target)
    new = env_text(current, values)
    state = "新建" if current is None else ("相同" if new == current else "更新")
    print("[%s] .env" % state)
    for kv in values.items():
        print("  %s=%s" % kv)
    if not apply:
        print("这是预览。加 --apply 写入；.env 里的其他行不动，也不显示。")
        return 0
    if state == "新建":
        fd = os.open(os.path.join(target, ".env"), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(new)
    elif state == "更新":
        with open(os.path.join(target, ".env"), "w", encoding="utf-8", errors="surrogateescape") as f:
            f.write(new)
    print("已写入 .env。" if state != "相同" else ".env 已经是这样，没有改。")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="初始化智能体组织的项目目录")
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("announce")
    p.add_argument("--target", required=True)
    p.add_argument("--name", help="项目名，也是两个空间和会话标题前缀的默认名")
    p.add_argument("--task", help="任务文件：项目名、空间名和会话数从它读")
    p.add_argument("--sequences")
    p = sub.add_parser("init")
    p.add_argument("--target", required=True)
    p.add_argument("--task", help="任务文件；不写时读目录里上次初始化生效的 %s" % TASK_IN_EFFECT)
    p.add_argument("--sequences", help="启用的序列，逗号隔开；不写时照这个目录上次初始化启用的，没初始化过的启用全部")
    p.add_argument("--apply", action="store_true")
    p.add_argument("--migrate", action="store_true", help="先把 1.1.7 以前的布局搬进 %s/，再接着初始化；不带 --apply 时只预览" % project_paths.HOME)
    p = sub.add_parser("trust-wait")
    p.add_argument("--target", required=True)
    p = sub.add_parser("login")
    p.add_argument("--wait", action="store_true", help="研究员授权以后：等到登录完成，读回登录状态")
    p.add_argument("--timeout", type=int, default=LOGIN_WAIT, help="--wait 最多等多少秒")
    p = sub.add_parser("env")
    p.add_argument("--target", required=True)
    p.add_argument("--apply", action="store_true")
    args = ap.parse_args(argv)
    try:
        setup_core.need_python()
        if args.cmd == "announce":
            return announce(project_dir(args.target), args.name, args.task, args.sequences)
        if args.cmd == "init":
            return init_cmd(project_dir(args.target), args.task, args.sequences, args.apply, args.migrate)
        if args.cmd == "trust-wait":
            return trust_wait(project_dir(args.target))
        if args.cmd == "login":
            return login(args.wait, args.timeout)
        if args.cmd == "env":
            return env_cmd(os.path.abspath(args.target), args.apply)
    except (setup_core.SetupError, ValueError, OSError) as e:
        # An error nobody can read on stdout is said on stderr. Until the review of 1.1.8 it went with the rest
        # to a reader that had gone: `init --apply | head` wrote no file and showed nothing but the first lines.
        if not emit("出错：%s" % e) and not isinstance(e, SaidOnStderr) and sys.stderr is not None:
            try:
                print("出错：%s" % e, file=sys.stderr)
            except OSError:
                pass
        return 2
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
