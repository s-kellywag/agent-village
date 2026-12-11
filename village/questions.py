"""The question register: every question an agent puts to the human, and what became of the answer.

One JSON file (`questions` in the config, default state/questions.json):

    {"questions": [ {
        "id": "Q-001", "agent": "ops", "title": "Which weekend for the gutter clean?",
        "askedOn": "2026-12-08", "due": "2026-12-09",
        "options": ["Sat 12th", "Sat 19th"], "recommendation": "Sat 12th: the forecast is dry",
        "links": ["agents/ops/INBOX.md"], "reversible": true,
        "answeredAt": null, "answer": null, "actedOn": null } ] }

The fields are fixed (a closed schema, see schemas/questions.schema.json). Two checks read it:
  lint    every question is dated, has at least two options, a recommendation and a link
  unread  answers no agent has acted on yet (and which of them are stale), plus questions left
          unanswered past `silenceDays` (reversible ones may go ahead with the recommendation)
"""
import datetime
import json

KEYS = {"id", "agent", "title", "askedOn", "due", "options", "recommendation", "links", "reversible",
        "answeredAt", "answer", "actedOn"}
REQUIRED = ("id", "agent", "title", "askedOn", "due", "options", "recommendation", "links", "reversible")


def _d(v):
    return datetime.date.fromisoformat(str(v)[:10])


def load(path):
    if not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("questions"), list):
        raise ValueError(f"{path.name}: expected {{\"questions\": [...]}}")
    return data["questions"]


def lint(questions, agent_ids):
    errs, seen = [], set()
    for i, q in enumerate(questions):
        if not isinstance(q, dict):
            errs.append(f"question #{i}: must be an object")
            continue
        qid = q.get("id") or f"#{i}"
        w = f"question {qid}"
        for k in set(q) - KEYS:
            errs.append(f"{w}: unknown key '{k}'")
        for k in REQUIRED:
            if q.get(k) in (None, "", []):
                errs.append(f"{w}: '{k}' is required")
        if qid in seen:
            errs.append(f"{w}: duplicate id")
        seen.add(qid)
        if q.get("agent") and q["agent"] not in agent_ids:
            errs.append(f"{w}: agent '{q['agent']}' is not in the config")
        dates = {}
        for k in ("askedOn", "due", "answeredAt", "actedOn"):
            if q.get(k):
                try:
                    dates[k] = _d(q[k])
                except ValueError:
                    errs.append(f"{w}: {k} '{q[k]}' is not a date")
        if "askedOn" in dates and "due" in dates and dates["due"] < dates["askedOn"]:
            errs.append(f"{w}: due is before askedOn")
        if q.get("options") is not None and not isinstance(q.get("options"), list):
            errs.append(f"{w}: options must be a list")
        elif isinstance(q.get("options"), list) and 0 < len(q["options"]) < 2:
            errs.append(f"{w}: give at least two options")
        if q.get("links") is not None and not isinstance(q.get("links"), list):
            errs.append(f"{w}: links must be a list")
        if "reversible" in q and not isinstance(q["reversible"], bool):
            errs.append(f"{w}: reversible must be true or false")
        if q.get("answeredAt") and not q.get("answer"):
            errs.append(f"{w}: answeredAt is set but answer is empty")
        if q.get("actedOn") and not q.get("answeredAt"):
            errs.append(f"{w}: actedOn is set but the question has no answer")
        if "actedOn" in dates and "answeredAt" in dates and dates["actedOn"] < dates["answeredAt"]:
            errs.append(f"{w}: actedOn is before answeredAt")
    return errs


def unread(questions, today, stale_after, silence_days):
    """Return {'unread': [...], 'stale': [...], 'silent': [...], 'open': [...]} (each a list of questions)."""
    out = {"unread": [], "stale": [], "silent": [], "open": []}
    for q in questions:
        if q.get("answeredAt") and not q.get("actedOn"):
            out["unread"].append(q)
            if (today - _d(q["answeredAt"])).days > stale_after:
                out["stale"].append(q)
        elif not q.get("answeredAt"):
            out["open"].append(q)
            if q.get("due") and (today - _d(q["due"])).days >= silence_days:
                out["silent"].append(q)
    return out


def report_lines(res, today):
    lines = [f"answered-unread: {len(res['unread'])}"]
    for q in res["unread"]:
        age = (today - _d(q["answeredAt"])).days
        flag = "  STALE" if q in res["stale"] else ""
        lines.append(f"  [{q['agent']}] {q['id']} answered {str(q['answeredAt'])[:10]} ({age}d ago){flag}: {q['title'][:90]}")
        lines.append(f"    answer: {str(q.get('answer', ''))[:110]}")
    lines.append(f"open: {len(res['open'])}")
    for q in res["open"]:
        if q in res["silent"]:
            what = ("may proceed with the recommendation (reversible)" if q.get("reversible")
                    else "NOT reversible: chase the answer, do not proceed")
            lines.append(f"  [{q['agent']}] {q['id']} unanswered since {q['due']}: {what}: {q['recommendation'][:80]}")
        else:
            due = f"due {q['due']}" if q.get("due") else "no due date"
            lines.append(f"  [{q['agent']}] {q['id']} waiting, {due}: {q['title'][:90]}")
    return lines
