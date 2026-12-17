"""Offline release rehearsal. Run only on a disposable Linux Docker host."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from http.client import HTTPConnection
from urllib.parse import quote

DELTA = Path(__file__).resolve().parents[1] / "ops/runtime_delta.py"
LIMIT = 384 * 1024 * 1024


def check(ok, what):
    if not ok:
        raise RuntimeError(what)


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True, timeout=90).strip()


def tool(*args):
    return subprocess.check_output([sys.executable, "-B", DELTA, *args], text=True, timeout=120).strip()


def export(image, target, count):
    target.mkdir()
    container = docker("create", image)
    try:
        docker("cp", f"{container}:/app/.", str(target))
    finally:
        docker("rm", container)
    check(not any(p.name == ".env" or p.name.startswith(".env.") for p in target.rglob("*")),
          "Unexpected environment file")
    source = Path(image.split(":")[1]) / "data/performances/results.json"
    bundled = target / "data/performances/results.json"
    if bundled.exists():
        check(source.read_bytes() == bundled.read_bytes(), "Bundled data changed")
    records = json.loads(source.read_bytes())["results"]
    check(len(records) == count, "Unexpected results count")
    print(f"EXPORT {image} results={count}", flush=True)


def get(port, path, status=200):
    conn = HTTPConnection("127.0.0.1", port, timeout=15)
    try:
        conn.request("GET", path, headers={"Connection": "close"})
        response = conn.getresponse()
        check(response.status == status, f"{path} HTTP {response.status}")
        return response.read(), response.getheader("Location")
    finally:
        conn.close()


def html(port, path):
    body = get(port, path)[0].decode()
    return re.sub(r"<script\b[^>]*>.*?</script>", "", body, flags=re.S | re.I)


def ready(port):
    for _ in range(60):
        try:
            data = json.loads(get(port, "/api/health")[0])
            check(data == {"status": "ok", "service": "ekiden-database"}, "Bad health response")
            return
        except OSError:
            time.sleep(.25)
    raise RuntimeError("No health response")


def probe(port, latest):
    result = html(port, "/athletes/athlete-aj24-23-7")
    check("三大驿传战绩" in result and "29:29.99" in result, "Profile missing")
    check(("30:25.81" in result) == latest and ("2025-05-09" in result) == latest,
          "Old/new ordinary result mismatch")
    hits = html(port, "/athletes?q=" + quote("黒田"))
    check('href="/athletes/athlete-aj24-03-4"' in hits, "Search result missing")
    pb = html(port, "/athletes/athlete-aj24-03-4")
    check("黒田" in pb and "个人 PB" in pb and pb.count('class="pb-time"') == 6,
          "PB or identity mismatch")
    check(get(port, "/athletes/athlete-aj25-18-5", 308)[1] == "/athletes/athlete-iz24-13-5",
          "Retired ID redirect mismatch")
    css = re.search(r'href="(/_next/static/[^"]+?\.css(?:\?[^"]*)?)"', html(port, "/"))
    check(css and len(get(port, css[1])[0]) > 100, "Missing CSS")
    print(f"PAGE_OK latest={latest} profile results search PB redirect CSS", flush=True)


def launch(path, base, running):
    # Only on this disposable host. No runtime credentials, no privileged mounts.
    path.chmod(0o755)
    cid = docker("run", "-d", "--memory=384m", "--memory-swap=384m", "--cpus=1",
                 "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges",
                 "--user=1001:1001", "--workdir=/app", "-p", "127.0.0.1::3000",
                 "--mount", f"type=bind,src={path},dst=/app,readonly",
                 "-e", "NODE_ENV=production", "-e", "NEXT_TELEMETRY_DISABLED=1",
                 "-e", "HOSTNAME=0.0.0.0", "-e", "PORT=3000",
                 "-e", "NODE_OPTIONS=--max-old-space-size=256", base, "node", "server.js")
    running.append(cid)
    info = json.loads(docker("inspect", cid))[0]
    check(info["HostConfig"]["Memory"] == info["HostConfig"]["MemorySwap"] == LIMIT,
          "Runtime memory limits missing")
    port = int(info["NetworkSettings"]["Ports"]["3000/tcp"][0]["HostPort"])
    ready(port)
    return cid, port


def memory(cid):
    check(docker("inspect", "-f", "{{.State.OOMKilled}}", cid) == "false", "Runtime OOM")
    limit, swap, peak = map(int, docker("exec", cid, "cat", "/sys/fs/cgroup/memory.max",
                                       "/sys/fs/cgroup/memory.swap.max",
                                       "/sys/fs/cgroup/memory.peak").split())
    check(limit == LIMIT and swap == 0, "Effective cgroup limits mismatch")
    check(0 < peak <= LIMIT, "Invalid peak memory")
    print(f"MEMORY peak_bytes={peak} limit_bytes={LIMIT}", flush=True)


def rehearse(tmp, base, running):
    old, new, restored, patch = (tmp / x for x in ("old", "new", "restored", "delta.tgz"))
    export("ekiden-proof:old", old, 10575)
    export("ekiden-proof:new", new, 23002)
    before = tool("digest", old)
    expected = tool("digest", new)
    stats = json.loads(tool("pack", old, new, patch))
    check(stats["base"] == before and stats["target"] == expected and stats["reused"] > 0,
          "Wrong baseline or no reuse")
    print("DELTA", json.dumps(stats), "archive_bytes", patch.stat().st_size, flush=True)
    tool("restore", old, patch, restored, "--expected-target", expected)
    check(tool("digest", restored) == expected and tool("digest", old) == before,
          "Content mismatch after restore")
    old_id, old_port = launch(old, base, running)
    probe(old_port, False)
    memory(old_id)
    new_id, new_port = launch(restored, base, running)
    probe(new_port, True)
    memory(new_id)
    # Isolated cutover fixture. A failed live target must switch back to the old service.
    active = tmp / "active"
    def select(port):
        staging = tmp / "staging"
        staging.write_text(str(port))
        staging.replace(active)
    select(old_port)
    probe(int(active.read_text()), False)
    select(new_port)
    probe(int(active.read_text()), True)
    docker("stop", "-t", "3", new_id)
    try:
        get(int(active.read_text()), "/api/health")
    except OSError:
        select(old_port)
    else:
        raise RuntimeError("Fault injection did not take effect")
    probe(int(active.read_text()), False)
    check(tool("digest", old) == before, "Baseline modified")
    print("PROOF_OK restored=true rollback=true", flush=True)


if __name__ == "__main__":
    base_image = sys.argv[1]
    check(re.fullmatch(r"node@sha256:[0-9a-f]{64}", base_image), "Expected immutable Node image")
    running = []
    with tempfile.TemporaryDirectory(prefix="ekiden-proof-") as root:
        try:
            rehearse(Path(root), base_image, running)
        finally:
            for cid in running:
                if docker("inspect", "-f", "{{.State.Running}}", cid) != "true":
                    print(docker("logs", "--tail=4", cid)[:400])
                docker("rm", "-f", cid)
