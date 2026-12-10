"""Who is on stage. A pure function: same input, same cast (no clock, no randomness).

Tiers, first match wins:
  0  needs the human   (blocked on the human, most such tasks first)
  1  overdue           (own tasks past due)
  2  active            (busy, overloaded or waiting, or finished something within quietAfterDays)
  3  resting           (idle with nothing recent, quiet, new)
Inside a tier: most past due, most waiting on the human, newest last-done date, then config order.
At most `cast.max` agents are seated; the rest are listed off-stage. A sub-agent takes a seat of its
own but is seated only once its parent is; it never pulls its parent onto the stage.
"""
import datetime


def tier(rec, today, quiet_days):
    b = rec.get("blocked") or {}
    if b.get("on") == "human" and b.get("n", 0) > 0:
        return 0
    if rec["counts"]["pastDue"] > 0:
        return 1
    recent = rec.get("date") and (today - datetime.date.fromisoformat(rec["date"])).days <= quiet_days
    if rec["state"] in ("busy", "overloaded", "waiting") or recent:
        return 2
    return 3


def rank(records, config, today):
    order = {a.id: i for i, a in enumerate(config.agents)}
    qd = config.thresholds["quietAfterDays"]

    def key(r):
        t = tier(r, today, qd)
        c = r["counts"]
        first, second = (c["onHuman"], c["pastDue"]) if t == 0 else (c["pastDue"], c["onHuman"])
        d = r.get("date")
        newest = (0, -datetime.date.fromisoformat(d).toordinal()) if d else (1, 0)  # newest first, missing last
        return (t, -first, -second, newest, order[r["id"]])

    ranked = sorted(records, key=key)
    for i, r in enumerate(ranked, 1):
        r["cast"] = {"rank": i, "tier": tier(r, today, qd), "shown": False}
    cap = (config.cast or {}).get("max") or len(ranked)
    seated, deferred = [], []

    def seat(r):
        r["cast"]["shown"] = True
        seated.append(r)

    for r in ranked:
        if len(seated) >= cap:
            break
        par = r.get("parent")
        if par and par not in {s["id"] for s in seated}:
            deferred.append(r)
            continue
        seat(r)
        for c in [d for d in deferred if d.get("parent") == r["id"]]:
            if len(seated) < cap:
                deferred.remove(c)
                seat(c)
    shown = [r for r in ranked if r["cast"]["shown"]]
    off = [r for r in ranked if not r["cast"]["shown"]]
    return shown, off
