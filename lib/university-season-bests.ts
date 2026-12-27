import meetData from "../data/performances/meet-specifications.json" with { type: "json" };
import { canonicalAthleteId } from "./athlete-merges.ts";
import type { MeetSpecification, Performance } from "./best-performances.ts";
import type { Athlete, IdentityDecision } from "./model.ts";
import { ordinaryResultsStore } from "./ordinary-data.ts";
import { events, type EventName } from "./pb-marks.ts";
import { performanceBests, type BestSeries, type RaceMark } from "./performance-bests.ts";
import type { QueryParams } from "./query.ts";
import { officialRosterRole } from "./roster-registry.ts";

type Catalog = {
  athletes: readonly Pick<Athlete, "id" | "name">[];
  identities: readonly Pick<IdentityDecision, "athleteId" | "status">[];
};
export type SchoolRanking = {
  event: EventName;
  season: number;
  spec: BestSeries["spec"];
  rows: { athleteId: string; name: string; rank: number; marks: RaceMark[] }[];
};

/** Only the official university finishes on the race sheet can establish a school SB. */
export function universitySeasonBests(
  db: Catalog,
  universityId: string,
  asOf: string,
  results: readonly Performance[] = ordinaryResultsStore.results,
  meets: readonly MeetSpecification[] = meetData.meets,
): SchoolRanking[] {
  if (!universityId) return [];
  const byAthlete = new Map<string, Performance[]>();
  for (const row of results) {
    if (row.universityId !== universityId) continue;
    const id = canonicalAthleteId(row.athleteId);
    const finishes = byAthlete.get(id) ?? [];
    finishes.push(id === row.athleteId ? row : { ...row, athleteId: id });
    byAthlete.set(id, finishes);
  }
  if (!byAthlete.size) return [];
  for (const identity of db.identities) {
    if (identity.status === "needs-review") byAthlete.delete(canonicalAthleteId(identity.athleteId));
  }

  const groups = new Map<string, SchoolRanking>();
  for (const { id, name } of db.athletes) {
    const finishes = byAthlete.get(id);
    if (!finishes || officialRosterRole(id)?.status === "ROLE_UNCONFIRMED") continue;
    // Resolve each card once, with no roster declarations, corporate races or relay splits.
    for (const { event, spec, seasons } of performanceBests(id, finishes, meets, asOf)) {
      for (const [year, marks] of Object.entries(seasons)) {
        const key = [event, year, spec].join("/");
        const group: SchoolRanking = groups.get(key) ?? { event, season: Number(year), spec, rows: [] };
        marks.sort((a, b) => a.date.localeCompare(b.date) || a.id.localeCompare(b.id));
        group.rows.push({ athleteId: id, name, rank: 0, marks });
        groups.set(key, group);
      }
    }
  }

  for (const { rows } of groups.values()) {
    rows.sort((a, b) => a.marks[0].ms - b.marks[0].ms ||
      a.name.localeCompare(b.name, "ja") || a.athleteId.localeCompare(b.athleteId));
    rows.forEach((row, index) => {
      const previous = rows[index - 1];
      row.rank = previous?.marks[0].ms === row.marks[0].ms ? previous.rank : index + 1;
    });
  }
  // Start on a populated board even for schools without a start this season.
  const order: EventName[] = ["5000m", "10000m", "half-marathon", "1500m", "3000m", "marathon"];
  return [...groups.values()].sort((a, b) => b.season - a.season ||
    order.indexOf(a.event) - order.indexOf(b.event) || b.rows.length - a.rows.length ||
    a.spec.localeCompare(b.spec));
}

export function schoolRankingView(groups: SchoolRanking[], params: QueryParams) {
  const current = groups.find(group =>
    (params.event === undefined || params.event === group.event) &&
    (params.season === undefined || params.season === String(group.season)) &&
    (params.spec === undefined || params.spec === group.spec));
  if (!current) return null;

  // Every destination is an existing board. Keep the current season and venue where possible.
  const eventChoices = events.flatMap(([event, label]) => {
    const matches = groups.filter(group => group.event === event);
    const sameSeason = matches.filter(group => group.season === current.season);
    const group = sameSeason.find(group => group.spec === current.spec) ?? sameSeason[0] ?? matches[0];
    return group ? [{ label, group }] : [];
  });
  const bySeason = Map.groupBy(groups.filter(group => group.event === current.event), group => group.season);
  const seasonChoices = [...bySeason.values()].map(options =>
    options.find(group => group.spec === current.spec) ?? options[0]);
  const specChoices = bySeason.get(current.season)!;
  return { current, eventChoices, seasonChoices, specChoices };
}
