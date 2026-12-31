import { additions as roster, officialRosterRole, rosterProfile } from "./roster-registry.ts";
import { athleteNameMatcher, representedUniversityId } from "./athlete-search.ts";
import { normalizeName } from "./identity.ts";
import { ordinaryResultsStore as ordinary } from "./ordinary-data.ts";
import { canonicalAthleteId } from "./athlete-merges.ts";
import { publishedAthleteId, publishedAthletes } from "./published-cards.ts";
import type { Performance } from "./best-performances.ts";
import { allSources } from "./presentation.ts";
import {
  athleteSupplementFor,
  athleteSupplementSourceIds,
  type AthleteProfileSupplement,
} from "./athlete-facts.ts";
import type {
  Athlete,
  Database,
  Edition,
  Entry,
  Race,
  ResultRow,
  Source,
  University,
} from "./model.ts";

import { getResultHonors } from "./scoreboard.ts";

const raceOrder = ["hakone", "all-japan", "izumo"];

function buildHistoryIndex(db: Database) {
  const byId = <T extends { id: string }>(items: T[]) =>
    new Map(items.map((item) => [item.id, item]));
  return {
    entries: byId(db.entries),
    editions: byId(db.editions),
    sections: byId(db.sections),
    races: byId(db.races),
    teams: byId(db.teams),
    universities: byId(db.universities),
    athletes: byId(db.athletes),
    sources: byId(db.sources),
    resultsByAthlete: Map.groupBy(db.results, (result) => result.athleteId),
    needsReview: new Set(db.identities
      .filter((identity) => identity.status === "needs-review")
      .map((identity) => identity.athleteId)),
  };
}

// Each immutable catalog has its own athlete IDs after identity merges.
type HistoryIndex = ReturnType<typeof buildHistoryIndex>;
const historyIndexes = new WeakMap<Database, HistoryIndex>();

function historyIndex(db: Database): HistoryIndex {
  const cached = historyIndexes.get(db);
  if (cached) return cached;
  const index = buildHistoryIndex(db);
  historyIndexes.set(db, index);
  return index;
}

function historyRows(index: HistoryIndex, results: Database["results"]): ResultRow[] {
  const { entries, editions, sections, races, teams, universities, athletes, sources } = index;
  return results
    .map((result) => {
      const entry = entries.get(result.entryId)!;
      const edition = editions.get(entry.editionId)!;
      return {
        ...result,
        entry,
        edition,
        section: sections.get(result.sectionId)!,
        race: races.get(edition.raceId)!,
        team: teams.get(entry.teamId)!,
        university: entry.universityId
          ? universities.get(entry.universityId)!
          : null,
        athlete: athletes.get(result.athleteId)!,
        source: sources.get(result.sourceId)!,
      };
    })
    .sort(
      (a, b) =>
        b.edition.date.localeCompare(a.edition.date) ||
        a.edition.id.localeCompare(b.edition.id) ||
        a.section.number - b.section.number ||
        a.id.localeCompare(b.id),
    );
}

function sourceReferences(
  db: Database,
  ids: (string | null | undefined)[],
): Source[] {
  const selected = new Set(ids);
  return allSources(db).filter((source) => selected.has(source.id));
}

function rowSourceIds(rows: ResultRow[]): (string | null | undefined)[] {
  return rows.flatMap((row) => [
    row.sourceId,
    row.participationSourceId,
    ...(getResultHonors(row.id)?.sourceIds ?? []),
  ]);
}

export { representedUniversityId };

export interface AthleteArchive {
  athlete: Athlete;
  rosterAffiliations: (NonNullable<ReturnType<typeof rosterProfile>>["identitySources"][number] & { university: University })[];
  supplement: AthleteProfileSupplement | null;
  groups: { race: Race; rows: ResultRow[] }[];
  universities: { university: University; years: number[]; starts: number }[];
  starts: number;
  seasons: number[];
  showTeams: boolean;
  needsReview: boolean;
  sources: Source[];
}

export function athleteArchive(
  db: Database,
  id: string,
): AthleteArchive | null {
  const athleteId = publishedAthleteId(db, id);
  const index = historyIndex(db);
  const athlete = index.athletes.get(athleteId);
  if (!athlete) return null;
  const supplement = athleteSupplementFor(athleteId);
  const rows = historyRows(index, index.resultsByAthlete.get(athleteId) ?? []);
  const universities = db.universities
    .flatMap((university) => {
      const starts = rows.filter(
        (row) => representedUniversityId(row) === university.id,
      );
      return starts.length
        ? [
            {
              university,
              years: [...new Set(starts.map((row) => row.edition.year))].sort(
                (a, b) => a - b,
              ),
              starts: starts.length,
            },
          ]
        : [];
    })
    .sort(
      (a, b) =>
        a.years[0] - b.years[0] ||
        a.university.id.localeCompare(b.university.id),
    );
  const races = [...db.races].sort((a, b) => {
    const order = (id: string) =>
      raceOrder.includes(id) ? raceOrder.indexOf(id) : raceOrder.length;
    return order(a.id) - order(b.id) || a.id.localeCompare(b.id);
  });
  return {
    athlete,
    rosterAffiliations: (rosterProfile(athleteId)?.identitySources ?? []).flatMap(evidence => {
      const university = db.universities.find(item => item.id === evidence.universityId);
      return university ? [{ ...evidence, university }] : [];
    }),
    supplement,
    groups: races.map((race) => ({
      race,
      rows: rows.filter((row) => row.race.id === race.id),
    })),
    universities,
    starts: rows.length,
    seasons: [...new Set(rows.map((row) => row.edition.seasonYear))].sort(
      (a, b) => a - b,
    ),
    showTeams:
      new Set(rows.map((row) => row.team.id)).size > 1 ||
      rows.some((row) => row.team.kind !== "university"),
    needsReview: index.needsReview.has(athleteId),
    sources: sourceReferences(db, [
      athlete.sourceId,
      ...rowSourceIds(rows),
      ...athleteSupplementSourceIds(supplement),
    ]),
  };
}

export interface UniversityArchive {
  university: University;
  rosterAthletes: Athlete[];
  performances: { entry: Entry; edition: Edition; race: Race }[];
  athletes: {
    athlete: Athlete;
    years: number[];
    starts: number;
    selectionStarts: number;
  }[];
  starts: number;
  selectionStarts: number;
  raceCount: number;
  sources: Source[];
}

export function universityArchive(
  db: Database,
  universityId: string,
): UniversityArchive | null {
  const university = db.universities.find((item) => item.id === universityId);
  if (!university) return null;
  const rows = historyRows(historyIndex(db), db.results).filter(
    (row) => representedUniversityId(row) === universityId,
  );
  // A selection runner's home university does not inherit the selection team's result.
  const performances = db.entries
    .filter((entry) => entry.universityId === universityId)
    .map((entry) => {
      const edition = db.editions.find((item) => item.id === entry.editionId)!;
      return {
        entry,
        edition,
        race: db.races.find((item) => item.id === edition.raceId)!,
      };
    })
    .sort(
      (a, b) =>
        b.edition.date.localeCompare(a.edition.date) ||
        a.entry.id.localeCompare(b.entry.id),
    );
  const athleteIds = new Set(rows.map((row) => row.athleteId));
  const athletes = db.athletes
    .filter((athlete) => athleteIds.has(athlete.id))
    .map((athlete) => {
      const starts = rows.filter((row) => row.athleteId === athlete.id);
      return {
        athlete,
        years: [...new Set(starts.map((row) => row.edition.year))].sort(
          (a, b) => a - b,
        ),
        starts: starts.length,
        selectionStarts: starts.filter((row) => row.team.kind !== "university")
          .length,
      };
    })
    .sort(
      (a, b) =>
        a.athlete.name.localeCompare(b.athlete.name, "ja") ||
        a.athlete.id.localeCompare(b.athlete.id),
    );
  return {
    university,
    rosterAthletes: officialRosterAthletes(db, universityId),
    performances,
    athletes,
    starts: rows.length,
    selectionStarts: rows.filter((row) => row.team.kind !== "university")
      .length,
    raceCount: new Set(rows.map((row) => row.race.id)).size,
    sources: sourceReferences(db, [
      university.sourceId,
      ...rowSourceIds(rows),
      ...performances.flatMap(({ entry }) => [
        entry.sourceId,
        entry.finalRankSourceId,
        entry.totalTimeSourceId,
      ]),
    ]),
  };
}

export function yearRange(years: number[]): string {
  if (!years.length) return "尚未收录";
  const ordered = [...years].sort((a, b) => a - b);
  return ordered[0] === ordered.at(-1)
    ? String(ordered[0])
    : `${ordered[0]}—${ordered.at(-1)}`;
}

/** Published roster observations, separate from historical race representation. */
export function officialRosterAthletes(db: Database, universityId: string) {
  const ids = new Set(roster.profiles.filter(profile => officialRosterRole(profile.athleteId)?.status !== "ROLE_UNCONFIRMED" && profile.identitySources.some(
    source => source.universityId === universityId,
  )).map(profile => profile.athleteId));
  return db.athletes.filter(athlete => ids.has(athlete.id));
}

export function searchAthleteDirectory(db: Database, query: string) {
  return publishedAthletes(db).filter(athleteNameMatcher(db, query))
    .sort((a, b) => a.name.localeCompare(b.name, "ja") || a.id.localeCompare(b.id));
}

const directoryRaceNames = new Map([
  ["hakone", "箱根"],
  ["all-japan", "全日本"],
  ["izumo", "出云"],
]);

interface DirectorySources {
  profiles?: typeof roster.profiles;
  performances?: readonly Pick<Performance, "athleteId" | "universityId" | "status" | "timeMilliseconds">[];
}

/** Enrich in search order, joining each source by stable ID only. */
export function athleteDirectoryRows(
  db: Database,
  athletes: Athlete[],
  { profiles = roster.profiles, performances = ordinary.results }: DirectorySources = {},
) {
  const rows = athletes.map(athlete => ({
    athlete,
    schools: new Set<string>(),
    roster: [] as string[],
    starts: [] as string[],
    finishedCount: 0,
  }));
  if (!rows.length) return rows;
  const byId = new Map(rows.map(row => [row.athlete.id, row]));
  const universities = new Map(db.universities.map(u => [u.id, u.name]));

  for (const profile of profiles) {
    const row = byId.get(profile.athleteId);
    if (!row) continue;
    const pending = officialRosterRole(profile.athleteId)?.status === "ROLE_UNCONFIRMED";
    for (const source of profile.identitySources) {
      const school = universities.get(source.universityId);
      if (!school) continue;
      row.schools.add(school);
      const kind = source.sourceId.startsWith("roster-hakone103-qualifier-")
        ? "箱根预选赛报名" : "官方名册";
      const label = `${school} · ${kind} · ${source.season ?? "年度未标注"}${pending ? " · 角色待确认" : ""}`;
      if (!row.roster.includes(label)) row.roster.push(label);
    }
  }

  const index = historyIndex(db);
  const results = [...byId.keys()].flatMap(id => index.resultsByAthlete.get(id) ?? []);
  for (const start of historyRows(index, results)) {
    const race = directoryRaceNames.get(start.race.id) ?? start.race.name;
    const schoolId = representedUniversityId(start);
    const school = schoolId && universities.get(schoolId);
    const row = byId.get(start.athleteId)!;
    if (school) row.schools.add(school);
    const team = start.team.name;
    const affiliation = school && school !== team ? `${team}（${school}）` : team;
    row.starts.push(
      `${race} ${start.edition.year} · ${start.section.number}区 · ${affiliation}`,
    );
  }

  // Match the eligibility used for known bests, but count every valid finish.
  for (const { athleteId, universityId, status, timeMilliseconds } of performances) {
    const row = byId.get(canonicalAthleteId(athleteId));
    if (row && status === "finished" && timeMilliseconds !== null &&
        Number.isSafeInteger(timeMilliseconds) && timeMilliseconds > 0) {
      row.finishedCount++;
      const school = universityId && universities.get(universityId);
      if (school) row.schools.add(school);
    }
  }
  return rows;
}

/** Rank the complete match set before pagination. Ties keep the name and ID order. */
// The navigation search accepts universities as well as athletes. Keep the
// two result types separate, including distinct schools with similar names.
export function universityDirectoryMatches(db: Database, query: string) {
  const key = normalizeName(query).replace(/大学$/, "大");
  return key ? db.universities.filter(u => normalizeName(u.name).replace(/大学$/, "大") === key) : [];
}

export function rankedDirectoryMatches(db: Database, query: string) {
  const key = normalizeName(query);
  if (!key) return [];
  const rows = athleteDirectoryRows(db, searchAthleteDirectory(db, query));
  return rows.map(({ athlete, schools, starts, finishedCount }) => {
    const name = normalizeName(athlete.name);
    const match = name === key ? 2 : name.startsWith(key) ? 1 : 0;
    const raced = starts.length > 0 || finishedCount > 0;
    return { athlete, schools: [...schools], match, raced };
  }).sort((a, b) =>
    b.match - a.match ||
    Number(b.schools.length > 0) - Number(a.schools.length > 0) ||
    Number(b.raced) - Number(a.raced),
  );
}
