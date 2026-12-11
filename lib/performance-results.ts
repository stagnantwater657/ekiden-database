/** Ordinary race results are independent of ekiden SectionResult and declared PBs. */
import store from "../data/performances/results.json" with { type: "json" };
import { canonicalAthleteId } from "./athlete-merges.ts";
export type PerformanceResult = (typeof store.results)[number];
export function athletePerformances(athleteId: string): PerformanceResult[] {
  const primaryId = canonicalAthleteId(athleteId);
  return store.results.filter((r) => r.athleteId === primaryId)
    .map((r) => structuredClone(r)).sort((a, b) => b.date.localeCompare(a.date) || a.id.localeCompare(b.id));
}
export function performanceImportBatches() { return structuredClone(store.batches); }
