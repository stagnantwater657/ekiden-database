"""2025 university results, limited to named partitions in season25-partitions.json.

A single final carries no heat. Its positive, non-duplicated finish rank, event,
date, column and full-page pointer must all be recoverable from the reviewed PDF.
"""
import re
import unicodedata

if __package__:
    from .performance_documents import pdf_text, require
else:
    from performance_documents import pdf_text, require


def _lines(text):
    return [" ".join(unicodedata.normalize("NFKC", x).split()) for x in text.splitlines() if x.strip()]


def _tamana(page):
    # Mixed eligibility. Entries are candidates; check men's team evidence separately.
    require(page[3:5] == ["第76回 金栗杯玉名ハーフマラソン大会 開催日:2025年3月2日(日)", "ハーフマラソンの部"]
            and page[14] == "順位 No 氏名 記録 都道府県 所属団体", "Wrong Tamana results page")
    for j, line in enumerate(page, 1):
        m = re.fullmatch(r"([1-9]\d*) (\d+) (\S+ \S+) (1:[0-5]\d:[0-5]\d) \S+ (\S+大[学學])", line)
        if m:
            rank, bib, name, mark, team = m.groups()
            require(int(rank) == j - 16, "Tamana result rank shifted")
            yield dict(name=name, team=team, time=mark, rank=int(rank), bib=bib,
                       round="final", rank_scope="overall", locator=f"page/1/line/{j}")


def _rku(page, number, entry):
    # Column labels are interleaved with finish rows on the second sheet.
    require(any(entry["meet_name"] in t for t in page) and page[0] == f"No.{number}",
            "RKU title or page mismatch")
    date = entry["date"][5:].replace("-", "/")
    header = date + " 男子 決勝 "
    active = False
    slots = re.compile(r"(\d+) ([^\d]+?) ([1-4]) (\S+) (\d\d:[0-5]\d\.\d\d)$")
    for j, line in enumerate(page, 1):
        if line.startswith(date):
            active = line.startswith(header) and page[j].startswith(entry["event"] + " ")
            if active:
                line = line[len(header):]
                if date == "02/24":
                    group, line = line.split(" ", 1)
                    require(group in {"1", "2", "3"}, "Missing RKU heat")
                    heat = int(group)
                else:
                    heat = None
        if not active:
            continue
        start = 0
        for slot, mark in enumerate(re.finditer(r"\b\d\d:[0-5]\d\.\d\d\b", line), 1):
            m = slots.fullmatch(line[start:mark.end()].strip())
            start = mark.end()
            if m and m[4].endswith("大") and "棄権" not in m[2]:
                yield dict(name=m[2], team=m[4], time=m[5], heat=heat, rank=int(m[1]), round="final",
                           rank_scope="group" if heat else "overall", locator=f"page/{number}/line/{j}/slot/{slot}")


# Full-page PDF positions, not transcribed results. Pinned by file, event and page.
_SINGLE = {
    ("2025-04-26", 26): [8, 14, 20, 42],
    ("2025-06-15", 15): [24, 28, 32, 34, 40, 46, 50, 56, 58, 60],
    ("2025-10-05", 12): [6, 10, 20],
    ("2025-10-05", 15): [34, 40, 44, 46, 50, 54],
    ("2025-11-15", 33): [8, 18, 22],
    ("2025-11-16", 25): [8, 22, 30, 32, 34, 38],
    ("2025-11-30", 35): [44, 52],
}


def _finish(full, left, number, j, heat, variant, pair=False, warning=False):
    row = full[j - 1]
    if pair:
        second = full[j]
        require(sum(left[i:i+2] == [row, second] for i in range(len(left)-1)) == 1,
                "NSSU name and mark are not uniquely paired")
        a = re.fullmatch(r"([1-9]\d*) \d+ (\d+) ([^\d]+)", row)
        b = re.fullmatch(r".+ (\S+) (\d\d:[0-5]\d\.\d\d)" + (" YC" if warning else ""), second)
        require(a and b, "Incomplete NSSU paired finish")
        rank, bib, name = a.groups()
        team, mark = b.groups()
    else:
        require(left.count(row) == 1, "Ambiguous NSSU column")
        m = re.fullmatch(r"([1-9]\d*) \d+ (\d+) (.+) (\S+) (\d\d:[0-5]\d\.\d\d)", row)
        require(m, "Incomplete NSSU final")
        rank, bib, name, team, mark = m.groups()
        name = re.sub(r"(?:\(\d+\))+$", "", name)
    require(name and not re.search(r"[()\d?\ufffd]", name + team), "Invalid NSSU name")
    return dict(name=name, team=team, time=mark, heat=heat, rank=int(rank), bib=bib, round="final",
                variant=variant, rank_scope="group" if heat else "overall",
                locator=f"page/{number}/line/{j}/slot/1")


def _single(page, entry):
    full, left, right = page
    number, = entry["pages"]
    event, date = entry["event"], entry["date"]
    anchors = _SINGLE.get((date, number))
    require(anchors and not any(re.search(r"Heat\d|\d+組", t) for t in full), "Not a single NSSU final")
    pair = date == "2025-10-05"
    if pair:
        title = "男子NCG 5000m" if number == 12 else "男子一般 10000m"
        require(title.endswith(" " + event) and full[1].startswith(title + " 10月 5日 ")
                and left[:2] == [title, "順位 ORD ナンバー 氏 名 所 属 記録 コメント"]
                and len(right) == 2, "Wrong NSSU single race")
        variant = "NCG" if number == 12 else "regular"
    else:
        variant = "NCG"
        _, m, d = map(int, date.split("-"))
        require(full[0] == left[0] == "NCG男子" + event and full[3] == f"{m}月{d}日 00:00 決 勝"
                and left[1:3] in (["Final", "Place ORD BIB Name Team Result Remark"],
                                  ["決 勝", "順位 ORD ナンバー 氏名 所属 記録 コメント"]),
                "Wrong NSSU final date or heading")
    results = [_finish(full, left, number, j, None, variant, pair) for j in anchors]
    require(len({r["rank"] for r in results}) == len(results), "Repeated NSSU final rank")
    return results


def _grouped(blocks, entry):
    if entry["pages"] == [1]:
        full, left, _ = blocks[1]
        require(full[1].startswith("男子一般 5000m (12) 10月 5日 ") and full[3] == "1組"
                and "1組" in left[:4] and "YC :警告" in full[-1], "Unconfirmed NSSU warning or heat")
        return [_finish(full, left, 1, 8, 1, "regular", pair=True, warning=True)]
    prev, first, _ = blocks[23]
    full, left, _ = blocks[24]
    # The reading and result fall on opposite sides of the printed page break.
    require(full[0] == prev[0] == "男子5000m" and full[3] == prev[3] == "11月16日 00:00 決 勝"
            and prev[4:6] == ["Final 23", "Heat23"] and "Heat23" in first[:6]
            and first[-3].startswith("342 ") and first[-2].startswith("SHIOBARA Takumi ")
            and left[1] == full[4] and full[4].startswith("35 "), "Unconfirmed NSSU continuation")
    return [_finish(full, left, 24, 5, 23, "regular")]


def parse(data, entry):
    layout = entry["layout"]
    if layout in ("tamana-2025-half", "rku-2025-finals"):
        results = []
        for p, text in pdf_text(data, entry["pages"]).items():
            lines = _lines(text)
            results.extend(_tamana(lines) if layout == "tamana-2025-half" else _rku(lines, p, entry))
        return results
    pages = pdf_text(data, entry["pages"], columns=True)
    blocks = {n: tuple(map(_lines, ts)) for n, ts in pages.items()}
    if layout == "nssu-2025-single":
        return _single(blocks[entry["pages"][0]], entry)
    require(layout == "nssu-2025-grouped", "Unexpected NSSU partition")
    return _grouped(blocks, entry)
