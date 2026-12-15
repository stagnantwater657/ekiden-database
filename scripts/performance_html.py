"""Read official men's result tables from original HTML bytes, without fetching links.

Layouts describe column semantics, not file names. Table and direct-row numbers
are one-based, including heading and non-result rows, so exclusions do not move
the evidence pointer. See the importer for source, event and identity binding.
"""
import re
import unicodedata

from lxml import html


def _norm(s):
    return unicodedata.normalize("NFKC", " ".join((s or "").split()))


def _text(cell):
    return _norm(cell.text_content())


def _decode(data):
    # Do not let an external charset string select a Python codec. Unknown
    # EUC vendor glyphs invalidate their row, not the alignment of other rows.
    match = re.search(rb"charset\s*=\s*['\"]?([a-z0-9_-]+)", data[:4096], re.I)
    charset = match[1].lower().replace(b"_", b"-") if match else b"utf-8"
    if charset in (b"shift-jis", b"sjis", b"x-sjis", b"cp932", b"windows-31j"):
        return data.decode("cp932")
    if charset in (b"utf8", b"utf-8"):
        return data.decode("utf-8-sig")
    if charset in (b"euc-jp", b"eucjp"):
        # EUC-JP-MS vendor extension FC E2 represents 髙. Decode only at a
        # rejected character boundary (never split a valid two-byte sequence).
        pieces = []
        while data:
            try:
                pieces.append(data.decode("euc_jp"))
                break
            except UnicodeDecodeError as error:
                start = error.start
                pieces.append(data[:start].decode("euc_jp"))
                if len(pieces) > 512:
                    raise ValueError("Excessive HTML decoding errors") from error
                pieces.append("髙" if data[start:start + 2] == b"\xfc\xe2" else "\ufffd")
                data = data[start + (2 if 0xf9 <= data[start] <= 0xfe else 1):]
        return "".join(pieces)
    raise ValueError("Unsupported result page charset")


def _cells(row):
    return row.xpath("./th|./td")


def _rows(table):
    return table.xpath("./tr|./thead/tr|./tbody/tr")


def _lines(cell):
    br = cell.xpath("./br")
    if not br:
        return [] if cell.xpath(".//br") else [_text(cell)]
    if len(br) != 1 or len(cell) != 1:
        return []
    return [_norm(cell.text), _norm(br[0].tail)]


def _finish(table, row, *, name, team, time, bib, rank, heat, event, scope, phase):
    name = re.sub(r"\s*\((?:[MD]?\d{1,2}|-)?\s*\)$", "", name)
    if not name or not team or re.search(r"[?�\x00-\x1f()\ue000-\uf8ff]", name + team):
        return None
    if not re.fullmatch(r"[A-Za-z]?[0-9]+(?:-[0-9]+)?", bib) or not re.fullmatch(r"[1-9][0-9]{0,6}", rank):
        return None
    if re.search(r"\b(?:OPN?|DNS|DNF|DQ|DSQ)\b|非公認|参考|失格|棄権|欠場", f"{name} {team}", re.I):
        return None
    if event in ("5000m", "10000m"):
        if not re.fullmatch(r"[0-9]{2}:[0-5][0-9]\.[0-9]{2}", time):
            return None
    else:
        if event == "half-marathon" and re.fullmatch(r"[0-5][0-9]:[0-5][0-9]", time):
            time = "0:" + time
        if not re.fullmatch(r"[0-9]{1,2}:[0-5][0-9]:[0-5][0-9]", time):
            return None
    return dict(locator=f"table/{table}/row/{row}", name=name, team=team, time=time,
                bib=bib, rank=int(rank), heat=heat, rank_scope=scope, round=phase)


def _jaic(tables, doc, event, region_first):
    headings = doc.xpath("//h1")
    titles = doc.xpath("//title")
    if len(headings) != 1 or len(titles) != 1 or _text(headings[0]) != _text(titles[0]):
        raise ValueError("Ambiguous event heading")
    title = _text(headings[0])
    distance = {"marathon": r"マラソン(?:\(MARATHON\))?", "half-marathon": "ハーフマラソン"}.get(event, event)
    head = re.fullmatch(r"男子[^\s]* " + distance +
                        r"(?: (予選|タイムレース(?:決勝)?|決\s?勝)(?:([1-9]\d*)組|(総合結果))?)?", title)
    if not head or any(x in title for x in ("女子", "混合", "男女", "参考", "途中", "通過", "競歩", "リレー")):
        raise ValueError("Mismatched JAIC men's event")
    phase = "heat" if head[1] == "予選" else "timed-final" if "タイムレース" in title else "final"
    heat = int(head[2]) if head[2] else None
    overall = bool(head[3])
    recognized = False
    for ti, table in enumerate(tables, 1):
        lines = _rows(table)
        if not lines:
            continue
        header = _cells(lines[0])
        labels = [_text(x) for x in header]
        if not labels or labels[0] != "順位" or "コメント" not in labels:
            continue  # Separate split-time tables also have a 記録 column.
        if recognized:
            raise ValueError("Multiple JAIC result tables")
        recognized = True
        bib = 2 if labels[1:2] == ["ORD."] else 1
        if (not all(c.tag == "th" for c in header) or len(labels) <= bib or
                labels[bib] not in ("No.", "Bib", "Bib.") or
                labels[bib+1:] != ["氏名", "所属", "記録", "コメント"] + (["組", "着"] if overall else [])):
            raise ValueError("Unrecognized JAIC result columns")
        span = header[bib+1].get("colspan", "1")
        if span not in ("1", "2"):
            raise ValueError("Ambiguous JAIC name column")
        team_index = bib + 1 + int(span)
        for ri, tr in enumerate(lines[1:], 2):
            cells = _cells(tr)
            if len(cells) != len(header) + int(span) - 1 or tr.xpath(".//img|.//th|.//table"):
                continue
            name = _lines(cells[bib + 1])
            team = _lines(cells[team_index])
            mark = _lines(cells[team_index + 1])
            remark = _text(cells[team_index + 2])
            if not name or not team or not mark or remark not in ("", "PB", "NGR", "NCR", "GR"):
                continue
            if len(mark) == 2 and not re.fullmatch(r"\[\d\d:\d\d\.\d\d\d]", mark[1]):
                continue
            group = heat
            if overall:
                m = re.fullmatch(r"([1-9]\d*)組", _text(cells[-2]))
                if not m:
                    continue
                group = int(m[1])
            yield _finish(ti, ri, name=name[0], team=team[-1] if region_first else team[0],
                          time=mark[0], bib=_text(cells[bib]), rank=_text(cells[0]),
                          heat=group, event=event, scope="overall" if overall else "group", phase=phase)


def _athlete_ranking(tables, event):
    if event not in ("5000m", "10000m"):
        raise ValueError("Expected a track event")
    eligible = [(i, _rows(t)) for i, t in enumerate(tables, 1) if t.get("class") == "r_res_table"]
    if len(eligible) != 1 or len(eligible[0][1]) < 5:
        raise ValueError("Missing or ambiguous ranking table")
    ti, lines = eligible[0]
    if not re.fullmatch(r"男子 (?:対校 |オープン )?" + event, _text(lines[0])):
        raise ValueError("Mismatched ranking event")
    title = _text(lines[1])
    if not re.fullmatch(r"(?:タイムレース)?決勝(?:\d+~\d+組 \(総合結果\))?", title):
        raise ValueError("Unsupported ranking phase")
    group = None
    active = False
    results = []
    for ri, tr in enumerate(lines, 1):
        cells = _cells(tr)
        values = [_text(c) for c in cells]
        if len(cells) == 1:
            match = re.fullmatch(r"([1-9]\d*)組(?: \[\d\d:\d\d])?", values[0])
            group = int(match[1]) if match else None
            active = False
        elif tr.xpath("./th"):
            active = group is not None and values == ["順位", "Ord.", "氏名", "所属", "記録", "備考"]
        elif active and len(cells) == 6 and not tr.xpath(".//img|.//table|.//br"):
            rank, _, athlete, team, time, note = values
            if note not in ("", "GR", "NGR", "PB"):
                continue
            name, _, number = athlete.rpartition(":")
            result = _finish(ti, ri, name=name, team=team, time=time, bib=number, rank=rank,
                             heat=group, event=event, scope="group",
                             phase="timed-final" if "タイムレース" in title else "final")
            if result:
                results.append(result)
    # Some combined pages restart the rank at 1 in each heat despite 総合結果.
    if "総合結果" in title:
        wins = {r["heat"] for r in results if r["rank"] == 1}
        groups = {r["heat"] for r in results}
        if len(wins) == 1 and len({r["rank"] for r in results}) == len(results):
            for r in results:
                r["rank_scope"] = "overall"
        elif wins != groups:
            raise ValueError("Ambiguous ranking scope")
    return results


def _runnet(tables, event):
    if event not in ("half-marathon", "marathon"):
        raise ValueError("Expected a road event")
    heading = r"ハーフ(?:マラソン)?男子" if event == "half-marathon" else r"(?:フル)?マラソン男子"
    heading += r"(?:の部)?(?:陸連登録|\d{1,3}(?:歳?~\d{1,3})?歳(?:代|以下|以上|未満)?)?"
    for ti, table in enumerate(tables, 1):
        label = table.xpath("preceding::*[1]")
        if table.get("aria-label") != "記録一覧" or not label or not re.fullmatch(heading, _text(label[0])):
            continue
        lines = _rows(table)
        if not lines:
            continue
        labels = [_text(c) for c in _cells(lines[0])]
        if (not labels or not labels[0].startswith("種目別順位") or
                labels[1:6] != ["Natl.", "Bib.", "氏名", "チーム", "周回数"] or
                len(labels) < 8 or labels[6] not in ("ネットタイム", "ネットタイムグロスタイム") or
                labels[7] != "グロスタイム"):
            raise ValueError("Missing gross finish time column")
        for ri, tr in enumerate(lines[1:], 2):
            cells = _cells(tr)
            if (len(cells) != len(labels) or
                    re.search(r"(?<![a-z])(?:OPN?|DNS|DNF|DQ|DSQ)(?![a-z])|失格|棄権|欠場|非公認|参考", _text(tr), re.I) or
                    any(c.xpath(".//img|.//br|.//table") for c in (cells[2], cells[3], cells[4], cells[7]))):
                continue
            yield _finish(ti, ri, name=_text(cells[3]), team=_text(cells[4]), time=_text(cells[7]),
                          bib=_text(cells[2]), rank=_text(cells[0]), heat=None, event=event,
                          scope="group", phase="final")


def parse(data: bytes, *, layout: str, event: str, pages: list[int]):
    """Yield only supported official time rows with explicit rank and school/team text."""
    if pages != [] or event not in ("5000m", "10000m", "half-marathon", "marathon"):
        raise ValueError("Invalid HTML event or page selection")
    if not isinstance(data, bytes) or not data or b"\x00" in data:
        raise ValueError("Expected HTML bytes")
    text = re.sub(r"^<\?xml[^>]*>", "", _decode(data))
    if not re.search(r"<table\b", text, re.I):
        raise ValueError("No HTML table")
    doc = html.fromstring(text)
    for node in doc.xpath("//script|//style"):
        node.drop_tree()
    tables = doc.xpath("//table")
    if layout in ("jaic", "jaic-region-first"):
        records = _jaic(tables, doc, event, layout == "jaic-region-first")
    elif layout == "athleteranking":
        records = _athlete_ranking(tables, event)
    elif layout == "runnet":
        records = _runnet(tables, event)
    else:
        raise ValueError("Unknown HTML layout")
    results = [r for r in records if r is not None]
    if not results:
        raise ValueError("No ranked finishes in the requested event")
    return results

