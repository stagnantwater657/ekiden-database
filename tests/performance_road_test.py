"""Synthetic PDF text fixtures. No external files or network needed."""
import unittest

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from performance_road import parse


_HALF = "half-marathon"
_FULL = "marathon"
_GUN_NET = """ハーフ 大学生男子の部
順位 ナンバー 氏名 所属 5km 10km
Split 10km Lap 15km Split 15km Lap 20km Split
20km Lap 記録 Lap ネットタイム(参考記録)
1 27 架空 一郎 例示大学 0:15:00 0:30:05 0:15:05 0:45:05 0:15:00 1:00:05 0:15:00 1:03:15 0:03:10 1:03:09"""
_SCHOOL = """男子 ハーフマラソン
順位 Bib 氏 名 所属団体名 5km 10km 15km 20km 記 録

２　１７　架空 一郎 (３) 例示大学 14:11 28:21 42:35 56:57 59:59"""


def results(layout, text, event=_HALF):
    return list(parse({7: text}, layout=layout, event=event, pages=[7]))


class RoadResultsTest(unittest.TestCase):
    def test_unofficial_time_is_not_a_finish(self):
        for note in ("非公認", "参考記録", "OPN"):
            self.assertFalse(results("school-splits", _SCHOOL.replace("例示大学", "例示大学 " + note)))

    def test_school_split_and_locator(self):
        row, = results("school-splits", _SCHOOL)
        self.assertEqual((row["name"], row["team"], row["rank"], row["bib"]),
                         ("架空 一郎", "例示大学", 2, "17"))
        self.assertEqual((row["time"], row["locator"]), ("0:59:59", "page/7/line/4"))

    def test_university_gun_not_net_or_lap(self):
        for split in ("0:30:05", "0:30:5"):
            row, = results("university-gun-net", _GUN_NET.replace("0:30:05", split))
            self.assertEqual((row["time"], row["rank_scope"]), ("1:03:15", "group"))

    def test_compact_university_name_and_explicit_affiliation(self):
        for school in ("例示大学", "例示大學", "例示大学院", "例示大学二部",
                       "例示大学駅伝部", "例示大学陸上部", "例示大学陸上競技部"):
            with self.subTest(school=school):
                text = _GUN_NET.replace("架空 一郎 例示大学", "架空一郎 " + school)
                row, = results("university-gun-net", text)
                self.assertEqual((row["name"], row["team"], row["time"], row["locator"]),
                                 ("架空一郎", school, "1:03:15", "page/7/line/5"))

    def test_compact_university_row_requires_school_evidence(self):
        for cells in ("新井 雄大", "架空 一郎", "架空一郎 例示大学附属高校", "架空一郎 駅伝部"):
            with self.subTest(cells=cells):
                text = _GUN_NET.replace("架空 一郎 例示大学", cells)
                self.assertEqual(results("university-gun-net", text), [])

    def test_official_finish_independent_of_splits_laps_and_net(self):
        for before, after in (("0:30:05", "6:00:05"), ("0:30:05", "0:31:05"),
                              ("0:30:05", "--"), ("1:03:09", "1:03:18"), ("0:03:10", "-")):
            with self.subTest(before=before, after=after):
                row, = results("university-gun-net", _GUN_NET.replace(before, after))
                self.assertEqual(row, results("university-gun-net", _GUN_NET)[0])
                self.assertEqual(set(row), {"locator", "name", "team", "time", "rank", "heat",
                                            "rank_scope", "round", "bib"})
        row, = results("school-splits", _SCHOOL.replace("28:21", "--"))
        self.assertEqual(row["time"], "0:59:59")

    def test_unlocatable_or_invalid_finish(self):
        for before, after in (("0:03:10", ""),
                              ("1:03:15", "DNF"), ("1:03:15", "1:03:61"),
                              ("記録 Lap", "参考 Lap")):
            with self.subTest(before=before, after=after):
                self.assertEqual(results("university-gun-net", _GUN_NET.replace(before, after)), [])

    def test_male_distance_and_status_guards(self):
        self.assertFalse(results("school-splits", _SCHOOL, _FULL))
        self.assertFalse(results("school-splits", _SCHOOL.replace("男子", "女子")))
        self.assertFalse(results("age-laps", _SCHOOL))
        for status in ("DNS", "DNF", "DSQ", "失格", "棄権"):
            self.assertFalse(results("school-splits", _SCHOOL.replace("架空", status)))

    def test_pages_must_match(self):
        with self.assertRaises(ValueError):
            list(parse({7: _SCHOOL}, layout="school-splits", event=_HALF, pages=[1]))

    def test_age_laps(self):
        text = """ハーフマラソン 男子総合
氏名 フリガナ 年齢 陸協・所属団体名 5km 10km 15km 20km 記録
3 19 架空 二郎 カクウ ジロウ 21 学連・例示大 0:15:00 0:30:00 (0:15:00) 0:45:00 (0:15:00) 1:00:00 (0:15:00) 1:03:10 (0:03:10)"""
        row, = results("age-laps", text)
        self.assertEqual((row["team"], row["time"]), ("例示大", "1:03:10"))
        self.assertFalse(results("age-laps", text.replace("1:03:10 ", "")))

    def test_division_time(self):
        text = """ハーフ男子 学生
部門名 順位 タイム ナンバー 氏名 所属
ハーフ男子大学生 6 1:08:25 大会新 31 架空 一郎 例示大学"""
        row, = results("division-time", text)
        self.assertEqual((row["rank"], row["bib"], row["time"]), (6, "31", "1:08:25"))

    def test_kana_table_without_rank_and_unrelated_distance(self):
        text = """ハーフ 男子29歳以下
ナンバー 氏名 カナ 県名 所属 記録
123 架空 一郎 カクウ イチロウ 東京都 例示大学 01:07:37"""
        row, = results("kana-affiliation", text)
        self.assertEqual((row["rank"], row["bib"], row["time"]), (None, "123", "1:07:37"))
        wrong = text.replace("ハーフ 男子", "例示ハーフマラソン\n10km 男子")
        self.assertFalse(results("kana-affiliation", wrong))

    def test_bilingual_pair(self):
        text = """* MEN HalfMarathon *
RANK Bib NAME(氏名) NATION(国名)/TEAM 5km 10km 15km 20km RECORD REMARKS
4 57 I. SAMPLE JPN 15:00 30:00 45:00 1:00:00 1:04:00
架空 一郎 例県・例示大学 (15:00) (15:00) (15:00) (4:00)"""
        row, = results("bilingual-gun", text)
        self.assertEqual((row["team"], row["time"]), ("例示大学", "1:04:00"))
        self.assertFalse(results("bilingual-gun", text.replace("MEN", "WOMEN")))
        self.assertFalse(results("bilingual-gun", text.replace("1:04:00", "")))
        row, = results("bilingual-gun", text.replace("1:04:00", "1:04:00 MGC").replace("30:00", "--"))
        self.assertEqual(row["time"], "1:04:00")

    def test_vertical_half(self):
        text = """ハーフマラソン 順位/Rank 5km 10km 15km 20km 記録/Record 男子
4 架空 一郎 0:15:00
0:15:00
0:30:00
0:15:00
32 0:45:00 JPN
0:15:00
1:00:00 1:03:31
SAMPLE Ichiro 例示大"""
        row, = results("vertical-half", text)
        self.assertEqual((row["bib"], row["time"]), ("32", "1:03:31"))

    def test_vertical_marathon_and_missing_last_lap(self):
        text = """MEN 登録 Marathon (MARATHON)
Place Bib. Name/氏名 Member/所属 5km 10km 15km 20km Half 25km 30km 35km 40km Result
4 31 架空 一郎
SAMPLE Ichiro
JPN
例県・例示大
15:00 30:00
(15:00)
45:00
(15:00)
1:00:00
(15:00)
1:03:00 1:15:00
(15:00)
1:30:00
(15:00)
1:45:00
(15:00)
2:00:00
(15:00)
2:07:00
( 7:00)"""
        row, = results("vertical-laps", text, _FULL)
        self.assertEqual(row["time"], "2:07:00")
        self.assertFalse(results("vertical-laps", text.rsplit("\n", 1)[0], _FULL))

    def test_five_line_marathon(self):
        text = """男子 マラソン 5km 10km 15km 20km 25km 30km 35km 40km 記録 備考
1 架空 一郎(03) 0:15:00 0:30:00 0:45:00 1:00:00 1:15:00 1:30:00 1:45:00 2:00:00
例示大学 (15:00) (15:00) (15:00) (15:00) (15:00) (15:00) (15:00) (06:30)
32 1:03:10
SAMPLE Ichiro
例県 2:06:30"""
        row, = results("five-line-marathon", text, _FULL)
        self.assertEqual((row["name"], row["time"]), ("架空 一郎", "2:06:30"))
        self.assertFalse(results("five-line-marathon", text.replace("2:06:30", "DNS"), _FULL))

    def test_age_marathon_extraction_order(self):
        text = """マラソン男子 年齢 所属団体名 5km 10km 15km 20km 25km 30km 35km 40km 記録
3 架空 一郎
カクウ イチロウ 例示大学
21 例県 0:15:00 0:30:00 0:45:00 1:00:00 1:45:00 1:15:00 1:30:00 2:00:00 2:06:35"""
        row, = results("age-marathon", text, _FULL)
        self.assertEqual((row["rank"], row["time"]), (3, "2:06:35"))

    def test_marathon_gun_before_splits(self):
        text = """記録 5km 10km 15km 20km 中間 25km 30km 35km 40km FINISH(ネットタイム)
2 51 架空 一郎 カクウ イチロウ 例示大学 例県 2:07:00 0:15:00 0:30:00 0:45:00 1:00:00 1:03:00 1:15:00 1:30:00 1:45:00 2:00:00 2:06:57
マラソンの部 男子"""
        row, = results("gun-before-splits", text, _FULL)
        self.assertEqual(row["time"], "2:07:00")
        row, = results("gun-before-splits", text.replace("2:07:00", "2:06:56"), _FULL)
        self.assertEqual(row["time"], "2:06:56")


if __name__ == "__main__":
    unittest.main()
