import Link from "next/link";
import { getRepository } from "../lib/repository";
import {
  formatTime,
  parseFilters,
  queryHref,
  switchView,
  type QueryParams,
  type Filters,
  type SortKey,
} from "../lib/query";
import { Empty, Sources } from "./database";
import { ResultBadges } from "./result-badges";
import { raceMetadata } from "../lib/race-profile";
import { SectionBoard } from "./section-board";
import { sectionLeaders } from "../lib/section-leaders";

const seasonLabel = (year: number) => `${year}–${String(year + 1).slice(-2)}`;

export async function Results({
  params,
  path = "/results",
  scope = {},
}: {
  params: QueryParams;
  path?: string;
  scope?: Partial<Filters>;
}) {
  const filters = {
    ...parseFilters(params),
    ...scope,
    ...(params.display === "editions" ? { display: "editions" } : {}),
  };
  const repository = getRepository();
  const catalog = await repository.catalog();
  // Edition links are precise bookmarks. When editing one, expose the race
  // and calendar year instead of silently submitting a second year constraint.
  const linked = catalog.editions.find((e) => e.id === filters.edition);
  const fields = {
    ...filters,
    race: filters.race || linked?.raceId || "",
    year: filters.year || String(linked?.year ?? ""),
  };
  const givenYear = catalog.editions.find((e) =>
    e.raceId === fields.race && String(e.year) === fields.year,
  );
  const conflictingSeason = givenYear && filters.season &&
    String(givenYear.seasonYear) !== filters.season;
  const conflictingEdition = filters.edition && (!linked ||
    linked.raceId !== fields.race || String(linked.year) !== fields.year);
  const labels: [SortKey, string][] = [
    ["section", "区间"],
    ["rank", "区间顺位"],
    ["university", "大学名称"],
    ["athlete", "选手"],
    ["time", "成绩"],
  ];
  const sortOptions: [SortKey, string][] = [
    ["default", "视图默认排序"],
    ...labels,
    ["finalRank", "大学综合排名"],
    // Older bookmarks can still specify these keys; the view keeps editions grouped.
    ...(filters.sort === "race" || filters.sort === "year"
      ? [[filters.sort, "按届次分组"] as [SortKey, string]]
      : []),
  ];
  const athlete = filters.athlete
    ? catalog.athletes.find((a) => a.id === filters.athlete)
    : undefined;
  const conditions = [
    filters.season && `赛季：${filters.season}`,
    filters.team &&
      `队伍：${catalog.teams.find((t) => t.id === filters.team)?.name ?? filters.team}`,
    filters.race &&
      `赛事：${catalog.races.find((r) => r.id === filters.race)?.name ?? filters.race}`,
    filters.year && `年份：${filters.year}`,
    filters.edition &&
      `届次：${catalog.editions.find((e) => e.id === filters.edition)?.number ?? filters.edition}`,
    filters.university &&
      `大学：${catalog.universities.find((u) => u.id === filters.university)?.name ?? filters.university}`,
    filters.section && `区间：${filters.section}区`,
    filters.athlete && `选手：${athlete?.name ?? filters.athlete}`,
    filters.q && `姓名包含：${filters.q}`,
  ].filter(Boolean);
  // The GET form always submits sorting and pagination, even for an explicit
  // all-results search. A view tab alone is not a search.
  const requested =
    conditions.length > 0 || Boolean(params.sort || params.pageSize || params.page);
  const isTeamPage = Boolean(scope.team);
  const crossYear = !isTeamPage && filters.race && /^[1-9]\d*$/.test(filters.section)
    && !filters.season && !filters.year && !filters.edition && !filters.team
    && !filters.university && !filters.athlete && !filters.q;
  const mode = params.display === "results" ? "results" : "athletes";
  const ranking = crossYear
    ? sectionLeaders(catalog, filters.race, Number(filters.section), mode)
    : null;
  // A page number or an explicit sort can also come from an older paginated URL.
  const board = filters.view === "section" && filters.sort === "default"
    && !filters.display && !params.page ? ranking : null;
  const result = requested && !board ? await repository.search(filters) : null;
  const rows = result?.rows ?? [];
  const pageGroups = [
    ...new Map(rows.map((row) => [row.edition.id, row.edition])).values(),
  ].map((edition) => ({
    edition,
    rows: rows.filter((row) => row.edition.id === edition.id),
  }));
  const select = (
    name: keyof Filters,
    label: string,
    options: { id: string; name: string }[],
  ) =>
    !scope[name] && (
      <label className="grid gap-2 text-sm" key={name}>
        {label}
        <select
          name={name}
          defaultValue={String(fields[name])}
          className="min-w-0 border border-[var(--line)] bg-[var(--surface)] p-2"
        >
          <option value="">全部</option>
          {fields[name] &&
            !options.some((o) => o.id === String(fields[name])) && (
              <option value={String(fields[name])}>
                未收录：{fields[name]}
              </option>
            )}
          {options.map((option) => (
            <option key={option.id} value={option.id}>
              {option.name}
            </option>
          ))}
        </select>
      </label>
    );
  const controls = (
    <>
      <nav aria-label="成绩视图" className="view-tabs">
        {(
          [
            ["section", "区间视图"],
            ["university", "大学视图"],
          ] as const
        ).map(([view, label]) => (
          <Link
            key={view}
            aria-current={!board && filters.view === view ? "page" : undefined}
            href={queryHref(
              path,
              requested ? {
                ...switchView(filters, view),
                ...(ranking ? { display: "editions" } : {}),
              } : { view },
            )}
          >
            {label}
          </Link>
        ))}
        {ranking && (
          <Link aria-current={board ? "page" : undefined}
            href={queryHref(path, { race: filters.race, section: filters.section })}>
            区间历代 100 杰
          </Link>
        )}
      </nav>
      <form
        key={JSON.stringify(filters)}
        action={isTeamPage ? path : path + "#matches"}
        method="get"
        className="filter-panel"
      >
        <input type="hidden" name="view" value={filters.view} />
        {board && mode === "results" && <input type="hidden" name="display" value="results" />}
        {ranking && !board && <input type="hidden" name="display" value="editions" />}
        {Object.entries(scope).map(([key, value]) => (
          <input key={key} type="hidden" name={key} value={String(value)} />
        ))}
        {select("race", "赛事", catalog.races)}
        {select(
          "year",
          "年份",
          [...new Set(catalog.editions.map((e) => e.year))].sort((a, b) => b - a).map((year) => ({
            id: String(year),
            name: `${year} 年`,
          })),
        )}
        {select(
          "season",
          "赛季",
          [...new Set(catalog.editions.map((e) => e.seasonYear))].sort((a, b) => b - a).map(
            (year) => ({ id: String(year), name: seasonLabel(year) }),
          ),
        )}
        {select(
          "section",
          "区间",
          [...new Set(catalog.sections.map((s) => s.number))]
            .sort((a, b) => a - b)
            .map((n) => ({ id: String(n), name: `${n}区` })),
        )}
        {select("team", "队伍（含选拔队）", catalog.teams)}
        {select("university", "大学", catalog.universities)}
        {filters.athlete && select("athlete", "指定选手", athlete ? [athlete] : [])}
        <label className="grid gap-2 text-sm">
          选手姓名
          <input
            name="q"
            defaultValue={filters.q}
            maxLength={100}
            placeholder="支持部分姓名"
            className="min-w-0 border border-[var(--line)] bg-[var(--surface)] p-2"
          />
        </label>
        {!board && <label className="grid gap-2 text-sm">
          排序
          <select
            name="sort"
            defaultValue={filters.sort}
            className="border border-[var(--line)] bg-[var(--surface)] p-2"
          >
            {sortOptions.map(([key, label]) => (
              <option key={key} value={key}>
                {label}
              </option>
            ))}
          </select>
        </label>}
        {!board && <label className="grid gap-2 text-sm">
          方向（仅手动排序）
          <select
            name="direction"
            defaultValue={filters.direction}
            className="border border-[var(--line)] bg-[var(--surface)] p-2"
          >
            <option value="asc">升序</option>
            <option value="desc">降序</option>
          </select>
        </label>}
        {!board && <label className="grid gap-2 text-sm">
          每页
          <select
            name="pageSize"
            defaultValue={filters.pageSize}
            className="border border-[var(--line)] bg-[var(--surface)] p-2"
          >
            {[10, 25, 50].map((n) => (
              <option key={n} value={n}>
                {n} 条
              </option>
            ))}
          </select>
        </label>}
        <div className="flex items-center gap-5">
          <button className="px-5 py-2" type="submit">
            应用筛选
          </button>
          <Link className="text-sm underline" href={queryHref(path, scope)}>
            重置筛选
          </Link>
        </div>
      </form>
    </>
  );
  const teamEditionLinks = isTeamPage && result && (
    <ul className="flex max-h-60 flex-wrap gap-x-5 gap-y-1 overflow-y-auto">
      {result.editions.map((edition) => (
        <li key={edition.id}>
          <Link className="archive-link" prefetch={false} href={`/editions/${edition.id}`}>
            {edition.race.name} · {edition.year} · 第 {edition.number} 届
          </Link>
          {edition.date.length === 10 && ` · ${edition.date}`}
        </li>
      ))}
    </ul>
  );
  const teamContext =
    isTeamPage && result && (
      <aside aria-label="查询上下文" className="query-context space-y-2">
        <p>{conditions.join(" · ")}</p>
        <p>
          {filters.sort === "default"
            ? filters.view === "section"
              ? "区间视图：届次 → 区间 → 官方区间顺位"
              : "大学视图：届次 → 官方最终综合排名 → 各校区间"
            : `手动排序：每届内按${sortOptions.find(([key]) => key === filters.sort)?.[1]}${filters.direction === "asc" ? "升序" : "降序"}；点击视图可恢复默认排序。`}
        </p>
        <p>
          结果范围：{result.editions.length} 届比赛
          {result.editions.length > 1
            ? "（跨赛事或届次，按届次分组展示，不合并排名）"
            : ""}
        </p>
        {result.editions.length > 8 ? (
          <details>
            <summary className="cursor-pointer">查看全部届次</summary>
            {teamEditionLinks}
          </details>
        ) : teamEditionLinks}
        {(filters.edition || filters.athlete) && (
          <Link className="inline-block underline" href="/results?page=1">
            查询全部成绩
          </Link>
        )}
      </aside>
    );
  const editionLinks = !isTeamPage && result && result.editions.length > 1
    ? [...result.editions].sort((a, b) => b.date.localeCompare(a.date)).map((e) => (
        <Link
          key={e.id}
          prefetch={false}
          className="rounded border border-[var(--line)] px-3 py-2 font-semibold hover:border-[var(--brand)]"
          href={queryHref(path, { ...filters, edition: "", race: e.raceId, year: String(e.year), page: 1 })}
        >
          {filters.race ? null : `${raceMetadata.find((r) => r.raceId === e.raceId)?.nameZh ?? e.race.name} `}
          {e.year}
        </Link>
      ))
    : [];
  const matches = result && (
    <>
      {editionLinks.length > 0 && (
        <nav aria-label="直达届次" className="mt-5 flex flex-wrap items-center gap-2 text-sm">
          {editionLinks.slice(0, 8)}
          {editionLinks.length > 8 && (
            <details className="w-full">
              <summary className="cursor-pointer text-[var(--brand)]">更早届次 · {editionLinks.length - 8} 届</summary>
              <div className="mt-3 flex max-h-60 flex-wrap gap-2 overflow-y-auto">{editionLinks.slice(8)}</div>
            </details>
          )}
        </nav>
      )}
      {result.total === 0 && (conflictingEdition || conflictingSeason) && (
        <div className="mt-5 flex flex-wrap items-center gap-3 text-sm">
          {conflictingSeason && givenYear ? (
            <>
              <p>{fields.year} 年{raceMetadata.find((r) => r.raceId === fields.race)?.nameZh}属于 {seasonLabel(givenYear.seasonYear)} 赛季。</p>
              <Link className="archive-link" href={queryHref(path, { ...fields, edition: "", season: "", page: 1 })}>
                按 {fields.year} 年查询
              </Link>
              <Link className="archive-link" href={queryHref(path, { ...fields, edition: "", year: "", page: 1 })}>
                保留赛季，清除年份
              </Link>
            </>
          ) : (
            <Link className="archive-link" href={queryHref(path, { ...fields, edition: "", page: 1 })}>
              原链接的届次与筛选条件不符，按所选条件重查
            </Link>
          )}
        </div>
      )}
      <div className="my-5 flex flex-wrap items-center gap-x-4 gap-y-2 text-sm text-[var(--muted)]">
        <p role="status">共 {result.total} 条成绩</p>
        {!isTeamPage && athlete && (
          <Link className="archive-link" href={`/athletes/${athlete.id}`}>
            {athlete.name}
          </Link>
        )}
        {filters.sort === "time" && !filters.section ? (
          <p className="ml-auto">
            正在跨区间按用时排序：不同区间距离不可直接比较。
          </p>
        ) : (
          isTeamPage && (
            <p className="ml-auto">区间距离不同，请结合区间筛选比较成绩。</p>
          )
        )}
      </div>
      {result.total === 0 ? conflictingEdition || conflictingSeason ? null : (
        <Empty>
          {catalog.results.length
            ? "筛选无结果，请调整条件或重置筛选。"
            : "暂无区间成绩，待核验后收录。"}
        </Empty>
      ) : (
        <div className="table-scroll">
          <table className="archive-table">
            <caption className="sr-only">
              区间成绩，点击列名手动排序；点击区间、大学或选手继续查询。
            </caption>
            <thead>
              <tr>
                {labels.map(([key, label]) => (
                  <th
                    className="px-4 py-3"
                    key={key}
                    aria-sort={
                      filters.sort === key
                        ? filters.direction === "asc"
                          ? "ascending"
                          : "descending"
                        : "none"
                    }
                  >
                    <Link
                      href={queryHref(path, {
                        ...filters,
                        sort: key,
                        direction:
                          filters.sort === key && filters.direction === "asc"
                            ? "desc"
                            : "asc",
                        page: 1,
                      })}
                    >
                      {label}{" "}
                      {filters.sort === key
                        ? filters.direction === "asc"
                          ? "↑"
                          : "↓"
                        : "↕"}
                    </Link>
                  </th>
                ))}
              </tr>
            </thead>
            {pageGroups.map((group) => (
              <tbody key={group.edition.id}>
                {(!isTeamPage || result.editions.length > 1) && (
                  <tr className="table-group">
                    <th colSpan={5} scope="rowgroup" className="px-4 py-3">
                      <Link
                        className="archive-link"
                        href={`/editions/${group.edition.id}`}
                      >
                        {group.rows[0].race.name} · {group.edition.year} · 第{" "}
                        {group.edition.number} 届
                        {group.edition.date.length === 10 && ` · ${group.edition.date}`}
                        {group.edition.historical && " · 历史档案"}
                      </Link>
                    </th>
                  </tr>
                )}
                {group.rows.map((row) => (
                  <tr key={row.id} data-result-id={row.id}>
                    <td className="w-36 px-4 py-3">
                      <Link
                        className="archive-link"
                        href={queryHref("/results", {
                          edition: row.edition.id,
                          section: String(row.section.number),
                        })}
                      >
                        {row.section.number}区
                        {row.section.distanceKm !== null && ` · ${row.section.distanceKm} km`}
                      </Link>
                    </td>
                    <td className="w-28 px-4 py-3 numeric">
                      {row.rank ?? "—"}
                    </td>
                    <td className="px-4 py-3">
                      <Link
                        className="archive-link"
                        href={
                          row.university
                            ? `/universities/${row.university.id}`
                            : `/teams/${row.team.id}`
                        }
                      >
                        {row.team.name}
                      </Link>
                      {row.team.kind !== "university" && (
                        <span className="ml-2 text-xs text-[var(--muted)]">
                          选拔队 ·{" "}
                          {row.entry.finalRank !== null
                            ? `官方综合第 ${row.entry.finalRank}`
                            : row.entry.status === "reference"
                              ? "参考成绩"
                              : "无正式综合排名"}
                        </span>
                      )}
                      {filters.view === "university" && (
                        <span className="ml-2 text-xs text-[var(--muted)]">
                          综合 {row.entry.finalRank ?? "—"}
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <Link
                        className="archive-link"
                        href={`/athletes/${row.athlete.id}`}
                      >
                        {row.athlete.name}
                      </Link>
                    </td>
                    <td className="w-28 px-4 py-3 numeric">
                      {formatTime(row.timeSeconds)}
                      <ResultBadges resultId={row.id} />
                      {row.status && row.status !== "finished" && (
                        <span className="ml-2 text-xs">
                          {row.status === "reference"
                            ? "参考成绩"
                            : row.status === "disqualified"
                              ? "失格"
                              : row.status === "did-not-finish"
                                ? "退赛"
                                : row.status === "did-not-start"
                                  ? "未出场"
                                  : "无排名 / 待核验"}
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            ))}
          </table>
        </div>
      )}
      <nav aria-label="成绩分页" className="pagination">
        {result.page > 1 && (
          <Link href={queryHref(path, { ...filters, page: result.page - 1 })}>
            上一页
          </Link>
        )}
        <span>
          第 {result.page} / {result.pageCount} 页
        </span>
        {result.page < result.pageCount && (
          <Link href={queryHref(path, { ...filters, page: result.page + 1 })}>
            下一页
          </Link>
        )}
      </nav>
      {isTeamPage && <Sources sources={result.sources} />}
    </>
  );
  return (
    <section className="mt-8" aria-label="区间成绩查询">
      {controls}
      <div id="matches">
        {board && (
          <SectionBoard
            board={board}
            raceId={filters.race}
            section={filters.section}
            mode={mode}
            universities={catalog.universities}
          />
        )}
        {teamContext}
        {matches}
      </div>
    </section>
  );
}
