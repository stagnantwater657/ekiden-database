"""Re-evaluate university records after registration; no writes to original snapshots or IDs."""
import argparse, csv, json, pathlib
from identity_matching import Matcher
from roster_registration import context
from performance_import import load, atomic

def rematch(repo, previous, classification):
 state=load(repo/'data/registry/university-rosters.json')
 registry,history=context(repo,state,historical_results=True)
 rows,manifest=rematch_records(registry,history,load(repo/'scripts/identity-school-aliases.json')['aliases'],previous,classification)
 rule_version='5.7e-dated-roster-name-university-v1'
 for row in rows:row['rule_version']=rule_version
 manifest['rule_version']=rule_version
 return rows,manifest

def rematch_records(registry,history,aliases,previous,classification):
 counter={row['record_id']:row['counter_evidence'] for row in previous if row.get('counter_evidence')}
 matcher=Matcher(registry,history,aliases,counter)
 ids={r['record_id'] for r in classification if '大学' in r['category']}
 names={a['id']:a['name'] for a in registry['athletes']}
 output=[]
 for old in previous:
  if old['record_id'] not in ids:continue
  row=old['source_record']; decision=matcher.match(row)
  decision.update(source_record=row,registered_name=names.get(decision['athlete_id']))
  output.append(decision)
 if {r['record_id'] for r in output}!=ids:raise ValueError('Missing university source records')
 ready=[r for r in output if r['status']=='AUTO_MATCHED' and r['source_record']['valid_finish'] and r['source_record']['status']=='FINISHED']
 return output,{'rule_version':'5.6-official-roster-name-university-v1','records':ready}

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--repo',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[1]);p.add_argument('--previous',required=True);p.add_argument('--classification',required=True);p.add_argument('--output',required=True);p.add_argument('--manifest',required=True);a=p.parse_args()
 with open(a.classification,encoding='utf-8-sig',newline='') as f:classification=list(csv.DictReader(f))
 rows,manifest=rematch(a.repo,load(a.previous)['records'],classification)
 for path,value in [(a.output,rows),(a.manifest,manifest)]:atomic(path,(json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode())
 print(json.dumps({'evaluated':len(rows),'ready':len(manifest['records'])}))
