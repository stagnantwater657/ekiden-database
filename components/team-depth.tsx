"use client";

import Link from "next/link";
import {useId,useState} from "react";
import {distances,entryTime} from "../lib/hakone-board";
import {events,goals,passing,type Runner} from "../lib/compare-schools";
import {RaceIcon} from "./race-icon";

type Props={left:Runner[];right:Runner[];event:number;grades:string;setGrades:(v:string)=>void};

function Name({person,event,other}:{person?:Runner;other?:Runner;event:number}){
  if (!person) return <span>—</span>;
  const text=<><span lang="ja">{person.name}</span><b>{entryTime(person.times[event],event)}</b></>;
  if (!person.athleteId) return <span>{text}</span>;
  const params=new URLSearchParams({left:person.athleteId,event:events[event]});
  if (other?.athleteId) params.set("right",other.athleteId);
  return <Link prefetch={false} href={"/compare/athletes?"+params} title={"查看选手对比 · "+person.name}>{text}</Link>;
}

function Slope({left,right,event}:Pick<Props,"left"|"right"|"event">){
  const shade=useId();
  const [i,select]=useState(0);
  const values=[...left,...right].flatMap(p=>p.times[event]??[]);
  if (!values.length) return <p className="race-empty">这组暂无报名成绩</p>;
  const max=Math.max(...values),min=Math.min(...values);
  const tick=[200,500,1000,1500,2000,3000,4500,6000,9000,12000,18000].find(t=>t*4>=max-min)??30000;
  const low=Math.floor(min/tick)*tick,high=Math.max(low+tick,Math.ceil(max/tick)*tick);
  const n=Math.max(left.length,right.length),dx=100/n;
  const X=(index:number)=>dx*(index+.5);
  const Y=(v:number)=>100*(v-low)/(high-low);
  const ticks=Array.from({length:1+(high-low)/tick},(_,k)=>low+k*tick);
  return <>
    <div className="depth" aria-label={distances[event]+"报名成绩，横轴为各校队内名次"}>
      {ticks.map(t=><div key={t} className="depth-grid" style={{top:Y(t)+"%"}}><span>{entryTime(t,event,0)}</span></div>)}
      <div className="depth-guide" style={{left:X(i)+"%"}}/>
      {[right,left].map((team,which)=>{
        const points=team.flatMap((p,j)=>p.times[event]===null?[]:[{x:X(j),y:Y(p.times[event]!),j}]);
        return <div key={which} className={which?"depth-first":"depth-second"}>
          <svg aria-hidden="true" viewBox="0 0 100 100" preserveAspectRatio="none">
            <defs><linearGradient id={shade+which} x1="0" y1="0" x2="0" y2="1">
            <stop stopColor="currentColor" stopOpacity=".13"/>
            <stop offset="1" stopColor="currentColor" stopOpacity="0"/>
          </linearGradient></defs>
          {points.length>1 && <polygon fill={"url(#"+shade+which+")"}
            points={[...points,{x:points.at(-1)!.x,y:100},{x:points[0].x,y:100}].map(p=>p.x+","+p.y).join(" ")}/>}
          <polyline vectorEffect="non-scaling-stroke" strokeWidth="2.5" strokeLinejoin="round" stroke="currentColor" fill="none" points={points.map(p=>p.x+","+p.y).join(" ")}/>
          </svg>
          {points.map(p=><i key={p.j} className={i===p.j?"active":""} style={{left:p.x+"%",top:p.y+"%"}}/>)}
        </div>;
      })}
      {Array.from({length:n},(_,k)=><button type="button" key={k} aria-pressed={i===k}
        aria-label={"队内第 "+(k+1)+" 位 · "+[left[k],right[k]].map(p=>p?p.name+" "+entryTime(p.times[event],event):"—").join(" / ")}
        style={{left:dx*k+"%",width:dx+"%"}} onPointerEnter={()=>select(k)} onClick={()=>select(k)} onFocus={()=>select(k)}><span>{k+1}</span></button>)}
    </div>
    <div className="depth-tip">
      <Name person={left[i]} other={right[i]} event={event}/>
      <small>队内第 {i+1} 位</small>
      <Name person={right[i]} other={left[i]} event={event}/>
    </div>
  </>;
}

export function TeamDepth({left,right,event,grades,setGrades}:Props){
  return <section className="race-panel race-depth">
    <div className="race-heading">
      <h2><RaceIcon name="chart"/>阵容深度</h2>
      {/^[1-4]$/.test(grades)?<button className="race-btn" onClick={()=>setGrades("all")}>仅看 {grades} 年 ×</button>:
      <div className="race-options">
        {[["all","全队"],["junior","1–2 年"],["senior","3–4 年"]].map(([key,label])=>
          <button key={key} aria-pressed={grades===key} onClick={()=>setGrades(key)}>{label}</button>)}
      </div>}
    </div>
    <div className="depth-stats">{goals[event].map((s,k)=><div key={s}>
      <small>{s}</small><p><b>{passing(left,event,k)} 人</b> / <b>{passing(right,event,k)} 人</b></p>
    </div>)}</div>
    <Slope key={grades+event} left={left} right={right} event={event}/>
  </section>;
}
