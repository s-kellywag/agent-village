"""Task-source adapters behind one interface.

Every adapter turns its source into a list of `Task` rows with the same fields:
    id, title, agent, status, owner, due, completedAt, url, updatedAt
(plus the optional `redates` and `doneWhen`). Status is normalized to one of
todo / doing / waiting / done / cancelled through the config's status map, so the rest of the
village never sees a source's own vocabulary.

A task belongs to an agent only through an explicit field or label in the source
(`agent:` in the local file, an `agent:<id>` label on GitHub, a select property in Notion).
There is no keyword or name-prefix guessing.

Add an adapter: write `fetch(source, config) -> (rows, meta)` returning raw dicts with the fields
above, and register it in ADAPTERS. `normalize()` does the rest.
"""
import datetime

from ..errors import SourceError
from . import github_issues, local, notion

ADAPTERS = {
    "local": local.fetch,
    "github-issues": github_issues.fetch,
    "notion": notion.fetch,
}

FIELDS = ("id", "title", "agent", "status", "owner", "due", "completedAt", "url", "updatedAt")


class Task:
    __slots__ = FIELDS + ("redates", "doneWhen", "source")

    def __init__(self, **kw):
        for k in self.__slots__:
            setattr(self, k, kw.get(k))
        self.redates = int(kw.get("redates") or 0)

    def as_dict(self):
        d = {k: getattr(self, k) for k in FIELDS}
        for k in ("due", "completedAt", "updatedAt"):
            if d[k] is not None:
                d[k] = d[k].isoformat()
        d["redates"] = self.redates
        if self.doneWhen:
            d["doneWhen"] = self.doneWhen
        return d

    def __repr__(self):
        return f"Task({self.id!r}, {self.agent!r}, {self.status!r})"


def _date(v, field, rid, problems):
    if v in (None, ""):
        return None
    if isinstance(v, datetime.datetime):
        return v.date()
    if isinstance(v, datetime.date):
        return v
    try:
        return datetime.date.fromisoformat(str(v)[:10])
    except ValueError:
        problems.append(f"task {rid}: {field} '{v}' is not a date")
        return None


def normalize(rows, status_map, human_id, source_name):
    """Raw adapter rows -> Task objects. Raises SourceError listing every bad row."""
    problems, out, seen = [], [], set()
    for i, r in enumerate(rows):
        rid = r.get("id")
        if not rid:
            problems.append(f"{source_name} row {i}: no id")
            continue
        rid = str(rid)
        if rid in seen:
            problems.append(f"{source_name}: duplicate task id {rid}")
        seen.add(rid)
        if not r.get("title"):
            problems.append(f"task {rid}: no title")
        raw_status = str(r.get("status") or "").strip().lower()
        status = status_map.get(raw_status)
        if status is None:
            problems.append(f"task {rid}: status '{r.get('status')}' is not in the status map; add it to taskSource.statusMap")
        owner = r.get("owner") or "agent"
        owner = "human" if owner in ("human", human_id) else "agent"
        out.append(Task(
            id=rid, title=str(r.get("title") or ""), agent=r.get("agent"), status=status, owner=owner,
            due=_date(r.get("due"), "due", rid, problems),
            completedAt=_date(r.get("completedAt"), "completedAt", rid, problems),
            updatedAt=_date(r.get("updatedAt"), "updatedAt", rid, problems),
            url=r.get("url"), redates=r.get("redates"), doneWhen=r.get("doneWhen"), source=source_name,
        ))
    if problems:
        raise SourceError(problems)
    return out


def fetch_all(config):
    """Read every task source the config names, once each. Returns (tasks, unmapped, sources)."""
    human_id = config.human["id"]
    default = config.task_source
    groups = {}  # source key -> (source dict, [agent ids that read their rows from it])
    for a in config.agents:
        src = dict(default)
        own = a.task_source or {}
        if own.get("adapter"):
            src = dict(own)
        else:
            src.update({k: v for k, v in own.items() if k != "filter"})
        key = (src.get("adapter"), str(src.get("path") or src.get("repo") or src.get("database") or src.get("fixture")))
        groups.setdefault(key, (src, []))[1].append(a)
    tasks, unmapped, sources = [], [], []
    for key, (src, agents) in groups.items():
        fetch = ADAPTERS[src["adapter"]]
        rows, meta = fetch(src, config)
        rows = normalize(rows, config.status_map(src), human_id, meta.get("name", src["adapter"]))
        ids = {a.id for a in agents}
        # an agent may narrow its rows further with filter: {field: value}
        filters = {a.id: (a.task_source or {}).get("filter") or {} for a in agents}
        for t in rows:
            if t.agent in ids and all(str(getattr(t, f, None)) == str(v) for f, v in filters[t.agent].items()):
                tasks.append(t)
            else:
                unmapped.append(t)  # no agent, an unknown agent, or filtered out: listed, never dropped silently
        sources.append(dict(meta, adapter=src["adapter"], agents=sorted(ids), rows=len(rows)))
    return tasks, unmapped, sources
