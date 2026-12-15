"""Extract men's distance finishes from reviewed track PDF page layouts.

Line numbers count nonempty, whitespace-normalized PDF text lines. Never
infer a missing heat from the relative positions of single-column remnants.
"""
import re
import unicodedata

_MARK = r"(?<!\d)\d{2}:[0-5]\d\.\d{1,2}(?!\d)"
_PACER = r"(?i:(?<![a-z])(?:PM|PACE(?:MAKER|R))(?![a-z])|ペースメーカー|ペースメイカー|ペーサー|配速員)"
_VOID = _PACER + r"|" + r"(?i:(?<![a-z])(?:DNS|DNF|DQ|DSQ|NM|OPN?|NT|DNQ|OTL)(?![a-z])|欠場|棄権|失格|参考|非公認|途中退場)"
_HEADING = re.compile(
    r"^(?:NCG|一般)?(?:男子(?:オープン|一般・大学・高校)?|M-|NCH Men's|MEN(?: GP)?)"
    r" *(\d+)M(?:etres)?(?:[A-Z](?=$| ))?(?=$|[ (])", re.I
)


def _row(loc, name, team, time, rank=None, heat=None, **fields):
    name = re.sub(r"\([^()]*\)", "", name).strip()
    return dict(locator=loc, name=name, team=team.strip(), time=time,
                rank=int(rank) if rank else None, heat=int(heat) if heat else None, **fields)


def _names(items):
    parts = items.split()
    if len(parts) < 2:
        return "", ""
    tagged = re.fullmatch(r"(.+?\([^()]+\)(?:\([^()]+\))*) (.+)", items)
    if tagged:
        return tagged.groups()
    split = min(2, len(parts) - 1)
    return " ".join(parts[:split]), " ".join(parts[split:])


def _columns(lines, event, base, continuation):
    title = _HEADING.match(lines[0])
    if not title or title[1] + "m" != event:
        return
    fields = dict(variant="NCG" if lines[0].startswith("NCG") else "regular")
    heats = re.findall(r"\((\d+)組\)", lines[0])
    width = None
    summary = False
    reading = continuation
    for j, line in enumerate(lines[1:], 2):
        if _HEADING.match(line) or re.match(r"^(?:女子|男子|男女混合|WOMEN|MEN |W-)", line):
            return
        if line.startswith(("タイムレース上位", "ラップ表", "タイムレース総合")):
            break
        if "タイムレース" in line:
            fields["round"] = "timed-final"
        elif line.startswith("Round1"):
            fields["round"] = "heat"
        elif re.match(r"^(?:決 *勝|Final)\b", line):
            fields["round"] = "final"
        if re.match(r"^(?:\d+組|Heat\d+)(?: |$)", line):
            heats = re.findall(r"(\d+)組|Heat(\d+)", line)
            heats = [a or b for a, b in heats]
        if "順位 ORD ナンバー 氏名 所属 記録" in line or "Place ORD BIB Name Team Result" in line:
            reading = True
            width = line.count("ORD")
            summary = line.count("順位") > width
            continue
        if not reading:
            continue
        marks = list(re.finditer(_MARK, line))
        if not marks or len(marks) > 2 or (width and len(marks) > width and not summary):
            continue
        offset = 0
        for slot, mark in enumerate(marks[:width], 1):
            before = line[offset:mark.start()]
            offset = mark.end()
            # A void in the preceding column must not suppress this finish.
            # Open entries with OP before their order have no ranked place.
            # A PM attached to this name disappears when parentheses are stripped.
            # A suffix belonging to a finished left column precedes the next rank.
            if re.search(_PACER, before) and (slot == 1 or not re.match(
                    r"\d+ \d+ [0-9-]+ *[^\d ]", re.split(_PACER, before)[-1].strip())):
                continue
            text = re.split(_VOID, before)[-1].strip()
            note = re.split(r"(?<!\S)\d+ +\d+ ", line[offset:], maxsplit=1)[0]
            # A leading OP belongs to this row even when numeric cells fuse.
            # With two columns, refuse ambiguous unranked fragments as well.
            if (re.search(_VOID, note) or (slot == 1 and re.match(_VOID, before.lstrip()))
                    or (re.search(r"(?i)\bOPN?(?![a-z])", before) and not re.match(r"\d+ \d+ [0-9-]+ *[^\d ]", text))):
                continue
            g = re.search(r"(?:^| )(\d+) (\d+) ([0-9-]+) *([^\d ].*)$", text)
            if g:
                rank, _, bib, items = g.groups()
                meta = dict(bib=bib)
            else:
                # Adjacent numeric cells can collapse during PDF extraction.
                # Preserve the unambiguous identity and mark, not guessed digits.
                short = re.fullmatch(r"\d+(?: \d+)? ([^\d ].*)", text)
                if not short or summary:
                    continue
                rank, meta, items = None, {}, short[1]
            if "・" in items and re.match(r"^\S+ \S+ [^・ ]+ ?[^・ ]*・", items):
                name, team = " ".join(items.split()[:2]), items.split("・", 1)[1]
            else:
                name, team = _names(items)
            heat = heats[slot - 1] if len(heats) == width == len(marks) else None
            loc = f"{base}/{j}/slot/{slot}"
            yield _row(loc, name, team, mark[0], rank, heat, **meta, **fields)


def _brackets(lines, base, *, numbered=False, previous=None):
    heat = previous
    for idx, line in enumerate(lines):
        if re.search("総合|男女混合|女子|非公認", line) or (idx and _HEADING.match(line)):
            break
        group = re.match(r"【? *(\d+)組】", line)
        if group:
            heat = group[1]
        if not re.match(r"^\d+ *\[ *\d+\]", line):
            continue
        text = line
        for part in lines[idx + 1:idx + 3]:
            if re.search(_MARK + "|" + _VOID, text) or "[" in part or "【" in part:
                break
            text += " " + part
        g = re.match(r"^(\d+) *\[ *\d+\] *(.+?) *\(([^()]+)\) *(" + _MARK + ")", text)
        if g and not re.search(_VOID, text):
            rank, name, team, time = g.groups()
            if numbered:
                m = re.fullmatch(r"(\d{3}) *([^0-9]+?) +[1-4]", name)
                if m and heat and "大学・" in team:
                    yield _row(f"{base}/{idx+1}", m[2], team.rsplit("・", 1)[0], time,
                               rank, heat, bib=m[1], rank_scope="group", round="timed-final")
                continue
            name = re.sub(r"[MDB]?\d+$", "", name).strip()
            name = re.sub(r"^[a-zA-Z. -]+ +(?=[^A-Za-z])", "", name)
            yield _row(f"{base}/{idx+1}", name, team.rsplit("・", 1)[0], time, rank, heat)


def _paired(lines, event, base, layout, active):
    heat = None
    if not any("順位 ORD ナンバー 氏 名 所 属 記録" in t or "Place Ord Bib" in t for t in lines):
        return
    seen_group = False
    overall = False
    for idx, line in enumerate(lines[:-1]):
        title = _HEADING.match(line)
        if title:
            heat = None
            active = title[1] + "m" == event
        if re.match(r"^(?:女子|男女混合|WOMEN|W-|総合)", line):
            active = False
        if line.startswith("タイムレース総合") or line == "FINAL":
            if seen_group:
                break
            overall = True
        if not active:
            continue
        group = re.match(r"^(?:Heat (\d+)|(\d+)組)(?: |$)", line)
        if group:
            heat = group[1] or group[2]
            seen_group = True
        nxt = lines[idx + 1]
        g = re.match(r"^(\d+) (\d+) (\d+) *([^\d ].*)$", line)
        if g and re.search(_MARK, line):
            head, sep, nxt = line.partition(") ")
            if not sep:
                continue
            g = re.match(r"^(\d+) (\d+) (\d+) (.+)$", head + ")")
        times = list(re.finditer(_MARK, nxt))
        if not g or len(times) != 1 or re.search(_VOID, line + " " + nxt) or re.match(r"^\d+ \d+ ", nxt):
            continue
        rank, _, bib, name = g.groups()
        txt = nxt[:times[0].start()].strip()
        if layout == "track-regional":
            if "・" not in txt:
                continue
            team = txt.split("・", 1)[1]
        elif layout == "track-gp":
            native = re.match(r"^(.+?)\(\d+\) (.+?) *・[A-Z]{3}$", txt)
            if not native:
                continue
            name, team = native.groups()
        else:
            tags = txt.rsplit("・", 1)[0].split()
            if len(tags) < 2:
                continue
            team = " ".join(tags[-2:]) if len(tags[-1]) == 1 else tags[-1]
            if re.fullmatch(r"[ァ-ヿー ]+", name):
                reading = " ".join(tags[:-1])
                if reading.startswith(name):
                    name = reading
        meta = dict(rank_scope="overall") if overall else {}
        yield _row(f"{base}/{idx+1}", name, team, times[0][0], rank, heat, bib=bib, **meta)


def _seed(lines, event, base):
    # Result titles may be footers. Do not assume the first header
    # applies to every row on a mixed page.
    titles = [t for t in lines if "リザルト" in t]
    if (len(titles) != 1 or not re.fullmatch("男子" + event + "[A-Z]? リザルト", titles[0])
            or any(re.search("女子|男女混合", t) for t in lines)):
        return
    if not any("資格記録 自己記録 順位" in t for t in lines):
        return
    for j, line in enumerate(lines, 1):
        # Ignore both qualification and personal-best columns before place.
        line = re.sub(r"(\) \d\d)\.(\d\d\.\d\d)", r"\1:\2", line)
        g = re.match(r"^\d+ \d+ (.+?) *\( (.+?) \) .*?\b(\d+) \) (" + _MARK + ")", line)
        if g and not re.search(_VOID, line):
            name, team, rank, time = g.groups()
            yield _row(f"{base}/{j}", name, team.rsplit(" ", 1)[0], time, rank)


def _by_event(lines, event, base):
    if "性別 種目 組 レーン 順位 選手名 所属 記録" not in lines:
        return
    for j, line in enumerate(lines, 1):
        g = re.fullmatch("男子 " + event + r" (\d+) \d+ (\d+) (.+) (" + _MARK + ")", line)
        if g and not re.search(_VOID, line):
            yield _row(f"{base}/{j}", *_names(g[3]), g[4], g[2], g[1])


_REGION = (
    "北海道|青森|岩手|宮城|秋田|山形|福島|茨城|栃木|群馬|埼玉|千葉|東京|神奈川|新潟|富山|石川|福井|"
    "山梨|長野|岐阜|静岡|愛知|三重|滋賀|京都|大阪|兵庫|奈良|和歌山|鳥取|島根|岡山|広島|山口|徳島|"
    "香川|愛媛|高知|福岡|佐賀|長崎|熊本|大分|宮崎|鹿児島|沖縄|(?<![A-Za-z])[A-Z]{3}(?![A-Za-z])"
)


def _quotes(lines, event, base):
    """Multiple finishers per line, with names often wrapped to the next line."""
    if not any("(男子・決勝)" in t for t in lines) or not any("位 氏名 所属 記録" in t for t in lines):
        return
    pending = None
    heat = None
    for j, line in enumerate(lines, 1):
        header = re.match(r"^(?:\d+/\d+ )?(\d+m\w*) (.*)$", line)
        if header:
            pending = "" if header[1] == event else None
            line = header[2]
        if "女子" in line:
            return
        if pending is None:
            continue
        offset = 0
        for slot, mark in enumerate(re.finditer(r"""(\d\d)'([0-5]\d)"(\d\d)""", line), 1):
            info = (pending + " " + line[offset:mark.start()]).strip()
            pending = ""
            offset = mark.end()
            info = re.sub(r"^(?:(?:JCS|\[[A-Z]+\]) *)+", "", info)
            g = re.fullmatch(r"(?:(\d+) )?(\d+) (.{3,}?) *(?:" + _REGION + r") +(.+)", info)
            note = re.split(r"(?<!\S)\d+ ", line[offset:], maxsplit=1)[0]
            if g and not re.search(_VOID, info + " " + note):
                heat = g[1] or heat
                time = f"{mark[1]}:{mark[2]}.{mark[3]}"
                yield _row(f"{base}/{j}/slot/{slot}", g[3], g[4], time, g[2], heat)
        pending = (pending + " " + line[offset:]).strip()


def _rankless(lines, base):
    heat = None
    for j, line in enumerate(lines, 1):
        if g := re.fullmatch(r"(\d+)組", line):
            heat = g[1]
        g = re.fullmatch(r"(\S+ \S+) (\S+) [^:]+ (" + _MARK + ")", line)
        if heat and g and not re.search(_VOID, line):
            yield _row(f"{base}/{j}", g[1], g[2], g[3], heat=heat)


def parse(texts: dict[int, str], *, layout: str, event: str, pages: list[int]):
    """Parse only explicitly approved pages. No network or file access."""
    if event not in ("5000m", "10000m") or pages != sorted(set(pages)):
        raise ValueError("Invalid track event or page sequence")
    if not pages or any(type(p) is not int or p < 1 or p not in texts for p in pages):
        raise ValueError("Missing or invalid reviewed track pages")
    if layout == "track-rankless":
        body = unicodedata.normalize("NFKC", "\n".join(texts[p] for p in pages))
        sections = re.findall(r"競技結果 (.+?) 決勝", body)
        if set(sections) != {"男子 " + event} or "女子" in body:
            return
    active = False
    previous = None
    for page in pages:
        lines = [" ".join(unicodedata.normalize("NFKC", t).split())
                 for t in texts[page].splitlines() if t.strip()]
        if not lines:
            continue
        base = f"page/{page}/line"
        if previous != page - 1:
            active = False
        previous = page
        if layout == "track-columns":
            rows = _columns(lines, event, base, active)
        elif layout == "track-numbered-four":
            if event != "10000m" or pages != [1, 2]:
                raise ValueError("Expected the two-page men's four-group 10000m result")
            if page == 1:
                if not re.fullmatch(r"男子 10000m 決勝\(4組\) 競技結果", lines[0]):
                    raise ValueError("Wrong numbered final")
                last_group = None
            rows = _brackets(lines, base, numbered=True, previous=last_group)
            groups = [m[1] for t in lines if (m := re.match(r"【? *(\d+)組】", t))]
            last_group = groups[-1] if groups else last_group
        elif layout == "track-bracket":
            if lines[0].startswith(("男子", "女子")):
                active = lines[0].startswith("男子 " + event + " ")
            rows = _brackets(lines, base) if active else ()
        elif layout in ("track-paired", "track-gp", "track-regional"):
            rows = _paired(lines, event, base, layout, active)
        elif layout == "track-quotes":
            rows = _quotes(lines, event, base)
        elif layout == "track-rankless":
            rows = _rankless(lines, base)
        elif layout == "track-seed":
            rows = _seed(lines, event, base)
        elif layout == "track-by-event":
            rows = _by_event(lines, event, base)
        else:
            raise ValueError("Unsupported track layout")
        for row in rows:
            minutes = int(row["time"][:2])
            low, high = (12, 27) if event == "5000m" else (26, 54)
            if row["name"] and row["team"] and low <= minutes <= high:
                yield row
        if layout == "track-columns":
            active = bool(_HEADING.match(lines[0]) and _HEADING.match(lines[0])[1] + "m" == event
                          and (active or any(" ORD " in t for t in lines)))
        else:
            for t in lines:
                if t.startswith(("女子", "WOMEN", "W-", "男女混合")):
                    active = False
                elif title := _HEADING.match(t):
                    active = title[1] + "m" == event
