import Link from "next/link";
import { searchAthleteDirectory } from "../../../lib/profiles";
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
  const matches = searchAthleteDirectory(await getRepository().catalog(), query);
  const size = 50;
  const pages = Math.max(1, Math.ceil(matches.length / size));
  const requested = Number(params.directoryPage);
  const page = Number.isSafeInteger(requested) && requested > 0 ? Math.min(pages, requested) : 1;
  const href = (next: number) => `/athletes?q=${encodeURIComponent(query)}&directoryPage=${next}`;
  return (
    <>
      <Heading
        eyebrow="ATHLETE INDEX"
        description="按姓名查找已收录选手。下方区间成绩可按代表大学及赛事筛选。"
      >
        选手检索
      </Heading>
      <section className="archive-section" aria-label="选手名录">
        <form action="/athletes" className="filter-panel">
          <label>名录姓名 <input className="border p-2" name="q" defaultValue={query} /></label>
          <button type="submit" className="archive-link">搜索选手</button>
        </form>
        <p className="my-4">找到 {matches.length} 位选手</p>
        <ul className="grid gap-4 sm:grid-cols-3">
          {matches.slice((page - 1) * size, page * size).map(athlete => (
            <li key={athlete.id}><Link className="archive-link" href={`/athletes/${athlete.id}`}>{athlete.name}</Link></li>
          ))}
        </ul>
        <nav className="my-4 flex gap-4" aria-label="名录分页">
          {page > 1 && <Link href={href(page - 1)}>上一页</Link>}
          {page < pages && <Link href={href(page + 1)}>下一页</Link>}
        </nav>
      </section>
      <Results path="/athletes" params={params} />
    </>
  );
}
