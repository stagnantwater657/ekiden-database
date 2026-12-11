"""Exercise the live input paths without writing to the registry or the result store."""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from identity_matching import Matcher, canonical_context
from performance_import import empty, load, load_registry, plan
from roster_registration import context, register
from roster_rematch import rematch_records


def row(name, school, date='2026-11-08', record_id='new'):
    return dict(record_id=record_id, athlete_name_original=name, school_name_original=school,
                race_date=date, status='FINISHED', valid_finish=True)


class MergeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.state = load(ROOT / 'data/registry/university-rosters.json')
        cls.registry, cls.history = context(ROOT, cls.state, historical_results=True)
        cls.merges = load(ROOT / 'data/registry/athlete-merges.json')
        cls.store = load(ROOT / 'data/performances/results.json')
        cls.aliases = load(ROOT / 'scripts/identity-school-aliases.json')['aliases']

    def test_all_redirects_removed_from_both_writable_registries(self):
        active = load_registry(ROOT)
        ids = {a['id'] for a in active['athletes']}
        self.assertEqual(ids, {a['id'] for a in self.registry['athletes']})
        for group in self.merges['groups']:
            self.assertIn(group['primaryId'], ids)
            for old in group['sameSchoolIds'] + group['selectionIds']:
                self.assertNotIn(old, ids)
                self.assertNotIn(old, self.history)
                stale = dict(source_record={}, status='AUTO_MATCHED', athlete_id=old)
                with self.assertRaisesRegex(ValueError, 'Unconfirmed identity'):
                    plan(empty(), {'records': [stale]}, active, 'stale')

    def test_replay_without_the_four_imported_performances(self):
        expected = ['athlete-aj23-19-1', 'athlete-aj23-19-3', 'athlete-aj23-19-4', 'athlete-aj23-25-1']
        batch = next(b for b in self.store['batches'] if b['id'] == 'phase5-8a-same-school-closure')
        inputs = []
        for result in self.store['results']:
            if result['id'] in batch['recordIds']:
                rid = result['identity']['sourceRecordId']
                source = row(result['observedName'], result['observedAffiliation'], result['date'], rid)
                inputs.append(dict(record_id=rid, source_record=source))
        history = {aid: [h for h in rows if 'source_record_id' not in h] for aid, rows in self.history.items()}
        classes = [dict(record_id=r['record_id'], category='大学') for r in inputs]
        rows, manifest = rematch_records(self.registry, history, self.aliases, inputs, classes)
        self.assertEqual([r['athlete_id'] for r in manifest['records']], expected)
        self.assertTrue(all(r['candidate_ids'] == [r['athlete_id']] for r in rows))
        inputs[0]['counter_evidence'] = ['separate identity']
        rows, manifest = rematch_records(self.registry, history, self.aliases, inputs, classes)
        self.assertEqual(rows[0]['status'], 'IDENTITY_CONFLICT')
        self.assertEqual(len(manifest['records']), 3)

    def test_selection_history_keeps_null_school_and_original_race_date(self):
        for aid, result_id in [('athlete-aj23-19-3', 'aj26-result-27-5'),
                               ('athlete-aj23-19-4', 'aj26-result-27-6'),
                               ('athlete-aj23-25-1', 'aj26-result-26-8')]:
            hits = [r for r in self.history[aid] if r.get('result_id') == result_id]
            self.assertEqual(len(hits), 1)
            self.assertIsNone(hits[0]['university_id'])
            self.assertEqual(hits[0]['date'], load(ROOT / 'data/editions/all-japan-2026.json')['edition']['date'])

    def test_distinct_namesakes_use_only_prior_independent_evidence(self):
        matcher = Matcher(self.registry, self.history, self.aliases)
        for name, school, original, assigned in [
                ('田中悠貴', '中央学院大学', 'candidate-a58ab1d58e27f63655d55fc7', 'athlete-cdbb20da-b5f4-4578-98c7-f20875980dc4'),
                ('小林亮太', '神奈川大学', 'candidate-3e90f2c9fd4c100d9a2ffedb', 'athlete-4a8fcf9c-f085-517a-a98b-d009b0a7913a')]:
            self.assertIsNone(matcher.match(row(name, school, '2026-11-01'))['athlete_id'])
            self.assertIsNone(matcher.match(row(name, school, '2026-11-07', original))['athlete_id'])
            source = next(r['source'] for r in self.store['results'] if r['identity']['sourceRecordId'] == original)
            relabeled = dict(row(name, school, '2026-11-07'), source_file_sha256=source['sha256'],
                             source_record_pointer=source['pointer'])
            self.assertIsNone(matcher.match(relabeled)['athlete_id'])
            self.assertEqual(matcher.match(row(name, school))['athlete_id'], assigned)
            self.assertIsNone(matcher.match(row(name, '名古屋大学'))['athlete_id'])

    def test_conflicting_redirects_are_rejected(self):
        base = load(ROOT / 'data/registry/entities.json')
        example = self.merges['groups'][0]
        editions = [load(ROOT / 'data/editions' / f'{eid}.json') for eid in load(ROOT / 'data/manifest.json')]
        for bad in [dict(primaryId='missing'), dict(sameSchoolIds=[example['primaryId']]),
                    dict(name='別人'), dict(universityId='nagoya'), dict(selectionIds=example['sameSchoolIds'])]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                canonical_context(base, dict(schemaVersion=1, groups=[dict(example, **bad)]), editions)
        with self.assertRaises(ValueError):
            canonical_context(base, dict(schemaVersion=1, groups=[example, example]), editions)
        conflict = next(b for b in editions if any(r['athleteId'] == example['primaryId'] for r in b['results']))
        current = next(r for r in conflict['results'] if r['athleteId'] == example['primaryId'])
        conflict['results'].append(dict(current, athleteId=example['sameSchoolIds'][0]))
        with self.assertRaisesRegex(ValueError, 'Conflicting athlete merge evidence'):
            canonical_context(base, self.merges, editions)

    def test_new_same_school_candidates_prefer_profile_then_first_dated_identity(self):
        reg = dict(athletes=[dict(id=aid, name='髙橋 太郎') for aid in ['a', 'b']],
                   universities=[dict(id='school', name='東大学')], ordinary_match_profiles=[])
        history = {aid: [dict(university_id='school', date=date)] for aid, date in
                   [('a', '2025-01-01'), ('b', '2023-01-01')]}
        entry = row('髙橋太郎', '東大学')
        decision = Matcher(reg, history).match(entry)
        self.assertEqual(decision['athlete_id'], 'b')
        self.assertEqual(decision['historical_approval']['priorIds'], ['a'])
        reg['ordinary_match_profiles'] = ['a']
        self.assertEqual(Matcher(reg, history).match(entry)['athlete_id'], 'a')
        self.assertIsNone(Matcher(reg, history).match(row('高橋太郎', '東大学'))['athlete_id'])
        self.assertIsNone(Matcher(reg, history).match(dict(entry, counter_evidence=['conflict']))['athlete_id'])
        history['b'].append(dict(university_id='other', date='2024-01-01'))
        self.assertIsNone(Matcher(reg, history).match(entry)['athlete_id'])
        reg['athletes'].pop()
        self.assertEqual(Matcher(reg, history).match(row('高橋太郎', '東大学'))['athlete_id'], 'a')

    def test_archived_roster_remains_closed_but_new_snapshot_can_use_primary(self):
        reg, history = context(ROOT, self.state)
        member = next(m for m in load(ROOT / 'data/rosters/observations-2026-12-07.json') if m['name'] == '吉田 黎大')
        config = next(c for c in self.state['snapshots'] if c['key'] == member['source_key'])
        out, decisions = register(reg, history, self.state, [member], [config])
        self.assertEqual(out, self.state)
        self.assertEqual(decisions[0]['status'], 'ARCHIVED_ROSTER_HOLD')
        new = dict(config, snapshot_sha256='a' * 64)
        out, decisions = register(reg, history, self.state, [member], [new])
        self.assertEqual(decisions[0]['athlete_id'], 'athlete-aj25-17-5')
        self.assertEqual(out['athletes'], self.state['athletes'])


if __name__ == '__main__':
    unittest.main()
