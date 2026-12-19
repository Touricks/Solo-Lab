#!/usr/bin/env python3
"""The sessions an initialisation opens. Run as pool.py open, where the plugin is installed: the list comes
from what setup_core.py knows about the project.

    python3.12 -I scripts/pool.py open --target DIR [--manual]
    python3.12 -I scripts/pool.py open --target DIR --wait SECONDS [--batch N]
    python3.12 -I scripts/pool.py open --target DIR --writes [--wait SECONDS]
    python3.12 -I scripts/pool.py trust --target DIR
    python3.12 -I scripts/pool.py failed --target DIR [--add ID --name NAME [--reason R] | --done ID | --asked]

`pool.py open` prints, for the session that initialises, the +1 sessions it opens
with their titles, models and opening lines, the tree below each, and the claims so far
(read only). The desktop app runs at most five sessions at once that sessions started on
their own, and starts at most ten of them after each message from the user. So the +1s are
opened in batches, and the batches in rounds, one round per message of the researcher:
--wait SECONDS --batch N waits until batch N has claimed and its first turns are over, and
says whether the next batch may follow or the round ends there; --wait SECONDS alone waits
until every session has claimed and the first turns are over. --manual prints how
the researcher opens the top sessions by hand when that session cannot open any.
Opening the pool touches nothing in Feishu (1.1.1): the scribe's writes at init (the knowledge nodes, which
keep the tenant domain too; 1.2.0: no research task) are a step of their own, once the pool is open and the
project is bound. --writes prints what to send the scribe; --writes --wait SECONDS waits until it is done.
So a pool can be opened alone, to try the opening without creating anything in Feishu.
`pool.py trust` reads the app's log, before the pool is opened, for the researcher's trust of the
directory saved after its settings were last written, or after it went back to waiting for it (1.2.0,
trust_check). `pool.py failed` keeps the sessions opened here that the app did not start, for the one
question at hand-over (1.2.0, failed_cmd).
Python 3.12 standard library only.
"""
import datetime
import math
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import setup_core  # noqa: E402

TURN_RUNNING = ("busy", "unknown", "uncertain")       # a session whose turn is not over, as far as the hooks know
# 1.2.0 (problem 61): start_session reports a session opened even when the app could not start it; get_session shows
# it failed. Such a session is recorded (pool.py failed --add) and one of the same name opened in its place, once; at
# hand-over the researcher is asked once whether to archive them (the researcher 12-17: 交接时问一次). A session that
# failed for want of trust (TRUST_REQUIRED) says the directory is not trusted: one opened in its place, or in a later
# batch, fails the same way, so nothing more is opened until the trust is confirmed as before the pool (review 12-18).
TRUST_REQUIRED = "trust_required"
FAILED_SEEN = "state 是 failed，或者带着 error、errorCategory"
FAILED_ADD = "pool.py failed --target <项目目录> --add <会话 ID> --name <会话名> --reason <errorCategory>"
FAILED_CHECK = ("本会话开出的 %s 没认领：用 get_session 逐个看（会话 ID 是开它时返回的）。" + FAILED_SEEN + " 的是开不起来：逐个运行 "
                + FAILED_ADD + " 记下来。errorCategory 是 " + TRUST_REQUIRED + " 的是目录没受信任，再开的也一样开不起来："
                "这时不顶上，也不开下一批，照技能“开池之前”从第 1 条起再走一遍，信任确认了再照开池清单把它们各另开一个同名的。"
                "别的原因的，马上照开池清单另开一个同名的顶上（start_session、detach_session，用新返回的会话 ID "
                "运行它的 expect，新的预登记替换旧的），然后重跑这条命令。顶上的那个也开不起来的，也记下，不再开第三个。"
                "开不起来的会话不点 Try again，这时也不归档：交接时问研究员一次归不归档。")
FAILED_LEFT = ("%s 最后开出的会话已记成开不起来：不用再看。原因是 " + TRUST_REQUIRED + " 的，信任确认了再另开；"
               "另开过一次还是开不起来的，不再开，交接时列出。")
WRITES_NEXT = ("运行 pool.py open --target <项目目录> --writes，照它说的把那段话发给书记员，"
               "再运行 pool.py open --target <项目目录> --writes --wait 240。")


def unbound(target):
    """Why the scribe's writes at init cannot be done yet: the project space is not bound, or there is no
    knowledge space. None when both are there."""
    gaps = setup_core.feishu_gaps(target, setup_core.enabled_sequences(target))
    return gaps[0] if gaps and not gaps[0].startswith("知识库节点") else None


def writes_due(target):
    """The scribe's writes at init are still to do: a node is missing, or the tenant domain is not kept."""
    return bool(setup_core.scribe_gaps(target, setup_core.enabled_sequences(target)))


def after_open(target):
    """What follows a pool that is open: the scribe's writes at init when the project is bound and they are
    still to do, the check otherwise."""
    why = unbound(target)
    if why:
        return ("项目还没绑定飞书：%s。只开会话池的到此为止；要接着初始化，绑定以后做书记员的初始化写入：%s" % (why, WRITES_NEXT))
    if writes_due(target):
        return "接着做书记员的初始化写入：%s" % WRITES_NEXT
    return "书记员的初始化写入已经做过。接着运行 check.py check --target <项目目录> --live。"


def own_mode(target):
    """The permission mode the hooks recorded for the session that runs this command; None when unknown."""
    import pool
    sid = os.environ.get(pool.SESSION_ENV) or ""
    return pool.load_session(target, sid).get("permission_mode") if sid else None


def pool_checklist(target, manual=False):
    """`pool.py open`: how to open the pool, and the claims so far. Reads only."""
    import pool
    plan = setup_core.load_json_file(os.path.join(target, ".claude", "solo-lab", "pool-plan.json"))
    policy = setup_core.load_json_file(os.path.join(target, ".claude", "hooks", "policy.json")) or {}
    if not policy.get("agents") or not plan:
        print("这个项目还没有开池清单：先跑 init --apply。")
        return 2
    if plan.get("version") != setup_core.PLAN_VERSION:
        print("开池清单是旧版插件生成的：重跑 init --apply。")
        return 2
    pl, ok = pool.load(target)
    claimed = set(pl["claims"]) if ok else set()
    label, tops = plan["label"], plan["top"]
    entry = next((t for t in tops if t["role"] == policy.get("entry_role")), None)
    probe = entry if entry and entry["name"] not in claimed and pool.trust_pending(target) else None   # 1.1.11

    def tree(entry, depth=1):
        lines = []
        for child in entry["children"]:
            lines.append("   %s└ %s（%s，%s）" % ("  " * (depth - 1), child["name"], child["model"],
                                              "已认领" if child["name"] in claimed else "未认领"))
            lines += tree(child, depth + 1)
        return lines
    print("开池清单：%s（共 %d 个会话，总上限 %d）。会话标题的前缀和侧栏分区的名字：%s" % (
        plan["project"], plan["total"], plan["max_sessions"], label))
    print("会话按委托的方向开：+1 开本序列的 +0，入口开路由和书记员。+0 不开会话，+0 之间不分上下级。侧栏里谁开的就嵌在谁下面。")
    for above in setup_core.plan_entries(plan):
        for child in above["children"]:
            if setup_core.model_tier(child["model"]) > setup_core.model_tier(above["model"]) >= 0:
                print("注意：%s 的模型 %s 高于开它的 %s（%s）。会话的模型不能高于开它的会话，高出的不生效，它会沿用 %s 的模型；"
                      "要它用 %s，把任务文件 models 里 %s 的模型也调高。" % (
                          child["name"], child["model"], above["name"], above["model"], above["name"], child["model"], above["role"]))
    print("")
    if manual:
        print("手工开池（研究员的会话开不了会话时用）：")
        print("研究员在桌面应用里新建 %d 个会话（New session，目录选本项目，不开 worktree），模型照括号里的选，每个粘贴一句：" % len(tops))
        for i, top in enumerate(tops, 1):
            print("%d. %s（%s，%s）：%s" % (i, top["name"], top["model"], "已认领" if top["name"] in claimed else "未认领", top["opening"]))
            for line in tree(top):
                print(line)
            if ok and top["name"] not in claimed and any(e["name"] in claimed for e in setup_core.plan_entries({"top": top["children"]})):
                print("   它下面的会话还在，换会话时粘贴重建句：%s" % top["rebuild"])
        print("每个 +1 认领以后，照认领输出把自己的标题改成“[%s] <会话名>”，归入侧栏分区“%s”；它下面的会话跟着它走。" % (label, label))
        print("路由和书记员由入口开出，开局只认领。会话池开齐以后，书记员的初始化写入单独做：%s" % WRITES_NEXT)
    else:
        batches, rounds = plan["batches"], plan["rounds"]
        left = [e["name"] for e in setup_core.plan_entries(plan) if e["name"] not in claimed]
        if pool.mode_class(own_mode(target)) == "bypass" and left:
            # measured 2026-11-13: in bypass mode the app asks the user before every start_session, in whichever session calls it
            print("注意：本会话是 bypass 模式。这个模式下，应用对每一次开会话都要研究员点一次确认，卡片弹在发起的那个会话里：本会话开 +1、"
                  "+1 开 +0 都一样。还没开的 %d 个会话要点 %d 次；没点之前那个会话停着，--wait 会等到超时。" % (len(left), len(left)))
            if claimed:
                print("已经开出的会话也是 bypass 模式，换模式会让新旧会话之间的消息被扣下，所以接着在本会话开。开之前告诉研究员：每开一个会话，"
                      "到弹出卡片的那个会话里点一次 Allow once。")
            else:
                print("开池之前先停下，把下面两种做法原样告诉研究员，等他选：")
                print("1. 换 auto 模式：研究员在项目目录新开一个 auto 模式的会话，说“用 solo-lab 初始化这个目录”，它从开池接着做，不用点。本会话到此为止。")
                print("2. 留在本会话：接着开，每开一个会话，研究员到弹出卡片的那个会话里点一次 Allow once。")
            print("")
        if probe:
            print(PROBE_FIRST % probe["name"])
        print("研究员的会话（做初始化的这个会话）只开下面这 %d 个 +1，分 %d 批、%d 轮开%s：" % (
            len(tops), len(batches), len(rounds), "，前面先单独开第 0 批探路" if probe else ""))
        print("- 为什么分批、分轮：会话自己开出的会话（+1 开的 +0、入口开的路由和书记员），应用有两条上限，所有序列合在一起算：同时最多 %d 个在跑；"
              "研究员每发一条消息以后最多开出 %d 个。所以一批的 +1 往下开的会话合起来不超过 %d 个，等这一批的会话都认领、首轮都结束再开下一批；"
              "一轮开到 %d 个上下就停下，请研究员回一句话，再开下一轮。" % (
                  setup_core.AUTO_RUNNING, setup_core.MESSAGE_STARTS, setup_core.OPEN_BUDGET, setup_core.ROUND_BUDGET))
        print("- 每一批做三件事，顺序不能换：1. 用会话管理工具 start_session 把这一批的 +1 都开出来；2. 马上对它们各调一次 detach_session，"
              "把它们移到顶层，和本会话同级；3. 用返回的桌面会话 ID 逐个运行它们的 expect。+1 要等预登记才能认领，认领以后才往下开，"
              "所以先移到顶层、后预登记。")
        print("- start_session 的参数：initiation 写 user_asked，context 写 fresh，use_worktree 写 false，权限模式不填（继承本会话）；"
              "name、title、model、prompt、background 照下表。它还没加载时，先用 ToolSearch 查 start_session 加载进来。")
        print("- 这一批的 expect 跑完，运行 pool.py open --target <项目目录> --wait 180 --batch <第几批>：它等到这一批的会话都认领、首轮都结束才返回，"
              "并写明下一步。超时的时候照它说的办：有首轮还没结束的，重跑一次再等；只是没认领的，接着往下做，最后一并处理。")
        print("- start_session 回报开出来了，会话也可能没起来。这一批等完列着没认领的 +1 时，用 get_session 逐个看：" + FAILED_SEEN
              + " 的，运行 " + FAILED_ADD + " 记下来。原因是 " + TRUST_REQUIRED + " 的，先不顶上、不开下一批，照技能“开池之前”"
              "等信任确认；别的原因的，照下表另开一个同名的顶上。交接时问研究员一次归不归档，他答应以前不归档。")
        if len(rounds) > 1:
            print("- 一轮的最后一批等完、后面还有下一轮：不要接着开。结束本轮，请研究员回一句“%s”；他回话以后再开下一轮。"
                  "研究员每发一条消息，应用才重新给 %d 个名额，下一轮的 +1 要等他回话以后才开。" % (setup_core.RESUME_WORDS, setup_core.MESSAGE_STARTS))
        print("- 最后一批等完：侧栏里没有叫“%s”的分区就用 create_section 建一个；用 move_sessions 把这 %d 个 +1 连同本会话归进去，它们下面的会话跟着走。"
              "再运行 pool.py open --target <项目目录> --wait 240：它等到 %d 个会话都认领、首轮都结束才返回，没等到就列出还差谁。"
              "本会话的标题是应用自动起的，就用 set_session_title 改成“[%s] Initialization”：它是做初始化的会话，不是入口。" % (
                  label, len(tops), plan["total"], label))
        print("- 开池不碰飞书。会话池开齐以后，书记员的初始化写入（建知识库节点）单独做：%s"
              "项目还没绑定飞书空间时这一步先不做，只开会话池的就到开齐为止。" % WRITES_NEXT)
        print("- 某个会话下面还有没认领的：它首轮没把下一级开出来。给它发消息没有用，被消息叫起来的那一轮开不了会话；"
              "请研究员点开那个会话，说一句“照认领输出开出下一级”。")
        print("- model 填不进去就不填，开好以后再改；模型高于本会话的不生效（会话的模型不能高于开它的会话），记进交接。")
        for top in tops:
            below = sum(1 for _ in setup_core.plan_entries({"top": top["children"]}))
            if below > setup_core.OPEN_BUDGET:
                print("注意：%s 下面要开 %d 个会话，一批最多容得下 %d 个：多出来的会被应用拒绝，pool --wait 会列出来，"
                      "到时请研究员在上一级的会话里说一句“照认领输出开出下一级”。" % (top["name"], below, setup_core.OPEN_BUDGET))
        number = 0

        def listed(top):
            print("%d. %s（%s）" % (number, top["name"], "已认领，不用再开" if top["name"] in claimed else "未认领"))
            print("   name：%s　title：%s　model：%s" % (top["short"], top["title"], top["model"]))
            print("   prompt：%s" % top["brief"])
            print("   background：%s" % top["background"])
            print("   expect：%s" % top["expect"])
            for line in tree(top):
                print(line)
        for r, numbers in enumerate(rounds, 1):
            print("")
            print("第 %d 轮（%s）" % (r, "研究员说完初始化那句话以后" if r == 1 else "研究员回一句“%s”以后" % setup_core.RESUME_WORDS))
            if r == 1 and probe:
                print("第 0 批（探路：先开它，起来了再开其余的）")
                number += 1
                listed(probe)
                print("   开出来、预登记以后运行 pool.py open --target <项目目录> --wait %d --batch 0：等到它在项目里开起来才返回。" % PROBE_WAIT)
            for b in numbers:
                print("第 %d 批%s" % (b, "（%s 在第 0 批开过，这里不再列）" % probe["name"] if probe and probe["name"] in batches[b - 1] else ""))
                for top in (t for t in tops if t["name"] in batches[b - 1] and t is not probe):
                    number += 1
                    listed(top)
        print("")
        print("这个会话开不了会话时（比如这一轮不是研究员亲口开始的，是被别的会话的消息叫起来的）：pool.py open --target <项目目录> --manual 打印手工开池的做法。")
    print("")
    if ok:
        rows = pool.session_view(target, policy, pl)
        entry = len(pool.claims_of(pl, policy["entry_role"]))
        scribe = len(pool.claims_of(pl, policy["scribe_role"]))
        print("当前：%d/%d 条认领；入口 %d 条，书记员 %d 条；待转正的许可 %d 条。" % (
            len(pl["claims"]), plan["total"], entry, scribe, len(pl["permits"])))
        no_desk = [r["name"] for r in rows if not r["desk"]]
        if no_desk:
            print("没有记下桌面会话 ID 的：%s（终端里开的会话没有，桌面会话应该有）" % "、".join(no_desk))
        mixed = pool.mixed_modes(rows)
        if mixed:
            print("权限模式和多数会话不同类的：%s" % "、".join(mixed))
        if len(pl["claims"]) >= plan["total"] and entry == 1 and scribe == 1 and not pl["permits"]:
            print("会话池已开齐。%s" % after_open(target))
    else:
        print("读不出 .claude/state/pool.json。")
    return 0


# 1.1.11: a directory the plugin's hooks went into for the first time (pool.trust_pending; 1.2.0: or where a session
# opened failed for want of trust, failed_cmd). The entry, first on every list, is opened alone: its SessionStart hook
# running in the project is what shows the researcher trusted it.
PROBE_WAIT = 90
PROBE_FIRST = ("目录还在等研究员信任：init 第一次往这个目录写入了 hook，或者开出的会话报目录没受信任，应用日志和在里面开起来的会话都还没确认信任已保存。"
               "没运行过 pool.py trust --target <项目目录> 的先运行它，它确认了就不用探路；它说日志看不出来，才照下面先单独开第 0 批的 %s 探路："
               "它在项目里开起来，就说明研究员信任了这个目录，起来了再开其余的。")
# 1.2.0: the entry that did not start stays in the sidebar, marked failed; it goes on the list of the hand-over. The
# probe follows pool.py trust's 3, which may be a Cancel he clicked in a log not read right (算法 12-17).
FAILED_RECORD = ("先用 get_session 看原来那个 %(entry)s（会话 ID 是开它时返回的）：" + FAILED_SEEN + " 的是开不起来，运行 "
                 "pool.py failed --target <项目目录> --add <它的会话 ID> --name %(entry)s --reason <errorCategory> 记下来，"
                 "交接时和别的开不起来的会话一起问研究员一次归不归档；不点 Try again，这时也不归档。")
PROBE_AGAIN = ("目录多半还没受信任（pool.py trust 说日志看不出来时，研究员也可能是在弹框上点了 Cancel）。" + FAILED_RECORD +
               "记完结束本轮，把这段话原样告诉研究员，收尾时给一条引导消息 " + setup_core.GUIDANCE + "。"
               "请研究员再点一次这条引导消息，它会替他在本会话里发出这一句；弹出 Trust this workspace? 时，点 Trust workspace"
               "（默认选中的是 Cancel，别直接回车）。他的消息到了以后，重开一个 %(entry)s：start_session、detach_session，再用新返回的会话 ID "
               "运行一次它的 expect（新的预登记替换旧的），然后重跑这条命令。它没认领，名字不占。")


PROBE_OTHER = ("目录已受信任，可是在项目里开起来的不是 %(entry)s（多半是研究员自己开的会话），%(entry)s 没有开起来。" + FAILED_RECORD +
               "再重开一个 %(entry)s：start_session、detach_session，再用新返回的会话 ID 运行一次它的 expect（新的预登记替换旧的）；"
               "然后照开池清单从第 1 批往下开，不用再等探路。")


def entry_up(target, entry):
    """Has the entry started in the project? It holds its claim, or a session started there (its SessionStart ran
    and left a status file) with the desktop or session ID the entry was pre-registered with."""
    import pool
    pl, ok = pool.load(target)
    if not ok:
        return False
    if entry in pl["claims"]:
        return True
    wanted = [(p.get("desk"), p.get("session_id")) for p in pl["permits"] if p.get("name") == entry]
    return any((desk and st.get("desk") == desk) or (sid and st.get("session_id") == sid)
               for st in pool.all_sessions(target).values() for desk, sid in wanted)


def probe_wait(target, plan, policy, seconds, every=2):
    """`pool.py open --wait N --batch 0`: until the entry, opened first, has started in the project (entry_up); its
    SessionStart is what ends the wait for trust (pool.note_trusted). 0 when it has, or when nothing is waited for;
    1 with what to do when it has not."""
    import pool
    entry = next((t["name"] for t in plan["top"] if t["role"] == policy.get("entry_role")), "入口")
    rec = pool.trust_record(target)
    if not rec:
        print("这个项目没有在等研究员信任，不用探路：照开池清单开第 1 批。")
        return 0
    if rec.get("state") == pool.TRUST_DONE and rec.get("log"):
        print("应用日志确认过这个目录的信任已保存（%s），不用探路：照开池清单开第 1 批。" % rec.get("trusted_at"))
        return 0
    deadline = time.time() + max(0, seconds)
    while not entry_up(target, entry) and time.time() < deadline:
        time.sleep(every)
    rec, up = pool.trust_record(target), entry_up(target, entry)
    first = "接着照开池清单从第 1 批往下开：%s 已经开过，不用再开，它这一批的 --wait 照常跑。" % entry
    if not up and rec.get("state") == pool.TRUST_PENDING:
        print("等了 %d 秒，%s 还没在项目里开起来。%s" % (seconds, entry, PROBE_AGAIN % {"entry": entry}))
        return 1
    if not up:                                     # trusted, by a session of somebody else's (one the researcher opened)
        print(PROBE_OTHER % {"entry": entry})
        return 1
    if rec.get("state") != pool.TRUST_DONE:        # up, with no desktop session's start on record (a terminal's, say)
        print("%s 已经开起来了，信任记录还是“待信任”：它不是桌面会话开的，或者记录没写上。%s第 1 批要是报目录没受信任，"
              "请研究员再点一次引导消息。" % (entry, first))
        return 0
    print("目录已受信任：%s 有会话在项目里开起来了。%s" % (rec.get("trusted_at") or "", first))
    return 0


# 1.2.0 (problem 61): whether the app saved the researcher's trust of a directory is read from the app's own log, and
# only read. When it checks the trust of a directory, and when he clicks Trust workspace, it writes, in local time with
# no zone (app 19.28495.1, 2026-12-17):
#   2026-12-17 20:10:28 [info] LocalSessions.checkTrust: cwd=<the directory>
#   2026-12-17 20:10:28 [info] LocalSessions.checkTrust: trusted=false, sources=1
#   2026-12-17 20:10:29 [info] LocalSessions.saveTrust: cwd=<the directory>
#   2026-12-17 20:10:29 [info] Saved workspace trust for a folder
# A check's result names no directory: it is the first result line after the check, unless another check was still
# waiting for its result when this one began, or another directory's began in between: the result may then be that
# one's (2026-11-30 and 12-06: two directories' checks, then their two results, all in one second). Every check in the
# app's logs on this Mac had one result, in the same second or the next. A save of the directory later than the last
# write of its .claude/settings.json is a trust of the settings as they are; an earlier one was given before the hooks
# went in. A session opened later that failed for want of trust puts the directory back to waiting from its
# pre-registration (trust_lost): a save before that is of a trust the app has lost since, and the lines count from then
# (review 12-18). Only the lines about the directory written after the settings say anything: the log keeps a week or
# more, and older lines, or another directory's, may be in a wording an update of the app has changed since. Once its
# cache of the trust has run out, the app checks the directory when he switches to a session there or sends a message
# in it (I0, 12-17: switching logged a check and no dialog; the dialog came with his message): a check that found no trust
# and no save after it is an app refreshed, and clicking the guidance brings the dialog up, whether it came up before
# and he did not click Trust workspace or not yet. A message sent while the cache is fresh logs no check at all, and a
# check may find the trust kept from before the settings were written: the app has not refreshed, and showed no
# dialog. ~/.claude.json is not read: its hasTrustDialogAccepted stayed true while the app asked again after the
# settings were written (11-23, 11-30).
APP_LOGS = os.path.join(os.path.expanduser("~"), "Library", "Logs", "Claude")
APP_LOG_FILES = ("main1.log", "main.log")              # the one the app rotated out, then its log: in the order written
TRUST_LINE = re.compile(r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) \[\w+\] LocalSessions\.(saveTrust|checkTrust): "
                        r"(?:cwd=(.*)|trusted=(\w+)(?:, .*)?)")
LOG_TIME = "%Y-%m-%d %H:%M:%S"


def saved_trust(target, since):
    """What the app's log says of the trust of target since it began to wait for it (since, epoch seconds, trust_check):
    (time, log file) of the latest save, or None; (time, result) of the latest check, or None, its result "true",
    "false", or None when no result line came after it, or the one that did may be another check's; and whether
    main.log was read: when it was not, a save or a check later than the others may be in it."""
    want, found, check, waiting, current = os.path.realpath(target), None, None, False, False
    unanswered = 0                                       # checks begun, of any directory, whose result is not written yet
    for name in APP_LOG_FILES:
        path = os.path.join(APP_LOGS, name)
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                for line in f:
                    m = "LocalSessions." in line and TRUST_LINE.fullmatch(line.rstrip("\r\n"))
                    if not m:
                        continue
                    kind, cwd, result = m.group(2, 3, 4)
                    if cwd is None:                      # a result, of this directory's check when one waits for it
                        if kind == "checkTrust":
                            if waiting:
                                check, waiting = (check[0], result), False
                            unanswered = max(0, unanswered - 1)      # its check may be in a log rotated out before
                        continue
                    others = unanswered
                    if kind == "checkTrust":
                        unanswered += 1
                    try:                                 # a line the app garbled: a time or a path no system has
                        if os.path.realpath(cwd) != want:
                            if kind == "checkTrust":     # the next result may be this other directory's
                                waiting = False
                            continue
                        at = datetime.datetime.strptime(m.group(1), LOG_TIME).astimezone()
                    except ValueError:
                        continue
                    if at.timestamp() <= since:
                        continue
                    if kind == "checkTrust":             # another check waits for its result: the next may be that one's
                        check, waiting = (at, None), not others
                    elif not found or at > found[0]:
                        found = (at, path)
        except OSError:
            continue
        current = current or name == "main.log"
    return found, check, current


def trust_check(target):
    """`pool.py trust`: has the app saved the researcher's trust of the project since it began to wait for it? That is
    since its settings were last written, as setup.py trust-wait has it (pool.settings_written), or since a session
    opened later failed for want of trust and put the directory back to waiting, from its pre-registration (trust_lost;
    the record's since), if that is later: what the log says before it is of the trust the app has lost since (review
    12-18).
    0 when its log says so, recorded in trust.json: the pool is then opened with no probe; 0 too, with nothing read or
    written, when no trust is waited for (pool.trust_pending, as the opening list has it). Nothing is written
    otherwise: 1 when the app checked the directory, found no trust and saved none (it has refreshed: the dialog came
    up and he did not click Trust workspace, or he only switched to the session and it has not come up yet);
    4 when it has not refreshed its cache of the trust (no check, the old trust found, or a check not told apart), till
    pool.TRUST_STALE after the start: he is asked to click again after that time, and gets the dialog whichever it was;
    3 when the log cannot tell, main.log not read or pool.TRUST_STALE past: the opening list keeps the probe (1.1.11);
    2 when the project has no settings yet."""
    import pool
    settings = pool.settings_written(target)
    if settings is None:
        print("这个目录还没有 .claude/settings.json：先跑 init --apply。")
        return 2
    rec = pool.trust_record(target)
    if rec.get("state") != pool.TRUST_PENDING:       # trusted before, or init found the plugin's hooks already here
        print("这个项目没有在等研究员信任%s，不用查日志：运行 pool.py open --target <项目目录>，照开池清单开。" % (
            "（信任在 %s 确认过）" % rec["trusted_at"] if rec.get("state") == pool.TRUST_DONE and rec.get("trusted_at") else ""))
        return 0
    back = pool.parse_time(rec.get("since") or "")   # init records the wait before it writes the settings, trust_lost after
    since = max(settings, back.timestamp()) if back else settings
    start = datetime.datetime.fromtimestamp(since).astimezone()
    begun = "目录回到等信任" if since > settings else "设置文件写好"
    found, check, current = saved_trust(target, since)
    if found:
        at, log = found
        pool.note_saved_trust(target, at, log, datetime.datetime.fromtimestamp(settings).astimezone())
        print("信任已保存：应用日志 %s 记着 %s 保存了这个目录的信任，晚于%s的时间 %s。已记进 .claude/state/trust.json。"
              "开池不用先开入口探路：运行 pool.py open --target <项目目录>，照开池清单从第 1 批开。" % (
                  os.path.basename(log), at.strftime(LOG_TIME), begun, start.strftime(LOG_TIME)))
        return 0
    again = ("收尾时给一条引导消息 %s，请研究员再点一次，弹出 Trust this workspace? 时点 Trust workspace（默认选中的是 Cancel，"
             "别直接回车）。他的消息到了以后重跑这条命令。" % setup_core.GUIDANCE)
    if current and check and check[1] == "false":
        print("信任没保存：应用日志记着 %s 查过这个目录的信任，结果是没有信任，之后也没有保存记录。应用已经刷新了信任缓存："
              "要么弹出了 Trust this workspace?，研究员没点 Trust workspace；要么他只是切到了这个会话，框还没弹出来。"
              "哪种都是现在再点一次引导消息就会弹框。先不开会话：结束本轮，%s" % (check[0].strftime(LOG_TIME), again))
        return 1
    left = since + pool.TRUST_STALE - pool.now().timestamp()
    if current and left > 0:
        if not check:
            seen = "%s（%s）以后，日志里没有应用查这个目录信任的记录" % (begun, start.strftime(LOG_TIME))
        elif check[1] == "true":
            seen = "应用日志记着 %s 查这个目录的信任，用的还是%s（%s）之前存下的结果" % (
                check[0].strftime(LOG_TIME), begun, start.strftime(LOG_TIME))
        else:
            seen = "应用日志记着 %s 查过这个目录的信任，结果那一行配不准（同一时间还有别的检查没出结果，或者这次的结果还没写出来），分不清应用刷新了没有" % (
                check[0].strftime(LOG_TIME))
        ready = datetime.datetime.fromtimestamp(since + pool.TRUST_STALE).astimezone()
        print("应用还没刷新：%s。应用的信任缓存要到%s %d 分钟以后才一定过期。先不开会话，"
              "也先别请研究员再点：等到 %s（还要约 %d 分钟，可以在后台运行 sleep %d 等着），到了再结束本轮，%s" % (
                  seen, begun, pool.TRUST_STALE // 60, ready.strftime("%H:%M:%S"), math.ceil(left / 60), math.ceil(left), again))
        return 4
    if current:
        seen = ("%s（%s）已经过了 %d 分钟，应用的信任缓存早该过期，日志里还是没有这个目录的保存记录，也没有配得准的"
                "“没有信任”的检查（应用升级可能改了写法）" % (begun, start.strftime(LOG_TIME), pool.TRUST_STALE // 60))
    else:
        seen = "%s 下读不到 main.log" % APP_LOGS
    print("应用日志看不出这个目录的信任保存了没有：%s。退回先开入口探路：运行 pool.py open --target <项目目录>，照开池清单开；"
          "清单里有第 0 批的，先单独开入口，它在项目里开起来，就说明研究员信任了这个目录。" % seen)
    return 3


def pool_wait(target, seconds, batch=None, every=5):
    """Wait for what the researcher's session does not do itself: the levels below the +1s open
    one another. With a batch: until every session of that batch has claimed and its first
    turn is over, so that the next batch finds room. Without: until every planned session has
    claimed and the scribe, the last one to be opened, is through its first turn. Nothing in
    Feishu is looked at: the scribe's writes at init are waited for by pool_writes.
    0 when that is so; 1 with what is still missing."""
    import pool
    policy = setup_core.load_json_file(os.path.join(target, ".claude", "hooks", "policy.json")) or {}
    plan = setup_core.load_json_file(os.path.join(target, ".claude", "solo-lab", "pool-plan.json")) or {}
    if not policy or plan.get("version") != setup_core.PLAN_VERSION:
        print("这个项目没有开池清单，或者清单是旧版插件生成的：重跑 init --apply。")
        return 2
    batches = plan["batches"]
    if batch == 0:
        return probe_wait(target, plan, policy, seconds)
    if batch is not None and not 1 <= batch <= len(batches):
        print("没有第 %d 批：开池清单一共 %d 批。" % (batch, len(batches)))
        return 2
    opened_by = {c["name"]: e["name"] for e in setup_core.plan_entries(plan) for c in e["children"]}
    tops = plan["top"] if batch is None else [t for t in plan["top"] if t["name"] in batches[batch - 1]]
    entries = list(setup_core.plan_entries({"top": tops}))
    scribe_role = policy.get("scribe_role")
    deadline = time.time() + max(0, seconds)
    while True:
        pl, ok = pool.load(target)
        claims = pl["claims"] if ok else {}
        missing = [e["name"] for e in entries if e["name"] not in claims]
        rows = {r["name"]: r for r in (pool.session_view(target, policy, pl) if ok else [])}
        scribe = next((r for r in rows.values() if r["role"] == scribe_role), None)
        if batch is None:
            running = [] if scribe and scribe["status"] not in TURN_RUNNING else [(scribe or {}).get("name") or "书记员"]
        else:
            running = [e["name"] for e in entries if e["name"] in rows and e["role"] != scribe_role
                       and rows[e["name"]]["status"] in TURN_RUNNING + ("waiting_researcher",)]
        if (ok and not missing and not running) or time.time() >= deadline:
            break
        time.sleep(every)
    if not ok:
        print("读不出 .claude/state/pool.json。")
        return 1
    left = pool.failed_names(target, pl)
    if batch is not None:
        mine = next(numbers for numbers in plan["rounds"] if batch in numbers)
        if batch == len(batches):
            then = "这是最后一批。接着把 +1 和本会话归入分区，再运行 pool.py open --target <项目目录> --wait 240。"
        elif batch == mine[-1]:                            # the round is over: the next one needs a message from the researcher
            used = sum(1 for b in mine for t in plan["top"] if t["name"] in batches[b - 1]
                       for _ in setup_core.plan_entries({"top": t["children"]}))
            then = ("这一轮到此为止：研究员每发一条消息，应用最多让会话自己开出 %d 个会话，这一轮用了 %d 个。现在结束本轮，"
                    "请研究员回一句“%s”；他回话以后再开第 %d 批：%s。" % (
                        setup_core.MESSAGE_STARTS, used, setup_core.RESUME_WORDS, batch + 1, "、".join(batches[batch])))
        else:
            then = "接着开第 %d 批：%s。" % (batch + 1, "、".join(batches[batch]))
        if not missing and not running:
            print("第 %d 批开齐：%d 个会话都已认领，首轮都结束了。%s" % (batch, len(entries), then))
            return 0
        print("等了 %d 秒，第 %d 批的 %d 个会话还没开齐。" % (seconds, batch, len(entries)))
    elif missing:
        print("等了 %d 秒，%d 个会话里还有 %d 个没认领：" % (seconds, len(entries), len(missing)))
    for name in missing:
        above = opened_by.get(name)
        print("- %s：%s" % (name, "+1，由做初始化的会话开出" if not above else
                             "由 %s 开出，%s %s" % (above, above, "已认领" if above in claims else "还没认领")))
    if any(opened_by.get(n) in claims for n in missing):
        print("上一级已认领、下一级没出来的：它首轮没把下一级开出来。请研究员点开上一级的会话，说一句“照认领输出开出下一级”；"
              "给它发消息没有用，被消息叫起来的那一轮开不了会话。")
    unstarted = [n for n in missing if n not in opened_by and n not in left]    # +1s, opened here: did they start?
    if unstarted:
        print(FAILED_CHECK % "、".join(unstarted))
    recorded = [n for n in missing if n in left]                # their last session is recorded as failed already
    if recorded:
        print(FAILED_LEFT % "、".join(recorded))
    if batch is not None:
        asking = [n for n in running if rows[n]["status"] == "waiting_researcher"]
        if asking:
            print("停在确认框上、等研究员批准的：%s。请研究员到侧栏点开处理。" % "、".join(asking))
        if running:
            print("首轮还没结束的：%s。它们在跑的时候占着应用同时运行的名额：重跑这条命令再等一次；还是这样，就往下做。%s" % (
                "、".join(running), then))
        else:
            print("%s不用再等这一批。%s" % ("查完没有开不起来的，就" if unstarted else "", then))
        return 1
    if missing:
        return 1
    line = "会话池已开齐：%d/%d 条认领。" % (len(entries), len(entries))
    if running:
        print(line + "书记员的首轮还没结束（状态：%s）：重跑这条命令接着等。" % (scribe or {}).get("status", "unknown"))
        return 1
    if scribe["status"] == "waiting_researcher":
        print(line + "书记员停在一个确认框上，等研究员批准：请研究员到侧栏点开它处理，再重跑这条命令。")
        return 1
    print(line + after_open(target))
    return 0


def pool_writes(target, seconds=None, every=5):
    """The scribe's writes at init, a step of their own since 1.1.1: the knowledge nodes, which keep the tenant
    domain too (1.2.0: init registers no research task). Without seconds: what the session that initialises sends
    the scribe, and to whom. With: wait until the scribe's turn is over, the nodes are in place and the domain is
    kept. 0 when there is nothing left to do or the writes are done; 1 with what is still missing; 2 when the
    project is not ready for them."""
    import pool
    policy = setup_core.load_json_file(os.path.join(target, ".claude", "hooks", "policy.json")) or {}
    plan = setup_core.load_json_file(os.path.join(target, ".claude", "solo-lab", "pool-plan.json")) or {}
    if not policy or plan.get("version") != setup_core.PLAN_VERSION:
        print("这个项目没有开池清单，或者清单是旧版插件生成的：重跑 init --apply。")
        return 2
    why = unbound(target)
    if why:
        print("书记员的初始化写入要等飞书绑定好：%s。只开会话池的不做这一步。" % why)
        return 2

    def scribe_row():
        pl, ok = pool.load(target)
        rows = pool.session_view(target, policy, pl) if ok else []
        return next((r for r in rows if r["role"] == policy.get("scribe_role")), None)
    scribe = scribe_row()
    if not scribe:
        print("书记员还没有认领：先把会话池开齐（pool.py open --target <项目目录> --wait 240），再做这一步。")
        return 2
    if seconds is None:
        if not writes_due(target):
            print("书记员的初始化写入已经做过：知识库节点都在，知识空间的链接已记下。接着运行 check.py check --target <项目目录> --live。")
            return 0
        print("书记员的初始化写入（建知识库节点）。用会话管理工具 send_message 把下面这段话原样发给书记员 %s（桌面会话 %s）：" % (
            scribe["name"], scribe.get("desk") or "ID 没记下，用 pool.py show 查"))
        print("")
        print(plan["scribe_writes"])
        print("")
        print("发完运行 pool.py open --target <项目目录> --writes --wait 240：它等到书记员这一轮结束、知识库节点都在、知识空间的链接记下才返回。")
        return 0
    deadline = time.time() + max(0, seconds)
    while True:
        scribe = scribe_row() or scribe
        gaps = setup_core.scribe_gaps(target, setup_core.enabled_sequences(target))
        running = scribe["status"] in TURN_RUNNING
        if (not gaps and not running) or time.time() >= deadline:
            break
        time.sleep(every)
    read = "用会话管理工具 list_events 读书记员（桌面会话 %s）的最后几条" % (scribe.get("desk") or "ID 没记下")
    if running:
        print("等了 %d 秒，书记员这一轮还没结束（状态：%s），初始化写入还在做：重跑这条命令接着等。" % (seconds, scribe["status"]))
        return 1
    if scribe["status"] == "waiting_researcher":
        print("书记员停在一个确认框上，等研究员批准：请研究员到侧栏点开它处理，再重跑这条命令。")
        return 1
    if gaps:
        print("等了 %d 秒，书记员没有在跑，但是%s。" % (seconds, gaps[0]))
        print("那段话还没发给它的，先运行 pool.py open --target <项目目录> --writes 照做；发过了的，%s，照技能里“书记员回话里的情况”处理。" % read)
        return 1
    print("书记员的初始化写入做完了：知识库节点都在，知识空间的链接已记下。接着运行 check.py check --target <项目目录> --live。")
    return 0


ARCHIVE_YES, ARCHIVE_NO = "归档", "先留着"          # the two reply buttons of the question at hand-over
FAILED_ASK = ("交接报告照上面列出这些会话（会话名、会话 ID、原因），只问研究员一次：“这 %d 个会话开不起来，还留在侧栏里，要归档吗？”"
              "收尾时用收尾工具提问，标成在等研究员（blocked），给两个回复按钮“" + ARCHIVE_YES + "”和“" + ARCHIVE_NO + "”。"
              "他答“" + ARCHIVE_YES + "”：对每个会话调一次 archive_session，应用弹确认的请他点，报错的照报错说的改一次再调；"
              "归档成了的逐个运行 pool.py failed --target <项目目录> --done <会话 ID>，归档不成的列出来，请他在侧栏里手动归档。"
              "他答“" + ARCHIVE_NO + "”或者没答应：一个都不归档，告诉他这些会话留在侧栏里。"
              "不管他答什么，答完运行 pool.py failed --target <项目目录> --asked，记下这次问过了，以后交接和检查不再提。"
              "没有他这一句答复，不调 archive_session。")


def trust_lost(target, sid):
    """A session opened here, sid, failed for want of trust: put the directory back to waiting for the researcher's
    trust (pool.await_trust), so that pool.py trust reads the app's log again and setup.py trust-wait stops for the
    guidance again. It waits from the session's pre-registration, right after the app refused to start it: a save of
    the trust after that is a new one, even when made before the session is recorded here, while the batch is waited
    for (review 12-18); from now when it has none. Not when it waits already, nor when a trust was recorded at or after
    the pre-registration: it failed before that trust (the probe's entry, PROBE_OTHER). The time it waits from when
    this put it back, None otherwise."""
    import pool
    rec = pool.trust_record(target)
    if rec.get("state") == pool.TRUST_PENDING:
        return None
    pl, ok = pool.load(target)
    opened = next((p.get("at") for p in pl["permits"] if p.get("desk") == sid), None) if ok else None
    trusted, opened = pool.parse_time(rec.get("trusted_at") or ""), pool.parse_time(opened or "")
    if rec.get("state") == pool.TRUST_DONE and trusted and opened and trusted >= opened:
        return None
    since = opened or pool.now()
    pool.await_trust(target, os.environ.get(pool.SESSION_ENV), os.environ.get(pool.DESK_ENV), since)
    return since


def failed_cmd(target, add=None, name=None, reason=None, done=None, asked=False):
    """`pool.py failed`. --add records a session this session opened that the app did not start (pool.note_failed_start;
    one that failed for want of trust puts the directory back to waiting for it, trust_lost), --done marks one archived,
    --asked marks the rest asked once the researcher has answered; 0 for each, 2 when the name is not on the opening
    list, the session holds a claim (it started) or is not recorded. With none: what the hand-over says of them, 0 when
    nothing is left to ask, 1 with the sessions listed and the one question to ask (the researcher 12-17: 交接时问一次)."""
    import pool
    plan = setup_core.load_json_file(os.path.join(target, ".claude", "solo-lab", "pool-plan.json")) or {}
    if plan.get("version") != setup_core.PLAN_VERSION:
        print("这个项目没有开池清单，或者清单是旧版插件生成的：重跑 init --apply。")
        return 2
    if add:
        names = [e["name"] for e in setup_core.plan_entries(plan)]
        if name not in names:
            print("出错：开池清单里没有会话 %s：--name 写清单里的会话名，比如 %s。" % (name, names[0]))
            return 2
        pl, ok = pool.load(target)
        held = pool.claim_by_desk(pl, add) if ok else None
        if held:                                                # it started: never put up for archiving
            print("出错：%s 已经认领了 %s，开起来了，不用记。" % (add, held["name"]))
            return 2
        row, new = pool.note_failed_start(target, add, name, reason)
        if not new:
            print("%s 已经记过了（%s），不再记。" % (add, row["name"]))
            return 0
        print("已记下：%s（%s）开不起来%s。交接时列出它，问研究员一次归不归档；他答应以前不归档。" % (
            name, add, "，原因 %s" % reason if reason else ""))
        since = trust_lost(target, add) if reason == TRUST_REQUIRED else None
        if since:
            print("目录没受信任：信任记录已改回“待信任”（.claude/state/trust.json），"
                  "pool.py trust 重新读应用日志确认信任已保存，只看目录回到等信任（%s）以后的记录。" % (
                      since.astimezone().strftime(LOG_TIME)))
        return 0
    if done:
        row, marked = pool.note_archived(target, done)
        if not row:
            print("出错：没有记过会话 %s：pool.py failed --target <项目目录> 列出记下的会话。" % done)
            return 2
        print("%s（%s）%s。" % (row["name"], done, "已记成归档" if marked else "早先已经记成归档了"))
        return 0
    if asked:
        marked = pool.note_asked(target)
        if not marked:
            print("没有还没问过研究员的开不起来的会话，不用记。")
            return 0
        print("已记下问过研究员：%s。以后交接和检查不再提；他说在侧栏里手动归档了的，再运行 pool.py failed --target <项目目录> "
              "--done <会话 ID>。" % "、".join("%s（%s）" % (r["name"], r["id"]) for r in marked))
        return 0
    rows = pool.failed_starts(target)
    left = pool.failed_unasked(target)
    if not left:
        print("记下的 %d 个开不起来的会话都已归档，或者问过研究员了：交接不再问归档。" % len(rows) if rows else
              "没有记下开不起来的会话：交接不问归档。")
        return 0
    print("开不起来、还留在侧栏里的会话 %d 个（没认领，名字不占）：" % len(left))
    for r in left:
        print("- %s（%s）：%s" % (r["name"], r["id"], r.get("reason") or "原因没记下"))
    print(FAILED_ASK % len(left))
    return 1


def failed_main(args):
    """`pool.py failed`, with the arguments pool_cmd.py parsed."""
    try:
        setup_core.need_python()
        if sum(bool(x) for x in (args.add, args.done, args.asked)) > 1:
            raise setup_core.SetupError("--add、--done、--asked 一次只用一个")
        if not args.add and (args.name or args.reason):
            raise setup_core.SetupError("--name、--reason 只和 --add 一起用")
        if args.add and not args.name:
            raise setup_core.SetupError("--add 要和 --name 一起用：pool.py failed --target <项目目录> --add <会话 ID> --name <会话名>")
        return failed_cmd(os.path.abspath(args.target), args.add, args.name, args.reason, args.done, args.asked)
    except (setup_core.SetupError, OSError) as e:
        print("出错：%s" % e)
        return 2


def trust_main(args):
    """`pool.py trust`, with the arguments pool_cmd.py parsed."""
    try:
        setup_core.need_python()
        return trust_check(os.path.abspath(args.target))
    except (setup_core.SetupError, OSError) as e:
        print("出错：%s" % e)
        return 2


def main(args):
    """`pool.py open`, with the arguments pool_cmd.py parsed."""
    try:
        setup_core.need_python()
        if args.batch is not None and args.wait is None:
            raise setup_core.SetupError("--batch 要和 --wait 一起用：pool.py open --target <项目目录> --wait 180 --batch <第几批>")
        if getattr(args, "writes", False):
            if args.batch is not None or args.manual:
                raise setup_core.SetupError("--writes 不和 --batch、--manual 一起用")
            return pool_writes(os.path.abspath(args.target), args.wait)
        if args.wait is not None:
            return pool_wait(os.path.abspath(args.target), args.wait, args.batch)
        return pool_checklist(os.path.abspath(args.target), args.manual)
    except (setup_core.SetupError, ValueError, OSError) as e:
        print("出错：%s" % e)
        return 2
