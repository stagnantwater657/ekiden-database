import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
from second_roster_adapters import parse_html, qualifier_rows


class SecondRosterTests(unittest.TestCase):
    def test_qualifier_bib_transition_and_dns_identity(self):
        rows = qualifier_rows(21, "麗澤大学", [
            "320 荒原 駿 (4)", "DNS 佐藤 太郎 (2)", "319 伊藤 一郎 (1)",
            "323 文字\ue001 名 (3)",
        ])
        self.assertEqual([row["role"] for row in rows], [
            "athlete", "athlete", "unreadable_identity", "unreadable_identity",
        ])
        self.assertEqual(rows[1]["fields"]["grade"]["raw"], "2年")
        self.assertNotIn("5000m", rows[1]["fields"])

    def test_hosei_separates_nested_reading_and_holds_unconfirmed_scope(self):
        roster = """
        <ul class="group_長距離">
          <li><a href="/one"><div class="playername">佐藤 太郎</div></a></li>
          <li><a href="/two"><div class="playername">加藤 次郎</div></a></li>
        </ul>
        """
        detail = """
        <div class="playername">佐藤&nbsp;太郎<br><div class="phonetic">サトウ タロウ</div></div>
        <table><tr><th>出身高校</th><td>市立高校</td></tr></table>
        """
        url = "https://example.org"
        rows = parse_html("hosei", roster, url, {url + "/one": (detail, {})}, {"佐藤太郎"})
        self.assertEqual(rows[0]["role"], "athlete")
        self.assertEqual(rows[0]["fields"]["high_school"]["raw"], "市立高校")
        self.assertEqual(rows[1]["role"], "male_scope_unconfirmed")

    def test_tsukuba_labeled_bests_do_not_include_season_bests(self):
        url = "https://example.org/athlete"
        roster = f'<h2>4th Grade</h2><a href="{url}" data-caption-title="伊佐昂大 – Kota ISA"></a>'
        detail = """
        <h1 class="entry-title">伊佐昂大 – Kota ISA</h1>
        <div class="sp-post-content">
          <p><strong>出身・出身校　</strong>新潟県・長岡大手高校</p>
          <p><strong>自己ベスト</strong></p><p>5000m 14’35”33</p>
          <p><strong>シーズンベスト</strong></p><p>5000m 15’35”33</p>
        </div>
        """
        row, = parse_html("tsukuba", roster, url, {url: (detail, {"stage": "B"})})
        self.assertEqual(row["fields"]["prefecture"]["raw"], "新潟県")
        self.assertEqual(row["fields"]["high_school"]["raw"], "長岡大手高校")
        self.assertEqual(row["fields"]["5000m"]["verification"], "official_pb_claim_only")
        self.assertEqual(row["fields"]["5000m"]["raw"], "5000m 14’35”33")


if __name__ == "__main__":
    unittest.main()
