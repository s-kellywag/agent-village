import datetime
import json
import unittest

from village import adapters, derive

from .helpers import Village, agent, task

TODAY = datetime.date(2026, 12, 10)


def d(n):
    return (TODAY + datetime.timedelta(days=n)).isoformat()


def states(tasks, extra_files=None):
    v = Village([agent("aa")], tasks)
    try:
        for rel, text in (extra_files or {}).items():
            v.write(rel, text)
        cfg = v.load()
        ts, _, _ = adapters.fetch_all(cfg)
        recs, warns = derive.derive_all(cfg, ts, TODAY)
        return recs[0], warns
    finally:
        v.cleanup()


class StateTests(unittest.TestCase):
    def test_new(self):
        self.assertEqual(states([])[0]["state"], "new")

    def test_overloaded(self):
        r, _ = states([task(str(i), "aa", due=d(-i - 1)) for i in range(3)])
        self.assertEqual(r["state"], "overloaded")
        self.assertEqual(r["counts"]["pastDue"], 3)

    def test_two_past_due_is_busy_not_overloaded(self):
        r, _ = states([task(str(i), "aa", due=d(-i - 1)) for i in range(2)])
        self.assertEqual(r["state"], "busy")
        self.assertIn("2 past due", r["stateWhy"])

    def test_human_past_due_never_overloads_the_agent(self):
        r, _ = states([task(str(i), "aa", due=d(-i - 1), owner="pat") for i in range(5)])
        self.assertEqual(r["state"], "waiting")
        self.assertEqual(r["blocked"]["on"], "human")
        self.assertEqual(r["blocked"]["n"], 5)

    def test_busy_doing(self):
        self.assertEqual(states([task("1", "aa", status="doing")])[0]["state"], "busy")

    def test_busy_due_soon(self):
        self.assertEqual(states([task("1", "aa", due=d(3))])[0]["state"], "busy")

    def test_not_busy_when_far(self):
        r, _ = states([task("1", "aa", due=d(4)), task("2", "aa", status="done", completedAt=d(-1))])
        self.assertEqual(r["state"], "idle")
        self.assertTrue(r["now"].startswith("Next: "))

    def test_waiting_on_agent(self):
        r, _ = states([task("1", "aa", status="waiting")])
        self.assertEqual(r["state"], "waiting")
        self.assertEqual(r["blocked"]["on"], "agent")

    def test_human_task_outside_window_does_not_block(self):
        r, _ = states([task("1", "aa", owner="pat", due=d(15)), task("2", "aa", status="done", completedAt=d(-2))])
        self.assertEqual(r["state"], "idle")
        self.assertIsNone(r["blocked"])

    def test_quiet(self):
        r, _ = states([task("1", "aa", status="done", completedAt=d(-8))])
        self.assertEqual(r["state"], "quiet")

    def test_idle_boundary(self):
        self.assertEqual(states([task("1", "aa", status="done", completedAt=d(-7))])[0]["state"], "idle")

    def test_last_done_prefers_completed_and_labels_guess(self):
        r, _ = states([task("1", "aa", status="done", completedAt=d(-5), title="Old"),
                       task("2", "aa", status="done", updatedAt=d(-1), title="Guessed")])
        self.assertEqual(r["done"], "Guessed")
        self.assertEqual(r["doneDateFrom"], "updatedAt (guess)")
        r, _ = states([task("1", "aa", status="done", completedAt=d(-1), title="Pinned")])
        self.assertEqual(r["doneDateFrom"], "completedAt")

    def test_future_completed_is_ignored(self):
        r, _ = states([task("1", "aa", status="done", completedAt=d(2))])
        self.assertEqual(r["date"], None)

    def test_titles_cut(self):
        r, _ = states([task("1", "aa", status="doing", title="x" * 400)])
        self.assertLessEqual(len(r["now"]), 140)


class OverrideTests(unittest.TestCase):
    base = [task("1", "aa", status="done", completedAt=d(-1))]

    def ov(self, body):
        return states(self.base, {"agents/aa/status.json": json.dumps(body)})

    def test_fresh_override_applies(self):
        r, w = self.ov({"date": d(-1), "stateWhy": "Waiting for paint to dry", "state": "waiting"})
        self.assertEqual(r["state"], "waiting")
        self.assertEqual(r["stateWhy"], "Waiting for paint to dry")
        self.assertEqual(w, [])

    def test_lapsed_override_ignored(self):
        r, w = self.ov({"date": d(-4), "state": "busy"})
        self.assertEqual(r["state"], "idle")
        self.assertIn("lapsed", w[0])

    def test_future_override_ignored(self):
        r, w = self.ov({"date": d(1), "state": "busy"})
        self.assertIn("future", w[0])

    def test_leaky_public_override_ignored(self):
        r, w = self.ov({"date": d(0), "public": {"now": "Call 555-0100"}})
        self.assertIn("digit", w[0])

    def test_unknown_key_ignored(self):
        r, w = self.ov({"date": d(0), "mood": "sunny"})
        self.assertIn("unknown keys", w[0])


class InboxTests(unittest.TestCase):
    def test_unread_since(self):
        r, _ = states([], {"agents/aa/INBOX.md": "# inbox\n\n## 2026-12-05 from b: one\n\n## 2026-12-08 from b: two\n",
                           "state/inbox-reads.jsonl": json.dumps({"agent": "aa", "at": "2026-12-06T09:00:00Z"}) + "\n"})
        self.assertEqual(r["inbox"]["unreadSince"], "2026-12-08")
        self.assertEqual(r["inbox"]["unread"], 1)

    def test_never_read(self):
        r, _ = states([], {"agents/aa/INBOX.md": "# inbox\n\n## 2026-12-05 from b: one\n"})
        self.assertEqual(r["inbox"]["unreadSince"], "2026-12-05")

    def test_all_read(self):
        r, _ = states([], {"agents/aa/INBOX.md": "## 2026-12-05 from b: one\n",
                           "state/inbox-reads.jsonl": json.dumps({"agent": "aa", "at": "2026-12-05"}) + "\n"})
        self.assertIsNone(r["inbox"]["unreadSince"])


class HumanLoadTests(unittest.TestCase):
    def test_over_cap(self):
        v = Village([agent("aa")], [task(str(i), "aa", owner="pat", due=d(0)) for i in range(4)],
                    extra={"human": {"id": "pat", "name": "Pat Placeholder", "cap": {"perDay": 3}}})
        try:
            cfg = v.load()
            ts, _, _ = adapters.fetch_all(cfg)
            hl = derive.human_load(cfg, ts, TODAY)
            self.assertEqual(hl["dueNow"], 4)
            self.assertTrue(hl["over"])
        finally:
            v.cleanup()


if __name__ == "__main__":
    unittest.main()
