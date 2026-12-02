#!/usr/bin/env python3
"""The project's 经验库 (1.1.9), run as `docs.py lesson <action>`: experience that a fact with evidence overturned
a decision, an estimate or an assumption, kept across research tasks and read before the next one is designed.

In the knowledge base, under the top-level node 经验库 (key lessons): that node's own document is the index; under
it 待审 and 否决 hold the candidates and the rejected ones of every sequence, and each sequence has its own
<序列名>经验库 once it has a lesson. A lesson is an entry: a level-2 heading "<编号> <标题>" and a table of two
columns, a field a row. The researcher passes or rejects a candidate in his own words ("通过" said outright, a
plain "好" does not count); the sequence's +1 writes his words down and the script moves the entry. Feishu is
the original: every write goes there first, and the local copy under .solo-lab/lessons/ is refreshed after it; when
Feishu cannot be read the local copy is shown, read only.

    lesson new [--seq S]                       a candidate draft from the template, in the caller's draft directory
    lesson propose <draft>                     the candidate appended to 待审 with its number
    lesson revise <ID> <draft>                 the candidate in 待审 replaced
    lesson source <ID> --text T [--from F]     an entry's 出处 written where it is (1.1.10), taken out of field F
    lesson decide <ID> --pass|--reject R --words W   the researcher's decision written down, the entry moved
    lesson withdraw <ID> --words W|--evidence E      a rejected one back to 待审
    lesson overturn <ID> --evidence E --words W      a lesson moved to 否决, 后来被推翻
    lesson show [--seq S] [--pending] [--rejected] [--index]   read; the local copy when Feishu cannot be read
    lesson list --pending                      the candidates waiting, from the local copy
    lesson refresh                             the index and the local copy rebuilt from Feishu

Every write runs inside the ledger's write lock (ledger_core.run holds it for --apply), so sessions wait for
each other. A new entry is appended; a moved one is read again from Feishu under the lock, written into its
target first and then deleted where it was, so a run that stopped between the two is finished by running it again.
"""
import datetime
import html
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import orgspec  # noqa: E402
import pool  # noqa: E402
import project_paths  # noqa: E402
import ledger_core as core  # noqa: E402

RUN = core.RUN
NODE = "lessons"
PENDING, REJECTED = "待审", "否决"
TEMPLATE = ".claude/solo-lab/templates/lesson.md"
TITLE_MARK = "经验候选："
SOURCE = "出处"
# 1.1.10 (problem 50, the researcher's ruling of 2026-12-01): where a lesson came from is a field of its own, written
# when it is proposed; the 审查记录 stays the script's. An entry written before has no 出处 row and is read as before.
FIELDS = ("适用场景", "触发词", "原来的预期", "推翻它的事实", "下次该问", "检查指南", "默认期望", "有效期", SOURCE)
EVIDENCE = ("原来的预期", "推翻它的事实", "下次该问")
REQUIRED = EVIDENCE + (SOURCE,)
SEQ, STATE, REASON, RECORD = "序列", "状态", "否决理由", "审查记录"
WAITING, NEEDS_EVIDENCE = "待审", "待补证据"
REASONS = ("信息量不够", "事实不对")
OVERTURNED = "后来被推翻"
PASSED = "通过"
INDEX_NOTE = "这一页由 docs.py 生成，改动和批注会被下次刷新冲掉。"
INTRO = {PENDING: "研究员在这里审经验候选：在条目上批注，或者在对话里说；明确说“通过”才进经验库。条目由 docs.py lesson 写，不手工增删条目。",
         REJECTED: "否决和后来被推翻的经验。研究员本人，或者写这条的 +1 带着新证据，可以把它撤回待审。条目由 docs.py lesson 写。"}
LIBRARY_INTRO = "研究员审过、说了“通过”的经验。条目由 docs.py lesson 写，不手工增删条目。"
# What a fact with evidence names: a link, a path, a work item.
EVIDENCE_MARK = re.compile(r"https?://\S+|#?\d{6,}|[\w.-]+/[\w./-]+|[\w-]+\.(?:md|py|json|jsonl|txt|csv|log|ya?ml|ipynb|sh|tsv)\b")
HEADING = re.compile(r'<h2\b[^>]*\bid="([^"]+)"[^>]*>((?:(?!</h2>).)*)</h2>', re.S)
TABLE_NEXT = re.compile(r'\s*<table\b[^>]*\bid="([^"]+)"[^>]*>(.*?)</table>', re.S)
ID = re.compile(r"^([A-Za-z]+)-E(\d{2,})(?![\w-])")


# ------------------------------------------------------------- places
def local_dir(lg):
    return os.path.join(lg.root, project_paths.HOME, "lessons")


def state_path(lg):
    return os.path.join(lg.root, project_paths.HOME, "lessons", "lessons.json")


def load_state(lg):
    st = core.load_json(state_path(lg), {})
    st = st if isinstance(st, dict) else {}
    for key in ("docs", "next", "entries", "drafts"):
        st.setdefault(key, {})
    return st


def save_state(lg, st):
    if lg.mode != "apply":
        return
    os.makedirs(local_dir(lg), exist_ok=True)
    st["refreshed_at"] = core.now()
    core.save_json(state_path(lg), st)


def library(lg, seq):
    return "%s经验库" % lg.spec.term("seq", seq)


def receipt_file(lg, name):
    return os.path.join(core.sent_dir(lg), "lesson-%s.json" % core.safe_name(name))


def doc_url(lg, name):
    """The /wiki/ link of one of the documents under 经验库, from its receipt; None before it is created."""
    rec = core.load_json(receipt_file(lg, name), {})
    return rec.get("doc") if isinstance(rec, dict) else None


def index_url(lg):
    node = (lg.nodes.get(NODE) or {}).get("node_token")
    if not node:
        raise core.LedgerError("ids.json 里没有知识库节点“%s”：请书记员运行 %sdocs.py ensure-node %s --apply" % (
            lg.spec.term("node", NODE), RUN, NODE))
    return lg.wiki_url(node)


def ensure_doc(lg, name, intro):
    """The link of a document under 经验库, created the first time it is needed; its receipt keeps the link, so
    the guard knows it for the knowledge base's."""
    url = doc_url(lg, name)
    if url:
        return url
    parent = (lg.nodes.get(NODE) or {}).get("node_token")
    if not parent:
        index_url(lg)                                    # says what to do
    path = receipt_file(lg, name)

    def created(docx):
        if lg.mode == "apply":
            os.makedirs(core.sent_dir(lg), exist_ok=True)
            core.save_json(path, {"docx": docx, "title": name, "parent": parent, "type": "lesson", "status": "creating", "at": core.now()})
    rec = core.load_json(path, {}) if os.path.exists(path) else {}
    if rec.get("docx") and not rec.get("doc"):          # created last time, its node not looked up yet
        given = str(rec["docx"])
        url = lg.doc_link(docx=given) if given.startswith("http") else lg.doc_link(doc_id=given)
    else:
        url = lg.create_doc(parent, name, intro + "\n", created=created)
    if lg.mode == "apply":
        rec = core.load_json(path, {}) or {}
        rec.update(doc=url, title=name, parent=parent, type="lesson", status="uploaded", by=(lg.caller or {}).get("name") or core.RESEARCHER,
                   updated_at=core.now())
        core.save_json(path, rec)
        print("建了文档“%s”（挂在“%s”节点下）：%s" % (name, lg.spec.term("node", NODE), url))
    return url


# ------------------------------------------------------------- entries
def cell_text(cell):
    """A table cell of a document's XML as text: a link as its address, paragraphs and breaks as ；."""
    cell = re.sub(r'<a\b[^>]*\bhref="([^"]*)"[^>]*>(.*?)</a>', lambda m: m.group(1) if re.sub(r"<[^>]+>", "", m.group(2)).strip() in ("", m.group(1))
                  else "%s（%s）" % (re.sub(r"<[^>]+>", "", m.group(2)), m.group(1)), cell, flags=re.S)
    cell = re.sub(r"</p>\s*<p\b[^>]*>|<br\s*/?>", "；", cell)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", cell)).split())


def table_rows(inner):
    """[(field, value)] of an entry's table: the XML a document reads as, or the Markdown it was written in."""
    if "<tr" in inner:
        rows = [[cell_text(c) for c in re.findall(r"<t[hd]\b[^>]*>(.*?)</t[hd]>", tr, re.S)] for tr in re.findall(r"<tr\b.*?</tr>", inner, re.S)]
    else:
        rows = []
        for line in html.unescape(re.sub(r"<[^>]+>", "\n", inner)).splitlines():
            line = line.strip()
            if line.startswith("|") and not re.fullmatch(r"\|[\s:|-]*\|?", line):
                rows.append([c.strip() for c in line.strip("|").split("|")])
    return [(r[0], r[1] if len(r) > 1 else "") for r in rows if r and r[0] and r[0] != "字段"]


def entries(xml):
    """The entries of a document as it reads: [{id, title, fields, blocks}] in their order. A heading with a number
    that is not followed by its table at once (something written between them on the web) comes back with
    broken set and no fields: what moves or replaces it stops there rather than guess where the entry ends."""
    out, xml = [], xml or ""
    for h in HEADING.finditer(xml):
        text = " ".join(html.unescape(re.sub(r"<[^>]+>", "", h.group(2))).split())
        m = ID.match(text)
        if not m:
            continue
        t = TABLE_NEXT.match(xml, h.end())
        entry = {"id": m.group(0), "title": text[m.end():].strip(), "fields": dict(table_rows(t.group(2))) if t else {},
                 "blocks": (h.group(1), t.group(1)) if t else (h.group(1),)}
        if not t:
            entry["broken"] = True
        out.append(entry)
    return out


def whole(entry, name):
    """Stop when an entry cannot be told apart from what is around it."""
    if entry.get("broken"):
        raise core.LedgerError("“%s”里 %s 的标题下面紧跟的不是它的表格（多半是在网页上加了内容）：把标题和表格之间的内容挪到别处，再重跑；脚本不猜条目到哪里为止" % (
            name, entry["id"]))
    return entry


def cell(text):
    return " ".join(str(text or "").split()).replace("|", "｜") or orgspec.NOTHING


def entry_markdown(ident, title, fields, order):
    lines = ["## %s %s" % (ident, title), "", "| 字段 | 内容 |", "| --- | --- |"]
    lines += ["| %s | %s |" % (key, cell(fields.get(key))) for key in order]
    return "\n".join(lines) + "\n"


def order_of(name):
    if name == PENDING:
        return (SEQ, STATE) + FIELDS + (RECORD,)
    if name == REJECTED:
        return (SEQ,) + FIELDS + (REASON, RECORD)
    return FIELDS + (RECORD,)


def read(lg, url):
    """The entries of a document under 经验库, read from Feishu; None for a document still to be created."""
    if not url or not re.match(r"https?://", url):
        return None
    data = lg.lark("docs", "+fetch", "--doc", url, "--detail", "with-ids")
    return entries(core.doc_content(data)) if data is not None else []


def find(found, ident):
    return next((e for e in found or [] if e["id"] == ident), None)


def seq_of_id(lg, ident):
    m = ID.match(ident or "")
    by = {abbrev.lower(): s for s, _, abbrev in lg.spec.sequences()}
    seq = by.get(m.group(1).lower()) if m else None
    if not seq:
        raise core.LedgerError("编号 %s 不对：写成 <序列简写>-E<两位序号>，比如 Alg-E01" % ident)
    return seq


def record_line(lg, what):
    return "%s %s：%s" % (core.now()[:10], (lg.caller or {}).get("name") or core.RESEARCHER, what)


def with_record(fields, line):
    old = fields.get(RECORD) or ""
    return "；".join(x for x in (old if old != orgspec.NOTHING else "", line) if x)


# ------------------------------------------------------------- drafts
def read_draft(lg, path):
    """(sequence, title, fields, missing evidence) of a candidate draft, held against the template."""
    full = core.find_file(lg, path)
    if not full:
        raise core.LedgerError("找不到草稿 %s：先运行 %sdocs.py lesson new --apply 生成一份" % (path, RUN))
    text = core.read_text_file(lg, full)
    rel = os.path.relpath(full, lg.root)
    title = core.title_of(text)
    problems = []
    if not title.startswith(TITLE_MARK) or orgspec.empty_text(title[len(TITLE_MARK):]):
        problems.append("第一行写标题：`# %s<一句话说清是什么坑>`" % TITLE_MARK)
    title = title[len(TITLE_MARK):].strip()
    fields, missing = {}, []
    for name in FIELDS:
        sec = orgspec.section_of(text, name)
        if sec is None and name == SOURCE:            # a draft from the 1.1.9 template: 出处 still to be written
            missing.append(name)
            fields[name] = ""
            continue
        if sec is None:
            problems.append("缺栏目“%s”" % name)
            continue
        value = " ".join(sec.split())
        if orgspec.empty_text(value):
            if name in REQUIRED:
                missing.append(name)
                value = ""
            else:
                problems.append("栏目“%s”还是模板里的提示：填好，或者写“%s”" % (name, orgspec.NOTHING))
        fields[name] = value
    extra = [h for h in orgspec.headings(text) if h not in FIELDS]
    if extra:
        problems.append("模板里没有栏目“%s”：一条只讲一个坑，不临时加栏目" % "”“".join(extra))
    fact = fields.get("推翻它的事实") or ""
    if fact and not EVIDENCE_MARK.search(fact):
        missing.append("推翻它的事实里的证据（链接、文件路径或工作项 ID）")
    if problems:
        raise core.LedgerError("经验候选 %s 和模板对不上（模板在 %s）：\n- %s" % (rel, TEMPLATE, "\n- ".join(problems)))
    seq_word = (core.header_of(text).get(SEQ) or "").strip()
    seq = core.sequence_id(lg, seq_word) if seq_word and not orgspec.placeholder(seq_word) else None
    return rel, seq, title, fields, missing


def leads(lg):
    return tuple(role for s, _, _ in lg.spec.sequences() for role, rank in lg.spec.roles_of(s) if rank == 1)


def is_entry(lg):
    return (lg.caller or {}).get("role") == lg.spec.rules["entry"]["role"]


def new(lg, seq=None):
    """A candidate draft from the template in the caller's draft directory; nothing is written to Feishu."""
    core.must_be(lg, "提经验候选", roles=leads(lg) + (lg.spec.rules["entry"]["role"],),
                 why="经验候选由各序列的 +1 和入口提；+0 有经验写进交付包的偏差，由本序列 +1 去提")
    me = lg.caller or {}
    seq = core.sequence_id(lg, seq) if seq else (me.get("sequence") if not is_entry(lg) else None)
    if not seq:
        raise core.LedgerError("--seq 写这条经验归哪个序列（标识或中文名，比如 alg 或 算法）")
    mine = me.get("sequence") or "pmo"
    folder = os.path.join(lg.root, project_paths.HOME, "packages", "drafts", mine)
    day = core.now()[:10].replace("-", "")
    n = 1
    while os.path.exists(os.path.join(folder, "%s-经验候选-%d.md" % (day, n))):
        n += 1
    target = os.path.join(folder, "%s-经验候选-%d.md" % (day, n))
    with open(os.path.join(project_paths.runtime_dir(lg.root), "templates", "lesson.md"), encoding="utf-8") as f:
        block = re.search(r"```markdown\n(.*?)\n```", f.read(), re.S)
    if not block:
        raise core.LedgerError("%s 里没有模板：请研究员重跑 init --apply" % TEMPLATE)
    text = block.group(1).replace("<序列>", lg.spec.term("seq", seq)).replace("<提出的会话>", me.get("name") or core.RESEARCHER) + "\n"
    rel = os.path.relpath(target, lg.root)
    if lg.mode == "apply":
        os.makedirs(folder, exist_ok=True)
        with open(target, "w", encoding="utf-8") as f:
            f.write(text)
        print("经验候选草稿：%s\n照里面的说明填好，再运行 %sdocs.py lesson propose %s --apply" % (rel, RUN, rel))
    else:
        print("预览：会生成经验候选草稿 %s（归%s）。加 --apply 生成。" % (rel, lg.spec.term("seq", seq)))
    return rel


def inbox(lg, role, text):
    """A line for a session's inbox: by role, for the roles that have one session."""
    if lg.mode != "apply":
        print("预览：会给 %s 的收件箱留言：%s" % (role, text))
        return
    me, origin = (lg.caller, lg.origin)
    pool.append_inbox(lg.root, role, {"id": os.urandom(6).hex(), "ts": pool.stamp(), "from": pool.sender_label(me, origin),
                                      "text": text, "read": False})


def lead_role(lg, seq):
    return next(role for role, rank in lg.spec.roles_of(seq) if rank == 1)


def tell_entry(lg, ident, title, seq, url):
    inbox(lg, lg.spec.rules["entry"]["role"], "新经验候选 %s“%s”（%s），提研究员一次：%s。研究员说了“通过”或否决，把原话交给路由，转给%s +1 运行 docs.py lesson decide。" % (
        ident, title, lg.spec.term("seq", seq), url, lg.spec.term("seq", seq)))


def next_number(lg, st, seq, *found):
    abbrev = lg.spec.term("abbrev", seq)
    seen = [int(m.group(2)) for doc in found for e in doc or [] for m in [ID.match(e["id"])] if m and m.group(1).lower() == abbrev.lower()]
    n = max([int(st["next"].get(seq) or 1)] + [x + 1 for x in seen])
    return "%s-E%02d" % (abbrev, n), n


def propose(lg, path):
    """Append a candidate to 待审 with its number. A +1's must carry the three: where the expectation came from,
    the fact with its evidence, the question to ask next time; the entry's goes in without them, 待补证据, and the
    sequence's +1 is asked to fill them in."""
    rel, seq, title, fields, missing = read_draft(lg, path)
    me = lg.caller or {}
    entry = is_entry(lg)
    seq = seq or (me.get("sequence") if not entry else None)
    if not seq:
        raise core.LedgerError("草稿的“- %s：”一行写这条经验归哪个序列：入口提的要写明" % SEQ)
    core.must_be(lg, "提这条经验候选", roles=(lg.spec.rules["entry"]["role"],), seq=seq,
                 why="归%s的候选由%s +1 提；入口提的写明序列" % (lg.spec.term("seq", seq), lg.spec.term("seq", seq)))
    if missing and not entry:
        raise core.LedgerError("这条候选缺：%s。原来的预期写明谁在哪份文档里怎么以为的，推翻它的事实附证据链接、文件路径或工作项 ID，下次该问写成一句问题，"
                               "“出处”写这条经验从哪来（哪条任务、哪次对话；从别处迁来的写原编号和来历）；补齐了再提。" % "、".join(missing))
    st = load_state(lg)
    if rel in st["drafts"]:
        raise core.LedgerError("草稿 %s 已经提过，是 %s：要改它，运行 %sdocs.py lesson revise %s %s --apply" % (rel, st["drafts"][rel], RUN, st["drafts"][rel], rel))
    pending_url = ensure_doc(lg, PENDING, INTRO[PENDING])
    pending = read(lg, pending_url)
    same = next((e for e in pending or [] if e["title"] == title and e["fields"].get(SEQ) == lg.spec.term("seq", seq)), None)
    if same:                                         # a write that timed out may have gone in: no second number for it
        raise core.LedgerError("待审里已经有同名的 %s“%s”：多半是上次已经写进去了。核对以后用 %sdocs.py lesson revise %s %s --apply 改它，不再提一次" % (
            same["id"], title, RUN, same["id"], rel))
    ident, n = next_number(lg, st, seq, pending, read(lg, doc_url(lg, REJECTED)), read(lg, doc_url(lg, library(lg, seq))))
    status = NEEDS_EVIDENCE if missing else WAITING
    body = dict(fields, **{SEQ: lg.spec.term("seq", seq), STATE: status, RECORD: record_line(lg, "提出")})
    lg.lark("docs", "+update", "--doc", pending_url, "--command", "append", "--doc-format", "markdown", "--content", "-", write=True,
            stdin="\n" + entry_markdown(ident, title, body, order_of(PENDING)))
    if lg.mode == "apply":
        st["next"][seq] = n + 1
        st["drafts"][rel] = ident
        st["entries"][ident] = {"seq": seq, "title": title, "where": PENDING, "status": status, "by": me.get("name") or core.RESEARCHER, "draft": rel}
        save_state(lg, st)
        print("已提经验候选 %s“%s”，在待审里：%s" % (ident, title, pending_url))
    else:
        print("预览：会把经验候选 %s“%s”（%s）追加进待审：%s" % (ident, title, status, pending_url))
    done = lg.mode == "apply"                         # 1.1.10 (problem 51): a preview says what it would do
    if missing:
        inbox(lg, lead_role(lg, seq), "经验候选 %s“%s”缺证据：%s。请补齐，再运行 docs.py lesson revise %s <草稿> --apply；补齐以前不交研究员审。" % (
            ident, title, "、".join(missing), ident))
        print("缺证据，状态是“%s”：%s%s +1 补齐，补齐以前不交研究员审。" % (NEEDS_EVIDENCE, "已请" if done else "会请", lg.spec.term("seq", seq)))
    else:
        tell_entry(lg, ident, title, seq, pending_url)
        print("%s入口：它提研究员一次。研究员说了“%s”或否决，%s +1 运行 %sdocs.py lesson decide %s --pass|--reject <理由> --words '<原话>' --apply" % (
            "已告诉" if done else "会告诉", PASSED, lg.spec.term("seq", seq), RUN, ident))
    refresh_local(lg, [PENDING])
    return ident


def revise(lg, ident, path):
    """Replace a candidate in 待审 with the draft: a +1 fills in the evidence the entry's lacked."""
    seq = seq_of_id(lg, ident)
    st = load_state(lg)
    by = (st["entries"].get(ident) or {}).get("by")
    core.must_be(lg, "改经验候选 %s" % ident, names=[by] if by and by != core.RESEARCHER else [], seq=seq,
                 why="由提它的会话或%s +1 来改" % lg.spec.term("seq", seq))
    url = doc_url(lg, PENDING)
    hit = find(read(lg, url), ident)
    if not hit:
        raise core.LedgerError("待审里没有 %s：只有待审的候选能改；正式经验库和否决那份里的条目不用 revise 改" % ident)
    whole(hit, PENDING)
    rel, _, title, fields, missing = read_draft(lg, path)
    was = hit["fields"].get(STATE)
    if missing and not is_entry(lg):
        raise core.LedgerError("这一版还缺：%s。补齐了再改。" % "、".join(missing))
    status = NEEDS_EVIDENCE if missing else WAITING
    body = dict(fields, **{SEQ: hit["fields"].get(SEQ) or lg.spec.term("seq", seq), STATE: status,
                           RECORD: with_record(hit["fields"], record_line(lg, "修订"))})
    h_id, t_id = hit["blocks"]
    lg.lark("docs", "+update", "--doc", url, "--command", "block_replace", "--start-block-id", h_id, "--end-block-id", t_id,
            "--doc-format", "markdown", "--content", "-", write=True, stdin=entry_markdown(ident, title, body, order_of(PENDING)))
    if lg.mode == "apply":
        st["entries"].setdefault(ident, {}).update(title=title, status=status, where=PENDING, seq=seq)
        save_state(lg, st)
    print(("已改 %s，状态“%s”：%s" if lg.mode == "apply" else "预览：会把待审里的 %s 换成草稿这一版，状态“%s”：%s") % (ident, status, url))
    if was == NEEDS_EVIDENCE and status == WAITING:
        tell_entry(lg, ident, title, seq, url)
        print("证据补齐了：%s入口，它提研究员一次。" % ("已告诉" if lg.mode == "apply" else "会告诉"))
    refresh_local(lg, [PENDING])
    return ident


def where_is(lg, ident, seq):
    """(document name, its link, the entry) for an entry wherever it is: 待审, the sequence's 经验库 or 否决."""
    for name in (PENDING, library(lg, seq), REJECTED):
        url = doc_url(lg, name)
        hit = find(read(lg, url), ident)
        if hit:
            return name, url, whole(hit, name)
    raise core.LedgerError("待审、%s和否决里都没有 %s：先用 %sdocs.py lesson show --pending、--rejected 或 --seq <序列> 看看" % (
        library(lg, seq), ident, RUN))


def write_source(lg, ident, text, take_from=None):
    """Write an entry's 出处 where it is. An entry proposed before 1.1.10 had no such field, and its source was written
    into another one: --from names that field, and the same text is taken out of it. Where a lesson came from is
    no judgment of the researcher's, so his words are not asked for; the 审查记录 says 补出处."""
    seq = seq_of_id(lg, ident)
    st = load_state(lg)
    by = (st["entries"].get(ident) or {}).get("by")
    core.must_be(lg, "补 %s 的出处" % ident, names=[by] if by and by != core.RESEARCHER else [], seq=seq,
                 why="由提它的会话或%s +1 来补" % lg.spec.term("seq", seq))
    text = " ".join((text or "").split())
    if orgspec.empty_text(text):
        raise core.LedgerError("--text 写这条经验从哪来：哪条任务、哪次对话；从别处迁来的写原编号和来历")
    if take_from and take_from not in FIELDS or take_from == SOURCE:
        raise core.LedgerError("--from 写出处原来写在哪个字段：%s" % "、".join(f for f in FIELDS if f != SOURCE))
    name, url, hit = where_is(lg, ident, seq)
    fields = dict(hit["fields"])
    if take_from:
        old = fields.get(take_from) or ""
        if text not in old:
            raise core.LedgerError("%s 的“%s”里没有这段文字：--text 照它原样写（多出来的空白不算），或者不写 --from" % (ident, take_from))
        fields[take_from] = re.sub(r"^[\s；;。，,]+|[\s；;，,]+$", "", old.replace(text, "", 1)) or orgspec.NOTHING
    fields[SOURCE] = text
    fields[RECORD] = with_record(fields, record_line(lg, "补出处"))
    ready = name == PENDING and fields.get(STATE) == NEEDS_EVIDENCE and not [
        f for f in REQUIRED if orgspec.empty_text(fields.get(f) or "")] and EVIDENCE_MARK.search(fields.get("推翻它的事实") or "")
    if ready:
        fields[STATE] = WAITING                       # the source was all it lacked
    h_id, t_id = hit["blocks"]
    lg.lark("docs", "+update", "--doc", url, "--command", "block_replace", "--start-block-id", h_id, "--end-block-id", t_id,
            "--doc-format", "markdown", "--content", "-", write=True, stdin=entry_markdown(ident, hit["title"], fields, order_of(name)))
    print(("已补 %s 的出处（在“%s”里）%s：%s" if lg.mode == "apply" else "预览：会补 %s 的出处（在“%s”里）%s：%s") % (
        ident, name, "，从“%s”里挪出来" % take_from if take_from else "", url))
    if ready:
        tell_entry(lg, ident, hit["title"], seq, url)
        print("证据齐了，状态改成“%s”：%s入口，它提研究员一次。" % (WAITING, "已告诉" if lg.mode == "apply" else "会告诉"))
    refresh_local(lg, [name])
    return ident


def move(lg, ident, source, target, change, line):
    """Move an entry from one document under 经验库 to another, as it reads on Feishu now: written into the
    target first (unless a run that stopped did that already: the target holds it with this very record line),
    then deleted where it was. change(fields) gives the target's fields. Returns (title, the target's link)."""
    src_url = doc_url(lg, source)
    hit = find(read(lg, src_url), ident)
    there = find(read(lg, doc_url(lg, target)), ident)
    if not hit:
        if there and line in (there["fields"].get(RECORD) or "") and not (source == PENDING and find(read(lg, doc_url(lg, PENDING)), ident)):
            print("%s 已经在“%s”里了（上次挪到一半），这次不再写。" % (ident, target))
            return there["title"], doc_url(lg, target)
        raise core.LedgerError("“%s”里没有 %s%s：先用 %sdocs.py lesson show --pending、--rejected 或 --seq <序列> 看它在哪" % (
            source, ident, "，它在“%s”里" % target if there else "", RUN))
    whole(hit, source)
    if there:
        whole(there, target)
    dst_url = ensure_doc(lg, target, INTRO.get(target, LIBRARY_INTRO))
    missing = [k for k in FIELDS if k not in hit["fields"] and k != SOURCE]
    if missing:
        raise core.LedgerError("“%s”里 %s 的表格认不出字段（缺%s）：多半是在网页上改过表格。照模板把它的表格改回一个字段一行，再重跑；脚本不猜" % (
            source, ident, "、".join(missing)))
    fields = change(dict(hit["fields"]))
    if not there:
        lg.lark("docs", "+update", "--doc", dst_url, "--command", "append", "--doc-format", "markdown", "--content", "-", write=True,
                stdin="\n" + entry_markdown(ident, hit["title"], fields, order_of(target)))
    lg.lark("docs", "+update", "--doc", src_url, "--command", "block_delete", "--block-id", ",".join(hit["blocks"]), write=True)
    return hit["title"], dst_url


def decide(lg, ident, passed=False, reject=None, words=None):
    """The researcher's decision on a candidate, in his words: passed, it moves into its sequence's 经验库 and
    the index is refreshed; rejected, into 否决 with the reason."""
    seq = seq_of_id(lg, ident)
    core.must_be(lg, "记研究员对 %s 的决定" % ident, seq=seq, why="由%s +1 照研究员的原话记" % lg.spec.term("seq", seq))
    said = " ".join((words or "").split())
    if passed == bool(reject):
        raise core.LedgerError("写 --pass，或者 --reject %s" % "|".join(REASONS))
    if not said:
        raise core.LedgerError("--words 写研究员的原话，照抄，不改写")
    if passed and (PASSED not in said or re.search(r"[不没未别][^，。；,;\s]{0,2}%s" % PASSED, said)):
        raise core.LedgerError("原话里没有说“%s”：笼统说“好”不算，“不通过”是否决，请研究员明确说一句" % PASSED)
    if reject and reject not in REASONS:
        raise core.LedgerError("否决的理由写 %s 之一；后来被推翻的用 docs.py lesson overturn" % "、".join(REASONS))
    hit = find(read(lg, doc_url(lg, PENDING)), ident)
    if hit and hit["fields"].get(STATE) == NEEDS_EVIDENCE:
        raise core.LedgerError("%s 的证据还没补齐（状态“%s”）：%s +1 先用 docs.py lesson revise 补齐，再交研究员审" % (ident, NEEDS_EVIDENCE, lg.spec.term("seq", seq)))
    line = record_line(lg, "研究员说“%s”，%s" % (said, "通过" if passed else "否决（%s）" % reject))
    target = library(lg, seq) if passed else REJECTED

    def change(fields):
        fields.pop(STATE, None)
        fields[RECORD] = with_record(fields, line)
        if not passed:
            fields[REASON] = reject
        return fields
    title, url = move(lg, ident, PENDING, target, change, line)
    after(lg, ident, seq, target, title, [PENDING, target], index=passed)
    print(("%s“%s”%s，挪进“%s”：%s" if lg.mode == "apply" else "预览：%s“%s”会%s，挪进“%s”：%s") % (
        ident, title, "通过" if passed else "否决", target, url))
    return url


def withdraw(lg, ident, words=None, evidence=None):
    """A rejected one back to 待审: the researcher's own session, the sequence's +1 with his words, or the +1
    that wrote it with new evidence. It needs his "通过" again."""
    seq = seq_of_id(lg, ident)
    st = load_state(lg)
    by = (st["entries"].get(ident) or {}).get("by")
    me = lg.caller or {}
    if not (words or evidence):
        raise core.LedgerError("写 --words '<研究员的原话>'，或者写这条的 +1 带新证据 --evidence <链接或路径>")
    author = by if by and core.seq_of_session(lg, by) == seq and not by.startswith(lg.spec.rules["naming"]["fixed_sessions"]["pmo-p1"]) else None
    if me and not words and not (author and core.same_session(me.get("name"), author)):
        raise core.LedgerError("（%s）只带新证据不能撤回 %s：%s；要带研究员的原话（--words）" % (
            me.get("name"), ident, "只有写这条的 %s 能" % author if author else "这条不是%s +1 写的" % lg.spec.term("seq", seq)))
    core.must_be(lg, "撤回 %s" % ident, seq=seq, why="由研究员本人，或者%s +1 来撤回" % lg.spec.term("seq", seq))
    what = "撤回：研究员说“%s”" % " ".join(words.split()) if words else "撤回：新证据 %s" % evidence
    line = record_line(lg, what)

    def change(fields):
        fields.pop(REASON, None)
        fields[STATE] = WAITING
        fields[RECORD] = with_record(fields, line)
        return fields
    title, url = move(lg, ident, REJECTED, PENDING, change, line)
    tell_entry(lg, ident, title, seq, url)
    after(lg, ident, seq, PENDING, title, [REJECTED, PENDING])
    print(("%s“%s”撤回到待审，研究员再说一次“%s”才进经验库：%s" if lg.mode == "apply" else "预览：%s“%s”会撤回到待审（要研究员再说一次“%s”）：%s") % (
        ident, title, PASSED, url))
    return url


def overturn(lg, ident, evidence=None, words=None):
    """A lesson later shown wrong or out of date moves to 否决, 后来被推翻, with the evidence and the
    researcher's confirmation; the index is refreshed."""
    seq = seq_of_id(lg, ident)
    core.must_be(lg, "推翻 %s" % ident, seq=seq, why="由%s +1 带研究员确认的原话来推翻" % lg.spec.term("seq", seq))
    if not (evidence or "").strip() or not " ".join((words or "").split()):
        raise core.LedgerError("推翻要两样：--evidence <证据链接或路径>，--words '<研究员确认的原话>'")
    line = record_line(lg, "推翻：证据 %s；研究员说“%s”" % (evidence.strip(), " ".join(words.split())))
    cn = lg.spec.term("seq", seq)

    def change(fields):
        fields[SEQ] = cn
        fields[REASON] = OVERTURNED
        fields[RECORD] = with_record(fields, line)
        return fields
    title, url = move(lg, ident, library(lg, seq), REJECTED, change, line)
    after(lg, ident, seq, REJECTED, title, [library(lg, seq), REJECTED], index=True)
    print(("%s“%s”推翻了，挪进否决：%s" if lg.mode == "apply" else "预览：%s“%s”会推翻，挪进否决：%s") % (ident, title, url))
    return url


def after(lg, ident, seq, where, title, touched, index=False):
    if lg.mode != "apply":
        return
    st = load_state(lg)
    st["entries"].setdefault(ident, {}).update(seq=seq, title=title, where=where, status=WAITING if where == PENDING else None)
    save_state(lg, st)
    if index:
        try:
            write_index(lg)
        except core.LedgerError as e:                  # the entry has moved: what is left is the index, and refresh redoes it
            print("提醒：条目已经挪好，索引没刷新（%s）：运行 %sdocs.py lesson refresh --apply" % (str(e).splitlines()[0], RUN))
    refresh_local(lg, touched + (["索引"] if index else []))


# ------------------------------------------------------------- index and local copy
def libraries(lg):
    """{sequence: link} of the sequences' 经验库 that exist."""
    out = {}
    for s, _, _ in lg.spec.sequences():
        url = doc_url(lg, library(lg, s))
        if url:
            out[s] = url
    return out


def index_rows(lg):
    rows = []
    for s, url in libraries(lg).items():
        for e in read(lg, url) or []:
            rows.append((lg.spec.term("seq", s), e["id"], e["title"], e["fields"].get("触发词"), e["fields"].get("下次该问"), url))
    return rows


def index_text(rows):
    lines = [INDEX_NOTE, ""]
    if not rows:
        return "\n".join(lines + ["还没有研究员审过的经验。"]) + "\n"
    lines += ["| 序列 | 编号 | 标题 | 触发词 | 下次该问 | 所在文档 |", "| --- | --- | --- | --- | --- | --- |"]
    lines += ["| %s |" % " | ".join(cell(x) for x in row) for row in rows]
    return "\n".join(lines) + "\n"


def write_index(lg):
    """The index, the 经验库 node's own document, written anew from the sequences' 经验库."""
    text = index_text(index_rows(lg))
    lg.lark("docs", "+update", "--doc", index_url(lg), "--command", "overwrite", "--doc-format", "markdown", "--content", "-", write=True, stdin=text)
    return text


def local_text(name, url, found):
    lines = ["# %s" % name, "", "飞书原文：%s" % (url or "还没建"), ""]
    for e in found or []:
        lines.append(entry_markdown(e["id"], e["title"], e["fields"], [k for k in e["fields"]]))
    return "\n".join(lines) + "\n"


def refresh_local(lg, names):
    """Read the documents named back from Feishu into .solo-lab/lessons/; the pending ones' numbers and titles go
    into lessons.json, which `lesson list --pending` and query queue read."""
    if lg.mode != "apply":
        return
    try:
        copy_local(lg, names)
    except core.LedgerError as e:                      # Feishu holds what was written; the local copy catches up later
        print("提醒：飞书已经写好，本地副本没刷新（%s）：运行 %sdocs.py lesson refresh --apply" % (str(e).splitlines()[0], RUN))


def copy_local(lg, names):
    os.makedirs(local_dir(lg), exist_ok=True)
    st = load_state(lg)
    for name in dict.fromkeys(names):
        if name == "索引":
            text = "# 经验库索引\n\n飞书原文：%s\n\n%s" % (index_url(lg), index_text(index_rows(lg)))
        else:
            url = doc_url(lg, name)
            found = read(lg, url) or []
            text = local_text(name, url, found)
            st["docs"][name] = url
            if name == PENDING:
                st["pending"] = [{"id": e["id"], "title": e["title"], "seq": e["fields"].get(SEQ), "status": e["fields"].get(STATE)} for e in found]
        with open(os.path.join(lg.root, project_paths.HOME, "lessons", "%s.md" % name), "w", encoding="utf-8") as f:
            f.write(text)
    save_state(lg, st)


def refresh(lg):
    """Rebuild the index and the local copy from Feishu: after the researcher edited a document by hand."""
    core.must_be(lg, "刷新经验库", any_claim=True, why="有认领的会话和研究员能刷新")
    write_index(lg)
    names = [n for n in (PENDING, REJECTED) if doc_url(lg, n)] + [library(lg, s) for s in libraries(lg)] + ["索引"]
    refresh_local(lg, names)
    print(("已刷新经验库的索引和本地副本（%s）。" if lg.mode == "apply" else "预览：会重写索引，并把 %s 读回本地副本。") % "、".join(names))


def comments(lg, url):
    """The researcher's comments on a document, as lines: what they hang on and what they say."""
    try:
        data = lg.lark("drive", "+list-comments", "--url", url, "--solved-status", "all", "--as", "user")
    except core.LedgerError as e:
        return ["读不了批注（%s）：到网页上看" % str(e).splitlines()[0]]
    out = []
    for c in core._walk(data) if data else []:
        quote = c.get("quote")
        replies = [r for r in core._walk(c.get("reply_list") or c.get("replies") or []) if isinstance(r, dict) and r.get("content")]
        if quote is None or not replies:
            continue
        said = " ".join(" ".join(str(core._find(r.get("content"), ("text",)) or r.get("content")).split()) for r in replies)
        out.append("批注“%s”：%s" % (" ".join(str(quote).split())[:60], said[:200]))
    return out


def show(lg, seq=None, pending=False, rejected=False, index=False):
    """Print the documents asked for, read from Feishu; when Feishu cannot be read, the local copy, said so."""
    seq = core.sequence_id(lg, seq) if seq else None
    if index:
        names = ["索引"]
    elif pending:
        names = [PENDING]
    elif rejected:
        names = [REJECTED]
    else:
        seq = seq or (lg.caller or {}).get("sequence")
        names = [library(lg, seq)] if seq else [library(lg, s) for s in libraries(lg)] or ["索引"]
    for name in names:
        try:
            if name == "索引":
                print("# 经验库索引\n\n飞书原文：%s\n\n%s" % (index_url(lg), index_text(index_rows(lg)).rstrip()))
                continue
            url = doc_url(lg, name)
            if not url:
                print("“%s”还没建：还没有这样的条目。" % name)
                continue
            found = [e for e in read(lg, url) or [] if not seq or name != PENDING or e["fields"].get(SEQ) == lg.spec.term("seq", seq)]
            print(local_text(name, url, found).rstrip())
            if name == PENDING:
                for line in comments(lg, url):
                    print("- " + line)
        except core.LedgerError as e:
            path = os.path.join(lg.root, project_paths.HOME, "lessons", "%s.md" % name)
            if not os.path.isfile(path):
                raise core.LedgerError("读不了飞书（%s），本地也没有“%s”的副本" % (e, name))
            st = load_state(lg)
            print("这是 %s 的本地副本，只读（读不了飞书：%s）。\n" % (st.get("refreshed_at") or "?", str(e).splitlines()[0]))
            with open(path, encoding="utf-8") as f:
                print(f.read().rstrip())


def pending_entries(root):
    """The candidates waiting, from the local copy: [{id, title, seq, status}]."""
    st = core.load_json(os.path.join(root, project_paths.HOME, "lessons", "lessons.json"), {})
    return [e for e in (st.get("pending") if isinstance(st, dict) else None) or [] if isinstance(e, dict)]


def pending_lines(root):
    return ["%s  %s（%s）  %s" % (e.get("id"), e.get("title"), e.get("seq") or "?", e.get("status") or WAITING) for e in pending_entries(root)]


def list_pending(lg):
    lines = pending_lines(lg.root)
    print("\n".join(lines + ["待审的经验候选 %d 条（本地副本，%s）。" % (len(lines), load_state(lg).get("refreshed_at") or "还没刷新过")]))
    return lines


ACTIONS = ("new", "propose", "revise", "source", "decide", "withdraw", "overturn", "show", "list", "refresh")


def run(lg, args):
    words = list(args.target or [])
    need = {"propose": 1, "revise": 2, "source": 1, "decide": 1, "withdraw": 1, "overturn": 1}.get(args.action, 0)
    if len(words) != need:
        raise core.LedgerError("lesson %s 后面写%s" % (args.action, {0: "参数，不写位置参数", 1: "一个（编号或草稿）", 2: "编号和草稿"}[need]))
    if args.action == "new":
        return new(lg, args.seq)
    if args.action == "propose":
        return propose(lg, words[0])
    if args.action == "revise":
        return revise(lg, words[0], words[1])
    if args.action == "source":
        return write_source(lg, words[0], args.text, args.take_from)
    if args.action == "decide":
        return decide(lg, words[0], args.passed, args.reject, args.words)
    if args.action == "withdraw":
        return withdraw(lg, words[0], args.words, args.evidence)
    if args.action == "overturn":
        return overturn(lg, words[0], args.evidence, args.words)
    if args.action == "show":
        return show(lg, args.seq, args.pending, args.rejected, args.index)
    if args.action == "list":
        if not args.pending:
            raise core.LedgerError("lesson list 只有 --pending：要看条目用 lesson show")
        return list_pending(lg)
    return refresh(lg)


def add_parser(sub):
    p = sub.add_parser("lesson")
    p.add_argument("action", choices=ACTIONS)
    p.add_argument("target", nargs="*", help="编号（比如 Alg-E01）或候选草稿的路径")
    p.add_argument("--seq", help="序列的标识或中文名")
    p.add_argument("--pass", dest="passed", action="store_true", help="研究员说了通过")
    p.add_argument("--reject", help="否决的理由：%s" % "、".join(REASONS))
    p.add_argument("--words", help="研究员的原话")
    p.add_argument("--evidence", help="证据的链接、文件路径或工作项 ID")
    p.add_argument("--text", help="出处：这条经验从哪来")
    p.add_argument("--from", dest="take_from", help="出处原来写在哪个字段")
    p.add_argument("--pending", action="store_true", help="待审的候选")
    p.add_argument("--rejected", action="store_true", help="否决的条目")
    p.add_argument("--index", action="store_true", help="索引")
    p.add_argument("--apply", action="store_true")
    return p
