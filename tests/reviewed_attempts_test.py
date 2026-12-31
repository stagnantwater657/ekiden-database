"""Regression checks for separately numbered finishes and athlete-specific evidence."""
import copy
import json
from pathlib import Path
import unittest

from performance_bulk_identity_test import docs, imp
import ordinary_identity as oi
from reviewed_attempts import attempt_key, distinct_attempts


class ReviewedAttempts(unittest.TestCase):
    def setUp(self):
        pin = json.loads(Path(oi.__file__).with_name("reviewed-attempts.json").read_bytes())[0]
        self.source = next(x for x in json.loads(docs.OFFICIAL_TEAMS.read_bytes())
                           if x["sha256"] == pin["sha256"] and x["event"] == "5000m"
                           and x["meet_id"] == "meet-2020-hiu-85")
        self.rows = []
        for index, mark in enumerate(("15:18.57", "14:43.15"), 1):
            raw = dict(locator=f"paragraph/10/attempt/{index}", name="堤 真人", team="平成国際大学",
                       time=mark, heat=None, rank=None, rank_scope="unknown", round="timed-final")
            self.rows.append(docs.source_record("hiu", self.source, raw))
        self.athlete, self.school = pin["athlete"], pin["university"]
        self.ids = oi.OrdinaryIdentities(dict(
            athletes=[dict(id=self.athlete, name=pin["name"])],
            universities=[dict(id=self.school, name=pin["team"])],
            document_aliases={}, document_history={self.athlete: [dict(university_id=self.school, date=pin["date"])]}
        ))

    def stored(self, row):
        return dict(athleteId=self.athlete, universityId=self.school, event="5000m",
                    meetId=row["race_id"], meetName=row["race_name"], date=row["race_date"],
                    timeMilliseconds=row["finish_time_milliseconds"], timeOriginal=row["finish_time"],
                    observedName=row["athlete_name_original"], observedAffiliation=row["school_name_original"],
                    heat=None, rank=None, rankScope="unknown", round="timed-final", status="finished",
                    source=dict(url=row["source_url"], pointer=row["source_record_pointer"],
                                id=row["source_id"], sha256=row["source_file_sha256"]))

    def test_expected_pair_has_two_keys_without_heat(self):
        first, second = map(self.stored, self.rows)
        self.assertTrue(self.ids._distinct_heats(iter(self.rows), []))
        self.assertTrue(self.ids._distinct_heats([self.rows[1]], [first]))
        self.assertTrue(distinct_attempts([first, second]))
        self.assertNotEqual(imp.natural(first), imp.natural(second))
        self.assertFalse(imp.finish_conflict(first, second))
        self.assertTrue(imp.finish_conflict(first, first))
        self.assertIsNone(first["heat"])
        self.assertIsNone(second["rank"])

    def test_not_a_general_missing_heat_exception(self):
        a, b = self.rows
        for patch in (dict(source_file_sha256="0" * 64), dict(athlete_name_original="別 人"),
                      dict(school_name_original="別大学"), dict(finish_time="14:43.16"),
                      dict(finish_time_milliseconds=918570), dict(race_date="2020-12-27"),
                      dict(race_id="elsewhere"), dict(source_record_pointer="/html/paragraph/10/attempt/3"),
                      dict(raw_record=a["raw_record"]), dict(status="DNF"), dict(heat=2), dict(rank=1)):
            with self.subTest(patch=patch):
                changed = dict(b, **patch)
                self.assertIsNone(attempt_key(changed))
                self.assertFalse(self.ids._distinct_heats([a, changed], []))
        self.assertFalse(distinct_attempts([a, a]))
        self.assertFalse(distinct_attempts([a, b, b]))

    def test_stored_identity_and_time_are_bound(self):
        first, second = map(self.stored, self.rows)
        for patch in (dict(athleteId="wrong"), dict(universityId="wrong"),
                      dict(timeMilliseconds=918570), dict(timeOriginal="14:43.16"),
                      dict(status="did-not-finish"), dict(source=first["source"])):
            self.assertFalse(distinct_attempts([first, dict(second, **patch)]))

    def test_selection_only_accepts_the_reviewed_individual(self):
        row = dict(athlete_name_original="田島 駿介", school_name_original="学連",
                   source_file_sha256="d684742784c1da08ccdbbec58b8a005cbd189297bc405ea947259769fa454fed",
                   source_record_pointer="/pdf/page/5/column/2/line/25", raw_record={"bib": "2221"},
                   race_date="2023-11-25", event_type="5000m")
        row["source_id"] = "document-" + row["source_file_sha256"]
        self.assertEqual(self.ids.affiliation(row), "university-9c204ad92d5d")
        for patch in (dict(raw_record={"bib": "2222"}), dict(race_date="2023-11-11"),
                      dict(source_record_pointer="/pdf/page/5/column/2/line/26"),
                      dict(athlete_name_original="別 人"), dict(source_file_sha256="1" * 64)):
            self.assertIsNone(self.ids.affiliation(dict(row, **patch)))
        key = docs.record_id(row)
        self.ids.links[key] = copy.deepcopy(self.ids.links[key])
        self.ids.links[key]["reviewed"] = False
        self.assertIsNone(self.ids.affiliation(row))
