import Link from "next/link";
import { rankedDirectoryMatches, universityDirectoryMatches } from "../../../lib/profiles";
import { getRepository } from "../../../lib/repository";
import type { QueryParams } from "../../../lib/query";

export default async function Page({
  searchParams,
}: {
  searchParams: Promise<QueryParams>;
}) {
  const params = await searchParams;
  const query = (Array.isArray(params.q) ? params.q[0] : params.q)?.trim().slice(0, 100) ?? "";
  const db = query ? await getRepository().catalog() : null;
  const matches = db ? rankedDirectoryMatches(db, query) : [];
  const universities = db ? universityDirectoryMatches(db, query) : [];
  const size = 50;
  const pages = Math.max(1, Math.ceil(matches.length / size));
  const requested = Number(params.directoryPage);
  const page = Number.isSafeInteger(requested) && requested > 0 ? Math.min(pages, requested) : 1;
  const href = (next: number) =>
    `/athletes?${new URLSearchParams({ q: query, directoryPage: String(next) })}`;
  const rows = matches.slice((page - 1) * size, page * size);

  return (
    <section
      className="mx-auto min-h-[350px] max-w-[690px] pt-8 sm:min-h-[445px] sm:pt-12"
      aria-label="选手名录"
    >
      <h1 className="mb-6 text-center text-[27px] font-bold">选手检索</h1>
      <form
        role="search"
        action="/athletes"
        className="flex items-center gap-3 rounded-xl border border-[#385779] bg-[var(--surface)] pr-1 pl-4 focus-within:border-[var(--brand)] focus-within:ring-3 focus-within:ring-[#277dce24]"
      >
        <svg
          aria-hidden="true"
          viewBox="0 0 24 24"
          className="size-5 shrink-0 text-[var(--brand)]"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
        >
          <circle cx="10.5" cy="10.5" r="7" />
          <path d="m16 16 5 5" />
        </svg>
        <input
          type="search"
          name="q"
          aria-label="名录姓名"
          placeholder="输入选手姓名"
          autoComplete="off"
          maxLength={100}
          defaultValue={query}
          className="h-[54px] min-w-0 flex-1 px-1 text-base placeholder:text-[var(--muted)] focus-visible:outline-none!"
        />
        <button
          type="submit"
          aria-label="搜索选手"
          className="h-11 shrink-0 rounded-lg px-4 text-sm font-bold text-[var(--brand)] hover:bg-[#17314a] focus-visible:outline-offset-0"
        >
          搜索
        </button>
      </form>
      {universities.map(u => (
        <Link key={u.id} className="archive-link mt-5 block py-2" href={`/universities/${u.id}`}>
          {u.name} · 大学档案 ↗
        </Link>
      ))}
      {query && (matches.length > 0 || universities.length === 0) && (
        <p role="status" className="mt-5 mb-1 flex justify-between text-sm text-[var(--muted)]">
          {matches.length ? `找到 ${matches.length} 份档案` : "没有匹配的选手"}
          {pages > 1 && <span className="tabular-nums">第 {page} / {pages} 页</span>}
        </p>
      )}
      {rows.length > 0 && (
        <ul>
          {rows.map(({ athlete, schools }) => (
            <li key={athlete.id} className="border-b border-[var(--line)]">
              <Link
                href={`/athletes/${athlete.id}`}
                prefetch={false}
                lang="ja"
                className="flex min-h-14 items-center justify-between gap-3 px-3 py-2.5 [overflow-wrap:anywhere] hover:bg-[var(--surface)] focus-visible:bg-[var(--surface)]"
              >
                <span className="font-semibold">{athlete.name}</span>
                <span className="max-w-1/2 text-right text-sm text-[#c0d0e7]">{schools.join("、") || "—"}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
      {pages > 1 && (
        <nav className="mt-4 flex justify-center gap-6 text-sm font-bold text-[var(--brand)]" aria-label="名录分页">
          {page > 1 && <Link className="p-3" href={href(page - 1)}>上一页</Link>}
          {page < pages && <Link className="p-3" href={href(page + 1)}>下一页</Link>}
        </nav>
      )}
    </section>
  );
}
