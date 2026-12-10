"""Local file adapter: the default, and the demo's.

The file is YAML or JSON:

    generatedAt: 2026-12-10      # when this snapshot was last written (drives the data-age check)
    tasks:
      - {id: T1, title: "...", agent: ops, status: todo, owner: agent, due: 2026-12-11}

`owner` is `agent` (default) or the human's id. `completedAt` should be set when a task is done;
without it the page falls back to `updatedAt` and labels the date a guess.
"""
import json

from ..config import resolve
from ..errors import SourceError


def read_file(path):
    if not path.is_file():
        raise SourceError([f"local task file not found: {path}"])
    text = path.read_text(encoding="utf-8")
    if path.suffix in (".yaml", ".yml"):
        import yaml
        data = yaml.safe_load(text) or {}
    else:
        data = json.loads(text)
    if not isinstance(data, dict) or not isinstance(data.get("tasks"), list):
        raise SourceError([f"{path.name}: expected a mapping with a 'tasks' list"])
    return data


def fetch(source, config):
    path = resolve(config.base, source.get("path", "tasks.yaml"))
    data = read_file(path)
    rows = [dict(r) for r in data["tasks"]]
    gen = data.get("generatedAt")
    return rows, {"name": path.name, "fetchedAt": str(gen)[:10] if gen else None}
