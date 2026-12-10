"""Command line: python3 -m village <command> --config path/to/village.yaml

  build              fetch -> derive -> cast -> layout -> render into dist/
  check              every coordination check; exit 1 on any error
  lint-routes        only the message-route check
  lint-tasks         re-date cap (and, with --done-when, the Done-when line)
  questions lint     the question register's schema
  questions unread   answers nobody has acted on; questions left unanswered
  health             stale sources and failed jobs (exit 1 if any is critical)
  runner             the unattended run's work list: agent tasks due by tomorrow
  redate <task-id>   re-date a task, enforcing the re-date cap
  claim <job>        claim today's run of a job (exit 3 if someone already has it)
  read-inbox <agent> record that an agent read its inbox (start and finish of every run)
"""
import argparse
import datetime
import json
import os
import sys

from . import adapters, build, checks, claims, health, notify, runner
from . import questions as qmod
from .config import load
from .errors import VillageError


def _cfg(args):
    path = args.config or os.environ.get("VILLAGE_CONFIG") or "village.yaml"
    return load(path)


def _print(errs, warns, ok_msg):
    for w in warns:
        print(f"warning: {w}")
    for e in errs:
        print(f"ERROR: {e}")
    if not errs:
        print(ok_msg)
    return 1 if errs else 0


def cmd_build(args):
    cfg = _cfg(args)
    data = build.build(cfg, args.out, args.today)
    shown, off = data["dris"], data["offstage"]
    print(f"built {args.out}/village.html, village-card.html, public/village-card.html "
          f"({len(shown)} on stage, {len(off)} off-stage, scene {data['layout']['name']}, as of {data['asOf']})")
    for w in data["warnings"]:
        print(f"warning: {w}")
    if data["unmapped"]:
        print(f"warning: {len(data['unmapped'])} task(s) belong to no agent: " + ", ".join(t['id'] for t in data['unmapped'][:10]))
    for c in data["health"]["critical"]:
        print(f"CRITICAL: {c['title']}: {c['detail']}")
    return 0


def cmd_check(args):
    cfg = _cfg(args)
    tasks = None
    try:
        tasks, _, _ = adapters.fetch_all(cfg)
    except VillageError as e:
        return _print([f"task source: {p}" for p in e.problems], [], "")
    errs, warns = checks.check_all(cfg, tasks, args.done_when)
    return _print(errs, warns, f"village check: OK ({len(cfg.agents)} agents)")


def cmd_lint_routes(args):
    cfg = _cfg(args)
    reg = qmod.load(cfg.questions_path)
    errs, warns = checks.lint_routes(cfg, reg)
    return _print(errs, warns, "lint-routes: OK")


def cmd_lint_tasks(args):
    cfg = _cfg(args)
    tasks, _, _ = adapters.fetch_all(cfg)
    errs, warns = checks.lint_tasks(cfg, tasks, args.done_when)
    return _print(errs, warns, f"lint-tasks: OK ({len(tasks)} tasks)")


def cmd_questions(args):
    cfg = _cfg(args)
    reg = qmod.load(cfg.questions_path)
    errs = qmod.lint(reg, set(cfg.by_id))
    if args.action == "lint" or errs:
        return _print(errs, [], f"questions lint: OK ({len(reg)} questions)")
    today = cfg.today(args.today)
    res = qmod.unread(reg, today, cfg.thresholds["answeredStaleAfterDays"], cfg.thresholds["silenceDays"])
    print("\n".join(qmod.report_lines(res, today)))
    return 1 if (args.strict and res["stale"]) else 0


def cmd_health(args):
    cfg = _cfg(args)
    today = cfg.today(args.today)
    _, _, sources = adapters.fetch_all(cfg)
    h = health.check(cfg, sources, today)
    print(f"data: {h['level']}")
    for s in h["sources"]:
        print(f"  source {s['name']}: {s['level']} (age {s['age']} days)")
    for j in h["jobs"]:
        print(f"  job {j['job']}: {j['status']}, last run {j['lastRun']}")
    for c in h["critical"]:
        print(f"CRITICAL: {c['title']}: {c['detail']}")
    if h["critical"] and args.notify:
        notify.from_config(cfg).send(f"{len(h['critical'])} critical item(s) in {cfg.title}",
                                     "\n".join(f"- {c['title']}: {c['detail']}" for c in h["critical"]))
    return 1 if h["critical"] else 0


def cmd_runner(args):
    cfg = _cfg(args)
    today = cfg.today(args.today)
    tasks, _, _ = adapters.fetch_all(cfg)
    rows = runner.work_list(tasks, today)
    print(f"work list for {today.isoformat()}: {len(rows)} agent task(s) due by tomorrow")
    for t in rows:
        print(f"  {t.id} [{t.agent}] due {t.due.isoformat()} re-dated {t.redates}x: {t.title}")
    return 0


def cmd_redate(args):
    cfg = _cfg(args)
    today = cfg.today(args.today)
    res = runner.redate(cfg, args.task_id, today, args.reason or "")
    if res[0] == "redated":
        print(f"{args.task_id}: re-dated to {res[1]['due']} ({res[1]['redates']} of {cfg.redate_cap})")
    else:
        print(f"{args.task_id}: re-date cap ({cfg.redate_cap}) reached; filed decision question {res[2]['id']} "
              f"due {res[2]['due']}, task now waits on {cfg.human['name']}")
    return 0


def cmd_claim(args):
    cfg = _cfg(args)
    day = cfg.today(args.today)
    ok, info = claims.claim(cfg.claims_path, args.job, day, args.by)
    if ok:
        print(f"claimed {args.job} for {day.isoformat()} ({info.relative_to(cfg.base).as_posix()})")
        return 0
    print(f"not claimed: {args.job} for {day.isoformat()} is held by {info.get('by')}")
    return 3


def cmd_read_inbox(args):
    cfg = _cfg(args)
    if args.agent not in cfg.by_id:
        print(f"ERROR: no agent '{args.agent}'")
        return 1
    p = cfg.inbox_reads_path
    p.parent.mkdir(parents=True, exist_ok=True)
    at = args.today or datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"agent": args.agent, "at": at, "when": args.when}) + "\n")
    print(f"recorded inbox read for {args.agent} ({args.when})")
    return 0


def parser():
    ap = argparse.ArgumentParser(prog="village", description="Agent Village: checks and a status page for a household of agents")
    ap.add_argument("--config", "-c", help="path to village.yaml (default: $VILLAGE_CONFIG or ./village.yaml)")
    ap.add_argument("--today", help="pretend today is YYYY-MM-DD (tests and demos)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="fetch, derive, cast, lay out and render the page")
    b.add_argument("--out", default="dist")
    b.set_defaults(fn=cmd_build)
    c = sub.add_parser("check", help="all coordination checks")
    c.add_argument("--done-when", action="store_true", help="also require a Done-when line on open tasks")
    c.set_defaults(fn=cmd_check)
    sub.add_parser("lint-routes", help="check logged messages went by the right route").set_defaults(fn=cmd_lint_routes)
    lt = sub.add_parser("lint-tasks", help="re-date cap and optional Done-when check")
    lt.add_argument("--done-when", action="store_true")
    lt.set_defaults(fn=cmd_lint_tasks)
    q = sub.add_parser("questions", help="the question register")
    q.add_argument("action", choices=["lint", "unread"])
    q.add_argument("--strict", action="store_true", help="exit 1 if any answer is stale (not acted on in time)")
    q.set_defaults(fn=cmd_questions)
    h = sub.add_parser("health", help="stale sources and failed jobs")
    h.add_argument("--notify", action="store_true", help="send critical items to the configured notifier")
    h.set_defaults(fn=cmd_health)
    sub.add_parser("runner", help="agent tasks due by tomorrow").set_defaults(fn=cmd_runner)
    r = sub.add_parser("redate", help="re-date a task, enforcing the cap")
    r.add_argument("task_id")
    r.add_argument("--reason", default="")
    r.set_defaults(fn=cmd_redate)
    cl = sub.add_parser("claim", help="claim today's run of a job")
    cl.add_argument("job")
    cl.add_argument("--by", default=os.environ.get("VILLAGE_RUNNER", "local"))
    cl.set_defaults(fn=cmd_claim)
    ri = sub.add_parser("read-inbox", help="record an inbox read receipt")
    ri.add_argument("agent")
    ri.add_argument("--when", choices=["start", "finish"], default="start")
    ri.set_defaults(fn=cmd_read_inbox)
    return ap


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        return args.fn(args)
    except VillageError as e:
        for p in e.problems:
            print(f"ERROR: {p}", file=sys.stderr)
        return 2
    except Exception as e:  # bad dates, unreadable files, network errors: a clean message, never a traceback
        print(f"ERROR: {e.__class__.__name__}: {e}", file=sys.stderr)
        return 2
