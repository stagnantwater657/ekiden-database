"""Read reviewed men's 2020 road result tables from pinned original bytes."""
import re

from lxml import html

if __package__:
    from .performance_documents import pdf_text, require, sha256
    from .performance_html import _cells, _decode, _lines, _norm, _rows, _text
    from .rescan_road2122 import BAD, CLOCK, FINISH, road_fields
else:
    from performance_documents import pdf_text, require, sha256
    from performance_html import _cells, _decode, _lines, _norm, _rows, _text
    from rescan_road2122 import BAD, CLOCK, FINISH, road_fields

PDF_PATTERNS = {
    "osaka": rf"(\d+) (\d+) (.+?) [A-Z][A-Za-z.' -]* \d{{2}}(?: (.+?))? {CLOCK}(?: {CLOCK} \({CLOCK}\)){{3}} ({FINISH}) \({CLOCK}\)(?: .*)?",
    "corporate": rf"(\d+) (\d+) (.+?) [A-Z][A-Za-z.' -]* (.+?) {CLOCK}(?: {CLOCK} \({CLOCK}\)){{3}} ({FINISH}) \({CLOCK}\)(?: .*)?",
    "biwa": rf"(\d+) (\d+) ({FINISH}) (.+?) ?\(\d{{2}}\) [A-Z][A-Za-z.,' -]* (.+?)・(.+?)(?: (?:NNR|NGR|NCR|PB))*",
    "kanagawa": rf"(\d+) (\d+) (.+?) [ァ-ヿーt]+(?: [ァ-ヿー]+)+?(?: (.*?))? ({FINISH})",
    "takanezawa": rf"(\d+) (\d+) (.+?) [ァ-ヿー]+(?: [ァ-ヿー]+)+? (.*?) (\S+(?:都|道|府|県)) ({FINISH})(?: 大会新)?",
    "tokyo": rf"(\d+) (\d+) .+? (?:[A-Z]{{3}})(?: {CLOCK}){{9}} ({FINISH})(?: [A-Z]+)?",
}
HEADINGS = {
    "osaka": "日本陸連登録の部男子",
    "hakone": "男子ハーフマラソン",
    "fukuoka": "40km記録トップ差備考",
    "corporate": "MenHalfMarathon",
    "hofu": "男子マラソン",
    "tokyo": "MENEliteマラソン(MARATHON)",
    "biwa": "男子マラソン(MARATHON)",
    "kanagawa": "ハーフ陸連登録の部大学男子",
    "takanezawa": "【ハーフマラソン男子】",
}
PINS = {
    '316b2b5cce6f689e4aadcf8b1632577e234d572a0da265a7721e4debe0c0c5bb': ('osaka', (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29)),
    'b564e7fb97a77d48cb2d24fb6e07823a61242154399659669e7908ec002e8662': ('marugame', ()),
    'b6f7ce57141f3dd3d284af5c0da2d22bdddbabf32ba9427fe63ba468e693707d': ('hakone', (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22)),
    'f2e51045134bacc3ae30d88ccba0eebb7487689fdd9226519b7d85ac4e9c8ffd': ('fukuoka', (3, 4, 5, 6)),
    'c498c44decf9459bf055c50d6768a1619a8a7d2c3b5c816b8af0f4ebe8efd558': ('corporate', (1, 2, 3, 4, 5)),
    '59e0801f89db401a0fbdec3e23ebd833c8d42e9950fc77b18f8cd30b1876ac3f': ('hofu', (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16)),
    '64f0311363cf52509a4ab2ffc3c24984f300bda33455644b1f4a24221ad584ac': ('tokyo', (1,)),
    'e7cfff863c423b12816409e4e23f0e3306fe54d4a2a467e1cd4362a59ff9c90d': ('beppu', ()),
    'e034b08158e7f1028986026f78c0b85fe652e5e32696a2ad5b053f4078a9f098': ('beppu', ()),
    'dea322cf3b28fbe2cca42c78bf063bc249c111b54e3ad53ad7502a742e7204ce': ('beppu', ()),
    '53d00a53e30515483b687cc660ee2ac4b9e91f4716925609b5efa1774f150492': ('beppu', ()),
    'c6f526dfde23667a41b7974c04a1da32a64b3d38b6eb1162a7f5bbcd82ba177e': ('beppu', ()),
    '5ab07ec0cd72afba84dd9ad347250fa3abb5163ecc8ee8e656e8e8a95e6dabe8': ('beppu', ()),
    '875d5a3f72f551572a6ef6090d511b707a825e275230059a6693ff59a215eaec': ('beppu', ()),
    '85637201810a6e67fe1326280681004dee60baaa709efb08ec6696566be5dbd6': ('beppu', ()),
    '5de01b0330a0d4f36b2c6ff27f7a54b92223e058ef559b4a68f6479a42da8b8c': ('beppu', ()),
    '32654aef8ad0937a230b3b6825501e93d704eb903a569a666bc5abbb2f89c21b': ('beppu', ()),
    'b12e2270a492e9232c4699e2433fe3a586cf866d03a653fb9e5970ed942d5431': ('biwa', (3, 4, 5, 6, 7, 8, 9)),
    'b8bb2603fe8fef3631d8aac3fd2772fa18a9c4697842a289d7e5e15df30975ef': ('kanagawa', (1, 2, 3, 4, 5, 6, 7)),
    '4db233bc732287a9d46d0bf3d21693d1b5c7265fa20c766569d7f0ead032cbe5': ('osaka', (1, 2, 3, 4, 5, 6, 7)),
    'd31eba4a0b03d489300a07cfa7bbe2e3e955b86950ab78b905de40770e56dc3e': ('takanezawa', (1,)),
}


def pdf_fields(layout, lines, i):
    line = lines[i]
    if not line[:1].isdigit() or BAD.search(line):
        return
    if layout == "hofu":
        head = re.fullmatch(rf"(\d+) (.+?)(?: {CLOCK}){{8}}", line)
        if not head or i + 4 >= len(lines):
            return
        team = re.fullmatch(r"(.+?) \(\d{1,2}:\d{2}\).*", lines[i + 1])
        bib = re.fullmatch(rf"(\d+) {CLOCK}", lines[i + 2])
        finish = re.fullmatch(rf".+? ({FINISH})(?: .*)?", lines[i + 4])
        if team and bib and finish and not BAD.search(lines[i + 4]):
            return head[1], head[2], team[1], finish[1], bib[1]
        return
    if layout in {"hakone", "fukuoka"}:
        result = road_fields(lines, i, layout, {})
        if result:
            return (*result, None)
        return
    match = re.fullmatch(PDF_PATTERNS[layout], line)
    if not match:
        return
    if layout == "biwa":
        rank, bib, mark, name, _, team = match.groups()
    elif layout == "takanezawa":
        rank, bib, name, team, _, mark = match.groups()
    elif layout == "tokyo":
        if i + 1 == len(lines):
            return
        affiliation = re.match(r"^(.+?) \S+・(\S+) \(", lines[i + 1])
        rank, bib, mark = match.groups()
        name, team = affiliation.groups() if affiliation else ("", "")
    else:
        rank, bib, name, team, mark = match.groups()
        if layout == "osaka" and team:
            team = team.rsplit("・", 1)[-1]
    return rank, name, team, mark, bib


def finish_rows(data, entry, layout, pages):
    if layout in HEADINGS:
        for page, text in pdf_text(data, pages).items():
            positions = [(i, _norm(line)) for i, line in enumerate(text.splitlines(), 1) if _norm(line)]
            lines = [line for _, line in positions]
            require(HEADINGS[layout] in "".join(lines).replace(" ", ""), f"Missing men's result header at page {page}")
            if layout == "takanezawa":
                lines = lines[:lines.index("【ハーフマラソン 女子】")]
            for i in range(len(lines)):
                fields = pdf_fields(layout, lines, i)
                if fields:
                    yield f"page/{page}/line/{positions[i][0]}", fields
        return
    doc = html.fromstring(_decode(data))
    tables = doc.xpath("//table")
    if layout == "marugame":
        require(len(tables) == 80 and doc.xpath("//h1[text()='男子 ハーフマラソン 決勝']"), "Unexpected Marugame results")
        for i, row in enumerate(_rows(tables[1]), 1):
            cols = [_lines(cell) for cell in _cells(row)]
            require(len(cols) == 6, f"Unexpected Marugame row {i}")
            rank, bib, name, team, mark, note = cols
            if rank and rank[0].isdecimal() and bib and bib[0].isdecimal() and mark and not BAD.search(" ".join(note)):
                time = mark[0] if mark[0].count(":") == 2 else "0:" + mark[0]
                yield f"table/2/row/{i}", (rank[0], name[0], team[1] if len(team) > 1 else "", time, bib[0])
        return
    require(layout == "beppu" and len(tables) == 1 and "男子" in doc.findtext(".//title"), "Unexpected Beppu men's result table")
    for i, row in enumerate(_rows(tables[0])[1:], 2):
        cells = [_text(cell) for cell in _cells(row)]
        require(len(cells) == 16 and cells[0].isdecimal() and cells[1].isdecimal(), f"Unexpected Beppu row {i}")
        rank, bib, name, _, team, _, mark = cells[:7]
        require(re.fullmatch(FINISH, mark), f"Unexpected Beppu finish at row {i}")
        yield f"table/1/row/{i}", (rank, name, team, mark, bib)


def audited_rows(data, entry):
    digest = sha256(data)
    layout = entry["layout"].removeprefix("rescan-road-2020-")
    require(entry["sha256"] == digest and digest in PINS and PINS[digest] == (layout, tuple(entry["pages"])),
            "Unsupported 2020 road source or partition")
    yield from finish_rows(data, entry, layout, entry["pages"])


def parse(data, entry):
    layout = entry["layout"].removeprefix("rescan-road-2020-")
    scope = "group" if layout in {"osaka", "kanagawa"} else "overall"
    for locator, (rank, name, team, mark, _) in audited_rows(data, entry):
        team = _norm(team or "").lstrip("*").strip()
        if (not name or not team or not re.fullmatch(r"(?:0:[0-5]\d:[0-5]\d|" + FINISH + r")", mark)
                or BAD.search(name + " " + team) or re.search(r"[?\ufffd\ue000-\uf8ff]", name + team)):
            continue
        yield dict(locator=locator, name=_norm(name), team=team, rank=int(rank),
                   rank_scope=scope, time=mark, round="final")
