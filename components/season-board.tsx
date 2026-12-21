"use client";

import Link from "next/link";
import { useState } from "react";
import { distances, rankAt } from "../lib/hakone-board";
import type { SeasonSchool } from "../lib/season-schools";

const meetNames = ["出云驿传", "全日本大学驿传"];
const thresholds = ["14 分以内", "28 分台", "64 分以内"];

export function SeasonBoard({schools}: {schools: SeasonSchool[]}) {
  const [event, select] = useState(1);
  const [expanded, expand] = useState(false);
  const teams = schools.filter(s => s.races.some(Boolean));
  const [id, change] = useState(() => (teams.find(s => s.name === "早稲田大") ?? teams[0])?.id);
  const team = teams.find(t => t.id === id);
  const sorted = schools.filter(s => s.counts[event]).sort((a,b) => b.counts[event] - a.counts[event]);
  const visible = expanded ? sorted : sorted.filter(s => s.counts[event] >= (sorted[7]?.counts[event] ?? 1));
  const [izumo, japan] = team?.races ?? [];
  const diff = izumo && japan ? izumo.place - japan.place : null;
  return <section id="season" aria-labelledby="season-title">
    <div className="hk-heading">
      <h2 id="season-title">赛季数据</h2><span>2026 / 27</span>
    </div>
    <div className="season-grid">
      <div className="hk-box">
        <div className="hk-flex">
          <h3>各校人数</h3>
          <div className="hk-tabs" role="group" aria-label="赛季项目">
            {distances.map((label,k) => <button key={label} aria-pressed={event === k}
              onClick={() => {select(k); expand(false);}}>{label}</button>)}
          </div>
        </div>
        <p className="season-target">{thresholds[event]}</p>
        <ol aria-live="polite">
          {visible.map((s,i) => <li key={s.id}>
            <Link prefetch={false} href={"/universities/" + s.id} className="school-row">
              <span>{rankAt(sorted,i,t => t.counts[event])}</span><b>{s.name}</b>
              <span className="hk-bars"><i style={{width: s.counts[event] / sorted[0].counts[event] * 100 + "%"}} /></span>
              <strong>{s.counts[event]} 人</strong>
            </Link>
          </li>)}
        </ol>
        {sorted.length > 8 && <button className="hk-more" aria-expanded={expanded}
          onClick={() => expand(!expanded)}>{expanded ? "收起" : "查看全部 " + sorted.length + " 所大学"}</button>}
      </div>
      {team && <div className="hk-box season-team">
        <div className="hk-flex">
          <h3>驿传表现</h3>
          <select aria-label="切换参赛大学" value={id} onChange={e => change(e.target.value)}>
            {teams.map(t => <option key={t.id} value={t.id}>{t.name}</option>)}
          </select>
        </div>
        <div aria-live="polite">
          <Link href={"/universities/" + team.id}>{team.name} ↗</Link>
          <p>{diff === null ? "本赛季收录一站综合成绩" : diff === 0 ?
            (japan?.place === 1 ? "出云驿传、全日本大学驿传双冠" : "两站均获第 " + japan?.place + " 名") :
            "全日本大学驿传较出云" + (diff > 0 ? "上升 " : "下降 ") + Math.abs(diff) + " 位"}</p>
          <div className="season-pair">
            {team.races.map((r,i) => <Link key={i} href={i ? "/editions/all-japan-2026" : "/editions/izumo-2026"}>
              {meetNames[i]}<strong>{r ? r.place + "位" : "—"}</strong>
              {r && new Date(r.seconds * 1000).toISOString().slice(11,19).replace(/^0/, "")}
            </Link>)}
          </div>
        </div>
      </div>}
    </div>
  </section>;
}
