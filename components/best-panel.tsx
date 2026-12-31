"use client";

import { useState, type ReactNode } from "react";
import { finishDate } from "../lib/best-performances";
import type { BestSeries, RaceMark } from "../lib/performance-bests";
import styles from "./best-panel.module.css";

type EventRow = { event: string; label: string; series: BestSeries[]; pb: ReactNode };
type Period = "seasons" | "years";
const surfaces = { outdoor: "室外", indoor: "室内", unknown: "场地未标", road: "公路" };
const seasonLabel = (year: number) => year + "/" + String(year + 1).slice(-2);

function Marks({ row, period, year, timeline }: { row: EventRow; period?: Period; year?: number; timeline?: boolean }) {
  const [open, setOpen] = useState<string | null>(null);
  const groups = row.series.flatMap(({ spec, best, ...periods }) => {
    const marks = period && year != null ? periods[period][year] : best;
    return marks?.length ? [{ spec, marks }] : [];
  });
  if (!groups.length) return <span className={styles.empty}>—</span>;
  const range = period === "seasons" ? year + " 赛季" : period === "years" ? year + " 年" : "本站";
  const selected = groups.find(group => group.marks[0].id === open);
  return (
    <>
      <div>
        {groups.map(({ spec, marks }) => {
          const first = marks[0];
          const expanded = open === first.id;
          return (
            <div key={spec} className={styles.cell}>
              <button type="button" aria-expanded={expanded}
                aria-label={row.label + " " + range + "最佳 " + first.time + " " + surfaces[spec] + " 赛事详情"}
                onClick={() => setOpen(expanded ? null : first.id)}>
                <strong>{first.time}</strong>
                <span>
                  {(row.series.length > 1 || spec === "indoor" || spec === "unknown") && <span className={styles.spec}>{surfaces[spec]}</span>}
                  {marks.length > 1 ? marks.length + " 次并列" : finishDate(first)}
                </span>
                {timeline && !expanded && marks.length === 1 && <span className={styles.meet} lang="ja">{first.meet}</span>}
              </button>
            </div>
          );
        })}
      </div>
      {selected && <RaceEvidence marks={selected.marks} surface={surfaces[selected.spec]} />}
    </>
  );
}

function RaceEvidence({ marks, surface }: { marks: RaceMark[]; surface: string }) {
  return (
    <ul className={styles.evidence}>
      {marks.map(mark => (
        <li key={mark.id}>
          <p>{finishDate(mark)} · {surface}{mark.heat != null && " · " + mark.heat + "组"}</p>
          <p lang="ja">{mark.meet}</p>
          <a className="archive-link" href={mark.url}>{mark.time} · 成绩来源 ↗</a>
          <p>{mark.locator}</p>
        </li>
      ))}
    </ul>
  );
}

function History({ rows, seasonTitle }: { rows: EventRow[]; seasonTitle: string }) {
  const [event, setEvent] = useState(rows[0].event);
  const [period, setPeriod] = useState<Period>("years");
  const row = rows.find(r => r.event === event)!;
  const years = [...new Set(row.series.flatMap(s => Object.keys(s[period]).map(Number)))].sort((a,b) => b-a);
  return (
    <div className={styles.history} aria-label="历年最佳" role="group">
      <div className={styles.tools}>
        <div role="group" aria-label="历年项目" className={styles.group}>
          {rows.map(r => <button key={r.event} type="button" aria-pressed={r.event === event}
            onClick={() => setEvent(r.event)}>{r.label}</button>)}
        </div>
        <div role="group" aria-label="统计周期" className={styles.group}>
          <button type="button" aria-pressed={period === "years"} onClick={() => setPeriod("years")}>自然年</button>
          <button type="button" aria-pressed={period === "seasons"} onClick={() => setPeriod("seasons")}>{seasonTitle}</button>
        </div>
      </div>
      <div className={styles.timeline} aria-live="polite">
        {years.map(year => (
          <div key={event + period + year} className={styles.year}>
            <span>{period === "years" ? year : seasonLabel(year)}</span>
            <Marks row={row} period={period} year={year} timeline />
          </div>
        ))}
        {!years.length && <p>暂无可归入该周期的成绩</p>}
      </div>
    </div>
  );
}

export function BestPanel({ rows, season, hasCorporate }: { rows: EventRow[]; season: number; hasCorporate: boolean }) {
  const [history, setHistory] = useState(false);
  const seasonTitle = hasCorporate ? "赛季" : "大学赛季";
  const available = rows.filter(row => row.series.length > 0);
  return (
    <section className={"archive-section " + styles.panel} aria-labelledby="athlete-pb">
      <div className={styles.heading}>
        <h2 id="athlete-pb" className="section-heading">个人 PB</h2>
        {!!available.length && <button type="button" aria-expanded={history}
          onClick={() => setHistory(!history)}>{history ? "返回总览" : "历年最佳"}</button>}
      </div>
      {history ? <History rows={available} seasonTitle={seasonTitle} /> : (
        <>
          <div className={styles.columns} aria-hidden="true">
            <span>项目</span><span>PB / 更快完赛</span><span>本站最佳</span><span>SB · {seasonLabel(season)}</span>
          </div>
          <dl className={styles.list}>
            {rows.map(row => (
              <div key={row.event}>
                <dt>{row.label}</dt>
                <dd>
                  <div data-pb-slot={row.event}>{row.pb}</div>
                  <div aria-label="本站最佳" role="group"><Marks row={row} /></div>
                  <div aria-label={seasonLabel(season) + " 赛季最佳"} role="group">
                    <Marks row={row} period="seasons" year={season} />
                  </div>
                </dd>
              </div>
            ))}
          </dl>
        </>
      )}
      {!!available.length && <p className={styles.note}>本站最佳与 SB 仅统计已收录赛果 · {seasonTitle}为 4 月至次年 3 月</p>}
    </section>
  );
}
