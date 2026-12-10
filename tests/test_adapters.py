import unittest

from village import adapters, config
from village.errors import SourceError

from .helpers import ROOT, Village, agent, task


class LocalAdapterTests(unittest.TestCase):
    def test_rows_map_by_agent_field_only(self):
        v = Village([agent("alpha"), agent("beta")], [task("1", "alpha"), task("2", "beta"), task("3", None), task("4", "alphabet")])
        try:
            tasks, unmapped, sources = adapters.fetch_all(v.load())
            self.assertEqual(sorted(t.id for t in tasks), ["1", "2"])
            self.assertEqual(sorted(t.id for t in unmapped), ["3", "4"])   # no prefix guessing: "alphabet" is not alpha
            self.assertEqual(sources[0]["fetchedAt"], "2026-12-10")
        finally:
            v.cleanup()

    def test_unknown_status_refused(self):
        v = Village([agent("alpha")], [task("1", "alpha", status="pondering")])
        try:
            with self.assertRaises(SourceError) as cm:
                adapters.fetch_all(v.load())
            self.assertIn("pondering", cm.exception.problems[0])
        finally:
            v.cleanup()

    def test_status_map_from_config(self):
        v = Village([agent("alpha")], [task("1", "alpha", status="Pondering")],
                    extra={"taskSource": {"adapter": "local", "path": "tasks.json", "statusMap": {"pondering": "doing"}}})
        try:
            tasks, _, _ = adapters.fetch_all(v.load())
            self.assertEqual(tasks[0].status, "doing")
        finally:
            v.cleanup()

    def test_owner_human_by_id(self):
        v = Village([agent("alpha")], [task("1", "alpha", owner="pat"), task("2", "alpha")])
        try:
            tasks, _, _ = adapters.fetch_all(v.load())
            self.assertEqual({t.id: t.owner for t in tasks}, {"1": "human", "2": "agent"})
        finally:
            v.cleanup()

    def test_bad_date_refused(self):
        v = Village([agent("alpha")], [task("1", "alpha", due="next week")])
        try:
            with self.assertRaises(SourceError):
                adapters.fetch_all(v.load())
        finally:
            v.cleanup()

    def test_duplicate_ids_refused(self):
        v = Village([agent("alpha")], [task("1", "alpha"), task("1", "alpha")])
        try:
            with self.assertRaises(SourceError):
                adapters.fetch_all(v.load())
        finally:
            v.cleanup()


class GitHubAdapterTests(unittest.TestCase):
    def setUp(self):
        self.cfg = config.load(ROOT / "examples" / "github-issues" / "village.json")
        self.tasks, self.unmapped, self.sources = adapters.fetch_all(self.cfg)
        self.by = {t.id: t for t in self.tasks}

    def test_labels_map_agent_status_owner_due(self):
        self.assertEqual(self.by["#11"].agent, "triage")
        self.assertEqual(self.by["#11"].status, "doing")
        self.assertEqual(self.by["#12"].owner, "human")
        self.assertEqual(self.by["#12"].due.isoformat(), "2026-12-11")
        self.assertEqual(self.by["#14"].due.isoformat(), "2026-12-20")   # from the milestone

    def test_closed_issues(self):
        self.assertEqual(self.by["#13"].status, "done")
        self.assertEqual(self.by["#13"].completedAt.isoformat(), "2026-12-08")
        self.assertEqual(self.by["#15"].status, "cancelled")
        self.assertIsNone(self.by["#15"].completedAt)

    def test_pull_requests_skipped_and_unlabeled_listed(self):
        self.assertNotIn("#18", self.by)
        self.assertEqual([t.id for t in self.unmapped], ["#17"])
        self.assertEqual(self.sources[0]["fetchedAt"], "2026-12-10")


class NotionAdapterTests(unittest.TestCase):
    def test_recorded_query(self):
        cfg = config.load(ROOT / "examples" / "notion" / "village.json")
        tasks, unmapped, sources = adapters.fetch_all(cfg)
        by = {t.id: t for t in tasks}
        self.assertEqual(len(by), 4)
        self.assertEqual(by["page-0001"].status, "doing")
        self.assertEqual(by["page-0002"].status, "todo")     # "Not started" via the config's statusMap
        self.assertEqual(by["page-0002"].owner, "human")
        self.assertEqual(by["page-0003"].completedAt.isoformat(), "2026-12-07")
        self.assertEqual(by["page-0004"].status, "waiting")
        self.assertEqual(by["page-0004"].updatedAt.isoformat(), "2026-12-06")
        self.assertEqual(unmapped, [])


if __name__ == "__main__":
    unittest.main()
