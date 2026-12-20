"""Read the official 2020 Japanese and Kanto championship partitions."""

import re

from lxml import html

if __package__:
    from .performance_documents import pdf_text
    from .performance_html import _cells, _decode, _lines, _norm, _rows, _text
else:
    from performance_documents import pdf_text
    from performance_html import _cells, _decode, _lines, _norm, _rows, _text

TIME = r"[0-9]{2}:[0-5][0-9]\.[0-9]{2}"
GRADE = re.compile(r"\s*\((?:[DM]?[0-9]{1,2})\)$")
RANK = re.compile(r"[1-9][0-9]*")
INVALID = re.compile(r"\b(?:DNS|DNF|DQ|DSQ|OPN?|PM|TR5)\b|靴底|参考|非公認|失格", re.I)


def kanto_html(data, entry):
    doc = html.fromstring(_decode(data))
    title = [ _text(el) for el in doc.xpath("//title|//h1") ]
    match = re.fullmatch(r"男子[123]部 " + entry["event"] + r" 決勝", title[0]) if title else None
    if not match or title != [title[0]] * 2:
        raise ValueError("Unexpected Kanto result heading")
    tables = doc.xpath("//table")
    expected = ["順位", "ORD.", "No.", "氏名", "所属", "記録", "コメント"]
    if len(tables) != 2 or [_text(c) for c in tables[1].xpath("./th")] != expected:
        raise ValueError("Unexpected Kanto result columns")
    for i, tr in enumerate(_rows(tables[1]), 1):
        cells = _cells(tr)
        if len(cells) != 8:
            raise ValueError("Unexpected Kanto result width")
        rank, _, bib, name, _, _, time, note = map(_text, cells)
        if not RANK.fullmatch(rank) or INVALID.search(note) or not re.fullmatch(TIME, time):
            continue
        affiliation = _lines(cells[5])
        if len(affiliation) != 2:
            raise ValueError("Unclear Kanto affiliation layout")
        yield dict(locator=f"table/2/row/{i}", name=GRADE.sub("", name),
                   team=affiliation[0], time=time, rank=int(rank), bib=bib,
                   rank_scope="group", round="final", heat=None)


def collegiate(data, entry):
    event = entry["event"]
    race_day = "9月13日" if event == "5000m" else "9月11日"
    is_kanto = entry["layout"].endswith("-challenge")
    pattern = re.compile(r"^([1-9][0-9]*) +[0-9]+ +([0-9]+) +(.+\((?:[DM]?[0-9]{1,2})\))$")
    mark = re.compile(r"^.*? +([^ ]+) +・[一-龯 ]+ +(" + TIME + r")(?: +(.*))?$")
    heats = []
    for page, text in pdf_text(data, entry["pages"]).items():
        lines = [_norm(line) for line in text.splitlines()]
        heading = f"男子 {event}"
        if not lines[0].startswith(heading) or (not is_kanto and race_day not in lines[0]):
            raise ValueError("Unexpected collegiate event or date")
        heat = None
        for i, line in enumerate(lines[:-1]):
            if group := re.fullmatch(r"([1-9][0-9]*)組", line):
                if not is_kanto:
                    raise ValueError("Unexpected group in single final")
                heat = int(group[1])
                heats.append(heat)
            if not (row := pattern.fullmatch(line)):
                continue
            next_line = lines[i+1]
            if INVALID.search(next_line) or not re.search(TIME, next_line):
                continue
            found = mark.fullmatch(next_line)
            if not found or (is_kanto and heat is None):
                raise ValueError(f"Unclear collegiate finish {page}/{i+1}")
            yield dict(locator=f"page/{page}/line/{i+1}", name=GRADE.sub("", row[3]),
                       team=found[1], time=found[2], rank=int(row[1]), bib=row[2],
                       rank_scope="group" if heat else "overall",
                       round="timed-final" if heat else "final", heat=heat)
    if is_kanto and heats != list(range(1, 11)):
        raise ValueError("Expected ten printed heats")


def japan(data, entry):
    single = entry["event"] == "5000m"
    ending = r"(?: +(.*))?$"
    small = re.compile(r"^([1-9][0-9]*) +[0-9]+ +([0-9]+) +(.+?\([0-9]{2}\)) +(.+?) +(" + TIME + ")" + ending)
    large = re.compile(r"^([1-9][0-9]*) +([0-9]+) +(.+?\([0-9]{2}\)) +.+? +[A-Z]{3} +(.+?) +(" + TIME + r")(?: +[^0-9 ][^ ]*)? +([12]) +[0-9]+ +([1-9][0-9]*)$")
    rows = []
    for page, text in pdf_text(data, entry["pages"]).items():
        lines = [_norm(line) for line in text.splitlines()]
        expected = "5000Metres Men" if single else "10000Metres Men"
        if lines[1] != expected or "04DEC2020" not in lines[0]:
            raise ValueError("Unexpected Japanese championship partition")
        for i, line in enumerate(lines, 1):
            match = (small if single else large).fullmatch(line)
            if not match or INVALID.search(line):
                continue
            heat = None if single else int(match[6])
            rank = int(match[1] if single else match[7])
            rows.append(dict(locator=f"page/{page}/line/{i}", name=GRADE.sub("", match[3]),
                             team=match[4], time=match[5], rank=rank, bib=match[2], heat=heat,
                             rank_scope="overall" if single else "group",
                             round="final" if single else "timed-final"))
    if not single and len(rows) != 47:
        raise ValueError("Expected the two completed Japanese championship heat ranks")
    return rows


def parse(data, entry):
    layout = entry["layout"]
    if layout.endswith("-kanto"):
        return kanto_html(data, entry)
    if layout.endswith(("-collegiate", "-challenge")):
        return collegiate(data, entry)
    if layout.endswith("-japan"):
        return japan(data, entry)
    raise ValueError("Unsupported official 2020 national layout")
