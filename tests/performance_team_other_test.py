"""Synthetic fixtures for five university team reports. No live archives required."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import performance_documents as docs
from team_other import parse


def entry(layout, event="5000m"):
    pdf = layout in ("hosei", "188")
    return dict(layout="team-" + layout, event=event, kind="track-pdf" if pdf else "html",
                pages=[1] if pdf else [], date="2026-07-19" if layout == "188" else "2026-10-24")


def table(header, *rows):
    head = "".join(f"<th>{x}</th>" for x in header)
    body = "".join("<tr>" + "".join(f"<td>{x}</td>" for x in row) + "</tr>" for row in rows)
    return f'<table class="tbl-records"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'


def pdf(layout, text):
    with patch.object(docs, "pdf_text", return_value={1: text}) as reader:
        results = parse(b"%PDF-test", entry(layout))
        reader.assert_called_once_with(b"%PDF-test", [1])
        return results


class TeamOtherTests(unittest.TestCase):
    def test_soka_own_school_current_result_and_physical_location(self):
        labels = ["順位", "選手名", "大学名", "学年", "記録", "自己新", "持ちタイム"]
        base = ["7着", "試験 一郎", "創価大学", "2年", "14分08秒04", "自己新", "14分22秒55"]
        data = ('<div class="entry-content"><p>第252回東海大学長距離競技会</p>'
                '<p>日時：2026年10月24日（土）</p><p>場所：秦野市カルチャーパーク陸上競技場</p>'
                '<p>【5000m】</p><p>◼︎9組 16:35st.</p>' +
                table(labels, [*base[:2], "他大学", *base[3:]],
                      [*base[:4], "DNS", *base[5:]], [*base[:5], "参考", base[-1]], base) +
                '<p>【10000m】</p><p>◼︎5組 19:00st.</p>' +
                table(labels + ["自己新更新数"], [*base[:4], "30分09秒03", "", "", ""]) +
                "</div>")
        first, = parse(data.encode(), entry("soka252"))
        self.assertEqual(first, dict(team="創価大学", name="試験 一郎", rank=7, heat=9,
                                     time="14:08.04", locator="table/1/row/5", rank_scope="group"))
        second, = parse(data.encode(), entry("soka252", "10000m"))
        self.assertEqual((second["heat"], second["time"], second["locator"]), (5, "30:09.03", "table/2/row/2"))
        for old, new in [("記録", "通過"), ("9組", "8組"), ("10月24日", "10月25日")]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                parse(data.replace(old, new).encode(), entry("soka252"))

    def test_senshu_only_immediately_named_meet_and_no_inferred_heat(self):
        result = table(["種目", "氏名", "学年", "順位", "記録"],
                       ["5000ｍ", "試験 二郎", "1年", "5位", "14’03”00 <span>自己新</span>"],
                       ["5000ｍ", "試験 三郎", "1年", "1位", "14’01”99 OP"],
                       ["女子5000ｍ", "試験 四郎", "1年", "2位", "17’12”05"],
                       ["10000ｍ", "試験 凜", "4年", "3位", "30’12”08"])
        block = "<div><h3>第252回東海大学長距離競技会</h3></div><div>" + result + "</div>"
        data = ("<article>" + block.replace("252", "251") + block + "</article>").encode()
        row, = parse(data, entry("senshu"))
        self.assertEqual(row, dict(team="専修大学", name="試験 二郎", rank=5, heat=None,
                                   time="14:03.00", locator="table/2/row/2", rank_scope="unknown"))
        other, = parse(data, entry("senshu", "10000m"))
        self.assertEqual((other["name"], other["time"], other["rank"]), ("試験 凜", "30:12.08", 3))

    def test_meiji_only_mens_section_and_both_printed_mark_styles(self):
        data = ('<dl><dt>TOKAI DISTANCE CHALLENGE produced by Nike(第252回 東海大学長距離競技会)</dt>'
                '<dd><div class="accMain"><dl><dt>期日</dt><dd>2026年10月24日(土)</dd></dl>'
                '<dl><dt>場所</dt><dd>秦野市カルチャーパーク陸上競技場</dd></dl>'
                '<dl><dt>選手</dt><dd><p>◆男子5000m<br>【9組】<br>・試験　一郎　14’29″01　3着　PB'
                '<br>・試験 二郎 14’31’45 4着<br>・試験 三郎 14’32″00 5着 OP'
                '<br>【10組】<br>・試験 四郎 14’34″55 2着</p>'
                '<p>◆女子5000m<br>【2組】<br>・試験 五郎 16’31″26 6着</p>'
                '<p>◆男子10000m<br>【4組】<br>・試験 六郎 30’31″26 7着</p>'
                '</dd></dl></div></dd></dl>')
        first, second = parse(data.encode(), entry("meiji"))
        self.assertEqual(first, dict(team="明治大学", name="試験 一郎", rank=3, heat=9,
                                     time="14:29.01", locator="dt/1/p/1/line/3", rank_scope="group"))
        self.assertEqual((second["time"], second["rank"]), ("14:31.45", 4))
        other, = parse(data.encode(), entry("meiji", "10000m"))
        self.assertEqual((other["heat"], other["locator"]), (4, "dt/1/p/3/line/3"))
        for token in ("期日", "2026年", "第252回", "場所", "男子5000m"):
            with self.subTest(token=token), self.assertRaises(ValueError):
                parse(data.replace(token, "別").encode(), entry("meiji"))

    def test_hosei_two_separator_forms_and_invalid_rows(self):
        data = """日時：2026年10月24日
種目 着順 名前 学年 記録 備考
5000m 3組2着 試験 一郎 2 14:25:09
5000m 7組3着 試験 二郎 1 14:38:22 OP
5000m 8組5着 試験 三郎 2 14:60:99
5000m 8組6着 試験 四郎 1 15:11.27
第252回東海大学長距離競技会"""
        first, second = pdf("hosei", data)
        self.assertEqual(first, dict(team="法政大学", name="試験 一郎", time="14:25.09",
                                     rank=2, heat=3, locator="page/1/line/3", rank_scope="group"))
        self.assertEqual((second["time"], second["locator"]), ("15:11.27", "page/1/line/6"))
        with self.assertRaises(ValueError):
            pdf("hosei", data.replace("10月24日", "10月25日"))

    def test_medical_mens_final_only(self):
        data = """第９回 東日本医療系学生対抗陸上競技大会
2026.07.19 キューアンドエースタジアムみやぎ
【男子】
種目 選手 記録 順位 備考
1500ｍ
試験一郎 決勝 4’01”12 ３位
5000ｍ
試験一郎 決勝 16’24”52 １位
試験二郎 16’39”53 OP
【女子】
5000ｍ
試験三郎 決勝 17’04”71 １位"""
        row, = pdf("188", data)
        self.assertEqual(row, dict(team="筑波大学医学陸上競技部", name="試験一郎", time="16:24.52",
                                   rank=1, heat=None, locator="page/1/line/8", rank_scope="overall"))
        for token in ("男子", "07.19", "決勝", "１位"):
            with self.subTest(token=token), self.assertRaises(ValueError):
                pdf("188", data.replace(token, "OP"))

    def test_reject_unapproved_partition_before_pdf_read(self):
        for override in [dict(pages=[2]), dict(event="10000m"), dict(kind="html"),
                         dict(date="2026-10-23"), dict(layout="team-other")]:
            with self.subTest(override=override), self.assertRaises(ValueError):
                parse(b"untrusted", dict(entry("hosei"), **override))


if __name__ == "__main__":
    unittest.main()
