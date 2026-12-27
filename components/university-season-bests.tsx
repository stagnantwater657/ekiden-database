import Link from "next/link";
import { finishDate } from "../lib/best-performances";
import type { RaceMark } from "../lib/performance-bests";
import type { QueryParams } from "../lib/query";
import { schoolRankingView, type SchoolRanking } from "../lib/university-season-bests";
import styles from "./university-season-bests.module.css";

const venues = { outdoor: "室外", indoor: "室内", unknown: "场地未标", road: "公路" };
const seasonLabel = (year: number) => year + "/" + String(year + 1).slice(-2);

function Evidence({ marks }: { marks: RaceMark[] }) {
  const first = marks[0];
  return (
    <details className={styles.evidence}>
      <summary>
        <span>{finishDate(first)}</span>
        <span className={styles.meet} lang="ja">{first.meet}</span>
        <span className={styles.source}>{marks.length > 1 ? marks.length + " 次并列" : "来源"}</span>
      </summary>
      <ul>
        {marks.map(mark => (
          <li key={mark.id}>
            <p>{finishDate(mark)} · <span lang="ja">{mark.meet}</span>{mark.heat != null && " · " + mark.heat + "组"}</p>
            <a href={mark.url}>{mark.time} · 成绩来源 ↗</a>
            <p>{mark.locator}</p>
          </li>
        ))}
      </ul>
    </details>
  );
}

export function UniversitySeasonBests({ universityId, rankings, params }: {
  universityId: string;
  rankings: SchoolRanking[];
  params: QueryParams;
}) {
  const view = schoolRankingView(rankings, params);
  const href = ({ event, season, spec }: SchoolRanking) =>
    `/universities/${universityId}?event=${event}&season=${season}&spec=${spec}#university-season-bests`;
  const option = (group: SchoolRanking, label: string) => (
    <Link key={href(group)} href={href(group)} prefetch={false}
      aria-current={group === view?.current ? "page" : undefined}>
      {label}
    </Link>
  );
  return (
    <section className={"archive-section " + styles.board} aria-labelledby="university-season-bests">
      <h2 id="university-season-bests" className="section-heading">大学赛季最佳</h2>
      {!view ? (
        <p className="empty-state">
          {rankings.length ? (
            <>该筛选组合暂无成绩。<Link href={href(rankings[0])} prefetch={false}>查看最新榜单</Link></>
          ) : "本站暂未收录可按赛季排名的本校成绩。"}
        </p>
      ) : (
        <>
          <div className={styles.filters}>
            <nav aria-label="比赛项目">
              <span>项目</span>
              <div>{view.eventChoices.map(({ label, group }) => option(group, label))}</div>
            </nav>
            <nav aria-label="大学赛季">
              <span>赛季</span>
              <div>{view.seasonChoices.map(group => option(group, seasonLabel(group.season)))}</div>
            </nav>
            <nav aria-label="场地规格">
              <span>场地</span>
              <div>{view.specChoices.map(group => option(group, venues[group.spec]))}</div>
            </nav>
          </div>
          <div className={styles.caption}>
            <p>{view.current.season} 年 4 月至 {view.current.season + 1} 年 3 月 · {view.current.rows.length} 人</p>
            <a href={href(view.current)}>本榜链接 ↗</a>
          </div>
          <table className={styles.ranking} aria-label="校内赛季最佳排名" key={href(view.current)}>
            <thead>
              <tr>
                <th scope="col">校内</th>
                <th scope="col">选手</th>
                <th scope="col">赛季最佳</th>
                <th scope="col">比赛日期 · 赛事与来源</th>
              </tr>
            </thead>
            <tbody>
              {view.current.rows.map(({ athleteId, name, marks, rank }) => (
                <tr key={athleteId}>
                  <td className={styles.rank}>{rank}</td>
                  <th scope="row">
                    <Link href={`/athletes/${athleteId}`} prefetch={false} lang="ja">{name}</Link>
                  </th>
                  <td className={styles.mark}>{marks[0].time}</td>
                  <td><Evidence marks={marks} /></td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="source-note mt-3">
            仅按比赛当日所代表的大学统计本站已收录的正式完赛。每人取本组最快成绩，同成绩并列。跨赛季且比赛日不明的成绩不计入。
          </p>
        </>
      )}
    </section>
  );
}
