"""Extract official men's road results from explicitly selected PDF text pages.

Locators use original page numbers and one-based physical lines, including
blank lines. Read the official finish column only. Other columns locate it
but splits, laps and net times are neither validated nor emitted.
"""
import re
import unicodedata

_HALF = "half-marathon"
_FULL = "marathon"
_TIME = r"(?:[0-9]{1,2}:)?[0-5][0-9]:[0-5][0-9]"
_STOP = re.compile(r"\b(?:DNF|DNS|DSQ|DNQ|DQ|NM|NT|OTL|OPN?)\b|棄権|失格|欠場|未出走|途中退場|参考|非公認", re.I)
_HEADERS = {
    "school-splits": (_HALF, "男子ハーフマラソン", "順位Bib氏名所属団体名5km10km15km20km記録"),
    "university-gun-net": (_HALF, "ハーフ大学生男子の部", "順位ナンバー氏名所属5km10km",
                           "Split10kmLap15kmSplit15kmLap20kmSplit20kmLap記録Lapネットタイム(参考記録)"),
    "age-laps": (_HALF, "男子総合", "ハーフマラソン", "氏名フリガナ年齢陸協・所属団体名", "10km15km20km記録"),
    "division-time": (_HALF, "ハーフ男子", "部門名順位タイムナンバー氏名所属"),
    "vertical-half": (_HALF, "ハーフマラソン", "順位/Rank", "5km10km15km20km記録/Record", "男子"),
    "vertical-laps": (_FULL, "MEN登録Marathon(MARATHON)", "PlaceBib.Name/氏名Member/所属", "5km10km15km20kmHalf25km30km35km40kmResult"),
    "five-line-marathon": (_FULL, "5km10km15km20km", "25km30km35km40km"),
    "age-marathon": (_FULL, "マラソン男子", "年齢所属団体名", "5km10km15km20km25km30km35km40km記録"),
    "gun-before-splits": (_FULL, "記録5km10km15km20km中間25km30km35km40kmFINISH(ネットタイム)", "マラソンの部男子"),
}
_GROUP = {"university-gun-net", "division-time", "kana-affiliation", "vertical-half", "vertical-laps"}


def _header(lines, layout, event):
    header = "".join(lines[:24]).replace(" ", "")
    # Reject mixed divisions. One bilingual form lists female entrant counts.
    if any(re.search(r"女子|women|female", line, re.I)
           and not (layout == "vertical-half" and re.fullmatch(r"女子 / Female :[0-9]+人", line))
           for line in lines):
        return None
    if layout not in ("university-gun-net", "gun-before-splits") and re.search(
            r"ネットタイム|nettime", header, re.I):
        return None
    if layout == "bilingual-gun":
        title = "HALFMARATHON" if event == _HALF else "マラソン(MARATHON)"
        columns = "20kmRECORD" if event == _HALF else "20kmHalf25km30km35km40kmRECORD"
        if (re.search(r"\*MEN[^*]*" + re.escape(title), header.upper())
                and "RANKBibNAME(氏名)NATION(国名)/TEAM5km10km15km" + columns in header):
            return header
        return None
    if layout == "kana-affiliation":
        header = "".join(lines[:4]).replace(" ", "")
        distance = "ハーフ" if event == _HALF else "フルマラソン"
        category = distance + r"(?:マラソン)?(?:一般|高校生以上\d+歳|\d+歳代)?男子"
        if (any(re.search(category, line.replace(" ", "")) for line in lines[:4])
                and all(s in header for s in ("氏名", "所属", "記録"))
                and ("カナ" in header or "フリガナ" in header)):
            return header
        return None
    if layout == "five-line-marathon":
        if not (re.search(r"男子マラソン|Men'sMarathon", header)
                and re.search("記録備考|FinishRemarks|RecordRemarks", header)):
            return None
    if layout == "vertical-half":
        header = "".join(lines[:4]).replace(" ", "")
    if layout == "gun-before-splits":
        header += "".join(lines[-3:]).replace(" ", "")
    distance, *labels = _HEADERS[layout]
    if event == distance and all(s in header for s in labels):
        return header
    return None


def _seconds(value):
    if not re.fullmatch(_TIME, value):
        return None
    result = 0
    for field in value.split(":"):
        result = result * 60 + int(field)
    return result


def _finish(fields, count):
    # A collapsed PDF column can otherwise shift a split into the finish slot.
    return _seconds(fields[-1]) if len(fields) == count else None


def _single(line, layout, header):
    fields = line.split()
    if layout == "division-time":
        match = re.fullmatch(r"ハーフ男子\S+ (\d+) (" + _TIME + r") (?:大会新 )?(\d+) (\S+ \S+) (.+)", line)
        if match:
            rank, gun, bib, name, team = match.groups()
            return rank, bib, name, team, _seconds(gun)
    elif layout == "school-splits":
        match = re.fullmatch(r"(\d+) (\d+) (.+?)\s*\([A-Za-z]?\d+\) (\S+) (.+)", line)
        if match:
            rank, bib, name, team, times = match.groups()
            return rank, bib, name, team, _finish(times.split(), 5)
    elif layout == "university-gun-net" and len(fields) in (14, 15):
        # A compact name and a school occupy the same two cells as a split
        # name with no school. A given name ending in 大 is not sufficient.
        if len(fields) == 14 and not re.fullmatch(
                r"\S+大[学學](?:院|二部|駅伝部|陸上(?:競技)?部)?", fields[3]):
            return
        # 5k, 10k, lap, 15k, lap, 20k, lap, gun, final lap, net.
        return fields[0], fields[1], " ".join(fields[2:-11]), fields[-11], _seconds(fields[-3])
    elif layout == "age-laps" and len(fields) == 17:
        if fields[6].isdigit():
            team = fields[7].partition("・")[2]
            return fields[0], fields[1], " ".join(fields[2:4]), team, _seconds(fields[15])
    elif layout == "gun-before-splits" and len(fields) == 19:
        return fields[0], fields[1], " ".join(fields[2:4]), fields[6], _seconds(fields[8])
    elif layout == "kana-affiliation":
        rank = fields.pop(0) if "順位" in header else None
        location = "市町村" in header or "県名" in header
        if len(fields) == 7 + int(location) and re.fullmatch(r"[ァ-ヿー・ ]+", " ".join(fields[3:5])):
            return rank, fields[0], " ".join(fields[1:3]), fields[-2], _seconds(fields[-1])


def _multi(block, layout, event):
    fields = block[0].split()
    if layout == "bilingual-gun":
        count = 5 if event == _HALF else 10
        if fields[-1] == "MGC":
            fields.pop()  # Qualification flag in the remarks column.
        jp = re.fullmatch(r"(.+?) [^ ・]{1,4}・(.+)", block[1].partition(" (")[0])
        if jp and len(fields) >= count + 4:
            # The nation immediately precedes the split columns.
            if re.fullmatch("[A-Z]{3}", fields[-count - 1]):
                return fields[0], fields[1], jp[1], jp[2], _seconds(fields[-1])
    elif layout == "vertical-laps" and len(fields) == 4:
        team = block[3].partition("・")[2]
        if block[2] == "JPN":
            marks = " ".join(block[4::2]).split()
            return fields[0], fields[1], " ".join(fields[2:]), team, _finish(marks, 10)
    elif layout == "vertical-half" and len(fields) == 4:
        middle = block[4].split()
        runner = block[7].split()
        if len(middle) == 3 and len(runner) >= 3:
            marks = [fields[-1], block[2], middle[1], *block[6].split()]
            return fields[0], middle[0], " ".join(fields[1:3]), " ".join(runner[2:]), _finish(marks, 5)
    elif layout == "five-line-marathon" and len(fields) in (11, 12):
        middle = block[2].split()
        finish = re.findall(r"(?<!\S)" + _TIME + r"(?!\S)", block[4])
        if len(middle) != 2 or len(finish) != 1:
            return
        team = fields[3].lstrip("*") if len(fields) == 12 else block[1].partition(" (")[0]
        name = re.sub(r"\(\d+\)$", "", " ".join(fields[1:3]))
        return fields[0], middle[0], name, team, _seconds(finish[0])
    elif layout == "age-marathon" and len(fields) == 3:
        info = block[-1].split()
        if len(info) != 11 or not info[0].isdigit():
            return
        if len(block) == 3:
            details = block[1].split()
            if len(details) != 3:
                return
            team, bib = details[-1], None
        else:
            team, bib = block[1:3]
        return fields[0], bib, " ".join(fields[1:]), team, _seconds(info[-1])


_LENGTHS = {"bilingual-gun": 2, "vertical-laps": 20, "vertical-half": 8,
            "five-line-marathon": 5, "age-marathon": 5}


def parse(texts, *, layout, event, pages):
    """Yield ranked results or explicit unranked finishers with physical locators."""
    if event not in (_HALF, _FULL) or layout not in (*_HEADERS, "bilingual-gun", "kana-affiliation"):
        raise ValueError("Unsupported road event or layout")
    if any(type(p) is not int or p < 1 for p in pages) or pages != sorted(set(texts)):
        raise ValueError("Selected PDF pages must match the supplied text")
    for number in pages:
        lines = [" ".join(line.split()) for line in unicodedata.normalize("NFKC", texts[number]).splitlines()]
        header = _header(lines, layout, event)
        if not header:
            continue
        group = layout in _GROUP or (layout == "bilingual-gun" and event == _HALF)
        for i, line in enumerate(lines):
            if not re.match(r"[0-9]+ |ハーフ男子", line):
                continue
            length = _LENGTHS.get(layout, 1)
            if layout == "age-marathon" and i + 2 < len(lines) and not lines[i + 2].isdigit():
                length = 3
            block = lines[i:i + length]
            if layout == "vertical-laps" and len(block) >= 2 and block[1].endswith(" JPN"):
                block = [block[0], block[1][:-4], "JPN", *block[2:19]]
            if len(block) != length or _STOP.search(" ".join(block)):
                continue
            result = _single(line, layout, header) if length == 1 else _multi(block, layout, event)
            if not result:
                continue
            rank, bib, name, team, seconds = result
            if (not seconds or not name or team in {"", "-", "--", "なし", "無し"}
                    or re.search(r"[?�]|\d:\d", name + team)
                    or (rank is not None and not re.fullmatch(r"[1-9][0-9]{0,6}", rank))
                    or (bib is not None and not re.fullmatch(r"[0-9]{1,8}", bib))):
                continue
            yield {
                "locator": f"page/{number}/line/{i + 1}", "name": name, "team": team,
                "time": f"{seconds // 3600}:{seconds // 60 % 60:02}:{seconds % 60:02}",
                "rank": int(rank) if rank else None, "heat": None,
                "rank_scope": ("group" if group else "overall") if rank else "unknown", "round": "final",
                **({"bib": bib} if bib else {}),
            }
