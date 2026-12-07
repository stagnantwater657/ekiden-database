/** Ordinary race results are independent of ekiden SectionResult and declared PBs. */
import store from "../data/performances/results.json" with { type: "json" };
export type PerformanceResult = (typeof store.results)[number];
export function athletePerformances(athleteId: string): PerformanceResult[] {
  return store.results.filter((r) => r.athleteId === athleteId)
    .map((r) => structuredClone(r)).sort((a, b) => b.date.localeCompare(a.date) || a.id.localeCompare(b.id));
}
export function performanceImportBatches() { return structuredClone(store.batches); }
