import { corporateTrackCount } from "./corporate-results.ts";
import type { Database } from "./model.ts";
import { ordinaryResultsStore } from "./ordinary-data.ts";
import { publishedAthletes } from "./published-cards.ts";

export function siteCoverage(db: Database) {
  const universityTrack = ordinaryResultsStore.results.filter(
    r => r.surface === "track" && r.status === "finished",
  ).length;
  return {
    athletes: publishedAthletes(db).length,
    starts: db.results.length,
    track: universityTrack + corporateTrackCount(),
  };
}
