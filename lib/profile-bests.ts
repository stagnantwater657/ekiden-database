import { ordinaryResultsStore as ordinary } from "./ordinary-data.ts";
import external from "../data/rosters/pb-declarations.json" with {type:"json"};
import { formatPersonalBest } from "./athlete-facts.ts";
import { officialProfile, officialRosterRole } from "./roster-registry.ts";
import { events, isoDay, parseSchoolClaim, parseTime, type EventName } from "./pb-marks.ts";
import { fasterFinish } from "./pb-updates.ts";
import type { AthleteArchive } from "./profiles.ts";

export type ProfileMark = {
  kind: "verified" | "official" | "recorded";
  time: string;
  url: string;
  source: string;
  locator: string;
  achievedOn?: string;
  observedOn?: string;
  asOf?: string;
  meet?: string;
  faster?: ProfileMark;
  earlier?: ProfileMark;
  resultUrl?: string;
  resultLocator?: string;
};
type Candidate = ProfileMark & {
  timeMilliseconds: number;
  event: EventName;
  indoor?: boolean;
};
type Declaration = {
  athleteId: string;
  universityId: string;
  name: string;
  locator: string;
  marks: Record<string, string>;
  support?: { url: string; sha256: string; locator: string };
  corroboration?: Record<string, string>;
  indoor?: boolean;
  meet?: string;
  achievedOn?: string;
};
export type Sheet = {
  kind: string;
  title: string;
  url: string;
  sha256: string;
  observedOn: string;
  asOf: string | null;
  rows: Declaration[];
};

function validSource(url: string, hash: string, day: string, locator: string) {
  return /^https?:\/\/[^/\s]+\/\S+/.test(url) && /^[a-f0-9]{64}$/.test(hash)
    && isoDay(day) && !!locator.trim();
}

export function indexDeclarations(sheets: readonly Sheet[]) {
  const index = new Map<string, Candidate[]>();
  const seen = new Set<string>();
  for (const sheet of sheets) {
    const {title, url, observedOn, asOf} = sheet;
    if (!["school", "entry", "individual"].includes(sheet.kind) || !sheet.rows.length ||
        !validSource(url, sheet.sha256, observedOn, title) ||
        (asOf !== null && (!isoDay(asOf) || asOf > observedOn)))
      throw new Error("Invalid PB source: " + title);
    for (const row of sheet.rows) {
      if (!row.athleteId || !row.name.trim() || !row.universityId || !row.locator.trim() ||
          !Object.keys(row.marks).length || (row.achievedOn !== undefined &&
          (!isoDay(row.achievedOn) || row.achievedOn > (asOf ?? observedOn))))
        throw new Error("Invalid PB declaration: " + row.athleteId);
      if (row.support && (!row.achievedOn || Object.keys(row.marks).length !== 1 ||
          row.corroboration || row.support.url === url || row.support.sha256 === sheet.sha256 ||
          !validSource(row.support.url, row.support.sha256, observedOn, row.support.locator)))
        throw new Error("Invalid PB supporting document");
      if (Object.keys(row.corroboration ?? {}).some(k => !(k in row.marks)))
        throw new Error("Unknown event for supporting result");
      for (const [key, raw] of Object.entries(row.marks)) {
        const event = events.find(([id]) => id === key)?.[0];
        const parsed = event && parseTime(event, raw);
        const id = [sheet.sha256, row.locator, row.name, row.athleteId, key].join("|");
        if (!event || !parsed || parsed.time !== raw || seen.has(id) ||
            (row.indoor && event.endsWith("marathon")))
          throw new Error("Invalid or duplicate PB mark: " + id);
        seen.add(id);
        // Only a reviewed, explicit reference can date a pre-existing declaration.
        // No min(), ranking or fallback to individual finishes.
        const ref = row.corroboration?.[key];
        const finish = ref ? ordinary.results.find(r => r.id === ref) : undefined;
        if (ref !== undefined && (!finish || finish.athleteId !== row.athleteId ||
            finish.universityId !== row.universityId || finish.event !== event ||
            finish.timeMilliseconds !== parsed.timeMilliseconds || finish.status !== "finished" ||
            finish.indoor === true || row.indoor || finish.dateEnd || finish.date > (asOf ?? observedOn)))
          throw new Error("Inconsistent supporting result: " + id);
        const records = index.get(row.athleteId) ?? [];
        records.push({event, ...parsed, kind: "official", indoor: row.indoor,
          url: url.endsWith(".pdf") && /^p\.\d+/.test(row.locator)
            ? url + "#page=" + row.locator.slice(2).split(" ")[0] : url,
          observedOn, asOf: asOf ?? undefined, achievedOn: finish?.date ?? row.achievedOn, resultUrl: finish?.source.url ?? row.support?.url,
          resultLocator: finish?.source.pointer ?? row.support?.locator,
          meet: finish?.meetName ?? row.meet, source: title, locator: row.name + " · " + row.locator});
        index.set(row.athleteId, records);
      }
    }
  }
  return index;
}

if (external.schemaVersion !== 1) throw new Error("Unknown PB declaration schema");
const declared = indexDeclarations(external.sources as Sheet[]);

export function profileCandidates(profile: AthleteArchive) {
  const {athlete, supplement, sources, rosterAffiliations} = profile;
  const candidates: Candidate[] = [];
  for (const pb of supplement?.personalBests ?? []) {
    const source = sources.find(s => s.id === pb.sourceId);
    if (!source) throw new Error("Missing verified PB source: " + pb.sourceId);
    candidates.push({...pb, kind: "verified", time: formatPersonalBest(pb),
      source: source.title, url: source.url, asOf: supplement?.reviewedAt});
  }
  if (profile.needsReview || officialRosterRole(athlete.id)?.status === "ROLE_UNCONFIRMED")
    return candidates;

  for (const mark of officialProfile(athlete.id)?.marks ?? []) {
    const school = rosterAffiliations.find(s => s.university.id === mark.universityId);
    const parsed = parseSchoolClaim(mark);
    if (!school || !parsed || !validSource(mark.source_url, mark.snapshotSha256, mark.date, mark.locator)) continue;
    candidates.push({...parsed, kind: "official", source: school.university.name,
      locator: mark.locator + " · " + mark.label, url: mark.source_url, observedOn: mark.date});
  }
  candidates.push(...declared.get(athlete.id) ?? []);
  return candidates;
}

// Require a later, separately corroborated performance to display a new official
// mark over a verified one. Preserve the reviewed mark and its source.
function select(candidates: Candidate[], athleteId: string, event: EventName, indoor: boolean) {
  const eligible = candidates.filter(m => m.event === event && !!m.indoor === indoor);
  const reviewed = eligible.find(m => m.kind === "verified");
  let best = reviewed;
  for (const m of eligible) {
    if (m.kind !== "official" || (best && m.timeMilliseconds >= best.timeMilliseconds)) continue;
    if (reviewed && (!m.resultUrl || !m.achievedOn || !reviewed.achievedOn ||
        m.achievedOn <= reviewed.achievedOn)) continue;
    best = m;
  }
  if (!best) return null;
  // A later dated declaration that contradicts the quickest mark needs review.
  // A retrieval date cannot establish when an undated roster was updated.
  if (best.kind === "official" && best.asOf) {
    const latest = eligible.filter(m => m.kind === "official" && m.asOf)
      .sort((a,b) => (b.asOf ?? "").localeCompare(a.asOf ?? ""))[0];
    if (latest && latest.timeMilliseconds > best.timeMilliseconds) {
      if (!reviewed) return null;
      best = reviewed;
    }
  }
  const faster = fasterFinish(athleteId, event, best.timeMilliseconds, indoor,
    best.achievedOn ?? best.asOf ?? best.observedOn);
  return {...best, faster: faster ?? undefined, earlier: best === reviewed ? undefined : reviewed};
}

export function profileBests(profile: AthleteArchive) {
  const candidates = profileCandidates(profile);
  return events.map(([event, label]) => {
    const absent = !!profile.supplement?.absentEvents?.some(a => a.event === event);
    const indoor = absent ? null : select(candidates, profile.athlete.id, event, true);
    const best = absent ? null : select(candidates, profile.athlete.id, event, false);
    return {
      event, label, absent, indoor,
      // An unspecific entry can repeat the known indoor performance.
      best: best?.kind === "official" && best.timeMilliseconds === indoor?.timeMilliseconds ? null : best,
    };
  });
}
