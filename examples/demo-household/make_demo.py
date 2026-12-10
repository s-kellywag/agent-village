#!/usr/bin/env python3
"""Regenerate the demo household's data files. Everything here is invented.

    python3 examples/demo-household/make_demo.py            # rewrite the files
    python3 examples/demo-household/make_demo.py --check    # exit 1 if the committed files differ

Writes tasks.yaml, state/questions.json, state/handoffs.jsonl, state/inbox-reads.jsonl,
state/jobs/*.json and one status override. Charters and inboxes are hand-written files beside it.
All dates are offsets from TODAY, the date pinned in village.yaml, so the demo looks the same
whenever it is built. The tests check this script's output equals the committed files.
"""
import datetime
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
TODAY = datetime.date(2026, 12, 10)


def d(n):
    return (TODAY + datetime.timedelta(days=n)).isoformat()


def url(i):
    return f"https://tasks.example/household/{i}"


# id, agent, title, status, owner, due offset, completed offset (None = open), extra
T = [
    # Household Ops: busy (one in progress, one due tomorrow)
    ("OPS-1", "ops", "Collect this week's handoffs and update the shared calendar", "doing", "agent", 0, None, {}),
    ("OPS-2", "ops", "Draft the monthly household check-in agenda", "todo", "agent", 1, None, {"doneWhen": "Agenda draft linked in the ops inbox"}),
    ("OPS-3", "ops", "Chase the boiler service booking reply", "todo", "agent", 5, None, {}),
    ("OPS-4", "ops", "Sort the shared drive's scanned letters into folders", "done", "agent", -1, -1, {}),
    ("OPS-5", "ops", "Write the house rules page for guests", "done", "agent", -6, -5, {}),
    ("OPS-6", "ops", "Reconcile the chore rota with the new school timetable", "done", "agent", -9, -9, {}),
    ("OPS-7", "ops", "Approve the new chore rota", "done", "human", -4, -3, {}),
    # Study Coach: waiting on the human
    ("STU-1", "study", "Choose which evening suits the weekly practice quiz", "todo", "human", 0, None, {"doneWhen": "An evening is picked in the study inbox"}),
    ("STU-2", "study", "Read the coach's two-page summary of chapter four", "todo", "human", 0, None, {}),
    ("STU-3", "study", "Build flashcards for chapter five", "todo", "agent", 8, None, {}),
    ("STU-4", "study", "Mark last week's practice quiz and note weak topics", "done", "agent", -2, -2, {}),
    ("STU-5", "study", "Make a reading plan for the term", "done", "agent", -8, -7, {}),
    ("STU-6", "study", "Collect past quiz questions into one sheet", "done", "agent", -12, -12, {}),
    # Money Steward: overloaded (three of its own past due), totals only
    ("MON-1", "money", "Total this month's grocery receipts by week", "todo", "agent", -4, None, {"redates": 2}),
    ("MON-2", "money", "Update the savings-goal progress bar", "todo", "agent", -3, None, {"redates": 1}),
    ("MON-3", "money", "Summarize utility totals against last winter", "todo", "agent", -2, None, {}),
    ("MON-4", "money", "Draft the quarterly totals note", "todo", "agent", 2, None, {}),
    ("MON-5", "money", "Confirm the budget categories for next year", "todo", "human", 20, None, {}),
    ("MON-6", "money", "Total last month's spending by category", "done", "agent", -6, -6, {}),
    ("MON-7", "money", "Flag subscriptions that renew in January", "done", "agent", -10, None, {"updatedAt": d(-9)}),
    # Trip Planner: quiet (nothing open, last finished 12 days ago)
    ("TRP-1", "trips", "Compare three cabin options for the spring long weekend", "done", "agent", -13, -12, {}),
    ("TRP-2", "trips", "Make the packing list template", "done", "agent", -16, -15, {}),
    ("TRP-3", "trips", "Check train times for the family visit", "done", "agent", -20, -20, {}),
    ("TRP-4", "trips", "Pick the spring long weekend destination", "done", "human", -14, -13, {}),
    ("TRP-5", "trips", "Book the cabin", "cancelled", "human", -10, None, {}),
    ("TRP-6", "trips", "Gather ideas for a summer day trip", "done", "agent", -25, -24, {}),
    # Home Projects: idle (finished something two days ago, next task a week out); has an override
    ("HOM-1", "home", "Price three paint brands for the hallway", "done", "agent", -2, -2, {}),
    ("HOM-2", "home", "List the tools needed for the shelf project", "done", "agent", -5, -4, {}),
    ("HOM-3", "home", "Plan the hallway repaint in two weekends", "todo", "agent", 7, None, {}),
    ("HOM-4", "home", "Find a step-by-step guide for the leaky tap", "done", "agent", -9, -9, {}),
    ("HOM-5", "home", "Write the spring maintenance checklist", "todo", "agent", 12, None, {}),
    ("HOM-6", "home", "Measure the hallway walls", "done", "human", -3, -3, {}),
    # Garden Helper (sub-agent of Home Projects): no tasks yet, so it is "Just arrived"
]


def tasks():
    out = []
    for tid, agent, title, status, owner, due, comp, extra in T:
        row = {"id": tid, "title": title, "agent": agent, "status": status,
               "owner": "alex" if owner == "human" else "agent", "due": d(due)}
        if comp is not None:
            row["completedAt"] = d(comp)
        row["updatedAt"] = extra.get("updatedAt", d(comp if comp is not None else min(due, 0)))
        row["url"] = url(tid)
        for k in ("doneWhen", "redates"):
            if k in extra:
                row[k] = extra[k]
        out.append(row)
    return out


def tasks_yaml():
    # Written by hand (no PyYAML needed to regenerate), in a stable key order.
    lines = ["# GENERATED by make_demo.py: invented tasks for the demo household. Edit the script, not this file.",
             f"generatedAt: {TODAY.isoformat()}", "tasks:"]
    for r in tasks():
        first = True
        for k, v in r.items():
            val = json.dumps(v) if isinstance(v, str) else str(v)
            lines.append(("  - " if first else "    ") + f"{k}: {val}")
            first = False
    return "\n".join(lines) + "\n"


def questions():
    q = [
        {"id": "Q-001", "agent": "study", "title": "Which evening for the weekly practice quiz?",
         "askedOn": d(-1), "due": d(0), "options": ["Tuesday after dinner", "Thursday after dinner", "Sunday afternoon"],
         "recommendation": "Tuesday: it leaves two days to review before the weekend",
         "links": ["agents/study/INBOX.md"], "reversible": True, "answeredAt": None, "answer": None, "actedOn": None},
        {"id": "Q-002", "agent": "money", "title": "Should the grocery total include household supplies?",
         "askedOn": d(-7), "due": d(-6), "options": ["Include them", "Track them separately"],
         "recommendation": "Track them separately so the grocery trend stays comparable",
         "links": ["agents/money/INBOX.md"], "reversible": True,
         "answeredAt": d(-5), "answer": "Separately, please.", "actedOn": None},
        {"id": "Q-003", "agent": "trips", "title": "Hold the spring cabin shortlist or let it lapse?",
         "askedOn": d(-5), "due": d(-4), "options": ["Hold it", "Let it lapse"],
         "recommendation": "Let it lapse: prices are still falling and nothing is booked",
         "links": ["agents/trips/INBOX.md"], "reversible": True, "answeredAt": None, "answer": None, "actedOn": None},
        {"id": "Q-004", "agent": "ops", "title": "Move the monthly check-in to the first Sunday?",
         "askedOn": d(-9), "due": d(-8), "options": ["Yes", "Keep the last Sunday"],
         "recommendation": "Yes: the first Sunday is free every month this winter",
         "links": ["agents/ops/INBOX.md"], "reversible": True,
         "answeredAt": d(-8), "answer": "Yes, first Sunday.", "actedOn": d(-7)},
    ]
    return json.dumps({"questions": q}, indent=2) + "\n"


def handoffs():
    rows = [
        {"date": d(-3), "type": "handoff", "from": "money", "to": "ops", "inbox": "agents/ops/INBOX.md",
         "title": "Utility totals are late; can ops nudge the meter-reading reminder?"},
        {"date": d(-2), "type": "handoff", "from": "home", "to": "garden", "inbox": "agents/garden/INBOX.md",
         "title": "Welcome: the raised-bed plan is yours once Alex approves your charter"},
        {"date": d(-1), "type": "question", "from": "study", "to": "alex", "ref": "Q-001",
         "title": "Which evening for the weekly practice quiz?"},
        {"date": d(-1), "type": "handoff", "from": "ops", "to": "study", "inbox": "agents/study/INBOX.md",
         "title": "The school timetable changed on Wednesdays; check the quiz evening"},
        {"date": d(0), "type": "task", "from": "ops", "to": "alex", "title": "Approve the new chore rota"},
        {"date": d(0), "type": "payload", "from": "money", "to": "page", "title": "Monthly totals card text"},
    ]
    return "".join(json.dumps(r) + "\n" for r in rows)


def reads():
    rows = [("ops", 0, "start"), ("money", -1, "finish"), ("trips", -3, "start"), ("home", -1, "start"),
            ("study", -2, "finish"), ("garden", -2, "start")]
    return "".join(json.dumps({"agent": a, "at": d(n), "when": w}) + "\n" for a, n, w in rows)


def jobs():
    return {
        "nightly-runner.json": {"job": "nightly-runner", "lastRun": d(0), "status": "ok", "message": "8 tasks checked", "maxAgeDays": 1},
        "receipt-totals.json": {"job": "receipt-totals", "lastRun": d(-1), "status": "failed",
                                "message": "the receipts export folder was empty", "maxAgeDays": 2},
    }


def override():
    return {"date": d(-1), "stateWhy": "Paint samples are drying; nothing to do until the weekend",
            "public": {"now": "Letting the paint dry"}}


def files():
    out = {
        "tasks.yaml": tasks_yaml(),
        "state/questions.json": questions(),
        "state/handoffs.jsonl": handoffs(),
        "state/inbox-reads.jsonl": reads(),
        "agents/home/status.json": json.dumps(override(), indent=2) + "\n",
    }
    for name, j in jobs().items():
        out[f"state/jobs/{name}"] = json.dumps(j, indent=2) + "\n"
    return out


def main():
    check = "--check" in sys.argv
    bad = 0
    for rel, text in files().items():
        p = HERE / rel
        if check:
            if not p.is_file() or p.read_text(encoding="utf-8") != text:
                print(f"differs: {rel}")
                bad += 1
        else:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
    if check:
        print("demo data matches make_demo.py" if not bad else f"{bad} file(s) differ; run make_demo.py")
        return 1 if bad else 0
    print(f"wrote {len(files())} files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
