"""Re-read only approved physical items of an archived organizer HTTP result."""
from datetime import date
import hashlib
import json
from pathlib import Path
import re
import unicodedata

if __package__:
    from .html_tree import Document
else:
    from html_tree import Document


REVIEWS = Path(__file__).with_name("reviewed-http-html.json")
LAYOUT = "http-html-matsudo"


def _rules():
    # Imported lazily because performance_documents also dispatches to this adapter.
    if __package__:
        from .performance_documents import unique_object
    else:
        from performance_documents import unique_object
    return json.loads(REVIEWS.read_bytes(), object_pairs_hook=unique_object)


def _rule(entry):
    rules = _rules()
    if (entry["layout"] != LAYOUT
            and not (entry["kind"] == "html" and entry["url"].startswith("http://"))
            and not any(r["url"] == entry["url"] or r["sha256"] == entry["sha256"] for r in rules)):
        return None
    metadata = {k: v for k, v in entry.items() if k != "path"}
    matches = [r for r in rules if metadata == {
        k: v for k, v in r.items() if k not in {"variant", "heat", "pointers"}}]
    if len(matches) != 1:
        raise ValueError("Unapproved HTTP HTML partition")
    rule, = matches
    if (rule["layout"] != LAYOUT or rule["kind"] != "html" or rule["pages"] != []
            or not rule["url"].startswith("http://") or rule["variant"] != "regular"
            or type(rule["heat"]) is not int or rule["heat"] < 1
            or not isinstance(rule["pointers"], list) or not rule["pointers"]
            or len(set(rule["pointers"])) != len(rule["pointers"])):
        raise ValueError("Invalid HTTP HTML review")
    return rule


def review(entry):
    """Reserve reviewed bytes and layouts even if the supplied URL is HTTPS."""
    rule = _rule(entry)
    return rule["variant"] if rule else None


def publication(row):
    """Classify a validated candidate or stored result for organizer precedence."""
    src = row.get("source", {})
    for r in _rules():
        if (row.get("source_url", src.get("url")) == r["url"]
                and row.get("source_file_sha256", src.get("sha256")) == r["sha256"]
                and row.get("source_id", src.get("id")) == "document-" + r["sha256"]
                and row.get("source_record_pointer", src.get("pointer")) in r["pointers"]
                and row.get("race_id", row.get("meetId")) == r["meet_id"]
                and row.get("race_name", row.get("meetName")) == r["meet_name"]
                and row.get("race_date", row.get("date")) == r["date"]
                and row.get("race_date_end", row.get("dateEnd")) is None
                and row.get("event_type", row.get("event")) == r["event"]
                and row.get("event_variant", row.get("variant")) == r["variant"]
                and type(row.get("heat")) is int and row["heat"] == r["heat"]
                and row.get("rank_scope", row.get("rankScope")) == "group"
                and row.get("round") == "timed-final"):
            return "organizer"
    return None


def _items(section):
    # Each horizontal rule terminates a physical lane, including DNS and DNF.
    fields = []
    for node in section.children:
        if not isinstance(node, str) and node.tag == "hr":
            yield fields
            fields = []
            continue
        text = " ".join((node if isinstance(node, str) else node.text()).split())
        if text:
            fields.append(text)
    if fields:
        raise ValueError("Incomplete Matsudo lane")


def parse(data, entry):
    rule = _rule(entry)
    if rule is None or hashlib.sha256(data).hexdigest() != rule["sha256"]:
        raise ValueError("Unverified HTTP HTML snapshot")
    doc = Document(data.decode("cp932")).root
    day = date.fromisoformat(rule["date"])
    heading = [unicodedata.normalize("NFKC", " ".join(n.text().split())) for n in doc.find("center")]
    titles = [unicodedata.normalize("NFKC", n.text().strip()) for n in doc.find("title")]
    sections = [n for n in doc.find("font") if n.find("hr")]
    if (titles != [rule["meet_name"]] or len(heading) != 2 or heading[1] != "競技結果"
            or len(sections) != 1):
        raise ValueError("Unexpected Matsudo result heading")
    period = re.fullmatch(re.escape(titles[0]) + rf" {day.year}年(\d+)月(\d+)日~(\d+)月(\d+)日", heading[0])
    if (not period or not date(day.year, int(period[1]), int(period[2])) <= day
            <= date(day.year, int(period[3]), int(period[4]))):
        raise ValueError("Unexpected Matsudo meet dates")
    heat = rule["heat"]
    items = list(_items(sections[0]))
    if not items or items[0][:3] != [
            "■共通男子" + rule["event"], f"決勝ﾀｲﾑﾚｰｽ {heat}組", f"{day.month}月{day.day}日"]:
        raise ValueError("Unexpected Matsudo event, heat or date")
    items[0] = items[0][3:]
    rows = []
    for i, fields in enumerate(items, 1):
        locator = f"section/1/item/{i}"
        if "/html/" + locator not in rule["pointers"]:
            continue
        if len(fields) != 3 or re.search(r"DNS|DNF|DQ|DSQ|PM|OP|失格|参考|非公認|棄権", " ".join(fields)):
            raise ValueError("Expected an official Matsudo finish")
        finish = re.fullmatch(r"([1-9]\d*)着 (\d{1,2}:[0-5]\d\.\d\d) \[(\d+)\]", fields[0])
        athlete = re.fullmatch(r"([^ ()]+ [^ ()]+)(?: \([MD]?[1-9]\))?", fields[1])
        team = re.fullmatch(r"([^ /]+) / [^/]+", fields[2])
        if not finish or not athlete or not team:
            raise ValueError("Invalid Matsudo finish fields")
        rows.append(dict(locator=locator, name=athlete[1], team=team[1], bib=finish[3],
                         time=finish[2], rank=int(finish[1]), heat=heat, rank_scope="group",
                         round="timed-final", variant="regular"))
    if len(rows) != len(rule["pointers"]):
        raise ValueError("Missing reviewed Matsudo lane")
    return rows
