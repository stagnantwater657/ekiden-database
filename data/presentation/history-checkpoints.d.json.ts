// Describe the archive once instead of inferring a type for every result ID.
// The runtime uses the adjacent JSON, checked in edition-checkpoints.test.ts.
type Checkpoint = [overallRank: number | null, elapsedSeconds: number];

declare const archive: {
  reviewedAt: string;
  archiveSha256: string;
  ntvSha256: Record<string, string>;
  priorResults: Record<string, string>;
  editions: Record<string, Record<string, Checkpoint>>;
};

export default archive;
