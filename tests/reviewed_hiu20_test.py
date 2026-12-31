"""Row and attempt boundaries on the two reviewed HIU report partitions."""
import hashlib
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import performance_documents as documents
import reviewed_hiu20 as hiu


# Retain the original headings, target text and positions. Unrelated paragraphs
# are empty in these parser fixtures and cannot pass the production digest.
TITLE = "<title>平成国際大学陸上競技部 - 2020（R2）</title>"
TOKAI = (TITLE + "<section></section>" * 7 +
         "<section><p>11月29日（日）</p><p>東海大学長距離競技会（神奈川県：秦野市）</p></section>"
         "<section><p>＊5000m</p>" + "<p></p>" * 17 +
         "<p>薗田　拓望（2年）15分12秒37★PB（12着25着）</p></section>")
HIU = (TITLE + "<p>12月26日～27日</p><p>第85回平成国際大学長距離競技会（埼玉県：鴻巣市）</p>" +
       "<p></p>" * 5 + "<p>＊5000m</p><p></p>"
       "<p>堤　真人（4年）　（1本目）15分18秒57（2本目）14分43秒15</p>")


def recover(entry, fixture, previous=()):
    data = fixture.encode("utf-8")
    with patch.dict(entry, sha256=hashlib.sha256(data).hexdigest()):
        return list(hiu.supplement(data, dict(entry, path="fixture.html"), iter(previous)))


class ReviewedHiuTests(unittest.TestCase):
    def test_only_exact_pinned_partitions(self):
        previous = [{"locator": "paragraph/4"}]
        for entry in (hiu.TOKAI, hiu.HIU):
            for filename in ("official_teams.json", "rescan-partitions.json"):
                self.assertIn(entry, json.loads((SCRIPTS / filename).read_bytes()))
            with self.assertRaises(ValueError):
                list(hiu.supplement(b"changed bytes", entry, previous))
            for mutation in (dict(event="10000m"), dict(date="2020-12-27"),
                             dict(date_end="2020-12-27"), dict(sha256="0" * 64),
                             dict(meet_id="other"), dict(layout="other"), dict(url="other")):
                other = dict(entry, **mutation)
                self.assertEqual(list(hiu.supplement(b"", other, previous)), previous)

    def test_time_without_guessing_heat_or_rank(self):
        row, = recover(hiu.TOKAI, TOKAI)
        self.assertEqual(row, dict(team="平成国際大学", name="薗田 拓望", time="15:12.37",
                                   rank=None, heat=None, round="unknown", rank_scope="unknown",
                                   locator="section/9/row/19"))
        source = documents.source_record("tokai20-hiu", hiu.TOKAI, row)
        self.assertEqual(documents.record_id(source), "candidate-5775ca69fc479e6448f61fb2")

    def test_attempts_have_distinct_pointers_and_keep_source_order(self):
        previous = [{"locator": "paragraph/9", "name": "野口 颯"}]
        rows = recover(hiu.HIU, HIU, previous)
        self.assertEqual(rows[:1], previous)
        self.assertEqual(len(rows), 3)
        for i, (time, candidate) in enumerate((("15:18.57", "candidate-7abf426d82d6a4ed5ec71fd1"),
                                                ("14:43.15", "candidate-56319b9027aaf03f0b6c37d5")), 1):
            self.assertEqual(rows[i], dict(team="平成国際大学", name="堤 真人", time=time,
                                           rank=None, heat=None, round="timed-final", rank_scope="unknown",
                                           locator=f"paragraph/10/attempt/{i}"))
            source = documents.source_record("2020-hiu-85-5000m-hiu", hiu.HIU, rows[i])
            self.assertEqual(documents.record_id(source), candidate)
        self.assertEqual(recover(hiu.HIU, HIU, rows), rows)
        for conflict in ([rows[1], rows[1]], [dict(rows[1], time=rows[2]["time"])],
                         [dict(rows[1], locator="paragraph/10")], [dict(rows[2], heat=2)]):
            with self.assertRaises(ValueError):
                recover(hiu.HIU, HIU, conflict)

    def test_changed_text_or_position_fails_even_with_fixture_digest(self):
        for entry, fixture, changes in (
            (hiu.TOKAI, TOKAI, (("11月29日", "11月28日"), ("12着25着", "12組25着"),
                                ("15分12秒37", "15分12秒38"), ("<p>薗田", "<p></p><p>薗田"))),
            (hiu.HIU, HIU, (("第85回", "第84回"), ("＊5000m", "＊10000m"), ("2本目", "1本目"),
                            ("14分43秒15", "14分43秒15 PM"), ("<p>堤", "<p></p><p>堤"))),
        ):
            for old, new in changes:
                with self.subTest(old=old, new=new), self.assertRaises(ValueError):
                    recover(entry, fixture.replace(old, new))


if __name__ == "__main__":
    unittest.main()
