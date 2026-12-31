import { canonicalAthleteId } from "./athlete-merges.ts";
import type { Database, Entry, ResultRow, SectionResult, Team } from "./model.ts";

type RankedResult = ResultRow & { timeSeconds: number; rank: number };

function byId<T extends { id: string }>(items: T[]) {
  return new Map(items.map((item) => [item.id, item]));
}

// The organizer lists a different start edition for each leg after distance changes.
// https://www.hakone-ekiden.jp/record/section-ranking.php
const hakoneStarts = [55, 59, 55, 93, 93, 91, 62, 55, 59, 75];

/** For cross-edition rankings and athlete comparisons, never team standings. */
export function isRankedSectionFinish(
  result: SectionResult, entry: Entry, team: Team,
): result is SectionResult & { timeSeconds: number; rank: number } {
  const { timeSeconds, rank, status } = result;
  const eligibility = entry.rankingEligibility ?? (team.kind === "university" ? "official" : "reference");
  if (eligibility !== "official" ||
      timeSeconds === null || !Number.isSafeInteger(timeSeconds) || timeSeconds <= 0 ||
      rank === null || !Number.isSafeInteger(rank) || rank <= 0) return false;
  // A later withdrawal preserves an explicitly finished leg. Only legacy
  // rows from a finishing team can qualify without an individual status.
  if (entry.status === "did-not-finish") return status === "finished";
  return entry.status === "finished" && (status === "finished" || status === undefined);
}

/** Compare published splits in the current ranking window, never infer a course record. */
export function sectionLeaders(
  db: Database,
  raceId: string,
  sectionNumber: number,
  mode: "athletes" | "results",
) {
  const race = db.races.find((item) => item.id === raceId);
  const editions = db.editions
    .filter((edition) => edition.raceId === raceId)
    .sort((a, b) => b.date.localeCompare(a.date) || b.id.localeCompare(a.id));
  if (!race || !editions.length) return null;
  const distanceKm = db.sections.find(
    (s) => s.editionId === editions[0].id && s.number === sectionNumber,
  )?.distanceKm;
  if (!distanceKm || !Number.isFinite(distanceKm) || distanceKm <= 0) return null;

  const editionById = byId(editions);
  const firstEligibleEdition = raceId === "hakone" ? hakoneStarts[sectionNumber - 1] ?? null : null;
  const sections = byId(db.sections.filter((section) => {
    const edition = editionById.get(section.editionId);
    if (!edition || section.number !== sectionNumber) return false;
    if (firstEligibleEdition && edition.number < firstEligibleEdition) return false;
    return section.distanceKm === distanceKm ||
      (edition.historical && firstEligibleEdition !== null && section.distanceKm === null);
  }));
  const entries = byId(db.entries);
  const teams = byId(db.teams);
  const universities = byId(db.universities);
  const athletes = byId(db.athletes);
  const sources = byId(db.sources);
  const results: RankedResult[] = [];
  for (const result of db.results) {
    const section = sections.get(result.sectionId);
    if (!section) continue;
    const entry = entries.get(result.entryId);
    if (!entry || entry.editionId !== section.editionId) continue;
    const team = teams.get(entry.teamId)!;
    if (!isRankedSectionFinish(result, entry, team)) continue;

    const athleteId = canonicalAthleteId(result.athleteId);
    results.push({
      ...result,
      athleteId,
      athlete: athletes.get(athleteId)!,
      race,
      edition: editionById.get(section.editionId)!,
      section,
      entry,
      team,
      university: entry.universityId ? universities.get(entry.universityId)! : null,
      source: sources.get(result.sourceId)!,
    });
  }

  // The first run per athlete is their earliest start at their best time.
  results.sort((a, b) =>
    a.timeSeconds - b.timeSeconds ||
    a.edition.date.localeCompare(b.edition.date) ||
    a.rank - b.rank || a.id.localeCompare(b.id),
  );
  const best = new Map<string, RankedResult>();
  for (const row of results) {
    if (!best.has(row.athleteId)) best.set(row.athleteId, row);
  }

  const candidates = mode === "athletes" ? [...best.values()] : results;
  const rows: (RankedResult & { place: number })[] = [];
  let place = 0;
  for (const [index, row] of candidates.entries()) {
    if (row.timeSeconds !== candidates[index - 1]?.timeSeconds) place = index + 1;
    if (place > 100) break;
    rows.push({ ...row, place });
  }
  return {
    rows,
    years: [...new Set(results.map((row) => row.edition.year))].sort((a, b) => a - b),
    distanceKm,
    firstEligibleEdition,
    athleteCount: best.size,
    resultCount: results.length,
  };
}
