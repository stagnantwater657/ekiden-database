"""Capture one immutable version of the three extended official roster sources."""
import argparse, hashlib, json, pathlib, time, urllib.parse, urllib.request
from html_tree import Document
from performance_import import atomic, load

def capture(configs, output, date, seasons, direct=False):
 output.mkdir(parents=True, exist_ok=True)
 opener=urllib.request.build_opener(urllib.request.ProxyHandler({})) if direct else urllib.request.build_opener()
 def fetch(path,url,post=None):
  if path.exists():raise FileExistsError(path)
  request=urllib.request.Request(url,data=post,headers={'User-Agent':'EkidenDatabase/1.0 official roster collection'})
  with opener.open(request,timeout=25) as response:
   raw=response.read(4_000_001)
   if len(raw)>4_000_000:raise ValueError('Response too large')
  atomic(path,raw)
  time.sleep(0.7)
  return raw
 snapshots=[]
 for original in configs:
  row=dict(original,retrieved_at=date,roster_season=seasons.get(original['key']))
  raw=fetch(output/row['snapshot'],row['roster_url'])
  row['snapshot_sha256']=hashlib.sha256(raw).hexdigest()
  if row['key']=='meiji':
   section,=Document(raw.decode('utf-8-sig')).root.find('div',**{'class':'memberResult'})
   for member in section.find('a',**{'class':'js_modal2'}):
    member_id=member.attrs['data-id']
    if not member_id.isdigit():raise ValueError('Invalid member locator')
    endpoint=urllib.parse.urljoin(row['roster_url'],'/wp-admin/admin-ajax.php')
    fetch(output/f'meiji-{member_id}.json',endpoint,urllib.parse.urlencode({'action':'handleMember','memberid':member_id}).encode())
  snapshots.append(row)
 return snapshots

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--config',type=pathlib.Path,required=True);p.add_argument('--directory',type=pathlib.Path,required=True)
 p.add_argument('--date',required=True);p.add_argument('--season',action='append',default=[],help='school=year only if supported by source')
 p.add_argument('--direct',action='store_true');args=p.parse_args()
 seasons={key:int(year) for key,year in (item.split('=',1) for item in args.season)}
 configs=capture(load(args.config),args.directory,args.date,seasons,args.direct)
 atomic(args.directory/'extended-sources.json',(json.dumps(configs,ensure_ascii=False,indent=2)+'\n').encode())
