import Link from "next/link";
import { canonicalAthleteId } from "../lib/athlete-merges";
import type { Database } from "../lib/model";
import { ordinaryResultsStore } from "../lib/ordinary-data";
import { formatTime } from "../lib/query";
import { getRepository } from "../lib/repository";
import { officialProfile } from "../lib/roster-registry";
import { getResultHonors } from "../lib/scoreboard";
import { ResultBadges } from "./result-badges";
import styles from "./season-spotlight.module.css";

interface Start {
  id: string;
  athleteId: string;
  universityId: string | null;
  date: string;
  title: string;
  detail: string;
  mark: string;
  grade?: string | null;
  relay?: boolean;
}

// The editorial selection pins individual finishes, including the exact heat.
function trackStart(id: string, title: string) {
  const row = ordinaryResultsStore.results.find(result => result.id === id);
  if (!row || row.status !== "finished") throw new Error(`Missing track finish: ${id}`);
  const distance = row.event === "10000m" ? "万米" : `${row.distanceMetres} 米`;
  const heat = row.heat === null ? "" : `${row.heat}组`;
  const place = row.rankScope === "group" && row.rank !== null ? `${row.rank}位` : "";
  return {
    id, title, date: row.date, mark: row.timeOriginal,
    athleteId: canonicalAthleteId(row.athleteId),
    universityId: row.universityId,
    detail: heat ? `${distance} · ${heat}${place}` : distance,
    distance, heat, place,
  };
}

const march = trackStart("performance-475c2cef6c6227d71f21e42b", "MARCH 对抗赛");
const ncg27 = trackStart("performance-7f8363bfd9a0eaa9aa7f93f5", "第 27 回 NITTAIDAI Challenge Games");
const kokushikan = trackStart("performance-0b91b3a43e7cf65ef3d90bc6", "国士舘大学校内长距离竞技会");
const ncg26 = trackStart("performance-f0c82118c573d1da249186fd", "第 26 回 NITTAIDAI Challenge Games");
const briefs = [
  trackStart("performance-dc2f2c47ad805e63bcb61e47", "橿原市长距离记录会"),
  trackStart("performance-5d4c01a49cb28883086c8092", "国士舘大学长距离竞技会"),
  trackStart("performance-aac4fbd681abfdaff7bc6c90", "大阪长距离挑战赛"),
];

function relayStart(db: Database, id: string): Start {
  const result = db.results.find(row => row.id === id);
  if (!result || result.status !== "finished") throw new Error(`Missing relay finish: ${id}`);
  const section = db.sections.find(row => row.id === result.sectionId)!;
  const edition = db.editions.find(row => row.id === section.editionId)!;
  const entry = db.entries.find(row => row.id === result.entryId)!;
  const showRank = result.rank !== null && !getResultHonors(id)?.sectionAward;
  return {
    id, relay: true, date: edition.date, grade: result.grade,
    athleteId: result.athleteId,
    universityId: result.representingUniversityId ?? entry.universityId,
    title: edition.raceId === "all-japan" ? "全日本大学驿传" : "出云驿传",
    detail: `${section.number}区${showRank ? ` 区间${result.rank}位` : ""}`,
    mark: formatTime(result.timeSeconds),
  };
}

function runner(db: Database, start: Start) {
  const athlete = db.athletes.find(row => row.id === start.athleteId)!;
  const school = db.universities.find(row => row.id === start.universityId)!;
  return { name: athlete.name.replace(/\s+/g, ""), school: school.name };
}

function RaceDate({ date }: { date: string }) {
  return <time dateTime={date}>{date.slice(5).replace("-", ".")}</time>;
}

export async function SeasonSpotlight() {
  const db = await getRepository().catalog();
  const relay = (id: string) => relayStart(db, id);

  function card(first: Start, second: Start) {
    const { athleteId } = first;
    if (second.athleteId !== athleteId) throw new Error(`Mismatched spotlight finishes: ${athleteId}`);
    const { name, school } = runner(db, first);
    const grade = first.grade ?? second.grade ?? officialProfile(athleteId)?.facts.find(
      fact => fact.field === "grade" && fact.date.startsWith("2026-"),
    )?.raw.replace(/年生?$/, "");
    return (
      <Link className={styles.card} href={`/athletes/${athleteId}`} prefetch={false}>
        <span className={styles.name} lang="ja">{name}<i aria-hidden="true">›</i></span>
        <span className={styles.team}><span lang="ja">{school}</span>{grade && ` · ${grade}年`}</span>
        {[first, second].map(start => (
          <span className={styles.start} key={start.id}>
            <b><RaceDate date={start.date} />{start.title}</b>
            <small>{start.detail}{start.relay && <ResultBadges resultId={start.id} />}</small>
            <strong>{start.mark}</strong>
          </span>
        ))}
      </Link>
    );
  }

  return (
    <section className={styles.spotlight} aria-labelledby="ek-watch">
      <h2 id="ek-watch">瞩目选手</h2>
      <div className={styles.columns}>
        <div className={styles.track}>
          <h3>
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <circle cx="12" cy="14" r="8" /><path d="M9 2h6m-3 0v4m0 8 4-4m2-2 3-3" />
            </svg>
            近期场地赛
          </h3>
          <div id="ek-track-stars" className={styles.cards}>
            {card(march, relay("aj26-result-03-6"))}
            {card(ncg27, relay("aj26-result-06-2"))}
            {card(kokushikan, ncg26)}
          </div>
        </div>
        <div className={styles.relay}>
          <h3>
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <path d="M5 22V3m0 1c5-4 9 4 15 0v10c-6 4-10-4-15 0" />
            </svg>
            本季驿传
          </h3>
          <div id="ek-relay-stars" className={styles.cards}>
            {card(relay("aj26-result-05-3"), relay("iz26-result-07-4"))}
            {card(relay("aj26-result-11-7"), relay("iz26-result-13-3"))}
            {card(relay("aj26-result-05-8"), relay("iz26-result-07-6"))}
          </div>
        </div>
      </div>
    </section>
  );
}

export async function RaceBulletin() {
  const db = await getRepository().catalog();
  return (
    <section className={styles.bulletin} aria-labelledby="ek-bulletin">
      <div className={styles.heading}>
        <h2 id="ek-bulletin">赛场速递</h2>
        <a href="#season" id="ek-season-link">赛季数据 <span aria-hidden="true">›</span></a>
      </div>
      <div className={styles.briefs} id="ek-articles">
        {briefs.map(start => {
          const { name, school } = runner(db, start);
          return (
            <Link key={start.id} href={`/athletes/${start.athleteId}#ordinary-results`} prefetch={false}>
              <article>
                <h3><RaceDate date={start.date} />{start.title}</h3>
                <p>
                  <span lang="ja">{school}</span>的<span lang="ja">{name}</span>
                  {start.place
                    ? <>以 <b>{start.mark}</b> 获 {start.distance} {start.heat}{start.place}。</>
                    : <>在 {start.distance} {start.heat}跑出 <b>{start.mark}</b>。</>}
                </p>
              </article>
            </Link>
          );
        })}
      </div>
    </section>
  );
}
