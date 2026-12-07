"""Read the three official source layouts from immutable snapshots."""
import hashlib,json,re
from html_tree import Document
from roster_adapters import clean
from profile_supplement import key

EVENTS={'1500m':'1500m','3000m':'3000m','5000m':'5000m','10000m':'10000m','ハーフ':'half','ハーフマラソン':'half'}

def parse_school(config,directory):
 group=config['key']
 url=config['roster_url']
 path=directory/config['snapshot']
 raw=path.read_bytes()
 if hashlib.sha256(raw).hexdigest()!=config['snapshot_sha256']:raise ValueError('Roster snapshot drift')
 doc=Document(raw.decode('utf-8-sig')).root
 athletes=[]; excluded=[]; hashes={url:config['snapshot_sha256']}
 def add(name,locator,values,role='athlete'):
  fields={}
  for field,value in {'name':name,**values}.items():
   if value is None:continue
   source= value if isinstance(value,dict) else {'raw':value}
   if not clean(str(source['raw'])).replace('\u200b','').strip():continue
   fields[field]={'stage':'A','source_url':url,'locator':locator,'date':config['retrieved_at'],**source}
  row=dict(school=group,university_id=config['university_id'],season=config['roster_season'],name=clean(name),locator=locator,fields=fields)
  (athletes if role=='athlete' else excluded).append(dict(row,role=role))
 if group=='meiji':
  section,=doc.find('div',**{'class':'memberResult'})
  if clean(section.find('h3')[0].text())!='長距離':raise ValueError('Unexpected Meiji scope')
  for card in section.find('a',**{'class':'js_modal2'}):
   locator='memberid='+card.attrs['data-id']
   name=card.find('h4')[0].text().strip()
   detail_file=directory/f"meiji-{card.attrs['data-id']}.json"
   if not detail_file.is_file():raise ValueError(f'Missing Meiji role evidence: {locator}')
   payload=detail_file.read_bytes()
   detail=Document(json.loads(payload)['modal']).root
   caption,=detail.find('figcaption')
   if key(caption.find('span')[0].text())!=key(name):raise ValueError('Detail name mismatch')
   values={}; role='athlete'
   def item(value,label,mark=False):
    return dict(raw=value,stage='B',locator=locator+' / '+label,snapshotSha256=hashlib.sha256(payload).hexdigest(),verification='official_profile_mark_only' if mark else None)
   if caption.find('small'):values['reading']=item(caption.find('small')[0].text().strip(),'figcaption small')
   pairs={clean(dl.find('dt')[0].text()):dl.find('dd')[0].text().strip() for dl in detail.find('dl') if dl.find('dt') and dl.find('dd')}
   if clean(pairs.get('専門種目',''))!='長距離':role='role_unconfirmed'
   if not re.match(r'^[1-4]年',clean(pairs.get('学年',''))):role='role_unconfirmed'
   for label,field in [('学年','grade'),('学部・学科','faculty'),('専門種目','discipline')]:
    if pairs.get(label):values[field]=item(pairs[label],label)
   for label,fields in [('出身校・出身地',('high_school','prefecture')),('身長・体重',('height','weight'))]:
    parts=pairs.get(label,'').split('・')
    if len(parts)==2:
     for f,v in zip(fields,parts):values[f]=item(v,label)
   for line in pairs.get('プロフィール','').splitlines():
    label,sep,value=re.split(r'([:：])',line,maxsplit=1) if re.search('[:：]',line) else ('','','')
    if sep and clean(label) in EVENTS and re.search(r'\d',value):values[EVENTS[clean(label)]]=item(line.strip(),'プロフィール '+label,True)
   values['detail_url']=item(url+'#modal01','modal; '+locator)
   add(name,locator,values,role)
 elif group=='surugadai':
  groups={}
  for node in doc.find('div',**{'data-testid':'richTextElement'}):
   prefix,sep,identity=node.attrs.get('id','').partition('__')
   if sep:groups.setdefault(identity,[]).append((prefix,node.text().strip().replace('\u200b','')))
  for identity,items in groups.items():
   text=[v for _,v in items]
   if not text or text[0]!='駅伝部':continue
   if len(text)!=7:raise ValueError('Wix roster card layout changed')
   _,name,romanized,role,grade,faculty,high_school=text
   if not re.fullmatch('[1-4]年生',clean(grade)):raise ValueError('Unverified roster grade')
   add(name,'#'+items[1][0]+'__'+identity,dict(romanized=romanized,role=role,grade=grade,faculty=faculty,high_school=high_school),
       'staff' if re.search('マネージャー|主務|スタッフ',role) else 'athlete' if not role else 'role_unconfirmed')
 elif group=='yamanashi':
  section,=doc.find('div',**{'class':'js-post-content'})
  for i,node in enumerate(section.find('p'),1):
   strong=[clean(n.text()) for n in node.find('strong')]
   if len(strong)!=3 or not strong[1].startswith('陸上競技部〔長距離〕'):continue
   match=re.fullmatch(r'(.+?学部)\s+([1-4]年)\s+(.+)',strong[0])
   if not match:raise ValueError('Named Yamanashi athlete layout changed')
   faculty,grade,name=match.groups()
   add(name,f'.js-post-content p[{i}]',dict(faculty=faculty,grade=grade,role=strong[1],high_school=strong[2]))
 else:raise ValueError('Unknown school')
 if not athletes or len({key(r['name']) for r in athletes})!=len(athletes):raise ValueError('Empty or duplicate roster')
 return athletes,excluded,hashes
