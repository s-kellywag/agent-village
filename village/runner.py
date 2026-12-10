"""The sample runner's two rules, as code an unattended agent run calls.

1. Work list: every agent-owned open task due by tomorrow, oldest due first (`village runner`).
2. Re-date cap: an agent that cannot finish a task calls `village redate <id> --reason ...`.
   Up to `redateCap` times (default 2) that moves the due date to tomorrow and counts it.
   The next attempt is refused: the task turns into ONE decision question for the human
   (in the register, with options and a recommendation), and the task waits on the human.
   So a run can never end by quietly pushing the same task forward forever, and it never ends
   on an open-ended question either: the question is filed, dated, and carries a recommendation.

Writes go to the local task file only (other adapters are read-only in this kit).
"""
import datetime
import json

from .adapters import local as local_adapter
from .config import resolve
from .errors import VillageError


def work_list(tasks, today):
    tomorrow = today + datetime.timedelta(days=1)
    rows = [t for t in tasks if t.owner == "agent" and t.status in ("todo", "doing") and t.due and t.due <= tomorrow]
    return sorted(rows, key=lambda t: (t.due, t.id))


def decide_redate(task, cap, today, reason):
    """Pure rule. task: dict from the local file. Returns ('redated', new_task) or ('question', new_task, question)."""
    n = int(task.get("redates") or 0)
    if n < cap:
        new = dict(task, due=(today + datetime.timedelta(days=1)).isoformat(), redates=n + 1)
        return ("redated", new)
    q = {
        "id": f"Q-{task['id']}",
        "agent": task["agent"],
        "title": f"Re-dated {n} times, now needs a decision: {task['title']}",
        "askedOn": today.isoformat(),
        "due": (today + datetime.timedelta(days=1)).isoformat(),
        "options": ["Unblock it (say what is missing)", "Re-scope it into a smaller task", "Drop it"],
        "recommendation": f"Re-scope it: {reason}" if reason else "Re-scope it into a smaller task",
        "links": [task["url"]] if task.get("url") else [f"task {task['id']}"],
        "reversible": True,
        "answeredAt": None, "answer": None, "actedOn": None,
    }
    new = dict(task, status="waiting", owner="human", due=q["due"])
    return ("question", new, q)


def _dump(path, data):
    text = json.dumps(data, indent=2) + "\n" if path.suffix == ".json" else None
    if text is None:
        import yaml
        text = yaml.safe_dump(data, sort_keys=False, allow_unicode=True)
    path.write_text(text, encoding="utf-8")


def redate(config, task_id, today, reason=""):
    src = config.task_source
    if src.get("adapter") != "local":
        raise VillageError(["redate writes to the local task file only; the village's taskSource is not local"])
    path = resolve(config.base, src.get("path", "tasks.yaml"))
    data = local_adapter.read_file(path)
    idx = next((i for i, t in enumerate(data["tasks"]) if str(t.get("id")) == task_id), None)
    if idx is None:
        raise VillageError([f"no task {task_id} in {path.name}"])
    t = data["tasks"][idx]
    owner = t.get("owner") or "agent"
    status = config.status_map().get(str(t.get("status") or "").lower())
    if owner in ("human", config.human["id"]) or status not in ("todo", "doing"):
        raise VillageError([f"{task_id}: only an agent's own open task can be re-dated (owner {owner}, status {t.get('status')})"])
    res = decide_redate(t, config.redate_cap, today, reason)
    data["tasks"][idx] = res[1]
    if res[0] == "question":
        qp = config.questions_path
        reg = json.loads(qp.read_text(encoding="utf-8")) if qp.is_file() else {"questions": []}
        if any(q.get("id") == res[2]["id"] for q in reg["questions"]):
            raise VillageError([f"question {res[2]['id']} is already in the register; answer it rather than asking again"])
        reg["questions"].append(res[2])
        qp.parent.mkdir(parents=True, exist_ok=True)
        qp.write_text(json.dumps(reg, indent=2) + "\n", encoding="utf-8")
    _dump(path, data)
    return res
