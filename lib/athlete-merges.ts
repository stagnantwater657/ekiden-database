import manifest from "../data/registry/athlete-merges.json" with { type: "json" };
import { normalizeName } from "./identity.ts";
import type { Database } from "./model.ts";

// Resolve only explicitly reviewed IDs. Never infer identity from a search string.
function indexMerges(plan: typeof manifest) {
  if (plan.schemaVersion !== 1) throw new Error("Unsupported athlete merge version");
  const seen = new Set<string>();
  const redirects = new Map<string, string>();
  for (const { primaryId, sameSchoolIds, selectionIds } of plan.groups) {
    if (!sameSchoolIds.length) throw new Error("Missing same-school merge evidence");
    for (const id of [primaryId, ...sameSchoolIds, ...selectionIds]) {
      if (seen.has(id)) throw new Error(`Overlapping athlete merge: ${id}`);
      seen.add(id);
      if (id !== primaryId) redirects.set(id, primaryId);
    }
  }
  return redirects;
}

const redirects = indexMerges(manifest);
export function canonicalAthleteId(id: string) {
  return redirects.get(id) ?? id;
}

/** Resolve the published catalog only. Edition snapshots and original decisions stay intact. */
export function mergedCatalog(db: Database, plan = manifest): Database {
  const aliases = indexMerges(plan);
  const resolve = (id: string) => aliases.get(id) ?? id;
  const athletes = new Map(db.athletes.map(a => [a.id, a]));
  const entries = new Map(db.entries.map(e => [e.id, e]));
  const teams = new Map(db.teams.map(t => [t.id, t]));
  for (const group of plan.groups) {
    const editions = new Set<string>();
    const birthDates = new Set<string>();
    for (const id of [group.primaryId, ...group.sameSchoolIds, ...group.selectionIds]) {
      const athlete = athletes.get(id);
      if (!athlete || normalizeName(athlete.name) !== normalizeName(group.name))
        throw new Error(`Unknown or mismatched athlete: ${id}`);
      if (athlete.birthDate) birthDates.add(athlete.birthDate);
      if (birthDates.size > 1) throw new Error(`Conflicting birth dates: ${id}`);
      const starts = db.results.filter(r => r.athleteId === id);
      const schools = new Set<string>();
      for (const row of starts) {
        const entry = entries.get(row.entryId)!;
        if (editions.has(entry.editionId)) throw new Error(`Duplicate edition start: ${id}`);
        editions.add(entry.editionId);
        if (entry.universityId) schools.add(entry.universityId);
        if (row.representingUniversityId) schools.add(row.representingUniversityId);
        if (!entry.universityId && !row.representingUniversityId &&
          teams.get(entry.teamId)?.kind !== "association-selection")
          throw new Error(`Invalid selection team: ${id}`);
      }
      const validSchool = group.selectionIds.includes(id)
        ? schools.size === 0
        : schools.size === 1 && schools.has(group.universityId);
      if (!starts.length || !validSchool)
        throw new Error(`Conflicting athlete affiliation: ${id}`);
    }
  }
  return {
    ...db,
    athletes: db.athletes.filter(a => !aliases.has(a.id)),
    results: db.results.map(r => ({ ...r, athleteId: resolve(r.athleteId) })),
    identities: db.identities.map(row => {
      const athleteId = resolve(row.athleteId);
      const candidates = new Set(row.candidateIds.map(resolve));
      // Empty candidate lists can represent unrelated issues such as an unverified spelling.
      const resolved = row.status === "needs-review" && candidates.size === 1 && candidates.has(athleteId);
      if (row.status === "needs-review" && !resolved) candidates.delete(athleteId);
      return {
        ...row,
        athleteId,
        candidateIds: [...candidates],
        status: resolved ? "confirmed" : row.status,
        reason: resolved ? `按同校归并表关联至 ${athleteId}，原身份与判断见届次记录 ${row.recordId}。` : row.reason,
      };
    }),
  };
}
