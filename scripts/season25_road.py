"""Byte-pinned 2025 men's road result partitions. No file, identity, or network operations."""
import hashlib
import re
import unicodedata as ud

# Kanagawa's table 33 is the July 13 Shibetsu half. The school header
# misnumbers it as 78; the host's schedule identifies edition 38.
FROZEN = {('31ec4962b31e55c2b8315d56c438e41084f57d63a63ff945dc61b58f47d41af6', '2025-07-13', 'half-marathon'): 54,
          ('bf03cbb4dd9f28383a9d24ab5e09762f70a927acbe7b29d81466aa1c1d093612', '2025-01-12', 'half-marathon'): 1,
          ('0ed1b44d1adfb634831084fe17cd4d1cc506dfa17a799f37d2c2c9eaf8627361', '2025-01-19', 'half-marathon'): 2,
          ('02a1730d9221435025d4054abe38fbb9812b32261ad19581cfc8f37d75f8abf8', '2025-01-26', 'half-marathon'): 4,
          ('d45bacaeee767c10cb17d9ee9bc137e462d8c7a1826bfa5bc6761cb6ab72206d', '2025-02-02', 'half-marathon'): 7,
          ('2f086b333684372863d67a52bb74f7872c592da57bc950d28e0f3ff2368e83ad', '2025-02-02', 'half-marathon'): 8,
          ('5f96c0c6bb13ed9da1bfee6b3b1e7c2c5397f0f805253bc4c592a546fb8464c5', '2025-02-02', 'half-marathon'): 9,
          ('ffbb376ce765c3e315a0c1f60155db6e58f7a8f031fff4b75b2bedf6340bda91', '2025-02-02', 'half-marathon'): 10,
          ('e7e224808836fa140de95437d77cf87d440c0226c9bf0816026da65d75eb615c', '2025-02-02', 'half-marathon'): 11,
          ('13df874020eccca2d02268fa25e7b985b11405ae0fd42a6273d2a5157ff46133', '2025-03-02', 'half-marathon'): 20,
          ('d45bacaeee767c10cb17d9ee9bc137e462d8c7a1826bfa5bc6761cb6ab72206d', '2025-03-09', 'half-marathon'): 22,
          ('86815ecda9346789d0a7b9b4ca892b82c23ffe0a6aaef2c79cd80c4c3dc2ba68', '2025-03-09', 'half-marathon'): 23,
          ('d917cb067b14c3db9d1a0efa4cdeb76bdb29c0e823677fcce662d794e8f6f12b', '2025-03-09', 'half-marathon'): 24,
          ('58d06d9cba81d211c680c0a3d51c24d3de1442e920b66c7dc01afeef2c234cfb', '2025-04-06', 'half-marathon'): 28,
          ('e0af6097123d859b1eab498145294f35ee4a8cd937925c55d13ccc18b2581a19', '2025-05-11', 'half-marathon'): 32,
          ('6de08c173d07134f00550db78d7569b4e843a54c3ed137bdf4a5e6ac4424a546', '2025-05-18', 'half-marathon'): 39,
          ('3bc8b78ce4b840fc95019b33040be5b70a91dd2be8f3551e4feeebe5676a7ee0', '2025-06-01', 'half-marathon'): 42,
          ('31ec4962b31e55c2b8315d56c438e41084f57d63a63ff945dc61b58f47d41af6', '2025-06-15', 'half-marathon'): 43,
          ('31ec4962b31e55c2b8315d56c438e41084f57d63a63ff945dc61b58f47d41af6', '2025-06-21', 'half-marathon'): 44,
          ('58d06d9cba81d211c680c0a3d51c24d3de1442e920b66c7dc01afeef2c234cfb', '2025-06-29', 'half-marathon'): 47,
          ('2e20e5a9c92799a30a8c1a1c7b1e2f0ca2d2cd9162a2be1cb7dcc2ae01865018', '2025-06-29', 'half-marathon'): 50,
          ('58d06d9cba81d211c680c0a3d51c24d3de1442e920b66c7dc01afeef2c234cfb', '2025-07-13', 'half-marathon'): 53,
          ('612e7cbd78c0985b8118a8713d223cec1ea810cc8ec43000bd99798844fcbae0', '2025-07-13', 'half-marathon'): 55,
          ('3d51fcedc2c65bb74073558ea406fbfb27bbc16e7d03494859d7907547712711', '2025-09-28', 'half-marathon'): 75,
          ('444fbfa7c87c06333d45adb6fadd75fb7d9943e60bff860118b734168213df89', '2025-10-05', 'half-marathon'): 77,
          ('e73e5473842f700e852d293c2ad891751d1238d0b2fbc78845abd7be2b38bd78', '2025-10-19', 'marathon'): 81,
          ('ae87877323f58f3063aaf34a4d843b2a59b4149c851c377f46560d719573820e', '2025-10-19', 'half-marathon'): 82,
          ('f518683d90467e868c411377dc7dbaf33d3f23c32648b76cd3cab602b893baf4', '2025-10-19', 'half-marathon'): 83,
          ('5553aa4bd1450c31acf6c8b105309fc405e946247cee90e8d00fc5c5a5c4e05e', '2025-11-09', 'half-marathon'): 88,
          ('76552df04b528d8af48b89a2d8144eafa20e5cb2e34c7a526a025681ce65a255', '2025-11-30', 'half-marathon'): 95,
          ('eb4e27c8faab8f4722619676a49a77e16977c7b51c5c67c3016e1cb25f655e09', '2025-12-07', 'marathon'): 96}

def norm(s):return ' '.join(ud.normalize('NFKC',s).split())
def clean(el):return norm(' '.join(el.itertext()))
def can(s):return norm(s).replace(' ','').replace('⻄','西').replace('戶','戸')
def university(team):
 return bool(re.fullmatch(r'[^\s\d・\[\]()#\+]+大(?:学|學|二部|学院|学大学院|学陸上部|学陸上競技部|学駅伝部|学医学部|学繊維学部|短期大学部)?',team)) and not re.search('学連|選抜|連合|社会人|同好|附属|高校|大学法人|チーム|再生大学|えびす大学|ゑびす大学|市生涯大学|病院|厚木大学|東京国際大学校|日本航空大学校|小学校|土浦日大|中学校|中高|^[一二三四五六七八九十]?大$',team)

TEAM = {7:('中央学院大学',10),22:('中央学院大学',7),28:('中央学院大学',67),47:('中央学院大学',41),53:('中央学院大学',37),43:('神奈川大学',36),44:('神奈川大学',35),54:('神奈川大学',33),8:('順天堂大学',1),10:('順天堂大学',1),24:('順天堂大学',1),50:('順天堂大学',1),55:('順天堂大学',1),9:('立教大学',1),95:('立教大学',1),23:('國學院大學',1),48:('学習院大学',11)}

def parse(data: bytes, entry: dict):
 digest=hashlib.sha256(data).hexdigest()
 if entry['sha256']!=digest:raise ValueError('Digest mismatch')
 i=FROZEN.get((digest,entry['date'],entry['event']))
 if i is None:raise ValueError('Unknown road partition')
 expected=('team-2025-review' if i in TEAM else 'road-2025-review')
 if entry['layout']!=expected:raise ValueError('Unexpected road source type')
 def doc(_):
  from lxml import html
  for enc in ('utf-8-sig','cp932','euc-jp'):
   try:return html.fromstring(data.decode(enc))
   except UnicodeError:continue
  raise ValueError('Unrecognized HTML encoding')
 def pages(_):
  import pypdfium2 as pf
  with pf.PdfDocument(data)as d:
   for n in entry['pages']:
    page=d[n-1]
    t=page.get_textpage()
    try:lines=t.get_text_bounded().splitlines()
    finally:t.close();page.close()
    yield n,lines
 out=[]
 def emit(i,pt,name,team,time,rank,scope='overall'):
  t=norm(time)
  if not university(team):return
  if not re.fullmatch(r'0?[01-6]:[0-5]\d:[0-5]\d',t):raise ValueError((i,pt,time))
  if t.startswith('0') and t[1]!=':':t=t[1:]
  assert 0<int(t[0])<=4 and re.fullmatch(r'\d:[0-5]\d:[0-5]\d',t) or t=='0:59:30',(i,t)
  assert name and len(can(name))>1 and not re.search('[0-9]',name),(i,pt,name)
  assert rank is None or int(rank)>0,(i,pt,rank)
  out.append(dict(name=norm(name),team=norm(team),time=t,rank=int(rank)if rank else None,
                  heat=None,rank_scope=scope,locator=pt,round='final'))
 def pdfpt(n,k):return f'page/{n}/pdfium-line/{k}'
 if i in [1,4,11,20,32,39,42,75,77,81,82,83,88]:
  for n,page in pages(i):
   if i==4 and '男子総合' not in norm(' '.join(page)):continue
   if i==11 and '男子 ハーフマラソン 決勝' not in norm(' '.join(page[:19])):continue
   if i==32 and 'JAAF registered Male' not in norm(' '.join(page[:6])):continue
   if i==82 and 'MEN HalfMarathon' not in norm(' '.join(page[:7])).replace('WOMEN',''):continue
   for k,l in enumerate(page,1):
    if i==1 and '女子' in l:break
    if not re.search('大',norm(l)):continue
    pt=pdfpt(n,k)
    if i==4:
     m=re.fullmatch(r'(\d+) \d+ ([^0-9 ｦ-ﾟ]+(?: [^A-Za-z0-9 ｦ-ﾟ]+)?) [ｦ-ﾟ･ \u3000]+ \d{2} [^･ ]+･([^ ]+) (?:[0-9:() ]+) ([01]:\d\d:\d\d) \([0-9: ]+\)',l.strip())
     if m:emit(i,pt,m[2],norm(m[3]),m[4],m[1])
    elif i==11:
     m=re.match(r'^(\d+) \d+ (\d?\d?:?\d\d:\d\d) (.+?) [A-Za-z][^・]+・(?:[^･ ]+･)?([^ ]+)',l.strip())
     if m:
      name=m[3];t=m[2]
      if t.count(':')==1:t='0:'+t
      emit(i,pt,name,norm(m[4]),t,m[1])
    elif i==20:
     m=re.fullmatch(r'(\d+) \d+ (.+?) (\d:\d\d:\d\d) \S+ (\S+)',l.strip())
     if m:emit(i,pt,m[2],norm(m[4]),m[3],m[1])
    elif i==32:
     if k<8:continue
     team=l.split()[-1]if l.split() else ''
     m=re.fullmatch(r'(\d+) (.+?) 0:\d\d:\d\d',page[k-8].strip())
     t=re.fullmatch(r'\d:\d\d:\d\d (\d:\d\d:\d\d)',page[k-2].strip())
     if m and t:emit(i,pt+'/name-minus7-finish-minus1',m[2],norm(team),t[1],m[1],'group')
    elif i==82:
     if k<2:continue
     tt=re.match(r'^(\d+) \d+ .*? (?:[\d:]+ ){4}(\d:\d\d:\d\d)(?: .*)?$',page[k-2].strip())
     m=re.match(r'^(.+?) [^･ ]+･(\S+) \(',l.strip())
     if m and tt:emit(i,pt+'/prev-finish',m[1],norm(m[2]),tt[2],tt[1])
    elif i==77:
     m=re.fullmatch(r'ハーフ (ハーフマラソン男子[^ ]+) (\d+) \d+ ([^ ]+　[^ ]+) (\S+) (\d:\d\d:\d\d)',l.strip())
     if m:emit(i,pt,m[3],norm(m[4]),m[5],m[2],'group')
    elif i==88:
     m=re.fullmatch(r'(\d+) \d+ (.+?) [ｦ-ﾟ･ ]+ (\S+) (\d)時間(\d\d)分(\d\d)秒 \d時間\d\d分\d\d秒',l.strip())
     if m:emit(i,pt,m[2],norm(m[3]),':'.join(m.group(4,5,6)),m[1],'group')
    else:
     arr=l.strip().split(' ')
     sizes={1:8,39:9,42:9,75:8,81:9,83:9}
     if len(arr)!=sizes[i]or not(arr[0].isdigit()and arr[1].isdigit())or not re.fullmatch(r'\d:\d\d:\d\d',arr[-1]):continue
     h=3 if i==1 else 4
     if not re.match(r'^[ｦ-ﾟ]',arr[h]):continue
     school=arr[-3 if i in [1,42]else -2]
     emit(i,pt,' '.join(arr[2:h]),norm(school),arr[-1],arr[0],'group'if i in [75,81,83]else'overall')
 if i==96:
  for n,page in pages(96):
   for k,l in enumerate(page,1):
    m=re.fullmatch(r'(\d+) \d+ (.+?) \(\d+\) ([^ ]+) (?:\d:\d\d:\d\d ){9}(\d:\d\d:\d\d)',l.strip())
    if m:emit(96,pdfpt(n,k),m[2],norm(m[3]),m[4],m[1])
 if i==2:
  for nip,t in enumerate(doc(i).xpath('//table'),1):
    for k,tr in enumerate(t.xpath('.//tr'),1):
     r=[clean(s)for s in tr.xpath('./td')]
     if len(r)==7 and r[0].startswith('ハーフ男子') and r[1].isdigit():
      emit(i,f'table/{nip}/row/{k}',r[4],r[6],r[2],r[1],'group')
 if i in TEAM:
  team,n=TEAM[i]
  t=doc(i).xpath('//table')[n-1]
  for k,tr in enumerate(t.xpath('.//tr'),1):
   r=[clean(x)for x in tr.xpath('./td|./th')]
   pt=f'table/{n}/row/{k}'
   if i==10 and k==5 or i==24 and 'T'in r[-1] and r[0]:
    continue
   if i in (8,10,24,50,55):
    if k<3 or not r[0]:continue
    m=re.fullmatch(r'(\d\d)[’:′](\d\d)',r[3])
    mm=int(m[1]); t=f'{mm//60}:{mm%60:02d}:{m[2]}'
    rk=r[0].rstrip('着')
   elif i in (9,95,23):
    if k<2:continue
    rk=r[2].rstrip('着') if i!=23 else None
    t=r[3][:7].replace('’',':')
   else:
    if r[0]=='順位':continue
    rk='1'if r[0]=='優勝'else r[0].rstrip('着位')
    m=re.match(r"^(\d)[°:](\d\d)['′](\d\d)",r[2])
    t=':'.join(m.groups())
   name=re.sub(r'(\([1-4]年\)|[1-4])$','',r[1]).strip()
   emit(i,pt,name,team,t,rk,'group'if i in (28,43,44,95)else'unknown')
 return out
