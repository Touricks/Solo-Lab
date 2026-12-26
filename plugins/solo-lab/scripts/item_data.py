"""The data file beside a draft: what scripts need of a package, a charter, a one-pager or a short decision.

A session writes two files. <draft>.md is the document, for people; <draft>.json is for scripts, so that none has to
look for these values in the text. orgspec/data.json is the one table of the keys: which each kind of file has, what a key
holds, which go into the field SoloLab data, what the opening of the document shows. Here a file is read and held
against that table, and the field and the opening are put together. Nothing here calls Feishu, and nothing here is
written in the language of the documents: the words come from the term file. spec is an orgspec.OrgSpec; orgspec.py
loads this module for its check, so this one takes the rules from its caller.
Standard library only.
"""
import datetime
import json
import re

import pool

# Bytes of the field. Feishu leaves an edit out of the operation record, and does not say so, once the text before it
# and the text after it come to 45,000 bytes together.
LIMIT = 20000
# The keys of a task that are settled together, at a step after its registration: null in all of them until then.
DECIDED_LATER = ("roster", "skips", "code_repo")


class DataError(Exception):
    pass


def read(path):
    """What a data file holds. DataError says where it is no JSON."""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        raise DataError("%s cannot be read: %s" % (path, e))


# ----------------------------------------------------------------- types
def session_of(spec, name):
    """(sequence, rank, rest) of a session's name, rest as pool.parse_name gives it; None when no sequence has it, or it
    is not written as the pool writes it: parse_name also takes alg-coordinator."""
    named = pool.parse_name(name) if isinstance(name, str) else None
    if not named:
        return None
    abbrev, rank, rest = named
    written = "%s-%s" % (abbrev, rest or pool.RANK_WORDS[rank])
    return next(((s, rank, rest) for s, _, a in spec.sequences() if a == abbrev and written == name), None)


def is_text(spec, v):
    return isinstance(v, str) and bool(v.strip()) and not (v.strip().startswith("<") and v.strip().endswith(">"))


def is_count(spec, v):
    return type(v) is int and v > 0


def is_amount(spec, v):
    return type(v) in (int, float) and 0 <= v < float("inf")


def is_date(spec, v):
    try:
        return str(datetime.date.fromisoformat(v)) == v
    except (TypeError, ValueError):
        return False


SHORT_WIDTH = 16                      # 8 Chinese characters, or 16 letters


def is_short(spec, v):
    """The short name of a task, which its sessions are called by: Quality-google-auth (pool.new_name)."""
    return isinstance(v, str) and pool.is_work_name("Alg-" + v) and sum(2 if ord(c) > 0x2e7f else 1 for c in v) <= SHORT_WIDTH


def is_executor(spec, v):
    """The researcher, or a session that answers for a matter: a task session and the scribe are given work by another package."""
    named = session_of(spec, v)
    return v == "researcher" or bool(named) and (named[1] == 1 or named[::2] == ("pmo", "router"))


def is_undo_cost(spec, v):
    return v == "unsure" or isinstance(v, dict) and set(v) == {"usd", "hours"} and all(is_amount(spec, x) for x in v.values())


# {type: (is a value of it, what to write)}
PLAIN = {
    "text": (is_text, "text, not left empty and not a <placeholder>"),
    "short": (is_short, "a short name for the task, 8 Chinese characters or 16 letters at most, with a letter in it and no spaces or signs, like google-auth"),
    "id": (is_count, "the ID of a work item, a number"),
    "count": (is_count, "a whole number from 1 up"),
    "amount": (is_amount, "a number, 0 or more"),
    "yes_no": (lambda spec, v: type(v) is bool, "true or false"),
    "date": (is_date, "a date, YYYY-MM-DD"),
    "letter": (lambda spec, v: isinstance(v, str) and bool(re.fullmatch("[A-H]", v)), "a capital letter from A to H"),
    "session": (lambda spec, v: bool(session_of(spec, v)), "the name of a session, like RnD-coordinator"),
    "executor": (is_executor, '"researcher", or the name of a coordinator, the entry or the router'),
    "undo_cost": (is_undo_cost, '{"usd": <number>, "hours": <number>} or "unsure"'),
    "asked": (lambda spec, v: is_count(spec, v) or is_text(spec, v), "the ID of the request, a number, or one sentence on why none is needed"),
    "repo": (is_text, 'the name of a code repository, "none" when there is none'),
}


def words(spec, name):
    """The words a type allows; None when it is not a list of words."""
    if name == "sequence":
        return [s for s, _, _ in spec.sequences()]
    if name == "category":
        return [c["id"] for c in spec.irreversible_categories()]
    if name == "criterion":
        return sorted(int(n) for n in spec.irreversible()["criteria"])
    listed = spec.data_table()["types"].get(name)
    return listed if isinstance(listed, list) else None


def quoted(values):
    return ", ".join(json.dumps(v, ensure_ascii=False) for v in values)


def how(spec, kind, key=""):
    """What to write for a value of a type, key being where."""
    one = kind.removesuffix("?")
    if one != kind:
        return how(spec, one) + (", or null until it is decided" if key in DECIDED_LATER else ", or null when there is none")
    if one.endswith("[]"):
        return "a list, [] when there is none, of this: " + how(spec, one[:-2])
    names, _, each = one.partition(":")
    if each:
        return "an object, {} when there is none, with keys from %s, each with %s" % (quoted(words(spec, names)), how(spec, each))
    if one in PLAIN:
        return PLAIN[one][1]
    allowed = words(spec, one)
    return "one of " + quoted(allowed) if allowed else "an object with the keys " + ", ".join(spec.data_table()["types"][one])


def wrong(spec, kind, value, where):
    """[line] on a value that is not of its type, one inside a list or an object by its place; [] when it is."""
    one = kind.removesuffix("?")
    if value is None and one != kind:
        return []
    if one.endswith("[]") and isinstance(value, list):
        return [line for n, v in enumerate(value) for line in wrong(spec, one[:-2], v, "%s[%d]" % (where, n))]
    names, _, each = one.partition(":")
    if each and isinstance(value, dict) and set(value) <= set(words(spec, names)):
        return [line for k, v in value.items() for line in wrong(spec, each, v, "%s.%s" % (where, k))]
    keys = spec.data_table()["types"].get(one)
    if isinstance(keys, dict) and isinstance(value, dict):
        return wrong_keys(spec, keys, value, where + ".")
    if one in PLAIN:
        right = PLAIN[one][0](spec, value)
    else:
        right = type(value) is not bool and value in (words(spec, one) or ())
    return [] if right else ["%s: write %s" % (where, how(spec, kind, where))]


def wrong_keys(spec, keys, value, where=""):
    lines = []
    for key, kind in keys.items():
        if key in value:
            lines += wrong(spec, kind, value[key], where + key)
        else:
            lines.append("%s%s: missing; write %s" % (where, key, how(spec, kind, where + key)))
    return lines + ["%s%s: no such key in this file" % (where, key) for key in value if key not in keys]


# ----------------------------------------------------------------- check
def check(spec, data):
    """Everything wrong with a data file, a line each: the key, then what to write; [] when it can be uploaded."""
    table = spec.data_table()
    kind = data.get("kind") if isinstance(data, dict) else None
    if not isinstance(kind, str) or kind not in table["file"]:
        return ["kind: write one of " + quoted(table["file"])]
    given = {k: v for k, v in data.items() if k != "kind"}
    keys = table["file"][kind] | {k: v for k, v in table["written_back"].items() if k in given}
    never = DECIDED_LATER if kind == "task" and given.get("flow") == "formal" else ()
    lines = wrong_keys(spec, {k: v for k, v in keys.items() if k not in never}, {k: v for k, v in given.items() if k not in never})
    lines += ["%s: write null; only a task of the flow general has it" % k for k in never if given.get(k, "") is not None]
    bad = {re.split(r"[.\[:]", line, maxsplit=1)[0] for line in lines}
    right = {k: v for k, v in given.items() if k not in bad}
    lines += disagreements(spec, kind, right)
    into = "request" if kind == "delivery" else kind            # what a delivery says was decided goes into the request it answers
    if into in table["field"]:
        lines += too_long(view(spec, {"kind": into, **right}, right))
    return lines


def disagreements(spec, kind, d):
    """[line] on keys that are right each by itself and do not fit together. A key that is not in d has its line
    already, and what depends on it is looked at once it is right."""
    if kind == "task":
        return task_disagreements(d)
    if kind == "brief" and "options" in d:
        few = ["options: write two or more; the researcher is asked to choose"] if len(d["options"]) < 2 else []
        return few + repeated(d["options"], "name", "name")
    if kind != "decision":
        return []
    lines, limit = [], spec.irreversible()["threshold"]
    by_cost, most = set(limit["criteria"]), "%s USD and %s hours of machine time" % (limit["usd"], limit["hours"])
    channel, reversible, signs, options, cost = (d.get(k) for k in ("channel", "reversible", "signs", "options", "undo_cost"))
    # What no cost makes reversible: a criterion beside the ones the threshold is for, and a category that meets one.
    beyond = sorted(set(d.get("criteria") or []) - by_cost)
    grave = [c["id"] for c in spec.irreversible_categories() if not set(c["criteria"]) <= by_cost]
    done = sorted({k for o in options or [] for k in o["irreversible"] if k in grave})
    only_cost = reversible is False and "criteria" in d and "options" in d and not beyond and not done
    over = past_threshold(spec, cost)
    if reversible and done:
        lines.append("reversible: write false; an option does what no cost makes reversible: " + ", ".join(done))
    elif reversible and beyond:
        lines.append("reversible: write false; criteria has what no cost makes reversible: " + quoted(beyond))
    elif channel == "queue" and signs == [] and "undo_cost" in d and (reversible or only_cost):
        if cost is None:
            lines.append("undo_cost: write %s; without a criterion beside %s, whether it is reversible goes by this"
                         % (how(spec, "undo_cost"), quoted(sorted(by_cost))))
        elif reversible and over:
            lines.append("reversible: write false; undo_cost is not within %s" % most)
        elif only_cost and not over:
            lines.append("reversible: write true; undo_cost is within %s, and criteria has nothing beside %s" % (most, quoted(sorted(by_cost))))
    # "" stands for a key that is missing or wrong, which has its line already; None is a null its author wrote
    executor, action, decided = d.get("executor"), d.get("researcher_action", ""), d.get("decided_text", "")
    lines += [line for wrong, line in (
        (reversible and signs, "reversible: write false; it asks for an approval"),
        (reversible is False and d.get("criteria") == [] and not any(line.startswith("reversible: ") for line in lines),
         "criteria: write one or more; it is irreversible"),
        (executor == "researcher" and action is None, "researcher_action: write what the researcher has to do by hand; the executor is the researcher"),
        (executor not in (None, "researcher") and action,
         'researcher_action: write null, or make "researcher" the executor; with a session as executor the researcher does nothing by hand'),
        (channel == "researcher" and decided is None, "decided_text: write what the researcher decided; this channel is for what is decided already"),
        (channel == "queue" and decided, "decided_text: write null; what goes into the queue is not decided yet"),
        (channel == "queue" and d.get("urgency", "") is None, "urgency: write %s; the queue goes by it" % how(spec, "urgency"))) if wrong]
    lines += repeated(options or [], "letter", "key") + repeated(options or [], "name", "name")
    if channel == "queue" and signs == [] and options is not None and len(options) < 2:
        lines.append("options: write two or more; without signs the researcher is asked to choose")
    if "default" in d:
        if channel == "researcher":
            if d["default"] is not None:
                lines.append("default: write null; the researcher has decided it already")
        elif channel and (reversible is False or signs or d.get("executor") == "researcher"):
            if d["default"] != "wait":
                lines.append('default: write "wait"; it is irreversible, asks for an approval or needs something done by the researcher')
        elif channel and reversible and "options" in d:
            choices = ["wait"] + [o["key"] for o in options]
            if d["default"] not in choices:
                lines.append("default: write one of %s; a letter is the option it goes by" % quoted(choices))
    if signs and options:
        lines.append("options: write []; with signs the researcher is asked to approve or not, nothing else")
    return lines


def repeated(options, what, key):
    """[line] on options that have the same letter or name; [] when each has its own."""
    said = [o[key] for o in options]
    twice = sorted({v for v in said if said.count(v) > 1})
    return ["options: give each a %s of its own; written more than once: %s" % (what, quoted(twice))] if twice else []


def task_disagreements(d):
    written = [k for k in DECIDED_LATER if d.get(k) is not None]
    if d.get("flow") == "formal":
        return []                                                   # check has said that all three are null
    lines = ["%s: write it too, or null in all three; roster, skips and code_repo are decided together" % k
             for k in DECIDED_LATER if written and k in d and k not in written]
    roster = d.get("roster")
    if roster and roster["maker"] == roster["reviewer"]:
        lines.append("roster.reviewer: write another team than the maker's")
    return lines


def past_threshold(spec, cost):
    """Does an undo_cost come to more than what is reversible may? One that nobody can tell counts as more."""
    limit = spec.irreversible()["threshold"]
    return cost == "unsure" or bool(cost) and (cost["usd"] > limit["usd"] or cost["hours"] > limit["hours"])


def too_long(text):
    """[line] on a value of the field that is past LIMIT, naming its longest key; [] when it fits."""
    size = len(text.encode("utf-8"))
    if size <= LIMIT:
        return []
    parts = json.loads(text)
    longest = max(parts, key=lambda k: len(json.dumps(parts[k], ensure_ascii=False).encode("utf-8")))
    return ["%s: write less; the field would hold %d bytes, %d at most, and this is its longest key" % (longest, size, LIMIT)]


# ---------------------------------------------------------------- steps
# What a step is not confirmed without, by the identifier of the step: keys of the task's data, or what somebody said.
# "returned" is no step: a plan or a delivery the coordinator does not accept.
STEP_KEYS = {"idea": DECIDED_LATER, "ship": ("standing",), "conclude": ("standing",)}
STEP_WORDS = {"interview": "the researcher's words: missing; write what they said when they agreed to it",
              "accept": "the words of the sender: missing; write what they found, held against the acceptance criteria",
              "returned": "the opinion of the coordinator: missing; write what has to change"}


def before_confirm(spec, step, data, words):
    """[line] for each thing a step still lacks, naming it; [] when nothing is missing. data has the keys asked for at the step, words
    is what was said with the request. That there is none ([], {}, "none") is an answer; null is not."""
    if step in STEP_WORDS:
        return [] if is_text(spec, words) else [STEP_WORDS[step]]
    kinds = spec.data_table()["field"]["task"]
    return ["%s: missing; write %s" % (key, how(spec, kinds[key])) for key in STEP_KEYS[step] if data.get(key) is None]


# ------------------------------------------------------------- work item
def item_type(spec, data):
    """The work item type a right data file registers as; None for a delivery and a short decision, which are none."""
    if data["kind"] == "request":
        return "same_seq" if session_of(spec, data["from"])[0] == data["to"] else "cross_request"
    return {"decision": "decision", "task": "project_task"}.get(data["kind"])


def view(spec, data, script):
    """The text of the field SoloLab data: the author's keys from data, the scripts' own from script, in the order of
    the table. A null key is left out. [], {}, false and 0 go in: that there is none is not the same as not written yet."""
    table, out = spec.data_table(), {}
    for key, kind in table["field"][data["kind"]].items():
        value = (data if kind == "file" else script).get(key)
        if value is not None:
            keep = table["kept"].get(key)
            out[key] = [{k: entry[k] for k in keep} for entry in value] if keep else value
    return json.dumps(out, ensure_ascii=False, indent=1)


def read_field(spec, kind, text):
    """The keys a text of the field holds, for the kind that registers the work item. DataError names what is wrong in one that
    somebody changed by hand: the commands take the values as they are."""
    try:
        held = json.loads(text)
    except ValueError as e:
        raise DataError("it is no JSON: %s" % e)
    if not isinstance(held, dict):
        raise DataError("it is no JSON object")
    table = spec.data_table()
    of_author = {k for k, t in table["field"][kind].items() if t == "file"}
    types = {k: table["file"][kind][k] if k in of_author else t for k, t in table["field"][kind].items()}
    asked = {k: t for k, t in types.items() if k in held or k == "version" or k in of_author and not t.endswith("?")}
    kept = table["kept"].keys() & asked.keys()
    lines = wrong_keys(spec, {k: t for k, t in asked.items() if k not in kept}, {k: v for k, v in held.items() if k not in kept})
    for key in kept:                                                # its entries have some of their keys here
        entry, value = table["types"][types[key].removesuffix("[]")], held.get(key)
        keep = {k: entry[k] for k in table["kept"][key]}
        if not isinstance(value, list) or not all(isinstance(one, dict) for one in value):
            lines.append("%s: write a list of objects with the keys %s" % (key, ", ".join(keep)))
        else:
            lines += [line for n, one in enumerate(value) for line in wrong_keys(spec, keep, one, "%s[%d]." % (key, n))]
    if lines:
        raise DataError("; ".join(lines))
    return held


def take_in(spec, kind, keys, held, data, script):
    """(data, script) of a receipt, with these keys as the field holds them (read_field). A key that is not in it any more is null.
    What the field leaves out of an entry stays as it was, null for an entry that was not known."""
    table, data, script = spec.data_table(), dict(data), dict(script)
    for key in keys:
        value, of = held.get(key), table["field"][kind][key]
        if key in table["kept"] and value is not None:
            blank = dict.fromkeys(table["types"][(table["file"][kind][key] if of == "file" else of).removesuffix("[]")])
            name = table["kept"][key][0]
            were = {entry[name]: entry for entry in (data if of == "file" else script).get(key) or []}
            value = [blank | were.get(entry[name], {}) | entry for entry in value]
        if key in table["file"][kind]:                              # roster, skips and code_repo are the author's too
            data[key] = value
        if of != "file":
            script[key] = value
    return data, {k: v for k, v in script.items() if v is not None}


def option_label(option):
    """An option as the first column of the table in the document has it."""
    return "%s %s" % (option["key"], option["name"])


def top(spec, data, script):
    """The outermost keys of the registration receipt of a right data file: what the hooks, pool.py and route.py tell a
    session by. They read the receipt alone and know nothing of data and script, the two parts these are worked out from."""
    kind = item_type(spec, data)
    task, source = data["source_task"], data.get("raised_by")
    out = {"type": kind, "task": str(task) if task else None, "source": str(source) if source else None,
           "queue": data.get("channel") == "queue", "urgent": data.get("urgency") == "jump"}
    if kind == "project_task":
        out["flow"] = data["flow"]
    if kind == "decision":
        named = {o["key"]: option_label(o) for o in data["options"]} | {"none": spec.term("data", "values.none")}
        out.update(decided_by=script.get("decided_by"), option=named.get(script.get("option")))
    return out


# ------------------------------------------------------------- opening
# What the researcher approves with a sign, by the names the opening gives it: what the task keeps of the approval.
SIGNED = {"sign_off": ("spec_doc", "eval_protocol", "eval_set_version", "total_budget"), "code_spec": ("code_spec",)}


def say(spec, key, **parts):
    return spec.term("text", "opening." + key).format(**parts)


def literal(text):
    """A session's text as Markdown that reads as it was written, in one line. An address is left alone: a backslash in
    it would end the link Feishu makes of it."""
    return re.sub(r"https?://[\w.~:/?#@!$&'()+,;=%-]+|[\\`*_\[\]$~<]", lambda m: m[0] if len(m[0]) > 1 else "\\" + m[0],
                  re.sub(r"\s*\n\s*", " ", text.strip()), flags=re.A)


def worded(spec, kind, value):
    """A value of a type as the opening says it, in Markdown."""
    kind = kind.removesuffix("?")
    if value in (None, [], {}) or kind == "repo" and value == "none":
        return spec.term("data", "values.none")
    if kind.endswith("[]"):
        return say(spec, "list").join(worded(spec, kind[:-2], v) for v in value)
    if kind == "id" or kind == "asked" and is_count(spec, value):
        return "#%d" % value
    if kind == "sequence":
        return spec.term("seq", value)
    if kind in ("channel", "flow"):
        return spec.term(kind, value)
    if kind == "step:text":
        steps = [k for k in words(spec, "step") if k in value]
        if len(steps) == len(words(spec, "step")) and len({why.strip() for why in value.values()}) == 1:
            return say(spec, "line", name=spec.term("data", "values.requirements_only"), value=literal(value[steps[0]]))
        return say(spec, "actions").join(say(spec, "line", name=spec.term("step", k), value=literal(value[k])) for k in steps)
    if kind == "yes_no":
        return spec.term("data", "values.yes" if value else "values.no")
    if kind == "undo_cost" and value != "unsure":
        return say(spec, "cost", **value)
    if kind in ("session", "executor") and value != "researcher":
        return say(spec, "session", name=value)
    if kind in ("undo_cost", "executor", "urgency"):
        return spec.term("data", "values." + value)
    return literal(value)


def option_name(option):
    return "%s %s" % (option["key"], literal(option["name"]))


def markdown_table(head, rows):
    lines = [head, ["---"] * len(head)] + [[cell.replace("|", "\\|") for cell in row] for row in rows]
    return "\n".join("| %s |" % " | ".join(cells) for cells in lines)


def options_table(spec, options):
    columns, rows = ("name", "approach", "cost", "risk", "irreversible"), []
    for o in options:
        does = [say(spec, "line", name=spec.term("data", "cat." + k), value=literal(what)) for k, what in o["irreversible"].items()]
        rows.append([option_name(o)] + [worded(spec, "text", o[c]) for c in columns[1:4]] + [say(spec, "actions").join(does) or worded(spec, "text", None)])
    return markdown_table([spec.term("data", "columns." + c) for c in columns], rows)


def choices_table(spec, choices):
    return markdown_table([spec.term("data", "columns." + c) for c in ("name", "consequence")],
                          [[literal(choice["name"]), literal(choice["consequence"])] for choice in choices])


def made_table(spec, made):
    kinds = spec.data_table()["types"]["made"]
    return markdown_table([spec.term("data", name) for name in ("columns.what", "columns.why", "undo_cost")],
                          [[worded(spec, kinds[k], entry[k]) for k in ("what", "why", "undo_cost")] for entry in made])


def opening(spec, data, day, link=None):
    """[(key, Markdown)] the document of a right data file opens with, in the order of the table: list items, a key having
    more than one where it says several things, and a table, of the options or of what was decided within authority, under
    a blank line. day is the day of its version, link the address of its work item. Only the keys of the five data files are
    worded here so far."""
    table, blocks = spec.data_table(), []
    kinds = table["file"][data["kind"]] | table["written_back"]

    def line(key, value, name=None):
        blocks.append((key, "- " + say(spec, "line", name=spec.term("data", name or key), value=value)))
    for name in table["opening"].get("%s.%s" % (data["kind"], data.get("flow"))) or table["opening"][data["kind"]]:
        key = name.removesuffix("?")
        value = data.get(key)
        if key == "options" and not value and data["signs"]:
            line(key, say(spec, "approval"))
        elif key != name and not value:
            continue
        elif key == "options":
            blocks.append((key, "\n" + (choices_table if data["kind"] == "brief" else options_table)(spec, value)))
        elif key == "made" and value:
            line(key, len(value))
            blocks.append((key, "\n" + made_table(spec, value)))
        elif key == "version":
            line(key, say(spec, "version", version=value or 1, date=day))
        elif key == "work_item" and not value:             # before the scribe has registered it
            line(key, spec.term("data", "values.not_registered"))
        elif key == "work_item" and link:
            line(key, "[%s](%s)" % (worded(spec, kinds[key], value), link))
        elif key == "undo_cost" and not value:             # "none" would read as costing nothing
            line(key, spec.term("data", "values.not_estimated"))
        elif key == "reversible" and not value and data["criteria"]:
            line(key, say(spec, "irreversible", no=worded(spec, "yes_no", value), criteria=say(spec, "list").join(map(str, data["criteria"]))))
        elif key == "default" and value:
            named = {o["key"]: option_name(o) for o in data["options"]}
            line(key, spec.term("data", "values.wait") if value == "wait" else named.get(value, literal(value)))      # one edited on the web may name none
        elif key == "frozen" and value:
            for what in value:
                line(key, literal(what))
        elif key == "signs":
            line(key, say(spec, "list").join(spec.term("data", what) for sign in value for what in SIGNED[sign]))
        elif key == "roster":
            for part, kind in table["types"]["roster"].items():
                line(key, worded(spec, kind, value[part]) if value else spec.term("data", "values.not_decided"), part)
        elif key in DECIDED_LATER and value is None:
            line(key, spec.term("data", "values.not_decided"))
        else:
            line(key, worded(spec, kinds[key], value))
    return blocks


def given_opening(spec, slot, given):
    """The Markdown a document of one link field opens with, from what docs.py attach was given with it (given in the
    table). What the researcher approves has a heading of its own, which ends at the next one of its level or above: what the
    teams build against comes under another one."""
    blocks, approved = ["## " + spec.term("data", "approves")] if "approves" in given else [], False
    for key in spec.data_table()["opening"][slot]:
        key, optional = key.removesuffix("?"), key.endswith("?")
        value = given.get(key)
        if optional and value is None:
            continue
        if approved:
            blocks.append("## " + spec.term("data", "agreed"))
        approved = key == "approves"
        if key == "cost_cap_usd":
            value = say(spec, "budget") if value is None else say(spec, "usd", usd=value)
        blocks.append(value if key == "approves" else "- " + say(spec, "line", name=spec.term("data", key), value=literal(value) if key == "cost_cap_usd" else worded(
            spec, spec.data_table()["given"][slot][key], value)))
    return "\n\n".join(blocks)


# ------------------------------------------------------------- the table
def validate(spec):
    """Problems in orgspec/data.json: a type nothing reads, a key the field, an opening or kept takes from what has none."""
    table = spec.data_table()

    def known(kind):
        one = kind.removesuffix("?")
        if one.endswith("[]"):
            return known(one[:-2])
        names, _, each = one.partition(":")
        return bool(words(spec, names)) and known(each) if each else one in PLAIN or one in table["types"] or words(spec, one) is not None

    lists = [("types." + name, keys) for name, keys in table["types"].items() if isinstance(keys, dict)]
    lists += [("written_back", table["written_back"])]
    lists += [("%s.%s" % (group, name), keys) for group in ("file", "given", "field") for name, keys in table[group].items()]
    lines = []
    for where, keys in lists:
        group, _, name = where.partition(".")
        for key, kind in keys.items():
            if group == "field" and kind == "file":
                if key not in table["file"][name]:
                    lines.append("%s.%s: no such key in file.%s" % (where, key, name))
            elif not known(kind):
                lines.append("%s.%s: no such type: %s" % (where, key, kind))
            if group == "field" and key in table["kept"]:
                entry = table["file"][name].get(key, "") if kind == "file" else kind
                has = table["types"].get(entry.removesuffix("[]"), ())
                lines += ["kept.%s: no such key: %s" % (key, k) for k in table["kept"][key] if k not in has]
    for name, keys in table["opening"].items():
        kind = name.split(".")[0]
        has = (table["file"].get(kind) or table["given"].get(kind) or {}) | table["written_back"]
        lines += ["opening.%s: no such key: %s" % (name, key.removesuffix("?")) for key in keys if key.removesuffix("?") not in has]
    return ["orgspec/data.json: " + line for line in lines]
