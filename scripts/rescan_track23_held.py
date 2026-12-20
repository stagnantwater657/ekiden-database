import hashlib
import re
if __package__:
    from .rescan_track import _norm, _row, _text, _FLAG, _TIME
else:
    from rescan_track import _norm, _row, _text, _FLAG, _TIME

_SIDES = {
    "kanaguri5000": ([3,4,5], "kanaguri"),
    "kanaguri10000": ([6], "kanaguri"),
    "hyogo10000": ([1,8], "hyogo"),
    "hyogo5000": ([57], "hyogo"),
    "kokushikan5000": ([7], "kokushikan"),
    "kokushikan10000": ([8], "kokushikan"),
    "kokushikan2-5000": (list(range(9,21)), "kokushikan2"),
    "kokushikan2-10000": ([21], "kokushikan2"),
    "nishi10000": ([24], "nishi"),
    "nishi5000": ([23], "nishi"),
    "hokushin10000": ([29], "hokushin"),
    "hokushin5000": ([24,25], "hokushin"),
    "jaaf10000": ([4], "jaaf"),
    "gold5000": ([1,2,3], "gold"),
    "gold10000": ([1], "gold"),
}

def held_rows(doc, entry, division):
    pages, family = _SIDES[division]
    if pages != entry["pages"] or not division.endswith(entry["event"][:-1]):
        raise ValueError("Unexpected track result scope")
    for pg in pages:
        page = doc[pg-1]
        try:
            lines = [_norm(line) for line in _text(page)[0].splitlines()]
        finally:
            page.close()
        if family == "gold":
            yield from _gold_rows(lines, pg, entry["event"])
            continue
        if family == "kokushikan2":
            heading = [re.fullmatch(r"\(男子"+entry["event"]+r"(\d+)組\)", line) for line in lines]
            groups = [int(m[1]) for m in heading if m]
            if groups != [pg-8 if pg <= 20 else 1]:
                raise ValueError("Unexpected Kokushikan 2023 heat footer")
        matches = []
        heat = None
        for i, line in enumerate(lines, 1):
            if family == "kokushikan" and line.startswith("ナンバー 氏 名"):
                heat = (heat or 0) + 1
            nxt = lines[i] if i < len(lines) else ""
            if family in ("hyogo", "kanaguri", "nishi"):
                hd = re.match(r"(?:Heat (\d+)$|(\d+)組 順位 ORD)", line)
                if hd:
                    heat = int(hd[1] or hd[2])
                if re.search(r"タイムレース総合|Finals (?:Summary|総合)", line):
                    break
                m = re.fullmatch(r"(\d+) \d+ (\d+) (.+?)(?: *\(\d+\))?", line)
                if m and not _FLAG.search(line+" "+nxt):
                    if family == "nishi":
                        x = re.fullmatch(r".+?\(\d{2}\)\([A-Z]{3}\) (.+?) ("+_TIME+r")(?: .*)?", nxt)
                    else:
                        x = re.fullmatch(r"(?:[A-Za-z .'\-]+|[ァ-ヿー]+ [ァ-ヿー]+) (.*?[^A-Za-z ]) *・[^:]*? ("+_TIME+r")(?: .*)?", nxt)
                    if x:
                        matches.append((m[3], x[1], x[2], m[1], heat, m[2], i+1))
            elif family == "hokushin":
                m = re.fullmatch(r"(\d+) (\d+) (.+?) (?:\(\s*\d+\s*\) )?(\S+) (\d+) \d+ (\d+) ("+_TIME+r")(?: .*)?", line)
                if m and not _FLAG.search(line):
                    matches.append((m[3],m[4],m[7],m[6],int(m[5]),m[2],i))
            elif family == "kokushikan":
                if entry["event"] == "10000m" and line.startswith(tuple(str(x) for x in range(1,10))) and re.search(r" \d\d$", line):
                    line += " " + nxt
                m = re.fullmatch(r"(\d+) (.+?) (\S+) \S+ (\d\d) 分 *(\d\d) *秒 *(\d\d) *(\d+) *着", line)
                if m:
                    heat = 2 if entry["event"] == "5000m" else heat
                    matches.append((m[2], m[3], f"{m[4]}:{m[5]}.{m[6]}", m[7], heat, m[1], i))
            elif family == "kokushikan2":
                m = re.fullmatch(r"(\d+) *着 (\d+) (.+?) (\S+) \S+ (\d\d) 分 (\d\d) 秒 (\d\d)", line)
                if m:
                    matches.append((m[3],m[4],f"{m[5]}:{m[6]}.{m[7]}",m[1],groups[0],m[2],i))
            elif family == "jaaf":
                m = re.fullmatch(r"(\d+) \d+ (\d+) (.+?)\(\d{2}\) (.+?) ("+_TIME+r")(?: .*)?", line)
                if m and not _FLAG.search(line):
                    matches.append((m[3],m[4],m[5],m[1],None,m[2],i))
        found = set()
        for name, team, time, rank, heat, bib, line in matches:
            if (heat, bib) in found:
                raise ValueError("Track result repeats a bib on one page")
            found.add((heat, bib))
            yield _row(name, team, time, rank, heat, f"page/{pg}/line/{line}", bib=bib)



def _gold_rows(lines, page, event):
    if len(lines) < 6 or "(男子・決勝)" not in lines[1] or "位 氏名 所属 記録" not in lines[2]:
        raise ValueError("Unexpected Golden Games men's report")
    region = ("北海道|青森|岩手|宮城|秋田|山形|福島|茨城|栃木|群馬|埼玉|千葉|東京|神奈川|新潟|"
              "富山|石川|福井|山梨|長野|岐阜|静岡|愛知|三重|滋賀|京都|大阪|兵庫|奈良|和歌山|"
              "鳥取|島根|岡山|広島|山口|徳島|香川|愛媛|高知|福岡|佐賀|長崎|熊本|大分|宮崎|鹿児島|沖縄|学連|KEN")
    groups = {}
    current_event, heat = None, None
    for line in lines[3:]:
        head = re.match(r"(?:5/04 )?(?:(\d{4,5}m) )?([A-J]) (?=\d+\b)", line)
        if head:
            current_event = head[1] or current_event
            heat = head[2]
            line = line[head.end():]
        if current_event == event and heat:
            groups.setdefault(heat, []).append(line)
    pattern = re.compile(r"""(?<!\S)(\d+) ([^\d():'"]{1,40}?)\(([1-9])\) *"""
                         r"(?:"+region+r""") +([^\d():'"]{1,22}?) +(\d+)'([0-5]\d)"(\d\d)""")
    for heat, text in groups.items():
        joined = "\n".join(text).replace("\n", " ")
        found = set()
        for match in pattern.finditer(joined):
            rank, name, _grade, team, minutes, seconds, hundredths = match.groups()
            if rank in found:
                raise ValueError("Repeated rank in Golden Games group")
            found.add(rank)
            if '大' in team and not _FLAG.search(name + team):
                yield _row(name, team, f"{minutes}:{seconds}.{hundredths}", rank,
                           ord(heat)-ord("A")+1, f"page/{page}/group/{heat}/rank/{rank}")

def parse(data, entry):
    import pypdfium2 as pdf

    if not data.startswith(b"%PDF-") or hashlib.sha256(data).hexdigest() != entry["sha256"]:
        raise ValueError("Unreviewed track supplement snapshot")
    revision = entry["layout"].removeprefix("rescan-track-held23-")
    if revision not in _SIDES:
        raise ValueError("Unknown supplement layout")
    with pdf.PdfDocument(data) as doc:
        for row in held_rows(doc, entry, revision):
            minute = int(row["time"][:2])
            minimum, maximum = (12, 25) if entry["event"] == "5000m" else (26, 54)
            if minimum <= minute < maximum and not _FLAG.search(row["name"] + row["team"]):
                yield row
