"""Pinned, offline fixtures for the 2025 recovered result partitions."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import performance_documents as docs
import performance_import as imp
import season25_finals as finals


class FinalResults(unittest.TestCase):
    def test_tamana_one_document_only(self):
        item = dict(path="half.pdf", url=docs._TAMANA_2025, meet_id="half", meet_name="Half",
                    event="half-marathon", date="2025-03-02", kind="road-pdf", pages=[1],
                    layout="tamana-2025-half",
                    sha256="13df874020eccca2d02268fa25e7b985b11405ae0fd42a6273d2a5157ff46133")
        docs.validate(item)
        with self.assertRaises(ValueError):
            docs.public_url(item["url"])
        for changed in ({"url": item["url"] + "&page=1"}, {"layout": "archive-2025"},
                        {"url": item["url"].replace("151633", "151634")}, {"sha256": "0" * 64}):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                docs.validate(dict(item, **changed))
        with self.assertRaises(ValueError):
            docs.parse_bytes(b"Fake", item)

    def test_rku_uses_next_distance_and_drops_dns(self):
        fixture = ["No.2", "競技会", "02/24 男子 決勝 3 1 一郎 太郎 1 学生大 33:11.25 二郎 1 学生大 棄権",
                   "10000m 東京 千葉", "2 三郎 1 学生大 34:11.22", "02/24 女子 決勝 1 四郎 1 学生大 35:11.00",
                   "10000m 東京"]
        e = dict(meet_name="競技会", date="2025-02-24", event="10000m")
        results = list(finals._rku(fixture, 2, e))
        self.assertEqual([(s["heat"], s["rank"], s["time"]) for s in results],
                         [(3, 1, "33:11.25"), (3, 2, "34:11.22")])
        self.assertEqual(list(finals._rku(fixture, 2, dict(e, event="5000m"))), [])

    def test_tamana_overall_rank_is_not_university_subrank(self):
        lines = [""] * 16
        lines[3:5] = ["第76回 金栗杯玉名ハーフマラソン大会 開催日:2025年3月2日(日)", "ハーフマラソンの部"]
        lines[14] = "順位 No 氏名 記録 都道府県 所属団体"
        lines.extend(["1 55 田中 太郎 1:04:00 千葉 市役所", "2 65 佐藤 太郎 1:04:01 東京 陸上大学"])
        rows = list(finals._tamana(lines))
        self.assertEqual([(r["rank"], r["rank_scope"], r["locator"]) for r in rows],
                         [(2, "overall", "page/1/line/18")])
        lines[4] = "男子10キロの部"
        with self.assertRaises(ValueError):
            list(finals._tamana(lines))

    def test_warning_requires_legend_and_ranked_mark(self):
        full = ["出力", "男子一般 5000m (12) 10月 5日 15:00", "全12組", "1組", "順位", "1", "2",
                "2 18 71 田中 太郎", "タナカ タロウ 学生大 15:11.25 YC", "凡例(YC :警告)"]
        def parse():
            return finals._grouped({1: (full, full, [])}, {"pages": [1]})
        self.assertEqual(parse()[0]["rank"], 2)
        full[-1] = "凡例"
        with self.assertRaises(ValueError):
            parse()
        full[-1] = "凡例(YC :警告)"
        full[-2] = "タナカ タロウ 学生大 DQ"
        with self.assertRaises(ValueError):
            parse()

    def test_single_final_is_pinned_and_cannot_be_relabelled(self):
        original = next(x for x in json.loads(docs.OFFICIAL_HTTP.read_bytes())
                        if x["layout"] == "nssu-2025-single" and x["pages"] == [35])
        info = dict(original, path="source.pdf")
        self.assertEqual(docs.validate({k: v for k, v in info.items() if k != "variant"}), "NCG")
        for change in ({"date": "2025-11-29"}, {"pages": [34]}, {"layout": "nssu-2025-grouped"}):
            with self.assertRaises(ValueError):
                docs.validate({k: v for k, v in dict(info, **change).items() if k != "variant"})
        page = ["NCG男子5000m", "審判長", "記録主任", "11月30日 00:00 決 勝"] + ["..."] * 48
        page[43], page[51] = "19 11 42 一郎 太郎(03)(4) 学生大学 13:56.28", "23 10 41 佐藤 太郎 陸上大学 14:03.17"
        left = ["NCG男子5000m", "決 勝", "順位 ORD ナンバー 氏名 所属 記録 コメント", page[43], page[51]]
        parsed = finals._single((page, left, []), info)
        self.assertEqual([(r["name"], r["rank"], r["heat"], r["variant"]) for r in parsed],
                         [("一郎 太郎", 19, None, "NCG"), ("佐藤 太郎", 23, None, "NCG")])
        with self.assertRaises(ValueError):
            finals._single((page + ["Heat1"], left, []), info)
        with self.assertRaises(ValueError):
            finals._single((page, left[:-1], []), info)
        # Local byte fixture substitutes for the original PDF only here.
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            (folder / "source.pdf").write_bytes(b"fixture")
            rule = dict(original, sha256=docs.sha256(b"fixture"))
            entry = dict(rule, path="source.pdf")
            entry.pop("variant")
            (folder / "http.json").write_text(json.dumps([rule]))
            catalogue = folder / "catalogue.json"
            catalogue.write_text(json.dumps({"a": entry}))
            with patch.object(docs, "OFFICIAL_HTTP", folder / "http.json"), patch.object(
                    docs, "parse_bytes", return_value=parsed):
                doc = docs.Catalogue(catalogue, imp.filehash(catalogue))
                row = next(iter(doc.records("a").values()))
                match = dict(source_record=row, record_id=docs.record_id(row), athlete_id="a", university_id="u",
                             registered_name=row["athlete_name_original"], audit_marker="test", rule_version="test",
                             status="AUTO_MATCHED")
                self.assertIsNone(imp.convert(match, {"a"}, {"u"}, documents=doc)["heat"])
                for change in (dict(heat=1), dict(round="heat"), dict(rank_scope="group"),
                               dict(source_record_pointer="/pdf/page/35/line/45/slot/1")):
                    with self.subTest(change=change), self.assertRaises(ValueError):
                        imp.convert(dict(match, source_record=dict(row, **change)), {"a"}, {"u"}, documents=doc)


if __name__ == "__main__":
    unittest.main()
