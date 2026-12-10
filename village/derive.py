"""Derive each agent's state from its tasks. Agents do not self-report their state.

States, first match wins (thresholds from the config):
  new         the source has never had a task for this agent
  overloaded  overloadedPastDue or more of the agent's OWN open tasks are past due
  busy        an own task is `doing`, or an own open task is due within busyWithinDays (past due included)
  waiting     something is `waiting`, or a task the HUMAN owns is due within waitingWithinDays
  idle        nothing open that needs it now, and something finished within quietAfterDays
  quiet       nothing open that needs it now, and nothing finished for quietAfterDays

`blocked` is reported alongside any state: the human-owned tasks this agent is waiting on (or, failing
those, tasks marked waiting). The cast ranks an agent blocked on the human first.

An optional override file `<statusOverrides>/<id>/status.json` may replace the wording (and the state)
for overrideMaxAgeDays; a stale, future-dated or malformed override is ignored and reported.
"""
import datetime
import json
import re

from . import sanitize

STATES = ("busy", "idle", "waiting", "overloaded", "quiet", "new")
OPEN = ("todo", "doing")
TITLE_MAX = 140

PUBLIC_NOW = {
    "busy": "Hard at work",
    "idle": "All caught up",
    "waiting": "Waiting on a decision",
    "overloaded": "Catching up on a backlog",
    "quiet": "Resting for now",
    "new": "Just arrived",
}
OVERRIDE_KEYS = {"date", "state", "stateWhy", "now", "nowUrl", "done", "doneUrl", "public"}


def _cut(s):
    s = " ".join(str(s or "").split())
    return s if len(s) <= TITLE_MAX else s[: TITLE_MAX - 1] + "…"


def _when(t):
    """(date, source) for a finished task: completedAt, else updatedAt labeled as a guess."""
    if t.completedAt:
        return t.completedAt, "completedAt"
    if t.updatedAt:
        return t.updatedAt, "updatedAt (guess)"
    return None, None


def read_override(config, agent_id, today):
    """Return (override dict or None, warning or None)."""
    path = config.overrides_dir / agent_id / "status.json"
    if not path.is_file():
        return None, None
    try:
        ov = json.loads(path.read_text(encoding="utf-8"))
        d = datetime.date.fromisoformat(str(ov["date"])[:10])
    except Exception as e:
        return None, f"{agent_id}: override ignored, unreadable ({e.__class__.__name__})"
    bad = set(ov) - OVERRIDE_KEYS
    if bad:
        return None, f"{agent_id}: override ignored, unknown keys {sorted(bad)}"
    if d > today:
        return None, f"{agent_id}: override ignored, dated in the future ({d})"
    age = (today - d).days
    if age > config.thresholds["overrideMaxAgeDays"]:
        return None, f"{agent_id}: override lapsed ({age} days old; honored for {config.thresholds['overrideMaxAgeDays']})"
    if ov.get("state") and ov["state"] not in STATES:
        return None, f"{agent_id}: override ignored, unknown state '{ov['state']}'"
    pub = ov.get("public") or {}
    for k, v in pub.items():
        leak = sanitize.problems(v, config.public_deny)
        if leak:
            return None, f"{agent_id}: override ignored, public.{k} {leak[0]}"
    return ov, None


ENTRY_RE = re.compile(r"^##\s+(\d{4}-\d{2}-\d{2})\b")


def inbox_entries(path):
    """Dates of the entries in a markdown inbox: one `## YYYY-MM-DD ...` heading per message."""
    if path is None or not path.is_file():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        m = ENTRY_RE.match(line)
        if m:
            try:
                out.append(datetime.date.fromisoformat(m.group(1)))
            except ValueError:
                pass
    return sorted(out)


def read_receipts(config):
    """Latest inbox read per agent, from the read-receipt log (one JSON object per line)."""
    last = {}
    p = config.inbox_reads_path
    if not p.is_file():
        return last
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            r = json.loads(line)
            d = datetime.date.fromisoformat(str(r["at"])[:10])
        except Exception:
            continue
        a = r.get("agent")
        if a and (a not in last or d > last[a]):
            last[a] = d
    return last


def inbox_status(config, agent, receipts):
    if agent.inbox_is_url:
        return {"kind": "url", "lastRead": _iso(receipts.get(agent.id)), "unreadSince": None, "unread": 0}
    entries = inbox_entries(agent.path(agent.inbox))
    lr = receipts.get(agent.id)
    newer = [d for d in entries if lr is None or d > lr]
    return {
        "kind": "file", "lastEntry": _iso(entries[-1] if entries else None), "lastRead": _iso(lr),
        "unread": len(newer), "unreadSince": _iso(newer[0] if newer else None),
    }


def _iso(d):
    return d.isoformat() if d else None


def derive_agent(config, agent, tasks, today, override=None, inbox=None):
    th = config.thresholds
    human = config.human["name"]
    mine = [t for t in tasks if t.agent == agent.id]
    own_open = [t for t in mine if t.owner == "agent" and t.status in OPEN]
    past_due = [t for t in own_open if t.due and t.due < today]
    soon = today + datetime.timedelta(days=th["busyWithinDays"])
    busy_rows = [t for t in own_open if t.status == "doing" or (t.due and t.due <= soon)]
    wait_until = today + datetime.timedelta(days=th["waitingWithinDays"])
    on_human = [t for t in mine if t.owner == "human" and t.status in OPEN + ("waiting",) and t.due and t.due <= wait_until]
    waiting_rows = [t for t in mine if t.status == "waiting" and t.owner == "agent"]
    done = []
    for t in mine:
        if t.status == "done":
            d, src = _when(t)
            if d and d <= today:
                done.append((d, src, t))
    done.sort(key=lambda x: (x[0], x[2].id), reverse=True)
    last = done[0] if done else None

    def by_due(rows):
        return sorted(rows, key=lambda t: (t.due or datetime.date.max, t.id))

    if not mine:
        state, why = "new", "No tasks in the source yet"
    elif len(past_due) >= th["overloadedPastDue"]:
        state, why = "overloaded", f"{len(past_due)} of its own tasks past due"
    elif busy_rows:
        doing = [t for t in busy_rows if t.status == "doing"]
        state = "busy"
        why = f"{len(doing)} in progress, {len(busy_rows) - len(doing)} due within {th['busyWithinDays']} days"
    elif on_human or waiting_rows:
        state = "waiting"
        why = (f"{len(on_human)} waiting on {human}" if on_human else f"{len(waiting_rows)} waiting on another agent")
    elif last and (today - last[0]).days <= th["quietAfterDays"]:
        state, why = "idle", "Nothing due soon"
    else:
        state, why = "quiet", f"Nothing finished in {th['quietAfterDays']} days"
    if past_due and state != "overloaded":
        why += f", {len(past_due)} past due"

    blocked = None
    if on_human:
        b = by_due(on_human)[0]
        blocked = {"on": "human", "n": len(on_human), "title": _cut(b.title), "url": b.url}
    elif waiting_rows:
        b = by_due(waiting_rows)[0]
        blocked = {"on": "agent", "n": len(waiting_rows), "title": _cut(b.title), "url": b.url}

    doing = [t for t in own_open if t.status == "doing"]
    nxt = (doing and by_due(doing)[0]) or (own_open and by_due(own_open)[0]) or None
    if nxt:
        now = _cut(nxt.title) if nxt in busy_rows else "Next: " + _cut(nxt.title)
        now_url = nxt.url
    elif blocked:
        now, now_url = "Waiting: " + blocked["title"], blocked["url"]
    else:
        now, now_url = "Nothing open", None

    rec = {
        "id": agent.id, "name": agent.name, "role": agent.role, "parent": agent.parent,
        "state": state, "stateWhy": why,
        "now": now, "nowUrl": now_url,
        "done": _cut(last[2].title) if last else "Nothing finished yet",
        "doneUrl": last[2].url if last else None,
        "date": _iso(last[0]) if last else None,
        "doneDateFrom": last[1] if last else None,
        "blocked": blocked,
        "counts": {
            "open": len(own_open), "pastDue": len(past_due), "doing": len(doing),
            "onHuman": len(on_human), "waiting": len(waiting_rows), "done": len(done),
        },
        "openTasks": [t.as_dict() for t in by_due([t for t in mine if t.status in OPEN + ("waiting",)])],
        "override": None,
        "inbox": inbox,
        "public": {"role": agent.public_role, "now": PUBLIC_NOW[state],
                   "done": "Finished a task recently" if last and (today - last[0]).days <= th["quietAfterDays"] else "Nothing finished lately"},
    }
    if override:
        for k in ("state", "stateWhy", "now", "nowUrl", "done", "doneUrl"):
            if override.get(k):
                rec[k] = _cut(override[k]) if k in ("now", "done", "stateWhy") else override[k]
        if override.get("done"):
            rec["date"], rec["doneDateFrom"] = str(override["date"])[:10], "override"
        if override.get("state"):
            rec["public"]["now"] = PUBLIC_NOW[override["state"]]
        rec["public"].update(override.get("public") or {})
        rec["override"] = {"date": str(override["date"])[:10]}
    return rec


def derive_all(config, tasks, today):
    receipts = read_receipts(config)
    out, warnings = [], []
    for a in config.agents:
        ov, warn = read_override(config, a.id, today)
        if warn:
            warnings.append(warn)
        out.append(derive_agent(config, a, tasks, today, ov, inbox_status(config, a, receipts)))
    return out, warnings


def human_load(config, tasks, today):
    """The human's own open tasks due today or earlier, against the optional cap."""
    cap = config.human.get("cap") or {}
    mine = [t for t in tasks if t.owner == "human" and t.status in OPEN + ("waiting",)]
    due_now = [t for t in mine if t.due and t.due <= today]
    week_end = today + datetime.timedelta(days=6)
    week = [t for t in mine if t.due and t.due <= week_end]
    res = {"dueNow": len(due_now), "dueThisWeek": len(week), "perDay": cap.get("perDay"), "perWeek": cap.get("perWeek")}
    over = (cap.get("perDay") is not None and len(due_now) > cap["perDay"]) or (
        cap.get("perWeek") is not None and len(week) > cap["perWeek"])
    res["over"] = bool(over)
    return res
