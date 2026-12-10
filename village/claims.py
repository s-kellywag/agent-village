"""Claim files: one writer per job per day, whatever runs the schedule.

Before a scheduled job does anything, it claims `state/claims/<job>/<date>.json`. The file is created
with O_EXCL, so on one machine two runners can never both get it. Across machines, commit and push
the claim file before working: the second machine's push is rejected (or its pull brings the file in),
and it must stop. That gives any scheduler (cron, launchd, GitHub Actions, a cloud routine) the same
lock without needing to push special git refs.
"""
import datetime
import json
import os
import re

SAFE = re.compile(r"^[A-Za-z0-9._-]+$")


def claim_path(root, job, date):
    if not SAFE.match(job):
        raise ValueError(f"job name '{job}' may use letters, digits, dot, dash and underscore only")
    return root / job / f"{date.isoformat()}.json"


def claim(root, job, date, by, now=None):
    """Return (True, path) if this caller now holds the claim, (False, existing claim dict) if not."""
    path = claim_path(root, job, date)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    except FileExistsError:
        try:
            return False, json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return False, {"by": "unknown", "note": "claim file exists but is unreadable"}
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump({"job": job, "date": date.isoformat(), "by": by,
                   "at": (now or datetime.datetime.now(datetime.timezone.utc)).isoformat(timespec="seconds")}, f)
        f.write("\n")
    return True, path
