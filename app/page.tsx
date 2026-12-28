import { ordinaryResultsStore } from "../lib/ordinary-data";
import { HakoneDashboard } from "../components/hakone-dashboard";
import { SeasonSpotlight, RaceBulletin } from "../components/season-spotlight";
import { SeasonBoard } from "../components/season-board";
import { seasonSchools } from "../lib/season-schools";
import "./home.css";
import Link from "next/link";
import { RaceIcon } from "../components/race-icon";
import { SiteHeader } from "../components/site-shell";
import { getRepository } from "../lib/repository";
import { formatTime } from "../lib/query";
const raceLabels = [
  {
    id: "izumo",
    name: "出云",
    caption: "出雲全日本大学選抜駅伝競走",
    number: "01",
  },
  {
    id: "all-japan",
    name: "全日本",
    caption: "全日本大学駅伝対校選手権大会",
    number: "02",
  },
  {
    id: "hakone",
    name: "箱根",
    caption: "東京箱根間往復大学駅伝競走",
    number: "03",
  },
];
export default async function Home() {
  const db = await getRepository().catalog();
  const latest = [...db.editions]
    .sort((a, b) => b.date.localeCompare(a.date))
    .slice(0, 4);
  const trackCount = ordinaryResultsStore.results.filter(
    r => r.surface === "track" && r.status === "finished",
  ).length;
  const stats = [
    ["位选手", db.athletes.length],
    ["条驿传记录", db.results.length],
    ["条场地成绩", trackCount],
  ] as const;
  return (
    <>
      <SiteHeader />
      <main id="hakone-home" className="site-width">
        <section className="coverage" aria-label="数据库收录范围" id="data-coverage">
          <p>目前已统计</p>
          <dl>
            {stats.map(([label, count]) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd>{count.toLocaleString("en-US")}</dd>
              </div>
            ))}
          </dl>
        </section>
        <section className="hakone-hero" aria-label="第103回箱根驿传">
          <div className="hero-copy">
            <p><b>HAKONE 2027</b> 第 103 回</p>
            <h1>箱根驿传</h1>
            <div><b>01.02</b> 往路 <span /> <b>01.03</b> 复路</div>
            <a href="https://www.kgrr.org/competition/?id=148" target="_blank" rel="noreferrer">
              12.29 区间报名 ↗
            </a>
          </div>
        </section>
        <nav className="home-shortcuts" aria-label="箱根专题">
          <Link href="/compare" prefetch={false}><RaceIcon name="chart" />大学实力对比 <small>20 校</small></Link>
          <Link href="/compare/athletes" prefetch={false}><RaceIcon name="runners" />选手对比 <small>生涯轨迹</small></Link>
          <Link href="/compare/sections/5"><RaceIcon name="medal" />区间百杰 <small>24 区间</small></Link>
          <Link href="/compare/lineup" prefetch={false}><RaceIcon name="jersey" />模拟布阵 <small>16 选 10</small></Link>
        </nav>
        <HakoneDashboard>
          <SeasonSpotlight />
        </HakoneDashboard>
        <RaceBulletin />
        <SeasonBoard schools={seasonSchools(db, ordinaryResultsStore.results)} />
        <section className="archive-section" aria-labelledby="races">
          <h2 id="races" className="section-heading">
            三大驿传 <small>THE BIG THREE</small>
          </h2>
          <div className="grid gap-4 md:grid-cols-3">
            {raceLabels.map((r) => {
              const editions = db.editions
                .filter((e) => e.raceId === r.id)
                .sort((a, b) => b.date.localeCompare(a.date));
              const current = editions[0];
              return (
                <Link
                  key={r.id}
                  href={`/races/${r.id}`}
                  aria-label={`${r.name}赛事入口`}
                  className="home-race"
                >
                  <div className="flex justify-between">
                    <span className="eyebrow">RACE ARCHIVE / {r.number}</span>
                    <span className="text-xs text-[var(--muted)]">
                      {editions.length} 届收录
                    </span>
                  </div>
                  <h3>
                    {r.name}{r.id === "all-japan" ? "大学" : ""}驿传
                  </h3>
                  <p className="mt-2">{r.caption}</p>
                  <div className="mt-7 flex justify-between border-t border-[var(--line)] pt-4 text-xs">
                    <span>
                      {
                        db.sections.filter((s) => s.editionId === current?.id)
                          .length
                      }{" "}
                      区间 · {current?.distanceKm ?? "—"} km
                    </span>
                    <span>赛事档案 ↗</span>
                  </div>
                </Link>
              );
            })}
          </div>
        </section>
        <section className="archive-section" aria-labelledby="recent">
          <h2 id="recent" className="section-heading">
            最近收录的比赛 <small>EDITION INDEX</small>
          </h2>
          <div className="table-scroll">
            <table className="archive-table">
              <thead>
                <tr>
                  <th>比赛日期</th>
                  <th>赛事 / 届次</th>
                  <th>优胜大学</th>
                  <th>官方总成绩</th>
                  <th>
                    <span className="sr-only">入口</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {latest.map((e) => {
                  const winner = db.entries.find(
                    (entry) =>
                      entry.editionId === e.id &&
                      entry.finalRank === 1 &&
                      entry.status === "finished",
                  );
                  const university = db.universities.find(
                    (u) => u.id === winner?.universityId,
                  );
                  return (
                    <tr key={e.id}>
                      <td className="numeric text-[var(--muted)]">{e.date}</td>
                      <td>
                        <Link
                          className="archive-link"
                          href={`/editions/${e.id}`}
                        >
                          {db.races.find((r) => r.id === e.raceId)?.name} · 第{" "}
                          {e.number} 届
                        </Link>
                      </td>
                      <td>
                        {university ? (
                          <Link
                            className="archive-link"
                            href={`/universities/${university.id}`}
                          >
                            {university.name}
                          </Link>
                        ) : (
                          "—"
                        )}
                      </td>
                      <td className="time">
                        {formatTime(winner?.totalTimeSeconds ?? null)}
                      </td>
                      <td>
                        <Link
                          aria-label={`${e.year} 第${e.number}届成绩`}
                          href={`/editions/${e.id}`}
                        >
                          成绩 ↗
                        </Link>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      </main>
    </>
  );
}
