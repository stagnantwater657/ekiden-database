"""Independent performance store: preview, atomic import, idempotency and guarded rollback.
Never writes registry, editions, athlete profiles, PBs or source snapshots.
"""
import argparse, copy, datetime, hashlib, json, os, pathlib, re, tempfile
if __package__:
 from .identity_matching import canonical_context, ordinary_context
 from .reviewed_attempts import attempt_key, distinct_attempts
else:
 from identity_matching import canonical_context, ordinary_context
 from reviewed_attempts import attempt_key, distinct_attempts
EVENTS={'5000m':('track',5000),'10000m':('track',10000),'half-marathon':('road',21097.5),'5km':('road',5000),'10km':('road',10000),'marathon':('road',42195)}
def load(p):return json.loads(pathlib.Path(p).read_text(encoding='utf-8-sig'))
def digest(v):return hashlib.sha256(json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def filehash(p):return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
def pointer(v,p):
 for token in p.split('/')[1:]:
  token=token.replace('~1','/').replace('~0','~');v=v[int(token)] if isinstance(v,list) else v[token]
 return v
def natural(r):
 base=(r['athleteId'],r['meetId'],r['date'],r['event'],str(r['heat']),r['round'])
 attempt=attempt_key(r)
 return (*base,attempt) if attempt else base
def finish_conflict(a,b):
 # The first date of a meet interval is only a lower bound. A source with
 # a precise day inside that interval can still describe the same finish.
 if a['date']>b.get('dateEnd',b['date']) or b['date']>a.get('dateEnd',a['date']):return False
 if distinct_attempts((a,b)):return False
 return (a['timeMilliseconds']==b['timeMilliseconds'] or
         (a['meetId'],str(a['heat']),a['round'])==(b['meetId'],str(b['heat']),b['round']))
def empty():return {'schemaVersion':1,'results':[],'batches':[]}
def public_provenance(value):
 # Keep machine paths in private source manifests while preserving evidence locators.
 if isinstance(value, dict):
  return {key:public_provenance(item) for key,item in value.items()}
 if isinstance(value, list):
  return [public_provenance(item) for item in value]
 if isinstance(value, str) and (value.startswith('/') or len(value)>2 and value[1:3] in (':/', ':\\')):
  if value.startswith('/') and not value.endswith('.json'):
   return value
  parts=value.replace('\\','/').split('/')
  if 'data' in parts:
   return '/'.join(parts[parts.index('data'):])
  return parts[-1]
 return value

def document_row(r):
 return ('source_format' in r or 'source_entry' in r
         or r['source_record_pointer'].startswith(('/pdf/', '/html/'))
         or r['source_id'].startswith('document-'))

def convert(m,athletes,universities,verify_sources=True,*,documents=None):
 r=m['source_record']
 if m['status'] not in ('AUTO_MATCHED','HUMAN_APPROVED') or m['athlete_id'] not in athletes:raise ValueError('Unconfirmed identity')
 if m.get('counter_evidence'):raise ValueError('Identity counter evidence')
 if m['university_id'] not in universities:raise ValueError('Unknown university')
 if r['status']!='FINISHED' or not r['valid_finish'] or r['parse_errors']:raise ValueError('Invalid finish')
 raw_status=r['raw_record']
 if raw_status.get('DnsFlg')=='1' or re.search(r'(?<![A-Z])(DNS|DNF|DQ|DSQ|NM)(?![A-Z])|欠|途中棄権|失格',','.join(str(raw_status.get(k,'')) for k in ['Kiroku','Comment','Biko']).upper()):raise ValueError('Raw nonfinish cannot be imported')
 event=r['event_type']
 if event not in EVENTS or r['distance']!=EVENTS[event][1] or r['distance_unit']!='m':raise ValueError('Unsupported event specification')
 if datetime.date.fromisoformat(r['race_date']).isoformat()!=r['race_date']:raise ValueError('Expected YYYY-MM-DD')
 dates={'date':r['race_date']}
 if 'race_date_end' in r:
  end=r['race_date_end']
  if (not document_row(r) or not isinstance(end,str) or datetime.date.fromisoformat(end).isoformat()!=end
      or end<=r['race_date']):raise ValueError('Invalid official meet date interval')
  dates['dateEnd']=end
 ms=r['finish_time_milliseconds']
 if type(ms)!=int or ms<=0:raise ValueError('Invalid time')
 mark=re.fullmatch(r'(\d+):([0-5]\d)(?::([0-5]\d))?(?:\.(\d{1,3}))?',r['finish_time'])
 if not mark:raise ValueError('Invalid time format')
 a,b,c,f=mark.groups();parsed=(int(a)*(3600 if c else 60)+int(b)*(60 if c else 1)+int(c or 0))*1000+int((f or '').ljust(3,'0') or 0)
 if parsed!=ms:raise ValueError('Time mismatch')
 if not r['source_record_pointer'].startswith('/'):raise ValueError('Missing source')
 is_document=document_row(r)
 if not r['source_url'].startswith('https://'):
  if __package__:from .performance_documents import Catalogue,FORMAT
  else:from performance_documents import Catalogue,FORMAT
  # Explicitly reviewed single finals omit the heat. Catalogue.verify still
  # re-reads the pinned document, physical column, heading and finish line.
  layout=(documents.entries.get(r.get('source_entry'),{}).get('layout')
          if type(documents) is Catalogue else None)
  single=(r.get('heat') is None and r.get('rank_scope')=='overall'
          and ((layout in ('nssu-2025-single','rescan-track-nssu-single','rescan-track-regional',
                         'rescan-track21-kyushu','rescan-track-2022-kyushu')
                and r.get('round')=='final')
               or (layout=='rescan-road-hakodate' and r.get('round')=='unknown'
                   and event in ('half-marathon','marathon'))))
  # The catalogue also verifies the exact page bytes and reparses this locator.
  prefix='/html/' if layout=='http-html-matsudo' else '/pdf/'
  if (not r['source_url'].startswith('http://') or not is_document or type(documents) is not Catalogue
      or r.get('source_format')!=FORMAT or not r['source_record_pointer'].startswith(prefix)
      or (not single and (type(r.get('heat')) is not int or r['heat']<=0))):raise ValueError('Unverified HTTP result')
 if is_document:
  if not verify_sources or documents is None:raise ValueError('Verified document catalogue required')
  documents.verify(m)
 elif verify_sources:
  if filehash(r['source_file'])!=r['source_file_sha256']:raise ValueError('Source hash mismatch')
  raw=pointer(load(r['source_file']),r['source_record_pointer'])
  if raw!=r['raw_record']:raise ValueError('Source row mismatch')
  if raw.get('Kiroku')!=r['finish_time']:raise ValueError('Raw mark mismatch')
 return {'id':'performance-'+digest([r['source_id'],r['source_record_pointer']])[:24],'athleteId':m['athlete_id'],'observedName':r['athlete_name_original'],'registeredName':m['registered_name'],'universityId':m['university_id'],'observedAffiliation':r['school_name_original'],'meetId':r['race_id'].removeprefix('candidate-'),'meetName':r['race_name'],**dates,'event':event,'surface':EVENTS[event][0],'distanceMetres':EVENTS[event][1],'indoor':r['indoor'],'variant':r['event_variant'],'heat':r['heat'],'round':r['round'],'timeMilliseconds':ms,'timeOriginal':r['finish_time'],'precision':r['time_precision'],'rank':r['rank'],'rankScope':r['rank_scope'],'status':'finished','identity':{'marker':m['audit_marker'],'ruleVersion':m['rule_version'],'sourceRecordId':m['record_id'],'approval':public_provenance(m.get('historical_approval'))},'source':{'id':r['source_id'],'url':r['source_url'],'snapshotPath':public_provenance(r['source_file']),'sha256':r['source_file_sha256'],'pointer':r['source_record_pointer']}}
def prior_assignments(registry,batches,previous,results):
 """Rebuild only the pre-correction evidence of a sealed document batch."""
 later={b['id'] for b in batches[batches.index(previous)+1:]}
 changes=[c for c in registry.get('ordinary_corrections',[]) if c['effectiveBatch'] in later]
 if not changes:return registry
 history=registry['document_history'].copy()
 athletes={a['id']:a for a in registry['athletes']}
 anchors,unresolved=registry['competition_evidence']
 anchors=anchors.copy()
 index={r['id']:r for r in results}
 for change in changes:
  r=index[change['id']]
  origin=(r['source']['sha256'],r['source']['pointer'])
  current,old=change['new'],change['old']
  rid=r['identity']['sourceRecordId']
  if (current!=r['athleteId'] or r['universityId']!=change['university'] or rid!=change['source']
      or current==old or r['registeredName']!=change['newName']):
   raise ValueError('Mismatched prior assignment')
  item=dict(university_id=r['universityId'],date=r['date'],source_record_id=rid,source_row=origin)
  if history.get(current,[]).count(item)!=1:raise ValueError('Missing reassigned evidence')
  history[current]=[h for h in history[current] if h!=item]
  history[old]=[*history.get(old,[]),item]
  if (current,rid) in anchors:anchors[old,rid]=anchors.pop((current,rid))
  if old in registry.get('retired_to_primary',{}):
   if registry['retired_to_primary'][old]!=current:raise ValueError('Unknown retired card')
   athletes[old]=registry['retired_cards'][old]
   athletes[current]=registry['original_roster'][current]
   # Restore only starts actually made under this old ID, not its
   # successor's independent starts or any later team affiliation.
   starts=registry.get('retired_starts',{}).get(old,set())
   own=[h for h in history[current] if h.get('result_id') in starts]
   if own:
    history[current]=[h for h in history[current] if h not in own]
    history[old].extend(own)
  if old not in athletes:raise ValueError('Unknown prior card')
  if athletes[old]['name']!=change['oldName']:raise ValueError('Prior registered name changed')
 return dict(registry,document_history=history,athletes=list(athletes.values()),
             competition_evidence=(anchors,unresolved))

def document_replay_registry(registry,batches,previous,incoming,version,results):
 # Only the rows originally inserted here can be subtracted. Earlier duplicates
 # and all independent roster and edition evidence are retained.
 owned=set(previous['recordIds'])
 rows={r['id']:r for r in incoming if r['id'] in owned}
 if (previous['ruleVersion']!=version or list(rows)!=previous['recordIds']
     or any(b['id']==previous['id'] or owned.intersection(b['recordIds']) for b in batches if b is not previous)):
  raise ValueError('Document batch provenance conflict')
 registry=prior_assignments(registry,batches,previous,registry.get('live_results',results))
 history=registry['document_history'].copy()
 for r in rows.values():
  aid=r['athleteId']
  evidence=dict(university_id=r['universityId'],date=r['date'],
                source_record_id=r['identity']['sourceRecordId'],
                source_row=(r['source']['sha256'],r['source']['pointer']))
  if evidence in history.get(aid,[]):
   history[aid]=history[aid].copy()
   history[aid].remove(evidence)
 # A registration replay must still derive its original unique-name marker
 # after later same-school document batches. Exclude only proven later
 # ordinary rows for the exact cards first registered in this batch.
 anchors=registry.get('document_cards',{})
 original={r['athleteId']:r['universityId'] for r in rows.values()
           if r['identity']['marker']=='AUTO_MATCHED_UNIQUE_REGISTERED_NAME'
           and anchors.get(r['athleteId'])==(r['universityId'],(r['source']['sha256'],r['source']['pointer']))}
 if original:
  later={k for b in batches[batches.index(previous)+1:] for k in b['recordIds']}
  for r in results:
   aid=r['athleteId']
   if aid not in original or r['id'] not in later or r['universityId']!=original[aid]:continue
   src=r['source']
   if (src['id']!='document-'+src['sha256'] or r['id']!='performance-'+digest([src['id'],src['pointer']])[:24]
       or r['identity']['marker'] not in ('AUTO_MATCHED_NAME_UNIVERSITY','AUTO_MATCHED_RACE_DAY_CARD','AUTO_MATCHED_RACE_DAY_RESULT')):continue
   evidence=dict(university_id=r['universityId'],date=r['date'],source_record_id=r['identity']['sourceRecordId'],
                 source_row=(src['sha256'],src['pointer']))
   if evidence in history.get(aid,[]):
    history[aid]=history[aid].copy()
    history[aid].remove(evidence)
 # Backfills must not move the earliest evidence of an older race-day
 # decision. Remove only verifiable later v2/v3 rows for the same ID and school.
 schools={r['athleteId']:r['universityId'] for r in rows.values()}
 later={k for b in batches[batches.index(previous)+1:] if b['ruleVersion'] in ('university-results-v2','university-results-v3')
        for k in b['recordIds']}
 for row in results:
  aid=row['athleteId']
  if row['id'] not in later or schools.get(aid)!=row['universityId']:continue
  src=row['source'];identity=row['identity']
  if (identity['ruleVersion'] not in ('university-results-v2','university-results-v3') or not identity['marker'].startswith('AUTO_MATCHED_BULK_')
      or src['id']!='document-'+src['sha256'] or row['id']!='performance-'+digest([src['id'],src['pointer']])[:24]):continue
  evidence=dict(university_id=row['universityId'],date=row['date'],source_record_id=identity['sourceRecordId'],
                source_row=(src['sha256'],src['pointer']))
  if evidence in history.get(aid,[]):
   history[aid]=history[aid].copy()
   history[aid].remove(evidence)
 # A new same-name card for a different university must not change the
 # number of candidates seen by an older matcher on replay. Only omit
 # cards born in a verified later v3 batch with no independent history.
 anchors=registry.get('document_cards',{})
 added={r['athleteId'] for r in results if r['id'] in later
        and r['identity']['ruleVersion']=='university-results-v3'
        and r['identity']['marker']=='AUTO_MATCHED_BULK_NEW'
        and anchors.get(r['athleteId'])==(r['universityId'],(r['source']['sha256'],r['source']['pointer']))}
 later_origins={(r['source']['sha256'],r['source']['pointer']) for r in results if r['id'] in later}
 absent={aid for aid in added if history.get(aid) and
         all(item.get('source_row') in later_origins for item in history[aid])}
 return dict(registry,document_history=history,
             athletes=[a for a in registry['athletes'] if a['id'] not in absent])

def plan(store,manifest,registry,batch_id,verify_sources=True,imported_on=None,*,catalog=None,catalog_sha256=None):
 """New batches have one policy. Older versions may only replay their recorded input."""
 if __package__:from .ordinary_identity import VERSION
 else:from ordinary_identity import VERSION
 if not verify_sources:raise ValueError('Verified sources required')
 prior=next((b for b in store['batches'] if b['id']==batch_id),None)
 if not prior:
  if manifest.get('rule_version')!=VERSION or any(m.get('rule_version')!=VERSION for m in manifest['records']):
   raise ValueError('New ordinary batches require '+VERSION)
  if not catalog or not catalog_sha256 or not verify_sources:raise ValueError('Verified document catalogue required')
 elif prior['ruleVersion']!=manifest.get('rule_version') or prior['inputHash']!=digest(manifest):
  raise ValueError('Batch ID content conflict')
 if prior:
  # A sealed legacy manifest can name a now retired card. Verify it in the
  # original view only; the current store is never replaced by that view.
  snapshot,original=legacy_view(store,registry,prior)
  if snapshot is not store or original is not registry:
   if catalog:original=dict(original,live_results=store['results'])
   _,report=_reconstruct(snapshot,manifest,original,batch_id,verify_sources,imported_on,
                         catalog=catalog,catalog_sha256=catalog_sha256)
   if report['inserted']:raise ValueError('Historical view is read-only')
   return copy.deepcopy(store),report
 return _reconstruct(store,manifest,registry,batch_id,verify_sources,imported_on,
                     catalog=catalog,catalog_sha256=catalog_sha256)


def legacy_view(store,registry,prior):
 if 'before_review' in registry:
  ids=[b['id'] for b in store['batches']]
  if ids.index(prior['id'])<=ids.index(registry['reviewed_after_batch']):
   registry=dict(registry['before_review'],ordinary_corrections=registry.get('ordinary_corrections',[]))
 later={b['id'] for b in store['batches'][store['batches'].index(prior)+1:]}
 changes={c['id']:c for c in registry.get('ordinary_corrections',[])
          if c['effectiveBatch'] in later and c['id'] in prior['recordIds']}
 if not changes:return store,registry
 results=[]
 athletes={a['id']:a for a in registry['athletes']}
 for row in store['results']:
  if row['id'] in changes:
   c=changes.pop(row['id'])
   if (row['athleteId']!=c['new'] or row['registeredName']!=c['newName']
       or c['new'] not in athletes or row['identity']['sourceRecordId']!=c['source']
       or row['universityId']!=c['university']):
    raise ValueError('Invalid current assignment')
   row=dict(row,athleteId=c['old'],registeredName=c['oldName'])
   if digest(row)!=c['originalDigest']:raise ValueError('Changed historical performance')
   athletes.setdefault(c['old'],dict(id=c['old'],name=c['oldName']))
  results.append(row)
 if changes:raise ValueError('Missing historical performance')
 return dict(store,results=results),dict(registry,athletes=list(athletes.values()))

def _reconstruct(store,manifest,registry,batch_id,verify_sources=True,imported_on=None,*,catalog=None,catalog_sha256=None):
 """Reconstruct a historical state for validation. Only plan() admits new batches."""
 if __package__:from .bulk_identity import VERSION as bulk_version
 else:from bulk_identity import VERSION as bulk_version
 if __package__:from .ordinary_identity import VERSION as ordinary_version,OrdinaryIdentities
 else:from ordinary_identity import VERSION as ordinary_version,OrdinaryIdentities
 if catalog and manifest.get('rule_version') not in ('5.3.1-name-university-v1',bulk_version,ordinary_version):
  raise ValueError('Unknown performance rule version')
 if not catalog and (manifest.get('rule_version') in (bulk_version,ordinary_version) or any(
     m.get('rule_version') in (bulk_version,ordinary_version) or str(m.get('audit_marker','')).startswith('AUTO_MATCHED_BULK_')
     for m in manifest['records'])):raise ValueError('Bulk identity requires original documents')
 if store.get('schemaVersion')!=1:raise ValueError('Unsupported store')
 athletes={a['id'] for a in registry['athletes']};universities={u['id'] for u in registry['universities']}
 documents=None
 if catalog is not None or catalog_sha256 is not None:
  if not catalog or not catalog_sha256 or not verify_sources:raise ValueError('Missing document verification inputs')
  if __package__:from .performance_documents import Catalogue,DocumentIdentities
  else:from performance_documents import Catalogue,DocumentIdentities
  documents=Catalogue(catalog,catalog_sha256)
  if not manifest['records'] or not all(document_row(m['source_record']) for m in manifest['records']):
   raise ValueError('Use a separate document batch')
 incoming=[convert(m,athletes,universities,verify_sources,documents=documents) for m in manifest['records']]
 if documents:
  for row,match in zip(incoming,manifest['records']):
   if match.get('support_record_id') is not None:
    row['identity']['supportRecordId']=match['support_record_id']
 ids={r['id']:r for r in store['results']};keys={natural(r):r for r in store['results']};new=[];duplicates=[]
 if len(ids)!=len(store['results']) or len(keys)!=len(store['results']):raise ValueError('Corrupt duplicate store')
 # One physical finish can appear in both a full ranking and a university list.
 finishes={}
 if documents:
  for row in store['results']:
   aid=registry.get('reviewed_targets',{}).get(row['athleteId'],row['athleteId'])
   finishes.setdefault((aid,row['event']),[]).append(row)
 for r in incoming:
  existing=ids.get(r['id']) or keys.get(natural(r))
  if existing:
   if existing!=r or (documents and digest(existing)!=digest(r)):raise ValueError('Duplicate conflict requires review: '+r['id'])
   duplicates.append(r['id']);continue
  if documents:
   prior=finishes.setdefault((r['athleteId'],r['event']),[])
   if any(finish_conflict(r,p) for p in prior):raise ValueError('Possible duplicate finish across publications')
   prior.append(r)
  ids[r['id']]=r;keys[natural(r)]=r;new.append(r)
 stamp={'id':batch_id,'inputHash':digest(manifest),'recordIds':[r['id'] for r in new],'importedOn':imported_on or datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).date().isoformat(),'ruleVersion':manifest['rule_version']}
 previous=next((b for b in store['batches'] if b['id']==batch_id),None)
 if previous and (previous['inputHash']!=stamp['inputHash'] or new):raise ValueError('Batch ID content conflict')
 if documents:
  if manifest['rule_version']!=ordinary_version:
   # Preserve the historical one-result rule when reconstructing old batches.
   days={(r['athleteId'],r['date'],r['event']) for r in store['results']}
   for row in new:
    key=row['athleteId'],row['date'],row['event']
    if key in days:raise ValueError('Conflicting same-day race results')
    days.add(key)
  if previous:
   registry=document_replay_registry(registry,store['batches'],previous,incoming,manifest['rule_version'],store['results'])
  if __package__:from .bulk_identity import BulkIdentities,VERSION
  else:from bulk_identity import BulkIdentities,VERSION
  if manifest['rule_version']==ordinary_version:
   identities=OrdinaryIdentities(registry,[m['source_record'] for m in manifest['records']])
  elif manifest['rule_version']==VERSION:
   identities=BulkIdentities(registry,[m['source_record'] for m in manifest['records']])
  else:
   identities=DocumentIdentities(registry)
  for m in manifest['records']:identities.verify(m,manifest['rule_version'])
  if manifest['rule_version']==ordinary_version and new:
   # Re-run the same whole-day check as preview, including already stored
   # finishes. Exact duplicates and replays have already been verified above.
   added=set(stamp['recordIds'])
   sources={row['id']:m['source_record'] for row,m in zip(incoming,manifest['records']) if row['id'] in added}
   ready,held=identities.screen(sources,store['results'])
   if held or ready.keys()!=added:
    raise ValueError('Conflicting same-day race results or ineligible finish: '+', '.join(sorted(set(held.values()))))
 if previous:
  return copy.deepcopy(store),{'inserted':0,'duplicates':len(duplicates),'batchId':batch_id}
 out=copy.deepcopy(store);out['results'].extend(new);out['batches'].append(stamp)
 return out,{'inserted':len(new),'duplicates':len(duplicates),'batchId':batch_id}
def atomic(path,data):
 path=pathlib.Path(path);path.parent.mkdir(parents=True,exist_ok=True)
 fd,tmp=tempfile.mkstemp(dir=path.parent,prefix=path.name+'.',suffix='.tmp')
 try:
  with os.fdopen(fd,'wb') as f:f.write(data);f.flush();os.fsync(f.fileno())
  os.replace(tmp,path)
 finally:
  if os.path.exists(tmp):os.unlink(tmp)
def apply(path,out,backup):
 path=pathlib.Path(path);before=path.read_bytes() if path.exists() else None;payload=(json.dumps(out,ensure_ascii=False,indent=2)+'\n').encode()
 if before==payload:return False
 receipt={'target':str(path.resolve()),'before':before.decode() if before else None,'afterHash':hashlib.sha256(payload).hexdigest()}
 if pathlib.Path(backup).exists():raise ValueError('Backup already exists; refuse overwrite')
 atomic(backup,(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n').encode());atomic(path,payload)
 if path.read_bytes()!=payload:raise ValueError('Post-write verification failed')
 return True
def rollback(path,backup,write=False):
 path=pathlib.Path(path);b=load(backup)
 if str(path.resolve())!=b['target'] or filehash(path)!=b['afterHash']:raise ValueError('Rollback target drift')
 if write:
  if b['before'] is None:path.unlink()
  else:atomic(path,b['before'].encode())
 return {'rollbackReady':True,'written':write}
def active_context(repo, registry):
 merges=load(repo/'data/registry/athlete-merges.json')
 editions=(load(repo/'data/editions'/f'{eid}.json') for eid in load(repo/'data/manifest.json'))
 return canonical_context(registry,merges,editions)

def load_registry(repo):
 merges=load(repo/'data/registry/athlete-merges.json')
 if merges.get('reviewedGroups') or merges.get('guestReturns'):
  from roster_registration import context
  return context(repo,load(repo/'data/registry/university-rosters.json'),historical_results=True)[0]
 reg=load(repo/'data/registry/entities.json')
 for extra in (repo/'data/registry/university-rosters.json', repo/'data/registry/ordinary-athletes.json'):
  if not extra.exists():continue
  additions=load(extra)
  for key in ['athletes','sources','universities']:
   ids={x['id']:x for x in reg[key]}
   for entity in additions.get(key,[]):
    if entity['id'] in ids and ids[entity['id']]!=entity:raise ValueError('Conflicting roster registry')
    if entity['id'] not in ids:reg[key].append(entity)
 # A stale manifest targeting a redirected ID must fail convert() before writing.
 active=active_context(repo,reg)[0]
 if not merges.get('ordinaryRedirects'):return active
 active=ordinary_context(active,merges,load(repo/'data/registry/university-rosters.json')['profiles'],
                         load(repo/'data/performances/results.json')['results'])
 return dict(active,ordinary_corrections=merges.get('ordinaryCorrections',[]))

def load_document_registry(repo):
 # Reuse the ordinary registration path and the same snapshot dates as rematch.
 from roster_registration import _input_context
 from reviewed_identity import reviewed_context
 roster=load(repo/'data/registry/university-rosters.json')
 reg,history,redirects=_input_context(repo,roster,historical_results=True)
 # A basic card has an immutable name + school key from its registration
 # result. It is not a roster or an assertion of an enrollment interval.
 ordinary=load(repo/'data/registry/ordinary-athletes.json')
 sources={s['id']:s for s in ordinary['sources']}
 cards={};registration_rows={}
 active={a['id'] for a in reg['athletes']}
 for a in ordinary['athletes']:
  if a['id'] not in active:continue
  src=sources.get(a.get('sourceId'))
  if not src or not src['id'].startswith('ordinary-identity-'):continue
  origin=(src.get('revision'),src.get('locator'))
  if None in origin or src['id']!='ordinary-identity-'+digest(origin)[:16]:continue
  registration_rows[a['id']]=origin
  hits=[h for h in history.get(a['id'],[]) if h.get('source_row')==origin]
  if len(hits)==1:cards[a['id']]=(hits[0]['university_id'],origin)
 if __package__:from .race_day_identity import evidence_index
 else:from race_day_identity import evidence_index
 editions=(load(repo/'data/editions'/f'{eid}.json') for eid in load(repo/'data/manifest.json'))
 evidence=evidence_index(load(repo/'data/performances/results.json')['results'], editions)
 retired={r['retiredId']:r['primaryId'] for r in
          redirects.get('ordinaryRedirects',[])+redirects.get('editionRedirects',[])}
 entities=load(repo/'data/registry/entities.json')
 starts={}
 if redirects.get('editionRedirects'):
  for eid in load(repo/'data/manifest.json'):
   for result in load(repo/'data/editions'/f'{eid}.json')['results']:
    if result['athleteId'] in retired:
     starts.setdefault(result['athleteId'],set()).add(result['id'])
 documents=dict(reg,retired_to_primary=retired,
             retired_starts=starts,retired_cards={a['id']:a for a in ordinary['athletes']+entities['athletes'] if a['id'] in retired},
             original_roster={a['id']:a for a in roster.get('athletes',[])+entities['athletes']
                              if a['id'] in retired.values()},
             document_scoped_aliases=load(repo/'scripts/identity-school-aliases.json').get('scoped',{}),registration_rows=registration_rows,competition_evidence=evidence,document_cards=cards,document_history=history,document_aliases=load(repo/'scripts/identity-school-aliases.json')['aliases'])
 return reviewed_context(documents,history,redirects)[0]

def main():
 p=argparse.ArgumentParser();p.add_argument('--repo',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[1]);p.add_argument('--input');p.add_argument('--batch');p.add_argument('--backup',required=True);p.add_argument('--write',action='store_true');p.add_argument('--rollback',action='store_true')
 p.add_argument('--catalog',type=pathlib.Path)
 p.add_argument('--catalog-sha256')
 p.add_argument('--input-sha256')
 a=p.parse_args();path=a.repo/'data/performances/results.json'
 if a.rollback:print(json.dumps(rollback(path,a.backup,a.write)));return
 if not a.input or not a.batch:p.error('--input and --batch required')
 raw=pathlib.Path(a.input).read_bytes()
 input_hash=hashlib.sha256(raw).hexdigest()
 if a.input_sha256 is not None and input_hash!=a.input_sha256:p.error('Input digest mismatch')
 if a.catalog and a.write and not a.input_sha256:p.error('Writing documents requires --input-sha256 from reviewed preview')
 before=load(path) if path.exists() else empty()
 if a.catalog:
  if __package__:from .performance_documents import unique_object
  else:from performance_documents import unique_object
  manifest=json.loads(raw.decode('utf-8-sig'),object_pairs_hook=unique_object)
 else:manifest=json.loads(raw.decode('utf-8-sig'))
 registry=load_document_registry(a.repo) if a.catalog else load_registry(a.repo)
 out,report=plan(before,manifest,registry,a.batch,catalog=a.catalog,catalog_sha256=a.catalog_sha256)
 if a.catalog:report.update(input_sha256=input_hash,catalog_sha256=a.catalog_sha256)
 report['written']=apply(path,out,a.backup) if a.write and out!=before else False;print(json.dumps(report))
if __name__=='__main__':main()
