export interface Performance {
 universityId?: string; observedAffiliation?: string;
 id: string; athleteId: string; meetId: string; meetName: string; date: string; dateEnd?: string;
 event: string; surface: string; distanceMetres: number; indoor: boolean | null;
 variant: string; heat: number | string | null; round: string; timeMilliseconds: number | null;
 timeOriginal: string; precision: string; rank: number | null; rankScope: string; status: string;
 source: { id: string; url: string; sha256: string; pointer: string };
}
export interface MeetSpecification { meetId: string; venue: string | null; indoor: boolean | null; sourceUrl: string; note: string; }
export function specification(row: Performance, meets: readonly MeetSpecification[] = []) {
 const meet = meets.find(m => m.meetId === row.meetId);
 const indoor = row.indoor ?? meet?.indoor ?? null;
 return row.surface === "road" ? "road" : indoor === true ? "indoor" : indoor === false ? "outdoor" : "unknown";
}
/** Keep a meet window visible wherever a finish is shown, including sample bests. */
export function finishDate({ date, dateEnd }: Pick<Performance, "date" | "dateEnd">) {
 if (!dateEnd) return date;
 const end = date.slice(0, 4) === dateEnd.slice(0, 4) ? dateEnd.slice(5) : dateEnd;
 return `${date} 至 ${end}`;
}
export function ordinaryResults(rows: readonly Performance[], event = "", order = "desc") {
 return rows.filter(r => !event || r.event === event).sort((a,b) => (order === "asc" ? 1 : -1) * a.date.localeCompare(b.date) || a.id.localeCompare(b.id));
}
/** Known best within the stored sample, never a verified career PB. Unknown specs remain separate. */
export function knownBests(rows: readonly Performance[], meets: readonly MeetSpecification[] = []) {
 const groups = new Map<string, { key: string; specification: string; verifiedPB: false; results: Performance[] }>();
 for (const r of rows) {
  if (r.status !== "finished" || !Number.isSafeInteger(r.timeMilliseconds) || r.timeMilliseconds! <= 0) continue;
  const spec = specification(r, meets); const key = [r.athleteId,r.event,r.distanceMetres,r.surface,spec].join("|");
  const old = groups.get(key);
  if (!old || r.timeMilliseconds! < old.results[0].timeMilliseconds!) groups.set(key,{key,specification:spec,verifiedPB:false,results:[r]});
  else if (r.timeMilliseconds === old.results[0].timeMilliseconds) old.results.push(r);
 }
 return [...groups.values()].sort((a,b) => a.key.localeCompare(b.key));
}
export function pbCandidates(rows: readonly Performance[], pbs: readonly {event:string; timeMilliseconds:number; indoor?:boolean}[], meets: readonly MeetSpecification[] = []) {
 return knownBests(rows,meets).map(best => {
  const r=best.results[0]; const old=pbs.find(p=>p.event===r.event);
  const comparable=best.specification!=="unknown" && (!old || (old.indoor !== undefined && (old.indoor ? "indoor":"outdoor")===best.specification));
  return {resultId:r.id,event:r.event,specification:best.specification,verifiedPB:false,
   hasExistingPB:!!old, comparison:best.specification==="unknown" ? "SPECIFICATION_REVIEW" : !old ? "NO_EXISTING_PB" : !comparable ? "SPECIFICATION_REVIEW" : r.timeMilliseconds! < old.timeMilliseconds ? "FASTER" : r.timeMilliseconds! > old.timeMilliseconds ? "SLOWER" : "EQUAL",
   requiresCareerEvidence:true};
 });
}
