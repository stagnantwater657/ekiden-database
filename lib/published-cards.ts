import declarations from "../data/rosters/pb-declarations.json" with { type: "json" };
import { athleteSupplementFor } from "./athlete-facts.ts";
import { canonicalAthleteId } from "./athlete-merges.ts";
import { corporateTeams } from "./corporate-results.ts";
import { allRunners } from "./hakone-board.ts";
import { normalizeName } from "./identity.ts";
import type { Athlete, Database } from "./model.ts";
import { ordinaryResultsStore } from "./ordinary-data.ts";
import { officialProfile, officialRosterRole, rosterProfile } from "./roster-registry.ts";

const protectedIds = new Set([
  ...ordinaryResultsStore.results.map(row => row.athleteId),
  ...declarations.sources.flatMap(sheet => sheet.rows.map(row => row.athleteId)),
  ...allRunners.map(row => row.athleteId),
]);

// Some early imports allocated a provisional ID for each edition, bib and leg.
// After review the result and its decision already point to the same primary.
// Only that exact slot can retire its empty placeholder in the public directory.
function buildIndex(db: Database) {
  const athletes = new Map(db.athletes.map(a => [a.id, a]));
  const links = new Map<string, string>();
  // A raw registry still contains retired IDs. Never partially project its
  // directory before the repository applies the reviewed merges.
  if (db.athletes.some(a => canonicalAthleteId(a.id) !== a.id)) {
    return { athletes, links, visible: db.athletes };
  }
  const occupied = new Set(db.results.map(row => row.athleteId));
  const pending = new Set<string>();
  for (const decision of db.identities) {
    occupied.add(decision.athleteId);
    if (decision.status === "needs-review") pending.add(decision.athleteId);
  }
  const sources = new Set(db.sources.map(s => s.id));
  const results = Map.groupBy(db.results, row => row.id);
  const decisions = Map.groupBy(db.identities, row => row.recordId);
  for (const card of db.athletes) {
    if (occupied.has(card.id) || protectedIds.has(card.id) || card.birthDate) continue;
    const slot = /^athlete-((?:aj|hk|iz)\d{2})-(\d{2})-(\d{1,2})$/.exec(card.id);
    if (!slot || rosterProfile(card.id) || officialProfile(card.id) || officialRosterRole(card.id) ||
        athleteSupplementFor(card.id) || corporateTeams(card.id).length) continue;
    const [, edition, bib, leg] = slot;
    const recordId = `${edition}-result-${bib}-${leg}`;
    const starts = results.get(recordId), reviews = decisions.get(recordId);
    if (starts?.length !== 1 || reviews?.length !== 1) continue;
    const [start] = starts, [review] = reviews;
    const primary = athletes.get(start.athleteId);
    if (!primary || pending.has(primary.id) ||
        start.entryId !== `${edition}-entry-${bib}` || start.sectionId !== `${edition}-s${leg}` ||
        start.sourceId !== card.sourceId || review.status !== "confirmed" ||
        review.athleteId !== primary.id || review.candidateIds.length !== 1 ||
        review.candidateIds[0] !== primary.id || !review.evidenceSourceIds.includes(card.sourceId) ||
        new Set(review.evidenceSourceIds).size < 2 || review.evidenceSourceIds.some(id => !sources.has(id)))
      continue;
    // Spelling can veto a link. It can never pick a target.
    const aliases = card.aliases ?? [];
    if (normalizeName(card.name) !== normalizeName(primary.name) ||
        (review.observedName !== card.name && !aliases.includes(review.observedName)) ||
        aliases.some(name => name !== review.observedName && name !== primary.name)) continue;
    links.set(card.id, primary.id);
  }
  // Preserve the original candidate lists, including redundant older spellings.
  for (const review of db.identities) {
    for (const candidate of review.candidateIds) {
      if (links.has(candidate) && (review.status !== "confirmed" || links.get(candidate) !== review.athleteId))
        links.delete(candidate);
    }
  }
  return { athletes, links, visible: db.athletes.filter(a => !links.has(a.id)) };
}

const indexes = new WeakMap<Database, ReturnType<typeof buildIndex>>();
function indexFor(db: Database) {
  let index = indexes.get(db);
  if (!index) {
    index = buildIndex(db);
    indexes.set(db, index);
  }
  return index;
}

export function publishedAthletes(db: Database): readonly Athlete[] {
  return indexFor(db).visible;
}

export function publishedAthleteId(db: Database, id: string): string {
  const { athletes, links } = indexFor(db);
  // An unmerged replay still owns its original starts.
  return links.get(id) ?? (athletes.has(id) ? id : canonicalAthleteId(id));
}
