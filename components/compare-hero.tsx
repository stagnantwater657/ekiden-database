"use client";

import { useRef, type CSSProperties } from "react";
import { kitColor, kitSource } from "../lib/team-kits";
import { TeamKit } from "./team-kit";
import { FavoriteButton } from "./race-favorites";
import { RaceIcon } from "./race-icon";

export type HeroSide = {
  school: string;
  name: string;
  caption: string;
  value: string;
  sub?: string;
  favoriteId?: string;
  onPick: () => void;
  rank?: number | null;
};

export function rivalColor(left:string, right:string) {
  const rgb = (name:string) => [1,3,5].map(i=>parseInt(kitColor(name).slice(i,i+2),16));
  const a = rgb(left), b = rgb(right);
  const similar = a.reduce((sum,v,i)=>sum+(v-b[i])**2,0)<95**2;
  return similar ? (a[2] < 150 ? "#83ceff" : "#ffcb70") : kitColor(right);
}

export function pairColors(left:string, right:string) {
  return { "--first": kitColor(left), "--second":rivalColor(left,right) } as CSSProperties;
}

function Uniform({ school, side }: { school:string;side:"left"|"right" }) {
  const ref = useRef<HTMLDialogElement>(null);
  const source = kitSource(school);
  const art = <TeamKit school={school} side={side} className="duel-kit" />;
  if (!source) return <div className="duel-art">{art}</div>;
  return <>
    <button type="button" className="duel-art" title="查看队服" aria-label={school+"队服参考"}
      onClick={()=>ref.current?.showModal()}>{art}</button>
    <dialog className="race-modal uniform-modal" ref={ref}>
      <div className="race-heading"><h2>{school}</h2>
        <button aria-label="关闭" onClick={()=>ref.current?.close()}><RaceIcon name="close"/></button>
      </div>
      <TeamKit school={school} side={side} className="uniform-detail"/>
      <p>按第 103 回箱根驿传官网图示绘制，号码布标注届次。</p>
      <a target="_blank" rel="noreferrer" href={source.url}>{source.label} ↗</a>
    </dialog>
  </>;
}

function Side({data,right,schoolMode}:{data:HeroSide;right:boolean;schoolMode:boolean}) {
  const [base,fraction]=data.value.split(".");
  const side=right?"right":"left";
  return <div className={"duel-side "+side}>
    <Uniform school={data.school} side={side}/>
    <div className="duel-body">
      {data.sub && <div className="duel-sub">{data.sub}</div>}
      <div className="duel-name">
        <button type="button" onClick={data.onPick} aria-label={"更换"+(right?"右":"左")+"侧"+(schoolMode?"大学":"选手")+" · "+data.name}>
          <span lang="ja">{data.name}</span><RaceIcon name="down" size={16}/>
        </button>
        {data.favoriteId && <FavoriteButton kind={schoolMode?"school":"athlete"} id={data.favoriteId} name={data.name}/>}
      </div>
      <div className="duel-caption">{data.rank && <b>第 {data.rank} 位</b>}{data.caption}</div>
      <div className="duel-value">{base}{fraction && <span>.{fraction}</span>}</div>
    </div>
  </div>;
}

export function CompareHero({left,right,delta,schoolMode=false}:{
  left:HeroSide;right:HeroSide;delta:string;schoolMode?:boolean;
}) {
  return <div className={"duel "+(schoolMode?"duel-schools":"duel-athletes")} style={pairColors(left.school,right.school)}>
    <Side data={left} right={false} schoolMode={schoolMode}/>
    <div className="duel-delta">
      <span>VS</span>
      {/[0-9]/.test(delta) && !delta.includes("相差") && <small>相差</small>}
      <strong>{delta}</strong>
    </div>
    <Side data={right} right schoolMode={schoolMode}/>
  </div>;
}
