"""Read-only deployment inventory. Stream to python3 -I -B -; stdout is private JSON."""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import time

STATE = Path("/var/lib/ekiden")
LOCK = Path("/run/lock/ekiden-deploy.lock")
BUILDER = "ekiden-source"
CONTAINER = "buildx_buildkit_ekiden-source0"
SOCKET = "unix:///var/run/docker.sock"
DOCKER = ["/usr/bin/docker", "--host", SOCKET, "--config", "/etc/ekiden/source-docker"]
SHA = r"[0-9a-f]{40}"
IDENTITY = r"sha256:[0-9a-f]{64}"
GHCR = "ghcr.io/stagnantwater657/ekiden-database"
REPOS = ("ekiden-local", "ekiden-source", GHCR)


def require(value, why):
    if not value:
        raise ValueError(why)


def docker(*args, timeout=25):
    result = subprocess.run([*DOCKER, *args], check=True, capture_output=True, timeout=timeout,
                            env={"PATH": "/usr/bin:/bin", "HOME": "/root", "LC_ALL": "C"})
    return result.stdout.decode("utf8").strip()


def byte_count(token):
    match = re.fullmatch(r"(\d+(?:\.\d+)?)([kMGTPE]?)(i?)B", token, re.I)
    if not match:
        return None
    exponent = "BKMGTPE".index((match[2] or "B").upper())
    return int(float(match[1]) * (1024 if match[3] else 1000)**exponent)


def epoch(text):
    value = dt.datetime.fromisoformat(re.sub(r"\.\d+", "", text).replace("Z", "+00:00"))
    require(value.tzinfo is not None, "timestamp must include offset")
    return int(value.timestamp())


def record(path):
    # Never call the deployment program's legacy record migration from a simulation.
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022
            and info.st_size <= 8192, "untrusted state")
    row = json.loads(path.read_bytes())
    require(set(row) == {"sha", "image_id", "config_digest", "ref"}
            and re.fullmatch(SHA, row["sha"]) and re.fullmatch(IDENTITY, row["image_id"])
            and (row["config_digest"] is None or re.fullmatch(IDENTITY, row["config_digest"]))
            and row["ref"] == f'ekiden-local:{row["sha"]}-{row["image_id"][7:]}',
            "invalid deployment reference")
    if path.parent.name == "ready":
        require(path.name == row["sha"] + ".json", "ready record mismatch")
    return {**row, "mtime": int(info.st_mtime)}


def records():
    for path in (*reversed(STATE.parents), STATE, STATE / "ready"):
        info = path.lstat()
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022,
                "untrusted state directory")
    refs = {k: record(STATE / (k + ".json")) for k in ("current", "previous")}
    refs["ready"] = [record(f) for f in sorted((STATE / "ready").iterdir())]
    return refs


def sizes(verbose, ids):
    """Docker can print ID prefixes and a line per tag. Never sum duplicate rows."""
    out = {}
    for line in verbose.splitlines():
        if "Containers space usage" in line:
            break
        fields = line.split()
        if len(fields) < 8 or not re.fullmatch("[0-9a-f]{12,64}", fields[2]):
            continue
        matched = [i for i in ids if i[7:].startswith(fields[2])]
        if len(matched) != 1:
            continue
        key = matched[0]
        unique = byte_count(fields[-2])
        users = int(fields[-1]) if fields[-1].isdigit() else None
        row = {"unique_bytes": unique, "df_users": users}
        require(key not in out or row == out[key], "conflicting image sizes")
        out[key] = row
    return out


def image_inventory(refs):
    tags = {}
    for line in docker("image", "ls", "-a", "--no-trunc", "--format",
                       "{{.ID}} {{.Repository}} {{.Tag}}").splitlines():
        key, repo, tag = line.split()
        require(re.fullmatch(IDENTITY, key), "image identity")
        tags.setdefault(key, set()).add(repo + ":" + tag)
    project = sorted(k for k, aliases in tags.items()
                     if any(a.split(":")[0] in REPOS for a in aliases))
    require(0 < len(project) <= 512, "unexpected image count")
    users = set()
    containers = docker("container", "ls", "-aq", "--no-trunc").split()
    if containers:
        identities = docker("container", "inspect", "--format", "{{.Image}} {{.Config.Image}}",
                            *containers).splitlines()
        require(len(identities) == len(containers), "incomplete container list")
        for item in identities:
            actual, configured = item.split()
            require(re.fullmatch(IDENTITY, actual), "invalid container image")
            users.update((actual, configured))
    sizes_by_id = sizes(docker("system", "df", "--verbose", timeout=55), tags)
    linked = [refs["current"], refs["previous"], *refs["ready"]] if refs else []
    # Whitelist metadata only. No Config.Env, commands, or raw inspect objects.
    fmt = '{{.Id}} {{.Created}} {{if .Config.Labels}}{{json (index .Config.Labels "org.opencontainers.image.revision")}}{{else}}null{{end}}'
    rows = []
    for line in docker("image", "inspect", "--format", fmt, *project, timeout=36).splitlines():
        key, created, encoded = line.split(" ", 2)
        revision = json.loads(encoded)
        require(key in project, "unexpected image")
        aliases = tags[key]
        safe = sorted(a for a in aliases if a.split(":")[0] in REPOS
                      and re.fullmatch(r"[^:]+:(?:sha-)?[0-9a-f]{40}(?:-[0-9a-f]{64})?", a))
        aliases_in_use = any(r["image_id"] == key and r["config_digest"] and
                             {r["config_digest"], r["config_digest"][7:]} & users for r in linked)
        rows.append({"id": key, "created": epoch(created), "tags": safe,
                     "foreign_tag": len(safe) != len(aliases),
                     "revision": revision if isinstance(revision, str) and re.fullmatch(SHA, revision) else None,
                     "used": aliases_in_use or bool(({key, key[7:]} | aliases) & users),
                     **sizes_by_id.get(key, {"unique_bytes": None, "df_users": None})})
    require(sorted(x["id"] for x in rows) == project, "missing image")
    return rows


def builder_record():
    # Match the project diagnostic boundary. Global Buildx discovery can contact
    # unrelated endpoints. Read only this root-managed instance, never credentials.
    path = Path("/etc/ekiden/source-docker/buildx/instances") / BUILDER
    for parent in reversed(path.parents):
        info = parent.lstat()
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022,
                "untrusted builder directory")
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022
            and info.st_size <= 65536, "untrusted builder record")
    return json.loads(path.read_bytes())


def cache_inventory():
    b = builder_record()
    require(b["Name"] == BUILDER and b["Driver"] == "docker-container" and len(b["Nodes"]) == 1
            and b["Nodes"][0]["Endpoint"] == SOCKET
            and b["Nodes"][0]["Name"] == BUILDER + "0", "wrong builder")
    fmt = "{{.State.Running}} {{range .Mounts}}{{.Type}}:{{.Name}}:{{.Destination}}{{end}}"
    state = docker("container", "inspect", "--format", fmt, CONTAINER)
    require(state == f"true volume:{CONTAINER}_state:/var/lib/buildkit", "builder not active or wrong volume")
    owners = docker("container", "ls", "-a", "--filter", "volume=" + CONTAINER + "_state",
                    "--format", "{{.Names}}").splitlines()
    require(owners == [CONTAINER], "builder volume not exclusive")
    rows = docker("buildx", "du", "--builder", BUILDER, "--format", "{{json .}}", timeout=45)
    result = []
    for line in rows.splitlines():
        row = json.loads(line)
        require(re.fullmatch("[a-z0-9]{12,64}", row["ID"]), "cache id")
        stamp = row["LastUsedAt"] or ""
        match = re.fullmatch(r"(\d+) (hours?|days?|weeks?|months?|years?) ago", stamp)
        units = {"hour": 1, "day": 24, "week": 168, "month": 672, "year": 8760}
        hours = int(match[1]) * units[match[2].rstrip("s")] if match else None
        require(row["Parents"] is None or isinstance(row["Parents"], list), "cache parents")
        result.append({"id": row["ID"], "parents": row["Parents"] or [],
                       "reclaimable": row["Reclaimable"], "shared": row["Shared"],
                       "age_hours_floor": hours, "bytes": byte_count(row["Size"])})
    return result


def journal_inventory():
    # Only allocated block counts of persistent journal files. No filenames,
    # machine IDs, user IDs, contents, or vacuum operations leave the server.
    root = Path("/var/log/journal")
    require(root.resolve(strict=True) == root, "journal root")
    archives = []
    active = 0
    for machine in root.iterdir():
        if machine.is_symlink() or not machine.is_dir():
            continue
        for child in machine.iterdir():
            info = child.lstat()
            if not stat.S_ISREG(info.st_mode) or not child.name.endswith((".journal", ".journal~")):
                continue
            amount = info.st_blocks * 512
            if child.name.endswith(".journal") and "@" in child.name and info.st_nlink == 1:
                archives.append({"key": hashlib.sha256(child.name.encode()).hexdigest()[:16],
                                 "mtime": int(info.st_mtime), "bytes": amount})
            else:
                active += amount
    return {"active_or_other_bytes": active, "archives": sorted(archives, key=lambda i: i["mtime"]),
            "same_disk": root.stat().st_dev == STATE.stat().st_dev}


def inventory(*, include_journals=True):
    errors = {}
    def probe(group, fn):
        try:
            return fn()
        except Exception as exc:
            if getattr(exc, "code", None) == "OPERATION_INTERRUPTED":
                raise
            errors[group] = type(exc).__name__
            return None
    refs = probe("records", records)
    rows = probe("images", lambda: image_inventory(refs))
    cache = probe("builder", cache_inventory)
    journals = probe("journals", journal_inventory) if include_journals else None
    def same_disk():
        docker_root = docker("info", "--format", "{{.DockerRootDir}}")
        return docker_root == "/var/lib/docker" and all(
            Path(p).stat().st_dev == STATE.stat().st_dev for p in
            ("/var/lib/docker", "/var/lib/containerd",
             f"/var/lib/docker/volumes/{CONTAINER}_state/_data"))
    disk = shutil.disk_usage(STATE)
    return {"schema": 1, "builder": BUILDER, "timestamp": int(time.time()),
            "total": disk.total, "free": disk.free, "same_disk": probe("mounts", same_disk),
            "records": refs, "images": rows, "cache": cache, "journals": journals, "errors": errors}


def collect():
    import fcntl
    # Never create a missing lock. A busy deployment gets priority.
    with os.fdopen(os.open(LOCK, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        st = os.fstat(f.fileno())
        require(stat.S_ISREG(st.st_mode) and st.st_uid == 0 and not st.st_mode & 0o022, "untrusted lock")
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        require(os.path.samestat(st, LOCK.lstat()), "lock changed")
        return inventory()


if __name__ == "__main__":
    try:
        print(json.dumps(collect(), separators=(",", ":")))
    except Exception as exc:
        sys.exit("Inventory unavailable: " + type(exc).__name__)
