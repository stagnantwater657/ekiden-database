"""Ordinary result identity checks on synthetic race rows and approved moves."""
import json
import unittest
from unittest.mock import patch

from performance_bulk_identity_test import DAY, TEAM, bulk, docs, fixture, imp
import ordinary_identity as oi


class IdentityFixture(unittest.TestCase):
    def setUp(self):
        data, entry = fixture()
        self.row = docs.source_record("event", entry, next(iter(docs.parse_bytes(data, entry))))
        self.reg = dict(universities=[dict(id="east", name=TEAM), dict(id="west", name="例西大学")],
                        athletes=[], document_history={}, document_aliases={}, ordinary_match_profiles={})
        self.policy = dict(transitions={}, links={}, cards={}, conflicts=[], holds=[])

    def identities(self, rows=()):
        with patch.object(oi, "EVIDENCE") as source:
            source.read_bytes.return_value = json.dumps(self.policy).encode()
            return oi.OrdinaryIdentities(self.reg, rows)


class RadicalTests(IdentityFixture):
    def test_pdf_radicals_normalize_both_fields_without_editing_the_raw_row(self):
        self.reg["athletes"] = [dict(id="a", name="大西 卓巳")]
        self.reg["document_history"]["a"] = [dict(university_id="west")]
        row = dict(self.row, athlete_name_original="大⻄ 卓⺒", school_name_original="例⻄大学")
        before = row.copy()
        decision = self.identities().decision(row)
        self.assertEqual((decision["athlete_id"], decision["university_id"]), ("a", "west"))
        self.assertEqual(decision["registered_name"], "大西 卓巳")
        self.assertEqual(row, before)
        self.assertNotEqual(oi.name_key("卓巳"), oi.name_key("卓己"))

    def test_new_card_keeps_id_and_exact_registration_locator(self):
        row = dict(self.row, athlete_name_original="⻑谷川 ⻘")
        original, src = bulk.registration(row, DAY, imp.digest)
        card, source = oi.registration(row, DAY, imp.digest)
        self.assertEqual(card, dict(original, name="長谷川 青"))
        self.assertEqual(src, source)
        self.assertEqual(row["athlete_name_original"], "⻑谷川 ⻘")
        self.reg.update(athletes=[card], registration_rows={card["id"]: bulk.source_key(row)})
        self.assertEqual(self.identities([row]).resolve(row)[1], "NEW")
        other = dict(row, source_record_pointer="/other")
        self.assertIsNone(self.identities([other]).decision(other))

    def test_normalized_school_does_not_erase_a_scoped_conflict(self):
        row = dict(self.row, school_name_original="例⻄大学")
        self.reg["document_scoped_aliases"] = {docs.record_id(row): dict(label="例⻄大学", id="east")}
        self.assertEqual(self.identities().resolve(row)[1], "SCHOOL")

    def test_normalized_spelling_does_not_cross_schools_or_choose_a_namesake(self):
        row = dict(self.row, athlete_name_original="⻘木 一")
        self.reg["athletes"] = [dict(id="a", name="青木 一")]
        self.reg["document_history"]["a"] = [dict(university_id="west")]
        self.assertEqual(self.identities().resolve(row)[1], "NEW_CARD")
        self.reg["athletes"].append(dict(id="b", name="青木 一"))
        self.reg["document_history"]["b"] = [dict(university_id="west")]
        other = dict(row, school_name_original="例西大")
        self.assertEqual(self.identities().resolve(other)[1], "AMBIGUOUS")

    def test_damaged_names_still_require_review(self):
        ids = self.identities()
        for ch in ("\ue001", "\U000f0001", "\U00100001", "⻈", "⼀", "□"):
            with self.subTest(char=ch):
                row = dict(self.row, athlete_name_original=ch + "木 太郎")
                self.assertEqual(ids.resolve(row)[1], "INCOMPLETE")
                with self.assertRaises(ValueError):
                    oi.registration(row, DAY, imp.digest)


class ProgressionTests(IdentityFixture):
    def setUp(self):
        super().setUp()
        self.row.update(race_date="2025-07-01", athlete_name_original="中 川 光")
        self.reg["athletes"] = [dict(id="a", name="中川 光", aliases=["中川 亮"])]
        self.reg["document_history"]["a"] = []
        self.period = dict(athlete="a", registered="中川 光", university="east", source="https://example.org/move",
                           reviewed=True, through="2025-12-31", **{"from": "2025-01-01"})
        self.policy["studyPeriods"] = [self.period]
        self.reg["competition_evidence"] = ({}, set())
        for uid, day in (("east", "2026-03-01"), ("west", "2026-04-03")):
            key = docs.record_id(dict(self.row, source_record_pointer="/" + uid))
            pointer = (self.row["source_file_sha256"], "/" + uid)
            self.reg["document_history"]["a"].append(dict(university_id=uid, date=day, source_record_id=key,
                                                          source_row=pointer))
            self.reg["competition_evidence"][0]["a", key] = ("id", uid, day, "中川 光", pointer, "meet")
            self.policy["transitions"][key] = dict(athlete="a", registered="中川 光", origin="east",
                                                   university=uid, observed="中川 光", date=day,
                                                   source=self.period["source"])

    def test_single_dates_and_intervals_must_be_fully_covered(self):
        ids = self.identities()
        self.assertEqual(ids.decision(self.row)["athlete_id"], "a")
        row = dict(self.row, race_date="2025-01-01", race_date_end="2025-12-31")
        self.assertEqual(ids.decision(row)["university_id"], "east")
        for changes in (dict(race_date="2024-12-31"), dict(race_date_end="2026-01-01"),
                        dict(race_date="2025-02-30"), dict(race_date_end="2025-06-30"),
                        dict(school_name_original="例西大学"), dict(athlete_name_original="中川 亮"),
                        dict(counter_evidence=["conflict"])):
            with self.subTest(changes=changes):
                self.assertIsNone(ids.decision(dict(self.row, **changes)))

    def test_period_requires_review_and_exact_name_source_and_school(self):
        for key, value in (("reviewed", False), ("source", ""), ("source", "https://example.org/different"),
                           ("athlete", "b"), ("registered", "中川 亮"), ("university", "west"),
                           ("from", "20250101"), ("through", "2025-02-31")):
            with self.subTest(key=key, value=value):
                self.policy["studyPeriods"] = [dict(self.period, **{key: value})]
                self.assertIsNone(self.identities().decision(self.row))
        self.policy["studyPeriods"] = [self.period, dict(self.period, university="west")]
        self.assertIsNone(self.identities().decision(self.row))

    def test_transition_without_both_original_rows_is_insufficient(self):
        self.reg["document_history"]["a"][0]["source_record_id"] = "other"
        self.assertIsNone(self.identities().decision(self.row))

    def test_missing_evidence_or_changed_original_row_does_not_match(self):
        key = self.reg["document_history"]["a"][1]["source_record_id"]
        self.policy["transitions"][key]["observed"] = "中川 亮"
        self.assertIsNone(self.identities().decision(self.row))
        self.policy["transitions"][key]["observed"] = "中川 光"
        self.reg["competition_evidence"][0].pop(("a", key))
        self.assertIsNone(self.identities().decision(self.row))

    def test_conflicting_historical_school_and_namesake_do_not_match(self):
        history = self.reg["document_history"]["a"]
        history.append(dict(university_id="west", date="2025-11-13"))
        self.assertIsNone(self.identities().decision(self.row))
        history.pop()
        self.reg["athletes"].append(dict(id="b", name="中川 光"))
        self.reg["document_history"]["b"] = [dict(university_id="west")]
        self.assertIsNone(self.identities().decision(self.row))

    def test_existing_row_still_requires_exact_date(self):
        ids = self.identities()
        anchor = dict(self.row, athlete_name_original="中川 光", source_record_pointer="/east", race_date="2026-03-01")
        self.assertEqual(ids.decision(anchor)["athlete_id"], "a")
        self.assertIsNone(ids.decision(dict(anchor, race_date="2025-04-01")))
        self.policy.pop("studyPeriods")
        self.assertIsNone(self.identities().decision(self.row))


if __name__ == "__main__":
    unittest.main()
