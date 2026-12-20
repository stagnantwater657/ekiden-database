"""Offline whole-day checks through the ordinary preview and verified importer."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from performance_bulk_identity_test import DAY, NAME, TEAM, bulk, docs, imp
import ordinary_identity as oi


class OrdinaryHeatTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.catalog = self.folder / "catalog.json"
        self.entries, self.reviews = {}, []
        pin = patch.object(docs, "OFFICIAL_X", self.folder / "approved.json")
        pin.start()
        self.addCleanup(pin.stop)
        self.registry = dict(athletes=[dict(id="a", name=NAME)], universities=[dict(id="east", name=TEAM)],
                             document_aliases={}, document_history={"a": [dict(university_id="east", date=DAY)]})

    def sheet(self, *results, meet="meet", publisher="organizer"):
        """Pin the exact image stub, transcript and publication metadata in a private fixture."""
        index = len(self.entries) + 1
        key = f"sheet-{index}"
        photo = self.folder / (key + ".jpg")
        photo.write_bytes(b"\xff\xd8\xff" + key.encode())
        transcript = self.folder / (photo.name + ".rows.json")
        rows = [dict(row=i, name=NAME, team=TEAM, status="FINISHED", **result)
                for i, result in enumerate(results, 1)]
        transcript.write_text(json.dumps(rows), encoding="utf-8")
        meta = dict(kind="x-image", layout="x-photo-1", pages=[], event="5000m", meet_id=meet,
                    meet_name="Example meet", date=DAY, sha256=imp.filehash(photo),
                    url=f"https://x.com/ExampleRace/status/{index}")
        self.reviews.append(dict(entry=meta, publisher=publisher, school=TEAM if publisher == "team" else None,
                                 account_source="https://example.org/", rows_sha256=imp.filehash(transcript)))
        docs.OFFICIAL_X.write_text(json.dumps(self.reviews), encoding="utf-8")
        self.entries[key] = dict(meta, path=photo.name)
        self.catalog.write_text(json.dumps(self.entries), encoding="utf-8")
        self.options = dict(catalog=self.catalog, catalog_sha256=imp.filehash(self.catalog))
        return list(docs.Catalogue(self.catalog, self.options["catalog_sha256"]).records(key).values())

    def batch(self, *rows, legacy=False):
        policy = bulk.BulkIdentities if legacy else oi.OrdinaryIdentities
        identities = policy(self.registry, rows)
        return dict(rule_version=bulk.VERSION if legacy else oi.VERSION,
                    records=[dict(identities.decision(row), source_record=row) for row in rows])

    def plan(self, batch, store=None, key="first"):
        return imp.plan(store or imp.empty(), batch, self.registry, key, **self.options)

    def test_two_documents_variants_and_exact_replay_keep_both_originals(self):
        a, = self.sheet(dict(heat=11, time="14:01.23"))
        b, = self.sheet(dict(heat=1, time="14:02.45", variant="NCG"))
        rows = {"slow": b, "fast": a}
        ready, held = oi.OrdinaryIdentities(self.registry).screen(rows, [])
        self.assertEqual((list(ready), held), (list(rows), {}))
        batch = self.batch(b, a)
        before = copy.deepcopy(batch)
        store, report = self.plan(batch)
        self.assertEqual((report["inserted"], report["duplicates"]), (2, 0))
        results = store["results"]
        self.assertEqual([(r["heat"], r["variant"], r["timeOriginal"]) for r in results],
                         [(1, "NCG", "14:02.45"), (11, "regular", "14:01.23")])
        self.assertEqual([(r["source"]["sha256"], r["source"]["pointer"]) for r in results],
                         [bulk.source_key(b), bulk.source_key(a)])
        replay, report = self.plan(batch, store)
        self.assertEqual((replay, report["inserted"], report["duplicates"]), (store, 0, 2))
        self.assertEqual(before, batch)
        self.assertEqual(oi.OrdinaryIdentities(self.registry).screen(rows, results)[1],
                         {"slow": "DUPLICATE_ORIGIN", "fast": "DUPLICATE_ORIGIN"})
        changed = copy.deepcopy(batch)
        changed["records"][0]["source_record"]["heat"] = 3
        with self.assertRaisesRegex(ValueError, "Batch ID content"):
            self.plan(changed, store)
        with self.assertRaisesRegex(ValueError, "Document evidence"):
            self.plan(changed, store, "other")

    def test_pending_card_is_registered_once_for_both_heats(self):
        rows = self.sheet(dict(heat=2, time="14:02.05"), dict(heat=1, time="14:10.02"))
        self.registry.update(athletes=[], document_history={})
        pending = oi.OrdinaryIdentities(self.registry)
        self.assertEqual(pending.screen(dict(enumerate(rows)), []), ({0: None, 1: None}, {}))
        card, _ = bulk.registration(rows[0], DAY, imp.digest)
        self.registry.update(athletes=[card], registration_rows={card["id"]: bulk.source_key(rows[0])})
        batch = self.batch(*rows)
        store, _ = self.plan(batch)
        self.assertEqual([r["athleteId"] for r in store["results"]], [card["id"], card["id"]])
        self.assertEqual(self.plan(batch, store)[0], store)

    def test_incremental_import_checks_all_stored_heats_and_exact_duplicates(self):
        a, b, c = self.sheet(dict(heat=2, time="14:02.05"), dict(heat=1, time="14:10.02"),
                             dict(heat=3, time="14:22.52"))
        first, _ = self.plan(self.batch(a))
        ready, held = oi.OrdinaryIdentities(self.registry).screen({"a": a, "b": b}, first["results"])
        self.assertEqual((list(ready), held), (["b"], {"a": "DUPLICATE_ORIGIN"}))
        batch = self.batch(a, b, b)
        second, report = self.plan(batch, first, "second")
        self.assertEqual((report["inserted"], report["duplicates"]), (1, 2))
        self.assertEqual(self.plan(batch, second, "second")[0], second)
        third, report = self.plan(self.batch(c), second, "third")
        self.assertEqual((len(third["results"]), report["inserted"]), (3, 1))
        self.assertEqual(self.plan(self.batch(a), third)[0], third)
        for change in (dict(heat=None), dict(heat=3, round="other"), dict(status="PM"),
                       dict(universityId="west"), dict(meetId="other")):
            with self.subTest(change=change):
                bad = copy.deepcopy(second)
                bad["results"][0].update(change)
                with self.assertRaisesRegex(ValueError, "same-day"):
                    self.plan(self.batch(c), bad, "third")

    def test_conflicts_hold_all_affected_rows_in_either_import_order(self):
        a, = self.sheet(dict(heat=2, time="14:02.05"))
        for options, other in [
            ({}, dict(heat=2, time="14:05.11", round="final")),
            ({}, dict(heat=1, time="14:02.050")),
            ({}, dict(time="14:05.11")),
            (dict(meet="other"), dict(heat=1, time="14:05.11")),
            (dict(publisher="team"), dict(heat=1, time="14:05.11")),
        ]:
            b, = self.sheet(other, **options)
            for x, y in ((a, b), (b, a)):
                with self.subTest(options=options, other=other, first=x["source_entry"]):
                    ids = oi.OrdinaryIdentities(self.registry)
                    self.assertEqual(ids.screen({"a": x, "b": y}, []), ({}, {"a": "SAME_DAY", "b": "SAME_DAY"}))
                    with self.assertRaises(ValueError):
                        self.plan(self.batch(x, y))
                    store, _ = self.plan(self.batch(x))
                    self.assertEqual(ids.screen({"y": y}, store["results"]), ({}, {"y": "SAME_DAY"}))
                    with self.assertRaises(ValueError):
                        self.plan(self.batch(y), store, "second")

    def test_unproven_heat_or_duplicate_origin_cannot_break_a_tie(self):
        a, b = self.sheet(dict(heat=2, time="14:02.05"), dict(heat=1, time="14:10.02"))
        ids = oi.OrdinaryIdentities(self.registry)
        for heat in (None, 0, -1, "1", True, 3):
            with self.subTest(heat=heat):
                self.assertEqual(ids.screen({"a": a, "b": dict(b, heat=heat)}, [])[1],
                                 {"a": "SAME_DAY", "b": "SAME_DAY"})
        relabelled = dict(b, source_record_pointer=a["source_record_pointer"])
        self.assertEqual(ids.screen({"a": a, "b": relabelled}, [])[1],
                         {"a": "DUPLICATE_ORIGIN", "b": "DUPLICATE_ORIGIN"})

    def test_new_batch_enforces_inclusive_finish_limits(self):
        for event, limit in (("5000m", 1_020_000), ("5km", 1_020_000),
                             ("half-marathon", 4_500_000), ("marathon", 10_800_000)):
            with self.subTest(event=event):
                self.assertFalse(oi.exceeds_finish_limit(event, limit))
                self.assertTrue(oi.exceeds_finish_limit(event, limit + 1))
        self.assertFalse(oi.exceeds_finish_limit("10000m", 2_099_999))
        self.assertTrue(oi.exceeds_finish_limit("10000m", 2_100_000))
        self.assertTrue(oi.exceeds_finish_limit("10000m", 2_100_001))
        self.assertFalse(oi.exceeds_finish_limit("10km", 2_400_000))
        self.assertFalse(oi.exceeds_finish_limit("5000m", None))
        exact, slow = self.sheet(dict(heat=1, time="17:00.00"), dict(heat=2, time="17:00.01"))
        ids = oi.OrdinaryIdentities(self.registry)
        ready, held = ids.screen({"exact": exact, "slow": slow}, [])
        self.assertEqual((list(ready), held), (["exact"], {"slow": "FINISH_TIME_LIMIT"}))
        _, report = self.plan(self.batch(exact))
        self.assertEqual(report["inserted"], 1)
        with self.assertRaisesRegex(ValueError, "FINISH_TIME_LIMIT"):
            self.plan(self.batch(slow), key="slow")
        with patch.object(oi, "MAX_FINISH_MILLISECONDS", {}):
            archived, _ = self.plan(self.batch(slow), key="old")
        copy_store, report = self.plan(self.batch(slow), archived, "old")
        self.assertEqual((copy_store, report["duplicates"]), (archived, 1))

    def test_slower_organizer_result_cannot_be_replaced_to_pass_cutoff(self):
        host, = self.sheet(dict(heat=1, time="17:01.00"))
        team, = self.sheet(dict(heat=1, time="16:59.00"), publisher="team")
        ids = oi.OrdinaryIdentities(self.registry)
        self.assertEqual(ids.screen({"host": host, "team": team}, []),
                         ({}, {"host": "FINISH_TIME_LIMIT", "team": "ORGANIZER_PREFERRED"}))

    def test_cutoff_preserves_ambiguous_organizer_conflict_without_heat(self):
        host, = self.sheet(dict(time="17:01.00"))
        team, = self.sheet(dict(time="16:59.00"), publisher="team")
        ids = oi.OrdinaryIdentities(self.registry)
        self.assertEqual(ids.screen({"host": host, "team": team}, []),
                         ({}, {"host": "FINISH_TIME_LIMIT", "team": "SAME_DAY"}))

    def test_flagged_host_row_cannot_displace_an_eligible_team_result(self):
        host, = self.sheet(dict(heat=2, time="14:02.05", bib="PM"))
        team, = self.sheet(dict(heat=2, time="14:02.08"), publisher="team")
        ready, held = oi.OrdinaryIdentities(self.registry).screen({"host": host, "team": team}, [])
        self.assertEqual((list(ready), held), (["team"], {"host": "INVALID_FINISH"}))

    def test_status_annotations_and_identity_conflicts_cannot_bypass_preview(self):
        good, = self.sheet(dict(heat=2, time="14:02.05"))
        ids = oi.OrdinaryIdentities(self.registry)
        for marker in ("PM", "ＰＭ", "OP", "OPN", "参考", "非公認", "ペースメーカー"):
            with self.subTest(marker=marker):
                flagged, = self.sheet(dict(heat=1, time="14:10.08", bib=marker))
                self.assertEqual(ids.screen({"flag": flagged}, []), ({}, {"flag": "INVALID_FINISH"}))
                self.assertEqual(list(ids.screen({"flag": flagged, "ok": good}, [])[0]), ["ok"])
                with self.assertRaises(ValueError):
                    self.plan(self.batch(flagged))
                with self.assertRaises(ValueError):
                    self.plan(self.batch(good, flagged))
        for change in (dict(status="DNF"), dict(valid_finish=False), dict(parse_errors=["uncertain"]),
                       dict(counter_evidence=["conflict"]), dict(raw_record=dict(good["raw_record"], Comment="PM"))):
            self.assertFalse(ids.screen({"suspect": dict(good, **change)}, [])[0])
        batch = self.batch(good)
        self.registry["athletes"].append(dict(id="b", name=NAME))
        self.registry["document_history"]["b"] = [dict(university_id="east", date=DAY)]
        with self.assertRaisesRegex(ValueError, "identity"):
            self.plan(batch)

    def test_v2_stays_strict_and_replays_after_current_rule_backfill(self):
        a, b = self.sheet(dict(heat=1, time="14:02.05"), dict(heat=2, time="14:10.02"))
        old = bulk.BulkIdentities(self.registry)
        self.assertEqual(old.screen({"a": a, "b": b}, [])[1], {"a": "SAME_DAY", "b": "SAME_DAY"})
        with self.assertRaisesRegex(ValueError, "same-day"):
            imp._reconstruct(imp.empty(), self.batch(a, b, legacy=True), self.registry, "old", **self.options)
        batch = self.batch(a, legacy=True)
        original, _ = imp._reconstruct(imp.empty(), batch, self.registry, "old", **self.options)
        updated, _ = self.plan(self.batch(b), original, "new")
        self.assertEqual(self.plan(batch, updated, "old")[0], updated)
        with self.assertRaisesRegex(ValueError, "New ordinary"):
            self.plan(batch, updated, "another")


if __name__ == "__main__":
    unittest.main()
