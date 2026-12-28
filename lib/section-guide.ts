import { stations } from "./compare-schools";

export const guideRaces = ["hakone", "all-japan", "izumo"] as const;
export type GuideRace = (typeof guideRaces)[number];

export const guides = {
  hakone: {
    title: "箱根驿传",
    short: "箱根",
    stops: stations,
    course: "https://www.hakone-ekiden.jp/course/",
    defaultLeg: 5,
  },
  "all-japan": {
    title: "全日本大学驿传",
    short: "全日本大学驿传",
    stops: ["热田神宫", "名古屋藤前", "桑名长岛町", "四日市羽津", "铃鹿林崎町",
      "津市河芸町", "津市藤方", "松阪丰原町", "伊势神宫"],
    course: "https://www.iuau.jp/jigyo/2026/zennichi.pdf",
    defaultLeg: 1,
  },
  izumo: {
    title: "出云驿传",
    short: "出云驿传",
    stops: ["出云大社", "出云市役所", "斐川", "平田", "鸢巢", "岛根酒庄", "出云巨蛋"],
    course: "https://www.iuau.jp/jigyo/2026/izumo.pdf",
    defaultLeg: 1,
  },
};

export function isGuideRace(id: string): id is GuideRace {
  return guideRaces.some(race => race === id);
}

export function guidePath(race: GuideRace, leg: number) {
  return race === "hakone" ? "/compare/sections/" + leg : "/compare/sections/" + race + "/" + leg;
}

export function yearRanges(years: number[]) {
  if (!years.length) return "暂无符合条件的年份";
  const ranges: [number, number][] = [];
  for (const year of years) {
    const last = ranges.at(-1);
    if (last && last[1] + 1 === year) last[1] = year;
    else ranges.push([year, year]);
  }
  if (ranges.length > 4) return `${years[0]}–${years.at(-1)} 年间共 ${years.length} 届`;
  return ranges.map(([a, b]) => a === b ? a : `${a}–${b}`).join("、");
}

export function guideTitle(race: GuideRace, leg: number) {
  const { short, stops } = guides[race];
  return `${short} ${leg} 区 · ${stops[leg-1]} → ${stops[leg]} · EKIDEN DATABASE`;
}
