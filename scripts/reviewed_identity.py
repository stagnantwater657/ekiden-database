"""School-scoped overrides for individually reviewed cards. No stored IDs are rewritten."""
from collections import defaultdict
import re

if __package__:
    from .ordinary_identity import name_key
else:
    from ordinary_identity import name_key


class ReviewedNames:
    def __init__(self):
        self.names = defaultdict(set)
        self.restricted = {}

    def lookup(self, uid, row):
        key = uid, name_key(row["athlete_name_original"])
        origin = row.get("source_file_sha256"), row.get("source_record_pointer")
        if key in self.restricted and origin not in self.restricted[key]:
            return set(), True
        return self.names.get(key, set()), False


def _check_retired(old, starts, sources, uid):
    """An unassigned relay start needs its own reviewed university evidence."""
    selections = old.get("selection", [])
    expected = {h["result_id"] for h in starts if h.get("selection")}
    if (not isinstance(selections, list) or len(selections) != len(expected)
            or ("selection" in old and not expected)
            or any(not isinstance(p, dict) or p.get("universityId") != uid
                   or not re.fullmatch(r"https://[^/\s]+/\S+", p.get("url", ""))
                   or not re.fullmatch("[0-9a-f]{64}", p.get("sha256", "")) for p in selections)
            or {p.get("resultId") for p in selections} != expected):
        raise ValueError("Missing or invalid reviewed selection evidence")
    if starts:
        if "dns" in old or any(h.get("source_id") or not (h.get("university_id") or h.get("selection")) for h in starts):
            raise ValueError("Unverified reviewed start")
    else:
        # An unused ordinary card can only be retired against its exact DNS row.
        source = sources.get(old["sourceId"], {})
        dns = old.get("dns", {})
        if (old["reuse"] or not old["sourceId"].startswith("ordinary-identity-")
                or not re.fullmatch("[0-9a-f]{64}", dns.get("sha256", ""))
                or not dns.get("locator") or dns["sha256"] != source.get("revision")
                or dns["locator"] != source.get("locator")):
            raise ValueError("Missing or invalid reviewed DNS evidence")


def _guest_returns(groups, cards, live, existing, targets):
    """Combine documented guest appearances without supplying a school or name alias."""
    for group in groups:
        rows = group["appearances"]
        if (not isinstance(rows, list) or len(rows) < 2 or not group.get("teamId")
                or not re.fullmatch(r"https://www\.ivyekiden\.com/[^/\s]+", group["proofUrl"])):
            raise ValueError("Invalid guest return")
        primary = rows[0]["id"]
        combined = []
        for row in rows:
            aid = row["id"]
            starts = live.pop(aid, [])
            if (aid in existing or aid in targets or cards.get(aid, {}).get("name") != group["name"]
                    or len(starts) != 1 or starts[0].get("university_id")
                    or starts[0].get("guest_team") != group["teamId"]
                    or starts[0]["result_id"] != row["resultId"] or starts[0]["seconds"] != row["seconds"]
                    or any(h["edition_id"] == starts[0]["edition_id"] for h in combined)):
                raise ValueError(f"Invalid guest appearance: {aid}")
            combined.extend(starts)
            if aid != primary:
                targets[aid] = primary
        existing.add(primary)
        live[primary] = combined


def reviewed_context(registry, history, merges):
    """Project a live view after all three registries have supplied their own evidence."""
    groups = merges.get("reviewedGroups", [])
    guests = merges.get("guestReturns", [])
    if groups == [] and guests == []:
        return registry, history
    if not isinstance(groups, list) or not isinstance(guests, list) or not merges.get("reviewedAfterBatch"):
        raise ValueError("Invalid reviewed groups or replay boundary")
    cards = {a["id"]: a for a in registry["athletes"]}
    if len(cards) != len(registry["athletes"]):
        raise ValueError("Duplicate athlete ID")
    schools = {u["id"] for u in registry["universities"]}
    sources = {s["id"]: s for s in registry["sources"]}
    existing = set(registry.get("merged_primary_ids", []))
    existing.update(r["primaryId"] for r in merges.get("ordinaryRedirects", []))
    targets, names, live = {}, ReviewedNames(), history.copy()
    for group in groups:
        primary, uid = group["primaryId"], group["universityId"]
        retired = group["retired"]
        if (uid not in schools or not isinstance(retired, list) or not retired
                or cards.get(primary, {}).get("name") != group["name"]
                or primary in existing or primary in targets
                or not any(h.get("university_id") == uid for h in history.get(primary, []))):
            raise ValueError(f"Invalid reviewed primary: {primary}")
        existing.add(primary)
        names.names[uid, name_key(group["name"])].add(primary)
        combined = list(history[primary])
        births = {cards[primary].get("birthDate")}
        for old in retired:
            aid = old["id"]
            card = cards.get(aid, {})
            if (aid in existing or aid in targets or not card or card["name"] != old["name"]
                    or not old.get("sourceId") or card.get("sourceId") != old["sourceId"]
                    or type(old.get("reuse")) is not bool):
                raise ValueError(f"Invalid or overlapping reviewed card: {aid}")
            starts = live.pop(aid, [])
            _check_retired(old, starts, sources, uid)
            births.add(card.get("birthDate"))
            targets[aid] = primary
            combined.extend(starts)
            key = uid, name_key(old["name"])
            names.names[key].add(primary)
            if not old["reuse"]:
                # Preserve the original source rows only. A spelling by itself
                # must never create a fresh card or authorize another result.
                names.restricted[key] = {h["source_row"] for h in starts if "source_row" in h}
        editions = [h["edition_id"] for h in combined if h.get("edition_id")]
        if (len(editions) != len(set(editions)) or len(births - {None}) > 1
                or any(h.get("university_id") not in (uid, None)
                       or h.get("entry_university_id", uid) != uid for h in combined)):
            raise ValueError(f"Conflicting reviewed identity evidence: {primary}")
        live[primary] = combined

    _guest_returns(guests, cards, live, existing, targets)
    active = dict(registry, athletes=[a for a in registry["athletes"] if a["id"] not in targets],
                  merged_primary_ids=sorted(existing), reviewed_names=names, reviewed_targets=targets,
                  before_review=registry, reviewed_after_batch=merges["reviewedAfterBatch"])
    if "document_history" in registry:
        active["document_history"] = live
        for key in ("document_cards", "registration_rows"):
            active[key] = {k: v for k, v in registry[key].items() if k not in targets}
    return active, live
