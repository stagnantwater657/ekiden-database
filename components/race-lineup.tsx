"use client";

import {useRef,useState} from "react";
import {distances,entryTime} from "../lib/hakone-board";
import {stations,squads,ranked,readLineup,assign,fillBlanks,lineupMean,entryUrl} from "../lib/compare-schools";
import {RunnerRow,RowHead} from "./team-comparison";
import {useBrowserList} from "./browser-list";
import {RaceIcon} from "./race-icon";

export function Lineup({initial,km}:{initial?:string;km:number[]}) {
  const [name,set]=useState(initial);
  const team=squads.find(t=>t.name===name)??squads[0];
  const [index,choose]=useState(0);
  const ref=useRef<HTMLDialogElement>(null);
  // A slot refers to the original row, never to a sorted position or a guessed athlete.
  const {items,save,temporary}=useBrowserList("ekiden:lineup:103:1217:"+team.name);
  const line=readLineup(items,team.runners.length);
  const reserve=team.runners.filter(p=>!line.includes(p.slot));
  const open=line.indexOf(null);
  return <>
    <div className="race-title">
      <div><h1>模拟布阵</h1><a href={entryUrl} target="_blank" rel="noreferrer">第 103 回箱根驿传 ↗</a></div>
      <select aria-label="选择大学" value={team.name} onChange={e=>set(e.target.value)}>
        {squads.map(t=><option key={t.name}>{t.name}</option>)}
      </select>
    </div>
    <section className="summary-card"><div><small>我的阵容 · 已选 {line.filter(v=>v!==null).length} / 10 人</small><h2>{team.name}</h2></div>
      {distances.map((d,i)=>{
        const {count,mean}=lineupMean(line,team,i);
        return <div key={d}><small>{d}均值 · {count} 人</small><b>{entryTime(mean,i,i===2?1:2)}</b></div>;
      })}
    </section>
    <div className="race-pair">
      <section className="race-panel">
        <div className="race-heading"><h2><RaceIcon name="jersey"/>区间安排</h2>
          <div className="race-filter"><button className="race-btn" disabled={open<0} onClick={()=>save(fillBlanks(line,team))}>按万米补空位</button>
          <button className="race-btn" disabled={line.every(v=>v===null)} onClick={()=>save([])}>清空</button></div>
        </div>
        <p className="race-note">点击区间换人或对调。{temporary?"当前仅在本页面保存。":"模拟阵容保存在此浏览器。"}</p>
        {line.map((slot,i)=>{
          const p=slot==null?null:team.runners[slot];
          return <div className="lineup-slot" key={i}>
            <button type="button" aria-label={(i+1)+"区 "+(p?.name??"选择选手")} onClick={()=>{choose(i);ref.current?.showModal()}}>
              <span>{i+1}区</span>{p?<b>{p.name} <small>{p.grade}年</small></b>:<small>＋ 选择选手</small>}
              <small>{km[i]} km</small>
            </button>
            {p&&<button className="race-star" aria-label={"移出"+(i+1)+"区"} onClick={()=>save(assign(line,i,null))}><RaceIcon name="close" size={15}/></button>}
          </div>;
        })}
      </section>
      <section className="race-panel bench">
        <div className="race-heading"><h2><RaceIcon name="chart"/>候选选手</h2><small>{reserve.length} 人</small></div>
        <RowHead/>
        {reserve.map(p=><RunnerRow key={p.slot} p={p} add={()=>{
          if (open>=0) save(assign(line,open,p.slot));
          else {choose(-p.slot-1);ref.current?.showModal()}
        }}/>)}
      </section>
    </div>
    <dialog ref={ref} className="race-modal">
      <div className="race-heading"><h2>{index<0?"替换哪个区间？":(index+1)+"区 · "+stations[index]+" → "+stations[index+1]}</h2>
        <button aria-label="关闭" onClick={()=>ref.current?.close()}><RaceIcon name="close"/></button></div>
      <div className="choice-list">
        {index<0?line.map((slot,i)=><button key={i} onClick={()=>{save(assign(line,i,-index-1));ref.current?.close()}}>
          {i+1}区　{slot!=null&&team.runners[slot].name}</button>):
        ranked(team,1).map(p=>{
          const prev=line.indexOf(p.slot);
          return <button key={p.slot} onClick={()=>{save(assign(line,index,p.slot));ref.current?.close()}}>
            {p.name} · {p.grade}年
            <small>{prev===index?"已选":prev>=0?"调自 "+(prev+1)+"区":"万米 "+entryTime(p.times[1],1)}</small>
          </button>;
        })}
      </div>
    </dialog>
  </>
}
