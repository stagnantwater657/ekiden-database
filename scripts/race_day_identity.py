"""Competition evidence for a previously registered identity, not an enrollment period."""
import datetime
import re

if __package__:
    from .identity_matching import name, variant
else:
    from identity_matching import name, variant

MARKER = "AUTO_MATCHED_RACE_DAY_RESULT"
# Conflicting annotations are not represented in normalized rows. Hold the specific
# original locators on re-import, including single-row imports. See the batch log.
REVIEW_HOLDS = frozenset({
    "candidate-82462d324c246d063bec1ce6",  # host and university disagree on the given name
    "candidate-6809f35d75eefb3e969646e0",  # grade
    "candidate-8dd35a0faae10c348fac8828",  # grade
    "candidate-d72fe8ce3396690e8ba20e75",  # grade
    "candidate-d6d21fe0f040eb77b348eeb2",  # grade
    "candidate-d5f95c23864f4cb33c230d83",  # grade
    "candidate-3144d752b882f877b44671b3",  # grade
    "candidate-1d991dc29e5d456f829981f8",  # reading
    "candidate-263840ee9f5bb8cd7d39ba46",  # reading
    "candidate-d9a073fb072aa2c32435dbdf",  # namesake
    "candidate-6541e5e408db50232107e6ba",  # birth year
})
# Preserve legacy holds on historical replay. The ordinary workflow now
# validates the two different heats against the organizer's original PDF.
REVIEWED_HEATS = frozenset({
    "candidate-9667a2b1d47b6cf33f6b8329",
    "candidate-8518b73a51e8754a6c5fe1d1",
})
REVIEW_HOLDS = REVIEW_HOLDS | REVIEWED_HEATS
HASH = re.compile(r"[0-9a-f]{64}")


def evidence_index(results, editions):
    """Keep primary participation records separate from roster observations."""
    anchors = {}
    unresolved = set()
    for row in results:
        src, identity = row["source"], row["identity"]
        if (row["status"] != "finished" or row["timeMilliseconds"] <= 0
                or not HASH.fullmatch(src["sha256"]) or not src["url"].startswith("https://")
                or not src["pointer"].startswith("/") or identity["marker"] == MARKER):
            continue
        key = (row["athleteId"], identity["sourceRecordId"])
        evidence = (row["id"], row["universityId"], row["date"], row["observedName"],
                    (src["sha256"], src["pointer"]), row["meetId"])
        anchors[key] = evidence if key not in anchors else None

    for edition in editions:
        decisions = {r["recordId"]: r for r in edition["identities"]}
        teams = {e["id"]: e["universityId"] for e in edition["entries"]}
        for row in edition["results"]:
            decision = decisions.get(row["id"])
            if not decision or decision["status"] not in {"new", "confirmed"}:
                unresolved.add(row["athleteId"])
                continue
            school = row.get("representingUniversityId") or teams[row["entryId"]]
            if (school and row["athleteId"] == decision["athleteId"]
                    and row.get("status") == "finished" and (row.get("timeSeconds") or 0) > 0
                    and row.get("locator") and row["sourceId"] in decision["evidenceSourceIds"]):
                key = row["athleteId"], row["id"]
                race = edition["edition"]
                anchors[key] = (row["id"], school, race["date"], decision["observedName"],
                                None, race["id"]) if key not in anchors else None
    return anchors, unresolved


def corroborate(record, decision, athlete, history, evidence):
    """Require a separate ID-bound performance, never a later roster or another candidate."""
    anchors, unresolved = evidence
    aid, uid = athlete["id"], decision["university_id"]
    day = datetime.date.fromisoformat(record["race_date"])
    observed, annotation = name(record["athlete_name_original"])
    if (not uid or aid in unresolved or annotation or not observed
            or variant(observed) != variant(athlete["name"])
            or not history or any(h.get("university_id") != uid for h in history)):
        return None
    matches = []
    for h in history:
        rid = h.get("source_record_id") or h.get("result_id")
        source = h.get("source_row")
        if not rid:
            continue
        if rid == decision["record_id"] or (source and source[0] == record["source_file_sha256"]):
            return None
        proof = anchors.get((aid, rid))
        if not proof:
            continue
        link, school, date, spelling, pointer, meet = proof
        if (uid != school or date != h["date"] or pointer != source or meet == record["race_id"]
                or name(spelling)[0] != observed):
            continue
        # The race itself supplies the affiliation. The other race only identifies the card.
        other = datetime.date.fromisoformat(date)
        if other.year == day.year and other != day:
            matches.append((date, link))
    if not matches:
        return None
    return dict(decision, athlete_id=aid, status="AUTO_MATCHED", review_required=False,
                audit_marker=MARKER, reason="INDEPENDENT_RACE_IDENTITY",
                support_record_id=min(matches)[1])
