"""Generate a private search checklist from held.csv. No requests or evidence writes."""

import argparse
import csv
import json
import os
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
import re


DISTANCES = {"半马": "ハーフマラソン", "全马": "マラソン"}


def read_groups(stream):
    reader = csv.DictReader(stream)
    required = {"记录键", "赛事", "日期", "项目"}
    headers = reader.fieldnames or []
    if not required.issubset(headers) or len(headers) != len(set(headers)):
        raise ValueError("列名重复，或缺少记录键、赛事、日期、项目")
    seen = set()
    groups = defaultdict(list)
    for row in reader:
        if None in row or any(not (row[k] or "").strip() for k in required):
            raise ValueError(f"第 {reader.line_num} 行缺必填值或列数异常")
        key, meet, day, event = (row[k].strip() for k in ("记录键", "赛事", "日期", "项目"))
        if key in seen:
            raise ValueError(f"第 {reader.line_num} 行记录键重复")
        seen.add(key)
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", day):
            raise ValueError(f"第 {reader.line_num} 行日期应为 YYYY-MM-DD")
        heat = (row.get("分组") or "").strip().removesuffix("組")
        if heat and not re.fullmatch(r"[0-9]+", heat):
            raise ValueError(f"第 {reader.line_num} 行分组应为组号或留空")
        school = (row.get("所属") or "").strip()
        groups[meet, date.fromisoformat(day), event].append(
            (key, heat, school, "比赛日待证" in (row.get("原因") or ""))
        )
    if not groups:
        raise ValueError("没有记录")
    return groups


def searches(meet, day, event, rows, account):
    distance = DISTANCES.get(event, event)
    start = day - timedelta(days=1)
    window = f"since:{start} until:{day + timedelta(days=8)}"
    source = f"from:{account}" if account else f'"{meet}"'
    site = f"site:x.com/{account}" if account else "site:x.com"
    title = f'"{meet}" {day.year}年 {distance}'
    heats = defaultdict(list)
    schools = set()
    for key, heat, school, _ in rows:
        heats[heat].append(key)
        if school:
            schools.add(school)
    return {
        "meet": meet, "date_hint": day.isoformat(), "event": event,
        "date_disputed_keys": sorted(key for key, _, _, flag in rows if flag),
        "account_hint": account,
        "organizer": {
            "verify_account_web": f'"{meet}" 公式 X 主催 -site:x.com',
            "images_x": f"{source} filter:images {window}",
            "results_x": f"{source} ({distance} OR 結果 OR 完走 OR 確定 OR リザルト) {window}",
            "corrections_x": f"{source} (訂正 OR 修正 OR 差し替え OR 再掲 OR 追記) since:{start}",
            "results_web": f"{site} {title} (結果 OR 記録集 OR 訂正)",
        },
        "heats": [
            {"heat_hint": h or None, "record_keys": sorted(heats[h]),
             "optional_x": f'{source} {distance} "{h}組" {window}' if h else None}
            for h in sorted(heats, key=lambda n: int(n or 0))
        ],
        "teams": [
            {"school_hint": school,
             "verify_account_web": f'"{school}" (陸上競技部 OR 駅伝部) 公式 X',
             "results_web": f'site:x.com "{school}" {title} (結果 OR リザルト)'}
            for school in sorted(schools)
        ],
        "official_site_web": f"{title} 公式 (結果 OR リザルト OR 記録集 OR 訂正) -site:x.com",
    }


def build_plan(stream, account=None, account_meets=()):
    groups = read_groups(stream)
    meets = {meet for meet, _, _ in groups}
    scope = set(account_meets)
    if account is not None:
        if not re.fullmatch(r"@?[A-Za-z0-9_]{1,15}", account):
            raise ValueError("请提供单个 X 用户名")
        account = account.removeprefix("@")
        if not scope:
            if len(meets) != 1:
                raise ValueError("多场赛事请用 --account-meet 逐一指定已核对的准确赛事名")
            scope = meets
    if scope and (not account or not scope <= meets):
        raise ValueError("--account-meet 须与 --account 一起使用，且赛事名必须与输入一致")
    return {
        "status": "search_plan_only",
        "notice": "尚未检索或核准。先从主办方或校方官网核对账号归属和覆盖届次，再核验成绩图、完赛及更正。"
                  "日期均为候选比赛日，since/until 仅限定发帖范围。请用原件确认项目比赛日，不以发帖日代替。",
        "record_count": sum(map(len, groups.values())),
        "groups": [searches(meet, day, event, rows, account if meet in scope else None)
                   for (meet, day, event), rows in sorted(groups.items())],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="held.csv")
    parser.add_argument("--output", type=Path, required=True, help="仓库外私有目录中新建的 .json")
    parser.add_argument("--account", help="须事先从官方来源逐届核对的主办方 X 用户名")
    parser.add_argument("--account-meet", action="append", default=[], help="账号适用的完整赛事名，可重复")
    args = parser.parse_args(argv)
    try:
        out = args.output
        if out.suffix.lower() != ".json" or out.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
            raise ValueError("输出必须是仓库外的新 .json 文件")
        with args.input.open(encoding="utf-8-sig", newline="") as stream:
            plan = build_plan(stream, args.account, args.account_meet)
        with open(out, "x", encoding="utf-8", opener=lambda p, flags: os.open(p, flags, 0o600)) as stream:
            json.dump(plan, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    except (ValueError, OSError, csv.Error, OverflowError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
