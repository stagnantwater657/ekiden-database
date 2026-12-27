"use client";

import Link from "next/link";
import { useState, useRef, type CSSProperties } from "react";
import { distances, entryTime } from "../lib/hakone-board";
import { pairFor, ranked, schoolTable, squads, entryUrl, type Runner, type Squad } from "../lib/compare-schools";
import { kitColor } from "../lib/team-kits";
import { CompareHero, pairColors } from "./compare-hero";
import { TeamDepth } from "./team-depth";
import { FavoriteButton } from "./race-favorites";
import { RaceIcon } from "./race-icon";

const avgTime=(v:number|null,event:number)=>entryTime(v,event,event===2?1:2);
export function RunnerRow({p,position,active,add}:{p:Runner;position?:number;active?:number;add?:()=>void}) {
  const name=<><span lang="ja">{p.name}</span><small>{p.grade}年</small></>;
  return <div className="squad-row">
    {position!=null && <span>{String(position).padStart(2,"0")}</span>}
    {p.athleteId?<Link href={"/athletes/"+p.athleteId} prefetch={false}>{name}</Link>:<div>{name}</div>}
    {p.times.map((time,i)=><span className={active===i?"highlight":""} key={i}>{entryTime(time,i)}</span>)}
    {add?<button aria-label={"加入 "+p.name} onClick={add}><RaceIcon name="plus" size={16}/></button>:
      p.athleteId && <FavoriteButton kind="athlete" id={p.athleteId} name={p.name}/>}
  </div>
}
export function RowHead({positions=false}:{positions?:boolean}) {
  return <div className="squad-row squad-head">{positions&&<span>位</span>}<div>选手</div>
    {distances.map(d=><span key={d}>{d}</span>)}
  </div>
}

function Roster({team,schoolId,people,grades,event,setGrades}:{
  team: Squad;schoolId:string;people:Runner[];grades:string;event:number;setGrades:(v:string)=>void;
}) {
  const counts=[1,2,3,4].map(g=>team.runners.filter(p=>p.grade===g).length);
  return <section className="race-panel roster-panel">
    <div className="race-heading">
      <h2><Link href={"/universities/"+schoolId}>{team.name} ↗</Link><small>{people.length} 人</small></h2>
      <Link href={"/compare/lineup?school="+encodeURIComponent(team.name)} className="race-btn">模拟布阵 <RaceIcon name="arrow" size={15}/></Link>
    </div>
    <div className="grade-strip">{counts.map((count,i)=><i key={i} style={{flex:count,opacity:1-i*.17}}/>)}</div>
    <div className="grade-list">{counts.map((count,i)=>{
      const selected=grades===String(i+1);
      return <button key={i} aria-pressed={selected} onClick={()=>setGrades(selected?"all":String(i+1))}>
        {i+1}年 <b>{count} 人</b>
      </button>;
    })}</div>
    <RowHead positions/>
    {people.map((p,i)=><RunnerRow p={p} key={p.slot} active={event} position={i+1}/>)}
    {!people.length&&<p className="race-empty">本年级暂无报名选手</p>}
  </section>;
}
export function TeamComparison({first,second,schoolIds,initialEvent}:{
  first?:string;second?:string;schoolIds:Record<string,string>;initialEvent:number;
}) {
  const [[a,b],setPair]=useState(()=>pairFor(first,second));
  const [event,setEvent]=useState(initialEvent);
  const [grades,setGrades]=useState("all");
  const [byCount,setCount]=useState(false);
  const [expanded,setExpanded]=useState(false);
  const [choice,setChoice]=useState<Squad|"left"|"right">("left");
  const dialog=useRef<HTMLDialogElement>(null);
  const people=[ranked(a,event,grades),ranked(b,event,grades)];
  const table=schoolTable(event,byCount);
  const byTime=byCount?schoolTable(event,false):table;
  function choose(pick:typeof choice) {
    setChoice(pick);
    dialog.current?.showModal();
  }
  function replace(l:Squad,r:Squad){
    setPair([l,r]);
    dialog.current?.close();
    setExpanded(false);
    window.scrollTo(0,0);
  }
  function side(team:Squad){
    return {school:team.name,name:team.name,caption:event===1?"万米官方平均":"前 10 人平均",
      favoriteId:schoolIds[team.name],rank:byTime.find(r=>r.team===team)?.rank,
      value:avgTime(team.means[event],event)};
  }
  const m=a.means[event],n=b.means[event];
  return <div style={pairColors(a.name,b.name)}>
    <div className="race-title">
      <div><h1>大学实力对比</h1><a href={entryUrl} target="_blank" rel="noreferrer">第 103 回箱根驿传 · 报名阵容 ↗</a></div>
      <div className="race-options">{distances.map((d,k)=><button aria-pressed={k===event} key={d} onClick={()=>setEvent(k)}>{d}</button>)}</div>
    </div>
    <CompareHero schoolMode left={{...side(a),onPick:()=>choose("left")}} right={{...side(b),onPick:()=>choose("right")}}
      delta={m==null||n==null?"—":m===n?"同秒":(Math.abs(m-n)/100).toFixed(event===2?1:2)+" 秒"}/>
    <div className="comparison-grid">
      <TeamDepth key={a.name+"|"+b.name} left={people[0]} right={people[1]} event={event} grades={grades} setGrades={setGrades}/>
      <section className="race-panel">
        <div className="race-heading"><h2><RaceIcon name="medal"/>20 校排名</h2>
          <select aria-label="排名依据" value={byCount?"count":"time"} onChange={e=>setCount(e.target.value==="count")}>
            <option value="time">按平均成绩</option><option value="count">按达标人数</option>
          </select>
        </div>
        <div className="school-standing standing-head"><span>位</span><span>大学</span><span>平均成绩</span><span>{["≤13:45","破29分","破62分"][event]}</span></div>
        <div className={"standing-list"+(expanded?" full":"")}>
          {table.map(({team,rank,mean,count})=><button key={team.name} type="button"
            className={"school-standing"+(team===a?" top-left":team===b?" top-right":"")}
            style={{"--kit":kitColor(team.name)} as CSSProperties}
            onClick={()=>team===a||team===b?document.getElementById("rosters")?.scrollIntoView():choose(team)}>
            <span>{rank==null?"—":String(rank).padStart(2,"0")}</span><b>{team.name}</b>
            <span>{avgTime(mean,event)}</span><span><i style={{width:count*2}}/>{count}</span>
          </button>)}
        </div>
        <button className="expand-schools" aria-expanded={expanded} onClick={e=>{
          if(expanded)e.currentTarget.closest("section")?.scrollIntoView();
          setExpanded(!expanded);
        }}>{expanded?"收起排名 ↑":"展开全部 20 校 ↓"}</button>
      </section>
    </div>
    <div id="rosters" className="race-pair">
      {[a,b].map((team,i)=><Roster key={team.name} event={event} team={team} schoolId={schoolIds[team.name]} people={people[i]} grades={grades} setGrades={setGrades}/>)}
    </div>
    <dialog className="race-modal" ref={dialog}>
      <div className="race-heading"><h2>{typeof choice==="string"?"选择大学":"对比 "+choice.name}</h2>
        <button onClick={()=>dialog.current?.close()} aria-label="关闭"><RaceIcon name="close"/></button></div>
      <div className="choice-list">
        {typeof choice!=="string" ? <>
          <button onClick={()=>replace(choice,b)}>替换左侧 · {a.name}</button>
          <button onClick={()=>replace(a,choice)}>替换右侧 · {b.name}</button></>:
          squads.filter(t=>t!==(choice==="left"?b:a)).map(t=>
          <button key={t.name} onClick={()=>choice==="left"?replace(t,b):replace(a,t)}>
            {t.name}<span>{avgTime(t.means[event],event)}</span>
          </button>)}
      </div>
    </dialog>
  </div>
}
