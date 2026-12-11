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
  return <AthleteProfile profile={profile} />;
}
