"""Synthetic team reports. No saved pages, network or application data needed."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import team_track


OCT, NOV, END = "2026-10-24", "2026-11-15", "2026-11-29"
CHALLENGE = "TOKAI DISTANCE CHALLENGE produced by Nike (第252回競技会)"


def extract(page, layout, date=OCT, event="5000m"):
    return team_track.parse(page.encode(), dict(layout="team-" + layout, event=event, date=date))


def table(*rows):
    return "<table>" + "".join(
        "<tr><td>" + "</td><td>".join(row) + "</td></tr>" for row in rows
    ) + "</table>"


class TeamTrackTests(unittest.TestCase):
    def test_tokai_both_orders_and_pacemakers(self):
        def report(title, date, body):
            return (f'<div class="main blog"><h1>{title}</h1><span class="date">{date}</span>'
                    f'<div class="block"><p>{title}大会結果報告</p>{body}</div></div>')

        oct_page = report(CHALLENGE, "2026.10.24",
                          "<p>[男子10000m]<br>・3組<br>3着　試験 空(2) 30:11.04 <strong>PB</strong>"
                          "<br>4着　試験 昼(3) 30:60.00</p>")
        row, = extract(oct_page, "329", event="10000m")
        self.assertEqual(row, dict(name="試験 空", time="30:11.04", team="東海大学",
                                   rank=3, heat=3, rank_scope="group", locator="p/2/line/3"))
        for date, event in [(END, "10000m"), (OCT, "5000m")]:
            with self.assertRaises(ValueError):
                extract(oct_page, "329", date, event)

        nov_page = report("第254回東海大学長距離競技会", "2026.11.29",
                          "<p>【男子5000m】<br>[8組]</p><p>試験 朝③ 2着 14:22.02 PM</p>"
                          "<p>[9組]<br>試験 朝③ 5着 14:50.02 <strong>PM</strong>"
                          "<br>試験 夕① 8着 15:40.52</p>")
        row, = extract(nov_page, "386", END)
        self.assertEqual((row["heat"], row["rank"], row["locator"]), (9, 8, "p/4/line/3"))

    def test_nodai_unknown_heat_and_article_boundaries(self):
        page = ('<meta property="article:published_time" content="2026-12-02">'
                '<h1>☆第254回東海大学長距離競技会</h1><div class="entry-content">'
                '<p>11月29日(日)に秦野カルチャーパークにて行われました、</p>'
                '<p>第254回東海大学長距離競技会に出場した選手の結果をご報告いたします。</p>'
                '<p><strong>◆5000m</strong><br>3組<br>試験甲① 15分50秒01 (1着) PB🌟</p>'
                '<p>10着<br>試験乙② 15分52秒23 (10着)</p>'
                '<p>◆10000m<br>7組<br>試験丙③ 32分02秒35 (2着)</p></div>'
                '<aside><p>◆5000m<br>7組<br>別大会④ 14分52秒87 (1着)</p></aside>')
        a, b = extract(page, "nodai254", END)
        self.assertEqual((a["heat"], a["time"], a["team"]), (3, "15:50.01", "東京農業大学"))
        self.assertEqual((b["heat"], b["rank"], b["rank_scope"]), (None, 10, "unknown"))
        with self.assertRaises(ValueError):
            extract(page.replace("11月29日", "11月15日"), "nodai254", END)

    def test_toyo_one_section_two_distances(self):
        page = ('<h1>2026年度</h1><section><h2>別大会</h2><p>10月24日(土)</p>'
                '<p>〈男子5000m 2組〉</p><p>2着 試験 誤 14分23秒44</p></section>'
                '<section><h2>【TOKAI DISTANCE CHALLENGE produced by Nike（第252回競技会） 】</h2>'
                '<p>10月24日(土)</p><p>〈男子5000m 4組〉</p><p>1着 試験 一 14分49秒54 PB</p>'
                '<p>〈男子10000m 6組〉</p><p>7着 試験 二 31分01秒08 初</p></section>')
        a, = extract(page, "toyo")
        b, = extract(page, "toyo", event="10000m")
        self.assertEqual((a["heat"], a["locator"], a["time"]), (4, "p/6/line/1", "14:49.54"))
        self.assertEqual((b["heat"], b["locator"], b["time"]), (6, "p/8/line/1", "31:01.08"))

    def test_aoyama_heat_labels_in_header_and_table(self):
        def card(number, date, badge, divider):
            return (f'<div class="race-card"><span class="race-name">第{number}回東海大学長距離競技会</span>'
                    f'<span class="race-date-label">{date}</span><div class="heat-group">'
                    '<div class="heat-header"><span class="heat-event">5000m</span>'
                    f'{badge}<span class="heat-gender men">男子</span></div>'
                    f'<table class="track-table">{divider}<tr class="tk-row">'
                    '<td><span>3</span> 試験 甲<span>1年</span></td>'
                    '<td class="tk-time-cell">15:14.66</td><td>SB</td></tr></table></div></div>')

        page = ('<a class="side-year-btn active">2026</a>' +
                card(252, "10.24", '<span class="heat-badge track">4組</span>', '') +
                card(254, "11.29", '', '<tr class="tk-heat-divider"><td>5組</td></tr>'))
        a, = extract(page, "ao")
        b, = extract(page, "ao", END)
        self.assertEqual((a["heat"], a["locator"], a["name"]), (4, "table/1/row/1", "試験 甲"))
        self.assertEqual((b["heat"], b["locator"]), (5, "table/2/row/2"))
        with self.assertRaises(ValueError):
            extract(page.replace("11.29", "11.15"), "ao", END)

    def test_rikkyo_forward_fill_does_not_cross_event(self):
        page = "<h1>2026/10/24(土) 第252回東海大学長距離競技会</h1>" + table(
            ["組・種目", "氏名", "順位", "記録", "備考"],
            ["男子5000ｍ7組目", "試験甲(1年)", "", "DNF", ""],
            ["", "試験乙(2年)", "2着", "14’32″01", "☆PB"],
            ["", "試験丙(3年)", "3着", "14’33″02", "参考"],
            ["男子10000m2組目", "試験丁(4年)", "4着", "30’59″99", ""],
            ["女子5000m3組目", "試験戊(1年)", "5着", "16’25″77", ""])
        a, = extract(page, "rikkyo252")
        b, = extract(page, "rikkyo252", event="10000m")
        self.assertEqual((a["heat"], a["name"], a["time"]), (7, "試験乙", "14:32.01"))
        self.assertEqual((b["heat"], b["locator"]), (2, "table/1/row/5"))
        with self.assertRaises(ValueError):
            extract(page, "rikkyo253", NOV)

    def test_shiba_columns_and_status(self):
        page = ('<h1>第254回東海大学長距離競技会（11/29）</h1>'
                '<time class="p-date" datetime="2026-11-30"></time>') + table(
            ["種目", "順位", "氏名（学年）", "タイム", "備考"],
            ["5000m", "第3組 1着", "試験 甲（1）", "15’05″00", "PM"],
            ["5000m", "第4組 2着", "試験 乙（3）", "14’55″43", "PB"])
        row, = extract(page, "shiba", END)
        self.assertEqual((row["team"], row["rank"], row["heat"]), ("芝浦工業大学", 2, 4))
        with self.assertRaises(ValueError):
            extract(page.replace("タイム", "通過"), "shiba", END)


if __name__ == "__main__":
    unittest.main()
