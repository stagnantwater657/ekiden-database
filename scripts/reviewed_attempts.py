"""Disambiguate explicit numbered starts in an approved report. Never invent a heat."""
import json
from pathlib import Path

_REVIEWS = json.loads(Path(__file__).with_name("reviewed-attempts.json").read_bytes())


def attempt_key(row):
    """Return (source, paragraph, ordinal) only for a pinned finish, before or after import."""
    if row.get("heat") is not None or row.get("rank") is not None:
        return None
    stored = "athleteId" in row
    src = row.get("source", {})
    pointer = src.get("pointer") if stored else row.get("source_record_pointer")
    if not pointer or "/attempt/" not in pointer:
        return None
    for review in _REVIEWS:
        base = review["paragraph"]
        digest = review["sha256"]
        if not pointer.startswith(base + "/attempt/"):
            continue
        if stored:
            if (row.get("athleteId") != review["athlete"] or
                    row.get("universityId") != review["university"] or
                    row.get("status") != "finished" or row.get("dateEnd")):
                continue
            actual = (src.get("id"), src.get("sha256"), src.get("url"), row.get("meetId"),
                      row.get("date"), row.get("event"), row.get("observedName"),
                      row.get("observedAffiliation"), row.get("rankScope"))
            ms, mark = row.get("timeMilliseconds"), row.get("timeOriginal")
        else:
            if (row.get("status") != "FINISHED" or row.get("race_date_end") or
                    row.get("raw_record", {}).get("locator") != pointer.removeprefix("/html/")):
                continue
            actual = (row.get("source_id"), row.get("source_file_sha256"), row.get("source_url"),
                      row.get("race_id"), row.get("race_date"), row.get("event_type"),
                      row.get("athlete_name_original"), row.get("school_name_original"), row.get("rank_scope"))
            ms, mark = row.get("finish_time_milliseconds"), row.get("finish_time")
        if (row.get("round") != review["round"] or
                actual != ("document-" + digest, digest, review["url"], review["meet_id"],
                           review["date"], review["event"], review["name"], review["team"], "unknown")):
            continue
        for ordinal, item in enumerate(review["attempts"], 1):
            if (pointer == f"{base}/attempt/{ordinal}" and mark == item["time"]
                    and type(ms) is int and ms == item["milliseconds"]):
                return digest, base, ordinal
    return None


def distinct_attempts(rows):
    keys = [attempt_key(r) for r in rows]
    return (len(keys) > 1 and all(keys) and len({k[:2] for k in keys}) == 1
            and len(set(keys)) == len(keys)
            and len({r.get("timeMilliseconds", r.get("finish_time_milliseconds")) for r in rows}) == len(keys))
