#!/usr/bin/env python3
"""Write a document's new text back into Feishu block by block (1.1.11, problem 56).

Feishu is the source of truth. What the researcher edited on the web (changed) goes into the draft first, and the next
version goes back block by block: only the top-level blocks that changed are written (block_replace, block_insert_after,
block_delete). The document's history shows that change and nothing else, and the comments on the blocks that did not
change stay where they were.

The draft is held against the document as Feishu has it now, read twice: as Markdown, the form a draft is in,
and as XML with ids, whose top-level blocks (a heading, a paragraph, a list item, a table each) are what the
writes name. The two have to count the same blocks, headings and list items in the same places. When they do
not (a nested list, a table Feishu exports otherwise), the sections are compared instead, a heading and what
follows it up to the next heading, and a section that changed is replaced whole. When the headings do not line up
either, nothing is written: the caller says so.
Python 3.12 standard library only.
"""
import collections
import difflib
import html
import re
import xml.etree.ElementTree as ET

HEADING = re.compile(r"^(#{1,9})(?:[ \t]+(.*?))?[ \t]*$")        # an empty heading ("## ") is one too
# Indentation is spaces and tabs alone, as CommonMark has it: a paragraph a full-width space opens is no
# continuation of the list above it.
LIST_ITEM = re.compile(r"^([-*+]|\d+[.)])[ \t]+\S")
MARKER = re.compile(r"^[ \t]*([-*+]|\d+[.)])(?:[ \t]+|$)")      # an empty sub-item ("  -") is one too
FENCE = re.compile(r"^[ \t]*(`{3,}|~{3,})")
DIVIDER = re.compile(r"^[ \t]*([-*_])([ \t]*\1){2,}[ \t]*$")


def width(line):
    return len(line) - len(line.lstrip(" \t"))
TABLE_RULE = re.compile(r"\|?(\s*:?-+:?\s*\|)+\s*(:?-+:?\s*)?\|?")


# ------------------------------------------------------------- Markdown
def closes(line, fence):
    """Does line close a fence opened with fence (``` or ~~~, three or more)? Same character, at least as long,
    nothing after it."""
    m = FENCE.match(line)
    return bool(m) and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and not line.strip()[len(m.group(1)):].strip()


def md_blocks(text):
    """[(kind, text)] of Markdown's top-level blocks as Feishu makes them: heading, item (a list item with the
    lines indented under it, a fence among them, and lines that continue its paragraph), table, fence, quote,
    divider, para (lines up to a blank line or another block)."""
    blocks, cur, kind, fence, fence_at = [], [], None, None, 0

    def close():
        nonlocal cur, kind
        if cur:
            blocks.append((kind, "\n".join(cur).strip("\n")))
        cur, kind = [], None
    lines = (text or "").split("\n")
    for i, line in enumerate(lines):
        if fence and kind == "item" and line.strip() and width(line) < fence_at:
            fence = None                                             # the item ended, and the fence it held with it
        if fence:                                                    # inside a fence, of its own or of an item
            cur.append(line)
            if closes(line, fence):
                fence = None
                if kind == "fence":
                    close()
            continue
        if not line.strip():
            nxt = next((l for l in lines[i + 1:] if l.strip()), "")
            if kind == "item" and re.match(r"^[ \t]+\S", nxt):      # a paragraph or a list under the item
                cur.append("")
            else:
                close()
            continue
        indented = bool(width(line))
        opens = FENCE.match(line)
        if kind == "item" and indented:
            cur.append(line)
            fence, fence_at = (opens.group(1), width(line)) if opens else (None, 0)
        elif opens:
            close()
            kind, cur, fence = "fence", [line], opens.group(1)
        elif HEADING.match(line):
            close()
            blocks.append(("heading", line.strip()))
        elif DIVIDER.match(line):
            close()
            blocks.append(("divider", line.strip()))
        elif LIST_ITEM.match(line) and not indented:
            close()
            kind, cur = "item", [line]
        elif line.lstrip(" \t").startswith("|"):
            if kind != "table":
                close()
                kind = "table"
            cur.append(line)
        elif line.lstrip(" \t").startswith(">"):
            if kind != "quote":
                close()
                kind = "quote"
            cur.append(line)
        elif kind in ("para", "item", "quote"):                      # a line that goes on with the paragraph
            cur.append(line)
        else:                                                        # after a table, a heading, a divider or nothing
            close()
            kind, cur = "para", [line]
    close()
    return blocks


BARE_LINK = re.compile(r"\[(https?://[^\]\s]+)\]\(\1\)")              # what Feishu's export makes of an address that stands in a text (2026-12-25)


def unescaped(line):
    r"""A line without the backslash escapes Feishu's export adds (\_ \* \[ \< and the like), code spans left as they
    are: a backslash there is the character itself. An address that Feishu made a link of itself reads as it was written."""
    parts = re.split(r"(`+[^`]*`+)", line)
    return "".join(part if k % 2 else BARE_LINK.sub(r"\1", re.sub(r"\\([!-/:-@\[-`{-~])", r"\1", part)) for k, part in enumerate(parts))


def norm(text, kind=None):
    """A block's text with what makes no difference left out: spaces at the ends of lines, blank lines outside a
    fence, backslash escapes outside code (Feishu's export escapes _ * [ ] < and the like, a draft does not), the
    bullet of a list item ("-") and the number of an ordered one ("1.": Feishu numbers them itself), indentation in
    an item by level rather than width, the padding of table cells and the dashes and colons of a separator row.
    What nests a list, shapes code or breaks a paragraph stays."""
    lines = [line.rstrip() for line in text.split("\n")]
    if kind == "fence":
        return "\n".join(lines)
    if kind == "divider":
        return "---"
    if kind == "item":
        return item_norm(lines)
    out, fence = [], None
    for n, line in enumerate(lines):
        if fence:
            out.append(line)
            if closes(line, fence):
                fence = None
            continue
        opens = FENCE.match(line)
        if opens:
            fence = opens.group(1)
            out.append(line)
            continue
        if not line.strip():
            continue
        if kind == "quote":                                             # "> \\- x" is text in a quote, "> - x" a list
            mark = re.match(r"^(\s*(?:>[ \t]?)+)", line)
            out.append(mark.group(1).replace(" ", "") + " " + text_line(line[mark.end():]) if mark else text_line(line))
            continue
        if kind == "table":
            row = re.sub(r"^\||(?<!\\)\|$", "", line.strip(" \t"))           # one bar off each end: an empty edge cell stays
            line = "|---|" if n == 1 and TABLE_RULE.fullmatch(line.strip()) else "\x00".join(
                unescaped(c).strip() for c in re.split(r"(?<!\\)\|", row))
        else:
            line = unescaped(line)
        out.append(line)
    return "\n".join(out)


LEAD_ESCAPE = re.compile(r"^(?:\\[-+*](?=[ \t]|$)|\\>|\\#+(?=[ \t]|$)|\d+\\[.)](?=[ \t]|$))")


def text_line(body):
    """unescaped, a leading escape that stops a marker, a quote or a heading kept: "\\- x" is text, "- x" an item."""
    lead = LEAD_ESCAPE.match(body)
    return lead.group(0) + unescaped(body[lead.end():]) if lead else unescaped(body)


def item_norm(lines):
    """norm of a list item: every marker line at the level of its marker among the item's markers, every other line
    at the level of the deepest marker it is indented past, a fence's lines moved with the line that opens it, one
    blank line where the item breaks a paragraph. A line that begins with an escaped marker keeps its backslash: it
    is text, not a sub-item."""
    flags, fence = [], None
    for line in lines:
        if fence:
            flags.append("in")
            fence = None if closes(line, fence) else fence
            continue
        opens = FENCE.match(line)
        fence = opens.group(1) if opens else None
        flags.append("open" if opens else "text")
    marks = sorted({width(l) for k, (l, f) in enumerate(zip(lines, flags)) if f == "text" and (k == 0 or MARKER.match(l))})
    out, shift, pad = [], 0, ""
    for k, (line, f) in enumerate(zip(lines, flags)):
        if f == "in":
            out.append(pad + line[min(shift, width(line)):])
            continue
        if not line.strip():
            nxt = next((j for j in range(k + 1, len(lines)) if lines[j].strip()), None)
            prev = next((j for j in range(k - 1, -1, -1) if lines[j].strip()), None)
            breaks = nxt is not None and flags[nxt] == "text" and not MARKER.match(lines[nxt]) and (prev is None or flags[prev] != "in")
            if breaks and out and out[-1] != "":
                out.append("")
            continue
        w = width(line)
        marker = f == "text" and (k == 0 or MARKER.match(line))
        level = marks.index(w) if marker else sum(1 for m in marks if m < w)
        body = line.lstrip(" \t")
        if marker:
            m = MARKER.match(body)
            sign = "1." if m.group(1)[0].isdigit() else "-"
            body = sign + " " + text_line(body[m.end():])          # "- \\- x" is an item that says "- x"
        elif f == "text":
            body = text_line(body)                                 # "\\- x", "1\\. x": text that would be an item
        else:                                                   # a fence opens: its lines follow it
            shift, pad = w, "  " * level
        out.append(("  " * level + body).rstrip())
    while out and out[-1] == "":
        out.pop()
    return "\n".join(out)


def key(kind, text):
    """What two blocks are compared by: their kind and their text with norm's differences left out."""
    return "%s\x00%s" % (kind, norm(text, kind))


TAG = re.compile(r"(?<!\\)</?[A-Za-z][\w:-]*(?:\s[^<>\n]*)?/?>")


def plain(text):
    """What Markdown says without its marks: link and image targets, tags (only what looks like one, outside code:
    `<draft>` and "p < 0.05" are words), backslash escapes and entities out."""
    parts = re.split(r"(`+[^`]*`+)", text)
    out = []
    for k, t in enumerate(parts):
        if k % 2:
            out.append(t)
            continue
        t = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", t)
        t = re.sub(r"<((?:https?|mailto):[^>\s]+)>", r"\1", t)
        t = TAG.sub("", t)
        out.append(html.unescape(re.sub(r"\\(.)", r"\1", t)))
    return "".join(out)


def skeleton(text):
    """Letters and digits alone: what a Markdown block and the same block read as XML have in common."""
    return re.sub(r"[\W_]+", "", text)


def md_skeleton(kind, text):
    lines = text.split("\n")
    if kind == "fence":                                    # code as it is: the XML holds it word for word
        return skeleton("\n".join(lines[1:-1] if len(lines) > 1 and FENCE.match(lines[-1]) else lines[1:]))
    if kind == "heading":
        m = HEADING.match(text)
        lines = [(m.group(2) or "") if m else text.lstrip("#")]
    words, fence = [], None                                # in an item: a fence's ``` lines and language are no words,
    for line in lines:                                     # its code is taken as it is
        if fence:
            if closes(line, fence):
                fence = None
            else:
                words.append(skeleton(line))
            continue
        opens = FENCE.match(line)
        if opens:
            fence = opens.group(1)
            continue
        words.append(skeleton(plain(MARKER.sub("", line))))
    return "".join(words)


def changed(base, now):
    """[(what it was, what it is now)]: the places where two exports of one document differ, block by block, "" for a
    block only one of them has. Marks count: a heading's level, a link's address, bold. Comments are not in an export."""
    was, reads, out = md_blocks(base), md_blocks(now), []
    keys = [[key(*block) for block in blocks] for blocks in (was, reads)]
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, *keys, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        if i2 - i1 == j2 - j1:                              # as many blocks as before: each is a place of its own
            out += [(a[1], b[1]) for a, b in zip(was[i1:i2], reads[j1:j2])]
        else:
            out.append((joined(was[i1:i2]).strip("\n"), joined(reads[j1:j2]).strip("\n")))
    return out


def left_out(places, now, body):
    """Those of places (what changed found between a base and now) that body does not have: a block written there is not in
    it, or one deleted there is in it again. Blocks are counted, since one that says "none" may stand in several places."""
    reads, gets = (collections.Counter(key(*block) for block in md_blocks(text)) for text in (now, body))

    def more(a, b, text):
        return any(a[k] > b[k] for k in (key(*block) for block in md_blocks(text)))
    return [(was, is_now) for was, is_now in places if more(reads, gets, is_now) or more(gets, reads, was)]


def heading_text(text):
    m = HEADING.match(text)
    return skeleton(plain(m.group(2) or "")) if m else None


def joined(blocks):
    """Markdown of consecutive blocks: list items one under the other, everything else a blank line apart."""
    out = ""
    for k, (kind, text) in enumerate(blocks):
        if k:
            out += "\n" if kind == "item" and blocks[k - 1][0] == "item" else "\n\n"
        out += text
    return out + "\n"


def without_title(markdown):
    """A whole document exported as Markdown, without its first line, the title."""
    lines = (markdown or "").split("\n")
    if lines and lines[0].startswith("# "):
        lines = lines[1:]
    return "\n".join(lines).strip("\n") + "\n"


# ------------------------------------------------------------- XML
def xml_blocks(content):
    """[{id, tag, text, ids}] of the top-level blocks of a whole document read with ids: every element but the
    title, a list's <li> one by one; ids is every block id inside, the block's own included. None when a block
    has no id to write to."""
    try:
        root = ET.fromstring(content if content.lstrip().startswith("<fragment") else "<fragment>%s</fragment>" % content)
    except ET.ParseError:
        return None
    out = []
    for el in root:
        if el.tag == "title":
            continue
        parts = [li for li in el if li.tag == "li"] if el.tag in ("ul", "ol") and not el.get("id") else [el]
        for part in parts:
            ident = part.get("id") or part.get("top-block-id")
            if not ident:
                return None
            out.append({"id": ident, "tag": part.tag, "text": "".join(part.itertext()).strip(),
                        "ids": {e.get("id") for e in part.iter() if e.get("id")} | {ident},
                        "holds": any(e.tag != "br" for e in part.iter() if e is not part)})
    return out


def is_heading_tag(tag):
    return bool(re.fullmatch(r"h[1-9]", tag or ""))


def comment_blocks(data):
    """The block ids the document's open comments are anchored in, one entry a comment, from a docs +fetch
    answer's reference_map."""
    doc = ((data or {}).get("data") or {}).get("document") or {} if isinstance(data, dict) else {}
    comments = ((doc.get("reference_map") or {}).get("comments") or {}) if isinstance(doc, dict) else {}
    out = []
    for key, value in (comments.items() if isinstance(comments, dict) else []):
        m = re.search(r'block-id="([^"]+)"', (value or {}).get("data") or "") if isinstance(value, dict) else None
        if m and key != "tips":
            out.append(m.group(1))
    return out


# ------------------------------------------------------------- units
# A unit is what one write replaces: a block, or a section. Each has the Markdown it says now, the top-level
# blocks it spans in Feishu (their first and last ids are what a write names) and every block id inside.
def block_units(base, feishu):
    """Units of one block each, or None when the export and the blocks do not line up."""
    if len(base) != len(feishu):
        return None
    for (kind, text), b in zip(base, feishu):
        if (kind == "heading") != is_heading_tag(b["tag"]) or (kind == "item") != (b["tag"] == "li") \
                or md_skeleton(kind, text) != skeleton(b["text"]):
            return None
    return [{"md": [blk], "first": b["id"], "last": b["id"], "ids": b["ids"], "head": b["id"], "head_ids": b["ids"]}
            for blk, b in zip(base, feishu)]


def sections(items, is_head):
    """items cut before every heading: [[items of the part before the first heading], [heading, ...], ...]."""
    out = [[]]
    for it in items:
        if is_head(it):
            out.append([])
        out[-1].append(it)
    return out if out[0] else out[1:]


def section_units(base, feishu):
    """Units of one section each, or None when the headings of the export and of the blocks do not line up."""
    md = sections(base, lambda b: b[0] == "heading")
    fs = sections(feishu, lambda b: is_heading_tag(b["tag"]))
    if len(md) != len(fs):
        return None
    units = []
    for m, f in zip(md, fs):
        mh = heading_text(m[0][1]) if m and m[0][0] == "heading" else None
        fh = skeleton(f[0]["text"]) if f and is_heading_tag(f[0]["tag"]) else None
        if (mh is None) != (fh is None) or mh != fh or not f:
            return None
        units.append({"md": m, "first": f[0]["id"], "last": f[-1]["id"], "ids": set().union(*(b["ids"] for b in f)),
                      "head": f[0]["id"] if fh is not None else None, "head_ids": f[0]["ids"]})
    return units


def new_units(blocks, by_section):
    return [{"md": u} for u in sections(blocks, lambda b: b[0] == "heading")] if by_section else [{"md": [b]} for b in blocks]


def plan(base_md, new_md, feishu):
    """(how, units, new units, changes) to write new_md over a document whose export is base_md and whose
    top-level blocks are feishu: how is "blocks" or "sections", changes the difflib opcodes that are not equal.
    None when neither lines up."""
    base, new = md_blocks(base_md), md_blocks(new_md)
    # a paragraph with nothing in it at all (a return typed on the web) is exported as nothing: left out, and left
    # where it is. One that says only "——", cites a document or holds a picture is a block like any other.
    feishu = [b for b in feishu if not (b["tag"] == "p" and not b["text"] and not b["holds"] and b["ids"] == {b["id"]})]
    for how in ("blocks", "sections"):
        units = block_units(base, feishu) if how == "blocks" else section_units(base, feishu)
        if units is None:
            continue
        fresh = new_units(new, how == "sections")
        said = lambda u: "\n\n".join(key(k, t) for k, t in u["md"])                          # noqa: E731
        ops = difflib.SequenceMatcher(None, [said(u) for u in units], [said(u) for u in fresh], autojunk=False).get_opcodes()
        return how, units, fresh, [op for op in ops if op[0] != "equal"]
    return None


def writes(units, fresh, changes):
    """The block commands, last change first so that the blocks a later write names are still there: (command,
    flags, content). A unit inserted before the first one replaces that first one with both."""
    out = []
    for tag, i1, i2, j1, j2 in reversed(changes):
        content = joined([b for u in fresh[j1:j2] for b in u["md"]])
        if tag == "replace":
            out.append(("block_replace", {"--start-block-id": units[i1]["first"], "--end-block-id": units[i2 - 1]["last"]}, content))
        elif tag == "delete":
            out.append(("block_delete", {"--start-block-id": units[i1]["first"], "--end-block-id": units[i2 - 1]["last"]}, None))
        elif i1 > 0:
            out.append(("block_insert_after", {"--block-id": units[i1 - 1]["last"]}, content))
        elif units and units[0]["head"]:              # its first block (a block, or a section's heading) with the new ones
            content = joined([b for u in fresh[j1:j2] for b in u["md"]] + fresh[j2]["md"][:1])
            out.append(("block_replace", {"--start-block-id": units[0]["head"], "--end-block-id": units[0]["head"]}, content))
        elif units:
            content = joined([b for u in fresh[j1:j2 + 1] for b in u["md"]])
            out.append(("block_replace", {"--start-block-id": units[0]["first"], "--end-block-id": units[0]["last"]}, content))
        else:
            out.append(("append", {}, content))
    return out


def touched(units, changes):
    """Every block id of the units the changes replace or delete (and the first one, when a unit goes before it)."""
    ids = set()
    for tag, i1, i2, _, _ in changes:
        if tag == "insert":
            if i1 == 0 and units:
                ids |= units[0]["head_ids"] if units[0]["head"] else units[0]["ids"]
            continue
        for i in range(i1, i2):
            ids |= units[i]["ids"]
    return ids


def counts(changes):
    """(replaced, inserted, deleted) units: a replacement of m by n counts min(m, n) replaced and the rest as
    inserted or deleted."""
    rep = ins = dele = 0
    for tag, i1, i2, j1, j2 in changes:
        m, n = i2 - i1, j2 - j1
        rep += min(m, n)
        ins += max(0, n - m)
        dele += max(0, m - n)
    return rep, ins, dele
