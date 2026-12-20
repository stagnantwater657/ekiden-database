"""Synthetic men's track layouts. No local archive or network needed."""
import hashlib
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import rescan_track as track  # noqa: E402


HEAD = "Place ORD BIB Name Team Result Remark"
MARK = "1 3 121 山田 太郎(1) 例大 14:13.43"


class TrackTests(unittest.TestCase):
    def test_jaaf_physical_columns_with_one_dns(self):
        left = "Heat1\n" + HEAD + "\n1 1 111 例 甲(04) 例大 DNS"
        right = "Heat2\n" + HEAD + "\n1 2 222 例 乙(05) 例大 14:12.34"
        row, = track._jaaf_heats([left, right], 10, "5000m")
        self.assertEqual((row["heat"], row["bib"], row["rank_scope"]), (2, "222", "group"))
        with self.assertRaises(ValueError):
            list(track._jaaf_heats([left, left], 10, "5000m"))

    def test_snapshot_and_event_guards(self):
        data = b"%PDF-dummy"
        for digest, event in (("0" * 64, "5000m"), (hashlib.sha256(data).hexdigest(), "3000m")):
            with self.assertRaises(ValueError):
                list(track.parse(data, dict(event=event, sha256=digest)))

    def test_nssu_columns_and_status(self):
        columns = [f"Heat {n}\n{HEAD}\n{MARK}\n{MARK} PM\n{MARK} DQ\n{MARK} 参考"
                   for n in (7, 8)]
        full = "男子5000m\n" + "\n".join(columns)
        rows = list(track._nssu(full, columns, 5, "5000m", False, ""))
        self.assertEqual([r["heat"] for r in rows], [7, 8])
        self.assertEqual([r["name"] for r in rows], ["山田 太郎"] * 2)
        self.assertNotEqual(rows[0]["locator"], rows[1]["locator"])
        self.assertFalse(list(track._nssu(full, columns[::-1], 5, "5000m", False, "")))
        self.assertFalse(list(track._nssu(full, columns, 5, "10000m", False, "")))

    def test_nssu_single_final_and_unheaded_rejection(self):
        text = f"NCG男子5000m\nFinal\n{HEAD}\n{MARK}"
        row, = track._nssu(text, [text], 1, "5000m", True, "")
        self.assertEqual((row["variant"], row["heat"], row["rank_scope"]), ("NCG", None, "overall"))
        full = f"2024年11月10日 大会コード:24635406\nHeat 1\n{HEAD}\n{MARK}\nHeat 2"
        self.assertFalse(list(track._nssu(full, full.split("\nHeat 2"), 1, "5000m", False, "")))

    def test_bracket_continuation_stops_at_next_event(self):
        state = [False, None]
        lines = ["男子 5000m 決勝", "【2組】", "2 [12] 例 次郎", "(例大・東京) 14:07.20"]
        row, = track._bracket(lines, 1, "5000m", state, False)
        self.assertEqual((row["team"], row["rank"], row["heat"]), ("例大", 2, 2))
        self.assertFalse(list(track._bracket(["女子 5000m 決勝", *lines[2:]], 2, "5000m", state, False)))

    def test_lane_headings_painted_after_the_tables(self):
        lines = [f"(男子5000m {h}組)" for h in (5, 1, 2, 3, 4)]
        for n in range(5):
            lines += ["順位 レーン", f"""1 7 例 次郎 例大学 2 東京 14'02"2{n}"""]
        rows = list(track._kok(lines, 34, "5000m", "2026-06-21", True))
        self.assertEqual([(r["time"], r["heat"]) for r in rows],
                         [(f"14:02.2{n}", n+1) for n in range(5)])
        self.assertFalse(list(track._kok(lines[1:], 34, "5000m", "2026-06-21", True)))

    def test_mens_final_stops_at_next_heading(self):
        line = "3 5 101 EXAMPLE Test 例大 ・JPN 30:15.65"
        lines = ["MEN 10000m FINAL", line, "MEN 1500m FINAL", line]
        row, = track._regional(lines, 3, "10000m")
        self.assertEqual((row["name"], row["team"], row["heat"]), ("EXAMPLE Test", "例大", None))

    def test_adjacent_dns_and_letter_heat(self):
        line = "1 7 54 例 次郎(05) 例大 14:02.23 21 234 別 太郎(06) 他大 DNS"
        row, = track._national(["Men 5000m", "B-Final", line], 5, "5000m", "jaaf")
        self.assertEqual(row["rank_scope"], "group")
        self.assertIn("/group/B/", row["locator"])
        self.assertEqual(row["name"], "例 次郎")

    def test_ignore_overall_best_eight_summary(self):
        pair = ["1 7 53 例 次郎", "レイ ジロウ 例大 14:06.88"]
        lines = ["男子 5000m", "3組", *pair, "ベスト8", *pair]
        row, = track._other(lines, 8, "5000m", "setagaya", [False, None])
        self.assertEqual(row["locator"], "page/8/line/3")
        self.assertEqual(row["heat"], 3)

    def test_katakana_given_name_is_not_an_annotation(self):
        line = "5 1 例 ハルト ( 例大 東京 ) 13:57.10 1 ) 14:01.27"
        row, = track._national(["第1戦 北見大会", line, "男子 5000mB リザルト"], 7, "5000m", "hokuren")
        self.assertEqual(row["name"], "例 ハルト")
        self.assertIn("/group/B", row["locator"])


if __name__ == "__main__":
    unittest.main()
