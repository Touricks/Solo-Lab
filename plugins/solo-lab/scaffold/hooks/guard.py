#!/usr/bin/env python3
"""PreToolUse guard for a project set up by the solo-lab plugin.

Reads the hook input JSON on stdin and answers Bash, Monitor, Edit, Write,
NotebookEdit, Agent and AskUserQuestion calls, and the desktop app's terminal and turn
wrap-up tools (mcp__<server>__run_in_terminal, mcp__<server>__wrap_up), based on
policy.json and lark-risk.json in this directory. Two kinds of checks:
- hard rules guard data: only the one claimed scribe session writes the work items (and nobody
  while two scribes are claimed), the project's knowledge base is written through docs.py alone and
  Feishu messages are sent by the entry alone (1.1.9: the knowledge base is known by the space, nodes
  and documents written down locally, and every other Feishu write is let through), the evaluation
  protocol's files stay read-only, high-risk and --yes Feishu commands are the researcher's, the hooks, settings, role definitions
  and claims under .claude/ are not edited, Agent calls carry no name, pool sessions
  do not dispatch the scribe with the Agent tool, do not switch branches, stash or
  pull in the shared directory, and claim, pre-register and release only as allowed.
  Edits of .claude/ (Edit, Write, NotebookEdit) are denied in every session. Edits of the
  evaluation protocol's files are denied in a pool session and ask in a quality session
  and, from 1.0.6, in the researcher's own. The other hard rules ask in the researcher's
  own session. Where a rule asks, it denies under bypassPermissions or dontAsk, where no
  prompt can appear.
  While projects are being migrated (1.1.8): an edit tool that writes one of the plugin's own
  files where it sat until 1.1.7, at the project's root (project_paths.old_places), is denied
  with the file's path under .solo-lab/, and asks in the researcher's own session.
  What else a shell command does is not this hook's business (1.0.6): deleting, moving
  or overwriting files, sudo, ssh, git push and the like get no answer here and go
  through Claude Code's own permission checks; the irreversible list and the pending
  decisions' frozen actions are kept by the rules and the package check, not here.
  An allow from this hook skips those checks for the whole command, so it is given only
  when the hook judged the whole command: nothing in it but lark-cli, meegle and the
  project's own ledger.py, with cd, pushd and popd between them (feishu_cmd.Parsed.plain).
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
import fcntl
import fnmatch
import hashlib
import json
import os
import re
import shlex
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import feishu_cmd as fc  # noqa: E402
import pool  # noqa: E402
import project_paths  # noqa: E402

TMP_PREFIXES = ("/tmp/", "/private/tmp/", "/var/folders/", "/private/var/folders/")
POLICY_VERSION = 16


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
        if self.ORDER[other.decision] > self.ORDER[self.decision]:
            self.decision = other.decision
        self.reasons.extend(r for r in other.reasons if r not in self.reasons)
        self.gate = self.gate or other.gate
        self.notes.extend(n for n in other.notes if n not in self.notes)
        return self


def refuse(who, data, reason):
    """Ask in the researcher's own session; deny everywhere else, and wherever no prompt can appear."""
    if not who.researcher:
        return Verdict("deny", reason)
    mode = data.get("permission_mode")
    if mode in pool.BYPASS_MODES:
        return Verdict("deny", "%s 当前是 %s 模式，确认框弹不出来：请研究员在自己的终端里运行。" % (reason, mode))
    return Verdict("ask", reason)


def project_root(data):
    return os.path.normpath(os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or os.getcwd())


def resolve_role(data, policy):
    """(role, policy entry, researcher's session?) for the caller; see pool.identify."""
    who = pool.identify(data, policy, project_root(data))
    return who.role, who.pol, who.researcher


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
# What a session does with a command only the researcher runs (1.1.6: a 研究员待办 says what, why and when it counts as done).
ASK_RESEARCHER = ("把它记成一条研究员待办：python3.12 -I .claude/solo-lab/bin/todo.py add --text '<完整命令>' "
                  "--why '<为什么要跑，不跑会卡住什么>' --done-when '<跑完怎么算数>'。")
AS_HINT = {"user": "知识库、文档和云空间的命令用研究员身份，带 --as user",
           "bot": "收发消息和订阅事件用机器人身份，带 --as bot"}
NO_SUBCOMMAND = ("看不出这条 %s 命令的子命令，没法判断它是读还是写：把子命令和参数直接写出来，查看帮助用 --help。"
                 "它只是一段文字的话（比如写在双引号里的反引号之间），改用单引号，免得 shell 把它当命令执行。")
DOCS_PY = ("知识库里的文档只经文档脚本写：上传用 docs.py upload，修订用 docs.py revise，要研究员读的支撑材料用 docs.py page，"
           "状态包和交接记录用 docs.py status-block、append，简版决策用 docs.py brief。"
           "被新版换下的字段文档不用删，书记员填字段时会挂到新版下面；确实要删的，记成研究员待办（todo.py add）。")
IM_PATH = "/open-apis/im/"
# 1.1.9, the researcher's ruling of 2026-12-01: mail that goes out, and a change of the mailbox's rules (one can
# forward the mail away for good), are messages: no session runs them, the entry neither, a subagent neither; the
# researcher's own session is asked. A draft and a read are let through. +draft-send, +send-receipt, +rule-create and
# +rule-update are high-risk writes in the catalog, and stay denied with them.
MAIL_PATH = "/open-apis/mail/"
MAIL_DRAFTS = ("mail +send", "mail +reply", "mail +reply-all", "mail +forward")      # these send only with --confirm-send
MAIL_OUT = ("mail +share-to-chat", "mail +draft-send", "mail +send-receipt", "mail user_mailbox.drafts send")
MAIL_RULES = ("mail +rule-", "mail user_mailbox.rules ")
NO_MAIL = {"send": "（%s）不能发飞书邮件：邮件以研究员的身份对外发出，会话都不跑。草稿可以存（去掉 --confirm-send）；要发，告诉研究员，由他本人发。",
           "out": "（%s）不能发飞书邮件：邮件以研究员的身份对外发出，会话都不跑。要发，告诉研究员，由他本人发。",
           "rule": "（%s）不能改邮箱规则：规则长期生效，能把研究员的邮件自动转走，会话都不改。要改，告诉研究员，由他本人改。"}
# In the researcher's own session the hook asks: the words say what he is about to approve.
MAIL_ASK = {"send": "这条命令会以你的身份发出邮件，确认是你要发的再批准。",
            "out": "这条命令会以你的身份对外发出邮件或把邮件转进群里，确认是你要发的再批准。",
            "rule": "这条命令会改你的邮箱规则，规则长期生效，确认是你要改的再批准。"}


def mail_kind(c):
    """send, out or rule for a lark-cli call that sends mail or changes the mailbox's rules; None otherwise. A
    read never does (+rule-list, +rule-get); the four send commands do only with --confirm-send."""
    key = c["key"]
    if c["tier"] == "read":
        return None
    if key in MAIL_DRAFTS:
        return "send" if any(str(v).lower() != "false" for v in c["flags"].get("--confirm-send", [])) else None
    if key.startswith(MAIL_RULES):
        return "rule"
    return "out" if key in MAIL_OUT else None


def no_mail(who, data, kind):
    return refuse(who, data, MAIL_ASK[kind] if who.researcher else NO_MAIL[kind] % who.label)


# The token in a Feishu link: what follows /wiki/space/, /wiki/ or /docx/.
WIKI_LINK = re.compile(r"/(?:wiki/space|wiki|docx)/([A-Za-z0-9_-]+)")
LINK_KEYS = ("parent", "under")                       # receipt keys that hold a bare node token (or a work item ID)
# What a command writes, not where: a body that links a document of the knowledge base does not write into it.
BODY_FLAGS = ("--content", "--markdown", "--text", "--title", "--new-title", "--summary", "--description", "--pattern",
              "--reference-map")
API_METHODS = ("GET", "HEAD", "POST", "PUT", "PATCH", "DELETE")
# 1.1.10: a word of a knowledge-base or mail write that still holds a variable or a $(...) the parser could not put
# in hides where the write goes, or whether the mail goes out. The body text and local file names do not decide that.
# The flags that say where a document write goes (1.1.10: a list, not a pattern: --doc-format, --obj-type say how).
TARGET_FLAGS = {"--doc", "--url", "--token", "--node-token", "--obj-token", "--file-token", "--parent-token", "--folder-token",
                "--space-id", "--wiki-token", "--parent-node-token", "--parent-position", "--location"}
TARGET_FLAG = re.compile(r"^--(?:target|parent|dest|destination)-")
# The api calls whose body names where a document goes (a node made or moved, a file copied or imported, a document made
# in a folder): their --data and --params decide the target. For the others the path does.
KB_API_BODY = re.compile(r"/open-apis/(?:wiki/v2/spaces/[^/?]+/nodes(?:/[^/?]+/(?:move|copy))?|wiki/v2/tasks|wiki/v2/spaces/[^/?]+/nodes/move_docs_to_wiki"
                         r"|drive/v1/files/[^/?]+/(?:copy|move)|drive/v1/import_tasks|drive/v1/files/create_folder)(?:[/?]|$)|/open-apis/docx/v1/documents(?:\?|$)")
UNSEEN_CALL = "（%s）这条飞书命令要做什么看不到（%s 是展开不了的变量、参数或命令替换）；请把命令写全，不要经变量、函数参数或 xargs 传进去。"
UNSEEN_ARGS = "（%s）这条命令的参数里有展开不了的变量或命令替换（%s），hook 看不到它写到哪里、会不会发出去；请把实际的值直接写进命令。"
# A value that names a target is one of these, whole: a URL, a path, a bare token. A text with a link in it does not.
URL = re.compile(r"https?://[^\s/]+(/\S*)?")
API_PATH = re.compile(r"/?[A-Za-z0-9_.-]+(/[A-Za-z0-9_.:%-]*)+(\?\S*)?")
TOKEN = re.compile(r"[A-Za-z0-9_.-]+")


def wiki_marks(root):
    """{token: what it is} for the project's knowledge base as it is written down here (1.1.9): the space and the
    nodes of .solo-lab/feishu/ids.json, and the documents and parent nodes in the receipts under
    .solo-lab/packages/sent/. Nothing is asked of Feishu: a target that is not written down here is let through."""
    marks = {}
    for path, rec in receipts(os.path.join(root, project_paths.HOME, "packages", "sent")):
        doc = next((v for v in (rec.get("doc"), rec.get("docx")) if isinstance(v, str) and v), None)
        name = "文档 %s" % doc if doc else os.path.relpath(path, root)
        for value in strings(rec):
            for token in WIKI_LINK.findall(value):
                marks.setdefault(token, name)
        for key in LINK_KEYS:
            value = rec.get(key)
            if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]+", value) and not value.isdigit():
                marks.setdefault(value, "节点 %s（%s 的上一级）" % (value, name))
    wiki = (fc.load_json(os.path.join(root, project_paths.HOME, "feishu", "ids.json"), {}) or {}).get("wiki") or {}
    for key, node in (wiki.get("nodes") or {}).items():           # the skeleton nodes' names win over a receipt's link
        if isinstance(node, dict):
            for token in (node.get("node_token"), node.get("obj_token")):
                if isinstance(token, str) and token:
                    marks[token] = "节点“%s”" % (node.get("title") or key)
    if wiki.get("space_id"):
        marks[str(wiki["space_id"])] = "知识空间（space_id %s）" % wiki["space_id"]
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


def unclear_words(inv, c):
    """(words of a call that are not plain: hidden or with a $ left in, those of them before what the call does,
    flag names with a $ in them, words that may stand for several words)."""
    unclear = set(getattr(inv, "hidden", set())) | set(getattr(inv, "murky", set()))
    pos = c["pos"]
    try:
        verb = inv.args.index(pos[1], inv.args.index(pos[0]) + 1) if len(pos) > 1 else len(inv.args)
    except ValueError:
        verb = len(inv.args)
    before = [a for a in inv.args[:verb] if a in unclear]
    names = [f for f in c["flags"] if "$" in f or fc.QUOTED_DOLLAR in f]
    return unclear, before, names, set(getattr(inv, "multi", set()))


def unseen_args(inv, c, domain):
    """The words of a lark-cli write that decide where it goes, or whether a mail goes out, and still hold a value the
    command could steer and the text does not show (the parser lists them in inv.hidden). A mail: its bare words, a
    flag hidden in a variable. An api call: its path, and its --data and --params when the path is a document's. A
    document command: its bare words and the flags that name a target; not the body, not a file name or a title."""
    hidden = set(getattr(inv, "hidden", set())) | set(getattr(inv, "murky", set()))
    words = list(c["pos"])
    if domain == "api":
        _, paths = api_call(inv.args)
        if any(KB_API_BODY.search(p) for p in paths):
            words += [v for f in ("--data", "--params") for v in c["flags"].get(f, []) if isinstance(v, str)]
    elif domain != "mail":
        words += [v for flag, vs in c["flags"].items() if flag in TARGET_FLAGS or TARGET_FLAG.search(flag) for v in vs if isinstance(v, str)]
    return [w for w in words if w in hidden]


def check_lark(inv, c, who, policy, data, soft, rewritable):
    """1.1.9: a write into the project's knowledge base goes through docs.py, a Feishu message is the entry's;
    every other Feishu write is let through, with --as as the identity rule says (the researcher, 2026-12-01).
    High-risk writes and --yes stay the researcher's."""
    key, pol, name = c["key"], who.pol, who.label
    if c["help"]:
        return Verdict("allow", "查看帮助"), None
    if c["yes"]:                                      # 1.1.0: no session has a high-risk command of its own any more
        return Verdict("deny", "带 --yes 的命令只能由研究员本人执行。不要自己加 --yes；" + ASK_RESEARCHER), None
    if c["tier"] == "high-risk-write":
        return Verdict("deny", "%s 是 high-risk-write，只能由研究员本人执行。" % key + ASK_RESEARCHER), None
    if c["dry_run"]:
        return Verdict("allow", "--dry-run 只预览"), None
    domain = c["pos"][0] if c["pos"] else ""
    if domain == "api":                               # the catalog takes every api call for a write, GET included
        method, paths = api_call(inv.args)
        if method in ("GET", "HEAD"):
            return Verdict("allow", "只读命令"), None
        if any(p.startswith(IM_PATH) for p in paths):
            return refuse(who, data, "（%s）不能用 lark-cli api 写飞书消息：只有入口能发消息，用 im +messages-send、im +messages-reply。" % name), None
        mail = [p for p in paths if p.startswith(MAIL_PATH)]
        if mail:
            return no_mail(who, data, "rule" if any("/rules" in p for p in mail) else "out"), None
    unclear, before, flag_names, multi = unclear_words(inv, c)
    head = [w for w in c["pos"][:2] if w in unclear or "$" in w] + before
    if head:                                          # 1.1.10: lc() { lark-cli "$@"; }, lark-cli --as ${A[@]} im ...
        return refuse(who, data, UNSEEN_CALL % (name, "、".join(dict.fromkeys(head)))), None
    if c["tier"] != "read" and (domain in DOC_DOMAINS or domain in ("api", "mail", "im")) and (flag_names or multi):
        return refuse(who, data, UNSEEN_ARGS % (name, "、".join(flag_names + sorted(multi))[:200])), None   # --confirm${X}-send, "${A[@]}"
    if c["tier"] != "read" and (domain in DOC_DOMAINS or domain in ("api", "mail")):
        hidden = unseen_args(inv, c, domain)
        if hidden:
            return refuse(who, data, UNSEEN_ARGS % (name, "、".join(hidden[:3]))), None
    if mail_kind(c):
        return no_mail(who, data, mail_kind(c)), None
    new_args = None
    need = as_needed(policy, c)
    if need and c["as"] != need:
        if c["tier"] == "read":
            soft.append("%s：%s。" % (key, AS_HINT[need]))
        elif c["as"] is None and rewritable:
            new_args = list(inv.args) + ["--as", need]
        else:
            return Verdict("deny", "%s 是写命令，%s；身份不对，写出来的东西会落在别人名下。" % (key, AS_HINT[need])), None
    if c["tier"] == "read":
        return Verdict("allow", "只读命令"), new_args
    if key in pol.get("lark_write", ()):
        return Verdict("allow", "%s 在 %s 的写入白名单里" % (key, name)), new_args
    if not c["pos"]:
        return refuse(who, data, NO_SUBCOMMAND % "lark-cli"), None
    if domain in DOC_DOMAINS or domain == "api":
        hit = wiki_target(project_root(data), c)
        if hit:
            return refuse(who, data, "（%s）这条命令写的是项目知识库里的%s。%s" % (name, hit, DOCS_PY)), new_args
        return Verdict("allow", "%s 写的不是项目知识库" % key), new_args
    if domain == "im":
        if who.role == policy.get("entry_role"):
            return refuse(who, data, "（%s）不能执行写命令 %s：飞书消息用 im +messages-send、im +messages-reply 发。" % (name, key)), new_args
        return refuse(who, data, "（%s）不能执行飞书消息的写命令：只有入口能发消息。" % name), new_args
    return Verdict("allow", "%s 不是知识库和消息的写命令" % key), new_args


def to_the_scribe(who, policy, ask):
    """How a session gets a work item written, the last words of a refusal: `ask`, which sends it to the scribe.
    The entry talks to the researcher and the router alone, and what it wrote itself is registered through the
    router: until 1.1.8 the refusal sent the entry to the scribe as it does every other session."""
    if who.role != policy.get("entry_role"):
        return ask
    router = policy.get("router_role", "pmo-router")
    return "把草稿路径或要办的事交给路由 %s，由它请书记员办，你不直接找书记员。" % ((policy["agents"].get(router) or {}).get("fixed_session") or router)


def check_meegle(inv, c, who, policy, data, soft, rewritable):
    key, pol, name = c["key"], who.pol, who.label
    if c["help"]:
        return Verdict("allow", "查看帮助"), None
    unclear, before, flag_names, multi = unclear_words(inv, c)
    head = [w for w in c["pos"][:2] if w in unclear or "$" in w] + before
    if head or (c["tier"] != "read" and (unclear or flag_names)):
        return refuse(who, data, UNSEEN_CALL % (name, "、".join(dict.fromkeys(head + flag_names + sorted(unclear)))[:200])), None
    if c["tier"] == "admin":
        return Verdict("deny", "%s 属于登录、诊断上报或配置类命令，只能由研究员本人执行。确实要跑的，" % key + ASK_RESEARCHER), None
    if c["dry_run"]:
        return Verdict("allow", "--dry-run 只预览"), None
    if c["tier"] == "read":
        return Verdict("allow", "只读命令"), None
    new_args = list(inv.args)
    if key == "comment add":
        tagged = tag_comment(new_args, pol["tag"])
        if tagged is None:
            soft.append("评论的 --params 不是合法 JSON，没法补会话标签 %s；请写在内容开头。" % pol["tag"])
        elif tagged != new_args and not rewritable:
            soft.append("评论开头缺会话标签 %s；命令不是单条简单命令，没法自动补，请在内容开头加上。" % pol["tag"])
        else:
            new_args = tagged
    if rewritable and "--envelope" not in c["flags"]:
        new_args.append("--envelope")
    updated = new_args if new_args != inv.args else None
    if key in pol.get("meegle_write", ()):
        return Verdict("allow", "%s 在 %s 的写入白名单里" % (key, name)), updated
    if not c["pos"]:
        return refuse(who, data, NO_SUBCOMMAND % "meegle"), None
    return refuse(who, data, "（%s）不能执行写命令 %s。工作项、字段、节点和评论只由书记员写：%s" % (
        name, key, to_the_scribe(who, policy, "给书记员发【登记请求】，写上要它运行的 workitem.py 命令。"))), None


# settled reads the space; its --into writes the section of a draft of the session that runs it, a local file
LEDGER_READS = {"", "get", "next", "query", "mql", "trace", "status", "settled", "took", "-h", "--help"}
# The subcommands of docs.py and of workitem.py, every one a write (each takes --apply); a test holds both sets
# to the scripts' own argparse subcommands, so a new command cannot be left out of the hook again.
LEDGER_DOC_WORDS = {"upload", "attach", "page", "revise", "status-block", "append", "relink", "ensure-node", "brief", "lesson",
                    "pull"}
WORKITEM_WORDS = {"register", "reply", "confirm", "rollback", "forward", "update", "comment", "archive"}
LEDGER_WRITE_WORDS = LEDGER_DOC_WORDS | WORKITEM_WORDS
_WORDS = "|".join(re.escape(w) for w in sorted(LEDGER_WRITE_WORDS, key=len, reverse=True))
# ledger.py was one script until 1.1.0. Its write commands are in docs.py and workitem.py now, over ledger_core.py,
# and who may run them goes by the file: workitem.py is the scribe's alone; docs.py is every claimed session's,
# since a document is written by the session that answers for it and the script itself holds the session against
# the document's owner. That holds for the project's own copy of docs.py only (the one that still matches the
# manifest, run as `python … docs.py <command>`): a copy, a module import or code that starts the script is read
# as before, as a write of the scribe's. Code that imports any of the four modules counts as a write.
LEDGER_SCRIPTS = fc.LEDGER_SCRIPTS
DOCS_SCRIPT = "docs.py"
DOCS_FREE = False       # set while ledger_write looks for writes other than the project's docs.py running its own commands
LEDGER_MODULES = ("ledger", "ledger_core", "docs", "workitem")
_SCRIPT = "(?:%s)" % "|".join(re.escape(s) for s in LEDGER_SCRIPTS)
_MODULE = "(?:%s)" % "|".join(LEDGER_MODULES)
CODE_WRITE = re.compile(r"(?<![\w-])['\"](?:%s)['\"](?!\s*:)|%s['\"]?\s+(?:-\S+\s+)*(?:%s)\b" % (_WORDS, _SCRIPT, _WORDS))
CODE_RUNS_LEDGER = re.compile(r"run_(?:path|module)\([^)]*(?:ledger|workitem|(?<![\w/])docs(?:\.py)?['\"])")
CODE_IMPORTS_LEDGER = re.compile(r"\bimport\s+%s\b|\bfrom\s+%s\s+import\b|import_module\(\s*['\"]%s['\"]" % (_MODULE, _MODULE, _MODULE))
STRING_LITERAL = re.compile(r"""(['"])((?:\\.|(?!\1)[^\\\n])*)\1""")
LITERAL_AFTER = re.compile(r"(?:\}|%s)\s+(?:-\S+\s+)*(?:%s)\s+(?:\{|#?\d|--apply)" % (_SCRIPT, _WORDS))   # f"{L} archive {i}"
LITERAL_LEAD = re.compile(r"\s*(?:%s)\s+(?:#?\d{3,}|\{[^}]*\}|.*\s--apply\b)" % _WORDS)               # "archive 2106 --apply".split()
SHELL_SCRIPT = re.compile(r"^#!.*\b(?:sh|bash|zsh|dash|ksh)\b")
# Code can only start ledger.py through one of these (imports and runpy are checked separately). A backtick runs a
# command in perl, ruby or php; in Python it can only stand in a string or a comment (a Markdown code span), so
# Python code is read without it.
CODE_EXECUTES = re.compile(r"subprocess|os\.(?:system|popen|exec|spawn)|\bpty\.spawn|Popen|check_output|check_call|getoutput"
                           r"|child_process|execSync|execFileSync|spawnSync|\bsystem\s*\(|\bexec\s*\(|\bqx\b|%x|IO\.popen|Open3")
PYTHON = fc.PYTHON_RE
SHELLS_RUN = set(fc.SHELLS) | {"csh", "tcsh"}
SOURCE = {"source", "."}
INLINE_CODE = {"perl", "ruby", "node", "php", "bun", "deno"}
SCRIPT_MODULES = {"cProfile", "profile", "pdb", "trace", "runpy"}
RUN_WRAPPERS = {"sudo", "doas", "chrt", "ionice", "taskset", "nohup", "time", "command", "exec", "caffeinate",
                "arch", "nice", "timeout", "env", "stdbuf", "xargs"} | fc.RUNNERS
GLOB_QUALIFIER = re.compile(r"((?:ledger|workitem)[^\s;&|()<>'\"]*)\([^()\s]*\)")    # zsh: ledger.py(.)


def _is_ledger_script(tok):
    name = os.path.basename(tok)
    if name in LEDGER_SCRIPTS:
        return True
    return any(ch in name for ch in "*?[") and fc.glob_names_ledger(name)


def _ledger_named(tok, rest):
    """tok runs ledger.py: the script itself, or a renamed copy (my_ledger.py) given a write subcommand."""
    if _is_ledger_script(tok):
        return True
    return os.path.basename(tok).endswith(LEDGER_SCRIPTS) and _subcommand(rest) in LEDGER_WRITE_WORDS


def _may_apply(args):
    """Could these ledger.py arguments carry --apply? The option itself, any abbreviation argparse takes for
    it (--app), or a word the hook cannot read (a variable, a substitution, a glob)."""
    return any(len(a) >= 3 and "--apply".startswith(a.split("=", 1)[0]) or re.search(r"[$`*?\[]", a) or SUB_MARK.search(a) for a in args)


def _subcommand(args):
    """The ledger.py subcommand in the arguments after the script; --help before any -- makes it a read, and so
    does a write subcommand without --apply: ledger.py writes nothing then, it prints what it would do. Reads
    are never stopped (the researcher, 2026-11-20): until 1.0.10 the entry could not preview a revision."""
    head = args[:args.index("--")] if "--" in args else args
    if "-h" in head or "--help" in head:
        return "--help"
    sub = next((a for a in args if not a.startswith("-")), "")
    if sub in LEDGER_WRITE_WORDS and not _may_apply(args):
        return ""
    return sub


def _verdict(sub):
    return None if sub in LEDGER_READS else sub


def _writes_in_code(code, python=False):
    """Does Python (or other) source text run a ledger.py write? Imports of ledger count as writes.

    Only code that names ledger.py and can start a process counts (a data file such as
    ledger-open.json does not, nor a draft whose text mentions the command).
    A write word counts when it is quoted on its own as a list item ('register', not a
    'register': key), follows ledger.py, follows a {placeholder} inside a string and goes on
    with an argument (f"{L} archive {i}"), or starts a string that goes on with an ID or
    --apply ("archive 2106 --apply".split()). Full-line comments are skipped.
    """
    code = fc.code_lines(code)
    if CODE_IMPORTS_LEDGER.search(code):
        return True
    if not any(s in code for s in LEDGER_SCRIPTS) or not (CODE_EXECUTES.search(code) or not python and "`" in code):  # text about ledger.py written to a file
        return False
    if CODE_WRITE.search(code):
        return True
    return any(LITERAL_AFTER.search(m.group(2)) or LITERAL_LEAD.match(m.group(2))
               for m in STRING_LITERAL.finditer(code))


def _code_verdict(code, rest):
    """python -c CODE [args], or a script on stdin: CODE that runs ledger.py takes args as its subcommand."""
    if CODE_RUNS_LEDGER.search(code):
        return _verdict(_subcommand(rest)) if rest else "（代码里运行了 ledger.py）"
    return "（代码里调用了 ledger.py 的写命令）" if _writes_in_code(code, python=True) else None


class _Ctx:
    def __init__(self, bodies, cwd, depth):
        self.text, self.bodies, self.cwd, self.depth = "", bodies, cwd, depth
        self.assign = {}
        self.assigned = {}          # how many times each name is set (1.1.10: _put_in puts in one set once)
        self.unsteady = set()       # names a for, read, +=, unset or mapfile also sets
        self.dirs = []              # the directories pushd keeps for popd
        self.find_named = None      # inside a find: True when it selects ledger.py, so {} is the script


class _Stdin:
    """What a command reads on standard input, as far as the text shows."""

    def __init__(self, texts=(), ledger=False):
        self.texts = [t for t in texts if t is not None]
        self.ledger = ledger        # ledger.py itself: python3 - archive 1 < ledger.py, cat ledger.py | python3 -


def _put_in(word, ctx):
    """word with the variables of the same command put in, when each was set once and nothing else touches it (no
    for, read, +=, unset): otherwise the word keeps its $, and a ledger script named through it counts as a write."""
    if "$" not in word:
        return word
    state = fc.ShellState()
    for name, value in ctx.assign.items():
        if ctx.assigned.get(name) == 1 and name not in ctx.unsteady:
            state.known[name] = fc.expand(value, state, ctx.cwd)
    got, split = fc._expand(word, state, ctx.cwd)
    if not got or len(got) != 1 or "$" in got[0] or split or any(ch.isspace() for ch in got[0]) or fc.GLOB_CHARS.search(got[0]):
        return word                                   # ARGS="2106 --apply": the shell splits it; keep the $ and its fallback
    return got[0]


def _substitute(payload, ctx):
    for name, value in ctx.assign.items():
        payload = payload.replace("${%s}" % name, value).replace("$%s" % name, value)
    return payload


def _script_text(path, ctx):
    full = fc._full(path, ctx.cwd)
    if full in fc.TRUSTED:
        return None
    return fc.read_script(path, ctx.cwd)


def _python_run(argv, ctx, stdin, via_xargs=False):
    kind, script, rest = fc.python_target(argv[1:])     # option clusters: -BW ignore, -IBc CODE, -Bm mod
    if kind == "code":
        return _code_verdict(script, rest)
    if kind == "module":
        return _module_verdict(script, rest)
    if kind == "stdin":
        if stdin.ledger:
            return _verdict(_subcommand(rest))
        for text in stdin.texts:
            found = _code_verdict(text, rest)
            if found:
                return found
        known = stdin.texts and not any(m in t for t in stdin.texts for m in ("$(", "`", "ledger", "workitem", "docs.py", "$__SUB"))
        if not known and _names_ledger(ctx.text) and _subcommand(rest) in LEDGER_WRITE_WORDS:
            return _subcommand(rest)                   # python3 - archive 1 <<< "$(cat ledger.py)"
        return None
    if _ledger_named(script, rest):
        sub = _subcommand(rest)
        if DOCS_FREE and not via_xargs and sub in LEDGER_DOC_WORDS and os.path.basename(script) == DOCS_SCRIPT \
                and fc._full(script, ctx.cwd) in fc.TRUSTED:
            return None                                # the project's own docs.py: every claimed session's to run
        return "（xargs 传入的子命令）" if not sub and via_xargs else _verdict(sub)
    name = script.rsplit("/", 1)[-1]
    if ("$" in name or "`" in name) and _names_ledger(ctx.text) and _subcommand(rest) in LEDGER_WRITE_WORDS:
        return _subcommand(rest)                       # for f in .../ledger.py; do python3 $f archive ...
    text = _script_text(script, ctx)
    if text and _writes_in_code(text, python=True):
        return "（脚本 %s 里调用了 ledger.py 的写命令）" % script
    return None


def _ledger_module(name):
    return name.rsplit(".", 1)[-1] in LEDGER_MODULES


def _names_ledger(text):
    return any(s in text for s in LEDGER_SCRIPTS)


def _module_verdict(module, rest):
    if _ledger_module(module):
        return _verdict(_subcommand(rest))
    if module in SCRIPT_MODULES:
        for j, a in enumerate(rest):
            if _is_ledger_script(a):
                return _verdict(_subcommand(rest[j + 1:]))
            if a == "-m" and j + 1 < len(rest) and _ledger_module(rest[j + 1]):
                return _verdict(_subcommand(rest[j + 2:]))
            if module == "runpy" and _ledger_module(a):
                return _verdict(_subcommand(rest[j + 1:]))
    return None


def _pipe_out(argv, stdin, ctx):
    """(text, is ledger.py) that a command writes to a pipe: cat/head/tail of files or of their own
    standard input, echo/printf text."""
    if not argv:
        return None, False
    head = os.path.basename(argv[0])
    if head in ("cat", "head", "tail"):
        files = [a for a in argv[1:] if not a.startswith("-")]
        if not files:
            return "\n".join(stdin.texts) or None, stdin.ledger
        if any(_is_ledger_script(f) for f in files):
            return None, True
        return "\n".join(t for t in (_script_text(f, ctx) for f in files) if t) or None, False
    if head in ("echo", "printf"):
        return " ".join(a for a in argv[1:] if not a.startswith("-")), False
    return None, False


def _strip_substitutions(text, ctx):
    """Replace $(...) and `...` outside single quotes with placeholders; check what they run."""
    out, i, n, q, k = [], 0, len(text), None, 0
    while i < n:
        c = text[i]
        if q == "'":
            out.append(c)
            if c == "'":
                q = None
            i += 1
            continue
        if c == "'" and q is None:
            q = "'"
            out.append(c)
            i += 1
            continue
        if c == '"':
            q = None if q == '"' else '"'
            out.append(c)
            i += 1
            continue
        if c == "\\" and i + 1 < n:
            out.append(text[i:i + 2])
            i += 2
            continue
        inner = None
        if (text.startswith("$(", i) and not text.startswith("$((", i)) or (c in "<>" and text.startswith("(", i + 1) and q is None):
            depth, j = 1, i + 2                       # 1.1.10: <(...) and >(...) as well
            while j < n and depth:
                depth += {"(": 1, ")": -1}.get(text[j], 0)
                j += 1
            inner, i = text[i + 2:j - 1], j
        elif c == "`":
            j = text.find("`", i + 1)
            j = n if j < 0 else j
            inner, i = text[i + 1:j], j + 1
        if inner is not None:
            found = _ledger_write(inner, ctx.cwd, ctx.depth + 1, ctx.bodies)
            if found:
                return None, found
            k += 1
            out.append("$__SUB%d" % k)
            continue
        out.append(c)
        i += 1
    return "".join(out), None


def ledger_write(command, cwd=None, docs_free=False):
    """The ledger.py subcommand a shell command would run, unless it is a read.

    A guardrail against accidental writes by well-behaved agents, not a security
    boundary: enough obfuscation can always hide a command from a shell parser.
    Returns None when ledger.py is not run, or only with get/query/mql/trace/status/settled,
    --help, no subcommand, or a write subcommand without --apply (a preview: _subcommand). Handled: comments, new lines, ; && || |, cd, shell
    keywords and functions, wrappers and project runners (env, timeout, nice,
    sudo, xargs, uv run ...), python option clusters, -c / -m (ledger, runpy,
    cProfile ...), scripts on stdin (here-documents, here-strings, < file, pipes),
    script files run by a shell, source, python or their own path, $(...) and
    backticks, eval and sh -c (with simple $VAR substitution), find -exec, other
    interpreters' inline code, and glob script names.

    docs_free=True leaves out what every claimed session may run: a write command of docs.py, run from the
    project's own copy as `python … docs.py <command>`. What it returns then is a write that is the scribe's.
    """
    global DOCS_FREE
    DOCS_FREE = docs_free
    try:
        return _ledger_write(command, cwd, 0)
    finally:
        DOCS_FREE = False


def _ledger_write(command, cwd, depth, bodies=None):
    if depth > 4:
        return "（嵌套太深）" if _names_ledger(command) else None
    text, new = fc.split_heredocs(command)
    ctx = _Ctx(dict(bodies or {}), cwd, depth)
    ctx.bodies.update(new)
    for body, quoted in new.values():                  # $(...) in an unquoted here-document runs
        if not quoted:
            for inner in fc.split_substitutions(body, heredoc=True)[1]:   # 1.1.6: not a \` or a \$( the shell leaves as text
                found = _ledger_write(inner, cwd, depth + 1, ctx.bodies)
                if found:
                    return found
    text = GLOB_QUALIFIER.sub(r"\1", fc.strip_comments(text).replace("\\\n", " "))   # a comment ending in \ does not continue
    ctx.text = text                                    # still with the text of $(...): "ledger.py" in ctx.text
    text, found = _strip_substitutions(text, ctx)
    if found:
        return found
    try:
        tokens = fc.tokenize(text)
    except ValueError:
        return "（看不清的命令）" if _names_ledger(text) else None
    segs, piped = fc._segments(tokens)
    prev_out, prev_ledger = None, False
    for raw, is_piped in zip(segs, piped):
        docs, strings, infile = fc.seg_stdin(raw, ctx.bodies, ctx.cwd)
        texts = docs + strings
        from_ledger = bool(infile and _is_ledger_script(infile))
        if infile and not from_ledger:
            texts.append(_script_text(infile, ctx))
        if is_piped:
            texts.append(prev_out)
            from_ledger = from_ledger or prev_ledger
        stdin = _Stdin(texts, from_ledger)
        for tok in raw:
            if fc.ASSIGN_RE.match(tok):
                name, _, value = tok.partition("=")
                if name.endswith("+"):
                    ctx.unsteady.add(name[:-1])
                    continue
                ctx.assign[name] = value
                ctx.assigned[name] = ctx.assigned.get(name, 0) + 1
        words_ = [t for t in raw if not fc.ASSIGN_RE.match(t) and t not in fc.SHELL_KEYWORDS]
        for k_, w_ in enumerate(words_):              # while read B, printf -v B, getopts o B, declare -n B ...
            if w_ in ("for", "read", "unset", "mapfile", "readarray", "select", "getopts", "local", "declare", "typeset", "export"):
                ctx.unsteady.update(x for x in words_[k_ + 1:] if re.fullmatch(r"[A-Za-z_]\w*", x))
            elif w_ == "-v" and k_ and words_[k_ - 1] == "printf" and k_ + 1 < len(words_):
                ctx.unsteady.add(words_[k_ + 1])
        seg, _ = fc._drop_redirects(raw)
        argv, wrappers = fc._unwrap(seg)
        argv = [_put_in(a, ctx) for a in argv]       # 1.1.10: B=.claude/solo-lab/bin; python3 "$B/docs.py" upload ...
        if argv and os.path.basename(argv[0]) in fc.CD_COMMANDS:
            ctx.cwd = fc.change_dir(argv, ctx.cwd, ctx.dirs)
            prev_out, prev_ledger = None, False
            continue
        if argv and not (os.path.basename(argv[0]) == "find" or argv[0].startswith("-")):
            ctx.find_named = None
        found = _segment_write(argv, wrappers, ctx, stdin)
        if found:
            return found
        prev_out, prev_ledger = _pipe_out(argv, stdin, ctx)
    return None


def _direct_script(argv, ctx, runner=False):
    """./x.sh, ./x.py, uv run x.py: read the file and check it as what runs it. Run directly, the #! line says
    what (a .py name says nothing: #!/usr/bin/perl runs perl, whose backticks start a command), and a file with
    no #! is run by the shell (ENOEXEC). runner: a Python runner (uv run, poetry run ...) runs it."""
    path = argv[0]
    if "/" not in path and not os.path.isfile(os.path.join(ctx.cwd or ".", path)):
        return None
    text = _script_text(path, ctx)
    if not text or "\0" in text:
        return None
    first = text.split("\n", 1)[0]
    bang = first.startswith("#!")
    shell = bool(SHELL_SCRIPT.match(first)) or (not bang and not runner)
    if shell:
        return _ledger_write(text, ctx.cwd, ctx.depth + 1, ctx.bodies)
    python = "python" in first if bang else runner
    return "（脚本 %s 里调用了 ledger.py 的写命令）" % path if _writes_in_code(text, python) else None


def _segment_write(argv, wrappers, ctx, stdin):
    if not argv:
        return None
    head = os.path.basename(argv[0])
    via_xargs = any(os.path.basename(w) == "xargs" for w in wrappers)
    if via_xargs and stdin.texts:                         # echo archive 2106 | xargs python3 ledger.py
        argv = argv + " ".join(stdin.texts).split()

    def run_verdict(args):
        sub = _subcommand(args)
        if not sub and via_xargs:
            return "（xargs 传入的子命令）"
        return _verdict(sub)

    def check_texts(texts, bodies):
        """bodies: the here-documents a `bash x.sh` inside them may fall back on. A script this command has not
        written yet is read as each here-document on its own (bodies None): with itself among them, a `bash y.sh`
        inside it for a file the hook cannot see read it again, round and round until the depth limit."""
        for src in texts:
            found = _ledger_write(src, ctx.cwd, ctx.depth + 1, bodies)
            if found:
                return found
        return None

    if head == "eval":
        return _ledger_write(_substitute(" ".join(argv[1:]), ctx), ctx.cwd, ctx.depth + 1, ctx.bodies)
    if head in SHELLS_RUN:
        kind, value, _ = fc.shell_target(argv[1:])
        if kind == "command":
            return _ledger_write(_substitute(value, ctx), ctx.cwd, ctx.depth + 1, ctx.bodies)
        if kind == "script":
            text = _script_text(value, ctx)
            if text is not None:
                return _ledger_write(text, ctx.cwd, ctx.depth + 1, ctx.bodies)
            if not os.path.exists(fc._full(value, ctx.cwd)):  # written by a here-document earlier in this command
                return check_texts([b for b, _ in ctx.bodies.values()], None)   # each on its own, see check_texts
            return None
        return check_texts(stdin.texts, ctx.bodies)
    if head in SOURCE and len(argv) > 1:
        text = _script_text(argv[1], ctx)
        if text is not None:
            return _ledger_write(text, ctx.cwd, ctx.depth + 1, ctx.bodies)
        if not os.path.exists(fc._full(argv[1], ctx.cwd)):
            return check_texts([b for b, _ in ctx.bodies.values()], None)   # each on its own, see check_texts
        return None
    if head == "find" or (argv[0].startswith("-") and ctx.find_named is not None):
        if head == "find":                                # find bin -name ledger.py -execdir python3 {} <sub>
            ctx.find_named = fc.find_names_ledger(argv)
        else:                                             # the rest of a find split at ( or )
            ctx.find_named = ctx.find_named or fc.find_names_ledger(argv)
        for cmd in fc.find_clauses(argv):
            cmd = ["ledger.py" if a == "{}" and ctx.find_named else a for a in cmd]
            found = _ledger_write(shlex.join(cmd), ctx.cwd, ctx.depth + 1, ctx.bodies)
            if found:
                return found
        return None
    if head in INLINE_CODE:
        code = fc.inline_code(head, argv[1:])
        if code is None:
            files = [a for a in argv[1:] if not a.startswith("-")][:1]
            code = _script_text(files[0], ctx) if files else ("\n".join(stdin.texts) or None)
        if code and _writes_in_code(code):
            return "（%s 的代码里调用了 ledger.py 的写命令）" % head
        return None
    if PYTHON.search(head):
        return _python_run(argv, ctx, stdin, via_xargs)
    if _ledger_named(argv[0], argv[1:]):                  # ./ledger.py <sub>, uv run ledger.py <sub>
        return run_verdict(argv[1:])
    j = next((k for k, w in enumerate(argv) if PYTHON.search(os.path.basename(w))), None)
    wrapped = head in RUN_WRAPPERS or any(os.path.basename(w) in RUN_WRAPPERS for w in wrappers)
    if j is not None and wrapped:                         # a wrapper with option values we do not know
        return _python_run(argv[j:], ctx, stdin, via_xargs)
    if argv[0].startswith("$"):                           # $PY .../ledger.py <sub>
        s = next((k for k, w in enumerate(argv) if _is_ledger_script(w)), None)
        if s is not None:
            return run_verdict(argv[s + 1:])
        if _names_ledger(ctx.text):                       # L=…/workitem.py; $L archive
            return next((w for w in argv[1:] if w in LEDGER_WRITE_WORDS), None)
        return None
    return _direct_script(argv, ctx, runner=any(os.path.basename(w) in fc.RUNNERS | {"uvx"} for w in wrappers))


POOL_SUBS = ("claim", "expect", "release")
GIT_SWITCHES = ("checkout", "switch", "stash", "rebase", "merge", "reset", "clean", "restore", "pull")
GIT_VALUE_OPTIONS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env",
                     "--super-prefix", "--list-cmds"}
SHELL_NAMES = set(fc.SHELLS) | {"csh", "tcsh"}
# NAME, NAME=value, NAME+=value and NAME{,…} of the two identity variables
IDENTITY_WORD = re.compile(r"CLAUDE_CODE_[\w{,}]*SESSION_ID(?:\+?=|$)")
DECLARERS = ("export", "declare", "typeset", "readonly", "local")
CLEARS_ENV = re.compile(r"-[a-zA-Z]*i[a-zA-Z]*|--ignore-environment|-")      # env -i, env -vi, env -
PLUGIN_SCRIPT = re.compile(r"route|ledger|workitem|docs\.py|pool\.py|notify\.py|todo\.py")
ENV_VALUES = ("-u", "--unset", "-C", "--chdir", "-P", "-S", "--split-string")   # env's options that take the next word
TEXT_COMMANDS = {"echo", "printf", "print", "grep", "egrep", "fgrep", "rg", "ag", "git", "gh", "cat", "less", "more", "head",
                 "tail", "printenv", "man", "wc", "sort", "uniq", "diff", "jq", "sed", "awk", "tr", "cut", "column", "ls"}
# For text the parser does not read further (eval of a command's output, source of a pipe or of standard input, trap,
# zsh's repeat, nesting deeper than command_runs goes, text it cannot split into words): the identity variables named
# where a command could stand, or env -i / exec -c with a plugin script in the same command.
IDENTITY = r"CLAUDE_CODE_(?:HOST_)?SESSION_ID"
IDENTITY_TEXT = re.compile(
    r"\bunset\b[^;&|\n]*CLAUDE_CODE_"                                        # unset [-v] NAME, "NAME", NAME{,…}
    r"|\b(?:export|declare|typeset|readonly|local)\b[^;&|\n]*" + IDENTITY +  # export -n NAME, declare +x NAME
    r"|(?:^|\s)-u\s*['\"]?CLAUDE_CODE_|--unset[= ]\s*['\"]?CLAUDE_CODE_"     # env -u NAME
    r"|(?:^|[;&|({\n])\s*(?:[A-Za-z_]\w*=\S*\s+)*" + IDENTITY + r"\+?=", re.M)  # NAME=value where a command starts
CLEAR_TEXT = re.compile(r"(?:^|[\s;&|(`{])(?:env(?:[ \t]+(?:-[uCSP][ \t]+\S+|--\S+|[A-Za-z_]\w*=\S*))*[ \t]+"
                        r"(?:-[a-zA-Z]*i[a-zA-Z]*|--ignore-environment|-)(?=\s|$)|exec[ \t]+-[a-zA-Z]*c)")
STARTUP_FILE = re.compile(r">>?\s*['\"]?(?:~|\$HOME|\$\{HOME\}|/Use" r"rs/[^/\s]+|/home/[^/\s]+)/\.(?:zshenv|zshrc|zprofile|zlogin|bashrc|"
                          r"bash_profile|bash_login|profile)\b")              # what every later shell of every session runs
UNREAD = "\0unread"                                     # command_runs' mark in words for text it reads no further
SUB_MARK, split_substitutions = fc.SUB_MARK, fc.split_substitutions
VAR_REF = re.compile(r"\$\{(\w+)\}|\$(\w+)")


def expand(word, assign):
    """$NAME and ${NAME} replaced by values assigned earlier in the same command."""
    if "$" not in word or not assign:
        return word
    return VAR_REF.sub(lambda m: assign.get(m.group(1) or m.group(2), m.group(0)), word)


def target_dir(cur, path, root):
    """Where cd PATH (or git -C PATH) leads from cur, ~ and $VAR expanded; the project root when it
    cannot be told (cd -, a variable the hook does not have)."""
    if path == "-" or cur is None:
        return root
    path = os.path.expandvars(os.path.expanduser(path or "~"))
    if "$" in path or "`" in path:
        return root
    return os.path.normpath(path if os.path.isabs(path) else os.path.join(cur, path))


def full_path(path, where):
    return os.path.normpath(os.path.join(where or ".", os.path.expanduser(path)))


def fed_script(path, where, written, bodies):
    """Texts a shell or source would read from path: what this command wrote there earlier
    (echo, printf, cat or tee into it), the file itself, or, for a file that does not exist yet,
    the here-documents of the command."""
    full = full_path(path, where)
    texts = [written[full]] if full in written else []
    text = fc.read_script(full, None)
    if text is not None:
        texts.append(text)
    elif not texts and not os.path.exists(full):
        texts += [b for b, _ in bodies.values()]
    return texts


def out_file(raw, where):
    """The file a command's > or >> writes to, or None."""
    for i, t in enumerate(raw[:-1]):
        if t in (">", ">>", ">|", "&>"):
            return full_path(raw[i + 1], where)
    return None


def find_pick(argv):
    """What {} stands for in a find's -exec: git or pool.py when the find selects that file."""
    for i, a in enumerate(argv[1:], 1):
        if a in fc.FIND_NAMES and i + 1 < len(argv):
            names = [argv[i + 1]]
        elif not a.startswith("-") and (i == 1 or argv[i - 1] not in fc.FIND_NAMES):
            names = [a]
        else:
            continue
        for v in names:
            base = os.path.basename(v)
            for pick in ("git", "pool.py"):
                try:
                    if base == pick or fnmatch.fnmatchcase(pick, base):
                        return pick
                except re.error:
                    pass
    return None


def simple_output(tokens, where):
    """What one plain echo, printf or cat prints, from its tokens; None for anything else."""
    segs, _ = fc._segments(tokens)
    if len(segs) != 1:
        return None
    argv, _ = fc._unwrap(fc._drop_redirects(segs[0])[0])
    text = fc.pipe_output(argv, "", where)
    if text and argv and os.path.basename(argv[0]) == "printf":
        text = text.replace("\\n", "\n").replace("\\t", "\t")
    return text


def command_runs(command, cwd, root, depth=0, bodies=None, assign=None, written=None, words=None):
    """(argv, directory) of each simple command a shell command runs, as far as the text shows.

    Split at ; && || | and ( ); wrappers (env, timeout, nohup ...) dropped; cd, pushd and popd
    followed, but one inside ( ... ), $(...) or a pipeline stays there. Followed: $(...) and
    backticks the shell runs (not those inside single quotes, after a backslash or in a comment),
    sh -c and eval, simple NAME=value variables, here-documents, here-strings, pipes and files fed
    to a shell or to source (a file written earlier in the same command counts), and find -exec.
    Here-document bodies not fed to a shell, quoted arguments and comments are not commands.
    (None, text) stands for text the parser cannot read. words, when a list is passed, gets the words of each
    simple command with what stands in front of it (NAME=value, env -u NAME ...), redirects dropped, and
    [UNREAD, text] for text nested deeper than it reads."""
    if depth > 4:
        if words is not None:
            words.append([UNREAD, command])
        return []
    text, new = fc.split_heredocs(command)
    bodies = dict(bodies or {})
    bodies.update(new)
    assign = dict(assign or {})
    written = {} if written is None else written
    out = []

    def deeper(inner, where):
        return command_runs(inner, where, root, depth + 1, bodies, assign, written, words)

    for body, quoted in new.values():                   # an unquoted here-document expands $(...)
        if not quoted:
            for inner in split_substitutions(body, heredoc=True)[1]:
                out.extend(deeper(inner, cwd))
    text, subs = split_substitutions(fc.strip_comments(text).replace("\\\n", " "))
    try:
        tokens = fc.tokenize(text)
    except ValueError:
        for inner in subs:
            out.extend(deeper(inner, cwd))
        return out + [(None, text)]
    st, stack, done = {"where": cwd, "prev_out": None, "dirs": []}, [], set()

    def follow(cur, path):
        return target_dir(cur, path, root)

    def segment(raw, piped_in, piped_out):
        where = st["where"]
        for tok in raw:                                 # $(...) in this command runs here, before it
            for m in SUB_MARK.finditer(tok):
                k = int(m.group(1)) - 1
                if 0 <= k < len(subs) and k not in done:
                    done.add(k)
                    out.extend(deeper(subs[k], where))
        for tok in raw:
            if fc.ASSIGN_RE.match(tok):
                name, _, value = tok.partition("=")
                assign[name] = expand(value, assign)
        docs, strings, infile = fc.seg_stdin(raw, bodies, where)
        fed = docs + strings + (fed_script(infile, where, written, {}) if infile else [])
        if piped_in and st["prev_out"]:
            fed.append(st["prev_out"])
        stdin_text = "\n".join(t for t in fed if t)
        st["prev_out"] = None
        seg, _ = fc._drop_redirects(raw)
        argv, front = fc._unwrap(seg)
        argv = [expand(a, assign) for a in argv]
        if argv and (" " in argv[0] or "\t" in argv[0]):   # $C holding a command
            try:
                argv = shlex.split(argv[0]) + argv[1:]
            except ValueError:
                pass
        if words is not None:
            words.append(front + argv)
        if not argv:
            return
        head = os.path.basename(argv[0]).lstrip("\\")
        if head in fc.CD_COMMANDS:
            if not (piped_in or piped_out):
                st["where"] = fc.change_dir(argv, where, st["dirs"], follow)
            return
        if head in SHELL_NAMES:
            kind, value, _ = fc.shell_target(argv[1:])
            if kind == "command":
                out.extend(deeper(value, where))
                return
            for t in ([stdin_text] if kind == "stdin" else fed_script(value, where, written, bodies)):
                if t:
                    out.extend(deeper(t, where))
            out.append((argv, where))
            return
        if head in SOURCE and len(argv) > 1:
            for t in fed_script(argv[1], where, written, bodies):
                if t:
                    out.extend(deeper(t, where))
            return
        if head == "eval":
            out.extend(deeper(" ".join(argv[1:]), where))
            return
        if head == "find":
            pick = find_pick(argv)
            for clause in fc.find_clauses(argv):
                clause = [pick if x == "{}" and pick else x for x in clause]
                if clause:
                    out.extend(deeper(shlex.join(clause), where))
        if head == "xcrun" and len(argv) > 1:
            argv = argv[1:]
        out.append((argv, where))
        text_out = fc.pipe_output(argv, stdin_text, where)
        if text_out and (head == "printf" or (head == "echo" and "-e" in argv[1:2])):
            text_out = text_out.replace("\\n", "\n").replace("\\t", "\t")      # printf 'git stash\n'
        if head == "tee":
            text_out = stdin_text
            for f in argv[1:]:
                if not f.startswith("-"):
                    written[full_path(f, where)] = stdin_text
        target = out_file(raw, where)
        if target and text_out is not None:
            written[target] = text_out
        st["prev_out"] = text_out

    cur, piped_in, i = [], False, 0
    while i < len(tokens):
        tok = tokens[i]
        i += 1
        if tok in ("<", ">") and i < len(tokens) and tokens[i] == "(":        # <(cmd) >(cmd): runs cmd
            depth, j = 1, i + 1
            while j < len(tokens) and depth:
                depth += {"(": 1, ")": -1}.get(tokens[j], 0)
                j += 1
            inner = tokens[i + 1:j - 1]
            out.extend(deeper(" ".join(t if t in fc.SEPARATORS or t in fc.REDIRECTS else shlex.quote(t) for t in inner),
                              st["where"]))
            produced = simple_output(inner, st["where"]) if tok == "<" else None
            if produced:                                # bash <(echo git stash) reads what cmd prints
                cur += ["<<<", produced]
            i = j
            continue
        if tok in fc.SEPARATORS:
            piped_out = tok in ("|", "|&")
            if cur:
                segment(cur, piped_in, piped_out)
                cur = []
            piped_in = piped_out
            if tok == "(":
                stack.append((st["where"], list(st["dirs"])))
            elif tok == ")" and stack:
                st["where"], st["dirs"] = stack.pop()
            continue
        cur.append(tok)
    if cur:
        segment(cur, piped_in, False)
    for k, inner in enumerate(subs):
        if k not in done:
            out.extend(deeper(inner, st["where"]))
    return out


def pool_sub(argv):
    """The pool.py subcommand this argv runs (interpreter options, global options such as
    --offline and runner modules such as cProfile skipped), or None."""
    if not argv:
        return None
    if PYTHON.search(os.path.basename(argv[0])):
        kind, target, rest = fc.python_target(argv[1:])
        if kind == "module" and (target == "pool" or str(target).endswith(".pool")):
            script = "pool.py"
        elif kind == "module" and target in SCRIPT_MODULES:     # python3 -m cProfile -o x pool.py <sub>
            j = next((k for k, a in enumerate(rest) if os.path.basename(a) == "pool.py"
                      or ((target == "runpy" or (k and rest[k - 1] == "-m")) and (a == "pool" or a.endswith(".pool")))),
                     None)
            if j is None:
                return None
            script, rest = "pool.py", rest[j + 1:]
        elif kind == "script":
            script = target
        else:
            return None
    else:
        script, rest = argv[0], argv[1:]
    if os.path.basename(script or "").lstrip("\\") != "pool.py":
        return None
    return next((x for x in rest if not x.startswith("-")), "")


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


def check_pool_command(data, who, policy, root, command):
    """pool.py claim / expect / release: one plain command, run by a session allowed to."""
    runs = command_runs(command, data.get("cwd") or root, root)
    # --help prints the usage and does nothing: a read, wherever in a command it stands
    subs = [pool_sub(argv) for argv, _ in runs if argv and not ("-h" in argv or "--help" in argv)]
    sub = next((x for x in subs if x in POOL_SUBS), None)
    if sub is None:
        unread = [t for argv, t in runs if argv is None]
        if any("pool.py" in t and re.search(r"\b(?:%s)\b" % "|".join(POOL_SUBS), t) for t in unread):
            return refuse(who, data, "看不清的 pool.py 命令；认领、预登记、释放要写成单条简单命令。")
        return None
    if data.get("agent_id"):
        return Verdict("deny", "子智能体不能运行 pool.py %s：认领属于会话本身，不属于会话里开出的子智能体。" % sub)
    text = past_cd_home(command, root)
    try:
        argv = shlex.split(text)
    except ValueError:
        argv = []
    plain = (len(argv) >= 4 and PYTHON.search(os.path.basename(argv[0])) and argv[1] == "-I"
             and argv[2].endswith(".claude/solo-lab/bin/pool.py") and argv[3] == sub
             and not re.search(r"[;&|`$<>\n]", text))
    if not plain:
        return Verdict("deny", "pool.py %s 要写成单条简单命令：python3.12 -I .claude/solo-lab/bin/pool.py %s …；"
                               "前面最多带一句 cd 到本项目目录（cd <项目目录> &&），不带环境变量赋值、包装命令或 --offline 这类全局选项，"
                               "后面不接管道。" % (sub, sub))
    args = argv[4:]
    names = [a.split("=", 1)[0] for a in args if a.startswith("--")]
    twice = sorted({n for n in names if names.count(n) > 1})
    if twice:
        return Verdict("deny", "pool.py %s 的选项不能重复写（%s）：hook 和脚本会各读到不同的值。" % (sub, "、".join(twice)))
    desk = os.environ.get(pool.DESK_ENV) or ""
    given = flag_value(args, "--desk")
    if sub == "claim":
        if given is not None and given != desk:
            if desk:
                return Verdict("deny", "--desk %s 和本会话的桌面会话 ID 不一致。" % (given or "''"))
            return refuse(who, data, "hook 看不到本会话的桌面会话 ID，没法核对 --desk %s；会话自己的 Bash 里有桌面会话 ID 时，"
                                     "去掉 --desk 重试。" % (given or "''"))
        if who.origin in ("claim", "permit", "pending", "researcher"):
            return None                       # pool.py checks the permit against this session's own IDs
        if who.origin == "tombstone":
            return Verdict("deny", "本会话的认领已经释放；要重新认领，请研究员或开它的会话重新预登记。")
        if who.origin == "desk_conflict":
            return Verdict("deny", "本会话和已认领的 %s 共用一个桌面会话 ID（可能是从那个会话里起的进程），不能认领。"
                                   "清空上下文以后会自动接回；没接回的，请研究员在本会话里说“接回 %s”。" % (who.conflict, who.conflict))
        return Verdict("deny", "（%s）不能认领。" % who.label)
    if sub == "expect":
        role = flag_value(args, "--role") or ""
        if who.researcher:
            return None
        if who.origin != "claim":
            return Verdict("deny", "只有已认领的 +1（预登记本序列的 +0）、入口（预登记路由和书记员）、路由（预登记书记员）和研究员自己的会话能预登记。")
        mine = policy["agents"].get(who.role) or {}
        target = policy["agents"].get(role) or {}
        if who.role == policy.get("entry_role") and role in (policy.get("router_role"), policy.get("scribe_role")):
            return None
        if mine.get("rank") == 1 and who.role != policy.get("entry_role") and target.get("sequence") == mine.get("sequence") \
                and target.get("rank") == 0:
            return None                       # a +1 opens its +0s: the sidebar nests a session under the one that opened it
        if who.role == policy.get("router_role") and role == policy.get("scribe_role"):
            return None
        return Verdict("deny", "（%s）不能预登记 %s：+1 只预登记本序列的 +0，入口只预登记路由和书记员，路由只预登记书记员。" % (
            who.label, role or "这个角色"))
    if who.researcher:
        return refuse(who, data, "释放认领会让这个会话不再是 %s；请研究员确认。" % (args[0] if args else "该角色"))
    return Verdict("deny", "只有研究员能释放认领（pool.py release）。")


# The scripts of an initialisation, and which of their subcommands are the researcher's session's alone (None: all).
# Until 1.1.0 these were setup.py's subcommands, and space.py export. pool.py trust (1.2.0) records the trust that
# lets the pool open without a probe; pool.py failed (1.2.0) the sessions it opened that did not start.
SETUP_SCRIPTS = {"setup.py": None, "check.py": ("precheck", "check"), "space.py": ("export", "feishu", "template"),
                 "pool.py": ("open", "trust", "failed")}


def setup_sub(argv):
    """(script, subcommand) when argv runs one of the plugin's initialisation scripts with python; else None."""
    if not argv or not PYTHON.search(os.path.basename(argv[0])):
        return None
    kind, target, rest = fc.python_target(argv[1:])
    name = os.path.basename(target or "").lstrip("\\")
    if kind != "script" or name not in SETUP_SCRIPTS:
        return None
    return name, next((x for x in rest if not x.startswith("-")), "")


def check_setup(data, who, root, command):
    """Initialising changes what the project is bound to, starts logins and opens the pool: it is for
    the researcher's own session. So is space.py export, which writes a file wherever it is told."""
    if not any(s in command for s in SETUP_SCRIPTS):
        return None
    hits = []
    for argv, text in command_runs(command, data.get("cwd") or root, root):
        found = setup_sub(argv) if argv else (("setup.py", "") if "setup.py" in text else None)
        if found and (SETUP_SCRIPTS[found[0]] is None or found[1] in SETUP_SCRIPTS[found[0]]):
            hits.append(found)
    if not hits or (who.researcher and not data.get("agent_id")):
        return None
    if any(sub_ == "login" for _, sub_ in hits):
        return Verdict("deny", "登录由研究员的会话发起（setup.py login），研究员扫码完成：把“登录过期”报给研究员。")
    return Verdict("deny", "%s 只由研究员的会话运行：把要做的事报给研究员。" % " ".join(x for x in hits[0] if x))


def _clears(opts, after, command):
    """env -i, env - (opts holding one) or exec -c in front of `after`: the variables are gone for what it runs. That
    counts in front of a plugin script, or of a shell or Python, which runs what the command feeds it."""
    head = os.path.basename(after[0]) if after else ""
    fed = head in SHELL_NAMES or fc.PYTHON_RE.match(head)
    return bool(PLUGIN_SCRIPT.search(command if fed else " ".join(after)))


def _env_words(rest):
    """(env's own words, the command after them) in rest, the words after an `env`."""
    j = 0
    while j < len(rest) and (rest[j].startswith("-") or fc.ASSIGN_RE.match(rest[j])):
        j += 2 if rest[j] in ENV_VALUES else 1
    return rest[:j], rest[j:]


def identity_change(words, command):
    """Does one simple command change the identity variables? NAME=value (NAME+=value) in front of it or among
    env's words, env -u NAME (--unset=NAME), unset with any CLAUDE_CODE_ name or pattern (unset -m 'CLAUDE_CODE_*'),
    export/declare/typeset/readonly/local NAME (export -n, declare +x, NAME=value), and env -i, env - or exec -c in
    front of a plugin script, or in front of a shell or Python, which runs what the command feeds it (a here-document,
    a pipe, a script). The same words behind a command the parser does not know (script -q /dev/null env -u NAME,
    sandbox-exec, a function's "$@") count too; the arguments of a text command (echo, grep, git) and here-document
    text do not."""
    argv, front = fc._unwrap(words)
    if any(IDENTITY_WORD.match(re.sub(r"^(?:-u|--unset=)", "", w)) for w in front + argv[:1]):
        return True
    names = [os.path.basename(w) for w in front]
    if "exec" in names and any(re.fullmatch(r"-[a-zA-Z]*c[a-zA-Z]*", w) for w in front[names.index("exec") + 1:]) \
            and _clears([], argv, command):
        return True
    env = next((k for k, w in enumerate(names) if w == "env"), None)
    if env is not None and any(CLEARS_ENV.fullmatch(w) for w in front[env + 1:]) and _clears(front[env + 1:], argv, command):
        return True
    head = os.path.basename(argv[0]).lstrip("\\") if argv else ""
    if head in TEXT_COMMANDS:
        return False
    for k, w in enumerate(argv):
        base = os.path.basename(w)
        rest = argv[k + 1:]
        if base == "unset" and any("CLAUDE_CODE_" in a for a in rest):
            return True
        if base in DECLARERS and any(IDENTITY_WORD.match(a) for a in rest):
            return True
        if base == "env" and k:
            opts, after = _env_words(rest)
            if any(IDENTITY_WORD.match(re.sub(r"^(?:-u|--unset=)", "", o)) for o in opts):
                return True
            if any(CLEARS_ENV.fullmatch(o) for o in opts) and _clears(opts, after, command):
                return True
        if base == "exec" and k and rest and re.fullmatch(r"-[a-zA-Z]*c[a-zA-Z]*", rest[0]) and _clears([], rest[1:], command):
            return True
    return False


def not_read(words):
    """Does this simple command run text the parser does not read: eval of a command's output, source of a pipe, of
    standard input or of a process substitution, a trap or zsh's repeat?"""
    argv, _ = fc._unwrap(words)
    head = os.path.basename(argv[0]).lstrip("\\") if argv else ""
    if head == "eval":
        return any("$(" in a or "`" in a or SUB_MARK.search(a) for a in argv[1:])
    if head in SOURCE:
        return len(argv) < 2 or argv[1] in ("-", "=", "/dev/stdin") or argv[1].startswith(("/dev/fd/", "<(", "=(")) \
            or bool(SUB_MARK.search(argv[1]))
    return head in ("trap", "repeat")


def identity_text(text):
    return bool(IDENTITY_TEXT.search(text) or (CLEAR_TEXT.search(text) and PLUGIN_SCRIPT.search(text)))


def check_identity_vars(data, who, command, root):
    """A command that unsets, clears or sets the session's identity variables would speak for another session to the
    plugin's scripts (with neither variable, pool.caller() takes the caller for the researcher). Judged on the simple
    commands the shell runs (command_runs), not on the text: a file name or a list line in a here-document is not a
    command. Where the parser reads no further (see not_read, nesting too deep, text it cannot split), and in what is
    written to a shell's startup file, the text itself is checked."""
    if not any(w in command for w in ("CLAUDE_CODE_", "env", "exec")):
        return None
    words = []
    runs = command_runs(command, data.get("cwd") or root, root, words=words)
    unread = [text for argv, text in runs if argv is None] + [w[1] for w in words if w[:1] == [UNREAD]]
    simple = [w for w in words if w[:1] != [UNREAD]]
    for argv, text in runs:
        if argv is None:
            simple.extend([w.strip("'\"") for w in part.split()] for part in re.split(r"[;&|()\n`]", text))
    if any(identity_text(t) for t in unread) or any(identity_change(w, command) for w in simple) \
            or ((any(not_read(w) for w in simple) or STARTUP_FILE.search(command)) and identity_text(command)):
        return refuse(who, data, "不要改或清掉 CLAUDE_CODE_SESSION_ID、CLAUDE_CODE_HOST_SESSION_ID（unset、env -u、env -i、exec -c、"
                                 "export -n 都算）：认领和账本写权按它们认会话。")     # the researcher's own session: asked, as the other hard rules
    return None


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


def git_switch(command, root, cwd=None):
    """The git subcommand that switches, stashes, merges or pulls in this project's working tree,
    if the command runs one. Read-only forms (stash list/show, --help, clean -n) and git run in
    another tree (-C, --work-tree, a cd before it, a linked worktree) do not count; with --git-dir
    alone the working tree is still the current directory."""
    for argv, where in command_runs(command, cwd or root, root):
        if not argv:
            continue
        head = os.path.basename(argv[0]).lstrip("\\")
        if head == "gh" and argv[1:3] == ["pr", "checkout"]:
            if not outside(where, where, root):
                return "pr checkout"
            continue
        if head != "git":
            continue
        i, target, work = 1, where, None
        while i < len(argv) and argv[i].startswith("-"):
            opt = argv[i].split("=", 1)[0]
            value = argv[i].split("=", 1)[1] if "=" in argv[i] else (argv[i + 1] if i + 1 < len(argv) else "")
            if opt == "-C" and value:
                target = target_dir(target, value, root)
            elif opt == "--work-tree" and value:
                work = value
            i += 1 if "=" in argv[i] else (2 if opt in GIT_VALUE_OPTIONS else 1)
        if work:
            target = target_dir(target, work, root)
        if i >= len(argv) or argv[i] not in GIT_SWITCHES or outside(target, target, root):
            continue
        sub, rest = argv[i], argv[i + 1:]
        if "-h" in rest or "--help" in rest:
            continue
        if sub == "stash" and rest[:1] in (["list"], ["show"]):
            continue
        if sub == "clean" and any(x in ("-n", "--dry-run") or (x.startswith("-") and not x.startswith("--") and "n" in x)
                                  for x in rest):
            continue
        return sub
    return None


def check_git(data, who, command, root):
    sub = git_switch(command, root, data.get("cwd"))
    if not sub:
        return None
    reason = ("（%s）不能在共享工作区里运行 git %s：会话池的会话共用这个目录，切分支、stash、reset、pull 这类命令会丢掉"
              "或混进别的会话还没提交的改动。要研究员来做的，" % (who.label, sub)) + ASK_RESEARCHER
    return refuse(who, data, reason)


def check_ledger(data, who, policy, root, sub, scribes=None):
    """sub: the first ledger write the command runs. scribes: the first one that is not the project's docs.py
    running a command of its own (None when there is none): a write only the scribe may run."""
    scribe = policy.get("scribe_role", "pmo-scribe")
    fixed = (policy["agents"].get(scribe) or {}).get("fixed_session") or scribe
    pl, ok = pool.load(root)
    if not ok or len(pool.claims_of(pl, scribe)) > 1:
        return Verdict("deny", "认领表读不出来，或者书记员的认领不止一条：为免两处同时写账本，所有会话都先停写。"
                               "请研究员用 pool.py show 核对，release 多余的认领。")
    if who.origin == "claim" and who.role == scribe:
        if pool.scribe_ok(pl, policy, who.claim):
            return Verdict("allow", "唯一认领的书记员 %s 写账本" % who.name)
        return Verdict("deny", "这条书记员认领已经失效；请研究员用 pool.py show 核对。")
    if who.origin == "claim" and not scribes:
        return Verdict("allow", "%s 运行 docs.py %s：建文档谁都能做，回执记下作者，该谁做的由脚本核对" % (who.name, sub))
    word = scribes or sub
    request = (policy.get("msg") or {}).get("register_request", "登记请求")
    if word in LEDGER_DOC_WORDS:                       # a command of docs.py, but not run from the project's own copy
        return refuse(who, data, "（%s）要运行 docs.py %s，请照原样写：python3.12 -I .claude/solo-lab/bin/docs.py %s …。"
                                 "别的写法（脚本的副本、import、让别的程序代跑）hook 认不出是项目自己的文档脚本；"
                                 "照原样写还被拒绝，是项目里的 docs.py 被改过，请研究员重跑 init --apply。" % (who.label, word, word))
    script = "workitem.py " if word in LEDGER_WRITE_WORDS else "账本脚本"
    return refuse(who, data, "（%s）不能运行 %s%s：工作项、字段和状态只由书记员 %s 写，%s"
                             "文档归你自己写：上传用 docs.py upload，修订用 docs.py revise。" % (
                                 who.label, script, word, fixed, to_the_scribe(who, policy, "给它发【%s】，写上这条命令。" % request)))


NOT_WHOLE = "命令里除了飞书和账本调用还有别的，hook 不替整条命令答允许，权限照 Claude Code 自己的检查（其中的飞书或账本调用：%s）"


def whole(verdict, parsed):
    """An allow from this hook lets the whole command past Claude Code's own permission checks, so it stands
    only for a command the hook judged whole (parsed.plain: nothing but lark-cli, meegle and the project's own
    ledger.py, cd between them). For any other command the allow becomes no answer, with no rewritten input;
    guard.jsonl keeps why. Deny and ask stay as they are."""
    if verdict.decision == "allow" and not parsed.plain:
        verdict.decision, verdict.updated = None, None
        verdict.reasons = [NOT_WHOLE % "；".join(verdict.reasons)]
    return verdict


def check_bash(data, who, policy, risk, soft, command=None):
    tool_input = data.get("tool_input") or {}
    command = tool_input.get("command") or "" if command is None else command
    root = project_root(data)
    verdict = Verdict()
    for found in (check_identity_vars(data, who, command, root), check_pool_command(data, who, policy, root, command),
                  check_setup(data, who, root, command), check_git(data, who, command, root)):
        if found:
            verdict.merge(found)
    if verdict.decision == "deny":
        return verdict
    ledger = ledger_write(command, data.get("cwd") or root)
    if ledger:
        verdict.merge(check_ledger(data, who, policy, root, ledger, ledger_write(command, data.get("cwd") or root, docs_free=True)))
        if verdict.decision == "deny":
            return verdict
    parsed = fc.parse(command, data.get("cwd") or root)
    if parsed.error and parsed.mentions:
        return verdict.merge(refuse(who, data, "命令里用到飞书命令行，但%s；请改成单条简单命令。" % parsed.error))
    hidden = [o for o in parsed.opaque if "飞书" in o or parsed.mentions] + (parsed.unseen if parsed.mentions else [])
    if hidden:
        verdict.merge(refuse(who, data, "看不到实际执行的飞书命令（%s）；请直接写出单条命令。" % "；".join(hidden)))
        for inv in parsed.invocations if not who.researcher else ():    # 1.1.10: a session's refusal also names a
            judge = check_lark if inv.cli == "lark" else check_meegle          # call it does read and refuses
            v, _ = judge(inv, fc.classify(inv, risk), who, policy, data, [], False)
            if v.decision == "deny":
                verdict.merge(v)
        return verdict
    if not parsed.invocations:
        return whole(verdict, parsed)
    rewritable = (parsed.simple and len(parsed.invocations) == 1 and data.get("tool_name") == "Bash"
                  and "$" not in command and "`" not in command)
    for inv in parsed.invocations:
        c = fc.classify(inv, risk)
        if inv.cli == "lark":
            v, new_args = check_lark(inv, c, who, policy, data, soft, rewritable)
        else:
            v, new_args = check_meegle(inv, c, who, policy, data, soft, rewritable)
        verdict.merge(v)
        if new_args is not None and v.decision in ("allow", "ask"):
            updated = dict(tool_input)
            updated["command"] = shlex.join(inv.prefix + new_args)
            verdict.updated = updated
    if verdict.decision == "deny":
        verdict.updated = None
    return whole(verdict, parsed)


# --------------------------------------------------------------- files
EDIT_WINDOW = datetime.timedelta(minutes=30)


def note_edit(root, rel, who, data, soft):
    """Remind both sides when two sessions change the same file within 30 minutes."""
    me = who.name or "%s:%s" % (who.role, (data.get("session_id") or "")[:8])
    path = os.path.join(pool.state_dir(root), "edits.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".lock", "a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            edits = fc.load_json(path, {}) or {}
            at = pool.now()
            fresh = {}
            for k, rows in edits.items():
                keep = [r for r in rows if (pool.parse_time(r.get("at")) or at) > at - EDIT_WINDOW]
                if keep:
                    fresh[k] = keep
            others = sorted({r["who"] for r in fresh.get(rel, []) if r.get("who") != me})
            if others:
                soft.append("%s 在 30 分钟内也被 %s 改过；先和对方对一下，别互相覆盖。" % (rel, "、".join(others)))
            fresh.setdefault(rel, [])
            fresh[rel] = [r for r in fresh[rel] if r.get("who") != me] + [{"who": me, "at": pool.stamp(at)}]
            pool.save_json(path, fresh)
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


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


def old_place(rels, who, data, policy):
    """The answer to an edit of one of the plugin's own files where it sat until 1.1.7, at the project's root: 1.1.8
    keeps it at the same path under project_paths.HOME, and a session's history and the project's memory still name
    the old one, where no script looks any more. Denied with the new path; the researcher's own session is asked,
    since the file may be one of his own. None for any other path, a file of the user's own in a directory of the
    same name among them: those go by the rules as they were. The names are project_paths.old_places; this check
    goes when they go, together with init --migrate, once every project in use has been migrated."""
    if not project_paths.migrated(project_root(data)):     # a project first set up in 1.1.8: a file of that name is the user's
        return None
    patterns = project_paths.old_places(policy.get("sequences") or [])
    old = next((r for r in rels if path_matches(r, patterns)), None)
    if old is None:
        return None
    reason = "%s 是旧路径：组织自己的文件已经搬进 %s/，写在旧路径脚本找不到。改写到 %s/%s。" % (old, project_paths.HOME, project_paths.HOME, old)
    if not who.researcher:
        return Verdict("deny", reason)
    if data.get("permission_mode") in pool.BYPASS_MODES:
        return Verdict("deny", "%s当前是 %s 模式，确认框弹不出来：确实要写在旧路径的，请研究员自己改。" % (reason, data["permission_mode"]))
    return Verdict("ask", reason + "确实要写在旧路径的，要研究员确认。")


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
        tmpdir = os.environ.get("TMPDIR", "")
        if full.startswith(TMP_PREFIXES) or (tmpdir and full.startswith(os.path.realpath(tmpdir))):
            return Verdict()
        if not who.researcher:
            soft.append("（%s）写到了项目目录和临时目录以外：%s；确认这是该写的地方。" % (who.label, path))
        return Verdict()
    rel = rels[0]
    if any(path_matches(r, policy["h_paths"]) for r in rels):
        if who.role in policy["h_writers"] or who.researcher:
            if data.get("permission_mode") in pool.BYPASS_MODES:
                return Verdict("deny", "评测协议用到的文件改动要研究员确认；当前是 %s 模式，确认框弹不出来，请研究员自己改。" % data["permission_mode"])
            return Verdict("ask", "评测协议用到的文件（评测脚本、评测集和接口），改动要研究员确认。")
        return Verdict("deny", "评测协议用到的文件（评测脚本、评测集和接口）在优化过程中保持不变；只有质量序列能提出修改，并且要研究员签字。")
    moved = old_place(rels, who, data, policy)      # answered below, once the owned paths have had their say
    try:
        if moved is None:                       # an edit that is turned back is not one to remember
            note_edit(project_root(data), rel, who, data, soft)
    except Exception:                          # a soft check never blocks
        pass
    soft_owned = policy.get("soft_owned") or {}
    owned = False
    for r in rels:                              # each path: a soft-owned pattern first, then the first owned one
        if any(path_matches(r, [pattern]) for pattern in soft_owned):
            continue
        for pattern, owners in policy["owned_paths"].items():
            if path_matches(r, [pattern]):
                if who.role not in owners:
                    owner = "、".join(owners) if owners else ("研究员本人（改插件后重跑 init；改设置的，把 .solo-lab/task.json 复制到项目目录以外改好，"
                                                              "运行 init --task <改好的文件> --apply）")
                    return Verdict("deny", "%s 只能由 %s 修改。" % (pattern, owner))
                owned = True
                break
    # After the two rules above, which guard data: this one never turns a denial of theirs into a prompt. Before all
    # that follows, which answers allow or nothing by the session's role and the task's paths: in a repository of
    # the user's own the editable paths may cover the old place, and the file is turned back all the same.
    if moved is not None:
        return moved
    for pattern, owners in soft_owned.items():
        if any(path_matches(r, [pattern]) for r in rels):
            if who.role not in owners and not who.researcher:
                soft.append("%s 照规范由 %s 提出修改；改了要在交付里写明原因。" % (pattern, "、".join(owners) or "研究员本人"))
            return Verdict()
    if owned:
        return Verdict()
    if path_matches(rel, policy["x_paths"]) and who.role not in policy["x_writers"]:
        if not who.researcher:
            soft.append("可改范围里的代码照规范只由工程序列修改；改了要在交付里写明。")
        return Verdict()
    if path_matches(rel, who.pol.get("write_paths", [])):
        return Verdict("allow", "在 %s 的写入范围内" % who.label)
    if not who.researcher:
        soft.append("（%s）的写入范围是：%s；%s 不在里面，确认是你该改的。" % (
            who.label, "、".join(who.pol.get("write_paths", [])) or "无", rel))
    return Verdict()


def check_agent(data, who, policy, soft):
    tool_input = data.get("tool_input") or {}
    if tool_input.get("name"):
        return Verdict("deny", "派子智能体时不要带 name：开着 agent teams 时，带 name 的派发会变成队员。去掉 name 重试。")
    target = tool_input.get("subagent_type") or "general-purpose"
    if target == policy.get("scribe_role"):
        fixed = (policy["agents"].get(target) or {}).get("fixed_session") or target
        return Verdict("deny", "不用 Agent 工具派书记员：%s" % to_the_scribe(who, policy, "登记请求发消息给 %s。" % fixed))
    if target in policy["agents"]:
        soft.append("要委托 %s，就给它的会话发消息（先跑 pool.py show --role %s），不要用 Agent 工具另派一个池外的实例。" % (target, target))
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
        return Verdict(gate="allowed_urgent", note="本轮有插队的决策 #%s 转到你这里，可以问这一次。" % st["ask_ok"])
    verdict = Verdict("allow", "其他 agent 会话叫醒的轮次，收尾里的提问已去掉", gate="stripped",
                      note="这一轮是其他 agent 会话叫醒的：收尾里的提问已去掉，只留回顾。")
    verdict.updated = {k: v for k, v in tool_input.items() if k not in ASK_KEYS}
    return verdict


def check_ask(data, who, policy):
    """In a turn another agent session started nobody answers AskUserQuestion: denied in every pool
    session. The researcher's turns and the app's are left alone."""
    st = agent_turn(data, who)
    if st is None:
        return Verdict()
    decide = (policy.get("msg") or {}).get("decide", "需拍板")
    reason = ("这一轮是其他 agent 会话叫醒的，研究员多半不在：不用 AskUserQuestion。要研究员拍板的事写成决策包，登记后发【%s】给路由；"
              "+0 写进交付包。" % decide)
    if who.role == policy.get("entry_role"):
        note = ("本轮有插队的决策 #%s 转到你这里：在收尾里问研究员这一次。" % st["ask_ok"] if st.get("ask_ok")
                else "要研究员拍板的事写成决策包，交路由登记进决策队列。")
    elif (policy["agents"].get(who.role) or {}).get("rank") == 1:
        note = "要研究员拍板的事写成决策包，登记后写【%s】发给路由。" % decide
    else:
        note = "要拍板的事写进交付包。"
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
            "decision": verdict.decision, "reason": "；".join(verdict.reasons)[:200],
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
    """Plugin scripts that still match the manifest: the copies in .claude/solo-lab/bin/, and the
    ones the researcher's session runs from where the plugin is installed (setup.py)."""
    m = fc.load_json(os.path.join(root, ".claude", "solo-lab", "manifest.json"), {}) or {}
    out = set()
    for rel, digest in (m.get("files") or {}).items():
        if rel.startswith(".claude/solo-lab/bin/") and rel.endswith(".py"):
            full = os.path.join(root, rel)
            try:
                with open(full, "rb") as f:
                    if hashlib.sha256(f.read()).hexdigest() == digest:
                        out.add(os.path.normpath(full))
            except OSError:
                pass
    for path, digest in (m.get("plugin_scripts") or {}).items():     # setup.py and its like, where the plugin is installed
        try:
            with open(path, "rb") as f:
                if hashlib.sha256(f.read()).hexdigest() == digest:
                    out.add(os.path.normpath(path))
        except OSError:
            pass
    return out


def evaluate(data):
    """(verdict, soft reminders) for one PreToolUse call."""
    root = project_root(data)
    fc.TRUSTED = trusted_scripts(root)
    policy = fc.load_json(os.path.join(HERE, "policy.json"))
    if not policy:
        raise RuntimeError("读不到 policy.json")
    if policy.get("version") != POLICY_VERSION:
        raise RuntimeError("policy.json 是第 %s 版，这个 guard.py 要第 %d 版：两者不配套，硬规则会悄悄变样，所以先全部拒绝。"
                           "请研究员在 Claude 以外的终端里把 .claude/hooks/ 下的 guard.py.new 和 policy.json.new 一起合并，"
                           "再运行 setup.py init --apply" % (policy.get("version"), POLICY_VERSION))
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
    else:
        verdict = Verdict()
    touch(root, data, who)
    log(root, data, who, verdict, soft)
    return verdict, soft


def main():
    try:
        data = json.load(sys.stdin)
        if not isinstance(data, dict):
            raise ValueError("hook 输入不是 JSON 对象")
        verdict, soft = evaluate(data)
        out = {"hookEventName": "PreToolUse"}
        if verdict.decision:
            out["permissionDecision"] = verdict.decision
            out["permissionDecisionReason"] = "；".join(verdict.reasons) or verdict.decision
            if verdict.updated is not None:
                out["updatedInput"] = verdict.updated
        context = verdict.notes + ["提醒：" + s for s in soft]
        if context:
            out["additionalContext"] = "\n".join(context)
        if len(out) > 1:
            sys.stdout.write(json.dumps({"hookSpecificOutput": out}, ensure_ascii=True) + "\n")
            sys.stdout.flush()
    except Exception as e:  # fail closed: exit 2 blocks; any other exit code would let the call through
        try:
            sys.stderr.write("[guard] 检查出错，按拒绝处理：%r\n" % e)
        finally:
            sys.exit(2)
    sys.exit(0)


if __name__ == "__main__":
    main()
