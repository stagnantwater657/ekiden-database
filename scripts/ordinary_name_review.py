"""Pre-registration checks for a queue of held ordinary results.

The queue is a subset of a complete, already screened catalogue. The result
is a review proposal, never a replacement for resolve(), screen() or import.
"""
from collections import defaultdict
from itertools import combinations

if __package__:
    from .ordinary_identity import name_key, near_name
else:
    from ordinary_identity import name_key, near_name


# Only use these forms within a school. Never fold other one-character
# differences such as 郎/朗, 昂/昴 or 太/汰 to an athlete ID.
FORMS = str.maketrans("凜黑戶栁渕曾煕", "凛黒戸柳淵曽熙")


def glyph_key(value):
    return name_key(value).translate(FORMS)


def distinct_finishes(left, right):
    """Two places in a single ranking are contrary evidence even without bibs."""
    fields = ("race_id", "race_date", "event_type", "round", "heat", "rank_scope")
    if any(left.get(f) != right.get(f) for f in fields):
        return False
    if left["source_file_sha256"] != right["source_file_sha256"]:
        return False
    if left["source_record_pointer"] == right["source_record_pointer"]:
        return False
    a, b = (r.get("raw_record", {}).get("bib") for r in (left, right))
    return (bool(a and b and str(a) != str(b)) or
            bool(left.get("rank") and right.get("rank") and left["rank"] != right["rank"]))


def review_names(ids, rows, results, roster=()):
    """Return action, unique target or peer key, and source IDs behind a proposal.

    Run only on held near names. Keep same-school full roster spellings first.
    Disagreement between roster, historical observations or active cards blocks
    an automatic choice. Shortened old observations cannot create new aliases.
    """
    observed = defaultdict(lambda: defaultdict(list))
    spellings = defaultdict(set)
    for aid, schools in ids.known.items():
        if len(schools) == 1:
            uid = next(iter(schools))
            spellings[uid, glyph_key(ids.matcher.athletes[aid]["name"])].add(aid)
    for p in roster:
        for source in p["identitySources"]:
            spellings[source["universityId"], glyph_key(p["registeredName"])].add(p["athleteId"])
    for r in results:
        uid = r["universityId"]
        aid = ids.targets.get(r["athleteId"], r["athleteId"])
        if ids.known.get(aid) != {uid} or r["status"] != "finished":
            continue
        name = name_key(r["observedName"])
        if len(name) >= len(name_key(ids.matcher.athletes[aid]["name"])):
            observed[uid, name][aid].append(r["id"])

    grouped = defaultdict(list)
    review = {}
    for k, row in rows.items():
        uid = ids.affiliation(row)
        reason = ids.resolve(row)[1]
        if not uid or reason not in ("NEAR_NAME", "NEW_CARD"):
            review[k] = ("hold", None, [reason])
            continue
        grouped[uid, name_key(row["athlete_name_original"])].append(k)

    separate = defaultdict(set)
    by_race = defaultdict(list)
    for key, keys in grouped.items():
        for k in keys:
            by_race[key[0], rows[k]["race_id"], rows[k]["event_type"]].append((key, k))
    for pairs in by_race.values():
        for (a, ka), (b, kb) in combinations(pairs, 2):
            if near_name(a[1], b[1]) and distinct_finishes(rows[ka], rows[kb]):
                separate[a].add(b)
                separate[b].add(a)
    for key, keys in grouped.items():
        uid, name = key
        exact = observed[key]
        same = spellings[uid, glyph_key(name)] | set(exact)
        peers = {p for p in grouped if p != key and p[0] == uid and glyph_key(p[1]) == glyph_key(name)}
        rivals = separate[key]
        nearby = {p for p in grouped if p[0] == uid and near_name(p[1], name)}
        if len(same) > 1 or rivals & peers or any(ids.known.get(a) != {uid} for a in same):
            proposal = ("hold", None, ["conflicting evidence"])
        elif same:
            aid = next(iter(same))
            if any(aid in observed[p] or aid in spellings[uid, glyph_key(p[1])] for p in rivals):
                proposal = ("hold", None, ["distinct finishes"])
            else:
                proposal = ("history" if aid in exact else "glyph", aid, exact.get(aid, []))
        elif all(ids.resolve(rows[k])[1] == "NEW_CARD" for k in keys):
            if len(peers) == 1 and nearby == peers and not rivals:
                proposal = ("pair", next(iter(peers))[1], [])
            elif rivals and nearby == rivals and not peers:
                proposal = ("separate", None, sorted(p[1] for p in rivals))
            else:
                proposal = ("hold", None, ["no unique match"])
        else:
            proposal = ("hold", None, ["no unique match"])
        review.update(dict.fromkeys(keys, proposal))
    return review
