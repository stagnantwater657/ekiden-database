"""Regression fixtures for the frozen 2023 road result layouts."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from rescan_road23 import parsed_rows
class Road23Tests(unittest.TestCase):
    def test_setagaya_reads_gross_not_net(self):
        text=("第18回世田谷246ハーフマラソン 種目別順位【陸連登録男子】\n"
              "順位 ナンバー 氏名 所属 グロスタイム ネットタイム\n"
              "1 288 例示 一郎 青山学院大学 1時間02分35秒 1時間02分34秒\n")
        rows=list(parsed_rows(text,"setagaya",1,False))
        self.assertEqual([(r["rank"],r["time"],r["locator"])for r in rows],[(1,"1:02:35","page/1/line/3")])
        self.assertEqual(list(parsed_rows(text.replace("登録男子","登録女子"),"setagaya",1,False)),[])
    def test_student_wrapping_preserves_source_row_and_finish(self):
        text=("48 283 例示 二郎 国士舘大学\n1 時間3分 59秒\n"
              "49 178 例示 三郎 芝浦工業大学1 時間4分0秒\n50 2 例示 四郎 筑波大学 DNS")
        rows=list(parsed_rows(text,"student",2,True))
        self.assertEqual([(r["team"],r["time"],r["locator"])for r in rows],
                         [("国士舘大学","1:03:59","page/2/line/1"),
                          ("芝浦工業大学","1:04:00","page/2/line/3")])
        self.assertEqual(list(parsed_rows(text,"student",2,False)),[])
    def test_ageo_requires_repeated_finish_and_gross_match(self):
        sample=("ハーフ 大学生男子の部\n所属 グロスタイム FINISH\n"
                "1 414 例示 五郎 山梨学院大学 "
                "01:01:07 01:01:03 00:14:23 00:28:45 00:14:22 00:43:17 "
                "00:14:32 00:57:54 00:14:37 01:01:07 00:03:13")
        rows=list(parsed_rows(sample,"ageo",1,False))
        self.assertEqual([r["time"] for r in rows],["1:01:07"])
        self.assertEqual(list(parsed_rows(sample.replace("01:01:07 00:03:13","01:01:03 00:03:13"),"ageo",1,False)),[])
    def test_tamana_glued_rank_time(self):
        text=("第74回金栗杯玉名ハーフマラソン大会\n順位 No 氏名 都道府県 所属団体 記録\n"
              "110 例示 六郎 1:03:4311 神奈川県 東海大学")
        self.assertEqual([(r["rank"],r["time"]) for r in parsed_rows(text,"tamana",1,False)],[(11,"1:03:43")])
if __name__=="__main__":
    unittest.main()

