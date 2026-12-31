"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import type { AthleteComparison, CompareEvent, CompareSpec, ComparisonCard } from "../lib/compare-athletes";
import { kitColor } from "../lib/team-kits";
import { CompareHero, rivalColor } from "./compare-hero";
import { FavoriteButton } from "./race-favorites";
import styles from "./compare-athletes.module.css";

const events: [CompareEvent, string][] = [["5000m", "5000 米"], ["10000m", "万米"], ["half-marathon", "半马"]];
const specs: Record<CompareSpec, string> = { unknown: "场地 · 未标注", outdoor: "室外", indoor: "室内", road: "公路" };
const icons = {
  info: "M12 11v6m0-10v.5M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0",
  chart: "M3 17l6-7 5 4 7-10m-6 0h6v6M3 21h18",
  cup: "M6 2h12v5a6 6 0 1 1-12 0ZM6 4H2q0 6 5 6m11-6h4q0 6-5 6m-5 4v6m-5 1h10",
  list: "M3 4h2m4 0h12M3 12h2m4 0h12M3 20h2m4 0h12",
};
type Side = "left" | "right";
type Mark = ComparisonCard["marks"][number];
type Runner = ComparisonCard & { color: string };

function affiliation(runner: Pick<ComparisonCard, "school" | "schools" | "entryTeam" | "grade">) {
  const team = runner.entryTeam && runner.entryTeam !== runner.school ? "报名队 " + runner.entryTeam : undefined;
  return [runner.schools.join("、") || runner.school, team, runner.grade && runner.grade + "年"]
    .filter(Boolean).join(" · ");
}

function Icon({ name }: { name: keyof typeof icons }) {
  return <svg aria-hidden="true" width={name === "info" ? 16 : 20} height={name === "info" ? 16 : 20}
    viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
    <path d={icons[name]} />
  </svg>;
}

function href(left: string, right: string, event: CompareEvent, options?: Record<string, string>) {
  return "/compare/athletes?" + new URLSearchParams({ left, right, event, ...options });
}

function Modal({ title, close, children }: { title: string; close: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current!;
    dialog.showModal();
    dialog.querySelector("input")?.focus();
    return () => dialog.close();
  }, []);
  return <dialog ref={ref} className={styles.dialog} aria-label={title} onCancel={close}
    onClick={e => { if (e.target === e.currentTarget) close(); }}>
    <div>
      <div className={styles.panelHead}>
        <h2>{title}</h2>
        <button type="button" onClick={close} aria-label="关闭">×</button>
      </div>
      {children}
    </div>
  </dialog>;
}

function AthletePicker({ data }: { data: AthleteComparison }) {
  const { left, right, event } = data;
  const { side, query, rows, total, page, pages } = data.search!;
  const [input, setInput] = useState(query);
  const router = useRouter();
  const searchUrl = (q: string, n: number) =>
    href(left.id, right.id, event, { pick: side, q, page: String(n) });
  const replace = (id: string) => href(side === "left" ? id : left.id, side === "right" ? id : right.id, event);
  const base = href(left.id, right.id, event);
  const next = searchUrl(input, 1);
  const busy = input !== query;
  useEffect(() => {
    if (!busy) return;
    const timer = setTimeout(() => router.replace(next, { scroll: false }), 220);
    return () => clearTimeout(timer);
  }, [busy, next, router]);
  return <Modal title={`更换${side === "left" ? "左" : "右"}侧选手`}
    close={() => router.replace(base, { scroll: false })}>
    <input type="search" maxLength={80} value={input} onChange={e => setInput(e.target.value)}
      aria-label="输入姓名或大学" placeholder="输入校名或选手姓名" autoComplete="off"
      onKeyDown={e => {
        if (e.key === "Enter" && !e.nativeEvent.isComposing && !busy && rows.length) router.push(replace(rows[0].id));
      }} />
    <div className={styles.results} key={query + "/" + page} aria-busy={busy}>
      {busy ? <p className={styles.empty}>正在查找…</p> : rows.length ? rows.map(row =>
        <Link key={row.id} prefetch={false} scroll={false} href={replace(row.id)}>
          <b>{row.name}</b><small>{affiliation(row)}</small>
        </Link>) : <p className={styles.empty}>没有匹配的选手或学校</p>}
    </div>
    <div className={styles.pages}>
      <button disabled={busy || page <= 1} onClick={() => router.replace(searchUrl(query, page - 1), { scroll: false })}>上一页</button>
      <small aria-live="polite">{total} 人　{page} / {pages}</small>
      <button disabled={busy || page >= pages} onClick={() => router.replace(searchUrl(query, page + 1), { scroll: false })}>下一页</button>
    </div>
  </Modal>;
}

function splitTime(ms: number) {
  const seconds = Math.round(ms / 1000);
  const minutes = Math.floor(seconds / 60);
  const pad = (x: number) => String(x).padStart(2, "0");
  const start = minutes >= 60 ? `${Math.floor(minutes / 60)}:${pad(minutes % 60)}` : minutes;
  return `${start}:${pad(seconds % 60)}`;
}

function markFor(runner: Runner, year: number) {
  return runner.marks.find(m => m.year === year);
}

function CareerChart({ left, right, years, year, select, road }: {
  left: Runner; right: Runner; years: number[]; year: number; select: (year: number) => void; road: boolean;
}) {
  const id = useId();
  const times = [...left.marks, ...right.marks].map(m => m.ms);
  if (!times.length) return <p className={styles.empty}>两名选手都没有该项目的赛季记录</p>;
  const first = Math.min(...times), last = Math.max(...times);
  const step = ([5, 10, 15, 20, 30, 45, 60, 90, 120, 180, 240, 360, 600]
    .find(s => s * 4000 >= last - first) ?? 900) * 1000;
  const start = Math.floor(first / step) * step;
  const end = Math.max(start + step, Math.ceil(last / step) * step);
  const y = (ms: number) => (ms - start) * 100 / (end - start);
  const ticks = Array.from({ length: (end - start) / step + 1 }, (_, i) => start + i * step);
  const runners = [right, left];
  return <>
    <div className={styles.chart} style={{ marginLeft: road ? 64 : 48 }}>
      {ticks.map(ms => <div key={ms} className={styles.tick} style={{ top: y(ms) + "%" }}>
        <span>{splitTime(ms)}</span>
      </div>)}
      <svg aria-hidden="true" viewBox="0 0 100 100" preserveAspectRatio="none">
        {runners.map(runner => {
          const gradient = id + runner.id;
          // A missing season breaks the series. Never interpolate through an empty year.
          const segments: string[][] = [[]];
          years.forEach((season, i) => {
            const mark = markFor(runner, season);
            if (mark) segments[segments.length - 1].push(`${(i + .5) * 100 / years.length},${y(mark.ms)}`);
            else segments.push([]);
          });
          return <g key={runner.id}>
            <defs>
              <linearGradient id={gradient} gradientUnits="userSpaceOnUse" x1="0" x2="0" y1="0" y2="100">
                <stop stopColor={runner.color} stopOpacity=".16" />
                <stop offset="1" stopColor={runner.color} stopOpacity="0" />
              </linearGradient>
            </defs>
            {segments.filter(s => s.length > 1).map(points => {
              const d = "M" + points.join("L");
              return <g key={d}>
                <path d={d + "V100H" + points[0].split(",")[0] + "Z"} fill={`url(#${gradient})`} />
                <path d={d} fill="none" stroke={runner.color} strokeWidth="2.6" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
              </g>;
            })}
          </g>;
        })}
      </svg>
      {years.map(season => {
        const hint = `${season} 赛季 · ${markFor(left, season)?.time ?? "—"} / ${markFor(right, season)?.time ?? "—"}`;
        return <button key={season} type="button" aria-pressed={season === year} aria-label={hint} title={hint} onClick={() => select(season)}>
          {runners.map(runner => {
            const mark = markFor(runner, season);
            return mark && <i key={runner.id} style={{ top: y(mark.ms) + "%", color: runner.color }} />;
          })}
          <span>{season}</span>
        </button>;
      })}
    </div>
    <div className={styles.legend} aria-live="polite">
      {[left, right].map(runner => <a href={"#profile-" + runner.id} key={runner.id}>
        <i style={{ background: runner.color }} /><span>{runner.name}</span>
        <b style={{ color: runner.color }}>{markFor(runner, year)?.time ?? "—"}</b>
      </a>)}
      <small>{year} 赛季</small>
    </div>
  </>;
}

function HeadToHead({ left, right }: { left: Runner; right: Runner }) {
  const bySection = new Map(right.legs.map(leg => [leg.sectionId, leg]));
  const matches = left.legs.flatMap(a => {
    const b = bySection.get(a.sectionId);
    return b ? [{ a, b }] : [];
  });
  return <section className={styles.panel}>
    <div className={styles.panelHead}>
      <h2><Icon name="cup" />驿传同区交手</h2><small>{matches.length} 次</small>
    </div>
    {matches.length ? matches.map(({ a, b }) => <div key={a.sectionId} className={styles.cross}>
      <div><b style={{ color: a.rank < b.rank ? left.color : undefined }}>{a.time}</b><small>区间{a.rank}位</small></div>
      <div>{a.race}<small>{a.year} · {a.section}区</small></div>
      <div><b style={{ color: b.rank < a.rank ? right.color : undefined }}>{b.time}</b><small>区间{b.rank}位</small></div>
    </div>) : <p className={styles.empty}>暂无同届同区的正式交手</p>}
  </section>;
}

function meetDate(mark: Mark) {
  const date = mark.date.slice(5);
  return mark.dateEnd ? `${date} – ${mark.dateEnd.slice(5)}` : date;
}

function Profile({ runner, label, year }: { runner: Runner; label: string; year: number }) {
  return <article id={"profile-" + runner.id} className={styles.panel}>
    <div className={styles.panelHead}>
      <h2><Icon name="list" /><Link href={"/athletes/" + runner.id} prefetch={false} aria-label={runner.name + " 选手档案"}>{runner.name} ↗</Link></h2>
      <FavoriteButton kind="athlete" id={runner.id} name={runner.name} />
    </div>
    {runner.entryTimes && <div className={styles.entry}>
      <b>报名成绩{runner.entryName && runner.entryName !== runner.name && `（${runner.entryName}）`}</b>
      {events.map(([key, name], i) => <span key={key}>{name} {runner.entryTimes?.[i]}</span>)}
    </div>}
    <div className={styles.subhead}><h3>{label} · 赛季最佳</h3></div>
    {runner.marks.length ? runner.marks.map((m, i) =>
      <div key={i} className={styles.mark} data-active={year === m.year}>
        <span>{m.year}</span><b style={{ color: runner.color }}>{m.time}</b>
        <a href={m.url} rel="noopener noreferrer" target="_blank">{m.meet} ↗</a>
        <small title={m.date}>{meetDate(m)}</small>
      </div>) : <p className={styles.note}>暂无该项目的同规格成绩</p>}
    <div className={styles.subhead}><h3>三大驿传战绩</h3><small>{runner.legs.length} 次</small></div>
    {runner.legs.length ? runner.legs.map(leg => <div key={leg.sectionId} className={styles.leg}>
      <span>{leg.year}</span><span>{leg.race}</span><span>{leg.section}区</span><b>{leg.time}</b>
      <span>
        {leg.award ? <em style={{ color: runner.color }}>区间赏</em> : `${leg.rank}位`}
        {leg.record ? <small> 区间新</small> : leg.recordTie && <small> 区间平</small>}
      </span>
    </div>) : <p className={styles.note}>暂无已确认的正式出场记录</p>}
  </article>;
}

export default function CompareAthletes({ data }: { data: AthleteComparison }) {
  const { event, featured, asOf } = data;
  const router = useRouter();
  const [info, setInfo] = useState(false);
  const all = [...data.left.marks, ...data.right.marks];
  const available = (Object.keys(specs) as CompareSpec[]).filter(s => all.some(m => m.spec === s));
  const [spec, setSpec] = useState<CompareSpec>(available[0] ?? (event === "half-marathon" ? "road" : "unknown"));
  const [selection, setSelection] = useState<number>();
  const leftKit = data.left.entryTeam ?? data.left.school;
  const rightKit = data.right.entryTeam ?? data.right.school;
  const left = { ...data.left, marks: data.left.marks.filter(m => m.spec === spec), color: kitColor(leftKit) };
  const right = { ...data.right, marks: data.right.marks.filter(m => m.spec === spec), color: rivalColor(leftKit, rightKit) };
  const seasons = [...left.marks, ...right.marks].map(m => m.year);
  const latest = seasons.length ? Math.max(...seasons) : 2026;
  const last = left.grade || right.grade ? Math.max(2026, latest) : latest;
  const first = Math.min(last - 3, ...seasons);
  const years = Array.from({ length: last - first + 1 }, (_, i) => first + i);
  const year = selection ?? latest;
  const side = (runner: Runner, pick: Side) => ({
    name: runner.name, school: runner.entryTeam ?? runner.school, favoriteId: runner.id,
    caption: year + " 赛季最佳", value: markFor(runner, year)?.time ?? "—",
    sub: affiliation(runner),
    onPick: () => router.replace(href(left.id, right.id, event, { pick }), { scroll: false }),
  });
  const a = markFor(left, year), b = markFor(right, year);
  const difference = a && b ? Math.abs(a.ms - b.ms) : null;
  const precision = event === "half-marathon" ? 0 : difference && difference % 10 ? 3 : 2;
  const delta = difference === null ? "—" : (difference / 1000).toFixed(precision) + " 秒";
  const label = events.find(([key]) => key === event)![1];

  return <div className={styles.page}>
    <div className={styles.title}>
      <div>
        <h1>选手对比</h1>
        <button type="button" onClick={() => setInfo(true)} aria-label="查看数据口径与来源">大学期间 · 赛季最佳 <Icon name="info" /></button>
      </div>
      <nav className={styles.events} aria-label="对比项目">
        {events.map(([key, text]) => <Link key={key} href={href(left.id, right.id, key)} scroll={false} prefetch={false}
          aria-current={key === event ? "page" : undefined}>{text}</Link>)}
      </nav>
    </div>
    <CompareHero left={side(left, "left")} right={side(right, "right")} delta={delta} />
    <div className={styles.featured}>
      <small>焦点选手</small>
      {featured.map(pair => <Link key={pair.label} href={href(pair.left, pair.right, "5000m")} scroll={false} prefetch={false}>{pair.label}</Link>)}
    </div>
    <div className={styles.grid}>
      <section className={styles.panel}>
        <div className={styles.panelHead}>
          <h2><Icon name="chart" />生涯轨迹</h2>
          {available.length > 1 ? <select aria-label="场地规格" value={spec}
            onChange={e => { setSpec(e.target.value as CompareSpec); setSelection(undefined); }}>
            {available.map(s => <option key={s} value={s}>{specs[s]}</option>)}
          </select> : <small>{spec === "unknown" ? "场地" : specs[spec]}</small>}
        </div>
        <CareerChart left={left} right={right} years={years} year={year} select={setSelection} road={spec === "road"} />
      </section>
      <HeadToHead left={left} right={right} />
    </div>
    <div className={styles.profiles}>
      <Profile runner={left} label={label} year={year} />
      <Profile runner={right} label={label} year={year} />
    </div>
    {info && <Modal title="数据口径与来源" close={() => setInfo(false)}>
      <div className={styles.info}>
        <p>每个赛季从 4 月开始，到次年 3 月结束。曲线取截至 {asOf} 已收录的大学正式完赛最佳成绩，按室内、室外、场地未标注和公路分开统计。缺失赛季留空。</p>
        <p>点击曲线上的年份可查看当季成绩。下方赛事名称链接到成绩来源，选手姓名链接到完整档案。</p>
        <p>驿传战绩只计个人完赛且有正式区间名次的成绩，队伍中退不影响。排除参考成绩、失格和身份待核记录。交手限同届同区。</p>
        <p>报名成绩来自 <a href="https://www.kgrr.org/files/competition/148/40/103hakone_teamentrylist1217.pdf" target="_blank" rel="noopener noreferrer">第 103 回箱根驿传报名表 ↗</a>，单独展示，不计入赛季最佳。</p>
      </div>
    </Modal>}
    {data.search && <AthletePicker data={data} />}
  </div>;
}
