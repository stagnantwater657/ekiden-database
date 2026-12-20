"""Re-read reviewed men's web score sheets. No inference from the queue or filename."""
import hashlib
import json
import re
from urllib.parse import urlsplit

from lxml import html

if __package__:
    from .performance_html import _cells, _decode, _lines, _norm, _rows, _text
else:
    from performance_html import _cells, _decode, _lines, _norm, _rows, _text


TRACK = {"5000m", "10000m"}
ROAD = {"half-marathon", "marathon"}
INVALID = re.compile(r"\b(?:OPN?|OPEN|PM|DN[FS]|D[S]?Q)\b|参考|棄権|失格|非公認|欠場|ペースメ[ーイ]", re.I)
GRADE = re.compile(r"\s*\((?:[DM]?\d{1,2}|-)(?:年)?\)$")
NOTES = {"", "Q", "q", "Q/PB", "q/PB", "PB", "GR", "NGR", "NCR"}


def check(valid, reason):
    if not valid:
        raise ValueError(reason)


def finish(event, ti, ri, name, school, time, rank, *, heat=None, scope="overall", phase="final"):
    name = GRADE.sub("", _norm(name))
    school = _norm(school)
    if (not name or not school or INVALID.search(name + " " + school)
            or re.search(r"[\x00-\x1f?\ufffd\ue000-\uf8ff()]", name + school)):
        return
    if rank and not re.fullmatch(r"[1-9]\d*", rank):
        return
    if event in TRACK:
        if not re.fullmatch(r"\d\d:[0-5]\d\.\d{1,3}", time):
            return
    elif event in ROAD:
        if not re.fullmatch(r"[0-9]:[0-5]\d:[0-5]\d", time):
            return
    else:
        return
    yield dict(locator=f"table/{ti}/row/{ri}", name=name, team=school, time=time,
               rank=int(rank) if rank else None, heat=heat,
               rank_scope=scope if rank else "unknown", round=phase)


def reviewed_tsukuba_glyph(entry, table, row, cells, name_column, images):
    """Keep the printed text for this verified image glyph and link the raw row."""
    return (
        entry["sha256"] == "3c8fb16786705cfaf9389e1ceeb7244c850a60b3a11f1a3a8d8615e76c586687"
        and entry["url"] == "https://www.kgrr.org/event/event/2024/the103rd/rel063.html"
        and entry["event"] == "5000m"
        and entry["date"] == "2024-05-12"
        and (table, row, name_column) == (2, 39, 3)
        and len(images) == 1
        and cells[name_column].xpath(".//img") == images
        and images[0].get("src") == "9512.gif"
        and [_text(c) for c in cells] ==
            ["38", "20", "470", "田 海渡 (4)", "ヨシダ カイト", "筑波大学 連", "14:27.19", ""]
    )


def jaic(doc, entry):
    event, url = entry["event"], urlsplit(entry["url"])
    headings, titles = doc.xpath("//h1"), doc.xpath("//title")
    check(len(headings) == len(titles) == 1 and _text(headings[0]) == _text(titles[0]),
          "Ambiguous JAIC heading")
    distance = "ハーフマラソン" if event == "half-marathon" else event
    match = re.fullmatch(
        r"男子(?: ?(?P<division>第?[1-9]\d*部|兵庫支部|大阪支部)|高校・一般|中学・高校・一般|共通)? "
        + distance + r" (?P<phase>決 ?勝|予選|タイムレース)(?:(?P<heat>[1-9]\d*)組|(?P<total>総合結果))?",
        _text(headings[0]))
    check(match and event in TRACK | {"half-marathon"}, "JAIC event mismatch")
    phase = {"予選": "heat", "タイムレース": "timed-final"}.get(match["phase"], "final")
    # A division or regional branch has its own rankings but is not a numbered heat.
    group = int(match["heat"]) if match["heat"] else None
    aggregate = bool(match["total"])
    region_first = "/member/" in url.path or "/spring%20games/" in url.path
    found = False
    for ti, tab in enumerate(doc.xpath("//table"), 1):
        rows = _rows(tab)
        if not rows:
            continue
        header = _cells(rows[0])
        labels = [_text(c) for c in header]
        if not labels or labels[0] != "順位" or "コメント" not in labels:
            continue
        prefix = ["順位", "ORD.", "No."] if labels[1:2] == ["ORD."] else ["順位", "No."]
        check(not found and labels == prefix + ["氏名", "所属", "記録", "コメント"] +
              (["組", "着"] if aggregate else []), "Unexpected JAIC result columns")
        found = True
        col = len(prefix)
        span = header[col].get("colspan", "1")
        check(span in {"1", "2"}, "Malformed JAIC name column")
        sc = col + int(span)
        for ri, tr in enumerate(rows[1:], 2):
            c = _cells(tr)
            if len(c) != len(header) + int(span) - 1 or tr.xpath(".//th|.//table"):
                continue
            images = tr.xpath(".//img")
            if images and not reviewed_tsukuba_glyph(entry, ti, ri, c, col, images):
                continue
            if not _text(c[0]).isdigit() or _text(c[sc + 2]) not in NOTES:
                continue
            names, teams, times = map(_lines, (c[col], c[sc], c[sc + 1]))
            if not names or not teams or not times:
                continue
            if len(times) == 2 and times[1] and not re.fullmatch(r"\[\d\d:\d\d\.\d{3}\]", times[1]):
                continue
            heat = group
            rank = _text(c[0])
            if aggregate:
                sub = re.fullmatch(r"([1-9]\d*)組", _text(c[-2]))
                order = re.fullmatch(r"([1-9]\d*)着", _text(c[-1]))
                if not sub or not order:
                    continue
                heat, rank = int(sub[1]), order[1]
            yield from finish(event, ti, ri, names[0], teams[-1 if region_first else 0], times[0],
                              rank, heat=heat, phase=phase,
                              scope="group" if heat or match["division"] else "overall")
    check(found, "Missing JAIC finish table")


def ranking(doc, entry):
    event = entry["event"]
    tables = [(i, t) for i, t in enumerate(doc.xpath("//table"), 1)
              if t.get("class") == "r_res_table" and t.xpath('.//tr[starts-with(@id,"id_result_")]')]
    check(tables and event in TRACK, "Ambiguous ranking sheet")
    _, table = tables[0]
    rows = _rows(table)
    check(len(rows) >= 5 and re.fullmatch(
        r"男子 (?:(?:対校|共通|対抗種目|高校・一般|中学・高校・一般) )?" + event, _text(rows[0])),
        "Ranking event mismatch")
    title = re.fullmatch(r"(タイムレース)?決勝(?:1~([1-9]\d*)組 \(総合結果\)| 予選)?", _text(rows[1]))
    check(title, "Unrecognized ranking round")
    # The second row is phase navigation. The third labels the active results.
    check(_text(rows[2]).startswith("タイムレース決勝" if title[1] else "決勝"),
          "Unexpected active phase")
    phase = "timed-final" if title[1] else "final"
    seen = []
    active = False
    heat = None
    wins = set()
    ranked = []
    all_rows = ((ti, ri, tr) for ti, tab in tables for ri, tr in enumerate(_rows(tab), 1))
    for ti, ri, tr in all_rows:
        cells = _cells(tr)
        v = [_text(c) for c in cells]
        if len(v) == 1:
            sub = re.fullmatch(r"([1-9]\d*)組(?: \[\d\d:\d\d\])?", v[0])
            heat = int(sub[1]) if sub else None
            active = False
        elif tr.xpath("./th"):
            active = heat is not None and v == ["順位", "Ord.", "氏名", "所属", "記録", "備考"]
            if active:
                seen.append(heat)
        elif active and len(v) == 6 and tr.get("id", "").startswith("id_result_"):
            rank, _, athlete, school, mark, comment = v
            if not rank.isdigit() or comment not in NOTES:
                continue
            if rank == "1":
                wins.add(heat)
            name = athlete.partition(":")[0]
            if entry["url"].endswith("gid=zha12024024"):
                school = school.rsplit("・", 1)[0]
            else:
                school = re.sub(r"^(?:学連|道央|札幌|道北|函館|釧路|室蘭|小樽|十勝|日胆|北見|苫小牧|空知|南部|旭川)・",
                                "", school)
            ranked.extend(finish(event, ti, ri, name, school, mark, rank, heat=heat,
                                 phase=phase, scope="group"))
    check(seen == list(range(1, int(title[2] or "1") + 1)), "Unverified ranking heats")
    if len(seen) > 1 and len(wins) == 1 and len({r["rank"] for r in ranked}) == len(ranked):
        for row in ranked:
            row["rank_scope"] = "overall"
    else:
        check(wins == set(seen), "Ambiguous ranking scope")
    yield from ranked


def runnet(doc, entry):
    event = entry["event"]
    check(event in ROAD, "Expected a road race")
    for ti, table in enumerate(doc.xpath("//table"), 1):
        headings = table.xpath("preceding::h2[1]")
        if not headings:
            continue
        heading = _text(headings[0])
        if "男子" not in heading or re.search(r"女子|リレー|車いす|ペア|[0-9]+[kK]|キロ", heading):
            continue
        if event == "half-marathon":
            if "ハーフ" not in heading and "新潟ハーフマラソン" not in entry["meet_name"]:
                continue
        elif "ハーフ" in heading or not re.search(r"フル|マラソン", heading):
            continue
        lines = _rows(table)
        labels = [_text(c) for c in _cells(lines[0])] if lines else []
        check(len(labels) == 12 and labels[0].startswith("種目別順位")
              and labels[2:5] == ["Bib.", "氏名", "チーム"] and labels[7] == "グロスタイム",
              "Unverified gross finish column")
        for ri, tr in enumerate(lines[1:], 2):
            v = [_text(c) for c in _cells(tr)]
            if len(v) == 12 and v[0].isdigit() and not INVALID.search(_text(tr)):
                yield from finish(event, ti, ri, v[3], v[4], v[7], v[0], scope="group")


def tokyo(doc, entry):
    check(entry["event"] == "10000m" and "男子 10000m決勝完了" in _text(doc)
          and len(doc.xpath("//table")) == 2, "Not an official men's 10000m final")
    for ri, tr in enumerate(_rows(doc.xpath("//table")[1]), 1):
        v = [_text(c) for c in _cells(tr)]
        if len(v) == 5 and v[0].isdigit():
            yield from finish("10000m", 2, ri, v[2], v[4].split("・")[0], v[1], v[0])


def akabane(doc, entry):
    check(entry["event"] == "half-marathon", "Expected a half marathon")
    table = doc.xpath("//table")[0]
    check("フィニッシュタイム" in _text(table), "Missing finish heading")
    for ri, tr in enumerate(_rows(table), 1):
        v = [_text(c) for c in _cells(tr)]
        if len(v) == 6 and "ハーフ" in v[0] and "男子" in v[0] and v[1].isdigit():
            yield from finish(entry["event"], 1, ri, v[4], v[5], v[2], v[1], scope="group")


def waseda(doc, entry):
    event = entry["event"]
    check(event in TRACK and "早稲田大学競走部" in _text(doc), "Invalid Waseda result")
    for ti, table in enumerate(doc.xpath("//table"), 1):
        label = table.xpath("preceding::*[1]")
        if not label or _text(label[0]) != event:
            continue
        rows = _rows(table)
        check(rows and [_text(c) for c in _cells(rows[0])] ==
              ["組レーン", "氏名", "記録", "順位・コメント"], "Unexpected Waseda layout")
        for ri, tr in enumerate(rows[1:], 2):
            v = [_text(c) for c in _cells(tr)]
            if len(v) != 4 or INVALID.search(" ".join(v)):
                continue
            group = re.fullmatch(r"(?:(\d+)組)?\s*\d+レーン", v[0])
            mark = re.fullmatch(r"(\d\d:\d\d\.\d\d)\s*(?:PB|SB)?", v[2])
            rank = re.fullmatch(r"(\d+)着", v[3])
            if group and mark and rank:
                yield from finish(event, ti, ri, v[1], "早稲田大学", mark[1], rank[1],
                                  heat=int(group[1]) if group[1] else None, scope="group")


def half_report(doc, entry):
    check(entry["event"] == "half-marathon", "Expected a half marathon")
    school = {"juntendo-longdistance.com": "順天堂大学", "soka-ekiden.com": "創価大学",
              "www.cgu.ac.jp": "中央学院大学", "www.kokugakuin.com": "國學院大學"}[urlsplit(entry["url"]).hostname]
    year, month, day = map(int, entry["date"].split("-"))
    for ti, table in enumerate(doc.xpath("//table"), 1):
        rows = _rows(table)
        if school == "中央学院大学":
            prev = table.xpath("preceding::*")[-7:]
            if (not prev or _text(prev[-1]) != "ハーフマラソン"
                    or not any(f"{year}年{month}月{day}日" in _text(item) for item in prev)):
                continue
        elif school == "創価大学":
            if not any(_text(el) == "【ハーフマラソン】" for el in table.xpath("preceding::*")[-5:]):
                continue
        elif ti != 1:
            continue
        if school == "順天堂大学":
            check(rows and "ハーフマラソン" in _text(rows[0]), "Missing half-marathon heading")
        elif school == "創価大学":
            check(rows and [_text(c) for c in _cells(rows[0])][:5] ==
                  ["順位", "選手名", "大学名", "学年", "記録"], "Unverified Soka record column")
        elif school == "國學院大學":
            check(len(rows) > 1 and "ハーフマラソン" in _text(rows[1]), "Missing half-marathon heading")
        for ri, tr in enumerate(rows, 1):
            v = [_text(c) for c in _cells(tr)]
            if INVALID.search(" ".join(v)):
                continue
            if school == "順天堂大学" and len(v) == 5:
                rank = re.fullmatch(r"(\d+)[位着]", v[0])
                name = v[1]
                clock = re.fullmatch(r"1:(\d\d)[’'](\d\d)", v[3])
                if not rank:
                    continue
            elif school == "創価大学" and len(v) >= 5 and v[2] == school:
                rank = re.fullmatch(r"(\d+)[着位]", v[0])
                name = v[1]
                clock = re.fullmatch(r"1時間(\d\d)分(\d\d)秒", v[4])
                if not rank:
                    continue
            elif school == "中央学院大学" and len(v) in (2, 3):
                rank = re.search(r"(\d+)位", v[0] if len(v) == 3 else v[-1])
                name = re.sub(r"[①②③④]$", "", _cells(tr)[-2].text_content().strip())
                clock = re.match(r"""1:(\d\d)'(\d\d)\"""", v[-1])
            elif school == "國學院大學" and len(v) == 4 and v[0] in ("", "ハーフマラソン"):
                rank = None
                name = v[1]
                clock = re.fullmatch(r"1:(\d\d)’(\d\d)”", v[3])
            else:
                continue
            if clock:
                yield from finish(entry["event"], ti, ri, name, school,
                                  f"1:{clock[1]}:{clock[2]}", rank[1] if rank else "")


def park_confirmed_half(doc, entry):
    """Read the eight bibs with independently confirmed organizer certificates."""
    approved_bibs = {"2003", "2001", "2009", "2010", "2011", "2004", "2006", "2007"}
    check(entry["event"] == "half-marathon" and entry["date"] == "2025-02-15"
          and entry["url"] == "https://timesync.jp/beeassist/250215/race.php/cate1/5/",
          "Unapproved Park half-marathon")
    check(any(_norm(text) == "ハーフマラソン 男子" for text in doc.xpath("//body//text()")),
          "Missing men's half-marathon category")
    tables = doc.xpath("//table")
    check(len(tables) == 1 and "race_table" in tables[0].get("class", "").split(),
          "Unexpected Park results table")
    rows = _rows(tables[0])
    check(rows and [_text(cell) for cell in _cells(rows[0])] == ["順位", "氏名", "距離", "記録", "前との差"],
          "Missing organizer timing columns")
    seen = set()
    for position, row in enumerate(rows[1:], 2):
        values = [_text(cell) for cell in _cells(row)]
        if not values or len(values) < 2:
            continue
        identity = re.fullmatch(r"No\.([1-9]\d*) (.+)", values[1])
        if identity is None or identity[1] not in approved_bibs:
            continue
        bib, name = identity.groups()
        check(len(values) == 5 and values[2] == "21.0975km" and bib not in seen,
              "Invalid certified Park finish")
        ranks = list(finish(entry["event"], 1, position, name, "未記載", values[3], values[0]))
        check(len(ranks) == 1 and ranks[0]["rank"] is not None, "Invalid Park gun time or rank")
        seen.add(bib)
        yield dict(ranks[0], bib=bib)
    check(seen == approved_bibs, "Missing certified Park bib")


def juntendo_verified_half(doc, entry):
    """The school report whose half-marathon distance is confirmed separately."""
    race = {
        "2025-02-16": "2025リバーサイドさかえドラムマラソン",
    }.get(entry["date"])
    check(race is not None and entry["event"] == "half-marathon", "Unreviewed Juntendo race")
    title = race
    headings = [_text(node) for node in doc.xpath("//title")]
    check(headings == [title + "|順天堂大学駅伝ホームページ"], "Wrong Juntendo race title")
    tables = doc.xpath("//table")
    check(len(tables) == 1, "Ambiguous Juntendo results table")
    rows = _rows(tables[0])
    check(len(rows) > 2 and [_text(c) for c in _cells(rows[1])] ==
          ["着順", "名前", "学年", "タイム", "備考"], "Unknown Juntendo results headings")
    for position, row in enumerate(rows[2:], 3):
        cells = [_text(c) for c in _cells(row)]
        check(len(cells) == 5, "Malformed Juntendo finish row")
        rank, name, grade, time, note = cells
        if INVALID.search(" ".join(cells)):
            continue
        ordinal = re.fullmatch(r"([1-9]\d*)着", rank)
        clock = re.fullmatch(r"(\d{2,3}):([0-5]\d)", time)
        check(ordinal and clock and re.fullmatch(r"[1-6]", grade) and not note,
              "Unverified Juntendo finish row")
        hours, minutes = divmod(int(clock[1]), 60)
        yield from finish(entry["event"], 1, position, name, "順天堂大学",
                          f"{hours}:{minutes:02}:{clock[2]}", "")


def gakushuin(doc, entry):
    check(entry["event"] == "10000m", "Expected 10000m university report")
    year, month, day = map(int, entry["date"].split("-"))
    check(str(year) in _text(doc.xpath("//title")[0]), "Wrong school year")
    for ti, table in enumerate(doc.xpath("//table"), 1):
        prior = [_text(el) for el in table.xpath("preceding::*")[-7:]]
        if ("東京大学長距離競技会" not in prior
                or not any(v.startswith(f"{month}月{day}日(") for v in prior)):
            continue
        active = False
        for ri, tr in enumerate(_rows(table), 1):
            v = [_text(c) for c in _cells(tr)]
            if len(v) != 3:
                active = False
                continue
            if v[0]:
                active = v[0] == "10000m"
            if active:
                yield from finish(entry["event"], ti, ri, v[1], "学習院大学", v[2], "")


def prose(doc, entry):
    event = entry["event"]
    host = urlsplit(entry["url"]).hostname
    text = _text(doc)
    if host == "www.nda.ac.jp":
        check(event == "5000m" and "防衛大学校" in text, "Unexpected NDA report")
        body = text.split("男子 5000m ", 1)[-1].partition(" 男子 400mH")[0]
        check("男子 5000m " in text and " 男子 400mH" in text, "Unknown NDA event range")
        group = None
        pattern = r'(?:(\d+)組 *)?(\d+)位 ([^0-9()]+)\(\d\) (\d\d)\'(\d\d)"(\d\d)'
        for ri, m in enumerate(re.finditer(pattern, body), 1):
            group = int(m[1]) if m[1] else group
            check(group, "Missing group")
            yield from finish(event, 1, ri, m[3], "防衛大学校", f"{m[4]}:{m[5]}.{m[6]}",
                              m[2], heat=group, scope="group")
    elif host == "doshishatf.jimdoweb.com":
        check(event == "5000m" and "慶應義塾大学対同志社大学対校" in text, "Unexpected dual meet")
        for pi, p in enumerate(doc.xpath("//p"), 1):
            block = _text(p)
            if not block.startswith("[男子総合得点]") or " 5000m " not in block:
                continue
            body, delim, _ = block.split(" 5000m ", 1)[1].partition(" 110mH")
            check(delim and "女子" not in body, "Ambiguous dual meet section")
            for m in re.finditer(r'(\d+)着 同大 (\S+)\(\d\) (\d\d)\'(\d\d)"(\d\d)', body):
                yield from finish(event, pi, int(m[1]), m[2], "同大", f"{m[3]}:{m[4]}.{m[5]}", m[1])
    elif host == "www.fuji-u.ac.jp":
        check(event == "10000m" and "富士大学" in text, "Unexpected Fuji result")
        for pi, p in enumerate(doc.xpath("//p"), 1):
            prev = p.xpath("preceding-sibling::p[1]")
            if not prev or _text(prev[0]) != "男子10000m":
                continue
            m = re.fullmatch(r"(\S+)\(\d年\) 第(\d+)位(\d\d)分(\d\d)秒(\d\d) 自己新記録", _text(p))
            if m:
                yield from finish(event, pi, 1, m[1], "富士大学", f"{m[3]}:{m[4]}.{m[5]}", m[2])


def tokyo_meet(data, entry):
    check(entry["event"] == "5000m", "Wrong dual-meet event")
    report = json.loads(data)["children"][6]["children"][0]["content"]["data"]
    lines = [_norm(s) for s in report.split("<br>")]
    check(lines[0] == "3. 一橋戦試合結果" and lines.count("男子5000m決勝") == 1,
          "Missing Tokyo-Hitotsubashi result heading")
    start = lines.index("男子5000m決勝") + 1
    for ri, line in enumerate(lines[start:], start + 1):
        if not line:
            break
        m = re.fullmatch(r"(\d+) (.+?)\(\d年\) (東京大|一橋大) (\d\d:\d\d\.\d\d)(?: 大会新)?", line)
        if m:
            for row in finish(entry["event"], 1, ri, m[2], m[3], m[4], m[1]):
                row["locator"] = f"children/6/children/0/content/data/line/{ri}"
                yield row


def decode_ranking(data):
    # The timer uses Windows code page 51932. Its vendor rows are not JIS X 0213.
    # Resolve only observed NEC-selected IBM extensions, at actual decode errors.
    extensions = {b"\xfa\xf3": b"\xed\xf1", b"\xf9\xf5": b"\xed\x95", b"\xfc\xe2": b"\xee\xe0"}
    chunks = []
    while data:
        try:
            chunks.append(data.decode("euc_jp"))
            break
        except UnicodeDecodeError as exc:
            chunks.append(data[:exc.start].decode("euc_jp"))
            token = data[exc.start:exc.start + 2]
            chunks.append(extensions[token].decode("cp932") if token in extensions else "\ufffd")
            data = data[exc.start + (2 if 0xf9 <= token[0] <= 0xfe else 1):]
            check(len(chunks) <= 512, "Too many malformed character sequences")
    return "".join(chunks)


def akabane_university_2023(doc, entry):
    check(entry["event"] == "half-marathon" and entry["date"] == "2023-01-15",
          "Expected the 2023 Akabane half marathon")
    tables = doc.xpath("//table")
    anchors = doc.xpath("//a[@name='half_univ_mens']")
    check(len(anchors) == 1 and "フィニッシュタイム" in _text(tables[0]),
          "Missing exact Akabane university partition")
    tab = anchors[0].xpath("ancestor::table[1]")
    check(len(tab) == 1 and tab[0] is tables[0], "Unexpected Akabane table")
    active = False
    for ri, tr in enumerate(_rows(tab[0]), 1):
        if anchors[0] in tr.iterdescendants():
            active = True
        if not active:
            continue
        v = [_text(c) for c in _cells(tr)]
        if len(v) != 6 or v[0] != "ハーフ男子大学生":
            break
        if v[1].isdigit() and v[3].isdigit():
            yield from finish(entry["event"], 1, ri, v[4], v[5], v[2], v[1], scope="group")


def hiroshima_economics_team(doc, entry):
    check(entry["event"] in TRACK and entry["date"].startswith("2023-")
          and any("広島経済大学陸上競技部" in _text(t) for t in doc.xpath("//title")),
          "Unexpected Hiroshima Economics team release")
    header = ["出場種目", "記録", "風速", "氏名", "学年", "所属学科", "備考"]
    found = False
    remaining = 0
    for ti, tab in enumerate(doc.xpath("//table"), 1):
        rows = _rows(tab)
        if not rows or [_text(c) for c in _cells(rows[0])] != header:
            continue
        for ri, row in enumerate(rows[1:], 2):
            cells = _cells(row)
            if remaining:
                if len(cells) != 6:
                    raise ValueError("Unexpected continuation in team results")
                remaining -= 1
            elif len(cells) == 7 and _text(cells[0]) == entry["event"]:
                check(not found, "Ambiguous team result")
                found = True
                span = cells[0].get("rowspan", "1")
                check(span.isdecimal() and 1 <= int(span) <= 150, "Invalid team row span")
                remaining = int(span) - 1
                cells = cells[1:]
            else:
                continue
            time, _, name, grade, faculty, note = map(_text, cells)
            mark = re.fullmatch(r"(\d{1,2})'(\d{2})\"(\d{2})", time)
            if not mark or not grade.isdecimal() or not faculty or INVALID.search(note):
                continue
            # Team sheets do not specify whether the printed places are group or overall places.
            placing = re.fullmatch(r"([1-9]\d*)位", note)
            yield from finish(entry["event"], ti, ri, name, "広島経済大学",
                              f"{int(mark[1]):02}:{mark[2]}.{mark[3]}",
                              placing[1] if placing else "", scope="unknown")
        check(remaining == 0, "Incomplete team result")
    check(found, "Missing target team event")


ADAPTERS = {
    "rescan-html-akabane-2023": (akabane_university_2023, {"jaaf-kitaku.tokyo"}),
    "team-rescan-html-hue-2023": (hiroshima_economics_team, {"www.hue.ac.jp"}),
    "rescan-html-dual": (tokyo_meet, {"storage.googleapis.com"}),
    "team-rescan-html-gakushuin": (gakushuin, {"gakushuin-tandf.jimdofree.com"}),
    "team-rescan-html-prose": (prose, {"www.nda.ac.jp", "doshishatf.jimdoweb.com", "www.fuji-u.ac.jp"}),
    "rescan-html-tokyo": (tokyo, {"uttf-sokuho.web.app"}),
    "rescan-html-akabane": (akabane, {"akabane-hm.tokyo"}),
    "team-rescan-html-waseda": (waseda, {"waseda-ac.jp"}),
    "team-rescan-html-half": (half_report, {"juntendo-longdistance.com", "soka-ekiden.com",
                                                "www.cgu.ac.jp", "www.kokugakuin.com"}),
    "team-rescan-html-juntendo-verified": (juntendo_verified_half, {"juntendo-longdistance.com"}),
    "rescan-html-park-confirmed": (park_confirmed_half, {"timesync.jp"}),
    "rescan-html-jaic": (jaic, {"gold.jaic.org", "www.jaaf.info", "www.kgrr.org", "www.oaaa.jp", "iuau.jp", "www.iuau.jp"}),
    "rescan-html-ranking": (ranking, {"games.athleteranking.com"}),
    "rescan-html-runnet": (runnet, {"result.one.runnet.jp"}),
}


def parse(data, entry):
    """The parent catalogue pins the event, date, publisher and approved original bytes."""
    check(hashlib.sha256(data).hexdigest() == entry["sha256"], "Changed HTML source")
    check(entry["layout"] in ADAPTERS and not entry["pages"], "Unknown HTML partition")
    adapter, hosts = ADAPTERS[entry["layout"]]
    url = urlsplit(entry["url"])
    check(url.scheme == "https" and url.netloc in hosts, "Unexpected result page host")
    if adapter == tokyo_meet:
        result = list(adapter(data, entry))
        check(result, "Missing Tokyo-Hitotsubashi results")
        return result
    doc = html.fromstring(decode_ranking(data) if adapter == ranking else _decode(data))
    for node in doc.xpath("//script|//style"):
        node.drop_tree()
    rows = list(adapter(doc, entry))
    if adapter == prose:
        for row in rows:
            row["locator"] = row["locator"].replace("table/", "section/")
    check(rows, "Missing supported results")
    return rows
