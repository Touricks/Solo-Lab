"""Parse Bash command text and classify lark-cli / meegle invocations.

Shared by guard.py (PreToolUse) and audit.py (PostToolUse). Python 3.9
standard library only. This is a guardrail that reads command text; it cannot
see what a script does internally, so it is not a security boundary.
"""
import ast
import fnmatch
import glob
import itertools
import json
import os
import re
import shlex

CLI_BASENAMES = {"lark-cli": "lark", "meegle": "meegle"}
NPX_PACKAGES = (("@larksuite/cli", "lark"), ("@lark-project/meegle", "meegle"))
SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "fish"}
INTERPRETERS = {"python", "python3", "node", "ruby", "perl", "deno", "bun", "php"}
PASS_WRAPPERS = {"command", "builtin", "exec", "nohup", "noglob", "time"}
# Their own options, with how many words each takes. command -v and -V only look a name up: they are not skipped.
PASS_OPTIONS = {"command": {"-p": 1}, "exec": {"-c": 1, "-l": 1, "-cl": 1, "-lc": 1, "-a": 2},
                "time": {"-p": 1, "-l": 1, "-h": 1, "-a": 1, "-v": 1, "-o": 2, "-f": 2}}
# Wrappers that run the command as it stands, as the same user. A call behind any other word in front (sudo, doas,
# sshpass, xargs, uv run, a function being defined) is still read and judged, but guard.py answers no allow for it.
PLAIN_WRAPPERS = PASS_WRAPPERS | {"env", "timeout", "nice", "stdbuf", "caffeinate"}
RUNNERS = {"uv", "poetry", "pipenv", "pdm", "hatch", "rye", "pixi", "conda", "mamba", "micromamba"}
RUNNER_GLOBAL_VALUES = {"--directory", "--project", "--config-file", "--cache-dir", "-C", "-P", "--manifest-path",
                        "--data-dir", "--env", "-e"}
VALUE_OPTIONS = {
    "sudo": ("-u", "-g", "-C", "-D", "-h", "-p", "-r", "-t", "-U", "-T"),
    "caffeinate": ("-w", "-t"), "arch": ("-arch",), "ionice": ("-c", "-n", "-p", "-P", "-u"),
    "chrt": (), "taskset": ("-c", "--cpu-list"), "stdbuf": (), "doas": ("-u", "-C"),
    "sshpass": ("-p", "-f", "-d", "-P"),
    "run": ("-n", "--name", "-p", "--prefix", "--python", "--with", "--project", "--directory", "--env-file",
            "-e", "--environment", "--group", "--extra", "--from", "--cwd"),
}
SHELL_KEYWORDS = {"do", "then", "else", "elif", "if", "while", "until", "!", "{", "}", "done", "fi"}
SEPARATORS = {";", ";;", "&&", "||", "|", "|&", "&", "\n", "(", ")"}
REDIRECTS = {"<", ">", ">>", "&>", ">&", "<&", "<<", "<<<", "<>", ">|"}
OPERATORS = sorted(SEPARATORS | REDIRECTS, key=len, reverse=True)
PUNCT = set(";&|()<>\n")
ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\+?=")      # 1.1.10: NAME+=value too
# A CLI name as a command, not as data: ids['meegle'], .get("meegle"), {"meegle": ...} and
# "meegle" in ids are dictionary keys, meegle.json is a file name.
_NOT_KEY_BEFORE = r"(?<![\w)\]]\[['\"])(?<!get\(['\"])(?<!default\(['\"])"
_NOT_KEY_AFTER = r"(?![\w.-])(?!['\"]\s*:)(?!['\"]\s+(?:not\s+)?in\b)"
MENTION_RE = re.compile(r"(?<![\w.-])%s(?:lark-cli|meegle)%s|@larksuite/cli|@lark-project/meegle" % (_NOT_KEY_BEFORE, _NOT_KEY_AFTER))
SUB_MARK = re.compile(r"\$__SUB(\d+)")                # stands for the n-th $(...) or `...` of a command
HEREDOC_OP_RE = re.compile(r"<<(-?)[ \t]*(\\?)(['\"]?)([A-Za-z_][\w.-]*)\3")
HEREDOC_MARK_RE = re.compile(r"__AOHD(\d+)__")
_heredoc_ids = itertools.count(1)
MAX_DEPTH = 4
MAX_SCAN_BYTES = 2 * 1024 * 1024


class Invocation:
    def __init__(self, cli, args, cwd, prefix, stdin=None):
        self.cli = cli          # "lark" or "meegle"
        self.args = args        # arguments after the CLI name
        self.cwd = cwd          # best-effort working directory
        self.prefix = prefix    # tokens up to and including the CLI name
        self.stdin = stdin      # text on its standard input when visible: its here-document, here-string or pipe
        self.hidden = set()     # 1.1.10: arguments that still hold a value the command could steer and the text does not show


class Parsed:
    def __init__(self):
        self.invocations = []
        self.mentions = False
        self.opaque = []        # reasons we could not see into something
        self.unseen = []        # 1.1.10: what stays hidden once the variables are put in; refused beside a lark-cli or meegle
        self.trusted = []       # plugin scripts that call Feishu themselves and log their writes
        self.error = None
        self.simple = True      # one plain command: safe to rebuild with shlex.join
        self.plain = True       # nothing runs but lark-cli, meegle and the project's own ledger.py, with cd, pushd
        #                         and popd between them: no other command, no $(...) or sh -c, no wrapper that changes
        #                         who runs it, no redirect that writes a file. guard.py answers allow for nothing else.
        self.bodies = {}        # here-document bodies by marker number: (body, quoted)

    @property
    def heredocs(self):
        return [b for b, _ in self.bodies.values()]


def split_heredocs(command):
    """Find here-document operators outside quotes and comments, and take out their bodies.

    Returns (text, bodies). In text each operator's delimiter is replaced by a marker
    word __AOHD<n>__, so later steps (comment stripping, joining lines, replacing
    $(...), nested parsing) still know which body belongs to which operator; bodies
    maps n to (body, quoted). quoted is True when the delimiter was quoted or escaped
    (<<'EOF', <<"EOF", <<\\EOF): the shell then does not expand $(...) in the body.
    Operators inside $(...) and backticks count, also within double quotes; a body
    starts after the next newline that is not inside quotes.
    """
    out, bodies, pending, stack = [], {}, [], []
    i, n = 0, len(command)
    while i < n:
        c = command[i]
        top = stack[-1] if stack else None
        if top == "'":
            out.append(c)
            if c == "'":
                stack.pop()
            i += 1
            continue
        if top == '"':
            if c == "\\" and i + 1 < n:
                out.append(command[i:i + 2])
                i += 2
                continue
            if c == '"':
                stack.pop()
            elif command.startswith("$(", i):
                stack.append(["$(", 0, command.startswith("$((", i)])
                out.append("$(")
                i += 2
                continue
            elif c == "`":
                stack.append(["`"])
            out.append(c)
            i += 1
            continue
        # unquoted: top level, inside $(...) or inside backticks
        if c == "\\" and i + 1 < n:
            out.append(command[i:i + 2])
            i += 2
            continue
        if c in "'\"":
            stack.append(c)
        elif c == "`":
            if top and top[0] == "`":
                stack.pop()
            else:
                stack.append(["`"])
        elif command.startswith("$(", i):
            stack.append(["$(", 0, command.startswith("$((", i)])
            out.append("$(")
            i += 2
            continue
        elif command.startswith("((", i) and (i == 0 or command[i - 1] in " \t\n;&|("):
            stack.append(["$(", 1, True])              # (( x << n )): arithmetic, closed by ))
            out.append("((")
            i += 2
            continue
        elif c == "(" and top and top[0] == "$(":
            top[1] += 1
        elif c == ")" and top and top[0] == "$(":
            if top[1]:
                top[1] -= 1
            else:
                stack.pop()
        elif c == "#" and (i == 0 or command[i - 1] in " \t\n;&|()<>"):
            j = command.find("\n", i)
            j = n if j < 0 else j
            out.append(command[i:j])
            i = j
            continue
        elif command.startswith("<<<", i):
            out.append("<<<")
            i += 3
            continue
        elif command.startswith("<<", i) and not (top and top[0] == "$(" and top[2]):
            m = HEREDOC_OP_RE.match(command, i)
            if m and not HEREDOC_MARK_RE.fullmatch(m.group(4)):
                k = next(_heredoc_ids)
                pending.append((k, m.group(4), m.group(1) == "-", bool(m.group(2) or m.group(3))))
                out.append("<<__AOHD%d__" % k)
                i = m.end()
                continue
        elif c == "\n" and pending:
            out.append(c)
            i = _read_bodies(command, i + 1, pending, bodies)
            continue
        out.append(c)
        i += 1
    for k, _, _, quoted in pending:            # no newline after the operator: an empty body
        bodies[k] = ("", quoted)
    return "".join(out), bodies


def _read_bodies(command, pos, pending, bodies):
    """pos is just after the newline that ends the operators' line; returns where the command goes on."""
    n = len(command)
    for k, delim, dash, quoted in pending:
        lines = []
        while pos < n:
            end = command.find("\n", pos)
            line = command[pos:] if end < 0 else command[pos:end]
            pos = n if end < 0 else end + 1
            if (line.lstrip("\t") if dash else line).rstrip("\r") == delim:
                break
            lines.append(line)
        bodies[k] = ("\n".join(lines), quoted)
    pending.clear()
    return pos


def heredoc_of(tokens, i, bodies):
    """The body for the << at tokens[i], or None."""
    if i + 1 < len(tokens):
        m = HEREDOC_MARK_RE.fullmatch(tokens[i + 1])
        if m and int(m.group(1)) in bodies:
            return bodies[int(m.group(1))][0]
    return None


def strip_heredocs(command):
    """Remove here-document bodies (kept separately) so they are not parsed."""
    text, bodies = split_heredocs(command)
    return text, [b for b, _ in bodies.values()]


def strip_comments(text):
    """Drop shell comments: an unquoted # at the start of a word, up to (not including) the newline.

    shlex's own comment handling would also eat the newline, joining the next
    command to this one, and would start a comment in the middle of a word (issue#12).
    """
    out, i, n, q = [], 0, len(text), None
    while i < n:
        c = text[i]
        if q:
            out.append(c)
            if c == q:
                q = None
            elif c == "\\" and q == '"' and i + 1 < n:
                out.append(text[i + 1])
                i += 1
        elif c in "'\"":
            q = c
            out.append(c)
        elif c == "\\" and i + 1 < n:
            out.append(c + text[i + 1])
            i += 1
        elif c == "#" and (i == 0 or text[i - 1] in " \t\n;&|()<>"):
            j = text.find("\n", i)
            i = n if j < 0 else j
            continue
        else:
            out.append(c)
        i += 1
    return "".join(out)


# Escaped or quoted punctuation (find ... \; or ';', find \( ... \)) is a word, not an operator.
_SENTINEL = {ch: chr(0xE001 + k) for k, ch in enumerate(";&|()<>")}
_UNSENTINEL = {v: k for k, v in _SENTINEL.items()}


def _protect_punct(text):
    out, i, n, q = [], 0, len(text), None
    while i < n:
        c = text[i]
        if q:
            out.append(c)
            if c == q:
                q = None
            elif c == "\\" and q == '"' and i + 1 < n:
                out.append(text[i + 1])
                i += 1
            i += 1
            continue
        if c == "\\" and i + 1 < n and text[i + 1] in _SENTINEL:
            out.append(_SENTINEL[text[i + 1]])
            i += 2
            continue
        if c in "'\"":
            j = text.find(c, i + 1)
            inner = text[i + 1:j] if j > 0 else ""
            before_ok = i == 0 or text[i - 1] in " \t\n"
            after_ok = j > 0 and (j + 1 == n or text[j + 1] in " \t\n")
            if inner and all(ch in _SENTINEL for ch in inner) and before_ok and after_ok:
                out.append("".join(_SENTINEL[ch] for ch in inner))
                i = j + 1
                continue
            q = c
        out.append(c)
        i += 1
    return "".join(out)


def _split_punct(tok):
    parts, i = [], 0
    while i < len(tok):
        for op in OPERATORS:
            if tok.startswith(op, i):
                parts.append(op)
                i += len(op)
                break
        else:
            parts.append(tok[i])
            i += 1
    return parts


def tokenize(command):
    lex = shlex.shlex(_protect_punct(strip_comments(command)), posix=True, punctuation_chars=";&|()<>\n")
    lex.commenters = ""
    lex.whitespace = " \t\r"
    lex.whitespace_split = True
    tokens = []
    for tok in lex:
        if tok and all(c in PUNCT for c in tok):
            tokens.extend(_split_punct(tok))
        elif tok and all(c in _UNSENTINEL for c in tok):
            tokens.append("".join("\\" + _UNSENTINEL[c] for c in tok))      # a literal \; \( ...
        else:
            tokens.append("".join(_UNSENTINEL.get(c, c) for c in tok))
    return tokens


def split_substitutions(text, heredoc=False, unclosed=None):
    """(text with each $(...) and `...` the shell would run replaced by $__SUB<n>, their inner texts).
    Inside single quotes and after a backslash they are plain text; a here-document body has no quotes.
    unclosed, when a list is passed, gets the inner text of each one the command never closes."""
    out, subs, i, n, q = [], [], 0, len(text), None
    while i < n:
        c = text[i]
        if q == "'":
            out.append(c)
            q = None if c == "'" else q
            i += 1
            continue
        if c == "\\" and i + 1 < n:
            out.append(text[i:i + 2])
            i += 2
            continue
        if not heredoc and c == "'" and q is None:
            q = "'"
        elif not heredoc and c == '"':
            q = None if q == '"' else '"'
        elif not heredoc and q is None and text.startswith("$((", i):
            depth, j = 1, i + 2                       # 1.1.10: $((...)) is a number; a $(...) inside it still runs
            while j < n and depth:
                depth += {"(": 1, ")": -1}.get(text[j], 0)
                j += 1
            expr = text[i + 3:j - 2]
            subs.extend(split_substitutions(expr)[1])
            out.append(arithmetic(expr))
            i = j
            continue
        elif not heredoc and q is None and c in "<>" and text.startswith("(", i + 1) and not text.startswith("<<", i - 1):
            depth, j = 1, i + 2                       # 1.1.10: <(...) and >(...) run a command, like $(...)
            while j < n and depth:
                depth += {"(": 1, ")": -1}.get(text[j], 0)
                j += 1
            subs.append(text[i + 2:j - 1] if depth == 0 else text[i + 2:])
            if depth and unclosed is not None:
                unclosed.append(subs[-1])
            out.append("$__SUB%d" % len(subs))
            i = j
            continue
        elif text.startswith("$(", i) and not text.startswith("$((", i):
            depth, j = 1, i + 2
            while j < n and depth:
                depth += {"(": 1, ")": -1}.get(text[j], 0)
                j += 1
            subs.append(text[i + 2:j - 1] if depth == 0 else text[i + 2:])
            if depth and unclosed is not None:
                unclosed.append(subs[-1])
            out.append("$__SUB%d" % len(subs))
            i = j
            continue
        elif c == "`":
            j = text.find("`", i + 1)
            subs.append(text[i + 1:] if j < 0 else text[i + 1:j])
            if j < 0 and unclosed is not None:
                unclosed.append(subs[-1])
            out.append("$__SUB%d" % len(subs))
            i = n if j < 0 else j + 1
            continue
        out.append(c)
        i += 1
    return "".join(out), subs


def arithmetic(expr):
    """The value of $((expr)) when it is integers and + - * / % ( ) alone; otherwise a word the parser counts as not
    seen (1.1.10: a value spliced into a token, wikAB$((4+5))CD, is not taken for 0)."""
    if re.fullmatch(r"[\d\s+\-*/%()]+", expr or "") and len(expr) < 200:
        try:
            node = ast.parse(expr.strip(), mode="eval")
            if all(isinstance(n, (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant, ast.operator, ast.unaryop)) for n in ast.walk(node)):
                value = eval(compile(node, "<arith>", "eval"), {"__builtins__": {}})     # integers and operators only
                if isinstance(value, (int, float)) and abs(value) < 10 ** 18:
                    return str(int(value))
        except (SyntaxError, ValueError, ZeroDivisionError, OverflowError, TypeError):
            pass
    return "$(arith)"


def restore_substitutions(word, subs):
    """word with each $__SUB<n> written out again, as $(...)."""
    if "$__SUB" not in word:
        return word
    return SUB_MARK.sub(lambda m: "$(%s)" % subs[int(m.group(1)) - 1] if 0 < int(m.group(1)) <= len(subs) else m.group(0), word)


def _segments(tokens):
    segs, cur, piped, nxt_piped = [], [], [], False
    for t in tokens:
        if t in SEPARATORS:
            if cur:
                segs.append(cur)
                piped.append(nxt_piped)
                cur = []
            nxt_piped = t in ("|", "|&")
        else:
            cur.append(t)
    if cur:
        segs.append(cur)
        piped.append(nxt_piped)
    return segs, piped


def _drop_redirects(seg):
    out, i, had = [], 0, False
    while i < len(seg):
        t = seg[i]
        if t in REDIRECTS:
            had = True
            if out and out[-1].isdigit():
                out.pop()
            i += 2
            continue
        out.append(t)
        i += 1
    return out, had


def writes_file(seg):
    """Does a redirect in one command's tokens write a file? 2>&1, >&2 and whatever goes to /dev/null do not."""
    for i, t in enumerate(seg):
        if t in (">", ">>", "&>", ">|", "<>", ">&"):
            target = seg[i + 1] if i + 1 < len(seg) else ""
            if target != "/dev/null" and not (t == ">&" and re.fullmatch(r"\d+|-", target)):
                return True
    return False


def seg_stdin(seg, bodies, cwd):
    """(here-document bodies, here-strings, file after <) attached to one command's tokens."""
    docs = [b for b in (heredoc_of(seg, i, bodies) for i, t in enumerate(seg) if t == "<<") if b is not None]
    strings = [seg[i + 1] for i, t in enumerate(seg[:-1]) if t == "<<<"]
    infile = next((seg[i + 1] for i, t in enumerate(seg[:-1]) if t == "<"), None)
    return docs, strings, infile


def pipe_output(argv, stdin_text, cwd):
    """What a command writes to a pipe, when it is plain to see: cat/head/tail of files or of
    their own standard input, echo/printf text. None otherwise."""
    if not argv:
        return None
    base = os.path.basename(argv[0])
    if base in ("cat", "head", "tail"):
        files = [a for a in argv[1:] if not a.startswith("-")]
        if not files:
            return stdin_text
        texts = [read_script(f, cwd) for f in files]
        return "\n".join(t for t in texts if t) or None
    if base in ("echo", "printf"):
        text = " ".join(a for a in argv[1:] if not a.startswith("-"))
        return text.replace("\\n", "\n").replace("\\t", "\t") if base == "printf" or "-e" in argv[1:] else text
    return None


SCRIPT_MENTION_RE = re.compile(r"(?:^|[\s;&|(`'\"\[,/=])%s(?:lark-cli|meegle)%s|@larksuite/cli|@lark-project/meegle"
                               % (_NOT_KEY_BEFORE, _NOT_KEY_AFTER), re.M)


def read_script(path, cwd):
    """Text of a regular file of at most 2 MB, or None."""
    full = path if os.path.isabs(path) else os.path.join(cwd or ".", path)
    try:
        if os.path.isfile(full) and os.path.getsize(full) <= MAX_SCAN_BYTES:
            with open(full, encoding="utf-8", errors="ignore") as f:
                return f.read()
    except OSError:
        return None
    return None


def code_lines(text):
    """Source text without full-line # comments."""
    return "\n".join(l for l in (text or "").splitlines() if not l.lstrip().startswith("#"))


def without_docstrings(text):
    """Python source with its docstrings and other bare string statements blanked; other text as it is."""
    try:
        tree = ast.parse(text or "")
    except (SyntaxError, ValueError):
        return text
    lines = (text or "").split("\n")
    for node in ast.walk(tree):
        if isinstance(node, ast.Expr) and isinstance(getattr(node, "value", None), ast.Constant) and isinstance(node.value.value, str):
            for k in range(node.lineno - 1, getattr(node, "end_lineno", node.lineno)):
                lines[k] = ""
    return "\n".join(lines)


def mentions_cli(text):
    return bool(SCRIPT_MENTION_RE.search(code_lines(without_docstrings(text))))


def _scan_file(path, cwd):
    """Does the script call lark-cli or meegle? Comment lines and file names like meegle.json do not count.
    A script that imports the ledger modules does: they are what calls the two for the plugin's own scripts."""
    text = read_script(path, cwd)
    return text is not None and "\0" not in text and (mentions_cli(text) or bool(IMPORTS_LEDGER.search(code_lines(text))))


def _split_string(seg, i):
    """seg with the string of env's -S at seg[i] (-S STRING, -SSTRING, --split-string=STRING, and S in a cluster of
    short options: -vS STRING, -0S STRING, -iSSTRING) split into words in its place, as env does before it runs
    them; None when seg[i] is another word."""
    t = seg[i]
    if t == "--split-string":
        text, used = (seg[i + 1] if i + 1 < len(seg) else ""), 2
    elif t.startswith("--split-string="):
        text, used = t.split("=", 1)[1], 1
    elif t.startswith("-") and not t.startswith("--"):
        for j, ch in enumerate(t[1:], 1):
            if ch in "uCP":                              # the rest of the word, or the next one, is this option's value
                return None
            if ch == "S":
                text, used = (t[j + 1:], 1) if t[j + 1:] else ((seg[i + 1] if i + 1 < len(seg) else ""), 2)
                break
        else:
            return None
    else:
        return None
    try:
        words = shlex.split(text)
    except ValueError:
        words = text.split()
    return seg[:i] + words + seg[i + used:]


def _unwrap(seg, names=None):
    """(the command a segment runs, the words in front of it): assignments, shell keywords, a function's
    `function NAME`, and wrappers with their own options (command -p, env -S 'nohup cmd', timeout 5, sudo -u x,
    uv run ...) are the words in front. names, when a list is passed, gets the name of each wrapper skipped
    (function for a function's head; not the assignments and keywords, nor a wrapper's own options and values)."""
    i = 0
    while i < len(seg):
        t = seg[i]
        base = os.path.basename(t)
        if ASSIGN_RE.match(t) or t in SHELL_KEYWORDS:
            i += 1
            continue
        if base in PASS_WRAPPERS:
            own = PASS_OPTIONS.get(base, {})
            i += 1
            while i < len(seg) and seg[i] in own:
                i += own[seg[i]]
            if i < len(seg) and seg[i] == "--":
                i += 1
        elif t == "function" and i + 1 < len(seg):       # function NAME { cmd; }: the body starts after the name
            i += 2
        elif base == "env":
            i += 1
            while i < len(seg) and (seg[i].startswith("-") or ASSIGN_RE.match(seg[i]) or seg[i].startswith(("$(", "$__SUB"))):   # 1.1.10: env $(grep -v '^#' .env | xargs) cmd
                split = _split_string(seg, i)
                if split is not None:                    # the words of the string are read as env's own from here
                    seg = split
                    continue
                i += 2 if seg[i] in ("-u", "--unset", "-C", "--chdir", "-P") else 1   # -P altpath: macOS
        elif base == "timeout":
            i += 1
            while i < len(seg) and seg[i].startswith("-"):
                i += 2 if seg[i] in ("-k", "--kill-after", "-s", "--signal") else 1
            i += 1
        elif base == "nice":
            i += 1
            if i < len(seg) and seg[i] in ("-n", "--adjustment"):
                i += 2
            elif i < len(seg) and re.match(r"^(?:-\d+|-n-?\d+|--adjustment=-?\d+)$", seg[i]):
                i += 1
        elif base in ("stdbuf", "sudo", "doas", "caffeinate", "arch", "ionice", "chrt", "taskset", "sshpass"):
            takes = VALUE_OPTIONS.get(base, ())
            i += 1
            while i < len(seg) and seg[i].startswith("-"):
                i += 2 if seg[i] in takes else 1
            if base in ("chrt", "taskset") and i < len(seg) and re.match(r"^[0-9a-fx,.-]+$", seg[i]):
                i += 1                                   # priority or CPU mask
        elif base in RUNNERS or base == "uvx":
            j = i + 1
            if base != "uvx":                            # uv --directory X run, poetry -C X run
                while j < len(seg) and seg[j].startswith("-"):
                    j += 2 if seg[j] in RUNNER_GLOBAL_VALUES else 1
                if j >= len(seg) or seg[j] != "run":
                    break
                j += 1
            takes = VALUE_OPTIONS.get("run", ())
            while j < len(seg) and seg[j].startswith("-"):
                if seg[j] == "--":
                    j += 1
                    break
                j += 2 if seg[j] in takes else 1
            i = j
        elif base == "xargs":
            i += 1
            while i < len(seg) and seg[i].startswith("-"):
                takes = seg[i] in ("-I", "-n", "-P", "-L", "-d", "-E", "-s", "-a", "-J", "-R", "-S", "--max-args", "--max-procs",
                                   "--delimiter", "--arg-file", "--max-lines", "--eof", "--max-chars", "--process-slot-var")
                i += 2 if takes else 1
        else:
            break
        if names is not None:
            names.append(base)
    return seg[i:], seg[:i]


FIND_EXEC = {"-exec", "-execdir", "-ok", "-okdir"}
FIND_END = {";", "+", "\\;"}
FIND_NAMES = {"-name", "-iname", "-path", "-ipath", "-wholename", "-iwholename"}
PYTHON_RE = re.compile(r"i?python[\d.]*$")


def python_target(args):
    """What `python [options] ...` runs, from the arguments after the interpreter:
    ("code", CODE, rest), ("module", NAME, rest), ("script", PATH, rest), or
    ("stdin", "-" or None, rest). Option clusters count: -IBc CODE, -Bm mod, -BW ignore."""
    k = 0
    while k < len(args):
        a = args[k]
        if a == "-" or not a.startswith("-"):
            break
        if a == "--":
            k += 1
            break
        if a.startswith("--"):
            k += 2 if a == "--check-hash-based-pycs" else 1
            continue
        letters, skip = a[1:], 1
        for j, ch in enumerate(letters):
            if ch in "cmWX":
                value = letters[j + 1:] or (args[k + 1] if k + 1 < len(args) else "")
                skip = 1 if letters[j + 1:] else 2
                if ch == "c":
                    return "code", value, args[k + skip:]
                if ch == "m":
                    return "module", value, args[k + skip:]
                break
        k += skip
    rest = args[k:]
    if not rest or rest[0] == "-":
        return "stdin", rest[0] if rest else None, rest[1:]
    return "script", rest[0], rest[1:]


def shell_target(args):
    """What `sh/bash/zsh [options] ...` runs: ("command", STRING, rest) for -c, ("script", PATH, rest),
    or ("stdin", None, rest). Options are read left to right up to the first other word; each
    o or O in a cluster (-o, -euo, +O) takes the next word, --rcfile and --init-file take a value."""
    k, command, stdin = 0, False, False
    while k < len(args):
        a = args[k]
        if a == "--" or a == "-":
            k += 1
            stdin = stdin or a == "-"
            break
        if a in ("--rcfile", "--init-file"):
            k += 2
            continue
        if a.startswith("--"):
            k += 1
            continue
        if a[:1] in "-+" and len(a) > 1:
            letters = a[1:]
            command = command or (a[0] == "-" and "c" in letters)
            stdin = stdin or (a[0] == "-" and "s" in letters)
            k += 1 + letters.count("o") + letters.count("O")
            continue
        break
    rest = args[k:]
    if command:
        return "command", rest[0] if rest else "", rest[1:]
    if stdin or not rest:
        return "stdin", None, rest
    return "script", rest[0], rest[1:]


INLINE_FLAGS = {"node": ("-e", "--eval", "-p", "--print"), "bun": ("-e", "--eval", "-p", "--print"),
                "php": ("-r",), "perl": ("-e", "-E"), "ruby": ("-e",)}
INLINE_VALUES = {"node": ("-r", "--require", "--import", "--loader", "-C", "--conditions", "--env-file"),
                 "bun": ("-r", "--preload", "--cwd", "--env-file"), "php": ("-d", "-c", "-z"),
                 "perl": ("-I", "-M", "-m", "-x", "-C", "-F", "-i", "-l", "-0"), "ruby": ("-I", "-r", "-C", "-E", "-F", "-x")}


def inline_code(base, args):
    """The inline program of perl, ruby, node, bun, php or deno (perl -we CODE, node -pe CODE,
    node --eval=CODE, deno eval CODE), or None when the command runs a file."""
    if base == "deno":
        return args[args.index("eval") + 1] if "eval" in args and args.index("eval") + 1 < len(args) else None
    flags, values = INLINE_FLAGS.get(base, ()), INLINE_VALUES.get(base, ())
    k = 0
    while k < len(args):
        a = args[k]
        if not a.startswith("-") or a == "-":
            return None
        if a == "--":
            return None
        if a.startswith("--"):
            name, eq, val = a.partition("=")
            if name in flags:
                return val if eq else (args[k + 1] if k + 1 < len(args) else "")
            k += 2 if name in values and not eq else 1
            continue
        if a in flags:
            return args[k + 1] if k + 1 < len(args) else ""
        letters = a[1:]
        for j, ch in enumerate(letters):              # perl -we, node -pe, ruby -rtime -e
            if "-" + ch in values:
                if not letters[j + 1:]:
                    k += 1                           # the value is the next word
                break
            if "-" + ch in flags:
                if base in ("node", "bun"):                # node -pe CODE: the code is the next word
                    return args[k + 1] if k + 1 < len(args) else ""
                return letters[j + 1:] or (args[k + 1] if k + 1 < len(args) else "")
        k += 1
    return None


def find_clauses(argv):
    """The commands that find's -exec / -execdir / -ok / -okdir clauses in argv run."""
    out, k = [], 0
    while k < len(argv):
        if argv[k] in FIND_EXEC:
            end = next((j for j in range(k + 1, len(argv)) if argv[j] in FIND_END), len(argv))
            out.append(argv[k + 1:end])
            k = end
        k += 1
    return out


# The scripts that write the ledger. One file, ledger.py, until 1.1.0; since then its write commands are in
# docs.py and workitem.py, and what the three share is ledger_core.py. The hooks read the three alike.
LEDGER_SCRIPTS = ("ledger.py", "docs.py", "workitem.py")
IMPORTS_LEDGER = re.compile(r"^\s*(?:import|from)\s+(?:ledger_core|ledger|workitem)\b", re.M)


def glob_names_ledger(pattern):
    """Does a shell glob that mentions a ledger script (ledger.p?, ledger*, */workitem.py) match one?"""
    name = os.path.basename(pattern)
    try:
        return any(script[:-3] in name and fnmatch.fnmatch(script, name) for script in LEDGER_SCRIPTS)
    except re.error:                                  # [2024-11-01]: a bad range is not a pattern
        return False


def find_names_ledger(argv):
    """Does a find select files named ledger.py (-name ledger.py, -name 'ledger*', -path '*/ledger.py')?"""
    return any(a in FIND_NAMES and glob_names_ledger(argv[i + 1]) for i, a in enumerate(argv[:-1]))


# Absolute paths of the plugin's own scripts whose content matches the project manifest.
# guard.py fills this in; those scripts validate and log their Feishu writes themselves.
TRUSTED = set()


def _full(path, cwd):
    return os.path.normpath(path if os.path.isabs(path) else os.path.join(cwd or ".", path))


CD_COMMANDS = ("cd", "pushd", "popd")
CD_OPTIONS = ("-L", "-P", "-e", "-@")


def _cd(cur, target):
    """Where cd TARGET leads from cur ("" is the home directory); cur itself when the text does not show it."""
    if target == "-" or cur is None:
        return cur
    return os.path.normpath(os.path.join(cur, os.path.expanduser(target or "~")))


def change_dir(argv, cur, dirs, follow=_cd):
    """Where cd, pushd or popd (argv) leads from cur. cd's own options and -- are skipped (cd -P DIR, cd -- DIR).
    pushd DIR goes to DIR and puts cur on the stack dirs, pushd alone swaps cur with the top of the stack, popd
    goes back to it. follow(cur, operand) is how the caller follows one operand; it gets "-" for a move the text
    does not show (cd -, pushd +1, a popd with an argument or with nothing on the stack)."""
    name, args = os.path.basename(argv[0]).lstrip("\\"), list(argv[1:])
    while args and args[0] in CD_OPTIONS:
        args.pop(0)
    if args[:1] == ["--"]:
        args.pop(0)
    target = args[0] if args else ""
    if name == "cd":
        return follow(cur, target)
    if name == "popd":
        return dirs.pop() if dirs and not target else follow(cur, "-")
    if not target:
        if not dirs:
            return follow(cur, "-")
        top, dirs[-1] = dirs[-1], cur
        return top
    if re.fullmatch(r"[+-]\d+", target):
        return follow(cur, "-")
    dirs.append(cur)
    return follow(cur, target)


def _is_ledger(path, cwd):
    """One of the project's own ledger scripts, the copy that still matches the manifest."""
    return os.path.basename(path) in LEDGER_SCRIPTS and _full(path, cwd) in TRUSTED


# 1.1.10: the shell's variables, as far as one command shows them, so that a script, a command or a target named
# through a variable is read like one written out. NAME=value, NAME+=value, export, declare, local, readonly or
# typeset, `for NAME in WORDS` and a .env file the command sources give values; read, mapfile, printf -v and getopts
# give none the text shows, and so do arrays, positional parameters ($1, "$@": what a function or sh -c is handed),
# xargs's input and find's {}. A name the command does not set is taken from the hook's own environment, which the
# command's shell inherits; one in neither comes from the user's shell profile, which a session cannot set from one
# command to the next, and stays as written, read as before. The model is kept small on purpose: what it does not
# follow counts as not seen, and the rules below stay safe for that.
#
# What is read is judged as if written out: a script that calls lark-cli is refused wherever its name came from.
# What is not seen goes into Parsed.unseen, which guard.py refuses only when the command also names lark-cli or
# meegle, as it always did for curl | sh; a lark-cli call whose own words (what it does, or where a knowledge-base
# or mail write goes) are not seen is refused on its own (Invocation.hidden, guard.unseen_args).
PARAM_RE = re.compile(r"\$\{(#?)([A-Za-z_][A-Za-z0-9_]*|[0-9]+|[@*#?!$-])(\[[^]]*\])?((?::?[-=+?]|%%?|##?|//?|\^\^?|,,?)(?:[^${}]|\$\{[^{}]*\}|\$[A-Za-z_]\w*)*)?\}"
                      r"|\$([A-Za-z_][A-Za-z0-9_]*|[0-9@*#?!$-])")
SUB_RE = re.compile(r"\$\(([^()]*)\)")
ASSIGN_WORD = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)(\+?)=(.*)$", re.S)
ARRAY_MARK, ITEM_MARK = "\x1e", "\x1f"                # NAME=(a b) is read as one word: NAME=\x1ea\x1fb
DECLARE_WORDS = {"export", "declare", "typeset", "local", "readonly"}
FORGET_WORDS = {"read", "mapfile", "readarray"}
COPY_WORDS = {"cp", "mv", "ln", "install"}
WRITE_REDIRECTS = (">", ">>", "&>", ">|", "<>")
# What makes a file's text out of nothing the command shows: a download, a decoder, an archive.
OPAQUE_WRITERS = {"curl", "wget", "nc", "ssh", "scp", "rsync", "dd", "base64", "openssl", "xxd", "uudecode", "gunzip",
                  "zcat", "gzip", "bzip2", "bunzip2", "xz", "unxz", "zstd", "unzip", "tar"}
TEXT_FILTERS = {"cut", "head", "tail", "tr", "sed", "awk", "grep", "sort", "uniq", "wc", "rev", "xargs"}
MAX_VALUES = 64                                   # the most values a word, a loop or a command is read with
GLOB_CHARS = re.compile(r"[*?\[]")
UNSEEN = "看不到它会跑什么"                         # no 飞书 in it: refused only beside a lark-cli or meegle

# $(...) whose output the environment decides, not anything the command writes: read like a name from the shell
# profile (left as written). Each with the subcommands that only report (conda run, uv run would run a script).
ASKS_THE_ENVIRONMENT = {"mktemp": None, "date": None, "hostname": None, "whoami": None, "id": None, "uname": None,
                        "nproc": None, "getconf": None, "tty": None, "logname": None, "sw_vers": None, "arch": None,
                        "conda": ("info", "shell.bash", "shell.zsh", "shell.posix"), "mamba": ("info", "shell"),
                        "micromamba": ("info", "shell"), "pyenv": ("init", "root", "prefix", "which", "version-name", "virtualenv-init"),
                        "rbenv": ("init", "root", "prefix"), "nodenv": ("init", "root", "prefix"),
                        "brew": ("shellenv", "--prefix", "--cellar", "--repository"), "poetry": ("env",),
                        "pipenv": ("--venv", "--py", "--where"), "direnv": ("export", "hook"), "xcrun": ("--find", "--show-sdk-path"),
                        "xcode-select": ("-p", "--print-path"), "go": ("env",), "npm": ("root", "prefix", "bin"),
                        "uv": ("python", "cache", "tool"), "git": ("rev-parse", "branch", "config", "describe", "log"),
                        "ssh-agent": None, "fnm": ("env",), "mise": ("activate", "env"), "zoxide": ("init",), "starship": ("init",),
                        "pixi": ("shell-hook",), "opam": ("env",), "minikube": ("docker-env",), "keychain": None,
                        "path_helper": None, "python3-config": None, "pkg-config": None, "kubectl": ("completion",)}
GIT_GLOBAL = {"-C": 1, "-c": 1, "--git-dir": 1, "--work-tree": 1, "--no-pager": 0, "--bare": 0}
LENIENT = object()
_KEPT = itertools.count(1)                        # placeholders of a LENIENT $(...), unique across nested expansions
MAX_TEXT = 4096                                   # the longest value a variable is followed with
MAX_WORK = 2000000                                # the most characters ${X%...} and its like may go through in one command


class ShellState:
    """What one command has set so far; what it runs inside ($(...), sh -c, eval, a function) shares it."""
    def __init__(self):
        self.known = {}         # variable name -> its possible values, or None when the text does not show them
        self.arrays = set()     # names set as arrays (NAME=(...)): not followed, not seen
        self.written = {}       # absolute path -> the text this command writes there, or None when that is not shown
        self.made = set()       # directories the command makes (mkdir): a copy into one lands under it
        self.copied = {}        # a directory cp -R or mv makes -> the one it copies: its files are read there
        self.unquoted = set()   # names the text puts in outside quotes: their values are split into words
        self.unquoted_subs = set()  # $(...) written outside quotes: what it prints is split into words
        self.work = 0           # characters gone through by ${X%...} and the like: a budget, not to stall the hook
        self.env_unknown = False    # a sourced file or eval the text does not show may have set any name
        self.too_many = set()   # words read as written because their values were more than MAX_VALUES


def git_root(cwd):
    d = cwd
    while d and not os.path.exists(os.path.join(d, ".git")):
        d = None if os.path.dirname(d) == d else os.path.dirname(d)
    return d


def braces(word):
    """{a,b} and {1..3} written out, at most MAX_VALUES words."""
    m = re.search(r"\{([^{}]*)\}", word)
    if not m or not ("," in m.group(1) or re.fullmatch(r"-?\d+\.\.-?\d+", m.group(1))) or word.count("{") > 16:
        return [word]
    body = m.group(1)
    if "," in body:
        parts = body.split(",")[:MAX_VALUES + 1]
    else:
        a, b = (int(x) for x in body.split(".."))
        parts = [str(k) for k in itertools.islice(range(a, b + 1) if a <= b else range(a, b - 1, -1), MAX_VALUES + 1)]
    out = []
    for p in parts:
        out += braces(word[:m.start()] + p + word[m.end():])
        if len(out) > MAX_VALUES:
            break
    return out


def files_for(word, cwd):
    """The files a word names: its braces written out and its pattern matched; the word itself when nothing matches."""
    out = []
    for w in braces(word):
        try:
            hits = sorted(glob.glob(w if os.path.isabs(w) else os.path.join(cwd or ".", w))) if GLOB_CHARS.search(w) else []
        except (ValueError, OSError):                 # a NUL in it: the shell would not run it either
            hits = []
        out += hits or [w]
    return out


def _stage(words, state, cwd):
    """One command of a $(...) pipeline: a list of what it prints, LENIENT, or None."""
    while words and os.path.basename(words[0]) == "git" and len(words) > 1 and words[1].split("=")[0] in GIT_GLOBAL:
        k = 1 if "=" in words[1] else 1 + GIT_GLOBAL[words[1]]
        words = [words[0]] + words[1 + k:]
    if not words:
        return None
    cmd = os.path.basename(words[0])
    if cmd == "which" and len(words) == 2 or cmd in ("command", "type") and len(words) == 3 and words[1] in ("-v", "-p", "-P"):
        return [words[-1]] if re.fullmatch(r"[\w.+/-]+", words[-1]) else None
    args = []
    for w in words[1:]:
        got = expand(w, state, cwd)
        if not got or any("$" in g for g in got):
            return None
        args.append(got)
    combos = [[]]
    for a in args:
        combos = [c + [x] for c in combos for x in a]
        if len(combos) > MAX_VALUES:
            return None
    if cmd == "pwd" and not args:
        return [cwd] if cwd else None
    if cmd == "git" and words[1:3] == ["rev-parse", "--show-toplevel"]:
        return None if cwd is None else [git_root(cwd) or ""]              # outside a repository it prints nothing
    if cmd == "dirname" and args:
        return [os.path.dirname(c[-1].rstrip("/") or "/") for c in combos]
    if cmd == "basename" and args:
        out = []
        for c in combos:
            suffix = c[c.index("-s") + 1] if "-s" in c[:-1] else (c[1] if len(c) == 2 and not c[0].startswith("-") else "")
            name = os.path.basename((c[0] if len(c) == 2 and not c[0].startswith("-") else c[-1]).rstrip("/"))
            out.append(name[:-len(suffix)] if suffix and name.endswith(suffix) and name != suffix else name)
        return out
    if cmd == "realpath" and len(args) == 1 or cmd == "readlink" and len(args) == 2 and words[1] == "-f":
        return [os.path.realpath(_full(c[-1], cwd)) for c in combos] if cwd or all(os.path.isabs(c[-1]) for c in combos) else None
    subs = ASKS_THE_ENVIRONMENT.get(cmd, ())
    if subs is None or (subs and len(words) > 1 and any(words[1].startswith(x) for x in subs)):
        return LENIENT
    return None


def place_of(inner, state, cwd):
    """What $(inner) prints when it only names a place or a program: a list (pwd, git rev-parse --show-toplevel,
    dirname, basename, realpath, readlink -f; which or command -v NAME prints NAME, the first of A || B), LENIENT
    when the environment alone decides it (ASKS_THE_ENVIRONMENT, and one piped through text filters such as cut),
    None for anything else."""
    try:
        words = tokenize(inner)
    except ValueError:
        return None
    alternatives, cur = [], []
    for w in words + ["||"]:
        if w == "||":
            alternatives.append(cur)
            cur = []
        else:
            cur.append(w)
    found = []
    for alt in alternatives:
        stages, part = [], []
        for w in alt + ["|"]:
            if w in ("|", "|&"):
                stages.append(part)
                part = []
            elif w in SEPARATORS or w in REDIRECTS:
                return None
            else:
                part.append(w)
        first = _stage(stages[0], state, cwd)
        if first is None:
            return None
        if len(stages) > 1:
            if any(not s or os.path.basename(s[0]) not in TEXT_FILTERS or "-i" in s for s in stages[1:]):
                return None
            first = LENIENT
        found.append(first)
    if all(f is LENIENT for f in found):
        return LENIENT
    named = [f for f in found if f is not LENIENT]
    return named[0] if named else None


def _trim(value, op, pattern):
    """${X%pat}, ${X%%pat}, ${X#pat}, ${X##pat} on one value."""
    cuts = range(len(value) + 1)
    if op in ("%", "%%"):
        for k in (cuts if op == "%%" else reversed(cuts)):
            if fnmatch.fnmatchcase(value[k:], pattern):
                return value[:k]
    else:
        for k in (reversed(cuts) if op == "##" else cuts):
            if fnmatch.fnmatchcase(value[:k], pattern):
                return value[k:]
    return value


def _replace(value, op, word):
    """${X/pat/rep} and ${X//pat/rep} on one value, the pattern read as a shell pattern."""
    pat, _, rep = word.partition("/")
    rx = fnmatch.translate(pat)[4:-3] if pat else ""
    if not rx:
        return value
    return re.sub(rx, lambda _m: rep, value, count=0 if op == "//" else 1)


def _param(m, state, cwd):
    """(the values one parameter takes, whether they are values put in). The values are a list, the text itself
    (a parameter the command cannot steer: $?, a positional one outside a function, a name from the shell
    profile), or None when it holds a value the text does not show."""
    count, name, index, op = m.group(1), m.group(2) or m.group(5), m.group(3), m.group(4)
    literal = ([m.group(0)], False)
    if name == "$":
        return ["{pid}"], False
    if name.isdigit() or name in "@*":
        return None, True                             # what a function, sh -c or the caller hands in: not followed
    if not re.match(r"[A-Za-z_]", name) or count:
        return literal
    if index or name in state.arrays:
        return None, True                             # arrays are not followed
    if name in state.known:
        got = state.known[name]
        if got is None:
            return None, True
    elif name == "PWD" and cwd:
        got = [cwd]
    elif name in os.environ:
        got = [os.environ[name]]
    else:
        got = None                                    # from the shell profile, or a sourced file the text does not show
        if state.env_unknown:
            return None, True
    if not op:
        return (got, True) if got is not None else literal
    kind = re.match(r":?[-=+?]|%%?|##?|//?|\^\^?|,,?", op).group(0)
    word = op[len(kind):]
    if kind in (":-", "-", ":=", "="):
        if got is None or (kind in (":-", ":=") and got == [""]):
            got = expand(word, state, cwd)
            if kind in (":=", "=") and got is not None:
                state.known[name] = got
        return got, True
    if kind in (":+", "+"):
        alt = expand(word, state, cwd)
        if alt is None:
            return None, True
        if got is None:
            return [""] + alt, True                   # set in the profile or not: both
        return (alt if any(v for v in got) or kind == "+" else [""]), True
    if got is None:
        return literal
    state.work += sum(len(v) for v in got) * (len(word) + 1)
    if state.work > MAX_WORK and kind in ("%", "%%", "#", "##", "/", "//"):
        return None, True                             # too much to work out in a hook
    if kind in ("%", "%%", "#", "##"):
        return [_trim(v, kind, word) for v in got], True
    if kind in ("/", "//"):
        return [_replace(v, kind, word) for v in got], True
    if kind in ("^", "^^", ",", ",,"):
        up = kind[0] == "^"
        return [(v.upper() if up else v.lower()) if len(kind) == 2 else ((v[:1].upper() if up else v[:1].lower()) + v[1:]) for v in got], True
    return got, True                                  # ${X?message}: X itself


def _expand(word, state, cwd):
    """(the values word takes once the shell has put the variables in, whether the shell splits them into words).
    The values are a list (several when a for loop gives a variable several values), or None when part of it
    cannot be seen; a value is split when a variable put in outside quotes holds blanks."""
    if word.startswith("~"):
        head, sep, rest = word.partition("/")
        try:
            word = os.path.expanduser(head) + sep + rest
        except ValueError:                            # a NUL in it: the shell would not run it either
            return None, False
    if "$" not in word:
        return [word], False
    kept = {}                                         # a LENIENT $(...), back as written at the end
    words = [word]
    for _ in range(MAX_DEPTH * 4):                    # innermost first: $(dirname $(pwd))
        m = next((SUB_RE.search(w) for w in words if SUB_RE.search(w)), None)
        if not m:
            break
        place = place_of(m.group(1), state, cwd)
        if place is None:
            return None, False
        nxt = []
        for w in words:
            mm = SUB_RE.search(w)
            if not mm or mm.group(0) != m.group(0):
                nxt.append(w)
                continue
            if place is LENIENT:
                key = next(_KEPT)
                kept[key] = m.group(0)
                nxt.append(w[:mm.start()] + "\x02%d\x02" % key + w[mm.end():])
            else:
                nxt += [w[:mm.start()] + p.replace("$", "\0") + w[mm.end():] for p in place]
        words = nxt
        if len(words) > MAX_VALUES:
            return None, False
    out, split = [], False
    for w in words:
        if "$" in PARAM_RE.sub("", w):
            return None, False
        values, pos = [""], 0
        for m in PARAM_RE.finditer(w):
            got, put_in = _param(m, state, cwd)
            if got is None:
                return None, False
            name = m.group(2) or m.group(5)
            split = split or (put_in and name in state.unquoted and any(any(c.isspace() for c in g) for g in got))
            values = [v + w[pos:m.start()] + g.replace("$", "\0") for v in values for g in got]
            if len(values) > MAX_VALUES:
                return None, False
            pos = m.end()
        out += [v + w[pos:] for v in values]
        if len(out) > MAX_VALUES:
            return None, False
    restore = re.compile("\x02(\\d+)\x02")
    out = [restore.sub(lambda mm: kept.get(int(mm.group(1)), mm.group(0)), v).replace("\0", "$") for v in out]
    if any(len(v) > MAX_TEXT for v in out):
        return None, False
    return out, split


def expand(word, state, cwd):
    """The values word takes once the shell has put the variables in, or None when part of it cannot be seen."""
    return _expand(word, state, cwd)[0]


def unseen(word, state, cwd):
    """Is something the command could steer still hidden in word? A name from the shell profile is not."""
    return "$" in word and expand(word, state, cwd) is None


def for_values(words, state, cwd):
    """The values `for NAME in WORDS` gives NAME: each word with its variables put in (split where the shell
    splits), its braces written out and its pattern matched; None when one cannot be seen or there are more than
    MAX_VALUES."""
    out = []
    for w in words:
        got, split = _expand(w, state, cwd)
        if got is None:
            return None
        for g in got:
            for v in (g.split() if split else [g]):
                out += files_for(v, cwd)
        if len(out) > MAX_VALUES:
            return None
    return out


def remember(words, state, cwd):
    """NAME=value and NAME+=value words, in order (NAME=(...) marks an array). A name set more than once keeps the
    values of each (if ...; then S=a; else S=b; fi: the text does not show which ran), at most MAX_VALUES."""
    for w in words:
        m = ASSIGN_WORD.match(w)
        if not m:
            continue
        name, plus, value = m.groups()
        if value.startswith(ARRAY_MARK):
            state.arrays.add(name)                    # NAME=(...): an array, not followed
            continue
        got = expand(value, state, cwd)
        if plus:
            old = state.known.get(name) if name in state.known else expand("$" + name, state, cwd)
            got = None if got is None or old is None else [o + g for o in old for g in got]
        elif got is not None and name in state.known and state.known[name] is not None:
            got = list(dict.fromkeys(state.known[name] + got))
        elif name in state.known and state.known[name] is None:
            got = None
        state.known[name] = None if got is None or len(got) > MAX_VALUES else got


def variants(argv, state, cwd):
    """The commands argv stands for once its variables are put in, at most MAX_VALUES of them; a value the shell
    splits is split. A word that cannot be seen, or would make more, is kept as it is written."""
    out = [[]]
    for w in argv:
        got, split = _expand(w, state, cwd)
        if got and len(out) * len(got) > MAX_VALUES:
            state.too_many.add(w)
            got = None
        if not got:
            out = [o + [w] for o in out]
            continue
        out = [o + (g.split() if split else [g]) for o in out for g in got]
    return out


QUOTED_DOLLAR = "\x03"


def quote_dollars(text):
    """text with every $ inside single quotes made a mark the parser does not put a value in."""
    out, q, i, n = [], None, 0, len(text)
    while i < n:
        c = text[i]
        if q == "'":
            out.append(QUOTED_DOLLAR if c == "$" else c)
            q = None if c == "'" else q
        elif c == "\\" and i + 1 < n:
            out.append(text[i:i + 2])
            i += 1
        elif c == "'" and q is None:
            q = "'"
            out.append(c)
        elif c == '"':
            q = None if q == '"' else ('"' if q is None else q)
            out.append(c)
        else:
            out.append(c)
        i += 1
    return "".join(out)


def unquoted_names(text):
    """The names text puts in outside quotes ($X, ${X...}): their values are split into words by the shell."""
    out, q, i, n = set(), None, 0, len(text)
    while i < n:
        c = text[i]
        if q == "'":
            q = None if c == "'" else q
        elif c == "\\":
            i += 1
        elif c in "'\"" and q is None:
            q = c
        elif c == '"' and q == '"':
            q = None
        elif c == "$" and q is None:
            m = re.match(r"\$(?:\{#?([A-Za-z_]\w*)|([A-Za-z_]\w*))", text[i:])
            if m:
                out.add(m.group(1) or m.group(2))
        i += 1
    return out


def join_arrays(tokens):
    """NAME=( a b ) and NAME+=( ... ) as one word each, so that the parser keeps the items as the array's."""
    out, k = [], 0
    while k < len(tokens):
        t = tokens[k]
        m = ASSIGN_WORD.match(t)
        if m and not m.group(3) and tokens[k + 1:k + 2] == ["("]:
            j, items = k + 2, []
            while j < len(tokens) and tokens[j] != ")":
                if tokens[j] != "\n":
                    items.append(tokens[j])
                j += 1
            out.append(t + ARRAY_MARK + ITEM_MARK.join(items))
            k = j + 1
            continue
        out.append(t)
        k += 1
    return out


def segments_marked(tokens):
    """_segments, and for each segment the ( and ) in front of it, and those after the last: a subshell's cd and
    variables stay inside it."""
    segs, piped, marks, cur, nxt_piped, pending = [], [], [], [], False, []
    for t in tokens:
        if t in SEPARATORS:
            if cur:
                segs.append(cur)
                piped.append(nxt_piped)
                marks.append(pending)
                cur, pending = [], []
            if t in ("(", ")"):
                pending.append(t)
            nxt_piped = t in ("|", "|&")
        else:
            cur.append(t)
    if cur:
        segs.append(cur)
        piped.append(nxt_piped)
        marks.append(pending)
        pending = []
    return segs, piped, marks, pending


def downloads(argv):
    """The files curl or wget writes: -o F, --output=F, -fsSLo F, wget -O F and -qO F, and with curl -O or a wget
    without -O the URL's last part."""
    base, args, out, remote = os.path.basename(argv[0]), argv[1:], [], False
    letter = "o" if base == "curl" else "O"
    for i, a in enumerate(args):
        nxt = args[i + 1] if i + 1 < len(args) else ""
        if a.startswith(("--output=", "--output-document=")):
            out.append(a.split("=", 1)[1])
        elif a in ("--output", "--output-document"):
            out.append(nxt)
        elif a in ("-O", "--remote-name", "--remote-name-all") and base == "curl":
            remote = True
        elif a.startswith("-") and not a.startswith("--") and letter in a[1:]:
            rest = a[a.index(letter, 1) + 1:]
            out.append(rest or nxt)
            remote = remote or (base == "curl" and "O" in a[1:a.index(letter, 1)])
        elif a.startswith("-") and not a.startswith("--") and base == "curl" and "O" in a[1:]:
            remote = True
    if remote or (base == "wget" and not out):
        out += [u.split("?")[0].rstrip("/").rsplit("/", 1)[-1] or "index.html" for u in args if re.match(r"(?:https?|ftp)://", u)]
    return [o for o in out if o]


def env_lines(text):
    """NAME=value and export NAME=value lines of a file a command sources, as words for remember()."""
    out = []
    for line in (text or "").splitlines():
        m = re.match(r"\s*(?:export\s+)?([A-Za-z_]\w*)=(.*)$", line)
        if m:
            try:
                value = shlex.split(m.group(2), comments=True)
            except ValueError:
                value = None
            out.append("%s=%s" % (m.group(1), value[0] if value else "") if value is not None else "%s=$(?)" % m.group(1))
    return out


def calls_cli(text):
    """Does a script's text call lark-cli or meegle, itself or through the ledger modules?"""
    return text is not None and "\0" not in text and (mentions_cli(text) or bool(IMPORTS_LEDGER.search(code_lines(text))))


def _option_free(args):
    return [a for a in args if not a.startswith("-")]


def parse(command, cwd=None, _depth=0, _result=None, _state=None, _seen=True, _alts=None):
    """The lark-cli and meegle calls a shell command runs, as far as its text shows: at the top level, in
    $(...), <(...) and backticks (taken out of the text before it is split into words, so one written without
    quotes is read whole), in sh -c, eval, trap, find -exec, xargs and npm exec, with the variables it sets put in.
    What calls Feishu, or cannot be read for other reasons, is listed in opaque; what stays hidden once the
    variables are put in, in unseen (see the note above PARAM_RE)."""
    res = _result or Parsed()
    state = _state or ShellState()
    if _depth:
        res.plain = False                             # run from inside something else: not the plain command itself
    if _depth > MAX_DEPTH:
        res.opaque.append("嵌套太深")
        return res
    if MENTION_RE.search(command):
        res.mentions = True
    text, bodies = split_heredocs(command)
    if bodies:
        res.bodies.update(bodies)
        res.simple = False
        for body, quoted in bodies.values():          # $(...) in an unquoted here-document runs
            if not quoted:
                for inner in split_substitutions(body, heredoc=True)[1]:   # 1.1.6: not a \` or a \$( the shell leaves as text
                    parse(inner, cwd, _depth + 1, res, state, _seen, _alts)
    unclosed = []
    text, subs = split_substitutions(strip_comments(text).replace("\\\n", " "), unclosed=unclosed)   # a trailing \ continues the line
    if subs:
        res.simple = False
    if unclosed:
        res.opaque.append("反引号或 $( 没有闭合")
    names_ = unquoted_names(text)
    state.unquoted |= names_
    state.unquoted_subs |= {"$(%s)" % subs[int(n[5:]) - 1] for n in names_ if re.fullmatch(r"__SUB\d+", n) and int(n[5:]) <= len(subs)}
    text = quote_dollars(text)                        # '$5', '$1': text, not a parameter
    try:
        tokens = tokenize(text)
    except ValueError as e:
        res.error = "命令解析失败：%s" % e
        res.plain = False
        return res
    tokens = join_arrays(tokens)
    segs, piped, marks, tail = segments_marked(tokens)
    if len(segs) > 1 or any(t in SEPARATORS or t in REDIRECTS for t in tokens):
        res.simple = False
    cur, dirs = cwd, []                               # dirs: the directories pushd keeps for popd
    seen = _seen                                      # False once a cd went where the text does not show
    alts = list(_alts or [])                          # where else cur may be: cd $d in a loop over known d
    seens = []                                        # (seen, alts) at each pushd, back at its popd
    oldpwd = None                                     # where cd - goes back to
    shells = []                                       # what a ( ... ) subshell gives back when it ends
    feed = None                                       # what the previous command writes to the pipe
    done = set()                                      # the $(...) already read, each where the shell runs it

    def here():
        return cur if seen else None

    def inner(text_, prefix=()):
        """Parse text run from inside this command (sh -c, eval, trap), with the command's NAME=value words in front
        (D=x bash -c '... $D ...') set for it alone."""
        before = dict(state.known)
        remember([w for w in prefix if ASSIGN_RE.match(w)], state, here())
        try:                                          # code in single quotes: its own shell puts the values in
            parse(text_.replace(QUOTED_DOLLAR, "$"), cur, _depth + 1, res, state, seen, alts)
        finally:
            state.known = before

    def follow(c, target):
        nonlocal seen, alts
        if target == "-" or unseen(target, state, here()) or target in state.too_many:
            seen = False                              # cd -, pushd +1, popd N, or a place the text does not show
            return c
        if os.path.isabs(os.path.expanduser(target or "~")):
            seen, alts = True, []
        alts = [_cd(a, target) for a in alts]
        return _cd(c, target)

    def put_in_text(text_):
        """An unquoted here-document's text with the variables put in, None when one is not seen."""
        def one_(m):
            got, _ = _param(m, state, here())
            return got[0] if got and len(got) == 1 else "\x00UNSEEN\x00"
        done_ = PARAM_RE.sub(one_, text_)
        return None if "\x00UNSEEN\x00" in done_ or "$" in PARAM_RE.sub("", done_) else done_

    def judge(path):
        """None for a script the parser reads without a Feishu call in it, "hit" for one with a call, otherwise
        why it cannot be read."""
        if unseen(path, state, here()):
            return "的路径里有展开不了的变量或命令替换"
        if path in state.too_many:
            return "的路径取值太多，没有一一读"
        names = files_for(path, cur if seen else None) if "$" not in path else [path]
        if len(names) > MAX_VALUES:
            return "的路径取值太多，没有一一读"
        found = None
        for name in names:
            if "$" in name:
                continue                              # a name from the shell profile: not read, as before
            if not os.path.isabs(name) and not seen:
                found = found or "的路径跟着一个看不到去向的 cd"
                continue
            for where in [cur] + (alts if not os.path.isabs(name) else []):
                full = _full(name, where)
                places_ = [full]
                for dest, src in state.copied.items():   # cp -R a b && bash b/x.sh: x.sh as it is in a, and in b
                    if full.startswith(dest + os.sep) and full not in state.written:
                        places_.insert(0, src + full[len(dest):])
                for full in places_:
                    if full in state.written:
                        if state.written[full] is None:
                            found = found or "是这条命令自己写出来的，写进去的内容看不到"
                        elif calls_cli(state.written[full]):
                            return "hit"
                    elif _scan_file(full, None):      # one not there yet (made by a venv, a clone) is not read, as before
                        return "hit"
        return found

    def script(path):
        found = judge(path)
        if found == "hit":
            res.opaque.append("脚本 %s 里调用了飞书命令行" % path)
        elif found:
            res.unseen.append("脚本 %s %s，%s" % (path, found, UNSEEN))

    def trusted(path):
        return "$" not in path and (seen or os.path.isabs(path)) and _full(path, cur) in TRUSTED and _full(path, cur) not in state.written

    def invocation(cli, args, prefix, stdin_text, plain):
        """A lark-cli or meegle call, with the words the text does not make plain: hidden (a value the command could
        steer), murky (a $ left in: a name from the shell profile), multi (what may stand for several words: an array,
        "$@", an unquoted value not seen). guard.py answers no allow for a call with any of them."""
        inv = Invocation(cli, args, cur, prefix, stdin_text)
        inv.hidden = {a for a in args if unseen(a, state, here()) or a in state.too_many}
        inv.murky = {a for a in args if "$" in a} - inv.hidden
        lost = {n for n, v in state.known.items() if v is None and n in state.unquoted} | state.arrays
        inv.multi = {a for a in inv.hidden if re.search(r"\[[@*]\]|\$[@*]|\$\{[@*]\}", a) or any(t in a for t in state.unquoted_subs)
                     or any(re.search(r"\$\{?%s\b" % re.escape(n), a) for n in lost)}
        res.invocations.append(inv)
        res.plain = plain and not (inv.hidden or inv.murky)

    def note_writes(seg, argv, stdin_text, stdin_known):
        """Record the files this command writes, with their text where the command shows it."""
        def put(target, text_, append=False):
            got = expand(target, state, here())
            if not got or len(got) != 1 or got[0] == "/dev/null" or (not os.path.isabs(got[0]) and not seen):
                return
            for where in [cur] + (alts if not os.path.isabs(got[0]) else []):
                full = _full(got[0], where)
                new = text_
                if append and text_ is not None:
                    old = state.written[full] if full in state.written else read_script(full, None)
                    new = None if old is None and os.path.lexists(full) else (old or "") + text_
                state.written[full] = new

        def source_text(src):
            got = expand(src, state, here())
            full = _full(got[0], cur) if got and len(got) == 1 else None
            if full and full in state.written:
                return state.written[full]
            return read_script(src, cur)

        def is_dir(target):
            got = expand(target, state, here())
            if not got or len(got) != 1:
                return False
            full = _full(got[0], cur)
            return target.endswith(("/", "/.")) or target in (".", "..") or full in state.made or os.path.isdir(full)

        redirected = any(t in WRITE_REDIRECTS for t in seg[:-1])
        out = pipe_output(argv, stdin_text, cur) if argv and redirected else None
        if out is None and redirected and argv and os.path.basename(argv[0]) not in OPAQUE_WRITERS:
            ins = [source_text(a) for a in _option_free(argv[1:])[:8]]    # sed 's/a/b/' tpl.sh, python3 gen.py
            out = "\n".join([" ".join(argv[1:])] + [t for t in ins if t] + ([stdin_text] if stdin_known and stdin_text else []))
        for i, t in enumerate(seg[:-1]):
            if t in WRITE_REDIRECTS:
                stderr = i > 0 and seg[i - 1].isdigit() and seg[i - 1] != "1"
                put(seg[i + 1], None if stderr or t == "&>" else out, append=(t == ">>"))
        if not argv:
            return
        base = os.path.basename(argv[0])
        if base == "tee":
            for target in _option_free(argv[1:]):
                put(target, stdin_text if stdin_known else None, append="-a" in argv)
        elif base == "mkdir":
            for target in _option_free(argv[1:]):
                got = expand(target, state, here())
                if got and len(got) == 1:
                    state.made.add(_full(got[0], cur))
        elif base in COPY_WORDS:
            words, k = [], 1
            while k < len(argv):                      # install -m 755 a b: the mode is no file
                a = argv[k]
                if a in ("-m", "-o", "-g", "-S", "--mode", "--owner", "--group", "--suffix"):
                    k += 2
                    continue
                if not a.startswith("-"):
                    words.append(a)
                k += 1
            deep = base == "mv" or any(re.fullmatch(r"-[a-zA-Z]*[rRa][a-zA-Z]*|--recursive|--archive", a) for a in argv[1:])
            if len(words) < 2:
                return
            dest, sources = words[-1], [x for w in words[:-1] for x in files_for(w, cur)]
            into = is_dir(dest) or len(sources) > 1
            for src in sources[:MAX_VALUES]:
                full_src = _full(src, cur)
                target = os.path.join(dest, os.path.basename(src.rstrip("/"))) if into else dest
                if deep and os.path.isdir(full_src) and full_src not in state.written:
                    got = expand(target, state, here())
                    if got and len(got) == 1 and (os.path.isabs(got[0]) or seen):
                        state.copied[_full(got[0], cur)] = full_src     # read where they come from too, when they are run
                    continue
                text_ = source_text(src)
                if text_ is not None or _full(src, cur) in state.written:  # one not there to read: the copy fails
                    put(target, text_)
        elif base in ("curl", "wget"):
            for target in downloads(argv):
                put(target, None)

    def one(argv, wrappers, stdin_text, stdin_known):
        """Read one command, its variables put in. Changes cur when it is cd, pushd or popd."""
        nonlocal cur, seen, alts, oldpwd
        if not argv:
            return
        head = argv[0]
        base = os.path.basename(head)
        if base in CD_COMMANDS:
            if base == "cd" and argv[1:] == ["-"]:
                if oldpwd:
                    (cur, seen, alts), oldpwd = oldpwd, (cur, seen, list(alts))
                else:
                    seen = False
                return
            before, depth = (cur, seen, list(alts)), len(dirs)
            cur = change_dir(argv, cur, dirs, follow)
            if len(dirs) > depth:
                seens.append((before[1], before[2]))
            elif len(dirs) < depth:
                seen, alts = seens.pop() if seens else (False, [])   # popd: back where pushd started
            oldpwd = before
            return
        plain, res.plain = res.plain, False           # kept only by a call read here and by the project's ledger.py
        if unseen(head if head.startswith(("$(", "`")) else base, state, here()):
            res.unseen.append("要运行的命令 %s 里有展开不了的变量或命令替换，%s" % (head, UNSEEN))
            return
        if base == "trap":                            # trap [--] 'cmd' EXIT: cmd runs when the shell leaves
            args_ = list(argv[1:])
            while args_ and args_[0].startswith("-"):
                if args_.pop(0) == "--":
                    break
            if len(args_) > 1:
                inner(args_[0], wrappers)
            return
        if base in CLI_BASENAMES:
            invocation(CLI_BASENAMES[base], argv[1:], wrappers + [head], stdin_text, plain)
            return
        if base in ("npx", "bunx", "pnpx"):
            j, packages = 1, []
            while j < len(argv) and argv[j].startswith("-"):
                if argv[j] in ("-p", "--package") and j + 1 < len(argv):
                    packages.append(argv[j + 1])
                j += 2 if argv[j] in ("-p", "--package") else 1
            if j < len(argv):
                for pkg, cli in NPX_PACKAGES:
                    if argv[j].startswith(pkg) or (os.path.basename(argv[j]) in CLI_BASENAMES and any(x.startswith(pkg) for x in packages)):
                        invocation(cli, argv[j + 1:], wrappers + argv[:j + 1], stdin_text, plain)   # npx -p @larksuite/cli lark-cli ...
                        break
            return
        if base == "npm" and len(argv) > 1 and argv[1] in ("exec", "x"):
            if "--" in argv:
                k = argv.index("--")
                hit = [cli for pkg, cli in NPX_PACKAGES if any(a.startswith(pkg) for a in argv[2:k])]
                if hit:                               # npm exec @larksuite/cli -- im +messages-send ...
                    invocation(hit[0], argv[k + 1:], wrappers + argv[:k + 1], stdin_text, plain)
                else:
                    inner(shlex.join(argv[k + 1:]))
            elif res.mentions:
                res.opaque.append("npm exec")
            return
        if base in SHELLS or base in ("csh", "tcsh"):
            kind, value, rest = shell_target(argv[1:])
            res.simple = False
            if kind == "command":
                inner(value, wrappers)                # sh -c CODE NAME ARGS: $0, $1 ... are not followed
            elif kind == "script":
                if "-n" not in argv[1:argv.index(value) if value in argv else len(argv)]:   # bash -n only checks the syntax
                    script(value)
            elif stdin_known:
                inner(stdin_text or "")
            else:
                res.opaque.append("%s 从标准输入读命令" % base)
            return
        if base == "eval":
            res.simple = False
            inner(" ".join(argv[1:]), wrappers)
            if any(unseen(a, state, here()) for a in argv[1:]):
                state.env_unknown = True              # it may set any name
            return
        if base == "find" or head in FIND_EXEC:         # an escaped \; splits find ... -exec a \; -exec b \; in two
            for clause in find_clauses(argv):
                res.simple = False
                inner(shlex.join(["$(find)" if w == "{}" else w for w in clause]))     # {}: the files find picks, not seen
            return
        if base in ("source", "."):
            if len(argv) > 1:
                script(argv[1])
                text_ = None
                got = expand(argv[1], state, here())
                if got and len(got) == 1 and "$" not in got[0]:
                    full = _full(got[0], cur)
                    text_ = state.written[full] if full in state.written else read_script(full, None)
                if text_ is None:
                    state.env_unknown = True          # a file the text does not show may set any name
                else:
                    remember(env_lines(text_), state, here())
            return
        if base == "node" and len(argv) > 1:
            hit = [cli for pkg, cli in NPX_PACKAGES if pkg in argv[1]]
            if hit:
                invocation(hit[0], argv[2:], wrappers + argv[:2], stdin_text, plain)
                return
        if base in INTERPRETERS or PYTHON_RE.match(base):
            if PYTHON_RE.match(base):
                kind, value, _ = python_target(argv[1:])
                code = code_lines(value) if kind == "code" else None
                files = [value] if kind == "script" else []
                reads_stdin = kind == "stdin"            # python -m mod <<EOF: the body is the module's data
            else:
                code = inline_code(base, argv[1:])
                files = [] if code is not None else [a for a in argv[1:] if not a.startswith("-")][:1]
                reads_stdin = code is None and not files
            if code is not None:
                if MENTION_RE.search(code):
                    res.opaque.append("%s 内联代码里调用了飞书命令行" % base)
                return
            if reads_stdin:
                if stdin_text and mentions_cli(stdin_text):
                    res.opaque.append("%s 从标准输入读的代码里调用了飞书命令行" % base)
                return
            if files and trusted(files[0]):
                res.trusted.append(files[0])
                if _is_ledger(files[0], cur):
                    res.plain = plain
                return
            if files:
                script(files[0])
            return
        if trusted(head):
            res.trusted.append(head)
            if _is_ledger(head, cur):
                res.plain = plain
            return
        if "/" in head or os.path.isfile(os.path.join(cur or ".", head)) or _full(head, cur) in state.written:
            script(head)
            return
    def xargs_variants(commands, wrappers):
        """xargs: the words it reads from its input, where -I says or after the command, are not seen."""
        k = next((i for i, w in enumerate(wrappers) if os.path.basename(w) == "xargs"), None)
        if k is None:
            return commands
        mark = None
        for i, w in enumerate(wrappers[k + 1:]):
            nxt = wrappers[k + 2 + i] if k + 2 + i < len(wrappers) else None
            if w in ("-I", "-J"):
                mark = nxt
            elif w.startswith("-I") and len(w) > 2:
                mark = w[2:]
            elif w == "-i" or w == "--replace":
                mark = "{}"
            elif w.startswith(("-i", "--replace=")) and len(w) > 2:
                mark = w.split("=", 1)[1] if "=" in w else w[2:]
        return [[x.replace(mark, "$(xargs)") for x in c] if mark else c + ["$(xargs)"] for c in commands]

    def subshell(mark):
        nonlocal cur, seen, alts, dirs, seens, oldpwd
        if mark == "(":
            shells.append((cur, seen, list(alts), list(dirs), list(seens), oldpwd, dict(state.known), set(state.arrays),
                           state.env_unknown))
        elif shells:
            cur, seen, alts, dirs, seens, oldpwd, state.known, state.arrays, state.env_unknown = shells.pop()

    for seg, is_piped, mark in zip(segs, piped, marks):
        for m in mark:
            subshell(m)
        for tok in seg:
            for m in SUB_MARK.finditer(tok):
                k = int(m.group(1)) - 1
                if 0 <= k < len(subs) and k not in done:
                    done.add(k)
                    parse(subs[k], cur, _depth + 1, res, state, seen, alts)
        seg = [restore_substitutions(t, subs) for t in seg]
        if writes_file(seg):
            res.plain = False
        docs, strings, infile = seg_stdin(seg, res.bodies, cur)
        stdin_text = (docs + strings)[0] if docs or strings else (
            read_script(infile, cur) if infile else (feed if is_piped else None))
        stdin_known = bool(docs or strings) or (infile is not None and stdin_text is not None) or (is_piped and feed is not None)
        if docs and stdin_text is not None and any(t == "<<" and not res.bodies.get(int(m.group(1)), ("", True))[1]
                                                   for t, nxt in zip(seg, seg[1:]) for m in [HEREDOC_MARK_RE.search(nxt)] if m):
            stdin_text = put_in_text(stdin_text)      # <<EOF without quotes: the shell puts the variables in
            stdin_known = stdin_text is not None
        whole_seg = seg
        seg, had_redirect = _drop_redirects(seg)
        if had_redirect:
            res.simple = False
        names = []
        argv, wrappers = _unwrap(seg, names)
        if not argv:
            if not names:                             # NAME=value on its own: the shell keeps it for what follows
                remember(wrappers, state, here())
            note_writes(whole_seg, [], stdin_text, stdin_known)
            feed = None
            continue
        if not set(names) <= PLAIN_WRAPPERS:
            res.plain = False
        if argv[0] == "printf" and "-v" in argv[1:-1]:     # printf -v NAME ...: NAME set to text not followed
            state.known[argv[argv.index("-v") + 1]] = None
        if argv[0] == "getopts" and len(argv) > 2:
            state.known[argv[2]] = state.known["OPTARG"] = None
        if argv[0] in DECLARE_WORDS or argv[0] in FORGET_WORDS or argv[0] in ("for", "unset"):
            if argv[0] in DECLARE_WORDS:
                remember(argv[1:], state, here())
                if any(w.startswith("$") and unseen(w, state, here()) for w in argv[1:]):
                    state.env_unknown = True          # export $(grep ... .env | xargs)
            elif argv[0] in FORGET_WORDS:
                names_ = [w for w in argv[1:] if re.fullmatch(r"[A-Za-z_]\w*", w) and w not in ("-r", "-a", "-A")]
                for name in names_ or (["REPLY"] if argv[0] == "read" else ["MAPFILE"]):
                    state.known[name] = None
                    if "-a" in argv or "-A" in argv or argv[0] != "read":
                        state.arrays.add(name)        # read -a, mapfile: an array of lines the text does not show
            elif argv[0] == "unset":
                for name in _option_free(argv[1:]):   # on one branch or another: the old values and empty
                    old = state.known.get(name, [])
                    state.known[name] = None if old is None else list(dict.fromkeys(old + [""]))
            elif len(argv) > 1:                       # for NAME in WORDS (the body is the next segments)
                got = for_values(argv[3:], state, here()) if argv[2:3] == ["in"] else None    # for x; do: the arguments
                old = state.known.get(argv[1], [])
                state.known[argv[1]] = None if got is None or old is None else list(dict.fromkeys(old + got))[:MAX_VALUES]
            res.plain = False
            feed = None
            continue
        commands = xargs_variants(variants(argv, state, here()), wrappers)
        feed = pipe_output(commands[0], stdin_text, cur)
        if len(commands) > 1 and os.path.basename(argv[0]) in CD_COMMANDS:
            start, start_alts, start_seen = cur, list(alts), seen     # cd $d in a loop over known d: each, from here
            places, all_seen = [], True
            for c in commands:
                cur, alts, seen = start, list(start_alts), start_seen
                one(c, wrappers, stdin_text, stdin_known)
                places += [cur] + alts
                all_seen = all_seen and seen
            places = list(dict.fromkeys(places))
            cur, alts, seen = places[0], places[1:MAX_VALUES], all_seen
            continue
        for c in commands:
            more = []
            c2, wr2 = _unwrap(c, more)                # PY="uv run python"; $PY x.py: a wrapper put in from a value
            if not set(more) <= PLAIN_WRAPPERS:
                res.plain = False
            one(c2, wrappers + wr2, stdin_text, stdin_known)
            note_writes(whole_seg, c, stdin_text, stdin_known)
    for m in tail:
        subshell(m)
    for k, text_ in enumerate(subs):                  # one in a redirect's target, say
        if k not in done:
            parse(text_, cur, _depth + 1, res, state, seen, alts)
    return res


# ---------------------------------------------------------------- lark-cli
LARK_BOOL = {"--yes", "--dry-run", "-h", "--help", "--json", "--quiet", "-v", "--version",
             "--check", "--force", "--set-bot-manager", "--fail-on-orphan", "--all",
             "--auto-paginate", "--no-color", "--page-all", "--confirm-send"}


def options(args, booleans):
    flags, pos, i = {}, [], 0
    while i < len(args):
        a = args[i]
        if a == "--":
            pos.extend(args[i + 1:])
            break
        if a.startswith("--") and "=" in a:
            k, v = a.split("=", 1)
            flags.setdefault(k, []).append(v)
            i += 1
        elif a.startswith("-") and len(a) > 1 and not re.match(r"^-\d", a):
            if a in booleans:
                flags.setdefault(a, []).append(True)
                i += 1
            else:
                flags.setdefault(a, []).append(args[i + 1] if i + 1 < len(args) else None)
                i += 2
        else:
            pos.append(a)
            i += 1
    return pos, flags


def last(flags, *names):
    for n in names:
        if n in flags and flags[n]:
            return flags[n][-1]
    return None


def classify_lark(args, risk):
    pos, flags = options(args, LARK_BOOL)
    cmds = (risk or {}).get("commands", {})
    key = tier = None
    for n in (3, 2, 1):
        if len(pos) >= n and " ".join(pos[:n]) in cmds:
            key = " ".join(pos[:n])
            tier = cmds[key]
            break
    if key is None:
        if not pos and ("--version" in flags or "-v" in flags):
            key, tier = "--version", "read"
        elif pos and pos[0] == "api":
            method = pos[1].upper() if len(pos) > 1 else ""
            key, tier = "api " + method, ("read" if method in ("GET", "HEAD") else "write")
        else:
            key, tier = " ".join(pos[:2]) or "(none)", "unknown"
    return {
        "cli": "lark", "key": key, "tier": tier, "pos": pos, "flags": flags,
        "help": "-h" in flags or "--help" in flags or (bool(pos) and pos[0] == "help"),
        "dry_run": "--dry-run" in flags, "yes": "--yes" in flags,
        "as": last(flags, "--as"),
    }


# ------------------------------------------------------------------ meegle
MEEGLE_BOOL = {"--dry-run", "--envelope", "--auto-paginate", "-h", "--help", "--json"}
MEEGLE_TOP_READ = {"version", "help", "inspect", "url", "completion", "extension", "team", "user",
                   "mywork", "chart", "deliverable", "workhour", "relation", "project"}
MEEGLE_READ = {
    "workitem": {"+batch-get", "get", "list-op-records", "meta-create-fields", "meta-fields",
                 "meta-roles", "meta-types", "query"},
    "workflow": {"get-node", "list-state-required", "list-state-transitions", "meta-node-fields"},
    "comment": {"list"},
    "view": {"get", "list-multi-project-workitems", "search"},
    "resource": {"meta-fields"},
    "wbs": {"get-draft-progress", "list-draft-rows", "list-element-templates", "list-instance-rows"},
    "attachment": {"+download", "prepare-download"},
    "auth": {"status"},
    "telemetry": {"status"},
    "config": {"get", "show"},
}
MEEGLE_WRITE = {
    "workitem": {"create", "update"},
    "workflow": {"transition", "transition-state", "update-node"},
    "comment": {"add"},
    "subtask": {"update"},
    "attachment": {"+upload", "prepare-upload"},
    "resource": {"create"},
    "wbs": {"create-draft", "edit-draft", "publish-draft", "reset-draft"},
}
MEEGLE_ADMIN = {"auth": {"login", "logout"}, "telemetry": {"enable", "disable"},
                "config": {"init", "profile", "set"}, "preference": None, "ai-handoff": None}


def classify_meegle(args):
    pos, flags = options(args, MEEGLE_BOOL)
    dom = pos[0] if pos else ""
    verb = pos[1] if len(pos) > 1 else ""
    key = (dom + " " + verb).strip() or "(none)"
    if dom in MEEGLE_ADMIN and (MEEGLE_ADMIN[dom] is None or verb in MEEGLE_ADMIN[dom]):
        tier = "admin"
    elif dom in MEEGLE_TOP_READ or verb in MEEGLE_READ.get(dom, ()):
        tier = "read"
    elif verb in MEEGLE_WRITE.get(dom, ()):
        tier = "write"
    elif not pos and ("--version" in flags or "-v" in flags):
        key, tier = "--version", "read"
    else:                                             # no subcommand counts as unknown too: a call whose words the
        tier = "unknown"                              # parser lost is not taken for a read
    return {
        "cli": "meegle", "key": key, "tier": tier, "pos": pos, "flags": flags,
        "help": "-h" in flags or "--help" in flags or dom == "help",
        "dry_run": "--dry-run" in flags, "yes": False, "as": None,
    }


def classify(inv, risk):
    return classify_lark(inv.args, risk) if inv.cli == "lark" else classify_meegle(inv.args)


def load_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default
