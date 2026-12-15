import { registry } from "../data/index";
import { officialProfile, officialRosterFact, officialRosterRole } from "../lib/roster-registry";
import { OrdinaryPerformances } from "./ordinary-performances";
import { athletePerformances } from "../lib/performance-results";
import meetData from "../data/performances/meet-specifications.json";
import Link from "next/link";
import type { Source } from "../lib/model";
import type { AthleteArchive } from "../lib/profiles";
import { yearRange } from "../lib/profiles";
import { formatTime, queryHref } from "../lib/query";
import { formatPersonalBest, personalBestStatus, type PersonalBestEvent } from "../lib/athlete-facts";
import { ResultBadges } from "./result-badges";

export function ProfileSources({ sources }: { sources: Source[] }) {
  return (
    <details className="source-note mt-10" aria-label="档案资料来源">
      <summary className="cursor-pointer font-bold">
        资料来源与核验说明 · {sources.length} 项
      </summary>
      <p className="mt-3">
        本页仅展示已收录资料；缺失的个人资料与 PB 不根据驿传成绩推算。
      </p>
      <ul className="mt-4 space-y-4">
        {sources.map((source) => (
          <li key={source.id}>
            <a className="archive-link font-medium" href={source.url}>
              {source.title} ↗
            </a>
            <p>{source.coverage}</p>
            <p>
              {source.locator} · 采集于{" "}
              <time dateTime={source.collectedAt}>
                {source.collectedAt.slice(0, 10)}
              </time>
            </p>
            {source.revision && <p>采用版本：{source.revision}</p>}
          </li>
        ))}
      </ul>
    </details>
  );
}

export function AthleteProfile({ profile }: { profile: AthleteArchive }) {
  const { athlete } = profile;
  const results = athletePerformances(athlete.id);
  const schoolIds = new Set(results.filter(r => r.status === "finished" && r.timeMilliseconds > 0)
    .map(r => r.universityId));
  const schools = registry.universities.filter(u => schoolIds.has(u.id));
  const official = officialProfile(athlete.id);
  const role = officialRosterRole(athlete.id);
  const reading = officialRosterFact(athlete.id, "reading");
  const grade = officialRosterFact(athlete.id, "grade");
  const highSchool = officialRosterFact(athlete.id, "high_school");
  const officialBirthDate = officialRosterFact(athlete.id, "birth_date");
  const hometown = officialRosterFact(athlete.id, "prefecture");
  const pbEvents: { id: PersonalBestEvent; label: string }[] = [
    { id: "5000m", label: "5000m" },
    { id: "10000m", label: "10000m" },
    { id: "half-marathon", label: "半程马拉松" },
  ];
  return (
    <>
      <header className="archive-header">
        <div className="flex flex-wrap items-start justify-between gap-6">
          <div>
            <p className="eyebrow">ATHLETE ARCHIVE / 選手名鑑</p>
            <h1 className="archive-title" lang="ja">
              {athlete.name}
            </h1>
            <p className="archive-lead">
              大学长距离选手档案 · 参赛记录按赛事整理
            </p>
          </div>
          <Link
            className="archive-link mt-2 text-sm font-semibold"
            href={queryHref("/results", { athlete: athlete.id })}
          >
            高级检索 ↗
          </Link>
        </div>
        <dl className="metric-grid mt-7">
          <div className="metric">
            <dt>已收录出场</dt>
            <dd>
              {profile.starts}
              <span className="ml-2 text-sm font-normal">次</span>
            </dd>
          </div>
          <div className="metric">
            <dt>参赛赛季</dt>
            <dd>
              {profile.seasons.length}
              <span className="ml-2 text-sm font-normal">个</span>
            </dd>
          </div>
          <div className="metric">
            <dt>收录赛季范围</dt>
            <dd className="!text-xl">{yearRange(profile.seasons)}</dd>
          </div>
        </dl>
      </header>
      <section className="archive-section" aria-labelledby="athlete-facts">
        <h2 id="athlete-facts" className="section-heading">
          基本档案{" "}
          <span className="text-xs font-normal tracking-wider text-[var(--muted)]">
            PROFILE
          </span>
        </h2>
        {profile.needsReview && (
          <p role="status" className="source-note mb-5">
            此档案存在待核验的身份或姓名信息，尚未与候选历史档案合并。
          </p>
        )}
        <dl className="profile-facts">
          <div>
            <dt>日文姓名</dt>
            <dd lang="ja">{athlete.name}</dd>
          </div>
          {reading && <div>
            <dt>姓名假名</dt><dd lang="ja"><a className="archive-link" href={reading.source_url}>{reading.raw}</a></dd>
          </div>}
          <div>
            <dt>出生日期</dt>
            <dd>{profile.supplement?.birthDate?.value ?? athlete.birthDate ?? (officialBirthDate ? <a className="archive-link" href={officialBirthDate.source_url}>{officialBirthDate.raw}</a> : "尚未收录")}</dd>
          </div>
          <div>
            <dt>出身高中</dt>
            <dd>{profile.supplement?.highSchool?.value ?? (highSchool ? <a className="archive-link" href={highSchool.source_url}>{highSchool.raw}</a> : "尚未收录")}</dd>
          </div>
          {hometown && <div>
            <dt>出身地</dt><dd><a className="archive-link" href={hometown.source_url}>{hometown.raw}</a></dd>
          </div>}
          {grade && <div>
            <dt>名册观测年级</dt><dd><a className="archive-link" href={grade.source_url}>{grade.raw}</a> · {grade.season ? `${grade.season} 年度` : grade.date}</dd>
          </div>}
          <div>
            <dt>当前所属大学</dt>
            <dd>尚未收录</dd>
          </div>
          <div className="profile-facts-wide">
            <dt>当前实业团 / 毕业后队伍</dt>
            <dd>尚未收录</dd>
          </div>
          {schools.length > 0 && (
            <div className="profile-facts-wide">
              <dt>普通比赛所属大学 · 比赛当日</dt>
              <dd>
                <ul className="space-y-2">
                  {schools.map(u => (
                    <li key={u.id}>
                      <Link className="archive-link" href={`/universities/${u.id}`} lang="ja">
                        {u.name}
                      </Link>
                    </li>
                  ))}
                </ul>
              </dd>
            </div>
          )}
          <div className="profile-facts-wide">
            <dt>大学经历 · 已收录驿传参赛关系</dt>
            <dd>
              {profile.universities.length ? (
                <ul className="space-y-2">
                  {profile.universities.map(({ university, years }) => (
                    <li
                      key={university.id}
                      className="flex flex-wrap items-baseline gap-x-4 gap-y-1"
                    >
                      <Link
                        className="archive-link"
                        href={`/universities/${university.id}`}
                        lang="ja"
                      >
                        {university.name}
                      </Link>
                      <span className="text-sm font-normal text-[var(--muted)]">
                        {yearRange(years)} 年有参赛记录
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                "尚未收录"
              )}
            </dd>
          </div>
        </dl>
        <p className="mt-5 text-xs leading-6 text-[var(--muted)]">
          普通比赛所属取自成绩单，驿传参赛关系按当届记录整理。两者均不代表完整在学期间或当前所属。
        </p>
      </section>
      {role?.status === "ROLE_UNCONFIRMED" && <p className="source-note">
        官方名册标注为 <a className="archive-link" href={role.evidence.source_url}>{role.evidence.raw}</a>，运动员角色待确认。
      </p>}
      {profile.rosterAffiliations.length > 0 && (
        <section className="archive-section">
          <h2 className="section-heading">官方大学名册身份</h2>
          <ul>
            {profile.rosterAffiliations.map(e => (
              <li key={e.sourceId}>
                <Link className="archive-link" href={`/universities/${e.university.id}`}>{e.university.name}</Link>
                {" · "}
                <a className="archive-link" href={e.sourceUrl}>
                  {e.sourceId.startsWith("roster-hakone103-qualifier-") ? "箱根驿传预选赛官方报名资料" : "官方长距离队员名册"} ↗
                </a>
                {" · "}{e.season ?? "年度未标注"} · 采集 {e.retrievedAt}
              </li>
            ))}
          </ul>
          <p className="text-xs text-[var(--muted)]">大学归属以来源所载日期或年度为准。历史名册不代表当前在校状态。</p>
        </section>
      )}
      {official && official.marks.some(mark => ["1500m", "3000m", "5000m", "10000m", "half"].includes(mark.field)) && (
        <section className="archive-section" aria-label="大学公开成绩">
          <h2 className="section-heading">大学公开成绩</h2>
          <p className="source-note">来源为官方名册或选手介绍，保留原始口径，独立于已核验个人最佳与数据库已知最佳。</p>
          <ul className="grid gap-3 sm:grid-cols-2">
            {official.marks.filter(mark => ["1500m", "3000m", "5000m", "10000m", "half"].includes(mark.field)).map(mark => (
              <li key={`${mark.field}-${mark.source_url}-${mark.locator}`}>
                <a className="archive-link" href={mark.source_url}>{mark.field === "half" ? "半马" : mark.field}</a> · {String(mark.raw)}
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="archive-section" aria-labelledby="athlete-pb">
        <div className="mb-5 flex flex-wrap items-baseline justify-between gap-3">
          <h2 id="athlete-pb" className="section-heading !mb-0">
            个人最佳{" "}
            <span className="text-xs font-normal tracking-wider text-[var(--muted)]">
              PERSONAL BEST
            </span>
          </h2>
          <p className="text-xs text-[var(--muted)]">
            独立项目成绩 · 不以驿传区间用时推算
          </p>
        </div>
        <div className="grid grid-cols-1 divide-y divide-[var(--line)] border-y border-[var(--line)] sm:grid-cols-3 sm:divide-x sm:divide-y-0">
          {pbEvents.map((event) => {
            const pb = profile.supplement?.personalBests.find((item) => item.event === event.id);
            const source = pb && profile.sources.find((item) => item.id === pb.sourceId);
            const status = personalBestStatus(profile.supplement, event.id);
            return (
              <div key={event.id} className="min-w-0 px-3 py-5 first:pl-0 sm:px-5">
                <h3 className="text-sm font-semibold">{event.label}</h3>
                <p
                  className="mt-2 font-mono text-2xl tabular-nums sm:text-3xl"
                  aria-label={
                    pb
                      ? `${event.label} 个人最佳 ${formatPersonalBest(pb)}${pb.indoor ? "（室内）" : ""}`
                      : status === "verified-absent"
                        ? `${event.label} 暂无正式成绩`
                        : `${event.label} 成绩尚未收录`
                  }
                >
                  {pb ? formatPersonalBest(pb) : "—"}
                  {pb?.indoor && (
                    <span className="ml-2 rounded-sm border border-[var(--line)] px-1 py-0.5 align-middle font-sans text-[10px] font-normal text-[var(--muted)]">
                      室内
                    </span>
                  )}
                </p>
                {pb ? (
                  <>
                    <p className="mt-2 text-xs text-[var(--muted)]">
                      <time dateTime={pb.achievedOn}>{pb.achievedOn}</time>
                    </p>
                    <p className="mt-1 break-words text-xs text-[var(--muted)]">{pb.meet}</p>
                    {source && (
                      <a className="archive-link mt-2 inline-block text-xs" href={source.url}>
                        成绩来源 ↗
                      </a>
                    )}
                  </>
                ) : status === "verified-absent" ? (
                  <p className="mt-2 text-xs text-[var(--muted)]">暂无正式成绩</p>
                ) : (
                  <p className="mt-2 text-xs text-[var(--muted)]">尚未收录</p>
                )}
              </div>
            );
          })}
        </div>
        <p className="mt-3 text-xs text-[var(--muted)]">
          仅展示已核实的独立项目成绩，不使用驿传区间用时推算；「尚未收录」表示尚未找到可核实资料，「暂无正式成绩」表示已确认没有正式成绩。
        </p>
      </section>
      <section className="archive-section" aria-labelledby="athlete-history">
        <h2 id="athlete-history" className="section-heading">
          三大驿传战绩{" "}
          <span className="text-xs font-normal tracking-wider text-[var(--muted)]">
            RACE HISTORY
          </span>
        </h2>
        <div className="space-y-8">
          {profile.groups.map(({ race, rows }) => (
            <section key={race.id} aria-labelledby={`history-${race.id}`}>
              <div className="mb-3 flex items-baseline justify-between gap-4 border-l-2 border-[var(--brand)] pl-3">
                <h3 id={`history-${race.id}`} className="text-lg font-bold">
                  <Link
                    className="archive-link"
                    href={`/races/${race.id}`}
                    lang="ja"
                  >
                    {race.name}
                  </Link>
                </h3>
                <span className="shrink-0 text-xs text-[var(--muted)]">
                  {rows.length} 次出场
                </span>
              </div>
              {!rows.length ? (
                <p role="status" className="empty-state">
                  暂无已收录的参赛记录。
                </p>
              ) : (
                <div className="table-scroll">
                  <table className="archive-table w-full">
                    <caption className="sr-only">
                      {athlete.name} · {race.name}参赛记录
                    </caption>
                    <thead>
                      <tr>
                        <th scope="col">届次</th>
                        <th scope="col">年份</th>
                        <th scope="col">区间</th>
                        <th scope="col" className="text-right">
                          距离
                        </th>
                        {profile.showTeams && <th scope="col">当届代表队伍</th>}
                        <th scope="col" className="text-right">
                          区间顺位
                        </th>
                        <th scope="col" className="text-right">
                          区间成绩
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {rows.map((row) => (
                        <tr key={row.id} data-result-id={row.id}>
                          <td>
                            <Link
                              className="archive-link whitespace-nowrap"
                              href={`/editions/${row.edition.id}`}
                            >
                              第 {row.edition.number} 回
                            </Link>
                          </td>
                          <td className="font-mono tabular-nums">
                            {row.edition.year}
                          </td>
                          <td>
                            <Link
                              className="archive-link whitespace-nowrap"
                              href={queryHref(`/editions/${row.edition.id}`, {
                                section: String(row.section.number),
                              })}
                            >
                              {row.section.number}区
                            </Link>
                          </td>
                          <td className="text-right font-mono tabular-nums whitespace-nowrap">
                            {row.section.distanceKm === null
                              ? "—"
                              : `${row.section.distanceKm} km`}
                          </td>
                          {profile.showTeams && (
                            <td>
                              <Link
                                className="archive-link whitespace-nowrap"
                                href={
                                  row.entry.universityId
                                    ? `/universities/${row.entry.universityId}`
                                    : `/teams/${row.team.id}`
                                }
                                lang="ja"
                              >
                                {row.team.name}
                              </Link>
                              {row.team.kind !== "university" && (
                                <span className="ml-2 text-xs text-[var(--muted)]">
                                  选拔队
                                </span>
                              )}
                            </td>
                          )}
                          <td className="text-right font-mono tabular-nums">
                            {row.rank ?? "—"}
                          </td>
                          <td className="text-right">
                            <div className="flex flex-wrap items-center justify-end gap-2">
                              <span className="font-mono font-semibold tabular-nums">
                                {formatTime(row.timeSeconds)}
                              </span>
                              <ResultBadges resultId={row.id} />
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          ))}
        </div>
      </section>
      <OrdinaryPerformances rows={results} meets={meetData.meets} />
      <ProfileSources sources={profile.sources} />
    </>
  );
}
