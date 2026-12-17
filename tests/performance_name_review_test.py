"""Regression examples for held same-school records and one-time evidence."""
from types import SimpleNamespace
import unittest
from performance_bulk_identity_test import docs, fixture
import ordinary_identity as oi
from ordinary_name_review import review_names, glyph_key


def record(name, rank=1, day="2025-05-01"):
    return dict(athlete_name_original=name, race_date=day, source_file_sha256="1"*64,
                source_record_pointer=f"/{rank}", race_id="x", event_type="5000m",
                rank=rank, rank_scope="overall", heat=None, round="final", raw_record={})


class ReviewTests(unittest.TestCase):
    def decide(self, rows, history=(), cards=None, roster=()):
        cards = cards or {}
        ids = SimpleNamespace(
            known={k: {"u"} for k in cards}, targets={},
            matcher=SimpleNamespace(athletes={k: {"name": n} for k, n in cards.items()}),
            affiliation=lambda r: r.get("school", "u"),
            resolve=lambda r: (None, r.get("reason", "NEW_CARD")))
        results = [dict(id=str(i), athleteId=k, universityId=u, observedName=n, status="finished")
                   for i, (k,u,n) in enumerate(history)]
        return review_names(ids, dict(enumerate(rows)), results, roster)

    def test_two_names_in_one_final(self):
        a,b = record("樋本 雄大"), record("藤本 雄大",2)
        self.assertEqual(self.decide([a,b])[0][0], "separate")
        self.assertEqual(self.decide([a,dict(b,heat=2)])[0][0], "hold")
        self.assertEqual(self.decide([a,dict(b,source_record_pointer="/1")])[0][0], "hold")

    def test_peer_glyphs_and_conflicting_finishes(self):
        a,b=record("大六野 凛"),record("大六野 凜",2,"2025-06-01")
        self.assertEqual(self.decide([a,b])[1][0], "pair")
        self.assertEqual(self.decide([a,dict(b,race_date=a["race_date"])])[1][0], "hold")
        self.assertEqual(self.decide([a,dict(b,school="west")])[1][0], "hold")
        self.assertNotEqual(glyph_key("昂"),glyph_key("昴"))
        self.assertNotEqual(glyph_key("郎"),glyph_key("朗"))

    def test_full_form_history_and_no_cross_school(self):
        r = dict(record("高橋 希良"), reason="NEAR_NAME")
        c={"a":"橋 希良"}
        self.assertEqual(self.decide([r],[("a","u","髙橋 希良")],c)[0],("history","a",["0"]))
        self.assertEqual(self.decide([r],[("a","v","髙橋 希良")],c)[0][0],"hold")
        self.assertEqual(self.decide([record("橋 希良")],[("a","u","橋 希良")],{"a":"高橋 希良"})[0][0],"hold")

    def test_conflicting_roster_and_history(self):
        r=record("山口 凛")
        roster=[dict(athleteId="b",registeredName="山口 凜",identitySources=[dict(universityId="u")])]
        self.assertEqual(self.decide([r],[("a","u","山口 凛")],{"a":"山口 凛","b":"山口 凜"},roster)[0][0],"hold")
        self.assertEqual(self.decide([dict(r,reason="CONTRADICTION")],cards={"a":"山口 凜"})[0][0],"hold")

    def test_school_anchor_and_restricted_short_name(self):
        data,entry=fixture()
        r=docs.source_record("event",entry,next(iter(docs.parse_bytes(data,entry))))
        aid="athlete-7fc30b8d-649b-50c9-a3dd-49b4a43f1f25"
        uid="university-fe8765c18964"
        reg=dict(universities=[dict(id=uid,name="桜美林大学")],
                 athletes=[dict(id=aid,name="橋 希良")],document_history={aid:[dict(university_id=uid)]},
                 document_aliases={},ordinary_match_profiles={})
        ids=oi.OrdinaryIdentities(reg)
        r.update(school_name_original="桜美林大学",athlete_name_original="髙橋 希良")
        self.assertEqual(ids.resolve(r)[0]["athlete_id"],aid)
        self.assertEqual(ids.resolve(dict(r,athlete_name_original="橋 希良"))[1],"CONTRADICTION")


if __name__ == "__main__":
    unittest.main()
