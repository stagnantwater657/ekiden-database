"""Parse captured men's roster evidence without guessing names, roles or event labels."""
import re
from urllib.parse import urljoin
from html_tree import Document
from roster_adapters import clean
from scale_roster_adapters import FIELDS, NON_RUNNER, MARK, first_text, lines, node_text, pairs, texts

def team_cells(matrix):
    if len(matrix) != 5 or any(len(r) != 10 for r in matrix):
        raise ValueError("Unexpected qualifier grid")
    teams = {}
    for cell in (c for row in matrix for c in row if c):
        header, *rows = cell.splitlines()
        match = re.fullmatch(r"(\d+)\.(.+)", header.strip())
        if not match or not 10 <= len(rows) <= 16:
            raise ValueError(f"Broken university cell: {header}")
        number = int(match[1])
        if number in teams:
            raise ValueError(f"Repeated team {number}")
        teams[number] = (match[2], rows)
    if set(teams) != set(range(1,46)):
        raise ValueError("Missing university cells")
    return teams

def qualifier_rows(number, name, rows):
    parsed = []
    for i, raw in enumerate(rows, 1):
        locator = f"PDF p.1 team {number}. {name}, row {i}"
        match = re.fullmatch(r"(DNS|\d+)\s+(.+?)\s*\(([A-Z]?\d)\)", raw.strip())
        role = "athlete"
        first_bib = (number - 1) * 16 + (1 if number <= 20 else 0)
        if not match or (match[1] != "DNS" and number <= 30 and int(match[1]) != first_bib + i - 1):
            role = "unreadable_identity"
        if match:
            candidate = match[2].strip()
            if any(0xE000 <= ord(c) <= 0xF8FF or c=="�" for c in candidate):
                role = "unreadable_identity"
        else:
            candidate = raw
        fields = {"grade": {"raw": match[3]+"年", "label": "大会名簿学年"}} if role=="athlete" and match[3].isdigit() else {}
        parsed.append(dict(name=clean(candidate), rawName=candidate, locator=locator, role=role, fields=fields,
                           listingStatus=match[1] if match else None))
    return parsed

def parse_html(site, html, url, details, confirmed_men=()):
    doc = Document(html).root
    out = []
    def field(fields, key, raw, label, extra=None):
        value=raw.strip()
        if value and value.strip(" －―—–-/"):
            fields[key]=dict(raw=value,label=label,**(extra or {}))
    def mark(fields, raw, label, is_pb, extra=None):
        m=MARK.match(clean(raw))
        if not m or not re.search(r"\d",m[2]) or not re.search(r"[秒分:.'’″”]",m[2]):return
        event=m[1].lower()
        if event.startswith("ハーフ"):event="half"
        key=event if event in ("1500m","3000m","5000m","10000m","half") else "other_"+event
        field(fields,key,raw,label,dict(extra or {},verification="official_pb_claim_only" if is_pb else "official_profile_mark_only"))
    def add(name, loc, fields, role="athlete"):
        if not name.strip():raise ValueError(f"Empty name at {loc}")
        out.append(dict(name=clean(name),rawName=name,locator=loc,role=role,fields=fields))
    def detail(fields, link, expected):
        if link not in details:return
        raw,evidence=details[link]
        tree=Document(raw).root
        if site=="hosei":
            name=first_text(tree.find("div", **{"class": "playername"})[0])
            if not name or re.sub(r"\s+","",clean(name))!=re.sub(r"\s+","",clean(expected)):
                raise ValueError("Official detail name differs")
        else:
            title=node_text(tree.find("h1",**{"class":"entry-title"}))
            jp=re.split(r"[-–‐－]",title)[0].strip()
            if jp and re.sub(r"\s+","",clean(jp))!=re.sub(r"\s+","",clean(expected)):
                raise ValueError("Official detail name differs")
            if not jp:return
            personal_best = False
            for p in tree.find("div", **{"class":"sp-post-content"}):
                for paragraph in p.find("p"):
                    raw = paragraph.text().strip()
                    strong = node_text(paragraph.find("strong"))
                    if strong and raw.startswith(strong):
                        label = clean(strong).strip()
                        value = raw[len(strong):].strip()
                        personal_best = label == "自己ベスト"
                        ev = dict(evidence, locator=label)
                        if label == "出身・出身校" and "・" in value:
                            region, high = value.split("・",1)
                            field(fields,"prefecture",region,label,ev)
                            field(fields,"high_school",high,label,ev)
                        elif label in FIELDS:field(fields,FIELDS[label],value,label,ev)
                        elif label == "所属":field(fields,"faculty",value,label,ev)
                    elif personal_best and raw:
                        mark(fields,raw,"自己ベスト",True,dict(evidence,locator="自己ベスト"))
        for label,cell in pairs(tree):
            values=lines(cell)
            ev=dict(evidence,locator=label)
            if values and label in FIELDS:field(fields,FIELDS[label]," / ".join(values),label,ev)
            if label in ("自己ベスト","パーソナルベスト","自己記録"):
                for value in values:mark(fields,value,label,True,ev)
    if site=="daito":
        for i,h in enumerate(doc.find("h3"),1):
            n=h.parent.parent; fields={};name=h.text().strip()
            alt=n.find("img")[0].attrs.get("alt","")
            grade=re.search(r"[1-4]年生",clean(alt))
            field(fields,"grade",grade[0] if grade else "","画像代替テキスト")
            field(fields,"reading",node_text(h.parent.find("p")),"読み")
            for div in n.find("div"):
                label,sep,value=div.text().partition(":")
                if sep and clean(label) in FIELDS:field(fields,FIELDS[clean(label)],value,clean(label))
                spans=div.find("span")
                if len(spans)==2:mark(fields,spans[0].text()+": "+spans[1].text(),"名册分项成绩",False)
            add(name,f"athlete card h3[{i}]",fields,"athlete" if grade and not NON_RUNNER.search(n.text()) else "staff_or_unconfirmed")
    elif site=="nihon":
        grade=""
        for n in doc.find():
            if n.tag=="h1":grade=clean(n.text())
            if n.tag!="article" or "member-card" not in n.attrs.get("class","").split():continue
            h=n.find("h2",**{"class":"member-name"})[0]; fields={}
            role=texts(n,"figcaption","member-role")
            field(fields,"reading",node_text(h.find("small")),"読み")
            if re.fullmatch("[1-4]年生",grade):field(fields,"grade",grade,"学年")
            school=n.find("p",**{"class":"member-school"})
            if school:
                raw=lines(school[0])
                if raw:field(fields,"faculty",raw[0],"所属学部")
                if len(raw)>1:field(fields,"high_school",raw[1],"高校")
            for dl in n.find("dl",**{"class":"member-best"}):
                for li in dl.find("li"):mark(fields,li.text(),"自己ベスト",True)
            add(first_text(h),f"member-card[{len(out)+1}]",fields,"staff_or_unconfirmed" if NON_RUNNER.search(role) or not re.fullmatch("[1-4]年生",grade) else "athlete")
    elif site=="rikkyo":
        for n in doc.find("div",**{"class":"sc_team_item"}):
            grade=next((i for i,g in enumerate(("1st","2nd","3rd","4th"),1) if f"cpt_team_group-member-{g}" in n.attrs.get("class","").split()),None)
            name=node_text(n.find("h4"))
            if not name:continue
            fields={}
            if grade:field(fields,"grade",f"{grade}年生","学年")
            role="athlete" if grade else "staff_or_unconfirmed"
            for p in n.find("p"):
                for line in lines(p):
                    if NON_RUNNER.search(line):role="staff_or_unconfirmed"
                    if "学部" in line:field(fields,"faculty",line,"学部・学科")
                    if re.search(r"[・･]\s*[^・\d]+$",line) and not re.search(r"学部|\d",line):
                        field(fields,"high_school",line,"高校・所在地")
                    mark(fields,line,"名册分项成绩",False)
            add(name,f"data-post-id={n.attrs['data-post-id']}",fields,role)
    elif site=="hosei":
        section,=doc.find("ul",**{"class":"group_長距離"})
        for target in section.find("li"):
            n=target.find("a")[0];link=urljoin(url,n.attrs["href"]);fields={}
            name=texts(n,"div","playername")
            field(fields,"reading",texts(n,"div","phonetic"),"読み")
            field(fields,"detail_url",link,"個人詳細")
            role="athlete" if re.sub(r"\s+","",clean(name)) in confirmed_men else "male_scope_unconfirmed"
            try:detail(fields,link,name)
            except ValueError:role="detail_identity_conflict"
            add(name,n.attrs["href"],fields,role)
    elif site=="tsukuba":
        grade=None
        for n in doc.find():
            if n.tag=="h2":
                match=re.fullmatch(r"([1-4])(?:st|nd|rd|th) Grade",n.text().strip())
                grade=match[1]+"年" if match else None
            if not grade or n.tag!="a" or "data-caption-title" not in n.attrs:continue
            link=n.attrs["href"];fields={}; name,*tail=re.split(r"[-–‐－]",n.attrs["data-caption-title"],maxsplit=1)
            field(fields,"grade",grade,"学年")
            if tail:field(fields,"romanized",tail[0].strip("-– "), "氏名")
            field(fields,"detail_url",link,"個人詳細")
            role="athlete"
            try:detail(fields,link,name)
            except ValueError:role="detail_identity_conflict"
            add(name,link,fields,role)
    else:raise ValueError(site)
    if not out:raise ValueError(f"No recognized records in {site}")
    return out
