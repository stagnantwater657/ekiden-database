import { average, universities } from "./hakone-board.ts";
import type { HakoneRunner } from "./hakone-2027.ts";

export const stations=["大手町","鹤见","户塚","平塚","小田原","芦之湖","小田原","平塚","户塚","鹤见","大手町"];
export const events = ["5000m", "10000m", "half-marathon"] as const;
export const entryUrl = "https://www.kgrr.org/files/competition/148/40/103hakone_teamentrylist1217.pdf";

// Registration row numbers, including unlinked rows, are scoped to this edition.
export const squads = universities.map(team => ({
  name: team.name,
  runners: team.runners.map((p, i) => ({ ...p, slot: i, name: p.name.normalize("NFKC") })),
  means: events.map((_, i) => average(team, i)),
}));
export type Squad = typeof squads[number];
export type Runner = Squad["runners"][number];
const currentSchools = new Set(squads.map(t => t.name));
// Only use an abbreviated label for a known team. Historical cards remain untouched.
export function normalizeSchool(name: string) {
  const short = name.replace(/大学$/, "大");
  return currentSchools.has(short) ? short : name;
}

export function pairFor(left?: string, right?: string) {
  const first = squads.find(t => t.name === left) ?? squads.find(t => t.name === "中央大")!;
  const second = squads.find(t => t !== first && t.name === right) ?? squads.find(t => t !== first)!;
  return [first, second] as const;
}

export function ranked(team: Squad, event: number, grades = "all") {
  return team.runners.filter(p => grades === "all" || (grades === "junior" ? p.grade <= 2 :
    grades === "senior" ? p.grade >= 3 : p.grade === Number(grades)))
    .sort((a, b) => (a.times[event] ?? Infinity) - (b.times[event] ?? Infinity) || a.slot - b.slot);
}

export const goals = [
  ["13:30 以内", "13:45 以内", "14 分以内"],
  ["27 分台", "跑进 29 分", "跑进 30 分"],
  ["跑进 61 分", "跑进 62 分", "跑进 63 分"],
];
const cutoffs = [[81000,82500,84000],[168000,174000,180000],[366000,372000,378000]];

export function passing(people: readonly HakoneRunner[], event: number, limit: number) {
  const time = cutoffs[event][limit];
  return people.filter(p => {
    const cs = p.times[event];
    if (cs == null) return false;
    if (event === 0) return cs <= time;
    if (event === 1 && limit === 0) return cs >= 162000 && cs < time;
    return cs < time;
  }).length;
}

export function schoolTable(event: number, byCount: boolean) {
  const rows = squads.map(team => ({
    team, mean: team.means[event], count: passing(team.runners, event, 1),
  })).sort((a,b) => (byCount ? b.count - a.count : 0) || (a.mean ?? Infinity) - (b.mean ?? Infinity));
  const value = (row: typeof rows[number]) => byCount ? row.count : row.mean;
  return rows.map(row => ({...row, rank: value(row) == null ? null :
    rows.findIndex(r => value(r) === value(row)) + 1}));
}
export type Lineup = (number | null)[];

export function readLineup(saved: unknown, size: number): Lineup {
  const all: unknown[] = Array.isArray(saved) ? saved : [];
  const seen = new Set<number>();
  return Array.from({length: 10}, (_, i) => {
    const val = all[i];
    if (typeof val !== "number" || !Number.isInteger(val) || val < 0 || val >= size || seen.has(val)) return null;
    seen.add(val);
    return val;
  });
}
export function assign(line: Lineup, leg: number, slot: number | null): Lineup {
  const result = [...line];
  const old = slot == null ? -1 : line.indexOf(slot);
  if (old >= 0) result[old] = line[leg];
  result[leg] = slot;
  return result;
}
export function fillBlanks(line: Lineup, team: Squad) {
  const ready = ranked(team, 1).filter(p => p.times[1] != null && !line.includes(p.slot));
  return line.map(v => v ?? ready.shift()?.slot ?? null);
}
export function lineupMean(line: Lineup, team: Squad, event: number) {
  const times = line.flatMap(slot => slot === null ? [] : team.runners[slot].times[event] ?? []);
  return { count: times.length, mean: times.length ? Math.round(times.reduce((a,b) => a+b,0)/times.length) : null };
}
