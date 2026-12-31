import archive from "../data/presentation/history-checkpoints.json" with { type: "json" };
import type { Database, Edition, Entry, Section, SectionResult, Source } from "./model.ts";
import type { PriorSectionRecord } from "./prior-records.ts";
import type { EditionPresentation, OfficialCumulativePoint } from "./presentation-model.ts";

// The pair is [printed overall rank, elapsed seconds]. Neither value is
// reconstructed by sorting the leg results or by adding up prior legs.
const editions = archive.editions as Record<string, Record<string, (number | null)[]>>;
const stationHashes: Record<string, string> = archive.ntvSha256;

function stationSource(edition: Edition, section: Section): Source | undefined {
  const digest = stationHashes[section.id];
  if (!digest) return;
  const code = String(10 * (section.number + 1)).padStart(3, "0");
  return {
    id: `ntv-${section.id}-sogou`,
    title: `日本テレビ 第${edition.number}回箱根駅伝 第${section.number}区 総合順位`,
    url: `https://www.ntv.co.jp/hakone/assets_data/${edition.number}/Sokuhou_${code}.json`,
    locator: "RECORD.SOGOU · TEAM_NAME / SOGOU_JUNI / SOGO_TIME",
    revision: `SHA-256 ${digest}`,
    collectedAt: archive.reviewedAt,
    coverage: "第" + section.number + "区交接时的累计时间与综合顺位，不含赛道通过次序。",
    usage: {
      policyUrl: "https://www.ntv.co.jp/ntv_notice/terms.html",
      reviewedAt: archive.reviewedAt,
      basis: "Structured timing facts only. No text, images or layout reproduced.",
      permissionReference: null,
    },
  };
}

/** Expand only the requested edition, retaining the archive's stable IDs. */
export function historicalPresentation(
  edition: Edition, sections: Section[], entries: Entry[], results: SectionResult[],
  source: Source,
): { supplement: EditionPresentation; sources: Source[] } | undefined {
  const points = editions[edition.id];
  if (!edition.historical || !points) return;
  const byLeg = new Map(sections.map(leg => [leg.id, stationSource(edition, leg)]));
  const byId = new Map(results.map(row => [row.id, row]));
  const teams = new Map(entries.map(entry => [entry.id, entry]));
  const cumulative: OfficialCumulativePoint[] = [];
  for (const [resultId, pair] of Object.entries(points)) {
    const row = byId.get(resultId);
    const entry = row && teams.get(row.entryId);
    const [rank, timeSeconds] = pair;
    if (!entry || !row || pair.length !== 2 || timeSeconds === null) {
      throw new Error(`Invalid historical checkpoint ${resultId}`);
    }
    const station = byLeg.get(row.sectionId);
    const leg = sections.find(s => s.id === row.sectionId)!;
    const column = station ? "RECORD.SOGOU" : edition.raceId === "hakone"
      ? (leg.number === 5 ? "往路タイム" : "総合タイム・順位")
      : "累计成绩栏";
    cumulative.push({
      resultId, entryId: row.entryId, rank, timeSeconds,
      sourceId: (station ?? source).id,
      revision: (station ?? source).revision!,
      locator: `${row.locator?.split(" / ")[0]} · 第${leg.number}区 · ${column}`,
      ...(entry.status === "did-not-finish"
        ? { rankingScope: "checkpoint-before-withdrawal" as const } : {}),
    });
  }
  return {
    sources: [...byLeg.values()].filter((s): s is Source => !!s),
    supplement: {
      editionId: edition.id, reviewedAt: archive.reviewedAt,
      revision: source.revision!, sourceId: source.id,
      cumulativeRankingBasis: "official-overall-elapsed",
      cumulative, honors: [], notes: [],
    },
  };
}

// Only explicitly checked single-holder links span the two catalogs.
// The core dataset is usable by itself, without any historical result IDs.
export function linkArchivedHolder(db: Database, record: PriorSectionRecord | null) {
  const links: Record<string, string> = archive.priorResults;
  if (!record || !links[record.id] || record.holders.length !== 1) return record;
  const holder = record.holders[0];
  const row = db.results.find(r => r.id === links[record.id]);
  if (!row || row.timeSeconds !== record.timeSeconds || row.rank !== 1 || row.status !== "finished") return record;
  const leg = db.sections.find(s => s.id === row.sectionId);
  const race = db.editions.find(e => e.id === leg?.editionId);
  const team = db.entries.find(e => e.id === row.entryId);
  if (!race?.historical || race.raceId !== record.raceId || race.year !== holder.year ||
      race.number !== holder.editionNumber || leg?.number !== record.sectionNumber ||
      team?.editionId !== race.id || team.universityId !== holder.universityId) return record;
  return { ...record, holders: [{ ...holder, athleteId: row.athleteId, resultId: row.id, editionId: race.id }] };
}
