import type { Database, Edition } from "./model.ts";
import { buildEditionScoreboard } from "./scoreboard.ts";

export interface HistoricalOutboundPoint {
  timeSeconds: number;
  locator: string;
}

// Historical entries have no stages. The early archive publishes 往路タイム
// directly, while NTV publishes an elapsed time at the fifth exchange.
// Keep their labels distinct and never subtract either time from the total.
export function historicalOutbound(db: Database, edition: Edition) {
  if (!edition.historical || edition.raceId !== "hakone") return null;
  const board = buildEditionScoreboard(db, edition.id, 5);
  if (!board?.edition.historical || board.race.id !== "hakone" ||
      board.section.number !== 5 || board.cumulativeMode !== "official") return null;

  const points = new Map<string, HistoricalOutboundPoint>();
  let sourceId: string | null = null;
  for (const { entryId, cumulative } of board.rows) {
    const { mode, timeSeconds, locator } = cumulative;
    if (mode !== "official" || !cumulative.sourceId || !locator ||
        timeSeconds === null || !Number.isSafeInteger(timeSeconds) || timeSeconds <= 0) continue;
    if (sourceId && sourceId !== cumulative.sourceId) return null;
    sourceId = cumulative.sourceId;
    points.set(entryId, { timeSeconds, locator });
  }
  const source = board.sources.find(item => item.id === sourceId);
  if (!source) return null;
  const checkpoint = source.id !== board.edition.sourceId;
  if (checkpoint && source.id !== `ntv-${board.section.id}-sogou`) return null;
  return { points, checkpoint, sources: board.sources };
}
