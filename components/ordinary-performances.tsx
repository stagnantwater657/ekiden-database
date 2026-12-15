"use client";
import Link from "next/link";
import { useState } from "react";
import { finishDate, knownBests, ordinaryResults, specification, type Performance, type MeetSpecification } from "../lib/best-performances";
const labels: Record<string,string> = {outdoor:"室外",indoor:"室内",road:"公路",unknown:"室内外未确认"};
export function OrdinaryPerformances({ rows, meets }: { rows: Performance[]; meets: MeetSpecification[] }) {
 const [event,setEvent]=useState(""); const [order,setOrder]=useState("desc");
 const filtered=ordinaryResults(rows,event,order); const best=knownBests(rows,meets);
 return <>
 <section className="archive-section" aria-labelledby="known-best">
 <h2 id="known-best" className="section-heading">数据库已知最佳成绩</h2>
 <p className="mb-5 text-sm text-[var(--muted)]">按已收录有效成绩及相同项目规格计算，不代表已验证生涯 PB；室内、室外及规格未知的成绩分别统计。</p>
 {rows.some(r => r.dateEnd) && <p className="source-note mb-3">日期区间为大会赛期，具体比赛日待确认。</p>}
 {best.length ? <ul className="grid gap-4 sm:grid-cols-3">{best.map(b=><li key={b.key} className="border-y border-[var(--line)] py-4"><h3>{b.results[0].event} · {labels[b.specification]}</h3><p className="font-mono text-2xl">{b.results[0].timeOriginal}</p><p className="text-xs text-[var(--muted)]">{finishDate(b.results[0])} · 已收录样本最佳</p><a className="archive-link text-sm" href={b.results[0].source.url}>官方成绩来源 ↗</a></li>)}</ul> : <p className="source-note">尚未收录可计算的普通比赛有效成绩。</p>}
 </section>
 <section className="archive-section" aria-labelledby="ordinary-results">
 <h2 id="ordinary-results" className="section-heading">场地赛及公路赛成绩</h2>
 {!rows.length ? <p className="source-note">尚未收录普通比赛成绩。</p> : <>
 <div className="mb-4 flex flex-wrap gap-5"><label>比赛项目 <select className="border border-[var(--line)] p-2" value={event} onChange={e=>setEvent(e.target.value)}><option value="">全部项目</option>{[...new Set(rows.map(r=>r.event))].sort().map(e=><option key={e}>{e}</option>)}</select></label><label>日期排序 <select className="border border-[var(--line)] p-2" value={order} onChange={e=>setOrder(e.target.value)}><option value="desc">最新在前</option><option value="asc">最早在前</option></select></label></div>
 <div className="table-scroll"><table className="archive-table w-full min-w-[1100px]" aria-label="普通比赛成绩"><thead><tr>{["日期","比赛","项目 / 规格","组别","名次","成绩","状态","来源"].map(h=><th key={h}>{h}</th>)}</tr></thead><tbody>{filtered.map(r=><tr key={r.id} data-performance-id={r.id}><td className="whitespace-nowrap">{finishDate(r)}</td><td className="min-w-64 max-w-96 whitespace-normal">{r.meetName}
   {r.universityId && r.observedAffiliation && (
     <div className="mt-1 text-xs">
       比赛当日所属　<Link className="archive-link" href={`/universities/${r.universityId}`} prefetch={false} lang="ja">{r.observedAffiliation}</Link>
     </div>
   )}
  </td><td>{r.event} · {labels[specification(r,meets)]}</td><td>{r.heat ?? "未提供"}</td><td>{r.rank ?? "未提供"}{r.rank !== null && r.rankScope === "group" ? "（组内）" : ""}</td><td className="font-mono whitespace-nowrap">{r.timeOriginal || "—"}</td><td>{r.status === "finished" ? "有效完赛" : r.status}</td><td className="min-w-64 max-w-80 whitespace-normal"><details><summary className="cursor-pointer">来源详情</summary><a className="archive-link" href={r.source.url}>官方原始成绩 ↗</a><p className="text-xs break-all">{r.source.pointer.startsWith("/pdf/") ? "PDF 定位" : r.source.pointer.startsWith("/html/") ? "网页定位" : "JSON定位"}　{r.source.pointer}</p><p className="text-xs break-all">SHA256：{r.source.sha256}</p></details></td></tr>)}</tbody></table></div>
 </>}
 </section></>;
}
