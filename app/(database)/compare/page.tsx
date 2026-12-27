import { TeamComparison } from "../../../components/team-comparison";
import { getRepository } from "../../../lib/repository";
import { events, normalizeSchool, squads } from "../../../lib/compare-schools";
import type { QueryParams } from "../../../lib/query";

export default async function Page({searchParams}:{searchParams:Promise<QueryParams>}) {
  const {left,right,event}=await searchParams;
  const db=await getRepository().catalog();
  const schools=new Set(squads.map(team=>team.name));
  const ids=Object.fromEntries(db.universities
    .filter(t=>schools.has(normalizeSchool(t.name)))
    .map(t=>[normalizeSchool(t.name), t.id]));
  const index=events.findIndex(k=>k===event);
  return <TeamComparison key={JSON.stringify([left,right,event])}
    first={typeof left==="string"?left:undefined} second={typeof right==="string"?right:undefined}
    initialEvent={index<0?1:index} schoolIds={ids}/>;
}
