"""`village build`: fetch -> derive -> cast -> layout -> render, in that order, in one process.

The order is code, not a checklist, so a page can never be rendered from a scene that was not
rebuilt first. Output goes to `--out` (default `dist/`), which is never committed:
  village.html               the full page (private: task titles and links)
  village-card.html          the same scene as a compact card for embedding
  public/village-card.html   the public card: fixed generic lines only, no titles, links or counts
  village.json               the derived data, for other tools
"""
import datetime
import json
import pathlib

from . import adapters, cast, derive, health, layout
from . import questions as qmod
from . import sanitize
from .errors import BuildError

TEMPLATE = pathlib.Path(__file__).parent / "template" / "village.html"


def collect(config, today=None):
    """Everything the page needs, as one dict (no files written)."""
    today = config.today(today)
    tasks, unmapped, sources = adapters.fetch_all(config)
    records, warnings = derive.derive_all(config, tasks, today)
    shown, off = cast.rank(records, config, today)
    lay, places = layout.place(config, {r["id"] for r in shown})
    for r in shown:
        r["avatar"] = dict(places[r["id"]], look=_look(config.by_id[r["id"]]))
    for r in records:
        par = r.get("parent")
        r["parentName"] = config.by_id[par].name if par else None
        kids = config.children(r["id"])
        r["companions"] = [{"id": k.id, "name": k.name} for k in kids] or None
    try:
        reg = qmod.load(config.questions_path)
    except ValueError as e:
        raise BuildError([str(e)])
    bad = qmod.lint(reg, set(config.by_id))
    if bad:
        raise BuildError(["question register: " + b for b in bad])
    q = qmod.unread(reg, today, config.thresholds["answeredStaleAfterDays"], config.thresholds["silenceDays"])
    hl = health.check(config, sources, today)
    for r in records:
        r["questions"] = {"open": sum(1 for x in q["open"] if x["agent"] == r["id"]),
                          "unread": sum(1 for x in q["unread"] if x["agent"] == r["id"])}
    return {
        "title": config.title,
        "asOf": today.isoformat(),
        "timezone": config.timezone,
        "human": {"id": config.human["id"], "name": config.human["name"]},
        "thresholds": config.thresholds,
        "health": hl,
        "humanLoad": derive.human_load(config, tasks, today),
        "questions": {k: [_q(x) for x in v] for k, v in q.items()},
        "warnings": warnings,
        "unmapped": [t.as_dict() for t in unmapped],
        "dris": shown,
        "offstage": off,
        "layout": lay,
    }


def _q(x):
    return {k: x.get(k) for k in ("id", "agent", "title", "due", "answeredAt", "answer", "recommendation", "reversible", "links")}


def _look(agent):
    look = dict(agent.look or {})
    look.setdefault("kind", "person")
    look.setdefault("hat", "none")
    return look


def public_view(data, deny):
    """The public card's data: generic lines only. Refuses (BuildError) if any public text leaks."""
    problems = []

    def pub(r):
        out = {
            "id": r["id"], "name": r["name"], "state": r["state"], "parent": r.get("parent"),
            "parentName": r.get("parentName"), "companions": [c for c in (r.get("companions") or []) if not sanitize.problems(c["name"], deny)] or None,
            "role": r["public"]["role"], "now": r["public"]["now"], "done": r["public"]["done"],
            "date": None, "counts": {"pastDue": 0, "onHuman": 0}, "blocked": None,
            "cast": r["cast"],
        }
        if "avatar" in r:
            out["avatar"] = r["avatar"]
        for k in ("name", "role", "now", "done"):
            for p in sanitize.problems(out[k], deny):
                problems.append(f"public card, agent '{r['id']}', {k}: {p}: '{out[k]}'")
        return out

    for p in sanitize.problems(data["title"], deny):
        problems.append(f"public card, title: {p}: '{data['title']}'")
    view = {
        "title": data["title"], "asOf": None, "public": True,
        "human": {"name": "the human"}, "health": {"level": data["health"]["level"], "critical": []},
        "humanLoad": None, "questions": {"unread": [], "open": [], "silent": [], "stale": []}, "warnings": [],
        "dris": [pub(r) for r in data["dris"]], "offstage": [], "layout": data["layout"], "thresholds": data["thresholds"],
    }
    if problems:
        raise BuildError(problems)
    return view


def render(data, mode):
    tpl = TEMPLATE.read_text(encoding="utf-8")
    blob = json.dumps(data, ensure_ascii=False, sort_keys=True).replace("</", "<\\/")
    title = data["title"] + (" (card)" if mode != "full" else "")
    return (tpl.replace("__MODE__", mode).replace("__TITLE__", _esc(title)).replace("__VILLAGE_DATA__", blob))


def _esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def build(config, out_dir, today=None):
    data = collect(config, today)
    pv = public_view(data, config.public_deny + [config.human["name"]] + config.human["name"].split())
    out = pathlib.Path(out_dir)
    (out / "public").mkdir(parents=True, exist_ok=True)
    (out / "village.html").write_text(render(data, "full"), encoding="utf-8")
    (out / "village-card.html").write_text(render(data, "card"), encoding="utf-8")
    (out / "public" / "village-card.html").write_text(render(pv, "card"), encoding="utf-8")
    data_out = dict(data, generatedAt=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"))
    (out / "village.json").write_text(json.dumps(data_out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return data
