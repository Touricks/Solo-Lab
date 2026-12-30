#!/usr/bin/env python3
"""Read the organisation rules of the solo-lab plugin.

    python3.12 -I scripts/orgspec.py check            # validate rules.json, contract.json, irreversible.json and data.json
    python3.12 -I scripts/orgspec.py show packages    # print one rendered section

orgspec/rules.json holds the rules with stable English identifiers; the names people
read live only in the term file (TERMS_FILE). Prose in rules.json may contain tokens such as
{pkg:request} or {data:cat.admin}; render() replaces them with the current names.
orgspec/contract.json holds what the plugin and a Feishu Project template agree on: the
slots scripts handle by meaning (class Contract).
orgspec/irreversible.json is the list of irreversible actions: each category, what it covers
and the criteria it meets. The options of a decision name its categories, by their identifiers. No hook reads it,
and nothing in it says how a command would be recognized (1.0.6).
orgspec/data.json is the table of what sessions write in the data file beside a draft; item_data.py reads it.
Python 3.9 standard library only.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import item_data
import pool          # the names of sessions are read in one place (standard library only: the hooks load it too)

PLUGIN_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORGSPEC_DIR = os.path.join(PLUGIN_ROOT, "orgspec")
TERMS_FILE = "terms.en.json"          # another language is another file: init and check take the name from here
TOKEN = re.compile(r"\{([a-z_]+):([a-z0-9_.]+)\}")
RANK_NUM = {word: rank for rank, word in pool.RANK_WORDS.items()}
# The dispatch graph's groups of edges (rules.json dispatch). assign is the hierarchy, and the roles a role
# opens and hands work to are read from it alone (dispatch_targets); direct holds the edges beside it: a coordinator to
# the coordinator of another sequence (cross-team request, 1.0.12: until then every such message went through the entry). 1.2.0: a task session
# hands no work to another task session.
# 1.1.0: a sequence has two ranks: its lead, coordinator, and its members, task session. The PMO's lead is the entry; its members are
# two fixed roles, the router and the scribe, and they are named in the graph: a rank there stands for
# the sequences' own roles only.
DISPATCH_GROUPS = ("assign", "direct")
RANKS = ("task", "coordinator")
LEAD, MEMBER = 1, 0
ENTRY, ROUTER, SCRIBE = "pmo-coordinator", "pmo-router", "pmo-scribe"


def edge_groups(rule):
    """The groups of edges a message kind travels along: one name or a list of them."""
    along = rule.get("along")
    return [along] if isinstance(along, str) else list(along or [])


class OrgSpecError(Exception):
    pass


def _load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        raise OrgSpecError("%s cannot be read: %s" % (path, e))


def md_table(headers, rows):
    def cell(v):
        return str(v).replace("|", "¦").replace("\n", "<br>")
    lines = ["| %s |" % " | ".join(headers), "| %s |" % " | ".join("---" for _ in headers)]
    lines += ["| %s |" % " | ".join(cell(c) for c in r) for r in rows]
    return "\n".join(lines)


class OrgSpec:
    def __init__(self, rules_path=None, terms_path=None, irreversible_path=None, data_path=None):
        self.rules_path = rules_path or os.path.join(ORGSPEC_DIR, "rules.json")
        self.terms_path = terms_path or os.path.join(ORGSPEC_DIR, TERMS_FILE)
        self.irreversible_path = irreversible_path or os.path.join(ORGSPEC_DIR, "irreversible.json")
        self.rules = _load(self.rules_path)
        self.terms = _load(self.terms_path)
        self._irreversible = None                  # read when first needed: only decision packages use it
        self.data_path = data_path or os.path.join(ORGSPEC_DIR, "data.json")
        self._data = None

    # ---------------------------------------------------------------- names
    def term(self, group, key):
        """A name by its identifier. A nested one has dots: cat.admin of the group data. One of the group said is a
        list, every way the researcher types the word: a text that asks him to type it shows the first."""
        name = self.terms.get(group)
        for part in str(key).split("."):
            name = name.get(part) if isinstance(name, dict) else None
        if name is None or isinstance(name, dict):
            raise OrgSpecError("the terms have no %s:%s" % (group, key))
        return name

    def render(self, value):
        if isinstance(value, list):
            return [self.render(v) for v in value]
        if not isinstance(value, str):
            return value
        return TOKEN.sub(lambda m: self.term(m.group(1), m.group(2)), value)

    def pkg(self, pid):
        return self.term("pkg", pid)

    def message_names(self):
        """{kind: name} of the message headings a script reads: the kinds the dispatch graph lists."""
        return {kind: name for kind, name in self.terms["msg"].items() if kind in self.rules["dispatch"]["kinds"]}

    # ------------------------------------------------------------ sequences
    def sequences(self):
        """[(id, Chinese name, abbreviation)] in rule order."""
        return [(s["id"], self.term("seq", s["id"]), s["abbrev"]) for s in self.rules["sequences"]]

    def lead(self, seq):
        """The session name of a team's coordinator, Comms-coordinator; "" when seq is no team."""
        return next(("%s-%s" % (abbrev, pool.RANK_WORDS[LEAD]) for s, _, abbrev in self.sequences() if s == seq), "")

    def node_keys(self):
        """The knowledge-base node skeleton as keys: the top-level nodes. What belongs to a project task has nodes of its own under it (task_nodes)."""
        return list(self.rules["docs_tree"]["nodes"])

    @staticmethod
    def role_name(seq, rank):
        """The agent name of a sequence and rank: <seq>-coordinator for its lead, <seq>-task for its members. The PMO's task session
        here is its scribe; its router, a task session too, goes by its own name (roles_of)."""
        if seq == "pmo" and rank == MEMBER:
            return SCRIBE
        return pool.role_id(seq, rank)

    @staticmethod
    def roles_of(seq):
        """[(role, rank)] of a sequence, its lead first; the PMO's are the entry, the router and the scribe."""
        if seq == "pmo":
            return [(ENTRY, LEAD), (ROUTER, MEMBER), (SCRIBE, MEMBER)]
        return [(pool.role_id(seq, rank), rank) for rank in (LEAD, MEMBER)]

    def ranks_of(self, seq):
        """The ranks a sequence has, highest first: [1, 0]."""
        s = next(x for x in self.rules["sequences"] if x["id"] == seq)
        return sorted((RANK_NUM[r] for r in s["ranks"]), reverse=True)

    def _edge_targets(self, role, seq, rank, edges, seqs):
        out = []
        own = role == pool.role_id(seq, rank)          # the router and the scribe go by their names, not by a rank
        for e in edges:
            src = e["from"]
            if src != role and not (own and src == pool.RANK_WORDS[rank]):
                continue
            to, scope = e["to"], e.get("scope")
            if to in RANK_NUM:
                r = RANK_NUM[to]
                for s in seqs:
                    if (scope == "same_sequence" and s != seq) or (scope == "other_sequences" and s == seq):
                        continue
                    name = self.role_name(s, r)
                    if name == pool.role_id(s, r) and name not in out:
                        out.append(name)
            elif to not in out:
                out.append(to)
        return out

    def dispatch_targets(self, role, seq, rank, seqs):
        """Whom a role dispatches work to: the assign edges of the dispatch graph in rules.json."""
        return self._edge_targets(role, seq, rank, self.rules["dispatch"]["assign"], seqs)

    def dispatch_table(self):
        """The dispatch graph as text for .solo-lab/org/org.md: who assigns work to whom, and the message kinds."""
        d = self.rules["dispatch"]
        rank_cn = {"task": "task session", "coordinator": "coordinator"}

        def end(x):
            if x in rank_cn:
                return "every " + rank_cn[x]
            seq, _, rank = x.rpartition("-")
            names = {role: "%s task session (%s)" % (self.term("seq", "pmo"), self.term("role", slot)) for role, slot in ((ROUTER, "router"), (SCRIBE, "scribe"))}
            return names.get(x) or "%s %s" % (self.term("seq", seq), rank_cn.get(rank, rank))
        scope = {"same_sequence": "the same team", "other_sequences": "another team", None: ""}
        rows = [[end(e["from"]), end(e["to"]), scope[e.get("scope")] + (" (%s)" % e["note"] if e.get("note") else "")]
                for group in DISPATCH_GROUPS for e in d.get(group, [])]
        kinds = []
        for kind, rule in d["kinds"].items():
            if rule.get("how"):
                how = rule["how"]
            elif rule.get("along"):
                how = "along the assignment" + (" in reverse (delivers to the one that assigned it)" if rule.get("reverse") else "")
            elif rule.get("to"):
                how = "any session to %s" % end(rule["to"])
            elif rule.get("from"):
                how = "%s to any session" % end(rule["from"])
            else:
                how = "no limit"
            kinds.append([self.term("msg", kind), how])
        return "\n".join([md_table(["Assigns", "Takes it on", "Scope"], rows), "",
                          md_table(["Message", "Direction"], kinds), "",
                          d.get("note", "")])

    def sequence(self, sid):
        for s in self.rules["sequences"]:
            if s["id"] == sid:
                break
        else:
            raise OrgSpecError("unknown team: %s" % sid)
        cn = self.term("seq", sid)
        ranks = {}
        for rid, row in s["ranks"].items():
            outputs, core, member = self._outputs(row["outputs"])
            ranks[RANK_NUM[rid]] = {"label": row["label"], "given": self.render(row["given"]), "outputs": outputs,
                                   "core_outputs": core, "to_member": member, "escalate": self.render(row["escalate"])}
        if set(s["ranks"]) != set(RANKS) or (sid == "pmo") != ("router" in s):
            raise OrgSpecError("the ranks of the %s team are not %s" % (cn, "the three rows entry, router and scribe" if sid == "pmo" else "the two rows task session and coordinator"))
        rows = {role: ranks[rank] for role, rank in self.roles_of(sid)}
        if sid == "pmo":                        # the router's row stands beside the two ranks
            row = s["router"]
            tell = self.to_entry()
            outputs = self.render(row["outputs"])
            outputs.insert(1, "To the entry: only what one of these words names, in the line `Why:` of the message. %s. These go into the status block and not to the entry: %s" % (
                tell["list"], ", ".join(tell["exceptions"])))
            rows[ROUTER] = {"label": row["label"], "given": self.render(row["given"]),
                            "outputs": outputs, "escalate": self.render(row["escalate"])}
        return {"id": sid, "cn": cn, "abbrev": s["abbrev"], "title": s["title"],
                "heading": "Team setup - %s: %s" % (cn, s["title"]), "focus": self.render(s["focus"]),
                "intro": self.render(s["intro"]), "core": self.render(s["core"]), "on_demand": {k: self.render(v) for k, v in (s.get("on_demand") or {}).items()}, "ranks": ranks, "roles": rows, "notes": self.render(s.get("notes") or ""),
                "plan": self.render(s.get("plan") or "")}

    def _outputs(self, items):
        """A rank's outputs: the whole of each (.solo-lab/org/org.md), what a role's text keeps of each, and the package for
        the sequence's task session. 1.1.8: that one is written as {core, detail}; the role text keeps the core and reads the
        detail when it writes the package, so nothing depends on where a sentence ends."""
        whole, core, member = [], [], None
        for item in items:
            if isinstance(item, dict):
                member = {"core": self.render(item["core"]), "detail": self.render(item["detail"])}
                whole.append("%s. %s" % (member["core"], member["detail"]))
                core.append(member["core"])
            else:
                whole.append(self.render(item))
                core.append(whole[-1])
        return whole, core, member

    def to_entry(self):
        """What the router sends the entry: only what is for the researcher, or work of the entry itself, each under one word
        that its message names in the line `Why:` (the researcher, 2026-12-29). The exceptions go into the status block. The
        router's text, its row in .solo-lab/org/org.md, the entry's text and the hook that checks the line are made from this one list."""
        t = next(s for s in self.rules["sequences"] if s["id"] == "pmo")["router"]["to_entry"]
        why = {w["word"]: self.render(w["when"]) for w in t["why"]}
        return {"why": why, "list": "; ".join("`%s`: %s" % pair for pair in why.items()),
                "exceptions": self.render(t["exceptions"] + t["cross_exceptions"]), "cross": self.render(t["cross_exceptions"])}

    # ------------------------------------------------------- whole-org text
    def rank_rows(self):
        return {RANK_NUM[r["id"]]: r for r in self.rules["ranks"]}

    def rank_table(self):
        rows = [[self.term("rank", r["id"]), r["given"], r["outputs"], r["context"], r["escalate"]]
                for r in self.rules["ranks"]]
        return md_table(["Rank", "Context it is given", "What it produces", "How it keeps its context", "When it reports up"], rows)

    def general_rules(self):
        return [(g["head"], self.render(g["body"])) for g in self.rules["general_rules"]]

    def general_rules_heads(self):
        return [h for h, _ in self.general_rules()]

    def handoff_rules(self):
        return "\n".join("- " + self.render(r) for r in self.rules["handoff_rules"])

    def signoff_items(self):
        return "\n".join("- " + i for i in self.rules["only_humans"])

    def lines(self, roles):
        """rules.json `lines`: which kind of work goes to which role, and by which skill. Only the lines of the given roles: a
        sequence the project has not enabled has none."""
        return [line for line in self.rules["lines"] if line["role"] in roles]

    def lines_table(self, sessions):
        """The lines as CLAUDE.md shows them; sessions is {role: session name} of the roles the project has."""
        return md_table(["What it is about", "Session", "Skill"],
                        [[self.render(line["need"]), "`%s`" % sessions[line["role"]], ", ".join("`solo-lab:%s`" % s for s in line["skills"])]
                         for line in self.lines(sessions)])

    def task_rules(self):
        """How a project task moves: who advances a step, the freeze, roll-backs, the two flows."""
        return "\n".join("- " + self.render(r) for r in self.rules["task_rules"])

    def unchecked_table(self):
        """What only the text of a document says, which no script reads: who looks at it, and when at the latest."""
        return md_table(["What to look at", "Who", "At the latest"],
                        [[self.render(r[key]) for key in ("what", "who", "by")] for r in self.rules["unchecked"]])

    def sequence_overview(self):
        return md_table(["Team", "What it concentrates on"], [[self.term("seq", s["id"]), self.render(s["focus"])]
                                          for s in self.rules["sequences"]])

    def package_table(self):
        rows = [[self.pkg(p["id"]), self.render(p["direction"]), self.render(p["receiver_action"]),
                 self.render(p["focus"]), self.render(p["not_write"])] for p in self.rules["packages"]]
        return md_table(["Package", "Direction", "What the receiver does", "What it is mainly about", "What not to write"], rows)

    def relation_matrix(self):
        rels = [r["id"] for r in self.rules["relations"]]
        heads = ["What the sender settles"] + ["%s (%s)" % (self.term("rel", r), self._rel_dir(r)) for r in rels]
        rows = [[m["item"]] + [m[r] for r in rels] for m in self.rules["relation_matrix"]]
        return md_table(heads, rows)

    def _rel_dir(self, rid):
        r = next(x for x in self.rules["relations"] if x["id"] == rid)
        a, b = self.term("rank", r["from_rank"]), self.term("rank", r["to_rank"])
        return "%s → %s" % (a, b) if r["same_sequence"] else "%s → another team's %s" % (a, b)

    def package_routes(self):
        rows = []
        for r in self.rules["package_routes"]:
            name = self.pkg(r["pkg"]) + (" (%s)" % self.term("rel", r["rel"]) if r.get("rel") else "")
            rows.append([name, r["from"], r["to"], r["via"]])
        return md_table(["Package", "Sender", "Receiver", "How it gets there"], rows)

    def routing_table(self):
        rows = [[r["id"], self.render(r["when"]), self.render(r["test"]), self.render(r["detail"])] for r in self.rules["routing"]]
        return md_table(["No.", "What comes in", "How to tell", "What to do"], rows)

    # --------------------------------------------------------------- feishu
    def work_items(self):
        return self.rules["feishu"]["work_items"]

    def work_item(self, wid):
        for w in self.work_items():
            if w["id"] == wid:
                return w
        raise OrgSpecError("unknown work item type: %s" % wid)

    def field_name(self, fid):
        return self.term("field", fid)

    def work_items_table(self):
        rows = []
        for w in self.work_items():
            replies = ", ".join(self.pkg(p) for p in w.get("replies", [])) or "none"
            who = {"researcher": self.term("role", "researcher"), "pmo-scribe": self.term("role", "scribe")}.get(
                w.get("created_by"), w.get("created_by"))
            rows.append([self.term("wi", w["id"]), self.render(w["main_doc"]), replies, who])
        return md_table(["Work item type", "Main doc", "Answers that hang under it", "Who creates it"], rows)

    def docs_tree(self):
        """Where the documents of a project are, a row for each kind, from the two lists of nodes and the placement table."""
        t, listed = self.rules["docs_tree"], lambda group, keys: ", ".join("“%s”" % self.term(group, n) for n in keys)
        node, top = lambda n: "“%s”" % self.term("task_node", n), lambda n: "“%s”, at the top" % self.term("node", n)
        sheets = list(dict.fromkeys(self.terms["data"]["sheet"].values()))
        rows = [[" or ".join(sheets), top("project_task")]]
        for pid, home in t["task_placement"]["package"].items():
            rows.append([self.pkg(pid), "%s, under the request that it answers" % node(home) if pid == "delivery" else node(home)])
        rows.append([self.term("page_kind", "brief"), node(self.task_node("brief"))])
        rows += [["“%s” of a project task" % self.field_name(slot), node(home)] for slot, home in t["task_placement"]["field"].items()]
        rows += [[self.term("page_kind", "process" if kind == "default" else kind), node(home)] for kind, home in t["task_placement"]["page"].items()]
        rows += [["Background of a %s" % self.term("wi", "todo"), top("todo") + ". It stays there"], ["Lesson", top("lessons")]]
        return "\n".join([
            "The knowledge space of a project has %d nodes at the top: %s." % (len(t["nodes"]), listed("node", t["nodes"])), "",
            "Each project task has %d of its own under its main document: %s." % (len(t["task_nodes"]), listed("task_node", t["task_nodes"])), "",
            "A session puts its documents up itself, and the script picks the place:", "", md_table(["Document", "Under"], rows), "",
            *("- " + self.render(t[key]) for key in ("brief", "lessons", "archive", "granularity"))])

    def task_node(self, column, what="default"):
        """The node under a project task that a document goes in, from the placement table (docs_tree.task_placement): a
        package by its id, a quick decision (brief) by its column alone, a field's document by the slot, a page by its
        kind. None when the table has no row for it."""
        row = self.rules["docs_tree"]["task_placement"][column]
        return row.get(what) if isinstance(row, dict) else row

    # --------------------------------------------------------- irreversible
    def irreversible(self):
        """orgspec/irreversible.json: the criteria and the categories of irreversible actions."""
        if self._irreversible is None:
            self._irreversible = _load(self.irreversible_path)
        return self._irreversible

    def irreversible_categories(self):
        return list(self.irreversible().get("categories") or [])

    def criteria(self):
        """The criteria by number, the threshold of 1 and 4 filled in (1.2.0: what undoing costs, its numbers in the list)."""
        irr = self.irreversible()
        return {k: v.format(**(irr.get("threshold") or {})) for k, v in (irr.get("criteria") or {}).items()}

    # No hook checks the list (1.0.6): the rule stands on its own.
    IRREVERSIBLE_RULE = ("What is on the list is done only once the researcher has approved a decision that covers it: in an ordinary decision the option they picked lists it; "
                         "a decision that only asks to approve or not covers what the documents under approval list. While a decision waits, nobody does what it puts on hold. "
                         "No hook stops these commands or freezes them for a decision that waits; whether one may run is up to the permission check of the session. "
                         "Both rules hold all the same, and every session keeps to them by itself. The check of the data file refuses a package that calls itself reversible "
                         "when one of its options lists a category; a category under criteria 1 and 4 alone goes by the cost to undo. What is irreversible always waits for the researcher.")

    def irreversible_table(self):
        """The list as a table; the first column is what `irreversible` of an option in a data file says."""
        rows = []
        for c in self.irreversible_categories():
            crit = ", ".join(str(n) for n in c["criteria"]) + (" (%s)" % c["criteria_note"] if c.get("criteria_note") else "")
            rows.append(["`%s`" % c["id"], c["name"], c["covers"], crit])
        return md_table(["In the data file", "Category", "What it covers", "Criteria"], rows)

    def irreversible_section(self):
        """The body of .solo-lab/org/org.md's section on irreversible actions: the criteria, the list and the rule
        that goes with it."""
        irr = self.irreversible()
        lines = ["Whether a thing can be undone is judged by the author of the decision package by the criteria below: when any of them applies it is irreversible and always waits for the researcher; when none applies it is reversible, "
                 "and a decision package whose default action names an option is carried out by it as it is registered, and the researcher can overturn it afterwards. The list below the criteria is the minimum that has to be called irreversible; for anything else the author judges by the criteria.", ""]
        lines += ["%s. %s." % (k, v) for k, v in sorted(self.criteria().items())]
        lines += ["", ("Criteria 1 and 4 go by the cost to undo: when undoing costs more than {usd} US dollars, or needs more than {hours} hours of machine time run again, it is irreversible; exactly {usd} US dollars or "
                       "exactly {hours} hours counts as reversible. Before the cost to undo is estimated, one smoke test may be run for data, at most {minutes} minutes and within {smoke_usd} US dollars; "
                       "what still cannot be estimated after that is irreversible and waits for the approval of the researcher.").format(
                          smoke_usd=irr["smoke"]["usd"], minutes=irr["smoke"]["minutes"], **irr["threshold"])]
        lines += ["", self.irreversible_table(), "", self.IRREVERSIBLE_RULE]
        return "\n".join(lines)

    def validate_irreversible(self):
        """Problems in orgspec/irreversible.json, each prefixed with “irreversible actions: ”."""
        try:
            irr = self.irreversible()
        except OrgSpecError as e:
            return [str(e)]
        problems = []
        crit = irr.get("criteria") or {}
        if sorted(crit) != [str(n) for n in range(1, len(crit) + 1)] or not crit:
            problems.append("criteria has to number its criteria from 1 up without a gap")
        for group, keys in (("threshold", ("usd", "hours")), ("smoke", ("minutes", "usd"))):
            for key in keys:
                v = (irr.get(group) or {}).get(key)
                if isinstance(v, bool) or not isinstance(v, (int, float)) or v <= 0:
                    problems.append("threshold and smoke take positive numbers: %s" % key)
        if any(str(n) not in crit for n in (irr.get("threshold") or {}).get("criteria") or []):
            problems.append("threshold.criteria has to name criteria that criteria has")
        cats = irr.get("categories")
        if not isinstance(cats, list) or not cats:
            return ["irreversible actions: there is no category"]
        ids, names = set(), set()
        for c in cats:
            cid, name = c.get("id"), c.get("name")
            where = name or cid or "?"
            if not isinstance(cid, str) or not re.fullmatch(r"[a-z][a-z_]*", cid) or cid in ids:
                problems.append("%s: id has to be an identifier of its own, in small letters" % where)
            if not isinstance(name, str) or not name.strip() or re.search(r"[\uff1a:\uff1b;]", name) or name in names:
                problems.append("%s: name has to be a name of its own, without a colon or a semicolon (a package separates the category from what limits it with them)" % where)
            ids.add(cid)
            names.add(name)
            if not isinstance(c.get("covers"), str) or not c["covers"].strip():
                problems.append("%s: covers is missing" % where)
            if not c.get("criteria") or any(str(n) not in crit for n in c.get("criteria") or []):
                problems.append("%s: criteria has to name criteria that criteria has" % where)
        return ["irreversible actions: " + p for p in problems]

    def data_table(self):
        """orgspec/data.json: the keys of the data files, their types, the field and the openings (item_data.py)."""
        if self._data is None:
            self._data = _load(self.data_path)
            self._data["types"]["standing"] = self.rules["docs_tree"]["standing"]
        return self._data

    # ----------------------------------------------------------- validation
    def validate(self):
        problems = []

        def walk(v, where):
            if isinstance(v, dict):
                for k, x in v.items():
                    walk(x, "%s.%s" % (where, k))
            elif isinstance(v, list):
                for i, x in enumerate(v):
                    walk(x, "%s[%d]" % (where, i))
            elif isinstance(v, str):
                for m in TOKEN.finditer(v):
                    try:
                        self.term(*m.groups())
                    except OrgSpecError:
                        problems.append("%s: the terms have no %s" % (where, m.group(0)))
        walk(self.rules, "rules")
        if [r["id"] for r in self.rules["ranks"]] != list(RANKS):
            problems.append("ranks has to be task, coordinator, in this order")
        for s in self.rules["sequences"]:
            if s["id"] not in self.terms["seq"] or s["id"] not in self.terms["abbrev"]:
                problems.append("the team %s has no name or no abbreviation" % s["id"])
            if self.terms["abbrev"].get(s["id"]) != s["abbrev"]:
                problems.append("the abbreviation of the team %s is not the one of the terms" % s["id"])
            if set(s["ranks"]) != set(RANKS) or (s["id"] == "pmo") != ("router" in s):
                problems.append("the ranks of the team %s have to be task and coordinator%s" % (s["id"], ", with a router line beside them" if s["id"] == "pmo" else ""))
            if s["id"] != "pmo" and not (s.get("plan") or "").strip():
                problems.append("the team %s does not say what its plan covers (plan)" % s["id"])
        pids = [p["id"] for p in self.rules["packages"]]
        if sorted(pids) != sorted(self.terms["pkg"]):
            problems.append("the identifiers of the packages do not match the terms: %s" % pids)
        for p in self.rules["packages"]:
            if p.get("answers") and p["answers"] not in pids:
                problems.append("%s answers the package %s, which does not exist" % (p["id"], p["answers"]))
            if not template_path(p["template"]):
                problems.append("%s: its template %s is not found" % (p["id"], p["template"]))
        ids = [r["id"] for r in self.rules["routing"]]
        if len(ids) != len(set(ids)):
            problems.append("the routing table uses a number twice")
        for w in self.work_items():
            if w["id"] not in self.terms["wi"]:
                problems.append("the work item type %s has no name" % w["id"])
            for pid in w.get("packages", []) + w.get("replies", []):
                if pid not in pids:
                    problems.append("the work item type %s uses the package %s, which does not exist" % (w["id"], pid))
        tree = self.rules["docs_tree"]
        for n in tree["nodes"]:
            if n not in self.terms["node"]:
                problems.append("the knowledge base node %s has no name" % n)
        for n in tree["standing"]:
            if n not in tree["nodes"] or not template_path(n + ".md"):
                problems.append("docs_tree.standing names %s, which has to be one of docs_tree.nodes and to have a template %s.md" % (n, n))
        for column, rows in tree["task_placement"].items():
            for what, node in rows.items() if isinstance(rows, dict) else [("", rows)]:
                if node not in tree["task_nodes"]:
                    problems.append("docs_tree.task_placement puts %s in %s, which is not one of docs_tree.task_nodes"
                                    % (".".join(filter(None, (column, what))), node))
        d = self.rules.get("dispatch") or {}
        roles = {role for x in self.rules["sequences"] for role, _ in self.roles_of(x["id"])}
        ends = roles | set(RANKS)
        for group in DISPATCH_GROUPS:
            for e in d.get(group, []):
                for end in (e.get("from"), e.get("to")):
                    if end not in ends:
                        problems.append("dispatch.%s has %s, which is no role and no rank" % (group, end))
                if e.get("scope") not in (None, "same_sequence", "other_sequences"):
                    problems.append("the scope of dispatch.%s can only be same_sequence or other_sequences" % group)
        skills = os.path.join(os.path.dirname(ORGSPEC_DIR), "skills")          # a project's copy of the rules has none beside it
        for line in self.rules["lines"]:
            if line["role"] not in roles:
                problems.append("lines.%s names %s, which is no role" % (line["id"], line["role"]))
            for skill in line["skills"] if os.path.isdir(skills) else ():
                if not os.path.isfile(os.path.join(skills, skill, "SKILL.md")):
                    problems.append("lines.%s names the skill %s, which has no folder" % (line["id"], skill))
        for kind, rule in (d.get("kinds") or {}).items():
            if kind not in self.terms.get("msg", {}):
                problems.append("the message kind %s has no name (msg in the terms)" % kind)
            for key in ("to", "from"):
                if rule.get(key) and rule[key] not in roles:
                    problems.append("dispatch.kinds.%s has a %s that is no role: %s" % (kind, key, rule[key]))
            for group in edge_groups(rule):
                if group not in d:
                    problems.append("dispatch.kinds.%s goes along %s, which does not exist" % (kind, group))
        if not d.get("kinds"):
            problems.append("the rules have no dispatch")
        return problems + self.validate_irreversible() + item_data.validate(self)


# -------------------------------------------------------------- contract
FIELD_KINDS = ("select", "multi_select", "text", "multi_text", "date", "link", "number", "bool", "user")


def option_groups(field):
    """The groups of the terms a select slot's options come from: its options are one group ({group, ids}), or
    a list of them (1.2.0: From is the seven sequences and Researcher); [] for a slot whose options scripts do not use."""
    opt = field.get("options")
    return [] if not opt else opt if isinstance(opt, list) else [opt]


class Contract:
    """orgspec/contract.json: the slots scripts handle by meaning.

    A slot is a type, field, role or state the scripts must find in a space: the main-line
    type, the field that holds the main document, the role that signs, the state that means
    archived. Which object of a space fills a slot is the project's binding (.solo-lab/feishu/ids.json).
    Flows, nodes and forms are not here: they stay in the space and are read at run time.
    """

    KINDS = ("fields", "roles", "states")

    def __init__(self, spec, path=None):
        self.spec = spec
        self.path = path or os.path.join(ORGSPEC_DIR, "contract.json")
        self.data = _load(self.path)

    @property
    def version(self):
        return self.data["contract_version"]

    @property
    def flow(self):
        return self.data["flow"]

    @property
    def template(self):
        """The reference template a project space is made from: {name, version, url}."""
        return self.data.get("template") or {}

    def types(self):
        return list(self.data["types"])

    def main_line(self):
        return next(t for t, d in self.data["types"].items() if d.get("main_line"))

    def slots(self, wid, kind):
        """The field, role or state slots a type must fill."""
        return list(self.data["types"][wid][kind])

    def types_with(self, kind, slot):
        return [t for t in self.types() if slot in self.data["types"][t][kind]]

    def field(self, slot):
        return self.data["fields"][slot]

    def signatures(self):
        """Field slots that hold the ID of the decision that signed a step."""
        return [s for s, d in self.data["fields"].items() if d.get("signature")]

    def role(self, slot):
        return self.data["roles"][slot]

    def state_flow(self, wid):
        """What a type that is a state flow says of its states (1.1.6: researcher to-do, the space's built-in issue type,
        which has no nodes and no scribe): {states: {slot: state id}, resolve_via, reopen_to}. None for a
        type that is a node flow, as the other five are."""
        return (self.data["types"].get(wid) or {}).get("state_flow")

    def space_type(self, wid):
        """The system identifier a type has in a space when it is not the slot's own: a built-in type."""
        return (self.data["types"].get(wid) or {}).get("space_type") or wid

    def role_id(self, wid, slot):
        """The id a role slot has in a space when it is not the slot's own: a role a built-in type came with."""
        return (self.data["types"][wid].get("role_ids") or {}).get(slot) or slot

    def name(self, kind, slot, wid=None):
        """The name a slot goes by in the reference template; binding tries it first. A field slot may go by
        another name on one type (wid): researcher to-do calls its sender by another name."""
        if kind == "types":
            return self.spec.term("wi", slot)
        if kind == "fields":
            return (self.spec.terms["wi_field"].get(wid) or {}).get(slot) or self.spec.term("field", slot)
        if kind == "states":
            return self.spec.term("state", slot)
        who = (self.data["roles"].get(slot) or {}).get("who")
        return self.spec.term("seq" if who == "sequence" else "role", slot)

    def names(self, kind, slot):
        """Every name binding by name accepts for a slot: the reference template's. Only the latest template is
        supported (the researcher, 2026-11-23); a space made from an older one is changed or made again."""
        return [self.name(kind, slot)]

    def options(self, slot):
        """{identifier: name} of the options scripts write or compare for a select slot, group after group; {} when
        they use none."""
        names = {}
        for opt in option_groups(self.field(slot)):
            group = self.spec.terms[opt["group"]]
            names.update({i: group[i] for i in opt.get("ids", group)})
        return names

    def option_names(self, slot):
        return list(self.options(slot).values())

    def validate(self):
        problems = []
        d, terms = self.data, self.spec.terms
        if not isinstance(d.get("contract_version"), int) or d["contract_version"] < 1:
            problems.append("contract_version has to be a whole number above zero")
        mains = [t for t, x in d["types"].items() if x.get("main_line")]
        if len(mains) != 1:
            problems.append("the contract has to have exactly one main-line type (main_line)")
        for slot, f in d["fields"].items():
            if slot not in terms["field"]:
                problems.append("the field slot %s has no name" % slot)
            if f.get("type") not in FIELD_KINDS:
                problems.append("the field slot %s has the type %s, which is not known" % (slot, f.get("type")))
            if any(opt.get("group") not in terms or any(i not in terms[opt["group"]] for i in opt.get("ids", []))
                   for opt in option_groups(f)):
                problems.append("the options of the field slot %s are not in the terms" % slot)
            if not self.types_with("fields", slot):
                problems.append("no type uses the field slot %s" % slot)
        for slot, r in d["roles"].items():
            if r.get("who") not in ("sequence", "field", "roster", "researcher", "scribe"):
                problems.append("who of the role slot %s can only be sequence, field, roster, researcher or scribe" % slot)
            if slot not in terms["seq" if r.get("who") == "sequence" else "role"]:
                problems.append("the role slot %s has no name" % slot)
            if r.get("who") == "field":
                for wid in self.types_with("roles", slot):
                    if (r.get("field") or {}).get(wid) not in d["types"][wid]["fields"]:
                        problems.append("the role slot %s has to name, for %s, a field slot of that type" % (slot, wid))
        for wid, t in d["types"].items():
            if wid not in terms["wi"]:
                problems.append("the type slot %s has no name" % wid)
            for kind, known in (("fields", d["fields"]), ("roles", d["roles"]), ("states", terms.get("state", {}))):
                for slot in t.get(kind, []):
                    if slot not in known:
                        problems.append("%s: its %s have the slot %s, which is not defined" % (wid, kind, slot))
        flow = d.get("flow") or {}
        arch, freeze = flow.get("archive_node") or {}, flow.get("freeze") or {}
        for wid, t in d["types"].items():
            sf = t.get("state_flow")
            if sf is not None:                         # a state flow has no nodes: no archive node, no scribe
                ids = sf.get("states") or {}
                if sorted(ids) != sorted(t.get("states", [])) or not all(isinstance(v, str) and v for v in ids.values()):
                    problems.append("%s is a state flow: state_flow.states has to give an identifier for each of its state slots" % wid)
                if not isinstance(sf.get("resolve_via"), list) or not isinstance(sf.get("reopen_to"), str):
                    problems.append("the state_flow of %s has to have resolve_via (a list) and reopen_to" % wid)
                continue
            if arch.get("role") not in t.get("roles", []) or arch.get("state") not in t.get("states", []):
                problems.append("%s has to have the role slot %s and the state slot %s of the archive step" % (wid, arch.get("role"), arch.get("state")))
        main = d["types"][mains[0]] if len(mains) == 1 else None
        if main and (freeze.get("sealed_by") not in self.signatures() or freeze.get("sealed_by") not in main["fields"]
                     or freeze.get("checked_before") not in main["fields"]):
            problems.append("a field slot the freeze check names is not on the main-line type, or sealed_by is not the sign-off field")
        # 1.2.0: the slots the signature freezes.
        if main:
            listed = freeze.get("fields") or []
            for i, slot in enumerate(listed):
                if slot in listed[:i]:
                    problems.append("the freeze list has %s twice" % slot)
                elif slot in self.signatures():
                    problems.append("the freeze list has %s, which is the sign-off field" % slot)
                elif slot not in main["fields"]:
                    problems.append("the freeze list has %s, which is no field slot of the main-line type" % slot)
            if not listed:
                problems.append("freeze.fields has to list the field slots the sign-off freezes")
            # 1.3.0: what the steps of the General flow are known by, and the roles its task names on a roster of its own.
            relay = flow.get("relay") or {}
            for slot in [relay.get("spec"), *(relay.get("plan") or [None]), relay.get("outcome")]:
                if slot not in main["fields"] or (d["fields"].get(slot) or {}).get("type") != "link":
                    problems.append("flow.relay names %s, which is not a link field slot of the main-line type" % slot)
            roster = relay.get("roster") or []
            if sorted(roster) != sorted(s for s, r in d["roles"].items() if r.get("who") == "roster") \
                    or any(self.types_with("roles", slot) != mains for slot in roster):
                problems.append("flow.relay.roster has to list every role slot whose who is roster, and only the main-line type has them")
            apart = relay.get("apart") or []
            if len(apart) != 2 or len(set(apart)) != 2 or not set(apart) <= set(roster):
                problems.append("flow.relay.apart has to name two roles of flow.relay.roster")
            # what several teams need to start on a general task together (ledger_core.start_lacks), given with the code spec and with the plan
            given, beside = self.spec.data_table()["given"], relay.get("beside") or {}
            if not set(relay.get("agreed") or [None]) <= set(given.get(relay.get("spec")) or ()):
                problems.append("flow.relay.agreed has to list keys that orgspec/data.json has under given.%s" % relay.get("spec"))
            if not beside or not set(beside) <= set(given.get((relay.get("plan") or [None])[0]) or ()) or not set(beside.values()) <= {s for s, _, _ in self.spec.sequences()}:
                problems.append("flow.relay.beside has to give a team to keys that orgspec/data.json has under given for the first field of flow.relay.plan")
            # 1.3.0: where a project task's documents go is said slot by slot, all but the main doc: the nodes hang under it.
            links = [slot for slot in main["fields"] if (d["fields"].get(slot) or {}).get("type") == "link"]
            placed = self.spec.rules["docs_tree"]["task_placement"]["field"]
            for slot in placed:
                if slot not in links:
                    problems.append("docs_tree.task_placement.field in rules.json has a row for %s, which is not a link field slot "
                                    "of the main-line type: take the row out" % slot)
            for slot in links:
                if slot not in placed and slot != "main_doc":
                    problems.append("docs_tree.task_placement.field in rules.json has no row for %s, a link field slot of the "
                                    "main-line type: add one that names the task node its documents go in" % slot)
        plan = flow.get("plan_gate") or {}
        held = d["types"].get(plan.get("type")) or {}
        if plan and (plan.get("field") not in held.get("fields", []) or plan.get("role") not in held.get("roles", [])
                     or (d["fields"].get(plan.get("field")) or {}).get("type") != "link"):
            problems.append("the plan gate names a type, a link field or a role slot that the contract does not have")
        for state in flow.get("closed", []):
            if state not in terms.get("state", {}):
                problems.append("closed has the state slot %s, which is not defined" % state)
        if sorted(d["types"]) != sorted(w["id"] for w in self.spec.work_items()):
            problems.append("the type slots do not match the types of feishu.work_items in the rules")
        return ["contract: " + x for x in problems]


# --------------------------------------------------------------- names
# What Feishu calls things is read from the term file, here and in the constants of the other scripts.
NAMES = OrgSpec()


def text(key, /, **parts):
    """A sentence scripts write into Feishu, from the group text of the term file, with its {names} filled in."""
    return NAMES.term("text", key).format(**parts)


# What a hand or an export may write in place of a character of the sentence.
LOOSE = {c: "[%s]" % pair for pair in (chr(0xff08) + "(", chr(0xff09) + ")", chr(0xff1a) + ":") for c in pair}          # the full-width one and the plain one


def text_re(key, /, **parts):
    """The regular expression that finds such a sentence again, white space aside; parts are the patterns of its {names}."""
    out = []
    for i, piece in enumerate(re.split(r"\{(\w+)\}", NAMES.term("text", key))):
        out += [parts[piece]] if i % 2 else [LOOSE.get(c, re.escape(c)) for c in piece if not c.isspace()]
    return r"\s*".join(out)


RESEARCHER = NAMES.term("role", "researcher")
NOTHING = "None"
STATUS, LOG = text("section.status"), text("section.log")     # the sections the scripts add to a main document
# What the messages about a roll-back call it, and the steps after it that are not done again.
# Who carries a decision out once it is decided: the researcher, or a session that answers for the matter (the researcher, 2026-11-16):
# a sequence's coordinator, the entry or the router. What a lower rank is to do the coordinator delegates with a request.
EXECUTOR_RANKS = "the coordinator of a team, the entry and the router"
WHO_EXECUTES = "write the name of the session that carries the decision out: the coordinator of a team, the entry or the router (most often the session that sends it). The name alone with nothing after it, such as Alg-coordinator"


def option_actions(option):
    """What of the list an option does, as its registration kept it."""
    return option.get("irreversible") or []


def read_executor(spec, value):
    """(who, None) when value names Researcher or a session that may carry a decision out, as `workitem.py confirm
    --executor` is given one, else (None, how to write it). A session's abbreviation names a sequence, case aside as the
    ledger compares names (the name comes back spelled with the sequence's abbreviation). The session is a sequence's coordinator,
    the entry (PMO-coordinator) or the router: a task session and the scribe are sent back with what to write instead."""
    value = (value or "").strip().rstrip(chr(0x3002) + ".")
    if value == RESEARCHER:
        return RESEARCHER, None
    named = pool.parse_name(value)                                   
    if not named:
        return None, WHO_EXECUTES
    head, rank, rest = named
    seq = next((cn, abbrev, sid) for sid, cn, abbrev in spec.sequences() if abbrev.lower() == head.lower())
    name = "%s-%s" % (seq[1], pool.RANK_WORDS[rank] if rest is None else rest)
    router, scribe = seq[2] == "pmo" and rest == "router", seq[2] == "pmo" and rest == "ledger"
    if rank != LEAD and not router:
        what = "the scribe" if scribe else "a %s of %s" % (pool.RANK_NAMES[rank], seq[0])
        return None, ("%s is %s: a decision is carried out only by %s. Name the coordinator that answers for the matter instead (such as %s-coordinator); what a task session is to do, that coordinator hands to it with a request package"
                      % (name, what, EXECUTOR_RANKS, seq[1]))
    return name, None


def executor_of(spec, value):
    """Who value names: Researcher, or a session that may carry a decision out, by name; None when it names neither, more than
    one, or a session of another rank (read_executor)."""
    return read_executor(spec, value)[0]


# Where the document templates are, and the example data files beside them: in the skills that write the documents, or all in
# one folder next to a deployed copy.
TEMPLATE_DIRS = tuple(os.path.join(PLUGIN_ROOT, *folder) for folder in (
    ("skills", "packages", "assets"), ("skills", "charter", "assets"), ("skills", "general-task", "assets"), ("templates",)))


def template_path(name):
    """Where a document template is, or an example data file; None when there is none. Every script that reads one finds it here."""
    return next((path for path in (os.path.join(folder, name) for folder in TEMPLATE_DIRS) if os.path.exists(path)), None)


def template_names():
    """The names of them all, templates and examples: init copies these into the project."""
    return sorted(name for folder in TEMPLATE_DIRS if os.path.isdir(folder)
                  for name in os.listdir(folder) if name.endswith((".md", ".json")))


def template_block(text):
    """Return the first ```markdown block of a template file."""
    m = re.search(r"```markdown\n(.*?)\n```", text, re.S)
    return m.group(1) if m else ""


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    spec = OrgSpec()
    if not argv or argv[0] == "check":
        problems = spec.validate() + Contract(spec).validate()
        for p in problems:
            print("Problem: " + p)
        print("Rules check: %s" % ("%d problems" % len(problems) if problems else "no problems"))
        return 1 if problems else 0
    if argv[0] == "show" and len(argv) > 1:
        fn = {"ranks": spec.rank_table, "packages": spec.package_table, "relations": spec.relation_matrix,
              "routes": spec.package_routes, "routing": spec.routing_table, "work-items": spec.work_items_table,
              "task-rules": spec.task_rules, "unchecked": spec.unchecked_table, "docs-tree": spec.docs_tree,
              "handoff": spec.handoff_rules, "overview": spec.sequence_overview,
              "irreversible": spec.irreversible_section}.get(argv[1])
        if not fn:
            print("What can be shown: ranks packages relations routes routing work-items task-rules unchecked docs-tree handoff overview irreversible; "
                  "the flows and the fields are in the Feishu space: use space.py show for them")
            return 2
        print(fn())
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
