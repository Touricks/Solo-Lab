#!/usr/bin/env python3
"""研究员待办: something the researcher is to do by hand and that takes no decision.

    todo.py add --text T --why W --done-when D [--for ID] [--body FILE]
                                              a background document, a work item of the type 研究员待办 and a
                                              Feishu task assigned to the researcher, made by this one command;
                                              a line in pool.json first, and a message in the entry's inbox
    todo.py push                              carry on with what a run could not write to Feishu
    todo.py done <n | ID> --note N            it is done, or no longer needed: the work item resolved, the
                                              researcher's words as a comment, the Feishu task ticked
    todo.py reopen <n | ID> --note N          it turned out not done: both open again
    todo.py sync                              the Feishu tasks the researcher ticked: their work items resolved,
                                              whoever asked told

From 1.1.6 the list is in Feishu (ledger_core, 研究员待办): the work item is what the ledger keeps, the Feishu task
is where the researcher sees and ticks it. pool.json keeps a line only until both exist and whoever asked has
heard that it is resolved. No scribe: a state flow has no step to hold anybody against.

Standard library only.
"""
import argparse
import datetime
import json
import os
import re
import sys
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import orgspec  # noqa: E402
import ledger_core as core  # noqa: E402
import pool  # noqa: E402
import project_paths  # noqa: E402
import space  # noqa: E402

RUN = core.RUN
TODO = core.TODO
SECTIONS = ("要你做什么", "为什么", "做完怎么算数")       # the sections of a background document, as the template has them
TICK = "做完打勾；有会话等着的，到入口说一声更快"       # the last line of every Feishu task
ON_FEISHU = ("text", "by", "at", "n", "item", "work_item", "task", "task_link", "doc")     # what a line keeps once Feishu has it


def short(text, n=60):
    text = re.sub(r"\s+", " ", (text or "").strip())
    return text if len(text) <= n else text[:n - 1] + "…"


def background(entry, title=True):
    """The background document of a 研究员待办 as Markdown: the template's header and three sections. Without its
    title line it is the document's text: the title is the document's own."""
    lines = (["# 研究员待办：%s" % short(entry["text"]), ""] if title else []) + ["- 提出方：%s" % entry["by"],
             "- 所属工作项：%s" % ("#%s" % entry["item"] if entry.get("item") else "无"), "",
             "## %s" % SECTIONS[0], "", entry["text"].strip(), "", "## %s" % SECTIONS[1], "", entry["why"].strip(), "",
             "## %s" % SECTIONS[2], "", entry["done_when"].strip(), "", "做完在飞书任务里打勾，或者在对话里说一声。", ""]
    if (entry.get("more") or "").strip():
        lines += ["## 补充背景", "", entry["more"].strip(), ""]
    return "\n".join(lines)


def ledger(root):
    """(a Ledger that writes, None) or (None, why this project cannot write a 研究员待办 yet)."""
    try:
        lg = core.Ledger(root, "apply")
    except (core.LedgerError, orgspec.OrgSpecError, OSError, ValueError) as e:
        return None, "账本读不出来（%s）" % str(e)[:200]
    m = lg.ids.get("meegle") or {}
    if not (m.get("bound_at") and m.get("types")):
        return None, "这个项目还没绑定飞书空间"
    missing = core.todo_missing(lg)
    return (None, missing) if missing else (lg, None)


def entry_of(pl, ref):
    """The line of pool.json a number or a work item ID names; None when there is none."""
    ref = str(ref).strip().lstrip("#")
    return next((t for t in pool.open_todos(pl) if str(t["n"]) == ref or ref and str(t.get("work_item") or "") == ref), None)


def save(root, n, **values):
    """Merge values into line n of pool.json (None takes a key out); the line as it is then, or None."""
    with pool.locked(root) as pl:
        hit = next((t for t in pool.open_todos(pl) if t["n"] == n), None)
        if hit is not None:
            for k, v in values.items():
                if v is None:
                    hit.pop(k, None)
                else:
                    hit[k] = v
        return dict(hit) if hit is not None else None


def strike(root, n):
    with pool.locked(root) as pl:
        pl["todos"] = [t for t in pl.get("todos", []) if t.get("n") != n]


def entry_session(policy):
    return policy["agents"][policy["entry_role"]].get("fixed_session") or "PMO-p1"


def tell(root, policy, who, text, item=None):
    """Leave a message in a session's inbox; True when it got there. Who asked may be gone from the pool, and
    the researcher's own session, which has no inbox, hears of its own tasks in the conversation."""
    import notify
    if not core.SESSION_NAME.match(who or ""):
        return False
    try:
        target = notify.notify_target(orgspec.OrgSpec(), root, policy, who)
    except SystemExit as e:
        print("提醒：给 %s 的留言没送到（%s）；请入口转告。" % (who, str(e)[:120]))
        return False
    msg = {"id": uuid.uuid4().hex[:12], "ts": pool.stamp(), "from": pool.sender_label(*pool.caller(root, policy)), "read": False, "text": text}
    if item:
        msg["work_item"] = str(item)
    pool.append_inbox(root, target, msg)
    print("已留言给 %s，叫醒它：%s" % (target, short(text, 50)))
    return True


def carry(root, policy, lg, n):
    """Write line n to Feishu from where it stands: the background document, the work item, the Feishu task,
    the task's link in the work item. Each step is kept in pool.json as soon as it is done, so a run that stops
    goes on from there (todo.py push) and makes nothing twice. Returns the line."""
    e = save(root, n)
    if not e.get("doc"):
        parent = lg.nodes[TODO]["node_token"]
        url = lg.create_doc(parent, "研究员待办：%s" % short(e["text"]), background(e, title=False))
        e = save(root, n, doc=url)
    if not e.get("work_item"):
        item = core.todo_create(lg, short(e["text"]), e["doc"], e["sender"], e.get("item"))
        e = save(root, n, work_item=item)
        if core.todo_resolved(lg, lg.item(item) or {}):
            raise core.LedgerError("#%s 建好以后回读不是待处理：到网页上看这个类型的初始状态" % item)
    if not e.get("task"):
        text = "为什么：%s\n做完怎么算数：%s\n背景文档：%s\n工作项：%s\n%s" % (
            e["why"].strip(), e["done_when"].strip(), e["doc"], lg.item_url(TODO, e["work_item"]) or "#%s" % e["work_item"], TICK)
        guid, link = core.task_create(lg, core.todo_mark(lg, e["work_item"]), e["text"].strip(), text, lg.item_url(TODO, e["work_item"]),
                                      "%s #%s" % (lg.spec.term("wi", TODO), e["work_item"]))
        e = save(root, n, task=guid, task_link=link)
    if not e.get("linked"):
        key = lg.field(TODO, "task_link")["field_key"]
        lg.meegle("workitem", "update", "--work-item-id", str(e["work_item"]), "--fields",
                  json.dumps([lg.entry(TODO, "task_link", e["task_link"])], ensure_ascii=False), write=True)
        back = core.plain(((lg.item(e["work_item"]) or {}).get("fields") or {}).get(key))
        if back != e["task_link"]:
            raise core.LedgerError("#%s 的“飞书任务”字段写完回读是 %s，不是任务的链接" % (e["work_item"], back or "空的"))
        e = save(root, n, linked=True)
    with pool.locked(root) as pl:                      # Feishu has it: the line keeps what later commands need
        hit = next((t for t in pool.open_todos(pl) if t["n"] == n), None)
        if hit is not None:
            for k in [k for k in hit if k not in ON_FEISHU + ("linked", "told")]:
                del hit[k]
        e = dict(hit or e)
    return e


def announce(root, policy, n):
    """Tell the entry once: the researcher hears of his tasks from it, not from Feishu."""
    e = save(root, n)
    if not e or e.get("told"):
        return
    where = "工作项 #%s，飞书任务 %s" % (e["work_item"], e.get("task_link") or e.get("task")) if e.get("linked") else "还没写上飞书，补齐以后 todo.py push"
    said = "研究员待办 %d：%s（%s 提%s）。%s。告诉研究员一句；他做完了或说不用做了，运行 %stodo.py done %d --note '<他的原话>'。" % (
        n, short(e["text"], 80), e["by"], "，为 #%s" % e["item"] if e.get("item") else "", where, RUN, n)
    pool.append_inbox(root, entry_session(policy), {"id": uuid.uuid4().hex[:12], "ts": pool.stamp(), "from": e["by"], "read": False, "text": said})
    save(root, n, told=True)


# 1.2.0: a caller whose 提出方 no sequence can be told for, and what to do instead
NO_SEQUENCE = {"tombstone": "它的认领已经释放：重新认领会话（pool.py claim）再加，或者请入口代提",
               "pool_unreadable": "认领表读不出来：请研究员用 pool.py show 核对",
               "outside": "在本项目目录里开的会话或终端里运行"}


def proposer(root, policy, me, origin):
    """(the 提出方 a 研究员待办 gets for whoever runs todo.py add, None), or (None, why it has none). 1.2.0: the field
    holds one of the seven sequences or 研究员. The researcher's own session and a terminal give 研究员; a claimed
    session, one not through yet (a permit, pending) and a process that shares a claimed session's desktop ID give
    the sequence of that role. A released claim, an unreadable claim table and a session of another directory
    give none: the line in pool.json keeps the session, the field has no option for it."""
    if me is None and origin == "researcher":
        return core.RESEARCHER, None
    role = (me or {}).get("role")
    if not role and origin in ("permit", "pending", "desk_conflict"):
        pl, _ = pool.load(root)
        sid, desk = os.environ.get(pool.SESSION_ENV) or "", os.environ.get(pool.DESK_ENV) or ""
        held = pool.claim_by_desk(pl, desk) if origin == "desk_conflict" else \
            pool.permit_for(pl, sid, desk) or next(iter(pool.pending_for(pl, sid)), None)
        role = (held or {}).get("role")
    seq = (policy["agents"].get(role) or {}).get("sequence")
    if seq:
        return orgspec.OrgSpec().term("seq", seq), None
    return None, NO_SEQUENCE.get(origin, "请研究员用 pool.py show 核对认领表")


def asker(lg, line, side):
    """Who hears that a 研究员待办 is settled: the session its line in pool.json names, else the +1 of the sequence its
    提出方 names (side); nobody when that is 研究员, who hears of his own in the conversation."""
    if side == core.RESEARCHER:
        return None
    by = (line or {}).get("by")
    return by if core.SESSION_NAME.match(by or "") else core.lead_named(lg, side)


def add(root, policy, text, why, done_when, item=None, body=None):
    lacking = [flag for flag, v in (("--text", text), ("--why", why), ("--done-when", done_when)) if not (v or "").strip()]
    if lacking:
        print("出错：研究员待办要写清三件事：--text 要他做什么，--why 为什么（不做会卡住什么），--done-when 做完怎么算数。缺 %s。" % "、".join(lacking))
        return 1
    more = None
    if body:
        full = next((p for p in (body if os.path.isabs(body) else os.path.join(base, body) for base in dict.fromkeys((os.getcwd(), root)))
                     if os.path.isfile(p)), None)
        if not full:
            print("出错：找不到 --body 的文件 %s（先按当前目录、再按项目目录找）" % body)
            return 1
        with open(full, encoding="utf-8") as f:
            more = f.read()
    me, origin = pool.caller(root, policy)
    by = pool.sender_label(me, origin)
    side, why_not = proposer(root, policy, me, origin)
    if not side:
        print("出错：%s加不了研究员待办：“提出方”记的是序列或研究员，认不出它属于哪个序列。%s。" % (pool.ORIGIN_LABEL.get(origin, "未认领的会话"), why_not))
        return 1
    item = str(item).strip().lstrip("#") if item else None
    with pool.locked(root) as pl:
        same = next((t for t in pool.open_todos(pl) if t.get("by") == by and (t.get("text") or "").strip() == text.strip()), None)
        if not same:
            n = max([t["n"] for t in pool.open_todos(pl)] + [int(pl.get("todo_seq") or 0)]) + 1
            pl["todo_seq"] = n
            pl["todos"].append({"n": n, "text": text.strip(), "why": why.strip(), "done_when": done_when.strip(), "item": item,
                                "more": more, "by": by, "sender": side, "at": pool.stamp()})
    if same:
        print("这件事已经记过了（第 %d 条%s），没有再记。" % (same["n"], "，工作项 #%s" % same["work_item"] if same.get("work_item") else "，还没写上飞书"))
        return 0
    pool.log_event(root, {"event": "todo", "n": n, "by": by, "item": item, "line": text.strip()[:200]})
    seq = (policy["agents"].get((me or {}).get("role")) or {}).get("sequence") or "pmo"
    draft = os.path.join(project_paths.HOME, "packages", "drafts", seq, "%s-研究员待办-%d.md" % (datetime.date.today().strftime("%Y%m%d"), n))
    os.makedirs(os.path.dirname(os.path.join(root, draft)), exist_ok=True)
    with open(os.path.join(root, draft), "w", encoding="utf-8") as f:
        f.write(background(save(root, n)))
    save(root, n, draft=draft)
    lg, missing = ledger(root)
    failed = missing
    if lg:
        try:
            with core.write_lock(root):
                e = carry(root, policy, lg, n)
        except (core.LedgerError, orgspec.OrgSpecError, OSError) as err:
            failed = str(err).strip().splitlines()[0][:300]
    announce(root, policy, n)
    if failed:
        print("已记在本地（第 %d 条），入口也收到了；飞书还没写全：%s。\n补齐以后运行 %stodo.py push，从断掉的那一步接着做，不会重复建。" % (n, failed, RUN))
        return 0
    print("已建研究员待办（第 %d 条）：工作项 #%s，飞书任务 %s，背景文档 %s。\n入口会告诉研究员。他做完了，或者你自己核对到了结果，运行 %stodo.py done %d --note '<他的原话或核对到的结果>'。" % (
        n, e["work_item"], e.get("task_link") or e["task"], e["doc"], RUN, n))
    return 0


def push(root, policy):
    pl, ok = pool.load(root)
    if not ok:
        print("出错：读不出 .claude/state/pool.json；请研究员先处理。")
        return 1
    waiting = [t for t in pool.open_todos(pl) if not t.get("linked")]
    if not waiting:
        print("没有留在本地的研究员待办，都已经写上飞书。")
        return 0
    old = [t for t in waiting if pool.stale_todo(t)]
    waiting = [t for t in waiting if not pool.stale_todo(t)]
    for t in old:                                      # a line of before 1.1.6 is not turned into a task: what it lacks nobody here knows
        print("第 %d 条是 1.1.6 以前记的（%s，%s 提），没写“为什么”和“做完怎么算数”，写不上飞书。还要做的，用 %stodo.py add 重记一条，"
              "再运行 %stodo.py done %d --note '已重记' 划掉它；不用做了的直接划掉。" % (t["n"], short(t.get("text"), 40), t.get("by"), RUN, RUN, t["n"]))
    if not waiting:
        return 1
    lg, missing = ledger(root)
    if not lg:
        print("还补不了，%d 条留在本地：%s。" % (len(waiting), missing))
        return 1
    code = 1 if old else 0
    for t in waiting:
        try:
            with core.write_lock(root):
                e = carry(root, policy, lg, t["n"])
            announce(root, policy, t["n"])
            print("第 %d 条已补上：工作项 #%s，飞书任务 %s。" % (t["n"], e["work_item"], e.get("task_link") or e["task"]))
        except (core.LedgerError, orgspec.OrgSpecError, OSError) as err:
            print("第 %d 条还没补上：%s" % (t["n"], str(err).strip().splitlines()[0][:300]))
            code = 1
    return code


def may(root, policy, proposer, side=None):
    """(None, who runs it) when the session may say a 研究员待办 is done or not: the entry, whoever asked for it,
    and the researcher's own session. Else (why not, who). Whoever asked is the session its line in pool.json names
    (proposer); once that line is gone (side: its 提出方, a sequence), every session of the sequence: the one that
    asked is told to check and reopen it, and nothing else says which session that was."""
    me, origin = pool.caller(root, policy)
    by = pool.sender_label(me, origin)
    if me is None:
        if origin == "outside":
            return "%s不能改研究员待办的状态：%s" % (pool.ORIGIN_LABEL[origin], pool.RESEARCHER_HERE), by
        return (None, by) if origin in (None, "researcher") else ("%s不能改研究员待办的状态：先认领会话（pool.py claim）" % pool.ORIGIN_LABEL.get(origin, "未认领的会话"), by)
    seq = (policy["agents"].get(me.get("role")) or {}).get("sequence")
    if me.get("role") == policy.get("entry_role") or core.same_session(me.get("name"), proposer or "") or \
            side and seq and orgspec.OrgSpec().term("seq", seq) == side:
        return None, by
    return "（%s）不能改这条研究员待办的状态：只由入口、提出方%s和研究员自己的会话来做。听到研究员说做完了，告诉入口" % (
        me.get("name"), "（%s）的会话" % side if side else "（%s）" % proposer if proposer else ""), by


def found(root, ref):
    """(the line of pool.json or None, the work item ID or None) a number or a work item ID names."""
    pl, _ = pool.load(root)
    e = entry_of(pl or {}, ref)
    ref = str(ref).strip().lstrip("#")
    return e, (e or {}).get("work_item") or (ref if re.fullmatch(r"\d{6,}", ref) else None)


def settle(root, policy, ref, note, resolve):
    """todo.py done and todo.py reopen."""
    note = (note or "").strip()
    if not note:
        print("出错：--note 必填：%s" % ("研究员的原话，或者核对到的结果；不用做了的写“不用做了：<原因>”" if resolve else "差什么"))
        return 1
    lg, missing = ledger(root)
    e, item = found(root, ref)
    if not e and not item:
        print("出错：没有第 %s 条研究员待办；写编号（pool.py show、ledger.py query queue 列着）或者工作项 ID。" % ref)
        return 1
    if not item:                                       # never reached Feishu: the line is all there is
        no, by = may(root, policy, e.get("by"))
        if no:
            print("出错：%s。" % no)
            return 1
        if not resolve:
            print("第 %d 条还没写上飞书，本来就开着：补齐以后运行 %stodo.py push。" % (e["n"], RUN))
            return 0
        strike(root, e["n"])
        pool.log_event(root, {"event": "todo_done", "n": e["n"], "by": by, "line": note[:200]})
        print("第 %d 条划掉了（它还没写上飞书）：%s。" % (e["n"], short(e["text"])))
        if by != e.get("by"):
            tell(root, policy, e.get("by"), "你提的研究员待办“%s”解决了：%s" % (short(e["text"], 40), note))
        return 0
    if not lg:
        print("出错：现在写不了飞书（%s）。" % missing)
        return 1
    try:
        it = lg.item(item)
        if it is None or it.get("type") != TODO:
            print("出错：#%s 不是研究员待办%s。" % (item, "，是%s" % lg.spec.term("wi", it["type"]) if it and it.get("type") else ""))
            return 1
        side = lg.text_of(it, "sender")
        proposer = asker(lg, e, side)
        no, by = may(root, policy, proposer, None if e or side == core.RESEARCHER else side)
        if no:
            print("出错：%s。" % no)
            return 1
        was = core.todo_resolved(lg, it)
        if not resolve and not was:                    # open already: nothing to say, nothing to move
            print("研究员待办 #%s 本来就是待处理，没有动。" % item)
            return 0
        guid = (e or {}).get("task") or core.task_guid(lg.text_of(it, "task_link"))
        said = [bool(resolve), note]
        with core.write_lock(root):
            # the words that settle it, once: not again in a second run, nor in the run that finishes one that stopped
            if (was != resolve or e) and (e or {}).get("said") != said:
                lg.meegle("comment", "add", "--work-item-id", str(item), "--content",
                          "%s %s%s" % (lg.tag, "" if resolve else "重开：", note), write=True)
                if e:
                    save(root, e["n"], said=said)
            core.todo_move(lg, item, resolve)
            if guid:
                core.task_set(lg, guid, resolve)
                if (core.task_done_at(core.task_of(lg, guid)) is not None) != resolve:
                    raise core.LedgerError("飞书任务 %s 标完回读不对" % guid)
    except (core.LedgerError, orgspec.OrgSpecError, OSError) as err:
        print("出错：%s\n修好后重跑同一条命令：已经改好的那一边不会再改。" % str(err).strip())
        return 1
    name = it.get("name") or (e or {}).get("text") or ""
    pool.log_event(root, {"event": "todo_done" if resolve else "todo_reopen", "n": (e or {}).get("n"), "item": item, "by": by, "line": note[:200]})
    if resolve:
        if e:
            strike(root, e["n"])
        print("研究员待办 #%s %s：工作项转成了“%s”%s%s。" % (
            item, "已解决" if not was else "本来就已解决", lg.state(TODO, "resolved"), "，飞书任务标了完成" if guid else "，它没有飞书任务",
            "，原话记成了评论" if was != resolve or e else ""))
        if proposer and by != proposer and (not was or e):
            tell(root, policy, proposer, "你提的研究员待办 #%s“%s”解决了：%s。照“做完怎么算数”核对一下；没做成，运行 %stodo.py reopen %s --note '<差什么>'。" % (
                item, short(name, 40), note, RUN, item), item)
        return 0
    with pool.locked(root) as pl:                      # open again: a line again, so that whoever asked hears when it is done
        for t in pool.open_todos(pl):
            if str(t.get("work_item") or "") == str(item):
                t.pop("said", None)
        if not entry_of(pl, item):
            n = max([t["n"] for t in pool.open_todos(pl)] + [int(pl.get("todo_seq") or 0)]) + 1
            pl["todo_seq"] = n
            pl["todos"].append({"n": n, "text": name, "by": proposer or side or by, "at": pool.stamp(), "work_item": str(item), "task": guid,
                                "task_link": lg.text_of(it, "task_link"), "linked": True, "told": True})
    print("研究员待办 #%s 重开了：工作项回到待处理%s。" % (item, "，飞书任务重新打开，研究员会在清单里再看到它" if guid else ""))
    tell(root, policy, entry_session(policy), "研究员待办 #%s“%s”重开了：%s。再跟研究员说一声。" % (item, short(name, 40), note), item)
    return 0


def sync(root, policy):
    """The Feishu tasks the researcher ticked since: each one's work item resolved, whoever asked told. A task is
    taken for a work item's only when the two name each other: the work item's 飞书任务 field holds the task, and
    the task carries the work item's mark. A work item resolved some other way has its task ticked, and whoever
    asked hears of it here too. Whether the thing was really done is for whoever asked to check."""
    me, origin = pool.caller(root, policy)
    if me is not None and me.get("role") != policy.get("entry_role"):
        print("出错：对账由入口来跑（研究员自己的会话也行）。你提的任务有了结果，会有留言到你的收件箱。")
        return 1
    lg, missing = ledger(root)
    if not lg:
        print("出错：现在对不了账（%s）。" % missing)
        return 1
    done, odd, failed = [], [], None
    pl, _ = pool.load(root)
    lines = {str(t.get("work_item")): t for t in pool.open_todos(pl or {}) if t.get("work_item")}
    try:
        ticked = core.tasks_ticked(lg)
        waiting = core.todo_rows(lg)
        with core.write_lock(root):
            for row in waiting:
                guid = core.task_guid(row.get("task"))
                if not guid or guid not in ticked:
                    continue
                if core.task_of(lg, guid).get("extra") != core.todo_mark(lg, row["id"]):
                    odd.append("#%s“%s”：它的“飞书任务”字段指着的任务（%s）不是为它建的，没有更新" % (row["id"], short(row["name"], 30), guid))
                    continue
                lg.meegle("comment", "add", "--work-item-id", row["id"], "--content",
                          "%s 研究员在飞书任务里标了完成（%s）" % (lg.tag, ticked[guid]), write=True)
                core.todo_move(lg, row["id"], True)
                done.append((row["id"], row["name"], row.get("by"), "在飞书任务里完成于 %s" % ticked[guid]))   # by: its 提出方
            for item, line in lines.items():           # resolved some other way (on the web page): the task follows
                if item in {r["id"] for r in waiting}:
                    continue
                it = lg.item(item)
                if it is None or not core.todo_resolved(lg, it):
                    continue
                guid = line.get("task") or core.task_guid(lg.text_of(it, "task_link"))
                if guid and guid not in ticked:
                    core.task_set(lg, guid, True)
                done.append((item, it.get("name"), lg.text_of(it, "sender"), "工作项在别处已经转成已解决"))
    except (core.LedgerError, orgspec.OrgSpecError, OSError) as err:
        failed = str(err).strip()
    said = []
    for item, name, side, how in done:                 # what was resolved is resolved, whatever stopped the rest
        line = lines.get(str(item))
        if line:
            strike(root, line["n"])
        who = asker(lg, line, side)
        if who:
            tell(root, policy, who, "你提的研究员待办 #%s“%s”解决了（%s）。照“做完怎么算数”核对一下；没做成，运行 %stodo.py reopen %s --note '<差什么>'。" % (
                item, short(name, 40), how, RUN, item), item)
        said.append((item, name, (line or {}).get("by") or side, how))
    if failed:
        print("出错：%s\n已经更新的 %d 条不受影响；修好后重跑 todo.py sync。" % (failed, len(done)))
    if done:
        print("对账：更新了 %d 条研究员待办，报给研究员：" % len(done))
        for item, name, by, how in said:
            print("- #%s %s（%s%s）" % (item, short(name), how, "，%s 提" % by if by else ""))
    else:
        print("对账：没有要更新的，研究员在飞书任务里打过勾的都已经记上了。")
    for line in odd:
        print("对不上：" + line)
    return 1 if failed else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="研究员待办：要研究员亲手做、不用拍板的事", allow_abbrev=False)
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("add")
    p.add_argument("--text", help="要研究员做什么")
    p.add_argument("--why", help="为什么")
    p.add_argument("--done-when", help="做完怎么算数")
    p.add_argument("--for", dest="item", metavar="ID", help="所属工作项的 ID")
    p.add_argument("--body", metavar="FILE", help="补充背景的本地文件")
    sub.add_parser("push")
    for name in ("done", "reopen"):
        p = sub.add_parser(name)
        p.add_argument("ref", nargs="?", help="编号，或者工作项 ID")
        p.add_argument("--note", help="研究员的原话，或者核对到的结果")
    sub.add_parser("sync")
    args = ap.parse_args(argv)
    if not args.cmd:
        ap.print_help()
        return 2
    root = core.project_root()
    ids = core.load_json(os.path.join(root, project_paths.HOME, "feishu", "ids.json"), {}) or {}
    if space.old_binding(ids, orgspec.Contract(orgspec.OrgSpec())):    # 1.2.0: before pool.json has a line and the entry is told
        print("出错：%s" % space.OLD_PROJECT)
        return 1
    policy = pool.need_pool(root)
    if args.cmd == "add":
        return add(root, policy, args.text, args.why, args.done_when, args.item, args.body)
    if args.cmd == "push":
        return push(root, policy)
    if args.cmd == "sync":
        return sync(root, policy)
    if args.ref is None:
        print("出错：todo.py %s 后面写编号或者工作项 ID，ledger.py query queue 列着" % args.cmd)
        return 1
    return settle(root, policy, args.ref, args.note, args.cmd == "done")


if __name__ == "__main__":
    sys.exit(main())
