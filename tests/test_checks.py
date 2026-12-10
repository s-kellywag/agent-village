import json
import unittest

from village import checks, config
from village.cli import main

from .helpers import DEMO, ROOT, Village, agent, task

FIX = ROOT / "tests" / "fixtures"


def quiet(argv):
    import contextlib
    import io
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        code = main(argv)
    return code, buf.getvalue()


class RegistryCheckTests(unittest.TestCase):
    def test_demo_passes(self):
        code, out = quiet(["--config", str(DEMO), "check"])
        self.assertEqual(code, 0, out)
        self.assertIn("village check: OK", out)

    def test_broken_fixture_agent_without_charter(self):
        code, out = quiet(["--config", str(FIX / "broken-no-charter" / "village.json"), "check"])
        self.assertEqual(code, 1)
        self.assertIn("agent 'alpha': charter not found", out)

    def test_broken_fixture_charter_without_agent(self):
        code, out = quiet(["--config", str(FIX / "broken-orphan-charter" / "village.json"), "check"])
        self.assertEqual(code, 1)
        self.assertIn("charter agents/ghost/CHARTER.md has no agent", out)

    def check(self, v):
        try:
            return checks.check_registry(v.load())
        finally:
            v.cleanup()

    def test_missing_inbox_fails(self):
        errs, _ = self.check(Village([agent("alpha")], write_inboxes=False))
        self.assertTrue(any("inbox not found" in e for e in errs), errs)

    def test_empty_charter_fails(self):
        v = Village([agent("alpha")])
        v.write("agents/alpha/CHARTER.md", "   \n")
        errs, _ = self.check(v)
        self.assertTrue(any("is empty" in e for e in errs), errs)

    def test_charter_glob_matching_nothing_fails_loudly(self):
        v = Village([agent("alpha")], extra={"charterGlob": "nowhere/*.md"})
        errs, _ = self.check(v)
        self.assertTrue(any("matched no files" in e for e in errs), errs)

    def test_charter_discovery_off_is_a_warning(self):
        errs, warns = self.check(Village([agent("alpha")], extra={"charterGlob": ""}))
        self.assertEqual(errs, [])
        self.assertTrue(any("discovery is off" in w for w in warns))

    def test_missing_sections_warn(self):
        v = Village([agent("alpha")])
        v.write("agents/alpha/CHARTER.md", "# alpha\n\nJust prose.\n")
        errs, warns = self.check(v)
        self.assertEqual(errs, [])
        self.assertTrue(any("no section for Mandate" in w for w in warns))

    def test_override_for_unknown_agent_fails(self):
        v = Village([agent("alpha")])
        v.write("agents/ghost/status.json", {"date": "2026-12-10"})
        errs, _ = self.check(v)
        self.assertTrue(any("belongs to no agent" in e for e in errs), errs)

    def test_leaky_public_role_fails(self):
        a = agent("alpha")
        a["publicRole"] = "Helps at www.example.com"
        errs, _ = self.check(Village([a]))
        self.assertTrue(any("publicRole" in e for e in errs), errs)

    def test_bad_cron_fails(self):
        a = agent("alpha", schedule={"adapter": "cron", "spec": "every morning"})
        errs, _ = self.check(Village([a]))
        self.assertTrue(any("cron" in e for e in errs), errs)


class RouteTests(unittest.TestCase):
    def lint(self, msgs, register=None):
        v = Village([agent("alpha"), agent("beta")])
        try:
            v.write("state/handoffs.jsonl", "".join(json.dumps(m) + "\n" for m in msgs))
            return checks.lint_routes(v.load(), register or [])
        finally:
            v.cleanup()

    def test_good_routes(self):
        errs, _ = self.lint([
            {"type": "handoff", "from": "alpha", "to": "beta", "inbox": "agents/beta/INBOX.md"},
            {"type": "question", "from": "alpha", "to": "pat", "ref": "Q-1"},
            {"type": "task", "from": "alpha", "to": "pat"},
            {"type": "payload", "from": "alpha", "to": "page"},
        ], [{"id": "Q-1"}])
        self.assertEqual(errs, [])

    def test_handoff_to_nonexistent_inbox(self):
        errs, _ = self.lint([{"type": "handoff", "from": "alpha", "to": "gamma", "inbox": "agents/gamma/INBOX.md"}])
        self.assertTrue(any("not an agent" in e for e in errs), errs)

    def test_handoff_must_record_its_inbox(self):
        errs, _ = self.lint([{"type": "handoff", "from": "alpha", "to": "beta"}])
        self.assertTrue(any("must record the inbox" in e for e in errs), errs)

    def test_wrong_route_named(self):
        errs, _ = self.lint([{"type": "task", "from": "alpha", "to": "pat", "route": "inbox"}])
        self.assertTrue(any("goes by 'taskSource'" in e for e in errs), errs)

    def test_misrouted_handoff(self):
        errs, _ = self.lint([{"type": "handoff", "from": "alpha", "to": "beta", "inbox": "agents/beta (old)/INBOX.md"}])
        self.assertTrue(any("misrouted" in e for e in errs), errs)

    def test_handoff_to_human_is_wrong_route(self):
        errs, _ = self.lint([{"type": "handoff", "from": "alpha", "to": "pat"}])
        self.assertTrue(any("agent to agent" in e for e in errs), errs)

    def test_question_to_agent_is_wrong_route(self):
        errs, _ = self.lint([{"type": "question", "from": "alpha", "to": "beta", "ref": "Q-1"}], [{"id": "Q-1"}])
        self.assertTrue(any("goes to the human" in e for e in errs), errs)

    def test_question_must_be_registered(self):
        errs, _ = self.lint([{"type": "question", "from": "alpha", "to": "pat", "ref": "Q-9"}])
        self.assertTrue(any("not in the question register" in e for e in errs), errs)

    def test_unknown_type_and_bad_json(self):
        v = Village([agent("alpha")])
        try:
            v.write("state/handoffs.jsonl", '{"type": "memo", "from": "alpha", "to": "alpha"}\nnot json\n[1, 2]\n')
            errs, _ = checks.lint_routes(v.load(), [])
        finally:
            v.cleanup()
        self.assertEqual(len(errs), 3)

    def test_cli_lint_routes_exit_code(self):
        v = Village([agent("alpha")])
        try:
            v.write("state/handoffs.jsonl", json.dumps({"type": "handoff", "from": "alpha", "to": "zed", "inbox": "agents/zed/INBOX.md"}) + "\n")
            code, out = quiet(["--config", str(v.path), "lint-routes"])
        finally:
            v.cleanup()
        self.assertEqual(code, 1)


class TaskLintTests(unittest.TestCase):
    def test_redate_cap_and_done_when(self):
        v = Village([agent("alpha")], [task("1", "alpha", redates=3), task("2", "alpha", doneWhen="Page loads"), task("3", "alpha")])
        try:
            from village import adapters
            cfg = v.load()
            ts, _, _ = adapters.fetch_all(cfg)
            errs, _ = checks.lint_tasks(cfg, ts, done_when=False)
            self.assertEqual(len(errs), 1)
            self.assertIn("re-dated 3 times", errs[0])
            errs, _ = checks.lint_tasks(cfg, ts, done_when=True)
            self.assertEqual(len(errs), 3)   # cap + tasks 1 and 3 lack a Done-when
        finally:
            v.cleanup()


if __name__ == "__main__":
    unittest.main()
