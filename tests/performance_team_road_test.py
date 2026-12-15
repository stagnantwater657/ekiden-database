"""Synthetic athletics reports only. Catalogue pinning is tested separately."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from team_road import parse


TACHIKAWA = "立川シティハーフマラソン"
SHIBETSU = "第39回サフォークランド士別ハーフマラソン"


def _entry(layout, host, date="2026-03-08", meet=TACHIKAWA):
    return dict(layout=f"team-{layout}", kind="html", pages=[], event="half-marathon",
                date=date, meet_name=meet, meet_id="test", path="mock.html",
                url=f"https://{host}/mock.html", sha256="0" * 64)


def _tables(count):
    return "<table></table>" * count


def _row(*cells):
    return "<tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>"


class TeamRoadTests(unittest.TestCase):
    def test_chuo_gakuin_main_place_and_physical_row(self):
        for layout, table, date, meet, title in [
            (6, 9, "2026-02-01", "守谷ハーフマラソン", "2月1日(日) 守谷ハーフマラソン"),
            (17, 6, "2026-03-08", TACHIKAWA, "3月8日(日)" + TACHIKAWA),
            (21, 5, "2026-03-15", "新潟ハーフマラソン", "3月15日(日)新潟ハーフマラソン"),
            (173, 18, "2026-07-12", SHIBETSU, "7月12日(日) 士別ハーフマラソン2026<br>場所/北海道士別市"),
        ]:
            with self.subTest(layout=layout):
                entry = _entry(layout, "www.cgu.ac.jp", date, meet)
                year = "今年度の大会結果" if layout == 173 else "大会結果（2025年度）"
                header = _row("順位", "選手", "記録" if layout == 173 else "タイム")
                bad = "".join(_row("8位", "試験 一郎①", x) for x in (
                    "DNF", "欠場", "", "1:01'60\"", "1:00'30\"参考", "1:01'30\"<br>1:02'00\""))
                note = "※学生1位" if layout == 21 else "<span>/PB</span>"
                good = _row("7位", "試験 二郎　②<br>", "1:02'08\"" + note)
                report = (f"<title>{year} | 中央学院大学</title>" + _tables(table - 1)
                          + f"<dl><dt>2026年{title}</dt><dd><strong>ハーフマラソン</strong>"
                          + f"<table>{header}{bad}{good}</table></dd></dl>")
                self.assertEqual(parse(report.encode(), entry), [
                    dict(name="試験 二郎", team="中央学院大学", rank=7,
                         time="1:02:08", locator=f"table/{table}/row/8")])
                for wrong in ("順位", "中央学院大学", "2026年", "ハーフマラソン"):
                    with self.assertRaises(ValueError):
                        parse(report.replace(wrong, "他").encode(), entry)

    def test_kanagawa_annual_pages(self):
        def result(rank, time):
            return (f'<tr><td class="title">{rank}</td><td class="name">試験　太郎（2年）</td>'
                    f'<td class="record">{time}</td></tr>')

        for layout, table, date, meet, title, day in [
            (13, 8, "2026-02-22", "第45回読売犬山ハーフマラソン", "第45回読売犬山ハーフマラソン", "2月22日"),
            (18, 6, "2026-03-08", TACHIKAWA, TACHIKAWA + "2026", "3月8日"),
            (174, 3, "2026-07-12", SHIBETSU, SHIBETSU + "大会", "7月12日"),
        ]:
            with self.subTest(layout=layout):
                entry = _entry(layout, "ekiden.kanagawa-u.ac.jp", date, meet)
                rank = "8位" if layout == 174 else "8着"
                year, suffix = ("2026", "") if layout == 174 else ("2025", "(21.0975km)")
                report = ("<title>結果報告｜ジンダイエキデンサイト　神奈川大学</title>"
                          + _tables(table - 1) + f"<h2>{year}年度 結果報告</h2>"
                          + f"<div><h3>{title}</h3></div><div><p>{day}（日）</p></div>"
                          + f"<div><h3>ハーフマラソン{suffix}</h3></div><div><table>"
                          + result("", "") + result(rank, "DNF") + result("", "1°05′08″")
                          + result(rank, "1°06′09″") + "</table></div>")
                self.assertEqual(parse(report.encode(), entry), [
                    dict(name="試験 太郎", team="神奈川大学", rank=8,
                         time="1:06:09", locator=f"table/{table}/row/4")])
                for wrong in (year + "年度", day, title, 'class="record"'):
                    with self.assertRaises(ValueError):
                        parse(report.replace(wrong, "他").encode(), entry)

    def test_rissho_item_numbers_never_supply_places(self):
        entry = _entry(19, "www.ris.ac.jp")
        item = ('<li class="item"><div class="name"><p>髙田 例/DS学部・1年</p></div>'
                '<div class="dataWrap"><div class="data">ハーフマラソン</div>'
                '<div class="data">1時間02分03秒</div><div class="pbSb">PB</div></div></li>')
        report = ("<title>2026 | RESULTS | 立正×駅伝 立正大学陸上競技部駅伝部門公式サイト</title>"
                  + '<div class="dtlCts"></div>' * 16
                  + '<div class="dtlCts"><div class="ctsTtlWrap"><div class="ctsTtlLine">'
                  + f'<p class="ttl">{TACHIKAWA}2026</p><p class="date">03.08 Sun.</p>'
                  + '</div></div><ul class="itemWrap">'
                  + item.replace("PB", "失格") + item.replace("ハーフマラソン", "10km")
                  + item + "</ul></div>")
        self.assertEqual(parse(report.encode(), entry), [
            dict(name="髙田 例", team="立正大学", rank=None, time="1:02:03", locator="section/17/item/3")])
        with self.assertRaises(ValueError):
            parse(report.replace("03.08", "03.09").encode(), entry)

    def test_tokyo_keizai_minute_second_lines_and_affiliation(self):
        entry = _entry(20, "www.tku.ac.jp")
        lines = "試験太郎（3） 66.60<br><br>試験太郎（3） 66.39 参考<br>山﨑　花（2） 67.04 自己新"
        report = ('<title>3月各部試合結果 | 東京経済大学</title>'
                  + f'<link rel="canonical" href="{entry["url"]}">' + _tables(2)
                  + "<dl><dt>陸上競技部</dt><dd><table>" + _row("大会名", "日付", "会場", "結果")
                  + _row("立川シティ<br>ハーフマラソン", "3/8", "立川", lines)
                  + _row("他大会", "3/9", "立川", lines) + "</table></dd></dl>")
        self.assertEqual(parse(report.encode(), entry), [
            dict(name="山﨑 花", team="東京経済大学", rank=None,
                 time="1:07:04", locator="table/3/row/2/line/4")])
        for wrong in ("陸上競技部", "3/8", "立川シティ", "canonical", "結果</td>"):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                parse(report.replace(wrong, "他").encode(), entry)
        for changes in (dict(url="https://example.com/"), dict(meet_name="他"), dict(date="2026-03-09"),
                        dict(event="marathon"), dict(pages=[1]), dict(layout="team-999")):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                parse(report.encode(), dict(entry, **changes))
