/** Ordinary race results are independent of ekiden SectionResult and declared PBs. */
import store from "../data/performances/results.json" with { type: "json" };
import { canonicalAthleteId, canonicalRegistration } from "./athlete-merges.ts";
export type PerformanceResult = (typeof store.results)[number];
export function athletePerformances(athleteId: string): PerformanceResult[] {
  const primaryId = canonicalAthleteId(athleteId);
  return store.results.filter(r => canonicalAthleteId(r.athleteId) === primaryId)
    .map(r => ({ ...structuredClone(r), ...canonicalRegistration(r.athleteId, r.registeredName) }))
    .sort((a, b) => b.date.localeCompare(a.date) || a.id.localeCompare(b.id));
}
export function performanceImportBatches() { return structuredClone(store.batches); }

function isFinish(r: PerformanceResult) {
  return r.status === "finished" && Number.isSafeInteger(r.timeMilliseconds) && r.timeMilliseconds > 0;
}

export function ordinaryUniversityIds() {
  return new Set(store.results.filter(isFinish).map(r => r.universityId));
}

/** An observed race affiliation does not imply membership of today's roster. */
export function universityFinishers(universityId: string) {
  const people = new Map<string, { id: string; name: string; finishes: number }>();
  for (const r of store.results) {
    if (r.universityId !== universityId || !isFinish(r)) continue;
    const { athleteId: id, registeredName } = canonicalRegistration(r.athleteId, r.registeredName);
    const person = people.get(id) ?? { id, name: registeredName, finishes: 0 };
    person.finishes++;
    people.set(id, person);
  }
  return [...people.values()].sort((a, b) => a.name.localeCompare(b.name, "ja") || a.id.localeCompare(b.id));
}
