"""Exercise the live input paths without writing to the registry or the result store."""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from identity_matching import Matcher, canonical_context, ordinary_context, variant
from ordinary_identity import OrdinaryIdentities
from performance_import import prior_assignments, legacy_view, digest, convert, empty, load, load_document_registry, load_registry, plan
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
                    convert(stale, ids, {u['id'] for u in active['universities']})
                with self.assertRaisesRegex(ValueError, 'New ordinary batches'):
                    plan(empty(), {'records': [stale]}, active, 'stale')

    def test_reviewed_names_are_school_specific_and_keep_original_rows(self):
        docs = load_document_registry(ROOT)
        original = docs['before_review']
        ids = OrdinaryIdentities(docs)
        active = {a['id'] for a in docs['athletes']}
        names = {u['id']: u['name'] for u in docs['universities']}
        for group in self.merges['reviewedGroups']:
            primary = group['primaryId']
            self.assertIn(primary, active)
            school = names[group['universityId']]
            for old in group['retired']:
                aid = old['id']
                with self.subTest(aid=aid):
                    self.assertNotIn(aid, active)
                    self.assertNotIn(aid, self.history)
                    self.assertNotIn(aid, docs['registration_rows'])
                    self.assertNotIn(aid, docs['document_cards'])
                    for start in original['document_history'].get(aid, []):
                        self.assertIn(start, self.history[primary])
                        if 'selection' in old:
                            self.assertIsNone(start['university_id'])
                    entry = dict(row(old['name'], school, '2027-01-01'), source_id='new', source_record_pointer='/new')
                    match, reason = ids.resolve(entry)
                    if old['reuse']:
                        self.assertEqual(match['athlete_id'], primary)
                    else:
                        self.assertEqual((match, reason), (None, 'CONTRADICTION'))
                        for start in original['document_history'].get(aid, []):
                            if 'source_row' not in start:
                                # A retired relay abbreviation has no reusable ordinary document.
                                self.assertTrue(start['edition_id'])
                                self.assertTrue(start['result_id'])
                                self.assertIsNone(ids.decision(dict(entry, source_id=start['result_id'])))
                                continue
                            sha, pointer = start['source_row']
                            exact = dict(entry, source_file_sha256=sha, source_record_pointer=pointer)
                            self.assertEqual(ids.decision(exact)['athlete_id'], primary)
                            self.assertIsNone(ids.decision(dict(exact, source_file_sha256='0' * 64)))
                    other = dict(entry, school_name_original='名古屋大学' if group['universityId'] != 'nagoya' else '創価大学')
                    self.assertNotEqual((ids.decision(other) or {}).get('athlete_id'), primary)
                    self.assertIsNone(ids.decision(dict(entry, school_name_original='関東学生連合')))
                    self.assertIsNone(ids.decision(dict(entry, counter_evidence=['different runner'])))

    def test_guest_return_is_never_university_evidence(self):
        docs = load_document_registry(ROOT)
        ids = OrdinaryIdentities(docs)
        for group in self.merges['guestReturns']:
            primary, *others = group['appearances']
            history = self.history[primary['id']]
            self.assertEqual({r['result_id'] for r in history}, {r['resultId'] for r in group['appearances']})
            self.assertTrue(all(r['university_id'] is None for r in history))
            for old in others:
                self.assertNotIn(old['id'], self.history)
                self.assertIn(old['id'], docs['before_review']['document_history'])
            entry = dict(row(group['name'], '創価大学'), source_id='new', source_record_pointer='/new')
            self.assertEqual(ids.resolve(entry), (None, 'NEW_CARD'))

    def test_reviewed_roster_reuses_full_name_and_holds_missing_character(self):
        reg, hist = context(ROOT, self.state)
        config = dict(self.state['snapshots'][0], key='new', university_id='soka', snapshot_sha256='a' * 64)
        member = dict(official=True, role='athlete', discipline='long-distance', source_key='new',
                      source_url=config['roster_url'], university_id='soka', roster_season=2027,
                      retrieved_at='2027-01-01', locator='row')
        members = [dict(member, name=name) for name in ('Ｓ.ムチーニ', '藤 潤慈')]
        out, (valid, held) = register(reg, hist, self.state, members, [config])
        self.assertEqual((valid['status'], valid['athlete_id']), ('REUSED_EXISTING', 'athlete-aj24-04-5'))
        self.assertEqual((held['status'], held['athlete_id']), ('IDENTITY_CONFLICT', None))
        self.assertEqual(out['athletes'], self.state['athletes'])

    def test_reviewed_roster_keeps_existing_namesakes_at_their_own_universities(self):
        reg, hist = context(ROOT, self.state)
        expected = {'hosei': 'athlete-232c08d7-fe99-52e4-81f6-40853b4898e9', 'meiji': 'athlete-hk24-20-4'}
        for key, aid in expected.items():
            with self.subTest(school=key):
                previous = next(c for c in self.state['snapshots'] if c['key'] == key)
                config = dict(previous, roster_season=2027, retrieved_at='2027-01-01', snapshot_sha256='a' * 64)
                member = dict(name='森下翔太', official=True, role='athlete', discipline='long-distance',
                              source_key=key, source_url=config['roster_url'], university_id=config['university_id'],
                              retrieved_at=config['retrieved_at'], roster_season=2027, locator='row')
                out, (decision,) = register(reg, hist, self.state, [member], [config])
                self.assertEqual((decision['status'], decision['athlete_id']), ('REUSED_EXISTING', aid))
                self.assertEqual(decision['candidate_ids'], [aid])
                self.assertEqual(out['athletes'], self.state['athletes'])

    def test_reviewed_redirect_rejects_missing_or_changed_evidence(self):
        from reviewed_identity import reviewed_context
        original = load_document_registry(ROOT)['before_review']
        groups = self.merges['reviewedGroups']
        def reject(group, **change):
            retired = [dict(group['retired'][0], **change), *group['retired'][1:]]
            with self.assertRaises(ValueError):
                reviewed_context(original, original['document_history'],
                                 dict(self.merges, reviewedGroups=[dict(group, retired=retired)]))
        group = next(g for g in groups if 'selection' in g['retired'][0])
        proof = group['retired'][0]['selection'][0]
        reject(group, sourceId='wrong')
        reject(group, id=group['primaryId'])
        reject(group, selection=[])
        for change in [dict(universityId='other'), dict(resultId='other'), dict(sha256='bad'), dict(url='http://x/y')]:
            reject(group, selection=[dict(proof, **change)])
        dns = next(g for g in groups if 'dns' in g['retired'][0])
        reject(dns, reuse=True)
        reject(dns, dns=dict(dns['retired'][0]['dns'], locator='/wrong'))

    def test_reviewed_ordinary_spelling_resolves_only_the_registered_card(self):
        primary = 'athlete-f3106c8f-3be6-41aa-8cb4-d943b9cc3cf1'
        retired = 'athlete-d02309f5-7aef-5c1e-8529-f560504510f3'
        documents = load_document_registry(ROOT)
        self.assertNotIn(retired, self.history)
        self.assertNotIn(retired, documents['registration_rows'])
        self.assertNotIn(retired, documents['document_cards'])
        for registry in [self.registry, load_registry(ROOT), documents]:
            cards = {a['id']: a for a in registry['athletes']}
            self.assertNotIn(retired, cards)
            self.assertEqual(cards[primary]['name'], '與那嶺斗翔')
            self.assertIn('与那嶺 斗翔', cards[primary]['aliases'])
        self.assertNotEqual(variant('与那嶺 斗翔'), variant('與那嶺斗翔'))
        matcher = Matcher(self.registry, self.history, self.aliases)
        ordinary = OrdinaryIdentities(documents)
        for spelling in ('与那嶺 斗翔（06）', '與那嶺斗翔'):
            entry = dict(row(spelling, '平成国際大学'), source_id='new', source_record_pointer='/test')
            self.assertEqual(matcher.match(entry)['athlete_id'], primary)
            self.assertEqual(ordinary.decision(entry)['athlete_id'], primary)
            other = dict(entry, school_name_original='名古屋大学')
            self.assertIsNone(matcher.match(other)['athlete_id'])
            self.assertIsNone(ordinary.decision(other))
            self.assertIsNone(ordinary.decision(dict(entry, counter_evidence=['conflict'])))

    def test_ordinary_redirect_requires_registration_row_and_nonoverlapping_roster(self):
        redirect = self.merges['ordinaryRedirects'][0]
        ordinary = load(ROOT / 'data/registry/ordinary-athletes.json')
        old = next(a for a in ordinary['athletes'] if a['id'] == redirect['retiredId'])
        primary = next(a for a in self.state['athletes'] if a['id'] == redirect['primaryId'])
        base = dict(self.registry, athletes=[primary, old])
        result = next(r for r in self.store['results'] if r['id'] == redirect['registrationResultId'])

        def resolve(links, rows, registry=base):
            return ordinary_context(registry, dict(self.merges, ordinaryRedirects=links), self.state['profiles'], rows)

        active = resolve([redirect], [result])
        self.assertEqual(active['athletes'], [dict(primary, aliases=[old['name']])])
        self.assertEqual(base['athletes'], [primary, old])
        self.assertNotIn('aliases', primary)
        self.assertIs(resolve([], []), base)
        with self.assertRaisesRegex(ValueError, 'Invalid ordinary redirects'):
            resolve([{'primaryId': primary['id']}], [result])
        with self.assertRaisesRegex(ValueError, 'edition start'):
            canonical_context(base, dict(self.merges, groups=[], editionRedirects=[]),
                              [dict(entries=[], results=[dict(athleteId=old['id'])])])
        for change in [dict(primaryId='missing'), dict(retiredId=primary['id']),
                       dict(primaryId=self.merges['groups'][0]['primaryId']), dict(name='別人'),
                       dict(retiredName='別人'), dict(universityId='nagoya'), dict(registrationResultId='missing')]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                resolve([dict(redirect, **change)], [result])
        with self.assertRaisesRegex(ValueError, 'overlapping'):
            resolve([redirect, redirect], [result])
        with self.assertRaisesRegex(ValueError, 'Conflicting birth'):
            resolve([redirect], [result], dict(base, athletes=[
                dict(primary, birthDate='2006-02-01'), dict(old, birthDate='2006-01-01')]))
        for rows in [[], [result, result], [dict(result, athleteId=old['id'])], [dict(result, universityId='nagoya')],
                     [dict(result, observedName='別人')], [dict(result, source=dict(result['source'], pointer='/other'))]]:
            with self.assertRaises(ValueError):
                resolve([redirect], rows)

    def test_sealed_non_document_batch_cannot_revert_a_correction(self):
        live = load_registry(ROOT)
        store = load(ROOT / 'data/performances/results.json')
        batch = next(b for b in store['batches'] if b['id'] == 'phase5-8a-user-approved-followup')
        view, registry = legacy_view(store, live, batch)
        corrections = [c for c in live['ordinary_corrections'] if c['id'] in batch['recordIds']]
        self.assertTrue(corrections)
        for change in corrections:
            row = next(r for r in view['results'] if r['id'] == change['id'])
            self.assertEqual(digest(row), change['originalDigest'])
            self.assertIn(change['old'], {a['id'] for a in registry['athletes']})
            current = next(r for r in store['results'] if r['id'] == change['id'])
            self.assertEqual(current['athleteId'], change['new'])
            bad = dict(live, ordinary_corrections=[dict(change, originalDigest='0' * 64)])
            with self.assertRaisesRegex(ValueError, 'historical performance'):
                legacy_view(store, bad, batch)
        with self.assertRaisesRegex(ValueError, 'Batch ID content conflict'):
            plan(store, dict(records=[], rule_version=batch['ruleVersion']), live, batch['id'])

    def test_prior_timing_remains_on_original_card_only_during_replay(self):
        live = load_document_registry(ROOT)
        store = load(ROOT / 'data/performances/results.json')
        batches, results = store['batches'], store['results']
        previous = next(b for b in batches if b['id'] == 'bulk-rules-20261214')
        view = prior_assignments(live, batches, previous, results)
        self.assertIs(live, prior_assignments(live, batches, batches[-1], results))
        for change in live['ordinary_corrections']:
            def ids(reg, key):
                return {h.get('source_record_id') for h in reg['document_history'][change[key]]}
            self.assertIn(change['source'], ids(live, 'new'))
            self.assertIn(change['source'], ids(view, 'old'))
            self.assertNotIn(change['source'], ids(view, 'new'))
            bad = dict(live, ordinary_corrections=[dict(change, source='wrong')])
            with self.assertRaisesRegex(ValueError, 'Mismatched'):
                prior_assignments(bad, batches, previous, results)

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
        # Replay the November snapshot without just these runners' backfilled finishes.
        batches = {'nssu-328-332-annual-20261213', 'nssu-327-330-331-annual-20261213', 'bulk-rules-20261214', 'r11-20261214', 'r13-20261214',
                   'ordinary-2025-local-20261216', 'ordinary-2024-rescan-20261217'}
        added = {rid for batch in self.store['batches'] if batch['id'] in batches for rid in batch['recordIds']}
        for name, school, original, assigned in [
                ('田中悠貴', '中央学院大学', 'candidate-a58ab1d58e27f63655d55fc7', 'athlete-cdbb20da-b5f4-4578-98c7-f20875980dc4'),
                ('小林亮太', '神奈川大学', 'candidate-3e90f2c9fd4c100d9a2ffedb', 'athlete-4a8fcf9c-f085-517a-a98b-d009b0a7913a')]:
            backfill = {r['identity']['sourceRecordId'] for r in self.store['results']
                        if r['athleteId'] == assigned and r['id'] in added}
            history = dict(self.history)
            history[assigned] = [h for h in self.history[assigned] if h.get('source_record_id') not in backfill]
            matcher = Matcher(self.registry, history, self.aliases)
            self.assertIsNone(matcher.match(row(name, school, '2026-11-01'))['athlete_id'])
            self.assertIsNone(matcher.match(row(name, school, '2026-11-07', original))['athlete_id'])
            source = next(r['source'] for r in self.store['results'] if r['identity']['sourceRecordId'] == original)
            relabeled = dict(row(name, school, '2026-11-07'), source_file_sha256=source['sha256'],
                             source_record_pointer=source['pointer'])
            self.assertIsNone(matcher.match(relabeled)['athlete_id'])
            self.assertEqual(matcher.match(row(name, school))['athlete_id'], assigned)
            self.assertIsNone(matcher.match(row(name, '名古屋大学'))['athlete_id'])

    def test_backfilled_namesakes_do_not_corroborate_their_own_first_finish(self):
        # Replay the 2026 snapshot, retaining all independent evidence available before the 2025 import.
        backfills = {'ordinary-2025-local-20261216', 'ordinary-2024-rescan-20261217'}
        batches = [b for b in self.store['batches'] if b['id'] in backfills]
        self.assertEqual({b['id'] for b in batches}, backfills)
        added = {rid for batch in batches for rid in batch['recordIds']}
        sources = {r['identity']['sourceRecordId'] for r in self.store['results'] if r['id'] in added}
        history = {aid: [h for h in rows if h.get('source_record_id') not in sources]
                   for aid, rows in self.history.items()}
        matcher = Matcher(self.registry, history, self.aliases)
        for name, school, assigned, first_date, other_school, other_id in [
                ('田中悠貴', '中央学院大学', 'athlete-cdbb20da-b5f4-4578-98c7-f20875980dc4',
                 '2026-04-26', '信州大学', 'athlete-aj25-18-7'),
                ('小林亮太', '神奈川大学', 'athlete-4a8fcf9c-f085-517a-a98b-d009b0a7913a',
                 '2026-03-26', '東洋大学', 'athlete-aj24-13-1')]:
            with self.subTest(name=name):
                first = min((r for r in self.store['results'] if r['athleteId'] == assigned and r['id'] not in added),
                            key=lambda r: r['date'])
                self.assertEqual(first['date'], first_date)
                self.assertIsNone(matcher.match(row(name, school, '2026-03-25'))['athlete_id'])
                april = matcher.match(row(name, school, '2026-04-01'))['athlete_id']
                self.assertEqual(april, assigned if first_date < '2026-04-01' else None)
                original = row(name, school, first_date, first['identity']['sourceRecordId'])
                self.assertIsNone(matcher.match(original)['athlete_id'])
                relabeled = dict(row(name, school, first_date), source_file_sha256=first['source']['sha256'],
                                 source_record_pointer=first['source']['pointer'])
                self.assertIsNone(matcher.match(relabeled)['athlete_id'])
                self.assertEqual(matcher.match(row(name, school, '2026-05-01'))['athlete_id'], assigned)
                self.assertEqual(matcher.match(row(name, other_school, '2026-05-01'))['athlete_id'], other_id)
                self.assertIsNone(matcher.match(row(name, '名古屋大学', '2026-05-01'))['athlete_id'])

    def test_2025_namesakes_require_independent_evidence_at_the_observed_school(self):
        # The 2024 backfill was not available when reviewing the 2025 cohort.
        batch = next(b for b in self.store['batches'] if b['id'] == 'ordinary-2024-rescan-20261217')
        added = set(batch['recordIds'])
        sources = {r['identity']['sourceRecordId'] for r in self.store['results'] if r['id'] in added}
        history = {aid: [h for h in rows if h.get('source_record_id') not in sources]
                   for aid, rows in self.history.items()}
        matcher = Matcher(self.registry, history, self.aliases)
        for name, school, assigned, first_date, uid, mark, other_school, other_id in [
                ('田中悠貴', '中央学院大学', 'athlete-cdbb20da-b5f4-4578-98c7-f20875980dc4',
                 '2025-04-27', 'chuo-gakuin', '15:30.25', '信州大学', 'athlete-aj25-18-7'),
                ('小林亮太', '神奈川大学', 'athlete-4a8fcf9c-f085-517a-a98b-d009b0a7913a',
                 '2025-04-13', 'kanagawa', '15:16.93', '東洋大学', 'athlete-aj24-13-1')]:
            with self.subTest(name=name):
                first = min((r for r in self.store['results'] if r['athleteId'] == assigned and r['id'] not in added),
                            key=lambda r: r['date'])
                self.assertEqual((first['date'], first['universityId'], first['timeOriginal']),
                                 (first_date, uid, mark))
                self.assertIsNone(matcher.match(row(name, school, '2025-04-12'))['athlete_id'])
                april = matcher.match(row(name, school, '2025-04-20'))['athlete_id']
                self.assertEqual(april, assigned if first_date < '2025-04-20' else None)
                original = row(name, school, first_date, first['identity']['sourceRecordId'])
                self.assertIsNone(matcher.match(original)['athlete_id'])
                relabeled = dict(row(name, school, first_date), source_file_sha256=first['source']['sha256'],
                                 source_record_pointer=first['source']['pointer'])
                self.assertIsNone(matcher.match(relabeled)['athlete_id'])
                self.assertEqual(matcher.match(row(name, school, '2025-05-01'))['athlete_id'], assigned)
                self.assertEqual(matcher.match(row(name, other_school, '2025-05-01'))['athlete_id'], other_id)
                self.assertIsNone(matcher.match(row(name, '名古屋大学', '2025-05-01'))['athlete_id'])

    def test_kobayashi_2024_first_finish_is_not_its_own_school_evidence(self):
        matcher = Matcher(self.registry, self.history, self.aliases)
        name, school = '小林亮太', '神奈川大学'
        assigned = 'athlete-4a8fcf9c-f085-517a-a98b-d009b0a7913a'
        first = min((r for r in self.store['results'] if r['athleteId'] == assigned),
                    key=lambda r: r['date'])
        self.assertEqual((first['date'], first['universityId'], first['timeOriginal']),
                         ('2024-04-13', 'kanagawa', '14:24.20'))
        self.assertIsNone(matcher.match(row(name, school, '2024-04-12'))['athlete_id'])
        original = row(name, school, first['date'], first['identity']['sourceRecordId'])
        self.assertIsNone(matcher.match(original)['athlete_id'])
        relabeled = dict(row(name, school, first['date']), source_file_sha256=first['source']['sha256'],
                         source_record_pointer=first['source']['pointer'])
        self.assertIsNone(matcher.match(relabeled)['athlete_id'])
        self.assertEqual(matcher.match(row(name, school, '2024-04-14'))['athlete_id'], assigned)
        self.assertEqual(matcher.match(row(name, '東洋大学', '2025-05-01'))['athlete_id'], 'athlete-aj24-13-1')

    def test_annual_spelling_and_external_school_records_preserve_starts(self):
        docs = load_document_registry(ROOT)
        active = {a['id']: a for a in docs['athletes']}
        for link in self.merges['editionRedirects'] + self.merges['ordinaryRedirects']:
            primary, old = link['primaryId'], link['retiredId']
            self.assertNotIn(old, active)
            self.assertNotIn(old, self.history)
            self.assertEqual(active[primary]['name'], link['name'])
            if link['retiredName'] != link['name']:
                self.assertIn(link['retiredName'], active[primary]['aliases'])
        self.assertIn('椙山 一颯', active['athlete-aj26-03-1']['aliases'])
        self.assertEqual(active['athlete-aj26-03-1']['name'], '榅山 一颯')
        starts = {h['result_id']: h['university_id'] for h in self.history['athlete-iz25-03-6'] if 'result_id' in h}
        self.assertEqual(starts, {'iz25-result-03-6': None, 'iz26-result-03-6': None})

    def test_selection_membership_is_not_school_evidence(self):
        reg = load(ROOT / 'data/registry/entities.json')
        reg['universities'].extend(self.state['universities'])
        editions = [load(ROOT / 'data/editions' / f'{eid}.json') for eid in load(ROOT / 'data/manifest.json')]
        pair = next(p for p in self.merges['editionRedirects'] if p['retiredId'] == 'athlete-iz26-03-6')
        def resolve(*pairs):
            return canonical_context(reg, dict(schemaVersion=1, groups=[], editionRedirects=list(pairs)), editions)
        resolve(pair)
        with self.assertRaisesRegex(ValueError, 'overlapping'):
            resolve(pair, pair)
        with self.assertRaisesRegex(ValueError, 'independent school'):
            resolve(dict(pair, universityId='aoyama-gakuin'))
        with self.assertRaisesRegex(ValueError, 'edition redirect'):
            resolve(dict(pair, retiredName='別人'))
        row = next(r for e in editions for r in e['results'] if r['athleteId'] == pair['retiredId'])
        row['id'] = 'different-start'
        with self.assertRaisesRegex(ValueError, 'independent school'):
            resolve(pair)

    def test_conflicting_redirects_are_rejected(self):
        base = load(ROOT / 'data/registry/entities.json')
        base['universities'].extend(self.state['universities'])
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
