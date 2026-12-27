import { notFound } from "next/navigation";
import { cache } from "react";
import { UniversityProfile } from "../../../../components/university-profile";
import { universityArchive } from "../../../../lib/profiles";
import type { QueryParams } from "../../../../lib/query";
import { getRepository } from "../../../../lib/repository";
import { universitySeasonBests } from "../../../../lib/university-season-bests";

const japaneseDay = cache(() => new Date(Date.now() + 9 * 3_600_000).toISOString().slice(0, 10));

export default async function Page({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<QueryParams>;
}) {
  const { id } = await params;
  const db = await getRepository().catalog();
  const profile = universityArchive(db, id);
  if (!profile) notFound();
  return (
    <UniversityProfile
      profile={profile}
      rankings={universitySeasonBests(db, id, japaneseDay())}
      searchParams={await searchParams}
    />
  );
}
