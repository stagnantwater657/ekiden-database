import { hasReviewedSpelling } from "./record-links.ts";
import { canonicalAthleteId } from "./athlete-merges.ts";
import type { Database, Edition, ResultRow, Section, Source } from "./model.ts";
import { getRaceProfile, type OfficialSectionRecord } from "./race-profile.ts";
import { getResultHonors, type ResultHonors } from "./scoreboard.ts";
import { sectionLeaders } from "./section-leaders.ts";

export interface LegRecord extends OfficialSectionRecord {
  grade: string | null;
  source: Source | null;
}

export interface LegRunner extends ResultRow {
  rank: number;
  timeSeconds: number;
  /** Seconds behind the official first place in this leg, never a cumulative gap. */
  gapSeconds: number | null;
  honors: ResultHonors | null;
}

export interface LegYear {
  edition: Edition;
  section: Section;
  comparable: boolean;
  runners: LegRunner[];
  /** Explicit honors outside the three placing columns never enter the rank or gap calculation. */
  otherHonors: Pick<ResultRow, "id" | "athleteId" | "athlete" | "timeSeconds">[];
  /** First to second, zero for joint leaders. Missing places are never filled. */
  leadSeconds: number | null;
}

export interface LegHistoryData {
  raceId: string;
  sectionNumber: number;
  latest: Edition;
  distanceKm: number;
  /** Hakone sets a start edition per leg. Other races use the recorded distance. */
  firstEligibleEdition: number | null;
  records: LegRecord[];
  years: LegYear[];
}

function byId<T extends { id: string }>(items: T[]) {
  return new Map(items.map((item) => [item.id, item]));
}

function setGaps(year: LegYear) {
  const { runners } = year;
  runners.sort((a, b) => a.rank - b.rank || a.id.localeCompare(b.id));
  const [leader, next] = runners;
  if (leader?.rank !== 1) return;
  for (const runner of runners) {
    const gap = runner.timeSeconds - leader.timeSeconds;
    if (gap >= 0) runner.gapSeconds = gap;
  }
  if (next?.rank === 1) year.leadSeconds = 0;
  if (next?.rank === 2) year.leadSeconds = next.gapSeconds;
}

/** Preserve each edition's printed individual places, including ties and incomplete archives. */
export function raceLegHistory(
  db: Database,
  raceId: string,
  sectionNumber: number,
  records?: OfficialSectionRecord[],
): LegHistoryData | null {
  const ranking = sectionLeaders(db, raceId, sectionNumber, "results");
  if (!ranking) return null;
  const { distanceKm, firstEligibleEdition } = ranking;
  const profile = getRaceProfile(db, raceId, records);
  const current = profile?.sections.find((s) => s.number === sectionNumber);
  if (!profile?.latest || !current) return null;

  // The cross-edition top 100 omits older routes and slower editions. Read the
  // entire archive once, without constructing cumulative team scoreboards.
  const sections = new Map(db.sections
    .filter((s) => s.number === sectionNumber)
    .map((s) => [s.editionId, s]));
  const bySection = new Map<string, LegYear>();
  for (const edition of profile.editions) {
    const section = sections.get(edition.id);
    if (!section) continue;
    // Match sectionLeaders: only Hakone's official window covers missing distances.
    const comparable = (firstEligibleEdition === null || edition.number >= firstEligibleEdition) &&
      (section.distanceKm === distanceKm ||
        (firstEligibleEdition !== null && edition.historical === true && section.distanceKm === null));
    bySection.set(section.id, { edition, section, comparable, runners: [], otherHonors: [], leadSeconds: null });
  }

  const entries = byId(db.entries);
  const teams = byId(db.teams);
  const universities = byId(db.universities);
  const athletes = byId(db.athletes);
  const sources = byId(db.sources);
  for (const result of db.results) {
    const year = bySection.get(result.sectionId);
    const { rank, timeSeconds, status } = result;
    if (!year || timeSeconds === null || !Number.isSafeInteger(timeSeconds) || timeSeconds <= 0) continue;
    const entry = entries.get(result.entryId);
    if (!entry || entry.editionId !== year.edition.id) continue;
    // An explicitly finished leg can carry an official place even if the team
    // later withdrew or the archive lacks its final standing.
    const finished = entry.status === "finished" || (status === "finished" &&
      (entry.status === "did-not-finish" || entry.status === "unknown"));
    const team = teams.get(entry.teamId)!;
    const eligibility = entry.rankingEligibility ?? (team.kind === "university" ? "official" : "reference");
    if (entry.status === "disqualified" || entry.status === "did-not-start") continue;
    const athleteId = canonicalAthleteId(result.athleteId);
    if (!finished || eligibility !== "official" || (status !== undefined && status !== "finished") ||
        rank === null || !Number.isSafeInteger(rank) || rank < 1 || rank > 3) {
      if (getResultHonors(result.id)) year.otherHonors.push({
        id: result.id, athleteId, athlete: athletes.get(athleteId)!, timeSeconds,
      });
      continue;
    }
    year.runners.push({
      ...result, rank, timeSeconds, athleteId, athlete: athletes.get(athleteId)!,
      entry, team, university: entry.universityId ? universities.get(entry.universityId)! : null,
      race: profile.race, edition: year.edition, section: year.section,
      source: sources.get(result.sourceId)!, honors: getResultHonors(result.id), gapSeconds: null,
    });
  }
  const years = [...bySection.values()];
  for (const year of years) setGaps(year);

  // A record can remain valid without a linked athlete. Only an explicitly
  // linked start on the named course supplies the holder's grade.
  const holders = current.records
    .filter((record) => record.courseVersion === profile.courseVersion?.id && record.distanceKm === distanceKm)
    .map((record) => {
      const athleteId = record.athleteId && canonicalAthleteId(record.athleteId);
      const year = years.find((y) => y.comparable && y.edition.id === record.editionId &&
        y.edition.year === record.year && y.edition.number === record.editionNumber);
      const start = year?.runners.find((r) => r.id === record.resultId && r.athleteId === athleteId &&
        (r.athlete.name === record.holderName || hasReviewedSpelling(record)) && r.entry.universityId === record.universityId &&
        r.timeSeconds === record.timeSeconds);
      const source = profile.sources.find((s) => s.id === record.sourceId) ?? null;
      return {
        ...record, resultId: start?.id ?? null, athleteId: start?.athleteId ?? null,
        grade: start?.grade ?? null, source,
      };
    });
  return { raceId, sectionNumber, latest: profile.latest, distanceKm, firstEligibleEdition, records: holders, years };
}

// Keep the Hakone entry point and its non-null start edition for existing callers.
export type HakoneLegRecord = LegRecord;
export type HakoneLegRunner = LegRunner;
export type HakoneLegYear = LegYear;
export type HakoneLegHistory = LegHistoryData & {
  raceId: "hakone";
  firstEligibleEdition: number;
};

export function hakoneLegHistory(
  db: Database,
  sectionNumber: number,
  records?: OfficialSectionRecord[],
): HakoneLegHistory | null {
  const history = raceLegHistory(db, "hakone", sectionNumber, records);
  if (!history || history.firstEligibleEdition === null) return null;
  return { ...history, raceId: "hakone", firstEligibleEdition: history.firstEligibleEdition };
}
