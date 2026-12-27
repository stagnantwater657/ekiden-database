import meetData from "../data/performances/meet-specifications.json" with { type: "json" };
import { canonicalAthleteId } from "./athlete-merges.ts";
import { athleteNameMatcher } from "./athlete-search.ts";
import { allRunners, entryTime } from "./hakone-board.ts";
import { normalizeSchool } from "./compare-schools.ts";
import { normalizeName } from "./identity.ts";
import type { Database } from "./model.ts";
import { ordinaryResultsStore } from "./ordinary-data.ts";
import { performanceBests, type BestSeries } from "./performance-bests.ts";
import { athleteArchive } from "./profiles.ts";
import { formatTime, type QueryParams } from "./query.ts";
import { additions, officialRosterRole } from "./roster-registry.ts";
import { getResultHonors } from "./scoreboard.ts";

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
const registrations = new Map(allRunners.flatMap(runner =>
  runner.athleteId ? [[canonicalAthleteId(runner.athleteId), runner] as const] : []));
const compactName = (name: string) => name.normalize("NFKC").replace(/\s/g, "");

// Keep references to the ordinary store on the server. Only resolve bests for
// the two selected cards, never for every athlete returned by a name search.
function buildIndex(db: Database) {
  const performances = Map.groupBy(ordinaryResultsStore.results, r => canonicalAthleteId(r.athleteId));
  const pending = new Set(db.identities.filter(i => i.status === "needs-review").map(i => i.athleteId));
  const cleared = new Map(db.identities.filter(i => i.status !== "needs-review").map(i => [i.recordId, i.athleteId]));
  const schools = new Map(db.universities.map(u => [u.id, u.name]));
  const entries = new Map(db.entries.map(e => [e.id, e.universityId]));
  const affiliation = new Map<string, string>();
  for (const start of db.results) {
    const school = start.representingUniversityId ?? entries.get(start.entryId);
    if (school && cleared.get(start.id) === start.athleteId) affiliation.set(start.athleteId, school);
  }
  for (const profile of additions.profiles) {
    const latest = profile.identitySources.at(-1);
    if (latest) affiliation.set(profile.athleteId, latest.universityId);
  }
  const cards = new Map(db.athletes.map(a => [a.id, a]));
  const directory = new Map<string, { id: string; name: string; school: string; grade?: number }>();
  // List current Hakone entries first, then other published cards.
  for (const id of [...registrations.keys(), ...cards.keys()]) {
    const card = cards.get(id);
    if (!card || directory.has(id) || officialRosterRole(id)?.status === "ROLE_UNCONFIRMED") continue;
    if (pending.has(id) && !affiliation.has(id)) continue;
    const registration = registrations.get(id);
    const uid = affiliation.get(id) ?? performances.get(id)?.[0]?.universityId;
    directory.set(id, {
      id, name: compactName(registration?.name ?? card.name),
      school: registration?.team ?? normalizeSchool((uid && schools.get(uid)) ?? "暂无大学资料"),
      grade: registration?.grade,
    });
  }
  const searchKeys = new Map([...directory.values()].map(row =>
    [row.id, normalizeName(row.name + "·" + row.school).replaceAll("大学", "大")]));
  return { performances, pending, cleared, cards, directory, searchKeys };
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

function searchCompareAthletes(db: Database, params: QueryParams, left: string, right: string) {
  const side = params.pick;
  if (side !== "left" && side !== "right") return null;
  const excluded = side === "left" ? right : left;
  const { directory, cards, searchKeys } = indexFor(db);
  const query = typeof params.q === "string" ? params.q.slice(0, 80) : "";
  const key = normalizeName(query).replaceAll("大学", "大");
  const matches = athleteNameMatcher(db, key);
  const rows = [...directory.values()].filter(row => row.id !== excluded && (
    !key || matches(cards.get(row.id)!) || searchKeys.get(row.id)!.includes(key)
  ));
  const pages = Math.max(1, Math.ceil(rows.length / 32));
  const page = Math.max(1, Math.min(pages, Math.floor(Number(params.page)) || 1));
  return { side, query, rows: rows.slice((page - 1) * 32, page * 32), total: rows.length, page, pages };
}

function comparisonCard(db: Database, id: string, event: CompareEvent, asOf: string) {
  const { directory, performances, pending, cleared } = indexFor(db);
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
    const eligibility = r.entry.rankingEligibility ?? (r.team.kind === "university" ? "official" : "reference");
    // Legacy ranked splits omit status. Printed reference ranks are never official.
    if (!races.has(race.id) || cleared.get(r.id) !== id || eligibility !== "official" ||
        r.entry.status !== "finished" || (r.status !== undefined && r.status !== "finished") ||
        !r.rank || !r.timeSeconds || r.edition.date > asOf) return [];
    const honors = getResultHonors(r.id);
    return [{
      sectionId: r.sectionId, section: r.section.number, race: races.get(race.id)!,
      year: r.edition.year, date: r.edition.date, time: formatTime(r.timeSeconds), rank: r.rank,
      award: !!honors?.sectionAward, record: !!honors?.sectionRecord,
    }];
  })).sort((a, b) => b.date.localeCompare(a.date));
  return { ...runner, entryTimes: entry?.times.map((cs, i) => entryTime(cs, i)), marks, legs };
}
export type ComparisonCard = ReturnType<typeof comparisonCard>;

export function compareAthletes(db: Database, params: QueryParams, asOf: string) {
  const { directory } = indexFor(db);
  const resolve = (value: QueryParams[string]) => {
    const id = canonicalAthleteId(typeof value === "string" ? value.trim() : "");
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
