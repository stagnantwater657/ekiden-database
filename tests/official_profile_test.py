import copy, pathlib, sys, unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from roster_adapters import parse_roster
from profile_supplement import correct_cgu, plan_profiles

class OfficialProfileTests(unittest.TestCase):
 def test_cgu_kana_not_high_school(self):
  config=dict(parser_type='cgu-web-text',university_id='cgu',roster_url='https://www.example.org/roster',key='cgu',roster_season=2026,retrieved_at='2026-12-07')
  row,=parse_roster('L1: メンバー\nL2: 4年生\nL3: * 【12†試験 選手（ｼｹﾝ ｾﾝｼｭ）】\nL4: [Input] スタッフ\nL5: 【13†別人（べつじん）】',config)
  self.assertEqual(row['reading'],'ｼｹﾝ ｾﾝｼｭ');self.assertIsNone(row['high_school'])
 def test_correction_requires_exact_kana_and_cgu_source(self):
  state={'profiles':[{'athleteId':'id','optionalObservations':[{'sourceId':'roster-cgu-fake','high_school':'ｾﾝｼｭ'},{'sourceId':'other','high_school':'ｾﾝｼｭ'}]}]}
  row={'school':'cgu','athlete_id':'id','fields':{'reading':{'raw':'センシュ'},'high_school':{'raw':'高校'}}}
  change,=correct_cgu(state,[row])
  self.assertEqual(change['before']['high_school'],'ｾﾝｼｭ')
  self.assertIsNone(change['after']['high_school'])
  self.assertEqual(state['profiles'][0]['optionalObservations'][1]['high_school'],'ｾﾝｼｭ')
  self.assertEqual(correct_cgu(state,[row]),[])
 def test_conflict_and_role_hold_never_publish(self):
  state={'profiles':[]}
  base={'school':'cgu','university_id':'u','athlete_id':'id','fields':{'name':{'raw':'選手'},'high_school':{'raw':'別の学校','source_url':'https://example.org/','date':'2026-12-07','locator':'table'}}}
  out,ledger=plan_profiles(state,[base],{'id':{'highSchool':{'value':'旧学校'}}},{},{},{'https://example.org/':'a'*64})
  self.assertEqual(ledger[0]['status'],'FIELD_CONFLICT');self.assertEqual(out['profiles'][0]['facts'],[])
  out,ledger=plan_profiles(state,[base],{},{},{'id':{'status':'ROLE_UNCONFIRMED'}},{})
  self.assertEqual(ledger[0]['status'],'ROLE_HOLD');self.assertEqual(out,state)
 def test_observation_replay_is_idempotent(self):
  row={'school':'cgu','university_id':'u','athlete_id':'id','fields':{'name':{'raw':'選手'},'grade':{'raw':'2年','date':'2026-12-07','source_url':'https://example.org/', 'locator':'table'}}}
  hashes={'https://example.org/':'a'*64}
  old={'profiles':[]};out,_=plan_profiles(old,[row],{},{},{},hashes)
  again,ledger=plan_profiles(out,[row],{},{},{},hashes)
  self.assertEqual(out,again);self.assertEqual(ledger[0]['status'],'ALREADY_PRESENT')
  self.assertEqual(old,{'profiles':[]})

if __name__=='__main__':unittest.main()
