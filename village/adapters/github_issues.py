"""GitHub Issues adapter.

Mapping is by labels only:
  agent:<id>        which agent the issue belongs to (required to be shown)
  status:<value>    doing / waiting / todo ... (an open issue with no status label is `todo`)
  owner:<human id>  the human must act (otherwise the agent owns it)
  due:YYYY-MM-DD    due date (else the milestone's due date)
A closed issue is `done` (or `cancelled` when closed as not planned); `completedAt` is `closed_at`.

Source config:
  taskSource: {adapter: github-issues, repo: owner/name, fixture: path/to/recorded.json, tokenEnv: GITHUB_TOKEN}
With `fixture`, the adapter reads a recorded API response and makes no network call (tests and
demos). Without it, it calls the GitHub REST API read-only with the token from `tokenEnv`.
"""
import json
import os
import urllib.request

from ..config import resolve
from ..errors import SourceError

API = "https://api.github.com"


def _live(repo, token_env):  # pragma: no cover - network; exercised only by real users
    token = os.environ.get(token_env or "GITHUB_TOKEN")
    out, page = [], 1
    while True:
        req = urllib.request.Request(f"{API}/repos/{repo}/issues?state=all&per_page=100&page={page}")
        req.add_header("Accept", "application/vnd.github+json")
        if token:
            req.add_header("Authorization", f"Bearer {token}")
        with urllib.request.urlopen(req, timeout=30) as r:
            batch = json.load(r)
        out.extend(batch)
        if len(batch) < 100:
            return out
        page += 1


def to_rows(issues, human_id):
    rows = []
    for it in issues:
        if "pull_request" in it:
            continue
        labels = [l["name"] if isinstance(l, dict) else str(l) for l in it.get("labels", [])]
        lab = {}
        for name in labels:
            if ":" in name:
                k, v = name.split(":", 1)
                lab.setdefault(k.strip(), v.strip())
        if it.get("state") == "closed":
            status = "cancelled" if it.get("state_reason") == "not_planned" else "done"
        else:
            status = lab.get("status", "todo")
        due = lab.get("due") or ((it.get("milestone") or {}).get("due_on") or None)
        rows.append({
            "id": f"#{it['number']}", "title": it.get("title"), "agent": lab.get("agent"),
            "status": status, "owner": "human" if lab.get("owner") == human_id else "agent",
            "due": due, "completedAt": it.get("closed_at") if status == "done" else None,
            "url": it.get("html_url"), "updatedAt": it.get("updated_at"),
        })
    return rows


def fetch(source, config):
    repo = source.get("repo")
    if not repo:
        raise SourceError(["github-issues: taskSource.repo (owner/name) is required"])
    if source.get("fixture"):
        path = resolve(config.base, source["fixture"])
        if not path.is_file():
            raise SourceError([f"github-issues fixture not found: {path}"])
        rec = json.loads(path.read_text(encoding="utf-8"))
        issues, fetched = rec["issues"], rec.get("recordedAt")
    else:
        issues, fetched = _live(repo, source.get("tokenEnv")), config.today().isoformat()
    return to_rows(issues, config.human["id"]), {"name": f"github:{repo}", "fetchedAt": fetched}
