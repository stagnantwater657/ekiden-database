import { notFound } from "next/navigation";
import { guides, guideTitle, isGuideRace } from "../../../../../../lib/section-guide";
import type { QueryParams } from "../../../../../../lib/query";

type Props = { params: Promise<{leg:string; number:string}>; searchParams: Promise<QueryParams> };

// The single-segment /sections/[leg] route remains the original Hakone URL.
async function parseSection(params: Props["params"]) {
  const { leg: race, number } = await params;
  if (!isGuideRace(race) || race === "hakone" || !/^[1-9]$/.test(number)
    || Number(number) >= guides[race].stops.length) notFound();
  return { race, section: Number(number) };
}

export async function generateMetadata({ params }: Props) {
  const { race, section } = await parseSection(params);
  return { title: guideTitle(race, section) };
}

export default async function RaceLeg({ params, searchParams }: Props) {
  const { race, section } = await parseSection(params);
  const { RaceSection } = await import("../../../../../../components/hakone-section");
  return <RaceSection race={race} section={section} params={await searchParams}/>;
}
