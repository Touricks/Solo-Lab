#!/usr/bin/env python3
"""Read the task ledger (Feishu Project). For every session; nothing here writes.

    ledger.py get <ID> [--raw]              type, state, flow, name and the fields that have a value
    ledger.py next <ID>                     the step the item is at: who is responsible, what is still to fill in
    ledger.py query <name> [--sequence s]   queue | blocked | verifying | open | cross | tasks | recent | feedback |
                                            source:<ID>; feedback: every 反馈, the archived ones too;
                                            queue: the decisions waiting on the researcher, each with its stage
                                            (待决定, or 待执行 while the researcher, its 执行方, has still to
                                            carry it out) and 紧急程度; blocked with 阻塞原因; both with the
                                            main document, and a decision's 回复期限, 执行方 and 研究员要做的事,
                                            kept in the registration receipt
                                            open, cross and tasks with each item's 截止时间, 已过 once it passed
    ledger.py took <type>                   the last ten items of a type (研究任务, 同序列需求, 跨序列需求, 决策) that
                                            ended, each from its registration to its end, and the shortest, median
                                            and longest of them: what a session looks at before it writes a deadline
    ledger.py mql <name> [--sequence s]     print the MQL only
    ledger.py trace <ID>                    follow 来源工作项 upwards
    ledger.py status <ID>                   print the 状态包 section of the main document
    ledger.py settled [--task ID] [--sequence s] [--keyword w] [--all]
                      [--cards ID,ID] [--into <草稿>]
                                            what is settled: the decisions the researcher made and the research
                                            tasks that have a conclusion, a line each; with --cards, a card for
                                            each ID named, cut from the work items and their documents; with
                                            --into, written into the draft's section 已有的决定和结论 (a local file:
                                            nothing is written to the space)

Package documents are written with docs.py, work items with workitem.py; what the three share is in
ledger_core.py.
"""
import datetime
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import orgspec  # noqa: E402
import pool  # noqa: E402
import ledger_core as core  # noqa: E402
import project_paths  # noqa: E402
import lessons  # noqa: E402

def step_lines(lg, wid, it, node, nodes, item_id="<任务 ID>"):
    """What `next` shows for the node an item is at. 1.1.8: a step of a research task that still lacks a link
    field says the two ways such a field is filled, the document its +1 wrote and the delivery of what it handed
    down, and names the section of the role file that has the rest: the role text no longer carries them."""
    label, _ = core.responsible(lg, wid, it, node)
    lines = ["  这一步：%s（%s），负责方：%s" % (node["name"], node["key"], label)]
    links = []
    for r in node["required"]:
        filled = core.plain(it["fields"].get(r["field_key"])) is not None or r.get("value") not in (None, "", [])
        slot = next((s for s, k in (lg.field_keys.get(wid) or {}).items() if k == r["field_key"]), None)
        lines.append("    %s %s%s" % ("已填" if filled else "待填", r.get("name") or r["field_key"], "（%s）" % slot if slot else ""))
        if not filled and r.get("field_type") == "link":
            links.append(r.get("name") or r["field_key"])
    if links and wid == lg.contract.main_line():
        field = links[0] if len(links) == 1 else "<字段>"
        lines.append("    待填的链接字段（%s）有两条路。自己写的：运行 %sdocs.py attach %s %s <本地文件> --apply 自己上传，"
                     "登记请求里写 %s=@<本地文件>。委托下去做的：用承接方那份交付包的链接，它在那条同序列需求的“交付包”字段里。"
                     "做之前读角色文件的“%s”一节。" % ("、".join(links), core.RUN, item_id, field, field, core.STEP_SECTION))
    if not node["required"]:
        lines.append("    没有必填项")
    for slot, _ in core.sign_slots(lg, wid, node):
        lines.append("    “%s”填一条研究员批准的决策工作项的 ID，确认前由脚本核对" % lg.spec.field_name(slot))
    after = [n["name"] for n in nodes if n["key"] in node["next"]]
    lines.append("  下一步：%s" % ("、".join(after) if after else "没有了，这是最后一步"))
    return lines


def next_step(lg, item_id):
    """`ledger.py next`: where an item is and what its step still needs. Reads only."""
    it, wid = core.typed_item(lg, item_id)
    if it is None:
        return None
    if lg.contract.state_flow(wid) is not None:         # 1.1.6: 研究员待办 has no step and nobody to ask for one
        done = core.todo_resolved(lg, it)
        return "#%s  %s  %s  %s\n  %s" % (item_id, lg.spec.term("wi", wid), it["state"], it["name"], (
            "已经解决。没做成的话，提出方运行 %stodo.py reopen %s --note '<差什么>'。" % (core.RUN, item_id) if done else
            "等研究员亲手做，没有节点。他做完了或说不用做了，入口或提出方运行 %stodo.py done %s --note '<他的原话或核对到的结果>'；"
            "他在飞书任务里打了勾的，入口运行 %stodo.py sync。" % (core.RUN, item_id, core.RUN)))
    nodes = lg.flow_nodes(item_id)
    lines = ["#%s  %s%s  %s  %s" % (item_id, lg.spec.term("wi", wid), "·" + it["flow"] if it.get("flow") and len(lg.space_type(wid).get("flows") or {}) > 1 else "",
                                  it["state"], it["name"])]
    doing = [n for n in nodes if n["status"] == "doing"]
    if not doing:
        lines.append("  流程已经走完。" if all(n["status"] == "finished" for n in nodes) else "  没有进行中的节点：工作项可能已终止。")
    for node in doing:
        lines += step_lines(lg, wid, it, node, nodes, item_id)
        cmd = "archive %s" % item_id if core.is_last(node) else "confirm %s --by <会话名>" % item_id
        lines.append("  书记员推进：workitem.py %s" % cmd)
    reason = lg.text_of(it, "blocked_reason") if "blocked_reason" in lg.contract.slots(wid, "fields") else None
    if reason:
        lines.append("  阻塞中（%s 起）：%s" % ((lg.text_of(it, "blocked_since") or "?")[:10], reason))
    return "\n".join(lines)
SHOWN = (("urgency", "紧急程度"), ("due", "回复期限"), ("deadline", "截止时间"), ("executor", orgspec.EXECUTOR),
         ("researcher_action", orgspec.RESEARCHER_ACTION), ("blocked_reason", "阻塞原因"),
         ("sender", "发出方"), ("category", "类别"), ("handling", "处理说明"), ("doc", "主文档"))
# 1.1.8, query feedback: every 反馈, the archived ones too, each with who said it (导师 or 研究员), its 类别 and
# 处理说明 once it is resolved, and its main document, which holds the words as they were said. The entry writes a
# commitment to the advisor into 处理说明 as a line of its own, so the list is where 运营 finds the earlier ones.
# The three fields are read by name where the contract has no slot for them (core.QUERY_FIELDS, in this order);
# the document's link comes from the registration receipt, as it does for queue and blocked.
FEEDBACK_CELLS = ("sender", "category", "handling")
# A decision goes through three stages (the researcher, 2026-11-16): 待决定; 待执行 (the scribe confirms 决定 as soon as the researcher decides and tells
# the 执行方, so every session knows the choice); 归档, which means it was carried out. The package header's
# 执行方 carries it out: the researcher, or a session, which asks the scribe to archive it as soon as it is
# done. query queue shows the stage in place of the state: every decision 待决定, and a decided one only
# while the researcher has still to carry it out.
STAGES = {"pending": "待决定", "decided": "待执行"}
PAST_DUE = "待决定（已到期，继续等研究员）"     # past its expiry time and no 到期默认 for it: first in the list


def past_due_waiting(lg):
    """IDs of the pending decisions past their expiry time (their registration plus the expiry time in
    .solo-lab/org/decisions.md, as the inbox hook works it out) that keep waiting for the researcher: irreversible,
    carried out by the researcher, or decided once and rolled back to 待决定."""
    at, hours, out = core.now_at(), core.expiry_hours(lg.root)[0], set()
    for item_id, entry in core.load_gates(lg.root)["pending"].items():
        due = pool.expires_at(entry, hours)
        if due and at >= due and not pool.takes_default(entry):
            out.add(str(item_id))
    return out


def shown_fields(lg, name, rows):
    """Rows of the named queries queue and blocked, with their extra cells under the slot's name and
    what the registration receipt kept: the main document's link, and a decision's 回复期限; queue
    also a decision's 执行方 (carried_out_by: on a receipt older than that line, 研究员 when the
    researcher has something to do, nothing otherwise), its 研究员要做的事 (无 when the receipt says
    null, nothing on an older receipt) and its stage (STAGES). A decided one that a session carries out
    is left out of queue; one past its expiry time that keeps waiting for the researcher comes first, its stage
    PAST_DUE. Rows of feedback carry their extra cells under FEEDBACK_CELLS."""
    if name == "feedback":
        cells = dict(zip((lg.key_of("feedback", ref) for ref in core.QUERY_FIELDS["feedback"]), FEEDBACK_CELLS))
        rows = [{cells.get(key, key): value for key, value in r.items()} for r in rows]
        for r in rows:
            doc = core.receipt_of(lg, r.get("work_item_id")).get("doc")
            if doc:
                r["doc"] = doc
        return rows
    if name in ("open", "cross", "tasks"):              # 1.1.9: the 截止时间, and whether it passed
        key = lg.key_of(core.QUERIES[name][0], "due")
        for r in rows:
            day = day_of(r.pop(key, None)) if key else None
            if day:
                r["deadline"] = day.isoformat() + ("（已过）" if day < datetime.date.today() else "")
        return rows
    if name not in ("queue", "blocked"):
        return rows
    slots = {}
    for wid in lg.types:
        for slot in ("urgency", "blocked_reason"):
            key = lg.key_of(wid, slot)
            if key:
                slots[key] = slot
    decided = lg.state("decision", "decided") if name == "queue" else None
    late = past_due_waiting(lg) if name == "queue" else set()
    out = []
    for r in rows:
        for key in [k for k in r if k in slots]:
            r[slots[key]] = r.pop(key)
        rec = core.receipt_of(lg, r.get("work_item_id"))
        for key in ("due", "doc"):
            if rec.get(key) and key not in r:
                r[key] = rec[key]
        if name == "queue":
            who = core.carried_out_by(rec)
            if r.get("work_item_status") == decided and who != core.RESEARCHER:
                continue
            r["stage"] = STAGES["decided" if r.get("work_item_status") == decided else "pending"]
            if r["stage"] == STAGES["pending"] and str(r.get("work_item_id")) in late:
                r["stage"] = PAST_DUE
            if rec.get("version"):                         # a revision is not pushed: the list shows its number
                r["version"] = rec["version"]
            if who:
                r["executor"] = who
            if "researcher_action" in rec:
                r["researcher_action"] = rec["researcher_action"] or orgspec.NOTHING
        out.append(r)
    return sorted(out, key=lambda r: r.get("stage") != PAST_DUE)          # stable: the space's order otherwise


def brief_lines(lg, pending=False):
    """One line for each 简版决策 this project uploaded, the oldest first: what the researcher is asked, who wrote
    it, since when, its link; a decided one with the first line of his answer and whether it was promoted to a
    work item. They are read from the upload receipts (.solo-lab/packages/sent/brief-*.json): a 简版决策 is no work item
    and the space knows nothing of it. pending keeps the ones he has not decided."""
    out = []
    for rec in core.brief_receipts(lg):
        decided = rec.get("status") == "decided"
        if pending and decided:
            continue
        head = "%s  %s  %s（%s）" % ("已定" if decided else "待定", rec.get("day") or "", rec.get("heading") or rec.get("title") or "", rec.get("by") or "?")
        if decided:
            item = (core.find_receipt(lg, os.path.join(lg.root, rec["package"])) or {}).get("work_item_id") if rec.get("package") else None
            up = "已升级成决策 #%s" % item if item else "要升级，决策包 %s 还没登记" % rec["package"] if rec.get("package") else \
                "要升级，决策包还没生成" if rec.get("promote") else "不升级"
            head += "  决定（%s）：%s  %s" % ((rec.get("decided_at") or "")[:10], rec.get("gist") or "", up)
        else:
            head += "  作者%s" % ("建议升级" if rec.get("suggested") else "建议不升级")
        out.append("%s  %s" % (head, rec.get("doc")))
    return out


def todo_lines(lg):
    """(the 研究员待办 that wait for the researcher, those he ticked in Feishu whose work item does not say so
    yet), as lines. Reads only: the ticked ones are resolved by `todo.py sync`, which the entry runs."""
    if lg.mode == "offline" or core.TODO not in lg.types or not (lg.field_keys.get(core.TODO) or {}).get("task_link"):
        return [], []
    rows = core.todo_rows(lg)
    ticked = core.tasks_ticked(lg) if rows else {}
    waiting, done = [], []
    for r in rows:
        line = "#%s  %s（%s 提%s）" % (r["id"], r["name"], r.get("by") or "?", "，为 #%s" % r["source"] if r.get("source") else "")
        guid = core.task_guid(r.get("task"))
        if guid in ticked:
            done.append("%s  完成于 %s" % (line, ticked[guid]))
        else:
            waiting.append("%s  做完了运行：%stodo.py done %s --note '<他的原话>'" % (line, core.RUN, r["id"]))
    return waiting, done


def print_todos(lg, alone=False):
    waiting, ticked = todo_lines(lg)
    if waiting:
        print("%s等研究员亲手做的研究员待办（不算决策；研究员来谈时列在决策清单后面，带上飞书任务的链接）：\n%s" % ("" if alone else "\n", "\n".join(waiting)))
    if ticked:
        print("\n已打勾，等对账（研究员在飞书任务里标了完成，飞书项目还没更新）：入口运行 %stodo.py sync。\n%s" % (core.RUN, "\n".join(ticked)))
    if alone:
        print("共 %d 条待处理%s。" % (len(waiting), "，%d 条已打勾等对账" % len(ticked) if ticked else ""))
    return waiting, ticked


def query(lg, name, sequence=None, as_json=False):
    if name == "briefs":                               # no work items: the 简版决策, decided or not
        lines = brief_lines(lg)
        print("\n".join(lines + ["共 %d 份简版决策，%d 份待定。" % (len(lines), len(brief_lines(lg, pending=True)))]))
        return lines
    if name == "todo":                                 # 1.1.6: what the researcher is to do by hand
        waiting, ticked = print_todos(lg, alone=True)
        return waiting + ticked
    rows = []
    for mql in core.mql_text(lg, name, sequence):
        rows += core.query_all(lg, mql)
    rows = shown_fields(lg, name, rows)
    if as_json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    else:
        for r in rows:
            extra = "  版本：第 %s 版" % r["version"] if r.get("version") else ""
            extra += "".join("  %s：%s" % (label, core.one_line(r[key] if isinstance(r[key], str) else core.plain(r[key])))
                             for key, label in SHOWN if r.get(key) not in (None, "", [], {}))    # an item a line, whatever a text field holds
            print("#%s  %s  %s%s" % (r.get("work_item_id"), r.get("stage") or r.get("work_item_status", ""), r.get("name", ""), extra))
        if lg.mode != "offline":
            print("共 %d 项。" % len(rows))
        waiting = brief_lines(lg, pending=True) if name == "queue" else []
        if waiting:                                    # 1.1.2: what waits for the researcher without being a work item
            print("\n还没定的简版决策（不是工作项，不进决策队列；研究员来谈时列在决策清单后面）：\n" + "\n".join(waiting))
        if name == "queue":                            # 1.1.6: and what he is to do by hand
            print_todos(lg)
            waiting = lessons.pending_lines(lg.root)
            if waiting:                                # 1.1.9: the 经验库 candidates waiting for his “通过”, from the local copy
                print("\n待审的经验候选（不是工作项；研究员明确说“通过”才进经验库，来谈时列在后面）：\n" + "\n".join(waiting))
    return rows


def day_of(value):
    """The day a date field holds: the space gives it in milliseconds, or as text. Read in this machine's time zone:
    the scripts write UTC noon, the web page the midnight of the account's zone, which is the researcher's."""
    text = str(value or "").strip()
    if text.isdigit():
        return datetime.datetime.fromtimestamp(int(text) / 1000).date()
    m = re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})", text)
    try:
        return datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None
    except ValueError:
        return None


# 1.1.9, problem 40: a deadline is written from what the project's items of the kind took, not from a figure in an
# example (the researcher, 2026-11-30: guide the model, do not fix what it expects). `took` lists facts and works
# nothing out: the ten items of a type that ended last, each from its registration (the receipt's registered_at)
# to the last node finished in the space, a decision to the time the researcher decided (decided_at).
TOOK = {"research_task": ("archived",), "same_seq": ("accepted", "archived"), "cross_request": ("accepted", "archived"),
        "decision": ("decided", "archived")}
TOOK_SHOWN = 10


def took_type(lg, kind):
    names = {lg.spec.term("wi", wid): wid for wid in TOOK}
    wid = names.get(kind) or (kind if kind in TOOK else None)
    if not wid:
        raise core.LedgerError("没有类型“%s”；写 %s" % (kind, "、".join(names)))
    return wid


def ended_at(lg, wid, item_id, rec):
    """When an item ended: a decision when the researcher decided, a node flow when its last node was finished."""
    if wid == "decision":
        return aware(pool.parse_time(rec.get("decided_at")))
    try:
        nodes = lg.flow_nodes(item_id) or []
    except core.LedgerError:
        return None
    done = [int(n["finished_at"]) for n in nodes if n.get("status") == "finished" and str(n.get("finished_at") or "").isdigit()]
    return datetime.datetime.fromtimestamp(max(done) / 1000).astimezone() if done else None


def aware(at):
    return at.astimezone() if at and at.tzinfo is None else at


def span(seconds):
    if seconds < 3600:
        return "%d 分钟" % max(1, round(seconds / 60))
    if seconds < 86400:
        return "%d 小时" % round(seconds / 3600)
    return ("%.1f" % (seconds / 86400)).rstrip("0").rstrip(".") + " 天"


def took(lg, kind):
    """`ledger.py took <type>`: what the items of a type that ended last took. Reads only."""
    wid = took_type(lg, kind)
    cn = lg.spec.term("wi", wid)
    due = lg.key_of(wid, "due")
    states = [lg.state(wid, s) for s in TOOK[wid]]
    mql = core._select(lg, wid, "`work_item_status` IN (%s)" % ", ".join("'%s'" % s for s in states), [k for k in (due, "updated_at") if k])
    if lg.mode == "offline":
        print(mql)
        return []
    rows = core.query_all(lg, mql)
    rows.sort(key=lambda r: (int(str(r.get("updated_at") or 0)) if str(r.get("updated_at") or 0).isdigit() else 0,
                             int(r.get("work_item_id") or 0)), reverse=True)
    out = []
    for r in rows:
        if len(out) >= TOOK_SHOWN:
            break
        rec = core.receipt_of(lg, r.get("work_item_id"))
        start = aware(pool.parse_time(rec.get("registered_at")))
        end = ended_at(lg, wid, r.get("work_item_id"), rec) if start else None
        if start and end:
            out.append((end, start, r))
    if not out:
        print("本项目还没有结束的%s，按这件事本身要做多久估。" % cn)
        return []
    out.sort(key=lambda x: x[0], reverse=True)
    print("本项目最近 %d 条结束了的%s（从登记到%s）：" % (len(out), cn, "研究员定下" if wid == "decision" else "最后一个节点完成"))
    seconds = []
    for end, start, r in out:
        sec = max(0, (end - start).total_seconds())
        seconds.append(sec)
        deadline = day_of(r.get(due)) if due else None
        print("#%s  %s  登记 %s  结束 %s  用了 %s%s" % (r.get("work_item_id"), r.get("name", ""), start.date().isoformat(), end.date().isoformat(),
                                                    span(sec), "  截止 %s" % deadline.isoformat() if deadline else ""))
    seconds.sort()
    mid = seconds[len(seconds) // 2] if len(seconds) % 2 else (seconds[len(seconds) // 2 - 1] + seconds[len(seconds) // 2]) / 2
    print("最短 %s，中位 %s，最长 %s。" % (span(seconds[0]), span(mid), span(seconds[-1])))
    return [r for _, _, r in out]


def digest(lg, item_id):
    """`ledger.py get`: type, state, flow, name and the fields that have a value, by their names
    in the space; a field the contract names shows its slot too."""
    it = lg.item(item_id)
    if it is None:
        return None
    lg.people(it, item_id)
    wid = it["type"]
    flows = lg.space_type(wid).get("flows") or {} if wid else {}
    lines = ["#%s  %s%s  %s  %s" % (item_id, lg.spec.term("wi", wid) if wid else "?",
                                  "·" + it["flow"] if it.get("flow") and len(flows) > 1 else "", it["state"], it["name"])]
    if wid:
        slots = {k: s for s, k in (lg.field_keys.get(wid) or {}).items()}
        fields = [f for f in lg.space_type(wid).get("fields") or [] if str(f.get("field_key")).startswith("field_")]
        if not fields:                                   # no snapshot: at least the slots
            fields = [{"field_key": k, "name": lg.spec.field_name(s)} for k, s in slots.items()]
        for f in fields:
            text = core.plain(it["fields"].get(f["field_key"]))
            if text:
                lines.append("  %s%s：%s" % (f["name"], "（%s）" % slots[f["field_key"]] if f["field_key"] in slots else "", text))
    pages = core.page_receipts(lg, item_id)              # 1.1.6: what backs its documents, from this project's receipts
    if pages:
        lines.append("  过程文档：")
        for r in pages:
            lines.append("    %s（%s 首次上传，第 %s 版，挂在%s）：%s" % (
                r.get("title") or r.get("draft"), r.get("first_by") or "?", r.get("version") or 1,
                "“%s”字段下" % r["field"] if r.get("field") else "主文档下", r["doc"]))
    return "\n".join(lines)


def trace(lg, item_id):
    seen = []
    cur = str(item_id)
    while cur and cur not in seen and len(seen) < 20:
        seen.append(cur)
        if core.is_local(cur):                         # a task without a work item: its receipt names the item above it
            rec = core.local_task(lg, cur)[1]
            print("#%s  没建工作项的任务  %s  %s" % (cur, rec.get("state") or core.LOCAL_OPEN, rec.get("title") or ""))
            cur = str(rec.get("source") or "") or None
            continue
        it = lg.item(cur)
        if it is None:
            print("#%s（离线，无法回溯）" % cur)
            return
        kind = lg.spec.term("wi", it["type"]) if it["type"] else "?"
        print("#%s  %s  %s  %s" % (cur, kind, it["state"], it["name"]))
        nxt = lg.text_of(it, "source_item")
        cur = nxt.strip() if nxt else None


def status(lg, item_id):
    """The 状态包 section, found by its heading in the outline. The router matches
    messages without a work item ID against it, the item's name and its fields."""
    url = lg.doc_url(item_id)
    heads = core.heading_ids(lg, url)
    start = next((b for b, t in heads if t == "状态包"), None)
    if lg.mode == "offline":
        start = start or "<状态包标题的 block_id>"
    if not start:
        raise core.LedgerError("主文档里找不到“状态包”标题")
    data = lg.lark("docs", "+fetch", "--doc", url, "--doc-format", "markdown", "--scope", "section",
                   "--start-block-id", start)
    if data is not None:
        print(core.scoped_markdown(data) or json.dumps(data, ensure_ascii=False, indent=2))


# ------------------------------------------------------------ what is settled
# 结论清单 (the researcher, 2026-11-21): what was decided and concluded before, for a session that writes a decision
# package or opens a research task, and for the entry when the researcher asks. Three layers. The index: a line for
# every settled decision and concluded research task of a range, from the work items' fields; it is for picking, and
# says nothing more. A card, for the few picked (CARDS_MAX at a time): a decision's 认知层 and 背景 as its package
# wrote them, its 决定内容 as the work item holds it, the options that were not taken, what came after; a research
# task's fields, the 结论 section of its 结论文档 and what the researcher decided at its last step. The document:
# the link every card ends with. Nothing here says what a settled thing means for the question at hand: the
# session that reads it does.
SETTLED_MAX, CARDS_MAX, CUT = 60, 5, orgspec.BACKGROUND_MAX
SUPERSEDED_BY = re.compile(r"被 #(\d+) 取代")
TASK_FACTS = ("探索问题", "成功标准", "评测集版本", "规格版本", "总预算", "已用预算", "波动估计", "候选假设")
DECIDED, CARRIED_OUT = STAGES["decided"], "已执行"


def cut(text, limit):
    text = (text or "").strip()
    return text if len(text) <= limit else text[:limit].rstrip() + "……（下略，见原文）"


def settled_rows(lg, task=None, sequence=None, keyword=None):
    """What is settled, the newest work item first: [{id, kind (decision or task), state, name, gist, text,
    date, superseded_by}]. A decision's text is its 决定内容, its gist the first line of it, its date the day it
    was decided (from its receipt, '' when this project has none); a research task's gist is its 结论 or 去向.
    keyword keeps the rows whose name or text has it, case aside."""
    decided = lg.state("decision", "decided") if "decision" in lg.types else None
    rows = {}
    for kind, mql, cols in core.settled_mql(lg, task, sequence):
        for r in core.query_all(lg, mql):
            item_id = str(r.get("work_item_id"))
            got = {what: r.get(key) for key, what in cols.items()}
            got = {k: v if isinstance(v, str) else core.plain(v) for k, v in got.items()}
            row = rows.setdefault(item_id, {"id": item_id, "kind": kind, "name": r.get("name") or "", "text": "", "date": ""})
            if kind == "decision":
                text = (got.get("text") or "").strip()
                gone = SUPERSEDED_BY.search(text)
                row.update(state=DECIDED if r.get("work_item_status") == decided else CARRIED_OUT, text=text,
                           gist=next((l.strip() for l in text.splitlines() if l.strip()), ""),
                           date=(core.receipt_of(lg, item_id).get("decided_at") or "")[:10],
                           superseded_by=gone.group(1) if gone else None)
            else:
                said = ["%s：%s" % (label, got[what]) for what, label in (("conclusion", "结论"), ("where_next", core.WHERE_NEXT)) if got.get(what)]
                row.update(state=r.get("work_item_status") or "", gist="；".join(filter(None, [row.get("gist")] + said)))
    out = [r for r in rows.values() if not (task and r["kind"] == "task" and r["id"] != str(task))]
    if keyword:
        out = [r for r in out if keyword.lower() in ("%s\n%s\n%s" % (r["name"], r["text"], r.get("gist") or "")).lower()]
    return sorted(out, key=lambda r: -int(r["id"]))


def index_line(lg, row):
    if row["kind"] == "decision":
        gone = "（已被 #%s 取代）" % row["superseded_by"] if row.get("superseded_by") else ""
        return "#%s  %s  %s%s  %s  →  %s%s" % (row["id"], lg.spec.term("wi", "decision"), row["state"],
                                              "  " + row["date"] if row["date"] else "", row["name"], gone, cut(row["gist"], 60))
    return "#%s  %s  %s  %s  →  %s" % (row["id"], lg.spec.term("wi", "research_task"), row["state"], row["name"], row["gist"])


TAG = re.compile(r"(?<!\\)</?[A-Za-z][\w:-]*(?:\s[^<>]*)?/?>")      # \< is a literal < in a Markdown export
CODE = re.compile(r"((?<!\\)```.*?```|(?<!\\)`[^`\n]*`)", re.S)        # code says what it says, <ID> included
HEADING = re.compile(r"^[ \t]*#{1,6}[ \t]+")
SECTION_LIKE = re.compile(r"#{2,6}[ \t]")                              # what the package check takes for a heading
# What a Markdown export writes as XML because Markdown has no way to (lark-doc-md: @人, @文档, tables it cannot
# write, line breaks in a cell): its words are in attributes, so dropping the tag would drop them.
CITE = re.compile(r"<(cite|bookmark)\b([^>]*?)/?>(?:\s*</\1>)?")
XML_TABLE = re.compile(r"<table\b.*?</table>", re.S)
BREAK = re.compile(r"<br\s*/?>")


def _attr(attrs, name):
    m = re.search(r'\b%s="([^"]*)"' % name, attrs)
    return m.group(1) if m else None


def _readable(text):
    """XML in a Markdown export as the words a reader sees: @<name> for a person, the title of a cited document or
    bookmark, a table said to be in the original, a line break as a space."""
    def cite(m):
        attrs = m.group(2)
        name = _attr(attrs, "user-name") or _attr(attrs, "title") or _attr(attrs, "name")
        if _attr(attrs, "type") == "user":
            return "@" + name if name else "（@人，见原文）"
        return name or "（引用，见原文）"
    return CITE.sub(cite, BREAK.sub(" ", XML_TABLE.sub("（表格，见原文）", text)))


def card_line(label, text):
    """label：text for a card. Text that starts with a code block starts on the next line, and a block cut() left
    open is closed: one fence left alone would turn the rest of the draft into code once it is uploaded."""
    if text.lstrip().startswith("```"):
        text = "\n" + text
    if sum(1 for line in text.splitlines() if line.lstrip().startswith("```")) % 2:
        text += "\n```"
    return "%s：%s" % (label, text)


def card_text(markdown):
    """A section as Markdown, as text for a card: the tags gone outside code (their text kept; a person, a cited
    document or a table said in words, see _readable), its own heading dropped, the headings under it made plain lines, and in a code block a line the package check would take
    for a heading moved off the line start; so nothing in a card opens a section of the draft or another card."""
    parts = CODE.split(markdown or "")
    lines = "".join(p if i % 2 else TAG.sub("", _readable(p)) for i, p in enumerate(parts)).strip().splitlines()
    if lines and HEADING.match(lines[0]):
        lines = lines[1:]
    out, fenced = [], False
    for line in lines:
        if line.lstrip().startswith("```"):
            fenced = not fenced
        elif fenced:
            line = " " + line if SECTION_LIKE.match(line) else line
        else:
            line = HEADING.sub("", line)
        out.append(line)
    return "\n".join(out).strip()


def doc_sections(lg, url, names):
    """{name: card_text} of the level-2 sections of a document that it has."""
    heads = core.heading_ids(lg, url)
    out = {}
    for name in names:
        start = next((b for b, t in heads if t == name), None)
        if not start:
            continue
        data = lg.lark("docs", "+fetch", "--doc", url, "--doc-format", "markdown", "--scope", "section", "--start-block-id", start)
        out[name] = card_text(core.scoped_markdown(data)) if data is not None else ""
    return out


def decision_card(lg, item_id, it):
    decided, archived = lg.state("decision", "decided"), lg.state("decision", "archived")
    if it["state"] not in (decided, archived):
        raise core.LedgerError("#%s 现在是“%s”，还没定：卡片只出定下来的决策" % (item_id, it["state"]))
    rec = core.receipt_of(lg, item_id)
    url = lg.doc_url(item_id, it)
    try:
        parts = doc_sections(lg, url, ("认知层", orgspec.BACKGROUND))
    except core.LedgerError as e:                      # said in the card, not left out: without it the decision has no premise
        parts = {orgspec.BACKGROUND: "主文档读不到（%s），这条决定的前提看原文" % " ".join(str(e).split())[:120]}
    text = (lg.text_of(it, core.DECIDED_TEXT) or "").strip()
    how = "；".join(filter(None, [DECIDED if it["state"] == decided else CARRIED_OUT,
                                 "%s %s定" % ((rec.get("decided_at") or "")[:10], rec.get("decided_by") or "") if rec.get("decided_at") else ""]))
    lines = ["### #%s %s（%s）" % (item_id, it["name"], how), ""]
    if parts.get("认知层"):
        lines += [card_line("要定的事", cut(parts["认知层"], 200)), ""]
    if parts.get(orgspec.BACKGROUND):
        lines += [card_line("背景", cut(parts[orgspec.BACKGROUND], CUT)), ""]
    lines += [card_line("决定", cut(text, CUT) or "工作项上没有写决定内容，见原文"), ""]
    names = [o.get("name") for o in rec.get("options") or [] if o.get("name")]
    if names and rec.get("option"):
        rest = [n for n in names if n != rec["option"]]
        lines.append("选项：定的是“%s”%s。" % (rec["option"], "；没选的有%s" % "、".join("“%s”" % n for n in rest) if rest else ""))
    elif names:
        lines.append("选项：包里列了%s，没记下选的是哪个，看“决定”。" % "、".join("“%s”" % n for n in names))
    after = []
    gone = SUPERSEDED_BY.search(text)
    if gone:
        after.append("已被 #%s 取代，现在算数的是 #%s" % (gone.group(1), gone.group(1)))
    if rec.get("rolled_back_at"):
        after.append("%s 回滚到待决定过，上面是回滚以后重新定的" % rec["rolled_back_at"][:10])
    if after:
        lines.append("后来：%s。" % "；".join(after))
    lines.append("原文：%s" % url)
    return "\n".join(lines)


def task_card(lg, item_id, it):
    wid = "research_task"
    said = [(label, lg.text_of(it, ref)) for ref, label in (("conclusion", "结论"), (core.WHERE_NEXT, core.WHERE_NEXT))]
    said = ["%s：%s" % pair for pair in said if pair[1]]
    if not said:
        raise core.LedgerError("#%s 还没有结论：卡片只出有结论（正式实验）或有去向（探索）的研究任务" % item_id)
    lines = ["### #%s %s：%s（%s）" % (item_id, lg.spec.term("wi", wid), it["name"], "；".join(([it["flow"]] if it.get("flow") else []) + said)), ""]
    for name in TASK_FACTS:
        value = lg.text_of(it, name) if lg.key_of(wid, name) else None
        if value:
            lines.append(card_line(name, cut(value, 200)))
    links = [("主文档", lg.doc_url(item_id, it))] + [(n, lg.text_of(it, n)) for n in ("结论文档", "探索记录") if lg.key_of(wid, n)]
    report = dict(links).get("结论文档")
    try:
        summary = doc_sections(lg, report, ("结论",)).get("结论") if report else None
    except core.LedgerError:                           # the fields above stand on their own
        summary = None
    if summary:
        lines += ["", card_line("结论", cut(summary, CUT))]
    signed = (lg.text_of(it, "next_step_signoff") or "").strip().lstrip("#") if lg.key_of(wid, "next_step_signoff") else ""
    if signed.isdigit():
        choice = lg.item(signed)
        text = lg.text_of(choice, core.DECIDED_TEXT) if choice else None
        if text:
            lines += ["", card_line("下一步（决策 #%s）" % signed, cut(text, CUT))]
    lines += ["", "原文：%s" % "；".join("%s %s" % pair for pair in links if pair[1])]
    return "\n".join(lines)


def card(lg, item_id):
    it, wid = core.typed_item(lg, item_id)
    if wid == "decision":
        return decision_card(lg, item_id, it)
    if wid == "research_task":
        return task_card(lg, item_id, it)
    raise core.LedgerError("#%s 是%s：卡片只出决策和研究任务" % (item_id, lg.spec.term("wi", wid)))


def write_section(lg, path, body):
    """Put body in place of what the draft's section 已有的决定和结论 holds. The draft is one under .solo-lab/packages/drafts/."""
    drafts = os.path.realpath(os.path.join(lg.root, project_paths.HOME, "packages", "drafts"))
    real = os.path.realpath(path)
    if not real.startswith(drafts + os.sep):
        raise core.LedgerError("--into 只写 .solo-lab/packages/drafts/ 下面的草稿：%s" % path)
    with open(real, encoding="utf-8") as f:
        text = "\n" + f.read()
    m = re.search(r"(\n## %s[ \t]*\n)(.*?)(?=\n## |\Z)" % re.escape(orgspec.SETTLED), text, re.S)
    if not m:
        raise core.LedgerError("草稿 %s 里没有“## %s”一节：照决策包模板加上这一节的标题，再运行" % (path, orgspec.SETTLED))
    rest = text[m.end(2):]
    with open(real, "w", encoding="utf-8") as f:
        f.write((text[:m.end(1)] + body.strip() + "\n" + rest)[1:])


def settled(lg, task=None, sequence=None, keyword=None, cards=None, into=None, everything=False):
    task = core.item_id_of(task) if task else None
    ids = list(dict.fromkeys(core.item_id_of(i) for i in re.split(r"[,，、\s]+", cards or "") if i))
    if len(ids) > CARDS_MAX:
        raise core.LedgerError("一次最多出 %d 张卡片，这里写了 %d 张：只挑和这次要定的事直接有关的" % (CARDS_MAX, len(ids)))
    rows = settled_rows(lg, task, sequence, keyword)
    if lg.mode == "offline":
        return rows
    if len(rows) > SETTLED_MAX and not (task or sequence or keyword or everything):
        raise core.LedgerError("定下来的决定和有结论的研究任务有 %d 条，超过 %d 条：加 --task、--sequence 或 --keyword 缩小范围；"
                               "确实要全部列出，加 --all" % (len(rows), SETTLED_MAX))
    stray = [i for i in ids if i not in {r["id"] for r in rows}]
    if stray:
        raise core.LedgerError("--cards 里的 %s 不在这次的范围里：卡片只出清单里有的。先不带 --cards 看一遍清单，或者放宽范围" % (
            "、".join("#" + i for i in stray)))
    index = [index_line(lg, r) for r in rows]
    if not ids and not into:
        print("\n".join(index + ["共 %d 项。" % len(rows)]))
        return rows
    scope = "、".join(filter(None, ["研究任务 #%s" % task if task else "",
                                   "%s序列" % lg.spec.term("seq", core.sequence_id(lg, sequence)) if sequence else "",
                                   "名称或内容里有“%s”的" % keyword if keyword else ""])) or "整个项目"
    today = datetime.date.today().isoformat()
    if not rows:
        body = "无（范围：%s；%s 查，还没有定下来的决定和有结论的研究任务）" % (scope, today)
    else:
        body = "\n".join(["%s%s；定下来的决定和有结论的研究任务共 %d 条（%s 查）。清单只用来看有哪些，依据看卡片和原文。" % (
            orgspec.SETTLED_SCOPE, scope, len(rows), today), ""] + ["- " + line for line in index])
        for i in ids:
            body += "\n\n" + card(lg, i)
    if into:
        write_section(lg, into, body)
        print("已写进 %s 的“%s”一节：清单 %d 行，卡片 %d 张。写完跑一遍包检查。" % (into, orgspec.SETTLED, len(rows), len(ids)))
    else:
        print(body)
    return rows


def main(argv=None):
    ap, sub = core.parser("读智能体组织的台账")
    p = sub.add_parser("get"); p.add_argument("id"); p.add_argument("--raw", action="store_true")
    p = sub.add_parser("next"); p.add_argument("id")
    p = sub.add_parser("query"); p.add_argument("name"); p.add_argument("--sequence"); p.add_argument("--json", action="store_true")
    p = sub.add_parser("mql"); p.add_argument("name"); p.add_argument("--sequence")
    p = sub.add_parser("trace"); p.add_argument("id")
    p = sub.add_parser("status"); p.add_argument("id")
    p = sub.add_parser("took"); p.add_argument("kind", help="工作项类型的中文名：研究任务、同序列需求、跨序列需求、决策")
    p = sub.add_parser("settled")
    p.add_argument("--task", help="只看这条研究任务下的：它自己和所属研究任务是它的决策")
    p.add_argument("--sequence", help="只看这个序列的，写标识或中文名")
    p.add_argument("--keyword", help="只看名称或内容里有这个词的")
    p.add_argument("--all", action="store_true", help="不带范围时超过 60 条也全部列出")
    p.add_argument("--cards", help="要出卡片的工作项 ID，用逗号隔开，最多 5 个")
    p.add_argument("--into", help="把范围、清单和卡片写进这份草稿的“已有的决定和结论”一节")
    return core.run(ap, argv, run_command)


def run_command(lg, args):
    if args.cmd in ("get", "next", "status") and core.is_local(args.id):
        rec = core.local_task(lg, core.item_id_of(args.id))[1]     # a closed task (执行): no work item, a local receipt
        print(core.local_summary(rec))
        if args.cmd == "next":
            ref, by = rec["work_item_id"], rec.get("by") or "派活的会话"
            print({core.LOCAL_OPEN: "下一步：承接的会话交付，运行 docs.py upload <交付包草稿>（包头“关联工作项”写 #%s），再给 %s 发【交付 #%s】。" % (ref, by, ref),
                   core.LOCAL_DELIVERED: "下一步：%s 验收，运行 docs.py accept %s --result 通过|不通过 --note '<一句话>'。" % (by, ref),
                   core.LOCAL_ACCEPTED: "这件活已经验收，了结了。"}.get(rec.get("state") or core.LOCAL_OPEN, ""))
        elif args.cmd == "status":
            print("没建工作项的任务没有自己的状态包：看它上级工作项的，ledger.py status %s" % rec.get("source"))
    elif args.cmd == "get":
        if args.raw:
            print(json.dumps(lg.get(args.id, ["_all"]), ensure_ascii=False, indent=2))
        else:
            print(digest(lg, args.id) or "")
    elif args.cmd == "next":
        print(next_step(lg, args.id) or "")
    elif args.cmd == "query":
        query(lg, args.name, args.sequence, args.json)
    elif args.cmd == "mql":
        print("\n".join(core.mql_text(lg, args.name, args.sequence)))
    elif args.cmd == "trace":
        trace(lg, args.id)
    elif args.cmd == "status":
        status(lg, args.id)
    elif args.cmd == "settled":
        settled(lg, args.task, args.sequence, args.keyword, args.cards, args.into, args.all)
    elif args.cmd == "took":
        took(lg, args.kind)


if __name__ == "__main__":
    sys.exit(main())
