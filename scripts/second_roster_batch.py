"""Stage two groups of captured Phase 5.7E official long-distance identities."""
import argparse
import collections
import copy
import hashlib
import json
import pathlib
import re
from performance_import import atomic, load
from profile_supplement import key, plan_profiles, publish
from roster_registration import context, register
from identity_matching import Matcher, school
from second_roster_adapters import parse_html, qualifier_rows, team_cells

PDF_KEY="startlist-pdf"
HTML_TEAMS={"daito":"大東文化大学","rikkyo":"立教大学","nihon":"日本大学","hosei":"法政大学","tsukuba":"筑波大学"}
PDF_BATCH={1:(3,4,13,17,19),2:(18,20,21,22,23,24,25,28,29,30)}
def save(path,value):
    atomic(path,(json.dumps(value,ensure_ascii=False,indent=2)+"\n").encode())

def snapshot(audit,entry):
    path=audit/"snapshots"/entry["snapshot"]
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=entry["sha256"]:
        raise ValueError(f"Snapshot drift: {entry['url']}")
    return raw

def run(repo, audit, batch, write=False, require_idempotent=False):
    dest=audit/f"batch-{batch}"
    dest.mkdir(exist_ok=True)
    regpath=repo/"data/registry/university-rosters.json"
    profpath=repo/"data/rosters/profile-supplements.json"
    state=load(regpath); original=copy.deepcopy(state)
    before=load(profpath)
    state.setdefault("universities",[])
    legacy={r["athleteId"]:r for r in load(repo/"data/presentation/athlete-profiles.json")["profiles"]}
    indexed={r["key"]:r for r in load(audit/"fetch.json")}
    pdf=indexed[PDF_KEY]
    snapshot(audit,pdf)
    geometry=load(audit/"startlist-cells.json")
    if geometry["pdfSha256"]!=pdf["sha256"]:raise ValueError("Qualifier table is not bound to its PDF")
    teams=team_cells(geometry["cells"])
    canonical=[]
    errors=[]
    if batch==1:
        detail_files=load(audit/"detail-fetch.json")
        details={d["url"]:(snapshot(audit,d).decode("utf-8-sig"),dict(source_url=d["url"],snapshotSha256=d["sha256"],stage="B"))
                 for d in detail_files if d["status"]=="ok"}
        errors.extend(d for d in detail_files if d["status"]!="ok")
        for site,name in HTML_TEAMS.items():
            e=indexed[site]
            if e["status"]!="ok":errors.append(e);continue
            male={key(row["name"]) for row in qualifier_rows(11,*teams[11]) if row["role"]=="athlete"}
            html=snapshot(audit,e).decode("utf-8-sig")
            canonical.append((site,name,e,parse_html(site,html,e["url"],details,male),None,"university_team"))
    for number in PDF_BATCH[batch]:
        name,rows=teams[number]
        canonical.append((f"hakone103-qualifier-{number}",name,pdf,qualifier_rows(number,name,rows),2026,"organizer_startlist"))
    configs=[];members=[];candidates=[];exclusions=[];school_stats=[]
    prior_universities=load(repo/"data/registry/entities.json")["universities"]+state["universities"]
    if not any(s["id"]=="official-hakone-103-qualifier-startlist" for s in state["sources"]):
        state["sources"].append({"id":"official-hakone-103-qualifier-startlist","title":"第103回箱根駅伝予選会 男子スタートリスト",
            "url":pdf["url"],"collectedAt":"2026-12-07","revision":pdf["sha256"],"locator":"PDF p.1, labeled university boxes","coverage":"Official men's team entry identity; no result or PB imports"})
    for source_key,name,e,rows,season,kind in canonical:
        university_matches=[u for u in prior_universities if school(u["name"])==school(name)]
        if len(university_matches)>1:raise ValueError(f"Ambiguous school {name}")
        if university_matches:
            uid=university_matches[0]["id"]
        elif kind=="organizer_startlist":
            uid="university-"+hashlib.sha256(name.encode()).hexdigest()[:12]
            if any(u["id"]==uid for u in prior_universities):raise ValueError("University ID collision")
            entity=dict(id=uid,name=name,sourceId="official-hakone-103-qualifier-startlist")
            state["universities"].append(entity);prior_universities.append(entity)
        else:raise ValueError(f"No official university entity for {name}")
        cfg=dict(key=source_key,university_id=uid,university_name=name,official_website=e["url"],roster_url=e["url"],
                 roster_season=season,source_type=kind,parser_type=("pdf-team-cell" if season else "57e-"+source_key),
                 scope=("Official men's qualifier startlist; identity only" if season else "Official men's long-distance roster"),
                 retrieved_at="2026-12-07",snapshot=e["snapshot"],snapshot_sha256=e["sha256"])
        configs.append(cfg)
        registry,history=context(repo,state)
        matcher=Matcher(registry,history,{u["id"]:u["id"] for u in registry["universities"]})
        counts=collections.Counter(key(r["name"]) for r in rows if r["role"]=="athlete")
        eligible=0
        for row in rows:
            row.update(school=source_key,university_id=uid,season=season,source_url=e["url"])
            if row["role"]!="athlete":
                exclusions.append(row);continue
            if counts[key(row["name"])]!=1:
                row["role"]="duplicate_source_identity";exclusions.append(row);continue
            decision=matcher.match(dict(record_id=row["locator"],athlete_name_original=row["name"],school_name_original=uid,race_date="2026-12-07"))
            if decision["status"] not in ("AUTO_MATCHED","UNMATCHED"):
                row.update(role=decision["status"],identityDecision=decision);exclusions.append(row);continue
            aid=decision["athlete_id"]
            if aid in before["roles"] and before["roles"][aid]["status"]=="ROLE_UNCONFIRMED":
                row["role"]="prior_role_hold";exclusions.append(row);continue
            v=lambda f:(row["fields"].get(f) or {}).get("raw")
            members.append(dict(name=row["name"],university_id=uid,official=True,role="athlete",discipline="long-distance",source_key=source_key,
                                source_url=e["url"],retrieved_at="2026-12-07",roster_season=season,locator=row["locator"],
                                grade=v("grade"),reading=v("reading"),
                                high_school=v("high_school") if source_key!="tsukuba" else None))
            for field in row["fields"].values():
                field.setdefault("stage","A");field.setdefault("source_url",e["url"]);field.setdefault("snapshotSha256",e["sha256"])
                field["locator"]=row["locator"]+" / "+field.get("locator",field["label"]);field["date"]="2026-12-07"
            row["fields"]["name"]={"raw":row["rawName"]}
            candidates.append(row);eligible+=1
        school_stats.append(dict(key=source_key,name=name,universityId=uid,rows=len(rows),eligible=eligible,excluded=len(rows)-eligible,url=e["url"],source_type=kind,date="2026-12-07"))
    registry,history=context(repo,state)
    out,decisions=register(registry,history,state,members,configs)
    for row,d in zip(candidates,decisions):
        row["athlete_id"]=d["athlete_id"] if d["status"] in ("REGISTERED_NEW","REUSED_EXISTING") else None
    supplemental,fields=plan_profiles(before,candidates,legacy,set(),before["roles"],{})
    if require_idempotent and (out!=original or supplemental!=before):
        raise ValueError("Replay would change the registry or profile store")
    if write=="profile-enrichment":
        if out!=original:raise ValueError("Profile enrichment changed the identity registry")
        publish(profpath,supplemental,dest/"profile-enrichment-rollback.json")
    elif write:
        for obj,old,receipt in [(out,original,"registry-rollback.json"),(supplemental,before,"profiles-rollback.json")]:
            if obj!=old and (dest/receipt).exists():raise ValueError(f"Backup already exists: {receipt}")
        publish(regpath,out,dest/"registry-rollback.json")
        publish(profpath,supplemental,dest/"profiles-rollback.json")
        all_sources=[cfg for cfg in out["snapshots"] if cfg["key"] in HTML_TEAMS or cfg["key"].startswith("hakone103-qualifier-")]
        save(repo/"data/rosters/second-scale-sources.json",all_sources)
    for name,payload in [("schools",school_stats),("candidates",candidates),("decisions",decisions),("fields",fields),("exclusions",exclusions),("technical-errors",errors)]:
        save(dest/(name+".json"),payload)
    print(batch,collections.Counter(d["status"] for d in decisions),collections.Counter(x["status"] for x in fields),collections.Counter(x["role"] for x in exclusions))

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--audit",type=pathlib.Path,required=True)
    parser.add_argument("--batch",type=int,choices=[1,2],required=True)
    parser.add_argument("--write",action="store_true")
    parser.add_argument("--profile-enrichment",action="store_true")
    parser.add_argument("--require-idempotent",action="store_true")
    args=parser.parse_args()
    if sum((args.write,args.profile_enrichment,args.require_idempotent))>1:
        parser.error("Choose a single execution mode")
    run(pathlib.Path(__file__).resolve().parents[1],args.audit,args.batch,
        "profile-enrichment" if args.profile_enrichment else args.write,args.require_idempotent)
