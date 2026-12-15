import unittest,sys,pathlib,copy,tempfile,json
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'));import performance_import as p
AUDIT=pathlib.Path(r'C:\Users\86152\Documents\ChatGPT\production-audit-2026-12-02');MAN=p.load(AUDIT/'phase5-3-1/PHASE5-3-1-IMPORT-READY-MANIFEST.json');REG=p.load(ROOT/'data/registry/entities.json')
class ImportTests(unittest.TestCase):
 # Rebuild the historical state in memory. Its input cannot open a new batch.
 def test_historical_input_cannot_open_new_batch(self):
  with self.assertRaisesRegex(ValueError,'New ordinary'):p.plan(p.empty(),MAN,REG,'new')
 def test_source_verification_and_import(self):
  out,r=p._reconstruct(p.empty(),MAN,REG,'test');self.assertEqual(r['inserted'],29);self.assertEqual(len({x['athleteId'] for x in out['results']}),27)
 def test_idempotent(self):
  out,_=p._reconstruct(p.empty(),MAN,REG,'test');again,r=p.plan(out,MAN,REG,'test');self.assertEqual(out,again);self.assertEqual(r['inserted'],0)
 def test_no_mutation(self):
  before=copy.deepcopy(MAN);p._reconstruct(p.empty(),MAN,REG,'test');self.assertEqual(before,MAN)
 def test_nonfinish_rejected(self):
  for status in ['DNS','DNF','DQ']:
   m=copy.deepcopy(MAN);m['records'][0]['source_record']['status']=status
   with self.assertRaises(ValueError):p._reconstruct(p.empty(),m,REG,'test')
 def test_raw_nonfinish_rejected(self):
  m=copy.deepcopy(MAN);m['records'][0]['source_record']['raw_record']['Comment']='DQ'
  with self.assertRaises(ValueError):p._reconstruct(p.empty(),m,REG,'test',verify_sources=False)
 def test_unknown_id_rejected(self):
  m=copy.deepcopy(MAN);m['records'][0]['athlete_id']='new-id'
  with self.assertRaises(ValueError):p._reconstruct(p.empty(),m,REG,'test')
 def test_counter_evidence_rejected(self):
  m=copy.deepcopy(MAN);m['records'][0]['counter_evidence']=['conflict']
  with self.assertRaises(ValueError):p._reconstruct(p.empty(),m,REG,'test')
 def test_time_tampering(self):
  m=copy.deepcopy(MAN);m['records'][0]['source_record']['finish_time_milliseconds']+=10
  with self.assertRaises(ValueError):p._reconstruct(p.empty(),m,REG,'test')
 def test_hash_tampering(self):
  m=copy.deepcopy(MAN);m['records'][0]['source_record']['source_file_sha256']='x'
  with self.assertRaises(ValueError):p._reconstruct(p.empty(),m,REG,'test')
 def test_pointer_tampering(self):
  m=copy.deepcopy(MAN);m['records'][0]['source_record']['raw_record']['Kiroku']='0:01'
  with self.assertRaises(ValueError):p._reconstruct(p.empty(),m,REG,'test')
 def test_event_specification(self):
  m=copy.deepcopy(MAN);m['records'][0]['source_record']['distance']=100
  with self.assertRaises(ValueError):p._reconstruct(p.empty(),m,REG,'test')
 def test_duplicate_conflict(self):
  out,_=p._reconstruct(p.empty(),MAN,REG,'test');out['results'][0]['timeMilliseconds']+=10
  with self.assertRaises(ValueError):p.plan(out,MAN,REG,'test')
 def test_batch_reuse_rejected(self):
  out,_=p._reconstruct(p.empty(),MAN,REG,'test');m=copy.deepcopy(MAN);m['note']='changed'
  with self.assertRaises(ValueError):p.plan(out,m,REG,'test')
 def test_atomic_write_and_rollback(self):
  with tempfile.TemporaryDirectory() as tmp:
   target=pathlib.Path(tmp)/'results.json';backup=pathlib.Path(tmp)/'backup.json';target.write_text('original')
   p.apply(target,p.empty(),backup);self.assertFalse(p.rollback(target,backup)['written']);p.rollback(target,backup,True);self.assertEqual(target.read_text(),'original')
 def test_rollback_new_store(self):
  with tempfile.TemporaryDirectory() as tmp:
   target=pathlib.Path(tmp)/'results.json';backup=pathlib.Path(tmp)/'backup.json';p.apply(target,p.empty(),backup);p.rollback(target,backup,True);self.assertFalse(target.exists())
 def test_rollback_drift_rejected(self):
  with tempfile.TemporaryDirectory() as tmp:
   target=pathlib.Path(tmp)/'results.json';backup=pathlib.Path(tmp)/'backup.json';p.apply(target,p.empty(),backup);target.write_text('changed')
   with self.assertRaises(ValueError):p.rollback(target,backup,True)
 def test_backup_not_overwritten(self):
  with tempfile.TemporaryDirectory() as tmp:
   target=pathlib.Path(tmp)/'results.json';backup=pathlib.Path(tmp)/'backup.json';p.apply(target,p.empty(),backup)
   with self.assertRaises(ValueError):p.apply(target,{'different':True},backup)
 def test_protected_baseline(self):
  for path,h in p.load(AUDIT/'phase5-4/protected-baseline.json').items():self.assertEqual(p.filehash(path),h)
 def test_store_matches_manifest(self):
  expected,_=p._reconstruct(p.empty(),MAN,REG,'phase5-4-first-results',imported_on='2026-12-07');actual=p.load(ROOT/'data/performances/results.json');self.assertEqual(expected['results'],actual['results'][:29]);self.assertEqual(expected['batches'][0],actual['batches'][0])
if __name__=='__main__':unittest.main(verbosity=2)
