"use client";

import { useState } from "react";
import {
  finishDate, ordinaryResults, specification, type Performance, type MeetSpecification,
} from "../lib/best-performances";
import styles from "./ordinary-performances.module.css";

const venues = { outdoor: "室外", indoor: "室内", road: "公路", unknown: "" };
const distances: Record<string, string> = { "half-marathon": "半马", marathon: "全马" };

type Period = "university" | "corporate";

function sourceLabel(pointer: string) {
  if (pointer.startsWith("/pdf/")) return "PDF 定位";
  if (pointer.startsWith("/html/")) return "网页定位";
  return "JSON定位";
}

export function OrdinaryPerformances({ rows, corporateRows = [], meets }: {
  rows: Performance[];
  corporateRows?: Performance[];
  meets: MeetSpecification[];
}) {
  const [period, setPeriod] = useState<Period>("corporate");
  const [event, setEvent] = useState("");
  const [order, setOrder] = useState("desc");
  const hasCorporate = corporateRows.length > 0;
  const corporate = hasCorporate && period === "corporate";
  const current = corporate ? corporateRows : rows;
  const filtered = ordinaryResults(current, event, order);

  function selectPeriod(next: Period) {
    if (period === next) return;
    setPeriod(next);
    setEvent("");
  }

  return (
    <section className="archive-section" aria-labelledby="ordinary-results">
      <div className={hasCorporate ? styles.heading : undefined}>
        <h2 id="ordinary-results" className="section-heading">赛事经历</h2>
        {hasCorporate && (
          <div className={styles.periods} role="group" aria-label="参赛阶段">
            <button type="button" aria-pressed={!corporate} onClick={() => selectPeriod("university")}>
              大学 <span>{rows.length}</span>
            </button>
            <button type="button" aria-pressed={corporate} onClick={() => selectPeriod("corporate")}>
              实业团 <span>{corporateRows.length}</span>
            </button>
          </div>
        )}
      </div>
      {!current.length ? (
        <p className="source-note">{hasCorporate ? "暂无大学时期赛事记录。" : "暂无赛事记录。"}</p>
      ) : (
        <>
          <div className="performance-filters">
            <label>
              比赛项目
              <select value={event} onChange={e => setEvent(e.target.value)}>
                <option value="">全部项目</option>
                {[...new Set(current.map(r => r.event))].sort().map(id => (
                  <option key={id} value={id}>{distances[id] ?? id}</option>
                ))}
              </select>
            </label>
            <label>
              日期排序
              <select value={order} onChange={e => setOrder(e.target.value)}>
                <option value="desc">最新在前</option>
                <option value="asc">最早在前</option>
              </select>
            </label>
          </div>
          <div className="table-scroll">
            <table className="archive-table performance-table" aria-label={corporate ? "实业团时期比赛成绩" : "普通比赛成绩"}>
              <thead>
                <tr>
                  {["日期", "比赛", "项目", "组别", "名次", "成绩", corporate ? "参赛单位" : "状态", "来源"].map(label => (
                    <th key={label} scope="col">{label}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {filtered.map(row => {
                  const venue = venues[specification(row, meets)];
                  const { url, pointer, sha256 } = row.source;
                  return (
                    <tr key={row.id} data-performance-id={row.id}>
                      <td>{finishDate(row)}</td>
                      <td className="meet-name" lang="ja">{row.meetName}</td>
                      <td>{distances[row.event] ?? row.event}{venue && ` · ${venue}`}</td>
                      <td><span className="mobile-field">组别 </span>{row.heat ?? "—"}</td>
                      <td><span className="mobile-field">名次 </span>{row.rank ?? "—"}{row.rank !== null && row.rankScope === "group" && "（组内）"}</td>
                      <td className="time">{row.timeOriginal || "—"}</td>
                      {corporate ? (
                        <td>
                          <span className="mobile-field">参赛单位 </span>
                          <span lang="ja">{row.observedAffiliation || "—"}</span>
                        </td>
                      ) : (
                        <td>{row.status === "finished" ? "有效完赛" : row.status}</td>
                      )}
                      <td>
                        <details>
                          <summary>来源详情</summary>
                          <a className="archive-link" href={url}>官方原始成绩 ↗</a>
                          <p>{corporate ? "原文定位" : sourceLabel(pointer)}　{pointer}</p>
                          <p>SHA256：{sha256}</p>
                        </details>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}
