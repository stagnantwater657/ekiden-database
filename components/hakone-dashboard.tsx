"use client";

import Link from "next/link";
import { useRef, useState, type ReactNode } from "react";
import { hakoneTeams } from "../lib/hakone-2027";
import {
  allRunners, band, bands, counts, distances, entryTime, featured, palette,
  rankAt, standings, universities,
} from "../lib/hakone-board";

const schools = "20 校合计";
const allTeams = "全部 21 队";
const scopes = [schools, allTeams, ...hakoneTeams.map(t => t.name)];
const changes = ["中央大", "城西大", "日本体育大", "早稲田大"];
const entrySource = "https://www.kgrr.org/files/competition/148/40/103hakone_teamentrylist1217.pdf";

type Runner = (typeof allRunners)[number];
type Filter = { scope: string; event: number; group: number };

function selectRunners({scope, event, group}: Filter) {
  return allRunners.filter(r =>
    (scope === schools ? universities.some(t => t.name === r.team) : scope === allTeams || scope === r.team) &&
    (group === -1 || band(r.times[event], event) === group))
    .sort((a,b) => (a.times[event] ?? Infinity) - (b.times[event] ?? Infinity));
}

function DistanceTabs({label, event, choose, elite = false}: {
  label: string; event: number; choose: (n: number) => void; elite?: boolean;
}) {
  return <div role="group" aria-label={label} className="hk-tabs">
    {distances.map((title, k) => <button key={k} onClick={() => choose(k)} aria-pressed={event === k}>
      {title}{elite && <small> {bands[k][featured[k]]}</small>}
    </button>)}
  </div>;
}

function RunnerList({runners, event, belowHour = false}: {
  runners: Runner[]; event: number; belowHour?: boolean;
}) {
  return <ol className="hk-names">
    {runners.map((r, index) => {
      const time = r.times[event];
      const content = <>
        <span>{belowHour ? "破一小时" : time === null ? "—" : rankAt(runners, index, row => row.times[event])}</span>
        <b lang="ja">{r.name.normalize("NFKC")}</b><span>{r.team}</span><span>{r.grade}年</span>
        <strong>{entryTime(time, event, event === 0 && r.name === "三輪生" ? 1 : undefined)}</strong>
      </>;
      return <li key={r.team + r.name} className={belowHour ? "subhour" : undefined}>
        {r.athleteId ?
          <Link prefetch={false} href={"/athletes/" + r.athleteId}>{content}</Link> :
          <div>{content}</div>}
      </li>;
    })}
  </ol>;
}

function News({open}: {open: (f: Filter) => void}) {
  return <section className="hk-box hk-news" aria-label="箱根快讯">
    <h3>箱根快讯</h3>
    <button className="news-line" onClick={() => open({scope: "中央大", event: 1, group: 0})}>
      <time dateTime="2026-12-18">12.18</time>
      <span>中央大将第 <b>100</b> 次出战箱根，队中 <b>5 人</b>万米成绩在 27 分台。</span>
    </button>
    <details>
      <summary className="news-line">
        <time dateTime="2026-12-17">12.17</time>
        <span>关东学联修订四校万米平均，中央大以 <b>28:02.00</b> 继续领跑。<em>查看四校</em></span>
      </summary>
      {changes.map(name => <button key={name} className="corrected" onClick={() => open({scope: name, event: 1, group: -1})}>
        {name}<b>{entryTime(hakoneTeams.find(t => t.name === name)!.average, 1)}</b>
      </button>)}
    </details>
    <button className="news-line" onClick={() => open({scope: allTeams, event: 1, group: -1})}>
      <time dateTime="2026-12-10">12.10</time>
      <span>第 103 回箱根驿传大名单公布，<b>21 队 336 人</b>报名。<em>查看名单 ›</em></span>
    </button>
  </section>;
}

function SchoolSelect({value, change}: {value: string; change: (name: string) => void}) {
  return <select aria-label="选择报名范围" value={value} onChange={e => change(e.target.value)}>
    {scopes.map(name => <option key={name}>{name}</option>)}
  </select>;
}

function Distribution({event, scope, choose, open}: {
  event: number; scope: string; choose: (s: string) => void; open: (f: Filter) => void;
}) {
  const runners = selectRunners({scope, event, group: -1});
  const totals = counts(runners, event);
  const gradient = totals.map((n, i) => {
    const start = totals.slice(0, i).reduce((sum, v) => sum + v, 0) * 100 / runners.length;
    const end = start + n * 100 / runners.length;
    return palette[i] + " " + start + "% " + end + "%";
  }).join(",");
  return <section className="hk-box hk-chart">
    <div className="hk-flex">
      <h3>{distances[event]}分布</h3>
      <SchoolSelect value={scope} change={choose} />
    </div>
    <div className="distribution" aria-live="polite">
      <button className="donut" style={{background: "conic-gradient(" + gradient + ")"}}
        aria-label={scope + "，查看报名名单"} onClick={() => open({scope, event, group: -1})}>
        <span><b>{runners.length}</b>报名选手</span>
      </button>
      <div>{totals.map((n, group) => <button key={group} disabled={!n || (event === 1 && group === 1)}
        onClick={() => open({scope, event, group})}>
        <i style={{background: palette[group]}} />{bands[event][group]}<b>{n}</b>
      </button>)}</div>
    </div>
  </section>;
}

function PersonalBoard({event, choose}: {event: number; choose: (i: number) => void}) {
  const [expanded, expand] = useState(false);
  const runners = selectRunners({scope: allTeams, event, group: featured[event]});
  return <section aria-labelledby="individual">
    <div className="hk-heading">
      <h2 id="individual">个人成绩榜</h2>
      <DistanceTabs label="个人成绩榜项目" event={event} choose={choose} elite />
    </div>
    <div className="hk-box hk-individual" aria-live="polite">
      {event === 2 && <RunnerList runners={selectRunners({scope: allTeams, event, group: 0})} event={event} belowHour />}
      <div className="name-head"><span /><span>选手</span><span>大学</span><span>年级</span><span>报名成绩</span></div>
      <RunnerList runners={expanded ? runners : runners.slice(0, 6)} event={event} />
      <button className="hk-more" aria-expanded={expanded} onClick={() => expand(!expanded)}>
        {expanded ? "收起" : "查看全部 " + runners.length + " 人"}
      </button>
    </div>
  </section>;
}

export function HakoneDashboard({children}: {children: ReactNode}) {
  const [event, setEvent] = useState(0);
  const [elite, setElite] = useState(0);
  const [scope, setScope] = useState(schools);
  const [metric, setMetric] = useState(-1);
  const [expanded, expand] = useState(false);
  const [filter, setFilter] = useState<Filter>({scope, event, group: -1});
  const [hasOpened, setOpened] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);
  const rows = standings(event, metric);
  const average = event === 1 ? "官方平均" : "前十平均";
  const list = hasOpened ? selectRunners(filter) : [];

  function open(f: Filter) {
    setOpened(true);
    setFilter(f);
    dialog.current?.showModal();
    dialog.current?.scrollTo(0, 0);
  }
  function choose(i: number) {
    setEvent(i);
    setElite(i);
    setMetric(-1);
    expand(false);
  }

  const visible = expanded ? rows : rows.filter((r,i) => i < 10 || (r.value && r.value === rows[9].value));
  return <>
    <section aria-labelledby="comparison">
      <div className="hk-heading">
        <h2 id="comparison">参赛校对比</h2>
        <DistanceTabs label="参赛校对比项目" event={event} choose={choose} />
      </div>
      <div className="hk-grid">
        <div className="hk-box hk-ranking">
          <div className="hk-flex">
            <h3>{distances[event]}排名</h3>
            <div className="hk-tabs" role="group" aria-label="排名方式">
              {[-1,featured[event],...(event === 1 ? [1] : [])].map(k =>
                <button key={k} aria-pressed={metric === k} onClick={() => setMetric(k)}>
                  {k === -1 ? average : bands[event][k]}
                </button>)}
            </div>
          </div>
          <div className="school-row school-head">
            <span /><span>大学</span><span>{metric < 0 ? "16 人分布" : bands[event][metric]}</span>
            <span>{metric < 0 ? average : "人数"}</span>
          </div>
          <ol aria-live="polite">
            {visible.map(({team, bins, mean, value}, i) => {
              const distributionOnly = !value || (event === 1 && metric === 1);
              return <li key={team.name}>
                <button className="school-row" aria-pressed={distributionOnly ? scope === team.name : undefined}
                  onClick={() => distributionOnly ? setScope(scope === team.name ? schools : team.name) :
                    open({scope: team.name, event, group: metric})}>
                  <span>{value === null ? "—" : rankAt(rows,i,r => r.value)}</span>
                  <b>{team.name}</b>
                  <span className="hk-bars" aria-hidden="true">{bins.map((n,k) => n && (metric === -1 || k === metric)
                    ? <i key={k} style={{background: palette[k], width: n / team.runners.length * 100 + "%"}} />
                    : null)}</span>
                  <strong>{metric === -1 ? entryTime(mean, event, event === 2 ? 1 : 2) : value + " 人"}</strong>
                </button>
              </li>;
            })}
          </ol>
          {(visible.length < rows.length || expanded) && <button className="hk-more" aria-expanded={expanded}
            onClick={() => expand(!expanded)}>{expanded ? "收起" : "查看全部 20 所大学"}</button>}
        </div>
        <div className="hk-side">
          <Distribution event={event} scope={scope} choose={setScope} open={open} />
          <News open={open} />
        </div>
      </div>
    </section>
    {children}
    <PersonalBoard key={elite} event={elite} choose={setElite} />
    <dialog onClose={() => setOpened(false)} ref={dialog} className="hk-dialog" aria-label="箱根报名名单">
      <header>
        <div className="hk-flex"><h3>报名名单 · {list.length} 人</h3>
          <button onClick={() => dialog.current?.close()}>关闭 ×</button></div>
        <div className="hk-flex">
          <SchoolSelect value={filter.scope} change={scope => setFilter({...filter, scope})} />
          <DistanceTabs label="报名项目" event={filter.event} choose={event => setFilter({...filter, event, group: -1})} />
          <select aria-label="报名成绩区间" value={filter.group} onChange={e => setFilter({...filter, group: Number(e.target.value)})}>
            <option value={-1}>全部成绩</option>
            {bands[filter.event].map((label,i) => filter.event === 1 && i === 1 ? null : <option key={i} value={i}>{label}</option>)}
          </select>
        </div>
      </header>
      <div className="hk-scroll" key={JSON.stringify(filter)}>
        {list.length ? <RunnerList runners={list} event={filter.event} /> : <p>该分组暂无选手</p>}
      </div>
      <a href={entrySource} target="_blank" rel="noreferrer">关东学联 · 12.17 报名表 ↗</a>
    </dialog>
  </>;
}
