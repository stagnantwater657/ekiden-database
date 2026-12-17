"""Result layouts in the 2025 university archive. Only read original bytes."""
import re
import unicodedata
from urllib.parse import urlsplit


def norm(s):
    return " ".join(unicodedata.normalize("NFKC", s).split())


def half_results(page, lines, host):
    heading = "".join(lines).replace(" ", "")
    time = r"[12]:[0-5]\d:[0-5]\d"
    if host == "www.kgrr.org":
        if "第102回東京箱根間往復大学駅伝競走予選会" not in heading or "男子ハーフマラソン" not in heading:
            return
    elif host == "www.iuau.jp":
        if not heading.startswith("男子日本学生選手権ハーフマラソン"):
            return
    elif host == "gold.jaic.org":
        if "日本陸連登録者男子" not in heading or "2025大阪ハーフマラソン" not in heading:
            return
    else:
        return
    for i, ln in enumerate(lines):
        if host == "www.iuau.jp":
            hit = re.fullmatch(r"(\d+) \d+ ([^0-9]+)", ln)
            if not hit or i + 11 >= len(lines) or not lines[i + 11].startswith("("):
                continue
            rank, name = hit.groups()
            school, mark = lines[i + 3], lines[i + 10]
        else:
            if host == "www.kgrr.org":
                hit = re.fullmatch(r"(\d+) \d+ (.+?) (\S+) (?:[0-9:]+ ){4}("+time+")", ln)
            else:
                hit = re.fullmatch(r"(\d+) \d+ (\S+ \S+) [ァ-ヶー・ 々]+ \d{2} [^・\s]+・(\S+) "
                                   r"[0-9:() ]+ ("+time+r") \(\d:\d\d:\d\d\)", ln)
            if not hit:
                continue
            rank, name, school, mark = hit.groups()
        if (not re.fullmatch(time, mark) or not re.fullmatch(r"\D+大(?:学|學|院|学校)?", school)
                or re.search(r"参考|DN[SF]|棄権|失格|[0-9]", name)):
            continue
        yield dict(name=name, team=school, time=mark, rank=int(rank), rank_scope="overall",
                   locator=f"page/{page}/line/{i+1}")


def kokushikan(page, lines, event):
    title = "".join(lines)
    if re.search(r"女子|男女|学内", title):
        return
    heats = re.findall(r"\(男子 *"+event+r"(\d+)組\)", title)
    if not heats:
        return
    for j, ln in enumerate(lines, 1):
        m = re.fullmatch(r"(\d+) *着 *\d+ (\S+ \S+) (\S+) \S+ (\d+) *分 *(\d+) *秒 *(\d{2})", ln)
        if not m or not (12 <= int(m[4]) < 25 if event == "5000m" else 26 <= int(m[4]) < 54):
            continue
        yield dict(locator=f"page/{page}/line/{j}", name=m[2], team=m[3],
                   heat=int(heats[0]) if len(heats) == 1 else None, rank=int(m[1]),
                   rank_scope="group", time=m[4]+":"+m[5].zfill(2)+"."+m[6])


def runnet(data, entry):
    from lxml import html
    for table_no, tab in enumerate(html.fromstring(data).xpath("//table"), 1):
        headings = tab.xpath("preceding::h2[1]")
        if not headings:
            continue
        group = norm(headings[0].text_content())
        if "男子" not in group or re.search("女子|駅伝|リレー|車いす|ペア|ファンラン|[0-9]+[kK]|キロ", group):
            continue
        if entry["event"] == "half-marathon":
            if "ハーフ" not in group and "新潟ハーフマラソン" not in entry["meet_name"]:
                continue
        elif "ハーフ" in group or not re.search("フル|マラソン", group):
            continue
        trs = tab.xpath(".//tr")
        head = [norm(a.text_content()) for a in trs[0].xpath("./th")] if trs else []
        if len(head) < 9 or head[3:5] != ["氏名", "チーム"] or head[7] != "グロスタイム" or "総合順位" not in head[8]:
            continue
        for row_no, tr in enumerate(trs, 1):
            cells = [" ".join(" ".join(a.itertext()).split()) for a in tr.xpath("./td")]
            if len(cells) < 10 or not cells[8].isdigit() or not cells[3] or not cells[4]:
                continue
            if not re.fullmatch(r"[1-6]:[0-5]\d:[0-5]\d", cells[7]) or cells[7] not in cells[6]:
                continue
            yield dict(name=cells[3],team=cells[4],rank=int(cells[8]),time=cells[7],
                       rank_scope="overall",locator=f"table/{table_no}/row/{row_no}")


def parse(data, entry):
    if __package__:
        from .performance_documents import pdf_text
    else:
        from performance_documents import pdf_text
    host = urlsplit(entry["url"]).hostname
    if entry["kind"] == "html" and host == "result.one.runnet.jp":
        yield from runnet(data, entry)
        return
    for page, text in pdf_text(data, entry["pages"]).items():
        lines = [norm(z) for z in text.splitlines() if z.strip()]
        if host == "kokushikan-trackfield.com":
            yield from kokushikan(page, lines, entry["event"])
        elif entry["event"] == "half-marathon":
            yield from half_results(page, lines, host)
        elif entry["event"] == "marathon":
            yield from marathon(page, text.splitlines(), entry["url"])


def marathon(page, lines, url):
    """Read the printed result column, never the 40 km mark or net time."""
    host = urlsplit(url).hostname
    code = urlsplit(url).path.split("/")[-1].split("-")[0] if host == "www.jaaf.or.jp" else host
    top = norm(" ".join(lines[:23]))
    if re.search("女子|WOMEN|Women", top):
        return
    if not re.search(r"男子|MEN|Men|Men's", top):
        return
    for i, s in enumerate(lines):
        if not re.search("大学|大學", s):
            continue
        c = s.strip().split(" ")
        prev = lines[i-1].strip().split(" ") if i else []
        rank = name = team = mark = None
        offset = 0
        if code in {"www.katsutamarathon.jp", "srkshiga.com", "www.naganomarathon.gr.jp",
                    "chitose-jal-marathon.jp", "www.kurobe-taikyo.jp", "www.ohtawara-marathon.com"}:
            if len(c) < 6 or not c[0].isdigit() or not c[1].isdigit():
                continue
            rank, mark = c[0], c[-1]
            if code == "www.kurobe-taikyo.jp" and len(c) == 6:
                name, team = c[2], c[-2]
            elif code == "www.ohtawara-marathon.com" and len(c) >= 16 and "マラソンの部 男子総合" in top:
                if re.match("^[ｦ-ﾟ]",c[3]) and re.search("県|道|府|都", c[6]):
                    name, team, mark = c[2], c[5], c[7]
            elif len(c) >= 9 and re.match("^[ｦ-ﾟ]", c[4]) and re.match("^[ｦ-ﾟ]", c[5]):
                name = " ".join(c[2:4])
                team = c[-2] if code in {"www.katsutamarathon.jp", "srkshiga.com"} else c[6]
        elif code == "www.marathon.tokyo" and len(prev) >= 13 and len(c) >= 3 and "･" in c[1]:
            rank, name, team, mark = prev[0], c[0], c[1].split("･")[-1], prev[-1]
            offset = -1
        elif code == "1911" and len(c) >= 15 and c[1].isdigit() and c[5].count(":") == 1:
            rank, name, team, mark = c[0], " ".join(c[2:4]), c[4], c[14]
        elif code == "1915" and "･" in s and i >= 3 and i + 16 < len(lines):
            row = lines[i-3].strip().split(" ")
            if len(row) == 3 and row[1].isdigit() and lines[i+16].startswith("("):
                rank, name, team, mark = row[0], row[2], s.strip().split("･")[-1], lines[i+15].strip()
                offset = 15
        elif code == "1983" and len(prev) == 2 and i + 3 < len(lines):
            finish = lines[i+3].split()
            if len(finish) >= 10 and sum(":" in q for q in finish) == 9:
                rank, name, team, mark = prev[0], prev[1], s.strip(), finish[-1]
                offset = 3
        elif code in {"1907", "1961"} and i + 3 < len(lines):
            prev = lines[i-1].split()
            if len(prev) == 11 and ":" in prev[3] and lines[i+3].split():
                rank, name = prev[0], re.sub(r"\(\d\d\)$", "", " ".join(prev[1:3]))
                team, mark, offset = c[0], lines[i+3].split()[-1], 3
        elif code == "1986" and len(c) == 12 and ":" in c[4] and i + 4 < len(lines):
            rank, name, team, mark = c[0], " ".join(c[1:3]), c[3], lines[i+4].strip()
            offset = 4
        if not (name and team and rank.isdigit() and int(rank) > 0 and re.fullmatch(r"[2-6]:[0-5]\d:[0-5]\d", mark)):
            continue
        if not re.fullmatch(r"\S+大[学學](?:大学院|院|陸上部|駅伝部|陸上競技部|医学部|医陸|校)?", team):
            continue
        yield dict(name=name, team=team, rank=int(rank), rank_scope="overall", time=mark,
                   locator=f"page/{page}/line/{i+1}/finish/{i+1+offset}")
