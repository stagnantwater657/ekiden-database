import Link from "next/link";
import { publishedAthleteId } from "../../../../lib/published-cards";
import CompareAthletes from "../../../../components/compare-athletes";
import { compareAthletes } from "../../../../lib/compare-athletes";
import type { QueryParams } from "../../../../lib/query";
import { getRepository } from "../../../../lib/repository";

export const metadata = { title: "选手对比 · EKIDEN DATABASE" };

export default async function CompareAthletesPage({ searchParams }: { searchParams: Promise<QueryParams> }) {
  const [db, params] = await Promise.all([getRepository().catalog(), searchParams]);
  const asOf = new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Tokyo" }).format(new Date());
  const data = compareAthletes(db, params, asOf);
  for (const side of ["left", "right"] as const) {
    const requested = params[side];
    if (requested && (typeof requested !== "string" || publishedAthleteId(db, requested.trim()) !== data[side].id)) {
      return <>
        <div className="race-title"><h1>选手对比</h1></div>
        <section className="race-panel race-empty">选手未收录、身份待核或双方为同一人。
          <Link className="race-btn" href={"/compare/athletes?pick="+side}>重新选人</Link>
        </section>
      </>;
    }
  }
  return <CompareAthletes key={`${data.left.id}/${data.right.id}/${data.event}`} data={data} />;
}
