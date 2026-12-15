"""Synthetic tests. No external files, PDF library, or live data required."""
import unittest

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from performance_track import parse


def extract(text, layout="track-columns", event="5000m"):
    return list(parse({1: text}, layout=layout, event=event, pages=[1]))


class TrackPdfTests(unittest.TestCase):
    HEADER = "Place ORD BIB Name Team Result Remark"
    COLS = f"男子５０００ｍ\nHeat1 Heat2\n{HEADER} {HEADER}\n"

    def test_pacer_is_not_a_finish_and_does_not_drop_the_next_column(self):
        for label in ["PM", "ＰＭ", "ペースメーカー", "Pacer"]:
            rows = extract(self.COLS +
                           f"1 2 31 甲 乙({label}) 例大 14:00.31 2 4 17 丙 丁 乙大学 14:22.50")
            self.assertEqual([x["time"] for x in rows], ["14:22.50"])
            rows = extract(self.COLS +
                           f"1 2 31 甲 乙 例大 14:00.31 {label} 2 4 17 丙 丁 乙大学 14:22.50")
            self.assertEqual([x["time"] for x in rows], ["14:22.50"])

    def test_parallel_heats(self):
        rows = extract("NCG" + self.COLS +
                       "1 2 31 甲 乙(2) 例大 14:00.31 2 4 17 丙 丁 乙大学 14:22.50")
        self.assertEqual([(x["heat"], x["rank"], x["name"], x["team"], x["time"]) for x in rows],
                         [(1, 1, "甲 乙", "例大", "14:00.31"), (2, 2, "丙 丁", "乙大学", "14:22.50")])
        self.assertEqual(len({x["locator"] for x in rows}), 2)
        self.assertTrue(all(x["variant"] == "NCG" for x in rows))

    def test_nonfinisher_and_uncertain_heat(self):
        rows = extract(self.COLS +
                       "1 9 甲 乙 甲大 DNF 3 2 4 丙 丁 乙大 14:31.47\n"
                       "2 5 8 乙 甲 例大 14:30.29 DQ\n"
                       "4 6 7 甲 乙 例大 14:61.23")
        self.assertEqual(len(rows), 1)
        self.assertIsNone(rows[0]["heat"])
        self.assertEqual(rows[0]["name"], "丙 丁")

    def test_unsupported_section_or_layout(self):
        page = self.COLS + "1 1 7 甲 乙 甲大 14:21.42"
        self.assertFalse(extract(page.replace("男子", "女子")))
        self.assertFalse(extract(page, event="10000m"))
        self.assertFalse(extract(page, layout="track-paired"))
        self.assertFalse(extract(page.replace(self.HEADER, "資格記録")))
        self.assertFalse(extract(self.COLS + "ラップ表 1000m\n1 1 2 甲 乙 例大 15:10.12"))
        with self.assertRaises(ValueError):
            extract(page, layout="unknown")
        with self.assertRaises(ValueError):
            list(parse({1: page}, layout="track-columns", event="5000m", pages=[1, 1]))

    def test_references_open_entries_and_column_boundaries(self):
        one = "1 2 31 甲 乙(2) 例大 14:00.31"
        two = "2 4 17 丙 丁 乙大学 14:22.50"
        for note in ("途中棄権", "非公認", "参考記録", "失格", "OPN", "dnf", "DQ"):
            with self.subTest(note=note):
                self.assertFalse(extract(self.COLS + one + " " + note))
                rows = extract(self.COLS + one + " " + note + " " + two)
                self.assertEqual([r["bib"] for r in rows], ["17"])
                rows = extract(self.COLS + one + " " + two + " " + note)
                self.assertEqual([r["bib"] for r in rows], ["31"])
        self.assertFalse(extract(self.COLS + "OP 2 31 甲 乙(2) 例大 14:00.31"))
        paired = "男子 5000m\nPlace Ord Bib\n1 3 12 甲 乙(4)\nコウ オツ 例大 ・東 京 14:35.00 OPN"
        self.assertFalse(extract(paired, "track-paired"))

    def test_open_markers_before_collapsed_cells(self):
        for prefix in ("OP 31", "OPN 1 2 31", "opn31", "OP 2 31", "参考記録 1 2 31"):
            row = prefix + " 甲 乙(2) 例大 14:00.31"
            with self.subTest(prefix=prefix):
                self.assertFalse(extract(f"男子5000m\nHeat1\n{self.HEADER}\n" + row))
                rows = extract(self.COLS + row + " 2 4 17 丙 丁 乙大学 14:22.50")
                self.assertEqual([r["bib"] for r in rows], ["17"])

    def test_mixed_seed_page_never_conflates_events(self):
        group = ("ビブス 氏名 資格記録 自己記録 順位 記 録\n"
                 "1 1 甲 乙 ( 例大 東京 ) 14:00.12 13:21.45 1 ) 14:15.19\n男子5000mA リザルト")
        for other in ("女子5000m", "男子10000m"):
            self.assertFalse(extract(group + "\n" + group.replace("男子5000m", other), "track-seed"))

    def test_seed_times_and_void(self):
        text = ("ビブス 氏名 資格記録 自己記録 順位 記 録\n"
                "1 1 甲 乙 ( 例大 東京 ) 14:00.12 13:21.45 1 ) 14.15.19\n"
                "2 2 甲 丙 ( 乙大 東京 ) 14:00.16 13:41.23 DNS\n男子5000mA リザルト")
        rows = extract(text, "track-seed")
        self.assertEqual([r["time"] for r in rows], ["14:15.19"])
        self.assertFalse(extract(text.replace("男子", "女子"), "track-seed"))

    def test_brackets_manual_tenths_and_continuation(self):
        texts = {1: "男子 5000m 決勝(2組)\n【1組】\n1 [ 3] ABC DEF\n甲 乙 2 (例大・東京)14:39.7",
                 2: "【\n2組】\n1 [ 1] 丙 丁 (例大・東京)14:11.5\n総合\n1 [ 3] 丙 丁 (例大・東京)14:11.5"}
        rows = list(parse(texts, layout="track-bracket", event="5000m", pages=[1, 2]))
        self.assertEqual([(r["heat"], r["name"], r["time"]) for r in rows],
                         [(1, "甲 乙", "14:39.7"), (2, "丙 丁", "14:11.5")])
        self.assertFalse(list(parse(texts, layout="track-bracket", event="5000m", pages=[2])))

    def test_paired_language_and_summary(self):
        header = "順位 ORD ナンバー 氏 名 所 属 記録 コメント"
        row = "1 3 12 甲 乙(4)\nコウ オツ 例大 ・東 京 14:35.00"
        lines = f"男子 5000m\n1組\n{header}\n{row}\nタイムレース総合\n{header}\n{row}"
        rows = extract(lines, "track-paired")
        self.assertEqual([(r["team"], r["bib"], r["heat"]) for r in rows], [("例大", "12", 1)])
        other = f"男子 5000m\n{header}\n{row}\n男子 10000m\n{header}\n{row}"
        self.assertEqual(len(extract(other, "track-paired")), 1)

    def test_mixed_by_event(self):
        text = ("性別 種目 組 レーン 順位 選手名 所属 記録\n"
                "男子 5000m 2 1 1 甲 乙 例大 14:00.10\n"
                "女子 5000m 2 1 1 丙 丁 例大 15:00.10\n男子 3000m 1 1 1 甲 丙 例大 14:02.30")
        rows = extract(text, "track-by-event")
        self.assertEqual([r["name"] for r in rows], ["甲 乙"])

    def test_quotes_and_event_boundaries(self):
        text = ("記録表 (男子・決勝)\n位 氏名 所属 記録\n5000m 2 1 甲 乙(4)\n"
                "東京 例大 14'03\"22 2 丙 丁東京 乙大 14'03\"99\n3000mW 1 1 戊 己 東京 例大 14'09\"11")
        rows = extract(text, "track-quotes")
        self.assertEqual([(r["heat"], r["rank"], r["time"]) for r in rows],
                         [(2, 1, "14:03.22"), (2, 2, "14:03.99")])

    def test_rankless_requires_event_proof(self):
        text = "1組\n甲 乙 例大 東 京 14:21.52"
        self.assertFalse(extract(text, "track-rankless"))
        rows = extract("競技結果 男子 ５０００ｍ 決勝\n" + text, "track-rankless")
        self.assertEqual(len(rows), 1)
        self.assertIsNone(rows[0]["rank"])


if __name__ == "__main__":
    unittest.main()
