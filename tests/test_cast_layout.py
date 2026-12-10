import datetime
import itertools
import unittest

from village import adapters, cast, derive, layout
from village.errors import BuildError

from .helpers import Village, agent, task

TODAY = datetime.date(2026, 12, 10)
STATIONS = list(layout.STATIONS)


def run(agents, tasks, extra=None):
    v = Village(agents, tasks, extra)
    try:
        cfg = v.load()
        ts, _, _ = adapters.fetch_all(cfg)
        recs, _ = derive.derive_all(cfg, ts, TODAY)
        shown, off = cast.rank(recs, cfg, TODAY)
        return cfg, shown, off
    finally:
        v.cleanup()


class CastTests(unittest.TestCase):
    def test_tiers_and_order(self):
        agents = [agent(x) for x in ("idle", "late", "needs", "busy")]
        tasks = [task("1", "idle", status="done", completedAt="2026-12-01"),
                 task("2", "late", due="2026-12-01"),
                 task("3", "needs", owner="pat", due="2026-12-11"),
                 task("4", "busy", status="doing")]
        _, shown, _ = run(agents, tasks)
        self.assertEqual([r["id"] for r in shown], ["needs", "late", "busy", "idle"])
        self.assertEqual([r["cast"]["tier"] for r in shown], [0, 1, 2, 3])

    def test_deterministic(self):
        agents = [agent(f"a{i}") for i in range(6)]
        a = [r["id"] for r in run(agents, [])[1]]
        b = [r["id"] for r in run([agent(f"a{i}") for i in range(6)], [])[1]]
        self.assertEqual(a, b)
        self.assertEqual(a, [f"a{i}" for i in range(6)])   # all tied: config order

    def test_max_sends_the_rest_offstage(self):
        agents = [agent(f"a{i}") for i in range(5)]
        _, shown, off = run(agents, [task("1", "a4", owner="pat", due="2026-12-10")], {"cast": {"max": 3}})
        self.assertEqual(len(shown), 3)
        self.assertEqual(shown[0]["id"], "a4")
        self.assertEqual(len(off), 2)

    def test_companion_never_pulls_in_its_parent(self):
        agents = [agent("p1"), agent("p2"), agent("kid", parent="p2")]
        tasks = [task("1", "kid", owner="pat", due="2026-12-10"), task("2", "p1", status="doing")]
        _, shown, off = run(agents, tasks, {"cast": {"max": 2}})
        self.assertEqual([r["id"] for r in shown], ["p1", "p2"])   # kid ranks first but waits for its parent; no seat left
        self.assertEqual([r["id"] for r in off], ["kid"])

    def test_companion_seated_with_parent(self):
        agents = [agent("p1"), agent("kid", parent="p1")]
        _, shown, _ = run(agents, [task("1", "kid", owner="pat", due="2026-12-10")])
        self.assertEqual([r["id"] for r in shown], ["kid", "p1"])   # rank order; both seated


class LayoutTests(unittest.TestCase):
    def place(self, agents, extra=None):
        v = Village(agents, [], extra)
        try:
            cfg = v.load()
            return layout.place(cfg, {a["id"] for a in agents})
        finally:
            v.cleanup()

    def test_no_overlaps_any_size_up_to_eighteen(self):
        for n in range(1, 19):
            agents = [agent(f"a{i}", station=STATIONS[i % len(STATIONS)], name=f"Agent number {i}") for i in range(n)]
            lay, recs = self.place(agents)
            self.assertEqual(layout.overlaps(lay["boxes"]), [], n)
            self.assertEqual(len(recs), n)
            self.assertIn("pond", {b["g"] for b in lay["boxes"]})          # the pond is never dropped
            if n <= 6:
                self.assertEqual(lay["name"], "small", n)     # auto picks the smallest scene that fits

    def test_widest_stations_and_companions(self):
        for stations in itertools.product(["library", "greenhouse"], repeat=2):
            agents = []
            for i in range(6):
                agents.append(agent(f"p{i}", station=stations[i % 2], name="A rather long name"))
                agents.append(agent(f"k{i}", parent=f"p{i}", name="Helper"))
            lay, recs = self.place(agents)
            self.assertEqual(layout.overlaps(lay["boxes"]), [])
            self.assertEqual(len(recs), 12)

    def test_random_households_with_sub_agents_always_place_or_refuse_cleanly(self):
        import random
        rng = random.Random(42)
        placed = 0
        for trial in range(300):
            n = rng.randint(1, 9)
            agents = [agent(f"p{i}", station=rng.choice(STATIONS), name="N" * rng.randint(3, 18)) for i in range(n)]
            for i in range(n):
                for k in range(rng.choice([0, 0, 1, 2])):
                    agents.append(agent(f"k{i}x{k}", parent=f"p{i}", name="K" * rng.randint(3, 14)))
            try:
                lay, recs = self.place(agents)
            except BuildError as e:
                self.assertIn("the village is full", e.problems[0])
                continue
            placed += 1
            self.assertEqual(layout.overlaps(lay["boxes"]), [], trial)
            self.assertEqual(len(recs), len(agents))
        self.assertGreater(placed, 250)

    def test_sub_agent_in_top_row(self):
        agents = [agent(f"p{i}", name="Agent with a name") for i in range(5)] + [agent("kid", parent="p0", name="Helper agent")]
        lay, recs = self.place(agents)
        self.assertEqual(layout.overlaps(lay["boxes"]), [])
        self.assertEqual(lay["name"], "small")

    def test_village_full(self):
        agents = [agent(f"a{i}", station="greenhouse", name="An extremely long agent name here") for i in range(30)]
        with self.assertRaises(BuildError) as cm:
            self.place(agents)
        self.assertIn("the village is full", cm.exception.problems[0])

    def test_pinned_layout(self):
        lay, _ = self.place([agent("aa")], {"cast": {"layout": "wide"}})
        self.assertEqual((lay["W"], lay["H"]), (480, 270))

    def test_overlap_detector_fails_on_overlap(self):
        boxes = [{"g": "a", "k": "x", "x": 0, "y": 0, "w": 10, "h": 10}, {"g": "b", "k": "y", "x": 5, "y": 5, "w": 10, "h": 10}]
        self.assertEqual(len(layout.overlaps(boxes)), 1)


if __name__ == "__main__":
    unittest.main()
