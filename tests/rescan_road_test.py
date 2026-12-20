"""Exercise result fields and source positions without relying on private files."""
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import rescan_road as road

_AGEO = """ハーフ大学生男子の部
順位 ﾅﾝﾊﾞｰ 氏名 所属 5km 10km
Split 10km Lap 15km Split 15km Lap 20km Split 20km
Lap 記録 Lap ネットタイム（参考記録）
"""
_MARKS = "0:15:00 0:30:00 0:15:00 0:45:00 0:15:00 1:00:00 0:15:00 1:03:00 0:03:00 1:02:58"
_LAP = ("2026函館マラソン ハーフ男子 【Ｆｉｎｉｓｈ】 2026/06/28\n"
        "順位 Ｎｏ 氏 名 所属クラブ 記 録 ﾈｯﾄﾀｲﾑ 部門順 部門名\n"
        "1 100 例示 太郎 例示大学 1:01:33 【1:01:30】 1 ハーフ 男子招待・実業団学連登録"
        "2 102 架空 太郎 架空大学 1:01:45 【1:01:43】 2 ハーフ 男子招待・実業団学連登録")
_URL = "https://result.one.runnet.jp/api/races/356280/categories/3?page=6&num=100&isFixed=true&location=2"


def ageo(text, header=_AGEO):
    with patch.object(road, "pdf_text", return_value={4: header + text}):
        return list(road.parse(b"", dict(event="half-marathon", kind="road-pdf",
                                         layout="rescan-road-ageo", pages=[4])))


class Ageo(unittest.TestCase):
    def test_compact_name_and_team_suffix(self):
        for team in ("東京例示大学駅伝部", "例示大二部", "例示大学大学院", "例示大学陸上部", "例示大學"):
            with self.subTest(team=team):
                row, = ageo(f"98 321 例示太郎 {team} " + _MARKS)
                self.assertEqual((row["name"], row["team"], row["time"], row["rank"]),
                                 ("例示太郎", team, "1:03:00", 98))
                self.assertEqual(row["locator"], "page/4/line/5")

    def test_multiple_tokens_and_missing_affiliation(self):
        row, = ageo("7 424 架空 アンジェロ 次郎 例示大学 " + _MARKS)
        self.assertEqual(row["name"], "架空 アンジェロ 次郎")
        self.assertEqual(ageo("8 321 架空 雄大 " + _MARKS), [])
        self.assertEqual(ageo("9 522 架空 太郎 早大同 " + _MARKS), [])

    def test_no_gun_time_no_fallback(self):
        for mark in ("DNF", "-", "", "0:00:00", "1:71:55"):
            self.assertEqual(ageo("1 71 例示 太郎 例示大学 " + _MARKS.replace("1:03:00", mark)), [])

    def test_no_split_validation(self):
        row, = ageo("1 71 例示 太郎 例示大学 " + _MARKS.replace("0:15:00", "---"))
        self.assertEqual(row["time"], "1:03:00")

    def test_incorrect_headings_are_excluded(self):
        for header in ("", _AGEO.replace("男子", "女子"), _AGEO.replace("ハーフ", "フル")):
            self.assertEqual(ageo("1 71 例示 太郎 例示大学 " + _MARKS, header), [])


class TimingPage(unittest.TestCase):
    def setUp(self):
        self.entry = dict(event="half-marathon", kind="road-json", date="2024-10-27",
                          layout="rescan-road-runnet", url=_URL, pages=[])
        self.rows = [dict(name="架空", teamName="例示大学", categoryRank=i,
                          grossTime="1:18:58", netTime="1:18:42") for i in range(601, 619)]
        self.doc = dict(athletes=self.rows, count=618, locationId=2)

    def parse(self, **changes):
        return list(road.parse(json.dumps(self.doc).encode(), dict(self.entry, **changes)))

    def test_last_page_uses_category_ranks_and_zero_based_json_pointers(self):
        data = self.parse()
        self.assertEqual(len(data), 18)
        self.assertEqual((data[-1]["rank"], data[-1]["locator"], data[-1]["time"]),
                         (618, "athletes/17", "1:18:58"))

    def test_skip_incomplete_or_non_official_rows_keep_indices(self):
        self.rows[0]["teamName"] = ""
        self.rows[1]["grossTime"] = None
        self.rows[2]["status"] = "PM"
        self.rows[3]["name"] = "OP"
        data = self.parse()
        self.assertEqual(len(data), 14)
        self.assertEqual(data[0]["locator"], "athletes/4")

    def test_fail_wrong_partition(self):
        for fields in ({"event": "marathon"}, {"date": "2025-10-26"}, {"pages": [1]},
                       {"url": _URL.replace("categories/3", "categories/2")},
                       {"url": _URL.replace("location=2", "location=1")},
                       {"url": _URL.replace("page=6", "page=9")},
                       {"url": _URL + "&page=6"}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                self.parse(**fields)

    def test_fail_incomplete_duplicate_wrong_page(self):
        with self.assertRaises(ValueError):
            self.parse(url=_URL.replace("page=6", "page=0"))
        self.rows[-1]["categoryRank"] = 617
        with self.assertRaises(ValueError):
            self.parse()
        self.rows.pop()
        with self.assertRaises(ValueError):
            self.parse()

    def test_fail_wrong_location_and_count(self):
        for field in ("count", "locationId"):
            self.doc[field] += 1
            with self.assertRaises(ValueError):
                self.parse()
            self.doc[field] -= 1


class LapSystem(unittest.TestCase):
    def test_two_merged_rows_in_pdf_text(self):
        data = list(road._hakodate(_LAP, "half-marathon", 1))
        self.assertEqual([(x["rank"], x["time"]) for x in data], [(1, "1:01:33"), (2, "1:01:45")])
        self.assertEqual(data[1]["locator"], "page/1/rank/2/bib/102")
        self.assertEqual(list(road._hakodate(_LAP, "marathon", 1)), [])
