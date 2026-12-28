"""Ekiden disk maintenance: deterministic pre/post plans, without a deletion backend."""
import argparse
from collections import Counter
from graphlib import TopologicalSorter
import hashlib
import json
from pathlib import Path
import re
import sys

from disk_inventory import BUILDER, GHCR, IDENTITY, SHA, epoch, require

REPO = "stagnantwater657/ekiden-database"
GIB = 1024 ** 3
DAY = 86400
FLOOR, ALERT, TARGET = 12 * GIB, 16 * GIB, 20 * GIB
CACHE_LIMIT, JOURNAL_TARGET = 3 * GIB, GIB
KEEP_VERSIONS = 3
GRACE = 7 * DAY


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def size(value):
    require(type(value) is int and value >= 0, "invalid byte count")
    return value


def successes(history, now):
    require(history["repo"] == REPO, "wrong repository")
    runs = []
    origins = {}
    for event in history["successes"]:
        sha, run = event["sha"], event["run_id"]
        start, end = epoch(event["started_at"]), epoch(event["at"])
        require(re.fullmatch(SHA, sha) and type(run) is int and run > 0
                and 0 < start <= end <= now, "invalid release")
        require(event["workflow"] in ("deploy-source.yml", "deploy.yml"), "unknown workflow")
        origin = (sha, event["workflow"])
        require(origins.setdefault(run, origin) == origin, "conflicting run identity")
        runs.append((end, start, sha, run, event["workflow"]))
    require(type(history["complete"]) is bool and isinstance(history["uncertain"], list)
            and all(re.fullmatch(SHA, s) for s in history["uncertain"]), "invalid history")
    require(len(set(v[0] for v in runs)) == len(runs), "indistinguishable releases")
    latest = {}
    for item in sorted(runs, reverse=True):
        latest.setdefault(item[2], item)
    return latest


def check_record(ref):
    require(re.fullmatch(SHA, ref["sha"]) and re.fullmatch(IDENTITY, ref["image_id"])
            and (ref["config_digest"] is None or re.fullmatch(IDENTITY, ref["config_digest"]))
            and ref["ref"] == f'ekiden-local:{ref["sha"]}-{ref["image_id"][7:]}',
            "bad deployment record")


def release_window(history):
    return 0 if history["complete"] else epoch(history["since"])


def image_plan(data, history, phase, pressure, after_run, *, activations=None):
    now, records = data["timestamp"], data["records"]
    # A running deployment cannot have a GitHub completion receipt yet.
    # Only the in-process, locked deployer supplies local health-confirmed events.
    events = successes(history, now) if activations is None else activations
    protected = list(events)[:KEEP_VERSIONS]
    current, previous = records["current"], records["previous"]
    ready = {}
    for item in [current, previous, *records["ready"]]:
        check_record(item)
    for item in records["ready"]:
        require(item["sha"] not in ready, "duplicate ready record")
        ready[item["sha"]] = item
    images = {i["id"]: i for i in data["images"]}
    require(len(images) == len(data["images"]), "duplicate image")
    for ref in (current, previous):
        require(ref["image_id"] in images and ref["ref"] in images[ref["image_id"]]["tags"],
                "protected image missing")
        require(images[ref["image_id"]]["revision"] == ref["sha"], "protected revision mismatch")
    require(images[current["image_id"]]["used"] is True, "current image not attached")
    require(len(protected) == KEEP_VERSIONS and current["sha"] == protected[0]
            and set(protected) <= {image["revision"] for image in images.values()},
            "recent releases not verified")
    since = release_window(history) if activations is None else 0
    require(since <= events[protected[-1]][1], "incomplete recent history")
    require(current["sha"] not in history["uncertain"], "current release ambiguous")
    if phase == "post":
        require(type(after_run) is int and after_run == events[protected[0]][3]
                and events[protected[0]][1] <= current["mtime"] <= events[protected[0]][0],
                "no matching post-activation receipt")
    counts = Counter(i["revision"] for i in images.values())
    blocked_ids = {i[k] for i in (current, previous) for k in ("image_id", "config_digest")}
    blocked_shas = {current["sha"], previous["sha"], *protected}
    rows = []
    for key, image in sorted(images.items(), key=lambda pair: pair[1]["created"]):
        require(re.fullmatch(IDENTITY, key), "invalid image id")
        sha, tags, unique = image["revision"], image["tags"], image["unique_bytes"]
        if unique is not None:
            size(unique)
        local = f"ekiden-local:{sha}-{key[7:]}"
        event, record = events.get(sha), ready.get(sha)
        repository = GHCR if event and event[4] == "deploy.yml" else BUILDER
        source = f"{repository}:{sha}"
        decision = "keep"
        if key == current["image_id"]:
            reason = "current"
        elif key == previous["image_id"]:
            reason = "rollback"
        elif key in blocked_ids or sha in blocked_shas:
            reason = "latest-three"
        elif image["used"] is not False or type(image["df_users"]) is not int or image["df_users"] != 0:
            reason = "attached-or-unknown"
        elif not sha or not re.fullmatch(SHA, sha) or counts[sha] != 1:
            reason = "ambiguous-revision"
        elif sha in history["uncertain"] or not event or event[1] < since:
            reason = "no-definitive-release"
        elif image["foreign_tag"] is not False or sorted(tags) != sorted([source, local]):
            reason = "tag-mismatch"
        elif (not record or record["image_id"] != key or record["ref"] != local
              or record["config_digest"] is None):
            reason = "unmatched-ready"
        elif any(r["sha"] != sha and {key, record["config_digest"]} & {r["image_id"], r["config_digest"]}
                 for r in [current, previous, *ready.values()]):
            reason = "other-ready"
        elif (not event[1] <= record["mtime"] <= event[0]
              or not 0 < image["created"] <= record["mtime"]):
            reason = "pending-or-rebuilt"
        elif now - max(event[0], record["mtime"]) <= GRACE:
            reason = "seven-day-grace"
        elif unique is None:
            reason = "unmeasured"
        elif phase == "pre" and not pressure:
            reason = "enough-space"
        else:
            # A retired ready pointer and its two tags must be reviewed as one unit.
            # The mere presence of a successful run never authorizes untagging.
            decision, reason = "retirement-proposal", "old-release"
        rows.append({"id": key, "sha": sha, "created": image["created"], "tags": tags,
                     "decision": decision, "reason": reason, "unique_bytes": unique,
                     "run_id": event[3] if event else None,
                     "ready": record["sha"] + ".json" if record else None})
    return rows


def cache_plan(entries, pressure):
    index = {e["id"]: e for e in entries}
    require(len(index) == len(entries), "duplicate cache")
    total = sum(size(e["bytes"]) for e in entries)
    parents = set()
    for e in entries:
        require(re.fullmatch("[a-z0-9]{12,64}", e["id"]) and set(e["parents"]) <= index.keys(),
                "invalid cache graph")
        require(isinstance(e["parents"], list) and e["id"] not in e["parents"], "invalid parents")
        parents.update(e["parents"])
    tuple(TopologicalSorter({key: row["parents"] for key, row in index.items()}).static_order())
    rows = []
    for entry in entries:
        hours = entry["age_hours_floor"]
        if entry["reclaimable"] is not True or entry["shared"] is not False:
            reason = "in-use-or-shared"
        elif entry["id"] in parents:
            reason = "referenced"
        elif type(hours) is not int or hours <= 168:
            reason = "hot-or-unknown"
        elif not pressure and total <= CACHE_LIMIT:
            reason = "within-budget"
        else:
            reason = "old-leaf"
        rows.append({**entry, "reason": reason, "candidate": reason == "old-leaf"})
    return rows


def journal_scenario(journal):
    """Separate host-wide scenario, never part of the project's candidate list."""
    archives = sorted(journal["archives"], key=lambda row: row["mtime"])
    require(len({r["key"] for r in archives}) == len(archives), "ambiguous journal")
    used = size(journal["active_or_other_bytes"]) + sum(size(row["bytes"]) for row in archives)
    older, amount = [], 0
    for row in archives:
        if used - amount <= JOURNAL_TARGET:
            break
        older.append(row)
        amount += row["bytes"]
    return {"scope": "system-only-separate-approval", "used_bytes": used,
            "target_bytes": JOURNAL_TARGET, "same_disk": journal["same_disk"],
            "archive_scenario_bytes": amount, "oldest_archives": older}


def triggers(phase, free, cache_total):
    reasons = []
    if phase == "post":
        reasons.append("post-release-review")
    if free < TARGET:
        reasons.append("below-target")
    if cache_total > CACHE_LIMIT:
        reasons.append("cache-over-budget")
    return reasons


def plan(data, history, phase="pre", after_run=None):
    require(type(data["schema"]) is int and data["schema"] == 1 and data["builder"] == BUILDER and phase in ("pre", "post"),
            "unsupported inventory or phase")
    free = size(data["free"])
    require(free <= size(data["total"]) and type(data["timestamp"]) is int, "invalid sample")
    pressure = free < TARGET
    errors = dict(data["errors"])
    images, cache, journal = [], [], None
    if phase == "pre" and after_run is not None:
        errors["records"] = "unexpected release ID"
    if data["same_disk"] is not True:
        errors["mounts"] = "state and Docker storage not proven on the same disk"
    try:
        if not errors.keys() & {"images", "records", "mounts"}:
            images = image_plan(data, history, phase, pressure, after_run)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError):
        errors["images"] = "cannot verify release references"
    try:
        if "builder" not in errors and "mounts" not in errors:
            cache = cache_plan(data["cache"], pressure)
    except (ValueError, KeyError, TypeError):
        errors["builder"] = "cannot verify cache references"
    try:
        if "journals" not in errors:
            journal = journal_scenario(data["journals"])
    except (ValueError, KeyError, TypeError):
        errors["journals"] = "journal inventory unavailable"
    if errors.keys() - {"journals"}:
        # A partial inventory can still describe protected objects, never propose pruning.
        for row in images:
            if row["decision"] != "keep":
                row.update(decision="keep", reason="incomplete-inventory")
        for row in cache:
            if row["candidate"]:
                row.update(candidate=False, reason="incomplete-inventory")
    proposals = [r for r in images if r["decision"] == "retirement-proposal"]
    image_bytes = sum(r["unique_bytes"] for r in proposals)
    cache_bytes = sum(r["bytes"] for r in cache if r["candidate"])
    report = {
        "mode": "simulation", "phase": phase, "timestamp": data["timestamp"],
        "scope": REPO, "input_digest": fingerprint([data, history, phase, after_run]),
        "after_run": after_run, "triggers": triggers(phase, free, sum(r["bytes"] for r in cache)),
        "gate": "hold" if free < FLOOR or errors.keys() - {"journals"} else "recheck-live-free",
        "current_free_bytes": free, "disk_floor_bytes": FLOOR, "alert_bytes": ALERT,
        "target_bytes": TARGET, "below_floor": free < FLOOR, "alert": free < ALERT,
        "shortfall_bytes": max(FLOOR - free, 0), "cache_limit_bytes": CACHE_LIMIT,
        "images": images, "cache": cache, "system_journal_scenario": journal, "errors": errors,
        "image_retirement_count": len(proposals), "image_unique_bytes": image_bytes,
        "unreferenced_cache_bytes": cache_bytes, "deleted": 0, "released_bytes": 0,
        "estimated_free_if_retired": free + image_bytes + cache_bytes,
    }
    report["plan_digest"] = fingerprint(report)
    return report


def aggregate_plan(data, history):
    """Legacy capacity snapshot: version shortlist only. Never synthesize Docker identities."""
    now = epoch(data["disk"]["utc"])
    free = size(data["end_free"])
    stats = data["inventory"]
    ages = data["other_ages"]
    count = size(stats["other_project_ids"])
    require(count == sum(size(x) for x in ages.values())
            == stats["other_project_ids_also_ready"] == data["unique"]["other_images_with_only_project_tags"]
            and stats["project_ids"] == count + stats["protected_ids"]
            and data["unique"]["unique_unavailable"] == 0
            and all(data["disk"]["on_state_disk"].get(k) is True for k in ("docker", "buildvol", "state")),
            "inconsistent aggregate")
    total = size(data["unique"]["unique_bytes"]["other"])
    events = successes(history, now)
    since = release_window(history)
    require(len(events) >= KEEP_VERSIONS and list(events.values())[KEEP_VERSIONS - 1][1] >= since,
            "cannot verify latest releases")
    versions = []
    for rank, (end, start, sha, run, workflow) in enumerate(events.values()):
        if rank < KEEP_VERSIONS:
            reason = "latest-three"
        elif sha in history["uncertain"] or start < since:
            reason = "history-gap"
        elif now - end <= GRACE:
            reason = "seven-day-grace"
        else:
            reason = "needs-image-reference-check"
        versions.append({"sha": sha, "run_id": run, "at": end, "reason": reason,
                         "repository": GHCR if workflow == "deploy.yml" else BUILDER})
    possible = min(count - size(ages["under7d"]),
                   sum(r["reason"] == "needs-image-reference-check" for r in versions))
    builder = data["builder"]
    report = {
        "mode": "aggregate-only", "phase": "pre", "scope": REPO, "timestamp": now,
        "input_digest": fingerprint([data, history]), "current_free_bytes": free,
        "gate": "hold", "alert": free < ALERT, "shortfall_bytes": max(FLOOR - free, 0),
        "target_shortfall_bytes": max(TARGET - free, 0),
        "triggers": triggers("pre", free, size(builder["total"]["bytes"])),
        "versions": versions, "unconfirmed_count_limit": possible,
        "other_images": count, "other_unique_bytes": total,
        "if_equal_size_and_all_verified_bytes": possible * total // count if count else 0,
        "unverified_old_cache_leaves": builder["not_referenced_by_others_and_over7d"],
        "journal_separate_theoretical_excess_bytes": max(size(data["journal_bytes"]) - JOURNAL_TARGET, 0),
        "images": [], "cache": [], "deleted": 0, "released_bytes": 0,
        "errors": {"detail": "missing per-object inventory, no retirement proposals"},
    }
    report["plan_digest"] = fingerprint(report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--history", type=Path, required=True)
    parser.add_argument("--after-run", type=int, help="Post-release review for this successful run ID")
    parser.add_argument("--aggregate", action="store_true", help="Legacy totals only, never select objects")
    args = parser.parse_args()
    data, history = (json.loads(p.read_text(encoding="utf-8-sig")) for p in (args.inventory, args.history))
    if args.aggregate and args.after_run is not None:
        parser.error("post-release checks require actual object references")
    if args.aggregate:
        report = aggregate_plan(data, history)
    else:
        phase = "post" if args.after_run is not None else "pre"
        report = plan(data, history, phase, args.after_run)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 2 if report["errors"] else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError):
        sys.exit("Invalid or incomplete disk evidence. Hold all maintenance.")
