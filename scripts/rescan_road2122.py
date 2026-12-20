"""Replay pinned official 2021–22 men's road result formats."""
import hashlib
import re
from pathlib import Path

from lxml import html

if __package__:
    from .performance_documents import pdf_text, require
    from .performance_html import _cells, _decode, _lines, _norm, _rows, _text
else:
    from performance_documents import pdf_text, require
    from performance_html import _cells, _decode, _lines, _norm, _rows, _text

CLOCK = r"(?:[0-9]:)?[0-5]?\d:[0-5]\d"
FINISH = r"[123456]:[0-5]\d:[0-5]\d"
BAD = re.compile(r"\b(?:DNF|DNS|DSQ|DQ|DNQ|PM|OPN?|OPEN|OTL)\b|棄権|失格|欠場|参考|非公認|ペースメーカー", re.I)
SCHOOL = re.compile(r".+大(?:学|學|学校|院|学院|大院)?(?:大学院|陸上(?:競技)?部|駅伝部)?")
ROSTER_SHA = "b62fb59e9770e2f66dea455696e5c2e7730ce47b9fd127d3ba4c3c69dbbd7c7c"
LABELS = {
    "hakone": "男子ハーフマラソン",
    "biwa": "男子マラソン(MARATHON)",
    "fukuoka": "マラソン",
    "hofu21": "男子マラソン(MARATHON)",
    "osaka-half": "20km記録",
    "beppu": "男子マラソン(MARATHON)",
    "osaka-full": "男子マラソン(MARATHON)",
    "tokyo": "MENマラソン(MARATHON)",
    "student22": "第25回日本学生ハーフマラソン選手権大会",
    "sendai": "日本陸連登録競技者の部男子",
    "hokkaido": "男子マラソン(Men'sMarathon)",
    "hofu22": "男子マラソン(Men'sMarathon)",
}


def compact_name(name):
    return "".join(_norm(name).split())


def emit(fields, locator, scope):
    if fields is None:
        return
    rank, name, school, time = fields
    name = _norm(re.sub(r"\s*\((?:[DM]?\d{1,2}|-)\)$", "", name))
    school = _norm(school).lstrip("*").strip()
    if not (re.fullmatch(r"[1-9]\d*", rank) and name and school
            and re.fullmatch(FINISH, time) and not BAD.search(name + " " + school)
            and not re.search(r"[?\ufffd\ue000-\uf8ff]", name + school)):
        return
    yield dict(locator=locator, name=name, team=school, rank=int(rank),
               rank_scope=scope, time=time, round="final")


def html_results(data, entry):
    doc = html.fromstring(_decode(data))
    tables = doc.xpath("//table")
    head = doc.xpath("//h1")
    require(len(head) == 1 and re.fullmatch(r"男子(?:[1-3]部)? ハーフマラソン 決勝", _text(head[0]))
            and len(tables) >= 2 and entry["event"] == "half-marathon", "Unexpected men's half-marathon result table")
    rows = _rows(tables[1])
    header = ["順位", "No.", "氏名", "所属", "記録", "コメント"]
    first = [_text(c) for c in _cells(rows[0])]
    if first != header:
        require(entry["sha256"] == "bd78daa940e06fc3206ec461175504c95972bc6c3e345817d5b420ddaa4653bb"
                and len(rows) == 226, "Unexpected missing half-marathon result header")
    scope = "group" if "部" in _text(head[0]) else "overall"
    for ri, tr in enumerate(rows, 1):
        cells = _cells(tr)
        if len(cells) != len(header) or tr.xpath(".//img|.//table"):
            continue
        rank, bib, name, team, mark, comments = map(_lines, cells)
        if not all(z and z[0] for z in (rank, bib, name, team, mark)) or not bib[0].isdecimal():
            continue
        if BAD.search(" ".join(comments)):
            continue
        yield from emit((rank[0], name[0], team[0], mark[0]), f"table/2/row/{ri}", scope)


def supporting_roster(entry):
    path = Path(entry["path"]).resolve()
    archive = path.parents[3]
    folder = archive.parent / "成绩采集规则" / "2022年全年采集" / "辅助来源"
    matches = []
    for f in folder.glob("*.pdf"):
        b = f.read_bytes()
        if hashlib.sha256(b).hexdigest() == ROSTER_SHA:
            matches.append(b)
    require(len(matches) == 1, "Missing verified roster PDF for 2022 collegiate half")
    result = {}
    for text in pdf_text(matches[0], list(range(1, 30))).values():
        for line in map(_norm, text.splitlines()):
            m = re.fullmatch(r"(\d+) (.+?) [A-Z][A-Za-z.,' -]*[DM]?[1-9] (.+)", line)
            if m and SCHOOL.fullmatch(m[3]):
                segments = m[2].split()
                half = len(segments) // 2
                if half and segments[:half] == segments[half:]:
                    person = " ".join(segments[:half])
                else:
                    regular = re.fullmatch(r"(.+?) [ァ-ヿー・ ]+", m[2])
                    if regular is None:
                        continue
                    person = regular[1]
                key = (m[1], compact_name(person))
                require(key not in result or result[key] == m[3], "Conflicting name/bib roster")
                result[key] = m[3]
    require(len(result) > 600, "Incomplete 2022 collegiate roster")
    return result


def fixed_block(lines, i, group, layout):
    rank, name = group[:2]
    tail = lines[i+1:i+8]
    if len(tail) < (6 if layout == "sendai" else 5):
        return
    if layout == "sendai":
        bib = re.fullmatch(r"\d+ \d+ 0:\d\d:\d\d", tail[3])
        rest = re.fullmatch(r"(.+?) 0:\d\d:\d\d", tail[2])
        finish = re.fullmatch(r"(?:[^0-9]+ )?[01]:\d\d:\d\d ([12]:\d\d:\d\d)", tail[5])
        if bib and rest and finish:
            return rank, name, rest[1], finish[1]
    elif layout == "hofu22":
        if tail[0].startswith("(") and re.fullmatch(r"\d+ "+CLOCK,tail[1]) and re.match(r"[A-Za-z]",tail[2]) and re.fullmatch(FINISH,tail[3]):
            return rank, name, group[2], tail[3]
    else:
        school = tail[0].split(" (", 1)[0]
        finish = re.search(r"(?:^| )("+FINISH+r")(?:\s.*)?$", tail[3])
        if " (" in tail[0] and re.fullmatch(r"\d+ "+CLOCK,tail[1]) and re.match(r"[A-Za-z]",tail[2]) and finish:
            return rank, name, school, finish[1]


def road_fields(lines, i, layout, roster):
    line = lines[i]
    if not line or not line[0].isdigit() or BAD.search(line):
        return
    if layout in {"hakone", "fukuoka"}:
        count = 4 if layout == "hakone" else 9
        # Ref in the Fukuoka table is the gap, following the official finish column.
        tail = "" if count == 4 else r"(?: " + CLOCK + r")?(?: [A-Z]+)?"
        m = re.fullmatch(r"(\d+) \d+ (.+?) (\S+) (?:"
                         + CLOCK + r" ){" + str(count) + r"}(" + FINISH + ")" + tail, line)
        return m.groups() if m else None
    if layout == "student22":
        m = re.fullmatch(r"(\d+) (\d+) (.+?) ("+FINISH+r")(?: [0-9]:\d\d:\d\d){4}", line)
        team = roster.get((m[2], compact_name(m[3]))) if m else None
        if team:
            return m[1], m[3], team, m[4]
    if layout == "biwa":
        m = re.fullmatch(r"(\d+) \d+ ("+FINISH+r") (.+?) \(\d{2}\) [A-Za-z][A-Za-z.,' -]* (.+)", line)
        if m:
            affiliation = m[4].rsplit("・", 1)
            if len(affiliation) == 2:
                team = re.sub(r" (?:NNR|NGR|NCR|PB)(?: (?:NNR|NGR|NCR|PB))*$", "", affiliation[1])
                return m[1], m[3], team, m[2]
    if layout in {"beppu", "hofu21", "hokkaido", "hofu22", "sendai"}:
        splits = "{8}" if layout != "sendai" else "{1}"
        m = re.fullmatch(r"(\d+) (.+?)" + (r" (\S+)" if layout == "hofu22" else "")
                         + r"(?: [0-2]:\d\d:\d\d)" + splits, line)
        if m:
            return fixed_block(lines, i, m.groups(), layout)
    if layout == "osaka-half":
        m = re.fullmatch(r"(\d+) \d+ (.+?) [A-Z][A-Za-z.' -]* \d{2} \S+・(\S+) "
                         + CLOCK + r"(?: " + CLOCK + r" \(" + CLOCK + r"\)){3} ("
                         + FINISH + r") \(" + CLOCK + r"\)(?: .*?)?", line)
        if m:
            return m.groups()
    if layout == "osaka-full" and i+18 < len(lines):
        m = re.fullmatch(r"(\d+) \d+ (.+)", line)
        if m and re.match(r"[A-Za-z]", lines[i+1]) and re.search(r"\((?:[A-Z]{3})\)",lines[i+2]) \
                and re.fullmatch(FINISH, lines[i+18]) and lines[i+19:i+20] and lines[i+19].startswith("("):
            return m[1], m[2], lines[i+3], lines[i+18]
    if layout == "tokyo" and i+1 < len(lines):
        m = re.fullmatch(r"(\d+) \d+ [A-Za-z][A-Za-z.' -]+ [A-Z]{3}(?: "+CLOCK+r"){9} ("+FINISH+r")(?: [A-Z]+)?", line)
        n = re.match(r"^(.+?) \S+・(\S+) \(", lines[i+1])
        if m and n:
            return m[1], n[1], n[2], m[2]


def parse(data, entry):
    layout = entry["layout"].removeprefix("rescan-road-2122-")
    if layout == "collegiate-html":
        yield from html_results(data, entry)
        return
    require(layout in LABELS and entry["kind"] == "road-pdf", "Unexpected road layout")
    roster = supporting_roster(entry) if layout == "student22" else {}
    pages = pdf_text(data, entry["pages"])
    for page, text in pages.items():
        lines = [_norm(line) for line in text.splitlines()]
        loc = [i+1 for i,s in enumerate(lines) if s]
        nonempty = [lines[i-1] for i in loc]
        flat = "".join(nonempty).replace(" ", "")
        require(LABELS[layout] in flat or (layout == "student22" and page > 1
                and LABELS[layout] in pages[1]), f"Missing reviewed road results heading at page {page}")
        if layout == "osaka-half":
            require("日本陸連登録の部男子" in flat, f"Unexpected Osaka men's division page {page}")
        for i, j in enumerate(loc):
            fields = road_fields(nonempty, i, layout, roster)
            scope = "group" if layout in {"osaka-half", "sendai"} else "overall"
            yield from emit(fields, f"page/{page}/line/{j}", scope)
