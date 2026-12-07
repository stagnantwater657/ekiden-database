import supplements from "../data/rosters/profile-supplements.json" with {type:"json"};
import additions from "../data/registry/university-rosters.json" with {type:"json"};
import type { Registry } from "./model.ts";
export function withRosterRegistry(base: Registry): Registry {
 const output=structuredClone(base);
 for (const key of ["athletes","sources"] as const) {
  for (const entity of additions[key]) {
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
 for (const key of ["athletes", "sources"] as const) {
  const extra=new Set(additions[key].map(e=>e.id));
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
