"""Reusable, read-only identity resolution. Inputs are supplied by the caller."""
import json, re, unicodedata
from pathlib import Path
VERSION='5.3.1-name-university-v1'
def name(value):
 s=unicodedata.normalize('NFKC',value or '')
 m=re.search(r'\s*\((\d{2}|\d{4})\)\s*$',s)
 return re.sub(r'\s+','',s[:m.start()] if m else s),m[1] if m else None
def variant(value):
 return name(value)[0].translate(str.maketrans({'髙':'高','﨑':'崎','邊':'辺','邉':'辺','齋':'斎','齊':'斉','澤':'沢'}))
def school(value):
 return re.sub(r'大[学學]$','大',name(value)[0])

def _redirects(merges, kind):
 redirects = merges.get(kind+'Redirects', [])
 required = ('primaryId', 'retiredId', 'name', 'retiredName', 'universityId')
 if kind == 'ordinary':
  required += ('registrationResultId',)
 if not isinstance(redirects, list) or any(
     not isinstance(row, dict) or any(not isinstance(row.get(key), str) or not row[key].strip() for key in required)
     for row in redirects):
  raise ValueError(f'Invalid {kind} redirects')
 return redirects

def _documented_school(policy, aid, title, result_id, uid):
 # An association team supplies no school. Require a separate, row-specific
 # affiliation decision and two distinct archived sources, not a team label.
 proof = policy['cards'].get(aid, {})
 refs = [policy['references'].get(k, {}) for k in proof.get('sources', [])]
 return (proof.get('name') == title and proof.get('university') == uid
         and proof.get('result') == result_id and len({r.get('sha256') for r in refs}) >= 2
         and all(re.fullmatch('[0-9a-f]{64}', r.get('sha256', '')) and r.get('url', '').startswith('https://')
                 and type(r.get('page')) is int and r['page'] > 0 for r in refs))

def canonical_context(registry, merges, editions):
 """Validate the shared redirects against the original starts before applying them."""
 if type(merges.get('schemaVersion')) is not int or merges['schemaVersion'] != 1 or not isinstance(merges.get('groups'), list):
  raise ValueError('Invalid athlete merge registry')
 athletes = {a['id']: a for a in registry['athletes']}
 if len(athletes) != len(registry['athletes']):
  raise ValueError('Duplicate athlete ID')
 universities = {u['id'] for u in registry['universities']}
 selections = {t['id'] for t in registry['teams'] if t['kind'] == 'association-selection'}
 guests = {t['id'] for t in registry['teams'] if t['kind'] == 'overseas-selection' and not t.get('universityId')}
 targets, schools = {}, {}
 for group in merges['groups']:
  primary, uid = group['primaryId'], group['universityId']
  same, selected = group['sameSchoolIds'], group['selectionIds']
  if uid not in universities or not isinstance(same, list) or not same or not isinstance(selected, list):
   raise ValueError('Invalid athlete merge group')
  members = [primary, *same, *selected]
  expected = name(group['name'])[0]
  for aid in members:
   if not isinstance(aid, str) or aid in targets or aid not in athletes or not expected or name(athletes[aid]['name'])[0] != expected:
    raise ValueError(f'Invalid or overlapping athlete merge: {aid}')
   targets[aid] = primary
   schools[aid] = None if aid in selected else uid
  if len({athletes[aid].get('birthDate') for aid in members} - {None}) > 1:
   raise ValueError('Conflicting birth dates in athlete merge')

 # Differently spelled starts and independent affiliation proofs require
 # explicit, reviewed pairs. This path never infers a match from a name.
 reviewed = _redirects(merges, 'edition')
 pairs = set()
 policy = json.loads(Path(__file__).with_name('ordinary-evidence.json').read_bytes()) if reviewed else None
 for link in reviewed:
  primary, retired, uid = link['primaryId'], link['retiredId'], link['universityId']
  if uid not in universities:
   raise ValueError('Unknown university for edition redirect')
  for aid, title in ((primary, link['name']), (retired, link['retiredName'])):
   if aid in targets or athletes.get(aid, {}).get('name') != title:
    raise ValueError(f'Invalid or overlapping edition redirect: {aid}')
   targets[aid], schools[aid] = primary, uid
   pairs.add(aid)
  current, old = athletes[primary], athletes[retired]
  if current.get('birthDate') and old.get('birthDate') and current['birthDate'] != old['birthDate']:
   raise ValueError('Conflicting birth dates in edition redirect')
  if current['name'] != old['name']:
   athletes[primary] = dict(current, aliases=list(dict.fromkeys([*current.get('aliases', []), old['name']])))

 ordinary_retired = {r['retiredId'] for r in _redirects(merges, 'ordinary')}
 history, observed = {}, set()
 for batch in editions:
  entries = {e['id']: e for e in batch['entries']}
  seen = set()
  for row in batch['results']:
   aid = row['athleteId']
   if aid in ordinary_retired:
    raise ValueError(f'Ordinary redirect would change an edition start: {aid}')
   entry = entries[row['entryId']]
   uid = row.get('representingUniversityId') or entry.get('universityId')
   target = targets.get(aid, aid)
   if aid in targets:
    if target in seen or (uid and uid != schools[aid]) or (not uid and entry['teamId'] not in selections):
     raise ValueError(f'Conflicting athlete merge evidence: {aid}')
    seen.add(target)
    if aid in pairs:
     if entry.get('universityId') and entry['universityId'] != schools[aid]:
      raise ValueError(f'Conflicting athlete merge evidence: {aid}')
     if not uid and not _documented_school(policy, aid, athletes[aid]['name'], row['id'], schools[aid]):
      raise ValueError(f'Missing independent school evidence: {aid}')
    if uid == schools[aid] or aid in pairs:
     observed.add(aid)
   start = dict(university_id=uid, date=batch['edition']['date'],
                result_id=row['id'], edition_id=batch['edition']['id'])
   if not uid and entry.get('teamId') in selections:
    start['selection'] = True
   if not uid and entry.get('teamId') in guests and row.get('status') == 'finished':
    start.update(guest_team=entry['teamId'], seconds=row['timeSeconds'])
   if entry.get('universityId') and entry['universityId'] != uid:
    start['entry_university_id'] = entry['universityId']
   history.setdefault(target, []).append(start)
 if observed != set(targets):
  raise ValueError('Missing school or selection evidence for athlete merge')
 active = [a for aid, a in athletes.items() if targets.get(aid, aid) == aid]
 return dict(registry, athletes=active, merged_primary_ids=sorted(set(targets.values()))), history

def ordinary_context(registry, merges, profiles, results):
 """Retire reviewed ordinary cards only after verifying the roster and registration row."""
 redirects = _redirects(merges, 'ordinary')
 if not redirects:
  return registry
 athletes = {a['id']: a for a in registry['athletes']}
 if len(athletes) != len(registry['athletes']):
  raise ValueError('Duplicate athlete ID')
 universities = {u['id'] for u in registry['universities']}
 sources = {s['id']: s for s in registry['sources']}
 roster = {p['athleteId']: p for p in profiles}
 seen = {aid for g in merges['groups'] for aid in [g['primaryId'], *g['sameSchoolIds'], *g['selectionIds']]}
 seen.update(aid for pair in _redirects(merges, 'edition') for aid in (pair['primaryId'], pair['retiredId']))
 for redirect in redirects:
  primary, retired = redirect['primaryId'], redirect['retiredId']
  uid = redirect['universityId']
  for aid in (primary, retired):
   if aid in seen or aid not in athletes:
    raise ValueError(f'Invalid or overlapping ordinary athlete merge: {aid}')
   seen.add(aid)
  current, old = athletes[primary], athletes[retired]
  if (current['name'] != redirect['name'] or old['name'] != redirect['retiredName']
      or not old.get('sourceId', '').startswith('ordinary-identity-') or retired in roster):
   raise ValueError(f'Mismatched ordinary athlete: {retired}')
  if current.get('birthDate') and old.get('birthDate') and current['birthDate'] != old['birthDate']:
   raise ValueError(f'Conflicting birth dates: {retired}')
  profile = roster.get(primary, {})
  evidence = profile.get('identitySources', [])
  if (uid not in universities or profile.get('registeredName') != current['name']
      or not any(s['sourceId'] == current['sourceId'] for s in evidence)
      or any(s['universityId'] != uid for s in evidence)
      or any(r['athleteId'] == retired or (r['athleteId'] == primary and r['universityId'] != uid) for r in results)):
   raise ValueError(f'Conflicting ordinary athlete affiliation: {primary}')
  source = sources.get(old['sourceId'], {})
  matches = [r for r in results if r['id'] == redirect['registrationResultId']]
  if len(matches) != 1:
   raise ValueError(f'Expected one ordinary registration result: {retired}')
  result = matches[0]
  if (not source.get('revision') or result['athleteId'] != primary
      or result['registeredName'] != current['name'] or result['source']['sha256'] != source['revision']
      or result['source']['pointer'] != source['locator'] or name(result['observedName'])[0] != name(old['name'])[0]):
   raise ValueError(f'Mismatched ordinary registration result: {retired}')
  athletes[primary] = dict(current, aliases=list(dict.fromkeys([*current.get('aliases', []), old['name']])))
  del athletes[retired]
 return dict(registry, athletes=list(athletes.values()))

class Matcher:
 def __init__(self,registry,history,aliases=None,counter_evidence=None):
  self.athletes={a['id']:a for a in registry['athletes']};self.history=history;self.schools={};self.counter=counter_evidence or {}
  # Only the live ordinary-result context opts in. Roster registration and
  # archived rematch fixtures retain their own identity policy.
  self.profiles=registry.get('ordinary_match_profiles')
  self.reviewed=registry.get('reviewed_names')
  self.selections={school(t['name']) for t in registry.get('teams',[])
                   if t.get('kind') in ('association-selection','overseas-selection')}
  for u in registry['universities']:
   for v in [u['id'],u['name']]+u.get('aliases',[]):self.schools.setdefault(school(v),set()).add(u['id'])
  for t in registry.get('teams',[]):
   if t.get('universityId'):self.schools.setdefault(school(t['name']),set()).add(t['universityId'])
  for v,uid in (aliases or {}).items():
   if uid not in {u['id'] for u in registry['universities']}:raise ValueError(uid)
   self.schools.setdefault(school(v),set()).add(uid)
 def university(self,value):
  key=school(value)
  if self.reviewed and key in self.selections:return None
  ids=self.schools.get(key,set())
  # Live ordinary-result affiliation only. Resolve the whole remaining
  # university label, never a prefix of a club, school, hospital or employer.
  if self.profiles is not None:
   label=key.removeprefix('学連・')
   parent=re.fullmatch(r'(.+大(?:学|學)?)(?:大学院|大學院|医学部|二部|II部)',label)
   if label!=key or parent:
    ids=ids | self.schools.get(school(label),set())
    if parent:ids=ids | self.schools.get(school(parent[1]),set())
  return next(iter(ids)) if len(ids)==1 else None
 def preferred_identity(self, ids, uid, dated):
  if len({name(self.athletes[aid]['name'])[0] for aid in ids}) != 1:
   return None
  if len({self.athletes[aid].get('birthDate') for aid in ids} - {None}) > 1:
   return None
  starts = [h for aid in ids for h in self.history[aid]]
  editions = [h['edition_id'] for h in starts if h.get('edition_id')]
  if len(editions) != len(set(editions)) or any(h.get('university_id') not in (None, uid) for h in starts):
   return None
  def priority(aid):
   first = min(h['date'] for h in dated[aid] if h.get('university_id') == uid)
   return aid not in self.profiles, first, aid
  return min(ids, key=priority)
 def match(self,row):
  key,year=name(row['athlete_name_original']);uid=self.university(row['school_name_original'])
  reviewed,held=self.reviewed.lookup(uid,row) if self.reviewed else (set(),False)
  candidates=sorted(aid for aid,a in self.athletes.items() if aid in reviewed or any(variant(n)==variant(key) for n in [a['name']]+a.get('aliases',[])))
  # The candidate itself must never serve as corroborating evidence on replay.
  source=(row.get('source_file_sha256'),row.get('source_record_pointer'))
  dated={aid:[h for h in self.history.get(aid,[]) if h.get('date','') <= row['race_date']
              and h.get('source_record_id') != row['record_id'] and h.get('source_row') != source] for aid in candidates}
  same=[aid for aid in candidates if uid and any(h.get('university_id')==uid for h in dated[aid])]
  exact=[aid for aid in same if aid in reviewed or any(name(n)[0]==key for n in [self.athletes[aid]['name']]+self.athletes[aid].get('aliases',[]))]
  evidence=self.counter.get(row['record_id'],[]) or row.get('counter_evidence',[])
  preferred=None
  if evidence or held:status='IDENTITY_CONFLICT'
  elif reviewed and (len(reviewed)!=1 or set(same)!=reviewed):status='POSSIBLE_DUPLICATE_ID'
  elif not candidates:status='UNMATCHED'
  elif not uid:status='SCHOOL_MISSING_OR_UNRESOLVED'
  elif len(same)>1:
   if self.profiles is not None and len(exact)==len(same):
    preferred=self.preferred_identity(same,uid,dated)
   status='AUTO_MATCHED' if preferred else 'POSSIBLE_DUPLICATE_ID'
  elif len(exact)==1:status='AUTO_MATCHED'
  elif self.profiles is not None and len(candidates)==1 and (same or (not self.history.get(candidates[0]) and candidates[0] not in self.profiles)):
   # A unique registered spelling or variant, never a contrary school or a future-only roster.
   preferred=candidates[0]
   status='AUTO_MATCHED'
  elif same:status='UNCONFIRMED_NAME_VARIANT'
  else:status='NAME_MATCH_SCHOOL_DIFFERENT'
  decision=dict(record_id=row['record_id'],rule_version=VERSION,status=status,normalized_name=key,
                birth_year_annotation=year,university_id=uid,name_candidate_ids=candidates,candidate_ids=same,
                athlete_id=(preferred or exact[0]) if status=='AUTO_MATCHED' else None,
                audit_marker='AUTO_MATCHED_NAME_UNIVERSITY' if status=='AUTO_MATCHED' else status,
                counter_evidence=evidence,reason=status,review_required=status!='AUTO_MATCHED')
  if preferred:
   if len(same)>1:
    decision.update(audit_marker='AUTO_MATCHED_SAME_SCHOOL_MERGE',
                    historical_approval={'rule':'same-school-name','priorIds':[aid for aid in same if aid!=preferred]})
   else:
    decision.update(audit_marker='AUTO_MATCHED_UNIQUE_REGISTERED_NAME')
  return decision
