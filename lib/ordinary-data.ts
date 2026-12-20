import { closeSync, fstatSync, openSync, readFileSync, readSync } from "node:fs";
import { join } from "node:path";
import type results from "../data/performances/results.json";
import type athletes from "../data/registry/ordinary-athletes.json";

type ResultsStore = typeof results;

function readText(fd: number, start: number, end: number) {
  const bytes = Buffer.alloc(end - start);
  for (let offset = 0; offset < bytes.length;) {
    const count = readSync(fd, bytes, offset, bytes.length - offset, start + offset);
    if (count === 0) throw new Error("Ordinary results store ended during read");
    offset += count;
  }
  return bytes.toString("utf8");
}

function loadResults(): ResultsStore {
  const fd = openSync(join(process.cwd(), "data", "performances", "results.json"), "r");
  try {
    const size = fstatSync(fd).size;
    // The formal store writes schemaVersion followed by results. Parse complete
    // rows in batches to bound temporary strings under the runtime heap cap.
    const header = readText(fd, 0, Math.min(size, 256))
      .match(/^\s*\{\s*"schemaVersion"\s*:\s*1\s*,\s*"results"\s*:\s*\[/);
    if (!header) throw new Error("Unsupported ordinary results store header");
    const start = Buffer.byteLength(header[0]);
    const rows: ResultsStore["results"] = [];
    const buffer = Buffer.alloc(64 * 1024);
    let chunkStart = start;
    let depth = 0;
    let inString = false;
    let escape = false;
    let boundaries = 0;

    for (let position = start; position < size;) {
      const count = readSync(fd, buffer, 0, buffer.length, position);
      if (count === 0) break;
      for (let i = 0; i < count; i++) {
        const byte = buffer[i];
        const offset = position + i;
        if (inString) {
          if (escape) escape = false;
          else if (byte === 0x5c) escape = true;
          else if (byte === 0x22) inString = false;
        } else if (byte === 0x22) {
          inString = true;
        } else if (byte === 0x5d && depth === 0) {
          const finalChunk = readText(fd, chunkStart, offset);
          if (chunkStart !== start && !finalChunk.trim()) throw new Error("Trailing comma in ordinary results");
          rows.push(...JSON.parse("[" + finalChunk + "]"));
          const metadata: ResultsStore = JSON.parse(header[0] + readText(fd, offset, size));
          return { ...metadata, results: rows };
        } else if (byte === 0x5b || byte === 0x7b) {
          depth++;
        } else if (byte === 0x5d || byte === 0x7d) {
          depth--;
        } else if (byte === 0x2c && depth === 0 && ++boundaries === 512) {
          rows.push(...JSON.parse("[" + readText(fd, chunkStart, offset) + "]"));
          chunkStart = offset + 1;
          boundaries = 0;
        }
      }
      position += count;
    }
    throw new Error("Unterminated ordinary results array");
  } finally {
    closeSync(fd);
  }
}

// The standalone server ships the formal JSON as assets outside the code bundle.
export const ordinaryResultsStore = loadResults();
export const ordinaryAthleteStore: typeof athletes = JSON.parse(
  readFileSync(join(process.cwd(), "data", "registry", "ordinary-athletes.json"), "utf8"),
);
