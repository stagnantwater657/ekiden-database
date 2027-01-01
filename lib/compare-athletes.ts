import meetData from "../data/performances/meet-specifications.json" with { type: "json" };
import { athleteNameMatcher } from "./athlete-search.ts";
import { allRunners, entryTime } from "./hakone-board.ts";
import { normalizeSchool } from "./compare-schools.ts";
import { nameSearchKey } from "./search-key.ts";
import type { Database } from "./model.ts";
import { ordinaryResultsStore } from "./ordinary-data.ts";
import { performanceBests, type BestSeries } from "./performance-bests.ts";
import { athleteArchive } from "./profiles.ts";
import { publishedAthleteId, publishedAthletes } from "./published-cards.ts";
import { formatTime, type QueryParams } from "./query.ts";
import { additions, officialRosterRole } from "./roster-registry.ts";
import { getResultHonors } from "./scoreboard.ts";
import { isRankedSectionFinish } from "./section-leaders.ts";

export type CompareEvent = "5000m" | "10000m" | "half-marathon";
export type CompareSpec = BestSeries["spec"];
const featured = [
  { left: "athlete-aj24-01-5", right: "athlete-aj24-04-5", label: "野中 × ムチーニ" },
  { left: "athlete-aj24-05-5", right: "athlete-aj24-12-2", label: "山口 × 岡田" },
  { left: "athlete-aj24-01-5", right: "athlete-aj25-04-2", label: "野中 × 小池" },
];
const races = new Map([
  ["hakone", "箱根驿传"], ["all-japan", "全日本大学驿传"], ["izumo", "出云驿传"],
]);
const compactName = (name: string) => name.normalize("NFKC").replace(/\s/g, "");
type DirectoryRow = {
  id: string; name: string; school: string; schools: string[];
  grade?: number; entryTeam?: string;
};

// Keep references to the ordinary store on the server. Only resolve bests for
// the two selected cards, never for every athlete returned by a name search.
function buildIndex(db: Database) {
  const registrations = new Map(allRunners.flatMap(runner =>
    runner.athleteId ? [[publishedAthleteId(db, runner.athleteId), runner] as const] : []));
  const performances = Map.groupBy(ordinaryResultsStore.results, r => publishedAthleteId(db, r.athleteId));
  const pending = new Set(db.identities.filter(i => i.status === "needs-review").map(i => i.athleteId));
  const cleared = new Map(db.identities.filter(i => i.status !== "needs-review").map(i => [i.recordId, i.athleteId]));
  const schools = new Map(db.universities.map(u => [u.id, u.name]));
  const entries = new Map(db.entries.map(e => [e.id, e]));
  const dates = new Map(db.editions.map(e => [e.id, e.date]));
  const affiliations = new Map<string, Map<string, string>>();
  function addSchool(id: string, uid: string, date = "") {
    const name = schools.get(uid);
    if (!name) return;
    const names = affiliations.get(id) ?? new Map<string, string>();
    const label = normalizeSchool(name);
    if (!names.has(label) || names.get(label)! < date) names.set(label, date);
    affiliations.set(id, names);
  }
  for (const start of db.results) {
    const entry = entries.get(start.entryId);
    const school = start.representingUniversityId ?? entry?.universityId;
    if (entry && school && cleared.get(start.id) === start.athleteId)
      addSchool(start.athleteId, school, dates.get(entry.editionId));
  }
  for (const profile of additions.profiles) {
    for (const source of profile.identitySources) addSchool(profile.athleteId, source.universityId);
  }
  const cards = new Map(publishedAthletes(db).map(a => [a.id, a]));
  const directory = new Map<string, DirectoryRow>();
  const searchKeys = new Map<string, string>();
  // List current Hakone entries first, then other published cards.
  for (const id of [...registrations.keys(), ...cards.keys()]) {
    const card = cards.get(id);
    if (!card || directory.has(id) || officialRosterRole(id)?.status === "ROLE_UNCONFIRMED") continue;
    if (pending.has(id) && !affiliations.has(id)) continue;
    const registration = registrations.get(id);
    // A selection team identifies this entry, never a university. Keep every
    // documented school searchable, even when the runner later changed teams.
    if (!pending.has(id)) {
      for (const row of performances.get(id) ?? []) addSchool(id, row.universityId, row.date);
    }
    // Use the latest dated start for the kit when no university entered the runner.
    const names = [...(affiliations.get(id) ?? [])]
      .sort(([, a], [, b]) => a.localeCompare(b)).map(([name]) => name);
    const entryTeam = registration?.team;
    const entrySchool = entryTeam === "关东学生联合" ? undefined : entryTeam;
    if (entrySchool && !names.includes(entrySchool)) names.push(entrySchool);
    const school = entrySchool ?? names.at(-1) ?? "暂无大学资料";
    const name = compactName(card.name);
    directory.set(id, { id, name, school, schools: names, entryTeam, grade: registration?.grade });
    const terms = [name, registration?.name, entryTeam, ...names].filter(Boolean);
    searchKeys.set(id, nameSearchKey(terms.join("·")).replaceAll("大学", "大"));
  }
  return { performances, pending, cleared, cards, directory, searchKeys, registrations };
}

const indexes = new WeakMap<Database, ReturnType<typeof buildIndex>>();
function indexFor(db: Database) {
  let index = indexes.get(db);
  if (!index) {
    index = buildIndex(db);
    indexes.set(db, index);
  }
  return index;
}

export function canCompareAthlete(db: Database, id: string): boolean {
  return indexFor(db).directory.has(publishedAthleteId(db, id.trim()));
}

function searchCompareAthletes(db: Database, params: QueryParams, left: string, right: string) {
  const side = params.pick;
  if (side !== "left" && side !== "right") return null;
  const excluded = side === "left" ? right : left;
  const { directory, cards, searchKeys } = indexFor(db);
  const query = typeof params.q === "string" ? params.q.slice(0, 80) : "";
  const key = nameSearchKey(query).replaceAll("大学", "大");
  const matches = athleteNameMatcher(db, key);
  const rows = [...directory.values()].filter(row => row.id !== excluded && (
    !key || matches(cards.get(row.id)!) || searchKeys.get(row.id)!.includes(key)
  ));
  const pages = Math.max(1, Math.ceil(rows.length / 32));
  const page = Math.max(1, Math.min(pages, Math.floor(Number(params.page)) || 1));
  return { side, query, rows: rows.slice((page - 1) * 32, page * 32), total: rows.length, page, pages };
}

function comparisonCard(db: Database, id: string, event: CompareEvent, asOf: string) {
  const { directory, performances, pending, cleared, registrations } = indexFor(db);
  const runner = directory.get(id)!;
  const entry = registrations.get(id);
  const rows = pending.has(id) ? [] : (performances.get(id) ?? [])
    .filter(r => r.universityId && r.event === event)
    .map(r => r.athleteId === id ? r : { ...r, athleteId: id });
  // No self-reported marks, corporate results or relay splits enter this series.
  const marks = performanceBests(id, rows, meetData.meets, asOf).flatMap(({ spec, seasons }) =>
    Object.entries(seasons).flatMap(([year, best]) => best.map(mark => ({
      year: Number(year), spec, time: mark.time, ms: mark.ms, date: mark.date,
      dateEnd: mark.dateEnd, meet: mark.meet, url: mark.url,
    }))))
    .sort((a, b) => b.year - a.year || a.date.localeCompare(b.date));

  const legs = athleteArchive(db, id)!.groups.flatMap(({ race, rows }) => rows.flatMap(r => {
    if (!races.has(race.id) || cleared.get(r.id) !== id || r.edition.date > asOf ||
        !isRankedSectionFinish(r, r.entry, r.team)) return [];
    const honors = getResultHonors(r.id);
    return [{
      sectionId: r.sectionId, section: r.section.number, race: races.get(race.id)!,
      year: r.edition.year, date: r.edition.date, time: formatTime(r.timeSeconds), rank: r.rank,
      award: !!honors?.sectionAward, record: !!honors?.sectionRecord, recordTie: !!honors?.sectionRecordTie,
    }];
  })).sort((a, b) => b.date.localeCompare(a.date));
  return { ...runner, entryName: entry?.name, entryTimes: entry?.times.map((cs, i) => entryTime(cs, i)), marks, legs };
}
export type ComparisonCard = ReturnType<typeof comparisonCard>;

export function compareAthletes(db: Database, params: QueryParams, asOf: string) {
  const { directory } = indexFor(db);
  const resolve = (value: QueryParams[string]) => {
    const id = publishedAthleteId(db, typeof value === "string" ? value.trim() : "");
    return directory.has(id) ? id : undefined;
  };
  const defaults = featured[0];
  const requestedRight = resolve(params.right);
  const left = resolve(params.left) ?? (requestedRight === defaults.left ? defaults.right : defaults.left);
  const right = requestedRight && requestedRight !== left ? requestedRight :
    left === defaults.right ? defaults.left : defaults.right;
  const event: CompareEvent = params.event === "10000m" || params.event === "half-marathon" ? params.event : "5000m";
  return {
    event, featured, asOf, search: searchCompareAthletes(db, params, left, right),
    left: comparisonCard(db, left, event, asOf),
    right: comparisonCard(db, right, event, asOf),
  };
}
export type AthleteComparison = ReturnType<typeof compareAthletes>;
