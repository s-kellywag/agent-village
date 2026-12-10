"""Coordination checks. Each returns (errors, warnings); the CLI exits non-zero on any error.

  check_registry   every agent has a charter, an inbox and a task source; every charter has an agent;
                   overrides belong to a real agent; public text is clean
  lint_routes      every logged message went by the route its type requires, to an inbox that exists
  lint_tasks       optional: open tasks without a Done-when line; tasks re-dated past the cap
  check_all        all of the above plus the question register

None of these passes silently when its input is missing: a missing charter folder, inbox or log is
reported, never treated as "nothing to check".
"""
import json
import re

from . import questions as qmod
from . import sanitize
from .config import MESSAGE_TYPES, resolve

CHARTER_SECTIONS = ("Mandate", "Scope", "Escalate")
CRON_RE = re.compile(r"^(\S+\s+){4}\S+$")


def _norm(p):
    return p.resolve() if p is not None else None


def check_registry(config):
    errs, warns = [], []
    referenced = set()
    for a in config.agents:
        cp = a.path(a.charter) if a.charter else None
        if cp is None:
            errs.append(f"agent '{a.id}': no charter path")
        elif not cp.is_file():
            errs.append(f"agent '{a.id}': charter not found at {a.charter}")
        else:
            referenced.add(_norm(cp))
            text = cp.read_text(encoding="utf-8")
            if not text.strip():
                errs.append(f"agent '{a.id}': charter {a.charter} is empty")
            else:
                miss = [s for s in CHARTER_SECTIONS if not re.search(r"^#+\s.*" + s, text, re.M | re.I)]
                if miss:
                    warns.append(f"agent '{a.id}': charter has no section for {', '.join(miss)} (see templates/CHARTER.md)")
        if not a.inbox:
            errs.append(f"agent '{a.id}': no inbox")
        elif not a.inbox_is_url and not a.path(a.inbox).is_file():
            errs.append(f"agent '{a.id}': inbox not found at {a.inbox}")
        if not isinstance(a.task_source, dict):
            errs.append(f"agent '{a.id}': no task source")
        sch = a.schedule or {}
        if sch.get("adapter") in ("cron", "github-actions") and not CRON_RE.match(str(sch.get("spec", "")).strip()):
            errs.append(f"agent '{a.id}': schedule.spec '{sch.get('spec')}' is not a five-field cron line")
        for k, text in (("publicRole", a.public_role),):
            for p in sanitize.problems(text, config.public_deny):
                errs.append(f"agent '{a.id}': {k} {p} (public text must be generic)")
        if not a.public_role:
            warns.append(f"agent '{a.id}': no publicRole; the public card will show no role")
    # charters with no agent
    if config.charter_glob:
        found = sorted(config.base.glob(config.charter_glob))
        if not found:
            errs.append(f"charterGlob '{config.charter_glob}' matched no files; cannot look for unregistered charters "
                        "(fix the glob, or set charterGlob: '' to turn discovery off on purpose)")
        for f in found:
            if _norm(f) not in referenced:
                errs.append(f"charter {f.relative_to(config.base).as_posix()} has no agent in the config")
    else:
        warns.append("charter discovery is off (charterGlob is empty)")
    # overrides for agents that do not exist
    od = config.overrides_dir
    if od.is_dir():
        for f in sorted(od.glob("*/status.json")):
            if f.parent.name not in config.by_id:
                errs.append(f"override {f.relative_to(config.base).as_posix()} belongs to no agent")
    if config.policy and not resolve(config.base, config.policy).is_file():
        errs.append(f"policy file not found at {config.policy}")
    return errs, warns


def read_handoffs(config):
    p = config.handoffs_path
    if not p.is_file():
        return None
    out = []
    for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        if line.strip():
            try:
                out.append((n, json.loads(line)))
            except ValueError:
                out.append((n, {"_bad": True}))
    return out


def lint_routes(config, register=None):
    errs, warns = [], []
    msgs = read_handoffs(config)
    if msgs is None:
        warns.append(f"no message log at {config.handoffs_path.name}; nothing to lint")
        return errs, warns
    human = config.human["id"]
    qids = {q.get("id") for q in (register or [])}
    for n, m in msgs:
        w = f"{config.handoffs_path.name}:{n}"
        if not isinstance(m, dict) or m.get("_bad"):
            errs.append(f"{w}: not a JSON object")
            continue
        t, frm, to = m.get("type"), m.get("from"), m.get("to")
        if t not in MESSAGE_TYPES:
            errs.append(f"{w}: type '{t}' is not one of {', '.join(MESSAGE_TYPES)}")
            continue
        if frm not in config.by_id and frm != human:
            errs.append(f"{w}: from '{frm}' is not an agent or the human")
        route = config.routes[t]
        if m.get("route") and m["route"] != route:
            errs.append(f"{w}: a {t} goes by '{route}', not '{m['route']}'")
        if t == "handoff":
            if to == human:
                errs.append(f"{w}: a handoff is agent to agent; a decision for the human is a 'question' (route: {config.routes['question']})")
            elif to not in config.by_id:
                errs.append(f"{w}: handoff to '{to}', which is not an agent in the config (no such inbox)")
            else:
                target = config.by_id[to]
                given = m.get("inbox")
                if not given:
                    errs.append(f"{w}: a handoff must record the inbox path it was written to ('inbox')")
                else:
                    if target.inbox_is_url:
                        if given != target.inbox:
                            errs.append(f"{w}: misrouted: written to {given}, but {to}'s inbox is {target.inbox}")
                    elif _norm(resolve(config.base, given)) != _norm(target.path(target.inbox)):
                        errs.append(f"{w}: misrouted: written to {given}, but {to}'s inbox is {target.inbox}")
                    elif not target.path(target.inbox).is_file():
                        errs.append(f"{w}: {to}'s inbox {target.inbox} does not exist")
        elif t == "question":
            if to != human:
                errs.append(f"{w}: a question goes to the human ('{human}') through the {route}; agents ask each other with a handoff")
            if m.get("ref") and m["ref"] not in qids:
                errs.append(f"{w}: question ref '{m['ref']}' is not in the question register")
            if not m.get("ref"):
                errs.append(f"{w}: a question needs 'ref', the id of its entry in the question register")
        elif t == "task":
            if to != human and to not in config.by_id:
                errs.append(f"{w}: task for '{to}', who is neither the human nor an agent")
        elif t == "payload":
            if to not in config.by_id and to != "page":
                errs.append(f"{w}: payload for '{to}': payloads go to the page or to an agent")
        elif t == "declaration":
            if frm in config.by_id and (config.by_id[frm].schedule or {}).get("adapter") in (None, "none"):
                warns.append(f"{w}: '{frm}' declares a scheduled job but has no schedule in the config")
    return errs, warns


def lint_tasks(config, tasks, done_when=False):
    errs, warns = [], []
    for t in tasks:
        if t.status in ("todo", "doing") and done_when and not t.doneWhen:
            errs.append(f"task {t.id} ({t.agent}): no Done-when line")
        if t.redates > config.redate_cap:
            errs.append(f"task {t.id} ({t.agent}): re-dated {t.redates} times (cap {config.redate_cap}); "
                        "it should have become a decision question")
    return errs, warns


def check_all(config, tasks=None, done_when=False):
    errs, warns = check_registry(config)
    try:
        reg = qmod.load(config.questions_path)
    except Exception as e:
        errs.append(f"question register unreadable: {e}")
        reg = []
    if not config.questions_path.is_file():
        warns.append(f"no question register at {config.questions_path.name} yet")
    errs += qmod.lint(reg, set(config.by_id))
    e2, w2 = lint_routes(config, reg)
    errs += e2
    warns += w2
    if tasks is not None:
        e3, w3 = lint_tasks(config, tasks, done_when)
        errs += e3
        warns += w3
    return errs, warns
