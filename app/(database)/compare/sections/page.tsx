import type { QueryParams } from "../../../../lib/query";

export const metadata={title:"箱根区间百杰 · EKIDEN DATABASE"};

// Existing shared query URLs keep their active leg and school filter.
export default async function Sections({searchParams}:{searchParams:Promise<QueryParams>}) {
  const params=await searchParams;
  const section=typeof params.section==="string" && /^([1-9]|10)$/.test(params.section)?Number(params.section):5;
  const { RaceSection } = await import("../../../../components/hakone-section");
  return <RaceSection race="hakone" section={section} params={params} legacy/>;
}
