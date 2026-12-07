"""Explicit HTML adapters for the Phase 5.7D official discovery entrances."""
import re
import urllib.parse
from html_tree import Document
from roster_adapters import clean

MARK=re.compile(r'^(1500m|3000mSC|3000m|5000m|10000m|ハーフ(?:マラソン)?|HALF|10マイル|5km|10km|マラソン)\s*[:/－–-]?\s*(.*)',re.I)
FIELDS={'出身校':'high_school','出身高校':'high_school','出身地':'prefecture','出身県':'prefecture','学部':'faculty','学科':'department','学部・学科':'faculty','学部／学科':'faculty','学年':'grade','生年月日':'birth_date','身長':'height','体重':'weight'}
NON_RUNNER=re.compile('マネージャー|主務|学生コーチ|監督|トレーナー|学連出向|スタッフ')

def node_text(nodes):
 return nodes[0].text().strip() if nodes else ''

def texts(node, tag, class_name):
 return node_text(node.find(tag, **{'class':class_name}))

def lines(node):
 result=['']
 def visit(n):
  if isinstance(n,str):
   result[-1]+=n
  elif n.tag=='br':
   result.append('')
  else:
   for child in n.children:visit(child)
 visit(node)
 return [s.strip() for s in result if s.strip()]

def first_text(node):
 return ''.join(x for x in node.children if isinstance(x,str)).strip()

def pairs(node):
 for tr in node.find('tr'):
  cells=[x for x in tr.children if getattr(x,'tag',None) in ('td','th')]
  if len(cells)==2:yield clean(cells[0].text()).strip('[]'),cells[1]
 for dl in node.find('dl'):
  if dl.find('dt') and dl.find('dd'):yield clean(dl.find('dt')[0].text()),dl.find('dd')[0]

def split_role(header):
 match=re.fullmatch(r'(.*?)\s*[【〈]([^】〉]+)[】〉]',header)
 return (match[1].strip(),match[2]) if match else (header,'')

def parse(source, html, details=None):
 site=source['key'].split('-')[0]
 url=source['url']; doc=Document(html).root
 rows=[]; examined=0
 def add(name, locator, fields, role='athlete'):
  nonlocal examined
  examined+=1
  if not name.strip():raise ValueError(f'Unnamed candidate at {locator}')
  rows.append(dict(name=clean(name),rawName=name,locator=locator,role=role,fields=fields))
 def field(data, field_id, raw, label, *, evidence=None, verification=None):
  value=raw.strip()
  if not value or not value.strip(' -－―—ー/'):return
  data[field_id]=dict(raw=value,label=label,**(evidence or {}))
  if verification:data[field_id]['verification']=verification
 def marks(data, values, label, evidence=None, verification='official_pb_claim_only'):
  for line in values:
   match=MARK.match(clean(line))
   if not match or not re.search(r'\d',match[2]) or not re.search(r'[.秒:’\'”"]',match[2]):continue
   event=match[1].lower()
   if event.startswith('ハーフ'):event='half'
   field(data,event if event in {'1500m','3000m','5000m','10000m','half'} else 'other_'+event,line,label,evidence=evidence,verification=verification)
 def labeled(data,node,evidence=None):
  for label,cell in pairs(node):
   v=lines(cell)
   if label=='氏名':continue
   if label in FIELDS and v:field(data,FIELDS[label],v[-1] if label=='出身高校' else ' / '.join(v),label,evidence=evidence)
   if label=='出身高校' and len(v)==2:field(data,'prefecture',v[0],label,evidence=evidence)
   if label in ('自己ベスト','自己最高記録','自己記録','ベスト記録'):marks(data,v,label,evidence)
 if site=='chuo':
  for i,n in enumerate(doc.find('div',**{'class':'senshu'}),1):
   fields={};labeled(fields,n)
   field(fields,'grade',source['grade'],'学年ページ')
   header=node_text(n.find('h4'))
   name,role=split_role(header)
   field(fields,'role',role,'選手欄の役職')
   add(name,f'.senshu[{i}]',fields,'staff_or_unconfirmed' if NON_RUNNER.search(role) else 'athlete')
   rows[-1]['rawName']=header
 elif site=='nodai':
  for n in doc.find('table',**{'class':'tablepress'}):
   data=dict(pairs(n))
   if '氏名' not in data:continue
   fields={};labeled(fields,n)
   vals=lines(data['氏名'])
   if len(vals)>1:field(fields,'romanized',vals[1],'氏名')
   field(fields,'grade',source['grade'],'学年ページ')
   name,role=split_role(vals[0])
   field(fields,'role',role,'名册职务')
   add(name,'#'+n.attrs['id'],fields,'staff_or_unconfirmed' if NON_RUNNER.search(role) else 'athlete')
   rows[-1]['rawName']=vals[0]
 elif site=='waseda':
  if '長距離'!=clean(node_text(doc.find('h2'))):raise ValueError('Wrong Waseda block')
  for n in doc.find('a',**{'class':'c-profile--card'}):
   fields={}
   link=urllib.parse.urljoin(url,n.attrs['href'])
   field(fields,'reading',texts(n,'div','c-profile__name-kana'),'名册')
   field(fields,'detail_url',link,'個人ページ')
   name=texts(n,'div','c-profile__name')
   if link in (details or {}):
    sub,ev=details[link]; profile=Document(sub).root
    if clean(texts(profile,'div','c-profile__name')).replace(' ','') not in ('',clean(name).replace(' ','')):raise ValueError('Waseda detail mismatch')
    labeled(fields,profile,ev)
   add(name,n.attrs['href'],fields)
 elif site=='aoyama':
  for i,n in enumerate(doc.find(**{'class':'member-card'}),1):
   fields={}
   field(fields,'reading',texts(n,'div','member-name-kana'),'名册')
   name=texts(n,'div','member-name')
   loc=n.attrs.get('id') or f'.member-card[{i}]'
   if n.tag!='a':
    add(name,loc,fields,'staff_or_unconfirmed');continue
   tags=[clean(v.text()) for v in n.find('div',**{'class':'member-grade-tag'})]
   grade=next((v for v in tags if re.fullmatch('[1-4]年',v)),None)
   if not grade:raise ValueError('Unexpected Aoyama grade')
   field(fields,'grade',grade,'学年')
   field(fields,'detail_url',urllib.parse.urljoin(url,n.attrs['href']),'個人ページ')
   for item in n.find('div',**{'class':'meta-item'}):
    label=texts(item,'span','meta-label'); v=texts(item,'span','meta-value')
    if label=='出身' and re.search('校|学園',v):field(fields,'high_school',v,label)
    if label in FIELDS:field(fields,FIELDS[label],v,label)
   marks(fields,[texts(ch,'span','best-event')+': '+texts(ch,'span','best-time') for ch in n.find('div',**{'class':'best-chip'})],'best-chip',verification='official_profile_mark_only')
   add(name,'#'+loc,fields,'staff_or_unconfirmed' if any(NON_RUNNER.search(v) for v in tags) else 'athlete')
 elif site=='kokugakuin':
  section,=doc.find('div',id='cate02')
  for n in section.find('div',**{'class':'fancybox-member'}):
   fields={}; card=n.find('p',**{'class':'name'})[0]; name=first_text(card)
   field(fields,'romanized',texts(card,'span','eng'),'氏名')
   grade=texts(n,'p','grade').split('[')[0].strip()
   field(fields,'grade',grade,'学年')
   values=[s for p in n.find('p',**{'class':'txt'}) for s in lines(p)]
   for line in values:
    label,sep,value=clean(line).partition(':')
    if sep and label in FIELDS:field(fields,FIELDS[label],value,label)
   marks(fields,values,'長距離プロフィール',verification='official_profile_mark_only')
   add(name,'#'+n.attrs['id'],fields)
 elif site=='soka':
  active=False;role='athlete';grade=''
  for n in doc.find():
   if n.tag=='h8':
    header=clean(n.text());m=re.search('[1-4]年生',header)
    if m:active=True;grade=m[0];role='staff' if 'マネージャー' in header else 'athlete'
   if not active or n.tag!='p' or n.attrs.get('class')!='mem_name':continue
   links=n.find('a')
   if not clean(n.text()):continue
   if not links:raise ValueError('Named Soka card has no source locator')
   link=links[0]; loc=link.attrs['href']; name=first_text(link) or lines(link)[0]; fields={}
   modals=doc.find('div',id=loc.removeprefix('#'))
   if len(modals)!=1 or not modals[0].find('h50'):
    add(name,loc,fields,'detail_layout_unconfirmed');continue
   modal=modals[0]
   labeled(fields,modal)
   h=modal.find('h50')[0]
   if clean(first_text(h)).replace(' ','')!=clean(name).replace(' ','') and clean(node_text(h.find('font'))).strip('()').replace(' ','')!=clean(name).replace(' ',''):
    field(fields,'detail_name',first_text(h),'modal heading')
    add(name,loc,fields,'identity_mismatch');continue
   field(fields,'reading',node_text(h.find('font')).strip('（）()'),'プロフィール仮名')
   field(fields,'grade',grade,'学年')
   tags=lines(link.find('font')[0]) if link.find('font') else []
   final='staff_or_unconfirmed' if role=='athlete' and any(NON_RUNNER.search(t) for t in tags) else role
   add(name,loc,fields,final)
 elif site=='tokai':
  grade=''
  for n in doc.find():
   if n.tag=='h2':grade=clean(n.text())
   if n.tag!='div' or 'team_block_modal' not in n.attrs.get('class','').split():continue
   fields={}; name=texts(n,'p','name'); role=texts(n,'p','position').replace('\u200b','')
   if re.fullmatch('[1-4]年生',grade):field(fields,'grade',grade,'学年')
   field(fields,'romanized',texts(n,'p','beviet'),'氏名')
   field(fields,'role',role,'役職')
   areas=n.find('div',**{'class':'txt_area'})
   ps=areas[0].find('p') if areas else []
   for i,p in enumerate(ps):
    t=clean(p.text())
    if i+1<len(ps):
     if t=='【出身高校】':field(fields,'high_school',ps[i+1].text(),t)
     if t=='【学部/学科】':field(fields,'faculty',ps[i+1].text(),t)
    m=re.match(r'(\d{4}年\d+月\d+日)([^生]+)生まれ',t)
    if m:
     field(fields,'birth_date',m[1],'生まれ')
     field(fields,'prefecture',m[2],'生まれ')
   marks(fields,[li.text() for li in n.find('li')],'自己ベスト')
   disposition='staff_or_unconfirmed' if not re.fullmatch('[1-4]年生',grade) or NON_RUNNER.search(role) else 'athlete'
   add(name,f'{grade} modal {examined+1}',fields,disposition)
 elif site=='juntendo':
  for n in doc.find('section',**{'class':'member'}):
   grade=next((clean(x.text()) for x in n.find('span') if re.fullmatch('[1-4]年生',clean(x.text()))),None)
   if not grade:continue
   for i,li in enumerate(n.find('li'),1):
    fields={}; box=li.find('div',**{'class':'box'})[0]; inner=box.find('div')[0]
    name=node_text(inner.find('p')); spans=inner.find('span')
    field(fields,'reading',node_text(spans),'氏名')
    if len(spans)>1 and re.fullmatch(r'\d{4}[./]\d{1,2}[./]\d{1,2}',spans[1].text().strip()):field(fields,'birth_date',spans[1].text(),'生年月日')
    field(fields,'grade',grade,'学年')
    labeled(fields,box)
    role='staff_or_unconfirmed' if NON_RUNNER.search(box.text()) else 'athlete'
    add(name,f'#{n.attrs["id"]} li {i}',fields,role)
 elif site=='teikyo':
  table,=doc.find('table',**{'class':'membertable'})
  for i,tr in enumerate(table.find('tr'),1):
   c=tr.find('td')
   if not c:continue
   if len(c)!=6:raise ValueError('Teikyo table changed')
   fields={}; role=c[1].text().strip(); names=lines(c[2]); d=lines(c[3])
   if len(names)>1:field(fields,'romanized',names[1],'名前')
   field(fields,'faculty',d[0] if d else '','学部学科')
   m=re.search('[1-4]年',clean(c[3].text()))
   if m:field(fields,'grade',m[0],'学部学科')
   field(fields,'prefecture',c[4].text(),'出身地');field(fields,'high_school',c[5].text(),'出身校')
   link=c[2].find('a')[0].attrs['href']
   field(fields,'detail_url',link,'名前')
   if link in (details or {}):
    sub,ev=details[link]; detail=Document(sub).root
    tab,=detail.find('table',**{'class':'memberDetailTable'})
    if clean(texts(tab,'em','name')).replace(' ','')!=clean(names[0]).replace(' ',''):
     add(names[0],f'membertable row {i}',fields,'identity_mismatch');continue
    labeled(fields,tab,ev)
   add(names[0],f'membertable row {i}',fields,'staff_or_unconfirmed' if NON_RUNNER.search(role) or not m else 'athlete')
 elif site=='komazawa':
  by_name={}
  if not doc.find('dl',**{'class':'noto'}):return rows
  for n in doc.find('dl',**{'class':'noto'}):
   title=clean(node_text(n.find('dt')));match=re.match(r'(5000m|10000m|ハーフマラソン)',title)
   if not match:continue
   event='half' if match[1]=='ハーフマラソン' else match[1]
   for i,tr in enumerate(n.find('tr'),1):
    c=tr.find('td')
    if len(c)!=3:continue
    m=re.match(r'(.+?)\s*\(([1-4]年生)\)',clean(c[1].text()))
    if not m:raise ValueError('Unmapped athlete ranking row')
    name,grade=m.groups()
    entry=by_name.setdefault(name,(f'{title} row {i}',{}))
    field(entry[1],'grade',grade,'現役選手ランキング')
    field(entry[1],event,c[2].text(),f'{title} row {i}',verification='official_profile_mark_only')
  for name,(loc,fields) in by_name.items():add(name,loc,fields)
 else:raise ValueError(site)
 if not examined:raise ValueError(f'No roster records in {site}')
 return rows
