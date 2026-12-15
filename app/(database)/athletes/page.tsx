import Link from "next/link";
import { athleteDirectoryRows, searchAthleteDirectory } from "../../../lib/profiles";
import { getRepository } from "../../../lib/repository";
import { Heading } from "../../../components/database";
import { Results } from "../../../components/results";
import type { QueryParams } from "../../../lib/query";

export default async function Page({
  searchParams,
}: {
  searchParams: Promise<QueryParams>;
}) {
  const params = await searchParams;
  const query = (Array.isArray(params.q) ? params.q[0] : params.q)?.trim().slice(0, 100) ?? "";
  const db = await getRepository().catalog();
  const matches = searchAthleteDirectory(db, query);
  const size = 50;
  const pages = Math.max(1, Math.ceil(matches.length / size));
  const requested = Number(params.directoryPage);
  const page = Number.isSafeInteger(requested) && requested > 0 ? Math.min(pages, requested) : 1;
  const href = (next: number) => `/athletes?q=${encodeURIComponent(query)}&directoryPage=${next}`;
  const rows = athleteDirectoryRows(db, matches.slice((page - 1) * size, page * size));

  return (
    <>
      <Heading
        eyebrow="ATHLETE INDEX"
        description="按姓名查找选手，通过名册和驿传出赛记录辨认同名选手。普通成绩仅统计已收录的场地赛和公路赛有效完赛。"
      >
        选手检索
      </Heading>
      <section className="archive-section" aria-label="选手名录">
        <form action="/athletes" className="flex items-end gap-3">
          <label className="min-w-0 flex-1 text-sm font-bold">
            名录姓名
            <input
              type="search"
              name="q"
              defaultValue={query}
              className="mt-2 block h-11 w-full border border-[var(--line)] bg-[var(--surface)] px-3 text-base font-normal"
            />
          </label>
          <button type="submit" className="action-link h-11 shrink-0">搜索选手</button>
        </form>
        <div className="mt-7 flex items-baseline justify-between border-b border-[var(--line)] pb-3">
          <h2 className="text-base font-bold">找到 {matches.length} 位选手</h2>
          {pages > 1 && <span className="text-xs tabular-nums text-[var(--muted)]">第 {page} / {pages} 页</span>}
        </div>
        <ul className="grid gap-x-8 sm:grid-cols-2 lg:grid-cols-3">
          {rows.map(({ athlete, roster, starts, finishedCount }) => (
            <li key={athlete.id} className="min-w-0 border-b border-[var(--line)] py-4">
              <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
                <Link className="archive-link break-words" href={`/athletes/${athlete.id}`} lang="ja">
                  {athlete.name}
                </Link>
                {finishedCount > 0 ? (
                  <Link
                    className="text-xs font-bold text-[var(--brand)]"
                    href={`/athletes/${athlete.id}#ordinary-results`}
                  >
                    普通成绩 {finishedCount} 条 <span aria-hidden="true">↗</span>
                  </Link>
                ) : (
                  <span className="text-xs text-[var(--muted)]">普通成绩尚未收录</span>
                )}
              </div>
              <div className="mt-2 space-y-1 text-sm leading-relaxed [overflow-wrap:anywhere]">
                {roster.map(line => <p key={line}>{line}</p>)}
                {starts.length > 0 && <p>{starts[0]}</p>}
                {starts.length > 1 && (
                  <details>
                    <summary className="cursor-pointer text-xs text-[var(--muted)]">
                      另有 {starts.length - 1} 次驿传出赛
                    </summary>
                    {starts.slice(1).map(line => <p key={line}>{line}</p>)}
                  </details>
                )}
                {!roster.length && !starts.length && (
                  <p className="text-[var(--muted)]">尚无名册或驿传出赛记录</p>
                )}
              </div>
            </li>
          ))}
        </ul>
        {pages > 1 && (
          <nav className="my-4 flex gap-4" aria-label="名录分页">
            {page > 1 && <Link className="archive-link" href={href(page - 1)}>上一页</Link>}
            {page < pages && <Link className="archive-link" href={href(page + 1)}>下一页</Link>}
          </nav>
        )}
      </section>
      <Results path="/athletes" params={params} />
    </>
  );
}
