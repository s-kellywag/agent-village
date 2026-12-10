import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from village import build, config, health, sanitize
from village.errors import BuildError

from .helpers import DEMO, ROOT, Village, agent, task


class DemoBuildTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = pathlib.Path(tempfile.mkdtemp())
        cls.cfg = config.load(DEMO)
        cls.data = build.build(cls.cfg, cls.out)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out, ignore_errors=True)

    def test_outputs_exist(self):
        for f in ("village.html", "village-card.html", "public/village-card.html", "village.json"):
            self.assertTrue((self.out / f).is_file(), f)

    def test_every_state_in_demo(self):
        self.assertEqual({r["id"]: r["state"] for r in self.data["dris"]},
                         {"ops": "busy", "study": "waiting", "money": "overloaded", "trips": "quiet", "home": "idle", "garden": "new"})

    def test_demo_features_present(self):
        d = self.data
        self.assertEqual(d["dris"][0]["id"], "study")                          # needs the human most: rank 1
        self.assertEqual(len(d["questions"]["unread"]), 1)                     # answered, not acted on
        self.assertEqual(len(d["questions"]["silent"]), 1)
        self.assertEqual([c["kind"] for c in d["health"]["critical"]], ["job-failed"])
        home = next(r for r in d["dris"] if r["id"] == "home")
        self.assertIsNotNone(home["override"])
        study = next(r for r in d["dris"] if r["id"] == "study")
        self.assertEqual(study["inbox"]["unreadSince"], "2026-12-09")

    def test_no_absolute_paths_or_placeholders_left(self):
        for f in ("village.html", "village-card.html", "public/village-card.html"):
            text = (self.out / f).read_text()
            self.assertNotIn("/Users/", text)
            self.assertNotIn("/home/", text)
            self.assertNotRegex(text, r"__(MODE|TITLE|VILLAGE_DATA)__")

    def test_public_card_has_no_private_text(self):
        html = (self.out / "public" / "village-card.html").read_text()
        blob = json.loads(re.search(r'<script id="village-data" type="application/json">(.*?)</script>', html, re.S).group(1).replace("<\\/", "</"))
        text = json.dumps(blob)
        for t in self.data["dris"]:
            for k in ("now", "done", "stateWhy"):
                if t[k] and t[k] not in ("Nothing open", "Nothing finished yet"):
                    self.assertNotIn(t[k], text)
        self.assertNotIn("tasks.example", text)
        self.assertNotIn("Alex", text)
        for r in blob["dris"]:
            for k in ("name", "role", "now", "done"):
                self.assertEqual(sanitize.problems(r[k], ["Example"]), [], (r["id"], k))

    def test_demo_data_is_what_the_script_makes(self):
        res = subprocess.run([sys.executable, str(ROOT / "examples" / "demo-household" / "make_demo.py"), "--check"],
                             capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stdout)


class PublicGuardTests(unittest.TestCase):
    def test_sanitizer(self):
        self.assertEqual(sanitize.problems("Helping with study"), [])
        for bad in ("Room 4", "see https://x.example", "mail me@x", "costs $", "visit docs.example"):
            self.assertTrue(sanitize.problems(bad), bad)
        self.assertTrue(sanitize.problems("Working for Pat", ["Pat"]))
        self.assertEqual(sanitize.problems("Patience", ["Pat"]), [])

    def test_build_refuses_leaky_public_card(self):
        a = agent("alpha", name="Agent Pat")
        v = Village([a], [task("1", "alpha", status="doing")])
        try:
            with self.assertRaises(BuildError) as cm:
                build.build(v.load(), v.dir / "dist")
            self.assertIn("public card", cm.exception.problems[0])
        finally:
            v.cleanup()


class PublicTitleTests(unittest.TestCase):
    def test_title_with_the_humans_name_is_refused(self):
        v = Village([agent("alpha")], [task("1", "alpha")], extra={"title": "Pat Placeholder's village"})
        try:
            with self.assertRaises(BuildError) as cm:
                build.build(v.load(), v.dir / "dist")
            self.assertIn("title", cm.exception.problems[0])
        finally:
            v.cleanup()

    def test_bad_question_register_stops_the_build(self):
        v = Village([agent("alpha")])
        try:
            v.write("state/questions.json", {"questions": [{"id": "Q", "answeredAt": "yesterday"}]})
            with self.assertRaises(BuildError):
                build.collect(v.load())
        finally:
            v.cleanup()


class HealthTests(unittest.TestCase):
    def test_stale_source_is_red_and_critical(self):
        v = Village([agent("alpha")], [task("1", "alpha")])
        try:
            v.write("tasks.json", {"generatedAt": "2026-12-01", "tasks": [task("1", "alpha")]})
            data = build.collect(v.load())
            self.assertEqual(data["health"]["level"], "red")
            self.assertEqual(data["health"]["critical"][0]["kind"], "stale-source")
            v.write("tasks.json", {"generatedAt": "2026-12-08", "tasks": [task("1", "alpha")]})
            self.assertEqual(build.collect(v.load())["health"]["level"], "amber")
            v.write("tasks.json", {"tasks": [task("1", "alpha")]})
            self.assertEqual(build.collect(v.load())["health"]["level"], "red")   # undated data is never green
        finally:
            v.cleanup()

    def test_missed_and_failed_jobs(self):
        v = Village([agent("alpha")])
        try:
            v.write("state/jobs/a.json", {"job": "a", "lastRun": "2026-12-01", "status": "ok", "maxAgeDays": 2})
            v.write("state/jobs/b.json", {"job": "b", "lastRun": "2026-12-10", "status": "failed", "message": "boom"})
            v.write("state/jobs/c.json", {"job": "c", "lastRun": "2026-12-10", "status": "ok"})
            v.write("state/jobs/d.json", "not json")
            v.write("state/jobs/e.json", {"job": "e", "lastRun": "2026-12-10", "status": "error"})
            items, jobs = health.job_items(v.load(), config.load(v.path).today())
            self.assertEqual(sorted(i["kind"] for i in items), ["job-failed", "job-failed", "job-log", "job-missed"])
        finally:
            v.cleanup()


class CliTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, "-m", "village", *args], capture_output=True, text=True, cwd=ROOT)

    def test_build_command(self):
        out = tempfile.mkdtemp()
        try:
            r = self.run_cli("--config", str(DEMO), "build", "--out", out)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("6 on stage", r.stdout)
        finally:
            shutil.rmtree(out, ignore_errors=True)

    def test_questions_and_health_and_runner(self):
        r = self.run_cli("--config", str(DEMO), "questions", "unread")
        self.assertEqual(r.returncode, 0)
        self.assertIn("answered-unread: 1", r.stdout)
        self.assertEqual(self.run_cli("--config", str(DEMO), "questions", "unread", "--strict").returncode, 1)
        self.assertEqual(self.run_cli("--config", str(DEMO), "questions", "lint").returncode, 0)
        h = self.run_cli("--config", str(DEMO), "health")
        self.assertEqual(h.returncode, 1)
        self.assertIn("CRITICAL", h.stdout)
        self.assertIn("MON-1", self.run_cli("--config", str(DEMO), "runner").stdout)
        self.assertEqual(self.run_cli("--config", str(DEMO), "lint-tasks", "--done-when").returncode, 1)
        self.assertEqual(self.run_cli("--config", str(DEMO), "lint-tasks").returncode, 0)

    def test_bad_input_is_a_clean_error_not_a_traceback(self):
        r = self.run_cli("--config", str(DEMO), "--today", "someday", "health")
        self.assertEqual(r.returncode, 2)
        self.assertIn("ERROR:", r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_bad_config_exit_2(self):
        r = self.run_cli("--config", "does/not/exist.yaml", "check")
        self.assertEqual(r.returncode, 2)
        self.assertIn("config not found", r.stderr)


if __name__ == "__main__":
    unittest.main()
