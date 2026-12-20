"""Small, offline score sheets for the archive web readers."""
import hashlib
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import rescan_html as reader


def tr(*values, header=False, attr=""):
    cell = "th" if header else "td"
    return f"<tr{attr}>" + "".join(f"<{cell}>{x}</{cell}>" for x in values) + "</tr>"


def sheet(body, host="www.kgrr.org", layout="rescan-html-jaic", event="5000m", **options):
    data = body if isinstance(body, bytes) else body.encode("utf8")
    entry = dict(url=f"https://{host}/result", event=event, layout=layout, pages=[],
                 date="2024-06-01", meet_name="試合", sha256=hashlib.sha256(data).hexdigest())
    entry.update(options)
    return reader.parse(data, entry)


def jaic(title, body, extra=()):
    return (f"<title>{title}</title><h1>{title}</h1><table>" +
            tr("順位", "No.", "氏名", "所属", "記録", "コメント", *extra, header=True) +
            body + "</table>")


def ranking(group_rows):
    heading = (tr("男子 10000m", header=True) + tr("タイムレース決勝1~2組 (総合結果)", header=True)
               + tr("タイムレース決勝 (総合結果) [06/01 09:00]", header=True))
    tables = []
    for i, tuples in enumerate(group_rows, 1):
        rows = tr(f"{i}組") + tr("順位", "Ord.", "氏名", "所属", "記録", "備考", header=True)
        for rank, name, mark in tuples:
            rows += tr(rank, "8", name, "学連・甲大学", mark, "", attr=f' id="id_result_{rank}"')
        tables.append('<table class="r_res_table">' + (heading if i == 1 else "") + rows + "</table>")
    return "".join(tables).encode("euc_jp")


def rank_results(body):
    return sheet(body, "games.athleteranking.com", "rescan-html-ranking", "10000m")


class HtmlResultTest(unittest.TestCase):
    def test_jaic_divisions_and_branches_do_not_invent_heats(self):
        result = tr(1, 10, "山田", "甲大学", "13:59.09", "")
        for group in ("1部", "２部", "第3部", " 第１部", "大阪支部", "兵庫支部"):
            with self.subTest(group=group):
                row, = sheet(jaic(f"男子{group} 5000m 決勝", result))
                self.assertEqual((row["rank_scope"], row["heat"], row["rank"]), ("group", None, 1))
        row, = sheet(jaic("男子 5000m 決勝", result))
        self.assertEqual((row["rank_scope"], row["heat"]), ("overall", None))
        row, = sheet(jaic("男子2部 5000m 予選3組", result))
        self.assertEqual((row["rank_scope"], row["heat"], row["round"]), ("group", 3, "heat"))

    def test_jaic_road_final_is_limited_to_division(self):
        result = tr(2, 11, "田中", "甲大学", "1:03:45", "")
        row, = sheet(jaic("男子2部 ハーフマラソン 決勝", result), event="half-marathon")
        self.assertEqual((row["rank_scope"], row["heat"], row["rank"]), ("group", None, 2))

    def test_jaic_heat_uses_group_position_not_combined_order(self):
        body = jaic("男子 5000m タイムレース総合結果", tr(88, 22, "前田(1)", "甲大学", "16:06.70",
                                                       "PB", "1組", "7着"), ("組", "着"))
        row, = sheet(body)
        self.assertEqual((row["heat"], row["rank"], row["rank_scope"]), (1, 7, "group"))
        self.assertEqual(row["name"], "前田")
        self.assertEqual(row["locator"], "table/1/row/2")

    def test_missing_name_glyph_pacer_and_splits_cannot_become_results(self):
        body = jaic("男子 5000m 決勝",
                    tr(1, 2, '<img src="glyph.gif">田', "甲大学", "13:00.01", "") +
                    tr(2, 3, "乙", "乙大学", "13:00.02", "PM") +
                    tr(3, 4, "丙", "丙大学<br>学連", "13:00.03", ""))
        body += "<table>" + tr("順位", "氏名", "1000m", "2000m", "記録") + "</table>"
        row, = sheet(body)
        self.assertEqual((row["team"], row["time"], row["locator"]), ("丙大学", "13:00.03", "table/1/row/4"))

    def test_ranked_mixed_and_other_distances_fail(self):
        result = tr(1, 10, "山田", "甲大学", "13:59.09", "")
        for title in ("女子 5000m 決勝", "男女混合 5000m 決勝", "男子 10000m 決勝"):
            with self.subTest(title=title), self.assertRaises(ValueError):
                sheet(jaic(title, result))

    def test_changed_digest_or_publisher_fails(self):
        body = jaic("男子 5000m 決勝", tr(1, 10, "山田", "甲大学", "13:59.09", ""))
        with self.assertRaises(ValueError):
            sheet(body, sha256="a"*64)
        with self.assertRaises(ValueError):
            sheet(body, host="www.kgrr.org.example.org")

    def test_ranked_multi_table_combined_positions(self):
        rows = rank_results(ranking([[(2, "一太(3):21", "30:50.30")], [(1, "二太(4):20", "30:40.50")]]))
        self.assertEqual([(x["heat"], x["rank_scope"], x["name"]) for x in rows],
                         [(1, "overall", "一太"), (2, "overall", "二太")])
        self.assertEqual(rows[1]["locator"], "table/2/row/3")

    def test_ranked_starts_per_group_and_vendor_characters(self):
        body = ranking([[(1, "X戸(3):21", "30:50.30")], [(1, "岩Y(4):20", "30:40.50")]])
        rows = rank_results(body.replace(b"X", b"\xfa\xf3").replace(b"Y", b"\xf9\xf5"))
        self.assertEqual([r["rank_scope"] for r in rows], ["group", "group"])
        self.assertEqual([r["name"] for r in rows], ["瀨戸", "岩﨑"])

    def test_incomplete_ranking_closed(self):
        with self.assertRaises(ValueError):
            rank_results(ranking([[(1, "甲", "30:50.30")]]))

    def test_runnet_only_male_gross_finish(self):
        row = tr("1", "", "500", "山田", "甲大学", "", "1:09:01", "1:09:03", "", "", "", "")
        table = "<table>" + tr("種目別順位", "Natl.", "Bib.", "氏名", "チーム", "周回数",
                               "ネットタイム", "グロスタイム", "", "", "", "", header=True) + row + "</table>"
        data = "<h2>ハーフ男子</h2>" + table + "<h2>ハーフ女子</h2>" + table
        result, = sheet(data, "result.one.runnet.jp", "rescan-html-runnet", "half-marathon")
        self.assertEqual(result["time"], "1:09:03")
        with self.assertRaises(ValueError):
            sheet(data.replace("グロスタイム", "参考"), "result.one.runnet.jp",
                  "rescan-html-runnet", "half-marathon")

    def test_verified_juntendo_ranked_and_unranked_half_finishes(self):
        finish = tr("1着", "山﨑颯", "3", "66:45", "")
        second = tr("2着", "石岡大侑", "3", "66:45", "")
        withdrawn = tr("DNF", "児島雄一郎", "2", "", "")
        options = ("juntendo-longdistance.com", "team-rescan-html-juntendo-verified", "half-marathon")
        for day, title, ranks in (
            ("2025-02-16", "2025リバーサイドさかえドラムマラソン", [None, None]),
        ):
            with self.subTest(day=day):
                page = f"<title>{title}｜順天堂大学駅伝ホームページ</title><table>"
                page += tr("", "", "", "", "12:00s") + tr("着順", "名前", "学年", "タイム", "備考")
                page += finish + second + withdrawn + "</table>"
                parsed = sheet(page, *options, date=day)
                self.assertEqual([r["time"] for r in parsed], ["1:06:45", "1:06:45"])
                self.assertEqual([r["rank"] for r in parsed], ranks)
                with self.assertRaisesRegex(ValueError, "Wrong Juntendo race title"):
                    sheet(page.replace(title, "未確認の競技会"), *options, date=day)
                with self.assertRaises(ValueError):
                    sheet(page.replace("タイム", "ネットタイム"), *options, date=day)

    def test_park_replays_exact_certified_bibs(self):
        url = "https://timesync.jp/beeassist/250215/race.php/cate1/5/"
        top = "<html><head><meta charset='utf-8'></head><body><p>ハーフマラソン 男子</p><table class='race_table'>"
        top += tr("順位", "氏名", "距離", "記録", "前との差", header=True)
        bibs = [2003, 2001, 2009, 2010, 2011, 2004, 2006, 2007]
        marks = "".join(tr(i, f"No.{bib} 選手", "21.0975km", "1:06:45", "") for i, bib in enumerate(bibs, 1))
        extra = tr(9, "No.3000 対象外", "21.0975km", "1:07:00", "")
        args = ("timesync.jp", "rescan-html-park-confirmed", "half-marathon")
        rows = sheet(top + marks + extra + "</table></body></html>", *args, date="2025-02-15", url=url)
        self.assertEqual([int(r["bib"]) for r in rows], bibs)
        self.assertTrue(all(r["time"] == "1:06:45" and r["team"] == "未記載" for r in rows))
        with self.assertRaisesRegex(ValueError, "Invalid certified Park finish"):
            sheet(top + marks.replace("21.0975km", "20km", 1) + "</table></body></html>",
                  *args, date="2025-02-15", url=url)

    def test_reviewed_glyph_is_bound_to_digest_and_physical_row(self):
        html_row = tr("38", "20", "470", '<img src="9512.gif">田 海渡 (4)',
                      "ヨシダ カイト", "筑波大学 連", "14:27.19", "")
        row = reader.html.fromstring(html_row)
        entry = dict(sha256="3c8fb16786705cfaf9389e1ceeb7244c850a60b3a11f1a3a8d8615e76c586687",
                     url="https://www.kgrr.org/event/event/2024/the103rd/rel063.html",
                     event="5000m", date="2024-05-12")
        cells = reader._cells(row)
        images = row.xpath(".//img")
        self.assertTrue(reader.reviewed_tsukuba_glyph(entry, 2, 39, cells, 3, images))
        self.assertFalse(reader.reviewed_tsukuba_glyph(entry, 2, 40, cells, 3, images))
        self.assertFalse(reader.reviewed_tsukuba_glyph(dict(entry, sha256="x"*64), 2, 39, cells, 3, images))
        images[0].set("src", "other.gif")
        self.assertFalse(reader.reviewed_tsukuba_glyph(entry, 2, 39, cells, 3, images))

    def test_school_report_selects_the_right_distance(self):
        table = "<table>" + tr("順位", "選手名", "大学名", "学年", "記録", header=True)
        first = "<h3>【10km】</h3>" + table + tr("1着", "乙", "創価大学", "2年", "31分50秒") + "</table>"
        second = ("<h3>【ハーフマラソン】</h3>" + table +
                  tr("1着", "甲", "他大学", "2年", "1時間02分22秒") +
                  tr("2着", "丙", "創価大学", "3年", "1時間02分23秒") + "</table>")
        row, = sheet(first + second, "soka-ekiden.com", "team-rescan-html-half", "half-marathon")
        self.assertEqual((row["name"], row["time"], row["locator"]), ("丙", "1:02:23", "table/2/row/3"))


if __name__ == "__main__":
    unittest.main()
