"""Read a Bash command's text: the simple commands it runs, and the lark-cli and meegle calls among them.

Shared by guard.py (PreToolUse) and audit.py (PostToolUse). Standard library only. This is a guardrail that reads
command text, not a security boundary.

What is read is what the command itself types (1.3.0, the researcher, 2026-12-24): each part between && || ; | and
new lines, in ( ... ), $(...), backticks, sh -c '...', eval and find -exec, with cd followed, NAME=value of the same
command put in, and the few wrappers of TAKES taken off the front. Nothing is opened or guessed at: not a script
file, not the code of a python -c, a here-document or a pipe, not a copy under another name. What the text does not
show keeps its $ and is left to guard.py, whose docstring says where it is refused all the same.
"""
import json
import os
import re
import shlex

CLI_BASENAMES = {"lark-cli": "lark", "meegle": "meegle"}
LEDGER_SCRIPTS = ("ledger.py", "docs.py", "workitem.py")     # what reads and writes the ledger, one file until 1.1.0
SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "fish", "csh", "tcsh"}
# The wrappers read, and those of their options that take the next word. Measured on the 20,178 commands of two real
# projects (2026-12-24): time, env, xargs, timeout, caffeinate, command and nohup, no other. sudo is here because it
# drops the environment the scripts tell sessions by; behind a word that is not here the command is not seen.
TAKES = {"command": (), "exec": ("-a",), "nohup": (), "time": ("-o", "-f"), "nice": ("-n", "--adjustment"),
         "env": ("-u", "--unset", "-C", "--chdir", "-P"), "timeout": ("-k", "--kill-after", "-s", "--signal"),
         "caffeinate": ("-t", "-w"), "sudo": ("-u", "-g", "-C", "-D", "-h", "-p", "-r", "-t", "-U", "-T"),
         "xargs": ("-I", "-n", "-P", "-L", "-d", "-E", "-s", "-a", "-J", "-R", "-S")}
# Those that run the command as it stands, as the same user: guard.py answers no allow behind any other.
PLAIN_WRAPPERS = {"command", "exec", "nohup", "time", "nice", "env", "timeout", "caffeinate"}
SHELL_KEYWORDS = {"do", "then", "else", "elif", "if", "while", "until", "!", "{", "}", "done", "fi"}
SEPARATORS = {";", ";;", "&&", "||", "|", "|&", "&", "\n", "(", ")"}
REDIRECTS = {"<", ">", ">>", "&>", ">&", "<&", "<<", "<<<", "<>", ">|"}
OPERATORS = sorted(SEPARATORS | REDIRECTS, key=len, reverse=True)
PUNCT = set(";&|()<>\n")
ASSIGN_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)(\+?)=")
MOVES = ("cd", "pushd", "popd")
DECLARERS = ("export", "declare", "typeset", "readonly", "local")
FORGETS = ("for", "read", "unset", "select", "getopts", "mapfile", "readarray")     # they set a name to what the text does not show
HEREDOC_RE = re.compile(r"<<(-?)[ \t]*(\\?)(['\"]?)([A-Za-z_][\w.-]*)\3")
HEREDOC_RUNS = re.compile(r"(?<!\\)(\\\\)*(\$\(|`)")       # what the shell runs in the body of one whose end word has no quotes
ANSI_QUOTED = re.compile(r"\$'((?:[^'\\]|\\.)*)'", re.S)      # $'it\'s'
SUB_MARK = re.compile(r"[$\x04]\{__SUB(\d+)\}")        # stands for the n-th $(...) or `...` of a command
VAR_REF = re.compile(r"[$\x04]\{(\w+)\}|[$\x04](\w+)")
QUOTED_DOLLAR, BARE_DOLLAR = "\x03", "\x04"           # a $ inside single quotes, a $ outside any quotes
# What sends a message outside lark-cli's im family: one command, and the paths of api calls after /open-apis/
MEETING_MESSAGE = "vc +meeting-message-send"
MESSAGE_PATHS = r"(im|message)/|ephemeral/v1/send|vc/v1/bots/message"
# An api call's path that sends a message or a mail, /open-apis/ left out as lark-cli lets it be
API_SENDS = re.compile(r"(https?://[^/\s]+)?/?(open-apis/)?(%s|mail/)" % MESSAGE_PATHS)
# how deep $(...) and sh -c are followed, how long a value, after how many commands nothing more is followed
MAX_DEPTH, MAX_VALUE, MAX_STEPS = 4, 4096, 2000

# Absolute paths of the plugin's own scripts whose content matches the project manifest (guard.py fills this in): only
# they keep a command plain, so that guard.py may answer allow for the whole of it.
TRUSTED = set()


class Step:
    """One simple command: argv, its words; front, the words before them (NAME=value, env -u NAME, sudo ...); names,
    the wrappers among those; cwd, where it runs; plain, whether it runs as it is typed: not from inside $(...),
    sh -c or eval, behind plain wrappers alone, writing no file by a redirect."""

    def __init__(self, argv, front, names, cwd, plain):
        self.argv, self.front, self.names, self.cwd, self.plain = argv, front, names, cwd, plain
        self.head = os.path.basename(argv[0]).lstrip("\\") if argv else ""


class Invocation:
    """A lark-cli or meegle call. unseen: its words that still hold a $ once the variables are put in."""

    def __init__(self, cli, args, prefix):
        self.cli, self.args, self.prefix = cli, args, prefix     # prefix: the words up to and including the CLI's name
        self.unseen = {a for a in args if "$" in a}


class Parsed:
    def __init__(self):
        self.steps = []
        self.invocations = []
        self.simple = True      # one plain command and nothing else: safe to rebuild with shlex.join
        self.plain = True       # nothing runs but lark-cli, meegle and the project's own ledger scripts, with cd between
        #                         them, all of it as typed: guard.py answers allow for nothing else


def strip_heredocs(command):
    """(the command without the bodies of its here-documents, whether the shell runs something in one of them). Each
    operator becomes < /dev/null. Operators in quotes, comments and $((...)) do not count, those in $(...) do; a body
    starts after the next new line outside quotes. $'...', which shlex cannot split, becomes a word in plain quotes."""
    out, pending, stack, runs = [], [], [], False
    i, n = 0, len(command)
    while i < n:
        c, top = command[i], stack[-1] if stack else None
        if top == "'":
            stack.pop() if c == "'" else None
        elif c == "\\" and i + 1 < n:
            out.append(c)
            i += 1
            c = command[i]
        elif c == '"':
            stack.pop() if top == '"' else stack.append(c)
        elif c == "'" and top != '"':
            stack.append(c)
        elif top != '"' and (m := ANSI_QUOTED.match(command, i)):
            out.append(shlex.quote(re.sub(r"\\(.)", lambda e: {"n": "\n", "t": "\t"}.get(e.group(1), e.group(1)), m.group(1), flags=re.S)))
            i = m.end()
            continue
        elif c == "`":
            stack.pop() if top == "`" else stack.append(c)
        elif command.startswith("$((", i) or (command.startswith("((", i) and top != '"'):
            j = command.find("))", i)                 # arithmetic: its << is no here-document
            j = n if j < 0 else j + 2
            out.append(command[i:j])
            i = j
            continue
        elif command.startswith("$(", i):
            stack.append("(")
            out.append(c)
            i += 1
            c = command[i]
        elif top != '"' and c == "(":
            stack.append("(")
        elif top == "(" and c == ")":
            stack.pop()
        elif top != '"' and c == "#" and (i == 0 or command[i - 1] in " \t\n;&|()<>"):
            j = command.find("\n", i)
            i = n if j < 0 else j                     # the comment goes, its new line stays
            continue
        elif top != '"' and command.startswith("<<<", i):
            out.append("<<<")
            i += 3
            continue
        elif top != '"' and command.startswith("<<", i):
            m = HEREDOC_RE.match(command, i)
            if m:
                pending.append((m.group(4), m.group(1) == "-", m.group(2) or m.group(3)))
                out.append("< /dev/null ")
                i = m.end()
                continue
        elif c == "\n" and pending and top != '"':
            for delim, dash, quoted in pending:
                while i < n:
                    end = command.find("\n", i + 1)
                    end = n if end < 0 else end
                    line = command[i + 1:end]
                    i = end
                    if (line.lstrip("\t") if dash else line).rstrip("\r") == delim:
                        break
                    runs = runs or not quoted and bool(HEREDOC_RUNS.search(line))
            pending = []
            out.append("\n")
            i += 1 if command[i:i + 1] == "\n" else 0
            continue
        out.append(c)
        i += 1
    return "".join(out), runs


# Escaped or quoted punctuation (find ... \; or ';', find \( ... \)) is a word, not an operator: it stands as one of
# these until _walk has the words of each command.
_SENTINEL = {ch: chr(0xE001 + k) for k, ch in enumerate(";&|()<>\n")}
_UNSENTINEL = {ord(v): k for k, v in _SENTINEL.items()}
HOME_RE = re.compile(r"~[\w.-]*(?=[/\s;&|()<>]|$)")      # ~ and ~NAME, as the shell reads them at the start of a word


def _protect_punct(text):
    out, i, n, q = [], 0, len(text), None
    while i < n:
        c = text[i]
        if q != "'" and text.startswith("\\\n", i):       # a \ at the end of a line continues it
            i += 2
            continue
        if q:
            out.append(QUOTED_DOLLAR if c == "$" and q == "'" else _SENTINEL.get(c, c))     # '$5': text, no variable to put in
            if c == q:
                q = None
            elif c == "\\" and q == '"' and i + 1 < n:
                out.append(text[i + 1])
                i += 1
            i += 1
            continue
        if c == "\\" and i + 1 < n:                      # an escaped quote opens nothing: 'it'\''s'
            out.append(_SENTINEL.get(text[i + 1], text[i:i + 2]))
            i += 2
            continue
        home = HOME_RE.match(text, i) if c == "~" and (not out or out[-1] in " \t\n;&|()<>") else None
        if home:                                      # put in, for guard.py may write the command again with it in quotes
            out.append(shlex.quote(os.path.expanduser(home.group())))
            i = home.end()
            continue
        if c in "'\"":
            q = c
        out.append(BARE_DOLLAR if c == "$" else c)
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
    lex = shlex.shlex(_protect_punct(command), posix=True, punctuation_chars=";&|()<>\n")
    lex.commenters = ""
    lex.whitespace = " \t\r"
    lex.whitespace_split = True
    tokens = []
    for tok in lex:
        tokens.extend(_split_punct(tok) if tok and all(c in PUNCT for c in tok) else [tok])
    return tokens


def split_substitutions(text):
    """(text with each $(...), <(...), >(...) and `...` the shell would run replaced by ${__SUB<n>}, their inner texts).
    Inside single quotes and after a backslash they are plain text; $((...)) is a number the text does not show."""
    out, subs, i, n, q = [], [], 0, len(text), None
    while i < n:
        c = text[i]
        if c == "\\" and q != "'" and i + 1 < n:
            out.append(text[i:i + 2])
            i += 2
            continue
        if c == "'" and q != '"':
            q = None if q else "'"
        elif c == '"' and q != "'":
            q = None if q else '"'
        elif q != "'" and (text.startswith("$(", i) or q is None and c in "<>" and text.startswith("(", i + 1)):
            j, held = i + 2, [None]                   # held: for each ( still open, the quote the text at j stands in
            while j < n and held:
                if text[j] == "\\" and held[-1] != "'":
                    j += 1
                elif held[-1] != "'" and text.startswith("$(", j):
                    held.append(None)
                    j += 1
                elif held[-1] or text[j] in "'\"":
                    held[-1] = None if text[j] == held[-1] else held[-1] or text[j]
                elif text[j] == "(":
                    held.append(None)
                elif text[j] == ")":
                    held.pop()
                j += 1
            subs.append(text[i + 2:] if held else text[i + 2:j - 1])
            out.append("${__SUB%d}" % len(subs))
            i = j
            continue
        elif q != "'" and c == "`":
            j = text.find("`", i + 1)
            j = n if j < 0 else j
            subs.append(text[i + 1:j])
            out.append("${__SUB%d}" % len(subs))
            i = j + 1
            continue
        out.append(c)
        i += 1
    return "".join(out), subs


def _drop_redirects(seg):
    out, i = [], 0
    while i < len(seg):
        t = seg[i]
        if t in REDIRECTS:
            if out and out[-1].isdigit():
                out.pop()
            i += 2
            continue
        out.append(t)
        i += 1
    return out


def writes_file(seg):
    """Does a redirect in one command's tokens write a file? 2>&1, >&2 and whatever goes to /dev/null do not."""
    for i, t in enumerate(seg):
        if t in (">", ">>", "&>", ">|", "<>", ">&"):
            target = seg[i + 1] if i + 1 < len(seg) else ""
            if target != "/dev/null" and not (t == ">&" and re.fullmatch(r"\d+|-", target)):
                return True
    return False


def target_dir(cur, path, root):
    """Where cd PATH (or git -C PATH) leads from cur, ~ and the environment's variables put in; root when the text
    does not show it (cd -, a $ left in the path)."""
    if path == "-" or cur is None:
        return root
    path = os.path.expandvars(os.path.expanduser(path or "~"))
    if "$" in path or "`" in path:
        return root
    return os.path.normpath(path if os.path.isabs(path) else os.path.join(cur, path))


def _unwrap(seg, names=None):
    """(the command a segment runs, the words in front of it): assignments, shell keywords, a function's
    `function NAME`, and the wrappers of TAKES with their own options. names, when a list is passed, gets the wrappers.
    command -v NAME only looks a name up: it is not skipped."""
    names, i = [] if names is None else names, 0
    while i < len(seg):
        word, base = seg[i], os.path.basename(seg[i])
        if ASSIGN_RE.match(word) or word in SHELL_KEYWORDS:
            i += 1
            continue
        if word == "function":
            i += 2
            continue
        if base not in TAKES or base == "command" and seg[i + 1:i + 2] in (["-v"], ["-V"]):
            break
        names.append(base)
        i += 1
        while i < len(seg) and (seg[i].startswith("-") or base == "env" and (ASSIGN_RE.match(seg[i]) or seg[i].startswith("$("))):
            i += 1
            if seg[i - 1] == "--":
                break
            if seg[i - 1] in TAKES[base]:
                i += 1
        if base == "timeout":
            i += 1
    return seg[i:], seg[:i]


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


def shell_string(args):
    """The STRING of `sh -c STRING` and its like (-lc, -euo pipefail -c, -o pipefail -c); None when the shell runs a
    file or its standard input, which is not read."""
    k, given = 0, False
    while k < len(args) and args[k][:1] in ("-", "+") and len(args[k]) > 1 and args[k] != "--":
        letters = "" if args[k].startswith("--") else args[k][1:]
        given = given or args[k][0] == "-" and "c" in letters
        k += 1 + letters.count("o") + letters.count("O")     # each o takes the next word
    k += args[k:k + 1] == ["--"]
    return args[k] if given and k < len(args) else None


def find_clauses(argv):
    """The commands that find's -exec, -execdir, -ok and -okdir clauses in argv run."""
    out, k = [], 0
    while k < len(argv):
        if argv[k] in ("-exec", "-execdir", "-ok", "-okdir"):
            end = next((j for j in range(k + 1, len(argv)) if argv[j] in (";", "+")), len(argv))
            out.append(argv[k + 1:end])
            k = end
        k += 1
    return out


def put_in(word, assign):
    """word with $NAME and ${NAME} replaced by what the command set, or by what the hook's own environment holds (the
    command's shell inherits it). A name neither shows, $1, $@, arrays and $(...) keep their $."""
    def value(m):
        name = m.group(1) or m.group(2)
        got = assign[name] if name in assign else os.environ.get(name)
        return m.group(0) if got is None else got
    return VAR_REF.sub(value, word)


def _remember(word, assign):
    m = ASSIGN_RE.match(word)
    if m:
        name, value = m.group(1), put_in(word[m.end():], assign)
        if m.group(2):                                # NAME+=value
            old = assign.get(name, os.environ.get(name))
            value = None if old is None else old + value
        assign[name] = None if value and len(value) > MAX_VALUE else value     # X=$X$X; X=$X$X; ... does not stall the hook


def _words(text):
    """The tokens of text; of one shlex cannot split (a quote never closed), its words as they stand between separators."""
    try:
        return tokenize(text), True
    except ValueError:
        rough = []
        for part in re.split(r"[;&|()\n]", text.replace("\\\n", " ")):
            rough += [w.strip("'\"") for w in part.split()] + [";"]
        return rough, False


def _walk(command, cwd, root, res, assign, depth):
    text, heredoc_runs = strip_heredocs(command)
    text, subs = split_substitutions(text)
    tokens, clear = _words(text)
    res.plain = res.plain and not heredoc_runs        # what its body runs is not read, so it is not allowed either
    if depth or subs or not clear or any(t in SEPARATORS or t in REDIRECTS for t in tokens):
        res.simple = False
    where, shells, dirs = cwd, [], []

    def deeper(inner):
        if depth == MAX_DEPTH or len(res.steps) > MAX_STEPS:
            res.plain = False
        else:
            _walk(inner.replace(QUOTED_DOLLAR, "$"), where, root, res, dict(assign), depth + 1)

    def inner_of(mark):
        k = int(mark.group(1))
        return subs[k - 1] if 0 < k <= len(subs) else ""

    def run(words, in_pipe):
        nonlocal where
        for m in [m for w in words for m in SUB_MARK.finditer(w)]:      # $(...) runs before the command it stands in
            deeper(inner_of(m))
        words = [SUB_MARK.sub(lambda m: "$(%s)" % inner_of(m), w) for w in words]
        seg, k, assign["PWD"] = [w.translate(_UNSENTINEL) for w in _drop_redirects(words)], 0, where
        while k < len(seg) and (ASSIGN_RE.match(seg[k]) or seg[k] in SHELL_KEYWORDS):
            _remember(seg[k], assign)
            k += 1
        rest = []
        for w in seg[k:]:
            value = put_in(w, assign)                 # L="lark-cli im"; $L +messages-send: the shell splits what no quotes hold
            rest += value.split() if BARE_DOLLAR in w and not set("$" + BARE_DOLLAR) & set(value) else [value]
        names = []
        argv, front = _unwrap([w.replace(BARE_DOLLAR, "$") for w in seg[:k] + rest], names)
        step = Step(argv, front, names, where, clear and not depth and set(names) <= PLAIN_WRAPPERS and not writes_file(words))
        res.steps.append(step)
        if step.head == "popd" and not in_pipe:       # one in a pipeline stays there
            where = dirs.pop() if dirs else root
        elif step.head in MOVES and not in_pipe:
            to = next((a for a in argv[1:] if a == "-" or not a.startswith("-")), "~" if step.head == "cd" else "-")
            if step.head == "pushd":
                dirs.append(where)
            where = target_dir(where, to, root)
        elif step.head in DECLARERS:
            for w in argv[1:]:
                _remember(w, assign)
        elif step.head in FORGETS:
            assign.update({w: None for w in (argv[1:2] if step.head == "for" else argv[1:]) if re.fullmatch(r"[A-Za-z_]\w*", w)})
        elif step.head in SHELLS:
            deeper(shell_string(argv[1:]) or "")
        elif step.head == "eval":
            deeper(" ".join(argv[1:]))
        elif step.head == "find":
            for clause in find_clauses(argv):
                deeper(shlex.join(clause).replace("$", BARE_DOLLAR))     # the quotes join puts on hide no variable

    cur, piped = [], False
    for tok in tokens + [";"]:
        if tok not in SEPARATORS:
            cur.append(tok)
            continue
        pipe = tok in ("|", "|&")
        if cur:
            run(cur, piped or pipe)
            cur = []
        piped = pipe
        if tok == "(":
            shells.append(where)
        elif tok == ")" and shells:
            where = shells.pop()                      # a cd in ( ... ) stays there


def without_inner(word):
    """word with each $(...) and ${...} in it as a lone $: a / inside one is no part of the path the word is."""
    return re.sub(r"\$(\(.*\)|\{[^}]*\})", "$", word, flags=re.S)


def told_by_words(args, risk):
    """"lark" or "meegle" for a command whose name the text does not show (CLI=$(which lark-cli); $CLI ...), where the
    words after it tell: a message or a mail, a high-risk command, --yes on one of lark-cli's families or on a word not
    shown either (a path is shown enough: $PY "$DIR/x.py" --yes), a write of a work item. None for any other: other
    programs take such words too ($PIP uninstall --yes, $CONDA update), so --yes is not enough on its own and
    lark-cli's update is let through."""
    commands = {k: tier for k, tier in risk.get("commands", {}).items() if k != "update"}
    families = {k.split()[0] for k in commands}
    pos, flags = options(args, LARK_BOOL | MEEGLE_BOOL, families)
    first = without_inner(pos[0]) if pos else ""
    if first in ("im", "mail") or " ".join(pos[:2]) == MEETING_MESSAGE or first == "api" and any(map(API_SENDS.match, pos)) \
            or any(commands.get(" ".join(pos[:n])) == "high-risk-write" for n in (2, 3)) \
            or typed_on(args, "--yes") and (first in families or "$" in first and "/" not in first):
        return "lark"
    return "meegle" if pos[1:] and pos[1] in (MEEGLE_WRITE.get(first) or ()) else None


def from_xargs(args, front):
    """args as xargs passes them on: what it reads is not shown, $(xargs) stands where -I says or after the last word."""
    for word, after in zip(front, front[1:] + [""]):
        if word[:2] in ("-I", "-J"):
            return [a.replace(word[2:] or after, "$(xargs)") for a in args]
    return args + ["$(xargs)"]


def feishu_call(step, risk):
    """The lark-cli or meegle call a step makes, npx's forms included (npx @larksuite/cli ..., npx -p PACKAGE lark-cli
    ...), and one behind a name the text does not show (told_by_words). None for any other."""
    argv, at = step.argv, 0
    cli = CLI_BASENAMES.get(step.head)
    if argv and "$" in without_inner(argv[0]).split("/")[-1] and not cli:     # "$VENV/bin/python" does show its name
        cli = told_by_words(argv[1:], risk)
    if step.head == "npx":
        for k, w in enumerate(argv[1:5], 1):
            name = "lark-cli" if w.startswith("@larksuite/cli") else "meegle" if w.startswith("@lark-project/meegle") else w
            if name in CLI_BASENAMES:
                cli, at = CLI_BASENAMES[name], k
    if not cli:
        return None
    args = argv[at + 1:]
    return Invocation(cli, from_xargs(args, step.front) if "xargs" in step.names else args, step.front + argv[:at + 1])


def script_of(step):
    """(path, arguments) of the script a step runs, with python or by its own path; ("", []) for python -c, -m and a
    script on standard input."""
    if not PYTHON_RE.search(step.head):
        return (step.argv[0], step.argv[1:]) if step.argv else ("", [])
    kind, path, rest = python_target(step.argv[1:])
    return (path, rest) if kind == "script" else ("", [])


def own_ledger(step):
    """Does a step run one of the project's own ledger scripts, the copy that still matches the manifest?"""
    path = script_of(step)[0]
    return bool(path) and os.path.normpath(os.path.join(step.cwd or ".", path)) in TRUSTED


def parse(command, cwd=None, root=None, risk=None):
    """What a shell command runs, as far as its text shows it: see the module's docstring. risk is lark-cli's catalog of
    commands (lark-risk.json), for the calls behind a name that is not shown."""
    res = Parsed()
    _walk(command, cwd, root or cwd, res, {}, 0)
    for step in res.steps:
        call = feishu_call(step, risk or {})
        if call:
            res.invocations.append(call)
            ok = not call.unseen and "$" not in step.argv[0]
        else:
            ok = not step.argv or step.head in MOVES and "$" not in " ".join(step.argv) or own_ledger(step)
        res.plain = res.plain and step.plain and bool(ok)
    return res


# ---------------------------------------------------------------- lark-cli
LARK_BOOL = {"--yes", "--dry-run", "-h", "--help", "--json", "--quiet", "-v", "--version",
             "--check", "--force", "--set-bot-manager", "--fail-on-orphan", "--all",
             "--auto-paginate", "--no-color", "--page-all", "--confirm-send", "--no-signature", "--plain-text", "--request-receipt"}


def options(args, booleans, families=()):
    """(words, flags). A flag not in booleans takes the next word, but for one that names a family of commands while no
    word stands yet (lark-cli --verbose im +messages-send) or the command of a family (mail --verbose +send)."""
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
            after = args[i + 1] if i + 1 < len(args) else ""
            if a in booleans or not pos and after in families or len(pos) < 2 and re.match(r"\+[a-z]", after):
                flags.setdefault(a, []).append(True)
                i += 1
            else:
                flags.setdefault(a, []).append(args[i + 1] if i + 1 < len(args) else None)
                i += 2
        else:
            pos.append(a)
            i += 1
    return pos, flags


OFF = ("false", "f", "0")                             # --dry-run=false turns the flag off


def turned_on(flags, *names):
    return any(n in flags and str(flags[n][-1]).lower() not in OFF for n in names)


def typed_on(args, name):
    """Is a yes-or-no flag among the words as typed? For one that makes a command graver: a flag options() does not know
    (--delete-remote, --no-signature) would have taken it for its value."""
    return any(a == name or a.startswith(name + "=") and a[len(name) + 1:].lower() not in OFF for a in args)


def classify_lark(args, risk):
    cmds = (risk or {}).get("commands", {})
    pos, flags = options(args, LARK_BOOL, {k.split()[0] for k in cmds})
    given = [after if a == "--as" else a[5:] for a, after in zip(args, args[1:] + [None]) if a == "--as" or a.startswith("--as=")]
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
        "help": turned_on(flags, "-h", "--help") or (bool(pos) and pos[0] == "help"),
        "dry_run": turned_on(flags, "--dry-run"), "yes": typed_on(args, "--yes"),
        "as": given[-1] if given else None,           # as typed, for the same reason as --yes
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
        "help": turned_on(flags, "-h", "--help") or dom == "help",
        "dry_run": turned_on(flags, "--dry-run"), "yes": False, "as": None,
    }


def classify(inv, risk):
    return classify_lark(inv.args, risk) if inv.cli == "lark" else classify_meegle(inv.args)


def load_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default
