import { notFound } from "next/navigation";
import { guideTitle } from "../../../../../lib/section-guide";
import type { QueryParams } from "../../../../../lib/query";

type Props = { params: Promise<{leg:string}>; searchParams: Promise<QueryParams> };

async function parseLeg(params: Props["params"]) {
  const {leg} = await params;
  if (!/^(?:[1-9]|10)$/.test(leg)) notFound();
  return Number(leg);
}

export async function generateMetadata({params}: Props) {
  const n = await parseLeg(params);
  return { title: guideTitle("hakone", n) };
}

export default async function Leg({params,searchParams}: Props) {
  const { RaceSection } = await import("../../../../../components/hakone-section");
  return <RaceSection race="hakone" section={await parseLeg(params)} params={await searchParams}/>;
}
