"""Persistent official university roster registration; UUIDs independent of race/year/school.
The supplemental registry is atomic and append-only; original registry objects remain immutable.
"""
import copy,json,pathlib,uuid
from identity_matching import Matcher,name,ordinary_context
from ordinary_identity import name_key
from performance_import import active_context,atomic,load,digest,apply,rollback
from reviewed_identity import reviewed_context

def context(repo,state,*,historical_results=False):
 reg,history,merges=_input_context(repo,state,historical_results=historical_results)
 return reviewed_context(reg,history,merges)

def _input_context(repo,state,*,historical_results):
 base=load(repo/'data/registry/entities.json');reg=copy.deepcopy(base)
 for key in ['athletes','sources','universities']:
  reg[key].extend(state.get(key,[]))
 reg,history=active_context(repo,reg)
 merges=load(repo/'data/registry/athlete-merges.json')
 reviewed={aid for group in merges.get('reviewedGroups',[])
           for aid in [group['primaryId'], *(o['id'] for o in group['retired'])]}
 reviewed.update(a['id'] for g in merges.get('guestReturns',[]) for a in g['appearances'])
 if historical_results or reviewed:
  # The distinct ID for an approved namesake can live only in the ordinary
  # registry. Use actual race dates, not a later roster, for its affiliation.
  ordinary=load(repo/'data/registry/ordinary-athletes.json')
  roster_ids=reviewed
  if not historical_results:
   # Include independent cards matching a reviewed name or alias. Their
   # own dated results establish affiliation, never the reviewed school.
   names={name_key(r['name']) for g in merges.get('reviewedGroups',[]) for r in [g,*g['retired']]}
   names.update(name_key(g['name']) for g in merges.get('guestReturns',[]))
   retired_ids={r['retiredId'] for r in merges.get('ordinaryRedirects',[])}
   roster_ids=reviewed | {a['id'] for a in ordinary['athletes'] if a['id'] not in retired_ids
                          and any(name_key(n) in names for n in [a['name'],*a.get('aliases',[])])}
  reg['athletes'].extend(a for a in ordinary['athletes'] if historical_results or a['id'] in roster_ids)
  reg['sources'].extend(ordinary['sources'])
  store=load(repo/'data/performances/results.json')
  results=store['results']
  if reviewed:
   retired={o['id'] for group in merges.get('reviewedGroups',[]) for o in group['retired']}
   batches=[b['id'] for b in store['batches']]
   if batches.count(merges.get('reviewedAfterBatch'))!=1:raise ValueError('Unknown review boundary')
   cutoff=batches.index(merges['reviewedAfterBatch'])+1
   sealed={rid for b in store['batches'][:cutoff] for rid in b['recordIds']}
   if any(r['athleteId'] in retired and r['id'] not in sealed for r in results):
    raise ValueError('Retired card on a new performance')
  if historical_results:
   profiles=state['profiles']+load(repo/'data/presentation/athlete-profiles.json')['profiles']
   reg['ordinary_match_profiles']=[p['athleteId'] for p in profiles]
   reg=ordinary_context(reg,merges,state['profiles'],results)
   reg['ordinary_corrections']=merges.get('ordinaryCorrections',[])
  active={a['id'] for a in reg['athletes']}
  for result in results:
   aid=result['athleteId']
   if not historical_results and aid not in roster_ids:continue
   if aid not in active:raise ValueError(f'Inactive ordinary result identity: {aid}')
   history.setdefault(aid,[]).append(dict(university_id=result['universityId'],date=result['date'],
                                         source_record_id=result['identity']['sourceRecordId'],
                                         source_row=(result['source']['sha256'],result['source']['pointer'])))
 for profile in state.get('profiles',[]):
  for evidence in profile['identitySources']:
   # A roster observation establishes a school association for identity registration.
   # A result dated before the observation needs separate historical evidence.
   observed=evidence.get('retrievedAt')
   if historical_results and not observed:continue
   history.setdefault(profile['athleteId'],[]).append({'university_id':evidence['universityId'],'date':observed if historical_results else '', 'source_id':evidence['sourceId'],'effective_dates':'unknown; official roster affiliation'})
 return reg,history,merges

def register(registry,history,state,members,configs):
 state=copy.deepcopy(state);reg=copy.deepcopy(registry);history=copy.deepcopy(history);decisions=[]
 source_map={c['key']:c for c in configs};aliases={u['id']:u['id'] for u in reg['universities']}
 for m in members:
  if not m.get('official') or m.get('role')!='athlete' or m.get('discipline') not in ('long-distance','middle-long-distance','ekiden'):
   decisions.append({'name':m['name'],'status':'OUT_OF_SCOPE'});continue
  c=source_map[m['source_key']];sid='roster-'+c['key']+'-'+c['snapshot_sha256'][:12]
  if m['university_id']!=c['university_id'] or m['source_url']!=c['roster_url']:raise ValueError('Roster source binding mismatch')
  matcher=Matcher(reg,history,aliases)
  result=matcher.match({'record_id':m.get('record_id',name(m['name'])[0]),'athlete_name_original':m['name'],'school_name_original':m['university_id'],'race_date':m['retrieved_at']})
  result.update(name=m['name'],university_id=m['university_id'],source_id=sid,locator=m['locator'])
  if m.get('counter_evidence'):result['status']='IDENTITY_CONFLICT';decisions.append(result);continue
  if result['status'] in ['POSSIBLE_DUPLICATE_ID','UNCONFIRMED_NAME_VARIANT','IDENTITY_CONFLICT','SCHOOL_MISSING_OR_UNRESOLVED']:decisions.append(result);continue
  # A newly resolved ID does not retroactively register a previously held
  # member of an already processed roster. New snapshots remain eligible.
  if (result['athlete_id'] in reg.get('merged_primary_ids',[]) and c in state['snapshots']
      and not any(p['athleteId']==result['athlete_id'] and any(e['sourceId']==sid for e in p['identitySources']) for p in state['profiles'])):
   result.update(athlete_id=None,status='ARCHIVED_ROSTER_HOLD',review_required=True,
                 audit_marker='ARCHIVED_ROSTER_HOLD',reason='No prior enrollment from this snapshot')
   decisions.append(result);continue
  if not any(s['id']==sid for s in reg['sources']):
   source={'id':sid,'title':c['university_name']+' 公式長距離名簿','url':c['roster_url'] if c['roster_url'].startswith('https://') else c['official_website'],'collectedAt':c['retrieved_at'],'locator':c['scope']+'; roster '+c['roster_url'],'coverage':'大学公式長距離選手の身份；PBは別途審査','revision':c['snapshot_sha256']}
   state['sources'].append(source);reg['sources'].append(source)
  aid=result['athlete_id']
  if not aid:
   aid='athlete-'+str(uuid.uuid4());athlete={'id':aid,'name':m['name'],'birthDate':None,'sourceId':sid};state['athletes'].append(athlete);reg['athletes'].append(athlete);result.update(status='REGISTERED_NEW',athlete_id=aid,possible_related_ids=result['name_candidate_ids'])
  else:result['status']='REUSED_EXISTING'
  result.update(review_required=False,reason=result['status'],audit_marker='OFFICIAL_ROSTER_NAME_UNIVERSITY')
  profile=next((p for p in state['profiles'] if p['athleteId']==aid),None)
  if profile is None:
   profile={'athleteId':aid,'registeredName':next(a['name'] for a in reg['athletes'] if a['id']==aid),'identitySources':[],'optionalObservations':[]};state['profiles'].append(profile)
  evidence={'universityId':m['university_id'],'sourceId':sid,'sourceUrl':m['source_url'],'locator':m['locator'],'season':m['roster_season'],'retrievedAt':m['retrieved_at']}
  if evidence not in profile['identitySources']:profile['identitySources'].append(evidence)
  observation={k:m.get(k) for k in ['grade','reading','high_school','published_marks']};observation['sourceId']=sid
  if observation not in profile['optionalObservations']:profile['optionalObservations'].append(observation)
  history.setdefault(aid,[]).append({'university_id':m['university_id'],'date':'','source_id':sid})
  decisions.append(result)
 for c in configs:
  if c not in state['snapshots']:state['snapshots'].append(c)
 return state,decisions

def empty():return dict(schemaVersion=1,athletes=[],sources=[],profiles=[],snapshots=[])
def rollback_registration(repo,receipt,write=False):
 path=repo/'data/registry/university-rosters.json';current=load(path);saved=load(receipt)
 prior=json.loads(saved['before']) if saved['before'] else empty()
 removed={a['id'] for a in current['athletes']}-{a['id'] for a in prior['athletes']}
 results=load(repo/'data/performances/results.json')['results']
 if any(r['athleteId'] in removed for r in results):raise ValueError('Rollback imported performances before their registered identities')
 return rollback(path,receipt,write)
def main():
 import argparse
 p=argparse.ArgumentParser();p.add_argument('--repo',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[1]);p.add_argument('--members');p.add_argument('--decisions');p.add_argument('--backup');p.add_argument('--rollback',action='store_true');p.add_argument('--write',action='store_true');a=p.parse_args()
 if a.rollback:
  if not a.backup:p.error('--backup required for rollback')
  print(json.dumps(rollback_registration(a.repo,a.backup,a.write)));return
 if not a.members or not a.decisions:p.error('--members and --decisions required')
 path=a.repo/'data/registry/university-rosters.json';state=load(path) if path.exists() else empty();reg,hist=context(a.repo,state);out,decisions=register(reg,hist,state,load(a.members),load(a.repo/'data/rosters/sources.json'))
 written=False
 if a.write and out!=state:
  if not a.backup:p.error('--backup required for a changed registry')
  written=apply(path,out,a.backup)
 atomic(a.decisions,(json.dumps(decisions,ensure_ascii=False,indent=2)+'\n').encode());print(json.dumps({'new_ids':len(out['athletes'])-len(state['athletes']),'profiles':len(out['profiles']),'written':written}))
if __name__=='__main__':main()
