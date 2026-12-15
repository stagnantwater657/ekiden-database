"""R12 source policy. No personal data, downloads or private archives required."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import performance_documents as docs


class OfficialTeamSources(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(docs.__file__).with_name("official_teams.json")
        cls.rules = json.loads(path.read_bytes())

    def test_distinct_reviewed_partitions(self):
        seen = set()
        for rule in self.rules:
            self.assertTrue(rule["url"].startswith("https://"))
            self.assertTrue(rule["layout"].startswith("team-"))
            self.assertNotIn("path", rule)
            self.assertIsNone(docs.validate(dict(rule, path="snapshot.local")))
            partition = (rule["sha256"], rule["meet_id"], rule["event"])
            self.assertNotIn(partition, seen)
            seen.add(partition)
        self.assertTrue(seen)

    def test_metadata_is_bound_as_a_unit(self):
        entry = dict(self.rules[0], path="original")
        for field, value in dict(url="https://example.org/report", layout="other",
                                 sha256="0" * 64, meet_name="New", meet_id="other",
                                 date="2025-01-01", event="marathon",
                                 kind="track-json", pages=[1]).items():
            with self.subTest(field=field), self.assertRaises(ValueError):
                docs.validate({**entry, field: value})

    def test_no_downgrade_or_relabelling(self):
        entry = dict(self.rules[0], path="source")
        for changes in (dict(url=entry["url"].replace("https:", "http:")),
                        dict(layout="other", url="https://example.org/meet"),
                        dict(layout="other", sha256="1" * 64),
                        dict(url="https://example.org", sha256="2" * 64)):
            with self.assertRaises(ValueError):
                docs.validate({**entry, **changes})

    def test_post_number_is_not_a_general_exception(self):
        with self.assertRaises(ValueError):
            docs.public_url("https://example.org/?p=123")
        entry = next(x for x in self.rules if x["layout"] == "team-soka252")
        with self.assertRaises(ValueError):
            docs.validate(dict(entry, path="source", url=entry["url"] + "1"))

    def test_rejects_replaced_archive_before_parsing(self):
        with TemporaryDirectory() as d:
            path = Path(d) / "catalog.json"
            path.write_text(json.dumps({"a": dict(self.rules[0], path="local")}), encoding="utf8")
            (path.parent / "local").write_bytes(b"changed")
            cat = docs.Catalogue(path, docs.sha256(path.read_bytes()))
            with patch.object(docs, "parse_bytes") as parse, self.assertRaisesRegex(ValueError, "hash"):
                cat.records("a")
            parse.assert_not_called()

    def test_date_range_bound_to_both_team_reports(self):
        for layout in ("team-koshin-ibaraki", "team-koshin-tsukuba"):
            entry = dict(next(x for x in self.rules if x["layout"] == layout), path="local")
            self.assertEqual((entry["date"], entry["date_end"]), ("2026-08-26", "2026-08-27"))
            wrong = dict(entry, date_end="2026-08-28")
            removed = {k: v for k, v in entry.items() if k != "date_end"}
            for modified in (wrong, removed):
                with self.assertRaises(ValueError):
                    docs.validate(modified)
            record = docs.source_record("example", entry, dict(
                name="架空 一郎", team="例大学", time="15:24.31", locator="p/12"))
            self.assertEqual(record["race_date_end"], "2026-08-27")

    def test_ibaraki_row_span_and_printed_separator(self):
        entry = next(x for x in self.rules if x["layout"] == "team-koshin-ibaraki")
        sheet = """<title>8/26,27 第75回 関東甲信越大学体育大会 - 茨城大学陸上競技部</title>
        <table><tr><th>種目</th><th>名前</th><th>記録</th><th>備考</th></tr>
        <tr><td rowspan="3">男子5000m決勝</td><td>架空一郎</td><td>15;20.43</td><td>5位</td></tr>
        <tr><td>架空二郎</td><td>16:10.22</td><td></td></tr>
        <tr><td>架空三郎</td><td>DNS</td><td></td></tr></table>"""
        rows = docs.parse_bytes(sheet.encode(), entry)
        self.assertEqual([(r["time"], r["rank"]) for r in rows], [("15:20.43", 5), ("16:10.22", None)])
        with self.assertRaises(ValueError):
            docs.parse_bytes(sheet.replace("男子", "女子").encode(), entry)

    def test_tsukuba_uses_only_mens_final(self):
        entry = next(x for x in self.rules if x["layout"] == "team-koshin-tsukuba")
        sheet = """<h1>【結果報告】第75回・2026関東甲信越大学体育大会</h1>
        <p>2026年8月26（水）、27日（木）</p><p>〈男子〉</p>
        <p>○5000m</p><p>【決勝】</p><p>架空一郎（体育3） 15:23.34 3位</p>
        <p>〈女子〉</p><p>○5000m</p><p>【決勝】</p><p>架空花子（体育3） 17:23.34 4位</p>"""
        row, = docs.parse_bytes(sheet.encode(), entry)
        self.assertEqual((row["name"], row["rank"], row["locator"]), ("架空一郎", 3, "p/5"))
        with self.assertRaises(ValueError):
            docs.parse_bytes(sheet.replace("26（水）", "25（火）").encode(), entry)

    def test_toyo_event_in_annual_report(self):
        entry = next(x for x in self.rules if x["layout"] == "team-toyo-shibetsu")
        sheet = ("<title>東洋大学 陸上競技部長距離部門 - 2026年度</title>" + "<section></section>" * 14 +
                 "<section><h2>【第39回サンフォード士別ハーフマラソン大会】</h2><p>7月12日(日)</p>"
                 "<p>〈男子ハーフマラソン〉</p><p>2位 架空 一郎 1時間02分23秒 PB</p></section>")
        row, = docs.parse_bytes(sheet.encode(), entry)
        self.assertEqual((row["name"], row["time"], row["locator"]), ("架空 一郎", "1:02:23", "section/15/p/3"))
        self.assertNotIn("race_date_end", docs.source_record("test", entry, row))
        with self.assertRaises(ValueError):
            docs.parse_bytes(sheet.replace("男子", "女子").encode(), entry)


if __name__ == "__main__":
    unittest.main()
