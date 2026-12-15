"""Intervals use inclusive meeting dates, not an invented exact race day."""
import unittest
from unittest.mock import Mock
from performance_bulk_identity_test import DAY, NAME, TEAM, bulk, docs, fixture, imp
import ordinary_identity as oi


class OrdinaryDateTests(unittest.TestCase):
    def setUp(self):
        data, meta = fixture()
        self.row = docs.source_record("example", meta, next(iter(docs.parse_bytes(data, meta))))
        registry = dict(athletes=[dict(id="a", name=NAME)], universities=[dict(id="east", name=TEAM)],
                        document_aliases={}, document_history={"a": [dict(university_id="east", date=DAY)]})
        self.ids = oi.OrdinaryIdentities(registry)
        self.span = dict(self.row, race_date_end="2024-05-03")

    def convert(self, row):
        match = dict(self.ids.decision(row), source_record=row)
        return imp.convert(match, {"a"}, {"east"}, documents=Mock(spec=docs.Catalogue))

    def test_date_interval_is_optional_and_strict(self):
        self.assertNotIn("dateEnd", self.convert(self.row))
        result = self.convert(self.span)
        self.assertEqual((result["date"], result["dateEnd"]), ("2024-05-01", "2024-05-03"))
        for end in ("2024-05-01", "2024-04-30", "2024-05-35", "20240502", None):
            with self.subTest(end=end), self.assertRaises(ValueError):
                self.convert(dict(self.row, race_date_end=end))

    def test_both_ends_are_inclusive_across_publications(self):
        span = self.convert(self.span)
        for day in ("2024-05-01", "2024-05-02", "2024-05-03", "2024-05-04"):
            point = dict(self.row, race_date=day, source_record_pointer="/other", race_id="different")
            exact = self.convert(point)
            overlap = day <= self.span["race_date_end"]
            self.assertEqual(imp.finish_conflict(span, exact), overlap)
            self.assertEqual(imp.finish_conflict(exact, span), overlap)
            for rows, results in (({"point": point}, [span]), ({"span": self.span}, [exact]),
                                  ({"span": self.span, "point": point}, [])):
                ready, held = self.ids.screen(rows, iter(results))
                self.assertEqual(held, dict.fromkeys(rows, "SAME_DAY") if overlap else {})
                self.assertEqual(set(ready), set() if overlap else set(rows))

    def test_junior_college_can_register_independently(self):
        name = "例大学短期大学部"
        college, _ = bulk.university_registration(self.row, name, DAY, imp.digest)
        parent, _ = bulk.university_registration(self.row, "例大学", DAY, imp.digest)
        self.assertNotEqual(college["id"], parent["id"])
        with self.assertRaises(ValueError):
            bulk.university_registration(self.row, "例大学附属病院", DAY, imp.digest)
