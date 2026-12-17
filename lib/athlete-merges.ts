import manifest from "../data/registry/athlete-merges.json" with { type: "json" };
import performances from "../data/performances/results.json" with { type: "json" };
import policy from "../scripts/ordinary-evidence.json" with { type: "json" };
import { normalizeName } from "./identity.ts";
import type { Database } from "./model.ts";
import { rosterProfile, officialProfile } from "./roster-registry.ts";
import { athleteSupplementFor } from "./athlete-facts.ts";

type ReviewedPair = {
  primaryId: string;
  retiredId: string;
  name: string;
  retiredName: string;
  universityId: string;
};
export type ReviewedGroup = {
  primaryId: string;
  name: string;
  universityId: string;
  displayName?: string;
  retired: {
    id: string;
    name: string;
    sourceId: string;
    reuse: boolean;
    dns?: { sha256: string; locator: string };
    selection?: { resultId: string; universityId: string; url: string; sha256: string }[];
  }[];
};
type MergePlan = Pick<typeof manifest, "schemaVersion" | "groups"> & {
  reviewedGroups?: ReviewedGroup[];
  guestReturns?: typeof manifest.guestReturns;
  editionRedirects?: ReviewedPair[];
  ordinaryRedirects?: (ReviewedPair & { registrationResultId: string })[];
};

// No inference from a selection team. The reviewed sources must identify the
// person, school and exact start independently of the team label.
function documentedSchool(id: string, name: string, result: string, universityId: string) {
  const cards: Record<string, { name: string; university: string; result?: string; sources?: string[] }> = policy.cards;
  const references: Record<string, { sha256: string; url: string; page: number }> = policy.references;
  const proof = cards[id];
  if (!proof || proof.name !== name || proof.university !== universityId || proof.result !== result)
    return false;
  const refs = (proof.sources ?? []).map(key => references[key]);
  return refs.every(r => r && /^[0-9a-f]{64}$/.test(r.sha256) && r.url.startsWith("https://") &&
    Number.isInteger(r.page) && r.page > 0) && new Set(refs.map(r => r.sha256)).size >= 2;
}

// Resolve only explicitly reviewed IDs. Never infer identity from a search string.
function indexMerges(plan: MergePlan) {
  if (plan.schemaVersion !== 1) throw new Error("Unsupported athlete merge version");
  const seen = new Set<string>();
  const redirects = new Map<string, string>();
  function add(primaryId: string, retired: string[]) {
    for (const id of [primaryId, ...retired]) {
      if (!id || typeof id !== "string") throw new Error("Invalid athlete merge ID");
      if (seen.has(id)) throw new Error(`Overlapping athlete merge: ${id}`);
      seen.add(id);
      if (id !== primaryId) redirects.set(id, primaryId);
    }
  }
  for (const { primaryId, sameSchoolIds, selectionIds } of plan.groups) {
    if (!sameSchoolIds.length) throw new Error("Missing same-school merge evidence");
    add(primaryId, [...sameSchoolIds, ...selectionIds]);
  }
  if (plan.editionRedirects !== undefined && !Array.isArray(plan.editionRedirects))
    throw new Error("Invalid edition redirects");
  for (const { primaryId, retiredId, name, retiredName, universityId } of plan.editionRedirects ?? []) {
    if ([name, retiredName, universityId].some(v => typeof v !== "string" || !v.trim()))
      throw new Error("Invalid edition redirect");
    add(primaryId, [retiredId]);
  }
  if (plan.ordinaryRedirects !== undefined && !Array.isArray(plan.ordinaryRedirects))
    throw new Error("Invalid ordinary redirects");
  for (const { primaryId, retiredId, name, retiredName, universityId, registrationResultId } of plan.ordinaryRedirects ?? []) {
    if ([name, retiredName, universityId, registrationResultId].some(v => typeof v !== "string" || !v.trim()))
      throw new Error("Invalid ordinary redirect");
    add(primaryId, [retiredId]);
  }
  if (plan.reviewedGroups !== undefined && !Array.isArray(plan.reviewedGroups))
    throw new Error("Invalid reviewed groups");
  for (const { primaryId, retired } of plan.reviewedGroups ?? []) {
    if (!Array.isArray(retired) || !retired.length || retired.some(c => typeof c.reuse !== "boolean"))
      throw new Error("Invalid reviewed card list");
    add(primaryId, retired.map(c => c.id));
  }
  for (const { appearances } of plan.guestReturns ?? []) {
    if (!Array.isArray(appearances) || appearances.length < 2) throw new Error("Invalid guest return");
    add(appearances[0].id, appearances.slice(1).map(a => a.id));
  }
  return redirects;
}

const redirects = indexMerges(manifest);
const reviewedNames = new Map((manifest.reviewedGroups as ReviewedGroup[]).map(g => [g.primaryId, g.displayName ?? g.name]));
// A recovery changes the read model only. Source names, archived registrations
// and IDs must remain reproducible even when a result omitted a surname glyph.
for (const entry of policy.recoveredNames) {
  const proof = performances.results.filter(r => entry.results.includes(r.id));
  // Explicitly bind each printed separator to its result. The school may use
  // a middle dot between kana names where the results use a space.
  const printed = entry.sourceNames;
  if (printed && (printed.length !== 2 || printed.some(text =>
    !/^[ァ-ヺー]+[ 　][ァ-ヺー]+$/u.test(text) || text.replace(/[ 　]/u, "・") !== entry.name)))
    throw new Error(`Invalid school name separator: ${entry.athlete}`);
  if (reviewedNames.has(entry.athlete) || redirects.has(entry.athlete) ||
      entry.results.length !== 2 || new Set(proof.map(r => r.source.sha256)).size !== 2 ||
      proof.some(r => r.athleteId !== entry.athlete || r.universityId !== entry.university ||
        r.registeredName !== entry.registered ||
        r.observedName !== (printed ? printed[entry.results.indexOf(r.id)] : entry.name)))
    throw new Error(`Invalid full-name evidence: ${entry.athlete}`);
  reviewedNames.set(entry.athlete, entry.name);
}
export function canonicalRegistration(id: string, registeredName: string) {
  const athleteId = canonicalAthleteId(id);
  return { athleteId, registeredName: reviewedNames.get(athleteId) ?? registeredName };
}
export function canonicalAthleteId(id: string) {
  return redirects.get(id) ?? id;
}

/** Resolve the published catalog only. Edition snapshots and original decisions stay intact. */
export function mergedCatalog(db: Database, plan: MergePlan = manifest): Database {
  const aliases = indexMerges(plan);
  const resolve = (id: string) => aliases.get(id) ?? id;
  const athletes = new Map(db.athletes.map(a => [a.id, a]));
  if (athletes.size !== db.athletes.length) throw new Error("Duplicate athlete ID");
  for (const entry of policy.recoveredNames) {
    const card = athletes.get(entry.athlete);
    if (!card) continue;
    if (card.name !== entry.registered || rosterProfile(card.id) || officialProfile(card.id))
      throw new Error(`Recheck full-name recovery: ${card.id}`);
    athletes.set(card.id, { ...card, name: entry.name,
      aliases: [...new Set([...(card.aliases ?? []), card.name])] });
  }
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
  const reviewedSpellings = new Set<string>();
  for (const { primaryId, retiredId, name, retiredName, universityId } of plan.editionRedirects ?? []) {
    const primary = athletes.get(primaryId);
    const retired = athletes.get(retiredId);
    if (!primary || primary.name !== name || !retired || retired.name !== retiredName ||
        !db.universities.some(u => u.id === universityId) || rosterProfile(retiredId))
      throw new Error(`Unknown or mismatched edition redirect: ${retiredId}`);
    if (primary.birthDate && retired.birthDate && primary.birthDate !== retired.birthDate)
      throw new Error(`Conflicting birth dates: ${retiredId}`);
    const editions = new Set<string>();
    for (const athlete of [primary, retired]) {
      const starts = db.results.filter(r => r.athleteId === athlete.id);
      if (!starts.length) throw new Error(`No starts for edition redirect: ${athlete.id}`);
      for (const row of starts) {
        const entry = entries.get(row.entryId);
        if (!entry || editions.has(entry.editionId)) throw new Error(`Duplicate or missing edition: ${athlete.id}`);
        editions.add(entry.editionId);
        const schools = [entry.universityId, row.representingUniversityId].filter(Boolean);
        if (schools.length ? schools.some(uid => uid !== universityId)
          : teams.get(entry.teamId)?.kind !== "association-selection" ||
            !documentedSchool(athlete.id, athlete.name, row.id, universityId))
          throw new Error(`Missing or conflicting edition affiliation: ${athlete.id}`);
      }
    }
    if (name !== retiredName) {
      athletes.set(primaryId, { ...primary, aliases: [...new Set([...(primary.aliases ?? []), retiredName])] });
      // Resolve only the spelling dispute covered by the actual school roster.
      if (rosterProfile(primaryId)?.identitySources.some(s => s.universityId === universityId))
        for (const row of db.results)
          if (row.athleteId === retiredId) reviewedSpellings.add(row.id);
    }
  }
  // Ordinary cards have a registration result instead of an ekiden start.
  // Bind the original spelling and source row to the reviewed roster identity.
  for (const { primaryId, retiredId, name, retiredName, universityId, registrationResultId } of plan.ordinaryRedirects ?? []) {
    const primary = athletes.get(primaryId);
    const retired = athletes.get(retiredId);
    if (!primary || primary.name !== name || !retired || retired.name !== retiredName ||
        !retired.sourceId.startsWith("ordinary-identity-") || rosterProfile(retiredId) ||
        db.results.some(row => row.athleteId === retiredId))
      throw new Error(`Unknown or mismatched ordinary athlete: ${retiredId}`);
    if (primary.birthDate && retired.birthDate && primary.birthDate !== retired.birthDate)
      throw new Error(`Conflicting birth dates: ${retiredId}`);
    const profile = rosterProfile(primaryId);
    if (!profile || profile.registeredName !== name || !db.universities.some(u => u.id === universityId) ||
        !profile.identitySources.some(s => s.sourceId === primary.sourceId) ||
        profile.identitySources.some(s => s.universityId !== universityId) ||
        performances.results.some(r => r.athleteId === retiredId ||
          (r.athleteId === primaryId && r.universityId !== universityId)))
      throw new Error(`Conflicting ordinary athlete affiliation: ${primaryId}`);
    const source = db.sources.find(s => s.id === retired.sourceId);
    const results = performances.results.filter(r => r.id === registrationResultId);
    const [result] = results;
    if (!source?.revision || results.length !== 1 || result.athleteId !== primaryId || result.registeredName !== name ||
        result.source.sha256 !== source.revision || result.source.pointer !== source.locator ||
        result.observedName.normalize("NFKC").replace(/\s/g, "").replace(/\((?:\d{2}|\d{4})\)$/, "") !==
          retiredName.normalize("NFKC").replace(/\s/g, ""))
      throw new Error(`Mismatched ordinary registration result: ${registrationResultId}`);
    athletes.set(primaryId, { ...primary, aliases: [...new Set([...(primary.aliases ?? []), retiredName])] });
  }
  const reviewedStarts = new Set<string>();
  // A returning international guest is identified by the team's account of
  // earlier appearances. This never creates a university affiliation.
  for (const { name, teamId, proofUrl, appearances } of plan.guestReturns ?? []) {
    if (teams.get(teamId)?.kind !== "overseas-selection" ||
        !/^https:\/\/www\.ivyekiden\.com\/(2024-team|copy-of-2025-team)$/.test(proofUrl))
      throw new Error("Invalid guest team evidence");
    const editions = new Set<string>();
    for (const { id, resultId, seconds } of appearances) {
      const starts = db.results.filter(r => r.athleteId === id);
      const start = starts[0];
      const entry = start && entries.get(start.entryId);
      if (athletes.get(id)?.name !== name || !entry || entry.teamId !== teamId ||
          starts.length !== 1 || start.id !== resultId || start.timeSeconds !== seconds ||
          entry.universityId || start.representingUniversityId || editions.has(entry.editionId) ||
          rosterProfile(id) || officialProfile(id) || athleteSupplementFor(id) ||
          performances.results.some(r => r.athleteId === id))
        throw new Error(`Conflicting guest appearance: ${id}`);
      editions.add(entry.editionId);
      reviewedStarts.add(resultId);
    }
  }
  // One reviewed group can join a roster, multiple spellings, and several
  // editions. Validate the entire group before publishing any of its aliases.
  for (const group of plan.reviewedGroups ?? []) {
    const { primaryId, universityId, retired } = group;
    const primary = athletes.get(primaryId);
    if (!primary || primary.name !== group.name || !db.universities.some(u => u.id === universityId))
      throw new Error(`Mismatched reviewed primary: ${primaryId}`);
    const editions = new Set<string>();
    const finishes = new Map<string, string>();
    const births = new Set<string>();
    const names = new Set([primary.name, ...(primary.aliases ?? [])]);
    const members = new Map(retired.map(card => [card.id, card]));
    for (const id of [primaryId, ...members.keys()]) {
      const a = athletes.get(id);
      const old = members.get(id);
      const roster = rosterProfile(id);
      if (!a || (old && (old.name !== a.name || old.sourceId !== a.sourceId ||
          roster || officialProfile(id) || athleteSupplementFor(id))))
        throw new Error(`Mismatched reviewed card or protected profile: ${id}`);
      if (a.birthDate) births.add(a.birthDate);
      if (births.size > 1) throw new Error(`Conflicting birth dates: ${id}`);
      const schools = new Set(roster?.identitySources.map(s => s.universityId));
      const selection = old?.selection ?? [];
      let verifiedStarts = 0;
      for (const r of db.results) {
        if (r.athleteId !== id) continue;
        const entry = entries.get(r.entryId);
        if (!entry || editions.has(entry.editionId)) throw new Error(`Duplicate or missing edition: ${id}`);
        editions.add(entry.editionId);
        if (entry.universityId) schools.add(entry.universityId);
        if (r.representingUniversityId) schools.add(r.representingUniversityId);
        // A primary may already have older selection appearances. They never
        // establish its school. Each newly linked selection start needs proof.
        if (old && !entry.universityId && !r.representingUniversityId) {
          const proof = selection.find(s => s.resultId === r.id);
          if (!proof || proof.universityId !== universityId || teams.get(entry.teamId)?.kind !== "association-selection" ||
              !/^https:\/\/[^/]+\/.+/.test(proof.url) || !/^[a-f0-9]{64}$/.test(proof.sha256))
            throw new Error(`Missing individual school evidence: ${r.id}`);
          verifiedStarts++;
        }
        if (old) reviewedStarts.add(r.id);
      }
      if (selection.length !== verifiedStarts || (old?.selection && !verifiedStarts))
        throw new Error(`Mismatched selection evidence: ${id}`);
      const times = performances.results.filter(r => r.athleteId === id);
      for (const r of times) {
        schools.add(r.universityId);
        const key = JSON.stringify([r.date, r.meetId, r.event, r.heat]);
        if (finishes.has(key) && finishes.get(key) !== id)
          throw new Error(`Duplicate finish across cards: ${r.id}`);
        finishes.set(key, id);
      }
      if (old?.dns) {
        const source = db.sources.find(s => s.id === a.sourceId);
        if (!a.sourceId.startsWith("ordinary-identity-") || times.length || old.reuse ||
            db.results.some(r => r.athleteId === id) || !/^[a-f0-9]{64}$/.test(old.dns.sha256) ||
            source?.revision !== old.dns.sha256 || !old.dns.locator || source.locator !== old.dns.locator)
          throw new Error(`Mismatched DNS registration: ${id}`);
      }
      if ([...schools].some(uid => uid !== universityId) || (!schools.size && !old?.dns && !verifiedStarts))
        throw new Error(`Missing or conflicting reviewed affiliation: ${id}`);
      names.add(a.name);
      for (const name of a.aliases ?? []) names.add(name);
    }
    const name = group.displayName ?? primary.name;
    if (!names.delete(name)) throw new Error(`Unknown reviewed display name: ${name}`);
    athletes.set(primaryId, { ...primary, name, aliases: [...names] });
  }
  return {
    ...db,
    athletes: [...athletes.values()].filter(a => !aliases.has(a.id)),
    results: db.results.map(r => ({ ...r, athleteId: resolve(r.athleteId) })),
    identities: db.identities.map(row => {
      const athleteId = resolve(row.athleteId);
      const candidates = new Set(row.candidateIds.map(resolve));
      // Project only individually cleared starts. Keep the original candidates
      // in their sealed edition, including same-name runners at other schools.
      if (row.status === "needs-review" && (reviewedStarts.has(row.recordId) ||
          (!candidates.size && reviewedSpellings.has(row.recordId))) &&
          athletes.get(row.athleteId)?.name === row.observedName && new Set(row.evidenceSourceIds).size >= 2) {
        candidates.clear();
        candidates.add(athleteId);
      }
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
