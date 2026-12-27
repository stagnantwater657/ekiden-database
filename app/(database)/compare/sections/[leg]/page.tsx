import { notFound } from "next/navigation";
import { HakoneSection } from "../../../../../components/hakone-section";
import { stations } from "../../../../../lib/compare-schools";
import type { QueryParams } from "../../../../../lib/query";

type Props = { params: Promise<{leg:string}>; searchParams: Promise<QueryParams> };

async function parseLeg(params: Props["params"]) {
  const {leg} = await params;
  if (!/^(?:[1-9]|10)$/.test(leg)) notFound();
  return Number(leg);
}

export async function generateMetadata({params}: Props) {
  const n = await parseLeg(params);
  return { title: `箱根 ${n} 区 · ${stations[n-1]} → ${stations[n]} · EKIDEN DATABASE` };
}

export default async function Leg({params,searchParams}: Props) {
  return <HakoneSection section={await parseLeg(params)} params={await searchParams}/>;
}
