"""Only disposable CI Unix daemon: test actual BuildKit cgroups, OOM, and image build."""
from contextlib import redirect_stderr, redirect_stdout
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import types

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("source_resource", ROOT / "ops/ekiden-source.py")
source = importlib.util.module_from_spec(spec)
spec.loader.exec_module(source)


STAGE = r"(?:preflight|startup|metadata|resolve|layers|extract|node|finish)"
STEP = re.compile(rf"EKIDEN probe step={STAGE} elapsed_ms=[0-9]+ total_ms=[0-9]+")
SUMMARY = re.compile(
    rf"EKIDEN probe result=(ok|timeout|failed) last=({STAGE}) total_ms=[0-9]+ "
    r"observed=([01]) marker=([01]) growing=([0-9]{1,2}) repeated=(unknown|[0-9]{1,2}) receipt=(saved|unavailable|none)"
)


def builder_rx(api):
    # Disposable CI only. Count all non-loopback traffic, not just registry data.
    data = api.engine("exec", source.CONTAINER, "cat", "/proc/net/dev")
    return sum(int(row.split(b":")[1].split()[0]) for row in data.splitlines()
               if b":" in row and row.split(b":")[0].strip() != b"lo")


def checked_probe(api, config, label, previous=None):
    work = api.STATE / label
    work.mkdir()
    print(f"CI resource probe {label}", flush=True)
    before = builder_rx(api)
    output = io.StringIO()
    try:
        with redirect_stdout(output), redirect_stderr(output):
            source.resource_probe(api, config, work)
    except Exception:
        raise AssertionError(f"{label} resource probe failed") from None
    finally:
        lines = output.getvalue().splitlines()
        for line in lines:
            if STEP.fullmatch(line) or SUMMARY.fullmatch(line):
                print(line, flush=True)
    assert len(lines) >= 2 and all(STEP.fullmatch(line) for line in lines[:-1])
    assert lines[-2].startswith("EKIDEN probe step=finish ")
    summary = SUMMARY.fullmatch(lines[-1])
    assert summary, "Missing probe summary"
    result, last, observed, marker, growing, repeated, receipt = summary.groups()
    assert (result, last, observed, marker, receipt) == ("ok", "finish", "1", "1", "none")
    record = json.loads((api.STATE / "probe-last.json").read_bytes())
    assert record["from_seen"] and not record["parse_limit"]
    layers = set(record["growing"])
    assert int(growing) == len(layers) <= 64
    expected = str(len(previous & layers)) if previous and layers else "unknown"
    assert repeated == expected
    rx = builder_rx(api) - before
    assert rx >= 0
    print(f"CI {label} builder_rx_bytes={rx} layer_lines={record['layer_lines']} "
          f"base_cached={record['base_cached']}", flush=True)
    return layers


def main():
    if os.environ.get("EKIDEN_DOCKER_TEST") != "1":
        sys.exit("An isolated CI/development daemon is required")
    socket = os.environ["DOCKER_TEST_SOCKET"]
    if socket.startswith("unix://"): socket = socket[7:]
    assert socket.startswith("/") and ":" not in socket
    source.DOCKER_SOCKET = "unix://" + socket
    source.DOCKER_CONFIG = os.environ.get("DOCKER_CONFIG", str(Path.home() / ".docker"))
    executable = shutil.which("docker")
    command = [executable, "--host", source.DOCKER_SOCKET, "--config", source.DOCKER_CONFIG]
    env = {key: value for key, value in os.environ.items() if key not in {"DOCKER_HOST", "DOCKER_CONTEXT", "DOCKER_TLS_VERIFY", "DOCKER_CERT_PATH"}}
    def engine(*args, **_kwargs):
        return subprocess.check_output([*command, *args], env=env, stderr=subprocess.PIPE, timeout=1200)
    api = types.SimpleNamespace(DOCKER=executable, engine=engine)
    engine("pull", "node:24-bookworm-slim")
    engine("pull", "moby/buildkit:v0.26.2")
    def pinned(tag):
        digest = json.loads(engine("image", "inspect", tag))[0]["RepoDigests"][0].split("@", 1)[1]
        return tag + "@" + digest
    config = {"node_image": pinned("node:24-bookworm-slim"), "buildkit_image": pinned("moby/buildkit:v0.26.2")}
    engine("buildx", "create", "--name", source.BUILDER, "--driver", "docker-container",
           "--driver-opt", "image="+config["buildkit_image"],
           "--driver-opt", "memory=1536m,memory-swap=1536m,cpu-period=100000,cpu-quota=125000",
           "--buildkitd-flags", "--oci-worker-gc=false", "--buildkitd-config", str(ROOT/"ops/source-buildkitd.toml"),
           "--bootstrap", source.DOCKER_SOCKET)
    try:
        records = [json.loads(line) for line in engine("buildx", "ls", "--format", "{{json .}}").decode().splitlines()]
        print("CI builder identities:", [(item.get("Name"), item.get("Driver"),
                                          [node.get("Endpoint") for node in item.get("Nodes", [])]) for item in records], flush=True)
        daemon = json.loads(engine("container", "inspect", source.CONTAINER))[0]
        daemon_group = source.builder_group(daemon)
        print("CI daemon actual limits:", source.read_limits(daemon_group), flush=True)
        source.verify_builder(api, config)
        with tempfile.TemporaryDirectory(dir=os.environ.get("RUNNER_TEMP")) as directory:
            root = Path(directory)
            api.STATE = root
            first = checked_probe(api, config, "cold-candidate")
            checked_probe(api, config, "warm-candidate", first)
            print("PASS actual builder and worker memory/CPU/swap limits")
            oom = root / "oom"
            oom.mkdir()
            # Commit physical pages beyond the hard cgroup cap; heap flags cannot bypass it.
            (oom/"Dockerfile").write_text("ARG NODE_IMAGE\nFROM ${NODE_IMAGE}\nRUN node -e 'const a=[];for(let i=0;i<1800;i++)a.push(Buffer.alloc(1048576,1));console.log(\"UNBOUNDED\")'\n")
            before_oom = int(dict(line.split() for line in (daemon_group/"memory.events").read_text().splitlines())["oom_kill"])
            try:
                source.build_command(api, ["--build-arg", "NODE_IMAGE="+config["node_image"], str(oom)], root/"oom.log", 120)
                raise AssertionError("OOM probe unexpectedly succeeded")
            except source.SourceError as error:
                if error.code != "SOURCE_BUILD_OOM":
                    print((root/"oom.log").read_text()[-8000:])
                    raise
            after_oom = int(dict(line.split() for line in (daemon_group/"memory.events").read_text().splitlines())["oom_kill"])
            assert after_oom > before_oom, "No kernel cgroup OOM event observed"
            print("PASS actual cgroup OOM rejection and kernel oom_kill counter")
            # Official registry/base in CI; the same 768 MiB heap and one worker as production.
            try:
                source.build_command(api, ["--load", "--metadata-file", str(root/"app-metadata.json"),
                                          "--label", "org.opencontainers.image.revision="+os.environ["GITHUB_SHA"], "--build-arg", "NODE_IMAGE="+config["node_image"],
                                          "--build-arg", "BUILD_NODE_OPTIONS=--max-old-space-size=768",
                                          "--build-arg", "BUILD_CPUS=1", "--tag", "ekiden-source-ci:checked", str(ROOT)], root/"app.log", 1200)
            except Exception:
                print((root/"app.log").read_text()[-12000:])
                raise
            digest = source.image_config_digest(api, "ekiden-source-ci:checked", os.environ["GITHUB_SHA"], root)
            assert re.fullmatch(r"sha256:[0-9a-f]{64}", digest)
            image = json.loads(engine("image", "inspect", "ekiden-source-ci:checked"))[0]
            assert image["Config"]["Labels"]["org.opencontainers.image.revision"] == os.environ["GITHUB_SHA"]
            try:
                engine("run", "-d", "--name", "ekiden-source-identity", "--network", "none", "ekiden-source-ci:checked")
                runtime = json.loads(engine("container", "inspect", "ekiden-source-identity"))[0]
                assert runtime["Image"] in {image["Id"], digest}
            finally:
                engine("container", "rm", "-f", "ekiden-source-identity")
            print("PASS application Docker build under 1536 MiB / 1.25 CPU limits")
    finally:
        engine("buildx", "rm", source.BUILDER)


if __name__ == "__main__":
    main()
