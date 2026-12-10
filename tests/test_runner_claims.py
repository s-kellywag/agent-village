import datetime
import json
import tempfile
import pathlib
import unittest

from village import adapters, claims, runner
from village.errors import VillageError

from .helpers import Village, agent, task

TODAY = datetime.date(2026, 12, 10)


class RedateTests(unittest.TestCase):
    def test_pure_rule(self):
        t = {"id": "T1", "agent": "alpha", "title": "Do it", "due": "2026-12-09", "redates": 0, "status": "todo"}
        r1 = runner.decide_redate(t, 2, TODAY, "")
        self.assertEqual(r1[0], "redated")
        r2 = runner.decide_redate(r1[1], 2, TODAY, "")
        self.assertEqual((r2[0], r2[1]["redates"]), ("redated", 2))
        r3 = runner.decide_redate(r2[1], 2, TODAY, "inputs missing")
        self.assertEqual(r3[0], "question")
        q = r3[2]
        self.assertEqual(q["due"], "2026-12-11")
        self.assertGreaterEqual(len(q["options"]), 2)
        self.assertIn("inputs missing", q["recommendation"])
        self.assertEqual((r3[1]["status"], r3[1]["owner"]), ("waiting", "human"))

    def test_cap_zero_asks_at_once(self):
        t = {"id": "T1", "agent": "alpha", "title": "x", "redates": 0}
        self.assertEqual(runner.decide_redate(t, 0, TODAY, "")[0], "question")

    def test_redate_writes_file_and_register(self):
        v = Village([agent("alpha")], [task("T1", "alpha", due="2026-12-09")])
        try:
            cfg = v.load()
            self.assertEqual(runner.redate(cfg, "T1", TODAY)[0], "redated")
            self.assertEqual(runner.redate(cfg, "T1", TODAY)[0], "redated")
            self.assertEqual(runner.redate(cfg, "T1", TODAY, "blocked on a login")[0], "question")
            reg = json.loads((v.dir / "state" / "questions.json").read_text())
            self.assertEqual(reg["questions"][0]["id"], "Q-T1")
            from village import questions
            self.assertEqual(questions.lint(reg["questions"], {"alpha"}), [])   # the filed question passes its own lint
            ts, _, _ = adapters.fetch_all(cfg)
            self.assertEqual(ts[0].status, "waiting")
            with self.assertRaises(VillageError):
                runner.redate(cfg, "T1", TODAY)   # never ask the same question twice
            with self.assertRaises(VillageError):
                runner.redate(cfg, "NOPE", TODAY)
        finally:
            v.cleanup()

    def test_redate_refuses_done_and_human_tasks(self):
        v = Village([agent("alpha")], [task("D", "alpha", status="done"), task("H", "alpha", owner="pat"), task("C", "alpha", status="cancelled")])
        try:
            cfg = v.load()
            for tid in ("D", "H", "C"):
                with self.assertRaises(VillageError):
                    runner.redate(cfg, tid, TODAY)
        finally:
            v.cleanup()

    def test_work_list(self):
        v = Village([agent("alpha")], [task("1", "alpha", due="2026-12-11"), task("2", "alpha", due="2026-12-12"),
                                       task("3", "alpha", due="2026-12-01", owner="pat"), task("4", "alpha", due="2026-12-02", status="done")])
        try:
            ts, _, _ = adapters.fetch_all(v.load())
            self.assertEqual([t.id for t in runner.work_list(ts, TODAY)], ["1"])
        finally:
            v.cleanup()


class ClaimTests(unittest.TestCase):
    def test_one_writer(self):
        root = pathlib.Path(tempfile.mkdtemp())
        ok, path = claims.claim(root, "nightly", TODAY, "laptop")
        self.assertTrue(ok)
        self.assertEqual(path.name, "2026-12-10.json")
        ok2, info = claims.claim(root, "nightly", TODAY, "cloud")
        self.assertFalse(ok2)
        self.assertEqual(info["by"], "laptop")
        ok3, _ = claims.claim(root, "nightly", TODAY + datetime.timedelta(days=1), "cloud")
        self.assertTrue(ok3)

    def test_job_name_is_safe(self):
        with self.assertRaises(ValueError):
            claims.claim(pathlib.Path(tempfile.mkdtemp()), "../escape", TODAY, "x")


if __name__ == "__main__":
    unittest.main()
