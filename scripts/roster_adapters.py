"""Explicit official-roster adapters. No fuzzy names, staff, or sport inference."""
import re,unicodedata
from html_tree import Document

def clean(s):return re.sub(r'\s+',' ',unicodedata.normalize('NFKC',s)).strip()
def parse_roster(text,config):
 kind=config['parser_type'];rows=[]
 def add(n,locator,grade=None,reading=None,high_school=None,published_marks=None):
  n=clean(n)
  if n:rows.append(dict(name=n,university_id=config['university_id'],discipline='long-distance',role='athlete',official=True,source_url=config['roster_url'],source_key=config['key'],locator=locator,grade=grade,reading=reading,high_school=high_school,published_marks=published_marks or [],roster_season=config['roster_season'],retrieved_at=config['retrieved_at']))
 if kind=='nssu-html':
  d=Document(text).root;uls=d.find('ul',**{'class':'group_駅伝男子'})
  if len(uls)!=1:raise ValueError('NSSU section changed')
  for li in uls[0].find('li'):
   if any(s in li.text() for s in ['マネージャー','主務','スタッフ']):continue
   names=li.find('div',**{'class':'playername'});grade=li.find('div',**{'class':'position'});reading=li.find('div',**{'class':'phonetic'})
   if len(names)==1:add(names[0].text(),li.find('a')[0].attrs['href'],clean(grade[0].text()) if grade else None,clean(reading[0].text()) if reading else None)
 elif kind=='tiu-html':
  tables=Document(text).root.find('table');tables=[t for t in tables if len(t.find('tr'))>20]
  if len(tables)!=1:raise ValueError('TIU table changed')
  for i,tr in enumerate(tables[0].find('tr')):
   cells=tr.find('td')
   if len(cells)==5 and re.search(r'[1-4]年',cells[3].text()):add(re.sub(r'[（(].*?[）)]','',cells[0].text()),f'選手紹介 table row {i}',clean(cells[3].text()),high_school=clean(cells[4].text()))
 elif kind=='asia-html':
  for sec in Document(text).root.find('section',**{'class':'block_member_list'}):
   heading=sec.find('h4')[0].text().strip()
   if not re.fullmatch('[1-4]年生',heading):continue
   for node in sec.find('span',**{'class':'name'}):
    raw=node.text().strip()
    if not raw:continue
    add(re.split('[（(]',raw)[0],node.parent.attrs.get('href','') or heading,heading)
 elif kind in ['cgu-web-text','musashino-web-text']:
  lines=[(int(m[1]),m[2].strip()) for m in re.finditer(r'^L(\d+):\s?(.*)$',text,re.M)]
  if kind=='cgu-web-text':
   active=False;grade=None
   for line,value in lines:
    if value.startswith('メンバー'):active=True
    if value.startswith('[Input] スタッフ'):active=False
    if not active:continue
    if re.fullmatch('[1-4]年生',value):grade=value
    m=re.search(r'【\d+†(.+?)[（(]([^）)]+)[）)]】',value)
    if m and grade:add(m[1],f'web-text L{line}',grade,reading=m[2])
  else:
   active=False;grade=None
   for i,(line,value) in enumerate(lines):
    if value=='部員紹介':active=True
    if active and value=='マネージャー':active=False
    if not active:continue
    if re.fullmatch('[1-4]年',value):grade=value
    if re.fullmatch(r'【\d+†Image】',value) and grade:
     following=[(n,v) for n,v in lines[i+1:] if v]
     if not following:continue
     n,nm=following[0];block=[]
     for _,v in following[1:]:
      if '†Image】' in v or v.startswith('〖'):break
      block.append(v)
     marks=[v for v in block if re.match(r'^(1500|5000|10000|ハーフ)',unicodedata.normalize('NFKC',v))]
     reading=next((v.strip('（）') for v in block if v.startswith('（')),None);hs=next((v for v in block if '出身高校' in v),None)
     add(nm,f'web-text L{n}',grade,reading,hs,marks)
 else:raise ValueError('Unknown adapter')
 if not rows:raise ValueError('Empty roster; fail closed')
 keys=[(r['university_id'],re.sub(r'\s+','',r['name'])) for r in rows]
 if len(keys)!=len(set(keys)):raise ValueError('Repeated roster names require review')
 return rows
