"""University results, R1–R10. Resolve identities only after source verification.

The printed school is a fact about this race. A roster identifies the card,
never a start date. The legacy matcher still verifies archived v1 batches.
"""
import collections
import hashlib
import re
import unicodedata
import uuid

if __package__:
    from .identity_matching import school, variant
    from .performance_documents import DocumentIdentities, record_id, require
    from .race_day_identity import REVIEW_HOLDS
else:
    from identity_matching import school, variant
    from performance_documents import DocumentIdentities, record_id, require
    from race_day_identity import REVIEW_HOLDS

VERSION = "university-results-v2"
NON_TEAM = re.compile(r"同好会|サークル|クラブ|高校|高等学校|附属病院|卒業生|校友会|実業団|OB$|OG$|RC$", re.I)
DAMAGED = re.compile(r"[?？〓□■�\ue000-\uf8ff]|[0-9<>]|[()]")
MARKER = "AUTO_MATCHED_BULK_"
_INELIGIBLE = re.compile(
    r"(?<![a-z])(?:DNS|DNF|DQ|DSQ|NM|NT|DNQ|OTL|PM|OPN?|PACE(?:R|MAKER))(?![a-z])"
    r"|欠場|未出走|棄権|失格|途中退場|参考|非公認|非公式|オープン|ペースメ[ーイ]カー|ペーサー", re.I
)


def _official_finish(row):
    """Check the finish and any visible annotations, never a URL or file path."""
    raw = row.get("raw_record", {})
    if "athleteId" in row:
        if row.get("status") != "finished":
            return False
    elif (row.get("status") != "FINISHED" or row.get("valid_finish") is not True
          or row.get("parse_errors") != [] or not raw or raw.get("DnsFlg") == "1"
          or raw.get("status", "FINISHED") != "FINISHED"):
        return False
    fields = ("athlete_name_original", "school_name_original", "observedName",
              "observedAffiliation", "event_variant", "variant", "role", "comment", "remarks", "bib")
    text = [row.get(k) for k in fields] + [v for k, v in raw.items() if k != "locator"]
    return not any(_INELIGIBLE.search(unicodedata.normalize("NFKC", v))
                   for v in text if isinstance(v, str))


def spelling(value):
    s = unicodedata.normalize("NFKC", value or "").strip()
    return re.sub(r"\s*\((?:大学[1-6]|[1-6]|[MDB][1-6]|\d{2}|\d{4})\)$", "", s).strip()


_GLYPHS = str.maketrans({"奧": "奥", "瀨": "瀬", "神": "神", "德": "徳", "桒": "桑", "濵": "濱", "浜": "濱"})


def key(value):
    return re.sub(r"[・.‐‑’'\-]", "", variant(spelling(value)).translate(_GLYPHS)).casefold()


def near_name(a, b):
    """Flag one missing or substituted glyph for review, never for positive matching."""
    if a == b or max(len(a), len(b)) < 3 or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) == 1
    short, long = sorted((a, b), key=len)
    return any(long[:i] + long[i+1:] == short for i in range(len(long)))


def source_key(row):
    return row["source_file_sha256"], row["source_record_pointer"]


def registration(row, day, digest):
    """Stable registration proposal. Caller must recheck the entire group before saving."""
    title = spelling(row["athlete_name_original"])
    require(key(title) and not DAMAGED.search(title), "Incomplete name")
    h, loc = source_key(row)
    aid = "athlete-" + str(uuid.uuid5(uuid.NAMESPACE_URL, "ekiden:ordinary-result:" + h + ":" + loc))
    sid = "ordinary-identity-" + digest([h, loc])[:16]
    return (dict(id=aid, name=title, birthDate=None, sourceId=sid),
            dict(id=sid, title=row["race_name"], url=row["source_url"], collectedAt=day,
                 revision=h, locator=loc, coverage="Official result name and race-day university only."))


def university_registration(row, full_name, day, digest):
    """Only after confirming the full name against a recognized university directory."""
    require(full_name.endswith(("大学", "大學", "大学校", "短期大学部")) and not NON_TEAM.search(full_name), "Unknown university")
    h, loc = source_key(row)
    uid = "university-" + hashlib.sha256(full_name.encode()).hexdigest()[:12]
    sid = "ordinary-university-" + digest([h, loc])[:16]
    return (dict(id=uid, name=full_name, sourceId=sid),
            dict(id=sid, title=row["race_name"], url=row["source_url"], collectedAt=day,
                 revision=h, locator=loc, coverage="Official affiliation " + row["school_name_original"]
                 + ", checked against the university directory."))


class BulkIdentities(DocumentIdentities):
    def __init__(self, registry, records=()):
        super().__init__(registry)
        self.by_name = collections.defaultdict(set)
        for aid, athlete in self.matcher.athletes.items():
            for text in [athlete["name"], *athlete.get("aliases", [])]:
                if key(text):
                    self.by_name[key(text)].add(aid)
        self.scoped = registry.get("document_scoped_aliases", {})
        self.origins = {}
        # A brand-new card must have a provable registration row in this very batch.
        group = {source_key(r): r for r in records}
        for aid, loc in registry.get("registration_rows", {}).items():
            if loc in group:
                r = group[loc]
                if spelling(r["athlete_name_original"]) == self.matcher.athletes[aid]["name"]:
                    self.origins[aid] = self.affiliation(r)

        self.school_names = collections.defaultdict(set)
        for text, aids in self.by_name.items():
            for aid in aids:
                for h in self.matcher.history.get(aid, []):
                    self.school_names[h.get("university_id")].add((text, aid))
                if aid in self.origins:
                    self.school_names[self.origins[aid]].add((text, aid))

    def university(self, raw):
        label = school(raw)
        if not label or NON_TEAM.search(label):
            return None
        uid = self.matcher.university(raw)
        if label in self.aliases:
            return uid
        parent = label.removeprefix("学連・")
        parent = re.sub(r"(?<=大)(?:学|學)?(?:大学院|大學院|医学部|二部|II部)$", "", parent)
        return uid if school(parent) in self.aliases else None

    def affiliation(self, row):
        label = row["school_name_original"]
        uid = self.university(label)
        local = self.scoped.get(record_id(row))
        if local is None:
            return uid
        if local["label"] != label or NON_TEAM.search(school(label)):
            return None
        return local["id"] if uid in (None, local["id"]) else None

    def resolve(self, row):
        rid = record_id(row)
        title = spelling(row["athlete_name_original"])
        uid = self.affiliation(row)
        if key(title) in {"木村駿太", "小島光稀", "松本琉生", "後川知明", "小川心徠",
                          "斎藤慶", "斉藤慶", "エヴァンスキプロップ"}:
            # Prior conflicts not captured in a plain result row (see the batch log).
            return None, "CONTRADICTION"
        if rid in REVIEW_HOLDS or row.get("counter_evidence") or self.matcher.counter.get(rid):
            return None, "CONTRADICTION"
        if not uid:
            return None, "NON_TEAM" if NON_TEAM.search(school(row["school_name_original"])) else "SCHOOL"
        if not key(title) or DAMAGED.search(title):
            return None, "INCOMPLETE"
        candidates = self.by_name.get(key(title), set())
        if not candidates or candidates.intersection(self.origins):
            if any(aid not in candidates and near_name(text, key(title))
                   for text, aid in self.school_names[uid]):
                return None, "NEAR_NAME"
        if not candidates:
            return None, "NEW_CARD"
        same = []
        for aid in sorted(candidates):
            history = self.matcher.history.get(aid, [])
            if not history:
                if aid not in self.origins or not self.origins[aid]:
                    return None, "UNBOUND"
                schools = {self.origins[aid]}
            else:
                schools = {h.get("university_id") for h in history}
            # An association selection without a home school cannot win or
            # veto an unambiguous match to a separate university athlete.
            if schools == {None} and all(h.get("edition_id") for h in history):
                continue
            if None in schools or not all(schools):
                return None, "UNBOUND"
            if uid not in schools:
                continue
            if len(schools) != 1 or aid in self.evidence[1]:
                return None, "CONTRADICTION"
            same.append(aid)
        if len(same) != 1:
            return None, "AMBIGUOUS" if same else "OTHER_SCHOOL"
        aid = same[0]
        athlete = self.matcher.athletes[aid]
        year = self.name(row["athlete_name_original"])[1]
        birth = athlete.get("birthDate")
        if birth and year and not birth[:4].endswith(year):
            return None, "BIRTH_YEAR"
        history = self.matcher.history.get(aid, [])
        if not history:
            reason = "NEW"
        elif len(candidates) > 1:
            reason = "SCHOOL_UNIQUE"
        elif self.name(athlete["name"])[0] != self.name(title)[0]:
            reason = "SPELLING"
        elif all(h["date"] > row["race_date"] for h in history):
            reason = "PRINTED_SCHOOL"
        else:
            reason = "SAME_SCHOOL"
        return dict(athlete_id=aid, university_id=uid, record_id=rid, rule_version=VERSION,
                    status="AUTO_MATCHED", review_required=False, counter_evidence=[],
                    audit_marker=MARKER + reason, registered_name=athlete["name"]), reason

    def decision(self, record):
        return self.resolve(record)[0]

    def verify(self, match, version):
        super().verify(match, version)
        require(set(match) == set(self.decision(match["source_record"])) | {"source_record"},
                "Unexpected bulk identity fields")

    pending_key = staticmethod(key)
    allow_distinct_heats = False

    def _distinct_heats(self, incoming, existing):
        """The entire day must describe distinct finishes at one meet and school."""
        if not self.allow_distinct_heats:
            return False
        heats, marks, contexts = set(), set(), set()
        for row in (*incoming, *existing):
            heat = row.get("heat")
            if type(heat) is not int or heat <= 0 or heat in heats:
                return False
            if "athleteId" in row:
                if not _official_finish(row):
                    return False
                meet, school, ms = row.get("meetId"), row.get("universityId"), row.get("timeMilliseconds")
            else:
                if row["raw_record"].get("heat") != heat:
                    return False
                meet, school, ms = row.get("race_id"), self.affiliation(row), row.get("finish_time_milliseconds")
            publisher = self.publication(row)
            if (not meet or not school or publisher not in ("team", "organizer")
                    or type(ms) is not int or ms <= 0 or ms in marks):
                return False
            heats.add(heat)
            marks.add(ms)
            contexts.add((meet, school, publisher))
        return len(contexts) == 1

    def screen(self, rows, results, excluded=()):
        """Classify a whole candidate set before registration. Never pick the fastest heat."""
        excluded = set(excluded)
        held, ready = {}, {}
        days = collections.defaultdict(list)
        registered = collections.defaultdict(list)
        by_origin = set()
        for r in results:
            registered[r["athleteId"], r["date"], r["event"]].append(r)
            by_origin.add((r["source"]["sha256"], r["source"]["pointer"]))
        origins = collections.Counter(source_key(row) for row in rows.values())
        for k, row in rows.items():
            if k in excluded:
                held[k] = "PRIOR_HOLD"
                continue
            if source_key(row) in by_origin or origins[source_key(row)] > 1:
                held[k] = "DUPLICATE_ORIGIN"
                continue
            if self.allow_distinct_heats and not _official_finish(row):
                held[k] = "INVALID_FINISH"
                continue
            match, why = self.resolve(row)
            if match:
                aid = match["athlete_id"]
            elif why == "NEW_CARD":
                aid = (self.affiliation(row), self.pending_key(row["athlete_name_original"]))
            else:
                held[k] = why
                continue
            signature = aid, row["race_date"], row["event_type"]
            days[signature].append(k)
            ready[k] = match
        # A date range is inclusive. Any two overlapping intervals share
        # the later start day. Only index observed starts, never expand an
        # arbitrary interval into every calendar day.
        if (any("dateEnd" in r for values in registered.values() for r in values)
                or any("race_date_end" in r for r in rows.values())):
            starts = collections.defaultdict(set)
            for aid, start, event in days.keys() | registered.keys():
                starts[aid, event].add(start)
            for index, end_date in ((days, lambda k: rows[k].get("race_date_end")),
                                    (registered, lambda r: r.get("dateEnd"))):
                spans = [(key, value, end_date(value)) for key, values in index.items()
                         for value in values if end_date(value)]
                for (aid, start, event), value, end in spans:
                    for day in starts[aid, event]:
                        if start < day <= end:
                            index[aid, day, event].append(value)
        pending = collections.defaultdict(set)
        for aid, _, _ in days:
            if isinstance(aid, tuple):
                pending[aid[0]].add(aid[1])
        for signature, keys in days.items():
            aid = signature[0]
            if isinstance(aid, tuple) and any(near_name(aid[1], other) for other in pending[aid[0]]):
                for k in keys:
                    held[k] = "NEAR_NAME"
                    ready.pop(k, None)
                continue
            if signature in registered or len(keys) != 1:
                if self._distinct_heats((rows[k] for k in keys), registered.get(signature, ())):
                    continue
                for k in keys:
                    held[k] = "SAME_DAY"
                    ready.pop(k, None)
        return ready, held
