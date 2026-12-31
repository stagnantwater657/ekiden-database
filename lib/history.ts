import { readFileSync } from "node:fs";
import { join } from "node:path";
import type { Database } from "./model.ts";
import { seasonYearFor } from "./seasons.ts";
import merges from "../data/registry/athlete-merges.json" with { type: "json" };

// Only a reviewed same-school card can bridge an archived ID. Validate
// both original records before projecting the pair into the live catalog.
const retired = new Map(merges.reviewedGroups.flatMap(group =>
  group.retired.map(card => [card.id, group] as const)));

const collections = [
  "races", "sources", "athletes", "universities", "teams",
  "editions", "sections", "entries", "results",
] as const;
const statuses = new Set([
  "finished", "reference", "unranked", "disqualified",
  "did-not-finish", "did-not-start", "unknown",
]);

function text(value: unknown): value is string {
  return typeof value === "string" && value.trim().length > 0;
}
function positive(value: unknown): value is number {
  return typeof value === "number" && Number.isSafeInteger(value) && value > 0;
}
function distance(value: unknown) {
  return value === null || (typeof value === "number" && Number.isFinite(value) && value > 0);
}
function date(value: unknown, yearOnly = false): value is string {
  if (!text(value)) return false;
  if (yearOnly && /^[1-9]\d{3}$/.test(value)) return true;
  return /^[1-9]\d{3}-\d{2}-\d{2}$/.test(value) && Number.isFinite(Date.parse(value)) &&
    new Date(value).toISOString().slice(0, 10) === value;
}
function collected(value: unknown) {
  return text(value) && date(value.slice(0, 10)) &&
    (value.length === 10 || (value[10] === "T" && Number.isFinite(Date.parse(value))));
}
function https(value: unknown) {
  if (!text(value) || !/^https:\/\/[^/\s][^\s]*$/.test(value)) return false;
  try {
    const url = new URL(value);
    return !!url.hostname && !url.username && !url.password;
  } catch {
    return false;
  }
}

function unique(ids: Set<string>, id: string, kind: string) {
  if (!text(id) || ids.has(id) || id.includes("\0"))
    throw new Error("Invalid or duplicate historical " + kind + ": " + id);
  ids.add(id);
}
function slot(ids: Set<string>, owner: string, member: string | number, kind: string) {
  const key = owner + "\0" + member;
  if (ids.has(key)) throw new Error("Duplicate historical " + kind + ": " + owner + "/" + member);
  ids.add(key);
}

function readArchive(): unknown {
  return JSON.parse(readFileSync(join(process.cwd(), "data", "history", "archive.json"), "utf8"));
}

// Validate only the additions. Core editions have already passed full import checks.
// In particular a partial archive cannot supply extra entries for an existing edition.
export function withHistory(base: Database, archive: unknown = readArchive()): Database {
  const data = archive as Database;
  if (data?.schemaVersion !== 2 || !Array.isArray(data.identities) ||
      collections.some(key => !Array.isArray(data[key])) || data.races.length)
    throw new Error("Invalid historical section archive");

  const ids = new Set<string>();
  for (const key of collections) for (const row of base[key]) ids.add(row.id);
  const sources = new Set<string>();
  for (const source of data.sources) {
    unique(ids, source?.id, "source");
    const usage = source.usage;
    if (!text(source.title) || !text(source.locator) || !text(source.coverage) ||
        !https(source.url) || !collected(source.collectedAt) ||
        !text(source.revision) || !/^SHA-256 [0-9a-f]{64}$/.test(source.revision) ||
        (usage !== undefined && (!usage || !https(usage.policyUrl) || !collected(usage.reviewedAt) ||
          !text(usage.basis) || (usage.permissionReference !== null && !text(usage.permissionReference)))))
      throw new Error("Invalid historical source metadata: " + source.id);
    sources.add(source.id);
  }
  for (const key of collections) {
    if (key === "sources" || key === "races") continue;
    for (const row of data[key]) {
      unique(ids, row?.id, key);
      if (!sources.has(row.sourceId)) throw new Error("Missing historical source: " + row.id);
    }
  }

  const universities = new Set(base.universities.map(u => u.id));
  for (const university of data.universities) {
    if (!text(university.name)) throw new Error("Invalid historical university: " + university.id);
    universities.add(university.id);
  }
  const teams = new Map(base.teams.map(t => [t.id, t]));
  for (const t of data.teams) {
    if (!text(t.name) || (t.kind === "university"
      ? !t.universityId || !universities.has(t.universityId)
      : !["association-selection", "overseas-selection"].includes(t.kind) || t.universityId !== null))
      throw new Error("Invalid historical team: " + t.id);
    teams.set(t.id, t);
  }
  const athletes = new Set(base.athletes.map(a => a.id));
  for (const a of data.athletes) {
    if (!text(a.name) || (a.birthDate !== null && !date(a.birthDate)) ||
        (a.aliases !== undefined && (!Array.isArray(a.aliases) || !a.aliases.every(text))))
      throw new Error("Invalid historical athlete: " + a.id);
    athletes.add(a.id);
  }

  const races = new Set(base.races.map(r => r.id));
  const editions = new Map<string, number>();
  const numbers = new Set(base.editions.map(e => e.raceId + "\0" + e.number));
  for (const e of data.editions) {
    if (e.historical !== true || !races.has(e.raceId) || !positive(e.number) || !text(e.officialName) ||
        !date(e.date, true) || e.year !== Number(e.date.slice(0, 4)) ||
        e.seasonYear !== seasonYearFor(e.raceId, e.year) || !distance(e.distanceKm) ||
        (e.endDate !== undefined && (!date(e.endDate, true) || e.endDate < e.date ||
          e.endDate.slice(0, 4) !== e.date.slice(0, 4))))
      throw new Error("Invalid historical edition: " + e.id);
    slot(numbers, e.raceId, e.number, "edition");
    editions.set(e.id, e.raceId === "hakone" ? 10 : e.raceId === "izumo" ? 6 : 8);
  }
  const sections = new Map<string, string>();
  const sectionNumbers = new Set<string>();
  for (const s of data.sections) {
    if (!positive(s.number) || s.number > (editions.get(s.editionId) ?? 0) || !distance(s.distanceKm))
      throw new Error("Invalid historical section: " + s.id);
    slot(sectionNumbers, s.editionId, s.number, "section");
    sections.set(s.id, s.editionId);
  }
  for (const [id, size] of editions) {
    for (let number = 1; number <= size; number++)
      if (!sectionNumbers.has(id + "\0" + number))
        throw new Error("Missing historical section: " + id + "/" + number);
  }

  const entries = new Map<string, Database["entries"][number]>();
  const teamSlots = new Set<string>();
  for (const e of data.entries) {
    const team = teams.get(e.teamId);
    const eligibility = e.rankingEligibility ?? (team?.kind === "university" ? "official" : "reference");
    if (!editions.has(e.editionId) || !team || e.universityId !== team.universityId ||
        !statuses.has(e.status) || e.stages !== undefined ||
        (e.rankingEligibility !== undefined && !["official", "reference"].includes(e.rankingEligibility)) ||
        (e.finalRank === null ? e.finalRankSourceId !== null :
          !positive(e.finalRank) || !e.finalRankSourceId || !sources.has(e.finalRankSourceId) ||
          eligibility !== "official" || e.status !== "finished") ||
        (e.totalTimeSeconds === null ? e.totalTimeSourceId !== null :
          !positive(e.totalTimeSeconds) || !e.totalTimeSourceId || !sources.has(e.totalTimeSourceId)))
      throw new Error("Invalid historical entry: " + e.id);
    slot(teamSlots, e.editionId, e.teamId, "team entry");
    entries.set(e.id, e);
  }

  const slots = new Set<string>();
  const runners = new Set<string>();
  const linked = new Set<string>();
  const undecided = new Map<string, string>();
  const resolved = new Map<string, string>();
  for (const r of data.results) {
    const entry = entries.get(r.entryId);
    const group = athletes.has(r.athleteId) ? undefined : retired.get(r.athleteId);
    const athleteId = group?.primaryId ?? r.athleteId;
    if (!entry || sections.get(r.sectionId) !== entry.editionId || !athletes.has(athleteId) ||
        (group && entry.universityId !== group.universityId))
      throw new Error("Invalid historical result relation: " + r.id);
    if (!text(r.locator) || !r.status || !statuses.has(r.status) ||
        (r.status === "finished" && (!positive(r.rank) || !positive(r.timeSeconds))) ||
        (["did-not-finish", "did-not-start"].includes(r.status) && r.timeSeconds !== null) ||
        (r.timeSeconds !== null && !positive(r.timeSeconds)) ||
        (r.rank !== null && (!positive(r.rank) ||
          ["disqualified", "did-not-finish", "did-not-start"].includes(r.status))) ||
        (r.grade !== null && (!text(r.grade) || !/^(?:[1-6]|M[1-3]|D[1-6])$/.test(r.grade) ||
          !r.participationSourceId)) ||
        (r.participationSourceId != null && !sources.has(r.participationSourceId)) ||
        (r.representingUniversityId != null && (!universities.has(r.representingUniversityId) ||
          (entry.universityId !== null && entry.universityId !== r.representingUniversityId))))
      throw new Error("Invalid historical section result: " + r.id);
    slot(slots, entry.id, r.sectionId, "section start");
    slot(runners, entry.editionId, athleteId, "athlete start");
    if (group) resolved.set(r.id, athleteId);
    linked.add(r.athleteId);
    undecided.set(r.id, r.athleteId);
  }

  for (const a of data.athletes) {
    if (!linked.has(a.id)) throw new Error("Unlinked historical athlete: " + a.id);
  }
  // Identity corroboration can cite the core registry as well as archive facts.
  for (const source of base.sources) sources.add(source.id);
  for (const d of data.identities) {
    if (!d || !text(d.recordId) || !text(d.athleteId) || undecided.get(d.recordId) !== d.athleteId ||
        !["confirmed", "new", "needs-review"].includes(d.status) ||
        (resolved.has(d.recordId) && d.status !== "confirmed") ||
        !text(d.observedName) || !text(d.reason) ||
        !Array.isArray(d.candidateIds) || d.candidateIds.some(id => !athletes.has(id)) ||
        !Array.isArray(d.evidenceSourceIds) || !d.evidenceSourceIds.length ||
        d.evidenceSourceIds.some(id => !sources.has(id)) ||
        (d.status === "confirmed" && new Set(d.evidenceSourceIds).size < 2) ||
        (d.status === "needs-review" && d.candidateIds.includes(d.athleteId)))
      throw new Error("Invalid or duplicate historical identity: " + d?.recordId);
    undecided.delete(d.recordId);
  }
  if (undecided.size) throw new Error("Missing historical identity: " + undecided.keys().next().value);

  return {
    ...base,
    sources: base.sources.concat(data.sources),
    universities: base.universities.concat(data.universities),
    athletes: base.athletes.concat(data.athletes),
    teams: base.teams.concat(data.teams),
    editions: base.editions.concat(data.editions),
    sections: base.sections.concat(data.sections),
    entries: base.entries.concat(data.entries),
    results: base.results.concat(data.results.map(r =>
      resolved.has(r.id) ? { ...r, athleteId: resolved.get(r.id)! } : r)),
    identities: base.identities.concat(data.identities.map(d =>
      resolved.has(d.recordId) ? { ...d, athleteId: resolved.get(d.recordId)! } : d)),
  };
}
