import unittest

from village import config
from village.errors import ConfigError

from .helpers import DEMO, Village, agent


class ConfigTests(unittest.TestCase):
    def test_demo_loads(self):
        c = config.load(DEMO)
        self.assertEqual(len(c.agents), 6)
        self.assertEqual(c.human["name"], "Alex Example")
        self.assertEqual(c.today().isoformat(), "2026-12-10")

    def bad(self, mutate, needle):
        v = Village([agent("alpha"), agent("beta")])
        try:
            mutate(v.raw)
            v.save()
            with self.assertRaises(ConfigError) as cm:
                v.load()
            self.assertTrue(any(needle in p for p in cm.exception.problems), cm.exception.problems)
        finally:
            v.cleanup()

    def test_unknown_top_key(self):
        self.bad(lambda r: r.update(colour="red"), "unknown key 'colour'")

    def test_unknown_agent_key(self):
        self.bad(lambda r: r["agents"][0].update(lane="x"), "unknown key 'lane'")

    def test_duplicate_id(self):
        self.bad(lambda r: r["agents"][1].update(id="alpha"), "duplicate id")

    def test_bad_timezone(self):
        self.bad(lambda r: r.update(timezone="Mars/Olympus"), "IANA")

    def test_missing_human(self):
        self.bad(lambda r: r.pop("human"), "config.human")

    def test_agent_without_task_source(self):
        self.bad(lambda r: r["agents"][0].pop("taskSource"), "taskSource: required")

    def test_agent_without_charter_field(self):
        self.bad(lambda r: r["agents"][0].pop("charter"), ".charter: required")

    def test_parent_must_exist(self):
        self.bad(lambda r: r["agents"][0].update(parent="nobody"), "parent")

    def test_no_grandchildren(self):
        def m(r):
            r["agents"][1]["parent"] = "alpha"
            r["agents"][1]["look"].pop("station", None)
            r["agents"].append(agent("gamma", parent="beta"))
        self.bad(m, "one level only")

    def test_outfit_colours_unique(self):
        def m(r):
            r["agents"][0]["look"]["outfit"] = "#111111"
            r["agents"][1]["look"]["outfit"] = "#111111"
        self.bad(m, "already used")

    def test_status_map_must_map_to_known_status(self):
        self.bad(lambda r: r["taskSource"].update(statusMap={"Parked": "snoozed"}), "statusMap")

    def test_thresholds_closed(self):
        self.bad(lambda r: r.update(thresholds={"busyDays": 2}), "unknown key 'busyDays'")


if __name__ == "__main__":
    unittest.main()
