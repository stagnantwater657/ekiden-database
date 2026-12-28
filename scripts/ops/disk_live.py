"""Locked Ekiden source-deployment maintenance. No standalone or remote command."""
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile
import time

import disk_inventory as inv
import disk_maintenance as policy
from disk_inventory import require

HOME = inv.STATE / "maintenance-v1"
LEDGER = HOME / "activations.json"
PENDING = HOME / "pending.json"
BATCH_LIMIT = 5


def assert_locked():
    """Require the dispatcher process itself to own the exclusive Linux flock."""
    lock = inv.LOCK.lstat()
    require(stat.S_ISREG(lock.st_mode) and lock.st_uid == 0 and not lock.st_mode & 0o022,
            "untrusted deployment lock")
    for fd in Path("/proc/self/fd").iterdir():
        try:
            if not os.path.samestat(lock, fd.stat()):
                continue
            info = (Path("/proc/self/fdinfo") / fd.name).read_text()
            if any(re.match(r"lock:\s+\d+:\s+FLOCK\s+ADVISORY\s+WRITE\s+" +
                            str(os.getpid()) + r"\s", line) for line in info.splitlines()):
                return
        except FileNotFoundError:
            continue
    raise ValueError("deployment lock not held")


def safe_home():
    for path in (*reversed(HOME.parents), HOME, HOME / "retired"):
        st = path.lstat()
        require(stat.S_ISDIR(st.st_mode) and st.st_uid == 0 and not st.st_mode & 0o022,
                "untrusted state directory")
    require(HOME.stat().st_mode & 0o077 == 0, "private state required")


def store(path, obj):
    with tempfile.NamedTemporaryFile(mode="w", dir=HOME, delete=False) as f:
        json.dump(obj, f, sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)
    sync_state(path.parent)
    if path.parent != HOME:
        sync_state()


def sync_state(directory=None):
    fd = os.open(directory or HOME, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def read_state(path):
    st = path.lstat()
    require(stat.S_ISREG(st.st_mode) and st.st_uid == 0 and not st.st_mode & 0o077
            and st.st_size <= 4 * 1024**2, "untrusted state file")
    return json.loads(path.read_bytes())


def free():
    return shutil.disk_usage(inv.STATE).free


def record_body(ref):
    return {k: v for k, v in ref.items() if k != "mtime"}


def assert_health(api, refs):
    current = refs["current"]
    require(api.healthy(record_body(current)), "unhealthy active version")
    for row in (current, refs["previous"]):
        require(resolve(row["ref"]) == row["image_id"], "protected tag drift")


def resolve(tag):
    return inv.docker("image", "inspect", "--format", "{{.Id}}", tag)


def ready_time(sha):
    return (inv.STATE / "ready" / (sha + ".json")).lstat().st_mtime_ns


def activation(ref, end):
    policy.check_record(ref)
    require(0 < ref["mtime"] <= end, "invalid activation time")
    return {"ready": ref, "ns": ready_time(ref["sha"]), "activated": end}


def active_events(ledger, now):
    # The ledger is newest-first and contains only verified distinct versions.
    # No synthetic GitHub run IDs. Old ready files alone are not evidence.
    events = {}
    upper = now
    for row in ledger:
        ready = row["ready"]
        policy.check_record(ready)
        sha, start, end = ready["sha"], ready["mtime"], row["activated"]
        require(sha not in events and 0 < start <= end <= upper
                and row["ns"] // 10**9 == start, "invalid activation order")
        events[sha] = (end, start, sha, None, "deploy-source.yml")
        upper = end
    return events


def proposals(snapshot, ledger, stage, requested):
    require(not snapshot["errors"] and snapshot["same_disk"] is True
            and snapshot["builder"] == inv.BUILDER, "partial inventory")
    events = active_events(ledger, snapshot["timestamp"])
    low = snapshot["free"] < policy.TARGET
    images = policy.image_plan(snapshot, {"uncertain": []}, "pre", low or stage == "post", None,
                               activations=events)
    cache = policy.cache_plan(snapshot["cache"], low)
    actual = {r["sha"]: r for r in snapshot["records"]["ready"]}
    proofs = {r["ready"]["sha"]: r for r in ledger}
    candidates = []
    for row in images:
        sha = row["sha"]
        if row["decision"] != "retirement-proposal" or sha == requested:
            continue
        proof = proofs[sha]
        if actual[sha] == proof["ready"] and ready_time(sha) == proof["ns"]:
            candidates.append(row)
    return candidates, [r for r in cache if r["candidate"]]


def retire(item, proof, expected, *, actor):
    """Called under the deployment lock. Leave a durable interlock on partial failure."""
    key, sha = item["id"], item["sha"]
    require(not os.path.lexists(PENDING) and item["decision"] == "retirement-proposal"
            and re.fullmatch(inv.IDENTITY, key) and re.fullmatch(inv.SHA, sha), "unsafe retirement")
    local, source = f"ekiden-local:{sha}-{key[7:]}", f"ekiden-source:{sha}"
    require(sorted(item["tags"]) == sorted([local, source]), "unexpected tags")
    refs = inv.records()
    require(all(refs[k] == expected[k] for k in ("current", "previous")), "deployment changed")
    ready, = [r for r in refs["ready"] if r["sha"] == sha]
    require(ready == proof["ready"] and ready["image_id"] == key and ready["ref"] == local
            and ready["config_digest"] and ready_time(sha) == proof["ns"], "ready changed")
    for r in [refs["current"], refs["previous"], *refs["ready"]]:
        if r is ready:
            continue
        require(sha != r["sha"] and not {r["image_id"], r["config_digest"]} &
                {key, ready["config_digest"]}, "protected image")
    # Re-check all image aliases and all containers, including stopped containers.
    image, = [i for i in inv.image_inventory(refs) if i["id"] == key]
    require(image["used"] is False and type(image["df_users"]) is int
            and image["df_users"] == 0 and image["foreign_tag"] is False
            and image["revision"] == sha and sorted(image["tags"]) == sorted([local, source])
            and image["created"] == item["created"] and image["unique_bytes"] is not None
            and resolve(local) == resolve(source) == key, "live references changed")
    old = inv.STATE / "ready" / (sha + ".json")
    backup = HOME / "retired" / f"{sha}-{proof['ns']}.json"
    require(not os.path.lexists(backup) and inv.record(old) == ready, "conflicting archive")
    store(PENDING, {"actor": actor, "image": item, "proof": proof, "free": free()})
    # Keep the exact ready reference in a private archive. Never force-remove
    # an image ID or let Docker remove other untagged parent images.
    os.rename(old, backup)
    sync_state(backup.parent)
    sync_state(old.parent)
    for tag in (source, local):
        require(resolve(tag) == key, "tag changed")
        inv.docker("image", "rm", "--no-prune", tag, timeout=60)
    require(key not in inv.docker("image", "ls", "-aq", "--no-trunc").split(),
            "image still present")
    done = {"actor": actor, "id": key, "sha": sha, "free": free(), "at": int(time.time())}
    store(backup.with_suffix(".receipt"), done)
    PENDING.unlink()
    sync_state()
    return done


def prune_one(candidate):
    # Never broaden the first plan to parents that become newly unreferenced.
    require(not os.path.lexists(PENDING), "interrupted maintenance")
    key = candidate["id"]
    rows = policy.cache_plan(inv.cache_inventory(), free() < policy.TARGET)
    require(any(r["candidate"] and r["id"] == key for r in rows), "cache eligibility changed")
    store(PENDING, {"cache_id": key, "free": free()})
    subprocess.run([*inv.DOCKER, "buildx", "prune", "--builder", inv.BUILDER,
                    "--filter", "id=" + key, "--filter", "until=168h"],
                   input=b"y\n", capture_output=True, check=True, timeout=60,
                   env={"PATH": "/usr/bin:/bin", "HOME": "/root", "LC_ALL": "C"})
    require(key not in {r["id"] for r in inv.cache_inventory()}, "cache remained")
    PENDING.unlink()
    sync_state()

def operate(api, stage, sha, record, result):
    require(not os.path.lexists(PENDING), "interrupted maintenance")
    ledger = read_state(LEDGER)
    refs = inv.records()
    assert_health(api, refs)
    if stage == "post":
        # Only called after activate() returned successfully, never on build-only.
        current = refs["current"]
        ready, = [r for r in refs["ready"] if r["sha"] == sha]
        require(current["sha"] == sha and record == record_body(current) == record_body(ready),
                "activation mismatch")
        new = activation(ready, current["mtime"])
        ledger = [new, *(r for r in ledger if r["ready"]["sha"] != sha)]
        active_events(ledger, int(time.time()))
        store(LEDGER, ledger)
    require(ledger and record_body(ledger[0]["ready"]) == record_body(refs["current"]),
            "no receipt for current image")
    snapshot = inv.inventory(include_journals=False)
    require(snapshot["records"] == refs, "deployment changed")
    images, cache = proposals(snapshot, ledger, stage, sha)
    result.update(eligible_images=len(images), eligible_cache=len(cache))
    for item in images[:BATCH_LIMIT]:
        if stage == "pre" and free() >= policy.TARGET:
            break
        proof, = [r for r in ledger if r["ready"]["sha"] == item["sha"]]
        retire(item, proof, refs, actor=stage)
        result["images"].append(item["id"])
        ledger.remove(proof)
        store(LEDGER, ledger)
    for item in cache[:BATCH_LIMIT]:
        if free() >= policy.TARGET and sum(r["bytes"] for r in inv.cache_inventory()) <= policy.CACHE_LIMIT:
            break
        prune_one(item)
        result["cache"].append(item["id"])
    assert_health(api, inv.records())


def on_deployment(api, stage, sha, record=None):
    """In-process only, inside ekiden-deploy's exclusive deployment_lock."""
    require(os.geteuid() == 0 and api.STATE == inv.STATE and stage in ("pre", "post")
            and re.fullmatch(inv.SHA, sha), "unauthorized hook")
    assert_locked()
    safe_home()
    result = {"stage": stage, "requested": sha, "before": free(), "images": [], "cache": []}
    try:
        operate(api, stage, sha, record, result)
        result["status"] = "ok"
    except Exception as exc:
        # Never log raw Docker output, stdout from the deployment protocol,
        # or private configuration. Propagate interrupts to the dispatcher.
        result.update(status="hold", reason=type(exc).__name__)
        raise
    finally:
        remaining = free()
        result.update(after=remaining, alert=remaining < policy.ALERT,
                      below_floor=remaining < policy.FLOOR, at=int(time.time()))
        store(HOME / (stage + ".json"), result)
    return result
