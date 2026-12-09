#!/usr/bin/env python3
"""Write package documents (Feishu Docs). The commands print what they would do first; nothing is
written without --apply. Every session may run this script. From 1.1.6 any claimed session creates a
document and the receipt keeps who did: a document takes effect when the scribe puts its link into a field,
and a signed field that changes link is still caught by the freeze. What takes effect at once is still held
against its owner (ledger_core.must_be): a decision that is waiting, a sheet that changes its sender, a
简版决策, a 状态包, a closed task and its verdict. Nothing here writes a work item: what a new version changes
on its work item is printed as the request to send to the scribe. The next step upload, revise and brief print
goes by the session that ran them (1.1.8): the entry hands to the router what the others send to the scribe.

    docs.py upload <draft>                  the document of a new work item, before the scribe registers it:
                                            created under its node, its link kept in an upload receipt
    docs.py relink <ID>                     once the item exists: its ID into the 关联工作项 line and the
                                            title of its main document
    docs.py upload <交付包 draft>            a delivery: hung under the main document of the request it answers;
                                            the scribe's `workitem.py reply` fills the request's 交付包 field
    docs.py attach <ID> <field> <file>      a step's output document for one of the item's link fields
    docs.py page <ID> <file> --note N       a process document (1.1.6): material that backs a deliverable and
                                            that the researcher reads, hung under the item's main document, or
                                            with --field under that field's document; replaced in place
    docs.py upload <执行关系的需求包>          a closed task (执行) has no work item (1.1.0): the package hangs
                                            under the main document of the item it belongs to (--source) and
                                            takes a number of its own, <source>-<n>; the +0's delivery hangs
                                            under the package
    docs.py accept <number> --result R      the verdict of the session that handed it out, a line at the end of the package
    docs.py revise <ID> <draft> --note N    the next version of a 需求包 or 决策包: the main document's
                                            opening up to 状态包 replaced in place, a line in 交接记录
    docs.py status-block <ID> --file F      replace the 状态包 section (block_replace)
    docs.py append <ID> --file F            append to 交接记录 (first line carries the session tag)
    docs.py pull <draft|link>               the document's text as Feishu has it now, into the local draft (1.1.11):
                                            Feishu is the source of truth; edit what was pulled, then upload again
    docs.py brief <draft>                   a 简版决策 (1.1.2): one decision the researcher is asked for, with its
                                            background, under the node 简版决策; no work item
    docs.py brief <draft|link> --words W    his answer, written back into the document (--promote 是|否)
    docs.py brief <draft|link> --package    the 决策包 a decided one is promoted with, as a draft
    docs.py ensure-node <key> | all         create knowledge-base nodes such as feedback or archive/alg
    docs.py lesson <action> ...             the 经验库 (1.1.9): candidates, the researcher's decisions on them, the
                                            sequences' lessons and their index; see lessons.py

Work items are written with workitem.py, the ledger is read with ledger.py; what the three share is in
ledger_core.py.
"""
import datetime
import html
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import orgspec  # noqa: E402
import project_paths  # noqa: E402
import space  # noqa: E402
import ledger_core as core  # noqa: E402
import lessons  # noqa: E402
import doc_blocks  # noqa: E402

RUN = "python3.12 -I .claude/solo-lab/bin/"
# 1.1.9: where an expectation is overturned, the +1 that sees it proposes a lesson
LESSON_HINT = "交付包的偏差里有被事实推翻的预期，用 %sdocs.py lesson new --apply 提一条经验候选。" % RUN


def is_entry(lg):
    """Is the session that runs the script the entry? The entry talks to the researcher and the router alone
    (1.1.0): what another session sends the scribe as a 登记请求, the entry hands to the router, which asks the
    scribe. What the script prints as the next step says so (1.1.8); `docs.py brief` tells its two readers apart
    by the same role."""
    return (lg.caller or {}).get("role") == lg.spec.rules["entry"]["role"]


def router_name(lg):
    return lg.spec.rules["naming"]["fixed_sessions"][lg.spec.rules["entry"]["router"]]


def asks_scribe(lg):
    """The words before what the scribe is to do, for the session that runs the script: any session asks the
    scribe itself, the entry hands the matter to the router, which asks (is_entry). For the lines that named the
    scribe to every session alike (1.1.8)."""
    return "把这件事交给路由 %s，由它请书记员" % router_name(lg) if is_entry(lg) else "请书记员"


def first_sheet_roles(draft):
    """The scribe uploads and relinks one document that is nobody's: the research-task sheet init writes
    (ledger_core.FIRST_TASK), which it registers while the pool opens, before any session has a say."""
    return (SCRIBE_ROLE,) if draft and os.path.normpath(draft) == os.path.normpath(core.FIRST_TASK) else ()


def upload(lg, path, source=None, doc=None, replace=False):
    """Create the document of a new work item, before the work item exists (1.1.0: a document is written by
    the session that answers for it; the scribe registers the item afterwards and puts the link into it).

    The draft is checked as register checks it; the session is the draft's sender, or the +1 of its sequence
    for a sheet whose sender is no session. The document goes under the node its type has (a package in the
    执行 relation: under the main document of the item it comes from, --source), titled without a work item ID,
    its 关联工作项 line still a placeholder: `docs.py relink` fills both once the item exists. The receipt
    .solo-lab/packages/sent/upload-<draft file>.json keeps the link and a digest of what was uploaded: the same command
    run again creates no second document; when the draft has changed since and is not registered yet, the
    document takes the draft's text and its title, block by block (1.1.11: unless somebody edited it on the web
    since, write_back; --replace overwrites it all the same), the link stays. When docs +create timed out or
    answered without a link, the next run stops until --doc says what to do: --doc <链接> takes over the
    document found on the web, --doc new creates another one. Returns the /wiki/ link."""
    spec = lg.spec
    kind = core.sheet_kind(path)
    d = core.Sheet(spec, path, kind) if kind else core.Draft(spec, path)
    if not kind and d.pid == "delivery":
        return upload_delivery(lg, d, path, doc)
    wid = kind or core.work_item_type(d)
    core.check_new(d, kind)
    if wid == "same_seq" and d.rel == "execute":
        return upload_local(lg, d, path, source, doc)
    names, owner_seq, owner = core.doc_owner(lg, None, d)
    rel = os.path.relpath(path, lg.root)
    # 1.1.6: any claimed session uploads; the scribe's register makes it a work item, whose sender is the draft's.
    # Two are still their sender's: a sheet no session sent (the researcher's, the advisor's: else any session
    # could hand in a feedback in his name), and a decision he made on the spot (渠道 研究员主动发起: once it is
    # registered the script prints the confirm that writes 决定内容 for him).
    on_the_spot = wid == "decision" and (d.header.get("渠道") or "").strip() == spec.term("channel", "researcher")
    if kind and not names or on_the_spot:
        core.must_be(lg, "上传这份文档", names=names, roles=first_sheet_roles(rel), seq=owner_seq, why="这份草稿的发出方是 %s，请它来上传" % owner)
    else:
        core.must_be(lg, "上传这份文档", any_claim=True)
    registered = core.find_receipt(lg, path) if lg.mode != "offline" else None
    if registered and registered.get("work_item_id"):
        raise core.LedgerError("这份草稿已经登记成 #%s（回执 %s），不要重复登记；改了内容的，用 docs.py revise %s <新草稿> --note '<改了什么>' 换主文档" % (
            registered["work_item_id"], registered["_file"], registered["work_item_id"]))
    core.link_line(d.text, "#0", "0")                 # a 关联工作项 line that is no placeholder stops here
    seq = core.new_item_sequence(lg, d, kind, wid)
    source = core.item_id_of(source or d.source) if (source or d.source) else None
    parent = core.parent_node(lg, wid, seq, d.rel, source)
    if kind == "research_task":
        for line in core.run_conditions_hints(d):
            print(line)
    title, body = core.new_document(spec, d, kind)
    digest = core.text_digest(title, body)
    rpath, rec = core.upload_receipt(lg, path) if lg.mode != "offline" else (None, {})

    def remember(**kw):
        rec.update({k: v for k, v in kw.items() if v is not None})
        if lg.mode == "apply":
            rec.update(draft=rel, updated_at=core.now(), by=(lg.caller or {}).get("name") or core.RESEARCHER)
            rec.setdefault("status", "created")
            os.makedirs(core.sent_dir(lg), exist_ok=True)
            core.save_json(rpath, rec)

    then = upload_next(lg, d, wid, rel, "和来源工作项 #%s" % source if source and not d.source else "")
    known = rec.get("doc") if not doc else None
    if known and rec.get("sha256") == digest:
        print("这份草稿已经上传过，没有再传：%s\n%s" % (known, then))
        return known
    if known:                                         # the draft changed after it was uploaded: the document follows it
        done = write_back(lg, known, body, rec, "这份文档", rel, replace)
        renamed = rec.get("title") != title
        if renamed:
            retitle(lg, known, title)
        remember(status="uploaded", sha256=digest, title=title, **remote_state(lg, known))
        if not done["writes"] and not renamed:
            print("%s 和飞书上现在的内容一样，没有写：%s\n%s" % (rel, known, then))
            return known
        print(("草稿在上传以后改过：文档已经换成现在的内容，链接不变：%s\n%s\n%s" if lg.mode == "apply"
               else "预览：草稿在上传以后改过，会把文档换成现在的内容，链接不变：%s\n%s\n%s") % (known, written(done), then))
        return known

    def create():
        return lg.create_doc(parent, title, body, created=lambda x: remember(docx=x, doc_unknown=False))

    try:
        url = core.main_document(lg, dict(rec), doc, "节点 %s " % parent, create, remember, (parent, title, rpath))
    except core.WriteMaybeDone as e:
        raise core.WriteMaybeDone("%s\n建文档没有拿到确定的结果：先在网页上节点 %s 下核对。建好了的，运行 docs.py upload %s --doc <文档链接> --apply；"
                                  "确认没建成的，运行 docs.py upload %s --doc new --apply" % (e, parent, rel, rel))
    remember(status="uploaded", sha256=digest, title=title, parent=parent, source=source, type=wid, **remote_state(lg, url))
    print(("上传：文档建在节点 %s 下：%s\n%s" if lg.mode == "apply" else "预览：会把文档建在节点 %s 下（%s）。\n%s") % (parent, url, then))
    return url


def upload_next(lg, d, wid, rel, source):
    """The step after the document of a new work item is uploaded, as the session that ran it has to take it
    (1.1.8). The entry hands the draft's path to the router and never asks the scribe. A 跨序列需求 goes to the
    router too, which looks for duplicates and conflicts before the scribe registers it; its sender then hands it
    to the +1 that takes it on, without the entry or the router in between. One the entry is to take on (接收方
    项目管理 +1) is not handed over by its sender: the entry hears from the router alone, so the router passes the
    request on, and the entry's answer back. Anything else is sent to the scribe."""
    spec = lg.spec
    relink = "%sdocs.py relink <工作项 ID> --apply" % RUN
    if is_entry(lg):
        return "接着把草稿路径 %s%s 交给路由 %s，由它请书记员登记，你不找书记员；路由回给你工作项 ID 以后运行 %s，把工作项 ID 写进文档。%s" % (
            rel, source, router_name(lg), relink, "这份需求登记以后由路由委托承接方，你不直接发委托。" if wid == "cross_request" else "")
    if wid == "cross_request":
        to_router = ("接着用【%s】把草稿路径 %s%s 发给路由 %s，不找书记员：它对照台账查重复和冲突，再请书记员登记。"
                     "路由回给你工作项 ID 以后运行 %s，把工作项 ID 写进文档" % (
                         spec.term("msg", "notice"), rel, source, router_name(lg), relink))
        if d.receiver_seq == "pmo":
            return to_router + "。这份需求的承接方是%s：登记以后由路由转给入口，你不直接发委托，入口的答复经路由转回。" % spec.term("seq", "pmo")
        return to_router + "，再直接给承接方 %s 发【%s #<工作项 ID>】。" % (
            (d.header.get("接收方") or "").strip() or "+1", spec.term("msg", "assign"))
    return "接着给书记员发【%s】，写上草稿 %s%s；登记回执到了以后运行 %s，把工作项 ID 写进文档。" % (
        spec.term("msg", "register_request"), rel, source, relink)


def delivery_next(lg, parent_id, it, rel):
    """The step after a delivery to a work item is uploaded (1.1.8: said here, when it is due): who has the scribe
    fill the request's 交付包 field, and whom the delivery is reported to once the receipt is in. A 同序列需求
    goes back to the session that handed it out. A 跨序列需求 goes straight to the +1 that sent it, past the
    entry and the router; one the entry sent goes to the router, the only session the entry hears from. Nothing
    is added for the session that handed the request out and uploads the delivery itself. The entry's own
    delivery goes to the router whole, and as a 【通知】: the dispatch rules have no 【交付】 from the entry to the
    router, and the inbox hook says so of one. it: the request as item() read it, None offline."""
    spec = lg.spec
    fixed = spec.rules["naming"]["fixed_sessions"]
    reply = "%sworkitem.py reply %s --apply" % (RUN, rel)
    if is_entry(lg):
        return "接着用【%s #%s】把草稿路径 %s 交给路由 %s，你不找书记员：它请书记员运行 %s 填“交付包”字段、确认“执行”这一步，再把交付转给委托方。" % (
            spec.term("msg", "notice"), parent_id, rel, router_name(lg), reply)
    then = "接着给书记员发【%s】：请它运行 %s 填“交付包”字段，再确认“执行”这一步。" % (spec.term("msg", "register_request"), reply)
    receipt, report = spec.term("msg", "register_receipt"), "【%s #%s】" % (spec.term("msg", "report"), parent_id)
    if it is None:
        return then + "拿到【%s】后给委托方发%s；跨序列需求直接发给发起方，不经入口和路由。" % (receipt, report)
    sender = (lg.text_of(it, "sender") or "").strip()
    sender = sender if core.SESSION_NAME.match(sender) else ""
    if sender and core.same_session((lg.caller or {}).get("name"), sender):
        return then
    if it.get("type") != "cross_request":
        return then + "拿到【%s】后给委托方%s发%s。" % (receipt, " %s " % sender if sender else "", report)
    if sender.lower() == fixed[spec.rules["entry"]["role"]].lower():      # however the name is typed, as route.py and workitem.py take it
        return then + "拿到【%s】后给路由 %s 发%s：这条需求是入口发起的，交付回给路由，不直接发给入口。" % (receipt, router_name(lg), report)
    return then + "拿到【%s】后直接给发起方%s发%s，不经入口和路由。" % (receipt, " %s " % sender if sender else "", report)


def upload_delivery(lg, d, path, doc=None):
    """Hang a 交付包 under the main document of the request it answers; the session that delivers runs it,
    and the scribe's `workitem.py reply` puts the link into the request's 交付包 field afterwards.

    The parent node is worked out before anything is written; the receipt .solo-lab/packages/sent/reply-<ID>-<file>.json
    lets a rerun reuse the document instead of creating a second one, and keeps the version handed in. A
    delivery changed after one that was not accepted is handed in again, from the same file or another: its
    version is the last one plus one, it becomes a new document (the earlier one stays where it is); the same
    version again, or a number that does not follow, stops with the number to write."""
    spec = lg.spec
    if not d.linked:
        raise core.LedgerError("包头的“关联工作项”要写它答复的工作项 ID，比如 #2003")
    if not d.author:
        raise core.LedgerError("发出方要带会话名，比如“算法 +0（Alg-p0-2101）”")
    core.must_be(lg, "上传这份交付包", any_claim=True)    # 1.1.6: it takes effect when the scribe fills the field, or the task's owner accepts
    parent_id = core.item_id_of(d.linked[0])
    rel = os.path.relpath(path, lg.root)
    local = core.local_task(lg, parent_id) if core.is_local(parent_id) and lg.mode != "offline" else None
    rpath = core.receipt_file(lg, ["reply-%s-%s" % (parent_id, core.safe_name(path))], path)
    rec = (core.load_json(rpath, {}) or {}) if lg.mode != "offline" else {}
    rec = rec if isinstance(rec, dict) else {}
    earlier = core.delivered(lg, parent_id) if lg.mode != "offline" else []
    again = bool(earlier or rec.get("earlier"))        # not the first delivery of this request
    it = None if core.is_local(parent_id) else lg.item(parent_id)     # read once: whom the delivery goes to, then where it hangs
    if core.is_local(parent_id):                       # no work item: nothing for the scribe to fill in
        then = "#%s 没有工作项，不用找书记员：接着给派活的会话 %s 发【%s #%s】，它验收后运行 docs.py accept %s。" % (
            parent_id, (local[1].get("by") if local else None) or "<派活的会话>", spec.term("msg", "report"), parent_id, parent_id)
    else:
        then = delivery_next(lg, parent_id, it, rel)
    if rec.get("status") == "uploaded" and rec.get("doc") and (rec.get("version") or 1) == d.version and not doc:
        print("这份%s（第 %d 版）已经上传过，没有再传：%s\n%s" % (spec.pkg(d.pid), d.version, rec["doc"], then))
        return rec["doc"]
    if local and rec.get("status") == "registered" and rec.get("doc") and (rec.get("version") or 1) == d.version and not doc:
        print("这份%s（第 %d 版）已经上传过，没有再传：%s\n%s" % (spec.pkg(d.pid), d.version, rec["doc"], then))
        return rec["doc"]
    if earlier and rec.get("status") not in ("created", "uploaded"):     # handed in again; an unfinished run of this one just goes on
        last, receipt = max(v or 1 for v, _ in earlier), earlier[-1][1]
        how = "验收不通过、改好后重新交的，包头“%s”写第 %d 版，再上传" % (orgspec.VERSION, last + 1)
        if rec.get("status") == "registered" and d.version == (rec.get("version") or 1):
            raise core.LedgerError("这份%s（第 %d 版）已经挂到 #%s 下了（回执 %s），不要重复上传；%s" % (
                spec.pkg(d.pid), d.version, parent_id, os.path.relpath(rpath, lg.root), how))
        follows = d.version == last + 1 if all(v for v, _ in earlier) else d.version > last   # an old receipt: its number is not known
        if not follows:
            raise core.LedgerError("#%s 已经收过第 %d 版%s（回执 %s），这一份写的是第 %d 版：%s" % (
                parent_id, last, spec.pkg(d.pid), receipt, d.version, how))
    if core.is_local(parent_id):                       # under the package it answers; its state is the receipt's
        task = local[1] if local else {}
        if task.get("state") == core.LOCAL_ACCEPTED:
            raise core.LedgerError("#%s 已经验收：验收以后不再重新交%s" % (parent_id, spec.pkg(d.pid)))
        node = lg.node_of(task.get("doc")) if task.get("doc") else "<#%s 的需求包的节点>" % parent_id
    else:
        if it is not None and not it.get("type"):
            raise core.LedgerError("认不出 #%s 的类型（type_key %s）；确认工作项 ID 没写错，或者先跑 space.py feishu --live --apply 重读类型" % (
                parent_id, it.get("type_key")))
        wid = (it and it.get("type")) or "same_seq"
        if wid not in lg.contract.types_with("fields", "delivery_link"):
            raise core.LedgerError("交付包答复的是同序列需求或跨序列需求，#%s 是%s" % (parent_id, spec.term("wi", wid)))
        if again and it is not None and it["state"] in core.closed_states(lg):
            raise core.LedgerError("#%s 已经是“%s”：工作项关闭以后不再重新交%s" % (parent_id, it["state"], spec.pkg(d.pid)))
        node = lg.node_of(lg.doc_url(parent_id, it))
    if not node:
        raise core.LedgerError("#%s 的主文档不是知识库文档，答复没处挂" % parent_id)
    title = spec.rules["naming"]["reply_doc"].replace("<答复包名>", spec.pkg(d.pid)) \
        .replace("<作者会话名>", d.author or "?").replace("<同一个任务名>", d.task)
    if rec.get("status") == "registered":             # this file handed in again: a new document, the earlier one stays
        rec = {"earlier": list(rec.get("earlier") or []) + [{"version": rec.get("version") or 1, "doc": rec.get("doc")}]}

    def remember(**kw):
        rec.update({k: v for k, v in kw.items() if v is not None})
        if lg.mode == "apply":
            rec.update(draft=rel, parent=parent_id, version=d.version, updated_at=core.now(), author=d.author,
                       by=(lg.caller or {}).get("name") or core.RESEARCHER)      # by: who uploaded it, not always its author
            rec.setdefault("status", "created")
            os.makedirs(core.sent_dir(lg), exist_ok=True)
            core.save_json(rpath, rec)

    def create():
        return lg.create_doc(node, title, d.body_without_title(), created=lambda x: remember(docx=x, doc_unknown=False))

    try:
        link = core.main_document(lg, dict(rec), doc, "#%s 的主文档下" % parent_id, create, remember, (node, title, rpath))
    except core.LedgerError as e:
        receipt = os.path.relpath(rpath, lg.root)
        if rec.get("doc_unknown") and not (rec.get("doc") or rec.get("docx")):
            raise core.LedgerError("%s\n建文档没有拿到确定的结果（回执 %s）：先在网页上核对 #%s 的主文档下有没有这份%s；建好了的，重跑时加 --doc <文档链接>；确认没建成的，加 --doc new" % (
                e, receipt, parent_id, spec.pkg(d.pid)))
        if rec.get("doc") or rec.get("docx"):
            raise core.LedgerError("%s\n文档已经建好，回执记在 %s；修好后重跑同一条命令，会接着用这份文档，不会再建一个" % (e, receipt))
        raise core.LedgerError("%s\n文档还没建，飞书里没有写入；修好后重跑同一条命令即可" % e)
    if local:                                          # the delivery is in: nothing else to write but the task's own state
        remember(status="registered")
        if lg.mode == "apply":
            path_, task = local
            task["deliveries"] = [x for x in task.get("deliveries") or [] if x.get("version") != d.version] + [
                {"version": d.version, "doc": link, "by": d.author, "at": core.now(), "draft": rel}]
            task.update(state=core.LOCAL_DELIVERED, updated_at=core.now())
            core.save_json(path_, task)
    else:
        remember(status="uploaded")
    where = "#%s 的需求包下面" % parent_id if core.is_local(parent_id) else "#%s 的主文档下" % parent_id
    print(("上传：%s%s挂在 %s：%s%s\n%s" if lg.mode == "apply" else "预览：会把%s%s挂在 %s（%s）%s。\n%s") % (
        spec.pkg(d.pid), "第 %d 版" % d.version if again else "", where, link, "，上一版的文档留在原处" if again else "", then))
    return link


def upload_local(lg, d, path, source=None, doc=None):
    """A 需求包 in the 执行 relation: a closed task a +1 hands to a +0, or a +0 that holds a 下发 request hands to
    another +0 of its sequence. From 1.1.0 it has no work item and the scribe is not asked: the session that hands the task out uploads the package
    under the main document of the work item it belongs to (--source, or the header's 来源工作项), and the
    task takes the number <source>-<n>. The number goes into the document's title and 关联工作项 line, into the
    draft, and into the receipt .solo-lab/packages/sent/<number>.json, which keeps the task's state from then on
    (执行中, 待验收 once a delivery is uploaded, 已验收). The messages about the task carry the number as they
    carry a work item's ID, and the +0's work name ends in it. Run again on the same draft, nothing is created."""
    spec = lg.spec
    if not core.SESSION_NAME.match(d.author or ""):
        raise core.LedgerError("发出方要带会话名，比如“算法 +1（Alg-p1）”")
    core.must_be(lg, "上传这份需求包", names=[d.author], why="这份需求包的发出方是 %s，请它来上传" % d.author)
    seq = core.new_item_sequence(lg, d, None, "same_seq")
    rel = os.path.relpath(path, lg.root)
    known = core.find_receipt(lg, path) if lg.mode != "offline" else None
    if known and known.get("status") == "registered":
        print("这份需求包已经上传过，编号 #%s，没有再传：%s" % (known.get("work_item_id"), known.get("doc")))
        return known.get("doc")
    source = core.item_id_of(source or d.source or (known or {}).get("source")) if (source or d.source or (known or {}).get("source")) else None
    if not source or core.is_local(source):
        raise core.LedgerError("执行关系的需求包要写它所属的下发需求包：--source <上级工作项 ID>，或者在包头的“关联工作项”一行后面写“；来源工作项 #<ID>”")
    if core.is_p0_of(lg, d.author, seq) and lg.mode != "offline":
        # a +0 hands out the closed parts of the 下发 request it holds, and of nothing else
        held, wid = core.typed_item(lg, source)
        holds = core.assignee_test(lg, wid, held) if held is not None else None
        if held is not None and not (wid == "same_seq" and holds and holds(d.author)):
            raise core.LedgerError("+0 只给自己手上的下发需求派封闭的子任务：--source 写那条下发需求的工作项 ID；#%s 不是交给 %s 的同序列需求。"
                                   "别的活要拆给别人做，写进交付包，由本序列 +1 委托" % (source, d.author))
    parent = core.parent_node(lg, "same_seq", seq, d.rel, source)
    ref = (known or {}).get("work_item_id") or (core.next_local_ref(lg, source) if lg.mode == "apply" else "%s-<序号>" % source)
    core.link_line(d.text, "#0", "0")                  # a 关联工作项 line that is no placeholder stops here
    title = "%s｜%s" % (ref, core.ITEM_IN_TITLE.sub("", core.naming(spec, d, None)[1]))
    body = core.with_status_sections(core.link_line(d.body_without_title(), "#%s（不建工作项，上级工作项 #%s）" % (ref, source), ref))
    kinds = {"type": "same_seq", "relation": "execute", "local": True, "queue": False, "urgent": False, "version": d.version,
             "title": d.task, "by": d.author, "receiver": d.receiver, "state": core.LOCAL_OPEN}
    core.save_receipt(lg, path, ref, "created", kinds, source=source)
    rec = dict(known or {})

    def remember(**kw):
        rec.update({k: v for k, v in kw.items() if v is not None})
        core.save_receipt(lg, path, ref, "created", **kw)

    def create():
        return lg.create_doc(parent, title, body, created=lambda x: remember(docx=x, doc_unknown=False))

    try:
        url = core.main_document(lg, rec, doc, "#%s 的主文档下" % source, create, remember,
                                 (parent, title, core.receipt_path(lg, path, ref) if lg.mode == "apply" else None))
    except core.WriteMaybeDone as e:
        raise core.WriteMaybeDone("%s\n建文档没有拿到确定的结果：先在网页上 #%s 的主文档下核对。建好了的，运行 docs.py upload %s --doc <文档链接> --apply；"
                                  "确认没建成的，运行 docs.py upload %s --doc new --apply" % (e, source, rel, rel))
    if lg.mode == "apply":
        drifted = core.write_back(path, d.text, ref)
        core.save_receipt(lg, path, ref, "registered", doc=url, draft_changed=True if drifted else None)
        if drifted:
            print("提醒：" + drifted)
    abbrev = spec.term("abbrev", d.sender_seq)
    print(("上传：执行关系的需求包不建工作项，编号 #%s，文档挂在 #%s 的主文档下：%s\n接着给 +0 发【%s #%s】，消息里单独写一行“会话名：%s-p0-%s”；"
           "它交付以后，验收用 %sdocs.py accept %s --result 通过|不通过 --note '<一句话>' --apply。" if lg.mode == "apply" else
           "预览：执行关系的需求包不建工作项，会取编号 #%s，文档挂在 #%s 的主文档下（%s）。\n上传以后给 +0 发【%s #%s】，会话名 %s-p0-%s；验收用 %sdocs.py accept %s。") % (
               ref, source, url, spec.term("msg", "assign"), ref, abbrev, ref, RUN, ref))
    return url


ACCEPT_WORDS = {"通过": True, "不通过": False}


def accept(lg, ref, result, note=None):
    """The verdict of the session that handed out a task without a work item: one line at the end of the
    package (交接记录), and the task's state in its receipt: 已验收, or back to 执行中 when the delivery was
    not accepted (the +0 hands in the next version). Nobody else is asked: there is no work item to move."""
    ref = core.item_id_of(ref)
    if not core.is_local(ref):
        raise core.LedgerError("#%s 是工作项：验收由发出方%s确认“验收”这一步（workitem.py confirm %s --by <会话名>）。docs.py accept 只管没建工作项的任务，编号像 2101-3" % (
            ref, asks_scribe(lg), ref))
    if result not in ACCEPT_WORDS:
        raise core.LedgerError("--result 写 通过 或 不通过")
    if not ACCEPT_WORDS[result] and not (note or "").strip():
        raise core.LedgerError("验收不通过要写哪里不行：--note '<哪一条没有证据、要补什么>'")
    path, task = core.local_task(lg, ref) if lg.mode != "offline" else (None, {})
    core.must_be(lg, "验收 #%s" % ref, names=[task.get("by")] if task.get("by") else [], why="这件活是 %s 派的，由它验收" % (task.get("by") or "派活的会话"))
    if lg.mode != "offline" and task.get("state") == core.LOCAL_ACCEPTED:
        print("#%s 已经验收过了，没有再写。" % ref)
        return
    if lg.mode != "offline" and not task.get("deliveries"):
        raise core.LedgerError("#%s 还没有交付包：承接的会话先运行 docs.py upload <交付包草稿> --apply" % ref)
    last = (task.get("deliveries") or [{}])[-1]
    line = "%s 验收（%s）：%s%s%s\n" % (lg.tag, datetime.date.today().isoformat(), result,
                                     "，交付包第 %s 版" % last.get("version") if last.get("version") else "", "。" + note.strip() if (note or "").strip() else "")
    lg.lark("docs", "+update", "--doc", task.get("doc") or "<#%s 的需求包链接>" % ref, "--command", "append", "--doc-format", "markdown",
            "--content", "-", write=True, stdin=line)
    if lg.mode == "apply":
        task["acceptances"] = list(task.get("acceptances") or []) + [
            {"result": result, "note": (note or "").strip() or None, "by": (lg.caller or {}).get("name") or core.RESEARCHER, "at": core.now(),
             "version": last.get("version")}]
        task.update(state=core.LOCAL_ACCEPTED if ACCEPT_WORDS[result] else core.LOCAL_OPEN, updated_at=core.now())
        core.save_json(path, task)
        print("验收：#%s %s，结论记在需求包末尾。%s" % (ref, result, "这件活了结了。" if ACCEPT_WORDS[result] else
                                           "告诉承接的会话改好以后交付包写下一版，再运行 docs.py upload。"))
        print(LESSON_HINT)
    else:
        print("预览：会在 #%s 的需求包末尾记一行验收结论（%s）。" % (ref, result))


def attach(lg, item_id, field, path):
    """Upload a local file as the document of one of an item's link fields, under the item's main document;
    return its link. Any claimed session runs it (1.1.6; until then the session that answers for the step in
    progress, which made a +1 upload for its +0 and stopped a document drafted ahead of its step): the receipt
    keeps who did, and the document counts once the scribe's --set <字段>=@<文件> finds it by the file and its
    content, or takes the link as it is.

    One receipt per file and content (.solo-lab/packages/sent/attach-<ID>-<field>-<file>-<hash>.json): a rerun with the same
    content uses the document it made, a changed file becomes a new document with a new link, so a field
    frozen by a signature cannot change unnoticed. The versions of one field hang as a tree once the scribe fills
    the field (workitem.tidy_field, 1.1.6), so the title says which version this is and whose: the count of the
    field's receipts so far, kept in the receipt with the time it was made."""
    item_id = core.item_id_of(item_id)
    it, wid = core.typed_item(lg, item_id)
    try:
        f = lg.field(wid, field)
    except (KeyError, orgspec.OrgSpecError) as e:
        raise core.LedgerError("%s（%s有哪些字段见 .solo-lab/feishu/space.md）" % (e, lg.spec.term("wi", wid)))
    key, label = f["field_key"], f.get("name") or field
    if f.get("field_type") != "link":
        raise core.LedgerError("“%s”不是链接字段，不用上传：%s --set %s=<值>" % (
            label, "把值交给路由 %s，由它请书记员写进" % router_name(lg) if is_entry(lg) else "值直接写进书记员的", label))
    full = core.find_file(lg, path[1:] if path.startswith("@") else path)
    if not full:
        raise core.LedgerError("找不到文件 %s（先按当前目录、再按项目目录找）" % path)
    core.must_be(lg, "给 #%s 上传“%s”" % (item_id, label), any_claim=True)
    text = core.read_text_file(lg, full)
    rel = os.path.relpath(full, lg.root)
    if not text.strip():
        raise core.LedgerError("文件 %s 是空的" % rel)
    rpath, rec = core.attach_receipt(lg, item_id, label, full, text) if lg.mode != "offline" else (None, {})
    receipt = os.path.relpath(rpath, lg.root) if rpath else ""
    then = "%s写进工作项：--set %s=@%s（文件没有再改，它就用这份文档），或者 --set %s=<上面的链接>。" % (asks_scribe(lg), label, rel, label)
    # a document found on the web after a write nobody answered: its link goes to the scribe, the entry's by the router
    found = ("把它的链接交给路由 %s，由它请书记员写 " % router_name(lg) if is_entry(lg) else "把它的链接直接交给书记员，") + "--set %s=<文档链接>" % label
    if f.get("slot") == "plan_link":
        # 1.1.0: the +0 hands its plan to the +1 that sent the request, which has the scribe confirm 定方案 with it and
        # then tells the +0 to go on. 1.1.8: said here. A field that holds a plan already was confirmed with it: this
        # file is that plan (nothing to hand in), or its next version, which the scribe puts into the field.
        notice, pair = "【%s #%s】" % (lg.spec.term("msg", "notice"), item_id), "%s=@%s" % (label, rel)
        held = core.plain(((it or {}).get("fields") or {}).get(key))
        if held and rec.get("doc") and core.same_doc(rec["doc"], held):
            then = "“%s”字段里已经是这份文档，不用再交。" % label
        elif held:
            then = "用%s把方案的新一版交给委托方，写上文件路径 %s；它同意以后请书记员把“%s”字段换成新的（改字段，写 %s）。" % (notice, rel, label, pair)
        else:
            then = "用%s把方案交给委托方，写上文件路径 %s；它确认以后请书记员确认“定方案”这一步（必填项写 %s），你收到【%s #%s】才动手。" % (
                notice, rel, pair, lg.spec.term("msg", "resume"), item_id)
    if rec.get("status") == "registered" and rec.get("doc"):
        print("%s 没有改过，沿用上次上传的文档：%s\n%s" % (rel, rec["doc"], then))
        return rec["doc"]
    if rec.get("doc_unknown") and not (rec.get("doc") or rec.get("docx")):
        raise core.LedgerError("上次上传 %s 没有拿到确定的结果（回执 %s）。先在网页上看 #%s 的主文档下有没有这份文档：有的话%s；"
                               "确认没有，删掉这份回执再重跑" % (rel, receipt, item_id, found))
    node = lg.node_of(lg.doc_url(item_id, it))
    if not node:
        raise core.LedgerError("#%s 的主文档不是知识库文档，“%s”没处挂" % (item_id, label))
    lines = text.splitlines()
    head = next((i for i, l in enumerate(lines) if l.startswith("# ")), None)
    me = (lg.caller or {}).get("name") or core.RESEARCHER
    version = rec.get("version") or len(core.field_documents(lg, item_id, label)) + 1
    name = re.sub(r"^%s\s*[：:]\s*" % re.escape(label), "", core.title_of(text)).strip()     # “方案：…” under 方案 says it once
    if not name or name == label:
        name = (it or {}).get("name") or "#%s" % item_id
    title = lg.spec.rules["naming"]["field_doc"].replace("<字段>", label).replace("<作者会话名>", me).replace("<N>", str(version)).replace("<标题>", name)
    body = "\n".join(l for i, l in enumerate(lines) if i != head).strip() + "\n"

    def remember(**kw):
        rec.update({k: v for k, v in kw.items() if v is not None})
        if lg.mode == "apply":
            rec.update(draft=rel, parent=str(item_id), field=label, updated_at=core.now(), by=me, version=version)
            rec.setdefault("created_at", core.now())
            rec.setdefault("status", "created")
            os.makedirs(core.sent_dir(lg), exist_ok=True)
            core.save_json(rpath, rec)

    def create():
        return lg.create_doc(node, title, body, created=lambda x: remember(docx=x, doc_unknown=False))

    try:
        link = core.main_document(lg, dict(rec), None, "#%s 的主文档下" % item_id, create, remember)
    except core.WriteMaybeDone as e:
        raise core.LedgerError("%s\n上传 %s 没有拿到确定的结果（回执 %s）。先在网页上看 #%s 的主文档下有没有这份文档：有的话%s；"
                               "确认没有，删掉这份回执再重跑" % (e, rel, receipt, item_id, found))
    remember(status="registered")
    print(("已上传“%s”：%s\n%s" if lg.mode == "apply" else "预览：会上传“%s”（%s）。\n%s") % (title, link, then))
    return link


# ------------------------------------------------------------- 过程文档 (1.1.6)
# Material that backs a deliverable and that the researcher reads or comments on: a baseline write-up, an
# explanation in plain words, notes of a survey. It goes into no field, so it is neither a package nor a step's
# document: it hangs under the document it backs and is replaced in place, its link staying what the 决策包 or
# 简版决策 that cites it wrote down. What he is asked to decide is a 简版决策 or a 决策包, what he is asked to do
# a 研究员待办; a rule for the plugin is no document at all.
PAGE_HINT = "过程文档只放支撑材料：要研究员定的写简版决策或决策包，要他做的记研究员待办，把这个链接写进去。"
PAGE_SIGNED = "这条研究任务的假设已经签过字：交接记录里这一版标了“签字后”。要改依据里的结论，照旧写决策包。"
PAGE_REVISED = "要改依据里的结论，照旧写决策包。"


def sealed(lg, wid, it):
    """Has the item's hypothesis been signed? The contract's sealed_by field then names the signing decision;
    a roll-back past that step empties it."""
    slot = (lg.contract.flow.get("freeze") or {}).get("sealed_by")
    return bool(slot and it and slot in lg.contract.slots(wid, "fields") and (lg.text_of(it, slot) or "").strip())


def page(lg, item_id, path, note, field=None, doc=None, replace=False):
    """Hang a local file under a work item as a process document, or put its next version in place; return its
    link. Any claimed session runs it, and the researcher's own.

    Without --field it hangs under the item's main document. With --field it hangs under that field's document
    when the field holds one this item's `docs.py attach` made, under the main document otherwise (the field is
    empty, or holds a delivery or a link written by hand). The item's state is not asked: material is hung
    under what it backs, decided and archived items included. A task without a work item takes none.

    The receipt .solo-lab/packages/sent/page-<ID>-<file>.json is the document's: where it hangs, its link and title, who
    uploaded it first, every version with its author, day and note, a digest of the file and one of what the
    document read on the web after the upload. The same file again uploads nothing; a changed file goes into the
    document under the same link block by block, unless somebody edited the text on the web since (1.1.11,
    write_back: pull it first; --replace overwrites it all the same). Every version adds a line to the item's
    交接记录, marked 签字后 once the item's hypothesis is
    signed: the freeze cannot see a process document change."""
    spec = lg.spec
    note = (note or "").strip()
    if not note:
        raise core.LedgerError("过程文档每一版都要写这一版写了什么：--note '<写了什么>'，它会记进交接记录")
    item_id = core.item_id_of(item_id)
    if core.is_local(item_id):
        raise core.LedgerError("#%s 是没建工作项的任务，过程文档不挂在它下面：把材料写进交付包，或者挂到上级工作项 #%s 下" % (
            item_id, str(item_id).rsplit("-", 1)[0]))
    full = core.find_file(lg, path[1:] if path.startswith("@") else path)
    if not full:
        raise core.LedgerError("找不到文件 %s（先按当前目录、再按项目目录找）" % path)
    text = core.read_text_file(lg, full)
    rel = os.path.relpath(full, lg.root)
    if not text.strip():
        raise core.LedgerError("文件 %s 是空的" % rel)
    heading = core.title_of(text)
    if "包类型" in core.header_of(text):
        raise core.LedgerError("%s 是任务包（包头有“包类型”），不当过程文档传：用 %sdocs.py upload %s" % (rel, RUN, rel))
    if BRIEF_TITLE.match(heading):
        raise core.LedgerError("%s 是简版决策，不当过程文档传：用 %sdocs.py brief %s" % (rel, RUN, rel))
    core.must_be(lg, "给 #%s 挂过程文档" % item_id, any_claim=True)
    it, wid = core.typed_item(lg, item_id)
    f = label = None
    if field:
        try:
            f = lg.field(wid, field)
        except (KeyError, orgspec.OrgSpecError) as e:
            raise core.LedgerError("%s（%s有哪些字段见 .solo-lab/feishu/space.md）" % (e, spec.term("wi", wid)))
        label = f.get("name") or field
        if f.get("field_type") != "link":
            raise core.LedgerError("“%s”不是链接字段：--field 写这份材料说明的那个文档字段，不带 --field 就挂在主文档下" % label)
    rpath = core.receipt_file(lg, ["page-%s-%s" % (item_id, core.safe_name(full))], full)
    rec = core.load_json(rpath, {}) if os.path.exists(rpath) else {}
    rec = rec if isinstance(rec, dict) else {}
    receipt = os.path.relpath(rpath, lg.root)
    if rec and (rec.get("field") or None) != label:
        raise core.LedgerError("%s 上次挂在%s（回执 %s），这次写的是%s：一份文件只挂一个位置；要换位置，另存一份文件再传" % (
            rel, "“%s”字段下" % rec["field"] if rec.get("field") else "主文档下", receipt, "“%s”字段下" % label if label else "主文档下"))
    main = lg.doc_url(item_id, it)
    parent, under = lg.node_of(main), " #%s 的主文档下" % item_id
    if not parent:
        raise core.LedgerError("#%s 的主文档不是知识库文档，过程文档没处挂" % item_id)
    if f:                                              # under the field's document, when the field holds one attach made here
        current = core.plain(((it or {}).get("fields") or {}).get(f["field_key"]))
        if current and any(core.same_doc(r["doc"], current) for r in core.field_documents(lg, item_id, label)):
            parent, under = lg.node_of(current), " #%s “%s”字段的文档下" % (item_id, label)
    me = (lg.caller or {}).get("name") or core.RESEARCHER
    first_by = rec.get("first_by") or me
    title = spec.rules["naming"]["process_doc"].replace("<首次上传的会话名>", first_by).replace(
        "<标题>", heading or os.path.splitext(os.path.basename(full))[0])
    suffixed = bool(rec.get("suffixed")) or any(r.get("title") == title and r.get("draft") != rel for r in core.page_receipts(lg, item_id))
    if suffixed:                                       # two files of one item under one heading: told apart by the file
        title = "%s（%s）" % (title, os.path.basename(full))
    lines = text.splitlines()
    head = next((i for i, l in enumerate(lines) if l.startswith("# ")), None)
    body = "\n".join(l for i, l in enumerate(lines) if i != head).strip() + "\n"
    digest = core.text_digest(title, body)
    version, today, signed = int(rec.get("version") or 0), datetime.date.today().isoformat(), sealed(lg, wid, it)

    def remember(**kw):
        rec.update({k: v for k, v in kw.items() if v is not None})
        if lg.mode == "apply":
            rec.update(draft=rel, parent=str(item_id), field=label, first_by=first_by, type="page", updated_at=core.now(), by=me)
            rec.setdefault("status", "created")
            os.makedirs(core.sent_dir(lg), exist_ok=True)
            core.save_json(rpath, rec)

    def this_version(n):
        return [v for v in rec.get("versions") or [] if v.get("version") != n] + [
            {"version": n, "by": me, "date": today, "note": note, "after_signing": True if signed else None}]

    known = rec.get("doc") if not doc else None
    again = bool(known and rec.get("status") == "uploaded")
    if again and rec.get("sha256") == digest:           # nothing to upload; the line in 交接记录 may still be owed
        url, wrote = known, None
        if rec.get("logged") == version:
            print("%s 没有改过，没有再传：%s" % (rel, known))
            return known
    elif again:
        done = write_back(lg, known, body, rec, "这份过程文档", rel, replace)
        if rec.get("title") != title:
            retitle(lg, known, title)
        elif not done["writes"]:                           # what Feishu has already (after a pull, say): no new version
            remember(sha256=digest, **remote_state(lg, known))
            print("%s 和飞书上现在的内容一样，没有写，也不算新的一版：%s" % (rel, known))
            return known
        url, version, wrote = known, version + 1, "revised"
        remember(sha256=digest, title=title, version=version, versions=this_version(version), suffixed=suffixed or None,
                 **remote_state(lg, known))
    else:
        def create():
            return lg.create_doc(parent, title, body, created=lambda x: remember(docx=x, doc_unknown=False))

        try:
            url = core.main_document(lg, dict(rec), doc, under, create, remember, (parent, title, rpath))
        except core.WriteMaybeDone as e:
            raise core.WriteMaybeDone("%s\n建文档没有拿到确定的结果：先在网页上%s核对。建好了的，重跑时加 --doc <文档链接>；确认没建成的，加 --doc new" % (e, under))
        if doc and doc.strip().lower() != "new":       # taken over: it holds what the run that made it uploaded, not always this text
            lg.lark("docs", "+update", "--doc", url, "--command", "overwrite", "--doc-format", "markdown", "--content", "-",
                    write=True, stdin=body)
        version, wrote = 1, "created"
        remember(status="uploaded", sha256=digest, title=title, version=1, versions=this_version(1), under=parent, suffixed=suffixed or None,
                 **remote_state(lg, url))
    heads = core.heading_ids(lg, main) if lg.mode != "offline" else []
    logs = any(t == "交接记录" for _, t in heads)
    line = "%s 过程文档第 %d 版（%s%s）：[%s](%s)%s。%s\n" % (
        lg.tag, version, today, "，签字后" if signed else "", title, url, "（“%s”下）" % label if label else "", note)
    if logs and not revision_logged(lg, main, heads, version, what="过程文档", link=url):
        lg.lark("docs", "+update", "--doc", main, "--command", "append", "--doc-format", "markdown", "--content", "-", write=True, stdin=line)
    remember(logged=version)
    log = "交接记录追加了一行" if logs else "这条工作项的主文档没有交接记录，没有记"
    if lg.mode != "apply":
        print("预览：会把过程文档“%s”%s（%s），%s。%s" % (
            title, "换成第 %d 版，链接不变" % version if wrote == "revised" else "挂在%s" % under, url, log.replace("追加了", "追加"),
            "\n" + written(done) if wrote == "revised" else ""))
        return url
    if wrote == "revised":
        print("修订：过程文档“%s”换成第 %d 版，链接不变：%s\n%s\n%s。%s" % (title, version, url, written(done), log, PAGE_SIGNED if signed else PAGE_REVISED))
    elif wrote == "created":
        print("上传：过程文档“%s”挂在%s：%s\n%s。\n%s%s" % (title, under, url, log, PAGE_HINT, "\n" + PAGE_SIGNED if signed else ""))
    else:
        print("这一版的文档上次已经传好：%s\n%s。" % (url, log))
    return url



# ------------------------------------------------------------- 简版决策 (1.1.2)
# What the researcher is asked to decide or confirm reaches him with its background. What has to be on the
# ledger from the start (a signature, an irreversible step, a change of scope or of the rules, something he
# does by hand) is a 决策包. The rest is a 简版决策: one decision, one document under the knowledge-base node
# of that name, written from a template and checked against it, no work item. His answer is written back into
# the document; when the decision is one others will have to follow or look up later, it is promoted: the script
# writes a 决策包 from it, which is registered as a decision already made (渠道：研究员主动发起). The Feishu
# project keeps what is worth indexing, the knowledge base keeps the rest with its answer.
BRIEF_NODE = "brief"
BRIEF_TEMPLATE = ".claude/solo-lab/templates/brief.md"
BRIEF_PROMOTE, BRIEF_OPTIONS, BRIEF_DECIDED = "要不要升级成决策项", "选项和后果", "研究员的决定"
BRIEF_SECTIONS = ("这是什么事", "为什么现在要定", BRIEF_OPTIONS, "建议", "定了以后谁做", BRIEF_PROMOTE, "出处")
BRIEF_SAYS = re.compile(r"(建议不升级|建议升级)")
BRIEF_TITLE = re.compile(r"^简版决策\s*[：:]\s*")
BRIEF_HEADER = ("所属研究任务", "来源工作项")
YES_NO = {"是": True, "否": False}
DECIDED_MARK = "已定｜"


BRIEF_OPTION = re.compile(r"[-*] (\S.*)$")


def brief_cell(text):
    """Text as a cell of a markdown table holds it: one line, no | to split it."""
    return " ".join(text.split()).replace("|", "｜")


def brief_options(section):
    """([(name, consequence)], [other lines]) of a 简版决策's 选项和后果: one option a line, `- <选项>：<后果>`, at
    the start of the line, both as a cell of the options table has them; the name is what comes before the
    first ：, or the first : when there is no ：. The same reading checks the draft and writes the options
    table of the 决策包 it is promoted with."""
    options, other = [], []
    for line in (section or "").splitlines():
        m = BRIEF_OPTION.match(line)
        if m:
            name, colon, rest = m.group(1).partition("：")
            if not colon:
                name, colon, rest = m.group(1).partition(":")
            options.append((brief_cell(name), brief_cell(rest)))
        elif line.strip():
            other.append(line.strip())
    return options, other


def brief_parts(text, rel):
    """What a 简版决策 draft says, held against its template: {heading, body, sections, promote}. The title and
    the seven sections, nothing else; at least two options, one a line; the last but one section says whether
    its author would promote it. Everything that is wrong is reported at once."""
    lines = text.splitlines()
    head = next((i for i, l in enumerate(lines) if l.startswith("# ")), None)
    heading = BRIEF_TITLE.sub("", core.title_of(text).strip())
    problems = []
    if not heading or orgspec.placeholder(heading):
        problems.append("第一行写标题：`# 简版决策：<要研究员定什么，一个问句>`")
    sections = {}
    for name in BRIEF_SECTIONS:
        sec = orgspec.section_of(text, name)
        if sec is None:
            problems.append("缺栏目“%s”" % name)
        elif orgspec.empty_text(sec):
            problems.append("栏目“%s”没写内容" % name)
        sections[name] = sec or ""
    extra = [h for h in orgspec.headings(text) if h not in BRIEF_SECTIONS]
    if extra:
        problems.append("模板里没有栏目“%s”：一份简版决策只讲一件事，不临时加栏目" % "”“".join(extra))
    options, other = brief_options(sections[BRIEF_OPTIONS])
    if sections[BRIEF_OPTIONS] and not orgspec.empty_text(sections[BRIEF_OPTIONS]) and len(options) < 2:
        problems.append("“%s”至少写两个选项，一行一个，以“- ”开头；其中一个可以是“不做”" % BRIEF_OPTIONS)
    if [n for n, c in options if not n or not c or n == orgspec.NOTHING]:
        problems.append("“%s”每行写成“- <选项>：<后果>”：升级成决策包时，“：”前面的字是选项表里的选项名，不写“%s”" % (BRIEF_OPTIONS, orgspec.NOTHING))
    if other:
        problems.append("“%s”只写选项，一行一个：“%s”这样的引言、续行和子条目，并进那个选项的后果，或者写进“建议”" % (BRIEF_OPTIONS, other[0]))
    names = [n for n, _ in options]
    if len(set(names)) < len(names):
        problems.append("“%s”里有两个选项同名：一个选项写一行，名字不重复" % BRIEF_OPTIONS)
    header = core.header_of(text)
    for key in BRIEF_HEADER:                           # optional lines; what they say goes into the 决策包 it may become
        value = header.get(key)
        if value is not None and not (orgspec.SAYS_NOTHING.match(value) or re.match(r"#?\d{3,}", value)):
            problems.append("“%s”写工作项 ID（比如 #2101），没有写“无”" % key)
    said = BRIEF_SAYS.match(sections[BRIEF_PROMOTE])
    if sections[BRIEF_PROMOTE] and not orgspec.empty_text(sections[BRIEF_PROMOTE]) and not said:
        problems.append("“%s”以“建议升级”或“建议不升级”开头，后面写理由" % BRIEF_PROMOTE)
    if problems:
        raise core.LedgerError("简版决策 %s 和模板对不上（模板在 %s）：\n- %s" % (rel, BRIEF_TEMPLATE, "\n- ".join(problems)))
    body = "\n".join(l for i, l in enumerate(lines) if i != head).strip() + "\n"
    return {"heading": heading, "body": body, "sections": sections, "promote": said.group(1) == "建议升级"}


def brief_of(lg, ref):
    """(receipt path, receipt, draft path) of the 简版决策 a draft path or a document link names. The receipt is
    {} when the draft was not uploaded; a link nobody uploaded stops here."""
    full = core.find_file(lg, ref) if not re.match(r"https?://", ref or "") else None
    if full:
        rpath, rec = core.upload_receipt(lg, full, "brief") if lg.mode != "offline" else (None, {})
        return rpath, rec, full
    for rec in core.brief_receipts(lg):
        if rec.get("doc") and rec["doc"].split("?")[0].rstrip("/") == (ref or "").split("?")[0].rstrip("/"):
            return os.path.join(lg.root, rec["_file"]), rec, os.path.join(lg.root, rec.get("draft") or "")
    raise core.LedgerError("找不到 %s：写简版决策的草稿路径（先按当前目录、再按项目目录找），或者它上传以后的文档链接" % ref)


def brief(lg, ref, doc=None, words=None, promote=None, package=False, replace=False):
    """`docs.py brief <草稿>` uploads a 简版决策; with --words it writes the researcher's answer back into the
    document; with --package it writes the 决策包 a decided one is promoted with."""
    if package:
        return brief_package(lg, ref)
    if words is not None:
        return brief_decide(lg, ref, words, promote)
    if promote is not None:
        raise core.LedgerError("--promote 和 --words 一起用：记研究员的回答时写要不要升级")
    return brief_upload(lg, ref, doc, replace)


def brief_upload(lg, path, doc=None, replace=False):
    """Upload a 简版决策 under the knowledge-base node of that name; return its /wiki/ link. No work item, no
    place in the decision queue, nothing for the scribe.

    A +1 or the entry runs it, or the researcher's own session; a +0 writes what it needs decided into its
    delivery. The receipt .solo-lab/packages/sent/brief-<file>.json keeps the link, the day and a digest: the same command
    run again creates no second document, a changed file replaces the document's text under the same link,
    and only the session that uploaded it may do that, block by block (1.1.11, write_back). The receipt also keeps
    what the document read on the web after the upload (1.1.6): text somebody edited there since is not replaced
    without --replace; the session pulls it first. Once the
    researcher has decided it is not changed."""
    rpath, rec, full = brief_of(lg, path)
    rel = os.path.relpath(full, lg.root)
    parts = brief_parts(core.read_text_file(lg, full), rel)
    me = lg.caller or {}
    if rec.get("by") and rec["by"] != core.RESEARCHER:
        core.must_be(lg, "改这份简版决策", names=[rec["by"]], why="它是 %s 传的，请它来改" % rec["by"])
    else:
        core.must_be(lg, "上传简版决策", seq=me.get("sequence"), why="简版决策由各序列的 +1 和入口写；+0 要研究员定的事写进交付包，由本序列 +1 去提")
    if rec.get("status") == "decided":
        raise core.LedgerError("这份简版决策研究员 %s 已经定了，不再改：%s\n他改了主意，或者事情变了，写一份新的。" % (
            (rec.get("decided_at") or "")[:10], rec.get("doc")))
    name = lg.spec.term("node", BRIEF_NODE)
    parent = (lg.nodes.get(BRIEF_NODE) or {}).get("node_token")
    if not parent:
        raise core.LedgerError("ids.json 里没有知识库节点“%s”：%s运行 %sdocs.py ensure-node %s --apply" % (name, asks_scribe(lg), RUN, BRIEF_NODE))
    author = rec.get("by") or me.get("name") or core.RESEARCHER
    day = rec.get("day") or core.now()[:10]
    title = "%s｜简版决策（%s）：%s" % (day, author, parts["heading"])
    body = parts["body"]
    digest = core.text_digest(title, body)

    def remember(**kw):
        rec.update({k: v for k, v in kw.items() if v is not None})
        if lg.mode == "apply":
            rec.update(draft=rel, updated_at=core.now(), by=author, day=day, heading=parts["heading"], suggested=parts["promote"])
            rec.setdefault("status", "created")
            os.makedirs(core.sent_dir(lg), exist_ok=True)
            core.save_json(rpath, rec)

    notice = lg.spec.term("msg", "notice")
    advice = "作者%s" % ("建议升级成决策项" if parts["promote"] else "建议不升级")
    if me.get("role") == lg.spec.rules["entry"]["role"] or not me:
        then = "把链接给研究员：对话里只写一行，背景都在文档里；%s。他定了以后运行 %sdocs.py brief %s --words '<他的原话>' --apply 写回文档。" % (advice, RUN, rel)
    else:
        then = "接着给路由 %s 发【%s】：要研究员确认 <一句话> <上面的链接>，%s。它转给入口；简版决策不登记，不进决策队列。" % (
            lg.spec.rules["naming"]["fixed_sessions"]["pmo-router"], notice, advice)
    known = rec.get("doc") if not doc else None
    if known and rec.get("sha256") == digest:
        print("这份简版决策已经上传过，没有再传：%s\n%s" % (known, then))
        return known
    if known:
        done = write_back(lg, known, body, rec, "这份简版决策", rel, replace)
        renamed = rec.get("title") != title
        if renamed:
            retitle(lg, known, title)
        remember(status="uploaded", sha256=digest, title=title, **remote_state(lg, known))
        core.tasks_after(lg)                             # 1.1.12: its Feishu task, renamed with it
        if not done["writes"] and not renamed:
            print("%s 和飞书上现在的内容一样，没有写：%s\n%s" % (rel, known, then))
            return known
        print(("草稿在上传以后改过：文档已经换成现在的内容，链接不变：%s\n%s\n%s" if lg.mode == "apply"
               else "预览：草稿在上传以后改过，会把文档换成现在的内容，链接不变：%s\n%s\n%s") % (known, written(done), then))
        return known

    def create():
        return lg.create_doc(parent, title, body, created=lambda x: remember(docx=x, doc_unknown=False))

    try:
        url = core.main_document(lg, dict(rec), doc, "“%s”节点" % name, create, remember, (parent, title, rpath))
    except core.WriteMaybeDone as e:
        raise core.WriteMaybeDone("%s\n建文档没有拿到确定的结果：先在网页上“%s”节点下核对。建好了的，运行 docs.py brief %s --doc <文档链接> --apply；"
                                  "确认没建成的，运行 docs.py brief %s --doc new --apply" % (e, name, rel, rel))
    remember(status="uploaded", sha256=digest, title=title, parent=parent, type=BRIEF_NODE,
             **remote_state(lg, url))
    core.tasks_after(lg)                                 # 1.1.12: a Feishu task for the researcher, in the project's tasklist
    print(("上传：简版决策建在“%s”节点下：%s\n%s" if lg.mode == "apply" else "预览：会把简版决策建在“%s”节点下（%s）。\n%s") % (name, url, then))
    return url


def brief_decide(lg, ref, words, promote=None):
    """Write the researcher's answer back into a 简版决策: his words as he said them, the day, who wrote them
    down, and whether the decision is promoted to a work item (--promote 是|否; left out, as its author
    advised). The document's title says 已定 from then on and the document is not changed again. The entry
    runs it, having heard him, or the session that wrote the 简版决策."""
    rpath, rec, full = brief_of(lg, ref)
    rel = rec.get("draft") or os.path.relpath(full, lg.root)
    url = rec.get("doc")
    if not url:
        raise core.LedgerError("%s 还没上传：先运行 %sdocs.py brief %s --apply" % (rel, RUN, rel))
    core.must_be(lg, "记研究员对这份简版决策的回答", names=[rec["by"]] if rec.get("by") and rec["by"] != core.RESEARCHER else [],
                 roles=(lg.spec.rules["entry"]["role"],), why="由入口，或者写它的 %s 来记" % (rec.get("by") or "会话"))
    said = [l.rstrip() for l in (words or "").strip().splitlines()]
    if not any(said):
        raise core.LedgerError("--words 写研究员的原话，照抄，不改写")
    if promote is not None and promote not in YES_NO:
        raise core.LedgerError("--promote 写“是”或“否”：研究员说了要不要升级成决策项就照他说的写，没说就不写这个参数，照作者的建议办")
    if rec.get("status") == "decided":
        raise core.LedgerError("这份简版决策 %s 已经记过研究员的决定（%s）：%s\n不再改。他改了主意，写一份新的；只是要升级成决策项，运行 %sdocs.py brief %s --package --apply" % (
            (rec.get("decided_at") or "")[:10], rec.get("gist") or "", url, RUN, rel))
    exported = lg.lark("docs", "+fetch", "--doc", url, "--doc-format", "markdown")
    there = exported is not None and re.search(r"^## %s\s*$" % BRIEF_DECIDED, core.doc_content(exported), re.M)
    if not there and edited_since(lg, url, rec) is not False:
        raise core.LedgerError("这份简版决策%s，决定要照网页上的写：先拉回本地，%sdocs.py pull %s --apply，再记研究员的决定（不用重传）。" % (
            "在上次写入以后有人在网页上改过" if rec.get("remote_md_sha256") or rec.get("remote_sha256") else "的回执里没记下飞书上的样子，看不出网页上有没有人改过",
            RUN, rel))
    up = YES_NO[promote] if promote is not None else bool(rec.get("suggested"))
    why = "研究员说的" if promote is not None else "照作者的建议"
    today, who = core.now()[:10], (lg.caller or {}).get("name") or core.RESEARCHER
    section = "\n## %s\n\n%s\n\n- 决定人：研究员；日期：%s；记录：%s\n- 升级成决策项：%s（%s）\n" % (
        BRIEF_DECIDED, "\n".join("> " + l if l else ">" for l in said), today, who, "是" if up else "否", why)
    if there:                                        # written by a run that stopped before its receipt: not again
        print("文档里已经有“%s”一节（上次写到一半）：没有再写，只补记标题和回执。" % BRIEF_DECIDED)
    else:
        lg.lark("docs", "+update", "--doc", url, "--command", "append", "--doc-format", "markdown", "--content", "-", write=True, stdin=section)
    title = rec.get("title") or ""
    if title and not title.startswith(DECIDED_MARK):
        retitle(lg, url, DECIDED_MARK + title)
    if lg.mode == "apply":
        rec.pop("_file", None)
        rec.update(status="decided", decided_at=core.now(), decided_by=who, words="\n".join(said), gist=next(l for l in said if l.strip()).strip()[:80],
                   promote=up, promote_why=why, title=DECIDED_MARK + title if title and not title.startswith(DECIDED_MARK) else title,
                   **remote_state(lg, url))
        core.save_json(rpath, rec)
        core.tasks_after(lg)                             # 1.1.12: its Feishu task ticked
    author = rec.get("by") or core.RESEARCHER
    if up:
        then = ("这件升级成决策项（%s）：请作者 %s 运行 %sdocs.py brief %s --package --apply 生成决策包，照它打印的步骤上传、登记。"
                "用一行告诉研究员这件会登记成决策项，再把他的原话和这一行交给路由。" % (why, author, RUN, rel))
    else:
        then = "这件不升级（%s），回答留在这份文档里。用一行告诉研究员，再把他的原话交给路由，转给 %s。" % (why, author)
    print(("已把研究员的回答写回文档，标题改成“已定”：%s\n%s" if lg.mode == "apply" else "预览：会把研究员的回答写回文档，标题改成“已定”：%s\n%s") % (url, then))
    return url


def brief_package(lg, ref):
    """Write the 决策包 a decided 简版决策 is promoted with: a draft next to it, filled from what it says and
    from the researcher's words, 渠道 研究员主动发起. The draft passes the package check or nothing is written.
    Its author uploads it, has the scribe register it and confirm 决定, and writes the item's ID into it, as
    with any decision the researcher made in a conversation (R6). Returns the draft's path."""
    rpath, rec, full = brief_of(lg, ref)
    rel = rec.get("draft") or os.path.relpath(full, lg.root)
    if rec.get("status") != "decided":
        raise core.LedgerError("%s 研究员还没定：定了以后才升级。他定了，先运行 %sdocs.py brief %s --words '<他的原话>' --apply" % (rel, RUN, rel))
    if rec.get("doc") and edited_since(lg, rec["doc"], rec) is not False:
        raise core.LedgerError("这份简版决策%s，决策包要照网页上的写：先拉回本地，%sdocs.py pull %s --apply，再重跑这条命令。" % (
            "定了以后有人在网页上改过" if rec.get("remote_md_sha256") or rec.get("remote_sha256") else "的回执里没记下飞书上的样子，看不出网页上有没有人改过",
            RUN, rel))
    if os.path.isfile(full) and rec.get("sha256") and pulled_digest("brief", rec, core.read_text_file(lg, full)) != rec["sha256"]:
        raise core.LedgerError("%s 在上传以后改过、没传上去，研究员定的是飞书上那一版：先拉回本地，%sdocs.py pull %s --apply（本地的稿子会另存一份），"
                               "再重跑这条命令。本地改的要是另一件事，写一份新的简版决策。" % (rel, RUN, rel))
    me = lg.caller or {}
    by = rec.get("by") if rec.get("by") and rec["by"] != core.RESEARCHER else None
    core.must_be(lg, "把这份简版决策升级成决策项", names=[by] if by else [], seq=None if by else me.get("sequence"),
                 why="决策包由写这份简版决策的 %s 来传" % (by or "+1"))
    sender = by or me.get("name") or lg.spec.rules["naming"]["fixed_sessions"]["pmo-p1"]
    seq = core.seq_of_session(lg, sender) or "pmo"
    parts = brief_parts(core.read_text_file(lg, full), rel)
    s, today = parts["sections"], core.now()[:10]
    header = core.header_of(core.read_text_file(lg, full))
    names = [n for n in re.findall(core.pool.NAME_IN_TEXT, s["定了以后谁做"]) if orgspec.read_executor(lg.spec, n)[0] not in (None, core.RESEARCHER)]
    executor = orgspec.read_executor(lg.spec, names[0])[0] if names else orgspec.read_executor(lg.spec, sender)[0] or sender
    background = "%s\n\n%s" % (s["这是什么事"], s["为什么现在要定"])
    if len(background) > orgspec.BACKGROUND_MAX:
        tail = "……（全文见事实依据里的简版决策）"
        background = background[:orgspec.BACKGROUND_MAX - len(tail)] + tail
    words = rec.get("words") or ""
    gist = " ".join(l.strip() for l in words.splitlines() if l.strip())
    picks = brief_options(s[BRIEF_OPTIONS])[0]
    options_table = ["| 选项 | 做法 | 代价 | 风险 | %s |" % orgspec.IRREVERSIBLE_COLUMN, "| --- | --- | --- | --- | --- |"]
    options_table += ["| %s | %s | 见做法 | 见做法 | %s |" % (n, c, orgspec.NOTHING) for n, c in picks]
    lines = ["# 决策包：%s" % parts["heading"], "", "- 包类型：决策包", "- 版本：第 1 版（%s）" % today, "- 渠道：%s" % lg.spec.term("channel", "researcher"),
             "- 紧急程度：本周"]
    ref = {k: "#%s" % core.item_id_of(header[k]) for k in BRIEF_HEADER if header.get(k) and not orgspec.SAYS_NOTHING.match(header[k])}
    if ref.get("所属研究任务"):
        lines.append("- 所属研究任务：%s" % ref["所属研究任务"])
    source = ref.get("来源工作项") or ""
    lines += ["- 发出方：%s +1（%s）" % (lg.spec.term("seq", seq), sender), "- 接收方：研究员", "- 关联工作项：待建",
              "- 来源工作项：%s" % (source if source and not orgspec.placeholder(source) else "无"), "- 取代的决策：无",
              "- 需要接收方做的事：确认记录无误", "- 执行方：%s" % executor, "- 研究员要做的事：无", "- 可逆性：可逆", "- 到期默认动作：无",
              "- 回复期限：无", "- 上下文范围：只读本包；需要细节时按事实依据查", "",
              "## 认知层", "研究员 %s 定了“%s”：%s" % ((rec.get("decided_at") or today)[:10], parts["heading"], gist), "",
              "## 背景", background, "",
              "## 已有的决定和结论", "无（由简版决策升级，没有另查范围）", "",
              "## 选项"] + options_table + ["",
              "## 没有列入的选项", "无", "", "## 约束的出处", "无", "",
              "## 建议", s["建议"], "",
              "## 已发生的偏向性工作", "无", "", "## 冻结的动作", "无", "",
              "## 不决定的后果", s["为什么现在要定"], "",
              "## 待签版本", "无", "",
              "## 决定", "- 决定内容：%s" % gist, "- 决定人：研究员", "- 理由：见研究员的原话，记在简版决策末尾",
              "- 在哪里定的：%s，%s 记录；简版决策 %s" % ((rec.get("decided_at") or today)[:10], rec.get("decided_by") or "入口", rec.get("doc")),
              "- 受影响的工作项：%s" % (source if source and not orgspec.placeholder(source) else "无"), "",
              "## 事实依据", "- 简版决策（问题、背景和研究员的原话）：%s" % rec.get("doc"), s["出处"], ""]
    text = "\n".join(lines)
    errors, _ = orgspec.lint_text(lg.spec, text)
    if errors:
        raise core.LedgerError("照 %s 生成的决策包没过包检查，没有写文件：\n- %s\n多半是简版决策里哪一栏的写法脚本没料到：改不了的话，照 %s 手写一份决策包（渠道：研究员主动发起）。" % (
            rel, "\n- ".join(errors), ".claude/solo-lab/templates/decision.md"))
    stem = re.sub(r"^\d{8}-", "", os.path.splitext(os.path.basename(full))[0])
    stem = re.sub(r"^(?:简版决策|说明)-?", "", stem) or "简版"
    target = os.path.join(os.path.dirname(full), "%s-决策包-%s.md" % (today.replace("-", ""), stem))
    out = rec.get("package") or os.path.relpath(target, lg.root)
    target = os.path.join(lg.root, out)
    if os.path.exists(target) and lg.mode != "offline":
        print("决策包草稿已经有了，没有重写：%s" % out)
    elif lg.mode == "apply":
        with open(target, "w", encoding="utf-8") as f:
            f.write(text)
    if lg.mode == "apply":
        rec.pop("_file", None)
        if not rec.get("promote"):                     # the researcher, or its author, changed his mind about it later
            lg.lark("docs", "+update", "--doc", rec["doc"], "--command", "append", "--doc-format", "markdown", "--content", "-", write=True,
                    stdin="\n- 升级成决策项：改为是（%s，%s）\n" % (today, me.get("name") or core.RESEARCHER))
            rec.update(**remote_state(lg, rec["doc"]))  # its own line: no edit of the web's
        rec.update(promote=True, package=out)
        core.save_json(rpath, rec)
    scribe, router = (lg.spec.rules["naming"]["fixed_sessions"][k] for k in ("pmo-scribe", "pmo-router"))
    reg = lg.spec.term("msg", "register_request")
    asked = "新建工作项；接着确认节点“决定”，由 研究员 提出，必填项：决定内容=%s，决定人=研究员；原话照抄；选项：<研究员选的是%s里哪一个，照写；都不是写“无”>。" % (
        gist, "、".join("“%s”" % n for n, _ in picks))
    if is_entry(lg):                                   # 1.1.8: the entry's own 简版决策: the router has the scribe register it
        steps = ("2. 把草稿路径 %s 交给路由 %s，你不找书记员：请它安排书记员%s\n"
                 "3. 路由回给你工作项 ID 后运行 %sdocs.py relink <工作项 ID> --apply。" % (out, router, asked, RUN))
    else:
        steps = ("2. 给书记员 %s 发【%s】：草稿 %s，%s\n"
                 "3. 拿到工作项 ID 后运行 %sdocs.py relink <工作项 ID> --apply，再用【%s #ID】告诉路由 %s。" % (
                     scribe, reg, out, asked, RUN, lg.spec.term("msg", "notice"), router))
    print(("%s：%s\n" % ("决策包草稿已生成" if lg.mode == "apply" else "预览：会生成决策包草稿", out)) +
          "接着照研究员当面定下的事办：\n"
          "1. %sdocs.py upload %s --apply\n%s" % (RUN, out, steps))
    return out


def retitle(lg, url, title, whole=None):
    """Give a document, and with it its node in the knowledge space, this title: the title is a block of its
    own whose id is the document's. A refusal is no reason to stop what else is being written: it is printed
    with the title to set by hand. Returns True when the title was written or is this one already."""
    if whole is None:
        try:
            whole = lg.lark("docs", "+fetch", "--doc", url, "--detail", "with-ids")
        except core.LedgerError as e:
            print("提醒：读不出文档的标题，标题没有改；请在网页上把它改成“%s”。原因：%s" % (title, str(e).splitlines()[-1]))
            return False
    if whole is None:                                 # a preview, or offline
        return False
    doc_id, current = title_block(whole)
    if current is not None and current.strip() == title:
        return True
    if not doc_id or current is None:
        print("提醒：读不出文档的标题块，标题没有改；请在网页上把它改成“%s”。" % title)
        return False
    try:
        lg.lark("docs", "+update", "--doc", url, "--command", "block_replace", "--block-id", doc_id,
                "--doc-format", "xml", "--content", "-", write=True, stdin="<title>%s</title>" % html.escape(title, quote=False))
    except core.LedgerError as e:
        print("提醒：主文档的标题没有改成，还是“%s”；请在网页上把它改成“%s”。原因：%s" % (current.strip(), title, str(e).splitlines()[-1]))
        return False
    print("改名：主文档和它的知识库节点的标题从“%s”改成“%s”。" % (current.strip(), title))
    return True


# ------------------------------------------------------------- 按块写回、拉回 (1.1.11)
# Feishu is the source of truth (the researcher, 12-06, problem 56): a document he may have edited on the web is
# pulled back before it is changed, and a change goes in block by block (doc_blocks.py). page, upload before the
# registration and brief write that way; --replace is what overwrites a document whole.
EDITED = ("%s在上次写入以后有人在网页上改过，没有写。飞书上的是正本：先拉回本地，%sdocs.py pull %s --apply，在拉回的内容上改，"
          "再重跑这条命令。确认网页上的改动都不要了才加 --replace：它整篇覆盖，网页上改过的字会被冲掉，所有批注都不再挂在原文上。")
NOT_ALIGNED = ("%s的块和飞书导出的内容对不上号，标题也对不上，按块、按节都写不了，没有写。要整篇覆盖就加 --replace："
               "网页上改过的字会被冲掉，所有批注都不再挂在原文上。")
BUSY = "%s在读的时候正被人在网页上改，没有写：等一会儿重跑。"
HALFWAY = ("%s按块写回写到一半出错（第 %d 处，共 %d 处）：%s。改动是从文档末尾往前写的，%s"
           "文档现在一半新一半旧，回执没有更新。先拉回：%sdocs.py pull %s --apply（本地的稿子会另存一份），对照另存的稿子把没写进去的改回来，再重传。")
FIRST_FAILED = "%s按块写回的第一处就没写成，飞书上什么都没改：%s。查明原因以后原样重跑。"
UNKNOWN = ("%s的回执里没记下写入以后飞书上的样子（1.1.11 以前传的，或者上次写完没读回来），看不出网页上有没有人改过，没有写。飞书上的是正本：先拉回本地，"
           "%sdocs.py pull %s --apply（本地还没传上去的修改会另存一份），在拉回的内容上改，再重跑这条命令。")
PULLED = (("page-", "page"), ("upload-", "upload"), ("brief-", "brief"))


def write_back(lg, url, body, rec, what, rel, replace=False):
    """Put body in place of a document's text; return what was written: {how ("blocks", "sections" or "whole"),
    writes, replaced, inserted, deleted, comments (on the blocks written over, None when not known)}.

    The document is read first, as XML with ids and as Markdown. It has to read as the last write or pull left it:
    its export as the receipt's remote_md_sha256 has it (marks included: a heading's level, a link's address), or,
    in a receipt from before 1.1.11, its words as remote_sha256 has them. Otherwise somebody edited it on the web
    since and nothing is written; the message names the pull. A receipt with neither (an upload before 1.1.11)
    cannot tell, and is pulled first too. Then only the blocks that differ from body are written, or the sections
    when the blocks do not line up. --replace overwrites it whole, as before 1.1.11; so does a run with nothing to
    read (offline)."""
    def whole(how="whole"):
        lg.lark("docs", "+update", "--doc", url, "--command", "overwrite", "--doc-format", "markdown", "--content", "-",
                write=True, stdin=body)
        return {"how": how, "writes": 1, "replaced": 0, "inserted": 0, "deleted": 0, "comments": None}
    if replace:
        return whole()
    read = lg.lark("docs", "+fetch", "--doc", url, "--detail", "with-ids")
    if read is None:
        return whole()
    content = core.doc_content(read)
    exported = doc_blocks.without_title(core.doc_content(lg.lark("docs", "+fetch", "--doc", url, "--doc-format", "markdown")))
    if core.remote_digest(lg, url) != core.body_digest(content):          # edited between the two reads
        raise core.LedgerError(BUSY % what)
    if rec.get("remote_md_sha256"):
        edited = doc_blocks.export_digest(exported) != rec["remote_md_sha256"]
    elif rec.get("remote_sha256"):
        edited = core.body_digest(content) != rec["remote_sha256"]
    else:
        raise core.LedgerError(UNKNOWN % (what, RUN, rel))
    if edited:
        raise core.LedgerError(EDITED % (what, RUN, rel))
    feishu = doc_blocks.xml_blocks(content)
    found = doc_blocks.plan(exported, body, feishu) if feishu is not None else None
    if found is None:
        raise core.LedgerError(NOT_ALIGNED % what)
    how, units, fresh, changes = found
    steps = doc_blocks.writes(units, fresh, changes)
    for k, (command, flags, text) in enumerate(steps):
        args = ["docs", "+update", "--doc", url, "--command", command] + [x for kv in flags.items() for x in kv]
        if text is not None:
            args += ["--doc-format", "markdown", "--content", "-"]
        try:
            answer = lg.lark(*args, write=True, stdin=text)
            result = ((answer or {}).get("data") or {}).get("result") if isinstance(answer, dict) else None
            if result not in (None, "success"):
                raise core.WriteMaybeDone("飞书答的是 %s" % result)
        except core.LedgerError as e:
            maybe = isinstance(e, core.WriteMaybeDone)
            why = str(e).splitlines()[-1]
            if not k and not maybe:
                raise core.LedgerError(FIRST_FAILED % (what, why)) from e
            state = ("后面的 %d 处已经写进飞书，" % k if k else "") + ("这一处可能也写进去了一部分，" if maybe else "")
            err = core.WriteMaybeDone if maybe else core.LedgerError
            raise err(HALFWAY % (what, k + 1, len(steps), why, state, RUN, rel)) from e
    gone = doc_blocks.touched(units, changes)
    replaced, inserted, deleted = doc_blocks.counts(changes)
    return {"how": how, "writes": len(changes), "replaced": replaced, "inserted": inserted, "deleted": deleted,
            "comments": sum(1 for b in doc_blocks.comment_blocks(read) if b in gone)}


def edited_since(lg, url, rec):
    """Does the document no longer read as the receipt's digests have it (an edit on the web since the last write
    or pull)? None when the receipt has no digest to tell by, False in a run that reads nothing."""
    if lg.mode == "offline":
        return False
    if rec.get("remote_md_sha256"):
        exported = lg.lark("docs", "+fetch", "--doc", url, "--doc-format", "markdown")
        return exported is not None and doc_blocks.export_digest(doc_blocks.without_title(core.doc_content(exported))) != rec["remote_md_sha256"]
    if rec.get("remote_sha256"):
        now = core.remote_digest(lg, url)
        return bool(now) and now != rec["remote_sha256"]
    return None


def remote_state(lg, url):
    """What a receipt keeps of a document as it reads now (write_back holds the next write to it): remote_sha256,
    its words (ledger_core.body_digest), and remote_md_sha256, its export with the marks. Nothing in a preview."""
    if lg.mode != "apply":
        return {}
    try:                                             # the write is done: a read that fails leaves the next one to pull first
        exported = lg.lark("docs", "+fetch", "--doc", url, "--doc-format", "markdown")
        return {"remote_sha256": core.remote_digest(lg, url),
                "remote_md_sha256": doc_blocks.export_digest(doc_blocks.without_title(core.doc_content(exported))) if exported is not None else None}
    except core.LedgerError as e:                    # what the receipt had is no longer what the document reads
        print("提醒：写完以后没读回文档（%s）；下次改它以前先 docs.py pull。" % str(e).splitlines()[-1])
        return {"remote_sha256": "", "remote_md_sha256": ""}


def written(done):
    """One line on what write_back wrote, for the session to pass on."""
    if done["how"] == "whole":
        return "整篇覆盖：网页上改过的字没了，所有批注都不再挂在原文上，告诉研究员。"
    if not done["writes"]:
        return "正文和飞书上现在的一样，没有改动的块。"
    unit = "块" if done["how"] == "blocks" else "节"
    parts = [("改了 %d " % done["replaced"]) + unit if done["replaced"] else "", ("加了 %d " % done["inserted"]) + unit if done["inserted"] else "",
             ("删了 %d " % done["deleted"]) + unit if done["deleted"] else ""]
    line = "按%s写回：%s，别的%s没动。" % (unit, "、".join(p for p in parts if p), unit)
    if done["how"] == "sections":
        line += "块和导出的内容对不上号，所以按节换。"
    if done["comments"]:
        line += "改动的%s上原来有 %d 条批注，会脱离原位（飞书本身如此）：告诉研究员。" % (unit, done["comments"])
    return line


def pulled_draft(lg, ref):
    """(kind, receipt path, receipt) of the uploaded document a draft path or a document link names: a process
    document (page), a document not registered yet (upload) or a 简版决策 (brief)."""
    link = bool(re.match(r"https?://", ref or ""))
    full = None if link else core.find_file(lg, ref)
    if not link and not full:
        raise core.LedgerError("找不到 %s：写草稿的路径（先按当前目录、再按项目目录找），或者它上传以后的文档链接" % ref)
    rel = os.path.relpath(full, lg.root) if full else None
    found = []
    sent = core.sent_dir(lg)
    for name in sorted(os.listdir(sent)) if os.path.isdir(sent) else []:
        kind = next((k for prefix, k in PULLED if name.startswith(prefix) and name.endswith(".json")), None)
        rec = core.load_json(os.path.join(sent, name), {}) if kind else None
        if isinstance(rec, dict) and rec.get("doc") and (core.same_doc(rec["doc"], ref) if link else rec.get("draft") == rel):
            found.append((kind, os.path.join(sent, name), rec))
    if not found:
        raise core.LedgerError("%s 没有上传过，没有可拉回的：docs.py pull 拉回的是 docs.py page、upload、brief 传上去的文档" % ref)
    if len(found) > 1:
        raise core.LedgerError("%s 传成了 %d 份文档：%s。写要拉回的那份的链接" % (ref, len(found), "、".join(r["doc"] for _, _, r in found)))
    kind, rpath, rec = found[0]
    if kind == "upload":
        registered = core.find_receipt(lg, os.path.join(lg.root, rec.get("draft") or ""))
        if registered and registered.get("work_item_id"):
            raise core.LedgerError("这份文档已经登记成 #%s 的主文档，不拉回到草稿：改主文档开头用 %sdocs.py revise %s <新草稿> --note '<改了什么>'" % (
                registered["work_item_id"], RUN, registered["work_item_id"]))
    return kind, rpath, rec


def pulled_digest(kind, rec, text):
    """The digest the uploading command takes of a draft (text_digest of its title and the body it sends): a
    pulled draft that is not edited again uploads nothing."""
    body = core.without_title_line(text)
    if kind == "upload" and rec.get("type") != "feedback":
        body = core.with_status_sections(body)
    title = rec.get("title") or ""
    if kind == "brief" and title.startswith(DECIDED_MARK):
        title = title[len(DECIDED_MARK):]
    return core.text_digest(title, body)


def again_command(kind, rec, rel):
    if kind == "page":
        return "%sdocs.py page %s %s%s --note '<这一版写了什么>'" % (RUN, rec.get("parent"), rel, " --field %s" % rec["field"] if rec.get("field") else "")
    return "%sdocs.py %s %s" % (RUN, kind, rel)


def pull(lg, ref):
    """`docs.py pull <草稿|链接>`: the document's text as Feishu has it now goes into the local draft, under the
    draft's own title line; the receipt keeps what the document read, so that the next upload knows whether it
    was edited on the web again. Any claimed session runs it, and the researcher's own."""
    kind, rpath, rec = pulled_draft(lg, ref)
    core.must_be(lg, "拉回文档", any_claim=True)
    url, rel = rec["doc"], rec.get("draft") or ""
    full = os.path.join(lg.root, rel)
    read = lg.lark("docs", "+fetch", "--doc", url)
    exported = lg.lark("docs", "+fetch", "--doc", url, "--doc-format", "markdown")
    if exported is None or read is None:
        return
    if core.remote_digest(lg, url) != core.body_digest(core.doc_content(read)):
        raise core.LedgerError(BUSY.replace("没有写", "没有拉回") % "这份文档")
    old = core.read_text_file(lg, full) if os.path.isfile(full) else ""
    head = next((l for l in old.splitlines() if l.startswith("# ")), None)
    if not head:
        title = rec.get("heading") or re.sub(r"^.*?[：:]", "", rec.get("title") or "", count=1) if kind != "upload" else rec.get("title")
        tail = "（%s）" % os.path.basename(rel)
        if kind == "page" and rec.get("suffixed") and title and title.endswith(tail):   # told apart by its file name: page adds it
            title = title[:-len(tail)]
        head = "# %s%s" % ("简版决策：" if kind == "brief" else "", title or os.path.splitext(os.path.basename(rel))[0])
    body = doc_blocks.without_title(core.doc_content(exported))   # all of it: 状态包, 交接记录 and what follows them too
    decided = kind == "brief" and rec.get("status") == "decided"
    cut = re.search(r"^## %s\s*$" % BRIEF_DECIDED, body, re.M) if kind == "brief" else None
    text_body = body[:cut.start()].rstrip("\n") + "\n" if cut else body   # the answer is the document's, not the draft's
    text = "%s\n\n%s" % (head, text_body)
    old_body = "\n".join(l for l in old.splitlines() if l != head)
    before = [doc_blocks.key(k, t) for k, t in doc_blocks.md_blocks(old_body)]
    after = [doc_blocks.key(k, t) for k, t in doc_blocks.md_blocks(text_body)]
    differ = sum(max(i2 - i1, j2 - j1) for tag, i1, i2, j1, j2 in
                 doc_blocks.difflib.SequenceMatcher(None, before, after, autojunk=False).get_opcodes() if tag != "equal")
    again = again_command(kind, rec, rel)
    if decided:
        again = "这份简版决策已经定了，拉回的内容只用来生成决策包，不再重传：%sdocs.py brief %s --package --apply" % (RUN, rel)
    if lg.mode != "apply":
        print("预览：会把 %s 换成飞书上现在的内容（%s），和本地文件比有 %d 块不同。" % (rel, url, differ))
        return
    kept = None
    if old and old != text and pulled_digest(kind, rec, old) != rec.get("sha256"):   # changed here and not uploaded: kept aside
        kept = os.path.join(core.sent_dir(lg), "pulled", "%s.%s.md" % (core.safe_name(rel), core.now()[:19].replace(":", "")))
        os.makedirs(os.path.dirname(kept), exist_ok=True)
        with open(kept, "w", encoding="utf-8") as f:
            f.write(old)
    if old != text:
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(text)
    rec.update(remote_sha256=core.body_digest(core.doc_content(read)), remote_md_sha256=doc_blocks.export_digest(body),
               sha256=pulled_digest(kind, rec, text),
               pulled_at=core.now(), pulled_by=(lg.caller or {}).get("name") or core.RESEARCHER)
    core.save_json(rpath, rec)
    if decided:
        print("拉回：%s 换成了研究员定的那一版（%s），不带“%s”一节。%s" % (rel, url, BRIEF_DECIDED, again))
        if kept:
            print("本地原来的文件另存在 %s：不要把它的修改合进来，决策包照研究员定的那一版写；本地改的要是另一件事，写一份新的简版决策。" % os.path.relpath(kept, lg.root))
        return
    if old == text:
        print("%s 和飞书上现在的内容一样，没有改本地文件；记下了飞书上现在的版本。改完照原来的命令重传：%s" % (rel, again))
    else:
        print("拉回：%s 换成了飞书上现在的内容（%s），和原来的本地文件比有 %d 块不同。在它上面改，改完照原来的命令重传，先预览再加 --apply：%s" % (
            rel, url, differ, again))
    if kept:
        print("本地文件里有还没传上去的修改，原来的文件另存在 %s：把这些修改照它合进拉回的内容，再重传。" % os.path.relpath(kept, lg.root))


SCRIBE_ROLE = "pmo-scribe"                    # the skeleton of knowledge-base nodes is the scribe's: no session's document
STATUS_ROLES = ("pmo-router", "pmo-p1")       # who keeps a research task's 状态包, besides the document's owner


def last_block_before(xml, end_id):
    """Id of the last top-level block before end_id in a range fragment.

    --start-block-id and --end-block-id must be siblings. Lists come back as a
    <ul>/<ol> without an id around <li id=...>, so a list ends at its last <li>;
    an <excerpt top-block-id=...> wrapper stands for its top-level block.
    """
    root = ET.fromstring(xml)
    children = list(root)
    idx = next((i for i, c in enumerate(children) if c.get("id") == end_id or c.get("top-block-id") == end_id), None)
    if not idx:
        raise core.LedgerError("在“状态包”和“交接记录”之间找不到内容块")
    prev = children[idx - 1]
    if prev.get("top-block-id"):
        return prev.get("top-block-id")
    if prev.get("id"):
        return prev.get("id")
    items = [c for c in prev if c.get("id")]
    if prev.tag in ("ul", "ol") and items:
        return items[-1].get("id")
    raise core.LedgerError("“交接记录”前面那一块（<%s>）没有 block id；请在网页上替换状态包" % prev.tag)


def status_block(lg, item_id, path):
    if core.is_local(item_id):
        raise core.LedgerError("#%s 没有工作项，也没有自己的状态包：进展记在它的需求包的交接记录里（docs.py append %s --file <文件>），"
                               "要紧的写进上级工作项的状态包" % (item_id, item_id))
    it = lg.item(item_id)
    names, seq, owner = core.doc_owner(lg, it)
    core.must_be(lg, "换 #%s 的状态包" % item_id, names=names, roles=STATUS_ROLES, seq=seq, why="状态包归 %s、路由或入口写" % owner)
    url = lg.doc_url(item_id, it)
    with open(path, encoding="utf-8") as f:
        content = f.read()
    if not content.lstrip().startswith("## 状态包"):
        content = "## 状态包\n\n" + content
    heads = core.heading_ids(lg, url)
    start = next((b for b, t in heads if t == "状态包"), None)
    end_head = next((b for b, t in heads if t == "交接记录"), None)
    if lg.mode == "offline":
        start, end = start or "<状态包标题的 block_id>", "<交接记录前一块的 block_id>"
    else:
        if not start or not end_head:
            raise core.LedgerError("主文档里找不到“状态包”或“交接记录”标题")
        rng = lg.lark("docs", "+fetch", "--doc", url, "--scope", "range", "--start-block-id", start,
                      "--end-block-id", end_head, "--detail", "with-ids")
        end = last_block_before(core.doc_content(rng), end_head) if rng is not None else "<交接记录前一块的 block_id>"
    lg.lark("docs", "+update", "--doc", url, "--command", "block_replace", "--start-block-id", start,
            "--end-block-id", end, "--doc-format", "markdown", "--content", "-", write=True, stdin=content)


def whole_document(content):
    """The answer to a read of a whole document as one element: lark-cli gives the title and the top-level
    blocks side by side, with nothing around them."""
    return content if content.lstrip().startswith("<fragment") else "<fragment>%s</fragment>" % content


def opening_blocks(xml, end_id):
    """(first block, last block before end_id) of a document read whole (whole_document): the blocks
    `docs.py revise` replaces. A list is its <li> blocks; an <excerpt> stands for its top block."""
    root = ET.fromstring(xml)
    children = [c for c in root if c.tag != "title"]
    if not children or children[0].get("id") == end_id or children[0].get("top-block-id") == end_id:
        raise core.LedgerError("主文档在“状态包”标题之前没有内容块")
    head = children[0]
    first = head.get("top-block-id") or head.get("id")
    if not first and head.tag in ("ul", "ol"):
        first = next((c.get("id") for c in head if c.get("id")), None)
    if not first:
        raise core.LedgerError("主文档开头那一块（<%s>）没有 block id；请在网页上替换主文档开头" % head.tag)
    return first, last_block_before(xml, end_id)


def title_block(whole):
    """(block id, text) of the title of a document read whole. The title is a block of its own whose id is the
    document's; replacing it renames the document and, with it, its node in the knowledge space."""
    m = re.search(r"<title(?:\s+[^>]*?\bid=\"([^\"]+)\")?[^>]*>(.*?)</title>", core.doc_content(whole), re.S)
    found = core._find(whole, ("document_id",)) if isinstance(whole, dict) else None
    return (m.group(1) if m and m.group(1) else found), (html.unescape(m.group(2)) if m else None)


def revision_body(d, item_id, link):
    """The new opening of a main document: the draft without its title, its 关联工作项 naming the item with
    the link to it (also when the draft carries the bare ID an earlier revise wrote back into it), and
    nothing from 状态包 on (the document keeps its own 状态包 and 交接记录)."""
    body = core.link_line(d.body_without_title(), "[#%s](%s)" % (item_id, link) if link else "#%s" % item_id, item_id, relink=True)
    m = re.search(r"^## (?:状态包|交接记录)\s*$", body, re.M)
    return (body[:m.start()] if m else body).rstrip("\n") + "\n"


def opening_digest(whole, end_id):
    """What a main document's opening says (ledger_core.body_digest), from the document read whole: the blocks
    before its 状态包 heading, which `docs.py revise` replaces. None when there is nothing to read."""
    if whole is None:
        return None
    parts = []
    for c in ET.fromstring(whole_document(core.doc_content(whole))):
        if c.tag == "title":
            continue
        if end_id in (c.get("id"), c.get("top-block-id")):
            break
        parts.append(ET.tostring(c, encoding="unicode"))
    return core.body_digest("".join(parts))


def revise(lg, item_id, path, note, replace=False):
    """Put the next version of a package in place: the main document's opening, up to its 状态包 heading,
    becomes the draft (block_replace, the same write as status-block), and 交接记录 gets a line
    “<标签> 第 N 版（日期）：<改了什么>”. The document keeps its link and identity; earlier versions stay in
    the document's history. Checked first: the draft passes the package check, its type and relation are the
    item's, its version is the previous one plus one, a decision is still 待决定 and any other item is not
    closed. Any claimed session revises (1.1.6), under its own tag; two revisions stay the owner's (doc_owner):
    of a decision, which is revised only while it waits and whose frozen actions and urgency follow at once, and
    of a sheet that names another sender, which hands the sender's part on. The opening is not replaced when
    somebody edited it on the web since the last revision (the receipt keeps what it read then; --replace
    replaces it all the same). A draft copied from the main document has no
    title line: the item keeps the title it has. Then the document's opening is replaced and the line is added
    to 交接记录, unless it is there already; the receipt and the local decision state follow last. A step that
    fails says what is already written; the same command run again goes on from there and adds no second
    line. The work item is not written here (1.1.0: only the scribe writes work items). What this version
    changes on it is printed as one `workitem.py update` for the scribe: the item's name, 紧急程度 (a
    request's 截止时间), a decision's 执行方 and 研究员要做的事 where the space has those fields, a sheet's
    发出方 and 序列, 来源工作项; a value the item holds already is left out, one the field does not take is
    skipped with a reminder. Nothing is sent to the researcher: the queue shows the new version when they
    come."""
    spec = lg.spec
    if not (note or "").strip():
        raise core.LedgerError("修订要写改了什么：--note '<改了什么>'，它会记进交接记录")
    item_id = core.item_id_of(item_id)
    sheet = core.sheet_kind(path)
    if sheet and sheet != "research_task":
        raise core.LedgerError("反馈的主文档没有状态包，不用 revise：要补充的写成新的反馈，或者在工作项下加评论")
    d = core.Sheet(spec, path, sheet) if sheet else core.Draft(spec, path)
    if d.pid == "delivery":
        raise core.LedgerError("交付包不是主文档，不用 revise：改好后包头的版本号加 1，重新运行 docs.py upload <草稿> --apply，再%s填“交付包”字段" % asks_scribe(lg))
    wid = "research_task" if sheet else core.work_item_type(d)
    head = d.text.split("\n## ", 1)[0]
    m = core.LINK_LINE.search(head)
    value = m.group(2).strip() if m else ""
    if m and not core.is_placeholder(value) and not re.fullmatch(r"#?%s|\[#?%s\]\(\S+\)" % (item_id, item_id), value):
        raise core.LedgerError("修订稿的“关联工作项”写的是“%s”，要修订的是 #%s：写“#%s”，或者照新草稿写“待建”" % (value, item_id, item_id))
    # a task without a work item (1.1.0: a closed task, 执行): its package is revised by the session that
    # handed it out, from its receipt alone; there is no work item to read and none to ask the scribe about
    local = core.local_task(lg, item_id)[1] if core.is_local(item_id) and lg.mode != "offline" else None
    if core.is_local(item_id) and (sheet or d.pid != "request" or d.rel != "execute"):
        raise core.LedgerError("#%s 是执行关系的需求包（没建工作项的任务），修订稿也要是执行关系的需求包" % item_id)
    it = None if core.is_local(item_id) else lg.item(item_id)
    names, seq, owner = ([local.get("by")], None, local.get("by")) if local else core.doc_owner(lg, it, d)
    new_sender = bool(sheet and it is not None and d.author and (lg.text_of(it, "sender") or "").strip() != d.author.strip())
    if local or it is None:                            # a closed task is its sender's; nothing is known of an item that cannot be read
        core.must_be(lg, "修订 #%s 的主文档" % item_id, names=names, seq=seq, why="这份文档归 %s 写，请它来修订" % owner)
    elif wid == "decision":
        core.must_be(lg, "修订 #%s 的主文档" % item_id, names=names, seq=seq,
                     why="决策在待决定时只由它的作者 %s 修订：一改，冻结的动作和紧急程度跟着变" % owner)
    elif new_sender:
        core.must_be(lg, "修订 #%s 的主文档" % item_id, names=names, seq=seq,
                     why="这一版换了发出方，等于把这份文档交出去，只由现在写它的 %s 来做" % owner)
    else:
        core.must_be(lg, "修订 #%s 的主文档" % item_id, any_claim=True)
    me = lg.caller or {}
    mine = not me or any(core.same_session(me.get("name"), n) for n in names) or bool(seq) and me.get("sequence") == seq and me.get("rank") == 1
    if local and local.get("state") == core.LOCAL_ACCEPTED:
        raise core.LedgerError("#%s 已经验收：验收以后不再修订" % item_id)
    rec = core.receipt_of(lg, item_id)
    if not core.title_of(d.text):                      # copied from the main document, which has no title line: the title stays
        d.task = rec.get("title") or re.split(r"[：:]", (it or {}).get("name") or "", 1)[-1].strip() or d.task
    if it is not None and sheet:
        cn = spec.term("wi", wid)
        if it.get("type") != wid:
            raise core.LedgerError("#%s 是%s，修订稿是%s单：类型不变才能修订" % (
                item_id, spec.term("wi", it["type"]) if it.get("type") else "别的类型", cn))
        if it.get("flow") and d.flow and it["flow"] != d.flow:
            raise core.LedgerError("#%s 走的是“%s”流程，修订稿写的是“%s”：流程在新建时选定，改不了；要换流程，另开一条%s" % (
                item_id, it["flow"], d.flow, cn))
        if it["state"] in core.closed_states(lg):
            raise core.LedgerError("#%s 已经是“%s”：工作项关闭以后不再修订" % (item_id, it["state"]))
        nodes = lg.flow_nodes(item_id) if lg.mode != "offline" else []
        if nodes and nodes[0]["status"] != "doing":          # allowed from 1.0.10 on; the researcher answers for it
            at = next((n["name"] for n in nodes if n["status"] == "doing"), None)
            print("提醒：#%s 已经过了第一步“%s”%s：后面各步已经定下的文档不会跟着%s单变。" % (
                item_id, nodes[0]["name"], "，现在在“%s”" % at if at else "", cn))
    elif it is not None:
        requests = ("same_seq", "cross_request")
        relation = "（关系“%s”）" % spec.term("rel", d.rel) if d.rel else ""
        if it.get("type") != wid and it.get("type") in requests and wid in requests:
            raise core.LedgerError("修订稿登记出来是%s%s，#%s 是%s：包类型和关系都不变才能修订；要改关系，另写一份登记" % (
                spec.term("wi", wid), relation, item_id, spec.term("wi", it["type"])))
        if it.get("type") != wid:
            raise core.LedgerError("#%s 是%s，修订稿是%s：包类型不变才能修订；要换成别的包，另写一份登记" % (
                item_id, spec.term("wi", it["type"]) if it.get("type") else "别的类型", spec.pkg(d.pid)))
        registered = lg.text_of(it, "relation") if wid == "same_seq" else None
        if registered and d.rel and registered != spec.term("rel", d.rel):
            raise core.LedgerError("修订稿的关系是“%s”，#%s 登记的是“%s”：包类型和关系都不变才能修订；要改关系，另写一份登记" % (
                spec.term("rel", d.rel), item_id, registered))
        if wid == "decision":
            pending = lg.state("decision", "pending")
            if it["state"] != pending:
                raise core.LedgerError("#%s 现在是“%s”：决策只在“%s”时能修订；研究员已经定了的，要改另写一条决策" % (item_id, it["state"], pending))
        elif it["state"] in core.closed_states(lg):
            raise core.LedgerError("#%s 已经是“%s”：工作项关闭以后不再修订" % (item_id, it["state"]))
    previous = int(rec.get("version") or 1)
    if sheet:                                     # a sheet has no 版本 line: its versions are counted here
        d.version, date = previous + 1, datetime.date.today().isoformat()
    else:
        if d.version != previous + 1:
            raise core.LedgerError("修订稿是第 %s 版，#%s 现在是第 %d 版：修订稿的“版本”写第 %d 版" % (d.version, item_id, previous, previous + 1))
        date = orgspec.read_version(d.header.get(orgspec.VERSION))[1]
    name, title = core.naming(spec, d, sheet) if core.title_of(d.text) else (None, None)
    title = title.replace("<工作项 ID>", str(item_id)) if title else None
    if title and core.is_local(item_id):               # as docs.py upload titled it: the number, not “工作项 <ID>”
        title = "%s｜%s" % (item_id, core.ITEM_IN_TITLE.sub("", title))
    kinds = core.receipt_kind(spec, wid, d)
    asks = []                                     # (field name, value) for the scribe: what the item does not hold yet

    def ask(ref, raw):
        try:
            f = lg.field(wid, ref)
            lg.value(wid, ref, raw)               # a value the field does not take is not asked for
        except (core.LedgerError, KeyError, orgspec.OrgSpecError) as e:
            print("提醒：跳过字段 %s（之后可以%s用 update 补）：%s" % (ref, asks_scribe(lg), e))
            return
        if it is None or not holds(it, f, raw):
            asks.append((f.get("name") or ref, str(raw).strip()))

    if wid == "decision" and kinds.get("urgency"):
        ask("urgency", kinds["urgency"])
    elif wid != "decision" and "due" in lg.contract.slots(wid, "fields") and core.utc_noon_ms(d.header.get("回复期限", "")):
        ask("due", d.header["回复期限"])
    if wid == "decision":                         # 执行方 and 研究员要做的事, where the space has fields of those names
        values = {orgspec.EXECUTOR: orgspec.executor_of(spec, d.header.get(orgspec.EXECUTOR)),
                  orgspec.RESEARCHER_ACTION: (d.header.get(orgspec.RESEARCHER_ACTION) or "").strip()}
        for field in core.HEADER_FIELDS:
            if lg.key_of(wid, field) and values[field]:
                ask(field, values[field])
    if sheet:                                     # the task takes the sender and the sequence of this version: the
        if d.author:                              # first sheet is the one init wrote
            ask("sender", d.author)
        if "sequence" in lg.contract.slots(wid, "fields"):
            ask("sequence", spec.term("seq", d.sender_seq or "pmo"))
    if name and it is not None and it.get("name") and it["name"] != name:  # the title changed: the item is renamed
        asks.append((lg.label(wid, "name"), name))                         # by the scribe, its document below
    if d.source and "source_item" in lg.contract.slots(wid, "fields"):   # the upstream item this version names
        ask("source_item", core.item_id_of(d.source))
    if core.is_local(item_id):
        asks = []                                 # no work item: nothing for the scribe to write
    body = revision_body(d, item_id, None if core.is_local(item_id) else lg.item_url(wid, item_id))
    url = (local.get("doc") if local else "<#%s 的需求包链接>" % item_id) if core.is_local(item_id) else lg.doc_url(item_id, it)
    heads = core.heading_ids(lg, url)
    status = next((b for b, t in heads if t == "状态包"), None)
    retitle_to, whole = None, None
    if lg.mode == "offline":
        status = status or "<状态包标题的 block_id>"
        first, last = "<主文档第一块的 block_id>", "<状态包前一块的 block_id>"
    else:
        if not status:
            raise core.LedgerError("#%s 的主文档里找不到“状态包”标题：revise 只换带状态包的主文档" % item_id)
        # The whole document, not a range that names only its end: lark-cli (1.0.98) answers such a range with the
        # end block alone, and the id of the first block is known from no smaller read.
        whole = lg.lark("docs", "+fetch", "--doc", url, "--detail", "with-ids")
        first, last = opening_blocks(whole_document(core.doc_content(whole)), status) if whole is not None else (
            "<主文档第一块的 block_id>", "<状态包前一块的 block_id>")
        doc_id, doc_title = title_block(whole) if whole is not None else (None, None)
        retitle_to = title if title and doc_id and doc_title is not None and doc_title.strip() != title else None
        core.unchanged_on_the_web(opening_digest(whole, status), rec.get("opening_sha256"), "#%s 的主文档开头" % item_id, replace)
    done, logged, opening = [], False, None       # what is written already, should a later step fail
    try:
        lg.lark("docs", "+update", "--doc", url, "--command", "block_replace", "--start-block-id", first, "--end-block-id", last,
                "--doc-format", "markdown", "--content", "-", write=True, stdin=body)
        done.append("主文档开头已经换成第 %d 版" % d.version)
        if lg.mode == "apply":                    # what the opening reads now: the next revision is held against it
            opening = opening_digest(lg.lark("docs", "+fetch", "--doc", url, "--detail", "with-ids"), status)
            core.update_receipt(lg, item_id, opening_sha256=opening)
        if retitle_to:                            # the document's title, and its node's: one block, the document's own
            retitle(lg, url, retitle_to, whole)
        logged = revision_logged(lg, url, heads, d.version, date or "")
        if not logged:
            lg.lark("docs", "+update", "--doc", url, "--command", "append", "--doc-format", "markdown", "--content", "-", write=True,
                    stdin="%s 第 %d 版（%s）：%s\n" % (lg.tag, d.version, date, note.strip()))
    except core.LedgerError as e:
        if lg.mode != "apply" or not done and isinstance(e, core.WriteMaybeDone):
            raise
        if not done:
            raise core.LedgerError("%s\n主文档还没改；修好后重跑同一条命令" % e)
        raise type(e)("%s\n%s；回执和本地决策状态还是第 %d 版。修好后重跑同一条命令接着做，交接记录不会多出一行" % (
            e, "，".join(done), previous))
    if lg.mode == "apply":
        rel = os.path.relpath(path, lg.root)
        revisions = list(rec.get("revisions") or []) + [{"version": d.version, "date": date, "note": note.strip(), "draft": rel, "at": core.now()}]
        queue = rec["queue"] if "queue" in rec else kinds.get("queue")
        values = dict(kinds, queue=queue, revisions=revisions, opening_sha256=opening)
        values.pop("type", None)
        if wid == "decision":
            values["as_packaged"] = None                       # the new version's header says who carries it out
        if not core.update_receipt(lg, item_id, **values):          # registered elsewhere: this draft's receipt holds it now
            core.save_receipt(lg, path, item_id, "registered", dict(kinds, revisions=revisions), doc=url, opening_sha256=opening)
        if wid == "decision" and queue:
            first_seen = rec.get("registered_at") or started_at(lg, item_id)
            core.hold(lg, item_id, dict(kinds, queue=queue), first_seen, rec.get("rolled_back_at"))
        drifted = core.write_back(path, d.text, item_id)             # the draft now names its item: it is not registered again
        if drifted:
            core.update_receipt(lg, item_id, draft_changed=True)
            print("提醒：" + drifted)
        print("修订：#%s 的主文档开头换成第 %d 版（文档链接不变），%s。%s" % (
            item_id, d.version, "交接记录里已经有这一版的一行，没有再加" if logged else "交接记录追加了一行",
            "本地决策状态已按新版本更新。" if wid == "decision" and queue else ""))
        if not mine:
            print("这份文档归 %s 写：把这次修订告诉它。" % owner)
    else:
        print("预览：会把 #%s 的主文档开头换成第 %d 版，交接记录追加一行。" % (item_id, d.version))
    lg.field_asks = asks
    if asks and is_entry(lg):                          # 1.1.8: the entry asks the scribe through the router
        print(("这一版改了记在工作项上的内容，工作项只由书记员写：把下面这条命令交给路由 %s，由它请书记员运行，你不找书记员。\n%s" if lg.mode == "apply"
               else "预览：这一版改了记在工作项上的内容，修订以后要把下面这条命令交给路由 %s，由它请书记员运行：\n%s") % (
                   router_name(lg), update_command(item_id, asks)))
    elif asks:
        print(("这一版改了记在工作项上的内容，工作项只由书记员写：给书记员发【%s】，请它运行下面这条命令。\n%s" if lg.mode == "apply"
               else "预览：这一版改了记在工作项上的内容，修订以后要请书记员运行（发【%s】）：\n%s") % (
                   spec.term("msg", "register_request"), update_command(item_id, asks)))
    return d.version


def holds(it, f, raw):
    """Does the work item hold this value in this field already? Compared as the text `workitem get` shows;
    a date by its day."""
    current = it.get("name") if f["field_key"] == "name" else (it.get("fields") or {}).get(f["field_key"])
    if f.get("field_type") == "date" and isinstance(current, dict) and current.get("timestamp") is not None:
        return str(current["timestamp"]) == str(core.utc_noon_ms(str(raw)))
    return (core.plain(current) or "") == str(raw).strip()


def update_command(item_id, asks):
    """The `workitem.py update` that writes asks: [(field name, value)]."""
    return "python3.12 -I .claude/solo-lab/bin/workitem.py update %s %s --apply" % (
        item_id, " ".join("--set %s" % core._quote("%s=%s" % (name, value)) for name, value in asks))


def revision_logged(lg, url, heads, version, date=None, what="", link=None):
    """Does 交接记录 already have the line of this revision (“<标签> 第 N 版（日期）：…”)? A run that failed
    after the line was added, or whose answer never came, is run again: the line is not added twice. Only the
    line revise writes counts: one that starts with the scribe's tag, at the start of a line or of a block
    (the answer may be Markdown or blocks in tags). Another session's note that names the version
    (“[Infra+1] 准备出第 2 版（日期）：…”) is no such line. False when the section cannot be read, offline included.
    A process document's line (1.1.6, what="过程文档") is “<标签> 过程文档第 N 版（日期）：[标题](链接)…”: several
    documents of one item have a version N, so the line is known by the document's link, whatever its day."""
    log = next((b for b, t in heads if t == "交接记录"), None)
    if not log or lg.mode == "offline":
        return False
    try:
        data = lg.lark("docs", "+fetch", "--doc", url, "--doc-format", "markdown", "--scope", "section", "--start-block-id", log)
    except core.LedgerError:
        return False
    tag = "".join(("\\\\?" if c in "[]+" else "") + re.escape(c) for c in lg.tag)      # a Markdown export may escape the brackets
    when = r"\s*%s\s*" % re.escape(date) if date is not None else r"[^）)\n]*"
    line = r"(?:^|>)[ \t>*-]*%s\s*%s第\s*%d\s*版\s*[（(]%s[）)]\s*[：:]" % (tag, re.escape(what), version, when)
    if link:
        token = re.search(r"/(?:wiki|docx)/([A-Za-z0-9]+)", link)
        line += r"[^\n]*" + re.escape(token.group(1) if token else link)
    return bool(re.search(line, core.doc_content(data), re.M))


def started_at(lg, item_id):
    """When a work item's first step began, as an ISO time: when it was created. None when unknown."""
    try:
        nodes = lg.flow_nodes(item_id) or []
    except core.LedgerError:
        return None
    ms = nodes[0].get("started_at") if nodes else None
    return datetime.datetime.fromtimestamp(ms / 1000).astimezone().isoformat(timespec="seconds") if ms else None


def append(lg, item_id, path):
    with open(path, encoding="utf-8") as f:
        content = f.read()
    first = next((l for l in content.splitlines() if l.strip()), "")
    if not re.search(core.SESSION_TAG, first):
        raise core.LedgerError("交接记录第一行要带会话标签，比如 [Alg+0]")
    core.must_be(lg, "追加 #%s 的交接记录" % item_id, any_claim=True)
    mine = (lg.caller or {}).get("tag")
    if mine and mine not in first:
        raise core.LedgerError("交接记录第一行的会话标签要是自己的 %s：每个会话只记自己的交接" % mine)
    if core.is_local(item_id):                         # a task without a work item: its package is the document
        url = core.local_task(lg, item_id)[1].get("doc") if lg.mode != "offline" else "<#%s 的需求包链接>" % item_id
    else:
        url = lg.doc_url(item_id)
    lg.lark("docs", "+update", "--doc", url, "--command", "append", "--doc-format", "markdown",
            "--content", "-", write=True, stdin=content)


LIST_ITEM = re.compile(r'<li\b[^>]*?\bid="([^"]+)"[^>]*>(.*?)</li>', re.S)


def relink(lg, item_id):
    """Put the work item into its main document: its ID with the link to it into the 关联工作项 line, and
    “工作项 <ID>｜” in front of the title. The author runs it once the scribe has registered the item (the
    document is uploaded before the item exists, so it carries neither); the next revision does the same for a
    document nobody relinked. The block is replaced in place: the document keeps its identity and link."""
    item_id = core.item_id_of(item_id)
    if core.is_local(item_id):
        print("#%s 没有工作项：编号在上传时已经写进需求包的标题和“关联工作项”一行，不用 relink。" % item_id)
        return
    it = lg.item(item_id)
    core.must_be(lg, "改 #%s 的主文档" % item_id, any_claim=True)      # 1.1.6: it writes an ID the ledger already has, nothing else
    url = lg.doc_url(item_id, it)
    data = lg.lark("docs", "+fetch", "--doc", url, "--detail", "with-ids")
    if data is None:
        lg.lark("docs", "+update", "--doc", url, "--command", "block_replace", "--start-block-id", "<“关联工作项”那一行的 block_id>",
                "--end-block-id", "<同一个 block_id>", "--doc-format", "markdown", "--content", "-", write=True,
                stdin="- 关联工作项：#%s\n" % item_id)
        return
    hit = None
    for m in LIST_ITEM.finditer(core.doc_content(data)):
        text = re.sub(r"<[^>]+>", "", m.group(2)).strip()
        if re.match(r"关联工作项\s*[：:]", text):
            hit = (m.group(1), text)
            break
    if not hit:
        raise core.LedgerError("#%s 的主文档开头找不到“关联工作项”一行" % item_id)
    block, text = hit
    link = lg.item_url(it["type"], item_id) if it.get("type") else None
    line = "- " + text
    fixed = core.link_line(line, "[#%s](%s)" % (item_id, link) if link else "#%s" % item_id, item_id)
    if fixed == line:
        print("#%s 的主文档已经写着它的 ID，不用改。" % item_id)
    else:
        lg.lark("docs", "+update", "--doc", url, "--command", "block_replace", "--start-block-id", block, "--end-block-id", block,
                "--doc-format", "markdown", "--content", "-", write=True, stdin=fixed + "\n")
        print("已把 #%s 写进主文档的“关联工作项”一行。" % item_id)
    _, current = title_block(data)
    if current is not None and not re.match(r"工作项\s*#?%s\s*｜" % re.escape(str(item_id)), current.strip()):
        retitle(lg, url, "工作项 %s｜%s" % (item_id, core.ITEM_IN_TITLE.sub("", current.strip())), data)


def existing_node(lg, space, parent, key, title):
    """(node_token, title) of a node already in the space for this key: directly under parent
    (the space root when parent is None), titled with the node's name. None when there is
    none; offline it is not looked up."""
    args = ["wiki", "+node-list", "--space-id", space, "--page-all"]
    if parent:
        args += ["--parent-node-token", parent]
    cache = getattr(lg, "_node_listing_cache", None)
    cache_key = (space, parent)
    data = cache.get(cache_key) if cache is not None else None
    if data is None:
        data = lg.lark(*args)
    if data is None:
        return None
    nodes = (data.get("data") or {}).get("nodes") if isinstance(data, dict) and isinstance(data.get("data"), dict) else None
    if not isinstance(nodes, list):
        raise core.LedgerError("wiki +node-list 的输出读不懂，没法确认已有没有这个节点：%s" % json.dumps(data, ensure_ascii=False)[:300])

    def same(t):
        return (t or "").split("：")[0].strip() == title

    hits = [n for n in nodes if isinstance(n, dict) and n.get("node_token") and same(n.get("title"))]
    if len(hits) > 1:
        raise core.LedgerError("知识空间里已经有 %d 个“%s”节点（%s）；在 .solo-lab/feishu/ids.json 的 wiki.nodes.%s 里写明用哪一个" % (
            len(hits), title, "、".join(n["node_token"] for n in hits), key))
    if cache is not None:
        cache[cache_key] = {"data": {"nodes": list(nodes)}}
    return (hits[0]["node_token"], hits[0].get("title")) if hits else None


def ensure_node(lg, key):
    core.must_be(lg, "建知识库节点", roles=(SCRIBE_ROLE,), why="知识库的节点由书记员建")
    if (lg.nodes.get(key) or {}).get("node_token"):
        print("节点 %s 已有：%s" % (key, lg.nodes[key].get("node_token")))
        return
    head, _, seq = key.partition("/")
    title = lg.spec.term("node", head) if not seq else lg.spec.term("seq", seq)
    space = (lg.ids.get("wiki") or {}).get("space_id")
    if not space and lg.mode != "offline":
        raise core.LedgerError("ids.json 里没有知识空间 space_id；先建知识空间，再跑 space.py feishu --live --apply")
    parent = None
    if seq:
        parent = (lg.nodes.get(head) or {}).get("node_token")
        if not parent:
            raise core.LedgerError("ids.json 里的上一级节点 %s 没有 node_token；先跑 ensure-node %s" % (head, head))
    found = existing_node(lg, space, parent, key, title) if space else None
    if found:                                          # the space already has it: record it, do not create a second
        token, current = found
        record = {"title": current or title, "node_token": token, "obj_token": None}
        out = None
        print("知识空间里已经有节点 %s（%s），直接用，不再建。" % (key, token))
    else:
        args = ["wiki", "+node-create", "--space-id", space or "<space_id>", "--obj-type", "docx",
                "--node-type", "origin", "--title", title]
        if parent:
            args += ["--parent-node-token", parent]
        out = lg.lark(*args, write=True)
        record = None
    if lg.mode == "apply":
        if record is None:
            token = core._find(out, ("node_token",))
            if not token:
                raise core.LedgerError("节点建了，但输出里没有 node_token：%s；去网页上核对，不要重跑" % json.dumps(out, ensure_ascii=False)[:300])
            record = {"title": title, "node_token": token, "obj_token": core._find(out, ("obj_token",))}
        path = os.path.join(lg.root, project_paths.HOME, "feishu", "ids.json")
        ids = core.load_json(path, {})
        ids.setdefault("wiki", {}).setdefault("nodes", {})[key] = record
        core.save_json(path, ids)
        lg.nodes[key] = record                         # a child created next in the same run finds it
        cache = getattr(lg, "_node_listing_cache", None)
        if cache is not None and out is not None and (space, parent) in cache:
            cache[(space, parent)]["data"]["nodes"].append(record)
        if out is not None:
            print("已建节点 %s：%s，写进 .solo-lab/feishu/ids.json。" % (key, record["node_token"]))
        else:
            print("写进 .solo-lab/feishu/ids.json。")


def ensure_all_nodes(lg):
    """The whole node skeleton: the top-level nodes first, then the enabled sequences' nodes
    under them. Nodes already recorded, or already in the space under the same title, are kept."""
    manifest = core.load_json(os.path.join(project_paths.runtime_dir(lg.root), "manifest.json"), {})
    lg._node_listing_cache = {}  # One listing per parent, only within this locked transaction.
    try:
        for key in lg.spec.node_keys(manifest.get("sequences") or None):
            head, _, seq = key.partition("/")
            if seq and not (lg.nodes.get(head) or {}).get("node_token"):
                print("节点 %s 要等上一级 %s 建好：加 --apply 时先建上一级，再建它。" % (key, head))
                continue
            ensure_node(lg, key)
    finally:
        del lg._node_listing_cache


def main(argv=None):
    ap, sub = core.parser("写智能体组织的任务包文档")
    p = sub.add_parser("upload"); p.add_argument("draft")
    p.add_argument("--source", help="来源工作项 ID：执行关系的需求包挂在它的主文档下面")
    p.add_argument("--doc", help="上次建文档没有拿到确定的结果时：已经建好的文档的链接，或者 new 重新建")
    p.add_argument("--replace", action="store_true", help="放弃网页上的改动，整篇覆盖")
    p.add_argument("--apply", action="store_true")
    p = sub.add_parser("accept"); p.add_argument("id", help="没建工作项的任务的编号，比如 2101-3")
    p.add_argument("--result", required=True, help="通过 或 不通过"); p.add_argument("--note", help="一句话：不通过时写哪里不行")
    p.add_argument("--apply", action="store_true")
    p = sub.add_parser("attach"); p.add_argument("id"); p.add_argument("field"); p.add_argument("file")
    p.add_argument("--apply", action="store_true")
    p = sub.add_parser("page"); p.add_argument("id"); p.add_argument("file")
    p.add_argument("--field", help="这份材料说明的文档字段的名字")
    p.add_argument("--note", required=True, help="这一版写了什么，记进交接记录")
    p.add_argument("--doc", help="上次建文档没有拿到确定的结果时：已经建好的文档的链接，或者 new 重新建")
    p.add_argument("--replace", action="store_true", help="放弃网页上的改动，整篇覆盖")
    p.add_argument("--apply", action="store_true")
    p = sub.add_parser("revise"); p.add_argument("id"); p.add_argument("draft")
    p.add_argument("--note", required=True, help="这一版改了什么，记进交接记录")
    p.add_argument("--replace", action="store_true", help="主文档开头在网页上被改过也覆盖")
    p.add_argument("--apply", action="store_true")
    for name in ("status-block", "append"):
        p = sub.add_parser(name); p.add_argument("id"); p.add_argument("--file", required=True); p.add_argument("--apply", action="store_true")
    p = sub.add_parser("relink"); p.add_argument("id"); p.add_argument("--apply", action="store_true")
    p = sub.add_parser("brief"); p.add_argument("file", help="简版决策的草稿路径；--words 和 --package 也可以写它上传以后的文档链接")
    p.add_argument("--doc", help="上次建文档没有拿到确定的结果时：已经建好的文档的链接，或者 new 重新建")
    p.add_argument("--words", help="研究员的原话：写回文档")
    p.add_argument("--promote", help="和 --words 一起用：是 或 否")
    p.add_argument("--package", action="store_true", help="生成升级用的决策包草稿")
    p.add_argument("--replace", action="store_true", help="放弃网页上的改动，整篇覆盖")
    p.add_argument("--apply", action="store_true")
    p = sub.add_parser("pull"); p.add_argument("ref", help="上传过的草稿路径，或者它的文档链接")
    p.add_argument("--apply", action="store_true")
    p = sub.add_parser("ensure-node"); p.add_argument("key"); p.add_argument("--apply", action="store_true")
    lessons.add_parser(sub)
    return core.run(ap, argv, run_command)


def run_command(lg, args):
    if args.cmd == "upload":
        upload(lg, args.draft, args.source, args.doc, args.replace)
    elif args.cmd == "pull":
        pull(lg, args.ref)
    elif args.cmd == "accept":
        accept(lg, args.id, args.result, args.note)
    elif args.cmd == "attach":
        attach(lg, args.id, args.field, args.file)
    elif args.cmd == "page":
        page(lg, args.id, args.file, args.note, args.field, args.doc, args.replace)
    elif args.cmd == "revise":
        revise(lg, args.id, args.draft, args.note, args.replace)
        if lg.mode == "apply" and core.receipt_of(lg, str(args.id).lstrip("#")).get("type") == "cross_request":
            print("跨序列需求：把这次修订告诉路由 %s 一声（修订的就是它的不用再说）。" % lg.spec.rules["naming"]["fixed_sessions"]["pmo-router"])
    elif args.cmd == "status-block":
        status_block(lg, args.id, args.file)
    elif args.cmd == "append":
        append(lg, args.id, args.file)
    elif args.cmd == "relink":
        relink(lg, args.id)
    elif args.cmd == "brief":
        brief(lg, args.file, args.doc, args.words, args.promote, args.package, args.replace)
    elif args.cmd == "lesson":
        lessons.run(lg, args)
    elif args.cmd == "ensure-node":
        if args.key == "all":
            ensure_all_nodes(lg)
        else:
            ensure_node(lg, args.key)


if __name__ == "__main__":
    sys.exit(main())
