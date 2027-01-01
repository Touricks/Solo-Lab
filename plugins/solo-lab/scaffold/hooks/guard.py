#!/usr/bin/env python3
"""PreToolUse guard for a project set up by the solo-lab plugin.

Reads the hook input JSON on stdin and answers Bash, Monitor, Edit, Write,
NotebookEdit, Agent and AskUserQuestion calls, and the desktop app's terminal and turn
wrap-up tools (mcp__<server>__run_in_terminal, mcp__<server>__wrap_up), based on
policy.json and lark-risk.json in this directory. Two kinds of checks:
- hard rules guard data: only the one claimed scribe session writes the work items (workitem.py asks
  again who runs it, for the ways to run it this hook does not read), the project's knowledge base is
  written through docs.py alone and Feishu messages are sent by the entry alone (1.1.9: the knowledge
  base is known by the space, nodes and documents written down locally, and every other Feishu write is
  let through), the evaluation protocol's files stay read-only, high-risk and --yes Feishu commands are
  the researcher's, the hooks, settings, role definitions and claims under .claude/ are not edited,
  Agent calls carry no name, pool sessions do not dispatch the scribe with the Agent tool, do not
  switch branches, stash or pull in the shared directory, and claim, pre-register and release only as
  allowed.
  Edits of .claude/ (Edit, Write, NotebookEdit) are denied in every session. Edits of the
  evaluation protocol's files are denied in a pool session and ask in a quality session
  and, from 1.0.6, in the researcher's own. The other hard rules ask in the researcher's
  own session. What a prompt says is in dialogs.py, apart from what a refused session reads.
  Where a rule asks, it denies under bypassPermissions or dontAsk, where no prompt can appear.
  What else a shell command does is not this hook's business (1.0.6): deleting, moving
  or overwriting files, sudo, ssh, git push and the like get no answer here and go
  through Claude Code's own permission checks; the irreversible list and the pending
  decisions' frozen actions are kept by the rules and the package check, not here.
  An allow from this hook skips those checks for the whole command, so it is given only
  when the hook judged the whole command: nothing in it but lark-cli, meegle and the
  project's own ledger scripts, with cd between them (feishu_cmd.Parsed.plain), and no call
  among them that is not for the hook to allow (left_alone).
  What is judged is what the command types out (1.3.0, the researcher, 2026-12-24): no script is opened, and
  the code of a python -c, a here-document or a pipe is not read. What the text does not show is let through,
  but in three cases: a message or a mail may go out by it (may_send), the words behind a name it does not show
  are a high-risk command's or carry --yes (feishu_cmd.told_by_words), or git switches, stashes or resets in a
  directory it does not show (git_switch).
  A Feishu read or the scribe's write with anything else on the line (&& sudo ..., ; git
  push, > a file, sudo in front, inside $(...) or sh -c) gets no answer instead of allow;
  deny and ask are answered as before.
- soft rules are the dispatch norms: they never block, they add a reminder to the
  model's context and a line to .claude/logs/guard.jsonl.
A turn another agent session started (turn_origin agent, written by inbox.py) has nobody
to answer a question, so in a pool session the wrap-up keeps its recap and loses ask,
actions and blocked (allow with updatedInput), and AskUserQuestion is denied. The one
exception: the entry may ask in the turn that registered a decision that jumps the queue
(ask_ok in its status file). guard.jsonl records each case under agent_turn_gate:
stripped, denied or allowed_urgent, and for every wrap-up whether it asked something (asked)
in whose turn (turn_origin). The researcher's turns and the app's are left alone.
Anything unexpected in a hard check exits 2, which blocks the call: Claude Code
treats other non-zero exits as non-blocking, so failing open must be avoided
explicitly. Settings deny and ask rules still apply after this hook answers allow.
"""
import datetime
import fnmatch
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import dialogs  # noqa: E402
import feishu_cmd as fc  # noqa: E402
import pool  # noqa: E402
import project_paths  # noqa: E402

POLICY_VERSION = 18


def glob_regex(pattern):
    out, i = [], 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    return "".join(out)


def matches(rel, patterns):
    return any(re.fullmatch(glob_regex(p), rel) for p in patterns)


class Verdict:
    ORDER = {None: 0, "allow": 1, "ask": 2, "deny": 3}

    def __init__(self, decision=None, reason="", gate=None, note=""):
        self.decision, self.reasons, self.updated = decision, [reason] if reason else [], None
        self.gate = gate                        # agent_turn_gate in guard.jsonl: stripped, denied, allowed_urgent
        self.notes = [note] if note else []     # for the model's context; not a soft-rule hit

    def merge(self, other):
        top = max(self, other, key=lambda v: self.ORDER[v.decision])
        if self.decision != other.decision and "ask" in (self.decision, other.decision):
            self.reasons = list(top.reasons)    # an ask is said to the researcher: it goes with no reason of another kind
        else:
            self.reasons.extend(r for r in other.reasons if r not in self.reasons)
        self.decision = top.decision
        self.gate = self.gate or other.gate
        self.notes.extend(n for n in other.notes if n not in self.notes)
        return self


def refuse(who, data, reason, asked):
    """Ask in the researcher's own session, in the words of `asked` (one of dialogs.ASK); deny everywhere else, and
    wherever no prompt can appear, for `reason`."""
    if not who.researcher:
        return Verdict("deny", reason)
    mode = data.get("permission_mode")
    if mode in pool.BYPASS_MODES:
        return Verdict("deny", "%s The permission mode is %s now, and the confirmation cannot come up: ask the researcher to run it in their own terminal." % (reason, mode))
    return Verdict("ask", asked)


def project_root(data):
    return os.path.normpath(os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or os.getcwd())


# --------------------------------------------------------------- Bash
def tag_comment(args, tag):
    """Return new args with the session tag prefixed to the comment, or None."""
    new = list(args)
    for i, a in enumerate(new):
        if a == "--content" and i + 1 < len(new):
            if not new[i + 1].lstrip().startswith(tag):
                new[i + 1] = "%s %s" % (tag, new[i + 1])
            return new
        if a.startswith("--content="):
            value = a.split("=", 1)[1]
            if not value.lstrip().startswith(tag):
                new[i] = "--content=%s %s" % (tag, value)
            return new
    for i, a in enumerate(new):
        if a == "--params" and i + 1 < len(new):
            try:
                obj = json.loads(new[i + 1])
            except ValueError:
                return None
            if isinstance(obj, dict) and isinstance(obj.get("content"), str):
                if not obj["content"].lstrip().startswith(tag):
                    obj["content"] = "%s %s" % (tag, obj["content"])
                    new[i + 1] = json.dumps(obj, ensure_ascii=False)
            return new
    return new


def as_needed(policy, c):
    ident = policy["identity"]
    domain = c["pos"][0] if c["pos"] else ""
    if domain in ident["user_domains"]:
        return "user"
    if c["key"] in ident["bot_commands"]:
        return "bot"
    return None


DOC_DOMAINS = ("docs", "wiki", "drive", "markdown")      # where documents live: what is in the knowledge base goes through docs.py
# What a session does with a command only the researcher runs (1.1.6: a researcher to-do says what, why and when it counts as done).
ASK_RESEARCHER = ("record it as a researcher to-do: python3.12 -I .claude/solo-lab/bin/todo.py add --text '<the whole command>' "
                  "--why '<why it has to run, and what is held up without it>' --done-when '<how to tell that it has run>' --tried '<that it was refused, and by what>'.")
AS_HINT = {"user": "commands for the knowledge base, documents and cloud space run as the researcher, with --as user",
           "bot": "messages and event subscriptions run as the bot, with --as bot"}
DOCS_PY = ("Documents in the knowledge base are written only by the document script: upload with docs.py upload, revise with docs.py revise, add supporting material for the researcher with docs.py page, "
           "write status blocks and handoff notes with docs.py status-block and append, and quick decisions with docs.py brief. "
           "A field document that a new version has replaced need not be deleted: it is hung under the new one when the scribe fills in the field; when one really has to go, record it as a researcher to-do (todo.py add).")
IM_PATH = re.compile("/open-apis/(%s)" % fc.MESSAGE_PATHS)
# 1.1.9, the researcher's ruling of 2026-12-01: mail that goes out, and a change of the mailbox's rules (one can
# forward the mail away for good), are messages: no session runs them, the entry neither, a subagent neither; the
# researcher's own session is asked. A draft and a read are let through. +draft-send, +send-receipt, +rule-create and
# +rule-update are high-risk writes in the catalog, and stay denied with them.
MAIL_PATH = "/open-apis/mail/"
MAIL_DRAFTS = ("mail +send", "mail +reply", "mail +reply-all", "mail +forward")      # these send only with --confirm-send
MAIL_OUT = ("mail +share-to-chat", "mail +draft-send", "mail +send-receipt", "mail user_mailbox.drafts send")
MAIL_RULES = ("mail +rule-", "mail user_mailbox.rules ")
NO_MAIL = {"send": "(%s) cannot send Feishu mail: mail goes out in the name of the researcher, and no session sends it. A draft may be saved (leave out --confirm-send); when it is to be sent, tell the researcher, who sends it.",
           "out": "(%s) cannot send Feishu mail: mail goes out in the name of the researcher, and no session sends it. When it is to be sent, tell the researcher, who sends it.",
           "rule": "(%s) cannot change the mail rules: a rule stays in force and can pass the researcher's mail on by itself, so no session changes one. When it is to be changed, tell the researcher, who changes it."}


def mail_kind(c, args):
    """send, out or rule for a lark-cli call that sends mail or changes the mailbox's rules; None otherwise. A
    read never does (+rule-list, +rule-get); the four send commands do only with --confirm-send, looked for among the
    words as typed: a flag this file does not know (--no-signature) would have taken it for its value."""
    key = c["key"]
    if c["tier"] == "read":
        return None
    if key in MAIL_DRAFTS:
        return "send" if fc.typed_on(args, "--confirm-send") else None
    if key.startswith(MAIL_RULES):
        return "rule"
    return "out" if key in MAIL_OUT else None


def no_mail(who, data, kind):
    return refuse(who, data, NO_MAIL[kind] % who.label, dialogs.ASK["mail_" + kind])


# The token in a Feishu link: what follows /wiki/space/, /wiki/ or /docx/.
WIKI_LINK = re.compile(r"/(?:wiki/space|wiki|docx)/([A-Za-z0-9_-]+)")
LINK_KEYS = ("parent", "under")                       # receipt keys that hold a bare node token (or a work item ID)
# What a command writes, not where: a body that links a document of the knowledge base does not write into it.
BODY_FLAGS = ("--content", "--markdown", "--text", "--title", "--new-title", "--summary", "--description", "--pattern",
              "--reference-map")
API_METHODS = ("GET", "HEAD", "POST", "PUT", "PATCH", "DELETE")
# 1.3.0: what the text does not show is let through, but for a message or a mail: what went out does not come back.
MAY_SEND = ("(%s) This lark-cli command may send a message or a mail, and its text does not show whether it does: %s holds a variable "
            "or a command substitution that cannot be put in. Write the subcommand and the sending flag out.")
# A value that names a target is one of these, whole: a URL, a path, a bare token. A text with a link in it does not.
URL = re.compile(r"https?://[^\s/]+(/\S*)?")
API_PATH = re.compile(r"/?[A-Za-z0-9_.-]+(/[A-Za-z0-9_.:%${}()-]*)+(\?\S*)?")     # /open-apis/im/v1/messages/$ID/reply too
TOKEN = re.compile(r"[A-Za-z0-9_.-]+")


# What a target of wiki_marks is, by its kind, in the words a session reads; dialogs.WHERE has the researcher's.
WHERE = {"document": "document %s", "above": "node %s (the one above %s)", "node": "node “%s”", "space": "knowledge space (space_id %s)"}


def said(words, what):
    """One target of wiki_marks in `words` (WHERE or dialogs.WHERE); a path stands as it is."""
    return what if isinstance(what, str) else words[what[0]] % tuple(said(words, one) for one in what[1:])


def wiki_marks(root):
    """{token: what it is, for said()} for the project's knowledge base as it is written down here (1.1.9): the space and the
    nodes of .solo-lab/feishu/ids.json, and the documents and parent nodes in the receipts under
    .solo-lab/packages/sent/. Nothing is asked of Feishu: a target that is not written down here is let through."""
    marks = {}
    for path, rec in receipts(os.path.join(root, project_paths.HOME, "packages", "sent")):
        doc = next((v for v in (rec.get("doc"), rec.get("docx")) if isinstance(v, str) and v), None)
        name = ("document", doc) if doc else os.path.relpath(path, root)
        for value in strings(rec):                    # a link on its own: one in the researcher's words names no document of ours
            for token in WIKI_LINK.findall(value) if URL.fullmatch(value.strip()) else ():
                marks.setdefault(token, name)
        for key in LINK_KEYS:
            value = rec.get(key)
            if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]+", value) and not value.isdigit():
                marks.setdefault(value, ("above", value, name))
    wiki = (fc.load_json(os.path.join(root, project_paths.HOME, "feishu", "ids.json"), {}) or {}).get("wiki") or {}
    for key, node in (wiki.get("nodes") or {}).items():           # the skeleton nodes' names win over a receipt's link
        if isinstance(node, dict):
            for token in (node.get("node_token"), node.get("obj_token")):
                if isinstance(token, str) and token:
                    marks[token] = ("node", node.get("title") or key)
    if wiki.get("space_id"):
        marks[str(wiki["space_id"])] = ("space", wiki["space_id"])
    return marks


def receipts(sent):
    for base, _, files in os.walk(sent):
        for name in sorted(files):
            if name.endswith(".json"):
                rec = fc.load_json(os.path.join(base, name))
                if isinstance(rec, dict):
                    yield os.path.join(base, name), rec


def strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from strings(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from strings(v)


def arg_tokens(value):
    """The tokens one argument names: a JSON value's strings, each read the same way; a whole URL or path, its
    segments (a Feishu link's token among them); a bare token, itself. A text that only mentions a link (a body, a
    summary, a sentence in a JSON field) names nothing: it does not say where the command writes."""
    text = value.strip()
    if text[:1] and text[0] in "{[":
        try:
            parsed = json.loads(text)
        except ValueError:
            return set()
        out = set()
        for inner in strings(parsed):
            out |= arg_tokens(inner)
        return out
    url = URL.fullmatch(text)
    if url:
        text = url.group(1) or ""
    if url or API_PATH.fullmatch(text):
        return {part for part in re.split(r"[?#]", text)[0].split("/") if part}
    return {text} if TOKEN.fullmatch(text) else set()


def api_call(args):
    """(method, paths) of `lark-cli api ...` as lark-cli takes it: the first word that names a method, wherever the
    flags put it, and every word that is a URL or a path, each with /open-apis/ in front as lark-cli puts it on a
    path that lacks it."""
    words = [a for a in args[1:] if a and not a.startswith("-")]
    method = next((w.upper() for w in words if w.upper() in API_METHODS), "")
    paths = []
    for w in words:
        url = URL.fullmatch(w)
        path = (url.group(1) or "/") if url else w if API_PATH.fullmatch(w) else None
        if path is not None:
            path = "/" + re.split(r"[?#]", path)[0].lstrip("/")
            paths.append(path if path.startswith("/open-apis/") else "/open-apis" + path)
    return method, paths


def wiki_target(root, c):
    """What of the knowledge base a command names, or None: any of its values, positional or behind a flag other
    than the body's (BODY_FLAGS), that is a token written down in wiki_marks."""
    values = [v for v in c["pos"][1:] if isinstance(v, str)] + [
        v for flag, vs in c["flags"].items() if flag not in BODY_FLAGS for v in vs if isinstance(v, str)]
    named = set()
    for value in values:
        named |= arg_tokens(value)
    if not named:
        return None
    marks = wiki_marks(root)
    return next((marks[t] for t in sorted(named) if t in marks), None)


# Calls the hook answers neither allow nor deny (1.3.0), beside those left_alone tells by other marks: they write files here
# (with no --output too: a record read of base saves ndjson), publish or share (to anyone, it can be), bring somebody into a
# meeting, or change a login or lark-cli's settings.
LEFT_ALONE = re.compile(r"(auth|config|profile) .*|\S+ \+\S*download\S*|drive \+(export|pull|sync|version-get)|base \+record-(get|list|search)"
                        r"|base \+(form|dashboard)-share-update|docs \+script|note \+transcript|slides \+screenshot"
                        r"|vc \+meeting-(invite|join|screenshot)|apps \+(export|db-data-export|env-pull|init|git-credential-(init|remove)|"
                        r"plugin-(un)?install|html-publish|release-create|access-scope-set)")
WRITES_HERE = re.compile(r"-o.*|--(output(-dir|-path)?|download-resources|transcript)(=.*)?", re.S)


def left_alone(inv, c):
    """Is this a call Claude Code's own permission checks decide on: one of the above, one that decides an approval through
    lark-cli api, or one lark-cli's catalog does not hold?"""
    if c["help"] or c["dry_run"]:
        return False
    if inv.cli == "meegle":                           # its -o is a format
        return c["key"] == "attachment +download"
    method, paths = api_call(inv.args) if c["pos"][:1] == ["api"] else ("", [])
    return bool(c["tier"] == "unknown" or LEFT_ALONE.fullmatch(c["key"]) or any(map(WRITES_HERE.fullmatch, inv.args))
                or method not in ("GET", "HEAD") and any(p.startswith("/open-apis/approval/") for p in paths))


def may_send(inv, c, paths):
    """The words that hide whether a lark-cli call sends a message or a mail; [] when it can be seen. Hidden: what it
    does as a whole (lark-cli "$@"), the subcommand of im, vc and mail, the service an api call names (the word after
    /open-apis/ in paths, those that can be read, or the whole path), and a mail's sending flag (a bare word or a flag's
    name with a $ in it)."""
    pos = c["pos"]
    family = pos[0] if pos else ""
    if not family or "$" in family or family.startswith("+"):
        return sorted(inv.unseen)
    if family == "api":
        return [w for w in pos[1:] if "$" in w] if not paths or any("$" in p.split("/")[2] for p in paths) else []
    if family in ("im", "vc"):
        return [w for w in pos[1:2] if "$" in w]
    if family == "mail" and c["tier"] != "read":
        return [w for w in pos[1:] + list(c["flags"]) if "$" in w]
    return []


def check_lark(inv, c, who, policy, data, soft, rewritable):
    """1.1.9: a write into the project's knowledge base goes through docs.py, a Feishu message is the entry's;
    every other Feishu write is let through, with --as as the identity rule says (the researcher, 2026-12-01).
    High-risk writes and --yes stay the researcher's."""
    key, pol, name = c["key"], who.pol, who.label
    if c["help"]:
        return Verdict("allow", "shows the help"), None
    if c["yes"]:                                      # 1.1.0: no session has a high-risk command of its own any more
        return Verdict("deny", "Only the researcher runs a command with --yes. Do not add --yes yourself; " + ASK_RESEARCHER), None
    if c["tier"] == "high-risk-write":
        return Verdict("deny", "%s is high-risk-write, and only the researcher runs it: " % key + ASK_RESEARCHER), None
    if c["dry_run"]:
        return Verdict("allow", "--dry-run is only a preview"), None
    domain, paths = c["pos"][0] if c["pos"] else "", []
    if domain == "api":                               # the catalog takes every api call for a write, GET included
        method, paths = api_call(inv.args)
        key = "api " + method
        if method in ("GET", "HEAD"):
            return Verdict("allow", "a read command"), None
        if any(map(IM_PATH.match, paths)):
            return refuse(who, data, "(%s) cannot write Feishu messages with lark-cli api: only the entry sends messages, with im +messages-send and im +messages-reply." % name,
                          dialogs.ASK["message"] % key), None
        mail = [p for p in paths if p.startswith(MAIL_PATH)]
        if mail:
            return no_mail(who, data, "rule" if any("/rules" in p for p in mail) else "out"), None
    hidden = may_send(inv, c, paths)
    if hidden:
        asked = dialogs.SEP.join(hidden).replace("$(xargs)", dialogs.XARGS)[:200]
        return refuse(who, data, MAY_SEND % (name, ", ".join(hidden)[:200]), dialogs.ASK["may_send"] % asked), None
    kind = mail_kind(c, inv.args)
    if kind:
        return no_mail(who, data, kind), None
    new_args = None
    need = as_needed(policy, c)
    if need and c["as"] != need:
        if c["tier"] == "read":
            soft.append("%s: %s." % (key, AS_HINT[need]))
        elif c["as"] is None and rewritable:
            new_args = list(inv.args) + ["--as", need]
        else:
            return Verdict("deny", "%s is a write command: %s. Under the wrong identity, what it writes would stand under somebody else's name." % (key, AS_HINT[need])), None
    if c["tier"] == "read":
        return Verdict("allow", "a read command"), new_args
    if key in pol.get("lark_write", ()):
        return Verdict("allow", "%s is on the write list of %s" % (key, name)), new_args
    if domain in DOC_DOMAINS or domain == "api":
        hit = wiki_target(project_root(data), c)
        if hit:
            return refuse(who, data, "(%s) this command writes to the knowledge base of the project: %s. %s" % (name, said(WHERE, hit), DOCS_PY),
                          dialogs.ASK["wiki"] % (said(dialogs.WHERE, hit), key)), new_args
        return Verdict("allow", "%s does not write to the knowledge base of the project" % key), new_args
    if domain == "im" and key != "im +messages-resources-download" or key == fc.MEETING_MESSAGE:      # the first is a read
        asked = dialogs.ASK["message"] % key
        if who.role == policy.get("entry_role"):
            return refuse(who, data, "(%s) cannot run the write command %s: send Feishu messages with im +messages-send and im +messages-reply." % (name, key), asked), new_args
        return refuse(who, data, "(%s) cannot run write commands for Feishu messages: only the entry sends messages." % name, asked), new_args
    return Verdict("allow", "%s is no write command for the knowledge base or for messages" % key), new_args


def to_the_scribe(who, policy, ask):
    """How a session gets a work item written, the last words of a refusal: `ask`, which sends it to the scribe.
    The entry talks to the researcher and the router alone, and what it wrote itself is registered through the
    router: until 1.1.8 the refusal sent the entry to the scribe as it does every other session."""
    if who.role != policy.get("entry_role"):
        return ask
    router = policy.get("router_role", "pmo-router")
    return "Give the path of the draft, or what is to be done, to the router %s, which asks the scribe; you do not turn to the scribe yourself." % ((policy["agents"].get(router) or {}).get("fixed_session") or router)


def check_meegle(inv, c, who, policy, data, soft, rewritable):
    key, pol, name = c["key"], who.pol, who.label
    if c["help"]:
        return Verdict("allow", "shows the help"), None
    if c["tier"] != "read" and (not c["pos"] or any("$" in w for w in c["pos"][:2])):       # what it does is not in the text
        return Verdict(), None
    if c["tier"] == "admin":
        return Verdict("deny", "%s is a command for login, diagnostics reporting or settings, and only the researcher runs it. When it really has to run, " % key + ASK_RESEARCHER), None
    if c["dry_run"]:
        return Verdict("allow", "--dry-run is only a preview"), None
    if c["tier"] == "read":
        return Verdict("allow", "a read command"), None
    new_args = list(inv.args)
    if key == "comment add":
        tag = pool.tag_of(policy, who.claim) or pol["tag"]
        tagged = tag_comment(new_args, tag)
        if tagged is None:
            soft.append("--params of the comment is not valid JSON, so the session tag %s could not be added; write it at the beginning of the content." % tag)
        elif tagged != new_args and not rewritable:
            soft.append("The comment does not begin with the session tag %s. This is not one simple command, or a rewrite would change it, so the hook did not add the tag: put it at the beginning of the content." % tag)
        else:
            new_args = tagged
    if rewritable and "--envelope" not in c["flags"]:
        new_args.append("--envelope")
    updated = new_args if new_args != inv.args else None
    if key in pol.get("meegle_write", ()):
        return Verdict("allow", "%s is on the write list of %s" % (key, name)), updated
    return refuse(who, data, "(%s) cannot run the write command %s. Only the scribe writes work items, fields, steps and comments: %s" % (
        name, key, to_the_scribe(who, policy, "send the scribe a 【%s】 with the workitem.py command it is to run." % policy["msg"]["register_request"])),
        dialogs.ASK["work_item"] % ("meegle " + key)), None


# The subcommands of docs.py and of workitem.py, every one a write (each takes --apply); a test holds both sets
# to the scripts' own argparse subcommands, so a new command cannot be left out of the hook again.
LEDGER_DOC_WORDS = {"upload", "attach", "page", "revise", "status-block", "append", "relink", "ensure-node", "brief", "lesson",
                    "rule", "pull"}
WORKITEM_WORDS = {"register", "reply", "confirm", "send-back", "deprecate", "overturn", "rollback", "forward", "update", "comment", "archive"}
LEDGER_WRITES = {"docs.py": LEDGER_DOC_WORDS, "workitem.py": WORKITEM_WORDS}


DOCS_UNCLAIMED = ("(%s) cannot run docs.py %s: a document is written by a session that holds a claim. A subagent hands its text to the "
                  "session that started it.")


def ledger_write(step):
    """(script, subcommand) when a step types out a write of docs.py or workitem.py: `python ... docs.py upload ...
    --apply`, or the script by its own path. None for a read, a preview (no --apply), --help, and for every other way
    to run them (python -c, a copy under another name, a script that starts them): who may write is for the scripts to
    ask (1.3.0: workitem.may_write, ledger_core.must_be). The hook answers here for what they cannot see, a subagent
    and the researcher's own session, and lets the scribe and docs.py through without a prompt."""
    path, rest = fc.script_of(step)
    script, sub = os.path.basename(path), subcommand(rest)
    if sub not in LEDGER_WRITES.get(script, ()) or asks_usage(rest) \
            or not any(len(a) > 2 and "--apply".startswith(a) for a in rest):     # argparse takes --app for --apply
        return None
    return script, sub


def subcommand(args):
    """The first word of a script's arguments that is no option (--offline stands before it)."""
    return next((a for a in args if not a.startswith("-")), "")


def asks_usage(args):
    """-h or --help, but not behind a --, where it is an argument like any other."""
    return not {"-h", "--help"}.isdisjoint(args[:args.index("--")] if "--" in args else args)


POOL_SUBS = ("claim", "expect", "release")
GIT_SWITCHES = ("checkout", "switch", "stash", "rebase", "merge", "reset", "clean", "restore", "pull")
GIT_VALUE_OPTIONS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env",
                     "--super-prefix", "--list-cmds"}
# NAME, NAME=value, NAME+=value and NAME{,...} of the variables the scripts tell sessions by
IDENTITY_WORD = re.compile(r"CLAUDE_CODE_[\w{,}]*SESSION_ID(?:\+?=|$)")
CLEARS_ENV = re.compile(r"-[a-zA-Z]*i[a-zA-Z]*|--ignore-environment|-")      # env -i, env -vi, env -
PLUGIN_SCRIPT = re.compile(r"route|ledger|workitem|docs\.py|pool\.py|notify\.py|todo\.py")


def flag_value(args, flag):
    for i, x in enumerate(args):
        if x == flag and i + 1 < len(args):
            return args[i + 1]
        if x.startswith(flag + "="):
            return x.split("=", 1)[1]
    return None


def past_cd_home(command, root):
    """The command after a leading `cd <this project's directory> &&`. Sessions often put it in
    front of a project script, and it changes nothing about what runs. Any other cd stays."""
    m = re.match(r"""\s*cd\s+("[^"$`\\]*"|'[^']*'|[^\s;&|`$<>"'\\]+)\s*&&\s*(\S.*)$""", command, re.S)
    if not m:
        return command
    where = m.group(1)
    if where[:1] in ("'", '"'):
        where = where[1:-1]
    if os.path.isabs(where) and os.path.realpath(where) == os.path.realpath(root):
        return m.group(2)
    return command


def check_pool_command(data, who, policy, root, command, steps):
    """pool.py claim / expect / release: one plain command, run by a session allowed to."""
    sub = None
    for path, rest in map(fc.script_of, steps):
        if os.path.basename(path) == "pool.py" and subcommand(rest) in POOL_SUBS and not asks_usage(rest):
            sub = sub or subcommand(rest)             # --help prints the usage and does nothing
    if sub is None:
        return None
    if data.get("agent_id"):
        return Verdict("deny", "A subagent cannot run pool.py %s: a claim belongs to the session itself, not to the subagents it starts." % sub)
    text = past_cd_home(command, root)
    try:
        argv = shlex.split(text)
    except ValueError:
        argv = []
    plain = (len(argv) >= 4 and fc.PYTHON_RE.search(os.path.basename(argv[0])) and argv[1] == "-I"
             and argv[2].endswith(".claude/solo-lab/bin/pool.py") and argv[3] == sub
             and not re.search(r"[;&|`$<>\n]", text))
    if not plain:
        return Verdict("deny", "pool.py %s has to be one simple command: python3.12 -I .claude/solo-lab/bin/pool.py %s …; "
                               "in front there may be one cd to this project directory (cd <project directory> &&), but no environment variable assignments, wrapping commands or global options such as --offline, "
                               "and no pipe after it." % (sub, sub))
    args = argv[4:]
    names = [a.split("=", 1)[0] for a in args if a.startswith("--")]
    twice = sorted({n for n in names if names.count(n) > 1})
    if twice:
        return Verdict("deny", "An option of pool.py %s cannot be given twice (%s): the hook and the script would read different values." % (sub, ", ".join(twice)))
    desk = os.environ.get(pool.DESK_ENV) or ""
    given = flag_value(args, "--desk")
    if sub == "claim":
        if given is not None and given != desk:
            if desk:
                return Verdict("deny", "--desk %s is not the desktop session ID of this session." % (given or "''"))
            return refuse(who, data, "The hook cannot see the desktop session ID of this session and cannot check --desk %s; when the Bash of the session itself has the ID, "
                                     "leave out --desk and try again." % (given or "''"), dialogs.ASK["claim_desk"] % (given or "''"))
        if who.origin in ("claim", "permit", "pending", "researcher"):
            return None                       # pool.py checks the permit against this session's own IDs
        if who.origin == "tombstone":
            return Verdict("deny", "The claim of this session is released; to claim again, ask the researcher, or the session that opened it, for a new pre-registration.")
        if who.origin == "desk_conflict":
            return Verdict("deny", "This session cannot claim: it shares its desktop session ID with %s, which is claimed already. A session "
                                   "gets its claim back by itself after its context was cleared or a turn was rewritten and re-sent. "
                                   "If this is %s itself and did not, ask the researcher to send “%s %s” in this session, alone, as "
                                   "one message." % (who.conflict, who.conflict, policy["said"]["take_back"][0], who.conflict))
        return Verdict("deny", "(%s) cannot claim." % who.label)
    if sub == "expect":
        role = flag_value(args, "--role") or ""
        if who.researcher:
            return None
        if who.origin != "claim":
            return Verdict("deny", "Only these can pre-register: a claimed coordinator (the task sessions of its own team), the entry (the router and the scribe), the router (the scribe) and a session of the researcher.")
        mine = policy["agents"].get(who.role) or {}
        target = policy["agents"].get(role) or {}
        if who.role == policy.get("entry_role") and role in (policy.get("router_role"), policy.get("scribe_role")):
            return None
        if mine.get("rank") == 1 and who.role != policy.get("entry_role") and target.get("sequence") == mine.get("sequence") \
                and target.get("rank") == 0:
            return None                       # a refill: a coordinator opens one more task session of its team
        if who.role == policy.get("router_role") and role == policy.get("scribe_role"):
            return None
        return Verdict("deny", "(%s) cannot pre-register %s: a coordinator pre-registers only the task sessions of its own team, the entry only the router and the scribe, the router only the scribe." % (
            who.label, role or "this role"))
    return refuse(who, data, "Only the researcher can release a claim (pool.py release).", dialogs.ASK["release"])


# The scripts of an initialisation, and which of their subcommands are the researcher's session's alone (None: all).
# Until 1.1.0 these were setup.py's subcommands, and space.py export. pool.py trust (1.2.0) records the trust
# the pool is opened on; pool.py failed (1.2.0) the sessions it opened that did not start.
SETUP_SCRIPTS = {"setup.py": None, "check.py": ("precheck", "check"), "space.py": ("export", "feishu", "template"),
                 "pool.py": ("open", "trust", "failed")}


def check_setup(data, who, steps):
    """Initialising changes what the project is bound to, starts logins and opens the pool: it is for
    the researcher's own session. So is space.py export, which writes a file wherever it is told."""
    hits = []
    for path, rest in map(fc.script_of, steps):
        name, sub = os.path.basename(path), subcommand(rest)
        if name in SETUP_SCRIPTS and (SETUP_SCRIPTS[name] is None or sub in SETUP_SCRIPTS[name]) \
                and not asks_usage(rest):
            hits.append((name, sub))
    if not hits or (who.researcher and not data.get("agent_id")):
        return None
    if any(sub_ == "login" for _, sub_ in hits):
        return Verdict("deny", "A session of the researcher starts the login (setup.py login), and the researcher scans the code: report “the login has expired” to the researcher.")
    return Verdict("deny", "Only a session of the researcher runs %s: tell the researcher what has to be done." % " ".join(x for x in hits[0] if x))


def unsets_identity(word):
    """Is a word given to unset one of the names, or a pattern one of them fits (unset -m 'CLAUDE_*')? In a longer word a
    beginning written out stands for whatever begins so: unset ${!CLAUDE_@}, unset $(env | grep -o '^CLAUDE_[A-Z_]*')."""
    begins = [m.group() + "*" * (m.end() < len(word)) for m in re.finditer(r"\bCLAUDE[\w*?]*", word)]
    return IDENTITY_WORD.match(word) or any(fnmatch.fnmatchcase(name, p) for name in (pool.SESSION_ENV, pool.DESK_ENV) for p in [word] + begins)


def identity_change(step, command):
    """Does a step change the variables the scripts tell sessions by? NAME=value (NAME+=value) in front of it or among
    env's words, env -u NAME (--unset=NAME), unset with one of the names or a pattern for them (unset -m 'CLAUDE_*'),
    export/declare/typeset/readonly/local NAME (export -n, declare +x, NAME=value), and env -i, env - or exec -c in
    front of a plugin script, or in front of a shell or Python while the command names one. CLAUDECODE alone is not among
    them: the session ID still says who it is, and a session clears it to start another Claude (env -u CLAUDECODE claude -p ...)."""
    argv, front = step.argv, step.front
    words = [re.sub(r"^(?:-u|--unset=)", "", w) for w in front] + (argv[1:] if step.head in fc.DECLARERS else [])
    if any(map(IDENTITY_WORD.match, words)) or step.head == "unset" and any(map(unsets_identity, argv[1:])):
        return True
    names = [os.path.basename(w) for w in front]
    cleared = "env" in names and any(CLEARS_ENV.fullmatch(w) for w in front[names.index("env") + 1:]) \
        or "exec" in names and any(re.fullmatch(r"-[a-zA-Z]*c[a-zA-Z]*", w) for w in front[names.index("exec") + 1:])
    fed = step.head in fc.SHELLS or fc.PYTHON_RE.match(step.head)
    return bool(cleared and PLUGIN_SCRIPT.search(command if fed else " ".join(argv)))


def check_identity_vars(data, who, steps, command):
    """A command that unsets, clears or sets the session's identity variables hides from the plugin's scripts which session
    runs them: with none they write nothing (pool.caller, no_session), with another session's they take it for that one."""
    if any(identity_change(s, command) for s in steps):
        return refuse(who, data, "Do not change or clear CLAUDE_CODE_SESSION_ID and CLAUDE_CODE_HOST_SESSION_ID (unset, env -u, env -i, exec -c, "
                                 "export -n all count): the claims and the right to write the ledger identify a session by them.", dialogs.ASK["identity"])
    return None


TEAM_WORK = ("this looks like the work of a team, and %s does none of it unless the researcher said in plain words that it is to do this itself. Find whose step it is "
             "(`ledger.py next <ID>`, or the table in CLAUDE.md), run notify.py handoff and send the 【%s】 it prints.")
SCRATCH = tuple(os.path.realpath(d) for d in ("/tmp", "/var/tmp", tempfile.gettempdir()))


CODE_FILE = re.compile(r"\.(?:py|ipynb|swift|js|jsx|ts|tsx|sh|r|jl|go|rs|c|cc|cpp|h|java|kt|sql)$", re.I)
LONG_WORK = ("this is code, and a coordinator gives code away before it begins: to a task session, by the acceptance criteria you set. `pool.py show --place <role>` says who gets it (the section “Handing out work in your team” of your role file). "
             "A count or a check of a few lines you may finish yourself, and what a session or a subagent of yours made you may commit.")
CODE_NAME = r"[^\s\"'`;|&<>()]+\.(?:py|ipynb|swift|js|jsx|ts|tsx|sh|r|jl|go|rs|c|cc|cpp|h|java|kt|sql)(?![\w.])"
CODE_REDIRECT = re.compile(r"(?:>\|?|\btee\s+(?:-a\s+)?)\s*[\"']?(%s)" % CODE_NAME, re.I)
CODE_IN_PLACE = re.compile(r"\b(?:sed|perl)\s[^\n;|&]*?-[a-z]*i\b.*?(%s)" % CODE_NAME, re.I)
SCRIPT_WRITES = re.compile(r"\bwrite_(?:text|bytes)\(|\bopen\([^)\n]*,\s*(?:mode\s*=\s*)?[\"'][wax]")
CODE_QUOTED = re.compile(r"[\"'](%s)[\"']" % CODE_NAME, re.I)


def shell_code(command, cwd, root):
    """Does a shell command write a code file, or commit one? Seen are a redirect or tee into it, sed -i and perl -i, and a
    script in the command that names one and writes. On 2026-12-31 a coordinator wrote a whole program in these ways, and the
    reminder, which looked at the edit tools alone, never came. Files in the scratch folders are left out: checks are written there."""
    def scratch(name):
        full = resolved(os.path.join(cwd or root, os.path.expanduser(name)))
        return any(inside(full, d) for d in SCRATCH) and not inside(full, os.path.realpath(root))
    kept = [n for n in CODE_REDIRECT.findall(fc.strip_heredocs(command)[0]) + CODE_IN_PLACE.findall(command)
            + (CODE_QUOTED.findall(command) if SCRIPT_WRITES.search(command) else [])
            if not n.startswith("$") and not scratch(n)]
    if kept:
        return True
    if "commit" not in command:
        return False
    for step in fc.parse(command, cwd or root, root, {"commands": {}}).steps:
        if step.head == "git" and git_word(step.argv) == "commit":
            try:
                out = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=step.cwd or root, capture_output=True, text=True, timeout=2).stdout
            except (OSError, subprocess.SubprocessError):
                return False
            return any(CODE_FILE.search(line.strip().strip('"')) for line in out.splitlines())
    return False


def long_work(data, who, policy, soft):
    """A reminder for the coordinator of a team, once in a turn, when it writes code, with the edit tools or through the shell, or
    commits it. It stops nothing; a subagent's own files do not count."""
    if who.origin != "claim" or not str(who.role).endswith("-coordinator") or who.role == policy.get("entry_role") or data.get("agent_id"):
        return
    given, root, sid = data.get("tool_input") or {}, project_root(data), data.get("session_id") or ""
    if pool.load_session(root, sid).get("code_told"):
        return
    path = given.get("file_path") or given.get("notebook_path") or ""
    if CODE_FILE.search(path) if path else shell_code(given.get("command") or "", data.get("cwd"), root):
        pool.update_session(root, sid, lambda st: st.update({"code_told": True}))
        soft.append(LONG_WORK)


def team_work(data, who, policy, soft):
    """A reminder for the entry when it edits a file outside its own folders or commits or pushes: it hands such work over.
    It stops nothing, and a file changed by a shell command is not seen."""
    if who.origin != "claim" or who.role != policy.get("entry_role"):
        return
    root, given = project_root(data), data.get("tool_input") or {}
    path = given.get("file_path") or given.get("notebook_path")
    if path:
        full = resolved(path if os.path.isabs(path) else os.path.join(root, path))
        rel = relative(full, os.path.realpath(root))
        found = not path_matches(rel, who.pol.get("write_paths", [])) if rel is not None else not any(inside(full, d) for d in SCRATCH)
    else:
        command = given.get("command") or ""
        found = "git" in command and any(
            git_word(step.argv) in ("commit", "push") for step in fc.parse(command, data.get("cwd") or root, root, {"commands": {}}).steps if step.head == "git")
    if found:
        soft.append(TEAM_WORK % (who.name, policy["msg"]["notice"]))


def git_word(argv):
    """The subcommand of a git command, past the options before it."""
    i = 1
    while i < len(argv) and argv[i].startswith("-"):
        i += 2 if "=" not in argv[i] and argv[i] in GIT_VALUE_OPTIONS else 1
    return argv[i] if i < len(argv) else None


def linked_worktree(path, root):
    """Is path inside a linked git worktree below the project root (a .git file pointing into
    .../worktrees/, such as Claude Code's own .claude/worktrees/<name>)? Such a tree is not shared.
    A nested clone or a submodule is still part of the shared directory."""
    real_root, cur = os.path.realpath(root), resolved(path)
    while inside(cur, real_root) and cur != real_root:
        dot = os.path.join(cur, ".git")
        if os.path.isdir(dot):
            return False
        if os.path.isfile(dot):
            try:
                with open(dot, encoding="utf-8", errors="ignore") as f:
                    head = f.read(1024)
            except OSError:
                return False
            return head.startswith("gitdir:") and "/worktrees/" in head
        cur = os.path.dirname(cur)
    return False


def outside(path, cwd, root):
    full = os.path.normpath(path if os.path.isabs(path) else os.path.join(cwd or root, path))
    if not inside(resolved(full), os.path.realpath(root)) and not inside(full, root):
        return True
    return linked_worktree(full, root)


def git_switch(steps, root):
    """The git command that switches, stashes, merges or pulls in this project's working tree,
    if the command runs one. Read-only forms (stash list/show, --help, clean -n) and git run in
    another tree (-C, --work-tree, a cd before it, a linked worktree) do not count; with --git-dir
    alone the working tree is still the current directory. A directory the text does not show ($REPO, $(mktemp -d)) counts as
    this project's: what a switch does to the others' uncommitted changes cannot be undone."""
    for step in steps:
        argv, where, head = step.argv, step.cwd, step.head
        if head == "gh" and argv[1:3] == ["pr", "checkout"]:
            if not outside(where, where, root):
                return "gh pr checkout"
            continue
        if head != "git":
            continue
        i, target, work = 1, where, None
        while i < len(argv) and argv[i].startswith("-"):
            opt = argv[i].split("=", 1)[0]
            value = argv[i].split("=", 1)[1] if "=" in argv[i] else (argv[i + 1] if i + 1 < len(argv) else "")
            if opt == "-C" and value:
                target = fc.target_dir(target, value, root)
            elif opt == "--work-tree" and value:
                work = value
            i += 1 if "=" in argv[i] else (2 if opt in GIT_VALUE_OPTIONS else 1)
        if work:
            target = fc.target_dir(target, work, root)
        if i >= len(argv) or argv[i] not in GIT_SWITCHES or outside(target, target, root):
            continue
        sub, rest = argv[i], argv[i + 1:]
        if asks_usage(rest):
            continue
        if sub == "stash" and rest[:1] in (["list"], ["show"]):
            continue
        if sub == "clean" and any(x in ("-n", "--dry-run") or (x.startswith("-") and not x.startswith("--") and "n" in x)
                                  for x in rest):
            continue
        return "git " + sub
    return None


def check_git(data, who, steps, root):
    sub = git_switch(steps, root)
    if not sub:
        return None
    reason = ("(%s) cannot run %s in the shared working tree: the sessions of the pool share this directory, and commands such as switching the branch, stash, reset and pull would lose "
              "or sweep in changes that other sessions have not committed yet. When it is for another directory, write that directory into the command (the full path after cd or git -C, no variable). When the researcher has to do it, " % (who.label, sub)) + ASK_RESEARCHER
    return refuse(who, data, reason, dialogs.ASK["git"] % sub)


def check_ledger(data, who, policy, root, script, sub):
    """A write of docs.py or workitem.py typed out. Who writes the work items is asked again by the script itself, for
    the ways to run it that are not typed out; that two scribes stop every write is the script's too."""
    scribe = policy.get("scribe_role", "pmo-scribe")
    fixed = (policy["agents"].get(scribe) or {}).get("fixed_session") or scribe
    if script == "docs.py":
        if who.origin == "claim":
            return Verdict("allow", "%s runs docs.py %s: any session may make a document, the receipt records its author, and the script checks that the right role is doing it" % (who.name, sub))
        return refuse(who, data, DOCS_UNCLAIMED % (who.label, sub), dialogs.ASK["docs"] % sub)
    if who.origin == "claim" and who.role == scribe:
        if pool.scribe_ok(pool.load(root)[0], policy, who.claim):
            return Verdict("allow", "the scribe %s, with the only claim, writes the ledger" % who.name)
        return Verdict("deny", "This claim of the scribe no longer holds, or there is more than one claim of the scribe; ask the researcher to check with pool.py show and to release the extra ones.")
    request = policy["msg"]["register_request"]
    return refuse(who, data, "(%s) cannot run workitem.py %s: only the scribe %s writes work items, fields and states. %s"
                             " Documents you write yourself: upload with docs.py upload, revise with docs.py revise." % (
                                 who.label, sub, fixed, to_the_scribe(who, policy, "Send it a 【%s】 with this command." % request)),
                  dialogs.ASK["work_item"] % ("workitem.py " + sub))


NOT_OURS = "%s: not for this hook to allow (guard.left_alone)"
NOT_WHOLE = "the command has more than Feishu and ledger calls, so the hook does not allow it as a whole; the permission check of Claude Code itself decides (the Feishu or ledger calls in it: %s)"


def whole(verdict, parsed):
    """An allow from this hook lets the whole command past Claude Code's own permission checks, so it stands
    only for a command the hook judged whole (parsed.plain: nothing but lark-cli, meegle and the project's own
    ledger scripts, cd between them). For any other command the allow becomes no answer, with no rewritten input;
    guard.jsonl keeps why. Deny and ask stay as they are."""
    if verdict.decision == "allow" and not parsed.plain:
        verdict.decision, verdict.updated = None, None
        verdict.reasons = [NOT_WHOLE % "; ".join(verdict.reasons)]
    return verdict


# Outside of these the shell expands * ? [ ] and { }; written again in quotes it would not
QUOTED = re.compile(r"\\.|'[^']*'|\"(?:\\.|[^\"\\])*\"", re.S)


def check_bash(data, who, policy, risk, soft, command=None):
    tool_input = data.get("tool_input") or {}
    command = tool_input.get("command") or "" if command is None else command
    root = project_root(data)
    parsed = fc.parse(command, data.get("cwd") or root, root, risk)
    steps, verdict = parsed.steps, Verdict()
    for found in [check_identity_vars(data, who, steps, command), check_pool_command(data, who, policy, root, command, steps),
                  check_setup(data, who, steps), check_git(data, who, steps, root)] \
            + [check_ledger(data, who, policy, root, *w) for w in map(ledger_write, steps) if w]:
        if found:
            verdict.merge(found)
    if verdict.decision == "deny":
        return verdict
    # shlex.join puts NAME='a b' in quotes as a whole, a program's name then, and none on '=B1', which zsh takes for a program B1
    rewritable = (parsed.simple and len(parsed.invocations) == 1 and data.get("tool_name") == "Bash"
                  and not re.search(r"[$`]", command) and not re.search(r"[*?\[{]", QUOTED.sub("", command))
                  and all(shlex.quote(w) == w for w in parsed.invocations[0].prefix)
                  and not any(a.startswith("=") for a in parsed.invocations[0].args))
    for inv in parsed.invocations:
        c = fc.classify(inv, risk)
        alone = left_alone(inv, c)
        if inv.cli == "lark":                         # --as is put in only with an allow: a write left alone names it itself
            v, new_args = check_lark(inv, c, who, policy, data, soft, rewritable and not alone)
        else:
            v, new_args = check_meegle(inv, c, who, policy, data, soft, rewritable)
        if v.decision == "allow" and alone:
            v, parsed.plain = Verdict(None, NOT_OURS % c["key"]), False
        verdict.merge(v)
        if new_args is not None and v.decision in ("allow", "ask"):
            updated = dict(tool_input)
            updated["command"] = shlex.join(inv.prefix + new_args)
            verdict.updated = updated
    if verdict.decision == "deny":
        verdict.updated = None
    return whole(verdict, parsed)


# --------------------------------------------------------------- files
FOLD_CASE = sys.platform == "darwin"             # macOS volumes ignore case unless formatted otherwise


def resolved(path):
    """The real path, symlinks followed; a path that does not exist yet keeps its missing tail."""
    head, tail = os.path.normpath(path), []
    while head and not os.path.exists(head) and os.path.dirname(head) != head:
        head, part = os.path.dirname(head), os.path.basename(head)
        tail.insert(0, part)
    return os.path.join(os.path.realpath(head), *tail) if tail else os.path.realpath(head)


def inside(full, root):
    if FOLD_CASE:
        full, root = full.lower(), root.lower()
    return full == root or full.startswith(root + os.sep)


def path_matches(rel, patterns):
    if FOLD_CASE:
        return matches(rel.lower(), [p.lower() for p in patterns])
    return matches(rel, patterns)


def relative(full, root):
    if not inside(full, root):
        return None
    return full[len(root) + 1:].replace(os.sep, "/") if len(full) > len(root) else ""


def check_path(data, who, policy, soft):
    """Rules hold for the path as written and for where it leads after symlinks: a protected path
    that is a symlink stays protected, and a link into a protected path is protected too."""
    tool_input = data.get("tool_input") or {}
    path = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not path:
        return Verdict()
    lex_root, real_root = project_root(data), os.path.realpath(project_root(data))
    lexical = os.path.normpath(path if os.path.isabs(path) else os.path.join(lex_root, path))
    full = resolved(lexical)
    rels = []
    for r in (relative(lexical, lex_root), relative(full, real_root), relative(lexical, real_root)):
        if r is not None and r not in rels:
            rels.append(r)
    if not rels:
        return Verdict()
    rel = rels[0]
    if any(path_matches(r, policy["h_paths"]) for r in rels):
        if who.role in policy["h_writers"] or who.researcher:
            if data.get("permission_mode") in pool.BYPASS_MODES:
                return Verdict("deny", "A change of a file the eval protocol uses needs the confirmation of the researcher; the permission mode is %s now, and the confirmation cannot come up: ask the researcher to change it." % data["permission_mode"])
            return Verdict("ask", dialogs.ASK["protocol"])
        return Verdict("deny", "The files the eval protocol uses (eval scripts, eval sets and interfaces) stay as they are during optimization; only the Quality team can propose a change, and the researcher has to sign it.")
    soft_owned = policy.get("soft_owned") or {}
    owned = False
    for r in rels:                              # each path: a soft-owned pattern first, then the first owned one
        if any(path_matches(r, [pattern]) for pattern in soft_owned):
            continue
        for pattern, owners in policy["owned_paths"].items():
            if path_matches(r, [pattern]):
                if who.role not in owners:
                    owner = ", ".join(owners) if owners else ("the researcher (after a change of the plugin, run init again; for a change of the settings, copy .solo-lab/task.json to a place outside the project directory, change it there "
                                                              "and run init --task <the changed file> --apply)")
                    return Verdict("deny", "%s can be changed only by %s." % (pattern, owner))
                owned = True
                break
    for pattern, owners in soft_owned.items():
        if any(path_matches(r, [pattern]) for r in rels):
            if who.role not in owners and not who.researcher:
                soft.append("%s: by the rules, its changes are proposed by %s; when you change it, give the reason in your delivery." % (pattern, ", ".join(owners) or "the researcher"))
            return Verdict()
    if owned:
        return Verdict()
    if path_matches(rel, policy["x_paths"]) and who.role not in policy["x_writers"]:
        return Verdict()
    if path_matches(rel, who.pol.get("write_paths", [])):
        return Verdict("allow", "within the write paths of %s" % who.label)
    return Verdict()


def check_agent(data, who, policy, soft):
    tool_input = data.get("tool_input") or {}
    if tool_input.get("name"):
        return Verdict("deny", "Start a subagent without name: with agent teams on, one started with a name becomes a teammate. Leave out name and try again.")
    target = tool_input.get("subagent_type") or "general-purpose"
    if target == policy.get("scribe_role"):
        fixed = (policy["agents"].get(target) or {}).get("fixed_session") or target
        return Verdict("deny", "The scribe is not started with the Agent tool: %s" % to_the_scribe(who, policy, "send registration requests to %s by message." % fixed))
    if target in policy["agents"]:
        soft.append("To assign work to %s, send its session a message (first run pool.py show --role %s); do not start another instance outside the pool with the Agent tool." % (target, target))
    return Verdict()


# --------------------------------------------------- messages to the entry
MESSAGE_TOOL = re.compile(r"^(SendMessage|mcp__.+__send_message)$")      # setup_core.py MESSAGE_TOOL


def check_message(data, who, policy):
    """What one session of the pool may send the entry (the researcher, 2026-12-29). A message begins a turn of the entry, which the
    researcher sees: so what is not for them is stopped here, before it is sent. The router alone writes to the entry, and says in the
    line `Why:` what the message is for. Whether a decision is final is the router's to judge. A session without a claim is left alone."""
    root, given = project_root(data), data.get("tool_input") or {}
    pl, ok = pool.load(root)
    me = who.claim or (pool.claim_by_session(pl, data.get("session_id")) if ok else None)       # a subagent writes for the session that started it
    entry = next(iter(pool.claims_of(pl, policy["entry_role"])), None) if ok else None
    if not me or not entry or me["name"] == entry["name"]:
        return Verdict()
    to = str(given.get("to") or given.get("session_id") or given.get("recipient") or "").strip()
    to = re.sub(r"^\[[^\]]*\]\s*|\s*\[[^\]]*\]$", "", to)                    # the title of a session has the project in front, a list of sessions a reference behind
    if to not in (entry.get("desk"), entry.get("session_id")) and pool.resolve(policy, pl, to) != entry["name"]:
        return Verdict()
    router = pool.fixed_name(policy, policy["router_role"])
    if me.get("role") != policy["router_role"]:
        return Verdict("deny", "Not sent: %s takes messages from the router alone. Send this to %s, also when %s handed you the work: it passes on what is for the researcher and keeps the rest in the status block." % (
            entry["name"], router, entry["name"]))
    text = given.get("message") if isinstance(given.get("message"), str) else given.get("content")
    text = text if isinstance(text, str) else ""
    why, words = pool.why_of(text), policy["to_entry"]
    if why not in words:
        return Verdict("deny", "Not sent: a message to %s has the line `Why: <word>` right below its header. %s. When none of them fits, do not send it: put it into the status block, or leave it with `notify.py send` when it belongs to no project task." % (
            entry["name"], "; ".join("`%s`: %s" % pair for pair in words.items())))
    msg = pool.parse_message(policy, text)
    if why == "decision":
        if not msg or msg["kind"] != "decide" or not msg.get("id"):
            return Verdict("deny", "Not sent: `Why: decision` goes with the header 【%s #ID】, and the decision has to be registered. A quick decision goes as `Why: confirm`." % policy["msg"]["decide"])
        before = next((r for r in pool.read_events(root) if r.get("event") == "message" and r.get("kind") == "decide" and r.get("to") == entry["name"]
                       and str(r.get("id")) == str(msg["id"])), None)
        if before:
            return Verdict("deny", "Not sent: decision #%s was brought to %s at %s, and the researcher hears of it once. A new version goes into the status block. "
                           "When it changes what they would choose, or they sent the decision back and it is ready again, write `Why: correction` and say what changed." % (msg["id"], entry["name"], before.get("ts")))
    return Verdict()


# --------------------------------------------------------- agent turns
WRAPUP_TOOL = re.compile(r"^mcp__.+__wrap_up$")       # the desktop app's turn wrap-up; setup_core.py WRAPUP_TOOL
ASK_KEYS = ("ask", "actions", "blocked")              # the wrap-up's question to the researcher


def agent_turn(data, who):
    """The status of a pool session whose current turn another agent session started (inbox.py wrote
    turn_origin agent); None for any other turn, and for a session that holds no claim (the
    researcher's own, one not claimed). An older value (message, other) is not agent."""
    if who.origin != "claim":
        return None
    st = pool.load_session(project_root(data), data.get("session_id") or "")
    return st if st.get("turn_origin") == "agent" else None


def filled(value):
    return bool(value.strip()) if isinstance(value, str) else bool(value)


def check_wrapup(data, who, policy):
    """In a turn another agent session started the wrap-up keeps its recap and loses its question,
    except the one question the entry may ask in the turn that registered a decision that jumps
    the queue (ask_ok). A wrap-up without a question is left alone."""
    st = agent_turn(data, who)
    tool_input = data.get("tool_input")
    if st is None or not isinstance(tool_input, dict) or not any(filled(tool_input.get(k)) for k in ASK_KEYS):
        return Verdict()
    if st.get("ask_ok") and who.role == policy.get("entry_role"):
        return Verdict(gate="allowed_urgent", note="In this turn decision #%s, which jumps the queue, was passed on to you: you may ask this once." % st["ask_ok"])
    verdict = Verdict("allow", "another agent session woke this turn; the question at its end was taken out", gate="stripped",
                      note="Another agent session woke this turn: the question at its end was taken out, and only the recap stays.")
    verdict.updated = {k: v for k, v in tool_input.items() if k not in ASK_KEYS}
    return verdict


def check_ask(data, who, policy):
    """In a turn another agent session started nobody answers AskUserQuestion: denied in every pool
    session. The researcher's turns and the app's are left alone."""
    st = agent_turn(data, who)
    if st is None:
        return Verdict()
    decide = policy["msg"]["decide"]
    reason = ("Another agent session woke this turn, and the researcher is probably away: do not use AskUserQuestion. Write what the researcher has to decide as a decision package, and once it is registered send the router a 【%s】; "
              "a task session writes it into its delivery." % decide)
    if who.role == policy.get("entry_role"):
        note = ("In this turn decision #%s, which jumps the queue, was passed on to you: ask the researcher this once at the end of the turn." % st["ask_ok"] if st.get("ask_ok")
                else "Write what the researcher has to decide as a decision package and give it to the router, which has it registered into the decision queue.")
    elif (policy["agents"].get(who.role) or {}).get("rank") == 1:
        note = "Write what the researcher has to decide as a decision package, and once it is registered send the router a 【%s】." % decide
    else:
        note = "Write what has to be decided into your delivery."
    return Verdict("deny", reason, gate="denied", note=note)


def log(root, data, who, verdict, soft):
    try:
        path = os.path.join(root, ".claude", "logs", "guard.jsonl")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        rec = {
            "ts": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
            "session_id": data.get("session_id"), "tool": data.get("tool_name"),
            "agent_type": data.get("agent_type"), "has_agent_id": bool(data.get("agent_id")),
            "role": who.role, "origin": who.origin, "session_name": who.name,
            "desk": os.environ.get(pool.DESK_ENV) or None, "permission_mode": data.get("permission_mode"),
            "decision": verdict.decision, "reason": "; ".join(verdict.reasons)[:200],
            "soft_hits": [h[:160] for h in soft],
        }
        if verdict.gate:
            rec["agent_turn_gate"] = verdict.gate
        if WRAPUP_TOOL.match(str(data.get("tool_name"))):   # route.py audit: questions left in, by who started the turn
            tool_input = data.get("tool_input") if isinstance(data.get("tool_input"), dict) else {}
            rec["asked"] = any(filled(tool_input.get(k)) for k in ASK_KEYS)
            rec["turn_origin"] = pool.load_session(root, data.get("session_id") or "").get("turn_origin")
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except OSError:
        pass


def touch(root, data, who):
    """A tool call means the session is working; remember when. A subagent's call
    (a background one, say) also ends a wait that was its own or nobody's (pool.end_wait); the
    session's own call, other than the one a permission prompt was raised for, means the prompt
    was answered."""
    sid = data.get("session_id") or ""
    stamp = pool.stamp()

    def change(st):
        st["last_tool_at"] = stamp
        if data.get("agent_id"):
            pool.end_wait(st, data["agent_id"])
            return
        if not str(st.get("status", "")).startswith("waiting"):
            st["status"] = "busy"
            st["status_at"] = stamp
        elif st.get("waiting_tool_use_id") != data.get("tool_use_id"):
            pool.end_wait(st)
    try:
        pool.update_session(root, sid, change)
    except OSError:
        pass


def trusted_scripts(root):
    """The project's own ledger scripts that still match the manifest: a command that runs nothing else may be allowed."""
    files = (fc.load_json(os.path.join(root, ".claude", "solo-lab", "manifest.json"), {}) or {}).get("files") or {}
    out = set()
    for script in fc.LEDGER_SCRIPTS:
        rel = ".claude/solo-lab/bin/" + script
        full = os.path.normpath(os.path.join(root, rel))
        try:
            with open(full, "rb") as f:
                if hashlib.sha256(f.read()).hexdigest() == files.get(rel):
                    out.add(full)
        except OSError:
            pass
    return out


def evaluate(data):
    """(verdict, soft reminders) for one PreToolUse call."""
    root = project_root(data)
    fc.TRUSTED = trusted_scripts(root)
    policy = fc.load_json(os.path.join(HERE, "policy.json"))
    if not policy:
        raise RuntimeError("policy.json cannot be read")
    if policy.get("version") != POLICY_VERSION:
        raise RuntimeError("policy.json has version %s and this guard.py needs version %d: they do not go together, and the hard rules would change without notice, so everything is refused for now. "
                           "Ask the researcher to merge guard.py.new and policy.json.new in .claude/hooks/ together, in a terminal outside Claude, "
                           "and then to run setup.py init --apply" % (policy.get("version"), POLICY_VERSION))
    risk = fc.load_json(os.path.join(HERE, "lark-risk.json"), {"commands": {}})
    who = pool.identify(data, policy, root)
    soft = []
    tool = data.get("tool_name")
    if tool == "Bash":
        verdict = check_bash(data, who, policy, risk, soft)
    elif tool == "Monitor" or str(tool).endswith("run_in_terminal"):   # shell commands outside the Bash tool
        command = (data.get("tool_input") or {}).get("command")
        verdict = check_bash(data, who, policy, risk, soft, command) if command else Verdict()
    elif tool in ("Edit", "Write", "NotebookEdit"):
        verdict = check_path(data, who, policy, soft)
    elif tool in ("Agent", "Task"):
        verdict = check_agent(data, who, policy, soft)
    elif tool == "AskUserQuestion":
        verdict = check_ask(data, who, policy)
    elif WRAPUP_TOOL.match(str(tool)):
        verdict = check_wrapup(data, who, policy)
    elif MESSAGE_TOOL.match(str(tool)):
        try:
            verdict = check_message(data, who, policy)
        except Exception as e:                        # a fault here must not cut the sessions off from each other
            verdict = Verdict()
            soft.append("The check of messages to the entry failed (%s): send it nothing that is not for the researcher." % type(e).__name__)
    else:
        verdict = Verdict()
    if verdict.decision != "deny" and tool in ("Bash", "Edit", "Write", "NotebookEdit"):
        team_work(data, who, policy, soft)
        long_work(data, who, policy, soft)
    touch(root, data, who)
    log(root, data, who, verdict, soft)
    return verdict, soft


def main():
    try:
        data = json.load(sys.stdin)
        if not isinstance(data, dict):
            raise ValueError("the input of the hook is no JSON object")
        verdict, soft = evaluate(data)
        out = {"hookEventName": "PreToolUse"}
        if verdict.decision:
            out["permissionDecision"] = verdict.decision
            out["permissionDecisionReason"] = ("\n" if verdict.decision == "ask" else "; ").join(verdict.reasons) or verdict.decision
            if verdict.updated is not None:
                out["updatedInput"] = verdict.updated
        context = verdict.notes + ["Reminder: " + s for s in soft]
        if context:
            out["additionalContext"] = "\n".join(context)
        if len(out) > 1:
            sys.stdout.write(json.dumps({"hookSpecificOutput": out}, ensure_ascii=True) + "\n")
            sys.stdout.flush()
    except Exception as e:  # fail closed: exit 2 blocks; any other exit code would let the call through
        try:
            sys.stderr.write("[guard] the check failed and counts as a refusal: %r\n" % e)
        finally:
            sys.exit(2)
    sys.exit(0)


if __name__ == "__main__":
    main()
