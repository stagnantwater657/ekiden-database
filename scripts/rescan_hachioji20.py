"""Replay the archived men's 2020 Hachioji 10000m official PDF."""

import hashlib
import re
import unicodedata
from contextlib import closing

import pypdfium2


DIGEST = "6f18725cb4e5f04c85765b41e26c4418ba37dc1d7c4f67914d0d3ca7c1b6b956"
URL = "https://hachioji-10000.com/wp-content/uploads/2024/06/2020hachioji-results.pdf"
TIME = r"\d{2}:[0-5]\d\.\d{2}"
ROW = re.compile(r"(\d+) +(\d+) +(\d+) +(.+)")
RESULT = re.compile(r"^.+ (?P<mark>" + TIME + r")(?: +(?P<note>.+))?$")
COLUMN_HEADING = re.compile(r"順位 ORD ナンバー 氏 名 所 属 記録 コメ(?:ント)?")
EXPECTED_RANKED = (25, 26, 25, 24, 29, 27, 29, 28, 21)


def normalized(value):
    return " ".join(unicodedata.normalize("NFKC", value).split())


def team_for_time(text, time, column):
    search = text.search(time)
    hits = []
    while mark := search.get_next():
        left, bottom, _, top = text.get_charbox(mark[0])
        if (left < 310) == (column == 1):
            hits.append((bottom, top))
    search.close()
    if len(hits) != 1:
        raise ValueError(f"Cannot locate the physical affiliation column for {time}")
    bottom, top = hits[0]
    offset = 0 if column == 1 else 271
    printed = normalized(text.get_text_bounded(offset + 160, bottom - 1,
                                                offset + 249, top + 1))
    team, separator, region = printed.rpartition("・")
    if not separator or not team.strip() or not region.strip():
        raise ValueError(f"Unclear affiliation or prefecture for {time}")
    return team.strip()


def extract(data, entry):
    """Return the official ranked finish rows and their printed status notes."""
    if ((entry["sha256"], entry["url"], entry["date"], entry["event"], entry["pages"])
            != (DIGEST, URL, "2020-11-21", "10000m", [1, 2, 3, 4, 5])
            or hashlib.sha256(data).hexdigest() != DIGEST):
        raise ValueError("Unapproved Hachioji 2020 result partition")

    heats = {h: {} for h in range(1, 10)}
    with pypdfium2.PdfDocument(data) as document:
        if len(document) != len(entry["pages"]):
            raise ValueError("Unexpected Hachioji PDF page count")
        for page_number in entry["pages"]:
            with closing(document[page_number - 1]) as page, closing(page.get_textpage()) as text:
                whole = normalized(text.get_text_bounded())
                if not whole.startswith("男子 10000m タイムレース(9) 11月21日 "):
                    raise ValueError("Unexpected Hachioji event heading")
                group_ids = list(range(2 * page_number - 1, min(2 * page_number, 9) + 1))
                columns = (text.get_text_bounded(right=310), text.get_text_bounded(left=310))
                left_headings = [int(match[1]) for line in columns[0].splitlines()
                                 if (match := re.fullmatch(r"([1-9])組", normalized(line)))]
                if left_headings != group_ids:
                    raise ValueError("Unexpected Hachioji heat sequence")
                for column, content in enumerate(columns, 1):
                    lines = [normalized(line) for line in content.splitlines()]
                    header_count = 0
                    for i, line in enumerate(lines[:-1], 1):
                        if COLUMN_HEADING.fullmatch(line):
                            header_count += 1
                            if header_count > len(group_ids):
                                raise ValueError("Unexpected extra Hachioji heat table")
                            continue
                        finish = RESULT.fullmatch(lines[i])
                        athlete = ROW.fullmatch(line)
                        if not header_count or not athlete or not finish:
                            continue
                        ranking, order, bib, name = athlete.groups()
                        heat = group_ids[header_count - 1]
                        mark = finish["mark"]
                        note = finish["note"] or ""
                        if order != bib or note not in {"", "NSS"} or int(ranking) in heats[heat]:
                            raise ValueError("Unexpected Hachioji result attributes")
                        row = dict(name=name, team=team_for_time(text, mark, column),
                                   time=mark, bib=bib, rank=int(ranking), heat=heat,
                                   locator=f"page/{page_number}/column/{column}/line/{i}",
                                   rank_scope="group", round="timed-final", variant="regular")
                        heats[heat][int(ranking)] = row, note
                    if header_count != len(group_ids):
                        raise ValueError("Incomplete Hachioji heat tables")
    for heat, rows in heats.items():
        if sorted(rows) != list(range(1, EXPECTED_RANKED[heat - 1] + 1)):
            raise ValueError(f"Incomplete Hachioji official ranked finishes, heat {heat}, got {sorted(rows)}")
        yield from (rows[rank] for rank in sorted(rows))


def parse(data, entry):
    for row, note in extract(data, entry):
        # The result legend defines NSS as shoes beyond the allowed sole thickness.
        if not note:
            yield row
