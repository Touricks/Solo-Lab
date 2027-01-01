#!/usr/bin/env python3
"""The rules the researcher set, each with its reason (1.3.9), run as `docs.py rule <action>`, read with `ledger.py settled --rules`.

A rule is something the researcher settled, or agreed to, that later work has to follow. One of a project task stands in the document
“Rules of this task” under its node “Decisions” (R1, R2 …), one of the whole project in the standing document “Constraints”
(P1, P2 …). An entry is a level-2 heading "<number> <rule>" and a table of two columns. Feishu is the original: every write reads
it again first, so what somebody changed on the web stays. The copy in .solo-lab/rules/ is read when Feishu cannot be.

    rule add --task ID|--project --rule T --proposed-by WHO --reason R --reason-from said|proposal|guess|none
                                               a new rule. The words of the researcher and the message they answered come
                                               from the transcript: --said <some of their words> finds them,
                                               or --at <time>, with --session <name> for another session's. Words
                                               said elsewhere: --words W --link URL. --ask: the reply asks for the reason
    rule change <number> [...]                 what the options name, and a line in History. --drop: it holds no longer.
                                               --pending <link>: the change waits for the approval of that document
    rule ask <numbers>                         the researcher is asked for these reasons now: once for each rule, two at a time
    rule checked --task ID --batch B --config F [--gap G]... [--struck S]... [--answered A]...
                                               what the check before a formal batch found
    rule store                                 what could not be written to Feishu goes there now; every other action does so first

Every write runs inside the ledger's write lock. When Feishu cannot be written the rule is kept here without a number."""
import datetime
import hashlib
import html
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import item_data  # noqa: E402
import lessons  # noqa: E402
import ledger_core as core  # noqa: E402
import orgspec  # noqa: E402
import pool  # noqa: E402
import project_paths  # noqa: E402

RUN = core.RUN
PROJECT = "project"


def name_of(key):
    """What the rules call a field or a state: the group rule of the term file."""
    return orgspec.NAMES.term("rule", key)


WORDS, SAID, ANSWERED, LATE, BY, REASON, FROM, PREMISE, UNTIL, STATE, ASKED, RECORD = FIELDS = tuple(name_of(k) for k in (
    "words", "said", "answered", "late", "by", "reason", "from", "premise", "until", "state", "asked", "record"))
SOURCES = {k: name_of("sources." + k) for k in ("said", "proposal", "guess", "none")}
HOLDS, CHANGED, DROPPED = (name_of("states." + k) for k in ("holds", "changed", "dropped"))
CHECK_FIELDS = tuple(name_of(k) for k in ("batch", "day", "config", "spec", "rules", "gaps", "struck", "answers", "record"))
BATCH, DAY, CONFIG, SPEC, RULES, GAPS, STRUCK, ANSWERS, _ = CHECK_FIELDS
NOTHING = orgspec.text("nothing")
NUMBER = re.compile(r"^([RPC]\d+)(?![\w-])")
ANSWERED_MAX = 600                             # of the message they answered: its end, where the question stands


# ------------------------------------------------------------- places and the copy here
def key_of(task):
    return str(task) if task else PROJECT


def copy_path(root, key):
    return os.path.join(root, project_paths.HOME, "rules", "%s.json" % key)


def load(root, key):
    st = core.load_json(copy_path(root, key), {}) if os.path.exists(copy_path(root, key)) else {}
    st = st if isinstance(st, dict) else {}
    return {"url": None, "entries": [], "waiting": [], "checks": {}, "read_at": None} | st


def save(lg, key, st):
    if lg.mode == "apply":
        os.makedirs(os.path.dirname(copy_path(lg.root, key)), exist_ok=True)
        core.save_json(copy_path(lg.root, key), st)


def title_of(task):
    return orgspec.text("rule.title", id=task)


def receipt(lg, task):
    return os.path.join(core.sent_dir(lg), "rules-%s.json" % task)


def url_of(lg, task):
    """The link of the document that holds the rules, or None before the first one."""
    if not task:
        token = (lg.nodes.get("constraints") or {}).get("node_token")
        return lg.wiki_url(token) if token else None
    return (core.load_json(receipt(lg, task), {}) if os.path.exists(receipt(lg, task)) else {}).get("doc")


def ensure_doc(lg, task):
    """The link of the document, made with the first rule. One that a run made without hearing of it is found by its title."""
    if url := url_of(lg, task):
        return url
    if not task:
        raise core.LedgerError("Nothing was written. There is no “%s” yet: ask the scribe to run %sdocs.py ensure-node constraints --apply" % (lg.spec.term("node", "constraints"), RUN))
    parent, title = core.task_home(lg, task, "decisions", "The document with the rules"), title_of(task)
    there = next((n["node_token"] for n in core.child_nodes(lg, core.wiki_space(lg), parent) if n.get("title") == title), None) if lg.mode != "offline" else None
    url = lg.wiki_url(there) if there else lg.create_doc(parent, title, orgspec.text("rule.intro") + "\n")
    if lg.mode == "apply":
        os.makedirs(core.sent_dir(lg), exist_ok=True)
        core.save_json(receipt(lg, task), {"doc": url, "title": title, "parent": parent, "type": "rules", "status": "uploaded", "updated_at": core.now()})
    return url


def read(lg, url):
    """The entries of a document as Feishu has them, rules and checks alike; [] before there is one."""
    if not url or not re.match(r"https?://", url):
        return []
    data = lg.lark("docs", "+fetch", "--doc", url, "--detail", "with-ids")
    return lessons.entries(core.doc_content(data), NUMBER) if data is not None else []


def plain(e):
    return {"id": e["id"], "title": e["title"], "fields": e["fields"]}


def is_rule(e):
    return e["id"][0] != "C"


def current(lg, task):
    """(the entries, the day of the copy or None when Feishu was read). The copy here is brought up to date."""
    key = key_of(task)
    st, url = load(lg.root, key), url_of(lg, task)
    if lg.mode == "offline":
        return st["entries"], st["read_at"]
    try:
        found = read(lg, url)
    except core.LedgerError:
        return st["entries"], st["read_at"] or "?"
    keep(lg, task, url, found)
    return [plain(e) for e in found], None


def keep(lg, task, url, found):
    """Bring the copy in line with what was read. A read does it too, without the write lock: the file is replaced whole."""
    st = load(lg.root, key_of(task))
    entries = [plain(e) for e in found]
    if url and (st["entries"] != entries or st["url"] != url or lg.mode == "apply"):
        st.update(url=url, entries=entries, read_at=core.now())
        os.makedirs(os.path.dirname(copy_path(lg.root, key_of(task))), exist_ok=True)
        core.save_json(copy_path(lg.root, key_of(task)), st)


# ------------------------------------------------------------- an entry
def markdown(number, title, fields, order):
    """An entry as it goes up: what a person said reads as they said it, whatever signs are in it."""
    lines = ["## %s %s" % (number, item_data.literal(title)), "", "| %s | %s |" % (lessons.COLUMN, orgspec.text("lesson.content")), "| --- | --- |"]
    lines += ["| %s | %s |" % (k, lessons.cell(item_data.literal(fields.get(k) or NOTHING))) for k in order if k in fields]
    return "\n".join(lines) + "\n"


def order(fields, first):
    """The fields in their order, and after them what somebody added on the web."""
    return [k for k in first if k in fields] + [k for k in fields if k not in first]


def squeeze(text):
    return "".join(str(text or "").split())


def line(lg, what):
    return orgspec.text("lesson.record", date=core.now()[:10], by=(lg.caller or {}).get("name") or core.RESEARCHER, what=what)


def due(number, title):
    return "%s “%s”" % (number, title)


def put(lg, url, number, title, fields, first, old=None):
    """Append an entry, or write it over the one that stands there."""
    text = markdown(number, title, fields, order(fields, first))
    place = ["--command", "append"] if not old else ["--command", "block_replace", "--start-block-id", old["blocks"][0], "--end-block-id", old["blocks"][-1]]
    lg.lark("docs", "+update", "--doc", url, *place, "--doc-format", "markdown", "--content", "-", write=[due(number, title)], stdin=text if old else "\n" + text)


def next_number(found, letter):
    return "%s%d" % (letter, 1 + max([int(e["id"][1:]) for e in found if e["id"][0] == letter] or [0]))


def whose(task):
    return "project task #%s" % task if task else "the whole project"


# ------------------------------------------------------------- what the researcher said
def session_of(lg, name=None):
    """(name, session ID) of the session named, or of the one that runs the script; the researcher's own holds no claim."""
    claims = pool.load(lg.root)[0]["claims"]
    name = name or (lg.caller or {}).get("name")
    return (name, (claims.get(name) or {}).get("session_id")) if name else (core.RESEARCHER, os.environ.get(pool.SESSION_ENV))


def transcript(lg, session=None):
    """(name, transcript) of the session that runs the script, or of the one named."""
    name, sid = session_of(lg, session)
    path = pool.transcript_of(pool.all_sessions(lg.root).get(sid) or {"session_id": sid}) if sid else None
    if not path:
        raise core.LedgerError("The transcript of %s cannot be found: it holds no claim, or is not on this machine. Give --words '<their words, copied>' and --link <where they stand>" % name)
    return name, path


def heard(lg, snippet=None, at=None, session=None, words=None, link=None):
    """The fields that say what the researcher said, when and where, and what they answered. Words are copied from the transcript;
    words given by hand need the link of the place they stand in."""
    if words:
        if not (link or "").strip():
            raise core.LedgerError("--words is for what the researcher said outside a session, such as in a comment: give --link <where it stands> too. What they said in a session "
                                   "is copied from its transcript: leave --words out, or find it with --said '<some of their words>'")
        return {WORDS: words.strip(), SAID: "%s, %s" % (core.now()[:10], link.strip()), ANSWERED: NOTHING}
    if not (snippet or at):
        raise core.LedgerError("Say which words of the researcher settle this: --said '<some of their words>', or --at <the time they said it>. Only their words make a rule or change one. "
                               "What you would settle yourself, such as a wider exception, you propose to them")
    when = pool.parse_time(at) if at else None
    if at and not when:
        raise core.LedgerError("--at is a time such as 2027-01-01T09:52:00+00:00")
    name, path = transcript(lg, session)
    try:
        found = pool.said(path, pool.load_policy(lg.root), snippet, when.astimezone() if when else None)
    except OSError as e:
        raise core.LedgerError("The transcript of %s cannot be read: %s" % (name, e))
    if not found:
        raise core.LedgerError("The researcher said nothing like that in %s%s. Give other words of theirs with --said, or the session they said it in with --session" % (
            name, ": %s" % snippet if snippet else ""))
    answered = " ".join((found["answered"] or "").split())
    out = {WORDS: found["words"], SAID: "%s, %s" % (found["at"].astimezone().strftime("%Y-%m-%d %H:%M"), name),
           ANSWERED: ("… " + answered[-ANSWERED_MAX:] if len(answered) > ANSWERED_MAX else answered) or orgspec.text("rule.not_known")}
    if found["late"]:
        out[LATE] = " / ".join(" ".join(x.split())[:120] for x in found["late"])
    return out


def reason_of(reason, source):
    """(reason, where it comes from), held against each other."""
    if source not in SOURCES:
        raise core.LedgerError("--reason-from is one of %s" % ", ".join("%s (%s)" % s for s in SOURCES.items()))
    reason = (reason or "").strip()
    if bool(reason) == (source == "none"):
        raise core.LedgerError("With --reason-from none there is no --reason, and with the other three there is one. A reason you think of yourself is a guess: --reason-from guess")
    return reason or NOTHING, SOURCES[source]


def may_ask(lg):
    """Stop when this turn is one that another session began: the researcher is not there to answer."""
    status = pool.all_sessions(lg.root).get(session_of(lg)[1]) or {}
    if lg.caller and status.get("turn_origin") != "researcher":
        raise core.LedgerError("Nothing was written. The researcher did not begin this turn, so nothing is asked now. Record the rule without --ask: the entry asks for its reason when they next write there")


# ------------------------------------------------------------- the actions
def may(lg, what, task):
    me = lg.caller or {}
    if task:
        core.must_be(lg, what, any_claim=True)
    else:
        core.must_be(lg, what, seq=me.get("sequence"), why="a rule of the whole project is written by a coordinator, the entry or the researcher's own session. A task session tells its coordinator")


def task_of(lg, task, project):
    if bool(task) == bool(project):
        raise core.LedgerError("Say whose rule it is: --task <project task ID>, or --project for the whole project")
    return core.item_id_of(task) if task else None


def store(lg, task):
    """Bring to Feishu what an earlier run could not. True when nothing is left."""
    st = load(lg.root, key_of(task))
    if lg.mode != "apply" or not st["waiting"]:
        return True
    for entry in list(st["waiting"]):
        number, url = write_new(lg, task, entry["title"], entry["fields"])
        st = load(lg.root, key_of(task))
        st["waiting"] = [e for e in st["waiting"] if e != entry]
        save(lg, key_of(task), st)
        print("Stored now: the rule %s “%s”, which could not be written before: %s" % (number, entry["title"], url))
    return True


def write_new(lg, task, title, fields):
    """(number, link) of a new rule. One that stands there with the same words is the one a run wrote that stopped: it is not written twice."""
    url = ensure_doc(lg, task)
    found = read(lg, url)
    same = next((e for e in found if is_rule(e) and squeeze(e["title"]) == squeeze(title) and squeeze(e["fields"].get(SAID)) == squeeze(fields[SAID])), None)
    number = same["id"] if same else next_number(found, "R" if task else "P")
    if not same:
        put(lg, url, number, title, fields, FIELDS)
    if lg.mode == "apply":
        after(lg, task, url)
    return number, url


def after(lg, task, url):
    """Read back what was written into the copy here. That it fails does not undo the write."""
    try:
        keep(lg, task, url, read(lg, url))
        if not task:
            import docs
            if (now := docs.exported_now(lg, url)) is not None:
                docs.keep_standing(lg, "constraints", url, now)
    except core.LedgerError as e:
        print("Reminder: Feishu is written, but the copy here is not up to date (%s). The next `ledger.py settled --rules` brings it in line." % core.reason(e))


def add(lg, args):
    task = task_of(lg, args.task, args.project)
    may(lg, "record a rule", task)
    title = " ".join((args.rule or "").split())
    if not title or not (args.proposed_by or "").strip():
        raise core.LedgerError("A rule needs --rule '<what has to be so, or must not be done>' and --proposed-by: researcher, or the session that proposed it")
    reason, source = reason_of(args.reason, args.reason_from)
    if args.reason_from == "proposal" and args.proposed_by == core.BY_RESEARCHER:
        raise core.LedgerError("--reason-from proposal is for a reason that stood in what a session proposed: then --proposed-by names that session")
    if args.ask:
        if args.reason_from in ("said", "proposal"):
            raise core.LedgerError("--ask goes with a guess or no reason: this one has its reason")
        may_ask(lg)
    fields = heard(lg, args.said, args.at, args.session, args.words, args.link)
    fields |= {BY: core.RESEARCHER if args.proposed_by == core.BY_RESEARCHER else args.proposed_by.strip(), REASON: reason, FROM: source,
               PREMISE: (args.premise or "").strip() or NOTHING, UNTIL: (args.until or "").strip() or NOTHING, STATE: HOLDS,
               ASKED: core.now()[:10] if args.ask else NOTHING, RECORD: line(lg, orgspec.text("rule.recorded"))}
    if lg.mode != "apply":
        print("Preview: this would record a rule of %s:\n\n%s" % (whose(task), markdown("R…" if task else "P…", title, fields, order(fields, FIELDS))))
        return
    try:
        store(lg, task)
        number, url = write_new(lg, task, title, fields)
    except core.LedgerError as e:
        if task and not url_of(lg, task) and not (core.receipt_of(lg, task).get("nodes") or {}).get("decisions"):
            raise                                       # no such task here: nothing to keep a rule for
        st = load(lg.root, key_of(task))
        if not any(w["title"] == title and w["fields"][SAID] == fields[SAID] for w in st["waiting"]):
            st["waiting"].append({"title": title, "fields": fields})
        save(lg, key_of(task), st)
        lg.due, lg.done, lg.unsure = [], [], []
        print("Feishu could not be written (%s). The rule is kept here without a number, not stored yet. The next docs.py rule stores it, or %sdocs.py rule store --apply." % (core.reason(e), RUN))
        return
    print("Recorded %s, a rule of %s: %s\n%s" % (number, whose(task), title, url))
    print("Their words: “%s”\nIn answer to: %s" % (fields[WORDS], fields[ANSWERED]))
    if LATE in fields:
        print("They had probably not seen: %s" % fields[LATE])
    if args.ask:
        print("Ask for the reason in this reply, once, with your guess. When they answer: %sdocs.py rule change %s%s --reason '<reason>' --reason-from said --apply" % (RUN, number, " --task %s" % task if task else ""))


def find(lg, task, number):
    """(link, the entry, all entries) of a rule as Feishu has it now."""
    if task and number[:1] != "R" or not task and number[:1] != "P":
        raise core.LedgerError("%s: a rule of a project task is R<number> and goes with --task <ID>; one of the whole project is P<number>, without --task" % number)
    url = url_of(lg, task)
    found = read(lg, url)
    hit = next((e for e in found if e["id"] == number), None)
    if not hit:
        raise core.LedgerError("There is no %s among the rules of %s: see %sledger.py settled --rules%s" % (number, whose(task), RUN, " --task %s" % task if task else ""))
    return url, lessons.whole(hit, title_of(task) if task else lg.spec.term("node", "constraints")), found


def change(lg, number, args):
    """Write what the options name into a rule, and into its History what it was before. The researcher's new words are copied like those of a new rule."""
    task = core.item_id_of(args.task) if args.task else None
    may(lg, "change a rule", task)
    store(lg, task)
    url, hit, _ = find(lg, task, number)
    fields, title, what = dict(hit["fields"]), hit["title"], []
    if args.drop and args.pending:
        raise core.LedgerError("--drop takes the rule out now, and --pending leaves it as it is until the document is approved: give one of them")
    if fields.get(STATE) == DROPPED:
        raise core.LedgerError("%s is dropped already. If it is to hold again, record it as a new rule" % number)
    new = {}
    if args.reason or args.reason_from:
        new[REASON], new[FROM] = reason_of(args.reason or (fields.get(REASON) if fields.get(REASON) != NOTHING else ""), args.reason_from)
    new |= {k: v.strip() for k, v in ((PREMISE, args.premise), (UNTIL, args.until)) if v}
    rule = " ".join((args.rule or "").split())
    if args.pending and (new or rule):
        raise core.LedgerError("With --pending the rule stays as it is: it stands in something signed or approved. Leave the other options out")
    if not (new or rule or args.drop or args.pending):
        raise core.LedgerError("Say what changes: --rule, --reason with --reason-from, --premise, --until, --drop or --pending <link>")
    said = heard(lg, args.said, args.at, args.session, args.words, args.link)
    if args.pending:
        what.append(orgspec.text("rule.pending", link=args.pending, words=said[WORDS]))
    elif args.drop:
        new[STATE] = DROPPED
        what.append(orgspec.text("rule.dropped", words=said[WORDS]))
    else:
        was = ["%s: %s" % (k, fields.get(k) or NOTHING) for k in new if squeeze(fields.get(k)) != squeeze(new[k])] + (["%s: %s" % (name_of("rule"), title)] if rule and rule != title else [])
        if not was:
            print("%s says that already. Nothing was written: %s" % (number, url))
            return
        if rule or PREMISE in new or UNTIL in new:
            new[STATE] = CHANGED
        what.append(orgspec.text("rule.changed", words=said[WORDS], was=orgspec.text("semicolon").join(was)))
        title = rule or title
    fields |= new
    fields[RECORD] = lessons.with_record(fields, line(lg, what[0]))
    if fields[RECORD] == hit["fields"].get(RECORD):
        print("%s says that already. Nothing was written: %s" % (number, url))
        return
    put(lg, url, number, title, fields, FIELDS, hit)
    if lg.mode != "apply":
        print("Preview: %s would read:\n\n%s" % (number, markdown(number, title, fields, order(fields, FIELDS))))
        return
    after(lg, task, url)
    print("%s %s: %s\n%s" % (number, "stays as it is until the document is approved" if args.pending else "is dropped" if args.drop else "is changed", title, url))


def ask(lg, numbers, args):
    """Note that the researcher is asked for the reasons of these rules in this reply. A rule that was asked about is refused."""
    task = core.item_id_of(args.task) if args.task else None
    may(lg, "ask for a reason", task)
    numbers = [n for n in re.split(r"[,\s]+", " ".join(numbers)) if n]
    if not 1 <= len(numbers) <= 2:
        raise core.LedgerError("Ask for the reasons of one or two rules at a time, no more")
    may_ask(lg)
    store(lg, task)
    hits = [find(lg, task, n)[:2] for n in numbers]
    for _, hit in hits:
        f = hit["fields"]
        if f.get(STATE) == DROPPED:
            raise core.LedgerError("Nothing was written. %s is dropped: nobody needs its reason" % hit["id"])
        if (f.get(ASKED) or NOTHING) != NOTHING:
            raise core.LedgerError("Nothing was written. The researcher was asked for the reason of %s on %s already. It is not asked again: the guess stays a guess" % (hit["id"], f[ASKED]))
        if f.get(FROM) in (SOURCES["said"], SOURCES["proposal"]):
            raise core.LedgerError("Nothing was written. %s has its reason: %s" % (hit["id"], f.get(REASON)))
    for number in numbers:
        url, hit, _ = find(lg, task, number)            # anew: the blocks of the one before have moved
        fields = dict(hit["fields"]) | {ASKED: core.now()[:10]}
        put(lg, url, number, hit["title"], fields, FIELDS, hit)
        print("%s: %s “%s” Guess: %s" % (number, "ask now." if lg.mode == "apply" else "Preview: this would note that you ask.", hit["title"], fields.get(REASON)))
    if lg.mode == "apply":
        after(lg, task, url)


# ------------------------------------------------------------- the check before a formal batch
def digest(*parts):
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]


def rules_digest(lg, task):
    """A digest of the rules that hold for a task, its own and the project's: not of their history, nor of whether a reason was asked for."""
    out = []
    for where in (task, None):
        out += sorted((e["id"], squeeze(e["title"]), *(squeeze(e["fields"].get(k)) for k in (REASON, FROM, PREMISE, UNTIL, STATE)))
                      for e in current(lg, where)[0] if is_rule(e))
    return digest(out)


def config_digest(lg, path):
    full = core.find_file(lg, path)
    if not full:
        return None
    with open(full, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()[:12]


def spec_links(lg, it):
    return [link for link in (lg.text_of(it, slot) for slot in ("spec_doc", "code_spec")) if link]


def checked(lg, args):
    """Record what the check before a formal batch found. Run again for the same batch it adds to what stands there: an answer of the
    researcher, with the number of the rule it became, counts as looked at."""
    task = task_of(lg, args.task, False)
    may(lg, "record a check", task)
    batch = " ".join((args.batch or "").split())
    if not batch or not args.config:
        raise core.LedgerError("A check needs --batch <name of the batch> and --config <the file with its configuration>")
    sha = config_digest(lg, args.config)
    if not sha:
        raise core.LedgerError("There is no file %s: --config is the configuration the batch runs with" % args.config)
    store(lg, task)
    it = lg.item(task)
    specs = spec_links(lg, it) if it else []
    url = ensure_doc(lg, task)
    found = read(lg, url)
    old = next((e for e in found if not is_rule(e) and squeeze(e["fields"].get(BATCH)) == squeeze(batch)), None)
    rules = {e["id"] for e in found + current(lg, None)[0] if is_rule(e)}
    gaps, struck, answers = ([" ".join(x.split()) for x in given or []] for given in (args.gap, args.struck, args.answered))
    for text in answers:
        if not rules.intersection(re.findall(r"[RP]\d+", text)):
            raise core.LedgerError("--answered '<gap>: R<number>' names the rule that the researcher's answer was recorded as (%sdocs.py rule add): %s" % (RUN, text))
    same = old and old["fields"].get(CONFIG, "").endswith(sha)
    if answers and not (gaps or struck) and not same:
        raise core.LedgerError("There is no check of batch %s with this configuration, so nothing was asked yet: run the check first" % batch)
    semicolon = orgspec.text("semicolon")

    def more(field, new):
        before = [x for x in [old["fields"].get(field)] if x and x != NOTHING] if same else []
        return semicolon.join(before + [x for x in new if not any(squeeze(x) in squeeze(b) for b in before)]) or NOTHING
    fields = {BATCH: batch, DAY: core.now()[:10], CONFIG: "%s, %s" % (os.path.relpath(core.find_file(lg, args.config), lg.root), sha), SPEC: semicolon.join(specs) or NOTHING,
              RULES: ", ".join(sorted(rules, key=lambda n: (n[0], int(n[1:])))) or NOTHING, GAPS: more(GAPS, gaps), STRUCK: more(STRUCK, struck), ANSWERS: more(ANSWERS, answers)}
    note = line(lg, orgspec.text("rule.answered" if answers else "rule.looked"))
    fields[name_of("record")] = lessons.with_record(old["fields"], note) if old else note
    number = old["id"] if old else next_number(found, "C")
    put(lg, url, number, orgspec.text("rule.check", batch=batch), fields, CHECK_FIELDS, lessons.whole(old, title_of(task)) if old else None)
    if lg.mode != "apply":
        print("Preview: this would record the check of batch %s." % batch)
        return
    after(lg, task, url)
    st = load(lg.root, task)
    st["checks"][batch] = {"config": os.path.relpath(core.find_file(lg, args.config), lg.root), "config_sha": sha, "spec": specs, "rules_sha": rules_digest(lg, task), "at": core.now(), "number": number}
    save(lg, task, st)
    print("Recorded: the check of batch %s, %s: %s" % (batch, "gaps: %s" % fields[GAPS] if fields[GAPS] != NOTHING else "no gap", url))


def refuse_unchecked(lg, task, it):
    """Stop the scribe from confirming the step before the official runs while no check of a batch fits what holds now."""
    checks, why = load(lg.root, task)["checks"], []
    how = ("Before the first official batch a new subagent looks for cases and checks that will not be done (.claude/solo-lab/templates/gap-check.md). The session that starts "
           "the batch records it: %sdocs.py rule checked --task %s --batch <name> --config <file> --apply" % (RUN, task))
    if not checks:
        raise core.LedgerError("Nothing was written. Of #%s this step cannot be confirmed: no check before a formal batch is recorded. %s" % (task, how))
    rules, specs = rules_digest(lg, task), spec_links(lg, it)
    for batch, c in checks.items():
        off = [what for what, now, then in (("its configuration %s" % c["config"], config_digest(lg, c["config"]), c["config_sha"]), ("the rules", rules, c["rules_sha"]),
                                            ("the approved spec", specs, c["spec"])) if now != then]
        if not off:
            return
        why.append("%s: %s changed since" % (batch, " and ".join(off)))
    raise core.LedgerError("Nothing was written. Of #%s this step cannot be confirmed: the check is out of date (%s). %s\nWhen only an answer of the researcher to a gap came in as a rule, "
                           "add --answered '<gap>: <number of the rule>' and run no new check" % (task, "; ".join(why), how))


# ------------------------------------------------------------- reading
def known(root):
    """The project tasks that have rules here, and the project itself when it has: their keys."""
    folder = os.path.join(root, project_paths.HOME, "rules")
    return sorted(n[:-5] for n in os.listdir(folder) if n.endswith(".json")) if os.path.isdir(folder) else []


def count(root, task=None):
    """How many rules hold, by the copies here: of a project task with those of the project, or of all."""
    keys = [str(task), PROJECT] if task else known(root)
    return sum(1 for k in keys for e in load(root, k)["entries"] if is_rule(e) and e["fields"].get(STATE) != DROPPED)


def show(lg, task=None, keyword=None, cards=None):
    """`ledger.py settled --rules`: a line for each rule that holds, or with cards the whole entry of those named."""
    task = core.item_id_of(task) if task else None
    wanted = [n for n in re.split(r"[,\s]+", cards or "") if n]
    places = [task, None] if task else [None] + [k for k in known(lg.root) if k != PROJECT]
    shown = 0
    for where in places:
        found, day = current(lg, where)
        st = load(lg.root, key_of(where))
        rules = [e for e in found if is_rule(e)]
        rows = [e for e in rules if (e["id"] in wanted if wanted else e["fields"].get(STATE) != DROPPED)
                and (not keyword or keyword.lower() in json.dumps([e["title"], e["fields"]], ensure_ascii=False).lower())]
        waiting = [] if wanted else [w for w in st["waiting"] if not keyword or keyword.lower() in json.dumps(w, ensure_ascii=False).lower()]
        if rows or waiting or day and url_of(lg, where):
            print("Rules of %s%s%s" % (whose(where), ": " + url_of(lg, where) if url_of(lg, where) else "",
                                       ". Feishu cannot be read: this is the copy of %s. Tell the researcher so when you go by it" % day[:16].replace("T", " ") if day else ""))
        for e in rows:
            f = e["fields"]
            print(markdown(e["id"], e["title"], f, order(f, FIELDS)) if wanted else "- %s %s. Reason (%s): %s%s" % (
                e["id"], e["title"].rstrip("."), f.get(FROM) or "?", f.get(REASON) or NOTHING, "" if f.get(FROM) in (SOURCES["said"], SOURCES["proposal"]) or (f.get(ASKED) or NOTHING) != NOTHING
                else " [not asked for yet]"))
        for w in waiting:
            print("- (no number, not stored in Feishu yet) %s. Reason (%s): %s" % (w["title"].rstrip("."), w["fields"][FROM], w["fields"][REASON]))
        shown += len(rows) + len(waiting)
    if wanted and shown < len(wanted):
        raise core.LedgerError("Not every one of %s is a rule there: see the list without --cards, and give --task for R numbers" % ", ".join(wanted))
    print("%d rule%s." % (shown, "" if shown == 1 else "s"))
    if task and lg.mode != "offline" and (specs := spec_links(lg, lg.item(task) or {})):
        print("The approved spec has rules of its own, which are not listed here: %s" % ", ".join(specs))


# ------------------------------------------------------------- the command line
ACTIONS = ("add", "change", "ask", "checked", "store")


def run(lg, args):
    words = args.target or []
    if (args.action in ("change", "ask")) != bool(words) or args.action == "change" and len(words) > 1:
        raise core.LedgerError("rule change takes one number, rule ask one or two, the other actions none")
    if args.action == "add":
        return add(lg, args)
    if args.action == "change":
        return change(lg, words[0], args)
    if args.action == "ask":
        return ask(lg, words, args)
    if args.action == "checked":
        return checked(lg, args)
    for key in known(lg.root):
        store(lg, None if key == PROJECT else key)
    print("Nothing waits to be stored." if lg.mode == "apply" else "Preview: %d rules wait to be stored." % sum(len(load(lg.root, k)["waiting"]) for k in known(lg.root)))


def add_parser(sub):
    p = sub.add_parser("rule")
    p.add_argument("action", choices=ACTIONS)
    p.add_argument("target", nargs="*", help="the number of a rule, such as R3 or P1")
    p.add_argument("--task", help="the ID of the project task whose rule it is")
    p.add_argument("--project", action="store_true", help="a rule of the whole project: it goes into “Constraints”")
    p.add_argument("--rule", help="what has to be so, or must not be done, in one sentence")
    p.add_argument("--proposed-by", help="researcher, or the session that proposed it")
    p.add_argument("--reason", help="why the rule is there")
    p.add_argument("--reason-from", help="where the reason comes from: %s" % ", ".join("%s (%s)" % s for s in SOURCES.items()))
    p.add_argument("--premise", help="what was true when it was set, and what it rests on")
    p.add_argument("--until", help="when it no longer holds, and what it does not hold for")
    p.add_argument("--said", help="some of the researcher's words that settle it, to find what they said")
    p.add_argument("--at", help="the time they said it, in place of --said")
    p.add_argument("--session", help="the session they said it in, when it was not this one")
    p.add_argument("--words", help="their words, copied, when they were said outside a session; with --link")
    p.add_argument("--link", help="where those words stand")
    p.add_argument("--ask", action="store_true", help="your reply asks for the reason: it is asked once")
    p.add_argument("--drop", action="store_true", help="the rule holds no longer")
    p.add_argument("--pending", help="the link of the signed or approved document the rule stands in: its change is asked for")
    p.add_argument("--batch", help="checked: the name of the formal batch")
    p.add_argument("--config", help="checked: the file with the configuration of the batch")
    p.add_argument("--gap", action="append", help="checked: a case or a check that will not be done, one each")
    p.add_argument("--struck", action="append", help="checked: what the subagent reported and is no gap, with why")
    p.add_argument("--answered", action="append", help="checked: '<gap>: <number of the rule the answer became>'")
    p.add_argument("--apply", action="store_true")
    return p
