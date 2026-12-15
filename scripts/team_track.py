"""Men's track finishes in the reviewed university reports.

The document gate pins each snapshot and partition. Locators count all tables
or paragraphs in the document, and all direct rows or BR-delimited lines in
their parent, starting at one. Filtering never renumbers evidence.
"""
import re

if __package__:
    from .performance_html import _cells, _rows, html
else:
    from performance_html import _cells, _rows, html


_MEETS = {"2026-10-24": ("252", "土"), "2026-11-15": ("253", "日"),
          "2026-11-29": ("254", "日")}
_CHALLENGE = "TOKAI DISTANCE CHALLENGE produced by Nike (第252回競技会)"
_NAME = r"(?P<name>[一-龯々ぁ-んァ-ヺー ]+)"
_PLACE = r"(?P<rank>[1-9][0-9]*)着"
_CLOCK = r"(?P<time>[0-9]{2}:[0-5][0-9]\.[0-9]{2})"
_JAPANESE = r"(?P<time>[0-9]{2}分[0-5][0-9]秒[0-9]{2})"
_NOTES = {"", "PB", "SB", "☆PB", "☆PB☆関東インカレB標準突破"}


def _text(node):
    # Preserve the original glyphs, including circled year-of-study markers.
    return " ".join(node.text_content().split())


def _one(nodes):
    if len(nodes) != 1:
        raise ValueError("Missing or ambiguous team report section")
    return nodes[0]


def _check(actual, expected):
    if actual != expected:
        raise ValueError("Mismatched team report heading, date or columns")


def _finish(team, locator, heat, name, rank, time):
    mark = time.replace("分", ":").replace("秒", ".").replace("’", ":").replace("″", ".")
    if (not re.fullmatch(_CLOCK, mark) or mark == "00:00.00" or
            not re.fullmatch(_NAME, name) or not name.strip() or
            re.search("棄権|失格|欠場|参考|非公認|ペースメーカー", name)):
        return None
    return dict(team=team, locator=locator, heat=heat, name=name.strip(), rank=int(rank),
                time=mark, rank_scope="group" if heat else "unknown")


def _lines(doc, paragraphs):
    numbers = {p: i for i, p in enumerate(doc.xpath("//p"), 1)}
    for p in paragraphs:
        lines = [p.text or ""]
        for item in p:
            if item.tag == "br":
                lines.append("")
            else:
                lines[-1] += item.text_content()
            lines[-1] += item.tail or ""
        for j, line in enumerate(lines, 1):
            yield f"p/{numbers[p]}/line/{j}", " ".join(line.split())


def _tokai(doc, layout, date, title, event):
    main = _one(doc.xpath('//div[@class="main blog"]'))
    heading = _CHALLENGE if layout == "team-329" else title
    _check(_text(_one(main.xpath("./h1"))), heading)
    _check(_text(_one(main.xpath('.//span[@class="date"]'))), date.replace("-", "."))
    block = _one(main.xpath('./div[@class="block"][p]'))
    paragraphs = block.xpath("./p")
    _check(_text(paragraphs[0]), heading + "大会結果報告")
    if layout == "team-329":
        pattern = rf"{_PLACE} {_NAME}\([1-4]\) {_CLOCK}(?: PB)?"
        group = r"・?([1-9][0-9]*)組"
    else:
        pattern = rf"{_NAME}[①②③④] {_PLACE} {_CLOCK}(?: PB)?"
        group = r"\[([1-9][0-9]*)組\]"
    active, heat = False, None
    for locator, line in _lines(doc, paragraphs[1:]):
        if match := re.fullmatch(group, line):
            heat = int(match[1])
        elif line.startswith(("【", "[")):
            active, heat = line in (f"[男子{event}]", f"【男子{event}】"), None
        elif line.endswith(("組", "組]")):
            heat = None
        elif active and heat and (match := re.fullmatch(pattern, line)):
            yield _finish("東海大学", locator, heat, **match.groupdict())


def _nodai(doc, date, title, day, event):
    _check(_text(_one(doc.xpath("//h1"))), "☆" + title)
    published = _one(doc.xpath('//meta[@property="article:published_time"]/@content'))
    _check(published[:4], date[:4])
    paragraphs = doc.xpath('//div[@class="entry-content"]/p')
    if len(paragraphs) < 3:
        raise ValueError("Missing race report")
    _check(_text(paragraphs[0]), day + "に秦野カルチャーパークにて行われました、")
    _check(_text(paragraphs[1]), title + "に出場した選手の結果をご報告いたします。")
    pattern = rf"{_NAME}[①②③④] {_JAPANESE} \({_PLACE}\)(?: PB🌟)?"
    active, heat = False, None
    for locator, line in _lines(doc, paragraphs[2:]):
        if line.startswith("◆"):
            active, heat = line == "◆" + event, None
        elif line.endswith(("組", "着")):
            # A standalone 着 is not a heat. Never inherit the prior group.
            group = re.fullmatch(r"([1-9][0-9]*)組", line)
            heat = int(group[1]) if group else None
        elif active and (match := re.fullmatch(pattern, line)):
            yield _finish("東京農業大学", locator, heat, **match.groupdict())


def _toyo(doc, day, event):
    _check(_text(_one(doc.xpath("//h1"))), "2026年度")
    heading = "【" + _CHALLENGE.replace(" (", "（").replace(")", "）") + "】"
    section = _one([s for s in doc.xpath("//section")
                    if [_text(h).replace(" 】", "】") for h in s.xpath(".//h2")] == [heading]])
    paragraphs = section.xpath(".//p")
    _check(_text(_one(paragraphs[:1])), day)
    pattern = rf"{_PLACE} {_NAME} {_JAPANESE}(?: PB| 初)?"
    heat = None
    for locator, line in _lines(doc, paragraphs[1:]):
        if line.startswith("〈"):
            group = re.fullmatch(rf"〈男子{event} ([1-9][0-9]*)組〉", line)
            heat = int(group[1]) if group else None
        elif heat and (match := re.fullmatch(pattern, line)):
            yield _finish("東洋大学", locator, heat, **match.groupdict())


def _aoyama(doc, date, title, event):
    _check(_text(_one(doc.xpath('//a[@class="side-year-btn active"]'))), date[:4])
    card = _one([c for c in doc.xpath('//div[@class="race-card"]')
                 if [_text(n) for n in c.xpath('.//span[@class="race-name"]')] == [title]])
    _check(_text(_one(card.xpath('.//span[@class="race-date-label"]'))), date[5:].replace("-", "."))
    tables = doc.xpath("//table")
    for group in card.xpath('./div[@class="heat-group"]'):
        head = _one(group.xpath('./div[@class="heat-header"]'))
        if ([_text(n) for n in head.xpath('./span[@class="heat-event"]')] != [event] or
                [_text(n) for n in head.xpath('./span[@class="heat-gender men"]')] != ["男子"]):
            continue
        badge = head.xpath('./span[starts-with(@class,"heat-badge")]')
        key = _text(_one(badge)) if badge else ""
        table = _one(group.xpath('./table[@class="track-table"]'))
        ti = tables.index(table) + 1
        for ri, row in enumerate(_rows(table), 1):
            if row.get("class") == "tk-heat-divider":
                key = _text(row)
                continue
            heat = re.fullmatch(r"([1-9][0-9]*)組", key)
            cells = _cells(row)
            if (not heat or row.get("class") != "tk-row" or len(cells) != 3 or
                    cells[1].get("class") != "tk-time-cell" or _text(cells[2]) not in _NOTES):
                continue
            # Some athletes have no profile link, but all have a grade suffix.
            athlete = re.fullmatch(rf"([1-9][0-9]*) {_NAME}[1-4]年", _text(cells[0]))
            if athlete:
                yield _finish("青山学院大学", f"table/{ti}/row/{ri}", int(heat[1]),
                              athlete["name"], athlete[1], _text(cells[1]))


def _wordpress(doc, date, title, weekday, event, shiba):
    heading = _text(_one(doc.xpath("//h1")))
    if shiba:
        _check(heading, f"{title}（{date[5:].replace('-', '/')}）")
        _check(_one(doc.xpath('//time[@class="p-date"]/@datetime'))[:4], date[:4])
        labels = ["種目", "順位", "氏名（学年）", "タイム", "備考"]
    else:
        _check(heading, f"{date.replace('-', '/')}({weekday}) {title}")
        labels = ["組・種目", "氏名", "順位", "記録", "備考"]
    rows = _rows(_one(doc.xpath("//table")))
    _check([_text(c) for c in _cells(_one(rows[:1]))], labels)
    heat = None
    for ri, row in enumerate(rows[1:], 2):
        cells = [_text(c) for c in _cells(row)]
        if len(cells) != 5:
            heat = None
            continue
        key, second, third, clock, note = cells
        if shiba:
            place = re.fullmatch(rf"第([1-9][0-9]*)組 {_PLACE}", second)
            heat = int(place[1]) if key == event and place else None
            athlete = re.fullmatch(rf"{_NAME}（[1-4]）", third)
        else:
            if key:
                group = re.fullmatch(rf"男子{event}([1-9][0-9]*)組目", key.replace("ｍ", "m"))
                heat = int(group[1]) if group else None
            place = re.fullmatch(_PLACE, third)
            athlete = re.fullmatch(rf"{_NAME}\([1-4]年\)", second)
        if heat and place and athlete and note in _NOTES:
            yield _finish("芝浦工業大学" if shiba else "立教大学", f"table/1/row/{ri}",
                          heat, athlete["name"], place["rank"], clock)


def _koshin(doc, layout):
    """Reports identify the dates of the meet, not the race day."""
    if layout == "team-koshin-ibaraki":
        _check(_text(_one(doc.xpath("//title"))), "8/26,27 第75回 関東甲信越大学体育大会 - 茨城大学陸上競技部")
        rows = _rows(_one(doc.xpath("(//table)[1]")))
        if not rows:
            raise ValueError("Missing men's results table")
        _check([_text(c) for c in _cells(rows[0])], ["種目", "名前", "記録", "備考"])
        first = _one([i for i, row in enumerate(rows)
                      if _cells(row) and _text(_cells(row)[0]) == "男子5000m決勝"])
        _check(_cells(rows[first])[0].get("rowspan"), "3")
        if first + 3 > len(rows):
            raise ValueError("Incomplete 5000 m section")
        for i in range(first, first + 3):
            cells = [_text(c) for c in _cells(rows[i])]
            name, time, note = cells[1:] if i == first else cells
            # The pinned sheet prints one minute separator as a semicolon.
            time = time.replace(";", ":")
            place = re.fullmatch(r"([1-9][0-9]*)位", note)
            if re.fullmatch(_NAME, name) and re.fullmatch(_CLOCK, time) and (not note or place):
                yield dict(name=name, time=time, team="茨城大学", rank=int(place[1]) if place else None,
                           round="final", locator=f"table/1/row/{i + 1}")
    else:
        _check(_text(_one(doc.xpath("//h1"))), "【結果報告】第75回・2026関東甲信越大学体育大会")
        lines = [_text(p) for p in doc.xpath("//p")]
        men = lines.index("〈男子〉")
        if not men or "2026年8月26（水）、27日（木）" not in lines[men - 1]:
            raise ValueError("Mismatched meet dates")
        start = lines.index("○5000m", men, lines.index("〈女子〉"))
        if start + 2 >= lines.index("〈女子〉"):
            raise ValueError("Missing men's final")
        _check(lines[start + 1], "【決勝】")
        match = re.fullmatch(rf"{_NAME}（体育[1-4]） {_CLOCK} ([1-9][0-9]*)位", lines[start + 2])
        if match:
            yield dict(name=match["name"], team="筑波大学", time=match["time"], rank=int(match[3]),
                       round="final", locator=f"p/{start + 3}")


def parse(data: bytes, entry: dict):
    """Read exactly one reviewed meet and distance, without loading linked pages."""
    layout, date, event = entry["layout"], entry["date"], entry["event"]
    if layout in {"team-koshin-ibaraki", "team-koshin-tsukuba"}:
        _check((date, entry.get("date_end"), event), ("2026-08-26", "2026-08-27", "5000m"))
        rows = list(_koshin(html.fromstring(data.decode("utf-8-sig")), layout))
        if not rows:
            raise ValueError("No valid men's 5000 m finish")
        return rows
    if date not in _MEETS or event not in ("5000m", "10000m") or not data or b"\x00" in data:
        raise ValueError("Unsupported team report")
    number, weekday = _MEETS[date]
    title = f"第{number}回東海大学長距離競技会"
    day = f"{date[5:7]}月{date[-2:]}日({weekday})"
    doc = html.fromstring(data.decode("utf-8-sig"))
    for node in doc.xpath("//script|//style"):
        node.drop_tree()
    if layout == {"252": "team-329", "254": "team-386"}.get(number):
        results = _tokai(doc, layout, date, title, event)
    elif layout == "team-ao":
        results = _aoyama(doc, date, title, event)
    elif layout == "team-toyo" and number == "252":
        results = _toyo(doc, day, event)
    elif layout == "team-nodai" + number:
        results = _nodai(doc, date, title, day, event)
    elif layout == "team-rikkyo" + number or (layout == "team-shiba" and number == "254"):
        results = _wordpress(doc, date, title, weekday, event, layout == "team-shiba")
    else:
        raise ValueError("Unknown team report layout or date")
    rows = [row for row in results if row is not None]
    if not rows:
        raise ValueError("No valid team finishes for this event")
    return rows
