"""Check the persistent school aliases against both university registries."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
try:
    from identity_matching import Matcher
finally:
    sys.path.pop(0)


class SchoolAliasTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = json.loads((ROOT / 'data/registry/entities.json').read_text(encoding='utf-8'))
        rosters = json.loads((ROOT / 'data/registry/university-rosters.json').read_text(encoding='utf-8'))
        schools = base['universities'] + rosters['universities']
        cls.ids = {u['name']: u['id'] for u in schools}
        path = ROOT / 'scripts/identity-school-aliases.json'
        cls.aliases = json.loads(path.read_text(encoding='utf-8'))['aliases']
        registry = dict(universities=schools, teams=base['teams'], athletes=[])
        cls.matcher = Matcher(registry, {}, cls.aliases)

    def test_explicit_affiliations(self):
        for label, school in [
            ('高経大', '高崎経済大学'),
            ('新潟医福大', '新潟医療福祉大'),
            ('学連・北海道大', '北海道大学'),
            ('東京大学大学院', '東京大'),
            ('国士館大学', '国士舘大'),
            ('東洋大二部', '東洋大'),
            ('Josai Univ.Ekiden Team', '城西大'),
            ('専修大学陸上部', '専修大学'),
        ]:
            with self.subTest(label=label):
                self.assertEqual(self.aliases[label], self.ids[school])
                self.assertEqual(self.matcher.university(label), self.ids[school])

    def test_no_alias_conflicts_with_another_school_after_normalization(self):
        for label, uid in self.aliases.items():
            with self.subTest(label=label):
                self.assertEqual(self.matcher.university(label), uid)

    def test_unlisted_affiliations_stay_unresolved(self):
        for label in [
            '高崎経済大学附属高校', '専修大学松戸高等学校', '東京大学医学部附属病院',
            '東洋大陸上同好会', '専修大学ランニングサークル', '専修大学陸上部OB',
            'Josai Univ.Ekiden Team OB', '北海道教育大学○○分校', '神大', '学連・神大',
        ]:
            with self.subTest(label=label):
                self.assertIsNone(self.matcher.university(label))

    def test_ambiguous_alias_does_not_select_an_athlete(self):
        registry = dict(universities=[dict(id='a', name='甲大学'), dict(id='b', name='乙大学')],
                        athletes=[dict(id='runner', name='山田太郎')])
        history = {'runner': [dict(university_id='a', date='2025-12-01')]}
        matcher = Matcher(registry, history, {'共通大': 'a', '共通大学': 'b'})
        self.assertIsNone(matcher.university('共通大'))
        result = matcher.match(dict(record_id='race', athlete_name_original='山田太郎',
                                    school_name_original='共通大学', race_date='2026-01-01'))
        self.assertEqual(result['status'], 'SCHOOL_MISSING_OR_UNRESOLVED')
        self.assertIsNone(result['athlete_id'])


if __name__ == '__main__':
    unittest.main()
