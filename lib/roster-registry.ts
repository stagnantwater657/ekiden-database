import ordinaryAthletes from "../data/registry/ordinary-athletes.json" with {type:"json"};
import supplementData from "../data/rosters/profile-supplements.json" with {type:"json"};
import rosterData from "../data/registry/university-rosters.json" with {type:"json"};
import type { Registry } from "./model.ts";

type RosterIdentity = {
 universityId: string;
 sourceId: string;
 sourceUrl: string;
 locator: string;
 season: number | null;
 retrievedAt: string;
};
type RosterStore = Pick<Registry, "athletes" | "sources"> & {
 universities?: Registry["universities"];
 profiles: {athleteId: string; registeredName: string; identitySources: RosterIdentity[]}[];
 snapshots: {key: string; university_id: string; roster_url: string; source_type?: string}[];
};
type OfficialObservation = {field: string; date: string; raw: string; source_url: string; locator: string; season?: number | null; verification?: string};
type SchoolMark = Omit<OfficialObservation, "raw"> & {
 raw: unknown; label?: string | null; universityId: string; snapshotSha256: string; context?: string | null;
};
type OfficialProfile = {athleteId: string; facts: OfficialObservation[]; marks: SchoolMark[]};
type OfficialRole = {status: string; evidence: {source_url: string; raw: string}};
const supplements: {profiles: OfficialProfile[]; roles: Record<string, OfficialRole>} = supplementData;
export const additions: RosterStore = rosterData;
export function withRosterRegistry(base: Registry): Registry {
 const output=structuredClone(base);
 const supplemental: Partial<Registry> = {
  ...additions,
  athletes: [...additions.athletes, ...ordinaryAthletes.athletes],
  sources: [...additions.sources, ...ordinaryAthletes.sources],
 };
 for (const key of ["athletes","sources","universities"] as const) {
  for (const entity of supplemental[key] ?? []) {
   const previous=output[key].find(e=>e.id===entity.id);
   if (previous && JSON.stringify(previous)!==JSON.stringify(entity)) throw new Error(`Conflicting roster registry ID: ${entity.id}`);
   if (!previous) (output[key] as {id:string}[]).push(structuredClone(entity));
  }
 }
 return output;
}
export function rosterProfile(athleteId: string) { return additions.profiles.find(p=>p.athleteId===athleteId) ?? null; }

/** Keep roster entities in their own append-only store when an ekiden batch is written. */
export function withoutRosterAdditions(merged: Registry, base: Registry): Registry {
 const output=structuredClone(merged);
 const supplemental: Partial<Registry> = {
  ...additions,
  athletes: [...additions.athletes, ...ordinaryAthletes.athletes],
  sources: [...additions.sources, ...ordinaryAthletes.sources],
 };
 for (const key of ["athletes", "sources", "universities"] as const) {
  const extra=new Set((supplemental[key] ?? []).map(e=>e.id));
  const original=new Set(base[key].map(e=>e.id));
  (output[key] as {id:string}[]) = output[key].filter(e=>original.has(e.id) || !extra.has(e.id));
 }
 return output;
}

const officialProfiles = new Map(supplements.profiles.map(profile => [profile.athleteId, profile]));
const rosterRoles = new Map(Object.entries(supplements.roles));
export function officialProfile(athleteId: string) {
 return officialProfiles.get(athleteId) ?? null;
}
export function officialRosterRole(athleteId: string) {
 return rosterRoles.get(athleteId) ?? null;
}
export function officialRosterFact(athleteId: string, field: string) {
 const matching = officialProfile(athleteId)?.facts.filter(fact => fact.field === field) ?? [];
 return matching.sort((a,b) => b.date.localeCompare(a.date))[0] ?? null;
}
