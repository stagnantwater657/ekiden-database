"""Negative controls and replay tests for narrowly pinned source recovery."""
import hashlib
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import performance_documents
import recovered_finishes20 as recovery


class RecoveryTests(unittest.TestCase):
    def test_same_document_other_partition_is_untouched(self):
        entry = next(e for e in recovery.PARTITIONS.values() if e["kind"] == "html")
        other = dict(entry, date="2020-11-29", layout="team-rescan-tokai20-kokugakuin")
        previous = [{"locator": "table/1/row/2", "name": "Another row"}]
        self.assertEqual(list(recovery.supplement(b"", other, iter(previous))), previous)
        self.assertEqual(list(recovery.supplement(b"", {"sha256": "0" * 64}, previous)), previous)

    def test_changed_bytes_fail_closed(self):
        for entry in recovery.PARTITIONS.values():
            with self.assertRaises(ValueError):
                list(recovery.supplement(b"wrong bytes", dict(entry, path="unused"), []))

    def test_exact_row_and_idempotence(self):
        data = b"private fixture replacement"
        digest = hashlib.sha256(data).hexdigest()
        template = next(e for e in recovery.PARTITIONS.values() if e["layout"] == "rescan-track20-hokuren")
        entry = dict(template, sha256=digest)
        header = "男子 男子Men10000m A 決勝A組 競技結果"
        row = "9[21] 235 LUKA Msembi MUSEMBI Luka (東京国際大学・埼玉KEN)28:38.82"
        page = header + "\n" * 14 + row
        with patch.dict(recovery.PARTITIONS, {digest: entry}), \
                patch.object(performance_documents, "pdf_text", return_value={1: page}) as reader:
            prior = [{"locator": "page/1/line/7", "time": "27:58.43"}]
            recovered = list(recovery.supplement(data, entry, iter(prior)))
            self.assertEqual(recovered[0], prior[0])
            self.assertEqual(len(recovered), 2)
            actual = recovered[1]
            self.assertEqual((actual["name"], actual["time"], actual["bib"], actual["heat"], actual["rank"]),
                             ("MUSEMBI Luka", "28:38.82", "235", 1, 9))
            self.assertEqual(list(recovery.supplement(data, entry, recovered)), recovered)
            for conflict in (dict(actual, time="28:38.81"), dict(actual, locator="page/1/line/16")):
                with self.assertRaises(ValueError):
                    list(recovery.supplement(data, entry, [conflict]))
            reader.return_value = {1: page.replace("28:38.82", "28:38.81")}
            with self.assertRaises(ValueError):
                list(recovery.supplement(data, entry, []))

    def test_student_roster_must_have_matching_bib_school_and_name(self):
        import rescan_road2122

        entry = next(e for e in recovery.PARTITIONS.values() if e["layout"] == "rescan-road-2122-student22")
        pages = {1: entry["meet_name"], 5: "\n" * 25 + "212 269 ?野 優輝 1:06:01 other columns"}
        with patch.object(performance_documents, "pdf_text", return_value=pages), \
                patch.object(rescan_road2122, "supporting_roster") as roster:
            for bad in ({}, {("269", "柗野優輝"): "他大学"}, {("268", "柗野優輝"): "明治学院大学"}):
                roster.return_value = bad
                with self.assertRaises(ValueError):
                    recovery._recover(b"", entry)
            roster.return_value = {("269", "柗野優輝"): "明治学院大学"}
            self.assertEqual(recovery._recover(b"", entry)["name"], "?野 優輝")


if __name__ == "__main__":
    unittest.main()
