"""Domestic footwear transition, tightly scoped to the verified results."""
from copy import deepcopy
from pathlib import Path
import json
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import jaaf_transition20 as transition


class TransitionTests(unittest.TestCase):
    def setUp(self):
        self.row = dict(locator="page/3/line/4", name="選手 名", team="大学", time="14:32.00", rank=1)
        self.marked = dict(self.row, original_note="TR5", printed="14:32.00 TR5", reason="footwear_note")
        self.review = dict(locators=[self.row["locator"]],
                           sha256=transition.fingerprint({self.row["locator"]: ["TR5", self.row]}))

    def test_exact_finish_only(self):
        other = dict(self.marked, locator="page/3/line/5")
        original = deepcopy(self.marked)
        self.assertEqual(transition.reviewed_rows([other, self.marked], self.review), [self.row])
        self.assertEqual(original, self.marked)

    def test_reject_modified_result_and_missing_row(self):
        for fields in (dict(time="14:31.00"), dict(rank=2), dict(original_note="NSS"),
                       dict(name="別 名"), dict(reason="non_official_finish")):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                transition.reviewed_rows([dict(self.marked, **fields)], self.review)
        with self.assertRaises(ValueError):
            transition.reviewed_rows([], self.review)
        with self.assertRaises(ValueError):
            transition.reviewed_rows([self.marked, self.marked], self.review)

    def test_reject_disqualification_and_nonfinish(self):
        for flag in ("DQ", "DNS", "DNF", "DSQ", "失格", "参考", "非公認"):
            with self.subTest(flag=flag), self.assertRaises(ValueError):
                transition.reviewed_rows([dict(self.marked, printed=flag + " TR5")], self.review)

    def test_partition_binding(self):
        entries = json.loads(Path(transition.__file__).with_name("rescan-partitions.json").read_bytes())
        entry = next(e for e in entries if e["layout"] == "rescan-track20-iwate"
                     and transition.review_for(e))
        for change in (dict(date="2020-12-01"), dict(date="2020-07-27"),
                       dict(sha256="0" * 64), dict(pages=[999]), dict(meet_id="other")):
            self.assertIsNone(transition.review_for(dict(entry, **change)))
