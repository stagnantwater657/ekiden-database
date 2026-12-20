"""Read the pinned 2020 university team reports' original performance rows."""
import re

from lxml import html

if __package__:
    from .performance_html import _cells, _decode, _rows, _text
else:
    from performance_html import _cells, _decode, _rows, _text


HIU = {
    ("hiu85", "10000m"): ("第85回平成国際大学長距離競技会", "*10000m", "12月26日~27日", 4),
    ("hiu85", "5000m"): ("第85回平成国際大学長距離競技会", "*5000m", "12月26日~27日", 10),
    ("koku2", "10000m"): ("国士館大学長距離競技会", "*10000m(12/12)", "12月12日~13日", 3),
    ("koku2", "5000m"): ("国士館大学長距離競技会", "*5000m(12/13)", "12月12日~13日", 26),
    ("hiu84", "10000m"): ("第84回平成国際大学長距離競技会", "*10000m", "11月21日~22日", 11),
    ("hiu84", "5000m"): ("第84回平成国際大学長距離競技会", "*5000m", "11月21日~22日", 2),
    ("koku-oct", "5000m"): ("国士舘大学長距離競技会", "*5000m", "10月31日(土)", 9),
    ("koku-oct", "10000m"): ("国士舘大学長距離競技会", "*10000m", "10月31日(土)", 3),
    ("hiu83", "5000m"): ("第83回平成国際大学長距離競技会", "*5000m", "10月24日(土)", 9),
    ("koku1", "5000m"): ("国士舘大学長距離競技会", "*5000m", "10月3日(土)", 1),
    ("hiu-fall", "10000m"): ("平成国際大学秋季長距離競技会", "*10000m", "9月21日(月・祝)", 15),
    ("niiza", "5000m"): ("新座市競技会", "*5000m", "10月31日(土)", 9),
}
RISSHO = {
    ("hiu85", "10000m"): ("第85回平成国際大学長距離競技会(10000m)", "12.27", 8),
    ("hiu85", "5000m"): ("第85回平成国際大学長距離競技会(5000m)", "12.26", 7),
    ("hiu84", "10000m"): ("第84回平成国際大学長距離競技会", "11.21", 1),
    ("hiu84", "5000m"): ("第84回平成国際大学長距離競技会", "11.21", 4),
    ("koku4", "10000m"): ("第4回国士舘大学競技会", "07.05", 9),
}
JAPANESE_TIME = re.compile(r"(?<![0-9])([0-9]{2})分([0-5][0-9])秒\s*([0-9]{2})(?![0-9])")
KOKUGAKUIN_TIME = re.compile(r"(?<![0-9])([0-9]{2})[’']([0-5][0-9])[”\"]([0-9]{2})(?![0-9])")
HEAT_RANK = re.compile(r"([1-9][0-9]*)組([1-9][0-9]*)[着位]")


def expect(condition, error):
    if not condition:
        raise ValueError(error)


def record(name, school, time, locator, rank_text):
    expect(name and not re.search(r"[()\x00-\x1f?\ufffd\ue000-\uf8ff]", name), "Invalid team athlete name")
    heat_rank = HEAT_RANK.search(rank_text)
    heat = int(heat_rank[1]) if heat_rank else None
    rank = int(heat_rank[2]) if heat_rank else None
    duration = f"{time[1]}:{time[2]}.{time[3]}"
    return dict(name=name, team=school, time=duration, locator=locator, heat=heat, rank=rank,
                rank_scope="group" if rank else "unknown", round="timed-final")


def hiu(doc, race, event):
    expected_title, event_title, date_title, count = HIU[race, event]
    paragraphs = [_text(x) for x in doc.xpath("//p")]
    indexes = [i for i, txt in enumerate(paragraphs) if i and txt.startswith(expected_title)
               and paragraphs[i - 1] == date_title]
    expect(len(indexes) == 1, "Expected a unique HIU team season heading")
    start = indexes[0] + 1
    for i in range(start, len(paragraphs)):
        if re.match(r"[0-9]+月[0-9]+日", paragraphs[i]):
            raise ValueError("Expected HIU event before next meet")
        if paragraphs[i] == event_title:
            start = i + 1
            break
    else:
        raise ValueError("Missing HIU event")
    results = []
    for i in range(start, len(paragraphs)):
        row = paragraphs[i]
        if not row or row.startswith("*") or re.match(r"[0-9]+月[0-9]+日", row):
            break
        times = list(JAPANESE_TIME.finditer(row))
        if not times:
            expect(re.search(r"DNS|DNF|DQ|欠場|棄権|失格", row), "Unexpected HIU finish row")
            continue
        if len(times) > 1:
            expect(race == "hiu85" and event == "5000m" and row ==
                   "堤 真人(4年) (1本目)15分18秒57(2本目)14分43秒15",
                   "Unexpected HIU multiple finish row")
            continue
        name = re.match(r"(.+?)\s*\([1-4]年\)", row)
        expect(name, "Missing HIU athlete/year")
        results.append(record(name[1].strip(), "平成国際大学", times[0], f"paragraph/{i+1}", row[times[0].end():]))
    expect(len(results) == count, f"Unexpected HIU team result count: {len(results)}")
    return results


def rissho(doc, race, event):
    title, date, count = RISSHO[race, event]
    matches = [block for block in doc.xpath("//div[@class='dtlCts']")
               if [_text(x) for x in block.xpath("./div/div/p[@class='ttl']")] == [title]
               and any(_text(x).startswith(date + " ") for x in block.xpath("./div/div/p[@class='date']"))]
    expect(len(matches) == 1, "Expected a unique Rissho team date and heading")
    block = matches[0]
    results = []
    for i, item in enumerate(block.xpath("./ul[@class='itemWrap']/li[@class='item']"), 1):
        events = item.xpath("./div[@class='dataWrap']/div[@class='data']/p")
        if len(events) != 2 or _text(events[0]).replace(",", "") != event:
            continue
        source = _text(events[1])
        time = JAPANESE_TIME.match(source)
        if not time:
            expect(re.search(r"DNS|DNF|DQ|欠場|棄権|失格", source), "Unexpected Rissho finish")
            continue
        name = item.xpath("./div[@class='name']/p")
        expect(len(name) == 1 and "/" in _text(name[0]), "Missing Rissho athlete")
        results.append(record(_text(name[0]).split("/", 1)[0].strip(), "立正大学", time,
                              f"block/{block.get('id')}/row/{i}", source[time.end():]))
    expect(len(results) == count, f"Unexpected Rissho finish count: {len(results)}")
    return results


def kokugakuin(doc, event):
    heading = "第200回松戸市陸上競技記録会の結果をお知らせします"
    options = [(i, table) for i, table in enumerate(doc.xpath("//table"), 1)
               if not table.xpath(".//table") and "男子5000m" in _text(table)
               and "男子10000m" in _text(table)
               and "男子5000m 日高 龍之介" in _text(table)]
    expect(heading in _text(doc) and len(options) == 1, "Expected #200 Kokugakuin team result")
    table_number, table = options[0]
    results = []
    current = None
    for i, row in enumerate(_rows(table)[1:], 2):
        cells = [_text(cell) for cell in _cells(row)]
        if len(cells) == 4:
            current = cells.pop(0)
        if current != "男子" + event:
            continue
        expect(len(cells) == 3, "Unexpected Kokugakuin finish row")
        time = KOKUGAKUIN_TIME.match(cells[2])
        expect(time, "Missing Kokugakuin finish time")
        results.append(record(cells[0], "國學院大學", time, f"table/{table_number}/row/{i}", ""))
    expect(len(results) == (8 if event == "5000m" else 10), "Unexpected Kokugakuin team finish count")
    return results


def asia(doc, event):
    expect("第85回平成国際大学長距離競技会" in _text(doc.xpath("//title")[0]), "Expected #85 Asia University team article")
    results = []
    for i, paragraph in enumerate(doc.xpath("//div[wbr and not(.//div)]"), 1):
        text = _text(paragraph)
        if not text.startswith("5000mでは、法学部3年の"):
            continue
        if event + "では" not in text:
            continue
        if "10000mでは" in text and "5000mでは" in text:
            text = re.split(r"(?=10000mでは)", text, maxsplit=1)[event == "10000m"].split("24名の選手が出場", 1)[0]
        pattern = r"(?:法学部|経営学部)[1-4]年の(?P<name>[^\s。、君]{2,8})君"
        names = list(re.finditer(pattern, text))
        for j, match in enumerate(names, 1):
            section = text[match.end():names[j].start() if j < len(names) else len(text)]
            times = list(JAPANESE_TIME.finditer(section))
            expect(len(times) == 1, "Unexpected Asia University coach summary finish")
            results.append(record(match["name"], "亜細亜大学", times[0], f"result-block/{i}/event/{event}/mention/{j}", section))
    expect(len(results) == (2 if event == "5000m" else 3), "Unexpected Asia University result count")
    return results


def parse(data, entry):
    layout = entry["layout"]
    prefix = "team-rescan-html-major20-"
    expect(layout.startswith(prefix), "Expected reviewed 2020 team report")
    source, race = layout[len(prefix):].split("-", 1)
    doc = html.fromstring(_decode(data))
    event = entry["event"]
    if source == "hiu":
        return hiu(doc, race, event)
    if source == "rissho":
        return rissho(doc, race, event)
    if source == "kokugakuin":
        return kokugakuin(doc, event)
    if source == "asia":
        return asia(doc, event)
    raise ValueError("Unknown reviewed 2020 team report")
