import Link from "next/link";
import type { University } from "../lib/model";
import { raceMetadata } from "../lib/race-profile";
import { formatTime, queryHref } from "../lib/query";
import type { sectionLeaders } from "../lib/section-leaders";
import { representedUniversityId } from "../lib/athlete-search";
import { ResultBadges } from "./result-badges";
import styles from "./section-board.module.css";

type Board = NonNullable<ReturnType<typeof sectionLeaders>>;

function yearRanges(years: number[]) {
  if (!years.length) return "暂无符合条件的年份";
  const ranges: [number, number][] = [];
  for (const year of years) {
    const last = ranges.at(-1);
    if (last && last[1] + 1 === year) last[1] = year;
    else ranges.push([year, year]);
  }
  if (ranges.length > 4) return `${years[0]}–${years.at(-1)} 年间共 ${years.length} 届`;
  return ranges.map(([a, b]) => a === b ? a : `${a}–${b}`).join("、");
}

export function SectionBoard({ board, raceId, section, mode, universities }: {
  board: Board;
  raceId: string;
  section: string;
  mode: "athletes" | "results";
  universities: University[];
}) {
  const name = raceMetadata.find((item) => item.raceId === raceId)?.nameZh ?? raceId;
  const schools = new Map(universities.map((u) => [u.id, u.name]));
  const url = queryHref("/results", { race: raceId, section });
  return (
    <section aria-labelledby="section-board-title" className={styles.board} id="leaders">
      <header className={styles.heading}>
        <div>
          <h2 id="section-board-title">
            {name} {section}区{" "}
            {board.distanceKm != null && <span>{raceId === "hakone" && "现行 "}{board.distanceKm} km</span>} · 历代 100 杰
          </h2>
          <p>{board.years.length > 0 && "本站收录 "}{yearRanges(board.years)} · {board.athleteCount} 人 · {board.resultCount} 次正式成绩</p>
          {raceId === "hakone" && (
            <p>
              <a className="underline" href="https://www.hakone-ekiden.jp/record/section-ranking.php">箱根官方统计口径 ↗</a>
              {board.firstEligibleEdition != null && ` · 本区从第${board.firstEligibleEdition}回起统计`}
              ，历届距离可能不同。
            </p>
          )}
        </div>
        <nav aria-label="百杰榜排名方式">
          <Link href={url + "#leaders"} aria-current={mode === "athletes" ? "page" : undefined}>
            每人最佳
          </Link>
          <Link href={url + "&display=results#leaders"} aria-current={mode === "results" ? "page" : undefined}>
            按成绩
          </Link>
        </nav>
      </header>
      <table>
        <caption className="sr-only">{name}{section}区历代 100 杰 · {mode === "athletes" ? "每人最佳" : "按成绩"}</caption>
        <thead>
          <tr>
            {["榜位", "选手名", "年级", "大学", "届次", "成绩", "区间排名"].map((label) =>
              <th key={label} scope="col">{label}</th>
            )}
          </tr>
        </thead>
        <tbody>
          {board.rows.map((row) => {
            const school = representedUniversityId(row);
            const selection = row.team.kind !== "university";
            return (
              <tr key={row.id} data-result-id={row.id} data-place={row.place}>
                <td className={styles.place}>{row.place}</td>
                <th scope="row" className={styles.name}>
                  <Link href={`/athletes/${row.athleteId}`} prefetch={false} lang="ja">
                    {row.athlete.name}
                  </Link>
                </th>
                <td className={styles.grade}>{row.grade ? `${row.grade}年` : "—"}</td>
                <td className={styles.school}>
                  {school ? (
                    <Link href={`/universities/${school}`} prefetch={false} lang="ja">{schools.get(school)}</Link>
                  ) : "—"}
                  {selection && <small>{row.team.name}</small>}
                </td>
                <td className={styles.edition}>
                  <Link href={`/editions/${row.edition.id}?section=${section}`} prefetch={false}>
                    第{row.edition.number}回 <span>{row.edition.year}</span>
                  </Link>
                </td>
                <td className={styles.time}>{formatTime(row.timeSeconds)}</td>
                <td className={styles.position}>
                  <span>{row.rank}位</span>
                  <ResultBadges resultId={row.id} />
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {!board.rows.length && <p className="p-5">该区间暂无符合条件的成绩。</p>}
      <footer>
        <span>{raceId !== "hakone" && "同区同里程跨届统计，路线可能有变。"}并列第 100 名全部保留。</span>
        <Link className="archive-link" href={`/races/${raceId}#race-course`}>查看官方区间纪录 ↗</Link>
      </footer>
    </section>
  );
}
