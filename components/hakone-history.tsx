import Link from "next/link";
import { representedUniversityId } from "../lib/athlete-search";
import { formatTime, type QueryParams } from "../lib/query";
import type { GuideRace } from "../lib/section-guide";
import type { LegHistoryData, LegRunner } from "../lib/hakone-leg-history";
import { RaceIcon } from "./race-icon";
import { CourseProfile } from "./hakone-course";

export function LegOverview({ history, race }: {history: LegHistoryData; race: GuideRace}) {
  const {sectionNumber:leg,distanceKm,records,latest}=history;
  return <div className="leg-overview" data-way={race==="hakone" && leg>5?"back":"out"}>
    <CourseProfile race={race} leg={leg} distance={distanceKm} />
    <section className="leg-record" aria-label="区间纪录" data-shared={records.length>1 || undefined}>
      <div className="leg-profile-line">
        <h2><RaceIcon name="medal" size={20}/>区间纪录</h2><small>{records.length>1 && "并列 · "}截至第 {latest.number} 回</small>
      </div>
      {records.length===0 && <p>暂无官方纪录</p>}
      {records.map(r=><div key={r.id} className="leg-holder">
        <strong>{formatTime(r.timeSeconds)}</strong>
        <h3 lang="ja">{r.athleteId?<Link href={"/athletes/"+r.athleteId}>{r.holderName} ↗</Link>:r.holderName}</h3>
        <p>{r.universityId?<Link href={"/universities/"+r.universityId}>{r.universityName}</Link>:r.universityName}
          {r.grade && " · "+r.grade+"年"}</p>
        <div className="leg-profile-line">
          {r.editionId?<Link href={"/editions/"+r.editionId+"?section="+leg}>第 {r.editionNumber} 回 · {r.year} ↗</Link>:<span>第 {r.editionNumber} 回 · {r.year}</span>}
          {r.source && <a href={r.source.url} title={r.locator} target="_blank" rel="noreferrer">纪录来源 ↗</a>}
        </div>
      </div>)}
    </section>
  </div>;
}

function Contender({row, schools}:{row:LegRunner;schools:Map<string,string>}) {
  const universityId=representedUniversityId(row);
  const team=(universityId && schools.get(universityId)) || row.team.name;
  return <div className="leg-contender">
    <span className="leg-position" data-place={row.rank}>{row.rank}</span>
    <div>
      <Link href={"/athletes/"+row.athleteId} prefetch={false} lang="ja">{row.athlete.name}</Link>
      <small>{universityId?<Link prefetch={false} href={"/universities/"+universityId}>{team}</Link>:team}
        {row.grade && " · "+row.grade+"年"}</small>
    </div>
    <div className="leg-time">
      <b>{formatTime(row.timeSeconds)}</b>
      {row.honors?.sectionRecord?<small>区间新</small>:row.honors?.sectionRecordTie?<small>区间平</small>:
        row.rank===1?(row.honors?.sectionAward && <small>区间赏</small>):
        row.gapSeconds!==null && <small>+{row.gapSeconds} 秒</small>}
    </div>
  </div>;
}

const groupSize=5;
export function LegHistory({ history, params, schools, path }:{
  path:string; history:LegHistoryData; params:QueryParams;schools:Map<string,string>;
}) {
  const {sectionNumber,years}=history;
  const groups=Array.from({length:Math.ceil(years.length/groupSize)},(_,i)=>years.slice(i*groupSize,(i+1)*groupSize));
  const index=typeof params.group==="string" && /^[0-9]+$/.test(params.group) && Number(params.group)<groups.length?Number(params.group):0;
  const school=typeof params.school==="string" && schools.has(params.school)?params.school:null;
  function href(i:number) {
    const query = new URLSearchParams();
    if(i) query.set("group",String(i));
    if(school) query.set("school",school);
    return path+(query.size?"?"+query:"")+"#history";
  }
  return <section className="race-panel leg-history" aria-label="历届竞争" id="history">
    <div className="race-heading">
      <h2><RaceIcon name="chart"/>历届竞争 <small>{years.length} 届</small></h2>
      <form key={index} action={path+"#history"} className="race-filter">
        {school && <input type="hidden" name="school" value={school}/>}
        <select name="group" defaultValue={index} aria-label="届次范围">
          {groups.map((list,i)=><option key={i} value={i}>{list.at(-1)!.edition.year}–{list[0].edition.year} 年</option>)}
        </select>
        <button className="race-btn">查看</button>
      </form>
    </div>
    <div className="leg-grid leg-labels"><span>届次</span><span>区间 1 位</span><span>区间 2 位</span><span>区间 3 位</span><span>前两名差距</span></div>
    {groups[index]?.map(({edition,section,comparable,runners,leadSeconds})=>
      <article key={edition.id} className="leg-grid">
        <div className="leg-edition">
          <Link href={"/editions/"+edition.id+"?section="+sectionNumber} prefetch={false}>{edition.year} ↗</Link>
          <small>第 {edition.number} 回</small>
          {!comparable && <small className="old-course">榜期外{section.distanceKm?" · "+section.distanceKm+" km":""}</small>}
        </div>
        {[1,2,3].map(place=>{
          const bucket=runners.filter(r=>r.rank===place);
          return <div key={place} className="leg-place">
            {bucket.map(row=><Contender key={row.id} row={row} schools={schools}/>)}
            {!bucket.length && <span className="leg-missing">{place} 位　—</span>}
          </div>;
        })}
        <div className="leg-lead">{leadSeconds===null?"—":leadSeconds===0?"同秒":leadSeconds+" 秒"}</div>
      </article>)}
    <nav className="leg-more" aria-label="翻阅历届成绩">
      {index>0?<Link href={href(index-1)} prefetch={false}>← 较新</Link>:<span/>}
      <small>区间前三 · 保留并列与空缺</small>
      {index+1<groups.length?<Link href={href(index+1)} prefetch={false}>更早 →</Link>:<span/>}
    </nav>
  </section>;
}
