"""Additional domestic 2025 tables. The calling catalogue pins each document and partition."""
import re
import unicodedata
from urllib.parse import urlsplit


def clean(text):
    return " ".join(unicodedata.normalize("NFKC", text).split())


def yaizu(data):
    from lxml import html
    tables = html.fromstring(data).xpath("//table")
    for no, label in ((5, "ハーフ大学生"), (26, "大学対抗ペアマラソン")):
        tab = tables[no - 1]
        if clean(tab.xpath("preceding::h2[1]")[0].text_content()) != label:
            raise ValueError("Unexpected race category")
        head = [clean(v.text_content()) for v in tab.xpath(".//tr[1]/th")]
        if head[3:5] != ["氏名", "チーム"] or head[7] != "グロスタイム":
            raise ValueError("Expected gun time")
        for n, tr in enumerate(tab.xpath(".//tr"), 1):
            c = [v.text_content().strip() for v in tr.xpath("./td")]
            if len(c) < 9 or not c[8].isdigit() or not re.fullmatch(r"1:\d\d:\d\d", c[7]):
                continue
            yield dict(name=c[3], team=c[4], rank=int(c[8]), rank_scope="overall",
                       time=c[7], round="final", locator=f"table/{no}/row/{n}")


def track_row(host, page, heading, line):
    c = line.split()
    if host == "www.acckizuna.com":
        if (len(c) >= 9 and c[0].isdigit() and c[7].endswith("大学")
                and re.fullmatch(r"\d\d:\d\d[.]\d\d", c[8])):
            return int(c[0]), " ".join(c[2:4]), c[7], c[8], page
    elif host == "chuo-tf.com":
        if (len(c) >= 11 and c[0].isdigit() and c[-2].isdigit() and c[-4].endswith("大学")
                and re.fullmatch(r"\d\d[.]\d\d[.]\d\d", c[-1])):
            return int(c[-2]), " ".join(c[2:4]), c[-4], c[-1].replace(".", ":", 1), heading
    elif host == "www.go-tokai-ekiden.com":
        match = re.fullmatch(
            r"(\d+) \[ *\d+\] (?:[A-Z'-]+ )+([^()0-9]+?) *[1-6]? *"
            r"\(([^()・]+)・[^()]+\)(\d\d:\d\d[.]\d\d)", line)
        if match and "大" in match[3]:
            return int(match[1]), match[2].strip(), match[3], match[4], heading
    return None


def parse(data, entry):
    if __package__:
        from .performance_documents import pdf_text
    else:
        from performance_documents import pdf_text
    host = urlsplit(entry["url"]).hostname
    if host == "result.one.runnet.jp":
        yield from yaizu(data)
        return
    heading = None
    for page, text in pdf_text(data, entry["pages"]).items():
        lines = [clean(line) for line in text.splitlines()]
        if host == "chuo-tf.com":
            title = next(s for s in lines if s.startswith("男子" + entry["event"]))
            group = re.search(r"(\d+)組目", title)
            heading = int(group[1]) if group else None
        if host == "www.acckizuna.com" and not lines[0].startswith(f"{page}組競技結果"):
            raise ValueError("Group heading mismatch")
        for num, line in enumerate(lines, 1):
            loc = f"page/{page}/line/{num}"
            if host == "www.jaaf.or.jp":
                c = line.split()
                if (len(c) == 16 and c[0].isdigit() and c[1].isdigit() and c[4].endswith("大学")
                        and re.fullmatch(r"2:\d\d:\d\d", c[-2])):
                    yield dict(name=" ".join(c[2:4]), team=c[4], rank=int(c[0]),
                               rank_scope="overall", time=c[-2], round="final", locator=loc)
                continue
            if host == "www.go-tokai-ekiden.com":
                if page == 9 and num <= 55:
                    continue
                group = re.fullmatch(r"【?(\d+)組】", line)
                if group:
                    heading = int(group[1])
                if (num < len(lines) and re.fullmatch(r"\d+ \[ *\d+\] (?:[A-Z'-]+ )*[A-Z'-]+", line)
                        and re.search(r"\(.*\)\d\d:\d\d[.]\d\d$", lines[num])):
                    line += " " + lines[num]
            result = track_row(host, page, heading, line)
            if result:
                rank, name, team, mark, heat = result
                yield dict(name=name, team=team, rank=rank, time=mark, heat=heat,
                           rank_scope="group" if heat else "overall", locator=loc,
                           round="timed-final" if heat else "final")
