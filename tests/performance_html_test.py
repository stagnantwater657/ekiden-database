"""Synthetic HTML fixtures. No archived documents or network access required."""
import unittest

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from performance_html import parse


def _row(*cells, tag="td"):
    return "<tr>" + "".join(f"<{tag}>{value}</{tag}>" for value in cells) + "</tr>"


def _jaic(*rows, title="男子 ５０００ｍ タイムレース２組"):
    header = _row("順位", "ORD.", "Bib", "氏名", "所属", "記録", "コメント", tag="th")
    return (f"<title>{title}</title><h1>{title}</h1>"
            f"<table>{header}{''.join(rows)}</table>")


def _ranking(*groups):
    header = _row("順位", "Ord.", "氏名", "所属", "記録", "備考", tag="th")
    return ('<table class="r_res_table">' + _row("男子 対校 10000m") +
            _row("タイムレース決勝1~2組 (総合結果)") +
            "".join(_row(f"{i}組 [18:15]") + header + row
                    for i, row in enumerate(groups, 1)) + "</table>")


def _runnet(category, gross):
    header = _row("種目別順位", "Natl.", "Bib.", "氏名", "チーム", "周回数",
                  "ネットタイム", "グロスタイム", tag="th")
    return (f'<h2>{category}</h2><table aria-label="記録一覧">' + header +
            _row("1", "", "21", "試験 一号", "試験大", "0", "1:00:02", gross) + "</table>")


class PerformanceHTMLTests(unittest.TestCase):
    def test_jaic_source_positions_and_exclusions(self):
        rows = [_row("1", "1", "7", "試験 二号", "試験大", "15:31.55", status)
                for status in ("OPN", "DNS", "DQ", "DNF", "参考", "失格", "非公認")]
        rows += [_row("1", "1", "7", "試<img> 二号", "試験大", "15:31.55", ""),
                 _row("1", "1", "7", "試験 二号", "試験大", "15:31.55<br>14:00.00", ""),
                 _row("1", "1", "7", "試験 一郎(2)<br>ヨミ", "試験大<br>東京",
                      "15:31.55<br>[15:31.548]", "PB")]
        data = ('<meta charset="Shift_JIS">' + _jaic(*rows)).encode("cp932")
        results = parse(data, layout="jaic", event="5000m", pages=[])
        self.assertEqual(results, [dict(locator="table/1/row/11", name="試験 一郎",
                                        team="試験大", time="15:31.55", bib="7", rank=1,
                                        heat=2, rank_scope="group", round="timed-final")])

    def test_jaic_wrong_event_gender_split_and_missing_rank(self):
        row = _row("2", "1", "7", "試験 二号", "試験大", "15:31.55", "")
        for text in (_jaic(row).replace("男子", "女子"), _jaic(row).replace("５０００", "１００００"),
                     _jaic(row).replace("記録", "途中計時"), _jaic(row.replace(">2<", "><"))):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse(text.encode(), layout="jaic", event="5000m", pages=[])

    def test_jaic_region_first_and_road_time(self):
        row = _row("2", "1", "7", "試験 二号", "東京<br>試験大", "59:45", "")
        data = _jaic(row, title="男子 ハーフマラソン 決勝").encode()
        result, = parse(data, layout="jaic-region-first", event="half-marathon", pages=[])
        self.assertEqual((result["team"], result["time"]), ("試験大", "0:59:45"))

    def test_ranking_group_or_overall(self):
        row1 = _row("1", "1", "試験 一号(-):8-1", "試験大", "32:00.00", "")
        for rank, scope in (("1", "group"), ("2", "overall")):
            row2 = _row(rank, "2", "試験 二号(3):8-2", "試験大", "32:00.01", "")
            data = ('<meta charset="euc-jp">' + _ranking(row1, row2)).encode("euc_jp")
            a, b = parse(data, layout="athleteranking", event="10000m", pages=[])
            self.assertEqual((a["rank_scope"], b["rank_scope"]), (scope, scope))
            self.assertEqual((b["bib"], b["heat"], b["rank"]), ("8-2", 2, int(rank)))

    def test_euc_vendor_glyph_and_undecodable_name(self):
        good = _row("1", "1", "X 一号(1):123", "試験大", "32:00.00", "")
        bad = _row("2", "2", "Y 二号(2):124", "試験大", "32:10.00", "")
        data = ('<meta charset="euc-jp">' + _ranking(good, bad)).encode("euc_jp")
        data = data.replace(b"X ", b"\xfc\xe2 ").replace(b"Y ", b"\xff ")
        result, = parse(data, layout="athleteranking", event="10000m", pages=[])
        self.assertEqual(result["name"], "髙 一号")

    def test_jaic_overall_with_heat_and_place(self):
        row = _row("2", "1", "7", "試験 二号", "試験大", "14:01.23", "", "5組", "1")
        data = _jaic(row, title="男子 5000m タイムレース総合結果").replace(
            "コメント</th>", "コメント</th><th>組</th><th>着</th>")
        result, = parse(data.encode(), layout="jaic", event="5000m", pages=[])
        self.assertEqual((result["rank"], result["rank_scope"], result["heat"]), (2, "overall", 5))

    def test_runnet_explicit_gross_only(self):
        data = (_runnet("ハーフ男子混合", "1:00:01") + _runnet("ハーフ女子", "1:05:10") + _runnet("フルマラソン男子", "2:10:00") +
                _runnet("ハーフ男子", "") + _runnet("ハーフ男子", "1:00:08")).encode()
        result, = parse(data, layout="runnet", event="half-marathon", pages=[])
        self.assertEqual((result["locator"], result["time"]), ("table/5/row/2", "1:00:08"))

    def test_unknown_and_corrupt_formats(self):
        for data, layout, pages in ((b"<table></table>", "guess", []),
                                    (b"<table></table>", "jaic", [1]),
                                    (b"\xff\xfe<table></table>", "jaic", [])):
            with self.subTest(layout=layout), self.assertRaises(ValueError):
                parse(data, layout=layout, event="5000m", pages=[])

