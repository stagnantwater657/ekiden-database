#!/usr/bin/python3 -I
"""Select CI runtime packages and download one to an unpublished, verified file."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing, contextmanager
import hashlib
import http.client
import os
from pathlib import Path
import re
import stat
import tempfile
import threading
import time
import zipfile


REPO = "stagnantwater657/ekiden-database"
API = "/repos/" + REPO
JOBS = {"check", "Docker 29.1.3 containerd archive compatibility",
        "COS benchmark offline SDK tests", "Source deployment policy and resource limits",
        "Verified runtime packages"}
SHA256 = re.compile("[0-9a-f]{64}")
LIMIT = 64 * 1024 * 1024
PARTS = 4
FIRST_SECONDS = 20
TOTAL_SECONDS = 720


class ArtifactError(RuntimeError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def require(ok):
    if not ok:
        raise ValueError("invalid runtime artifact")


def positive(value):
    return type(value) is int and value > 0


def page(data, key):
    items = data[key]
    count = data["total_count"]
    require(isinstance(items, list) and type(count) is int and len(items) == count <= 100)
    return items


def check_archive(artifact):
    require(positive(artifact["id"]) and artifact["expired"] is False
            and positive(artifact["size_in_bytes"]) and PARTS <= artifact["size_in_bytes"] <= LIMIT
            and re.fullmatch("sha256:[0-9a-f]{64}", artifact["digest"]))


def packages(items, run_id, attempt, sha, parent):
    found = {}
    seen = set()
    for item in items:
        name = item["name"]
        if not name.startswith(("ekiden-full-", "ekiden-delta-")):
            continue
        _, kind, source, number, *hashes = name.split("-")
        require(source == str(run_id) and re.fullmatch("[1-9][0-9]*", number)
                and int(number) <= attempt and len(hashes) == (3 if kind == "full" else 2)
                and all(SHA256.fullmatch(h) for h in hashes))
        if int(number) < attempt:
            continue  # a workflow rerun does not remove artifacts from older attempts
        require(kind not in seen)
        seen.add(kind)
        if parent and item["expired"] is True:
            continue
        check_archive(item)
        origin = item["workflow_run"]
        require(positive(origin["id"]) and origin["id"] == run_id
                and origin["head_sha"] == sha and origin["head_branch"] == "main"
                and positive(origin["repository_id"]) and positive(origin["head_repository_id"])
                and origin["repository_id"] == origin["head_repository_id"])
        found[kind] = item, hashes
    return found


def select(sha, get, platform):
    try:
        require(re.fullmatch("[0-9a-f]{40}", sha))
        if platform is not None:
            require(all(SHA256.fullmatch(h) for h in platform))
            require(get(f"{API}/branches/main")["commit"]["sha"] == sha)
        runs = page(get(f"{API}/actions/workflows/ci.yml/runs?event=push&head_sha={sha}&per_page=100"),
                    "workflow_runs")
        matching = [r for r in runs if r["head_sha"] == sha and r["head_branch"] == "main"
                    and r["event"] == "push" and r["path"] == ".github/workflows/ci.yml"
                    and r["repository"]["full_name"] == REPO]
        if not matching and platform is None:
            return None
        require(matching and all(positive(r["id"]) for r in matching))
        run = max(matching, key=lambda r: r["id"])
        run_id, attempt = run["id"], run["run_attempt"]
        require(positive(attempt) and sum(r["id"] == run_id for r in matching) == 1
                and run["head_repository"]["full_name"] == REPO)
        passed = run["status"] == "completed" and run["conclusion"] == "success"
        if platform is None and not passed:
            return None
        require(passed)
        path = f"{API}/actions/runs/{run_id}"
        items = page(get(f"{path}/artifacts?per_page=100"), "artifacts")
        found = packages(items, run_id, attempt, sha, platform is None)
        if platform is None and "full" not in found:
            return None
        jobs = page(get(f"{path}/jobs?filter=latest&per_page=100"), "jobs")
        for name in JOBS:
            job, = (j for j in jobs if j["name"] == name)
            require(job["status"] == "completed" and job["conclusion"] == "success"
                    and positive(job["run_id"]) and job["run_id"] == run_id and job["head_sha"] == sha
                    and positive(job["run_attempt"]) and job["run_attempt"] == attempt)
        full, hashes = found["full"]
        require(platform is None or hashes[:2] == platform)
        target = hashes[-1]
        delta = base = None
        if "delta" in found:
            delta, (base, end) = found["delta"]
            require(target == end and full["id"] != delta["id"]
                    and full["workflow_run"]["repository_id"] == delta["workflow_run"]["repository_id"])
        return dict(full=full, delta=delta, target=target, base=base, run_id=run_id, attempt=attempt)
    except Exception:
        raise ArtifactError("RUNTIME_SELECTION_FAILED") from None


def select_release(sha, github_json, node_digest, dockerfile_sha):
    return select(sha, github_json, [node_digest, dockerfile_sha])


def select_parent(sha, github_json):
    """The caller supplies the first parent's SHA, which need not still be HEAD."""
    return select(sha, github_json, None)


@contextmanager
def request(host, path, headers):
    # Direct verified HTTPS only. No proxy, cookie jar, netrc or implicit redirects.
    with closing(http.client.HTTPSConnection(host, timeout=FIRST_SECONDS)) as conn:
        conn.request("GET", path, headers={"User-Agent": "ekiden-runtime", "Accept-Encoding": "identity",
                                           **headers})
        with closing(conn.getresponse()) as response:
            yield response


def header(response, name, default=None):
    values = [value for key, value in response.getheaders() if key.lower() == name]
    require(len(values) <= 1)
    return values[0] if values else default


def location(artifact_id, token):
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if token is not None:
        require(re.fullmatch("[!-~]+", token))
        headers["Authorization"] = "Bearer " + token
    path = f"{API}/actions/artifacts/{artifact_id}/zip"
    start = time.monotonic()
    with request("api.github.com", path, headers) as response:
        require(response.status in (302, 303) and time.monotonic() - start < FIRST_SECONDS)
        url = header(response, "location")
        require(re.fullmatch("[!-~]{1,16384}", url))
        match = re.fullmatch(r"https://([a-z0-9]{3,24}\.blob\.core\.windows\.net)(/[^?\\#]+\?[^\\#]+)", url)
        require(match)
        return match.groups()


def segment(blob, archive, lo, hi, size, deadline, stop):
    first = time.monotonic() + FIRST_SECONDS
    count = hi - lo + 1
    with request(*blob, {"Range": f"bytes={lo}-{hi}"}) as response, archive.open("r+b") as out:
        require(response.status == 206 and header(response, "content-length") == str(count)
                and header(response, "content-range") == f"bytes {lo}-{hi}/{size}"
                and header(response, "transfer-encoding") is None
                and header(response, "content-encoding", "identity") == "identity")
        out.seek(lo)
        while count:
            require(not stop.is_set() and time.monotonic() < min(first, deadline))
            chunk = response.read1(min(count, 64 * 1024))
            require(time.monotonic() < min(first, deadline) and 0 < len(chunk) <= count)
            first = deadline
            out.write(chunk)
            count -= len(chunk)
        require(not response.read1(1))


def fetch(artifact, token, archive, deadline):
    size = artifact["size_in_bytes"]
    blob = location(artifact["id"], token)
    archive.touch(mode=0o600, exist_ok=False)
    stop = threading.Event()
    with ThreadPoolExecutor(max_workers=PARTS) as pool:
        tasks = [pool.submit(segment, blob, archive, size * i // PARTS, size * (i + 1) // PARTS - 1,
                             size, deadline, stop) for i in range(PARTS)]
        try:
            for task in as_completed(tasks, timeout=deadline - time.monotonic()):
                task.result()
        finally:
            stop.set()
    digest = hashlib.sha256()
    with archive.open("rb") as source:
        while chunk := source.read(256 * 1024):
            digest.update(chunk)
    require(archive.stat().st_size == size and "sha256:" + digest.hexdigest() == artifact["digest"])


def unpack(archive, output):
    with zipfile.ZipFile(archive) as package:
        item, = package.infolist()
        require(item.orig_filename == item.filename == "runtime.tgz" and item.header_offset == 0
                and stat.S_IFMT(item.external_attr >> 16) in (0, stat.S_IFREG)
                and not item.external_attr & 0x10 and not item.flag_bits & 1
                and item.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                and 0 < item.file_size <= LIMIT)
        with package.open(item) as source, output.open("xb") as out:
            while chunk := source.read(256 * 1024):
                out.write(chunk)
            require(out.tell() == item.file_size)


def download(artifact, token, target):
    """Publish only the verified payload, without overwriting an existing path."""
    try:
        check_archive(artifact)
        require(not os.path.lexists(target))
        deadline = time.monotonic() + TOTAL_SECONDS
        with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
            archive, output = Path(tmp) / "archive.zip", Path(tmp) / "runtime.tgz"
            fetch(artifact, token, archive, deadline)
            unpack(archive, output)
            output.chmod(0o600)
            require(time.monotonic() < deadline)
            os.link(output, target)
        return target
    except Exception:
        raise ArtifactError("RUNTIME_DOWNLOAD_FAILED") from None
