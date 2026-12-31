import { cache } from "react";
import { registry } from "../data/index";
import { officialRosterFact, officialRosterRole } from "../lib/roster-registry";
import { OrdinaryPerformances } from "./ordinary-performances";
import { athletePerformances } from "../lib/performance-results";
import { corporatePerformances, corporateTeams } from "../lib/corporate-results";
import { finishDate, validMark, type Performance } from "../lib/best-performances";
import meetData from "../data/performances/meet-specifications.json";
import Link from "next/link";
import type { Source } from "../lib/model";
import type { AthleteArchive } from "../lib/profiles";
import { yearRange } from "../lib/profiles";
import { formatTime, queryHref } from "../lib/query";
import { profileBests, type ProfileMark } from "../lib/profile-bests";
import { fasterRecordedFinish, performanceBests, seasonYear, type RecordedFinish } from "../lib/performance-bests";
import { BestPanel } from "./best-panel";
import { ResultBadges } from "./result-badges";

export function ProfileSources({
  sources,
  roster = [],
}: {
  sources: Source[];
  roster?: AthleteArchive["rosterAffiliations"];
}) {
  return (
    <details className="source-note mt-10" aria-label="档案资料来源">
      <summary className="cursor-pointer font-bold">
        资料来源
      </summary>
      <ul className="mt-4 space-y-4">
        {roster.map(({ university, sourceId, sourceUrl }) => (
          <li key={sourceId}>
            <a className="archive-link" href={sourceUrl}>
              {university.name} · {sourceId.startsWith("roster-hakone103-qualifier-")
                ? "箱根驿传预选赛官方报名资料" : "官方长距离队员名册"} ↗
            </a>
          </li>
        ))}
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

const markLabels = {
  verified: "已核实 PB",
  official: "官方声明 PB",
  recorded: "数据库已知最佳（非 PB）",
};

function MarkEvidence({ mark }: { mark: ProfileMark }) {
  return (
    <>
      <p>赛事 {mark.meet ?? "未注明"}</p>
      {mark.achievedOn && <p>比赛日期 <time dateTime={mark.achievedOn}>{mark.achievedOn}</time></p>}
      {mark.kind === "official" && mark.asOf && <p>资料日期 <time dateTime={mark.asOf}>{mark.asOf}</time></p>}
      {mark.observedOn && <p>采集日期 <time dateTime={mark.observedOn}>{mark.observedOn}</time></p>}
      <p>来源 <a className="archive-link" href={mark.url}>{mark.source} ↗</a></p>
      {mark.resultUrl && <a className="archive-link" href={mark.resultUrl}>正式赛果 ↗</a>}
      <p>原文定位 {mark.locator}</p>
    </>
  );
}

function MarkDetails({ label, mark, indoor, recorded }: {
  label: string;
  mark: ProfileMark;
  indoor?: boolean;
  recorded?: RecordedFinish;
}) {
  const faster = recorded ?? mark.faster;
  return (
    <details className="pb-mark">
      <summary>
        <span className="sr-only">{label} 成绩详情</span>
        <span className="pb-time">{faster?.time ?? mark.time}</span>
        <span>
          {faster && (
            <span className="block font-semibold text-[var(--gold)]">
              本站更快完赛
              {recorded?.spec === "unknown" && <span className="block">场地未标</span>}
            </span>
          )}
          {indoor && <span className="pb-indoor">室内</span>}
          {markLabels[mark.kind]}
          {faster && <span className="whitespace-nowrap"> {mark.time}</span>}
        </span>
      </summary>
      <div className="pb-evidence">
        {recorded && (
          <div className="mb-3 border-b border-[var(--line)] pb-3">
            <p><a className="archive-link font-semibold" href={recorded.url}>{recorded.time} · 完赛来源 ↗</a>（未核为 PB）</p>
            <p>{finishDate(recorded)} · <span lang="ja">{recorded.meet}</span>{recorded.heat != null && " · " + recorded.heat + "组"}</p>
            <p>原文定位 {recorded.locator}</p>
          </div>
        )}
        {mark.faster && (
          <div className="mb-3 border-b border-[var(--line)] pb-3">
            <p className="font-semibold text-[var(--gold)]">新增更快成绩 · 待核实 PB　{mark.faster.time}</p>
            <MarkEvidence mark={mark.faster} />
          </div>
        )}
        {faster && <p className="font-semibold">{markLabels[mark.kind]} {mark.time}</p>}
        <MarkEvidence mark={mark} />
        {mark.earlier && <p>此前核实 <a className="archive-link" href={mark.earlier.url}>{mark.earlier.time} ↗</a></p>}
      </div>
    </details>
  );
}

// One Japan-local cutoff per server request, including renders across midnight.
const japaneseDay = cache(() => new Date(Date.now() + 9 * 3_600_000).toISOString().slice(0, 10));

function PersonalBests({ profile, results }: {
  profile: AthleteArchive;
  results: Performance[];
}) {
  const slots = profileBests(profile);
  const today = japaneseDay();
  const held = profile.needsReview || officialRosterRole(profile.athlete.id)?.status === "ROLE_UNCONFIRMED";
  const stats = held ? [] : performanceBests(profile.athlete.id, results, meetData.meets, today, slots);
  const rows = slots.map(({ event, label, best, indoor, absent }) => {
    const missing = absent ? "暂无正式成绩" : "尚未收录";
    const series = stats.filter(item => item.event === event);
    return {
      event, label, series,
      pb: (
        <>
          {best && <MarkDetails label={label} mark={best} recorded={fasterRecordedFinish(best, series)} />}
          {indoor && <MarkDetails label={label} mark={indoor} indoor recorded={fasterRecordedFinish(indoor, series)} />}
          {!best && !indoor && (
            <span className="pb-time" role="group" title={missing} aria-label={label + " " + missing}>—</span>
          )}
        </>
      ),
    };
  });
  return <BestPanel key={profile.athlete.id} rows={rows} season={seasonYear(today)} hasCorporate={results.some(r => !r.universityId)} />;
}

export function AthleteProfile({ profile }: { profile: AthleteArchive }) {
  const { athlete, rosterAffiliations, universities, supplement } = profile;
  const results = athletePerformances(athlete.id);
  const hasHistoricalStarts = profile.groups.some(({ rows }) =>
    rows.some(({ edition }) => edition.historical),
  );
  const schoolIds = new Set([
    ...rosterAffiliations.map(entry => entry.university.id),
    ...universities.map(entry => entry.university.id),
    ...results.filter(r => r.status === "finished" && r.timeMilliseconds > 0).map(r => r.universityId),
  ]);
  const schools = registry.universities.filter(u => schoolIds.has(u.id));
  // Earlier institutions can exist only in the historical catalog.
  for (const { university } of universities) {
    if (!schools.some(school => school.id === university.id)) schools.push(university);
  }
  const role = officialRosterRole(athlete.id);
  const corporateRows = profile.needsReview || role ? [] : corporatePerformances(athlete.id);
  const individual = [...results, ...corporateRows];
  const hasRelay = profile.starts > 0;
  const finishes = hasRelay ? [] : individual.filter(r =>
    r.status === "finished" && validMark(r) && (r.dateEnd ?? r.date) <= japaneseDay());
  const seasons = hasRelay ? profile.seasons : [...new Set(finishes.flatMap(r =>
    r.dateEnd && seasonYear(r.dateEnd) !== seasonYear(r.date) ? [] : [seasonYear(r.date)]))];
  const employers = corporateRows.length ? corporateTeams(athlete.id) : [];
  const fact = (field: string) => {
    const item = officialRosterFact(athlete.id, field);
    return item ? <a className="archive-link" href={item.source_url}>{item.raw}</a> : null;
  };
  const hometown = fact("prefecture");

  return (
    <>
      <header className="archive-header athlete-hero">
        <Link className="eyebrow" href="/athletes">← 选手档案</Link>
        <div className="athlete-title-row">
          <h1 className="archive-title" lang="ja">{athlete.name}</h1>
          {hasRelay ? (
            <Link className="athlete-search" href={queryHref("/results", { athlete: athlete.id })}>
              驿传检索 ↗
            </Link>
          ) : individual.length > 0 && (
            <a className="athlete-search" href="#ordinary-results">赛事经历 ↓</a>
          )}
        </div>
        <dl className="athlete-stats">
          <div><dt>{hasRelay ? "驿传出场" : "个人完赛"}</dt><dd>{hasRelay ? profile.starts : finishes.length}</dd></div>
          <div><dt>{hasRelay ? "驿传赛季" : "参赛赛季"}</dt><dd>{seasons.length}</dd></div>
          <div><dt>赛季范围</dt><dd>{seasons.length ? yearRange(seasons) : "—"}</dd></div>
        </dl>
      </header>
      <section className="archive-section" aria-labelledby="athlete-facts">
        <h2 id="athlete-facts" className="section-heading">基本档案</h2>
        {profile.needsReview && <p role="status" className="source-note mb-4">选手身份待核验</p>}
        {role?.status === "ROLE_UNCONFIRMED" && (
          <p className="source-note mb-4">
            运动员角色待确认 · <a className="archive-link" href={role.evidence.source_url}>{role.evidence.raw}</a>
          </p>
        )}
        <dl className="profile-facts athlete-facts">
          <div><dt>日文姓名</dt><dd lang="ja">{athlete.name}</dd></div>
          <div><dt>年级</dt><dd>{fact("grade") ?? "—"}</dd></div>
          <div>
            <dt>大学</dt>
            <dd className="flex flex-wrap gap-x-4 gap-y-1">
              {schools.length ? schools.map(u => (
                <Link key={u.id} className="archive-link" href={`/universities/${u.id}`} lang="ja">
                  {u.name}
                </Link>
              )) : "—"}
            </dd>
          </div>
          <div><dt>实业团</dt><dd>{fact("employer") ?? (employers.join("、") || "—")}</dd></div>
          <div><dt>出生日期</dt><dd>{supplement?.birthDate?.value ?? athlete.birthDate ?? fact("birth_date") ?? "—"}</dd></div>
          <div><dt>出身高中</dt><dd>{supplement?.highSchool?.value ?? fact("high_school") ?? "—"}</dd></div>
          {hometown && <div><dt>出身地</dt><dd>{hometown}</dd></div>}
        </dl>
      </section>
      <PersonalBests profile={profile} results={individual} />
      <section className="archive-section" aria-labelledby="athlete-history">
        <h2 id="athlete-history" className="section-heading">
          三大驿传战绩
        </h2>
        {hasHistoricalStarts && (
          <p className="source-note mb-4">
            历史档案只统计本站已收录的出场。点击区间可查看当届原始成绩与来源。
          </p>
        )}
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
                        {(profile.showTeams || hasHistoricalStarts) && <th scope="col">当届代表队伍</th>}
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
                            {row.edition.historical && (
                              <span className="ml-2 text-xs text-[var(--muted)]">历史档案</span>
                            )}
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
                          {(profile.showTeams || hasHistoricalStarts) && (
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
                              {hasHistoricalStarts && row.grade && (
                                <span className="ml-2 text-xs text-[var(--muted)]">{row.grade}年</span>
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
                              {row.edition.historical && row.status === "reference" && (
                                <span className="text-xs text-[var(--muted)]">参考成绩</span>
                              )}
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
      <OrdinaryPerformances key={athlete.id} rows={results} corporateRows={corporateRows} meets={meetData.meets} />
      <ProfileSources sources={profile.sources} roster={rosterAffiliations} />
    </>
  );
}
