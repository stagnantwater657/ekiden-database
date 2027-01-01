import { editionPresentations, presentationSources } from "../data/presentation/index.ts";
import archive from "../data/presentation/historical-honors.json" with { type: "json" };
import rankAwards from "../data/presentation/rank-awards.json" with { type: "json" };
import type { Database, Source } from "./model.ts";
import type { EditionPresentation, HonorFact } from "./presentation-model.ts";
export { editionPresentations, presentationSources };

// Historical source revisions live on the cited Source. Keep the verified
// elapsed time with the citation so a changed or mislinked result fails validation.
type HistoricalHonor = Omit<HonorFact, "id" | "revision"> & { timeSeconds: number };
interface HistoricalHonors {
  reviewedAt: string;
  sources: Source[];
  honors: HistoricalHonor[];
}
const historical = archive as HistoricalHonors;
const explicitHonors = [...editionPresentations.flatMap(edition => edition.honors), ...historical.honors];
export const explicitAwardIds: ReadonlySet<string> = new Set(
  explicitHonors.filter(fact => fact.type === "section-award").map(fact => fact.resultId),
);
// Keep the import CLI able to rebuild a stale supplement before it is used.
const honorsByResult = Map.groupBy(
  [...explicitHonors, ...(Array.isArray(rankAwards) ? rankAwards as HistoricalHonor[] : [])],
  fact => fact?.resultId,
);

export function allSources(db: Database): Source[] {
  return [...db.sources, ...presentationSources, ...historical.sources];
}
export function honorFacts(resultId: string): readonly (HonorFact | HistoricalHonor)[] {
  return honorsByResult.get(resultId) ?? [];
}

function text(value: unknown): value is string {
  return typeof value === "string" && !!value.trim();
}
function validDate(value: unknown): boolean {
  return text(value) && /^\d{4}-\d{2}-\d{2}$/.test(value) &&
    Number.isFinite(Date.parse(value)) && new Date(value).toISOString().slice(0, 10) === value;
}
function https(value: unknown): boolean {
  if (!text(value) || !/^https:\/\/[^/\s]\S*$/.test(value) || !URL.canParse(value)) return false;
  const url = new URL(value);
  return !!url.hostname && !url.username && !url.password;
}

/** Requires the combined catalog from withHistory. Never assign a rank from an award. */
export function validateHistoricalHonors(db: Database, data: HistoricalHonors = historical): void {
  if (!validDate(data?.reviewedAt) || !Array.isArray(data.sources) || !Array.isArray(data.honors))
    throw new Error("Invalid historical honors supplement");
  const sources = new Map([...db.sources, ...presentationSources].map(s => [s.id, s]));
  for (const source of data.sources) {
    if (!text(source?.id) || sources.has(source.id))
      throw new Error("Invalid or duplicate historical honor source: " + source?.id);
    const usage = source.usage;
    if (!text(source.title) || !text(source.locator) || !text(source.coverage) ||
        !https(source.url) || !text(source.revision) || !validDate(source.collectedAt) ||
        !usage || !https(usage.policyUrl) || !validDate(usage.reviewedAt) || !text(usage.basis) ||
        (usage.permissionReference !== null && !text(usage.permissionReference)))
      throw new Error("Invalid historical honor source metadata: " + source.id);
    sources.set(source.id, source);
  }
  const editions = new Set(db.editions.filter(e => e.historical).map(e => e.id));
  const entries = new Map(db.entries.map(e => [e.id, e]));
  const sections = new Map(db.sections.map(s => [s.id, s]));
  const results = new Map(db.results.map(r => [r.id, r]));
  const seen = new Set<string>();
  for (const fact of data.honors) {
    const result = results.get(fact?.resultId);
    const entry = result && entries.get(result.entryId);
    if (!result || !entry || !editions.has(entry.editionId) ||
        sections.get(result.sectionId)?.editionId !== entry.editionId)
      throw new Error("Invalid historical honor relationship: " + fact?.resultId);
    if (!text(sources.get(fact.sourceId)?.revision) || !text(fact.locator))
      throw new Error("Missing historical honor evidence: " + result.id);
    if (!Number.isSafeInteger(fact.timeSeconds) || fact.timeSeconds <= 0 || fact.timeSeconds !== result.timeSeconds)
      throw new Error("Inconsistent historical honor time: " + result.id);
    // A team can withdraw after a valid leg. Some official award lists also
    // name a guest winner or identify a recipient whose rank is unavailable.
    const unranked = result.status === "unranked" && result.rank === null;
    if (entry.status === "disqualified" || entry.status === "did-not-start" ||
        !(result.status === "finished" || (result.status === "reference" && result.rank === 1) || unranked))
      throw new Error("Invalid historical honor status: " + result.id);
    if (fact.type === "section-award" && !unranked && result.rank !== 1)
      throw new Error("Inconsistent historical award rank: " + result.id);
    if (!["section-award", "section-record", "section-record-tie"].includes(fact.type))
      throw new Error("Unknown historical honor type: " + result.id);
    // A new record and an equal record are mutually exclusive on a single run.
    const key = result.id + "/" + (fact.type === "section-award" ? "award" : "record");
    if (seen.has(key)) throw new Error("Duplicate or conflicting historical honor: " + result.id);
    seen.add(key);
  }
}

/** Validate supplement facts against immutable results; never manufacture facts. */
export function validatePresentation(db: Database, bundles: EditionPresentation[] = editionPresentations, extraSources: Source[] = presentationSources): void {
  const fail = (message: string): never => { throw new Error(`Presentation: ${message}`); };
  const sources = new Map([...db.sources, ...extraSources].map((source) => [source.id, source]));
  if (sources.size !== db.sources.length + extraSources.length) fail("duplicate source ID");
  for (const source of extraSources) {
    if (!/^https?:\/\//.test(source.url) || !source.title || !source.coverage || !source.locator || !source.revision || !/^\d{4}-\d{2}-\d{2}/.test(source.collectedAt) || !source.usage || !/^https?:\/\//.test(source.usage.policyUrl) || !source.usage.reviewedAt || !source.usage.basis) fail("incomplete source metadata/policy review");
  }
  const entries = new Map(db.entries.map((entry) => [entry.id, entry]));
  const sections = new Map(db.sections.map((section) => [section.id, section]));
  const results = new Map(db.results.map((result) => [result.id, result]));
  const editionIds = new Set<string>();
  const factIds = new Set<string>();
  for (const bundle of bundles) {
    if (editionIds.has(bundle.editionId)) fail("duplicate edition supplement");
    editionIds.add(bundle.editionId);
    if (!db.editions.some((edition) => edition.id === bundle.editionId) || !sources.has(bundle.sourceId)) fail("unknown edition/source");
    if (bundle.cumulativeRankingBasis !== "official-overall-elapsed" || !bundle.revision || !/^\d{4}-\d{2}-\d{2}$/.test(bundle.reviewedAt)) fail("missing version/ranking basis/review date");
    const seen = new Set<string>();
    const ranks = new Map<string, {time: number; rank: number}[]>();
    for (const point of bundle.cumulative) {
      const result = results.get(point.resultId);
      const entry = result && entries.get(result.entryId);
      const section = result && sections.get(result.sectionId);
      if (!result || !entry || !section || entry.editionId !== bundle.editionId || section.editionId !== bundle.editionId || entry.id !== point.entryId) fail(`invalid cumulative relationship ${point.resultId}`);
      if (seen.has(point.resultId)) fail("duplicate cumulative point");
      seen.add(point.resultId);
      if (!sources.has(point.sourceId) || !point.locator || !point.revision) fail("missing cumulative provenance");
      if (!Number.isSafeInteger(point.timeSeconds) || point.timeSeconds <= 0 || (point.rank !== null && (!Number.isSafeInteger(point.rank) || point.rank < 1))) fail("invalid cumulative time/rank");
      if (!["finished", "reference", "did-not-finish"].includes(entry!.status) || (result!.status && !["finished", "reference"].includes(result!.status))) fail("cumulative for invalid result status");
      if (point.rank !== null && (entry!.rankingEligibility === "reference" || entry!.status === "reference")) fail("reference result has official cumulative rank");
      if (entry!.status === "did-not-finish") {
        if (point.rankingScope !== "checkpoint-before-withdrawal" || db.results.some((row) => row.entryId === entry!.id && sections.get(row.sectionId)!.number <= section!.number && (row.status === "did-not-finish" || row.timeSeconds === null))) fail("invalid pre-withdrawal point");
      } else if (point.rankingScope) fail("unexpected pre-withdrawal scope");
      const finalSection = Math.max(...db.sections.filter((leg) => leg.editionId === bundle.editionId).map((leg) => leg.number));
      if (section!.number === finalSection && (point.timeSeconds !== entry!.totalTimeSeconds || point.rank !== entry!.finalRank)) fail("inconsistent official final time/rank");
      // Every cumulative time must equal the sum of the official section elapsed
      // times up to that checkpoint, never an on-road clock. Hakone's 総合タイム is
      // also additive across its ten stages (verified against the printed 往路 and
      // 最終 times), while 繰り上げスタート only reorders the road, not this standing.
      const race = db.editions.find((edition) => edition.id === bundle.editionId)!.raceId;
      const preceding = db.results.filter((row) => row.entryId === entry!.id && sections.get(row.sectionId)!.number <= section!.number);
      if (preceding.length !== section!.number || preceding.some((row) => row.timeSeconds === null) || preceding.reduce((sum, row) => sum + row.timeSeconds!, 0) !== point.timeSeconds) fail(`inconsistent cumulative time ${point.resultId}`);
      if (race === "hakone") {
        const stage = entry!.stages?.find((s) => s.firstSection === 1 && s.lastSection === section!.number);
        if (stage && point.timeSeconds !== stage.timeSeconds) fail("inconsistent official Hakone outbound");
      }
      if (point.rank !== null) ranks.set(section!.id, [...(ranks.get(section!.id) ?? []), {time: point.timeSeconds, rank: point.rank}]);
    }
    for (const rows of ranks.values()) {
      rows.sort((a, b) => a.rank - b.rank);
      for (let i = 1; i < rows.length; i++) if (rows[i].time < rows[i - 1].time) fail("cumulative time/rank conflict");
      // Same printed second with different official ranks is valid.
    }
    for (const fact of bundle.honors) {
      const result = results.get(fact.resultId);
      const entry = result && entries.get(result.entryId);
      if (!result || !entry || entry.editionId !== bundle.editionId) fail("invalid honor relationship");
      if (!["section-award", "section-record", "section-record-tie"].includes(fact.type) || fact.id !== `${fact.resultId}/${fact.type}` || factIds.has(fact.id)) fail("invalid/duplicate honor ID");
      factIds.add(fact.id);
      if (!sources.has(fact.sourceId) || !fact.locator || !fact.revision || !result!.timeSeconds) fail("missing honor evidence/time");
      if (entry!.status === "disqualified" || result!.status === "disqualified" || result!.status === "did-not-finish") fail("honor for invalidated result");
      if (fact.type === "section-award" && result!.rank !== 1) fail("award inconsistent with official section rank");
      if (fact.type === "section-record-tie" && bundle.honors.some((other) => other.resultId === fact.resultId && other.type === "section-record")) fail("new/tie conflict");
    }
  }
}
