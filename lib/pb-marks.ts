import { formatPersonalBest } from "./athlete-facts.ts";

export const events = [
  ["1500m", "1500m"], ["3000m", "3000m"], ["5000m", "5000m"],
  ["10000m", "10000m"], ["half-marathon", "半马"], ["marathon", "全马"],
] as const;
export type EventName = typeof events[number][0];

const fields: Record<string, EventName> = {
  "1500m": "1500m", "3000m": "3000m", "5000m": "5000m", "10000m": "10000m",
  half: "half-marathon", "other_マラソン": "marathon",
};

// Conservative quarantine bounds, not a distance classifier.
const bounds: Record<EventName, [number, number]> = {
  "1500m": [195, 450], "3000m": [420, 900], "5000m": [720, 1500],
  "10000m": [1500, 3000], "half-marathon": [3300, 7200], marathon: [6900, 18000],
};

export function parseTime(event: EventName, raw: string) {
  const s = raw.normalize("NFKC").trim().replace(/[’′]/g, "'").replace(/[“”]|''/g, '"');
  const road = event === "half-marathon" || event === "marathon";
  let seconds: number, fraction = "";
  if (road) {
    const hms = /^(\d{1,2})[:°']([0-5]\d)[:']([0-5]\d)"?$/.exec(s)
      ?? /^(\d{1,2})時間(\d{1,2})分([0-5]?\d)秒$/.exec(s);
    const ms = /^(\d{2})[:']([0-5]\d)"?$/.exec(s);
    if (hms && +hms[2] < 60) seconds = +hms[1] * 3600 + +hms[2] * 60 + +hms[3];
    else if (ms) seconds = +ms[1] * 60 + +ms[2];
    else return null;
  } else {
    const clock = /^(\d{1,2})[:.']([0-5]\d)[."](\d{2})$/.exec(s)
      ?? /^(\d{1,2})分([0-5]\d)秒(\d{2})?$/.exec(s);
    if (!clock) return null;
    seconds = +clock[1] * 60 + +clock[2];
    fraction = clock[3] ?? "";
  }
  const [min, max] = bounds[event];
  if (seconds < min || seconds >= max) return null;
  const timeMilliseconds = seconds * 1000 + Number(fraction) * 10;
  return { timeMilliseconds, time: formatPersonalBest({
    timeMilliseconds, precision: fraction ? "centisecond" : "second",
  }) };
}

export function isoDay(day: string) {
  if (!/^\d{4}-\d\d-\d\d$/.test(day)) return false;
  const d = new Date(day);
  return Number.isFinite(+d) && d.toISOString().slice(0, 10) === day;
}

export function parseSchoolClaim(mark: {
  field: string; raw: unknown; verification?: string; context?: string | null; date: string;
}) {
  const event = Object.hasOwn(fields, mark.field) ? fields[mark.field] : undefined;
  if (!event || mark.verification !== "official_pb_claim_only" || typeof mark.raw !== "string")
    return null;
  const text = mark.raw.normalize("NFKC").trim();
  // The old parser also assigned 5000mW, 3000m SC and half-marathon walks to flat runs.
  if (/競歩|室内|屋内|非公認|参考|手動|ネットタイム|indoor|short track/i.test(text + (mark.context ?? "")))
    return null;
  const match = /^(1500m|3000m|5000m|10000m|ハーフ(?:マラソン)?|マラソン)(?:\s*[:/‐-]\s*|\s+)(.+)$/.exec(text);
  if (!match) return null;
  const label = match[1].startsWith("ハーフ") ? "half-marathon" : match[1] === "マラソン" ? "marathon" : match[1];
  if (label !== event) return null;
  const value = match[2]
    .replace(/\s*\(\s*高校:\s*[\d'".:]+\)$/, "")
    .replace(/\s*(?:※亜細亜記録|\((?:留学生|日本人)日大記録\))$/, "")
    .replace(/\[[\d./]+\]$/, "");
  const markTime = parseTime(event, value);
  if (!markTime) return null;
  // A single explicit calendar day only. Don't turn a season, range or retrieval date into a race day.
  const day = /\[(\d{4})\.(\d{1,2})\.(\d{1,2})\]$/.exec(text)
    ?? /^\((\d{4})年(\d{1,2})月(\d{1,2})日\s+([^()]+)\)$/.exec(mark.context ?? "");
  const date = day && [day[1], day[2].padStart(2, "0"), day[3].padStart(2, "0")].join("-");
  const achievedOn = date && isoDay(date) && date <= mark.date ? date : undefined;
  return { ...markTime, event, achievedOn, meet: achievedOn ? day?.[4] : undefined };
}
