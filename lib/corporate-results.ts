import approvedHttp from "../scripts/official_http.json" with { type: "json" };
import store from "../data/performances/corporate-results.json" with { type: "json" };
import { canonicalAthleteId } from "./athlete-merges.ts";
import { ordinaryResults, validMark, type Performance } from "./best-performances.ts";
import { events, isoDay, parseTime, type EventName } from "./pb-marks.ts";

const distances: Record<EventName, number> = {
  "1500m": 1500, "3000m": 3000, "5000m": 5000, "10000m": 10000,
  "half-marathon": 21097.5, marathon: 42195,
};

function fields(value: unknown, allowed: string[]) {
  if (!value || typeof value !== "object" || Array.isArray(value) ||
      Object.keys(value).some(key => !allowed.includes(key)))
    throw new Error("Unexpected corporate result fields");
  return value as Record<string, unknown>;
}

function text(value: unknown): value is string {
  return typeof value === "string" && !!value.trim() && value.trim() === value;
}

// Reuse only exact PDF partitions already registered by the university importer.
function evidence(value: unknown, race?: { date: string; event: EventName; variant: string; meet: string }) {
  const { url, sha256, pointer } = fields(value, ["url", "sha256", "pointer"]);
  if (!text(url) || !/^https?:\/\/[^/\s]+\/\S*$/.test(url) || !text(pointer) ||
      !text(sha256) || !/^[a-f0-9]{64}$/.test(sha256))
    throw new Error("Invalid corporate evidence");
  const link = new URL(url);
  if (link.username || link.password) throw new Error("Invalid corporate evidence URL");
  if (link.protocol === "http:") {
    const page = /^\/pdf\/page\/(\d+)\b/.exec(pointer);
    if (!race || !page || !approvedHttp.some(p =>
      p.url === url && p.sha256 === sha256 && p.date === race.date && p.event === race.event &&
      p.meet_name === race.meet && p.variant === race.variant && p.pages.includes(Number(page[1]))))
      throw new Error("Unregistered corporate source partition");
  }
  return { id: "document-" + sha256, url, sha256, pointer };
}

function finish(athleteId: string, team: string, value: unknown): Performance {
  const row = fields(value, ["date", "meetName", "event", "time", "rank", "heat", "rankScope",
    "indoor", "representedBy", "source", "variant", "round"]);
  const { date, meetName, time, rank, heat, rankScope, indoor, representedBy, variant = "regular", round = "unknown" } = row;
  const event = events.find(([key]) => key === row.event)?.[0];
  if (!event || !text(date) || !isoDay(date) || !text(meetName) || !text(time) ||
      (rank !== null && (typeof rank !== "number" || !Number.isSafeInteger(rank) || rank <= 0)) ||
      (variant !== "regular" && variant !== "NCG") || (round !== "unknown" && round !== "heat") ||
      (rankScope !== "group" && rankScope !== "overall" && rankScope !== "unknown") || (heat !== undefined && !text(heat)) ||
      (indoor !== null && typeof indoor !== "boolean") || (representedBy !== undefined && !text(representedBy)))
    throw new Error("Invalid corporate finish for " + athleteId);
  const mark = parseTime(event, time);
  const road = event.endsWith("marathon");
  if (!mark || (road && (indoor || variant === "NCG"))) throw new Error("Invalid corporate mark for " + athleteId);
  // Independent of the document, team and time so a correction retains the same race ID.
  const id = ["corporate", athleteId, date, event, heat ?? ""].map(encodeURIComponent).join(":");
  const result: Performance = {
    id, athleteId, observedAffiliation: representedBy ?? team,
    meetId: "corporate:" + date + ":" + encodeURIComponent(meetName), meetName, date,
    event, distanceMetres: distances[event], surface: road ? "road" : "track", indoor,
    variant, heat: heat ?? null, round, rank, rankScope, status: "finished",
    timeOriginal: time, timeMilliseconds: mark.timeMilliseconds, precision: road ? "second" : "centisecond",
    source: evidence(row.source, { date, event, variant, meet: meetName }),
  };
  if (!validMark(result)) throw new Error("Invalid corporate clock format for " + id);
  return result;
}

type Card = { teams: string[]; results: Performance[] };

/** University and profile evidence identify the card only. They never describe a race start. */
export function indexCorporateResults(input: unknown) {
  const { schemaVersion, groups } = fields(input, ["schemaVersion", "groups"]);
  if (schemaVersion !== 1 || !Array.isArray(groups)) throw new Error("Invalid corporate result schema");
  const index = new Map<string, Card>();
  const seen = new Set<string>();
  for (const group of groups) {
    const { athleteId, name, universityId, team, profile, results } = fields(group,
      ["athleteId", "name", "universityId", "team", "profile", "results"]);
    if (!text(athleteId) || !/^athlete-[a-z0-9-]+$/.test(athleteId) || canonicalAthleteId(athleteId) !== athleteId ||
        !text(universityId) || !/^[a-z0-9-]+$/.test(universityId) || !text(name) || !text(team) ||
        !Array.isArray(results) || !results.length)
      throw new Error("Invalid corporate group");
    evidence(profile);
    const card: Card = index.get(athleteId) ?? { teams: [], results: [] };
    if (card.teams.includes(team)) throw new Error("Duplicate corporate group for " + athleteId);
    card.teams.push(team);
    for (const value of results) {
      const row = finish(athleteId, team, value);
      if (seen.has(row.id)) throw new Error("Duplicate corporate finish " + row.id);
      seen.add(row.id);
      card.results.push(row);
    }
    index.set(athleteId, card);
  }
  return index;
}

const cards = indexCorporateResults(store);

export function corporateTrackCount(): number {
  let count = 0;
  for (const card of cards.values()) {
    for (const row of card.results) {
      if (row.surface === "track" && row.status === "finished") count++;
    }
  }
  return count;
}

export function corporatePerformances(athleteId: string): Performance[] {
  return structuredClone(ordinaryResults(cards.get(canonicalAthleteId(athleteId))?.results ?? []));
}

export function corporateTeams(athleteId: string): string[] {
  return [...(cards.get(canonicalAthleteId(athleteId))?.teams ?? [])];
}
