"""Gun times from reviewed men's road partitions; no split or net-time fallback."""
import json
import re
import unicodedata

if __package__:
    from .performance_documents import pdf_text, require, unique_object
else:
    from performance_documents import pdf_text, require, unique_object


_HALF, _FULL = "half-marathon", "marathon"
_TIME = r"(?:[0-9]{1,2}:)?[0-5][0-9]:[0-5][0-9]"
_REJECT = re.compile(r"\b(?:DNF|DNS|DSQ|DQ|DNQ|PM|OPN?|OTL)\b|棄権|失格|欠場|参考|非公認", re.I)
# RUNNET payloads have a finish location but no distance, race or division title.
# Keep the exact men's divisions and the expected totals from each public race-top.
_RUNNET = {
    ("312773", 6): ("2023-06-25", _HALF, {"001": 95}),
    ("345214", 6): ("2024-06-30", _HALF, {"001": 83, "003": 23, "023": 363}),
    ("345214", 10): ("2024-06-30", _FULL, {"101": 13, "103": 18, "123": 233}),
    ("356280", 2): ("2024-10-27", _HALF, {"3": 618}),
    ("354794", 11): ("2024-11-17", _FULL, {"1": 81, "2": 657, "3": 1046}),
    ("361693", 11): ("2025-02-16", _FULL, {"1": 52, "2": 561, "3": 887}),
    ("365793", 6): ("2025-03-16", _HALF, {"01": 958}),
    ("366861", 6): ("2025-03-23", _HALF, {"1": 313}),
    ("369573", 6): ("2025-06-29", _HALF, {"001": 99, "003": 14, "023": 408}),
    ("369573", 10): ("2025-06-29", _FULL, {"101": 10, "103": 13, "123": 287}),
    ("376496", 3): ("2025-10-26", _HALF, {"3": 652}),
    ("380213", 3): ("2026-02-01", _HALF, {"1": 258, "4": 20, "11": 265, "13": 907}),
    ("382738", 7): ("2026-04-05", _HALF, {"5": 11, "32": 59}),
    ("394553", 26): ("2026-11-08", _HALF, {"1": 419, "2": 304}),
}
_RUNNET_URL = re.compile(
    r"https://result\.one\.runnet\.jp/api/races/([0-9]+)/categories/([0-9]+)"
    r"\?page=(0|[1-9][0-9]*)&num=100&isFixed=true&location=([1-9][0-9]*)"
)


def _norm(text):
    return " ".join(unicodedata.normalize("NFKC", text).split())


def _runnet(data, entry):
    m = _RUNNET_URL.fullmatch(entry["url"])
    require(m and entry["kind"] == "road-json", "Invalid RUNNET results URL or kind")
    race, category, page, location = m.groups()
    spec = _RUNNET.get((race, int(location)))
    require(spec and spec[:2] == (entry["date"], entry["event"])
            and category in spec[2], "Unknown RUNNET finish partition")
    doc = json.loads(data, object_pairs_hook=unique_object)
    total = spec[2][category]
    start = int(page) * 100
    require(isinstance(doc, dict) and type(doc.get("locationId")) is int
            and doc["locationId"] == int(location) and type(doc.get("count")) is int
            and doc["count"] == total and start < total
            and isinstance(doc.get("athletes"), list)
            and len(doc["athletes"]) == min(total - start, 100), "Incomplete RUNNET results page")
    runners = doc["athletes"]
    require(all(isinstance(t, dict) and type(t.get("categoryRank")) is int
                and t["categoryRank"] == start + j + 1 for j, t in enumerate(runners)),
            "Incorrect RUNNET page, gaps or duplicate ranks")
    for j, t in enumerate(runners):
        # The organizer reclassified the four first arrivals as reference marks.
        if race == "312773" and t["categoryRank"] <= 4:
            continue
        name, team, mark = (t.get(k) for k in ("name", "teamName", "grossTime"))
        if not all(isinstance(v, str) and v.strip() for v in (name, team, mark)):
            continue
        if (not re.fullmatch(r"[0-9]:[0-5][0-9]:[0-5][0-9]", mark) or mark == "0:00:00"
                or _REJECT.search(name + " " + team)
                or t.get("status") not in (None, "FINISHED")):
            continue
        yield dict(name=name.strip(), team=team.strip(), time=mark, rank=t["categoryRank"],
                   rank_scope="group", locator=f"athletes/{j}")


# Printed column boundaries are layout-specific. The number of pre-finish fields
# locates the result, their individual values do not establish its validity.
_HEADER = {
    "ageo": (_HALF, "ハーフ大学生男子の部", "氏名所属5km", "記録Lapネットタイム(参考記録)"),
    "takanezawa": (_HALF, "ハーフマラソン男子", "所属住所記録"),
    "osaka-half": (_HALF, "大阪ハーフマラソン", "日本陸連登録者男子", "20km記録"),
    "marugame": (_HALF, "男子ハーフマラソン", "氏名所属5km10km15km20km記録"),
    "tamana": (_HALF, "金栗杯玉名ハーフマラソン大会", "ハーフマラソンの部", "氏名記録"),
    "student": (_HALF, "順位ナンバーカード氏名所属記録"),
    "sendai": (_HALF, "仙台国際ハーフマラソン", "登録競技者の部男子", "20km記録"),
    "asahikawa": (_HALF, "ハーフ高校生以上39歳男子", "所属クラブ記録"),
    "hakone": (_HALF, "東京箱根間往復大学駅伝競走予選会", "男子ハーフマラソン", "20km記録"),
    "legacy": (_HALF, "MENHalfMarathon", "20kmRECORD"),
    "setagaya": (_HALF, "ハーフマラソン陸連登録者男子", "記録(グロスタイム)記録(ネットタイム)"),
    "osaka-full": (_FULL, "男子登録マラソン", "40kmResult"),
    "nobeoka": (_FULL, "男子マラソン", "40km記録"),
    "marathon-inline": (_FULL, "男子マラソン", "40km"),
    "marathon-block": (_FULL, "男子マラソン", "40km"),
    "nagano": (_FULL, "MENマラソン", "TEAMRECORD"),
}


def _ageo(line):
    # Locate the school from the right even for compact or three-part names.
    cells = line.split()
    if len(cells) < 14 or not cells[1].isdecimal():
        return
    team = cells[-11]
    # A missing affiliation plus two name tokens also gives 14 fields.
    # A given name such as 雄大 is not evidence of a university.
    if len(cells) == 14 and team.endswith("大"):
        return
    if (re.fullmatch(r"\S+大(?:学|學|学校|院|学院|大院)?(?:二部|駅伝部|陸上(?:競技)?部)?", team)
            and re.fullmatch(r"[0-9]:[0-5]\d:[0-5]\d", cells[-3])):
        return cells[0], " ".join(cells[2:-11]), team, cells[-3]


def _fields(layout, lines, i):
    line = lines[i]
    if not line or not line[0].isdigit():
        return
    if layout == "ageo":
        return _ageo(line)
    if layout == "student":
        m = re.fullmatch(r"""(\d+) \d+ (.+) (\S+) (\d+:\d\d'\d\d)["]""", line)
        if m:
            return m[1], m[2], m[3], m[4].replace("'", ":")
    if layout == "takanezawa":
        m = re.fullmatch(r"(\d+) \d+ (.+?) [ァ-ヿー・ ]+ (\S+) \S+ (\S+)", line)
        if m:
            return m.groups()
    if layout == "osaka-half":
        m = re.match(r"(\d+) \d+ (.+?) [ァ-ヿー・ ]+ \d+ \S+・(\S+) (?:\S+ ){7}(\S+) \(", line)
        if m:
            return m.groups()
    if layout in ("osaka-full", "marugame"):
        offset = 18 if layout == "osaka-full" else 10
        m = re.fullmatch(r"(\d+) \d+ (.+)", line)
        if (m and i + offset + 1 < len(lines) and "・" in lines[i + 3]
                and lines[i + offset + 1].startswith("(")
                and not any(re.match(r"^\d+ \d+ ", s) for s in lines[i + 1:i + offset])):
            return m[1], m[2], lines[i + 3].split("・")[-1], lines[i + offset]
    if layout == "tamana":
        m = re.fullmatch(r"(\d+) \d+ (.+) (1:\d\d:\d\d) \S+ (\S+)", line)
        if m:
            return m[1], m[2], m[4], m[3]
    if layout == "sendai" and i + 6 < len(lines):
        m = re.fullmatch(r"(\d+) (.+) 0:\d\d:\d\d", line)
        if m and re.match(r"^\d+ \d+ ", lines[i + 4]) and re.search(
                r"\d:\d\d:\d\d 1:\d\d:\d\d$", lines[i + 6]):
            return m[1], m[2], lines[i + 3].split(" ")[0], lines[i + 6].split()[-1]
    if layout == "asahikawa":
        m = re.fullmatch(r"(\d+) \d+ (.+?) [ァ-ヿー・ ]+ (\S+) (\S+)", line)
        if m:
            return m.groups()
    if layout == "hakone":
        m = re.fullmatch(r"(\d+) \d+ (.+?) (\S+) (?:[0-9:]+ ){4}(\S+)", line)
        if m:
            return m.groups()
    if layout == "legacy" and i + 1 < len(lines):
        m = re.fullmatch(r"(\d+) \d+ .+ [A-Z]{3} (?:\S+ ){4}(\S+)", line)
        n = re.match(r"^(.+) \S+・(\S+) \(", lines[i + 1])
        if m and n:
            return m[1], n[1], n[2], m[2]
    if layout == "setagaya":
        # The physical gross column follows the net column in PDF text order.
        m = re.fullmatch(r"(\d+) .+? \d:\d\d:\d\d(\d:\d\d:\d\d)(\S+) \d+ (.+)", line)
        if m:
            return m[1], m[4], m[3], m[2]
    if layout == "nobeoka":
        m = re.match(r"^(\d+) \d+ (.+?) (\S+) (?:[0-9:]+ ){9}([23]:\d\d:\d\d)\b", line)
        if m:
            return m.groups()
    if layout in ("marathon-inline", "marathon-block") and i + 4 < len(lines):
        if not re.match(r"^\d+ \d:", lines[i + 2]):
            return
        if layout == "marathon-inline":
            m = re.match(r"^(\d+) (.+?) (\S+) 0:\d\d:\d\d ", line)
            if m:
                return m[1], m[2], m[3], lines[i + 4]
        else:
            m = re.match(r"^(\d+) (.+?) 0:\d\d:\d\d ", line)
            if m and " (" in lines[i + 1]:
                return (m[1], re.sub(r"\(\d\d\)$", "", m[2]),
                        lines[i + 1].split()[0], lines[i + 4].split(" ")[-1])
    if layout == "nagano" and i + 3 < len(lines):
        m = re.fullmatch(r"\d+ ([23]:\d\d:\d\d)", lines[i + 2])
        if m and line.isdecimal() and "・" in lines[i + 3]:
            return line, lines[i + 1], lines[i + 3].split("・")[-1], m[1]


def _hakodate(text, event, page):
    label = "ハーフ" if event == _HALF else "フル"
    body = _norm(text)
    if (f"{label}男子 【Finish】" not in body or "記 録 ネットタイム" not in body
            or "2026/06/28" not in body):
        return
    # PDF text joins the tail of a division label directly to the next rank.
    pattern = (r"(?:部門名|学連登録|歳以下|歳以上|歳)\s*(\d+) (\d+) "
               r"([^0-9【】]+?) (\S+) ([1-6]:\d\d:\d\d) 【[^】]*】 \d+ " + label + r" ")
    for m in re.finditer(pattern, body):
        rank, bib, name, team, mark = m.groups()
        if (not re.fullmatch(r".+大(?:学|學)?", team) or len(name.split()) < 2
                or not re.fullmatch(_TIME, mark) or _REJECT.search(name + " " + team)):
            continue
        yield dict(name=name, team=team, rank=int(rank), time=mark,
                   locator=f"page/{page}/rank/{rank}/bib/{bib}",
                   rank_scope="overall", variant="regular")


def parse(data, entry):
    """Extract the reviewed layout and selected pages, preserving original locations."""
    require(entry["layout"].startswith("rescan-road-"), "Expected road rescan layout")
    layout = entry["layout"].removeprefix("rescan-road-")
    if layout == "runnet":
        require(entry["pages"] == [], "JSON entries cannot select PDF pages")
        yield from _runnet(data, entry)
        return
    event = entry["event"]
    require(entry["kind"] == "road-pdf" and event in (_HALF, _FULL), "Expected road PDF")
    require(layout == "hakodate" or (layout in _HEADER and _HEADER[layout][0] == event),
            "Incorrect road result layout")
    texts = pdf_text(data, entry["pages"])
    if layout == "hakodate":
        expected = "1_4.pdf" if event == _HALF else "1_6.pdf"
        require(entry["date"] == "2026-06-28" and
                entry["url"] == "http://www.lap.co.jp/img/" + expected,
                "Unexpected Hakodate road partition")
    if layout == "student":
        # This continuous ranking prints the column header on the first page only.
        require(1 in texts and _HEADER[layout][1] in _norm(texts[1]).replace(" ", "")
                and entry["url"] == "https://iuau.jp/ev2023/27mhalf/27mhalf_result.pdf",
                "Missing student championship heading")
    for page, text in texts.items():
        if layout == "hakodate":
            yield from _hakodate(text, event, page)
            continue
        lines = [_norm(s) for s in text.splitlines()]
        if layout == "takanezawa":
            lines = lines[:next((i for i, line in enumerate(lines) if "女子" in line), len(lines))]
        header = "".join(lines[:24] + lines[-6:]).replace(" ", "")
        if layout == "student" and page > 1:
            header = _norm(texts[1]).replace(" ", "")
        if any("女子" in ln and not (layout == "sendai" and re.fullmatch(
                r"女子: \d+人", ln)) for ln in lines) or not all(s in header for s in _HEADER[layout][1:]):
            continue
        for i, line in enumerate(lines):
            fields = _fields(layout, lines, i)
            if not fields or _REJECT.search(line):
                continue
            rank, name, team, mark = fields
            if (not rank.isdecimal() or int(rank) <= 0 or not name or not team
                    or not re.fullmatch(_TIME, mark) or _REJECT.search(name + " " + team)
                    or "大" not in team or not mark.strip("0:")):
                continue
            if len(mark.split(":")) == 2:
                mark = "0:" + mark
            yield dict(name=name, team=team, rank=int(rank), time=mark,
                       locator=f"page/{page}/line/{i + 1}",
                       rank_scope="group" if layout in ("ageo", "asahikawa", "setagaya",
                                                        "osaka-half", "osaka-full", "sendai")
                       else "overall")
