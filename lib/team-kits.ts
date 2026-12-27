// References are the individual illustrations linked from the 103rd Hakone team list.
// The asset directory is not a manufacturing year. See docs/team-kits.md.
export interface KitDesign {
  reference: `${number}/${string}`;
  accent: string;
  fabric: string;
  chest?: string;
  ink?: string;
  sash: {
    name: string;
    color: string;
    ink: string;
    trim?: string;
    pattern?: "edge" | "half" | "center" | "quarters" | "border";
  };
}

const kits: Record<string, KitDesign> = {
  青山学院大: {
    reference: "2025/005", accent: "#35e1b1", fabric: "#087f82", chest: "青山学院",
    sash: { name: "青山学院大学", color: "#17ac69", ink: "#ffffff", trim: "#ffffff", pattern: "edge" },
  },
  國學院大: {
    reference: "2026/05", accent: "#ff659f", fabric: "#18151b", chest: "國學院大學",
    sash: { name: "國學院大學", color: "#e72f83", ink: "#ffdf7f" },
  },
  順天堂大: {
    reference: "2025/002", accent: "#4cb7ff", fabric: "#005898",
    sash: { name: "順天堂大学", color: "#ffffff", ink: "#f7cb70", trim: "#e31120", pattern: "center" },
  },
  早稲田大: {
    reference: "2025/07", accent: "#ff7f90", fabric: "#621420",
    sash: { name: "早稲田大学", color: "#9e2226", ink: "#ffffff" },
  },
  中央大: {
    reference: "2025/16", accent: "#ff5e61", fabric: "#ffffff",
    sash: { name: "中央大学", color: "#ef141e", ink: "#ffffff" },
  },
  駒澤大: {
    reference: "2025/02", accent: "#bf96ff", fabric: "#ffffff", chest: "駒澤大學",
    sash: { name: "駒澤大学", color: "#593398", ink: "#ffffff" },
  },
  城西大: {
    reference: "2025/03", accent: "#ff834c", fabric: "#d80a1a",
    sash: { name: "城西大学", color: "#ffe600", ink: "#021e76" },
  },
  創価大: {
    reference: "2026/06", accent: "#ff6274", fabric: "#19191c", chest: "創価大学",
    sash: { name: "創価大学", color: "#ed2539", ink: "#ffe696", trim: "#0057a7", pattern: "quarters" },
  },
  帝京大: {
    reference: "2025/09", accent: "#ff626a", fabric: "#ed1225", chest: "帝京大学",
    sash: { name: "帝京大學", color: "#cccdd1", ink: "#201c1d", trim: "#ed1a28", pattern: "border" },
  },
  日本大: {
    reference: "2025/17", accent: "#ff55ae", fabric: "#160e2c",
    sash: { name: "日本大学", color: "#ec0083", ink: "#151033" },
  },
  東洋大: {
    reference: "2025/04", accent: "#a4b7e5", fabric: "#262a3a",
    sash: { name: "東洋大学", color: "#111d46", ink: "#ffffff" },
  },
  中央学院大: {
    reference: "2025/15", accent: "#ffeb50", fabric: "#f7e83e", chest: "中央学院大学", ink: "#754391",
    sash: { name: "中央学院大学", color: "#6e4d89", ink: "#fff053" },
  },
  東海大: {
    reference: "2025/001", accent: "#4eaeff", fabric: "#0056a6",
    sash: { name: "東海大学", color: "#ffffff", ink: "#f2c361", trim: "#233f89", pattern: "half" },
  },
  専修大: {
    reference: "2026/022", accent: "#37dca1", fabric: "#ffffff",
    sash: { name: "専修大学", color: "#91334b", ink: "#ffffff", trim: "#006545", pattern: "half" },
  },
  東京農業大: {
    reference: "2025/003", accent: "#80d666", fabric: "#1b5039", chest: "東京農大",
    sash: { name: "東京農業大学", color: "#ffffff", ink: "#00654d", trim: "#aba080", pattern: "edge" },
  },
  山梨学院大: {
    reference: "2025/13", accent: "#22d5ed", fabric: "#00adcb", chest: "山梨学院",
    sash: { name: "山梨学院大学", color: "#00afca", ink: "#ffffff" },
  },
  大東文化大: {
    reference: "2026/07", accent: "#a5e355", fabric: "#97c849",
    sash: { name: "大東文化大学", color: "#00a043", ink: "#191622" },
  },
  神奈川大: {
    reference: "2025/19", accent: "#64baff", fabric: "#111f49", chest: "神奈川大", ink: "#11254e",
    sash: { name: "神奈川大学", color: "#174d90", ink: "#ffffff" },
  },
  日本体育大: {
    reference: "2025/14", accent: "#70cbff", fabric: "#ffffff", chest: "日本体育大学",
    sash: { name: "日本体育大学", color: "#ffffff", ink: "#082c87" },
  },
  法政大: {
    reference: "2026/23", accent: "#ff913e", fabric: "#1d3162",
    sash: { name: "法政大学", color: "#f57921", ink: "#172954", trim: "#1d3162", pattern: "border" },
  },
  关东学生联合: {
    reference: "2025/21", accent: "#ff7b7b", fabric: "#ffffff", chest: "所属校队服", ink: "#394658",
    sash: { name: "関東学生連合", color: "#ffffff", ink: "#da1020" },
  },
};

export function kitDesign(school: string): KitDesign | null {
  return Object.prototype.hasOwnProperty.call(kits, school) ? kits[school] : null;
}

export function kitColor(school: string): string {
  return kitDesign(school)?.accent ?? "#afc6e3";
}

export function kitSource(school: string): { url: string; label: string } | null {
  const kit = kitDesign(school);
  if (!kit) return null;
  const [directory, number] = kit.reference.split("/");
  return {
    url: `https://www.hakone-ekiden.jp/_assets/${directory}/img_univ_${number}.jpg`,
    label: school === "关东学生联合" ? "箱根官网 · 所属校队服说明" : "箱根官网 · 队服与襷",
  };
}
