"""R19 ordinary results. Bind identity to a documented university, never to a selection."""
from datetime import date
import json
from pathlib import Path
import re

if __package__:
    from .bulk_identity import registration as bulk_registration
    from .bulk_identity import BulkIdentities, school, _official_finish, DAMAGED, NON_TEAM, key, near_name, spelling
    from .performance_documents import record_id, require, unique_object
    from .race_day_identity import REVIEW_HOLDS, REVIEWED_HEATS
    from . import performance_documents as docs
    from .reviewed_attempts import distinct_attempts
else:
    from bulk_identity import registration as bulk_registration
    from bulk_identity import BulkIdentities, school, _official_finish, DAMAGED, NON_TEAM, key, near_name, spelling
    from performance_documents import record_id, require, unique_object
    from race_day_identity import REVIEW_HOLDS, REVIEWED_HEATS
    import performance_documents as docs
    from reviewed_attempts import distinct_attempts

VERSION = "university-results-v3"
MAX_FINISH_MILLISECONDS = {"5000m": 1_020_000, "5km": 1_020_000,
                           "half-marathon": 4_500_000, "marathon": 10_800_000}
EVIDENCE = Path(__file__).with_name("ordinary-evidence.json")
# Only interchangeable glyphs. A reading, edit distance or surname is never an ID.
FORMS = str.maketrans({"眞": "真", "遙": "遥", "\U00020bb7": "吉", "宫": "宮", "ヶ": "ケ"})

PDF_RADICALS = str.maketrans("⻄⻑⻘⺒", "西長青巳")
# Unmapped radicals and supplementary private-use characters need source review.
UNREADABLE = re.compile(r"[\u2e80-\u2eff\u2f00-\u2fd5\U000f0000-\U000ffffd\U00100000-\U0010fffd]")


def exceeds_finish_limit(event, milliseconds):
    if event == "10000m":
        return type(milliseconds) is int and milliseconds >= 2_100_000
    limit = MAX_FINISH_MILLISECONDS.get(event)
    return limit is not None and type(milliseconds) is int and milliseconds > limit


def normalize_radicals(text):
    return (text or "").translate(PDF_RADICALS)


def registration(row, day, digest):
    """Propose a legible ordinary card without altering the source record or its ID."""
    title = normalize_radicals(row["athlete_name_original"])
    require(not UNREADABLE.search(title), "Unresolved character in registration")
    return bulk_registration(dict(row, athlete_name_original=title), day, digest)


def _date(value):
    if isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    return None


def name_key(value):
    return re.sub("[\ufe00-\ufe0f\U000e0100-\U000e01ef]", "", key(normalize_radicals(value))).translate(FORMS)


class OrdinaryIdentities(BulkIdentities):
    """Associate a printed result with one school. Do not edit relay identities."""

    pending_key = staticmethod(name_key)

    allow_distinct_heats = True

    @staticmethod
    def publication(row):
        """For validated catalogue rows only. Import rechecks the exact document and locator."""
        src = row.get("source", {})
        url = row.get("source_url", src.get("url"))
        digest = row.get("source_file_sha256", src.get("sha256"))
        if (not url or not digest or not docs.HASH.fullmatch(digest)
                or row.get("source_id", src.get("id")) != "document-" + digest):
            return None
        def matches(entry):
            return (entry["url"] == url and entry["sha256"] == digest
                    and entry["meet_id"] == row.get("race_id", row.get("meetId"))
                    and entry["date"] == row.get("race_date", row.get("date"))
                    and entry.get("date_end") == row.get("race_date_end", row.get("dateEnd"))
                    and entry["event"] == row.get("event_type", row.get("event")))

        if docs.x_host(url):
            reviews = json.loads(docs.OFFICIAL_X.read_bytes(), object_pairs_hook=unique_object)
            publishers = [p["publisher"] for p in reviews if matches(p["entry"])]
            return publishers[0] if len(publishers) == 1 else None
        teams = json.loads(docs.OFFICIAL_TEAMS.read_bytes(), object_pairs_hook=unique_object)
        if any(x["sha256"] == digest or x["url"] == url for x in teams):
            return "team" if any(matches(x) for x in teams) else None
        if url.startswith("http://"):
            approved = json.loads(docs.OFFICIAL_HTTP.read_bytes(), object_pairs_hook=unique_object)
            return "organizer" if any(matches(x) for x in approved) else docs.reviewed_http_html.publication(row)
        # Other reviewed catalogue layouts are organizer or designated timer results.
        return "organizer" if url.startswith("https://") else None

    def _distinct_heats(self, incoming, existing):
        # A school may explicitly number two finishes without saying which heats they ran.
        incoming = tuple(incoming)
        if super()._distinct_heats(incoming, existing):
            return True
        combined = (*incoming, *existing)
        if not distinct_attempts(combined):
            return False
        schools = {self.affiliation(r) for r in incoming} | {r["universityId"] for r in existing}
        return len(schools) == 1 and None not in schools and all(self.publication(r) == "team" for r in combined)

    def screen(self, rows, results, excluded=()):
        """Prefer the organizer's whole finish over a second account of that finish."""
        groups = {}
        excluded = set(excluded)
        for k, row in rows.items():
            if k in excluded or not _official_finish(row):
                continue
            match, reason = self.resolve(row)
            if not match and reason != "NEW_CARD":
                continue
            who = match["athlete_id"] if match else name_key(row["athlete_name_original"])
            key = (who, self.affiliation(row), row["race_id"], row["race_date"], row.get("race_date_end"), row["event_type"])
            groups.setdefault(key, []).append(k)
        secondary = set()
        for keys in groups.values():
            if len(keys) < 2:
                continue
            publishers = {k: self.publication(rows[k]) for k in keys}
            hosts = [rows[k] for k in keys if publishers[k] == "organizer"]
            for k in keys:
                if publishers[k] != "team":
                    continue
                other = rows[k]
                # Heat or exact finish identifies the same performance. Never
                # combine fields or suppress a distinct heat merely on the name.
                same = [host for host in hosts if (
                    (host.get("heat") and host["heat"] == other.get("heat"))
                    or host["finish_time_milliseconds"] == other["finish_time_milliseconds"])]
                if len(same) == 1:
                    secondary.add(k)
        # Compare finishes under the live ID, without altering an archived row.
        if self.targets:
            results = (dict(r, athleteId=self.targets[r["athleteId"]])
                       if r["athleteId"] in self.targets else r for r in results)
        over_limit = {k for k, row in rows.items() if k not in excluded and k not in secondary
                      and _official_finish(row)
                      and exceeds_finish_limit(row["event_type"], row.get("finish_time_milliseconds"))}
        ready, held = super().screen(rows, results, excluded | secondary)
        held.update({k: "ORGANIZER_PREFERRED" for k in secondary})
        for k in over_limit:
            ready.pop(k, None)
            held[k] = "FINISH_TIME_LIMIT"
        return ready, held

    def university(self, raw):
        # BulkIdentities.affiliation still binds scoped exceptions to the original label.
        return super().university(normalize_radicals(raw))

    def affiliation(self, row):
        label = self.school(normalize_radicals(row["school_name_original"]))
        # A selection label is never a school alias. An approved individual
        # lookup must agree with the exact source row AND the established card.
        if label == "学連":
            link = self.links.get(record_id(row), {})
            proof = link.get("individualSchool", {})
            if (link.get("reviewed") is True and proof and proof.get("observed") == row["school_name_original"]
                    and link["observed"] == row["athlete_name_original"]
                    and proof["bib"] == row.get("raw_record", {}).get("bib")
                    and proof["date"] == row["race_date"] and proof["event"] == row["event_type"]
                    and proof["sourceSha256"] == row["source_file_sha256"]
                    and proof["university"] == link["university"] and proof["athlete"] == link["athlete"]
                    and proof["source"].startswith("https://") and docs.HASH.fullmatch(proof["sha256"])):
                return link["university"]
            return None
        if label in self.selections or re.search(r"選抜|学生連合|学連連合|学連$|選考チーム", label):
            return None
        uid = super().affiliation(row)
        link = self.links.get(record_id(row))
        override = link.get("affiliationOverride") if link else None
        if override is None:
            return uid
        if (link.get("reviewed") is True and uid and uid == override["from"]
                and uid != link["university"]
                and row["school_name_original"] == override["observed"]
                and row["athlete_name_original"] == link["observed"]
                and override["source"].startswith("https://")):
            return link["university"]
        return None

    def __init__(self, registry, records=()):
        self.selections = {school(normalize_radicals(t["name"])) for t in registry.get("teams", [])
                           if t.get("kind") in ("association-selection", "overseas-selection")}
        records = tuple(records)
        policy = json.loads(EVIDENCE.read_bytes(), object_pairs_hook=unique_object)
        self.links = policy["links"]
        super().__init__(registry, records)
        self.targets = registry.get("reviewed_targets", {})
        self.transitions = policy["transitions"]
        self.study_periods = policy.get("studyPeriods", [])
        self.holds = policy["holds"]
        self.conflicts = {(name_key(name), uid) for name, uid in policy["conflicts"]}
        # A recovered surname does not license future matches on the truncated
        # registration. Only replay the already archived exact source rows.
        self.truncated = {
            (item["university"], name_key(item["registered"])): set(item["priorRows"])
            for item in policy.get("recoveredNames", [])
        }
        self.known = {}
        self.exclusions = policy.get("excludedRows", {})
        # Bind a card with a normalized PDF name to its exact original registration.
        origins = {(r["source_file_sha256"], r["source_record_pointer"]): r for r in records}
        for aid, loc in registry.get("registration_rows", {}).items():
            row = origins.get(loc)
            if row is None or aid in self.origins:
                continue
            raw = row["athlete_name_original"]
            if (normalize_radicals(raw) != raw
                    and spelling(normalize_radicals(raw)) == self.matcher.athletes[aid]["name"]):
                self.origins[aid] = self.affiliation(row)
        # A university spelling may repair a truncated name on the result
        # used to open a new card. Never extend that repair to other schools.
        for row in records:
            link = self.links.get(record_id(row))
            if not link or not link.get("nameSource"):
                continue
            aid = link["athlete"]
            if (registry.get("registration_rows", {}).get(aid) ==
                    (row["source_file_sha256"], row["source_record_pointer"])
                    and link["registered"] == self.matcher.athletes[aid]["name"]
                    and link["observed"] == row["athlete_name_original"]
                    and link["university"] == self.affiliation(row)):
                self.origins[aid] = link["university"]
        self.by_name.clear()
        self.school_names.clear()
        sources = {s["id"]: s for s in registry.get("sources", [])}
        for aid, athlete in self.matcher.athletes.items():
            history = self.matcher.history.get(aid, [])
            schools = {h["university_id"] for h in history if h.get("university_id")}
            if aid in self.origins and self.origins[aid]:
                schools.add(self.origins[aid])
            proof = policy["cards"].get(aid)
            if proof:
                # The team alone never establishes a university. Reviewed
                # sources must document the individual school separately.
                require(proof["name"] == athlete["name"], "Card name changed")
                if "revision" in proof:
                    anchor = sources.get(athlete.get("sourceId"), {})
                    require(anchor.get("locator") == proof["locator"] and
                            anchor.get("revision") == proof["revision"], "Registration changed")
                else:
                    refs = [policy["references"][k] for k in proof["sources"]]
                    require(any(h.get("result_id") == proof["result"] for h in history)
                            and len({ref["sha256"] for ref in refs}) >= 2,
                            "Independent university evidence required")
                schools.add(proof["university"])
            self.known[aid] = schools
            primary = name_key(athlete["name"])
            for text in (athlete["name"], *athlete.get("aliases", [])):
                norm = name_key(text)
                # Old searchable card aliases can be OCR truncations. Only a
                # reviewed source row may link a missing-character surname.
                if not norm or (len(norm) < len(primary) and near_name(norm, primary)):
                    continue
                self.by_name[norm].add(aid)
                for uid in schools:
                    self.school_names[uid].add((norm, aid))

        # Only full, confirmed variants may recur across meets. Missing
        # characters and contradictory readings remain exact-row decisions.
        for alias in policy.get("schoolSpellings", []):
            aid, uid = alias["athlete"], alias["university"]
            if aid not in self.known or self.known[aid] != {uid}:
                continue
            require(alias["registered"] == self.matcher.athletes[aid]["name"]
                    and alias["evidence"] in self.links
                    and all(self.links[alias["evidence"]][k] == alias[k]
                            for k in ("athlete", "university", "observed", "registered"))
                    and not DAMAGED.search(spelling(alias["observed"])), "Invalid school spelling")
            norm = name_key(alias["observed"])
            self.by_name[norm].add(aid)
            self.school_names[uid].add((norm, aid))

    def _verified_period(self, row, aid, uid, candidates):
        """Extend a documented move only inside an explicitly reviewed school period."""
        if candidates != {aid} or aid in self.evidence[1]:
            return False
        registered = self.matcher.athletes[aid]["name"]
        printed = spelling(normalize_radicals(row["athlete_name_original"]))
        if self.name(printed)[0] != self.name(registered)[0]:
            return False
        start = _date(row.get("race_date"))
        end = _date(row.get("race_date_end", row.get("race_date")))
        if not start or not end or end < start:
            return False
        periods = []
        for period in self.study_periods:
            if period.get("athlete") != aid:
                continue
            first, last = _date(period.get("from")), _date(period.get("through"))
            if not first or not last or last < first:
                return False
            if start <= last and first <= end:
                if (period.get("reviewed") is not True or period.get("university") != uid
                        or period.get("registered") != registered or start < first or end > last):
                    return False
                periods.append(period)
        if len(periods) != 1:
            return False
        period = periods[0]
        source = period.get("source")
        if not isinstance(source, str) or not source.startswith("https://"):
            return False
        # The period alone cannot establish an identity. Recheck the previously
        # approved transition rows against dated facts for both universities.
        anchors = set()
        for fact in self.matcher.history.get(aid, ()):
            school_id, day = fact.get("university_id"), _date(fact.get("date"))
            if not school_id or not day:
                continue
            if period["from"] <= fact["date"] <= period["through"] and school_id != uid:
                return False
            rid = fact.get("source_record_id")
            step = self.transitions.get(rid)
            if not step:
                continue
            proof = self.evidence[0].get((aid, rid))
            if (not proof or not fact.get("source_row")
                    or proof[1:5] != (school_id, fact["date"], step.get("observed"), fact["source_row"])
                    or step.get("athlete") != aid or step.get("registered") != registered
                    or step.get("source") != source or step.get("date") != fact["date"]
                    or step.get("university") != school_id):
                return False
            anchors.add((step.get("origin"), school_id))
        origins = {origin for origin, _ in anchors}
        return (len(origins) == 1 and origins <= self.known[aid]
                and len(self.known[aid]) > 1 and {school_id for _, school_id in anchors} == self.known[aid])

    def resolve(self, row):
        rid = record_id(row)
        uid = self.affiliation(row)
        raw = row["athlete_name_original"]
        title = spelling(raw)
        name = name_key(title)
        link = self.links.get(rid)
        if rid in self.exclusions or re.search(
                r"(教職員|教員|職員|特任助教|助教|教授)(?:チーム)?$", self.school(row["school_name_original"])):
            return None, "OUT_OF_SCOPE"
        archived_hold = rid in REVIEW_HOLDS and rid not in REVIEWED_HEATS
        if ((archived_hold and not (link and link.get("reviewed")))
                or rid in self.holds or row.get("counter_evidence") or self.matcher.counter.get(rid)):
            return None, "CONTRADICTION"
        if not uid:
            return None, "NON_TEAM" if NON_TEAM.search(self.school(row["school_name_original"])) else "SCHOOL"
        if not name or ((DAMAGED.search(title) or UNREADABLE.search(normalize_radicals(raw)))
                        and not (link and link.get("reviewed"))):
            return None, "INCOMPLETE"
        if (name, uid) in self.conflicts:
            return None, "CONTRADICTION"
        prior = self.truncated.get((uid, name))
        if prior is not None and rid not in prior and not link:
            return None, "CONTRADICTION"
        candidates = self.by_name.get(name, set())
        if self.matcher.reviewed:
            reviewed, held = self.matcher.reviewed.lookup(uid, row)
            if held and not link:
                return None, "CONTRADICTION"
            if any(self.known.get(aid) != {uid} for aid in reviewed):
                return None, "CONTRADICTION"
            candidates = candidates | reviewed
        same = [aid for aid in candidates if uid in self.known[aid]]
        transition = self.transitions.get(rid)
        if transition:
            # A reviewed move links exact results, never two entire universities.
            aid = transition["athlete"]
            schools = {transition["origin"]} | {
                step["university"] for step in self.transitions.values()
                if step["athlete"] == aid and step["origin"] == transition["origin"]
                and step["source"] == transition["source"]
            }
            if (raw != transition["observed"] or uid != transition["university"]
                    or row["race_date"] != transition["date"] or not transition["source"]
                    or any(other != aid for other in candidates)):
                return None, "CONTRADICTION"
            if not candidates:
                return None, "NEW_CARD"
            if (transition["origin"] not in self.known[aid] or not self.known[aid] <= schools
                    or self.matcher.athletes[aid]["name"] != transition["registered"]):
                return None, "CONTRADICTION"
            same = [aid]
        if link:
            # A reviewed spelling is valid only at this physical source row.
            aid = link["athlete"]
            if (raw != link["observed"] or uid != link["university"] or
                    self.known.get(aid) != {uid} or self.matcher.athletes[aid]["name"] != link["registered"]
                    or any(other != aid for other in same)):
                return None, "CONTRADICTION"
            same = [aid]
        if len(same) > 1:
            return None, "AMBIGUOUS"
        if not same or same[0] in self.origins:
            # Unaffiliated and other-school cards cannot substantiate or
            # veto registration at the university printed on this result.
            # Recheck provisional cards as well as the initial registration request.
            if not link and any(aid not in same and near_name(name, other)
                   for other, aid in self.school_names[uid]):
                return None, "NEAR_NAME"
        if not same:
            return None, "NEW_CARD"
        aid = same[0]
        if (not transition and self.known[aid] != {uid}
                and not self._verified_period(row, aid, uid, candidates)):
            return None, "CONTRADICTION"
        athlete = self.matcher.athletes[aid]
        year = self.name(raw)[1]
        birth = athlete.get("birthDate")
        if birth and year and not birth[:4].endswith(year):
            return None, "BIRTH_YEAR"
        # A pending relay decision alone cannot invalidate a race-day observation.
        if aid in self.origins:
            reason = "NEW"
        elif link or self.name(athlete["name"])[0] != self.name(raw)[0]:
            reason = "SPELLING"
        else:
            reason = "SAME_SCHOOL"
        return dict(athlete_id=aid, university_id=uid, record_id=rid, rule_version=VERSION,
                    status="AUTO_MATCHED", review_required=False, counter_evidence=[],
                    audit_marker="AUTO_MATCHED_BULK_" + reason, registered_name=athlete["name"]), reason
