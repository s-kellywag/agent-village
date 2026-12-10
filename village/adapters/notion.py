"""Notion database adapter (EXPERIMENTAL: tested against recorded fixtures only).

A deterministic API read, not an agent following prose steps. Config:

  taskSource:
    adapter: notion
    database: <your database id>          # placeholder in the examples; never commit a real one you mind sharing
    tokenEnv: NOTION_TOKEN                # integration token, from the environment only
    fixture: path/to/recorded.json        # optional: read a recorded query response instead (no network)
    properties:                           # your column names
      title: Name
      agent: Agent                        # a select (or status) property holding the agent id
      status: Status
      owner: Owner                        # select; the human's id means the human owns it
      due: Due
      completedAt: Completed

`updatedAt` is the page's own last_edited_time.
"""
import json
import os
import urllib.request

from ..config import resolve
from ..errors import SourceError

DEFAULT_PROPS = {"title": "Name", "agent": "Agent", "status": "Status", "owner": "Owner", "due": "Due", "completedAt": "Completed"}


def _value(prop):
    if not prop:
        return None
    t = prop.get("type")
    v = prop.get(t)
    if t == "title" or t == "rich_text":
        return "".join(x.get("plain_text", "") for x in v or [])
    if t in ("select", "status"):
        return (v or {}).get("name")
    if t == "date":
        return (v or {}).get("start")
    if t == "people":
        return (v[0].get("name") if v else None)
    if t in ("checkbox", "number", "url"):
        return v
    return None


def to_rows(pages, props):
    p = dict(DEFAULT_PROPS)
    p.update(props or {})
    rows = []
    for page in pages:
        pr = page.get("properties", {})
        rows.append({
            "id": page.get("id"), "title": _value(pr.get(p["title"])), "agent": _value(pr.get(p["agent"])),
            "status": _value(pr.get(p["status"])), "owner": _value(pr.get(p["owner"])),
            "due": _value(pr.get(p["due"])), "completedAt": _value(pr.get(p["completedAt"])),
            "url": page.get("url"), "updatedAt": page.get("last_edited_time"),
        })
    return rows


def _live(database, token_env):  # pragma: no cover - network; exercised only by real users
    token = os.environ.get(token_env or "NOTION_TOKEN")
    if not token:
        raise SourceError([f"notion: set {token_env or 'NOTION_TOKEN'} in the environment"])
    pages, cursor = [], None
    while True:
        body = {"page_size": 100}
        if cursor:
            body["start_cursor"] = cursor
        req = urllib.request.Request(f"https://api.notion.com/v1/databases/{database}/query",
                                     data=json.dumps(body).encode(), method="POST")
        req.add_header("Authorization", f"Bearer {token}")
        req.add_header("Notion-Version", "2022-06-28")
        req.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(req, timeout=30) as r:
            res = json.load(r)
        pages.extend(res.get("results", []))
        if not res.get("has_more"):
            return pages
        cursor = res.get("next_cursor")


def fetch(source, config):
    if source.get("fixture"):
        path = resolve(config.base, source["fixture"])
        if not path.is_file():
            raise SourceError([f"notion fixture not found: {path}"])
        rec = json.loads(path.read_text(encoding="utf-8"))
        pages, fetched = rec["results"], rec.get("recordedAt")
    else:
        if not source.get("database"):
            raise SourceError(["notion: taskSource.database is required"])
        pages, fetched = _live(source["database"], source.get("tokenEnv")), config.today().isoformat()
    return to_rows(pages, source.get("properties")), {"name": "notion", "fetchedAt": fetched}
