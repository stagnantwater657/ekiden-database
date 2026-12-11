#!/usr/bin/python3 -IB
"""Fixed read-only Ekiden production diagnostics. Run from the root-managed libexec directory."""
import contextlib
import datetime as dt
import functools
import http.client
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import selectors
import signal
import stat
import subprocess
import sys
import time


def sibling(name):
    path = Path(__file__).with_name(name)
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


catalog = sibling("ekiden_diagnostic_fields.py")
FIELDS = catalog.FIELDS
SHA = r"[a-f0-9]{40}"
ID = r"sha256:[a-f0-9]{64}"
CID = r"[a-f0-9]{64}"
STATE = Path("/var/lib/ekiden")
CGROUP = Path("/sys/fs/cgroup")
LOCK = Path("/run/lock/ekiden-deploy.lock")
GATE = Path("/run/ekiden-diagnostics/gate")
MAX_BYTES = 128 * 1024
SESSION_SECONDS = 12
TIMED_OUT = object()
DOCKER_SIZES = {"Images": "docker_images_bytes", "Containers": "docker_containers_bytes",
                "Local Volumes": "docker_volumes_bytes", "Build Cache": "docker_build_cache_bytes"}
UNAVAILABLE = (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError,
               OverflowError, RecursionError, http.client.HTTPException)


def utcnow():
    return dt.datetime.now(dt.timezone.utc)


def timestamp():
    return utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")


def need(condition):
    if not condition:
        raise ValueError("UNAVAILABLE")


def checked(value, regex):
    need(isinstance(value, str) and re.fullmatch(regex, value))
    return value


def strict_json(raw):
    def unique(pairs):
        result = dict(pairs)
        need(len(result) == len(pairs))
        return result
    return json.loads(raw, object_pairs_hook=unique)


def measured(fn, *args):
    try:
        return fn(*args)
    except TimeoutError:
        raise
    except UNAVAILABLE:
        return None


def valid(name, kind, value):
    if kind == "bool":
        return type(value) is bool
    if kind == "int":
        minimum = -1 if name in ("host_memory_swap", "cpu_quota") else 0
        return type(value) is int and minimum <= value <= 2**63 - 1
    if kind == "number":
        maximum = 100 if name == "cpu_busy_percent" else 2**53
        return type(value) in (int, float) and 0 <= value <= maximum and math.isfinite(value)
    if kind == "limit":
        return value == "max" or (type(value) is int and 0 <= value < 2**63)
    if kind == "cpu":
        return isinstance(value, str) and re.fullmatch(r"(?:max|[1-9][0-9]{0,18}) [1-9][0-9]{0,18}", value)
    if kind == "sha":
        return isinstance(value, str) and re.fullmatch(SHA, value)
    if kind == "time":
        return isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value)
    return isinstance(kind, tuple) and value in kind


def report(module, values, missing="UNAVAILABLE"):
    checks = []
    for group, fields in FIELDS.items():
        if module not in ("all", group):
            continue
        for name, (expected, kind, code) in fields.items():
            actual = values.get(name)
            if actual is TIMED_OUT:
                actual, status, error = None, "unknown", "TIMEOUT"
            elif actual is None or not valid(name, kind, actual):
                actual, status, error = None, "unknown", missing
            elif expected == catalog.OBSERVED or expected == actual:
                status, error = "pass", None
            else:
                status, error = "fail", code
            checks.append(dict(name=name, status=status, expected=expected, actual=actual, error_code=error))
    statuses = {item["status"] for item in checks}
    return dict(schema_version=1, source="fixture", collected_at=timestamp(), diagnostic_type=module,
                overall_status="fail" if "fail" in statuses else "unknown" if "unknown" in statuses else "pass",
                checks=checks, errors=sorted({item["error_code"] for item in checks if item["error_code"]}))


def allowed_flags(flags):
    need(isinstance(flags, list) and all(isinstance(value, str) for value in flags))
    for i, flag in enumerate(flags):
        if "no-process-sandbox" in flag:
            return False
        if flag.startswith("--allow-insecure-entitlement"):
            value = flag.split("=", 1)[1] if "=" in flag else next(iter(flags[i+1:i+2]), None)
            if value != "network.host":
                return False
    return True


def cgroup_limit(value):
    if value == "max":
        return value
    return int(checked(value, r"0|[1-9][0-9]{0,18}"))


def build(probe, out):
    builders = measured(probe.builder_list)
    if builders is not None:
        matches = [b for b in builders if b.get("Name") == "ekiden-source"]
        out["builder_identity"] = bool(matches)
        if matches:
            out["builder_driver"] = "docker-container" if all(b.get("Driver") == "docker-container" for b in matches) else "other"
            single = all(isinstance(b.get("Nodes"), list) and len(b["Nodes"]) == 1 for b in matches)
            out["builder_node_count_match"] = single
            if single:
                endpoints = [b["Nodes"][0].get("Endpoint") for b in matches]
                out["endpoint_type"] = "unix" if all(isinstance(e, str) and e.startswith("unix://") for e in endpoints) else "other"
                out["endpoint_match"] = all(e == "unix:///var/run/docker.sock" for e in endpoints)

    config = measured(probe.config)
    if config:
        for field, key in (("node_image_available", "node_image"), ("buildkit_image_available", "buildkit_image")):
            out[field] = measured(probe.image_available, config[key])
    out["cgroup_v2"] = measured(probe.cgroup_v2)
    try:
        builder = probe.builder()
    except TimeoutError:
        raise
    except UNAVAILABLE:
        return
    out["builder_exists"] = builder is not None
    if builder is None:
        return
    host = builder["HostConfig"]
    out["builder_running"] = builder["State"].get("Running")
    if config:
        out["builder_image_match"] = builder["Config"].get("Image") == config["buildkit_image"]
    for name, key in (("host_memory", "Memory"), ("host_memory_swap", "MemorySwap"),
                      ("cpu_period", "CpuPeriod"), ("cpu_quota", "CpuQuota")):
        out[name] = host.get(key)
    out["network_mode_match"] = host.get("NetworkMode") in ("default", "bridge")
    out["cgroup_namespace"] = "private" if host.get("CgroupnsMode") == "private" else "other"
    mounts = builder["Mounts"]
    out["mounts_match"] = (len(mounts) == 1 and mounts[0].get("Type") == "volume" and
        mounts[0].get("Name") == "buildx_buildkit_ekiden-source0_state" and mounts[0].get("Destination") == "/var/lib/buildkit")
    out["arguments_match"] = measured(allowed_flags, builder["Config"]["Cmd"])
    try:
        group = probe.group(builder)
    except ValueError:
        out["docker_parent_match"] = False
        return
    except TimeoutError:
        raise
    except OSError:
        return
    out["docker_parent_match"] = True
    for name, file in (("memory_max", "memory.max"), ("cpu_max", "cpu.max"), ("memory_swap_max", "memory.swap.max")):
        raw = measured(probe.metric, group / file)
        out[name] = raw if name == "cpu_max" else measured(cgroup_limit, raw)


def meminfo(raw):
    pairs = dict(re.findall(r"^(\w+):\s+([0-9]+) kB$", raw, re.M))
    return {k: int(pairs[k]) * 1024 for k in ("MemTotal", "MemAvailable", "SwapTotal", "SwapFree")}


def cpu_ticks(raw):
    fields = raw.splitlines()[0].split()
    need(fields[0] == "cpu" and len(fields) >= 9)
    ticks = list(map(int, fields[1:9]))   # guest and guest_nice are already included.
    return sum(ticks), sum(ticks[3:5])


def system(probe, out):
    out["cpu_count"] = measured(probe.cpu_count)
    loads = measured(probe.loads)
    if loads:
        out.update(zip(("load_1m", "load_5m", "load_15m"), loads))
    out["cpu_busy_percent"] = measured(probe.cpu_percent)
    memory = measured(lambda: meminfo(probe.metric(Path("/proc/meminfo"))))
    if memory:
        out.update(memory_total_bytes=memory["MemTotal"], memory_available_bytes=memory["MemAvailable"],
                   swap_total_bytes=memory["SwapTotal"], swap_used_bytes=memory["SwapTotal"] - memory["SwapFree"])
    out["system_uptime_seconds"] = measured(lambda: int(float(probe.metric(Path("/proc/uptime")).split()[0])))
    out["reboot_required"] = measured(probe.reboot_required)
    disk = measured(probe.disk)
    if disk:
        out["disk_total_bytes"], out["disk_free_bytes"] = disk
    try:
        out["docker_filesystem_used_bytes"] = measured(probe.docker_fs_used)
    except TimeoutError:
        out["docker_filesystem_used_bytes"] = TIMED_OUT
    builder = measured(probe.builder)
    group = measured(probe.group, builder) if builder else None
    if group is not None:
        for name, file in (("builder_memory_current_bytes", "memory.current"), ("builder_swap_current_bytes", "memory.swap.current")):
            out[name] = measured(lambda: int(probe.metric(group / file)))
        events = measured(lambda: dict(line.split() for line in probe.metric(group / "memory.events").splitlines()))
        if events:
            out["builder_oom_count"] = measured(lambda: int(events["oom"]))
            out["builder_oom_kill_count"] = measured(lambda: int(events["oom_kill"]))

    # Run the expensive inventory last. Even a hard alarm here must not
    # overwrite earlier failures or relabel unavailable release history.
    try:
        usage = measured(probe.docker_usage)
        if usage:
            out.update(usage)
    except (TimeoutError, CollectionDeadline):
        out.update(dict.fromkeys(DOCKER_SIZES.values(), TIMED_OUT))


def release(probe, out):
    # The deployer retains ready files after activation and does not journal outcomes.
    # Only an empty ready directory proves there is no prepared version.
    out.update(dict.fromkeys(("activated_at", "last_deploy_result", "last_failure_stage", "last_failure_code")))
    out["pending_activation"] = False if measured(probe.ready_empty) is True else None
    record = measured(probe.record)
    if record:
        out["recorded_sha"] = record["sha"]
    web = measured(probe.web)
    if not web or web["State"].get("Running") is not True:
        return
    image = checked(web["Image"], ID)
    rev = measured(probe.image_revision, image)
    out["running_image_revision"] = rev
    if record:
        match = image in (record["image_id"], record["config_digest"])
        if not match and record["config_digest"] is None:
            # Older Docker/containerd can report different IDs for the same image.
            # Use the original content-pinned Ekiden reference as deployment does.
            original = web.get("Config", {}).get("Image")
            match = measured(probe.legacy_image_match, original, record["sha"], record["image_id"])
        out["image_identity_match"] = match
        revision_known = valid("running_image_revision", "sha", rev)
        if match is False or (revision_known and record["sha"] != rev):
            out["release_consistent"] = False
        elif match is True and revision_known:
            out["release_consistent"] = True


def health(probe, out):
    try:
        out["http_health"] = measured(probe.healthy_http)
    except TimeoutError:
        out["http_health"] = TIMED_OUT
    web = probe.web()
    if web is None:
        out["web_running"] = False
        return
    state = web["State"]
    out["web_running"] = state["Running"]
    out["web_health"] = state["Health"]["Status"] if state.get("Health") else "none"
    out["web_restart_count"] = web.get("RestartCount")
    if state["Running"]:
        stamp = checked(state["StartedAt"], r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,9})?Z")
        # Docker uses RFC3339Nano, including on Python versions supporting only microseconds.
        whole, _, fraction = stamp[:-1].partition(".")
        started = dt.datetime.fromisoformat(whole + "." + fraction[:6].ljust(6, "0") + "+00:00")
        out["web_uptime_seconds"] = int((utcnow() - started).total_seconds())


def collect(module, probe):
    need(module == "all" or module in FIELDS)
    values = {}
    for name, fn in (("build", build), ("release", release), ("health", health), ("system", system)):
        if module in ("all", name):
            try:
                fn(probe, values)
            except (TimeoutError, CollectionDeadline) as exc:
                # Only uncollected fields in the interrupted module are affected.
                for field in FIELDS[name]:
                    values.setdefault(field, TIMED_OUT)
                if isinstance(exc, CollectionDeadline):
                    break
            except UNAVAILABLE:
                pass
    return report(module, values)



@contextlib.contextmanager
def opened(path, *, directory=False):
    """Walk absolute kernel or administrator-selected paths without following links."""
    path = Path(path)
    need(path.is_absolute() and ".." not in path.parts)
    base = os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK
    fd = os.open("/", base | os.O_DIRECTORY)
    try:
        for index, piece in enumerate(path.parts[1:], 2):
            intermediate = index < len(path.parts) or directory
            child = os.open(piece, base | (os.O_DIRECTORY if intermediate else 0), dir_fd=fd)
            os.close(fd)
            fd = child
        info = os.fstat(fd)
        need(stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode))
        yield fd
    finally:
        os.close(fd)


def root_owned(fd):
    info = os.fstat(fd)
    need(info.st_uid == 0 and not info.st_mode & 0o022)


def small_file(path, secure=False):
    with opened(path) as fd:
        if secure:
            root_owned(fd)
        chunks = bytearray()
        while len(chunks) <= MAX_BYTES:
            data = os.read(fd, min(16384, MAX_BYTES + 1 - len(chunks)))
            if not data:
                return chunks.decode().strip()
            chunks.extend(data)
        raise ValueError("UNAVAILABLE")


def run_docker(args, timeout):
    need(timeout > 0)
    cmd = ["/usr/bin/docker", "--host", "unix:///var/run/docker.sock",
           "--config", "/etc/ekiden/source-docker", *args]
    env = {"HOME": "/root", "PATH": "/usr/bin:/bin", "LC_ALL": "C"}
    end = time.monotonic() + timeout
    with subprocess.Popen(cmd, env=env, stdin=subprocess.DEVNULL, stderr=subprocess.PIPE,
                          stdout=subprocess.PIPE, start_new_session=True) as p:
        try:
            output = {p.stdout: bytearray(), p.stderr: bytearray()}
            size = 0
            with selectors.DefaultSelector() as poll:
                for stream in output:
                    poll.register(stream, selectors.EVENT_READ)
                while poll.get_map():
                    delay = end - time.monotonic()
                    if delay <= 0 or not (ready := poll.select(delay)):
                        raise TimeoutError("TIMEOUT")
                    for key, _ in ready:
                        data = os.read(key.fd, 8192)
                        if data:
                            size += len(data)
                            need(size <= MAX_BYTES)
                            output[key.fileobj].extend(data)
                        else:
                            poll.unregister(key.fd)
            p.wait(max(0, end - time.monotonic()))
            if p.returncode:
                # Only an explicit daemon response confirms absence.
                expected = args[-1].encode()
                missing = bytes(output[p.stderr]).strip()
                if any(missing == prefix + expected for prefix in (
                    b"Error: No such image: ", b"Error response from daemon: No such image: ",
                    b"Error: No such container: ", b"Error response from daemon: No such container: ",
                    b"Error: No such object: ")):
                    raise FileNotFoundError
                raise OSError("UNAVAILABLE")
            return output[p.stdout].decode().strip()
        except subprocess.TimeoutExpired:
            raise TimeoutError("TIMEOUT") from None
        finally:
            # Buildx is a child plugin. Clean up its process group on every exit path.
            if p.returncode is None:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(p.pid, signal.SIGKILL)


# Ask Docker to project these fields on the daemon/CLI boundary. Do not request
# environment, application logs or health-check output, including for stopped web containers.
BUILDER_VIEW = ('{"Id":{{json .Id}},"State":{"Running":{{json .State.Running}},"Pid":{{json .State.Pid}}},'
                '"Config":{"Image":{{json .Config.Image}},"Cmd":{{json .Config.Cmd}}},"Mounts":{{json .Mounts}},'
                '"HostConfig":{' + ",".join('"' + k + '":{{json .HostConfig.' + k + '}}' for k in
                    ("Memory", "MemorySwap", "CpuPeriod", "CpuQuota", "NetworkMode", "CgroupnsMode")) + '}}')
WEB_VIEW = ('{"Image":{{json .Image}},"Config":{"Image":{{json .Config.Image}}},'
            '"RestartCount":{{json .RestartCount}},"State":{'
            '"Running":{{json .State.Running}},"StartedAt":{{json .State.StartedAt}},'
            '"Health":{{if .State.Health}}{"Status":{{json .State.Health.Status}}}{{else}}null{{end}}}}')


def docker_sizes(lines):
    result = {}
    for line in lines.splitlines():
        category, size = line.split("|")
        if category not in DOCKER_SIZES:
            continue
        match = re.fullmatch(r"([0-9]{1,12}(?:\.[0-9]{1,6})?)\s*(B|kB|KB|MB|GB|TB|PB)", size)
        if match:
            scale = {"B": 0, "kB": 1, "KB": 1, "MB": 2, "GB": 3, "TB": 4, "PB": 5}[match[2]]
            result[DOCKER_SIZES[category]] = round(float(match[1]) * 1000**scale)
    return result


class LinuxProbe:
    def __init__(self):
        self.deadline = time.monotonic() + SESSION_SECONDS

    @functools.cached_property
    def source(self):
        return sibling("ekiden-source.py")

    def docker(self, *args):
        # Reserve time for process cleanup and serialization before SIGALRM.
        remaining = self.deadline - time.monotonic() - 0.5
        if remaining <= 0:
            raise TimeoutError
        limit = 6.0 if args[:2] == ("system", "df") else 3.0
        return run_docker(args, min(limit, remaining))

    def config(self):
        # The same root-managed paths, image digest patterns and permissions as deploy.
        try:
            need(self.source.CONFIG.stat().st_size <= MAX_BYTES)
            return self.source.load_config()
        except self.source.SourceError:
            raise ValueError("UNAVAILABLE") from None

    def builder_list(self):
        # Docker Buildx Store.Save writes the NodeGroup as JSON beneath instances/.
        # Read this one record. Buildx discovery itself locks its store and probes endpoints.
        path = Path(self.source.DOCKER_CONFIG) / "buildx" / "instances" / self.source.BUILDER
        item = strict_json(small_file(path, secure=True))
        need(isinstance(item, dict) and isinstance(item.get("Name"), str)
             and isinstance(item.get("Driver"), str) and isinstance(item.get("Nodes"), list))
        nodes = item["Nodes"]
        need(all(isinstance(node, dict) and isinstance(node.get("Endpoint"), str) for node in nodes))
        return [{"Name": item["Name"], "Driver": item["Driver"],
                 "Nodes": [{"Endpoint": node["Endpoint"]} for node in nodes]}]

    @functools.lru_cache(maxsize=1)
    def builder(self):
        try:
            return json.loads(self.docker("container", "inspect", "--format", BUILDER_VIEW, self.source.CONTAINER))
        except FileNotFoundError as exc:
            if exc.errno is not None:    # Docker CLI itself was missing.
                raise
            return None

    def image_available(self, ref):
        try:
            identity = self.docker("image", "inspect", "--format", "{{.Id}}", ref)
            return bool(checked(identity, ID))
        except FileNotFoundError as exc:
            if exc.errno is not None:
                raise
            return False

    def group(self, builder):
        # Share deployment's exact worker-parent identity and unified hierarchy test.
        try:
            result = self.source.builder_group(builder)
        except self.source.SourceError:
            raise ValueError("UNAVAILABLE") from None
        need(result.is_relative_to(CGROUP) and ".." not in result.parts)
        return result

    def cgroup_v2(self):
        try:
            with opened(CGROUP / "cgroup.controllers"):
                return True
        except FileNotFoundError:
            return False

    def metric(self, path):
        return small_file(path)

    @functools.lru_cache(maxsize=1)
    def web(self):
        listing = self.docker("container", "ls", "--all", "--no-trunc", "--format", "{{.ID}}",
                              "--filter", "label=com.docker.compose.project=ekiden",
                              "--filter", "label=com.docker.compose.service=web",
                              "--filter", "label=com.docker.compose.oneoff=False")
        if not listing:
            return None
        identity = checked(listing, CID)  # multiple services/replicas are ambiguous
        return json.loads(self.docker("container", "inspect", "--format", WEB_VIEW, identity))

    def record(self):
        record = strict_json(small_file(STATE / "current.json", secure=True))
        need(isinstance(record, dict) and set(record) == {"sha", "image_id", "ref", "config_digest"})
        sha = checked(record["sha"], SHA)
        image = checked(record["image_id"], ID)
        need(record["config_digest"] is None or re.fullmatch(ID, record["config_digest"]))
        need(record["ref"] == f"ekiden-local:{sha}-{image[7:]}")
        return record

    def ready_empty(self):
        with opened(STATE / "ready", directory=True) as fd:
            root_owned(fd)
            with os.scandir(fd) as entries:
                return next(entries, None) is None

    def image_revision(self, image_id):
        ref = checked(image_id, ID)
        label = self.docker("image", "inspect", "--format", '{{index .Config.Labels "org.opencontainers.image.revision"}}', ref)
        return checked(label, SHA)

    def legacy_image_match(self, original, sha, expected):
        repo = "ghcr.io/stagnantwater657/ekiden-database"
        checked(sha, SHA)
        checked(expected, ID)
        # The only alternative reference permitted is from the local immutable
        # repository and starts with the record's exact commit.
        if not isinstance(original, str) or not re.fullmatch(re.escape(repo + ":" + sha + "@") + ID, original):
            return False
        local_id = checked(self.docker("image", "inspect", "--format", "{{.Id}}", original), ID)
        return local_id == expected

    def healthy_http(self):
        # Fixed loopback origin, no proxy and no redirects.
        connection = http.client.HTTPConnection("127.0.0.1", 3001, timeout=2)
        try:
            connection.request("GET", "/api/health")
            res = connection.getresponse()
            data = res.read(1025)
            return (res.status == 200 and len(data) <= 1024
                    and measured(strict_json, data) == {"status": "ok", "service": "ekiden-database"})
        except (ConnectionRefusedError, ConnectionResetError):
            return False
        finally:
            connection.close()

    def cpu_count(self):
        return os.cpu_count()

    def loads(self):
        return os.getloadavg()

    def cpu_percent(self):
        total1, idle1 = cpu_ticks(small_file(Path("/proc/stat")))
        time.sleep(0.15)
        total2, idle2 = cpu_ticks(small_file(Path("/proc/stat")))
        need(total2 > total1 and 0 <= idle2 - idle1 <= total2 - total1)
        return round(100 * (1 - (idle2 - idle1) / (total2 - total1)), 2)

    def reboot_required(self):
        try:
            with opened("/run/reboot-required"):
                return True
        except FileNotFoundError:
            return False

    def disk(self):
        fs = os.statvfs("/")
        return fs.f_frsize * fs.f_blocks, fs.f_frsize * fs.f_bavail

    def docker_fs_used(self):
        need(self.docker("info", "--format", '{{eq .DockerRootDir "/var/lib/docker"}}') == "true")
        with opened("/var/lib/docker", directory=True) as fd:
            fs = os.fstatvfs(fd)
            return fs.f_frsize * (fs.f_blocks - fs.f_bfree)

    def docker_usage(self):
        return docker_sizes(self.docker("system", "df", "--format", "{{.Type}}|{{.Size}}"))


class CollectionDeadline(BaseException):
    """Stop even when a peer trickles bytes past a per-read socket timeout."""


@contextlib.contextmanager
def locked(path):
    import fcntl
    with opened(path) as fd:
        root_owned(fd)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        current = os.stat(path, follow_symlinks=False)
        need(os.path.samestat(current, os.fstat(fd)))
        yield


def collected_under_lock(module):
    def expired(*_):
        raise CollectionDeadline
    # Admin provisions both regular files. Never create or truncate deployment state.
    try:
        with locked(GATE):
            start = time.monotonic()
            try:
                with locked(LOCK):
                    previous = signal.signal(signal.SIGALRM, expired)
                    signal.alarm(SESSION_SECONDS)
                    try:
                        return collect(module, LinuxProbe())
                    finally:
                        signal.alarm(0)
                        signal.signal(signal.SIGALRM, previous)
            finally:
                # Rate-limit even a failed/busy sample without delaying a new deploy.
                time.sleep(max(0, 5 - (time.monotonic() - start)))
    except BlockingIOError:
        return report(module, {}, "BUSY")
    except (CollectionDeadline, TimeoutError):
        return report(module, {}, "TIMEOUT")
    except UNAVAILABLE:
        return report(module, {})


def main(argv):
    if len(argv) != 1 or argv[0] not in (*FIELDS, "all"):
        return 2
    if os.geteuid() != 0:
        return 1
    result = collected_under_lock(argv[0])
    result["source"] = "server"
    print(json.dumps(result, separators=(",", ":"), allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
