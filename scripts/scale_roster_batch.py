"""Prepare or apply a multi-entrance batch from versioned local official evidence."""
import argparse, collections, hashlib, json, pathlib, re
from performance_import import load, atomic
from profile_supplement import key, plan_profiles, publish
from roster_registration import context,register
from scale_roster_adapters import parse

SCHOOLS={
 'aoyama':'青山学院', 'chuo':'中央大', 'juntendo':'順天堂', 'kokugakuin':'國學院',
 'komazawa':'駒澤', 'nodai':'東京農業', 'soka':'創価', 'teikyo':'帝京', 'tokai':'東海', 'waseda':'早稲田',
}
FULL_NAMES={'aoyama':'青山学院大学','chuo':'中央大学','juntendo':'順天堂大学','kokugakuin':'國學院大學','komazawa':'駒澤大学','nodai':'東京農業大学','soka':'創価大学','teikyo':'帝京大学','tokai':'東海大学','waseda':'早稲田大学'}

def save(path,value):
 atomic(path,(json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode())

def run(repo,audit,write=False,rebuild_fields=False):
 path=repo/'data/registry/university-rosters.json'
 ppath=repo/'data/rosters/profile-supplements.json'
 state=load(path); previous=load(ppath); legacy={x['athleteId']:x for x in load(repo/'data/presentation/athlete-profiles.json')['profiles']}
 registry,history=context(repo,state)
 found=load(audit/'fetch.json')
 for name in ['chuo','nodai','teikyo','komazawa','waseda','teikyo-profile']:
  found+=load(audit/(name+'-fetch.json'))
 evidence={}
 for r in found:
  if r['status']!='ok':continue
  body=(audit/'snapshots'/(r['key']+'.html')).read_bytes()
  if hashlib.sha256(body).hexdigest()!=r['sha256']:raise ValueError(f'Snapshot drift: {r["url"]}')
  try:html=body.decode('utf-8-sig')
  except UnicodeDecodeError:html=body.decode('cp932')
  evidence[r['key']]=(html,{'source_url':r['url'],'snapshotSha256':r['sha256']})
 details={v[1]['source_url']:(v[0],dict(v[1],stage='B')) for k,v in evidence.items() if re.fullmatch(r'(waseda|teikyo)-\d{3,}',k)}
 by_school=collections.defaultdict(list); configs=[]; ledger=[]; members=[]; candidates=[]; candidate_keys=set()
 for r in found:
  k=r['key']; school=k.split('-')[0]
  if k=='komazawa' or r['url'] in details or r['status']!='ok':continue
  candidates_uni=[u for u in registry['universities'] if u['name'].startswith(SCHOOLS[school])]
  if len(candidates_uni)!=1:raise ValueError(f'Unknown university {school}: {candidates_uni}')
  uid=candidates_uni[0]['id']; parsed=[]
  grade=(k.split('-')[1] if '-' in k else '1')+'年生'
  try:parsed=parse(dict(r,grade=grade),evidence[k][0],details)
  except (ValueError,IndexError,KeyError) as exc:
   ledger.append(dict(r,parse_error=str(exc)));continue
  config=dict(key=k,university_id=uid,university_name=FULL_NAMES[school],official_website=r['url'],
    roster_url=r['url'],roster_season=None,source_type='official-team',parser_type='scale-'+school,
    snapshot=k+'.html',scope='Official long-distance team roster / athlete cards',retrieved_at='2026-12-07',
    snapshot_sha256=r['sha256'])
  configs.append(config)
  eligible=0
  for row in parsed:
   row['school']=school
   row['university_id']=uid
   row['source_key']=k
   row['season']=None
   row['source_url']=r['url']
   if row['role']=='athlete':
    record_key=(uid,key(row['name']))
    if record_key in candidate_keys:
     row['role']='source_overlap_review'
    else:
     candidate_keys.add(record_key)
     f=lambda field:(row['fields'].get(field) or {}).get('raw')
     members.append(dict(name=row['name'],university_id=uid,official=True,role='athlete',discipline='long-distance',
      source_key=k,source_url=r['url'],retrieved_at='2026-12-07',roster_season=None,locator=row['locator'],
      grade=f('grade'),reading=f('reading'),high_school=f('high_school')))
     for v in row['fields'].values():
      v.setdefault('source_url',r['url']);v.setdefault('snapshotSha256',r['sha256']);v.setdefault('locator',row['locator']+' / '+v['label']);v.setdefault('stage','A');v['date']='2026-12-07'
     row['fields']['name']={'raw':row['rawName']}
     candidates.append(row);eligible+=1
   by_school[school].append(row)
  ledger.append(dict(r,examined=len(parsed),eligible=eligible,excluded=len(parsed)-eligible))
 new,decisions=register(registry,history,state,members,configs)
 for row,decision in zip(candidates,decisions):
  row['athlete_id']=decision['athlete_id'] if decision['status'] in ('REGISTERED_NEW','REUSED_EXISTING') else None
  if row['athlete_id'] in previous['roles'] and previous['roles'][row['athlete_id']]['status']=='ROLE_UNCONFIRMED':
   row['athlete_id']=None
 field_base=previous
 receipt_name='profile-rollback.json'
 if rebuild_fields:
  receipt=load(audit/'profile-rollback.json')
  if hashlib.sha256(ppath.read_bytes()).hexdigest()!=receipt['afterHash']:
   raise ValueError('Cannot rebuild: published profile file has drifted')
  if new!=state:raise ValueError('Field rebuild cannot modify identities')
  field_base=json.loads(receipt['before'])
  receipt_name='profile-correction-rollback.json'
 official,field_ledger=plan_profiles(field_base,candidates,legacy,set(),previous['roles'],{})
 if write:
  for obj,prior,b in [(new,state,'registry-rollback.json'),(official,previous,receipt_name)]:
   if obj!=prior and (audit/b).exists():raise ValueError(f'Existing receipt {b}')
  publish(path,new,audit/'registry-rollback.json')
  publish(ppath,official,audit/receipt_name)
  save(repo/'data/rosters/scale-sources.json',configs)
 save(audit/'source-results.json',ledger)
 save(audit/'source-candidates.json',by_school)
 save(audit/'decisions.json',decisions)
 save(audit/'fields.json',field_ledger)
 summary=collections.Counter((row['school'],d['status']) for row,d in zip(candidates,decisions))
 print(summary)
 print(collections.Counter(r['status'] for r in field_ledger))
 for r in ledger:
  if 'parse_error' in r:print(r['key'],r['parse_error'])
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--audit',type=pathlib.Path,required=True);p.add_argument('--write',action='store_true');p.add_argument('--rebuild-fields',action='store_true');a=p.parse_args()
 run(pathlib.Path(__file__).resolve().parents[1],a.audit,a.write,a.rebuild_fields)
