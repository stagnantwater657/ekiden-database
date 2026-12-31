"""Recover only the reviewed 5000 m rows of HIU's 2020 team report."""
import hashlib
import re

TEAM = "平成国際大学"
REPORT = dict(
    url="https://sites.google.com/hiu.ac.jp/rikujo/%E3%83%9B%E3%83%BC%E3%83%A0/result/2020r2",
    sha256="bfd265afa33179f16559e189091d30c015e5aead331a35342e31b9594fa4e692",
    kind="html", pages=[], event="5000m",
)
TOKAI = dict(REPORT, layout="team-rescan-tokai20-hiu", date="2020-11-29",
             meet_id="meet-2020-tokai-198", meet_name="第198回東海大学長距離競技会")
HIU = dict(REPORT, layout="team-rescan-html-major20-hiu-hiu85", date="2020-12-26",
           meet_id="meet-2020-hiu-85", meet_name="第85回平成国際大学長距離競技会")


def _check(valid):
    if not valid:
        raise ValueError("HIU result differs from the reviewed 2020 team report")


def _reviewed_rows(data, metadata):
    from lxml import html

    if __package__:
        from .rescan_major20 import JAPANESE_TIME, record
        from .rescan_tokai20 import one, result, text
    else:
        from rescan_major20 import JAPANESE_TIME, record
        from rescan_tokai20 import one, result, text

    doc = html.fromstring(data.decode("utf-8"))
    _check(text(one(doc.xpath("//title"))) == TEAM + "陸上競技部 - 2020(R2)")
    if metadata == TOKAI:
        heading = one(doc.xpath("//section[8]"))
        _check([text(p) for p in heading.xpath(".//p")] ==
               ["11月29日(日)", "東海大学長距離競技会(神奈川県:秦野市)"])
        rows = one(doc.xpath("//section[9]")).xpath(".//p")
        _check(len(rows) >= 19 and text(rows[0]) == "*5000m")
        raw = text(rows[18])
        # Two 着 markers do not identify either a heat or a placement.
        _check(raw == "薗田 拓望(2年)15分12秒37★PB(12着25着)")
        time, = JAPANESE_TIME.finditer(raw)
        yield result("section/9/row/19", TEAM, raw.partition("(")[0],
                     f"{time[1]}:{time[2]}.{time[3]}", None, None)
        return

    paragraphs = doc.xpath("//p")
    _check(metadata == HIU and len(paragraphs) >= 10 and
           text(paragraphs[0]) == "12月26日~27日" and
           text(paragraphs[1]) == HIU["meet_name"] + "(埼玉県:鴻巣市)" and
           text(paragraphs[7]) == "*5000m")
    raw = text(paragraphs[9])
    _check(raw == "堤 真人(4年) (1本目)15分18秒57(2本目)14分43秒15")
    # 本目 identifies the mark within this paragraph. It is not a heat number.
    for attempt in re.finditer(r"\(([12])本目\)", raw):
        time = JAPANESE_TIME.match(raw, attempt.end())
        _check(time is not None)
        yield record(raw.partition("(")[0], TEAM, time,
                     f"paragraph/10/attempt/{attempt[1]}", "")


def supplement(data, entry, parsed):
    """Preserve all prior rows and reject conflicting interpretations on replay."""
    metadata = {key: value for key, value in entry.items() if key != "path"}
    if metadata not in (TOKAI, HIU):
        yield from parsed
        return
    _check(hashlib.sha256(data).hexdigest() == metadata["sha256"])
    reviewed = {row["locator"]: row for row in _reviewed_rows(data, metadata)}
    _check(len(reviewed) == (1 if metadata == TOKAI else 2))
    seen = set()
    for row in parsed:
        locator = row["locator"]
        if locator in reviewed:
            _check(row == reviewed[locator] and locator not in seen)
            seen.add(locator)
        else:
            _check(all(row.get("name") != extra["name"] for extra in reviewed.values()))
            _check(metadata != HIU or not (locator + "/").startswith("paragraph/10/"))
        yield row
    for locator, row in reviewed.items():
        if locator not in seen:
            yield row
