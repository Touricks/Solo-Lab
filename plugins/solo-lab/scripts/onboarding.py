#!/usr/bin/env python3
"""Time an initialisation by stage: python3.12 -I onboarding.py begin | start <stage> | end <stage> | finish | status

The clock belongs to the project, not to a session: the initialising session and the scribe
both write it. What a stage counts as is fixed here, so no session decides it:

    feishu   the agent's own Feishu operations; their sum is the figure held against 300 seconds
    claude   opening sessions, checking claims, moving them, prompts of the client
    local    checks and files on this machine
    human    waiting for the researcher (scanning a login code, saying the word between two rounds of the pool)

300 seconds is a figure to report, not a gate: `finish` says whether it was met and names the
slowest stages, and nothing else depends on it. A first run and every later run that fills in
what was missing are kept apart. Python 3.9 standard library only.
"""
import argparse
import contextlib
import datetime
import fcntl
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import project_paths  # noqa: E402

BUDGET_SECONDS = 300
CATEGORIES = (("feishu", "Feishu"), ("claude", "Claude platform"), ("local", "This machine"), ("human", "Waiting for a person"))
STAGES = {
    "project_space": ("feishu", "finding or making the project space"), "wiki_space": ("feishu", "finding or making the knowledge space"),
    "binding": ("feishu", "binding"), "nodes": ("feishu", "knowledge base nodes"), "readback": ("feishu", "last read back of Feishu"),
    "sessions": ("claude", "opening sessions"), "claims": ("claude", "checking the claims"), "detach": ("claude", "moving to the top level"),
    "section": ("claude", "filing in the section"), "prompts": ("claude", "trust and confirmations in the app"),
    "precheck": ("local", "precheck"), "init": ("local", "generating the project files"), "env": ("local", "writing .env"),
    "login": ("human", "waiting for the QR code to be scanned"), "resume": ("human", "waiting for the researcher to say go on"),
}


class ClockError(Exception):
    pass


def now():
    return datetime.datetime.now(datetime.timezone.utc)


def state_path(target):
    """.claude/state/onboarding.json"""
    return os.path.join(os.path.dirname(project_paths.runtime_dir(target)), "state", "onboarding.json")


@contextlib.contextmanager
def record(target):
    """The clock file under a lock: yields the record, saves it afterwards."""
    path = state_path(target)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".lock", "a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            try:
                with open(path, encoding="utf-8") as f:
                    rec = json.load(f)
            except (OSError, ValueError):
                rec = {}
            if not isinstance(rec, dict) or not isinstance(rec.get("runs"), list):
                rec = {"budget_seconds": BUDGET_SECONDS, "runs": []}
            yield rec
            tmp = "%s.%d.tmp" % (path, os.getpid())
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(rec, f, ensure_ascii=False, indent=2)
                f.write("\n")
            os.replace(tmp, path)
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def seconds(start, end):
    return round((datetime.datetime.fromisoformat(end) - datetime.datetime.fromisoformat(start)).total_seconds(), 2)


def open_run(rec):
    run = rec["runs"][-1] if rec["runs"] else None
    if not run or run.get("finished_at"):
        raise ClockError("No initialisation is being timed: run onboarding.py begin first; once a setup is over its time cannot be added")
    return run


def summary(run, at=None):
    """Totals of a run: seconds and count per category, the Feishu figure, the slowest stages."""
    at = at or run.get("finished_at") or now().isoformat()
    stages = {}
    for s in run["stages"]:
        cur = stages.setdefault(s["stage"], {"seconds": 0.0, "count": 0, "open": False})
        cur["count"] += 1
        cur["seconds"] = round(cur["seconds"] + seconds(s["start"], s.get("end") or at), 2)
        cur["open"] = cur["open"] or not s.get("end")
    by_cat = {c: {"seconds": 0.0, "count": 0} for c, _ in CATEGORIES}
    for name, cur in stages.items():
        cat = by_cat[STAGES[name][0]]
        cat["seconds"] = round(cat["seconds"] + cur["seconds"], 2)
        cat["count"] += cur["count"]
    feishu = by_cat["feishu"]["seconds"]
    return {"kind": run["kind"], "started_at": run["started_at"], "finished_at": run.get("finished_at"),
            "elapsed_seconds": seconds(run["started_at"], at), "feishu_seconds": feishu,
            "budget_seconds": BUDGET_SECONDS, "timing_pass": feishu <= BUDGET_SECONDS,
            "categories": by_cat, "stages": stages,
            "slowest": sorted(stages, key=lambda n: -stages[n]["seconds"])[:3]}


def clock(target, action, stage=None, at=None):
    """Apply one action and return the summary of the run it touched."""
    at = (at or now()).isoformat()
    if stage is not None and stage not in STAGES:
        raise ClockError("There is no stage %s; the stages are: %s" % (stage, ", ".join(STAGES)))
    with record(target) as rec:
        if action == "begin":
            if not rec["runs"] or rec["runs"][-1].get("finished_at"):       # an open run goes on: begin is idempotent
                rec["runs"].append({"kind": "repair" if rec["runs"] else "first", "started_at": at, "stages": []})
            return summary(rec["runs"][-1], at)
        if action == "status" and rec["runs"] and rec["runs"][-1].get("finished_at"):
            return summary(rec["runs"][-1])
        run = open_run(rec)
        running = [s for s in run["stages"] if not s.get("end")]
        if action == "start":
            if any(s["stage"] == stage for s in running):
                raise ClockError("The stage %s is already being timed; end it first" % stage)
            run["stages"].append({"stage": stage, "start": at})
        elif action == "end":
            hit = next((s for s in running if s["stage"] == stage), None)
            if not hit:
                raise ClockError("The stage %s is not being timed: start it first" % stage)
            hit["end"] = at
        elif action == "finish":
            if running:
                raise ClockError("Stages that have not ended: %s; end them first" % ", ".join(s["stage"] for s in running))
            run["finished_at"] = at
        return summary(run, at)


def text(result):
    kind = "first" if result["kind"] == "first" else "repair"
    done = ", finished" if result.get("finished_at") else ", still running"
    lines = ["Time of the initialisation (%s%s): %s seconds in all." % (kind, done, result["elapsed_seconds"])]
    for cat, cn in CATEGORIES:
        names = [n for n in STAGES if STAGES[n][0] == cat and n in result["stages"]]
        parts = ", ".join("%s %s%s" % (STAGES[n][1], result["stages"][n]["seconds"],
                                     " (%d times)" % result["stages"][n]["count"] if result["stages"][n]["count"] > 1 else "")
                         for n in names) or "nothing recorded"
        head = "%s %s seconds" % (cn, result["categories"][cat]["seconds"])
        if cat == "feishu":
            head += " (target: within %d seconds, %s)" % (BUDGET_SECONDS, "met" if result["timing_pass"] else "exceeded")
        lines.append("%s: %s" % (head, parts))
    if not result["timing_pass"]:
        lines.append("The 3 slowest: %s" % ", ".join("%s %s seconds" % (STAGES[n][1], result["stages"][n]["seconds"]) for n in result["slowest"]))
    lines.append("The Feishu figure is only a target and does not change what check.py check says; the time of the Claude platform, of this machine and of waiting for a person is not counted.")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Time an initialisation stage by stage")
    ap.add_argument("action", choices=("begin", "start", "end", "finish", "status"))
    ap.add_argument("stage", nargs="?", help="start and end take a stage: %s" % ", ".join(STAGES))
    ap.add_argument("--target", help="project directory; without it, the current project")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    if (args.action in ("start", "end")) != bool(args.stage):
        print("Error: start and end take a stage, the others take none. Stages: %s" % ", ".join("%s (%s)" % (n, STAGES[n][1]) for n in STAGES))
        return 2
    try:
        result = clock(os.path.abspath(args.target) if args.target else project_paths.project_root(), args.action, args.stage)
    except (ClockError, OSError, ValueError) as e:
        print("Error: %s" % e)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else text(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
