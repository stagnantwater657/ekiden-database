"""Replay the independently reviewed transcript of the Setagaya image-only PDF."""
import json
from pathlib import Path
import re

if __package__:
    from .performance_documents import require, sha256, unique_object
else:
    from performance_documents import require, sha256, unique_object

LAYOUT = "rescan-track-setagaya23-transcript"
PINS = Path(__file__).with_name("official_setagaya23.json")
ORIGINAL = "516bd1d4cb2e76489002d2064bafa6954982f59ceb367ae1866fd801b3882093"
COUNTS = {"5000m": (25, 21, 16, 15, 17, 13, 18, 22), "10000m": (17, 17, 13)}
FIRST_PAGE = {"5000m": 12, "10000m": 20}


def parse(path, data, entry):
    event = entry["event"]
    require(event in COUNTS and entry["kind"] == "track-pdf"
            and entry["layout"] == LAYOUT and entry["date"] == "2023-04-08"
            and data.startswith(b"%PDF-") and sha256(data) == entry["sha256"] == ORIGINAL,
            "Unexpected Setagaya original")
    start = FIRST_PAGE[event]
    require(entry["pages"] == list(range(start, start + len(COUNTS[event]))),
            "Unexpected Setagaya pages")
    metadata = {k: v for k, v in entry.items() if k != "path"}
    pinned = json.loads(PINS.read_bytes(), object_pairs_hook=unique_object)
    proof = pinned.get(event)
    require(isinstance(proof, dict) and set(proof) == {"entry", "transcript_sha256"}
            and metadata == proof["entry"], "Unapproved Setagaya transcript scope")

    sidecar = path.with_name(path.name + ".rows.json")
    require(sidecar.is_file() and sidecar.stat().st_size <= 128 * 1024,
            "Missing or oversized Setagaya transcript")
    raw = sidecar.read_bytes()
    require(sha256(raw) == proof["transcript_sha256"], "Setagaya transcript digest mismatch")
    heats = json.loads(raw, object_pairs_hook=unique_object)
    require(isinstance(heats, list) and len(heats) == len(COUNTS[event]),
            "Unexpected Setagaya heat count")
    cleaned = []
    for heat, (rows, count) in enumerate(zip(heats, COUNTS[event]), 1):
        require(isinstance(rows, list) and len(rows) == count, "Incomplete Setagaya heat")
        page = start + heat - 1
        bibs = set()
        previous_rank = 0
        for number, row in enumerate(rows, 1):
            require(isinstance(row, dict) and set(row) ==
                    {"rank", "bib", "name", "team", "time", "reviewed"},
                    "Unexpected Setagaya transcript fields")
            rank, bib, name, team, mark, reviewed = (
                row[k] for k in ("rank", "bib", "name", "team", "time", "reviewed"))
            require(type(rank) is int and (rank == number or rank == previous_rank and rank > 0)
                    and type(bib) is int and bib > 0 and bib not in bibs
                    and isinstance(name, str) and isinstance(team, str)
                    and all(len(field) <= 100 and not re.search(r"[\x00-\x1f\ufffd]", field)
                            for field in (name, team))
                    and isinstance(mark, str) and re.fullmatch(r"[0-9]{2}:[0-5][0-9]\.[0-9]{2}", mark)
                    and type(reviewed) is bool and (not reviewed or bool(name.strip() and team.strip())),
                    "Invalid Setagaya result row")
            bibs.add(bib)
            previous_rank = rank
            if reviewed:
                cleaned.append(dict(name=name, team=team, time=mark, rank=rank, heat=heat,
                                    bib=str(bib), locator=f"page/{page}/row/{number}",
                                    rank_scope="group", round="timed-final"))
    return cleaned
