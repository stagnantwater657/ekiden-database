"""Offline HTTP HTML tests. Synthetic lane bytes and an isolated test trust file."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ordinary_identity as oi
import performance_documents as docs
import performance_import as imp
import reviewed_http_html as adapter


SHEET = """<html><head><title>第１回試験会</title></head><body>
<center>第１回試験会<br>
2020年12月19日～12月20日</center><center>競技結果</center>
<font>■共通男子10000m<br>決勝ﾀｲﾑﾚｰｽ
3組<br>12月20日<br>
<font>DNS<br>[10]</font>欠場 一郎<br><font>例大学 / 東京</font><br><hr>
<font>1着&nbsp;29:11.22 <font></font><br>
[18]</font>&nbsp;試験 二郎
(2)<br><font>例大学&nbsp;/&nbsp;東京</font><br><hr>
<font>2着 29:12.34 [23]</font>試験 三郎<br><font>例大学 / 東京</font><br><hr>
</font></body></html>"""


def entry(rule):
    return dict({k: v for k, v in rule.items() if k not in {"heat", "variant", "pointers"}},
                path="race.html")


class HttpHtmlTests(unittest.TestCase):
    def test_matsudo_approval_is_exact(self):
        rule, = json.loads(adapter.REVIEWS.read_bytes())
        self.assertEqual(rule, dict(
            url="http://www.mrk-tandf.jp/pdf/200/200th_20day/RS3_0_7_3_0_0.html",
            sha256="86b0229fa3b9119efaf5a9e356bce95b02f716550d57da575c5234e1f84203da",
            date="2020-12-20", event="10000m", meet_id="meet-2020-matsudo-200",
            meet_name="第200回松戸市陸上競技記録会", kind="html", layout="http-html-matsudo",
            pages=[], heat=3, variant="regular", pointers=["/html/section/1/item/14"]))
        e = entry(rule)
        self.assertEqual(docs.validate(e), "regular")
        with self.assertRaises(ValueError):
            docs.public_url(e["url"])
        for changes in (
            dict(url=e["url"].replace("_7_3_", "_7_2_")), dict(url=e["url"] + "?id=1"),
            dict(url=e["url"].replace("http:", "https:")), dict(sha256="0" * 64),
            dict(date="2020-12-19"), dict(date_end="2020-12-21"), dict(event="5000m"),
            dict(meet_name="他大会"), dict(meet_id="another"), dict(layout="other"),
            dict(kind="track-pdf", pages=[1]), dict(pages=[1]), dict(heat=3),
            dict(url="https://other.example.org/results", layout="other"),
            dict(url="http://other.example.org/results", sha256="1" * 64, layout="other"),
            dict(path="//server/share.html"), dict(pointers=["/html/section/1/item/2"]),
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                docs.validate(dict(e, **changes))

    def fixture(self, text=SHEET, **changes):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.snapshot = root / "race.html"
        self.snapshot.write_bytes(text.encode("cp932"))
        rule = dict(url="http://test.example.org/heat3.html", sha256=imp.filehash(self.snapshot),
                    date="2020-12-20", meet_id="test", meet_name="第1回試験会", event="10000m",
                    kind="html", layout="http-html-matsudo", pages=[], heat=3,
                    variant="regular", pointers=["/html/section/1/item/2"])
        rule.update(changes)
        reviews = root / "rules.json"
        reviews.write_bytes(json.dumps([rule]).encode())
        mock = patch.object(adapter, "REVIEWS", reviews)
        mock.start()
        self.addCleanup(mock.stop)
        self.catalog = root / "catalog.json"
        self.catalog.write_bytes(json.dumps({"race": entry(rule)}).encode())
        self.pin = imp.filehash(self.catalog)
        return docs.Catalogue(self.catalog, self.pin)

    def test_only_reviewed_physical_item_is_importable(self):
        catalog = self.fixture()
        row, = catalog.records("race").values()
        self.assertEqual(row["raw_record"], dict(
            locator="section/1/item/2", name="試験 二郎", team="例大学", bib="18",
            time="29:11.22", rank=1, heat=3, round="timed-final", rank_scope="group", variant="regular"))
        self.assertEqual(oi.OrdinaryIdentities.publication(row), "organizer")
        match = dict(record_id=docs.record_id(row), status="AUTO_MATCHED", athlete_id="a",
                     university_id="u", registered_name="試験 二郎", rule_version=oi.VERSION,
                     audit_marker="AUTO_MATCHED_BULK_SAME_SCHOOL", source_record=row)
        result = imp.convert(match, {"a"}, {"u"}, documents=catalog)
        self.assertEqual(oi.OrdinaryIdentities.publication(result), "organizer")
        self.assertEqual(result["source"]["pointer"], "/html/section/1/item/2")
        self.assertEqual(result["timeMilliseconds"], 1751220)
        for changed in (dict(heat=4), dict(heat=None), dict(round="heat"), dict(rank_scope="overall"),
                        dict(source_record_pointer="/html/section/1/item/3"), dict(race_date="2020-12-21")):
            with self.subTest(changed=changed):
                self.assertIsNone(oi.OrdinaryIdentities.publication(dict(row, **changed)))
        for changed in (dict(heat=4), dict(rank=2), dict(athlete_name_original="試験 三郎"),
                        dict(finish_time="29:11.12", finish_time_milliseconds=1751120),
                        dict(source_record_pointer="/html/section/1/item/3")):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                imp.convert(dict(match, source_record=dict(row, **changed)), {"a"}, {"u"}, documents=catalog)
        with self.assertRaises(ValueError):
            imp.convert(match, {"a"}, {"u"}, False, documents=catalog)
        with self.assertRaises(ValueError):
            imp.convert(match, {"a"}, {"u"})
        self.snapshot.write_bytes(self.snapshot.read_bytes() + b" ")
        with self.assertRaisesRegex(ValueError, "Source hash"):
            docs.Catalogue(self.catalog, self.pin).records("race")
        with self.assertRaises(ValueError):
            adapter.parse(self.snapshot.read_bytes(), catalog.entries["race"])

    def test_reject_changed_heading_or_nonfinish_even_with_test_digest(self):
        for old, new in (("第１回", "第２回"), ("競技結果", "出場一覧"), ("2020年", "2021年"),
                         ("12月20日", "12月21日"), ("10000m", "5000m"), ("3組", "2組"),
                         ("決勝ﾀｲﾑﾚｰｽ", "予選"), ("29:11.22", "29:11.22 DQ"),
                         ("29:11.22", "DNF"), ("例大学", "例大学 PM"),
                         ("29:11.22", "参考 29:11.22"), ("29:11.22", "29:11.22 OP")):
            with self.subTest(new=new), self.assertRaises(ValueError):
                self.fixture(SHEET.replace(old, new)).records("race")
        for indexes in ([1], [4], [], [2, 2]):
            with self.subTest(indexes=indexes), self.assertRaises(ValueError):
                self.fixture(pointers=[f"/html/section/1/item/{i}" for i in indexes]).records("race")


if __name__ == "__main__":
    unittest.main()
