import { Heading } from "../../../components/database";
import { Results } from "../../../components/results";
import type { QueryParams } from "../../../lib/query";
export default async function Page({
  searchParams,
}: {
  searchParams: Promise<QueryParams>;
}) {
  return (
    <>
      <Heading
        eyebrow="ADVANCED SEARCH / CROSS REFERENCE"
        description="只选赛事和区间，查看区间历代 100 杰。选年份查当届成绩，箱根 1 月的比赛归入上一年开始的赛季。"
      >
        高级成绩检索
      </Heading>
      <Results params={await searchParams} />
    </>
  );
}
