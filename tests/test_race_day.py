"""Race-day identity decisions using only synthetic registration evidence."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import performance_documents as docs


class RaceDayCardTests(unittest.TestCase):
    def setUp(self):
        self.row = docs.source_record(
            "race", dict(kind="html", event="5000m", sha256="a" * 64, date="2026-04-01",
                         meet_id="race", meet_name="Fixture", url="https://example.org/race"),
            dict(name="高田 一郎", team="試験工業大学", time="14:30.00", locator="table/1/row/2"))
        self.origin = ("b" * 64, "/html/table/3/row/1")
        self.anchor = dict(date="2026-06-01", university_id="u", source_row=self.origin,
                           source_record_id="other-result")
        self.reg = dict(
            athletes=[dict(id="a", name="高田一郎")],
            universities=[dict(id="u", name="試験工業大学", aliases=["試工大"]),
                          dict(id="v", name="別大学")],
            teams=[dict(name="試験工業大学同好会", universityId="u")],
            ordinary_match_profiles=[], document_aliases={},
            document_cards={"a": ("u", self.origin)}, document_history={"a": [self.anchor]})

    def decide(self, **changes):
        return docs.DocumentIdentities(self.reg).decision(dict(self.row, **changes))

    def test_exact_registered_labels_and_reviewed_alias_keep_the_audit_trail(self):
        for label, aliases in (("試験工業大学", {}), ("試験工業大", {}), ("試工大", {}),
                               ("試験工大", {"試験工大": "u"})):
            with self.subTest(label=label):
                self.reg["document_aliases"] = aliases
                match = self.decide(school_name_original=label)
                self.assertIsNotNone(match)
                self.assertEqual((match["athlete_id"], match["university_id"]), ("a", "u"))
                self.assertEqual(match["record_id"], docs.record_id(self.row))
                self.assertEqual(match["status"], "AUTO_MATCHED")
                self.assertEqual(match["audit_marker"], "AUTO_MATCHED_RACE_DAY_CARD")
                self.assertFalse(match["review_required"])
                self.assertEqual(match["counter_evidence"], [])
        self.assertEqual(self.reg["document_history"]["a"], [self.anchor])
        self.assertEqual(self.anchor["date"], "2026-06-01")

    def test_no_internal_id_team_inference_or_unknown_school(self):
        for label in ("u", "試験工業大学同好会", "試験工業大附属高校", "試工大OB",
                      "学連・試験工業大", "試験工業大学大学院", "関東学生連合", "不明大", "別大学", ""):
            with self.subTest(label=label):
                self.assertIsNone(self.decide(school_name_original=label))

    def test_normalized_label_conflicts_across_registries(self):
        self.reg["universities"][1]["aliases"] = ["試工大学"]
        self.assertIsNone(self.decide(school_name_original="試工大"))
        self.reg["document_aliases"] = {"試験工業大": "v"}
        self.assertIsNone(self.decide())

    def test_only_the_unique_primary_name_qualifies(self):
        self.assertIsNone(self.decide(counter_evidence=["conflicting identity"]))
        self.assertIsNone(self.decide(athlete_name_original="髙田一郎"))
        self.reg["athletes"][0]["aliases"] = ["高田一朗"]
        self.assertIsNone(self.decide(athlete_name_original="高田一朗"))
        for other in (dict(id="b", name="高田 一郎"), dict(id="b", name="髙田一郎"),
                      dict(id="b", name="別人", aliases=["高田一郎"])):
            with self.subTest(other=other):
                self.reg["athletes"][1:] = [other]
                self.assertIsNone(self.decide())

    def test_card_must_bind_to_an_independent_result_for_that_school(self):
        current = (self.row["source_file_sha256"], self.row["source_record_pointer"])
        for card, evidence in (
            ({}, self.anchor),
            ({"a": ("v", self.origin)}, self.anchor),
            ({"a": ("u", self.origin)}, dict(self.anchor, source_row=("c" * 64, "/html/other"))),
            ({"a": ("u", current)}, dict(self.anchor, source_row=current, date=self.row["race_date"])),
            ({"a": ("u", self.origin)}, dict(self.anchor, source_record_id=docs.record_id(self.row))),
        ):
            with self.subTest(card=card, evidence=evidence):
                self.reg.update(document_cards=card, document_history={"a": [evidence]})
                self.assertIsNone(self.decide())

    def test_roster_selection_and_contrary_history_block_card_reuse(self):
        roster = dict(date="2026-07-01", university_id="u", source_id="roster")
        for extra in (roster, dict(date="2026-03-01", university_id=None, edition_id="selection"),
                      dict(self.anchor, source_row=("c" * 64, "/html/other"),
                           source_record_id="another-result", university_id="v")):
            with self.subTest(extra=extra):
                self.reg["document_history"]["a"] = [self.anchor, extra]
                self.assertIsNone(self.decide())
        self.reg["document_history"]["a"] = [self.anchor]
        self.reg["ordinary_match_profiles"] = ["a"]
        self.assertIsNone(self.decide())
        self.reg["document_cards"] = {}
        self.reg["document_history"]["a"] = [roster]
        self.assertIsNone(self.decide())
        roster["date"] = "2026-03-01"
        self.assertEqual(self.decide()["audit_marker"], "AUTO_MATCHED_NAME_UNIVERSITY")

    def test_other_row_in_same_race_document_cannot_trigger_card_fallback(self):
        sibling = (self.row["source_file_sha256"], "/html/table/1/row/3")
        self.reg["document_cards"]["a"] = ("u", sibling)
        self.reg["document_history"]["a"] = [
            dict(self.anchor, date=self.row["race_date"], source_row=sibling)]
        match = self.decide()
        if match is not None:
            self.assertEqual(match["audit_marker"], "AUTO_MATCHED_NAME_UNIVERSITY")


if __name__ == "__main__":
    unittest.main()
