import { hakoneTeams, type HakoneRunner, type HakoneTeam } from "./hakone-2027.ts";

export const distances = ["5000 米", "万米", "半马"];
export const bands = [
  ["13:30 以内", "13:30–13:45", "13:45–14:00", "14 分及以上", "未填成绩"],
  ["27 分台", "28 分台", "29 分台", "30 分及以上", "未填成绩"],
  ["破 1 小时", "60 分台", "61 分台", "62 分及以上", "未填成绩"],
];
export const featured = [0, 0, 1];
export const palette = ["#ffbc66", "#4ddbd2", "#488dff", "#ae92fc", "#546985"];
export const universities = hakoneTeams.filter(team => team.name !== "关东学生联合");
export const allRunners = hakoneTeams.flatMap(team =>
  team.runners.map(r => ({ ...r, team: team.name })),
);

// The entry list uses centiseconds. Do not turn missing declarations into zero.
export function band(time: number | null, event: number) {
  if (time === null) return 4;
  if (event === 0) return time <= 81000 ? 0 : time < 82500 ? 1 : time < 84000 ? 2 : 3;
  if (event === 1) return time < 168000 ? 0 : time < 174000 ? 1 : time < 180000 ? 2 : 3;
  return time < 360000 ? 0 : time < 366000 ? 1 : time < 372000 ? 2 : 3;
}

export function counts(runners: HakoneRunner[], event: number) {
  const totals = bands[event].map(() => 0);
  for (const runner of runners) totals[band(runner.times[event], event)]++;
  return totals;
}

export function average(team: HakoneTeam, event: number) {
  if (event === 1) return team.average;
  const times = team.runners.map(r => r.times[event]).filter(t => t !== null)
    .sort((a,b) => a - b).slice(0, 10);
  return times.length === 10 ? Math.round(times.reduce((a,b) => a + b, 0) / 10) : null;
}

export function entryTime(cs: number | null, event: number, precision = event === 2 ? 0 : 2) {
  if (cs === null) return "—";
  const pad = (n: number) => String(n).padStart(2,"0");
  const mins = Math.floor(cs / 6000);
  const start = mins >= 60 ? Math.floor(mins / 60) + ":" + pad(mins % 60) : String(mins);
  const fraction = precision ? "." + pad(cs % 100).slice(0, precision) : "";
  return start + ":" + pad(Math.floor(cs / 100) % 60) + fraction;
}

export function standings(event: number, metric: number) {
  return universities.map(team => {
    const bins = counts(team.runners, event);
    const mean = average(team, event);
    return { team, bins, mean, value: metric < 0 ? mean : bins[metric] };
  }).sort((a, b) => (metric >= 0 ? b.bins[metric] - a.bins[metric] : 0) ||
    (a.mean ?? Infinity) - (b.mean ?? Infinity));
}

export function rankAt<T>(rows: T[], index: number, score: (row: T) => number | null) {
  return rows.findIndex(row => score(row) === score(rows[index])) + 1;
}
