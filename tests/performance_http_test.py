"""NSSU source policy and offline import regression tests. No live data needed."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import bulk_identity as bulk
import performance_documents as docs
import performance_import as imp


def entry(rule):
    return dict({k: v for k, v in rule.items() if k != "variant"}, path="archive.pdf")


class ReviewedSources(unittest.TestCase):
    def test_single_mark_review_is_limited_to_pinned_pointers(self):
        rules = json.loads(docs.OFFICIAL_HTTP.read_bytes())
        rules = rules[:104]
        counts = []
        for rule in rules:
            reviewed = docs._REVIEWED_COLUMN_LINES.get(rule["sha256"], {})
            counts.append(sum(len(set(reviewed.get(p, ()))) for p in rule["pages"]))
        self.assertEqual(counts, [10, 17, 1, 0, 6, 4, 15] + [0] * (37 + 31 + 29))
        self.assertEqual(sum(len(lines) for pages in docs._REVIEWED_COLUMN_LINES.values()
                             for lines in pages.values()), 53)

    def test_only_reviewed_partitions(self):
        rules = json.loads(docs.OFFICIAL_HTTP.read_bytes())
        files = {
            "05-30": "8a1bc9f22cb8a6ac39540d72f7ef92ace0a3ee4a889b25b5c5890526379e95ea",
            "11-21": "3da46a6954fcaf7c601464f59a55af954d6389a8c6c98267f78ca6460c68de26",
            "11-28": "b6c1df7369428eeb003dc6741cbb5304ebd9fdfda01a7f3591ffae54fc8f0416",
        }
        expected = [
            ("05-30", "05-30", "10000m", "nssu-329", 19, 20),
            ("05-30", "05-31", "5000m", "nssu-329", 8, 17),
            ("05-30", "05-31", "5000m", "ncg-22", 18, 18),
            ("11-21", "11-21", "10000m", "ncg-27", 2, 4),
            ("11-28", "11-28", "5000m", "nssu-334", 1, 11),
            ("11-28", "11-28", "5000m", "ncg-27", 12, 12),
            ("11-28", "11-29", "10000m", "nssu-334", 13, 18),
        ]
        season2122 = rules[104:151]
        season2020 = rules[152:]
        self.assertEqual(len(season2020), 6)
        self.assertTrue(all(row["date"].startswith("2020-") for row in season2020))
        self.assertEqual(docs.sha256(json.dumps(season2020, sort_keys=True).encode()),
                         "ca7ae5ccc043e90d41c5f40e152119b8332ad1246fa775be179e55ce99309b01")
        priority = rules[151:152]
        self.assertEqual(len(priority), 1)
        self.assertTrue(all(row["date"][:4] in ("2021", "2022") for row in priority))
        self.assertEqual(docs.sha256(json.dumps(priority, sort_keys=True).encode()),
                         "c46e45fbe423c16717bacbd5f214926c18878c5901800126b0ae98c657152bf6")
        for rule in priority:
            self.assertEqual(docs.validate(entry(rule)), rule["variant"])
        self.assertEqual(len(season2122), 47)
        self.assertTrue(all(rule["date"][:4] in ("2021", "2022") for rule in season2122))
        self.assertEqual(docs.sha256(json.dumps(season2122, sort_keys=True).encode()),
                         "35766bd85b53d91af1e8a705d3deab9133a92ac269b9e87db6cd265064cd69c9")
        for rule in season2122:
            self.assertEqual(docs.validate(entry(rule)), rule["variant"])
            for changed in (dict(pages=[4999]), dict(sha256="0" * 64), dict(date="2027-01-01")):
                with self.assertRaises(ValueError):
                    docs.validate(dict(entry(rule), **changed))
        rules = rules[:104]
        self.assertEqual(len(rules), len(expected) + 37 + 31 + 29)
        # The 2025 supplement is a separate, exact allowlist. It cannot
        # grant new single-mark exceptions to the 2026 column parser.
        extra = rules[len(expected):len(expected) + 37]
        season_start = len(expected) + 37 + 31
        rescan = rules[len(expected) + 37:season_start]
        season = rules[season_start:]
        self.assertEqual(docs.sha256(json.dumps(season, sort_keys=True).encode()),
                         "4344a31eacc196142ceaa7113b3b60d11e64db8f05518461abb16427b16b74ed")
        for rule in season:
            self.assertTrue(rule["date"].startswith("2023-"))
            self.assertEqual(docs.validate(entry(rule)), rule["variant"])
            for changes in (dict(pages=[4999]), dict(sha256="0" * 64), dict(date="2022-01-01")):
                with self.assertRaises(ValueError):
                    docs.validate(dict(entry(rule), **changes))
        self.assertEqual(docs.sha256(json.dumps(rescan, sort_keys=True).encode()),
                         "10e153dd52496e8fa302b65cedf465647b242d7151b35ea61cd0590e7f9afe5b")
        for rule in rescan:
            self.assertIn(rule["layout"], {"rescan-track-nssu", "rescan-track-nssu-single",
                                           "rescan-track-regional", "rescan-road-hakodate"})
            self.assertEqual(docs.validate(entry(rule)), rule["variant"])
            for changes in (dict(pages=[4999]), dict(sha256="0" * 64), dict(date="2024-01-01")):
                with self.assertRaises(ValueError):
                    docs.validate(dict(entry(rule), **changes))
        self.assertEqual(docs.sha256(json.dumps(extra[:28], sort_keys=True).encode()),
                         "52e8013b6300a1375d41e12159f99008c40230ba1a46d909f597f4b99912b073")
        self.assertEqual(docs.sha256(json.dumps(extra[28:], sort_keys=True).encode()),
                         "037ad897a64082c7cafab06603e902c47bb84f00101703bee09188eed97df58d")
        for rule in extra:
            self.assertTrue(rule["date"].startswith("2025-"))
            self.assertEqual(docs.validate(entry(rule)), rule["variant"])
            with self.assertRaises(ValueError):
                docs.validate(dict(entry(rule), pages=[4999]))
        rules = rules[:len(expected)]
        for pdf, day, event, meet, first, last in expected:
            prefix, number = meet.split("-")
            title = "NITTAIDAI Challenge Games" if prefix == "ncg" else "日本体育大学長距離競技会"
            rule = dict(url=f"http://ld.nssu-athletic.com/uploads/2026/2026-{pdf}_result.pdf",
                        date="2026-" + day, event=event, meet_id=meet, meet_name=f"第{number}回{title}",
                        pages=list(range(first, last + 1)), sha256=files[pdf], kind="track-pdf",
                        layout="track-columns", variant="NCG" if prefix == "ncg" else "regular")
            self.assertIn(rule, rules)
            self.assertEqual(docs.validate(entry(rule)), rule["variant"])

    def test_catalogue_cannot_authorize_its_own_http_source(self):
        e = entry(json.loads(docs.OFFICIAL_HTTP.read_bytes())[0])
        with self.assertRaises(ValueError):
            docs.public_url(e["url"])
        for changes in (
            dict(url=e["url"] + "?id=1"), dict(url=e["url"].replace(".com/", ".com.example.org/")),
            dict(url=e["url"].replace("_result", "_program")), dict(url="http://example.org/a.pdf"),
            dict(sha256="0" * 64), dict(date="2026-05-31"), dict(event="5000m"),
            dict(meet_id="ncg-22"), dict(meet_name="Other"), dict(pages=[19]),
            dict(pages=[19, 20, 21]), dict(layout="track-paired"), dict(kind="html", pages=[]),
            dict(kind="track-json", pages=[], layout="track-confirmed"), dict(path="//server/remote"),
            dict(approved=True),
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                docs.validate(dict(e, **changes))


class OfflineImport(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.pdf = root / "archive.pdf"
        self.pdf.write_bytes(b"%PDF-synthetic-test")
        self.cat = root / "catalogue.json"
        # Replace the private test trust file and PDF text layer only. Real
        # hashes, page parsing, row verification and batch checks still run.
        rule = dict(json.loads(docs.OFFICIAL_HTTP.read_bytes())[0], sha256=imp.filehash(self.pdf))
        trust = root / "rules.json"
        trust.write_bytes(json.dumps([rule]).encode())
        self.entry = entry(rule)
        self.cat.write_bytes(json.dumps({"race": self.entry}).encode())
        self.pin = imp.filehash(self.cat)
        self.text = {
            19: "男子10000m\n1組\n順位 ORD ナンバー 氏名 所属 記録\n1 1 42 試験 一郎 例大学 28:01.00",
            20: "男子10000m\n順位 ORD ナンバー 氏名 所属 記録\n2 2 43 試験 次郎 例大学 28:02.00",
        }
        for mock in (patch.object(docs, "OFFICIAL_HTTP", trust),
                     patch.object(docs, "pdf_text", return_value=self.text)):
            mock.start()
            self.addCleanup(mock.stop)
        self.catalogue = docs.Catalogue(self.cat, self.pin)
        self.row, = self.catalogue.records("race").values()
        self.reg = dict(athletes=[dict(id="a", name="試験 一郎")],
                        universities=[dict(id="u", name="例大学")], document_aliases={},
                        document_history={"a": [dict(university_id="u", date="2026-01-01")]})
        self.match = dict(bulk.BulkIdentities(self.reg).decision(self.row), source_record=self.row)
        self.manifest = dict(rule_version=bulk.VERSION, records=[self.match])

    def plan(self, store=None):
        # Seed legacy fixtures in memory. Replays use the public import gate.
        build = imp.plan if store and store["batches"] else imp._reconstruct
        return build(store or imp.empty(), self.manifest, self.reg, "r11",
                        catalog=self.cat, catalog_sha256=self.pin)

    def test_replay_rechecks_source_and_identity(self):
        store, report = self.plan()
        row, = store["results"]
        self.assertEqual(report["inserted"], 1)
        self.assertEqual((row["source"]["url"], row["heat"]), (self.entry["url"], 1))
        same, report = self.plan(store)
        self.assertEqual((same, report["duplicates"]), (store, 1))
        self.reg["athletes"].append(dict(id="b", name="試験 一郎"))
        with self.assertRaisesRegex(ValueError, "identity"):
            self.plan(store)
        self.reg["athletes"].pop()
        self.pdf.write_bytes(b"%PDF-edited")
        with self.assertRaisesRegex(ValueError, "Source hash"):
            self.plan(store)
        self.cat.write_bytes(json.dumps({"race": dict(self.entry, sha256=imp.filehash(self.pdf))}).encode())
        self.pin = imp.filehash(self.cat)
        with self.assertRaisesRegex(ValueError, "Unapproved HTTP"):
            self.plan()

    def test_variant_and_heat_are_bound_to_pdf(self):
        for changes in (dict(heat=None), dict(heat=2), dict(event_variant="NCG"),
                        dict(source_record_pointer="/pdf/page/20/line/3/slot/1", heat=2),
                        dict(source_url=self.entry["url"] + "#page=19")):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.match["source_record"] = dict(self.row, **changes)
                self.plan()
        self.match["source_record"] = self.row
        self.text[19] = "NCG" + self.text[19]
        with self.assertRaisesRegex(ValueError, "heading"):
            self.plan()

    def test_no_unverified_or_non_document_http(self):
        for documents, check in ((None, True), (Mock(), True), (self.catalogue, False)):
            with self.assertRaises(ValueError):
                imp.convert(self.match, {"a"}, {"u"}, check, documents=documents)
        altered = copy.deepcopy(self.match)
        row = altered["source_record"]
        del row["source_format"], row["source_entry"]
        row.update(source_record_pointer="/events/1", source_id="other")
        for check in (True, False):
            with self.assertRaises(ValueError):
                imp.convert(altered, {"a"}, {"u"}, check, documents=self.catalogue)

    def test_https_still_permits_unknown_heat(self):
        e = dict(self.entry, url="https://example.org/result.pdf")
        self.cat.write_bytes(json.dumps({"race": e}).encode())
        rows = docs.Catalogue(self.cat, imp.filehash(self.cat)).records("race")
        self.assertEqual([r["heat"] for r in rows.values()], [1, None])

    def column_fixture(self):
        title = "男子10000m"
        header = "Place ORD BIB Name Team Result Remark"
        void_left, void_right = "5 88 棄権 一 例大 DQ,DS", "4 87 別 人 例大 DNF"
        left = "1 1 42 試験 一郎 例大学 28:01.00"
        right = "2 2 43 試験 次郎 例大学 28:02.00"
        alone = "3 3 44 試験 三郎 例大学 28:03.00 L"
        unreviewed = "4 4 45 試験 四郎 例大学 28:04.00"
        self.whole = [title, "Heat3 Heat7", header + " " + header, void_left + " " + right,
                      left + " " + void_right, alone, unreviewed]
        self.left = [title, "Heat3", header, void_left, left]
        self.right = ["Heat7", header, right, void_right, alone, unreviewed]
        self.text[20] = "男子10000m\n8組\n順位 ORD ナンバー 氏名 所属 記録\n1 1 99 別 五郎 例大学 28:05.00"

        def read(data, pages, *, columns=False):
            self.text[19] = "\n".join(self.whole)
            if columns:
                self.assertEqual(pages, [19])
                return {19: (self.text[19], "\n".join(self.left), "\n".join(self.right))}
            return self.text

        for mock in (patch.object(docs, "pdf_text", side_effect=read),
                     patch.object(docs, "_REVIEWED_COLUMN_LINES",
                                  {self.entry["sha256"]: {19: (4, 5, 6), 21: (4,)}})):
            mock.start()
            self.addCleanup(mock.stop)

    def test_single_mark_column_is_rechecked_on_import(self):
        self.column_fixture()
        rows = docs.Catalogue(self.cat, self.pin).records("race")
        self.assertEqual([(r["source_record_pointer"], r["heat"], r["raw_record"]["heat"])
                          for r in rows.values()], [
            ("/pdf/page/19/line/4/slot/1", 7, 7),
            ("/pdf/page/19/line/5/slot/1", 3, 3),
            ("/pdf/page/19/line/6/slot/1", 7, 7),
            ("/pdf/page/20/line/4/slot/1", 8, 8),
        ])
        row = rows["/pdf/page/19/line/5/slot/1"]
        self.assertEqual((row["rank"], row["rank_scope"], row["round"]), (1, "unknown", "unknown"))
        self.match = dict(bulk.BulkIdentities(self.reg).decision(row), source_record=row)
        self.manifest["records"] = [self.match]
        store, report = self.plan()
        self.assertEqual((report["inserted"], self.plan(store)[1]["duplicates"]), (1, 1))
        for changes in (dict(heat=None), dict(heat=7, raw_record=dict(row["raw_record"], heat=7)),
                        dict(rank_scope="group"), dict(event_variant="NCG"),
                        dict(source_record_pointer="/pdf/page/19/line/5/slot/2")):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.match["source_record"] = dict(row, **changes)
                self.plan(store)

    def test_uncertain_column_evidence_stays_out(self):
        self.column_fixture()

        def admitted():
            rows = docs.Catalogue(self.cat, self.pin).records("race")
            return [r["raw_record"]["bib"] for r in rows.values()]

        with patch.object(docs, "_REVIEWED_COLUMN_LINES", {"0" * 64: {19: (4, 5, 6)}}):
            self.assertEqual(admitted(), ["99"])
        for target, index, replacement in (
            (self.right, 0, ""), (self.left, 1, "Heat7"), (self.whole, 1, "Heat7 Heat3"),
            (self.left, 0, "NCG男子10000m"), (self.whole, 2, self.left[2]),
        ):
            with self.subTest(replacement=replacement):
                original, target[index] = target[index], replacement
                self.assertEqual(admitted(), ["99"])
                target[index] = original
        original = self.right[2]
        for old, new in (("次郎", "別人"), ("例大学", "他大学"), ("43", "45"),
                         ("28:02.00", "28:02.01"), ("2 2", "2 3"), ("2 2", "5 2")):
            with self.subTest(field=old):
                self.right[2] = original.replace(old, new)
                self.assertEqual(admitted(), ["42", "44", "99"])
        self.right[2] = original
        self.left.append(original)
        self.assertEqual(admitted(), ["42", "44", "99"])


if __name__ == "__main__":
    unittest.main()
