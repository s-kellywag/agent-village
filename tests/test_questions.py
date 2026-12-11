import datetime
import unittest

from village import questions as q

TODAY = datetime.date(2026, 12, 10)


def good(**kw):
    base = {"id": "Q-1", "agent": "alpha", "title": "Pick one", "askedOn": "2026-12-08", "due": "2026-12-09",
            "options": ["A", "B"], "recommendation": "A", "links": ["agents/alpha/INBOX.md"], "reversible": True,
            "answeredAt": None, "answer": None, "actedOn": None}
    base.update(kw)
    return base


class LintTests(unittest.TestCase):
    def errs(self, **kw):
        return q.lint([good(**kw)], {"alpha"})

    def test_good(self):
        self.assertEqual(self.errs(), [])

    def test_failing_inputs(self):
        cases = {
            "due": (dict(due=None), "'due' is required"),
            "options": (dict(options=["A"]), "at least two options"),
            "recommendation": (dict(recommendation=""), "'recommendation' is required"),
            "links": (dict(links=[]), "'links' is required"),
            "agent": (dict(agent="nobody"), "not in the config"),
            "date": (dict(due="soon"), "not a date"),
            "order": (dict(due="2026-12-01"), "due is before askedOn"),
            "answer": (dict(answeredAt="2026-12-09"), "answer is empty"),
            "acted": (dict(actedOn="2026-12-09"), "has no answer"),
            "key": (dict(priority="high"), "unknown key"),
            "reversible": (dict(reversible="yes"), "true or false"),
            "options-type": (dict(options="A or B"), "options must be a list"),
        }
        for name, (kw, needle) in cases.items():
            errs = self.errs(**kw)
            self.assertTrue(any(needle in e for e in errs), (name, errs))

    def test_non_object_item(self):
        self.assertTrue(any("must be an object" in e for e in q.lint(["oops"], {"alpha"})))

    def test_duplicate_ids(self):
        self.assertTrue(any("duplicate" in e for e in q.lint([good(), good()], {"alpha"})))


class UnreadTests(unittest.TestCase):
    def test_buckets(self):
        reg = [
            good(id="open-fresh", due="2026-12-10"),
            good(id="silent", due="2026-12-07"),
            good(id="silent-irrev", due="2026-12-01", askedOn="2026-12-01", reversible=False),
            good(id="unread", answeredAt="2026-12-09", answer="A"),
            good(id="stale", answeredAt="2026-12-05", answer="B"),
            good(id="done", answeredAt="2026-12-05", answer="B", actedOn="2026-12-06"),
        ]
        res = q.unread(reg, TODAY, stale_after=3, silence_days=3)
        ids = {k: sorted(x["id"] for x in v) for k, v in res.items()}
        self.assertEqual(ids["unread"], ["stale", "unread"])
        self.assertEqual(ids["stale"], ["stale"])
        self.assertEqual(ids["open"], ["open-fresh", "silent", "silent-irrev"])
        self.assertEqual(ids["silent"], ["silent", "silent-irrev"])
        lines = "\n".join(q.report_lines(res, TODAY))
        self.assertIn("answered-unread: 2", lines)
        self.assertIn("NOT reversible", lines)
        self.assertIn("may proceed", lines)
        self.assertIn("open: 3", lines)
        self.assertIn("open-fresh waiting", lines)  # every open question is listed, not only the silent ones

    def test_empty(self):
        self.assertIn("answered-unread: 0", q.report_lines(q.unread([], TODAY, 3, 3), TODAY)[0])


class SchemaFileTests(unittest.TestCase):
    def test_schema_file_matches_the_linter(self):
        import json
        import pathlib
        sch = json.loads((pathlib.Path(__file__).resolve().parents[1] / "schemas" / "questions.schema.json").read_text())
        item = sch["properties"]["questions"]["items"]
        self.assertEqual(set(item["required"]), set(q.REQUIRED))
        self.assertEqual(set(item["properties"]), q.KEYS)


if __name__ == "__main__":
    unittest.main()
