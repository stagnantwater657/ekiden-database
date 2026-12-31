"""Read-only source adapters for the ordinary performance importer.

A separately pinned catalogue supplies the reviewed meet, date, distance and
layout. X sheets require both the original bytes and an independently pinned transcription.
No identities, approvals or network requests are produced here.
"""
import argparse
import datetime
import hashlib
import json
import pathlib
import re
from urllib.parse import parse_qsl, unquote, urlsplit


if __package__:
    from . import reviewed_http_html
else:
    import reviewed_http_html


TRACK = {"5000m": 5000, "10000m": 10000}
ROAD = {"half-marathon": 21097.5, "marathon": 42195}
HASH = re.compile(r"[a-f0-9]{64}")
KEY = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,120}")
LOCATOR = re.compile(r"[a-zA-Z0-9-]+(?:/[a-zA-Z0-9-]+)+")
FIELDS = {"path", "sha256", "url", "kind", "layout", "pages",
          "event", "meet_id", "meet_name", "date"}
FORMAT = "document-v1"
OFFICIAL_TEAMS = pathlib.Path(__file__).with_name("official_teams.json")
OFFICIAL_X = pathlib.Path(__file__).with_name("official_x.json")
OFFICIAL_HTTP = pathlib.Path(__file__).with_name("official_http.json")

# Full-page line numbers of the 53 reviewed single-mark rows (slot 1).
# These identify where to re-read the PDF, never which heat to assign.
_REVIEWED_COLUMN_LINES = {
    "8a1bc9f22cb8a6ac39540d72f7ef92ace0a3ee4a889b25b5c5890526379e95ea": {
        8: (73,), 9: (73,), 11: (61, 63, 65, 69), 12: (73,),
        13: (75, 77, 79), 14: (67, 71), 15: (63, 65, 71), 17: (75, 77),
        18: (43,), 19: (53, 55, 57, 59, 61, 63, 65, 67, 69, 71),
    },
    "b6c1df7369428eeb003dc6741cbb5304ebd9fdfda01a7f3591ffae54fc8f0416": {
        3: (87,), 9: (83, 85), 10: (71, 77, 79), 12: (25, 29, 53, 63),
        13: (29, 31, 35, 37, 39, 41, 43, 47, 49, 51),
        15: (69, 73, 77, 79), 16: (69,),
    },
}


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "Duplicate catalogue key")
        result[key] = value
    return result


_TAMANA_2025 = "https://www.city.tamana.lg.jp/dl?q=151633_filelib_ade6aeb5639d21e0dff8cd15be5898ad.pdf"


def public_url(url, *, team_report=False, tamana_half=False, runnet_page=False):
    require(isinstance(url, str) and url.startswith("https://") and len(url) <= 2048,
            "Expected public HTTPS source")
    parsed = urlsplit(url)
    require(parsed.hostname and re.fullmatch(r"(?:[a-zA-Z0-9-]+\.)+[a-zA-Z]{2,}", parsed.netloc)
            and not parsed.hostname.endswith((".local", ".internal", ".localhost"))
            and not parsed.fragment and not re.search(r"\s", url)
            and not re.search(r"[\\\x00-\x1f\x7f]", unquote(url)),
            "Invalid public source address")
    # The official Nittai timer appends a 13-digit refresh timestamp.
    timer = (parsed.netloc == "nittai-honbu.pecori.jp" and
             re.fullmatch(r"/nittai-result/[0-9]+/shtml/result/track/[0-9_-]+_ResultTrackA\.json", parsed.path)
             and re.fullmatch(r"a=[0-9]{13}", parsed.query))
    if runnet_page:
        require(re.fullmatch(
            r"https://result\.one\.runnet\.jp/api/races/[1-9][0-9]*/categories/[0-9]+"
            r"\?page=(?:0|[1-9][0-9]*)&num=100&isFixed=true&location=[1-9][0-9]*", url),
            "Expected a fixed public RUNNET finish page")
        return
    # No credential-like query parameters, signed URLs or private locators.
    for key, value in parse_qsl(parsed.query, keep_blank_values=True, strict_parsing=True):
        require((key in {"id", "gid", "t", "v", "year", "export", "raceId", "page"}
                 or (timer and key == "a")
                 or (tamana_half and url in {
                     _TAMANA_2025, "https://www.city.tamana.lg.jp/dl?q=111327_filelib_7b9417080171ddc7f0cce042a988d2d0.pdf",
                     "https://www.city.tamana.lg.jp/dl?q=127395_filelib_5880431a15373e4c72c3e63a21fe786b.pdf"
                 } and key == "q")
                 or (team_report and key == "p" and value.isdecimal()))
                and re.fullmatch(r"[A-Za-z0-9_.-]{1,96}", value), "Unsupported source parameter")


def x_host(url):
    host = (urlsplit(url).hostname or "").lower().rstrip(".")
    return any(host == root or host.endswith("." + root)
               for root in ("x.com", "twitter.com", "twimg.com", "t.co"))


def x_review(entry):
    """Bind the specific publication, account proof, partition and transcript, not a host."""
    metadata = {k: v for k, v in entry.items() if k != "path"}
    reviews = json.loads(OFFICIAL_X.read_bytes(), object_pairs_hook=unique_object)
    matched = [r for r in reviews if r["entry"] == metadata]
    if not (x_host(entry["url"]) or entry["kind"] == "x-image" or
            entry["layout"].startswith("x-") or any(
                entry["sha256"] == r["entry"]["sha256"] for r in reviews)):
        return None
    require(len(matched) == 1 and entry["kind"] == "x-image"
            and re.fullmatch(r"x-photo-[1-4]", entry["layout"])
            and re.fullmatch(r"https://x\.com/[A-Za-z0-9_]{1,15}/status/[1-9][0-9]{0,19}", entry["url"]),
            "Unapproved X result sheet")
    review = matched[0]
    # Some archived sheets gained a second, independently reviewed set of
    # rows. Keep the first transcript replayable; never accept a merged file.
    fields = {"entry", "account_source", "publisher", "school", "rows_sha256"}
    require(set(review) in (fields, fields | {"supplement_sha256"})
            and isinstance(review["rows_sha256"], str) and HASH.fullmatch(review["rows_sha256"])
            and ("supplement_sha256" not in review
                 or (isinstance(review["supplement_sha256"], str)
                     and HASH.fullmatch(review["supplement_sha256"])
                     and review["supplement_sha256"] != review["rows_sha256"]))
            and ((review["publisher"] == "organizer" and review["school"] is None)
                 or (review["publisher"] == "team" and isinstance(review["school"], str)
                     and review["school"].strip())), "Invalid X review")
    public_url(review["account_source"])
    require(not x_host(review["account_source"]), "Expected independent official account reference")
    return review


def x_rows(path, data, entry):
    """Do not infer a time from an image. Only use exact, reviewed, local rows."""
    proof = x_review(entry)
    require(proof and data.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n"))
            and sha256(data) == entry["sha256"], "Invalid X sheet bytes")
    transcript = path.with_name(path.name + ".rows.json").read_bytes()
    require(sha256(transcript) in (proof["rows_sha256"], proof.get("supplement_sha256")),
            "X transcript digest mismatch")
    rows = json.loads(transcript, object_pairs_hook=unique_object)
    require(isinstance(rows, list) and rows, "Missing X results")
    for item in rows:
        require(isinstance(item, dict) and item.get("status") == "FINISHED"
                and type(item.get("row")) is int and item["row"] > 0
                and "locator" not in item and (not proof["school"] or item.get("team") == proof["school"]),
                "Expected confirmed X result for this publisher")
        raw = {k: v for k, v in item.items() if k not in ("row", "status")}
        yield dict(raw, locator=f"photo/{entry['layout'][-1]}/row/{item['row']}")


def validate(entry):
    """Return the expected heading variant only for a reviewed HTTP partition."""
    require(isinstance(entry, dict) and set(entry) in (FIELDS, FIELDS | {"date_end"}),
            "Invalid catalogue fields")
    require(all(isinstance(v, str) and v.strip() for k, v in entry.items() if k != "pages"),
            "Invalid catalogue values")
    require(HASH.fullmatch(entry["sha256"]) and KEY.fullmatch(entry["layout"])
            and KEY.fullmatch(entry["meet_id"]) and not entry["meet_id"].startswith("candidate-"),
            "Invalid digest, layout or meet ID")
    require(len(entry["meet_name"]) <= 256 and not re.search(
        r"[\x00-\x1f\\]|://|^[A-Za-z]:|^/", entry["meet_name"]), "Invalid public meet name")
    require(not entry["path"].replace("\\", "/").startswith("//") and
            "://" not in entry["path"] and "\x00" not in entry["path"],
            "Expected a local snapshot path")
    x_review(entry)
    # R12 authorizes a specific school, race and partition, never an entire site.
    # Reject attempts to reuse the same archived page under a different layout.
    teams = json.loads(OFFICIAL_TEAMS.read_bytes(),
                       object_pairs_hook=unique_object)
    is_team = entry["layout"].startswith("team-")
    if is_team or any(entry["sha256"] == x["sha256"] or entry["url"] == x["url"] for x in teams):
        metadata = {k: v for k, v in entry.items() if k != "path"}
        require(is_team and entry["url"].startswith("https://") and metadata in teams,
                "Unapproved university team report")
    if not entry["url"].startswith("http://"):
        tamana = entry["layout"] == "tamana-2025-half"
        if tamana:
            require(entry["url"] == _TAMANA_2025 and entry["sha256"] ==
                    "13df874020eccca2d02268fa25e7b985b11405ae0fd42a6273d2a5157ff46133",
                    "Unapproved Tamana document")
        runnet_page = entry["layout"] == "rescan-road-runnet"
        require((entry["kind"] == "road-json") == runnet_page, "Unexpected road JSON layout")
        public_url(entry["url"], team_report=is_team,
                   tamana_half=tamana or entry["layout"] == "rescan-road23-tamana"
                   or entry["layout"].startswith("rescan-road-"),
                   runnet_page=runnet_page)
    require(datetime.date.fromisoformat(entry["date"]).isoformat() == entry["date"],
            "Expected YYYY-MM-DD")
    if "date_end" in entry:
        end = entry["date_end"]
        require(datetime.date.fromisoformat(end).isoformat() == end and end > entry["date"],
                "Expected a later end date for a multi-day meet")
    kind = entry["kind"]
    valid_events = {"track-json": TRACK, "track-pdf": TRACK, "road-pdf": ROAD, "road-json": ROAD,
                    "html": {**TRACK, **ROAD}, "x-image": {**TRACK, **ROAD}}
    require(kind in valid_events, "Unknown document kind")
    require(entry["event"] in valid_events[kind], "Document/event mismatch")
    pages = entry["pages"]
    require(isinstance(pages, list) and len(pages) <= 500 and
            all(type(p) is int and 1 <= p <= 5000 for p in pages) and
            pages == sorted(set(pages)) and bool(pages) == kind.endswith("-pdf"),
            "Invalid approved page range")
    html_variant = reviewed_http_html.review(entry)
    if html_variant is not None:
        return html_variant
    if entry["url"].startswith("http://"):
        # R11 pins the organizer's exact result files and event partitions
        # independently of the input catalogue. Only the local path may vary.
        metadata = {k: v for k, v in entry.items() if k != "path"}
        for rule in json.loads(OFFICIAL_HTTP.read_bytes(), object_pairs_hook=unique_object):
            if dict(metadata, variant=rule["variant"]) == rule:
                return rule["variant"]
        raise ValueError("Unapproved HTTP result document")


def pdf_text(data, pages, *, columns=False):
    import pypdfium2 as pdf
    require(data[:5] == b"%PDF-", "Expected PDF bytes")
    doc = pdf.PdfDocument(data)
    texts = {}
    try:
        require(pages[-1] <= len(doc), "PDF page outside archive")
        for number in pages:
            page = doc[number - 1]
            try:
                text = page.get_textpage()
                try:
                    full = text.get_text_bounded()
                    if columns:
                        middle = page.get_width() / 2
                        texts[number] = (full, text.get_text_bounded(right=middle),
                                         text.get_text_bounded(left=middle))
                    else:
                        texts[number] = full
                finally:
                    text.close()
            finally:
                page.close()
    finally:
        doc.close()
    return texts


def _reviewed_column_rows(data, entry, variant):
    """Re-read both printed columns of selected, already verified HTTP pages."""
    import unicodedata
    if __package__:
        from .performance_track import parse
    else:
        from performance_track import parse

    def lines(text):
        return [" ".join(unicodedata.normalize("NFKC", t).split())
                for t in text.splitlines() if t.strip()]

    reviewed = _REVIEWED_COLUMN_LINES.get(entry["sha256"], {})
    pages = [p for p in entry["pages"] if p in reviewed]
    if not pages:
        return {}
    title = ("NCG" if variant == "NCG" else "") + "男子" + entry["event"]
    header = "Place ORD BIB Name Team Result Remark"
    recovered = {}
    for page, texts in pdf_text(data, pages, columns=True).items():
        full, left, right = map(lines, texts)
        if len(full) < 3 or full[0] != title or full[2] != header + " " + header:
            continue
        heats = re.fullmatch(r"Heat([1-9]\d*) Heat([1-9]\d*)", full[1])
        if (not heats or heats[1] == heats[2] or left[:3] != [title, "Heat" + heats[1], header]
                or right[:2] != ["Heat" + heats[2], header]):
            continue
        # The event title is printed only once, above the left table.
        by_bib = {}
        for half, heat in ((left, heats[1]), ([title, *right], heats[2])):
            for row in parse({page: "\n".join(half)}, layout=entry["layout"],
                             event=entry["event"], pages=[page]):
                if row.get("bib") and row.get("rank") and row.get("heat") == int(heat):
                    clip = half[int(row["locator"].split("/")[3]) - 1]
                    by_bib.setdefault(row["bib"], []).append((clip, row))
        for number in reviewed[page]:
            if number > len(full):
                continue
            # Require the entire clipped row, including the original ORD and
            # any remarks, at its full-page line. A lone mark can be on either side.
            matches = [row for hits in by_bib.values() if len(hits) == 1
                       for clip, row in hits if f" {clip} " in f" {full[number - 1]} "]
            if len(matches) == 1:
                loc = f"page/{page}/line/{number}/slot/1"
                recovered[loc] = dict(matches[0], locator=loc)
    return recovered


def track_json(data, entry):
    """Only the confirmed men's group table, never the secondary overall index."""
    import unicodedata
    doc = json.loads(data.decode("utf-8-sig"), object_pairs_hook=unique_object)
    title = unicodedata.normalize("NFKC", doc["Title"]).strip()
    event = "".join(unicodedata.normalize("NFKC", doc["SubTitle"]).split())
    ncg = event.startswith("NCG男子") and urlsplit(entry["url"]).hostname == "nittai-honbu.pecori.jp"
    if ncg:
        event = event[3:]
    elif (event.startswith("一般男子") and
          urlsplit(entry["url"]).hostname == "result.hiroshimatf.org"):
        event = event[2:]
    require(entry["layout"] == "track-confirmed" and
            title == "結果一覧(" + entry["date"].replace("-", "/") + ")" and
            event in {"男子" + entry["event"] + kind for kind in ("決勝", "タイムレース")},
            "Wrong date or discipline")
    for group, block in enumerate(doc["ResultInfo"]["1"]):
        heat = re.fullmatch(r"([1-9]\d*)組 確定", block["Status"])
        if not heat:
            continue
        for i, row in enumerate(block["ResultList"]):
            if (row["DnsFlg"] != "0" or row["Comment"] not in {"", "GR", "PB", "SB"}
                    or row["Biko"] or not re.fullmatch(r"[1-9]\d*", row["Jyuni"])
                    or not re.fullmatch(r"\d{2}:[0-5]\d\.\d{2}", row["Kiroku"])):
                continue
            label = row["KyogishaMei"].split("<br/>")[-1]
            team = row["ShozokuMei"].split("<br/>")[0]
            yield dict(**({"variant": "NCG"} if ncg else {}), locator=f"ResultInfo/1/{group}/ResultList/{i}", name=label, team=team,
                       time=row["Kiroku"], heat=int(heat[1]), rank=int(row["Jyuni"]),
                       rank_scope="group", round="final" if event.endswith("決勝") else "timed-final")


def _rescan(data, entry):
    """Keep the reviewed source, partition, event and layout inseparable on replay."""
    pins = json.loads(pathlib.Path(__file__).with_name("rescan-partitions.json").read_bytes(),
                      object_pairs_hook=unique_object)
    metadata = {key: value for key, value in entry.items() if key != "path"}
    require(sha256(data) == entry["sha256"] and metadata in pins,
            "Unapproved result partition")
    layout = entry["layout"]
    if layout.startswith('rescan-2020-r2-'):
        if __package__:
            from .rescan_r2_20 import parse
        else:
            from rescan_r2_20 import parse
    elif layout.startswith('rescan-track20-hachioji'):
        if __package__:
            from .rescan_hachioji20 import parse
        else:
            from rescan_hachioji20 import parse
    elif layout.startswith('team-rescan-tokai20-'):
        if __package__:
            from .rescan_tokai20 import parse
        else:
            from rescan_tokai20 import parse
    elif layout.startswith(('team-rescan-html-major20-', 'rescan-major20-')):
        if __package__:
            from .rescan_major20 import parse
        else:
            from rescan_major20 import parse
    elif layout.startswith("rescan-track20-national-"):
        if __package__:
            from .rescan_national20 import parse
        else:
            from rescan_national20 import parse
    elif layout.startswith("rescan-track20-"):
        if __package__:
            from .rescan_track20 import parse
        else:
            from rescan_track20 import parse
    elif layout.startswith("rescan-road-2020-"):
        if __package__:
            from .rescan_road20 import parse
        else:
            from rescan_road20 import parse
    elif layout.startswith("rescan-road-2122-"):
        if __package__:
            from .rescan_road2122 import parse
        else:
            from rescan_road2122 import parse
    elif layout.startswith("rescan-track-2022-"):
        if __package__:
            from .rescan_track22 import parse
        else:
            from rescan_track22 import parse
    elif layout.startswith("rescan-track21-"):
        if __package__:
            from .rescan_track21 import parse
        else:
            from rescan_track21 import parse
    elif layout.startswith("rescan-road23-"):
        if __package__:
            from .rescan_road23 import parse
        else:
            from rescan_road23 import parse
    elif layout.startswith("rescan-track-held23-"):
        if __package__:
            from .rescan_track23_held import parse
        else:
            from rescan_track23_held import parse
    elif layout.startswith("rescan-track-"):
        if __package__:
            from .rescan_track import parse
        else:
            from rescan_track import parse
    elif layout.startswith("rescan-road-"):
        if __package__:
            from .rescan_road import parse
        else:
            from rescan_road import parse
    elif layout.startswith(("team-rescan-html-", "rescan-html-")):
        if __package__:
            from .rescan_html import parse
        else:
            from rescan_html import parse
    elif layout == "rescan-athletics":
        if __package__:
            from .rescan_athletics import parse
        else:
            from rescan_athletics import parse
    else:
        raise ValueError("Unknown reviewed result layout")
    if __package__:
        from .recovered_finishes20 import supplement
    else:
        from recovered_finishes20 import supplement
    if "2020-07-28" <= entry["date"] <= "2020-11-30":
        if __package__:
            from .jaaf_transition20 import parse_reviewed, review_for
        else:
            from jaaf_transition20 import parse_reviewed, review_for
        review = review_for(metadata)
        if review is not None:
            return supplement(data, entry, parse_reviewed(data, entry, parse, review))
    if __package__:
        from . import reviewed_hiu20
    else:
        import reviewed_hiu20
    return reviewed_hiu20.supplement(data, entry, supplement(data, entry, parse(data, entry)))


def parse_bytes(data, e):
    if e["layout"] == "http-html-matsudo":
        return reviewed_http_html.parse(data, e)
    require(e["kind"] != "x-image", "Use Catalogue to verify X image and transcript")
    if e["layout"].startswith(("rescan-", "team-rescan-")):
        return _rescan(data, e)
    if e["layout"] in {
        "team-2025-school",
        "meets-2025-review",
        "nssu-2025-review",
        "nssu-2025-single",
        "nssu-2025-grouped",
        "tamana-2025-half",
        "rku-2025-finals",
        "team-2025-track",
        "archive-2025",
        "road-2025-review",
        "team-2025-review",
        "track-2025-review",
        "html-2025-review"
    }:
        # The adapter only covers reviewed partitions, not arbitrary documents
        # using the same domain or a similar table heading.
        approved = json.loads(pathlib.Path(__file__).with_name("season25-partitions.json").read_bytes(),
                              object_pairs_hook=unique_object)
        require(sha256(data) == e["sha256"] and
                {k: v for k, v in e.items() if k != "path"} in approved,
                "Unapproved 2025 result partition")
        if e["layout"] in {"team-2025-school"}:
            if __package__:
                from . import season25_school
            else:
                import season25_school
            return season25_school.parse(data, e)
        if e["layout"] in {"meets-2025-review"}:
            if __package__:
                from . import season25_meets
            else:
                import season25_meets
            return season25_meets.parse(data, e)
        if e["layout"] in {"tamana-2025-half", "rku-2025-finals", "nssu-2025-single", "nssu-2025-grouped"}:
            if __package__:
                from . import season25_finals
            else:
                import season25_finals
            return season25_finals.parse(data, e)
        if e["layout"] in {"nssu-2025-review"}:
            if __package__:
                from . import season25_nssu
            else:
                import season25_nssu
            return season25_nssu.parse(data, e)
        if e["layout"] in {"team-2025-track", "track-2025-review"}:
            if __package__:
                from . import season25_track
            else:
                import season25_track
            return season25_track.parse(data, e)
        if e["layout"] in {"archive-2025"}:
            if __package__:
                from . import performance_season25
            else:
                import performance_season25
            return performance_season25.parse(data, e)
        if e["layout"] in {"road-2025-review", "team-2025-review"}:
            if __package__:
                from . import season25_road
            else:
                import season25_road
            return season25_road.parse(data, e)
        if e["layout"] in {"html-2025-review"}:
            if __package__:
                from . import season25_html
            else:
                import season25_html
            return season25_html.parse(data, e)
    if e["layout"].startswith("team-"):
        if __package__:
            from . import team_road, team_track, team_other
        else:
            import team_road, team_track, team_other
        if e["event"] in ROAD:
            return team_road.parse(data, e)
        if e["layout"] in {"team-188", "team-soka252", "team-senshu", "team-meiji", "team-hosei"}:
            return team_other.parse(data, e)
        return team_track.parse(data, e)
    if e["kind"] == "track-json":
        return track_json(data, e)
    options = dict(layout=e["layout"], event=e["event"], pages=e["pages"])
    if e["kind"] == "html":
        if __package__:
            from .performance_html import parse
        else:
            from performance_html import parse
        require(not data.startswith(b"%PDF-"), "Expected HTML bytes")
        return parse(data, **options)
    if e["kind"] == "track-pdf":
        if __package__:
            from .performance_track import parse
        else:
            from performance_track import parse
    else:
        if __package__:
            from .performance_road import parse
        else:
            from performance_road import parse
    return parse(pdf_text(data, e["pages"]), **options)


def mark(value, event):
    if event in TRACK:
        m = re.fullmatch(r"(\d{1,2}):([0-5]\d)\.(\d{1,3})", value)
        require(m, "Invalid track finish")
        minutes, seconds, fraction = m.groups()
        ms = 60000 * int(minutes) + 1000 * int(seconds) + int(fraction.ljust(3, "0"))
        precision = {1: "decisecond", 2: "centisecond", 3: "millisecond"}[len(fraction)]
    else:
        m = re.fullmatch(r"(\d{1,2}):([0-5]\d):([0-5]\d)", value)
        require(m, "Invalid road finish")
        h, minutes, seconds = map(int, m.groups())
        ms, precision = (h * 3600 + minutes * 60 + seconds) * 1000, "second"
    require(ms > 0, "Invalid finish time")
    return ms, precision


def source_record(key, entry, raw):
    allowed = {"name", "team", "time", "locator", "rank", "heat",
               "rank_scope", "bib", "round", "variant"}
    require(isinstance(raw, dict) and set(raw) <= allowed, "Unexpected parsed fields")
    require(all(isinstance(raw.get(k), str) and raw[k].strip() and len(raw[k]) <= 256
                and not re.search(r"[\x00-\x1f\ufffd]", raw[k])
                for k in ("name", "team", "time", "locator")), "Incomplete parsed result")
    loc = raw["locator"]
    require(LOCATOR.fullmatch(loc), "Invalid physical locator")
    for k in ("rank", "heat"):
        require(raw.get(k) is None or (type(raw[k]) is int and raw[k] > 0), "Invalid rank or heat")
    require(raw.get("rank_scope", "unknown") in ("group", "overall", "unknown")
            and raw.get("round", "unknown") in ("final", "timed-final", "heat", "unknown")
            and raw.get("variant", "regular") in ("NCG", "regular"), "Unknown result attributes")
    event = entry["event"]
    fmt = entry["kind"].split("-")[-1]
    if fmt == "pdf":
        m = re.match(r"page/([1-9][0-9]*)/", loc)
        require(m and int(m[1]) in entry["pages"], "Locator outside approved pages")
    ms, precision = mark(raw["time"], event)
    digest = entry["sha256"]
    return dict(source_format=FORMAT, source_entry=key, source_id="document-" + digest,
                source_file="archive-" + digest + "." + fmt, source_file_sha256=digest,
                source_record_pointer=("/" if fmt == "json" else "/" + fmt + "/") + loc, source_url=entry["url"],
                race_id=entry["meet_id"], race_name=entry["meet_name"], race_date=entry["date"],
                **({"race_date_end": entry["date_end"]} if "date_end" in entry else {}),
                event_type=event, distance={**TRACK, **ROAD}[event], distance_unit="m", indoor=None,
                athlete_name_original=raw["name"], school_name_original=raw["team"],
                finish_time=raw["time"], finish_time_milliseconds=ms, time_precision=precision,
                rank=raw.get("rank"), heat=raw.get("heat"), rank_scope=raw.get("rank_scope", "unknown"),
                round=raw.get("round", "unknown"), event_variant=raw.get("variant", "regular"),
                status="FINISHED", valid_finish=True, parse_errors=[], raw_record=dict(raw))


def record_id(record):
    ref = record["source_id"] + record["source_record_pointer"]
    return "candidate-" + sha256(ref.encode("ascii"))[:24]


class DocumentIdentities:
    """Recheck a unique active ID using the existing dated roster matcher."""
    def __init__(self, registry):
        if __package__:
            from .identity_matching import Matcher, variant, name, school
        else:
            from identity_matching import Matcher, variant, name, school
        self.variant = variant
        self.name = name
        self.school = school
        self.cards = registry.get("document_cards", {})
        self.evidence = registry.get("competition_evidence", ({}, set()))
        self.aliases = {school(a) for a in registry.get("document_aliases", {})}
        for university in registry["universities"]:
            self.aliases.update(school(v) for v in (university["name"], *university.get("aliases", [])))
        require("document_history" in registry and "document_aliases" in registry,
                "Dated document identity context required")
        self.matcher = Matcher(registry, registry["document_history"], registry["document_aliases"])
        self.index = {}
        for athlete in registry["athletes"]:
            for spelling in [athlete["name"], *athlete.get("aliases", [])]:
                self.index.setdefault(variant(spelling), set()).add(athlete["id"])

    def decision(self, record):
        import copy
        if __package__:
            from .race_day_identity import REVIEW_HOLDS, corroborate
        else:
            from race_day_identity import REVIEW_HOLDS, corroborate
        if record_id(record) in REVIEW_HOLDS:
            return None
        ids = self.index.get(self.variant(record["athlete_name_original"]), set())
        if len(ids) != 1:
            return None
        # Matcher normally scans the entire registry. Only narrow its search
        # after matching all spellings and checking global uniqueness.
        matcher = copy.copy(self.matcher)
        aid = next(iter(ids))
        matcher.athletes = {aid: self.matcher.athletes[aid]}
        decision = matcher.match(dict(record, record_id=record_id(record)))
        if decision["status"] == "AUTO_MATCHED":
            return decision

        # The verified race row supplies its own affiliation. An exact
        # ordinary card key can be reused without backdating a roster.
        if (decision["status"] != "NAME_MATCH_SCHOOL_DIFFERENT" or matcher.profiles is None
                or self.school(record["school_name_original"]) not in self.aliases
                or aid in self.evidence[1]):
            return None
        history = matcher.history.get(aid, [])
        current = record["source_file_sha256"]
        if (aid in self.cards and aid not in matcher.profiles
                and self.name(record["athlete_name_original"]) == self.name(matcher.athletes[aid]["name"])):
            uid, origin = self.cards[aid]
            if (uid and decision["university_id"] == uid
                    and any(h.get("source_row") == origin for h in history)
                    and all(h.get("university_id") == uid and h.get("source_record_id")
                            and h.get("source_row") and h["source_row"][0] != current
                            and h["source_record_id"] != decision["record_id"] for h in history)):
                return dict(decision, athlete_id=aid, status="AUTO_MATCHED", review_required=False,
                            audit_marker="AUTO_MATCHED_RACE_DAY_CARD", reason="EXACT_RACE_DAY_CARD")

        return corroborate(record, decision, matcher.athletes[aid], history, self.evidence)

    def verify(self, match, version):
        decision = self.decision(match["source_record"])
        require(decision and decision["rule_version"] == version and
                decision.get("support_record_id") == match.get("support_record_id") and
                all(match.get(k) == decision[k] for k in (
                    "athlete_id", "university_id", "status", "audit_marker",
                    "counter_evidence", "rule_version", "record_id")) and
                match.get("review_required", False) is False and
                match.get("historical_approval") is None and
                self.matcher.athletes[decision["athlete_id"]]["name"] == match["registered_name"],
                "Document identity requires independent review")


class Catalogue:
    """One invocation, one validated snapshot per distinct source entry."""
    def __init__(self, path, expected_sha256):
        path = pathlib.Path(path)
        data = path.read_bytes()
        require(sha256(data) == expected_sha256, "Catalogue digest mismatch")
        self.entries = json.loads(data, object_pairs_hook=unique_object)
        require(isinstance(self.entries, dict) and self.entries, "Missing catalogue entries")
        self._http_variants = {}
        for key, entry in self.entries.items():
            require(KEY.fullmatch(key), "Invalid catalogue key")
            self._http_variants[key] = validate(entry)
        self.folder = path.parent
        self._cache = {}

    def records(self, key):
        require(isinstance(key, str) and key in self.entries, "Missing approved entry")
        if key not in self._cache:
            entry = self.entries[key]
            path = self.folder / entry["path"]
            require(path.is_file() and path.stat().st_size <= 64 * 1024 * 1024,
                    "Missing or oversized local snapshot")
            data = path.read_bytes()
            require(sha256(data) == entry["sha256"], "Source hash mismatch")
            index = {}
            variant = self._http_variants[key]
            column_rows = _reviewed_column_rows(data, entry, variant) if variant is not None and entry["kind"] == "track-pdf" else {}
            if entry["kind"] == "x-image":
                parsed = x_rows(path, data, entry)
            elif entry["layout"] == "rescan-track-setagaya23-transcript":
                if __package__:
                    from .setagaya23_transcript import parse
                else:
                    from setagaya23_transcript import parse
                parsed = parse(path, data, entry)
            else:
                parsed = parse_bytes(data, entry)
            for row in parsed:
                # Blank affiliations cannot support a university observation.
                if not row.get("team"):
                    continue
                if variant is not None:
                    require(row.get("variant") == variant, "HTTP result heading mismatch")
                    if entry["layout"] == "rescan-road-hakodate":
                        require(entry["kind"] == "road-pdf" and row.get("heat") is None and
                                row["rank_scope"] == "overall" and row["rank"] > 0,
                                "Expected a Hakodate men's finish rank")
                    elif entry["layout"] in ("rescan-track-regional", "rescan-track21-kyushu",
                                               "rescan-track-2022-kyushu") and row.get("heat") is None:
                        require(entry["url"].startswith("http://www.kyu-athi.sakura.ne.jp/download/")
                                and (entry["event"] == "10000m" or entry["layout"] != "rescan-track-regional")
                                and entry["kind"] == "track-pdf"
                                and row["round"] == "final" and row["rank_scope"] == "overall"
                                and row["rank"] > 0, "Invalid Kyushu single final")
                    elif entry["layout"] in ("nssu-2025-single", "rescan-track-nssu-single"):
                        require(row["heat"] is None and row["round"] == "final" and
                                row["rank_scope"] == "overall" and row["rank"] > 0,
                                "Invalid NSSU single final")
                    elif row.get("heat") is None:
                        # Preserve the full-page pointer and every original field.
                        clipped = column_rows.get(row["locator"])
                        if clipped is None or dict(clipped, heat=None) != row:
                            continue
                        row = clipped
                result = source_record(key, entry, row)
                pointer = result["source_record_pointer"]
                require(pointer not in index, "Ambiguous document locator")
                index[pointer] = result
            require(index, "No supported results in this source")
            self._cache[key] = index
        return self._cache[key]

    def verify(self, match):
        candidate = match["source_record"]
        key = candidate.get("source_entry")
        original = self.records(key).get(candidate.get("source_record_pointer"))
        require(original is not None, "Unrecognized source locator")
        require(json.dumps(original, sort_keys=True) == json.dumps(candidate, sort_keys=True),
                "Document evidence mismatch")
        require(match["record_id"] == record_id(original), "Source record ID mismatch")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", required=True)
    parser.add_argument("--catalog-sha256", required=True)
    parser.add_argument("--output", required=True, type=pathlib.Path)
    args = parser.parse_args()
    catalogue = Catalogue(args.catalog, args.catalog_sha256)
    rows = []
    for key in catalogue.entries:
        for record in catalogue.records(key).values():
            rows.append({"record_id": record_id(record), "source_record": record})
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump({"candidates": rows}, stream, ensure_ascii=False, indent=2)
    print(json.dumps({"candidates": len(rows), "imported": 0}))


if __name__ == "__main__":
    main()
