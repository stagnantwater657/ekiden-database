"""Replay exact public university team-result partitions for Tokai 2020."""
import hashlib
import re
import unicodedata

from lxml import html


PARTITIONS = {
    "team-rescan-tokai20-kokugakuin197": (
        "https://dev.kokugakuin.com/shiai.php?page=8",
        "605f0e55bc9ee1f87e515f11a75e66f2232d963a184c6cb3a4fc411de00bffa5",
        "2020-10-17", 197, "國學院大學",
    ),
    "team-rescan-tokai20-kokugakuin": (
        "https://dev.kokugakuin.com/shiai.php?page=8",
        "605f0e55bc9ee1f87e515f11a75e66f2232d963a184c6cb3a4fc411de00bffa5",
        "2020-11-29", 198, "國學院大學",
    ),
    "team-rescan-tokai20-hiu": (
        "https://sites.google.com/hiu.ac.jp/rikujo/%E3%83%9B%E3%83%BC%E3%83%A0/result/2020r2",
        "bfd265afa33179f16559e189091d30c015e5aead331a35342e31b9594fa4e692",
        "2020-11-29", 198, "平成国際大学",
    ),
    "team-rescan-tokai20-kanagawa": (
        "https://ekiden.kanagawa-u.ac.jp/record/2020.html",
        "c2d2ae2ebb93cae7cb86a2d2befb8fbf98ccda31694fb4176b9d09f1fde6e701",
        "2020-07-11", 195, "神奈川大学",
    ),
    "team-rescan-tokai20-rissho": (
        "https://www.ris.ac.jp/ekiden/results/2020/2020result.html",
        "a7cd2cc5e5f4653cf53efbd9d704be211d3f974eef2b9388389c2f91141a4f6f",
        "2020-11-29", 198, "立正大学",
    ),
    "team-rescan-tokai20-cgu": (
        "https://www.cgu.ac.jp/club/sports/ekiden/result/result2020.html",
        "4f66eb26a5bb1a31c33103fac31b7c925a07059af939c5a02ce122b3cfdd1028",
        "2020-11-29", 198, "中央学院大学",
    ),
}


def text(node):
    return " ".join(unicodedata.normalize("NFKC", node.text_content()).split())


def checked(valid, message):
    if not valid:
        raise ValueError(message)


def one(nodes):
    checked(len(nodes)==1, "Expected one official team result section")
    return nodes[0]


def result(node, team, name, mark, heat, rank):
    return {"name":name, "team":team, "time":mark, "rank":rank, "heat":heat,
            "round":"timed-final" if heat else "unknown", "rank_scope":"group" if rank else "unknown", "locator":node}


def kanagawa(doc, title, team):
    header=one(doc.xpath('//h3[normalize-space(text())=$title]/parent::div', title=title))
    date,event,table_set=list(header.itersiblings())[:3]
    checked(text(date)=="7月11日(土)" and text(event)=="5000m", "Kanagawa date/event mismatch")
    table=one(table_set.xpath("./table"))
    t=doc.xpath("//table").index(table)+1
    for row_no,row in enumerate(table.xpath(".//tr"),1):
        heat,rank,athlete,mark=map(text,row.xpath("./td"))
        h=re.fullmatch(r"(\d+)組",heat)
        rank_n=re.fullmatch(r"(\d+)着",rank)
        a=re.fullmatch(r"(.+)\(\d年\)",athlete)
        m=re.fullmatch(r"(\d\d)′([0-5]\d)′′(\d\d)",mark.replace("″","′′"))
        checked(h and rank_n and a and m,"Unreviewed Kanagawa finish row")
        yield result(f"table/{t}/row/{row_no}",team,a[1],f"{m[1]}:{m[2]}.{m[3]}",int(h[1]),int(rank_n[1]))


def rissho(doc, title, team):
    section=one(doc.xpath('//div[@class="dtlCts" and .//p[@class="ttl" and normalize-space(text())=$title]]',
                          title=title))
    date=text(one(section.xpath('.//p[@class="date"]')))
    checked(date=="11.29 Sun.","Rissho date mismatch")
    rows=section.xpath('.//ul[@class="itemWrap"]/li[@class="item"]')
    checked(len(rows)==1,"Unreviewed Rissho results partition")
    for i, row in enumerate(rows,1):
        a=text(one(row.xpath('./div[@class="name"]/p')))
        a=re.fullmatch(r"(.+?)心理学部・\d年",a)
        e,m=map(text,row.xpath('./div[@class="dataWrap"]/div[@class="data"]/p'))
        m=re.fullmatch(r"(\d\d)分([0-5]\d)秒(\d\d) / (\d+)組(\d+)着",m)
        checked(e=="5000m" and a and m,"Unreviewed Rissho finish row")
        yield result(f"section/{doc.xpath('//div[@class=\"dtlCts\"]').index(section)+1}/row/{i}",team,a[1],
                     f"{m[1]}:{m[2]}.{m[3]}",int(m[4]),int(m[5]))


def cgu(doc,team):
    title="2020年11月29日(日) 東海大記録会 結果"
    anchor=one([n for n in doc.xpath('//dt[@class="ob-acdUnit__dt"]') if text(n)==title])
    sect=anchor.getnext()
    checked(text(one(sect.xpath("./h4")))=="5000m","CGU event mismatch")
    expected=[23,22,21,20,19,18,17,16,15]
    tables=sect.xpath("./table")
    checked(len(tables)==len(expected),"Unreviewed CGU table structure")
    for t,h in zip(tables,expected):
        before=t.getprevious()
        checked(before is not None and (before.tail or "").strip()==f"{h}組","CGU heat mismatch")
        t_no=doc.xpath("//table").index(t)+1
        for i,r in enumerate(t.xpath(".//tr")[1:],2):
            a,m=map(text,r.xpath("./td"))
            a=re.fullmatch(r"(.+?) *\(\d年\)",a)
            m=re.fullmatch(r"(\d\d)'([0-5]\d)\"(\d\d)(?:[★☆](?:自己新|自己タイ記録))?(?:\((\d+)着\))?",m)
            checked(a and m,"Unreviewed CGU finish row")
            yield result(f"table/{t_no}/row/{i}",team,a[1],f"{m[1]}:{m[2]}.{m[3]}",h,int(m[4]) if m[4] else None)



def kokugakuin(doc,title,team,edition,held=None):
    box=one([b for b in doc.xpath('//div[@class="news_box"]')
             if title+"の結果" in text(b)])
    pub, race = ("Date:2020 /10 /17 ( Sat )", "17日(土)") if edition==197 else ("Date:2020 /11 /30 ( Mon )","29日(日)")
    checked(text(one(box.xpath('./div[@class="news_date"]')))==pub
            and race+"に行われました" in text(box),"Kokugakuin date mismatch")
    table=one(box.xpath('.//table'))
    t=doc.xpath("//table").index(table)+1
    for n,r in enumerate(table.xpath(".//tr")[1:],2):
        cells=list(map(text,r.xpath("./td")))
        if n==2:
            checked(cells.pop(0)==("5000m" if edition==197 else "男子5000m"),"Kokugakuin event mismatch")
        name,grade,raw=cells
        if edition==197 and ("(TR5)" in raw or name=="田高 永?"):
            if held is not None and name != "田高 永?":
                mark = re.fullmatch(r"(\d\d)'([0-5]\d)\"(\d\d)\(TR5\)(?: \(自己ベスト\))?", raw)
                checked(mark and re.fullmatch(r"\d年", grade), "Unexpected footwear note")
                row = result(f"table/{t}/row/{n}", team, name,
                             f"{mark[1]}:{mark[2]}.{mark[3]}", None, None)
                held.append(dict(row, reason="footwear_note", original_note="TR5", printed=raw))
            continue
        m=re.fullmatch(r"(\d\d)[’']([0-5]\d)[”\"](\d\d)(?:\(自己ベスト\))?",raw)
        checked(m is not None and re.fullmatch(r"\d年",grade),"Unreviewed Kokugakuin result")
        yield result(f"table/{t}/row/{n}",team,name,f"{m[1]}:{m[2]}.{m[3]}",None,None)


def hiu(doc,team):
    source=one(doc.xpath('//section[9]'))
    label=text(one(doc.xpath('//section[8]')))
    checked("11月29日(日)" in label and "東海大学長距離競技会" in label,"HIU date/meet mismatch")
    ps=source.xpath(".//p")
    checked(text(ps[0])=="*5000m","HIU event mismatch")
    for i,node in enumerate(ps[1:],2):
        raw=text(node)
        if not raw:
            continue
        if raw=="薗田 拓望(2年)15分12秒37★PB(12着25着)":
            # Source has two rank markers and no reliable group separator.
            continue
        m=re.fullmatch(r"(.+?)\(\d年\) *(\d\d)分([0-5]\d)秒(\d\d)(?:★PB)? *"
                       r"(?:\((\d+)組(?:(\d+)着)?\))?",raw)
        checked(m is not None,"Unreviewed HIU result")
        yield result(f"section/9/row/{i}",team,m[1],f"{m[2]}:{m[3]}.{m[4]}",
                     int(m[5]) if m[5] else None,int(m[6]) if m[6] else None)


def parse(data, entry, held=None):
    checked(entry["layout"] in PARTITIONS,"Unknown Tokai 2020 team layout")
    url,digest,day,edition,team=PARTITIONS[entry["layout"]]
    title=f"第{edition}回東海大学長距離競技会"
    checked((entry["url"],entry["sha256"],entry["date"],entry["event"],entry["kind"],entry["pages"],
             entry["meet_name"],entry["meet_id"])==(url,digest,day,"5000m","html",[],title,f"meet-2020-tokai-{edition}")
             and hashlib.sha256(data).hexdigest()==digest, "Unreviewed Tokai 2020 official source")
    doc=html.fromstring(data.decode("cp932" if team=="國學院大學" else "utf8"))
    if team=="神奈川大学":
        yield from kanagawa(doc,title,team)
    elif team=="立正大学":
        yield from rissho(doc,title,team)
    elif team=="中央学院大学":
        yield from cgu(doc,team)
    elif team=="國學院大學":
        yield from kokugakuin(doc,title,team,edition,held)
    else:
        yield from hiu(doc,team)
