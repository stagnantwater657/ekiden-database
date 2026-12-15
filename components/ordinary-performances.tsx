"use client";

import { useState } from "react";
import {
  finishDate, ordinaryResults, specification, type Performance, type MeetSpecification,
} from "../lib/best-performances";

const venues = { outdoor: "室外", indoor: "室内", road: "公路", unknown: "" };
const distances: Record<string, string> = { "half-marathon": "半马", marathon: "全马" };

export function OrdinaryPerformances({ rows, meets }: { rows: Performance[]; meets: MeetSpecification[] }) {
  const [event, setEvent] = useState("");
  const [order, setOrder] = useState("desc");
  const filtered = ordinaryResults(rows, event, order);

  return (
    <section className="archive-section" aria-labelledby="ordinary-results">
      <h2 id="ordinary-results" className="section-heading">赛事经历</h2>
      {!rows.length ? <p className="source-note">暂无赛事记录。</p> : (
        <>
          <div className="performance-filters">
            <label>
              比赛项目
              <select value={event} onChange={e => setEvent(e.target.value)}>
                <option value="">全部项目</option>
                {[...new Set(rows.map(r => r.event))].sort().map(id => (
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
            <table className="archive-table performance-table" aria-label="普通比赛成绩">
              <thead>
                <tr>
                  {["日期", "比赛", "项目", "组别", "名次", "成绩", "状态", "来源"].map(label => (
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
                      <td>{row.status === "finished" ? "有效完赛" : row.status}</td>
                      <td>
                        <details>
                          <summary>来源详情</summary>
                          <a className="archive-link" href={url}>官方原始成绩 ↗</a>
                          <p>{pointer.startsWith("/pdf/") ? "PDF 定位" : pointer.startsWith("/html/") ? "网页定位" : "JSON定位"}　{pointer}</p>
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
