import { hakoneTeams } from "./hakone-2027.ts";
import { officialSectionRecords } from "./race-profile.ts";
import { priorSectionRecords } from "./prior-records.ts";
import { linkArchivedHolder } from "./history-checkpoints.ts";
import { linkedPrior, linkedRecord } from "./record-links.ts";
import { nameSearchKey } from "./search-key.ts";
import type { Athlete, Database, ResultRow } from "./model.ts";
import { officialRosterFact } from "./roster-registry.ts";

// Each immutable catalog has its own IDs, including any reviewed redirects.
const indexes = new WeakMap<Database, Map<string, string[]>>();

function nameIndex(db: Database) {
  const cached = indexes.get(db);
  if (cached) return cached;

  const names = new Map<string, string[]>();
  for (const athlete of db.athletes) {
    const reading = officialRosterFact(athlete.id, "reading")?.raw;
    const spellings = [athlete.name, ...(athlete.aliases ?? [])];
    if (reading) spellings.push(reading);
    names.set(athlete.id, [...new Set(spellings.map(nameSearchKey))]);
  }
  // Only a confirmed spelling tied to this exact start may extend a card.
  const starters = new Map(db.results.map(row => [row.id, row.athleteId]));
  for (const decision of db.identities) {
    if (decision.status !== "confirmed" ||
        starters.get(decision.recordId) !== decision.athleteId) continue;
    const spellings = names.get(decision.athleteId);
    const observed = nameSearchKey(decision.observedName);
    if (spellings && !spellings.includes(observed)) spellings.push(observed);
  }
  // Accept a printed spelling only on its reviewed card. No identity merges.
  function include(id: string | null, text: string) {
    const card = id && names.get(id);
    const spelling = nameSearchKey(text);
    if (card && spelling && !card.includes(spelling)) card.push(spelling);
  }
  for (const team of hakoneTeams) {
    for (const runner of team.runners) include(runner.athleteId, runner.name);
  }
  const records = [
    ...officialSectionRecords.map(record => linkedRecord(db, record)),
    ...priorSectionRecords.flatMap(record => linkedPrior(db, linkArchivedHolder(db, record))?.holders ?? []),
  ];
  for (const holder of records) {
    if (holder.resultId && starters.get(holder.resultId) === holder.athleteId) {
      include(holder.athleteId, holder.holderName);
    }
  }
  indexes.set(db, names);
  return names;
}

export function athleteNameMatcher(db: Database, query: string) {
  const key = nameSearchKey(query);
  if (!key) return () => true;
  const names = nameIndex(db);
  return (athlete: Athlete) =>
    names.get(athlete.id)?.some(name => name.includes(key)) ?? false;
}

/** A historical affiliation is an observed start, never a current roster claim. */
export function representedUniversityId(row: ResultRow): string | null {
  return row.representingUniversityId ?? row.entry.universityId;
}
