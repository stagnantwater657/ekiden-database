"""Independent performance store: preview, atomic import, idempotency and guarded rollback.
Never writes registry, editions, athlete profiles, PBs or source snapshots.
"""
import argparse, copy, datetime, hashlib, json, os, pathlib, re, tempfile
if __package__:
 from .identity_matching import canonical_context
else:
 from identity_matching import canonical_context
EVENTS={'5000m':('track',5000),'10000m':('track',10000),'half-marathon':('road',21097.5),'5km':('road',5000),'10km':('road',10000),'marathon':('road',42195)}
def load(p):return json.loads(pathlib.Path(p).read_text(encoding='utf-8-sig'))
def digest(v):return hashlib.sha256(json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def filehash(p):return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
def pointer(v,p):
 for token in p.split('/')[1:]:
  token=token.replace('~1','/').replace('~0','~');v=v[int(token)] if isinstance(v,list) else v[token]
 return v
def natural(r):return (r['athleteId'],r['meetId'],r['date'],r['event'],str(r['heat']),r['round'])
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

def convert(m,athletes,universities,verify_sources=True):
 r=m['source_record']
 if m['status'] not in ('AUTO_MATCHED','HUMAN_APPROVED') or m['athlete_id'] not in athletes:raise ValueError('Unconfirmed identity')
 if m.get('counter_evidence'):raise ValueError('Identity counter evidence')
 if m['university_id'] not in universities:raise ValueError('Unknown university')
 if r['status']!='FINISHED' or not r['valid_finish'] or r['parse_errors']:raise ValueError('Invalid finish')
 raw_status=r['raw_record']
 if raw_status.get('DnsFlg')=='1' or re.search(r'(?<![A-Z])(DNS|DNF|DQ|DSQ|NM)(?![A-Z])|欠|途中棄権|失格',','.join(str(raw_status.get(k,'')) for k in ['Kiroku','Comment','Biko']).upper()):raise ValueError('Raw nonfinish cannot be imported')
 event=r['event_type']
 if event not in EVENTS or r['distance']!=EVENTS[event][1] or r['distance_unit']!='m':raise ValueError('Unsupported event specification')
 datetime.date.fromisoformat(r['race_date'])
 ms=r['finish_time_milliseconds']
 if type(ms)!=int or ms<=0:raise ValueError('Invalid time')
 mark=re.fullmatch(r'(\d+):([0-5]\d)(?::([0-5]\d))?(?:\.(\d{1,3}))?',r['finish_time'])
 if not mark:raise ValueError('Invalid time format')
 a,b,c,f=mark.groups();parsed=(int(a)*(3600 if c else 60)+int(b)*(60 if c else 1)+int(c or 0))*1000+int((f or '').ljust(3,'0') or 0)
 if parsed!=ms:raise ValueError('Time mismatch')
 if not r['source_url'].startswith('https://') or not r['source_record_pointer'].startswith('/'):raise ValueError('Missing source')
 if verify_sources:
  if filehash(r['source_file'])!=r['source_file_sha256']:raise ValueError('Source hash mismatch')
  raw=pointer(load(r['source_file']),r['source_record_pointer'])
  if raw!=r['raw_record']:raise ValueError('Source row mismatch')
  if raw.get('Kiroku')!=r['finish_time']:raise ValueError('Raw mark mismatch')
 return {'id':'performance-'+digest([r['source_id'],r['source_record_pointer']])[:24],'athleteId':m['athlete_id'],'observedName':r['athlete_name_original'],'registeredName':m['registered_name'],'universityId':m['university_id'],'observedAffiliation':r['school_name_original'],'meetId':r['race_id'].removeprefix('candidate-'),'meetName':r['race_name'],'date':r['race_date'],'event':event,'surface':EVENTS[event][0],'distanceMetres':EVENTS[event][1],'indoor':r['indoor'],'variant':r['event_variant'],'heat':r['heat'],'round':r['round'],'timeMilliseconds':ms,'timeOriginal':r['finish_time'],'precision':r['time_precision'],'rank':r['rank'],'rankScope':r['rank_scope'],'status':'finished','identity':{'marker':m['audit_marker'],'ruleVersion':m['rule_version'],'sourceRecordId':m['record_id'],'approval':public_provenance(m.get('historical_approval'))},'source':{'id':r['source_id'],'url':r['source_url'],'snapshotPath':public_provenance(r['source_file']),'sha256':r['source_file_sha256'],'pointer':r['source_record_pointer']}}
def plan(store,manifest,registry,batch_id,verify_sources=True,imported_on=None):
 if store.get('schemaVersion')!=1:raise ValueError('Unsupported store')
 athletes={a['id'] for a in registry['athletes']};universities={u['id'] for u in registry['universities']}
 incoming=[convert(m,athletes,universities,verify_sources) for m in manifest['records']]
 ids={r['id']:r for r in store['results']};keys={natural(r):r for r in store['results']};new=[];duplicates=[]
 if len(ids)!=len(store['results']) or len(keys)!=len(store['results']):raise ValueError('Corrupt duplicate store')
 for r in incoming:
  existing=ids.get(r['id']) or keys.get(natural(r))
  if existing:
   if existing!=r:raise ValueError('Duplicate conflict requires review: '+r['id'])
   duplicates.append(r['id']);continue
  ids[r['id']]=r;keys[natural(r)]=r;new.append(r)
 stamp={'id':batch_id,'inputHash':digest(manifest),'recordIds':[r['id'] for r in new],'importedOn':imported_on or datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).date().isoformat(),'ruleVersion':manifest['rule_version']}
 previous=next((b for b in store['batches'] if b['id']==batch_id),None)
 if previous:
  if previous['inputHash']!=stamp['inputHash'] or new:raise ValueError('Batch ID content conflict')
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
 return active_context(repo,reg)[0]

def main():
 p=argparse.ArgumentParser();p.add_argument('--repo',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[1]);p.add_argument('--input');p.add_argument('--batch');p.add_argument('--backup',required=True);p.add_argument('--write',action='store_true');p.add_argument('--rollback',action='store_true');a=p.parse_args();path=a.repo/'data/performances/results.json'
 if a.rollback:print(json.dumps(rollback(path,a.backup,a.write)));return
 if not a.input or not a.batch:p.error('--input and --batch required')
 before=load(path) if path.exists() else empty();out,report=plan(before,load(a.input),load_registry(a.repo),a.batch)
 report['written']=apply(path,out,a.backup) if a.write else False;print(json.dumps(report))
if __name__=='__main__':main()
