"""One offline pass from immutable named rosters and field candidates to registration and profiles."""
import argparse,collections,hashlib,json,pathlib
from performance_import import atomic,load
from roster_registration import context,register
from profile_supplement import correct_cgu,plan_profiles,publish
from extended_roster_adapters import parse_school

def save(path,value):
 atomic(path,(json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode())

def process(repo,audit,write=False,extended_config=None):
 old=audit.parent/'phase5-7a'
 old_rosters=audit.parent/'phase5-6'
 roster_path=repo/'data/registry/university-rosters.json'
 profile_path=repo/'data/rosters/profile-supplements.json'
 state=load(roster_path)
 legacy={p['athleteId']:p for p in load(repo/'data/presentation/athlete-profiles.json')['profiles']}
 candidates=load(old/'profile-candidates.json')
 old_configs=load(repo/'data/rosters/sources.json')
 configs=load(extended_config or repo/'data/rosters/extended-sources.json')
 expected_paths={c['roster_url']:(old_rosters/'snapshots'/c['snapshot'],c['snapshot_sha256']) for c in old_configs}
 for group in ('nittai','asia'):
  for r in load(old/f'{group}-detail-fetch.json'):
   if r['status']=='ok':expected_paths[r['url']]=(old/'details'/f"{r['key']}.html",r['sha256'])
 for url,r in load(old/'cgu-evidence.json').items():expected_paths[url]=(old/r['path'],r['sha256'])
 hashes={}
 for url,(path,digest) in expected_paths.items():
  if hashlib.sha256(path.read_bytes()).hexdigest()!=digest:raise ValueError(f'Snapshot drift: {url}')
  hashes[url]=digest
 seasons={c['key']:c['roster_season'] for c in old_configs}
 for r in candidates:r['season']=seasons[r['school']]
 roles={}
 ordinary=load(repo/'data/performances/results.json')['results']
 old_role_names={r['name'] for r in load(old/'exceptions.json') if r['type']=='staff_or_dual_role_review'}
 for r in candidates:
  if r['school']!='cgu' or not r['athlete_id'] or r['fields']['name']['raw'] not in old_role_names:continue
  aid=r['athlete_id']
  starts=[x['id'] for x in ordinary if x['athleteId']==aid and x['universityId']==r['university_id'] and x['date'].startswith('2026')]
  roles[aid]={'name':r['fields']['name']['raw'],'status':'DUAL_ROLE_ATHLETE' if starts else 'ROLE_UNCONFIRMED','evidence':r['fields']['role'],'same_season_official_results':starts}
 assert len(roles)==7
 corrections=correct_cgu(state,candidates)
 old_values=set()
 for p in state['profiles']:
  for obs in p['optionalObservations']:
   for f in ('reading','grade','high_school'):
    if obs.get(f):old_values.add((p['athleteId'],f))
 registry,history=context(repo,state)
 new_candidates=[];excluded=[];members=[]
 for c in configs:
  athletes,staff,evidence=parse_school(c,audit/'snapshots');hashes.update(evidence)
  excluded.extend(staff);new_candidates.extend(athletes)
  for r in athletes:
   v=lambda f:(r['fields'].get(f) or {}).get('raw')
   members.append(dict(name=r['name'],university_id=r['university_id'],official=True,role='athlete',discipline='long-distance',
     source_key=c['key'],source_url=c['roster_url'],retrieved_at=c['retrieved_at'],roster_season=c['roster_season'],locator=r['locator'],
     grade=v('grade'),reading=v('reading'),high_school=v('high_school')))
 state,decisions=register(registry,history,state,members,configs)
 for r,d in zip(new_candidates,decisions):r['athlete_id']=d['athlete_id']
 previous=load(profile_path) if profile_path.exists() else {'schemaVersion':1,'profiles':[],'roles':{}}
 out,ledger=plan_profiles(previous,candidates+new_candidates,legacy,old_values,roles,hashes)
 out['roles'].update(roles)
 if write:
  if out!=previous and (audit/'profile-rollback.json').exists():raise ValueError('Profile backup already exists')
  if state!=load(roster_path) and (audit/'registry-rollback.json').exists():raise ValueError('Registry backup already exists')
  publish(roster_path,state,audit/'registry-rollback.json')
  publish(profile_path,out,audit/'profile-rollback.json')
 save(audit/'field-ledger.json',ledger)
 save(audit/'new-roster-candidates.json',new_candidates)
 save(audit/'registration-decisions.json',decisions)
 save(audit/'role-review.json',roles)
 save(audit/'excluded-roster-members.json',excluded)
 if corrections or not (audit/'field-corrections.json').exists():save(audit/'field-corrections.json',corrections)
 print(json.dumps(dict(registered=collections.Counter(d['status'] for d in decisions),fields=collections.Counter(d['status'] for d in ledger),corrections=len(corrections),roles=len(roles)),ensure_ascii=False))
 return state,out

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--audit',type=pathlib.Path,required=True);p.add_argument('--write',action='store_true');p.add_argument('--extended-config',type=pathlib.Path);args=p.parse_args()
 process(pathlib.Path(__file__).resolve().parents[1],args.audit,args.write,args.extended_config)
