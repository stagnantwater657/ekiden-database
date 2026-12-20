"""Ordinary race-day identity rules. Synthetic registrations only."""
import json
import unittest

from performance_bulk_identity_test import DAY, NAME, TEAM, fixture, docs, bulk, imp
import ordinary_identity as oi


class OrdinaryTests(unittest.TestCase):
    def setUp(self):
        self.data, self.entry = fixture()
        raw = next(iter(docs.parse_bytes(self.data, self.entry)))
        self.row = docs.source_record("event", self.entry, raw)
        self.reg = dict(universities=[dict(id="east", name=TEAM), dict(id="west", name="例西大学")],
                        athletes=[], document_history={}, document_aliases={}, ordinary_match_profiles={})

    def add(self, aid="a", uid="east", **extra):
        self.reg["athletes"].append(dict(id=aid, name=NAME, **extra))
        self.reg["document_history"][aid] = [dict(university_id=uid, date=DAY, status="needs-review")]

    def resolve(self, **kwargs):
        return oi.OrdinaryIdentities(self.reg).resolve(dict(self.row, **kwargs))

    def test_same_school_even_if_roster_later(self):
        self.add()
        self.assertEqual(self.resolve()[0]["athlete_id"], "a")
        self.assertEqual(self.resolve(counter_evidence=["grade"])[1], "CONTRADICTION")

    def test_foreign_namesake_only(self):
        self.add(uid="west")
        self.assertEqual(self.resolve(), (None, "NEW_CARD"))
        self.assertIsNone(bulk.BulkIdentities(self.reg).resolve(self.row)[0])

    def test_unassigned_selection_does_not_mask_existing_local_card(self):
        self.add(uid=None)
        self.assertEqual(self.resolve(), (None, "NEW_CARD"))
        self.add("b")
        self.assertEqual(self.resolve()[0]["athlete_id"], "b")

    def test_new_school_card_is_independent_of_unassigned_selection(self):
        self.add(uid=None)
        a, _ = bulk.registration(self.row, DAY, imp.digest)
        self.reg["athletes"].append(a)
        self.reg["registration_rows"] = {a["id"]: bulk.source_key(self.row)}
        ids = oi.OrdinaryIdentities(self.reg, [self.row])
        self.assertEqual(ids.resolve(self.row)[0]["athlete_id"], a["id"])
        self.assertEqual(ids.resolve(self.row)[1], "NEW")

    def test_selection_label_cannot_supply_a_university(self):
        self.add()
        for label in ("例選抜", "関東学生連合", "東北学連", "合同チーム"):
            self.reg["teams"] = [dict(name=label, kind="association-selection", universityId="east")]
            self.reg["document_aliases"] = {label: "east"}
            self.assertEqual(self.resolve(school_name_original=label), (None, "SCHOOL"))
        self.assertEqual(self.resolve(school_name_original=""), (None, "SCHOOL"))

    def test_reviewed_missing_character_cannot_transfer_to_another_row(self):
        self.add()
        ids = oi.OrdinaryIdentities(self.reg)
        row = dict(self.row, athlete_name_original="高? 太朗")
        ids.links = {docs.record_id(row): dict(athlete="a", registered=NAME, observed="高? 太朗",
                                               university="east", reviewed=True)}
        self.assertEqual(ids.decision(row)["athlete_id"], "a")
        self.assertIsNone(ids.decision(dict(row, source_record_pointer="/elsewhere")))
        self.assertIsNone(ids.decision(dict(row, counter_evidence=["other"])))
        self.assertIsNone(ids.decision(dict(row, school_name_original="例西大学")))
        ids.exclusions = {docs.record_id(row): "university staff"}
        self.assertEqual(ids.resolve(row)[1], "OUT_OF_SCOPE")

    def test_truncated_retired_name_is_searchable_but_not_a_reusable_match(self):
        self.add(aliases=["高 太郎", "高崎 太朗"])
        ids = oi.OrdinaryIdentities(self.reg)
        row = dict(self.row, athlete_name_original="高 太郎")
        ids.links = {docs.record_id(row): dict(athlete="a", registered=NAME, observed="高 太郎",
                                               university="east", reviewed=True)}
        self.assertEqual(ids.decision(row)["athlete_id"], "a")
        self.assertEqual(ids.resolve(dict(row, source_record_pointer="/other"))[1], "NEAR_NAME")
        self.assertIn("高 太郎", ids.matcher.athletes["a"]["aliases"])
        self.assertEqual(ids.decision(dict(row, source_record_pointer="/new",
                                           athlete_name_original="高崎 太朗"))["athlete_id"], "a")

    def test_staff_is_not_a_student_team(self):
        self.add()
        self.assertEqual(self.resolve(school_name_original=TEAM+"特任助教")[1], "OUT_OF_SCOPE")
        self.assertEqual(self.resolve()[0]["athlete_id"], "a")

    def test_selection_does_not_supply_proof_even_as_scoped_alias(self):
        self.add()
        raw = dict(self.row, school_name_original="混成チーム")
        self.reg["teams"] = [dict(name="混成チーム", kind="overseas-selection")]
        self.reg["document_scoped_aliases"] = {
            docs.record_id(raw): dict(label="混成チーム", id="east")}
        self.assertEqual(oi.OrdinaryIdentities(self.reg).resolve(raw)[1], "SCHOOL")

    def test_two_local_cards(self):
        self.add()
        self.add("b")
        self.assertEqual(self.resolve()[1], "AMBIGUOUS")

    def test_multi_school_history_not_a_global_alias(self):
        self.add()
        self.reg["document_history"]["a"].append(dict(university_id="west", date=DAY))
        self.assertEqual(self.resolve()[1], "CONTRADICTION")

    def test_verified_move_is_specific_to_row_and_date(self):
        self.add()
        row = dict(self.row, school_name_original="例西大学")
        ids = oi.OrdinaryIdentities(self.reg)
        ids.transitions = {docs.record_id(row): dict(athlete="a", registered=NAME, observed=NAME,
                           university="west", origin="east", date=row["race_date"], source="https://example.org")}
        self.assertEqual(ids.resolve(row)[0]["athlete_id"], "a")
        self.assertIsNone(ids.resolve(dict(row, race_date="2025-02-01"))[0])
        self.assertIsNone(ids.resolve(self.row)[0])

    def test_graduation_rechecks_both_sides_after_import(self):
        self.add()
        self.reg["document_history"]["a"].append(dict(university_id="west", date=DAY))
        west = dict(self.row, source_record_pointer="/later", school_name_original="例西大学", race_date=DAY)
        ids = oi.OrdinaryIdentities(self.reg)
        ids.transitions = {docs.record_id(row): dict(athlete="a", registered=NAME, observed=NAME,
                           university=uid, origin="east", date=row["race_date"], source="https://example.org")
                           for row, uid in ((self.row, "east"), (west, "west"))}
        for row in (self.row, west):
            self.assertEqual(ids.decision(row)["athlete_id"], "a")
        self.assertIsNone(ids.decision(dict(self.row, source_record_pointer="/elsewhere")))
        ids.known["a"].add("third")
        self.assertIsNone(ids.decision(west))

    def test_counter_evidence_scoped_to_school(self):
        self.add()
        ids = oi.OrdinaryIdentities(self.reg)
        ids.conflicts = {(oi.name_key(NAME), "west")}
        self.assertIsNotNone(ids.decision(self.row))
        self.assertEqual(ids.resolve(dict(self.row, school_name_original="例西大学"))[1], "CONTRADICTION")

    def test_birth_conflict(self):
        self.add(birthDate="2006-02-01")
        self.assertEqual(self.resolve(athlete_name_original=NAME + "（07）")[1], "BIRTH_YEAR")

    def test_spelling_is_row_scoped(self):
        self.add()
        ids = oi.OrdinaryIdentities(self.reg)
        row = dict(self.row, athlete_name_original="高崎 太朗")
        self.assertEqual(ids.resolve(row)[1], "NEAR_NAME")
        ids.links = {docs.record_id(row): dict(athlete="a", registered=NAME, observed="高崎 太朗", university="east")}
        self.assertEqual(ids.resolve(row)[1], "SPELLING")
        self.assertIsNone(ids.decision(dict(row, source_record_pointer="/other")))
        self.assertIsNone(ids.decision(dict(row, school_name_original="例西大学")))
        self.assertIsNone(ids.decision(dict(row, athlete_name_original="高崎 太良")))


    def test_reviewed_affiliation_override_applies_to_one_exact_existing_card(self):
        self.add()
        row = dict(self.row, school_name_original="例西大学")
        ids = oi.OrdinaryIdentities(self.reg)
        self.assertEqual(ids.resolve(row), (None, "NEW_CARD"))
        aid = "a"
        link = dict(athlete=aid, registered=NAME, observed=row["athlete_name_original"],
                    university="east", reviewed=True,
                    affiliationOverride={"observed": "例西大学", "from": "west",
                                         "source": "https://example.org/official"})
        ids.links[docs.record_id(row)] = link
        match, _ = ids.resolve(row)
        self.assertEqual((match["athlete_id"], match["university_id"]), (aid, "east"))
        self.assertEqual(ids.resolve(dict(row, source_record_pointer="/other")), (None, "NEW_CARD"))
        self.assertIsNone(ids.decision(dict(row, athlete_name_original="別の 選手")))
        self.assertIsNone(ids.decision(dict(row, school_name_original=TEAM)))
        link["reviewed"] = False
        self.assertIsNone(ids.decision(row))

    def team_copy(self, **fields):
        from unittest.mock import patch
        digest = "2" * 64
        team = dict(self.row, source_url="https://team.example.org/results", source_file_sha256=digest,
                    source_id="document-" + digest, source_record_pointer="/team")
        team.update(fields)
        entry = dict(self.entry, sha256=digest, url=team["source_url"])
        mock = patch.object(docs, "OFFICIAL_TEAMS")
        mock.start().read_bytes.return_value = json.dumps([entry]).encode()
        self.addCleanup(mock.stop)
        return team

    def test_organizer_first_without_mixing_rank_or_heat(self):
        self.add()
        copy = self.team_copy(heat=11, rank=10)
        ids = oi.OrdinaryIdentities(self.reg)
        for pairs in [dict(team=copy, host=self.row), dict(host=self.row, team=copy)]:
            ready, held = ids.screen(pairs, [])
            self.assertEqual(set(ready), {"host"})
            self.assertEqual(held, {"team": "ORGANIZER_PREFERRED"})
            self.assertEqual(ready["host"]["record_id"], docs.record_id(self.row))
            self.assertNotEqual(self.row["heat"], copy["heat"])

    def test_organizer_time_beats_team_time_but_not_an_identity_hold(self):
        self.add()
        row = self.team_copy(finish_time="14:01.22", finish_time_milliseconds=841220)
        ids = oi.OrdinaryIdentities(self.reg)
        items = {"host": self.row, "team": row}
        self.assertEqual(set(ids.screen(items, [])[0]), {"host"})
        self.assertEqual(ids.screen({"team": row}, [])[1], {})
        self.assertEqual(ids.screen(items, [], {"host", "team"})[0], {})
        self.assertEqual(ids.screen(items, [], {"team"})[1]["team"], "PRIOR_HOLD")
        items["team"] = dict(row, counter_evidence=["conflicting reading"])
        self.assertEqual(ids.screen(items, [])[1]["team"], "CONTRADICTION")

    def test_unrelated_publications_do_not_resolve_a_conflict(self):
        self.add()
        team = self.team_copy()
        ids = oi.OrdinaryIdentities(self.reg)
        for changes in (dict(race_id="other"), dict(source_url="https://else.example.org/x"),
                        dict(heat=3, finish_time="14:05.00", finish_time_milliseconds=845000)):
            self.assertFalse(ids.screen({"a": self.row, "b": dict(team, **changes)}, [])[0])

    def test_missing_heats_and_different_times_are_not_a_unique_finish(self):
        self.add()
        host = dict(self.row, heat=None)
        team = self.team_copy(heat=None, finish_time="14:01.22", finish_time_milliseconds=841220)
        ready, held = oi.OrdinaryIdentities(self.reg).screen({"host": host, "team": team}, [])
        self.assertEqual(ready, {})
        self.assertEqual(held, {"host": "SAME_DAY", "team": "SAME_DAY"})

    def test_unapproved_x_never_displaces_team(self):
        self.add()
        team = self.team_copy()
        ids = oi.OrdinaryIdentities(self.reg)
        host = dict(self.row, source_url="https://x.com/unknown/status/1")
        self.assertIsNone(ids.publication(host))
        self.assertEqual(ids.screen({"a": host, "b": team}, [])[0], {})

    def test_glyph_is_not_reading(self):
        self.assertEqual(oi.name_key("濵 眞遙"), oi.name_key("濱 真遥"))
        self.assertNotEqual(oi.name_key("高崎 太朗"), oi.name_key(NAME))

    def test_same_day_duplicate_and_marker_change(self):
        self.add()
        ids = oi.OrdinaryIdentities(self.reg)
        other = dict(self.row, source_record_pointer="/other")
        self.assertEqual(ids.screen({"a": self.row, "b": other}, [])[1], {"a": "SAME_DAY", "b": "SAME_DAY"})
        match = dict(ids.decision(self.row), source_record=self.row)
        ids.verify(match, oi.VERSION)
        for changes in ({"athlete_id": "b"}, {"audit_marker": "ANY"}, {"aux": "unused"}):
            with self.assertRaises(ValueError):
                ids.verify(dict(match, **changes), oi.VERSION)

    def test_incomplete_or_non_team(self):
        self.assertEqual(self.resolve(athlete_name_original="日下 ?空")[1], "INCOMPLETE")
        self.assertEqual(self.resolve(school_name_original=TEAM + "同好会")[1], "NON_TEAM")

    def test_timestamp_limited_to_timer(self):
        path = "/nittai-result/1234/shtml/result/track/123-456_ResultTrackA.json?a=1796973983936"
        good = "https://nittai-honbu.pecori.jp" + path
        docs.public_url(good)
        for url in ("https://example.org" + path, good + "&id=3", good[:-1], good.replace("1234/", "../")):
            with self.assertRaises(ValueError):
                docs.public_url(url)

    def test_meet_titles_bound_to_official_host(self):
        for prefix, host in (("一般", "result.hiroshimatf.org"), ("NCG", "nittai-honbu.pecori.jp")):
            doc = json.loads(self.data)
            doc["SubTitle"] = prefix + doc["SubTitle"]
            data = json.dumps(doc).encode()
            with self.assertRaises(ValueError):
                list(docs.track_json(data, self.entry))
            entry = dict(self.entry, url="https://" + host + "/result.json")
            row, = docs.track_json(data, entry)
            self.assertEqual(row.get("variant", "regular"), "NCG" if prefix == "NCG" else "regular")
