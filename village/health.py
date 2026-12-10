"""Health: a stale task source or a failed scheduled job becomes a CRITICAL item at the top of the page.

Data age: each task source reports when its data was fetched (`generatedAt` in a local file, the
recording date of a fixture, today for a live read). Past `dataAmberAfterDays` the page goes amber;
past `dataRedAfterDays` it goes red and a critical item is raised. A source with no date is red: a
page that cannot say how old it is is never shown as green.

Job logs: one JSON file per scheduled job in the `jobs` folder:
    {"job": "nightly-runner", "lastRun": "2026-12-10", "status": "ok" (anything else is a failure), "message": "...", "maxAgeDays": 2}
A status other than "ok", or a last run older than maxAgeDays, is a critical item.
"""
import datetime
import json


def data_age(sources, config, today):
    th = config.thresholds
    worst, items = "green", []
    rank = {"green": 0, "amber": 1, "red": 2}
    for s in sources:
        f = s.get("fetchedAt")
        if not f:
            level, age = "red", None
        else:
            age = (today - datetime.date.fromisoformat(str(f)[:10])).days
            level = "amber" if age < 0 else "red" if age > th["dataRedAfterDays"] else "amber" if age > th["dataAmberAfterDays"] else "green"
        s["age"], s["level"] = age, level
        if rank[level] > rank[worst]:
            worst = level
        if age is not None and age < 0:
            items.append({"kind": "future-source", "title": f"Task source '{s['name']}' is dated in the future", "detail": f"generated {f}"})
        if level == "red":
            items.append({"kind": "stale-source", "title": f"Task source '{s['name']}' is stale",
                          "detail": "no date on the data" if age is None else f"data is {age} days old (red after {th['dataRedAfterDays']})"})
    return worst, items


def job_items(config, today):
    items, jobs = [], []
    d = config.jobs_path
    if not d.is_dir():
        return items, jobs
    for p in sorted(d.glob("*.json")):
        try:
            j = json.loads(p.read_text(encoding="utf-8"))
            last = datetime.date.fromisoformat(str(j["lastRun"])[:10])
        except Exception as e:
            items.append({"kind": "job-log", "title": f"Job log {p.name} is unreadable", "detail": e.__class__.__name__})
            continue
        name = j.get("job", p.stem)
        age = (today - last).days
        max_age = int(j.get("maxAgeDays", 2))
        jobs.append({"job": name, "lastRun": last.isoformat(), "status": j.get("status"), "age": age})
        if j.get("status") != "ok":
            items.append({"kind": "job-failed", "title": f"Scheduled job '{name}' failed",
                          "detail": f"last run {last.isoformat()}: {str(j.get('message', ''))[:140]}"})
        elif age > max_age:
            items.append({"kind": "job-missed", "title": f"Scheduled job '{name}' has not run",
                          "detail": f"last run {last.isoformat()}, {age} days ago (expected within {max_age})"})
    return items, jobs


def check(config, sources, today):
    level, items = data_age(sources, config, today)
    jitems, jobs = job_items(config, today)
    return {"level": level, "critical": items + jitems, "jobs": jobs, "sources": sources}
