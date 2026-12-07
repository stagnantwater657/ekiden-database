import unittest,pathlib,sys,json,csv,copy,tempfile
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from roster_collect import collect
from roster_registration import context,register,rollback_registration
from roster_rematch import rematch
from performance_import import load,plan,load_registry,apply,empty
AUDIT=pathlib.Path(r'C:\Users\86152\Documents\ChatGPT\production-audit-2026-12-02')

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
  with (AUDIT/'phase5-4/PHASE5-4-UNMATCHED-CLASSIFICATION.csv').open(encoding='utf-8-sig') as f:classified=list(csv.DictReader(f))
  rows,manifest=rematch(ROOT,load(AUDIT/'phase5-3-1/PHASE5-3-1-REMATCHED-RESULTS.json')['records'],classified)
  self.assertEqual(len(rows),578);self.assertEqual(len(manifest['records']),111)
  self.assertEqual(rows,load(AUDIT/'phase5-6/university-rematched.json'))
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
