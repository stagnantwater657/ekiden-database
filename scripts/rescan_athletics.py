"""Reconcile a federation finish with a separately reviewed organiser affiliation."""
import json
import re
from pathlib import Path


def parse(data, entry):
    proofs = json.loads(Path(__file__).with_name("rescan-affiliations.json").read_bytes())
    proof = proofs[entry["sha256"]]
    if entry["url"] != proof["url"] or entry["event"] != proof["event"]:
        raise ValueError("Federation source mismatch")
    text = data.decode("utf-8").replace('\\"', '"')
    start = text.index('[{"id":"group-0-discipline-0-race-0"')
    races, _ = json.JSONDecoder().raw_decode(text[start:])
    found = set()
    for j, race in enumerate(races):
        heat = int(race["heatNumber"]) if race["heatNumber"] else None
        for k, raw in enumerate(race["rows"]):
            if not raw["rank"] or not re.fullmatch(r"[0-9:.]+", raw["result"]):
                continue
            rank = int(raw["rank"])
            key = f"{heat or 0}-{rank}"
            approved = proof["finishers"].get(key)
            if not approved:
                continue
            athlete = raw["athlete"]
            full = (athlete["firstName"] or "") + " " + (athlete["lastName"] or "")
            if (key in found or full != approved["international"]
                    or raw["result"] != approved["mark"] or athlete["id"] != approved["id"]):
                raise ValueError("Inconsistent federation result")
            found.add(key)
            yield dict(name=approved["name"], team=approved["university"], time=raw["result"],
                       locator=f"race/{j}/row/{k}", rank=rank, heat=heat,
                       rank_scope="group" if heat else "overall",
                       round="timed-final" if heat else "final")
    if found != set(proof["finishers"]):
        raise ValueError("Missing reviewed finish")
