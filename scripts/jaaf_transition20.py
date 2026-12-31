"""Reviewed Japanese domestic finishes during the JAAF footwear transition.

JAAF notice 13996, sections 1 and 3. A note is not a disqualification.
No WA certification or PB is inferred. The original archive and annotations
are bound to the pinned partition and exact reviewed output, not a blanket
exception for any result mentioning TR5.
"""
import hashlib
import json
import re
from pathlib import Path


def fingerprint(value):
    canonical = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def review_for(metadata):
    if not "2020-07-28" <= metadata["date"] <= "2020-11-30":
        return None
    reviews = json.loads(Path(__file__).with_name("jaaf-transition20.json").read_bytes())
    return reviews.get(fingerprint(metadata))


def reviewed_rows(held, review):
    selected = {}
    for item in held:
        row = dict(item)
        if row.pop("reason") != "footwear_note" or row.get("locator") not in review["locators"]:
            continue
        note = row.pop("original_note")
        printed = row.pop("printed")
        if (note not in {"TR5", "TR 5.5", "靴底厚規定外", "NSS"}
                or re.search(r"\b(?:D[NS]Q|DQ|DNS|DNF|OP|PM)\b|失格|参考|非公認", printed, re.I)
                or row["locator"] in selected):
            raise ValueError("Invalid domestic finish annotation")
        selected[row["locator"]] = [note, row]
    if (sorted(selected) != review["locators"]
            or fingerprint(selected) != review["sha256"]):
        raise ValueError("Domestic finish evidence changed")
    return [row for _, row in selected.values()]


def parse_reviewed(data, entry, parse, review):
    held = []
    layout = entry["layout"]
    if layout == "rescan-track20-hachioji":
        if __package__:
            from .rescan_hachioji20 import extract
        else:
            from rescan_hachioji20 import extract
        for row, note in extract(data, entry):
            if note:
                held.append(dict(row, original_note=note, printed=note, reason="footwear_note"))
            else:
                yield row
    elif layout.startswith("rescan-track20-"):
        if __package__:
            from .rescan_track20 import rows
        else:
            from rescan_track20 import rows
        yield from rows(data, entry, held)
    elif layout in {"rescan-2020-r2-jaic", "rescan-2020-r2-juntendo",
                    "team-rescan-tokai20-kokugakuin197"}:
        yield from parse(data, entry, held)
    else:
        raise ValueError("Unsupported domestic finish source")
    yield from reviewed_rows(held, review)
