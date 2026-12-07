"""Apply field-level official profile evidence without writing verified PBs or results."""
import collections,copy,json,pathlib,re
from performance_import import load,atomic,apply
from roster_adapters import clean

BASIC={'reading','grade','high_school','prefecture','faculty','department','romanized','birth_date'}
MARKS={'1500m','3000m','5000m','10000m','half','unlabelled_pb','other_event_marks','high_school_5000m'}
KANA=re.compile(r'[ぁ-ゖァ-ヺー・\s]+')
def key(v):
 return re.sub(r'\s+','',clean(v))

def correct_cgu(state,candidates):
 changes=[]
 profiles={p['athleteId']:p for p in state['profiles']}
 for row in candidates:
  if row['school']!='cgu' or not row['athlete_id']:continue
  reading=row['fields']['reading']; high=row['fields']['high_school']
  if not reading or not high or not KANA.fullmatch(clean(reading['raw'])):continue
  p=profiles[row['athlete_id']]
  for o in p['optionalObservations']:
   if not o['sourceId'].startswith('roster-cgu-') or not o.get('high_school'):continue
   if o.get('reading') or key(o['high_school'])!=key(reading['raw']):continue
   before=copy.deepcopy(o)
   # Restore the roster-layer schema. The actual high school is imported
   # with its separate detail-page provenance, never as a roster-cell value.
   o.update(reading=clean(reading['raw']),high_school=None)
   changes.append(dict(athleteId=p['athleteId'],before=before,after=copy.deepcopy(o),rosterEvidence=reading,detailEvidence=high,reason='CGU roster kana previously stored in high_school'))
 return changes

def canonical_school(value):
 return re.sub(r'(高等学校|高校|高)$','',key(value))

def date_key(value):
 import datetime
 parts=re.findall(r'\d+',value)
 if len(parts)!=3:return None
 try:return datetime.date(*(int(x) for x in parts)).isoformat()
 except ValueError:return None

def plan_profiles(existing, candidates, legacy, old_observations, roles, evidence_hashes):
 out=copy.deepcopy(existing)
 people={p['athleteId']:p for p in out['profiles']}
 ledger=[]
 for row in candidates:
  aid=row.get('athlete_id')
  is_held=aid in roles and roles[aid]['status']=='ROLE_UNCONFIRMED'
  for field,value in row['fields'].items():
   if not value or field=='name':continue
   record=dict(school=row['school'],athleteId=aid,name=row['fields']['name']['raw'],field=field,observation=value)
   if field=='birth_date' and not date_key(value['raw']):
    record['status']='FIELD_INVALID'
   elif not aid or is_held:
    record['status']='IDENTITY_HOLD' if not aid else 'ROLE_HOLD'
   elif not field.startswith('other_') and field not in BASIC|MARKS|{'height','weight','detail_url','role','discipline','major_results'}:
    record['status']='AUDIT_ONLY'
   else:
    person=people.setdefault(aid,{'athleteId':aid,'facts':[],'marks':[],'observations':[]})
    source=dict(value)
    source['snapshotSha256']=source.get('snapshotSha256') or evidence_hashes.get(value['source_url'].split('#')[0])
    if not source['snapshotSha256']:raise ValueError(f'Missing source hash: {value["source_url"]}')
    fieldset='facts' if field in BASIC else 'marks' if field in MARKS or field.startswith('other_') else 'observations'
    entry=dict(source,field=field,universityId=row['university_id'],season=row.get('season'))
    if fieldset=='marks':
     entry['verification']='official_unclassified' if field=='unlabelled_pb' else source.get('verification') or 'official_profile_mark_only'
    prior=legacy.get(aid,{}).get({'high_school':'highSchool','birth_date':'birthDate'}.get(field,''))
    comparable=next((f for f in person['facts'] if f['field']==field and (field!='grade' or (entry['universityId'],entry['season'],entry['date'])==(f['universityId'],f['season'],f['date']))),None)
    priorvalue=prior['value'] if prior else (comparable['raw'] if comparable else None)
    currentvalue=value['raw']
    if entry in person[fieldset]:
     record['status']='ALREADY_PRESENT'
    elif priorvalue is not None and field in BASIC:
     norm=canonical_school if field=='high_school' else date_key if field=='birth_date' else key
     record['status']='SAME_VALUE' if norm(priorvalue)==norm(currentvalue) else 'FIELD_CONFLICT'
     record['previous']=priorvalue
    else:
     person[fieldset].append(entry)
     record['status']={'facts':'BASIC_ADDED','marks':'MARK_SAVED','observations':'OTHER_OBSERVATION_SAVED'}[fieldset]
     if field in BASIC and (aid,field) in old_observations:record['status']='LEGACY_VALUE_EXPOSED'
   ledger.append(record)
 out['profiles']=list(people.values())
 return out,ledger

def publish(path,value,receipt):
 if path.exists() and load(path)==value:return False
 return apply(path,value,receipt)
