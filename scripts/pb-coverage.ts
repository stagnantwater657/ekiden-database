import { database } from "../data/index.ts";
import { mergedCatalog } from "../lib/athlete-merges.ts";
import { athleteArchive } from "../lib/profiles.ts";
import { events } from "../lib/pb-marks.ts";
import { profileBests, profileCandidates } from "../lib/profile-bests.ts";

// Read-only. Counts are athlete × event slots; a separate indoor time isn't a seventh slot.
const db = mergedCatalog(database);
const starters = new Set(db.results.map(r => r.athleteId));
const coverage = events.map(([event]) => ({
  event, verified: 0, displayed: 0, starters: 0, declared: 0, updateHints: 0,
}));
const review: object[] = [];
const missing: object[] = [];
let withMark = 0, alreadyVerified = 0, coveredStarters = 0, verifiedStarters = 0;

for (const athlete of db.athletes) {
  const profile = athleteArchive(db, athlete.id)!;
  const slots = profileBests(profile);
  const all = profileCandidates(profile);
  const started = starters.has(athlete.id);
  const id = {id: athlete.id, name: athlete.name, starts: profile.starts};
  if (profile.supplement?.personalBests.length) {
    alreadyVerified++;
    if (started) verifiedStarters++;
  }
  if (slots.some(s => s.best || s.indoor)) {
    withMark++;
    if (started) coveredStarters++;
  }
  for (const [i, slot] of slots.entries()) {
    const {event, best, indoor, absent} = slot;
    const counter = coverage[i];
    if (profile.supplement?.personalBests.some(pb => pb.event === event)) counter.verified++;
    if (best || indoor) {
      counter.displayed++;
      if (started) counter.starters++;
    }
    if (best?.kind === "official" || indoor?.kind === "official") counter.declared++;
    if (best?.faster || indoor?.faster) counter.updateHints++;
    const claims = all.filter(m => m.event === event && m.kind === "official");
    if (!best && !indoor && !absent) {
      if (claims.length) review.push({...id, event, reason: "contradictory-declarations",
        claims: claims.map(m => ({time:m.time, asOf:m.asOf, url:m.url}))});
      else if (started) missing.push({...id, event});
    }
    for (const m of claims) {
      const current = m.indoor ? indoor : best;
      if (absent || (current?.kind === "verified" && m.timeMilliseconds < current.timeMilliseconds))
        review.push({...id, event, reason: absent ? "verified-absent" : "faster-claim",
          current: current?.time, candidate: m.time, source: m.url, locator: m.locator});
    }
  }
}

console.log(JSON.stringify({
  athletes: db.athletes.length, alreadyVerified, withMark, starters: starters.size, verifiedStarters,
  coveredStarters, coverage, conflicts: review.length, missingStarterSlots: missing.length,
  ...(process.argv.includes("--details") && {review, missing}),
}, null, 2));
