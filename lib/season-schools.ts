import { canonicalAthleteId } from "./athlete-merges.ts";
import type { Database } from "./model.ts";
import type { ordinaryResultsStore } from "./ordinary-data.ts";

export type SeasonSchool = {
  id: string;
  name: string;
  counts: number[];
  races: ({ place: number; seconds: number } | null)[];
};

// One best result per school, athlete and distance during the 2026 university season.
// In particular a 27-minute runner is not counted again for a slower 28-minute run.
export function seasonSchools(db: Database, results: typeof ordinaryResultsStore.results) {
  const best = new Map<string, Map<string, number>[]>();
  for (const r of results) {
    if (r.status !== "finished" || r.date < "2026-04-01" || r.date >= "2027-04-01") continue;
    const k = ["5000m", "10000m", "half-marathon"].indexOf(r.event);
    if (k < 0 || r.surface !== (k === 2 ? "road" : "track")) continue;
    if (!best.has(r.universityId)) best.set(r.universityId, [new Map(), new Map(), new Map()]);
    const marks = best.get(r.universityId)![k];
    const id = canonicalAthleteId(r.athleteId);
    marks.set(id, Math.min(marks.get(id) ?? Infinity, r.timeMilliseconds));
  }
  const schools: SeasonSchool[] = [];
  for (const {id, name} of db.universities) {
    const races = ["izumo-2026", "all-japan-2026"].map(edition => {
      const entry = db.entries.find(e => e.universityId === id && e.editionId === edition &&
        e.status === "finished" && e.rankingEligibility !== "reference");
      return entry?.finalRank && entry.totalTimeSeconds
        ? {place: entry.finalRank, seconds: entry.totalTimeSeconds} : null;
    });
    const counts = best.get(id)?.map((marks,k) => [...marks.values()].filter(ms =>
      k === 0 ? ms <= 840000 : k === 1 ? ms >= 1680000 && ms < 1740000 : ms <= 3840000,
    ).length) ?? [0,0,0];
    if (counts.some(Boolean) || races.some(Boolean)) schools.push({id, name, counts, races});
  }
  return schools;
}
