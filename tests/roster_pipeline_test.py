import unittest,pathlib,sys,json,tempfile
from collections import Counter
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from roster_collect import collect
from roster_registration import context,register,rollback_registration
from roster_rematch import rematch,rematch_records
from performance_import import load,plan,load_registry,apply,empty,digest
AUDIT=pathlib.Path.home()/'Documents/ChatGPT/production-audit-2026-12-02'

class ActualPipelineTests(unittest.TestCase):
 def test_five_snapshot_adapters_and_scope(self):
  rows,stats=collect(load(ROOT/'data/rosters/sources.json'),AUDIT/'phase5-6/snapshots')
  self.assertEqual([s['count'] for s in stats],[80,35,70,65,38])
  self.assertEqual(rows,load(ROOT/'data/rosters/observations-2026-12-07.json'))
  self.assertTrue(all(r['official'] and r['role']=='athlete' and r['discipline']=='long-distance' for r in rows))
 def test_same_roster_repeat_is_exactly_idempotent(self):
  state=load(ROOT/'data/registry/university-rosters.json');reg,hist=context(ROOT,state)
  out,decisions=register(reg,hist,state,load(ROOT/'data/rosters/observations-2026-12-07.json'),load(ROOT/'data/rosters/sources.json'))
  self.assertEqual(out,state);self.assertEqual(sum(d['status']=='REGISTERED_NEW' for d in decisions),0)
  self.assertEqual(sum(d['status']=='REUSED_EXISTING' for d in decisions),287)
  self.assertTrue(all(not d['review_required'] for d in decisions if d['status']=='REUSED_EXISTING'))
 def test_all_578_rematched_and_nonfinish_excluded(self):
  fixture=load(ROOT/'tests/fixtures/phase56-rematch.json')
  inputs=fixture['inputs']
  classified=[{'record_id':row['record_id'],'category':'大学'} for row in inputs]
  rows,manifest=rematch_records(fixture['registry'],fixture['history'],fixture['aliases'],inputs,classified)
  self.assertEqual(len(rows),578);self.assertEqual(len(manifest['records']),111)
  self.assertEqual(digest(rows),fixture['expectedReducedSha256'])
  self.assertEqual(Counter(row['status'] for row in rows),fixture['expectedStatusCounts'])
  self.assertEqual([row['record_id'] for row in manifest['records']],fixture['expectedReadyIds'])
  self.assertTrue(all(row['source_record']['valid_finish'] and row['source_record']['status']=='FINISHED' for row in manifest['records']))
 def test_live_registry_historical_result_and_later_roster_affiliation(self):
  state=load(ROOT/'data/registry/university-rosters.json')
  # Use the same dated history as rematch. A runner with a prior ordinary
  # result no longer serves as the roster-only evidence fixture.
  registry,history=context(ROOT,state,historical_results=True)
  names={a['id']:a['name'] for a in registry['athletes']}
  sources={s['id'] for s in state['sources'] if s['id'].startswith('roster-hakone103-qualifier-')}
  evidence=next((p['athleteId'],e) for p in state['profiles'] for e in p['identitySources']
                if e['sourceId'] in sources and len(history[p['athleteId']])==1)
  live_id,event=evidence
  before,after,event_conflict=(
   dict(record_id=label,source_record=dict(record_id=label,athlete_name_original=names[live_id],
     school_name_original=event['universityId'],race_date=date,valid_finish=True,status='FINISHED'))
   for label,date in [('before','2025-01-01'),('after',event['retrievedAt']),('conflict',event['retrievedAt'])])
  event_conflict['counter_evidence']=['documented counter-evidence']
  inputs=[before,after,event_conflict]
  classified=[dict(record_id=r['record_id'],category='大学') for r in inputs]
  rows,manifest=rematch(ROOT,inputs,classified)
  self.assertIsNone(rows[0]['athlete_id'])
  self.assertEqual(rows[1]['athlete_id'],live_id)
  self.assertEqual(rows[2]['status'],'IDENTITY_CONFLICT')
  self.assertEqual([r['record_id'] for r in manifest['records']],['after'])
  self.assertEqual(manifest['rule_version'],'5.7e-dated-roster-name-university-v1')
 def test_school_filter_and_ambiguous_candidates_are_independent_of_finish_status(self):
  universities=[dict(id=uid,name=uid) for uid in ['東大学','西大学']]
  athletes=[dict(id=aid,name=name) for aid,name in [
   ('a','佐藤 一郎'),('b','佐藤 一郎'),('c','髙橋 次郎'),('d','伊藤 三郎'),('e','伊藤 三郎')]]
  history={aid:[dict(university_id=uid,date='2026-01-01')] for aid,uid in zip(
   ['a','b','c','d','e'],['東大学','西大学','東大学','東大学','東大学'])}
  rows=[('one','佐藤 一郎','東大学','FINISHED'),('dns','佐藤 一郎','西大学','DNS'),
        ('dnf','佐藤 一郎','東大学','DNF'),('dq','佐藤 一郎','東大学','DQ'),
        ('variant','高橋 次郎','東大学','FINISHED'),('duplicate','伊藤 三郎','東大学','FINISHED')]
  inputs=[dict(record_id=rid,source_record=dict(record_id=rid,athlete_name_original=name,
   school_name_original=uid,race_date='2026-02-01',status=status,valid_finish=status=='FINISHED'))
   for rid,name,uid,status in rows]
  results,manifest=rematch_records(dict(athletes=athletes,universities=universities),history,{},inputs,
   [dict(record_id=r['record_id'],category='大学') for r in inputs])
  self.assertEqual([r['athlete_id'] for r in results],['a','b','a','a',None,None])
  self.assertEqual([r['status'] for r in results[-2:]],['UNCONFIRMED_NAME_VARIANT','POSSIBLE_DUPLICATE_ID'])
  self.assertEqual([r['record_id'] for r in manifest['records']],['one'])
 def test_reimport_has_zero_new_rows_and_no_mutation(self):
  store=load(ROOT/'data/performances/results.json');out,report=plan(store,load(AUDIT/'phase5-6/IMPORTED-RESULTS-MANIFEST.json'),load_registry(ROOT),'phase5-6-five-universities')
  self.assertEqual(out,store);self.assertEqual(report['inserted'],0);self.assertEqual(report['duplicates'],111)
 def test_registration_rollback_refuses_referenced_new_ids(self):
  with self.assertRaisesRegex(ValueError,'performances'):rollback_registration(ROOT,AUDIT/'phase5-6/registration-rollback.json')
 def test_registry_backup_and_rollback_in_isolated_workspace(self):
  with tempfile.TemporaryDirectory() as directory:
   root=pathlib.Path(directory);path=root/'data/registry/university-rosters.json';receipt=root/'receipt.json'
   resultpath=root/'data/performances/results.json';resultpath.parent.mkdir(parents=True);resultpath.write_text(json.dumps(empty()))
   apply(path,{'athletes':[{'id':'new'}]},receipt)
   self.assertTrue(rollback_registration(root,receipt)['rollbackReady'])
   rollback_registration(root,receipt,True);self.assertFalse(path.exists())

if __name__=='__main__':unittest.main(verbosity=2)
