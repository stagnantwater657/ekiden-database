import Link from "next/link";
import { getRepository } from "../../../../lib/repository";
import { sectionLeaders } from "../../../../lib/section-leaders";
import { representedUniversityId } from "../../../../lib/athlete-search";
import { formatTime, type QueryParams } from "../../../../lib/query";
import { RaceIcon } from "../../../../components/race-icon";

import { stations } from "../../../../lib/compare-schools";
export const metadata={title:"箱根区间百杰 · EKIDEN DATABASE"};
export default async function Sections({searchParams}:{searchParams:Promise<QueryParams>}) {
  const params=await searchParams;
  const section=typeof params.section==="string" && /^([1-9]|10)$/.test(params.section)?Number(params.section):5;
  const db=await getRepository().catalog();
  const latest=db.editions.filter(t=>t.raceId==="hakone").sort((a,b)=>b.number-a.number)[0];
  const legs=db.sections.filter(s=>s.editionId===latest.id).sort((a,b)=>a.number-b.number);
  const board=sectionLeaders(db,"hakone",section,"athletes");
  if (!board?.rows.length) return <h1>该区间暂未收录正式成绩</h1>;
  const ids=new Set(board.rows.map(r=>representedUniversityId(r)));
  const schools=db.universities.filter(s=>ids.has(s.id)).sort((a,b)=>a.name.localeCompare(b.name,"ja"));
  const school=schools.find(s=>s.id===params.school);
  const rows=school?board.rows.filter(r=>representedUniversityId(r)===school.id):board.rows;
  const stats=[["收录届次",board.years.length+" 届"],["参赛人数",board.athleteCount],["区间成绩",board.resultCount],["榜首用时",formatTime(board.rows[0].timeSeconds)]];
  return <>
    <div className="race-title"><div><h1>区间百杰</h1><small>箱根驿传 · 每人最快一次</small></div>
      <Link className="race-btn" href={"/results?race=hakone&section="+section+"#leaders"}>高级检索 ↗</Link></div>
    <nav aria-label="箱根区间选择" className="section-tabs">{legs.map(l=>
      <Link key={l.number} aria-current={l.number===section?"page":undefined} prefetch={false} href={"?section="+l.number}>
        <b>{l.number}区</b><small>{l.distanceKm} km</small></Link>)}</nav>
    <section className="summary-card"><div><small>{section<=5?"往路":"复路"} · {section}区　{board.distanceKm} km</small>
      <h2>{stations[section-1]} → {stations[section]}</h2></div>
      {stats.map(([label,count])=><div key={label}><small>{label}</small><b>{count}</b></div>)}
    </section>
    <section className="race-panel">
      <div className="race-heading"><h2><RaceIcon name="medal"/>历代 100 杰</h2>
        <form key={section+"-"+school?.id} className="race-filter">
          <input type="hidden" name="section" value={section}/>
          <select aria-label="大学筛选" name="school" defaultValue={school?.id??""}>
            <option value="">全部大学</option>{schools.map(s=><option key={s.id} value={s.id}>{s.name}</option>)}
          </select><button className="race-btn">筛选</button>
        </form>
      </div>
      <p className="race-note">{board.years[0]}–{board.years.at(-1)} 年 · {school?.name??"含并列"} {rows.length} 人　<a href="https://www.hakone-ekiden.jp/record/section-ranking.php" target="_blank" rel="noreferrer">官方统计范围 ↗</a></p>
      <div className="record-columns">{(school?[rows]:[rows.slice(0,Math.ceil(rows.length/2)),rows.slice(Math.ceil(rows.length/2))]).map((part,i)=>
        <table key={i}><thead><tr>{["位","选手","年级","大学","届次","用时","区间"].map(s=><th key={s}>{s}</th>)}</tr></thead>
          <tbody>{part.map(r=>{
            const uid=representedUniversityId(r);
            return <tr key={r.id}><td>{r.place}</td>
              <th><Link href={"/athletes/"+r.athleteId} prefetch={false}>{r.athlete.name}</Link></th>
              <td>{r.grade?r.grade+"年":"—"}</td>
              <td>{uid?<Link href={"/universities/"+uid} prefetch={false}>{schools.find(s=>s.id===uid)?.name}</Link>:r.team.name}</td>
              <td><Link href={"/editions/"+r.edition.id+"?section="+section} prefetch={false}>{r.edition.number}回</Link></td>
              <td>{formatTime(r.timeSeconds)}</td><td>{r.rank}位</td></tr>;
          })}</tbody>
        </table>)}</div>
    </section>
  </>;
}
