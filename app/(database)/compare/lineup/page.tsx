import { Lineup } from "../../../../components/race-lineup";
import { getRepository } from "../../../../lib/repository";
import type {QueryParams} from "../../../../lib/query";

export default async function Page({searchParams}:{searchParams:Promise<QueryParams>}) {
  const {school}=await searchParams;
  const db=await getRepository().catalog();
  const km=db.sections.filter(l=>l.editionId==="hakone-2026").sort((a,b)=>a.number-b.number).map(l=>l.distanceKm!);
  return <Lineup key={String(school)} initial={typeof school==="string"?school:undefined} km={km}/>;
}
