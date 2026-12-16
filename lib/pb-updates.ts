import { createHash } from "node:crypto";
import results from "../data/performances/results.json" with { type: "json" };
import metadata from "../data/performances/meet-specifications.json" with { type: "json" };
import httpReviews from "../scripts/official_http.json" with { type: "json" };
import teamReviews from "../scripts/official_teams.json" with { type: "json" };
import xReviews from "../scripts/official_x.json" with { type: "json" };
import { canonicalAthleteId } from "./athlete-merges.ts";
import { specification, type MeetSpecification } from "./best-performances.ts";
import { researchChecks } from "./research-checks.ts";

type Store = typeof results;
type Finish = Store["results"][number];
const cutoff = "2026-12-15";
const rule = "university-results-v3";
const distances = new Map([
  ["1500m", 1500], ["3000m", 3000], ["5000m", 5000], ["10000m", 10000],
  ["half-marathon", 21097.5], ["marathon", 42195],
]);
const digest = (s: string) => createHash("sha256").update(s).digest("hex").slice(0, 24);
const validHash = (s: string) => /^[a-f0-9]{64}$/.test(s);
function validDate(date: string) {
  try { return researchChecks.date(date, "finish") === date; } catch { return false; }
}

// Only an append after the reviewed baseline can introduce a new result.
// Never use the fastest finish from pre-existing history, even on re-import.
function additions({ batches, results, schemaVersion }: Store) {
  if (schemaVersion !== 1 || !Array.isArray(batches) || !Array.isArray(results)) return [];
  const boundary = batches.findIndex(b => b.id === "r19-20261215");
  if (boundary < 0 || boundary === batches.length - 1 ||
      batches[boundary].importedOn !== cutoff || batches[boundary].ruleVersion !== rule ||
      batches[boundary].inputHash !== "41a74921531bb40538cb0f6c7a2db04fc16562bc34f7e35ae9976703ae72411c") return [];

  const batchIds = new Set<string>();
  const owners = new Map<string, string>();
  for (const [i, batch] of batches.entries()) {
    if (!batch.id || batchIds.has(batch.id) || !Array.isArray(batch.recordIds)) return [];
    batchIds.add(batch.id);
    const eligible = i > boundary && batch.ruleVersion === rule && validHash(batch.inputHash) &&
      validDate(batch.importedOn) && batch.importedOn > cutoff;
    for (const id of batch.recordIds) {
      if (owners.has(id)) return [];
      owners.set(id, eligible ? batch.importedOn : "");
    }
  }

  const recent: Finish[] = [];
  for (const row of results) {
    const importedOn = owners.get(row.id);
    if (importedOn === undefined) return []; // unbatched or duplicate row
    owners.delete(row.id);
    if (importedOn && row.dateEnd === undefined && validDate(row.date) && row.date > cutoff && row.date <= importedOn)
      recent.push(row);
  }
  return owners.size ? [] : recent;
}

// Match the v3 document importer's printed precision, including tenths and
// thousandths on the track. A split or annotated net time cannot be parsed.
function validMark(row: Finish) {
  if (!Number.isSafeInteger(row.timeMilliseconds) || row.timeMilliseconds <= 0) return false;
  if (row.surface === "road") {
    const time = /^(\d{1,2}):([0-5]\d):([0-5]\d)$/.exec(row.timeOriginal);
    return time && row.precision === "second" &&
      (Number(time[1]) * 3600 + Number(time[2]) * 60 + Number(time[3])) * 1000 === row.timeMilliseconds;
  }
  const time = /^(\d{1,2}):([0-5]\d)\.(\d{1,3})$/.exec(row.timeOriginal);
  return time && row.precision === ["", "decisecond", "centisecond", "millisecond"][time[3].length] &&
    (Number(time[1]) * 60 + Number(time[2])) * 1000 + Number(time[3].padEnd(3, "0")) === row.timeMilliseconds;
}

// Rebind the public row to the two IDs produced by the reviewed document
// importer. Only the importer can verify the private original's contents.
function supportedSource(row: Finish) {
  const { source, identity } = row;
  if (!source || !identity || identity.ruleVersion !== rule ||
      !/^AUTO_MATCHED_BULK_(NEW|SPELLING|SAME_SCHOOL)$/.test(identity.marker) ||
      !validHash(source.sha256) || source.id !== "document-" + source.sha256 ||
      identity.sourceRecordId !== "candidate-" + digest(source.id + source.pointer) ||
      row.id !== "performance-" + digest(JSON.stringify([source.id, source.pointer]))) return false;
  const { pointer, url, sha256 } = source;
  const pdf = /^\/pdf\/page\/([1-9]\d*)\/line\/[1-9]\d*(?:\/slot\/[1-9]\d*)?$/.exec(pointer);
  const photo = /^\/image\/photo\/([1-4])\/row\/[1-9]\d*$/.exec(pointer);
  const format = pdf ? "pdf" : photo ? "image" :
    /^\/html\/(?:table\/\d+\/row\/\d+|section\/\d+\/(?:p|item)\/\d+|(?:dt\/\d+\/)?p\/\d+)(?:\/line\/\d+)?$/.test(pointer) ? "html" :
    /^\/ResultInfo\/1\/\d+\/ResultList\/\d+$/.test(pointer) ? "json" : null;
  if (!format || source.snapshotPath !== "archive-" + sha256 + "." + format) return false;

  const matches = (e: { url: string; sha256: string; event: string; date: string; meet_id: string; meet_name: string }) =>
    e.url === url && e.sha256 === sha256 && e.event === row.event && e.date === row.date &&
    e.meet_id === row.meetId && e.meet_name === row.meetName;
  const link = new URL(researchChecks.url(url, "finish"));
  if (link.protocol === "http:")
    return !!pdf && httpReviews.some(e => matches(e) && e.pages.includes(Number(pdf[1])) && e.variant === row.variant);
  if (photo || /(^|\.)(x\.com|twitter\.com|twimg\.com|t\.co)$/.test(link.hostname))
    return !!photo && xReviews.some(({ entry, publisher, school }) => matches(entry) &&
      entry.layout === "x-photo-" + photo[1] &&
      (publisher === "organizer" || (publisher === "team" && school === row.observedAffiliation)));
  const team = teamReviews.filter(e => e.url === url || e.sha256 === sha256);
  return !team.length || team.some(matches);
}

function comparable(row: Finish, meets: readonly MeetSpecification[]) {
  const distance = distances.get(row.event);
  const road = row.event === "half-marathon" || row.event === "marathon";
  if (!distance || row.distanceMetres !== distance || row.surface !== (road ? "road" : "track") ||
      row.status !== "finished" || !row.athleteId || !row.meetId || !row.meetName?.trim() ||
      !(row.variant === "regular" || (!road && row.variant === "NCG")) ||
      !["final", "timed-final", "heat", "unknown"].includes(row.round) ||
      !validMark(row) || !supportedSource(row)) return null;
  const matching = meets.filter(m => m.meetId === row.meetId);
  if (matching.length > 1) return null;
  const meet = matching[0];
  if (meet) {
    researchChecks.url(meet.sourceUrl, "meet");
    if (row.indoor != null && meet.indoor != null && row.indoor !== meet.indoor) return null;
  }
  if (road && (row.indoor || meet?.indoor)) return null;
  const spec = specification(row, matching);
  return spec === "unknown" ? null : spec === "indoor";
}

/** Rebuilt from one release snapshot. Removing a batch also removes its hints. */
export function createFinishLookup(store: Store, meets: readonly MeetSpecification[] = []) {
  const byAthlete = new Map<string, { row: Finish; indoor: boolean }[]>();
  for (const row of additions(store)) {
    let indoor;
    try { indoor = comparable(row, meets); } catch { continue; }
    if (indoor === null) continue;
    const athlete = canonicalAthleteId(row.athleteId);
    const entries = byAthlete.get(athlete) ?? [];
    entries.push({ row, indoor });
    byAthlete.set(athlete, entries);
  }

  return function fasterFinish(athleteId: string, event: string, existingMs: number, indoor: boolean, baselineDate = cutoff) {
    if (!Number.isSafeInteger(existingMs) || existingMs <= 0 || !validDate(baselineDate)) return null;
    let best: Finish | undefined;
    for (const item of byAthlete.get(canonicalAthleteId(athleteId)) ?? []) {
      const r = item.row;
      if (item.indoor !== indoor || r.event !== event || r.date <= baselineDate || r.timeMilliseconds >= existingMs) continue;
      if (!best || r.timeMilliseconds < best.timeMilliseconds ||
          (r.timeMilliseconds === best.timeMilliseconds && (r.date < best.date || (r.date === best.date && r.id < best.id)))) best = r;
    }
    return best ? {
      kind: "recorded" as const, time: best.timeOriginal, timeMilliseconds: best.timeMilliseconds,
      achievedOn: best.date, meet: best.meetName, source: "官方原始成绩",
      url: best.source.url, locator: best.source.pointer,
    } : null;
  };
}

export const fasterFinish = createFinishLookup(results, metadata.meets);
