"""Seven byte-pinned university team reports. No other team or event is authorized."""
import hashlib
import re
import unicodedata
from urllib.parse import unquote,urlsplit
from lxml import html

FROZEN = {'19a2ced0965eece2830117bdc9b48602323c7fe1e9d7e9835d07ce566ed4ab3b': {'date': '2025-06-22',
                                                                      'event': '10000m',
                                                                      'kind': 'html',
                                                                      'layout': 'team-2025-school',
                                                                      'meet_id': 'E25-8d6cafa8245ea50dd7',
                                                                      'meet_name': 'あおもりディスタンスチャレンジ記録会',
                                                                      'pages': [],
                                                                      'sha256': '19a2ced0965eece2830117bdc9b48602323c7fe1e9d7e9835d07ce566ed4ab3b',
                                                                      'url': 'https://www.rikkyo-ekiden.jp/2025-6-22%e6%97%a5-%e3%81%82%e3%81%8a%e3%82%82%e3%82%8a%e3%83%87%e3%82%a3%e3%82%b9%e3%82%bf%e3%83%b3%e3%82%b9%e3%83%81%e3%83%a3%e3%83%ac%e3%83%b3%e3%82%b8%e8%a8%98%e9%8c%b2%e4%bc%9a/'},
 '45ff25943bef085bec4a63f4524f97d324abe7ddf9337de617ac4f27c5783dd4': {'date': '2025-04-05',
                                                                      'event': '5000m',
                                                                      'kind': 'html',
                                                                      'layout': 'team-2025-school',
                                                                      'meet_id': 'E25-bb32dde1d0c38dd64b',
                                                                      'meet_name': '第58回東京六大学対校陸上競技大会',
                                                                      'pages': [],
                                                                      'sha256': '45ff25943bef085bec4a63f4524f97d324abe7ddf9337de617ac4f27c5783dd4',
                                                                      'url': 'https://www.rikkyo-ekiden.jp/2025-4-5-%e7%ac%ac58%e5%9b%9e%e6%9d%b1%e4%ba%ac%e5%85%ad%e5%a4%a7%e5%ad%a6%e5%af%be%e6%a0%a1%e9%99%b8%e4%b8%8a%e7%ab%b6%e6%8a%80%e5%a4%a7%e4%bc%9a/'},
 '5c2ed02b54d792a5de844779fb814c6e3d823e2003d42c64e9e70aa8a0527b8a': {'date': '2025-04-19',
                                                                      'event': '5000m',
                                                                      'kind': 'html',
                                                                      'layout': 'team-2025-school',
                                                                      'meet_id': 'E25-97ea932cf26ffcb5c2',
                                                                      'meet_name': '第86回法政大学競技会',
                                                                      'pages': [],
                                                                      'sha256': '5c2ed02b54d792a5de844779fb814c6e3d823e2003d42c64e9e70aa8a0527b8a',
                                                                      'url': 'https://www.rikkyo-ekiden.jp/2025-4-19%e5%9c%9f-%e7%ac%ac86%e5%9b%9e%e6%b3%95%e6%94%bf%e5%a4%a7%e5%ad%a6%e7%ab%b6%e6%8a%80%e4%bc%9a/'},
 '7669dedf0b0c00eb709deac1b108ffe0c1c32c9cdcc6fc968ea9bc8b3145a408': {'date': '2025-12-13',
                                                                      'event': '5000m',
                                                                      'kind': 'html',
                                                                      'layout': 'team-2025-school',
                                                                      'meet_id': 'E25-50e6b3e817ba656107',
                                                                      'meet_name': '令和7年度新座市冬季記録会',
                                                                      'pages': [],
                                                                      'sha256': '7669dedf0b0c00eb709deac1b108ffe0c1c32c9cdcc6fc968ea9bc8b3145a408',
                                                                      'url': 'https://www.rikkyo-ekiden.jp/2025-12-13%e5%9c%9f-%e4%bb%a4%e5%92%8c7%e5%b9%b4%e5%ba%a6%e6%96%b0%e5%ba%a7%e5%b8%82%e5%86%ac%e5%ad%a3%e8%a8%98%e9%8c%b2%e4%bc%9a/'},
 '9d0a70dc31952d2cb0556fcf7f98380769413e26630c248a713e8367698c8c47': {'date': '2025-04-20',
                                                                      'event': '10000m',
                                                                      'kind': 'html',
                                                                      'layout': 'team-2025-school',
                                                                      'meet_id': 'E25-7ed687b18ef5f9e6bb',
                                                                      'meet_name': '第1回国士舘大学学内競技会・多摩川会',
                                                                      'pages': [],
                                                                      'sha256': '9d0a70dc31952d2cb0556fcf7f98380769413e26630c248a713e8367698c8c47',
                                                                      'url': 'https://www.rikkyo-ekiden.jp/2025-4-20-%e7%ac%ac1%e5%9b%9e%e5%9b%bd%e5%a3%ab%e8%88%98%e5%a4%a7%e5%ad%a6%e5%ad%a6%e5%86%85%e7%ab%b6%e6%8a%80%e4%bc%9a%e3%83%bb%e5%a4%9a%e6%91%a9%e5%b7%9d%e4%bc%9a/'},
 'c195144cc81a8eb41a3ca7360159e8884e0bdf308ae478fd9cb6664aca361325': {'date': '2025-11-22',
                                                                      'event': '10000m',
                                                                      'kind': 'html',
                                                                      'layout': 'team-2025-school',
                                                                      'meet_id': 'E25-4c735a0b524dcc2400',
                                                                      'meet_name': '2025八王子ロングディスタンス',
                                                                      'pages': [],
                                                                      'sha256': 'c195144cc81a8eb41a3ca7360159e8884e0bdf308ae478fd9cb6664aca361325',
                                                                      'url': 'https://www.kokugakuin.com/result/3609/'},
 'e1778f756aa17666b89d165f8b602a2b1e7f97dafab5421852185403968e94ed': {'date': '2025-11-22',
                                                                      'event': '10000m',
                                                                      'kind': 'html',
                                                                      'layout': 'team-2025-school',
                                                                      'meet_id': 'E25-4c735a0b524dcc2400',
                                                                      'meet_name': '2025八王子ロングディスタンス',
                                                                      'pages': [],
                                                                      'sha256': 'e1778f756aa17666b89d165f8b602a2b1e7f97dafab5421852185403968e94ed',
                                                                      'url': 'https://soka-ekiden.com/play/?p=20825'}}


def _norm(t):
    return " ".join(unicodedata.normalize("NFKC",t).split())


def _flat(t):
    return _norm(t).replace(" ","")


def _require(valid):
    if not valid:
        raise ValueError("Unexpected 2025 university report content")


def _row(index, name, team, time, rank, heat):
    mark = re.fullmatch(r"(\d\d)(?:’|分)([0-5]\d)(?:′′|秒)(\d\d)",time)
    _require(mark and name and not re.search(r"[?\ufffd()\x00-\x1f]",name))
    _require(rank is None or re.fullmatch(r"[1-9]\d*着",rank))
    return dict(name=name,team=team,time=f"{mark[1]}:{mark[2]}.{mark[3]}",
                locator=f"table/1/row/{index}",rank=int(rank[:-1]) if rank else None,
                heat=heat,rank_scope="group" if heat else "overall",
                round="final" if heat is None else "unknown")


def parse(data: bytes, entry: dict):
    digest=hashlib.sha256(data).hexdigest()
    _require(digest in FROZEN and FROZEN[digest]=={k:v for k,v in entry.items() if k!="path"})
    doc=html.fromstring(data.decode("utf-8"))
    canonical,=doc.xpath('//link[@rel="canonical"]/@href')
    _require(unquote(canonical)==unquote(entry["url"]))
    title,=doc.xpath("//title/text()")
    _require(_flat(entry["meet_name"]) in _flat(title))
    body=_flat(" ".join(doc.xpath("//body//text()[not(ancestor::script or ancestor::style)]")))
    table,=doc.xpath("//table")
    rows=[[_norm(c.text_content()) for c in tr.xpath("./th|./td")] for tr in table.xpath(".//tr")]
    host=urlsplit(entry["url"]).hostname
    year,month,day=map(int,entry["date"].split("-"))
    if host=="www.rikkyo-ekiden.jp":
        _require(title.startswith(f"{year}/{month}/{day}") and title.endswith("立教大学体育会陸上競技部男子駅伝チーム"))
        _require("2025年度試合結果" in body and rows[0]==["組・種目","氏名","順位","記録","備考"])
        heading=""
        out=[]
        for i,(label,athlete,rank,time,note) in enumerate(rows[1:],2):
            if label:
                heading=_flat(label)
            # A blank heading continues the last section, including under OP.
            m=re.fullmatch(r"(?:対校)?男子"+entry["event"]+r"(?:(\d+)組目(?:サトウ食品杯)?|決勝)",heading)
            if not m:
                continue
            a=re.fullmatch(r"(.+)\([1-4]年\)",athlete)
            _require(a and note in ("","☆PB","☆初"))
            out.append(_row(i,a[1],"立教大学",time,rank,int(m[1]) if m[1] else None))
        _require(len(out)=={"04-05":2,"04-19":2,"04-20":1,"06-22":6,"12-13":5}[entry["date"][5:]])
        return out
    _require(entry["date"]=="2025-11-22" and entry["event"]=="10000m")
    if host=="www.kokugakuin.com":
        _require("國學院大學陸上競技部" in _flat(title) and "2025.11.22" in body)
        _require(len(rows)==2 and rows[0]==["種目","組","氏名","学年","記録"])
        event,heat,name,grade,mark=rows[1]
        _require(event=="男子10000m" and heat=="5組(C)" and grade=="3年")
        _require(mark.endswith("(國學院新記録、日本人学生歴代6位)") and "組トップでゴール" in body)
        # The organizer separately confirms first in heat 5. This team's table has no rank column.
        return [_row(2,name,"國學院大學",mark.split("(")[0],None,5)]
    _require(host=="soka-ekiden.com" and "駅伝部創価大学" in body and "日時:2025年11月22日" in body)
    _require("【10000m】◼7組" in body and len(rows)==5)
    _require(rows[0]==["順位","選手名","大学名","学年","記録","自己新","持ちタイム","自己新更新数"])
    rank,name,team,grade,time,note,previous,_=rows[4]
    _require(rank=="15着" and team=="創価大学" and grade=="3年" and previous!=time)
    # Organizer's 2025 seven-heat men's 10000m result, page 7, row 15. Ignore previous best.
    return [_row(5,name,team,time,rank,7)]
