import { specification, validMark, type MeetSpecification, type Performance } from "./best-performances.ts";
import { events, isoDay, type EventName } from "./pb-marks.ts";
import type { profileBests } from "./profile-bests.ts";

const distances: Record<EventName, number> = {
  "1500m": 1500, "3000m": 3000, "5000m": 5000, "10000m": 10000,
  "half-marathon": 21097.5, marathon: 42195,
};

export type RaceMark = {
  id: string;
  time: string;
  ms: number;
  date: string;
  dateEnd?: string;
  meet: string;
  url: string;
  locator: string;
  heat?: string | number | null;
};

export type BestSeries = {
  event: EventName;
  spec: ReturnType<typeof specification>;
  best: RaceMark[];
  seasons: Record<number, RaceMark[]>;
  years: Record<number, RaceMark[]>;
};

export type RecordedFinish = RaceMark & Pick<BestSeries, "spec">;

/** Compare only published finishes on this card. This does not date or revise a PB. */
export function fasterRecordedFinish(
  mark: { event: EventName; indoor?: boolean; timeMilliseconds: number; faster?: { timeMilliseconds: number } },
  series: readonly BestSeries[],
): RecordedFinish | undefined {
  // Only the generic track slot can also show a finish with an unspecified venue.
  // Prefer the documented venue on a tie without changing either series.
  const eligible: BestSeries["spec"][] = mark.event.endsWith("marathon") ? ["road"]
    : mark.indoor ? ["indoor"] : mark.indoor === false ? ["outdoor"] : ["outdoor", "unknown"];
  let fastest: RecordedFinish | undefined;
  let limit = Math.min(mark.timeMilliseconds, mark.faster?.timeMilliseconds ?? Infinity);
  for (const spec of eligible) {
    const group = series.find(row => row.event === mark.event && row.spec === spec);
    const finish = group?.best.find(r => !r.id.startsWith("pb/") && r.ms < limit);
    if (finish) {
      fastest = { ...finish, spec };
      limit = finish.ms;
    }
  }
  return fastest;
}

const calendarYear = (day: string) => Number(day.slice(0, 4));
export const seasonYear = (day: string) => calendarYear(day) - (day.slice(5, 7) < "04" ? 1 : 0);

function include(best: RaceMark[], mark: RaceMark) {
  if (best.length && mark.ms > best[0].ms) return;
  if (best.length && mark.ms < best[0].ms) best.length = 0;
  best.push(mark);
}

/** Input is one canonical card's published finishes, never relay legs or staged candidates. */
export function performanceBests(
  athleteId: string, rows: readonly Performance[], meets: readonly MeetSpecification[],
  asOf: string, published: ReturnType<typeof profileBests> = [],
): BestSeries[] {
  if (!isoDay(asOf)) throw new Error("Expected a valid cutoff date");
  const groups = new Map<string, BestSeries>();
  function add(event: EventName, spec: BestSeries["spec"], mark: RaceMark) {
    const key = event + "/" + spec;
    const group: BestSeries = groups.get(key) ?? { event, spec, best: [], seasons: {}, years: {} };
    groups.set(key, group);
    include(group.best, mark);
    // An ambiguous meet window cannot pick a side of a year/season boundary.
    const end = mark.dateEnd ?? mark.date;
    const season = seasonYear(mark.date);
    const year = calendarYear(mark.date);
    if (seasonYear(end) === season) include(group.seasons[season] ??= [], mark);
    if (calendarYear(end) === year) include(group.years[year] ??= [], mark);
  }

  const finishes = new Set<string>();
  for (const row of rows) {
    const event = events.find(([key]) => key === row.event)?.[0];
    if (!event || row.athleteId !== athleteId || row.status !== "finished" ||
        row.distanceMetres !== distances[event] || row.timeMilliseconds == null || !validMark(row) ||
        !isoDay(row.date) || row.date > asOf ||
        (row.dateEnd != null && (!isoDay(row.dateEnd) || row.dateEnd < row.date || row.dateEnd > asOf)) ||
        !row.meetId || !row.meetName.trim() || !row.source?.pointer?.trim() ||
        !/^https?:\/\/[^/\s]+\//.test(row.source.url) || !/^[a-f0-9]{64}$/.test(row.source.sha256) ||
        !["final", "timed-final", "heat", "unknown"].includes(row.round)) continue;
    const road = event.endsWith("marathon");
    if (row.surface !== (road ? "road" : "track") ||
        !(row.variant === "regular" || (!road && row.variant === "NCG"))) continue;
    const matching = meets.filter(m => m.meetId === row.meetId);
    const indoor = matching[0]?.indoor;
    if (matching.length > 1 || (indoor != null && row.indoor != null && row.indoor !== indoor) ||
        (road && (indoor || row.indoor))) continue;
    add(event, specification(row, matching), {
      id: row.id, date: row.date, dateEnd: row.dateEnd, time: row.timeOriginal,
      ms: row.timeMilliseconds, meet: row.meetName, heat: row.heat,
      url: row.source.url, locator: row.source.pointer,
    });
    if (!row.dateEnd) finishes.add([event, row.date, row.timeMilliseconds].join("/"));
  }

  // A dated verified result or an independently corroborated PB can cover a
  // race absent from our ordinary archive. A roster observation alone cannot.
  for (const { event, best, indoor } of published) {
    for (const pb of [best, best?.earlier, indoor, indoor?.earlier]) {
      if (!pb || !pb.achievedOn || !isoDay(pb.achievedOn) || pb.achievedOn > asOf ||
          !pb.meet || (pb.kind !== "verified" && !(pb.kind === "official" && pb.resultUrl))) continue;
      const key = [event, pb.achievedOn, pb.timeMilliseconds].join("/");
      if (finishes.has(key)) continue;
      const spec = event.endsWith("marathon") ? "road" : pb.indoor ? "indoor" : "unknown";
      add(event, spec, {
        id: "pb/" + key, date: pb.achievedOn, time: pb.time, ms: pb.timeMilliseconds,
        meet: pb.meet, url: pb.resultUrl ?? pb.url, locator: pb.resultLocator ?? pb.locator,
      });
    }
  }
  return [...groups.values()].sort((a, b) => a.event.localeCompare(b.event) || a.spec.localeCompare(b.spec));
}
