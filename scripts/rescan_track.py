"""Re-read men's 5000/10000 metre result sheets from pinned PDF partitions.

Row locators identify the printed page, column and text line. Distinct layouts
are selected by the reviewed catalogue, never by an athlete or a target mark.
"""
import hashlib
import re
import unicodedata

_FLAG = re.compile(r"失格|棄権|欠場|参考|非公認|ペース|[?□�]|(?:^|[^A-Z])(?:OPN?|PM|DQ|DNS|DNF|DQP|FS|PACE)(?:[^A-Z]|$)")
_TIME = r"\d\d:[0-5]\d\.\d{1,2}"


def _norm(text):
    return " ".join(unicodedata.normalize("NFKC", text).split())


def _clean(name):
    return re.sub(r" *\((?:大学|高校|中学)?[A-Z]?\d{1,2}(?:年生?)?\)$", "", name).strip()


def _row(name, school, time, rank, heat, locator, *, bib=None, variant="regular"):
    result = dict(name=_clean(name), team=school.strip(), time=time,
                  locator=locator, rank=int(rank), variant=variant, heat=heat,
                  rank_scope="group" if heat else "overall",
                  round="timed-final" if heat else "final")
    if "/group/" in locator:
        result.update(rank_scope="group", round="timed-final")
    if bib:
        result["bib"] = str(bib)
    return result


def _text(page, split=False, align=False):
    text = page.get_textpage()
    try:
        full = text.get_text_bounded()
        if not split:
            return full, [full]
        cut = page.get_width() / 2
        if align:
            matches = text.search("順位")
            starts = []
            while hit := matches.get_next():
                x = text.get_charbox(hit[0])[0]
                if x > cut * .78:
                    starts.append(x)
            if starts:
                cut = min(starts) - 2
        return full, [text.get_text_bounded(right=cut), text.get_text_bounded(left=cut)]
    finally:
        text.close()


def _nssu_aligned_2023(page, full):
    # Several 2023 results place heat 2 to the left of the paper midpoint.
    # Its printed table heading gives the physical boundary.
    text = page.get_textpage()
    try:
        search = text.search("Place ORD")
        starts = []
        while hit := search.get_next():
            starts.append(text.get_charbox(hit[0])[0])
        if len(starts) == 2 and starts[1] > starts[0]:
            cut = starts[1] - 3
            return [text.get_text_bounded(right=cut), text.get_text_bounded(left=cut)]
        return [full]
    finally:
        text.close()


def _setagaya_2023(full, page, event):
    # Headers are painted after result rows. Bind one heat for the whole page.
    lines = full.splitlines()
    heats = [match[1] for raw in lines[-4:]
             if (match := re.fullmatch(r"\d+ 男子" + event + r" (\d+)組", _norm(raw)))]
    header = "順位 ナンバー 氏名 所属 登録陸協 時間"
    if len(heats) != 1 or not lines or _norm(lines[0]) != header:
        return
    for i, raw in enumerate(lines[1:], 2):
        m = re.fullmatch(r"(\d+) (\d+) ([^\s]+\u3000[^\s]+) ([^\s]+) "
                         r"(?:北海道|東京都|\S+府|\S+県|学連) (" + _TIME + r")", raw.strip())
        if m and not _FLAG.search(raw):
            yield _row(_norm(m[3]), _norm(m[4]), m[5], m[1], int(heats[0]),
                       f"page/{page}/line/{i}", bib=m[2])


def _march_2023(lines, page, event):
    if event != "10000m" or len(lines) < 2:
        return
    heat = re.fullmatch(r"(\d+)組競技結果 \d+時\d+分 印字", lines[0])
    if not heat or lines[1] != "順位 ゼッケン 氏名 学年 所属 陸協 記録 備考":
        return
    for i, s in enumerate(lines[2:], 3):
        m = re.fullmatch(r"(\d+) ([A-Z]\d+) (\S+ \S+) [1-4] (\S+大学) \S+ ("
                         + _TIME + r")(?: .*)?", s)
        if m and not _FLAG.search(s):
            yield _row(m[3], m[4], m[5], m[1], int(heat[1]), f"page/{page}/line/{i}", bib=m[2])


def _nssu(full, columns, page, event, single, digest):
    if not full.strip():
        return
    title = _norm(full.splitlines()[0])
    variant = "NCG" if title.startswith("NCG") else "regular"
    heats = re.findall(r"Heat *(\d+)", full)
    # The 317th meet omitted the event heading on 15 pages. Its official
    # programme (cid=40, fpart=2, page 5) lists only 30 men's 5000m
    # heats for November 10 before the separate NCG final.
    dated = (digest == "ba5e6415bf4fb8674312416645b8ec4966b2271d15f623daf8d9e8256c0685a0"
             and event == "5000m" and 1 <= page <= 15 and not single
             and "2024年11月10日" in full and "大会コード:24635406" in _norm(full)
             and heats == [str(2 * page - 1), str(2 * page)])
    if not dated and title not in ("男子" + event, "NCG男子" + event):
        return
    if single:
        if heats or variant != "NCG" or "Final" not in full:
            return
    elif not 1 <= len(heats) <= 2 or len(set(heats)) != len(heats):
        return
    for col, text in enumerate(columns if len(heats) == 2 else [full], 1):
        marks = re.findall(r"Heat *(\d+)", text)
        if (not single and marks != [heats[col-1]]) or "Place ORD BIB Name Team Result Remark" not in _norm(text):
            continue
        for i, raw in enumerate(text.splitlines(), 1):
            line = _norm(raw)
            m = re.fullmatch(r"(\d+) \d+ (\d+) (.+?) ([^ :]+) (" + _TIME + r")(?: .*)?", line)
            if not m or _FLAG.search(line):
                continue
            yield _row(m[3], m[4], m[5], m[1], None if single else int(marks[0]),
                       f"page/{page}/column/{col}/line/{i}", bib=m[2], variant=variant)


def _split_rank(page, lines):
    # In this Waseda layout the PDF text layer sometimes joins rank and ORD.
    # Confirm every cell against both physical columns before adding a space.
    text = page.get_textpage()
    try:
        ranks = [_norm(s) for s in text.get_text_bounded(right=59).splitlines() if _norm(s).isdigit()]
        records = [_norm(s) for s in text.get_text_bounded(left=59).splitlines()
                   if re.match(r"^\d+ \d+ ", _norm(s)) and re.search(_TIME, _norm(s))]
    finally:
        text.close()
    if len(ranks) != len(records):
        return
    for i, line in enumerate(lines):
        for a, b in zip(ranks, records):
            if line == a + b:
                lines[i] = a + " " + b


def _columns(full, columns, page, event, heat):
    if full.startswith("No.1") and event == "5000m":
        rows = [_norm(s) for s in full.splitlines()]
        for i, line in enumerate(rows):
            if line.startswith("5000m ") and i and "男子" in rows[i-1]:
                for slot, m in enumerate(re.finditer(r"(\d+) (\D+?) (?:M)?\d+ (\S+) (\d+:\d\d\.\d\d)", rows[i-1]), 1):
                    yield _row(m[2], m[3], m[4], m[1], None, f"page/{page}/line/{i}/slot/{slot}")
        return
    if not re.search(r"^(?:一般|対校)?(?:男子|M-?)" + event,
                     "\n".join(_norm(s) for s in full.splitlines()[:2]), re.M):
        return
    for col, text in enumerate(columns):
        enabled = heat[col] is not None
        for i, s in enumerate(text.splitlines(), 1):
            line = _norm(s)
            if re.match("上位|総合|女子|男女", line):
                break
            group = re.fullmatch(r"(\d+)組", line)
            if group:
                heat[col] = int(group[1])
            if "順位 ORD" in line:
                enabled = True
            if not enabled or _FLAG.search(line):
                continue
            m = re.fullmatch(r"(\d+) \d+ (\d+) (.+?) (\S+) (" + _TIME +
                             r")(?: (?:手動|\d+点|大会新|GR|PB|大会新記録|[☆○]))?", line)
            if m:
                yield _row(m[3], m[4], m[5], m[1], heat[col],
                           f"page/{page}/column/{col+1}/line/{i}", bib=m[2])


def _bracket(text, page, event, state, tokyo):
    for i, raw in enumerate(text, 1):
        s = _norm(raw)
        if re.match(r"^(?:男 ?子|女 ?子|男女|総合)", s):
            state[0] = bool(re.match(r"^男子 *" + event + r"(?: *決勝| *公認の部| *\()", s))
            state[1] = None
            if tokyo:
                head = re.match(r"男子 *"+event+r"\((\d+)組\)", s)
                if head:
                    state[1] = int(head[1])
        if not state[0]:
            continue
        group = re.match(r"【? *(\d+)組】 *(.*)", s)
        if group:
            state[1] = int(group[1])
            s = group[2]
        if not re.match(r"^\d+ *\[ *\d+\]", s):
            continue
        for more in text[i:i+4]:
            if re.search(_TIME + "|棄権|欠場", s) or "[" in more or "【" in more:
                break
            s += " " + _norm(more)
        if _FLAG.search(s):
            continue
        m = re.fullmatch(r"(\d+) *\[ *(\d+)\] *(.+?) *\(([^()]+)\) *(" + _TIME + r")(?: *PB)?", s)
        if m:
            name = re.sub(r"^\d+", "", m[3]).strip()
            name = re.sub(r" *(?:[MDB])?\d+$", "", name)
            name = re.sub(r"^[a-zA-Z. -]+ +(?=[^A-Za-z])", "", name)
            yield _row(name, m[4].rsplit("・", 1)[0], m[5], m[1], state[1],
                       f"page/{page}/line/{i}")


def _kok(lines, page, event, date, lanes):
    labels = re.findall(r"\((男子|男女)" + event + r" *(\d+)組\)", " ".join(lines))
    sections = [i for i, s in enumerate(lines) if s.startswith("順位 レーン" if lanes else "ナンバー")]
    if not labels or len(labels) != len(sections):
        return
    # On compact multi-heat sheets headings can be painted out of
    # order in the PDF text layer. The printed tables run from 1 to N.
    if lanes and date == "2026-06-21" and page == 34 and [h for _, h in labels] == ["5", "1", "2", "3", "4"]:
        labels.sort(key=lambda v: int(v[1]))
    for j, (sex, heat) in enumerate(labels):
        if sex != "男子":
            continue
        # The October meet puts Saturday heat 7 and Sunday heat 8 on one sheet.
        if page == 35 and date in ("2024-10-05", "2024-10-06") and (heat == "8") != (date == "2024-10-06"):
            continue
        start = sections[j] + 1
        stop = sections[j+1] if j+1 < len(sections) else len(lines)
        for i in range(start, stop):
            s = lines[i]
            if _FLAG.search(s):
                continue
            if lanes:
                m = re.fullmatch(r"""(\d+) \d+ ([^\d']+?) (\S+大学) (?:[MD]?\d )?\S+ (\d+)'(\d+)["”](\d+)""", s)
            else:
                m = re.fullmatch(r"(\d+) *着 *\d+ (\S+(?: \S+)?) (\S+) \S+ (\d+) *分 *(\d+) *秒 *(\d{2})", s)
            if m:
                yield _row(m[2], m[3], m[4] + ":" + m[5].zfill(2) + "." + m[6],
                           m[1], int(heat), f"page/{page}/line/{i+1}")


def _other(lines, page, event, layout, state):
    for i, s in enumerate(lines, 1):
        if _FLAG.search(s):
            continue
        loc = f"page/{page}/line/{i}"
        if layout == "star":
            p = [u.strip() for u in s.split("*")]
            if len(p) >= 11 and p[0] == "男子"+event and p[3].isdigit() and p[1].isdigit():
                yield _row(p[4], p[6], p[9], p[3], int(p[1]), loc)
        elif layout == "march" and event == "10000m":
            g = re.match(r"(\d+)組競技結果", lines[0])
            m = re.fullmatch(r"(\d+) [A-Z]\d+ (\S+ \S+) [ァ-ヿ・ー]+ [ァ-ヿ・ー]+ [1-4] (\S+) (" + _TIME + r")(?: .*)?", s)
            if g and m:
                yield _row(m[2], m[3], m[4], m[1], int(g[1]), loc)
        elif layout == "setagaya":
            if re.fullmatch(r"ベスト *\d+", s):
                state[0] = False
            if "男子" in s or "女子" in s or "男女" in s:
                state[0] = "男子"+event in s.replace(" ", "")
                state[1] = None
            if re.fullmatch(r"\d+組", s):
                state[1] = int(s[:-1])
            m = re.fullmatch(r"(\d+) \d+ (\d+) (.+)", s)
            if m and state[0] and i < len(lines) and not _FLAG.search(lines[i]):
                b = re.search(r"(\S+) ("+_TIME+r")$", lines[i])
                if b:
                    yield _row(m[3], b[1], b[2], m[1], state[1], loc, bib=m[2])


# Physical column boundaries in points. These JAIC layouts use independent
# tables, with readings in a smaller font immediately below each name.
_JAIC_SPACING = {0: 275.8, 1: 259.6, 2: 198.9, 3: 270.7, 4: 259.6, 5: 275.8, 9: 275.8}
_JAIC_FIRST = {0: 8, 3: 14, 5: 23, 9: 18}


def _field(chars, left, right):
    result = []
    last = None
    for x, _, end, char in sorted(chars):
        if left <= x < right:
            if last is not None and x - last > 9:
                result.append(" ")
            result.append(char)
            last = end
    return _norm("".join(result))


def _jaic(page, full, pg, event, form):
    if form != 2 and event[:-1] not in _norm(full).replace(" ", "")[:90]:
        return
    if form == 2:
        schools = re.findall(r"第\d位 (\S+大学) \dh", _norm(full))
        if len(schools) != 8 or event != "10000m":
            return
    text = page.get_textpage()
    coords = []
    try:
        height = page.get_height()
        for k in range(text.count_chars()):
            ch = text.get_text_range(k, 1)
            if ch.strip():
                x, lo, right, hi = text.get_charbox(k, loose=True)
                coords.append((x, height - (hi+lo)/2, right, ch))
    finally:
        text.close()

    both = form == 2 or (event == "5000m" and form != 10)
    for col in range(2 if both else 1):
        offset = _JAIC_SPACING.get(form, 0) * col
        box = [(x-offset, y, r-offset, c) for x, y, r, c in coords if int(x >= 297) == col]
        rows = []
        for char in sorted(box, key=lambda v: v[1]):
            if not rows or char[1] - rows[-1][0] > 2:
                rows.append((char[1], []))
            rows[-1][1].append(char)
        for i, (y, chars) in enumerate(rows, 1):
            if y < (80 if form in (0, 3, 5, 9) else 198 if form == 2 else 156):
                continue
            if ((form == 5 and pg == 23 and y > 500)
                    or (form == 1 and pg == 14 and col == 1 and y > 480)
                    or (form == 0 and pg == 12 and y > 657)):
                continue
            left, right = (245, 285) if form in (0, 3, 9) else (224, 260) if form == 2 else (213, 250)
            mark = _field(chars, left, right)
            if not re.fullmatch(_TIME, mark) or _FLAG.search(_field(chars, 0, 320)):
                continue
            if form == 2:
                school = schools[2*sum(y > p for p in (345, 507, 676)) + col]
                name = _field(chars, 156, 223)
                bib = _field(chars, 134, 156)
                g = re.fullmatch(r"(\d+)-(\d+)", _field(chars, 263, 292))
                if not g:
                    continue
                heat, rank = int(g[1]), g[2]
            elif form in (1, 4, 8, 10):
                rank, bib = _field(chars, 40, 58), _field(chars, 74, 100)
                name, school = _field(chars, 100, 161), _field(chars, 161, 213)
                heat = None if event != "5000m" or form == 10 else 3 if form == 1 and y > 480 else col+1
            else:
                upper = [c for c in box if y-6.3 < c[1] < y-1.5]
                if form == 3:
                    rank, bib = _field(chars, 54, 69), _field(chars, 81, 101)
                    name, school = _field(upper, 101, 159), _field(chars, 159, 247)
                else:
                    rank, bib = _field(chars, 40, 57), _field(chars, 70, 92)
                    name, school = _field(upper, 92, 150), _field(chars, 150, 210 if form == 5 else 244)
                heat = 2*(pg - _JAIC_FIRST[form]) + col + 1 if event == "5000m" else None
            if rank.isdecimal() and bib.isdecimal() and name and school:
                yield _row(name, school.split("・")[0], mark, rank, heat,
                           f"page/{pg}/column/{col+1}/line/{i}", bib=bib)


def _regional(lines, page, event):
    active = False
    group = None
    for i, s in enumerate(lines, 1):
        if re.match(r"^(?:一般)?(?:男子|女子|男女|MEN|WOMEN) *\d+m", s):
            active = any(s.replace(" ", "").removeprefix("一般").startswith(sex+event) for sex in ("男子", "MEN"))
            group = None
        if not active or _FLAG.search(s):
            continue
        loc = f"page/{page}/line/{i}"
        if heading := re.match(r"^(\d+)組(?: |$)", s):
            group = int(heading[1])
        if "総合" in s:
            break
        if not re.match(r"\d+ \d+ ", s):
            continue
        if re.search(_TIME, s):
            for col, m in enumerate(re.finditer(r"(\d+) \d+ \d+ (.+?) (\S+) (?:・JPN )?("+_TIME+r")", s)):
                yield _row(m[2], m[3], m[4], m[1], group, loc+f"/slot/{col+1}")
            continue
        if i >= len(lines) or "・" not in lines[i] or _FLAG.search(lines[i]):
            continue
        m = re.fullmatch(r"(\d+) \d+ (?:(\d+) )?(.+)", s)
        mark = re.search(_TIME, lines[i])
        if m and mark:
            left, right = lines[i].rsplit("・", 1)
            if left.strip() and right.strip():
                school = left.split()[-1] if m[2] else right.split()[0]
                yield _row(m[3], school, mark[0], m[1], group, loc)


def _national(lines, page, event, layout):
    heat = None
    header = "".join(lines).replace(" ", "")
    letter = re.search(r"男子" + event + r"([A-F])リザルト", header)
    if layout == "jaaf":
        letter = re.search(r"([AB])-Final", header)
    for i, s in enumerate(lines, 1):
        if layout == "jaaf":
            # A valid mark may have a DNS in the adjacent table.
            s = re.sub(r"(" + _TIME + r") \d+ \d+ [^:]{1,50} DNS$", r"\1", s)
        if re.search(r"Finals *総合", s):
            break
        group = re.search(r"Heat +(\d+)", s)
        if group:
            heat = int(group[1])
        if _FLAG.search(s):
            continue
        loc = f"page/{page}/line/{i}"
        if letter:
            loc += "/group/" + letter[1]
        if layout == "hokuren":
            m = re.fullmatch(r"\d+ \d+ (.*?) *\( *([^\s)]+).*?\) .*?(\d+) \) ("+_TIME+r")(?: .*)?", s)
            if m:
                name = m[1]
                if "深川大会" in header[:24]:
                    name = re.sub(r"(?<=[A-Za-z一-龯々]) *[ァ-ヶー・]+(?: [ァ-ヶー・]+)*$", "", name)
                yield _row(name, m[2], m[4], m[3], heat, loc)
        elif layout == "jaaf":
            for j, m in enumerate(re.finditer(r"(?<!\S)(\d+) \d+ \d+ ([^\d:()]+?)\(\d\d\) ([^\d:()]{1,32}?) ("+_TIME+r")", s), 1):
                yield _row(m[2], m[3], m[4], m[1], heat, loc+f"/slot/{j}")
        elif layout in ("kanaguri", "edion") and i > 1:
            a = re.fullmatch(r"(\d+) \d+ \d+ (.+)", lines[i-2])
            b = re.fullmatch(r"(.+?)\(\d\d\) (.+?) *・[^0-9]+ ("+_TIME+r")(?: .*)?", s)
            if a and b and not _FLAG.search(lines[i-2]):
                yield _row(a[2] if layout == "edion" else b[1], b[2], b[3], a[1], heat, loc)


def _special(full, page, event, layout):
    if layout == "chuo" and event == "10000m" and "男子10000m" in _norm(full):
        for m in re.finditer(r"(?:^| )(\d+) (\d+) (\S+ \S+) [ァ-ヿ・ー]+ [ァ-ヿ・ー]+ (\S+) \S+ (\d+) (\d{2})\.(\d{2}\.\d{2})", _norm(full)):
            yield _row(m[3], m[4], m[6]+":"+m[7], m[5], 1, f"page/{page}/lane/{m[1]}", bib=m[2])
    elif layout == "gold" and event == "5000m":
        parts = re.split(r"(?<![A-Za-z])(?:5000m )?([A-J]) (?=\d+\s)", _norm(full).split("3000m")[0])
        for letter, fragment in zip(parts[1::2], parts[2::2]):
            for m in re.finditer(r"""(?<!\S)(\d+) ([^\d()]{1,23}?)\(\d\) ?\S+ ([^ ]+大) (\d+)'(\d\d)"(\d\d)""", fragment):
                row = _row(m[2], m[3], m[4]+":"+m[5]+"."+m[6], m[1], None,
                           f"page/{page}/group/{letter}/rank/{m[1]}")
                yield row


def _jaaf_heats(columns, page, event):
    """Physical columns, not the order of successful marks on a shared line."""
    if len(columns) != 2:
        raise ValueError("Expected two JAAF columns")
    seen = set()
    for col, text in enumerate(columns, 1):
        lines = [_norm(s) for s in text.splitlines()]
        labels = [s for s in lines if re.fullmatch(r"Heat *\d+", s)]
        if labels != ["Heat" + str(col)] or "Place ORD BIB Name Team Result Remark" not in lines:
            raise ValueError("Unclear JAAF heat heading")
        for row in _national(lines, page, event, "jaaf"):
            line = int(row["locator"].split("/")[3])
            bib = lines[line - 1].split()[2]
            if not bib.isdigit() or bib in seen or not row["locator"].endswith("/slot/1"):
                raise ValueError("Ambiguous JAAF column result")
            seen.add(bib)
            row.update(heat=col, rank_scope="group", round="timed-final", bib=bib,
                       locator=f"page/{page}/column/{col}/line/{line}")
            yield row


def _shibetsu_2023_b(lines, page):
    if ("男子 5000mB リザルト" not in lines
            or "ビブス 氏名 資格記録 自己記録 順位 記 録" not in lines):
        raise ValueError("Missing Shibetsu men's 5000m B header")
    ranked = []
    for i, line in enumerate(lines, 1):
        m = re.fullmatch(r"(\d+) (\d+) (.+?) \( (\S+) \S+ \) "
                         + _TIME + r" " + _TIME + r" (\d+) ("
                         + _TIME + r")(?: PB)?", line)
        if not m or _FLAG.search(line):
            continue
        if m[1] != m[5]:
            raise ValueError("Mismatched Shibetsu rank columns")
        ranked.append(_row(m[3], m[4], m[6], m[5], None,
                           f"page/{page}/line/{i}/group/B", bib=m[2]))
    if [r["rank"] for r in ranked] != list(range(1, 27)) or len({r["bib"] for r in ranked}) != 26:
        raise ValueError("Incomplete Shibetsu men's 5000m B results")
    yield from ranked


def _tokai_ic_2023(lines, page, event):
    expected = "MEN " + event
    if not lines or lines[0].casefold() != expected.casefold():
        raise ValueError("Missing Tokai Intercollegiate distance header")
    if "Place Ord BibNo Name/氏名 Member/所属 Result Remarks" not in lines:
        raise ValueError("Missing Tokai Intercollegiate placing header")
    if page == 16 and [x for x in lines if re.fullmatch(r"Heat \d+", x)] != ["Heat 1", "Heat 2"]:
        raise ValueError("Unexpected Tokai Intercollegiate heat headers")
    if page == 18 and "FINAL" not in lines:
        raise ValueError("Missing Tokai Intercollegiate final header")
    heat = None
    ranked = []
    names = None
    bibs = set()
    for i, line in enumerate(lines, 1):
        group = re.fullmatch(r"Heat (\d+)", line)
        if group:
            heat = int(group[1])
            names = None
            continue
        ident = re.fullmatch(r"(?:(\d+) )?(\d+) (\d+) (.+?) \((?:M)?\d+\)(?:\*YC)?", line)
        if ident:
            names = ident
            continue
        mark = re.fullmatch(r"(?:[A-Za-z.' -]+ )?JPN・([^\s]+) (" + _TIME + r")(?: YC)?", line)
        if not mark:
            if not re.fullmatch(r"[A-Za-z.' -]+", line):
                names = None
            continue
        if not names or not names[1] or names[3] in bibs or (page == 16 and heat is None):
            raise ValueError("Unbound Tokai Intercollegiate finish")
        bibs.add(names[3])
        ranked.append(_row(names[4], mark[1], mark[2], names[1], heat,
                           f"page/{page}/line/{i}", bib=names[3]))
        names = None
    expected_ranks = ([1, 2] if page == 16 else [None], 23 if page == 16 else 27)
    for group in expected_ranks[0]:
        if [r["rank"] for r in ranked if r["heat"] == group] != list(range(1, expected_ranks[1] + 1)):
            raise ValueError("Incomplete Tokai Intercollegiate results")
    yield from ranked


def _hiu105_10000(page, number, entry):
    """Read the continuous standings whose rank and ORD touch in the text layer."""
    if (entry["sha256"] != "537881b6e784f082b106a28104d10ecff37aec9eb87ccdc84e60660889b0a23b"
            or entry["event"] != "10000m" or number not in (12, 13)):
        raise ValueError("Unexpected HIU #105 archive scope")
    text = page.get_textpage()
    try:
        lines = text.get_text_bounded().splitlines()
        if _norm(lines[0]) != "男子10000m" or _norm(lines[1]) != "6月24日 19:30 決 勝":
            raise ValueError("Unexpected HIU #105 standings header")
        results = []
        for idx, raw in enumerate(lines, 1):
            value = re.fullmatch(r"[0-9 ]+(.+?) (\S+) (" + _TIME + r")", _norm(raw))
            if value is None:
                continue
            search = text.search(value[3])
            try:
                match = search.get_next()
                if match is None or search.get_next() is not None:
                    raise ValueError("Untraceable HIU #105 finish time")
            finally:
                search.close()
            _, bottom, _, top = text.get_charbox(match[0])
            bounds = dict(bottom=bottom-1, top=top+1)
            rank = _norm(text.get_text_bounded(left=40, right=60, **bounds))
            bib = _norm(text.get_text_bounded(left=78, right=101, **bounds))
            if rank != str(len(results) + 1) or not bib.isascii() or not bib.isdigit():
                raise ValueError(f"Unexpected HIU rank or bib at line {idx}: {rank!r}, {bib!r}")
            results.append(_row(value[1], value[2], value[3], rank, None,
                                f"page/{number}/line/{idx}", bib=bib))
        if len(results) != (32 if number == 12 else 0):
            raise ValueError("Unexpected HIU #105 finisher count")
        yield from results
    finally:
        text.close()

def _pages(doc, entry, layout):
    event = entry["event"]
    state = [False, None]
    heat = [None, None]
    for p in entry["pages"]:
        page = doc[p-1]
        try:
            split = layout in ("column", "nssu", "nssu-single")
            full, cols = _text(page, split, layout == "column" and "iiwanet" in entry["url"])
            if (layout == "column" and p == 14 and
                    entry["sha256"] == "00171f93a7ccbdae0740755b04d2e10c1653d3b6691a54268aab103ef75a714e"):
                # This official sheet places its second result column left of center.
                text = page.get_textpage()
                try:
                    matches = text.search("順位")
                    positions = []
                    while hit := matches.get_next():
                        positions.append(text.get_charbox(hit[0])[0])
                    if len(positions) != 2:
                        raise ValueError("Unclear Juntendo result columns")
                    cut = max(positions) - 2
                    cols = [text.get_text_bounded(right=cut), text.get_text_bounded(left=cut)]
                finally:
                    text.close()
            lines = [_norm(s) for s in full.splitlines()]
            tokai_2023 = entry["sha256"] == "d5e21640d4126b7ed18462b0ddd064989b19c4ca361ab87a2cc9c403d0f95c95"
            if tokai_2023 and (layout, event, p) in (("regional", "5000m", 16), ("jaic-5", "10000m", 18)):
                yield from _tokai_ic_2023(lines, p, event)
            elif layout == "regional" and "順位 ORD" in _norm(full) and "一般男子" in _norm(full):
                if "決 勝 4組" in _norm(full) and "1組 2組" in _norm(full):
                    cols = _text(page, True)[1]
                elif "3組 4組" in _norm(full):
                    cols = _text(page, True)[1]
                if entry["date"] == "2026-05-09" and p == 3:
                    _split_rank(page, lines)
                    cols = ["\n".join(lines)]
                yield from _columns(full, cols, p, event, heat)
            elif layout == "regional":
                yield from _regional(lines, p, event)
            elif layout == "jaaf" and "Finals (2 Heats by Time)" in lines:
                if "Men " + event not in lines:
                    raise ValueError("Missing JAAF distance")
                yield from _jaaf_heats(_text(page, True)[1], p, event)
            elif (layout == "hokuren" and event == "5000m" and p == 14
                  and entry["sha256"] == "671d9f16f37334b4be376faaf2c27402477e897a5fffe45682002e5e5e48cb5a"):
                yield from _shibetsu_2023_b(lines, p)
            elif layout in ("hokuren", "jaaf", "kanaguri", "edion"):
                yield from _national(lines, p, event, layout)
            elif layout in ("gold", "chuo"):
                yield from _special(full, p, event, layout)
            elif layout == "hiu105-10000":
                yield from _hiu105_10000(page, p, entry)
            elif layout.startswith("jaic-"):
                yield from _jaic(page, full, p, event, int(layout.split("-")[1]))
            elif layout == "setagaya-2023":
                yield from _setagaya_2023(full, p, event)
            elif layout == "march-2023":
                yield from _march_2023(lines, p, event)
            elif layout == "nssu-align-2023":
                columns = _nssu_aligned_2023(page, full)
                yield from _nssu(full, columns, p, event, False, entry["sha256"])
            elif layout.startswith("nssu"):
                yield from _nssu(full, cols, p, event, layout == "nssu-single", entry["sha256"])
            elif layout == "column":
                yield from _columns(full, cols, p, event, heat)
            elif layout in ("bracket", "ut"):
                yield from _bracket(lines, p, event, state, layout == "ut")
            elif layout in ("kok", "lanes"):
                yield from _kok(lines, p, event, entry["date"], layout == "lanes")
            else:
                yield from _other(lines, p, event, layout, state)
        finally:
            page.close()


def parse(data, entry):
    if hashlib.sha256(data).hexdigest() != entry["sha256"]:
        raise ValueError("Unreviewed track snapshot")
    if entry["event"] not in ("5000m", "10000m") or not data.startswith(b"%PDF-"):
        raise ValueError("Expected a men's track results PDF")
    import pypdfium2 as pdf
    layout = entry["layout"]
    if not re.fullmatch(r"rescan-track-(?:nssu(?:-single|-align-2023)?|column|setagaya(?:-2023)?|star|march(?:-2023)?|bracket|ut|kok|lanes|"
                        r"jaic-(?:[01234589]|10)|regional|hokuren|jaaf|kanaguri|edion|gold|chuo|hiu105-10000)", layout):
        raise ValueError("Unreviewed track format")
    pages = entry["pages"]
    with pdf.PdfDocument(data) as doc:
        if (not pages or any(type(p) is not int or not 1 <= p <= len(doc) for p in pages)
                or pages != sorted(set(pages))):
            raise ValueError("Invalid track page selection")
        for row in _pages(doc, entry, layout.removeprefix("rescan-track-")):
            if not row["team"] or not row["name"] or _FLAG.search(row["name"] + row["team"]):
                continue
            if not re.fullmatch(_TIME, row["time"]) or row["rank"] <= 0:
                continue
            minutes = int(row["time"][:2])
            lower, upper = (12, 25) if entry["event"] == "5000m" else (26, 54)
            if lower <= minutes < upper:
                yield row
