"""Build small throwaway villages in a temp folder (JSON configs, so no PyYAML needed)."""
import json
import pathlib
import shutil
import tempfile

from village import config as cfgmod

ROOT = pathlib.Path(__file__).resolve().parents[1]
DEMO = ROOT / "examples" / "demo-household" / "village.yaml"
TODAY = "2026-12-10"
COLORS = ["#3b7dd8", "#8e5cc7", "#2f9e6e", "#e0663f", "#c9a227", "#5aa05a", "#d64545", "#4aa3d9", "#7a5230", "#e85d9a",
          "#1f6f8b", "#9c27b0", "#607d8b", "#ff7043", "#43a047", "#5c6bc0", "#8d6e63", "#26a69a", "#ec407a", "#7e57c2"]


def agent(i, parent=None, station="desk", **kw):
    a = {"id": i, "name": kw.pop("name", i.title()), "role": f"Role of {i}", "publicRole": "Doing things",
         "charter": f"agents/{i}/CHARTER.md", "inbox": f"agents/{i}/INBOX.md", "taskSource": {}}
    look = {"kind": "person", "outfit": kw.pop("outfit", None)}
    if parent:
        a["parent"] = parent
    elif station:
        look["station"] = {"type": station}
    a["look"] = {k: v for k, v in look.items() if v is not None}
    a.update(kw)
    return a


class Village:
    """A temp village. Pass agents (dicts) and tasks (dicts); files are written for every agent."""

    def __init__(self, agents, tasks=(), extra=None, write_charters=True, write_inboxes=True):
        self.dir = pathlib.Path(tempfile.mkdtemp(prefix="village-test-"))
        for n, a in enumerate(agents):
            if "outfit" not in a["look"] and not a.get("parent"):
                a["look"]["outfit"] = COLORS[n] if n < len(COLORS) else f"#{n:02x}6080"
        raw = {"version": 1, "title": "Test village", "human": {"id": "pat", "name": "Pat Placeholder"}, "today": TODAY,
               "timezone": "UTC", "taskSource": {"adapter": "local", "path": "tasks.json"}, "agents": agents}
        raw.update(extra or {})
        self.raw = raw
        (self.dir / "tasks.json").write_text(json.dumps({"generatedAt": TODAY, "tasks": list(tasks)}))
        for a in agents:
            d = self.dir / "agents" / a["id"]
            d.mkdir(parents=True, exist_ok=True)
            if write_charters:
                (d / "CHARTER.md").write_text(f"# {a['id']}\n\n## Mandate\nx\n\n## Scope\nx\n\n## Escalate, do not decide\nx\n")
            if write_inboxes:
                (d / "INBOX.md").write_text(f"# {a['id']} inbox\n")
        self.save()

    def save(self):
        (self.dir / "village.json").write_text(json.dumps(self.raw))

    @property
    def path(self):
        return self.dir / "village.json"

    def write(self, rel, text):
        p = self.dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text if isinstance(text, str) else json.dumps(text))
        return p

    def load(self):
        return cfgmod.load(self.path)

    def cleanup(self):
        shutil.rmtree(self.dir, ignore_errors=True)


def task(tid, agent_id, status="todo", due=None, owner="agent", **kw):
    t = {"id": tid, "title": kw.pop("title", f"Task {tid}"), "agent": agent_id, "status": status, "owner": owner, "due": due,
         "url": f"https://tasks.example/{tid}"}
    t.update(kw)
    return t
