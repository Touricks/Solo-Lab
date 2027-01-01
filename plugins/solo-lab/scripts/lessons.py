#!/usr/bin/env python3
"""The project's lessons library (1.1.9), run as `docs.py lesson <action>`: experience that a fact with evidence overturned
a decision, an estimate or an assumption, kept across project tasks and read before the next one is designed.

In the knowledge base, under the top-level node “Lessons”: that node's own document is the index; under it “To approve”
and “Rejected” hold the candidates and the rejected ones of every sequence, and each sequence has its own
“<team> lessons” once it has a lesson. A lesson is an entry: a level-2 heading "<number> <title>" and a table of two
columns, a field a row. The researcher passes or rejects a candidate in his own words (the word of approval said outright, a
plain "good" does not count); the sequence's coordinator writes his words down and the script moves the entry. Feishu is
the original: every write goes there first, and the local copy under .solo-lab/lessons/ is refreshed after it; when
Feishu cannot be read the local copy is shown, read only.

    lesson new [--seq S]                       a candidate draft from the template, in the caller's draft directory
    lesson propose <draft>                     the candidate appended to “To approve” with its number
    lesson revise <ID> <draft>                 the candidate in “To approve” replaced
    lesson source <ID> --text T [--from F]     an entry's Source written where it is (1.1.10), taken out of field F
    lesson decide <ID> --pass|--reject R --words W   the researcher's decision written down, the entry moved
    lesson withdraw <ID> --words W|--evidence E      a rejected one back to “To approve”
    lesson overturn <ID> --evidence E --words W      a lesson moved to “Rejected”, its reason “Overturned”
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


def called(key):
    """What the lessons library calls a field, a state or a reason: the group lesson of the term file."""
    return orgspec.NAMES.term("lesson", key)


PENDING, REJECTED = called("waiting"), called("rejected")          # the documents, called what the entries in them are
TEMPLATE = ".claude/solo-lab/templates/lesson.md"
TITLE_MARK = orgspec.text("pair", name=called("candidate"), value="")
TRIGGERS, EXPECTED, FACT, ASK, SOURCE = (called(k) for k in ("triggers", "expected", "fact", "ask", "source"))
# 1.1.10 (problem 50, the researcher's ruling of 2026-12-01): where a lesson came from is a field of its own, written
# when it is proposed; the History stays the script's. An entry written before has no Source row and is read as before.
# --from names a field by its identifier here, and --reject a reason: the names have blanks in them.
FIELD_IDS = {k: called(k) for k in ("scene", "triggers", "expected", "fact", "ask", "check", "default", "valid", "source")}
FIELDS = tuple(FIELD_IDS.values())
REQUIRED = (EXPECTED, FACT, ASK, SOURCE)
SEQ, STATE, REASON, RECORD = (called(k) for k in ("seq", "state", "why_rejected", "record"))
WAITING, NEEDS_EVIDENCE = called("waiting"), called("more")
REASONS = {k: called("reasons." + k) for k in ("thin", "wrong")}
OVERTURNED = called("overturned")
# In front of his word of approval (the term file's said.pass) this makes it the opposite: not approved, not yet
# approved, disapprove. A Chinese one stands within two characters of the word, an English one anywhere in its clause.
# Chinese for no problem, no objection and not bad says yes.
NEGATED = (r"(?:(?!\u6ca1\u95ee\u9898|\u6ca1\u610f\u89c1|\u6ca1\u5f02\u8bae|\u4e0d\u9519)(?:[\u4e0d\u6ca1\u672a\u522b]|\u62d2\u7edd)[^\uff0c\u3002\uff1b,;\s]{0,2}(?:\s(?=[a-z]))?|"
           r"(?:(?<![a-z])(?:not|never|cannot|(?:do|does|ca|wo|is|are|was|were|has|have|had|did|would|could|should)nt|unable|refuse[sd]?)(?![a-z])|n['’]t)"
           r"[^,.;:!?\uff0c\u3002\uff1b\uff1a\uff01\uff1f]*|dis|un)")
COLUMN, NOTHING = orgspec.text("lesson.column"), orgspec.text("nothing")
INDEX_NOTE = orgspec.text("lesson.index_note")
INTRO = {PENDING: orgspec.text("lesson.waiting_intro"), REJECTED: orgspec.text("lesson.rejected_intro")}
LIBRARY_INTRO = orgspec.text("lesson.library_intro")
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
    return orgspec.text("title.library", name=lg.spec.term("seq", seq))


def receipt_file(lg, name):
    return os.path.join(core.sent_dir(lg), "lesson-%s.json" % core.safe_name(name))


def doc_url(lg, name):
    """The /wiki/ link of one of the documents under the lessons library, from its receipt; None before it is created."""
    rec = core.load_json(receipt_file(lg, name), {})
    return rec.get("doc") if isinstance(rec, dict) else None


def index_url(lg):
    node = (lg.nodes.get(NODE) or {}).get("node_token")
    if not node:
        raise core.LedgerError("ids.json has no knowledge base node “%s”: ask the scribe to run %sdocs.py ensure-node %s --apply" % (
            lg.spec.term("node", NODE), RUN, NODE))
    return lg.wiki_url(node)


def entry_due(title, name):
    """What a write that puts an entry into one of the documents goes by in the lists of a command that stops halfway (Ledger.noted)."""
    return "the lesson “%s” in “%s”" % (title, name)


INDEX_DUE = "the index of the lessons"


def ensure_doc(lg, name, intro):
    """The link of a document under the lessons library, created the first time it is needed; its receipt keeps the link, so
    the guard knows it for the knowledge base's. One of its title that stands there without a receipt is taken: a run may not have heard
    that it was made."""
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
        there = next((n["node_token"] for n in core.child_nodes(lg, core.wiki_space(lg), parent) if n.get("title") == name), None)
        url = lg.wiki_url(there) if there else lg.create_doc(parent, name, intro + "\n", created=created)
    if lg.mode == "apply":
        rec = core.load_json(path, {}) or {}
        rec.update(doc=url, title=name, parent=parent, type="lesson", status="uploaded", by=(lg.caller or {}).get("name") or core.RESEARCHER,
                   updated_at=core.now())
        core.save_json(path, rec)
        print("Made the document “%s” (under the node “%s”): %s" % (name, lg.spec.term("node", NODE), url))
    return url


# ------------------------------------------------------------- entries
def cell_text(cell):
    """A table cell of a document's XML as text: a link as its address, paragraphs and breaks as ;."""
    cell = re.sub(r'<a\b[^>]*\bhref="([^"]*)"[^>]*>(.*?)</a>', lambda m: m.group(1) if re.sub(r"<[^>]+>", "", m.group(2)).strip() in ("", m.group(1))
                  else orgspec.text("lesson.link", name=re.sub(r"<[^>]+>", "", m.group(2)), url=m.group(1)), cell, flags=re.S)
    cell = re.sub(r"</p>\s*<p\b[^>]*>|<br\s*/?>", orgspec.text("semicolon"), cell)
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
    return [(r[0], r[1] if len(r) > 1 else "") for r in rows if r and r[0] and r[0] != COLUMN]


def entries(xml, number=ID):
    """The entries of a document as it reads: [{id, title, fields, blocks}] in their order, by the form of their numbers. A heading with a number
    that is not followed by its table at once (something written between them on the web) comes back with
    broken set and no fields: what moves or replaces it stops there rather than guess where the entry ends."""
    out, xml = [], xml or ""
    for h in HEADING.finditer(xml):
        text = " ".join(html.unescape(re.sub(r"<[^>]+>", "", h.group(2))).split())
        m = number.match(text)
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
        raise core.LedgerError("In “%s” the heading of %s is not followed by its table (something was probably added on the web): move what stands between the heading and the table somewhere else, then run this again; the script does not guess where an entry ends" % (
            name, entry["id"]))
    return entry


def cell(text):
    return " ".join(str(text or "").split()).replace("|", "¦") or NOTHING


def entry_markdown(ident, title, fields, order):
    lines = ["## %s %s" % (ident, title), "", "| %s | %s |" % (COLUMN, orgspec.text("lesson.content")), "| --- | --- |"]
    lines += ["| %s | %s |" % (key, cell(fields.get(key))) for key in order]
    return "\n".join(lines) + "\n"


def order_of(name):
    if name == PENDING:
        return (SEQ, STATE) + FIELDS + (RECORD,)
    if name == REJECTED:
        return (SEQ,) + FIELDS + (REASON, RECORD)
    return FIELDS + (RECORD,)


def read(lg, url):
    """The entries of a document under the lessons library, read from Feishu; None for a document still to be created."""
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
        raise core.LedgerError("The number %s is wrong: write it as <team abbreviation>-E<two digits>, such as Alg-E01" % ident)
    return seq


def record_line(lg, what):
    return orgspec.text("lesson.record", date=core.now()[:10], by=(lg.caller or {}).get("name") or core.RESEARCHER, what=what)


def with_record(fields, line):
    """The History with one more line. A run that stopped may have written it: it does not stand there twice."""
    old = fields.get(RECORD) or ""
    return old if old.endswith(line) else orgspec.text("semicolon").join(x for x in (old if old != NOTHING else "", line) if x)


# ------------------------------------------------------------- drafts
# A candidate is written and read by the names of its fields: no other draft is.
HEADER = re.compile(r"^- ([^\uff1a:]+)[\uff1a:]\s*(.*)$")


def header_of(text):
    """The `- key: value` lines before the first section, as a dict (the first of a repeated key wins)."""
    header = {}
    for line in text.splitlines():
        m = HEADER.match(line)
        if m and m.group(1) not in header:
            header[m.group(1)] = m.group(2).strip()
        if line.startswith("## "):
            break
    return header


def section_of(text, name):
    """The text of a "## name" section, stripped; None when the document has no such section."""
    m = re.search(r"\n## %s[ \t]*\n(.*?)(?=\n## |\Z)" % re.escape(name), "\n" + text, re.S)
    return m.group(1).strip() if m else None


def headings(text):
    return [line[3:].strip() for line in text.splitlines() if line.startswith("## ")]


def placeholder(value):
    return value.startswith("<") and value.endswith(">")


def empty_text(text):
    """A section or cell with nothing in it: empty, or the template's placeholder left as it was."""
    text = (text or "").strip()
    return not text or placeholder(text)


def lacking(fields):
    """What a candidate needs before it goes to the researcher: each field of REQUIRED that is empty or says nothing, and
    evidence in the fact."""
    out = [name for name in REQUIRED if fields.get(name) == NOTHING or empty_text(fields.get(name))]
    if FACT not in out and not EVIDENCE_MARK.search(fields[FACT]):
        out.append("the evidence in “%s” (a link, a file path or a work item ID)" % FACT)
    return out


def read_draft(lg, path):
    """(sequence, title, fields, missing evidence) of a candidate draft, held against the template."""
    full = core.find_file(lg, path)
    if not full:
        raise core.LedgerError("There is no draft %s: first run %sdocs.py lesson new --apply to make one" % (path, RUN))
    text = core.read_text_file(lg, full)
    rel = os.path.relpath(full, lg.root)
    title = core.title_of(text)
    problems = []
    if not title.startswith(TITLE_MARK) or empty_text(title[len(TITLE_MARK):]):
        problems.append("the first line is the title: `# %s<the mistake in one sentence>`" % TITLE_MARK)
    title = title[len(TITLE_MARK):].strip()
    fields = {}
    for name in FIELDS:
        sec = section_of(text, name)
        if sec is None and name == SOURCE:            # a draft from the 1.1.9 template: Source still to be written
            fields[name] = ""
            continue
        if sec is None:
            problems.append("the section “%s” is missing" % name)
            continue
        value = " ".join(sec.split())
        if empty_text(value):
            if name in REQUIRED:
                value = ""
            else:
                problems.append("the section “%s” still has the hint of the template: fill it in, or write “%s”" % (name, NOTHING))
        fields[name] = value
    extra = [h for h in headings(text) if h not in FIELDS]
    if extra:
        problems.append("the template has no section “%s”: a lesson is about one mistake, and no sections are added" % "”“".join(extra))
    if problems:
        raise core.LedgerError("The lesson candidate %s does not fit the template (the template is %s):\n- %s" % (rel, TEMPLATE, "\n- ".join(problems)))
    seq_word = (header_of(text).get(SEQ) or "").strip()
    seq = core.sequence_id(lg, seq_word) if seq_word and not placeholder(seq_word) else None
    return rel, seq, title, fields, lacking(fields)


def leads(lg):
    return tuple(role for s, _, _ in lg.spec.sequences() for role, rank in lg.spec.roles_of(s) if rank == 1)


def is_entry(lg):
    return (lg.caller or {}).get("role") == lg.spec.rules["entry"]["role"]


def new(lg, seq=None):
    """A candidate draft from the template in the caller's draft directory; nothing is written to Feishu."""
    core.must_be(lg, "propose a lesson candidate", roles=leads(lg) + (lg.spec.rules["entry"]["role"],),
                 why="lesson candidates are proposed by the coordinator of each team and by the entry; a task session writes what it learned into the deviations of its delivery, and the coordinator of its team proposes it")
    me = lg.caller or {}
    seq = core.sequence_id(lg, seq) if seq else (me.get("sequence") if not is_entry(lg) else None)
    if not seq:
        raise core.LedgerError("--seq says which team this lesson belongs to (its identifier or name, such as alg or %s)" % lg.spec.term("seq", "alg"))
    mine = me.get("sequence") or "pmo"
    folder = os.path.join(lg.root, project_paths.HOME, "packages", "drafts", mine)
    day = core.now()[:10].replace("-", "")
    n = 1
    while os.path.exists(os.path.join(folder, "%s-lesson-candidate-%d.md" % (day, n))):
        n += 1
    target = os.path.join(folder, "%s-lesson-candidate-%d.md" % (day, n))
    template, block = orgspec.template_path("lesson.md"), ""
    if template:
        with open(template, encoding="utf-8") as f:
            block = orgspec.template_block(f.read())
    if not block:
        raise core.LedgerError("%s has no template: ask the researcher to run init --apply again" % TEMPLATE)
    text = block.replace("<team>", lg.spec.term("seq", seq)).replace("<session>", me.get("name") or core.RESEARCHER) + "\n"
    rel = os.path.relpath(target, lg.root)
    if lg.mode == "apply":
        os.makedirs(folder, exist_ok=True)
        with open(target, "w", encoding="utf-8") as f:
            f.write(text)
        print("The draft of the lesson candidate: %s\nFill it in as it says, then run %sdocs.py lesson propose %s --apply" % (rel, RUN, rel))
    else:
        print("Preview: this would make the draft of a lesson candidate, %s (team %s). Add --apply to make it." % (rel, lg.spec.term("seq", seq)))
    return rel


def inbox(lg, role, text):
    """A line for a session's inbox: by role, for the roles that have one session."""
    if lg.mode != "apply":
        print("Preview: this would leave a message in the inbox of %s: %s" % (role, text))
        return
    me, origin = (lg.caller, lg.origin)
    pool.append_inbox(lg.root, role, {"id": os.urandom(6).hex(), "ts": pool.stamp(), "from": pool.sender_label(me, origin),
                                      "text": text, "read": False})


def lead_role(lg, seq):
    return next(role for role, rank in lg.spec.roles_of(seq) if rank == 1)


def tell_entry(lg, ident, title, seq, url):
    inbox(lg, lg.spec.rules["entry"]["role"], "New lesson candidate %s “%s” (%s); raise it with the researcher once: %s. When the researcher says “approve” or rejects it, give their words to the router, to pass on to the coordinator of %s, which runs docs.py lesson decide." % (
        ident, title, lg.spec.term("seq", seq), url, lg.spec.term("seq", seq)))


def next_number(lg, st, seq, *found):
    abbrev = lg.spec.term("abbrev", seq)
    seen = [int(m.group(2)) for doc in found for e in doc or [] for m in [ID.match(e["id"])] if m and m.group(1).lower() == abbrev.lower()]
    n = max([int(st["next"].get(seq) or 1)] + [x + 1 for x in seen])
    return "%s-E%02d" % (abbrev, n), n


def propose(lg, path):
    """Append a candidate to “To approve” with its number. A coordinator's must carry what REQUIRED lists: where the expectation
    came from, the fact with its evidence, the question to ask next time, the source; the entry's goes in without them,
    “Needs evidence”, and the sequence's coordinator is asked to fill them in."""
    rel, seq, title, fields, missing = read_draft(lg, path)
    me = lg.caller or {}
    entry = is_entry(lg)
    seq = seq or (me.get("sequence") if not entry else None)
    if not seq:
        raise core.LedgerError("The line “- %s:” of the draft says which team this lesson belongs to: the entry has to fill it in" % SEQ)
    core.must_be(lg, "propose this lesson candidate", roles=(lg.spec.rules["entry"]["role"],), seq=seq,
                 why="a candidate of %s is proposed by the coordinator of %s; the entry proposes one with the team written in it" % (lg.spec.term("seq", seq), lg.spec.term("seq", seq)))
    if missing and not entry:
        raise core.LedgerError("This candidate lacks: %s. In “%s”, write who assumed what, in which document; in “%s”, add a link to the evidence, a file path or a work item ID; write “%s” as one question; "
                               "in “%s”, write where this lesson comes from (which task, which conversation; for one moved from elsewhere, its old number and where it was). Propose it once these are filled in." % (
                                   ", ".join(missing), EXPECTED, FACT, ASK, SOURCE))
    st = load_state(lg)
    if rel in st["drafts"]:
        raise core.LedgerError("The draft %s was proposed already, as %s: to change it, run %sdocs.py lesson revise %s %s --apply" % (rel, st["drafts"][rel], RUN, st["drafts"][rel], rel))
    entry_there = entry_due(title, PENDING)
    lg.announce(entry_there)
    pending_url = ensure_doc(lg, PENDING, INTRO[PENDING])
    pending = read(lg, pending_url)
    same = next((e for e in pending or [] if e["title"] == title and e["fields"].get(SEQ) == lg.spec.term("seq", seq)), None)
    # a write that timed out may have gone in: no second number for it. With this draft in it, and unknown here, it is that one, and the rest follows
    if same and (same["id"] in st["entries"] or any(same["fields"].get(k) != cell(fields[k]) for k in FIELDS)):
        raise core.LedgerError("“%s” has %s “%s” with the same title already: the last run probably wrote it. After checking, change it with %sdocs.py lesson revise %s %s --apply; do not propose it again" % (
            PENDING, same["id"], title, RUN, same["id"], rel))
    ident, n = next_number(lg, st, seq, pending, read(lg, doc_url(lg, REJECTED)), read(lg, doc_url(lg, library(lg, seq))))
    if same:
        ident, n = same["id"], n - 1
    status = NEEDS_EVIDENCE if missing else WAITING
    body = dict(fields, **{SEQ: lg.spec.term("seq", seq), STATE: status, RECORD: record_line(lg, orgspec.text("lesson.proposed"))})
    if not same:
        lg.lark("docs", "+update", "--doc", pending_url, "--command", "append", "--doc-format", "markdown", "--content", "-", write=[entry_there],
                stdin="\n" + entry_markdown(ident, title, body, order_of(PENDING)))
    if lg.mode == "apply":
        st["next"][seq] = n + 1
        st["drafts"][rel] = ident
        st["entries"][ident] = {"seq": seq, "title": title, "where": PENDING, "status": status, "by": me.get("name") or core.RESEARCHER, "draft": rel}
        save_state(lg, st)
        print("Proposed: the lesson candidate %s “%s” is in “%s”: %s" % (ident, title, PENDING, pending_url))
    else:
        print("Preview: this would add the lesson candidate %s “%s” (%s) to “%s”: %s" % (ident, title, status, PENDING, pending_url))
    done = lg.mode == "apply"                         # 1.1.10 (problem 51): a preview says what it would do
    if missing:
        inbox(lg, lead_role(lg, seq), "The lesson candidate %s “%s” lacks evidence: %s. Fill it in, then run docs.py lesson revise %s <draft> --apply; until then it does not go to the researcher for approval." % (
            ident, title, ", ".join(missing), ident))
        print("It lacks evidence, and its state is “%s”: %s the coordinator of %s to fill it in; until then it does not go to the researcher for approval." % (NEEDS_EVIDENCE, "this asked" if done else "this would ask", lg.spec.term("seq", seq)))
    else:
        tell_entry(lg, ident, title, seq, pending_url)
        print("%s the entry, which raises it with the researcher once. When the researcher says “%s” or rejects it, the coordinator of %s runs %sdocs.py lesson decide %s --pass|--reject <reason> --words '<their words>' --apply" % (
            "Told" if done else "This would tell", lg.spec.term("said", "pass")[0], lg.spec.term("seq", seq), RUN, ident))
    refresh_local(lg, [PENDING])
    return ident


def revise(lg, ident, path):
    """Replace a candidate in “To approve” with the draft: a coordinator fills in the evidence the entry's lacked."""
    seq = seq_of_id(lg, ident)
    st = load_state(lg)
    by = (st["entries"].get(ident) or {}).get("by")
    core.must_be(lg, "change the lesson candidate %s" % ident, names=[by] if by and by != core.RESEARCHER else [], seq=seq,
                 why="the session that proposed it or the coordinator of %s changes it" % lg.spec.term("seq", seq))
    url = doc_url(lg, PENDING)
    hit = find(read(lg, url), ident)
    if not hit:
        raise core.LedgerError("“%s” has no %s: only the candidates in this document can be changed; an entry of the lessons library or of “%s” is not changed with revise" % (PENDING, ident, REJECTED))
    whole(hit, PENDING)
    rel, _, title, fields, missing = read_draft(lg, path)
    was = (st["entries"].get(ident) or {}).get("status") or hit["fields"].get(STATE)      # a run that stopped may have written the new one
    if missing and not is_entry(lg):
        raise core.LedgerError("This version still lacks: %s. Fill these in, then revise." % ", ".join(missing))
    status = NEEDS_EVIDENCE if missing else WAITING
    body = dict(fields, **{SEQ: hit["fields"].get(SEQ) or lg.spec.term("seq", seq), STATE: status,
                           RECORD: with_record(hit["fields"], record_line(lg, orgspec.text("lesson.revised")))})
    h_id, t_id = hit["blocks"]
    lg.lark("docs", "+update", "--doc", url, "--command", "block_replace", "--start-block-id", h_id, "--end-block-id", t_id,
            "--doc-format", "markdown", "--content", "-", write=[entry_due(title, PENDING)], stdin=entry_markdown(ident, title, body, order_of(PENDING)))
    if lg.mode == "apply":
        st["entries"].setdefault(ident, {}).update(title=title, status=status, where=PENDING, seq=seq)
        save_state(lg, st)
    print(("Changed: %s, state “%s”: %s" if lg.mode == "apply" else "Preview: this would replace %s with this version of the draft, state “%s”: %s") % (ident, status, url))
    if was == NEEDS_EVIDENCE and status == WAITING:
        tell_entry(lg, ident, title, seq, url)
        print("The evidence is complete: %s the entry, which raises it with the researcher once." % ("this told" if lg.mode == "apply" else "this would tell"))
    refresh_local(lg, [PENDING])
    return ident


def where_is(lg, ident, seq):
    """(document name, its link, the entry) for an entry wherever it is: “To approve”, the sequence's lessons library or “Rejected”."""
    for name in (PENDING, library(lg, seq), REJECTED):
        url = doc_url(lg, name)
        hit = find(read(lg, url), ident)
        if hit:
            return name, url, whole(hit, name)
    raise core.LedgerError("None of “%s”, “%s” and “%s” has %s: first look with %sdocs.py lesson show --pending, --rejected or --seq <team>" % (
        PENDING, library(lg, seq), REJECTED, ident, RUN))


def write_source(lg, ident, text, take_from=None):
    """Write an entry's Source where it is. An entry proposed before 1.1.10 had no such field, and its source was written
    into another one: --from names that field, and the same text is taken out of it. Where a lesson came from is
    no judgment of the researcher's, so his words are not asked for; the History says “source added”."""
    seq = seq_of_id(lg, ident)
    st = load_state(lg)
    by = (st["entries"].get(ident) or {}).get("by")
    core.must_be(lg, "fill in the source of %s" % ident, names=[by] if by and by != core.RESEARCHER else [], seq=seq,
                 why="the session that proposed it or the coordinator of %s fills it in" % lg.spec.term("seq", seq))
    text = " ".join((text or "").split())
    if empty_text(text):
        raise core.LedgerError("--text says where this lesson comes from: which task, which conversation; for one moved from elsewhere, its old number and where it was")
    if take_from and take_from not in FIELD_IDS or take_from == "source":
        raise core.LedgerError("--from takes the identifier of the field that the source stands in now: %s" % ", ".join("%s (%s)" % f for f in FIELD_IDS.items() if f[1] != SOURCE))
    take_from = FIELD_IDS.get(take_from)
    name, url, hit = where_is(lg, ident, seq)
    fields = dict(hit["fields"])
    old = fields.get(take_from) or ""
    if take_from and (text in old or fields.get(SOURCE) != text):      # not taken out yet, by a run that stopped
        if text not in old:
            raise core.LedgerError("%s has no such text in “%s”: write --text as it stands there (extra whitespace does not count), or leave --from out" % (ident, take_from))
        fields[take_from] = re.sub(r"^[\s\uff1b;\u3002\uff0c,]+|[\s\uff1b;\uff0c,]+$", "", old.replace(text, "", 1)) or NOTHING
    fields[SOURCE] = text
    fields[RECORD] = with_record(fields, record_line(lg, orgspec.text("lesson.sourced")))
    waits = name == PENDING and ((st["entries"].get(ident) or {}).get("status") or fields.get(STATE)) == NEEDS_EVIDENCE
    missing = lacking(fields) if waits else []
    ready = waits and not missing
    if ready:
        fields[STATE] = WAITING                       # the source was all it lacked
    h_id, t_id = hit["blocks"]
    lg.lark("docs", "+update", "--doc", url, "--command", "block_replace", "--start-block-id", h_id, "--end-block-id", t_id,
            "--doc-format", "markdown", "--content", "-", write=[entry_due(hit["title"], name)], stdin=entry_markdown(ident, hit["title"], fields, order_of(name)))
    print(("Filled in the source of %s (in “%s”)%s: %s" if lg.mode == "apply" else "Preview: this would fill in the source of %s (in “%s”)%s: %s") % (
        ident, name, ", moved there from “%s”" % take_from if take_from else "", url))
    if ready:
        if ident in st["entries"]:
            st["entries"][ident]["status"] = WAITING
            save_state(lg, st)
        tell_entry(lg, ident, hit["title"], seq, url)
        print("The evidence is complete, and the state is now “%s”: %s the entry, which raises it with the researcher once." % (WAITING, "this told" if lg.mode == "apply" else "this would tell"))
    if missing:
        print("%s still lacks: %s. Write them and this source into the draft, then run %sdocs.py lesson revise %s <draft> --apply." % (ident, ", ".join(missing), RUN, ident))
    refresh_local(lg, [name])
    return ident


def move(lg, ident, source, target, change, line, then=()):
    """Move an entry from one document under the lessons library to another, as it reads on Feishu now: written into the
    target first (unless a run that stopped did that already: the target holds it with this very record line),
    then deleted where it was. change(fields) gives the target's fields; then: what the command writes after that (announce). Returns
    (title, the target's link)."""
    src_url = doc_url(lg, source)
    hit = find(read(lg, src_url), ident)
    there = find(read(lg, doc_url(lg, target)), ident)
    if not hit:
        if there and line in (there["fields"].get(RECORD) or "") and not (source == PENDING and find(read(lg, doc_url(lg, PENDING)), ident)):
            print("%s is in “%s” already (the last run stopped halfway through the move), and this time it is not written again." % (ident, target))
            return there["title"], doc_url(lg, target)
        raise core.LedgerError("“%s” has no %s%s: first look where it is with %sdocs.py lesson show --pending, --rejected or --seq <team>" % (
            source, ident, "; it is in “%s”" % target if there else "", RUN))
    whole(hit, source)
    if there:
        whole(there, target)
    put, taken = entry_due(hit["title"], target), "the lesson “%s” taken out of “%s”" % (hit["title"], source)
    lg.announce(*([] if there else [put]), taken, *then)
    dst_url = ensure_doc(lg, target, INTRO.get(target, LIBRARY_INTRO))
    missing = [k for k in FIELDS if k not in hit["fields"] and k != SOURCE]
    if missing:
        raise core.LedgerError("In “%s” the fields of the table of %s cannot be read (missing: %s): the table was probably changed on the web. Put it back to one field a row, as in the template, then run this again; the script does not guess" % (
            source, ident, ", ".join(missing)))
    fields = change(dict(hit["fields"]))
    if not there:
        lg.lark("docs", "+update", "--doc", dst_url, "--command", "append", "--doc-format", "markdown", "--content", "-", write=[put],
                stdin="\n" + entry_markdown(ident, hit["title"], fields, order_of(target)))
    lg.lark("docs", "+update", "--doc", src_url, "--command", "block_delete", "--block-id", ",".join(hit["blocks"]), write=[taken])
    return hit["title"], dst_url


def decide(lg, ident, passed=False, reject=None, words=None):
    """The researcher's decision on a candidate, in his words: passed, it moves into its sequence's lessons library and
    the index is refreshed; rejected, into “Rejected” with the reason."""
    seq = seq_of_id(lg, ident)
    core.must_be(lg, "record the researcher's decision on %s" % ident, seq=seq, why="the coordinator of %s records it in the researcher's words" % lg.spec.term("seq", seq))
    said = " ".join((words or "").split())
    if passed == bool(reject):
        raise core.LedgerError("Give --pass, or --reject %s" % "|".join(REASONS))
    if not said:
        raise core.LedgerError("--words takes the researcher's words, copied and not reworded")
    ways = lg.spec.term("said", "pass")
    word = "(?:%s)" % "|".join(map(re.escape, ways))
    if passed and (not re.search(word, said, re.I) or re.search(NEGATED + word, said, re.I)):
        raise core.LedgerError("The words do not say %s, or there is a negation in front of it: a general “good” does not count, and “not approved” is a rejection. Ask the researcher to say it plainly" % (
            " or ".join("“%s”" % w for w in ways)))
    if reject and reject not in REASONS:
        raise core.LedgerError("The reason for a rejection is one of %s; for a lesson proved wrong later, use docs.py lesson overturn" % ", ".join("%s (%s)" % r for r in REASONS.items()))
    hit = find(read(lg, doc_url(lg, PENDING)), ident)
    if hit and hit["fields"].get(STATE) == NEEDS_EVIDENCE:
        raise core.LedgerError("The evidence of %s is not complete (state “%s”): the coordinator of %s first fills it in with docs.py lesson revise, and then it goes to the researcher for approval" % (ident, NEEDS_EVIDENCE, lg.spec.term("seq", seq)))
    reason = REASONS.get(reject)
    line = record_line(lg, orgspec.text("lesson.passed", words=said, state=called("passed")) if passed else
                       orgspec.text("lesson.rejected", words=said, state=REJECTED, reason=reason))
    target = library(lg, seq) if passed else REJECTED

    def change(fields):
        fields.pop(STATE, None)
        fields[RECORD] = with_record(fields, line)
        if not passed:
            fields[REASON] = reason
        return fields
    title, url = move(lg, ident, PENDING, target, change, line, [INDEX_DUE] if passed else [])
    after(lg, ident, seq, target, title, [PENDING, target], index=passed)
    print(("%s “%s” is %s and was moved to “%s”: %s" if lg.mode == "apply" else "Preview: %s “%s” would be %s and moved to “%s”: %s") % (
        ident, title, "approved" if passed else "rejected", target, url))
    return url


def withdraw(lg, ident, words=None, evidence=None):
    """A rejected one back to “To approve”: the researcher's own session, the sequence's coordinator with his words, or the coordinator
    that wrote it with new evidence. It needs his word of approval again."""
    seq = seq_of_id(lg, ident)
    st = load_state(lg)
    by = (st["entries"].get(ident) or {}).get("by")
    me = lg.caller or {}
    if not (words or evidence):
        raise core.LedgerError("Give --words '<the researcher's words>', or, from the coordinator that wrote it, new evidence: --evidence <link or path>")
    author = by if by and core.seq_of_session(lg, by) == seq and not by.startswith(lg.spec.rules["naming"]["fixed_sessions"]["pmo-coordinator"]) else None
    if me and not words and not (author and core.same_session(me.get("name"), author)):
        raise core.LedgerError("%s cannot withdraw %s with new evidence alone: %s. Give the researcher's words too (--words)" % (
            me.get("name"), ident, "only %s, which wrote it, can" % author if author else "it was not written by the coordinator of %s" % lg.spec.term("seq", seq)))
    core.must_be(lg, "withdraw %s" % ident, seq=seq, why="the researcher, or the coordinator of %s, withdraws it" % lg.spec.term("seq", seq))
    line = record_line(lg, orgspec.text("lesson.withdrawn", words=" ".join(words.split())) if words else
                       orgspec.text("lesson.withdrawn_on", evidence=evidence))

    def change(fields):
        fields.pop(REASON, None)
        fields[STATE] = WAITING
        fields[RECORD] = with_record(fields, line)
        return fields
    title, url = move(lg, ident, REJECTED, PENDING, change, line)
    tell_entry(lg, ident, title, seq, url)
    after(lg, ident, seq, PENDING, title, [REJECTED, PENDING])
    print(("%s “%s” is withdrawn to “%s”; it goes into the lessons library only when the researcher says “%s” again: %s" if lg.mode == "apply" else "Preview: %s “%s” would be withdrawn to “%s” (the researcher has to say “%s” again): %s") % (
        ident, title, PENDING, lg.spec.term("said", "pass")[0], url))
    return url


def overturn(lg, ident, evidence=None, words=None):
    """A lesson later shown wrong or out of date moves to “Rejected”, “Overturned”, with the evidence and the
    researcher's confirmation; the index is refreshed."""
    seq = seq_of_id(lg, ident)
    core.must_be(lg, "overturn %s" % ident, seq=seq, why="the coordinator of %s overturns it, with the researcher's words that confirm it" % lg.spec.term("seq", seq))
    if not (evidence or "").strip() or not " ".join((words or "").split()):
        raise core.LedgerError("To overturn takes two things: --evidence <link to the evidence, or path> and --words '<the researcher's words that confirm it>'")
    line = record_line(lg, orgspec.text("lesson.overturned", evidence=evidence.strip(), words=" ".join(words.split())))
    cn = lg.spec.term("seq", seq)

    def change(fields):
        fields[SEQ] = cn
        fields[REASON] = OVERTURNED
        fields[RECORD] = with_record(fields, line)
        return fields
    title, url = move(lg, ident, library(lg, seq), REJECTED, change, line, [INDEX_DUE])
    after(lg, ident, seq, REJECTED, title, [library(lg, seq), REJECTED], index=True)
    print(("%s “%s” is overturned and was moved to “%s”: %s" if lg.mode == "apply" else "Preview: %s “%s” would be overturned and moved to “%s”: %s") % (ident, title, REJECTED, url))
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
            print("Reminder: the entry is moved, but the index was not refreshed (%s): run %sdocs.py lesson refresh --apply" % (str(e).splitlines()[0], RUN))
    refresh_local(lg, touched + (["Index"] if index else []))


# ------------------------------------------------------------- index and local copy
def libraries(lg):
    """{sequence: link} of the sequences' lessons library that exist."""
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
            rows.append((lg.spec.term("seq", s), e["id"], e["title"], e["fields"].get(TRIGGERS), e["fields"].get(ASK), url))
    return rows


def index_text(rows):
    lines = [INDEX_NOTE, ""]
    if not rows:
        return "\n".join(lines + [orgspec.text("lesson.index_none")]) + "\n"
    number, title, doc = (orgspec.text("lesson." + k) for k in ("number", "title", "doc"))
    lines += ["| %s |" % " | ".join((SEQ, number, title, TRIGGERS, ASK, doc)), "| --- | --- | --- | --- | --- | --- |"]
    lines += ["| %s |" % " | ".join(cell(x) for x in row) for row in rows]
    return "\n".join(lines) + "\n"


def write_index(lg):
    """The index, the lessons library node's own document, written anew from the sequences' lessons library."""
    text = index_text(index_rows(lg))
    lg.lark("docs", "+update", "--doc", index_url(lg), "--command", "overwrite", "--doc-format", "markdown", "--content", "-", write=[INDEX_DUE], stdin=text)
    return text


def local_text(name, url, found):
    lines = ["# %s" % name, "", "On Feishu: %s" % (url or "not made yet"), ""]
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
        print("Reminder: Feishu is written, but the local copy was not refreshed (%s): run %sdocs.py lesson refresh --apply" % (str(e).splitlines()[0], RUN))


def copy_local(lg, names):
    os.makedirs(local_dir(lg), exist_ok=True)
    st = load_state(lg)
    for name in dict.fromkeys(names):
        if name == "Index":
            text = "# Index of the lessons library\n\nOn Feishu: %s\n\n%s" % (index_url(lg), index_text(index_rows(lg)))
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
    core.must_be(lg, "refresh the lessons library", any_claim=True, why="a session with a claim or the researcher can refresh it")
    write_index(lg)
    names = [n for n in (PENDING, REJECTED) if doc_url(lg, n)] + [library(lg, s) for s in libraries(lg)] + ["Index"]
    refresh_local(lg, names)
    print(("Refreshed the index and the local copy of the lessons library (%s)." if lg.mode == "apply" else "Preview: this would write the index again and read %s back into the local copy.") % ", ".join(names))


def comments(lg, url):
    """The researcher's comments on a document, as lines: what they hang on and what they say."""
    try:
        data = lg.lark("drive", "+list-comments", "--url", url, "--solved-status", "all", "--as", "user")
    except core.LedgerError as e:
        return ["The comments cannot be read (%s): look on the web" % str(e).splitlines()[0]]
    out = []
    for c in core._walk(data) if data else []:
        quote = c.get("quote")
        replies = [r for r in core._walk(c.get("reply_list") or c.get("replies") or []) if isinstance(r, dict) and r.get("content")]
        if quote is None or not replies:
            continue
        said = " ".join(" ".join(str(core._find(r.get("content"), ("text",)) or r.get("content")).split()) for r in replies)
        out.append("Comment on “%s”: %s" % (" ".join(str(quote).split())[:60], said[:200]))
    return out


def show(lg, seq=None, pending=False, rejected=False, index=False):
    """Print the documents asked for, read from Feishu; when Feishu cannot be read, the local copy, said so."""
    seq = core.sequence_id(lg, seq) if seq else None
    if index:
        names = ["Index"]
    elif pending:
        names = [PENDING]
    elif rejected:
        names = [REJECTED]
    else:
        seq = seq or (lg.caller or {}).get("sequence")
        names = [library(lg, seq)] if seq else [library(lg, s) for s in libraries(lg)] or ["Index"]
    for name in names:
        try:
            if name == "Index":
                print("# Index of the lessons library\n\nOn Feishu: %s\n\n%s" % (index_url(lg), index_text(index_rows(lg)).rstrip()))
                continue
            url = doc_url(lg, name)
            if not url:
                print("“%s” is not made yet: there is no such entry so far." % name)
                continue
            found = [e for e in read(lg, url) or [] if not seq or name != PENDING or e["fields"].get(SEQ) == lg.spec.term("seq", seq)]
            print(local_text(name, url, found).rstrip())
            if name == PENDING:
                for line in comments(lg, url):
                    print("- " + line)
        except core.LedgerError as e:
            path = os.path.join(lg.root, project_paths.HOME, "lessons", "%s.md" % name)
            if not os.path.isfile(path):
                raise core.LedgerError("Feishu cannot be read (%s), and there is no local copy of “%s” either" % (e, name))
            st = load_state(lg)
            print("This is the local copy of %s, read-only (Feishu cannot be read: %s).\n" % (st.get("refreshed_at") or "?", str(e).splitlines()[0]))
            with open(path, encoding="utf-8") as f:
                print(f.read().rstrip())


def pending_entries(root):
    """The candidates waiting, from the local copy: [{id, title, seq, status}]."""
    st = core.load_json(os.path.join(root, project_paths.HOME, "lessons", "lessons.json"), {})
    return [e for e in (st.get("pending") if isinstance(st, dict) else None) or [] if isinstance(e, dict)]


def pending_lines(root):
    return ["%s  %s (%s)  %s" % (e.get("id"), e.get("title"), e.get("seq") or "?", e.get("status") or WAITING) for e in pending_entries(root)]


def list_pending(lg):
    lines = pending_lines(lg.root)
    print("\n".join(lines + ["Lesson candidates that wait for approval: %d (local copy, %s)." % (len(lines), load_state(lg).get("refreshed_at") or "not refreshed yet")]))
    return lines


ACTIONS = ("new", "propose", "revise", "source", "decide", "withdraw", "overturn", "show", "list", "refresh")


def run(lg, args):
    words = list(args.target or [])
    need = {"propose": 1, "revise": 2, "source": 1, "decide": 1, "withdraw": 1, "overturn": 1}.get(args.action, 0)
    if len(words) != need:
        raise core.LedgerError("After lesson %s comes %s" % (args.action, {0: "only options, no positional argument", 1: "one argument (a number or a draft)", 2: "a number and a draft"}[need]))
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
            raise core.LedgerError("lesson list has only --pending: to see entries, use lesson show")
        return list_pending(lg)
    return refresh(lg)


def add_parser(sub):
    p = sub.add_parser("lesson")
    p.add_argument("action", choices=ACTIONS)
    p.add_argument("target", nargs="*", help="a number (such as Alg-E01) or the path of a candidate draft")
    p.add_argument("--seq", help="the identifier or name of a team")
    p.add_argument("--pass", dest="passed", action="store_true", help="the researcher said approve")
    p.add_argument("--reject", help="the reason for the rejection: %s" % ", ".join("%s (%s)" % r for r in REASONS.items()))
    p.add_argument("--words", help="the researcher's words")
    p.add_argument("--evidence", help="a link to the evidence, a file path or a work item ID")
    p.add_argument("--text", help="source: where this lesson comes from")
    p.add_argument("--from", dest="take_from", help="the identifier of the field that the source stands in now: %s" % ", ".join(k for k in FIELD_IDS if k != "source"))
    p.add_argument("--pending", action="store_true", help="the candidates that wait for approval")
    p.add_argument("--rejected", action="store_true", help="the rejected entries")
    p.add_argument("--index", action="store_true", help="the index")
    p.add_argument("--apply", action="store_true")
    return p
