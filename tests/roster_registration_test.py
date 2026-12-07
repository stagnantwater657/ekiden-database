import unittest,pathlib,sys,copy,json
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from roster_registration import register,empty
from identity_matching import name
class RegistrationTests(unittest.TestCase):
 def setUp(self):
  self.reg={'athletes':[],'universities':[{'id':'u','name':'大学'}],'sources':[],'teams':[]};self.c={'key':'fixture','university_id':'u','university_name':'大学','roster_url':'https://example.org/roster','official_website':'https://example.org','snapshot_sha256':'a'*64,'scope':'long distance','retrieved_at':'2026-12-07'};self.m={'name':'田口 太郎','university_id':'u','official':True,'role':'athlete','discipline':'long-distance','source_url':self.c['roster_url'],'source_key':'fixture','locator':'row 1','retrieved_at':'2026-12-07','roster_season':2026}
 def run_registration(self,state=None,history=None,members=None):return register(self.reg,history or {},state or empty(),members or [self.m],[self.c])
 def test_minimal_official_member_registers_without_profile_pb_dob_highschool(self):
  s,d=self.run_registration();self.assertEqual(len(s['athletes']),1);self.assertEqual(d[0]['status'],'REGISTERED_NEW');self.assertIsNone(s['athletes'][0]['birthDate'])
 def test_reuses_existing_id(self):
  self.reg['athletes']=[{'id':'existing','name':'田口太郎'}];s,d=self.run_registration(history={'existing':[{'university_id':'u','date':'2020'}]});self.assertEqual(d[0]['athlete_id'],'existing');self.assertEqual(s['athletes'],[])
 def test_same_school_duplicate_isolated(self):
  self.reg['athletes']=[{'id':i,'name':'田口太郎'} for i in ['a','b']];s,d=self.run_registration(history={i:[{'university_id':'u','date':'2020'}] for i in ['a','b']});self.assertEqual(d[0]['status'],'POSSIBLE_DUPLICATE_ID');self.assertEqual(s['athletes'],[])
 def test_repeat_and_grade_change_preserve_id(self):
  s,d=self.run_registration();self.reg['athletes']=copy.deepcopy(s['athletes']);self.reg['sources']=copy.deepcopy(s['sources']);self.m.update(name='田口　太郎',grade='4年');s2,d2=self.run_registration(state=s,history={d[0]['athlete_id']:[{'university_id':'u','date':''}]});self.assertEqual(s2['athletes'],s['athletes']);self.assertEqual(d2[0]['athlete_id'],d[0]['athlete_id'])
 def test_coach_manager_sprint_excluded(self):
  for role,discipline in [('coach','long-distance'),('manager','long-distance'),('athlete','sprint')]:
   self.m.update(role=role,discipline=discipline);s,d=self.run_registration();self.assertFalse(s['athletes']);self.assertEqual(d[0]['status'],'OUT_OF_SCOPE')
 def test_counter_evidence_isolated(self):
  self.m['counter_evidence']=['verified contradiction'];s,d=self.run_registration();self.assertFalse(s['athletes']);self.assertEqual(d[0]['status'],'IDENTITY_CONFLICT')
 def test_old_registry_unmodified(self):
  before=copy.deepcopy(self.reg);self.run_registration();self.assertEqual(before,self.reg)
 def test_graduated_identity_not_deleted(self):
  s,d=self.run_registration();self.reg['athletes']=copy.deepcopy(s['athletes']);self.reg['sources']=copy.deepcopy(s['sources']);s2,_=register(self.reg,{},s,[],[self.c]);self.assertEqual(s2['athletes'],s['athletes']);self.assertEqual(s2['profiles'],s['profiles'])
 def test_different_school_not_merged(self):
  self.reg['athletes']=[{'id':'other','name':'田口太郎'}];s,d=self.run_registration(history={'other':[{'university_id':'v','date':'2020'}]});self.assertNotEqual(d[0]['athlete_id'],'other');self.assertEqual(d[0]['possible_related_ids'],['other'])
 def test_source_binding_rejected(self):
  self.m['source_url']='https://unofficial.org'
  with self.assertRaises(ValueError):self.run_registration()
if __name__=='__main__':unittest.main(verbosity=2)
