"""Offline synthetic review receipts. No social account or real result is used."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import performance_documents as docs
import performance_import as imp
import ordinary_identity as oi


def save(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")
    return imp.filehash(path)


class OfficialSheetTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        self.original = folder / "private-photo.png"
        # Signature stub: trust comes from independent review of the exact bytes.
        self.original.write_bytes(b"\x89PNG\r\n\x1a\nsynthetic")
        self.rows = folder / "private-photo.png.rows.json"
        self.row = dict(row=8, status="FINISHED", name="試験 一郎", team="例大学", time="14:03.78")
        self.pin = folder / "approvals.json"
        approved = patch.object(docs, "OFFICIAL_X", self.pin)
        approved.start()
        self.addCleanup(approved.stop)
        self.meta = dict(kind="x-image", layout="x-photo-2", pages=[], event="5000m", meet_id="example",
                         meet_name="Example Meet", date="2026-10-24", sha256=imp.filehash(self.original),
                         url="https://x.com/ExampleRace/status/123456")
        self.catalog = folder / "catalogue.json"
        self.review()
        self.registry = dict(athletes=[dict(id="a", name="試験 一郎")],
                             universities=[dict(id="u", name="例大学")],
                             document_history={"a": [dict(university_id="u", date="2026-12-01")]},
                             document_aliases={}, ordinary_match_profiles={})

    def review(self, **overrides):
        proof = dict(entry=self.meta, publisher="organizer", school=None,
                     account_source="https://example.org/rules.pdf",
                     rows_sha256=save(self.rows, [self.row]))
        save(self.pin, [dict(proof, **overrides)])

    def read(self, **changes):
        entry = dict(self.meta, path=self.original.name)
        digest = save(self.catalog, {"a": dict(entry, **changes)})
        records = docs.Catalogue(self.catalog, digest).records("a")
        result, = records.values()
        return result

    def batch(self):
        row = self.read()
        decision = oi.OrdinaryIdentities(self.registry, [row]).decision(row)
        return dict(rule_version=oi.VERSION, records=[dict(decision, source_record=row)])

    def plan(self, batch, store=None, key="new"):
        return imp.plan(store or imp.empty(), batch, self.registry, key, catalog=self.catalog,
                        catalog_sha256=imp.filehash(self.catalog))

    def test_official_image_date_only_and_replay(self):
        batch = self.batch()
        store, report = self.plan(batch)
        self.assertEqual(report["inserted"], 1)
        result, = store["results"]
        self.assertEqual((result["date"], result["timeMilliseconds"], result["precision"]),
                         ("2026-10-24", 843780, "centisecond"))
        self.assertIsNone(result["heat"])
        self.assertEqual(result["source"]["pointer"], "/image/photo/2/row/8")
        self.assertNotIn("private-photo", json.dumps(result))
        self.assertEqual(self.plan(batch, store)[0], store)

    def test_publisher_proof_and_approved_school(self):
        self.review(publisher="team", school="例大学")
        self.assertEqual(self.read()["school_name_original"], "例大学")
        for overrides in [dict(publisher="team", school="他大学"), dict(publisher="fan"),
                          dict(account_source="https://x.com/ExampleRace")]:
            self.review(**overrides)
            with self.assertRaises(ValueError):
                self.read()

    def test_supplement_is_bound_to_one_image_and_preserves_prior_transcript(self):
        extra = dict(self.row, row=12, name="試験 二郎", time="14:07.03")
        digest = save(self.rows, [extra])
        self.review(supplement_sha256=digest)
        old = self.read()
        save(self.rows, [extra])
        new = self.read()
        self.assertNotEqual(docs.record_id(old), docs.record_id(new))
        with self.assertRaises(ValueError):
            self.read(layout="x-photo-3")
        for invalid in ([extra, self.row], [dict(extra, row=13)], [dict(extra, time="14:05.30")]):
            save(self.rows, invalid)
            with self.assertRaisesRegex(ValueError, "transcript"):
                self.read()
        save(self.rows, [self.row])
        self.assertEqual(self.read(), old)

    def test_invalid_supplement_cannot_extend_approval(self):
        for invalid in (None, "", 1, "g" * 64, "1" * 63, save(self.rows, [self.row])):
            self.review(supplement_sha256=invalid)
            with self.assertRaisesRegex(ValueError, "Invalid X review"):
                self.read()

    def test_account_original_image_and_partition_are_bound(self):
        for change in [dict(url="https://x.com/Copy/status/123456"), dict(layout="x-photo-1"),
                       dict(url=self.meta["url"] + "?t=value"), dict(event="10000m"),
                       dict(date="2026-10-25"), dict(meet_id="unrelated"),
                       dict(kind="html", layout="jaic", url="https://example.org/relabelled")]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.read(**change)
        self.original.write_bytes(b"edited")
        with self.assertRaisesRegex(ValueError, "Source hash"):
            self.read()

    def test_ordinary_url_cannot_substitute_for_review(self):
        save(self.pin, [])
        with self.assertRaises(ValueError):
            self.read()
        for domain in ("x.com", "mobile.twitter.com", "pbs.twimg.com", "t.co"):
            with self.assertRaises(ValueError):
                self.read(url="https://" + domain + "/post", kind="html", layout="jaic")

    def test_transcript_cannot_be_changed_or_select_nonfinish(self):
        batch = self.batch()
        save(self.rows, [dict(self.row, time="14:03.79")])
        with self.assertRaisesRegex(ValueError, "transcript"):
            self.plan(batch)
        for status in ("PM", "DNS", "DNF", "OP", "OPN", "PENDING"):
            self.row.update(status=status)
            self.review()
            with self.assertRaises(ValueError):
                self.read()

    def test_no_missing_date_no_invented_clock_no_missing_mark(self):
        for day in ("", "20261024", "2026-10-24T17:00", "2026-02-30", "2026-W43-6"):
            self.meta.update(date=day)
            self.review()
            with self.assertRaises(ValueError):
                self.read()
        self.meta.update(date="2026-10-24")
        self.row.pop("time")
        self.review()
        with self.assertRaises(ValueError):
            self.read()

    def test_new_batches_cannot_choose_legacy_or_mix_versions(self):
        batch = self.batch()
        for version in ("5.3.1-name-university-v1", "university-results-v2", "other"):
            with self.assertRaisesRegex(ValueError, "New ordinary"):
                self.plan(dict(batch, rule_version=version))
        batch["records"][0]["rule_version"] = "university-results-v2"
        with self.assertRaisesRegex(ValueError, "New ordinary"):
            self.plan(batch)

    def test_same_day_conflict_even_without_start_time(self):
        batch = self.batch()
        store, _ = self.plan(batch)
        self.original.write_bytes(b"\xff\xd8\xffanother")
        self.meta.update(sha256=imp.filehash(self.original), meet_id="another")
        self.row.update(time="14:05.00")
        self.review()
        with self.assertRaisesRegex(ValueError, "same-day"):
            self.plan(self.batch(), store, "another")
