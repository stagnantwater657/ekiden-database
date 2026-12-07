"""Collect official roster pages once per snapshot, then invoke explicit adapters.
Use --offline for saved HTML or a tool-extracted text snapshot after a documented access failure.
Never bypass 403/login/challenges; unknown layouts fail closed. Snapshots outside repository.
"""
import argparse,pathlib,json,hashlib,time,urllib.request
from roster_adapters import parse_roster
from performance_import import load,atomic

def collect(configs,directory,offline=True,direct=False):
 rows=[];records=[]
 for c in configs:
  path=directory/c['snapshot']
  if not offline:
   if c['parser_type'].endswith('web-text'):raise ValueError('This adapter needs a documented tool-extracted snapshot')
   opener=urllib.request.build_opener(urllib.request.ProxyHandler({})) if direct else urllib.request.build_opener()
   req=urllib.request.Request(c['roster_url'],headers={'User-Agent':'EkidenDatabase/1.0 official-roster research'})
   with opener.open(req,timeout=30) as response:body=response.read()
   if path.exists() and path.read_bytes()!=body:raise ValueError('Snapshot exists: use a new snapshot filename')
   atomic(path,body);time.sleep(1)
  body=path.read_bytes();actual=hashlib.sha256(body).hexdigest()
  if actual!=c['snapshot_sha256']:raise ValueError('Snapshot integrity mismatch')
  members=parse_roster(body.decode('utf-8-sig'),c);rows.extend(members);records.append({'key':c['key'],'count':len(members),'sha256':actual,'path':str(path),'url':c['roster_url']})
 return rows,records
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--config',required=True);p.add_argument('--snapshots',type=pathlib.Path,required=True);p.add_argument('--output',required=True);p.add_argument('--collect',action='store_true');p.add_argument('--direct',action='store_true');a=p.parse_args();members,evidence=collect(load(a.config),a.snapshots,not a.collect,a.direct);atomic(a.output,(json.dumps(members,ensure_ascii=False,indent=2)+'\n').encode());print(json.dumps(evidence,ensure_ascii=False))
