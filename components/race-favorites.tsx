"use client";

import Link from "next/link";
import { useBrowserList } from "./browser-list";
import { RaceIcon } from "./race-icon";

type Item = { kind: "athlete" | "school"; id: string; name: string };
function valid(obj: unknown): obj is Item {
  if (!obj || typeof obj !== "object") return false;
  const {kind,id,name}=obj as Partial<Item>;
  return (kind==="athlete" || kind==="school") && typeof id==="string" &&
    /^[a-zA-Z0-9_-]+$/.test(id) && typeof name==="string" && name.length<200;
}
function useFavorites() {
  const {items,save,temporary}=useBrowserList("ekiden:following:v1");
  const list=items.filter(valid);
  function includes(item:Item) { return list.some(r=>r.kind===item.kind && r.id===item.id); }
  function toggle(item: Item) {
    if (!valid(item)) return;
    save(includes(item)?list.filter(r=>r.kind!==item.kind || r.id!==item.id):[item,...list]);
  }
  return {list,includes,toggle,temporary};
}
export function FavoriteButton(item:Item) {
  const {includes,toggle,temporary}=useFavorites();
  const on=includes(item);
  const label=(on?"取消关注":"关注")+item.name;
  return <button type="button" className="race-star" title={label+(temporary?" · 仅当前会话":"")}
    aria-label={label} aria-pressed={on} onClick={()=>toggle(item)}><RaceIcon name="star" /></button>;
}
export function Following() {
  const {list,temporary}=useFavorites();
  return <>
    <div className="race-title"><h1>我的关注</h1><small>{temporary?"仅当前会话有效":"保存在此浏览器"}</small></div>
    <div className="race-pair">
      {(["school","athlete"] as const).map(kind=>{
        const rows=list.filter(r=>r.kind===kind);
        const school=kind==="school";
        const label=school?"大学":"选手";
        const compare=school?"/compare":"/compare/athletes";
        return <section key={kind} className="race-panel">
          <div className="race-heading"><h2><RaceIcon name={school?"jersey":"runners"}/>{label}</h2><small>{rows.length} {school?"所":"人"}</small></div>
          {!rows.length && <div className="race-empty">在{label}名称旁点星标即可关注。<Link className="race-btn" href={compare}>浏览{label}</Link></div>}
          {rows.map(item=><div key={item.id} className="follow-row">
            <Link className="follow-name" href={school?"/universities/"+item.id:"/athletes/"+item.id}>{item.name}</Link>
            <Link href={compare+"?left="+encodeURIComponent(school?item.name:item.id)}>对比</Link>
            <FavoriteButton {...item}/>
          </div>)}
        </section>
      })}
    </div>
  </>
}
