import bindings from "../data/presentation/record-links.json" with { type: "json" };
import type { Database } from "./model.ts";
import type { PriorRecordHolder, PriorSectionRecord } from "./prior-records.ts";
import type { OfficialSectionRecord } from "./race-profile.ts";

type RecordFact = OfficialSectionRecord | PriorSectionRecord;
const links = new Map(Object.entries(bindings));

function startIndex(db: Database) {
  return {
    starts: new Map(db.results.map(r => [r.id, r])),
    identities: new Map(db.identities.map(i => [i.recordId, i])),
    entries: new Map(db.entries.map(e => [e.id, e])),
    sections: new Map(db.sections.map(s => [s.id, s])),
    editions: new Map(db.editions.map(e => [e.id, e])),
    cards: new Set(db.athletes.map(a => a.id)),
  };
}
const indexes = new WeakMap<Database, ReturnType<typeof startIndex>>();

// A display link can only explain an existing published record. No fastest-time
// inference, change of class, new identity, record award or team affiliation.
function linkHolder(db: Database, fact: RecordFact, holder: PriorRecordHolder, position: number) {
  const link = links.get(fact.id + "/" + position);
  if (!link || link.holder !== holder.holderName) return holder;
  let index = indexes.get(db);
  if (!index) {
    index = startIndex(db);
    indexes.set(db, index);
  }
  // Follow only a reviewed retirement on an already merged catalog. Raw
  // registries and partial replays retain their own immutable associations.
  if ("retired" in link) {
    if (holder.resultId !== link.result || holder.athleteId !== link.retired ||
        index.cards.has(link.retired)) return holder;
  } else if (holder.athleteId || holder.editionId || holder.resultId) return holder;
  const row = index.starts.get(link.result);
  const decision = index.identities.get(link.result);
  if (!row || row.athleteId !== link.athlete || !index.cards.has(link.athlete) ||
      decision?.athleteId !== link.athlete || !["confirmed", "new"].includes(decision.status) ||
      row.timeSeconds !== fact.timeSeconds || !row.timeSeconds) return holder;
  const leg = index.sections.get(row.sectionId);
  const team = index.entries.get(row.entryId);
  const edition = leg && index.editions.get(leg.editionId);
  const course = db.sections.find(s => s.editionId === fact.courseEditionId && s.number === fact.sectionNumber);
  if (!leg || !edition || !team || !course || team.editionId !== edition.id || edition.raceId !== fact.raceId ||
      edition.number !== holder.editionNumber || edition.year !== holder.year || leg.number !== fact.sectionNumber ||
      (holder.editionId && holder.editionId !== edition.id) ||
      leg.distanceKm !== course.distanceKm || ("distanceKm" in fact && fact.distanceKm !== course.distanceKm)) return holder;
  if ("holders" in fact) {
    const target = index.editions.get(fact.editionId);
    if (fact.status !== "verified" || !target || target.raceId !== fact.raceId || target.year <= edition.year) return holder;
  }
  let universityId = holder.universityId;
  // The 2019/20 official tables expressly name Ishii. His 2018 start
  // stays a reference result. The university comes from the individual row.
  if (row.id === "all-japan-2018-team-japan-selection-1") {
    if (!("holders" in fact) || team.rankingEligibility !== "reference" || team.status !== "reference" ||
        row.status !== "reference" || universityId !== "kwansei-gakuin" ||
        row.representingUniversityId !== universityId) return holder;
  } else {
    if (team.status !== "finished" || team.rankingEligibility === "reference" ||
        (row.status ?? "finished") !== "finished" || !team.universityId ||
        (row.rank !== 1 && !(row.id === "aj21-result-15-1" && row.rank === 2))) return holder;
    // The 2009 result belongs to the historical university, before its rename.
    if (row.id === "izumo-2009-team-history-8491aca86114c86d-1" && holder.universityName === "第一工業大学" &&
        (universityId === null || universityId === "university-cbd863bd7858")) {
      universityId = "university-history-8508821b28e3939e";
    }
    if (team.universityId !== universityId) return holder;
  }
  return { ...holder, athleteId: row.athleteId, universityId, resultId: row.id, editionId: edition.id };
}

export function linkedRecord(db: Database, record: OfficialSectionRecord): OfficialSectionRecord {
  return { ...record, ...linkHolder(db, record, record, 0) };
}

export function linkedPrior(db: Database, record: PriorSectionRecord | null) {
  if (!record || record.status !== "verified") return record;
  return { ...record, holders: record.holders.map((holder, i) => linkHolder(db, record, holder, i)) };
}

export function hasReviewedSpelling(record: OfficialSectionRecord) {
  const link = links.get(record.id + "/0");
  return !!link && link.result === record.resultId && link.athlete === record.athleteId && link.holder === record.holderName;
}
