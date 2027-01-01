import Link from "next/link";
import { getRepository } from "../lib/repository";
import { sectionLeaders } from "../lib/section-leaders";
import { representedUniversityId } from "../lib/athlete-search";
import { formatTime, type QueryParams } from "../lib/query";
import { RaceIcon } from "./race-icon";
import { ResultBadges } from "./result-badges";

import { guidePath, guideRaces, guides, yearRanges, type GuideRace } from "../lib/section-guide";
import { raceLegHistory } from "../lib/hakone-leg-history";
import { LegOverview, LegHistory } from "./hakone-history";
import "./hakone-guide.css";

export async function RaceSection({race, section, params, legacy=false}:{
  race:GuideRace; section:number; params:QueryParams; legacy?:boolean;
}) {
  const db=await getRepository().catalog();
  const history=raceLegHistory(db,race,section);
  if (!history) return <h1>该区间暂未收录</h1>;
  const latest=history.latest;
  const allSchools=new Map(db.universities.map(u=>[u.id,u.name]));
  const legs=db.sections.filter(s=>s.editionId===latest.id).sort((a,b)=>a.number-b.number);
  const board=sectionLeaders(db,race,section,"athletes");
  if (!board) return <h1>该区间暂未收录</h1>;
  const ids=new Set(board.rows.map(r=>representedUniversityId(r)));
  const schools=db.universities.filter(s=>ids.has(s.id)).sort((a,b)=>a.name.localeCompare(b.name,"ja"));
  const school=schools.find(s=>s.id===params.school);
  const rows=school?board.rows.filter(r=>representedUniversityId(r)===school.id):board.rows;
  const path=guidePath(race,section);
  const config=guides[race];
  return <div className="section-guide" data-race={race}>
    <div className="race-title guide-bar">
      <h1>区间图鉴<span className="sr-only"> · {config.title} {section}区</span></h1>
      <nav aria-label="切换驿传赛事" className="guide-events">
        {guideRaces.map(id=>
          <Link key={id} data-event={id} aria-current={id===race?"page":undefined} prefetch={false}
            href={id===race?path:guidePath(id,guides[id].defaultLeg)}>{guides[id].title}</Link>)}
      </nav>
      <nav className="leg-jumps"><a href="#history">历届竞争</a><a href="#hundred">区间百杰 ↓</a></nav>
    </div>
    <nav aria-label={config.short+"区间选择"} className="section-tabs">{legs.map(l=>
      <Link key={l.number} aria-current={l.number===section?"page":undefined} prefetch={false} href={legacy?"?section="+l.number:guidePath(race,l.number)}>
        <b>{l.number}区</b><small>{l.distanceKm} km</small></Link>)}</nav>
    <LegOverview history={history} race={race}/>
    <LegHistory history={history} schools={allSchools} params={params} path={path}/>
    <section className="race-panel" id="hundred">
      <div className="race-heading"><h2><RaceIcon name="medal"/>历代 100 杰</h2>
        <form key={path+"-"+school?.id} action={path+"#hundred"} className="race-filter">
          {typeof params.group==="string" && <input type="hidden" name="group" value={params.group}/>}
          <select aria-label="大学筛选" name="school" defaultValue={school?.id??""}>
            <option value="">全部大学</option>{schools.map(s=><option key={s.id} value={s.id}>{s.name}</option>)}
          </select><button className="race-btn">筛选</button>
        </form>
      </div>
      <div className="race-note leg-board-note">
        <span>{board.years.length>0 && yearRanges(board.years)+" 年 · "}{board.resultCount} 条区间成绩 · {board.athleteCount} 人</span>
        <span>{race!=="hakone" && "同区同里程 · "}仅计个人正式区间名次，队伍中退不影响 · 每人最快一次 · {school?.name??"含并列"} {rows.length} 人</span>
        {race==="hakone" && <a href="https://www.hakone-ekiden.jp/record/section-ranking.php" target="_blank" rel="noreferrer">官方统计范围 ↗</a>}
        <Link href={"/results?race="+race+"&section="+section+"#leaders"}>高级检索 ↗</Link>
      </div>
      {!rows.length && <p className="race-note">暂无符合条件的成绩</p>}
      <div className="record-columns">{(school || rows.length<2?[rows]:[rows.slice(0,Math.ceil(rows.length/2)),rows.slice(Math.ceil(rows.length/2))]).filter(part=>part.length).map((part,i)=>
        <table key={i}><thead><tr>{["位","选手","年级","大学","届次","用时","区间"].map(s=><th key={s}>{s}</th>)}</tr></thead>
          <tbody>{part.map(r=>{
            const uid=representedUniversityId(r);
            return <tr key={r.id} data-result-id={r.id}><td>{r.place}</td>
              <th><Link href={"/athletes/"+r.athleteId} prefetch={false}>{r.athlete.name}</Link>
                <ResultBadges resultId={r.id}/></th>
              <td>{r.grade?r.grade+"年":"—"}</td>
              <td>{uid?<Link href={"/universities/"+uid} prefetch={false}>{schools.find(s=>s.id===uid)?.name}</Link>:r.team.name}</td>
              <td><Link href={"/editions/"+r.edition.id+"?section="+section} prefetch={false}>{r.edition.number}回</Link></td>
              <td>{formatTime(r.timeSeconds)}</td><td>{r.rank}位</td></tr>;
          })}</tbody>
        </table>)}</div>
    </section>
  </div>;
}
