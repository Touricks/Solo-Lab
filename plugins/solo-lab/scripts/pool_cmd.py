#!/usr/bin/env python3
"""The commands of the session pool, run as pool.py <command>. They are kept out of pool.py because the hooks
load that file on every tool call and must not pay for what the commands import.

    pool.py claim <role> [--as NAME] [--desk ID]    claim the role a permit names (the hooks confirm it)
    pool.py expect NAME --role R (--desk ID | --session ID)   pre-register a session you opened
    pool.py release NAME                      the researcher frees a claim (it becomes a tombstone)
    pool.py show [--role R] [--item ID] [--queue NAME] [--place ROLE] [--recover] [--watch [--once]]
    pool.py show --prune [--apply]            take archived, terminated and deleted work items out of the table of who
                                              answers for what (pool.json owners) and strike those the researcher was
                                              asked to terminate or delete, read from the ledger; a preview without --apply
    pool.py refill <role> [--count N]         ask for more sessions of a role: a refill request in pool.json and the entry's
                                              inbox; --count 0 withdraws the role's requests
    pool.py open --target DIR [...]           the sessions an initialisation opens (pool_open.py, where the plugin is installed)
    pool.py trust --target DIR                has the app saved the researcher's trust of DIR since its settings were written,
                                              or since a session that failed for want of trust put it back to waiting?
                                              read from the app's log (pool_open.py, where the plugin is installed);
                                              --wait SECONDS waits for it that long
    pool.py trust --target DIR --session ID   what the researcher does in the session opened for that trust, to pass on
    pool.py failed --target DIR [--add ID --name NAME [--reason R] | --done ID | --asked]
                                              the sessions an initialisation opened that did not start: record one, mark
                                              one archived, mark the rest asked once the researcher answered, or list
                                              what the hand-over asks about (pool_open.py, likewise)

Standard library only.
"""
import argparse
import contextlib
import io
import os
import sys
import time
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import orgspec  # noqa: E402
import ledger  # noqa: E402
import ledger_core  # noqa: E402
import pool  # noqa: E402
import project_paths  # noqa: E402

CLAIM_WAIT = 60


def plan_of(root):
    return pool.load_json(os.path.join(root, ".claude", "solo-lab", "pool-plan.json"), {}) or {}


def next_slot(policy, pl, role):
    """The name a new session of role gets: its fixed name, or the smallest slot not claimed or permitted."""
    pol = policy["agents"][role]
    if pol.get("fixed_session"):
        return pol["fixed_session"]
    taken = set(pl["claims"]) | {p.get("name") for p in pl["permits"]}
    n = 1
    while pool.slot_name(pol, n) in taken:
        n += 1
    return pool.slot_name(pol, n)


def refill_row(plan, role, name):
    """What it takes to open one more session of role under this name: the row of pool-plan.json filled in, None when
    the plan has none for the role."""
    row = (plan.get("refills") or {}).get(role)
    return row and {k: v.replace("{name}", name).replace("{short}", name.lower()) for k, v in row.items()}


def opening_line(plan, role, name):
    """What the researcher sends in a session opened by hand to give it this role; None when the plan does not know it."""
    row = next((e for e in (plan.get("sessions") or []) if e.get("name") == name), None) or refill_row(plan, role, name)
    return row and row["opening"]


def opener(policy, role, seq="this team"):
    """Whose session opens one more session of this role, a refill: the coordinator of its sequence; the router and the scribe
    are the entry's."""
    if role in (policy.get("router_role"), policy.get("scribe_role")):
        return "the entry"
    return "the coordinator of %s" % seq


def refill_text(root, policy, role, works_as=None):
    """How a coordinator opens one more task session of its team, and the entry the router or the scribe: the row to open,
    under the next free seat and titled by the task it is for. None when the role has no room."""
    plan, (pl, _) = plan_of(root), pool.load(root)
    row = refill_row(plan, role, next_slot(policy, pl, role))
    if not row:
        return None
    if works_as:
        row.update(title="[%s] %s" % (plan.get("label") or "", works_as), expect="%s --for %s" % (row["expect"], works_as))
    how = ("Open it with the session tool start_session (when it is not loaded yet, look it up with ToolSearch first): context is fresh, use_worktree is false, and the permission mode stays empty (it is the one of this session); "
           "name, title, model, prompt and background go in as the row has them. When model does not go in, leave it empty, and change the model once the session is open.")
    asked = ("- The researcher asked for it in this session: initiation is user_asked. As soon as it is open, run the expect of the row with the desktop session ID that came back.")
    card = ("- Otherwise put up a start card in this turn: first run the expect of the row with `--desk <…>` replaced by `--card`, then call start_session with initiation own_initiative. "
            "The researcher clicks the card in this session, and the session claims its role by itself. A card does not wait for ever: start `python3.12 -I .claude/solo-lab/bin/pool.py show --wait-card %s --card <task_id>` "
            "in the background with the task_id that came back, and end your turn. Its end wakes you and says what comes next. When the app answers “Nothing was proposed” there is no card: run `python3.12 -I .claude/solo-lab/bin/pool.py refill %s --withdrawn %s` and give the work to a subagent in the background." % (row["name"], role, row["name"]))
    return "%s\n%s\n%s\n- %s: name=%s, title=“%s”, model=%s\n  prompt: %s\n  background: %s\n  expect: %s" % (
        how, asked, card, row["name"], row["short"], row["title"], row["model"], row["brief"], row["background"], row["expect"])


def claim_cmd(spec, root, role, name=None, desk_arg=None, wait=CLAIM_WAIT):
    policy = pool.need_pool(root)
    if not policy:
        return 0
    sid = os.environ.get(pool.SESSION_ENV) or ""
    desk = os.environ.get(pool.DESK_ENV) or desk_arg or ""
    if not sid:
        print("Error: the ID of this session is not known (CLAUDE_CODE_SESSION_ID); this command runs in the Bash of the session itself.")
        return 1
    if role not in policy["agents"]:
        print("Error: there is no role %s" % role)
        return 1
    deadline = time.monotonic() + wait
    while True:
        pl, ok = pool.load(root)
        if not ok:
            print("Error: .claude/state/pool.json cannot be read; ask the researcher to put it right first.")
            return 1
        claim = pool.claim_by_session(pl, sid) or pool.claim_by_desk(pl, desk)
        if claim:
            if claim["role"] != role:
                print("Error: this session has claimed %s (%s) already and cannot claim %s too." % (claim["role"], claim["name"], role))
                return 1
            if claim.get("session_id") != sid:       # 1.1.9: the hook moves it at the session's start, or the researcher does
                print("ERROR: the claim %s belongs to another session and cannot be taken over. A session gets its claim back by itself "
                      "after its context was cleared or a turn was rewritten and re-sent. If this is %s itself and did not, ask the "
                      "researcher to send “%s %s” in this session, alone, as one message. If this is a new session in its place, ask the "
                      "researcher to run pool.py release %s first." % (
                          claim["name"], claim["name"], policy["said"]["take_back"][0], claim["name"], claim["name"]))
                return 1
            if desk and claim.get("desk") != desk:
                with pool.locked(root) as pl2:
                    pl2["pending"] = [p for p in pl2["pending"] if p.get("session_id") != sid]
                    pl2["pending"].append({"kind": "desk", "name": claim["name"], "role": role, "session_id": sid,
                                           "desk": desk or None, "at": pool.stamp()})
                print("To be promoted: the ID of this session has changed. When this command ends, the hook moves the claim %s to this session." % claim["name"])
            print("Claimed: %s." % pool.describe(policy, claim))
            print(pool.injection(root, policy, claim, owners=pl.get("owners")))
            return 0
        permit = pool.permit_for(pl, sid, desk)
        if not permit and pool.card_permit(pl, pool.canonical(policy, name) if name else None, role):
            with pool.locked(root) as pl2:           # the session a start card opened: its permit waits under its name
                held = pool.card_permit(pl2, pool.canonical(policy, name), role)
                if held:
                    held.update(session_id=sid, desk=desk or None)
            continue
        if permit:
            if permit.get("role") != role:
                print("Error: the permit of this session is for %s (%s), not for %s." % (permit["role"], permit["name"], role))
                return 1
            with pool.locked(root) as pl2:
                pl2["pending"] = [p for p in pl2["pending"] if p.get("session_id") != sid]
                pl2["pending"].append({"kind": "claim", "name": permit["name"], "role": role, "session_id": sid,
                                       "desk": desk or permit.get("desk"), "at": pool.stamp()})
            pool.log_event(root, {"event": "pending", "session_id": sid, "desk": desk or None,
                                  "name": permit["name"], "role": role})
            print("To be promoted: %s (%s). When this command ends, the hook promotes it, and from the next command on this session is %s." % (permit["name"], role, permit["name"]))
            print(pool.injection(root, policy, dict(permit, name=permit["name"]), owners=pl.get("owners")))
            return 0
        if pool.tombstoned(pl, sid, desk):
            print("Error: the claim this session had is released; to claim again, ask the researcher, or the session that opened it, for a new pre-registration.")
            return 1
        if time.monotonic() >= deadline:
            print("Error: no permit was found for this session to claim %s (waited %d seconds). A top-level session whose first message begins with “Claim <role> (session name …)” is claimed by the hook at once; "
                  "a session that another one opened waits until that one has run pool.py expect, which pre-registers it. The researcher's own sessions claim nothing." % (role, wait))
            return 1
        time.sleep(2)


def wrong_name(policy, role, works_as):
    """Says so when --for has no name of a task session of this role."""
    if not works_as or pool.is_work_name(works_as) and pool.role_of(policy, works_as) == role:
        return False
    print("Error: --for takes the name of the task session, its team and the short name of the task: %s-<short name>" % policy["agents"][role]["abbrev"])
    return True


def expect_cmd(spec, root, name, role, desk=None, session=None, card=False, works_as=None):
    policy = pool.need_pool(root)
    if not policy:
        return 0
    me, origin = pool.caller(root, policy)
    if role not in policy["agents"]:
        print("Error: there is no role %s" % role)
        return 1
    full = pool.canonical(policy, name)
    fixed = pool.fixed_name(policy, role)
    if not full or pool.role_of(policy, full) != role or not pool.is_slot(full):
        print("Error: the session name %s does not go with the role %s; write a name such as %s." % (name, role, fixed or pool.slot_name(policy["agents"][role], 1)))
        return 1
    if fixed and full != fixed:
        print("Error: the session name of %s is always %s." % (role, fixed))
        return 1
    if wrong_name(policy, role, works_as):
        return 1
    if card and (desk or session):
        print("Error: --card pre-registers a session that is not open yet, and does not go with --desk or --session.")
        return 1
    if not desk and not session and not card:
        print("Error: give --desk <desktop session ID> (the ID that came back when the session was opened); for a test in the terminal, --session <session ID>; for a start card, --card.")
        return 1
    if origin == "claim":
        if role not in pool.opens(policy, me["role"]):     # 1.1.1: a task session opens no session, the router included
            print("Error: %s cannot pre-register %s: a coordinator pre-registers only the task sessions of its own team, and the entry only the router and the scribe; a task session opens no sessions." % (me["name"], role))
            return 1
    elif origin == "outside":
        print("Error: %s." % pool.RESEARCHER_HERE)
        return 1
    elif origin != "researcher":
        print("Error: this session (%s) cannot pre-register." % origin)
        return 1
    by = me["name"] if me else "researcher"
    cap = (policy.get("pool") or {}).get("max_sessions")
    with pool.locked(root) as pl:
        other = pool.claim_by_desk(pl, desk) or pool.claim_by_session(pl, session)
        if other and other["name"] == full and other.get("role") == role:
            print("%s (%s) is claimed by that session already and need not be pre-registered again." % (full, role))        # the opening run again after an interruption
            return 0
        if other:
            print("Error: that session has claimed %s already." % other["name"])
            return 1
        if full in pl["claims"]:
            print("Error: %s is claimed already; take another name, or ask the researcher to release it first." % full)
            return 1
        def same_target(p):
            return (desk and p.get("desk") == desk) or (session and p.get("session_id") == session) or p.get("name") == full
        pl["permits"] = [p for p in pl["permits"] if not same_target(p)]   # a new pre-registration replaces the old one
        held = pool.claims_of(pl, role)
        waiting = [p for p in pl["permits"] if p.get("role") == role]
        if len(held) + len(waiting) >= pool.role_limit(policy, role):
            print("Error: %s has %d claims and %d permits already, and the limit is %d." % (role, len(held), len(waiting), pool.role_limit(policy, role)))
            return 1
        if cap and len(pl["claims"]) + len(pl["permits"]) >= cap:
            print("Error: the pool has %d claims and permits already, which is the total limit of the task file, max_sessions=%d; first have the researcher archive the sessions that are not needed, and release them." % (
                len(pl["claims"]) + len(pl["permits"]), cap))
            return 1
        pl["permits"].append({"name": full, "role": role, "desk": desk or None, "session_id": session or None,
                              "by": by, "via": "card" if card else "expect", "at": pool.stamp(), **({"works_as": works_as} if works_as else {})})
        if card:                                     # the entry lists the request with where its card waits
            for r in pl["refills"]:
                if r.get("role") == role and not r.get("card_in"):
                    r["card_in"] = by
                    break
    pool.log_event(root, {"event": "expect", "name": full, "role": role, "desk": desk, "session_id": session, "by": by,
                          "card": card or None})
    if card:
        print("%s (%s) is pre-registered and waits for the researcher to click the start card: it is promoted when the session of the card runs pool.py claim %s --as %s. When nobody claims it within %d days, this pre-registration lapses." % (
            full, role, role, full, pool.CARD_DAYS))
    else:
        print("%s (%s) is pre-registered, %s. It is promoted when that session runs pool.py claim." % (full, role, "desktop session %s" % desk if desk else "session %s" % session))
    return 0


def release_cmd(spec, root, name):
    policy = pool.need_pool(root)
    if not policy:
        return 0
    me, origin = pool.caller(root, policy)
    if origin == "outside":
        print("Error: %s." % pool.RESEARCHER_HERE)
        return 1
    if origin != "researcher":
        print("Error: only the researcher can release a claim; run this in the researcher's own session or terminal.")
        return 1
    full = pool.canonical(policy, name) or name
    with pool.locked(root) as pl:
        claim = pl["claims"].pop(full, None)
        if claim:
            pl["tombstones"].append(dict(claim, released_at=pool.stamp(), released_by="researcher"))
            pl["focus"].pop(full, None)
        permits = [p for p in pl["permits"] if p.get("name") == full]
        pending = [p for p in pl["pending"] if p.get("name") == full]
        pl["permits"] = [p for p in pl["permits"] if p.get("name") != full]
        pl["pending"] = [p for p in pl["pending"] if p.get("name") != full]
    if not claim and not permits and not pending:
        print("Error: the claims table has neither %s nor a permit for it." % full)
        return 1
    pool.log_event(root, {"event": "release", "name": full, "role": (claim or {}).get("role"),
                          "session_id": (claim or {}).get("session_id"), "permits": len(permits), "pending": len(pending)})
    if claim:
        print("%s (%s) is released. The session that had it does not stand for this role any more." % (full, claim["role"]))
        line = opening_line(plan_of(root), claim["role"], full)
        if line:
            print("To fill the role again, the researcher opens a new session in this project and sends this line in it, alone, as the first message:\n   %s" % line)
    if permits or pending:
        print("%s: %d permits and %d pending promotions are taken back." % (full, len(permits), len(pending)))
    return 0


STATUS_CN = {"busy": "busy", "idle": "idle", "idle_bg": "idle (a background task is running)", "waiting_researcher": "waits for the researcher's approval",
             "offline": "offline", "uncertain": "uncertain (marked busy, no tool call for 15 minutes)", "unknown": "unknown"}


def status_cn(status):
    status = status or "unknown"
    if status.startswith("failed"):
        return "failed (%s)" % status.partition(":")[2]
    return STATUS_CN.get(status, status)


def suggest(policy, rows, role, item, pl):
    """Who to send this role's work to: an idle session (the work item's owner first), else refill or queue."""
    mine = [r for r in rows if r["role"] == role]
    owner = (pl.get("owners") or {}).get(str(item)) if item else None
    free = [r for r in mine if r["status"] in ("idle", "idle_bg") and not r["focus"]]
    if owner and any(r["name"] == owner for r in free):
        return "Send it to %s: it is the session responsible for #%s, and it is idle now." % (owner, item)
    if free:
        return "Send it to %s (idle)." % free[0]["name"]
    # The researcher, 2026-12-31: a coordinator, the router and the scribe are one session each, so there is nobody else to wait for. The app
    # keeps a message for a session at work until its turn is over; until 1.3.5 this line said to leave the work in the queue.
    if mine and pool.role_limit(policy, role) == 1 and not mine[0]["focus"]:
        return "Send it to %s now, whatever it is doing: the message waits by itself until the turn it is in is over. Hold nothing back, and do not say that it cannot take the work." % mine[0]["name"]
    cap = (policy.get("pool") or {}).get("max_sessions")
    if cap and len(pl["claims"]) + len(pl["permits"]) >= cap:
        return "%s has no idle session, and the pool has reached its total limit %d: leave it at “To start” in the queue until a session is free." % (role, cap)
    if len(mine) < pool.role_limit(policy, role):
        return "%s has no idle session and is below its limit %d: the session of %s asks pool.py show --place %s who gets the work." % (
            role, pool.role_limit(policy, role), opener(policy, role), role)
    return "%s has no idle session and has reached its limit %d: leave it at “To start” in the queue until a session is free." % (role, pool.role_limit(policy, role))


PLACE = {
    "session": "Send the work to %(name)s as an 【%(assign)s】: it goes on by itself, also when the researcher is away.",
    "open": "Open a task session in this turn: run %(run)s refill %(role)s --for <team>-<short name of the task>, and start its row with initiation user_asked. When the app refuses, put up its start card.",
    "card": "Put up a start card: run %(run)s refill %(role)s --for <team>-<short name of the task>, and start its row with initiation own_initiative. "
            "When the app answers “Nothing was proposed”, the researcher sees no card where they are: run %(run)s refill %(role)s --withdrawn <the session name of the row>, which takes the pre-registration back, and give the work to a subagent in the background at once.",
    "subagent": "Give the work to a subagent in the background (Agent tool, general-purpose), and write in this window what you handed out and why it has no session of its own. It stays with the subagent to its end."}


def place_cmd(spec, root, policy, role, item=None):
    """pool.py show --place ROLE: who gets making work. It only reads. It is an option of show because the settings of a
    project allow that command already, and a new one there would make the app ask for the trust again."""
    me, origin = pool.caller(root, policy)
    if not me:
        print("Error: only a session that holds a claim places work (this one: %s)." % origin)
        return 1
    mine = [] if me["role"] == policy.get("entry_role") else pool.opens(policy, me["role"])      # the router and the scribe make nothing for a team
    if role not in mine:
        print("Error: %s hands out no making work to %s%s." % (me["name"], role, "; its own task sessions are %s" % ", ".join(mine) if mine else ""))
        return 1
    pl, ok = pool.load(root)
    if not ok:
        print("Error: .claude/state/pool.json cannot be read; ask the researcher to put it right first.")
        return 1
    verdict, name, why = pool.place(root, policy, drop_expired_focus(root, policy, pl), me, role, item)
    print("Who gets it: %s (%s)." % (name or {"open": "a new task session", "card": "a new task session, by a start card", "subagent": "a subagent"}[verdict], why))
    print(PLACE[verdict] % {"name": name, "assign": spec.term("msg", "assign"), "run": "python3.12 -I .claude/solo-lab/bin/pool.py", "role": role})
    return 0


CARD_OVER = """Nobody clicked the start card of %(name)s, and the researcher has not written in the pool for 30 minutes. Now, in this order:
1. Call the session tool dismiss_task with task_id %(card)s.
2. When it answers that the card is withdrawn: run python3.12 -I .claude/solo-lab/bin/pool.py refill %(role)s --withdrawn %(name)s, then give the work to a subagent in the background and write in this window that no session could be opened for it.
3. When it answers that the card is no longer pending: the researcher started the session at the last moment. Give the work to no subagent. The session claims its role by itself, and gets the work."""


def own_card(pl, me, name):
    """The permit of a start card that the coordinator me put up for the session name, or None."""
    return next((p for p in pl["permits"] if p.get("name") == name and p.get("via") == "card" and p.get("by") == (me or {}).get("name")), None)


def wait_card_cmd(root, policy, name, card, every=15):
    """pool.py show --wait-card NAME --card ID, started in the background by the coordinator that put the card up: its end wakes
    that session, and no other keeps a clock. A new message of the researcher in any window of the pool starts the 30 minutes again."""
    me, _ = pool.caller(root, policy)
    name = pool.canonical(policy, name) or name
    if not card:
        print("Error: --card <task_id> is missing: the ID that came back when the card was put up.")
        return 1
    with pool.locked(root) as pl:
        permit, there = own_card(pl, me, name), name in pl["claims"]
        if permit:
            permit["card"] = card
    if not permit and not there:
        print("Error: no start card of yours waits for %s; pre-register it first with pool.py expect %s --role <role> --card." % (name, name))
        return 1
    while True:
        pl, ok = pool.load(root)
        if ok and name in pl["claims"]:
            print("%s has claimed its role: the researcher clicked the start card. Give it the work now." % name)
            return 0
        permit = own_card(pl, me, name) if ok else permit
        if not permit or permit.get("card") != card:
            print("The start card of %s is taken back already: there is nothing left to do for it." % name)
            return 0
        if ok and not pool.at_computer(pl, pool.all_sessions(root)):
            print(CARD_OVER % {"name": name, "card": card, "role": permit["role"]})
            return 0
        time.sleep(every)


def withdrawn_cmd(root, role, name):
    policy = pool.need_pool(root)
    me, _ = pool.caller(root, policy)
    name = pool.canonical(policy, name) or name
    with pool.locked(root) as pl:
        permit = own_card(pl, me, name)
        if permit and permit.get("role") == role:
            pl["permits"].remove(permit)
            mine = next((r for r in pl["refills"] if r.get("role") == role and r.get("card_in") == me["name"]), None)
            if mine:
                mine["count"] = int(mine.get("count") or 1) - 1
                if mine["count"] < 1:
                    pl["refills"].remove(mine)
    if not permit or permit.get("role") != role:
        print("Error: no start card of yours waits for %s (%s)." % (name, role))
        return 1
    pool.log_event(root, {"event": "card_withdrawn", "name": name, "role": role, "by": me["name"], "card": permit.get("card")})
    print("The pre-registration of %s and its refill request are taken back." % name)
    return 0


def drop_expired_focus(root, policy, pl):
    """Remove focus flags whose sessions have been idle for 30 minutes, so they do not come back. A session with
    messages unread goes onto the list of sessions to wake (pool.end_focus), which the router's turns read."""
    over = pool.focus_over(root, policy, pl, None, pool.now())
    if not over:
        return pl
    pool.end_focus(root, policy, None, over)
    return pool.load(root)[0]


def open_refills(pl):
    return [r for r in pl.get("refills", []) if int(r.get("count") or 1) > 0]


def print_pool(root, policy, role=None, item=None):
    pl, ok = pool.load(root)
    if not ok:
        print("Error: .claude/state/pool.json cannot be read; ask the researcher to put it right first.")
        return 1
    pl = drop_expired_focus(root, policy, pl)
    rows = pool.session_view(root, policy, pl)
    shown = [r for r in rows if not role or r["role"] == role]
    halted = pool.stops(root, pl)
    total = len(pl["claims"]) + len(pl["permits"])
    print("Pool: %d claims, %d permits to be promoted, limit %s sessions." % (len(pl["claims"]), len(pl["permits"]),
                                                       (policy.get("pool") or {}).get("max_sessions", "?")))
    for r in shown:
        extra = []
        kind, at, items = halted.get(r["name"]) or (None, None, None)
        if kind == "stopped":
            when = pool.stamp(at.astimezone())[:16]
            # the test project, 2026-12-31: after a stop with nothing in hand this line said “goes on once they write”, and three sessions held new work back
            extra.append("STOPPED by the researcher at %s, stands still, so do not call it in progress: %s; that goes on once they write in its window, and other work goes to this session as usual" % (when, pool.stands_still(items))
                         if items else "the researcher stopped a turn here at %s, and no work item stands still: work goes to this session as usual" % when)
        elif kind == "unknown":
            extra.append("whether the researcher stopped it is unknown (its transcript cannot be read)")
        if r["work_items"]:
            extra.append("responsible for " + ", ".join("#" + i for i in r["work_items"]))
        if r["focus"]:
            left = ", %d minutes left" % r["focus_left_min"] if r["focus_left_min"] is not None else ""
            extra.append("in use by the researcher (%s%s)" % (r["focus"].get("topic") or "not written", left))
        if r["quota"]:
            extra.append("paused by its quota (%s)" % r["quota"])
        if r["denied"]:
            extra.append("denied %d times" % r["denied"])
        print("- %s (%s) %s; last active %s; desktop session %s; short name %s%s" % (
            r["name"] if r["called"] == r["name"] else "%s, working as %s" % (r["name"], r["called"]), r["role"], status_cn(r["status"]), r["last"] or "no record", r["desk"] or "unknown", r["short"],
            "; " + "; ".join(extra) if extra else ""))
    for p in pl["permits"]:
        if not role or p.get("role") == role:
            print("- To be promoted: %s (%s), pre-registered by %s" % (p.get("name"), p.get("role"), p.get("by")))
    for r in open_refills(pl):
        if not role or r.get("role") == role:
            where = pl["claims"].get(r.get("card_in") or "") or {}
            card = ("; the start card is in the session of %s (desktop session %s), and it opens when the researcher clicks" % (r["card_in"], where.get("desk") or "unknown") if r.get("card_in")
                    else "; no start card is up yet")
            print("- Refill request: %s ×%s (%s, raised by %s)%s" % (r.get("role"), r.get("count", 1), r.get("by"), str(r.get("at"))[:16], card))
    for name, w in sorted((pl.get("wake") or {}).items()):
        if name in pl["claims"] and (not role or pl["claims"][name].get("role") == role):
            print("- To be woken: “in use by the researcher” is lifted from %s (%s), its inbox has %s unread, and the router wakes it" % (name, w.get("why"), w.get("unread")))
    # 1.1.6: the researcher's tasks are in Feishu (ledger.py query queue lists them); here only those a run could
    # not write there yet
    for t in [] if role else [t for t in pool.open_todos(pl) if not t.get("linked")]:
        print("- Researcher to-do %d (%s): %s (raised by %s, %s%s%s)" % (
            t["n"], "recorded before 1.1.6, cannot go to Feishu: record it again with todo.py add, then strike it off" if pool.stale_todo(t) else "not on Feishu yet; when what is missing is there, run todo.py push",
            t.get("text"), t.get("by"), str(t.get("at"))[:16], ", for #%s" % t["item"] if t.get("item") else "",
            "; done when: %s" % t["done_when"] if t.get("done_when") else ""))
    for r in rows:
        if r["not_reattached"]:
            print(r["not_reattached"])
    mixed = pool.mixed_modes(rows)
    if mixed:
        print("Reminder: the permission mode of %s is of another kind than that of most sessions of the pool (messages between bypass and the other modes are held back)." % ", ".join(mixed))
    near = [r["name"] for r in rows if (r["denied"] or 0) >= 15]
    if near:
        print("Reminder: the auto mode has denied %s 15 times or more; at 20 it goes back to asking one by one." % ", ".join(near))
    cap = (policy.get("pool") or {}).get("max_sessions")
    if cap and total >= cap - 2:
        print("Reminder: %d sessions are close to the total limit %d." % (total, cap))
    if role:
        print("Suggestion: " + suggest(policy, rows, role, item, pl))
        target = next((r for r in shown if (r["status"] in ("idle", "idle_bg") or pool.role_limit(policy, role) == 1) and not r["focus"]), None)
        if target:
            print("How to send: with the session tool for messages (%s); the desktop session ID of the other one is %s. "
                  "The heading names it as %s; an assignment names the task instead, as the registration receipt has it. It is sent only when the answer of the tool is delivered or queued." % (
                      policy.get("channel", "send_message"), target["desk"] or "unknown", target["called"]))
    return 0


def queue_rows(root, policy, me, seq):
    """The To start work items this claim dispatches: for the entry, cross-team requests waiting
    for a coordinator and hand-down packages it wrote; for a coordinator, the packages of its sequence it wrote. Who wrote one is in its registration receipt;
    one without a receipt here is listed too."""
    lg = ledger_core.Ledger(root, "preview")
    rows = []

    def mine(row):
        rec = ledger_core.receipt_of(lg, row.get("work_item_id"))
        return not rec or rec["data"]["from"] == me["name"]
    with contextlib.redirect_stdout(io.StringIO()):
        if me["role"] == policy.get("entry_role"):
            leased = set((pool.load(root)[0].get("owners") or {}))
            rows += [r for r in ledger.query(lg, "cross", None, as_json=False)
                     if r.get("work_item_status") == lg.state("cross_request", "waiting") and str(r.get("work_item_id")) not in leased]
            rows += [r for r in ledger.query(lg, "open", None, as_json=False)
                     if r.get("work_item_status") == lg.state("same_seq", "queued") and mine(r)]
        else:
            rows += [r for r in ledger.query(lg, "open", seq, as_json=False)
                     if r.get("work_item_status") == lg.state("same_seq", "queued") and mine(r)]
    return rows


def queue_cmd(root, policy, name, offline=False):
    pl, _ = pool.load(root)
    me = pl["claims"].get(pool.canonical(policy, name) or name)
    if not me:
        print("Error: %s is not in the claims table." % name)
        return 1
    seq = policy["agents"][me["role"]]["sequence"]
    rows = pool.session_view(root, policy, pl)
    free = [r["name"] for r in rows if r["status"] in ("idle", "idle_bg") and not r["focus"] and r["name"] != me["name"]
            and pool.kind_allowed(policy, "assign", me["role"], r["role"])]
    print("Idle sessions to assign to: %s" % (", ".join(free) or "none"))
    if offline:
        print("(offline: the work items that wait to be started were not looked up in the ledger)")
        return 0
    try:
        items = queue_rows(root, policy, me, seq)
    except ledger_core.LedgerError as e:
        print("The ledger was not read: %s" % str(e)[:pool.ERROR_SHOWN])
        return 1
    for row in items:
        print("- %s #%s %s" % (row.get("work_item_status"), row.get("work_item_id"), row.get("name", "")))
    if not items:
        print("No work item waits for you to assign it. When there is nothing else, end the turn with one sentence.")
    elif not free:
        print("No session is idle. One that has just delivered to you is free all the same: assign it, and the message waits until its turn is over. Otherwise leave the work items at “To start”.")
    else:
        print("There is something for you to assign, and an idle session: assign it. For a request, the task session that takes it on hands in a plan first and starts only when you have agreed to it; for a cross-team request, ask the coordinator of the other team to take it on.")
    return 0


RECOVER_BEFORE = ("busy", "uncertain", "waiting_researcher")


def recover_receipts(root):
    """(the authors' steps, the registrations the scribe finishes with --resume, the deliveries whose field is still
    empty) left halfway, from the receipts in .solo-lab/packages/sent/ alone. Only a registration (<ID>.json and its like, not
    ledger_core.OTHER_RECEIPTS) is the scribe's. A quick decision is no work item: what is left of it is its author's, and
    nothing once its decision package is uploaded (that upload's own line) or registered. A link
    field's document (attach-) is not listed: the scribe's --set <field>=@<file> stops with the command to run, and
    neither is a document under the lessons library (lesson-, 1.1.11): docs.py lesson writes those itself, nobody registers them.
    A process document (page-) left halfway is the step of whoever ran it. A delivery (reply-) that a later version has
    overtaken is nobody's step any more."""
    recs = [(os.path.basename(p), pool.load_json(p, {}) or {}) for p in pool.files_in(os.path.join(root, project_paths.HOME, "packages", "sent"), "*.json")]
    recs = [(base, rec) for base, rec in recs if isinstance(rec, dict)]
    known = {rec.get("draft") for base, rec in recs if not base.startswith(ledger_core.OTHER_RECEIPTS)}   # registered or halfway
    uploaded = {rec.get("draft") for base, rec in recs if base.startswith("upload-")}
    taken = {}                                         # {request: the last version of a delivery the scribe took}
    for base, rec in recs:
        if base.startswith("reply-") and rec.get("status") == "registered":
            taken[str(rec.get("parent"))] = max(taken.get(str(rec.get("parent")), 0), rec.get("version") or 1)
    authors, unfinished, replies = [], [], []
    for base, rec in recs:
        draft, by, status = rec.get("draft"), rec.get("by") or "?", rec.get("status")
        if base.startswith("upload-"):                 # the author's step of a registration
            if status != "uploaded":
                authors.append("%s (the upload is not complete: its author %s runs docs.py upload <draft> again)" % (draft, by))
            elif draft not in known:
                authors.append("%s (uploaded, not registered yet: its author %s sends the registration request once more)" % (draft, by))
        elif base.startswith("brief-"):
            package = rec.get("package")
            if status not in ("uploaded", "decided"):
                authors.append("%s (the upload of the quick decision is not complete: its author %s runs docs.py brief <draft> again)" % (draft, by))
            elif package and package not in known and package not in uploaded:
                authors.append("%s (the decision package that this quick decision is promoted to is made, and not uploaded yet: its author %s runs docs.py brief <draft> --package --apply again, then uploads and registers by the steps it prints)" % (
                    draft, by))
        elif base.startswith("page-"):                 # a process document (1.1.6): its text, then its line in Activity log
            if status != "uploaded" or rec.get("logged") != rec.get("version"):
                authors.append("%s (the upload of the working note is not complete: %s runs docs.py page %s <file> --note '<what it holds>' again)" % (draft, by, rec.get("parent")))
        elif base.startswith(("attach-", "lesson-", "rules-")) or status in (None, "registered", "replied"):
            continue
        elif base.startswith("reply-"):
            if (rec.get("version") or 1) < taken.get(str(rec.get("parent")), 0):
                continue                               # a later one is in: reply takes no earlier one after it
            if status == "created":                    # the document itself is not finished: the author's step
                authors.append("%s (the upload of the delivery is not complete: its author %s runs docs.py upload <draft> again)" % (draft, by))
            else:
                replies.append("%s (answers #%s, %s)" % (draft, rec.get("parent"), status))
        else:
            unfinished.append("%s (#%s, %s)" % (draft, rec.get("work_item_id"), status))
    return authors, unfinished, replies


def recover_cmd(root, policy):
    pl, ok = pool.load(root)
    if not ok:
        print("Error: .claude/state/pool.json cannot be read")
        return 1
    rows = pool.session_view(root, policy, pl)
    entry = policy["agents"][policy["entry_role"]].get("fixed_session") or "PMO-coordinator"
    # 1.1.0: the entry runs this and hands the list to the router, which sends what it says
    hub = (policy["agents"].get(policy.get("router_role")) or {}).get("fixed_session") or entry
    word = policy["msg"]["resume"]
    print("What to take up again (the entry gives this to the router %s, which sends the messages below):" % hub if hub != entry else "What to take up again:")
    uploads, unfinished, replies = recover_receipts(root)
    if uploads:
        print("- Drafts whose authors have not done their step (the router passes it on to them): %s" % "; ".join(uploads))
    if unfinished:
        print("- First the scribe finishes the registrations that stopped halfway, one by one, with workitem.py register <draft> --resume: %s" % "; ".join(unfinished))
    if replies:
        print("- Deliveries that are uploaded and not in the field “Delivery doc” yet: the scribe runs workitem.py reply <draft> for each (the one that took the request on sends its request once more): %s" % "; ".join(replies))
    halted, still = pool.stops(root, pl), set()
    for r in rows:
        kind, at, items = halted.get(r["name"]) or (None, None, None)
        if kind == "stopped" and items:                # with nothing in hand there is nothing to take up
            still |= {(r["name"], item) for item in items}
            print("- %s: STOPPED by the researcher at %s%s. No message of another session ends that. Ask them to write in its window (desktop session %s): “%s”." % (
                r["name"], pool.stamp(at.astimezone())[:16], ", and stands still with %s" % pool.stands_still(items), r["desk"] or "unknown",
                "; ".join(pool.GO_ON % i for i in sorted(items))))
        elif kind == "unknown":
            print("- %s: whether the researcher stopped it is unknown, its transcript cannot be read. Open it in the sidebar and look: it owes %s." % (r["name"], pool.stands_still(items)))
        if r["not_reattached"]:                        # the status on record is that of a process that is gone
            print("- " + r["not_reattached"])
            continue
        st, before = r["status"], r.get("prev_status") or ""
        if before == "idle_bg":
            print("- %s: a background task was running before the app quit, and it stopped with the app. Open the session in the sidebar and look; start the task again when it is needed." % r["name"])
        elif before in RECOVER_BEFORE or before.startswith("failed"):
            print("- %s: before the app quit it was “%s”. Open it in the sidebar and look; send the last message again when it is needed." % (r["name"], status_cn(before)))
        elif st in RECOVER_BEFORE or st.startswith("failed"):
            print("- %s: %s. Open it in the sidebar and look; press Enter or send the last message again when it is needed." % (r["name"], status_cn(st)))
        if r.get("quota"):
            print("- %s: it was paused by its quota (%s). When it goes on only after Enter, open it in the sidebar." % (r["name"], r["quota"]))
    found = False
    items = pool.all_open_items(root, pl.get("owners"))
    for name in sorted(pl["claims"]):
        sent, _ = items.get(name, ({}, {}))
        for item, to in sorted(sent.items()):
            found = True
            if (to, item) in still:                    # its line is above: a Go ahead does not lift a stop
                continue
            if name == hub:
                print("- #%s: %s assigned it to %s, not delivered yet. Send: 【%s #%s】%s → %s: after the restart, go on with it; if it was done already, send the delivery again." % (
                    item, name, to, word, item, hub, to))
            else:
                print("- #%s: %s assigned it to %s, not delivered yet. Send %s the message 【%s #%s】%s → %s: after the restart, please send %s a 【%s #%s】." % (
                    item, name, to, name, policy["msg"]["notice"], item, hub, name, to, word, item))
    for p in pl["permits"]:
        if p.get("via") == "card" and p.get("card") and p.get("by") in pl["claims"]:
            print("- The start card of %s still waits in the session of %s, and what counted its time stopped with the app. Send: 【%s】%s → %s: after the restart, run pool.py show --wait-card %s --card %s in the background again." % (
                p["name"], p["by"], policy["msg"]["notice"], hub, p["by"], p["name"], p["card"]))
    if not found:
        print("- No work item is assigned and not delivered.")
    print("- Long-running jobs stopped when the app quit; the researcher has to start them again in a terminal.")
    return 0


def watch_cmd(root, policy, once=False, every=30):
    while True:
        pl, ok = pool.load(root)
        if ok:
            pl = drop_expired_focus(root, policy, pl)
        rows = pool.session_view(root, policy, pl) if ok else []
        order = {"waiting_researcher": 0, "uncertain": 2}
        rows.sort(key=lambda r: (0 if r["status"] == "waiting_researcher" else 1 if r["status"].startswith("failed")
                                 else order.get(r["status"], 3), r["name"]))
        if not once:
            sys.stdout.write("\033[2J\033[H")
        print("Pool %s (refreshed every %d seconds, Ctrl-C to quit)" % (pool.stamp(), every))
        for r in rows:
            print("%-14s %-22s %s %s" % (r["name"], status_cn(r["status"]), " ".join("#" + i for i in r["work_items"]),
                                         "in use by the researcher" if r["focus"] else ""))
        for r in rows:
            if r["not_reattached"]:
                print(r["not_reattached"])
        pending = open_refills(pl)
        if pending:
            print("To be refilled: " + "; ".join("%s ×%s (%s)" % (p.get("role"), p.get("count", 1), str(p.get("at"))[5:16]) for p in pending))
        if once:
            return 0
        sys.stdout.flush()
        time.sleep(every)


def item_end(lg, item):
    """What became of a work item: (state name, its name) when it is archived or terminated, ("deleted", "") when
    the space no longer has it, None while it is open. A ledger that cannot be read is LedgerError: an item
    that is gone and a ledger that does not answer are told apart by what the space says (WorkItemNotFound)."""
    try:
        it = lg.item(item)
    except ledger_core.LedgerError as e:
        if ledger_core.deleted(e):
            return "deleted", ""
        raise
    if it is None:
        raise ledger_core.LedgerError("#%s cannot be read" % item)
    return (it.get("state"), it.get("name") or "") if ledger_core.finished(lg, it.get("state"), it.get("type")) else None


def refill_cmd(spec, root, role, count=1, works_as=None):
    policy = pool.need_pool(root)
    if not policy:
        return 0
    if role not in policy["agents"]:
        print("Error: there is no role %s" % role)
        return 1
    me, _ = pool.caller(root, policy)
    by, opens = pool.sender_label(*pool.caller(root, policy)), bool(me) and role in pool.opens(policy, me["role"])
    if wrong_name(policy, role, works_as):
        return 1
    pl, _ = pool.load(root)
    cap = (policy.get("pool") or {}).get("max_sessions")
    if count > 0 and cap and len(pl["claims"]) + len(pl["permits"]) >= cap:
        print("The pool has reached the total limit of the task file, max_sessions=%d, and takes no refill: first ask the researcher to archive the sessions that are not needed and to release them." % cap)
        return 1
    if count > 0 and opens and pool.role_limit(policy, role) <= len(pool.claims_of(pl, role)):
        print("%s has %d sessions, which is the limit: the work waits until one of them is free." % (role, len(pool.claims_of(pl, role))))
        return 1
    if count < 0:
        print("Error: --count 0 takes back the refill requests of this role; a number above it asks for so many more sessions")
        return 1
    if count == 0:                                   # withdrawn: until a session of the role was opened, a request stayed
        with pool.locked(root) as pl:
            dropped = [r for r in pl["refills"] if r.get("role") == role]
            pl["refills"] = [r for r in pl["refills"] if r.get("role") != role]
        if not dropped:
            print("There is no refill request for %s, so there is nothing to take back." % role)
            return 0
        pool.log_event(root, {"event": "refill_withdrawn", "role": role, "by": by, "requests": len(dropped)})
        print("The refill requests for %s are taken back (%d). They are not on the list of the entry any more." % (role, len(dropped)))
        return 0
    with pool.locked(root) as pl:
        pl["refills"].append({"role": role, "count": count, "by": by, "at": pool.stamp()})
    pool.log_event(root, {"event": "refill", "role": role, "count": count, "by": by})
    entry = policy["agents"][policy["entry_role"]].get("fixed_session") or "PMO-coordinator"
    pool.append_inbox(root, entry, {"id": uuid.uuid4().hex[:12], "ts": pool.stamp(), "from": by, "read": False,
                               "text": "Refill request: %s, %d more sessions. When the researcher comes to talk, list it after the decisions; a refill request is no decision. The session of %s puts up a start card, "
                                       "and the session opens when the researcher clicks it there. When you list it, say in which session the card is, as pool.py show has it." % (
                                   role, count, opener(policy, role, "that team"))})
    if opens:
        how = "You open this role: go on in this turn. "
    else:
        pl, _ = pool.load(root)
        up = sorted(c["name"] for c in pl["claims"].values() if role in pool.opens(policy, c.get("role")))
        how = "This role is opened by %s: %s" % (opener(policy, role), "send %s a 【%s】 and ask it to put up a start card for this refill request. " % (
            ", ".join(up), spec.term("msg", "notice")) if up else "no session of that level is there yet; ask the researcher to open one first. ")
    print("The refill request is recorded: %s ×%d. It opens only when the researcher clicks in the session that puts up the card, not by itself; the entry names that session when it lists this for the researcher. %sOnce the new session has claimed its role, this request goes away by itself." % (
        role, count, how))
    if opens:
        print("\n" + (refill_text(root, policy, role, works_as) or "The opening list has no row for this role: run init --apply again."))
    return 0


def prune_cmd(root, apply=False):
    """Take what is over out of pool.json: the work items that are archived, terminated or deleted leave the
    table of owners. A work item is terminated or deleted on the web page, where no script sees it, so the
    table is checked against the ledger. Nothing is written without --apply, and nothing when the ledger
    cannot be read; an item the space no longer has is over, not unread (until 1.0.10 one deleted item in the
    table stopped this command for good). Nothing but these entries is touched. Until 1.1.5 it also struck the
    work items the researcher was asked to terminate or delete from his list: from 1.1.6 those are researcher to-dos
    like any other, resolved with todo.py."""
    pl, ok = pool.load(root)
    if not ok:
        print("Error: .claude/state/pool.json cannot be read; ask the researcher to put it right first.")
        return 1
    owners = pl.get("owners") or {}
    gone = []
    try:
        lg = ledger_core.Ledger(root, "preview")
        ends = {item: item_end(lg, item) for item in sorted(owners)}
    except (ledger_core.LedgerError, orgspec.OrgSpecError) as e:
        print("Error: the ledger cannot be read, and the claims table was not touched: %s" % str(e)[:pool.ERROR_SHOWN])
        return 1
    for item, name in sorted(owners.items()):
        if ends[item]:
            gone.append((item, name, ends[item][0], ends[item][1]))
    if not gone:
        print("None of the %d work items of the claims table is archived or terminated yet: there is nothing to take out." % len(owners))
        return 0
    print("The claims table has %d work items, and %d of them are archived, terminated or deleted already:" % (len(owners), len(gone)))
    for item, name, state, title in gone:
        print("- #%s (%s) %s, in the claims table under %s" % (item, state, title, name))
    if not apply:
        print("This is a preview, and the claims table was not touched. Add --apply to write it.")
        return 0
    with pool.locked(root) as held:
        done = [item for item, name, _, _ in gone if held.get("owners", {}).get(item) == name and held["owners"].pop(item)]
        for item in done:
            held["names"].pop(item, None)
    pool.log_event(root, {"event": "prune", "items": done})
    print("%d are taken out of the claims table." % len(done))
    return 0


def pool_cmd(spec, root, args):
    policy = pool.need_pool(root)
    if not policy:
        return 0
    if args.prune:
        return prune_cmd(root, args.apply)
    if args.recover:
        return recover_cmd(root, policy)
    if args.watch:
        return watch_cmd(root, policy, args.once)
    if args.wait_card:
        return wait_card_cmd(root, policy, args.wait_card, args.card, args.every)
    if args.place:
        return place_cmd(spec, root, policy, args.place, args.item)
    if args.queue:
        return queue_cmd(root, policy, args.queue, args.offline)
    return print_pool(root, policy, args.role, args.item)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="pool.py", description="The session pool: claim, pre-register, release, find an idle session, refill", allow_abbrev=False)
    ap.add_argument("--offline", action="store_true")
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("claim", allow_abbrev=False)
    p.add_argument("role")
    p.add_argument("--as", dest="name")
    p.add_argument("--desk", help="the ID of this desktop session, read with the session tools, for when the environment does not have it")
    p.add_argument("--wait", type=int, default=CLAIM_WAIT)
    p = sub.add_parser("expect", allow_abbrev=False)
    p.add_argument("name")
    p.add_argument("--role", required=True)
    p.add_argument("--desk")
    p.add_argument("--session")
    p.add_argument("--card", action="store_true", help="pre-register the session that a start card will open: it is known by its session name when it claims, without a desktop session ID")
    p.add_argument("--for", dest="works_as", metavar="NAME", help="the name the task session goes by, its team and the short name of the task: its title has it already")
    p = sub.add_parser("release", allow_abbrev=False)
    p.add_argument("name")
    p = sub.add_parser("show")
    p.add_argument("--role")
    p.add_argument("--item")
    p.add_argument("--queue")
    p.add_argument("--place", metavar="ROLE", help="who gets making work of this role: a free task session, a new one, a start card or a subagent; with --item, the work item it goes on with")
    p.add_argument("--wait-card", metavar="NAME", help="wait for the start card of this session, NAME as expect --card had it: until the session claims its role, or the researcher has not written in the pool for 30 minutes")
    p.add_argument("--card", metavar="TASK_ID", help="with --wait-card: the task_id that came back when the card was put up")
    p.add_argument("--every", type=float, default=15, help=argparse.SUPPRESS)
    p.add_argument("--recover", action="store_true")
    p.add_argument("--watch", action="store_true")
    p.add_argument("--once", action="store_true")
    p.add_argument("--prune", action="store_true", help="hold the claims table against the ledger and take out the work items that are archived or terminated; only a preview without --apply")
    p.add_argument("--apply", action="store_true", help="with --prune: write it")
    p = sub.add_parser("refill")
    p.add_argument("role")
    p.add_argument("--count", type=int, default=1, help="how many more sessions; 0 takes back the refill requests of this role")
    p.add_argument("--for", dest="works_as", metavar="NAME", help="the name of the task session, its team and the short name of the task: it is the title the session opens with")
    p.add_argument("--withdrawn", metavar="NAME", help="the start card of this session was withdrawn: take back its pre-registration and one refill request")
    p = sub.add_parser("open")
    p.add_argument("--target", required=True)
    p.add_argument("--manual", action="store_true", help="for when the researcher's session cannot open sessions: print how to open the pool by hand")
    p.add_argument("--wait", type=int, metavar="SECONDS", help="wait until the sessions of the list have claimed and their first turns are over, for at most so many seconds")
    p.add_argument("--writes", action="store_true", help="print the writes at initialization to send to the scribe; with --wait: wait until the scribe has done them")
    p = sub.add_parser("trust", allow_abbrev=False)
    p.add_argument("--target", required=True)
    either = p.add_mutually_exclusive_group()            # 0 is "printed" with the one, "trusted" with the other
    either.add_argument("--session", metavar="SESSION_ID", help="the session opened for the trust: print what the researcher does in it")
    either.add_argument("--wait", type=int, default=0, metavar="SECONDS", help="wait up to this long until the trust is saved")
    p = sub.add_parser("failed", allow_abbrev=False)
    p.add_argument("--target", required=True)
    p.add_argument("--add", metavar="SESSION_ID", help="record a session that did not start: the session ID that came back when it was opened")
    p.add_argument("--name", help="with --add: the session name in the opening list")
    p.add_argument("--reason", help="with --add: the errorCategory that get_session reports")
    p.add_argument("--done", metavar="SESSION_ID", help="record as archived: the ID of a recorded session")
    p.add_argument("--asked", action="store_true", help="record that the researcher was asked: marks every recorded session that is not archived and not asked about")
    args = ap.parse_args(argv)
    if args.cmd in ("open", "trust", "failed"):
        # the list of sessions an initialisation opens comes from what setup_core.py knows about the project; it is in
        # pool_open.py, which exists where the plugin is installed and not among a project's copies, as are the check
        # of the trust that comes before it and the record of the sessions that did not start
        try:
            import pool_open
        except ImportError:
            print("Error: pool.py %s runs from the installation directory of the plugin: python3.12 -I <plugin directory>/scripts/pool.py %s --target <project directory>" % (args.cmd, args.cmd))
            return 2
        return {"open": pool_open.main, "trust": pool_open.trust_main, "failed": pool_open.failed_main}[args.cmd](args)
    spec = orgspec.OrgSpec()
    root = ledger_core.project_root()
    if args.cmd == "claim":
        return claim_cmd(spec, root, args.role, args.name, args.desk, args.wait)
    if args.cmd == "expect":
        return expect_cmd(spec, root, args.name, args.role, args.desk, args.session, args.card, args.works_as)
    if args.cmd == "release":
        return release_cmd(spec, root, args.name)
    if args.cmd == "show":
        return pool_cmd(spec, root, args)
    if args.cmd == "refill":
        return withdrawn_cmd(root, args.role, args.withdrawn) if args.withdrawn else refill_cmd(spec, root, args.role, args.count, args.works_as)
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
