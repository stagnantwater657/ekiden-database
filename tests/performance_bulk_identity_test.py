"""Synthetic university results. No live registry, snapshots or network."""
import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import bulk_identity as bulk
import performance_documents as docs
import performance_import as imp
import performance_track as track


DAY = "2026-10-01"
NAME = "高崎 太郎"
TEAM = "例東大学"


def fixture():
    finish = dict(DnsFlg="0", Comment="PB", Biko="", Jyuni="1", Kiroku="14:01.23",
                  KyogishaMei="タカサキ<br/>" + NAME, ShozokuMei=TEAM + "<br/>東京")
    rejected = [dict(finish, **change) for change in (
        dict(DnsFlg="1"), dict(Comment="DQ"), dict(Comment="OP"), dict(Biko="参考"),
        dict(Jyuni=""), dict(Kiroku="DNF"))]
    group = dict(Status="2組 確定", ResultList=[*rejected, finish])
    document = dict(Title="結果一覧(2024/05/01)", SubTitle="男子 5000m タイムレース",
                    ResultInfo={"1": [dict(group, Status="1組 速報"), group], "2": [group]})
    data = json.dumps(document).encode()
    entry = dict(path="fixture.json", sha256=docs.sha256(data), url="https://example.org/result?id=1",
                 kind="track-json", layout="track-confirmed", pages=[], event="5000m",
                 meet_id="example", meet_name="例記録会", date="2024-05-01")
    return data, entry


class UniversityResultsTests(unittest.TestCase):
    def setUp(self):
        self.data, self.entry = fixture()
        raw = next(iter(docs.parse_bytes(self.data, self.entry)))
        self.row = docs.source_record("event", self.entry, raw)
        self.reg = dict(universities=[dict(id="east", name=TEAM), dict(id="west", name="例西大学")],
                        athletes=[], document_history={}, document_aliases={}, ordinary_match_profiles={})

    def add(self, aid="a", uid="east", date=DAY, **extra):
        self.reg["athletes"].append(dict(id=aid, name=NAME, **extra))
        self.reg["document_history"][aid] = [dict(university_id=uid, date=date)]

    def resolve(self, **changes):
        return bulk.BulkIdentities(self.reg).resolve(dict(self.row, **changes))

    def test_single_glyph_difference_never_creates_or_links_a_card(self):
        self.add()
        for raw in ("高崎 太朗", "高崎 郎"):
            row = dict(self.row, athlete_name_original=raw)
            self.assertEqual(bulk.BulkIdentities(self.reg).resolve(row), (None, "NEAR_NAME"))
        other = dict(self.row, source_record_pointer="/ResultInfo/1/0/ResultList/3",
                     athlete_name_original="高崎 太朗")
        self.reg.update(athletes=[], document_history={})
        ready, held = bulk.BulkIdentities(self.reg).screen({"x": self.row, "y": other}, [])
        self.assertEqual(held, {"x": "NEAR_NAME", "y": "NEAR_NAME"})
        self.assertFalse(ready)

    def test_screen_rejects_both_heats_and_previously_held_rows(self):
        self.add()
        other = dict(self.row, source_record_pointer="/ResultInfo/1/1/ResultList/5")
        resolver = bulk.BulkIdentities(self.reg)
        ready, held = resolver.screen({"a": self.row, "b": other}, [])
        self.assertFalse(ready)
        self.assertEqual(held, {"a": "SAME_DAY", "b": "SAME_DAY"})
        self.assertEqual(resolver.screen({"a": self.row}, [], {"a"}), ({}, {"a": "PRIOR_HOLD"}))

    def test_selection_id_is_never_chosen_for_a_university(self):
        self.add()
        self.add("b", uid=None)
        self.reg["document_history"]["b"][0]["edition_id"] = "selection"
        self.assertEqual(self.resolve()[0]["athlete_id"], "a")

    def test_later_roster_is_only_an_index(self):
        self.add()
        before = copy.deepcopy(self.reg)
        decision, reason = self.resolve()
        self.assertEqual((decision["athlete_id"], decision["university_id"], reason),
                         ("a", "east", "PRINTED_SCHOOL"))
        self.assertEqual(self.reg, before)
        self.assertIsNone(docs.DocumentIdentities(self.reg).decision(self.row))
        self.assertEqual(self.resolve(race_date="2027-01-01")[1], "SAME_SCHOOL")

    def test_school_must_isolate_one_id_in_the_whole_registry(self):
        self.add("b", "west")
        self.assertEqual(self.resolve(), (None, "OTHER_SCHOOL"))
        self.add()
        decision, reason = self.resolve()
        self.assertEqual((decision["athlete_id"], reason), ("a", "SCHOOL_UNIQUE"))
        self.add("c", date="2022-04-01")
        self.assertEqual(self.resolve(), (None, "AMBIGUOUS"))
        self.reg["document_history"].pop("c")
        self.assertEqual(self.resolve(), (None, "UNBOUND"))

    def test_clubs_are_excluded_even_when_aliased(self):
        self.add()
        for suffix in ("同好会", "サークル", "クラブ", "高校", "OB", "RC"):
            with self.subTest(suffix=suffix):
                self.reg["document_aliases"][TEAM + suffix] = "east"
                self.assertEqual(self.resolve(school_name_original=TEAM + suffix), (None, "NON_TEAM"))
        self.assertEqual(self.resolve(school_name_original="例東大学大学院")[0]["university_id"], "east")

    def test_local_school_label_is_bound_to_one_original_row(self):
        self.add()
        row = dict(self.row, school_name_original="西南大")
        self.reg["document_scoped_aliases"] = {docs.record_id(row): dict(label="西南大", id="east")}
        ids = bulk.BulkIdentities(self.reg)
        self.assertEqual(ids.decision(row)["university_id"], "east")
        self.assertIsNone(ids.decision(dict(row, source_record_pointer="/ResultInfo/1/0/ResultList/0")))
        self.assertIsNone(ids.decision(dict(row, school_name_original="西南大学")))
        self.assertIsNone(ids.decision(dict(row, source_id="document-" + "f" * 64)))

    def test_variant_forms_and_punctuation_keep_the_registered_name(self):
        self.add(aliases=["奥瀬 一郎"])
        for name in ("髙﨑・太郎", "高崎.太郎", "奧瀨-一郎"):
            with self.subTest(name=name):
                decision, reason = self.resolve(athlete_name_original=name)
                self.assertEqual((decision["registered_name"], reason), (NAME, "SPELLING"))

    def test_grade_does_not_override_birth_year(self):
        self.add(birthDate="2003-04-02")
        for tag in ("（大学１）", "(M2)", "(3)", "(03)", "(2003)"):
            with self.subTest(tag=tag):
                self.assertEqual(self.resolve(athlete_name_original=NAME + tag)[0]["athlete_id"], "a")
        self.assertEqual(self.resolve(athlete_name_original=NAME + "(04)"), (None, "BIRTH_YEAR"))

    def test_damaged_name_cannot_create_a_card(self):
        for name in ("高□ 太郎", "高〓 太郎", "高\ue123 太郎", "高？ 太郎", "・"):
            with self.subTest(name=name):
                self.assertEqual(self.resolve(athlete_name_original=name), (None, "INCOMPLETE"))
                with self.assertRaises(ValueError):
                    bulk.registration(dict(self.row, athlete_name_original=name), DAY, imp.digest)

    def test_counter_evidence_isolated_at_row_and_athlete_levels(self):
        self.add()
        self.assertEqual(self.resolve(counter_evidence=["conflict"]), (None, "CONTRADICTION"))
        self.reg["competition_evidence"] = ({}, {"a"})
        self.assertEqual(self.resolve(), (None, "CONTRADICTION"))
        self.reg.pop("competition_evidence")
        self.reg["document_history"]["a"].append(dict(university_id="west", date="2023-01-01"))
        self.assertEqual(self.resolve(), (None, "CONTRADICTION"))

    def test_university_registration_requires_confirmed_full_name(self):
        school, source = bulk.university_registration(self.row, TEAM, DAY, imp.digest)
        self.assertEqual((school["name"], school["sourceId"]), (TEAM, source["id"]))
        self.assertEqual((source["revision"], source["locator"]), bulk.source_key(self.row))
        for invalid in ("例東大", "例東クラブ大学"):
            with self.assertRaises(ValueError):
                bulk.university_registration(self.row, invalid, DAY, imp.digest)

    def test_new_card_requires_exact_registration_original_in_batch(self):
        self.assertEqual(self.resolve(), (None, "NEW_CARD"))
        card, source = bulk.registration(self.row, DAY, imp.digest)
        self.assertIsNone(card["birthDate"])
        self.reg.update(athletes=[card], registration_rows={card["id"]: (source["revision"], source["locator"])})
        other = dict(self.row, source_record_pointer="/ResultInfo/1/0/ResultList/1")
        for wrong in (other, dict(self.row, athlete_name_original="別人")):
            self.assertEqual(bulk.BulkIdentities(self.reg, [wrong]).resolve(other), (None, "UNBOUND"))
        ids = bulk.BulkIdentities(self.reg, [other, self.row])
        self.assertEqual(ids.decision(other)["athlete_id"], card["id"])
        self.assertEqual(ids.resolve(dict(other, school_name_original="例西大学")), (None, "OTHER_SCHOOL"))

    def test_registration_import_and_replay_after_later_backfill(self):
        card, source = bulk.registration(self.row, DAY, imp.digest)
        aid = card["id"]
        self.reg.update(athletes=[card], registration_rows={aid: (source["revision"], source["locator"])})
        decision = bulk.BulkIdentities(self.reg, [self.row]).decision(self.row)
        self.assertEqual(decision["audit_marker"], "AUTO_MATCHED_BULK_NEW")
        manifest = dict(rule_version=bulk.VERSION, records=[dict(decision, source_record=self.row)])
        with self.assertRaises(ValueError):
            imp.plan(imp.empty(), manifest, self.reg, "first")
        # Simulate only file reads. Catalogue still hashes and re-extracts the original JSON.
        catalogue = json.dumps({"event": self.entry}).encode()
        options = dict(catalog="index.json", catalog_sha256=docs.sha256(catalogue))
        with patch.object(docs.pathlib, "Path") as path:
            path.return_value.read_bytes.return_value = catalogue
            snapshot = path.return_value.parent.__truediv__.return_value
            snapshot.is_file.return_value = True
            snapshot.stat.return_value.st_size = len(self.data)
            snapshot.read_bytes.return_value = self.data
            store, report = imp._reconstruct(imp.empty(), manifest, self.reg, "first", **options)
            self.assertEqual(report["inserted"], 1)
            first = store["results"][0]
            later = copy.deepcopy(first)
            h, loc = "c" * 64, self.row["source_record_pointer"]
            later.update(id="performance-" + imp.digest(["document-" + h, loc])[:24],
                         date="2023-05-01", meetId="earlier")
            later["source"].update(id="document-" + h, sha256=h)
            later["identity"].update(marker="AUTO_MATCHED_BULK_PRINTED_SCHOOL",
                                     sourceRecordId=docs.record_id(dict(self.row, source_id="document-" + h)))
            store["results"].append(later)
            store["batches"].append(dict(id="later", recordIds=[later["id"]], ruleVersion=bulk.VERSION))
            self.reg["document_history"][aid] = [
                dict(university_id="east", date=r["date"], source_record_id=r["identity"]["sourceRecordId"],
                     source_row=(r["source"]["sha256"], r["source"]["pointer"])) for r in store["results"]]
            replay, report = imp.plan(store, manifest, self.reg, "first", **options)
            self.assertEqual(replay, store)
            self.assertEqual((report["inserted"], report["duplicates"]), (0, 1))
            self.assertEqual(len(self.reg["document_history"][aid]), 2)
            self.row.update(finish_time="14:01.24", finish_time_milliseconds=841240)
            with self.assertRaisesRegex(ValueError, "Document evidence mismatch"):
                imp._reconstruct(imp.empty(), manifest, self.reg, "fake", **options)

    def test_confirmed_json_excludes_unofficial_rows_and_overall_index(self):
        rows = list(docs.parse_bytes(self.data, self.entry))
        self.assertEqual(rows, [dict(locator="ResultInfo/1/1/ResultList/6", name=NAME, team=TEAM,
                                     time="14:01.23", heat=2, rank=1, rank_scope="group", round="timed-final")])
        with self.assertRaises(ValueError):
            list(docs.parse_bytes(self.data, dict(self.entry, date=DAY)))

    def test_numbered_pdf_continuation_skips_unofficial_and_summary_rows(self):
        line = "1 [1] 012 高崎 太郎 2 (例東大学・東京) 29:30.01"
        pages = {1: "男子 10000m 決勝(4組) 競技結果\n【3組】\n" + line + " 参考",
                 2: line + "\n" + line + " DQ\n総合\n" + line}
        rows = list(track.parse(pages, layout="track-numbered-four", event="10000m", pages=[1, 2]))
        self.assertEqual(rows, [dict(locator="page/2/line/1", name=NAME, team=TEAM, bib="012",
                                     time="29:30.01", rank=1, heat=3, rank_scope="group", round="timed-final")])
        with self.assertRaises(ValueError):
            list(track.parse(pages, layout="track-numbered-four", event="10000m", pages=[1]))


if __name__ == "__main__":
    unittest.main()
