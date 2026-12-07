"""Reusable, read-only identity resolution. Inputs are supplied by the caller."""
import re, unicodedata
VERSION='5.3.1-name-university-v1'
def name(value):
 s=unicodedata.normalize('NFKC',value or '')
 m=re.search(r'\s*\((\d{2}|\d{4})\)\s*$',s)
 return re.sub(r'\s+','',s[:m.start()] if m else s),m[1] if m else None
def variant(value):
 return name(value)[0].translate(str.maketrans({'髙':'高','﨑':'崎','邊':'辺','邉':'辺','齋':'斎','齊':'斉','澤':'沢'}))
def school(value):
 return re.sub(r'大[学學]$','大',name(value)[0])
class Matcher:
 def __init__(self,registry,history,aliases=None,counter_evidence=None):
  self.athletes={a['id']:a for a in registry['athletes']};self.history=history;self.schools={};self.counter=counter_evidence or {}
  for u in registry['universities']:
   for v in [u['id'],u['name']]+u.get('aliases',[]):self.schools.setdefault(school(v),set()).add(u['id'])
  for t in registry.get('teams',[]):
   if t.get('universityId'):self.schools.setdefault(school(t['name']),set()).add(t['universityId'])
  for v,uid in (aliases or {}).items():
   if uid not in {u['id'] for u in registry['universities']}:raise ValueError(uid)
   self.schools.setdefault(school(v),set()).add(uid)
 def university(self,value):
  ids=self.schools.get(school(value),set())
  return next(iter(ids)) if len(ids)==1 else None
 def match(self,row):
  key,year=name(row['athlete_name_original']);uid=self.university(row['school_name_original'])
  candidates=sorted(aid for aid,a in self.athletes.items() if any(variant(n)==variant(key) for n in [a['name']]+a.get('aliases',[])))
  same=[aid for aid in candidates if uid and any(h.get('university_id')==uid and h.get('date','')<=row['race_date'] for h in self.history.get(aid,[]))]
  exact=[aid for aid in same if any(name(n)[0]==key for n in [self.athletes[aid]['name']]+self.athletes[aid].get('aliases',[]))]
  evidence=self.counter.get(row['record_id'],[])
  if evidence:status='IDENTITY_CONFLICT'
  elif not candidates:status='UNMATCHED'
  elif not uid:status='SCHOOL_MISSING_OR_UNRESOLVED'
  elif len(same)>1:status='POSSIBLE_DUPLICATE_ID'
  elif len(exact)==1:status='AUTO_MATCHED'
  elif same:status='UNCONFIRMED_NAME_VARIANT'
  else:status='NAME_MATCH_SCHOOL_DIFFERENT'
  return dict(record_id=row['record_id'],rule_version=VERSION,status=status,normalized_name=key,birth_year_annotation=year,university_id=uid,name_candidate_ids=candidates,candidate_ids=same,athlete_id=exact[0] if status=='AUTO_MATCHED' else None,audit_marker='AUTO_MATCHED_NAME_UNIVERSITY' if status=='AUTO_MATCHED' else status,counter_evidence=evidence,reason=status,review_required=status!='AUTO_MATCHED')
