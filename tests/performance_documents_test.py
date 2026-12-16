"""Exercise the real document gate in a synthetic repository, never the live store."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import performance_documents as docs
import performance_import as imp
from identity_matching import VERSION


def simple_pdf():
    stream = b"BT /F 12 Tf 15 45 Td (14:31.78) Tj ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 250 100] /Contents 4 0 R "
        b"/Resources << /Font << /F 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    data = b"%PDF-1.4\n"
    offsets = [b"0000000000 65535 f \n"]
    for i, obj in enumerate(objects, 1):
        offsets.append(b"%010d 00000 n \n" % len(data))
        data += b"%d 0 obj\n" % i + obj + b"\nendobj\n"
    return (data + b"xref\n0 6\n" + b"".join(offsets) +
            b"trailer\n<< /Root 1 0 R /Size 6 >>\nstartxref\n%d\n%%%%EOF\n" % len(data))


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf8")


class DocumentTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = root = Path(tmp.name)
        self.original = root / "private-leaf.html"
        title = "男子 ５０００ｍ タイムレース２組"
        self.original.write_bytes((
            f"<title>{title}</title><h1>{title}</h1>"
            "<table><tr><th>順位</th><th>ORD.</th><th>Bib</th><th>氏名</th>"
            "<th>所属</th><th>記録</th><th>コメント</th></tr>"
            "<tr><td>1</td><td>1</td><td>7</td><td>試験 一郎(2)<br>ヨミ</td>"
            "<td>試験大<br>東京</td><td>15:31.55</td><td>PB</td></tr></table>"
        ).encode())
        self.entry = dict(kind="html", event="5000m", layout="jaic", pages=[],
                          meet_id="fixture", meet_name="Fixture", date="2026-08-15",
                          sha256=imp.filehash(self.original), path=self.original.name,
                          url="https://example.org/race?gid=meet1")
        self.cat = root / "catalogue.json"
        save(self.cat, {"A": self.entry})
        self.pin = imp.filehash(self.cat)
        self.row, = docs.Catalogue(self.cat, self.pin).records("A").values()
        self.store = root / "data/performances/results.json"
        save(self.store, imp.empty())
        save(root / "data/manifest.json", [])
        reg = root / "data/registry"
        save(reg / "entities.json", dict(athletes=[dict(id="a", name="試験 一郎")],
             teams=[], universities=[dict(id="u", name="試験大学")], sources=[]))
        save(reg / "athlete-merges.json", dict(schemaVersion=1, groups=[]))
        save(reg / "ordinary-athletes.json", dict(athletes=[], sources=[]))
        save(reg / "university-rosters.json", dict(profiles=[dict(athleteId="a",
             identitySources=[dict(universityId="u", retrievedAt="2026-01-01", sourceId="s")])]))
        save(root / "data/presentation/athlete-profiles.json", dict(profiles=[]))
        save(root / "scripts/identity-school-aliases.json", dict(aliases={}))
        self.reg = imp.load_document_registry(root)
        self.match = dict(docs.DocumentIdentities(self.reg).decision(self.row),
                          registered_name="試験 一郎", source_record=self.row)
        self.manifest = dict(rule_version=VERSION, records=[self.match])
        self.batch = root / "approved.json"
        save(self.batch, self.manifest)

    def plan(self, store=None, **kwargs):
        # Seed legacy fixtures in memory. Replays use the public import gate.
        build = imp.plan if store and store["batches"] else imp._reconstruct
        return build(store or imp.empty(), self.manifest, self.reg, "test",
                        catalog=self.cat, catalog_sha256=self.pin, **kwargs)

    def competition(self):
        history = self.reg["document_history"]["a"]
        history[0]["date"] = "2026-12-01"
        pointer = ("f" * 64, "/html/table/2/row/3")
        history.append(dict(university_id="u", date="2026-10-01", source_record_id="other",
                            source_row=pointer))
        proof = ("performance-test", "u", "2026-10-01", "試験 一郎", pointer, "another")
        self.reg["competition_evidence"] = ({("a", "other"): proof}, set())
        return proof

    def test_result_backed_identity_is_reverified(self):
        self.competition()
        self.match.update(docs.DocumentIdentities(self.reg).decision(self.row))
        result = self.plan()[0]["results"][0]["identity"]
        self.assertEqual(result["supportRecordId"], "performance-test")
        self.assertEqual(result["marker"], "AUTO_MATCHED_RACE_DAY_RESULT")
        self.match["support_record_id"] = "forged"
        with self.assertRaises(ValueError):
            self.plan()

    def test_no_self_support_or_conflicting_meets(self):
        proof = self.competition()
        anchors, unresolved = self.reg["competition_evidence"]
        for index, value in [(1, "v"), (2, "2027-01-01"),
                             (3, "別人"), (4, (self.entry["sha256"], "/row")),
                             (5, self.row["race_id"])]:
            with self.subTest(index=index, value=value):
                altered = list(proof)
                altered[index] = value
                anchors[("a", "other")] = altered
                self.reg["document_history"]["a"][-1].update(date=altered[2], source_row=altered[4])
                self.assertIsNone(docs.DocumentIdentities(self.reg).decision(self.row))
        self.competition()
        self.reg["competition_evidence"][1].add("a")
        self.assertIsNone(docs.DocumentIdentities(self.reg).decision(self.row))

    def test_same_day_identity_does_not_override_conflicting_finish(self):
        self.competition()
        self.reg["document_history"]["a"][-1]["date"] = self.row["race_date"]
        decision = docs.DocumentIdentities(self.reg).decision(self.row)
        self.assertEqual(decision["audit_marker"], "AUTO_MATCHED_NAME_UNIVERSITY")
        store, _ = self.plan()
        store["results"][0].update(id="other", meetId="other-meet", timeMilliseconds=940000,
                                   timeOriginal="15:40.00")
        store["batches"] = []
        with self.assertRaisesRegex(ValueError, "Conflicting same-day"):
            self.plan(store)

    def test_single_conflicting_source_row_stays_held(self):
        from unittest.mock import patch
        import race_day_identity
        with patch.object(race_day_identity, "REVIEW_HOLDS", {docs.record_id(self.row)}):
            self.assertIsNone(docs.DocumentIdentities(self.reg).decision(self.row))

    def test_real_pdf_bytes_pages_and_precision(self):
        pdf = simple_pdf()
        self.assertEqual(docs.pdf_text(pdf, [1]), {1: "14:31.78"})
        for data, pages in [(pdf, [2]), (b"html", [1])]:
            with self.assertRaises(ValueError):
                docs.pdf_text(data, pages)
        self.assertEqual(docs.mark("1:08:02", "half-marathon"), (4082000, "second"))
        self.assertEqual(docs.mark("14:55.9", "5000m"), (895900, "decisecond"))

    def test_hash_and_location_bound_without_local_path(self):
        store, report = self.plan()
        self.assertEqual(report["inserted"], 1)
        r, = store["results"]
        self.assertEqual(r["timeMilliseconds"], 931550)
        self.assertEqual(r["source"]["pointer"], "/html/table/1/row/2")
        self.assertEqual(r["source"]["sha256"], self.entry["sha256"])
        self.assertNotIn("private-leaf", json.dumps(store))
        self.assertEqual(self.plan(store)[1]["duplicates"], 1)

    def test_no_source_bypass(self):
        with self.assertRaises(ValueError):
            self.plan(verify_sources=False)
        with self.assertRaises(ValueError):
            imp.plan(imp.empty(), self.manifest, self.reg, "test")
        self.original.write_bytes(self.original.read_bytes() + b"\n")
        with self.assertRaisesRegex(ValueError, "Source hash"):
            self.plan()

    def test_catalogue_drift_and_duplicate_keys(self):
        save(self.cat, {"A": dict(self.entry, date="2026-08-16")})
        with self.assertRaisesRegex(ValueError, "Catalogue digest"):
            self.plan()
        self.cat.write_bytes(b'{"A": {}, "A": {}}')
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            docs.Catalogue(self.cat, imp.filehash(self.cat))

    def test_edited_evidence(self):
        for field, value in dict(source_record_pointer="/html/table/1/row/3", rank=True,
                                 race_date="2026-08-16", source_id="bogus", heat=3,
                                 finish_time="15:31.56", raw_record={}, extra="private",
                                 school_name_original="別大", source_format="v0").items():
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.match["source_record"] = dict(self.row, **{field: value})
                self.plan()

    def test_reject_stale_unapproved_or_forged_matches(self):
        for field, value in dict(registered_name="別人", athlete_id="other", university_id="v",
                                 record_id="reused", status="HUMAN_APPROVED", counter_evidence=["x"],
                                 historical_approval={"path": "/private"}, audit_marker="overridden",
                                 rule_version="legacy", review_required=True).items():
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.manifest["records"] = [dict(self.match, **{field: value})]
                self.plan()

    def test_future_only_affiliation_and_homonyms(self):
        self.reg["document_history"]["a"][0]["date"] = "2026-12-01"
        with self.assertRaises(ValueError):
            self.plan()
        self.reg["document_history"]["a"][0]["date"] = "2026-01-01"
        self.reg["athletes"].append({"id": "b", "name": "試験 一郎"})
        with self.assertRaises(ValueError):
            self.plan()

    def ordinary_registration(self):
        reg = self.root / "data/registry"
        base = imp.load(reg / "entities.json")
        save(reg / "ordinary-athletes.json", dict(athletes=base["athletes"], sources=[]))
        save(reg / "entities.json", dict(base, athletes=[]))
        save(reg / "university-rosters.json", dict(profiles=[]))
        self.reg = imp.load_document_registry(self.root)
        self.match.update(docs.DocumentIdentities(self.reg).decision(self.row))
        self.assertEqual(self.match["audit_marker"], "AUTO_MATCHED_UNIQUE_REGISTERED_NAME")
        save(self.batch, self.manifest)

    def test_ordinary_replay_rechecks_source_and_identity(self):
        self.ordinary_registration()
        args = ["performance_import.py", "--repo", self.root, "--input", self.batch,
                "--batch", "test", "--backup", self.root / "receipt.json", "--write",
                "--input-sha256", imp.filehash(self.batch)]
        self.cli(*args, ok=False)
        self.assertEqual(imp.load(self.store), imp.empty())
        seeded, report = self.plan()
        self.assertEqual(report["inserted"], 1)
        save(self.store, seeded)
        before = self.store.read_bytes()
        retry = self.cli(*args)
        self.assertEqual((retry["inserted"], retry["duplicates"], retry["written"]), (0, 1, False))
        store = imp.load(self.store)
        self.reg = imp.load_document_registry(self.root)
        original = copy.deepcopy(self.reg)
        self.assertEqual(self.plan(store)[0], store)
        self.assertEqual(self.reg, original)
        with self.assertRaisesRegex(ValueError, "Document identity"):
            imp._reconstruct(store, self.manifest, self.reg, "other", catalog=self.cat, catalog_sha256=self.pin)
        self.reg["athletes"].append({"id": "b", "name": "試験 一郎"})
        with self.assertRaisesRegex(ValueError, "Document identity"):
            self.plan(store)
        self.reg = original
        self.original.write_bytes(self.original.read_bytes() + b"\n")
        with self.assertRaisesRegex(ValueError, "Source hash"):
            self.plan(store)
        self.assertEqual(self.store.read_bytes(), before)

    def test_ordinary_replay_rejects_drift_and_preserves_other_evidence(self):
        self.ordinary_registration()
        store, _ = self.plan()
        save(self.store, store)
        self.reg = imp.load_document_registry(self.root)
        for field, value in dict(inputHash="0" * 64, recordIds=[], ruleVersion="old").items():
            changed = copy.deepcopy(store)
            changed["batches"][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.plan(changed)
        changed = copy.deepcopy(store)
        changed["batches"].append(dict(changed["batches"][0], id="other"))
        with self.assertRaisesRegex(ValueError, "provenance"):
            self.plan(changed)
        changed = copy.deepcopy(store)
        changed["results"][0]["rank"] = True  # Python otherwise equates True with 1.
        with self.assertRaisesRegex(ValueError, "Duplicate conflict"):
            self.plan(changed)
        self.reg["document_history"]["a"].append(dict(university_id="u", date="2026-01-01"))
        with self.assertRaisesRegex(ValueError, "Document identity"):
            self.plan(store)

    def test_only_exact_academic_units_expand_in_ordinary_context(self):
        from identity_matching import Matcher
        fixture = {"universities": [{"id": "a", "name": "甲大学"}, {"id": "b", "name": "乙大学"}],
                   "athletes": []}
        self.assertIsNone(Matcher(fixture, {}).university("学連・甲大"))
        live = dict(fixture, ordinary_match_profiles=[])
        matcher = Matcher(live, {})
        for label in ("学連・甲大学", "甲大学大学院", "甲大医学部", "甲大学二部", "学連・甲大Ⅱ部"):
            self.assertEqual(matcher.university(label), "a")
        for bad in ("甲大同好会", "学連・甲大学附属高校", "甲大学医学部附属病院", "甲大学陸上部",
                    "甲大学陸上部OB", "甲大二部クラブ", "甲大○○分校", "学連・不明大"):
            self.assertIsNone(matcher.university(bad))
        ambiguous = Matcher(live, {}, {"学連・甲大": "b"})
        self.assertIsNone(ambiguous.university("学連・甲大"))

    def registered_card(self):
        self.ordinary_registration()
        origin = ("f" * 64, "/html/table/3/row/1")
        self.reg.update(document_aliases={"試験大": "u"}, document_cards={"a": ("u", origin)})
        self.reg["document_history"] = {"a": [dict(source_row=origin, source_record_id="other",
                                                    university_id="u", date="2026-12-31")]}
        return docs.DocumentIdentities(self.reg).decision(self.row)

    def test_race_day_matches_exact_basic_card_not_a_future_roster(self):
        decision = self.registered_card()
        self.assertEqual(decision["audit_marker"], "AUTO_MATCHED_RACE_DAY_CARD")
        self.match.update(decision)
        store, report = self.plan()
        self.assertEqual(report["inserted"], 1)
        self.assertEqual(store["results"][0]["observedAffiliation"], "試験大")
        self.reg["ordinary_match_profiles"] = ["a"]
        with self.assertRaisesRegex(ValueError, "Document identity"):
            self.plan()

    def test_race_day_requires_exact_card_anchor_and_approved_affiliation(self):
        self.registered_card()
        decision = lambda reg: docs.DocumentIdentities(reg).decision(self.row)
        for changes in (dict(document_cards={}),
                        dict(document_aliases={"試験大": "v"},
                             universities=[dict(id="u", name="試験大学"), dict(id="v", name="別大学")]),
                        dict(document_cards={"a": ("v", ("f" * 64, "/html/table/3/row/1"))}),
                        dict(athletes=[dict(id="a", name="試験一朗", aliases=["試験一郎"])]),
                        dict(athletes=self.reg["athletes"] + [dict(id="b", name="試験一郎")])):
            with self.subTest(changes=changes):
                self.assertIsNone(decision(dict(self.reg, **changes)))
        self.assertIsNone(docs.DocumentIdentities(self.reg).decision(dict(self.row, counter_evidence=["conflict"])))

    def test_race_day_rejects_cross_school_roster_and_self_evidence(self):
        self.registered_card()
        for bad in (dict(university_id="v", source_record_id="other2", source_row=("a", "/x")),
                    dict(university_id="u", source_id="roster"),
                    dict(university_id="u", source_record_id="self",
                         source_row=(self.row["source_file_sha256"], self.row["source_record_pointer"]))):
            reg = copy.deepcopy(self.reg)
            reg["document_history"]["a"].append(dict(bad, date="2026-12-31"))
            self.assertIsNone(docs.DocumentIdentities(reg).decision(self.row))

    def test_registration_replay_after_an_alias_backfill(self):
        self.ordinary_registration()
        store, _ = self.plan()
        first = store["results"][0]
        origin = first["source"]["sha256"], first["source"]["pointer"]
        source = dict(id="ordinary-identity-" + imp.digest(origin)[:16], revision=origin[0], locator=origin[1])
        cards = self.root / "data/registry/ordinary-athletes.json"
        data = imp.load(cards)
        data["sources"].append(source)
        data["athletes"][0]["sourceId"] = source["id"]
        save(cards, data)
        later = copy.deepcopy(first)
        later["source"].update(sha256="f" * 64, id="document-" + "f" * 64)
        later["id"] = "performance-" + imp.digest([later["source"]["id"], origin[1]])[:24]
        later["identity"].update(marker="AUTO_MATCHED_RACE_DAY_CARD",
                                 sourceRecordId=docs.record_id(dict(self.row, source_id=later["source"]["id"])))
        later["date"] = "2026-01-01"
        store["results"].append(later)
        store["batches"].append(dict(store["batches"][0], id="later", recordIds=[later["id"]]))
        save(self.store, store)
        self.reg = imp.load_document_registry(self.root)
        self.assertEqual(self.plan(store)[0], store)
        for bad in ("v", None):
            changed = copy.deepcopy(store)
            changed["results"][-1]["universityId"] = bad
            save(self.store, changed)
            self.reg = imp.load_document_registry(self.root)
            with self.assertRaisesRegex(ValueError, "Document identity"):
                self.plan(changed)

    def test_reviewed_identity_replays_both_sides_of_the_boundary(self):
        import ordinary_identity as oi
        from reviewed_identity import reviewed_context
        old = dict(self.reg['athletes'][0], sourceId='old')
        primary = dict(id='p', name='試験 壱郎')
        history = {a['id']: [dict(university_id='u', date='2026-01-01')] for a in (old, primary)}
        original = dict(self.reg, athletes=[old, primary], document_history=history)
        group = dict(primaryId='p', name=primary['name'], universityId='u', retired=[dict(old, reuse=True)])
        rules = dict(reviewedAfterBatch='old', reviewedGroups=[group])

        def batch(registry, row):
            decision = oi.OrdinaryIdentities(registry).decision(row)
            return dict(rule_version=oi.VERSION, records=[dict(decision, source_record=row)])

        def run(store, request, registry, key):
            return imp.plan(store, request, registry, key, catalog=self.cat, catalog_sha256=self.pin)

        first = batch(original, self.row)
        store, _ = run(imp.empty(), first, original, 'old')
        active, _ = reviewed_context(original, history, rules)
        self.assertEqual(run(store, first, active, 'old')[0], store)
        with self.assertRaisesRegex(ValueError, 'Unconfirmed identity'):
            run(store, first, active, 'stale')
        second_source = self.original.read_bytes() + b' '
        self.original.write_bytes(second_source)
        self.entry['sha256'] = imp.filehash(self.original)

        def current_row():
            save(self.cat, {'A': self.entry})
            self.pin = imp.filehash(self.cat)
            return next(iter(docs.Catalogue(self.cat, self.pin).records('A').values()))

        duplicate = current_row()
        self.assertEqual(oi.OrdinaryIdentities(active).screen({'a': duplicate}, store['results'])[1],
                         {'a': 'SAME_DAY'})
        with self.assertRaisesRegex(ValueError, 'duplicate finish'):
            run(store, batch(active, duplicate), active, 'dup')
        self.entry['date'] = '2026-08-16'
        second = batch(active, current_row())
        out, report = run(store, second, active, 'new')
        self.assertEqual(report['inserted'], 1)
        self.assertEqual([r['athleteId'] for r in out['results']], ['a', 'p'])
        self.assertEqual(run(out, second, active, 'new')[0], out)

    def test_duplicate_across_publications(self):
        store, _ = self.plan()
        store["results"][0].update(id="other", meetId="also-listed")
        with self.assertRaisesRegex(ValueError, "duplicate finish"):
            self.plan(store)

    def test_reject_private_links_and_bad_pages(self):
        for url in ["http://example.org/r", "https://user@example.org/r", "file:///home/x",
                    "https://example.org/r?token=test", "https://example.org/r#private"]:
            with self.subTest(url=url), self.assertRaises(ValueError):
                docs.validate(dict(self.entry, url=url))
        for pages in ([], [True], [0], [2, 1], [1, 1]):
            with self.subTest(pages=pages), self.assertRaises(ValueError):
                docs.validate(dict(self.entry, kind="track-pdf", pages=pages))

    def cli(self, script, *args, ok=True):
        proc = subprocess.run([sys.executable, "-B", str(SCRIPTS / script),
                               "--catalog", self.cat, "--catalog-sha256", self.pin, *args],
                              capture_output=True, cwd=self.root)
        self.assertEqual(proc.returncode == 0, ok, proc.stderr[-400:])
        return json.loads(proc.stdout) if ok else None

    def test_candidate_cli_never_approves_or_overwrites(self):
        path = self.root / "candidates.json"
        self.cli("performance_documents.py", "--output", path)
        row, = imp.load(path)["candidates"]
        self.assertEqual(set(row), {"record_id", "source_record"})
        self.cli("performance_documents.py", "--output", path, ok=False)

    def test_cli_ambiguous_manifest_keys(self):
        self.batch.write_bytes(b'{"records": [],' + self.batch.read_bytes()[1:])
        self.cli("performance_import.py", "--repo", self.root, "--input", self.batch,
                 "--batch", "test", "--backup", self.root / "receipt.json", ok=False)
        self.assertEqual(imp.load(self.store), imp.empty())

    def test_cli_preview_pin_retry_and_rollback(self):
        import ordinary_identity as oi
        aliases = self.root / "scripts/identity-school-aliases.json"
        save(aliases, dict(aliases={"試験大": "u"}))
        ids = oi.OrdinaryIdentities(imp.load_document_registry(self.root), [self.row])
        match = dict(ids.decision(self.row), source_record=self.row)
        save(self.batch, dict(rule_version=oi.VERSION, records=[match]))
        before = self.store.read_bytes()
        backup = self.root / "receipt.json"
        args = ["performance_import.py", "--repo", self.root, "--input", self.batch,
                "--batch", "test", "--backup", backup]
        preview = self.cli(*args)
        self.assertFalse(preview["written"])
        self.cli(*args, "--write", ok=False)
        self.cli(*args, "--write", "--input-sha256", "0" * 64, ok=False)
        self.assertEqual(self.store.read_bytes(), before)
        self.assertFalse(backup.exists())
        args.extend(["--write", "--input-sha256", preview["input_sha256"]])
        self.assertTrue(self.cli(*args)["written"])
        self.assertFalse(self.cli(*args)["written"])
        self.assertTrue(imp.rollback(self.store, backup, True)["written"])
        self.assertEqual(self.store.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
