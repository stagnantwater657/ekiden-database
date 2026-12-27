import Link from "next/link";
import { FavoriteButton } from "../../../../components/race-favorites";
import { notFound, permanentRedirect } from "next/navigation";
import { canonicalAthleteId } from "../../../../lib/athlete-merges";
import { AthleteProfile } from "../../../../components/athlete-profile";
import { athleteArchive } from "../../../../lib/profiles";
import { getRepository } from "../../../../lib/repository";
export default async function Page({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const db = await getRepository().catalog();
  const primaryId = canonicalAthleteId(id);
  if (id !== primaryId) permanentRedirect(`/athletes/${primaryId}`);
  const profile = athleteArchive(db, primaryId);
  if (!profile) notFound();
  return <>
    <div className="archive-actions">
      <Link href={"/compare/athletes?left="+encodeURIComponent(primaryId)}>加入选手对比 ↗</Link>
      <FavoriteButton id={primaryId} kind="athlete" name={profile.athlete.name}/>
    </div>
    <AthleteProfile profile={profile} />
  </>;
}
