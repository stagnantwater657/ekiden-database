"""Offline checks for the fixed diagnostic protocol and existing deployment policy."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

OPS = Path(__file__).resolve().parents[1] / "ops"
MODULES = ("build", "system", "release", "health", "all")
SHA = "1" * 40
IMAGE_ID = "sha256:" + "2" * 64
MEMORY = 1610612736


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, OPS / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sys.path.insert(0, str(OPS))
collector = load("test_diagnostic_collector", "ekiden-diagnostics.py")
public = load("test_diagnostic_public", "diagnostic_public.py")
source = load("test_source_policy_parity", "ekiden-source.py")


class Fixture:
    """The adapter returns only synthetic data. No daemon or SSH connection exists."""

    def __init__(self):
        self.refs = {"node_image": "m.daocloud.io/docker.io/library/node:24-bookworm-slim@sha256:" + "1" * 64,
                     "buildkit_image": "m.daocloud.io/docker.io/moby/buildkit:v0.26.2@sha256:" + "2" * 64}
        self.builders = [{"Name": "ekiden-source", "Driver": "docker-container",
                          "Nodes": [{"Endpoint": "unix:///var/run/docker.sock"}]}]
        self.info = {
            "Id": "b" * 64,
            "Config": {"Image": self.refs["buildkit_image"], "Cmd": ["--allow-insecure-entitlement=network.host"]},
            "HostConfig": {"Memory": MEMORY, "MemorySwap": MEMORY, "CpuPeriod": 100000,
                           "CpuQuota": 125000, "NetworkMode": "bridge", "CgroupnsMode": "private"},
            "State": {"Running": True, "Pid": 100},
            "Mounts": [{"Type": "volume", "Name": "buildx_buildkit_ekiden-source0_state",
                        "Destination": "/var/lib/buildkit"}],
        }
        self.limits = {"memory.max": str(MEMORY), "cpu.max": "125000 100000", "memory.swap.max": "0"}
        self.base = Path("/sys/fs/cgroup/docker") / ("b" * 64)
        self.unavailable = set()

    def builder_list(self):
        return self.builders

    def builder(self):
        return self.info

    def config(self):
        return self.refs

    def cgroup_v2(self):
        return True

    def ready_empty(self):
        return False

    def image_available(self, ref):
        return ref in self.refs.values() and ref not in self.unavailable

    def group(self, builder):
        if builder != self.info:
            raise ValueError("unrecognized fixture")
        return self.base

    def metric(self, path):
        if path.parent == self.base and path.name in self.limits:
            return self.limits[path.name]
        raise FileNotFoundError(path)

    def admission(self):
        # Exercise the real deployment condition on precisely the same observations.
        def engine(*args, **_kwargs):
            if args[:2] == ("buildx", "ls"):
                return "\n".join(json.dumps(line) for line in self.builders).encode()
            if args[:2] == ("container", "inspect"):
                return json.dumps([self.info] if self.info else []).encode()
            if args[:2] == ("image", "inspect") and self.image_available(args[-1]):
                return b"[{}]"
            raise OSError("Unavailable in fixture")
        with mock.patch.object(source, "builder_group", side_effect=self.group), \
             mock.patch.object(source, "read_limits", side_effect=lambda path: [
                 self.metric(path / filename) for filename in ("memory.max", "cpu.max", "memory.swap.max")]):
            try:
                source.verify_builder(mock.Mock(engine=engine), self.refs)
            except source.SourceError:
                return False
        return True


class BuildChecks(unittest.TestCase):
    def setUp(self):
        self.f = Fixture()

    def report(self):
        return collector.collect("build", self.f)

    def check_rejected(self, check=None):
        self.assertFalse(self.f.admission())
        report = self.report()
        self.assertNotEqual(report["overall_status"], "pass")
        if check:
            self.assertEqual(row(report, check)["status"], "fail")
        return report

    def test_all_limits_and_duplicate_identical_buildx_records(self):
        self.f.builders *= 2
        self.assertTrue(self.f.admission())
        report = self.report()
        self.assertEqual(report["overall_status"], "pass", report)
        self.assertTrue(all(x["status"] == "pass" for x in report["checks"]))
        self.assertEqual(public.public_report(encode(report), "build")["overall_status"], "pass")

    def test_reported_swap_incident_and_corrected_value(self):
        self.f.limits["memory.swap.max"] = "max"
        report = self.check_rejected("memory_swap_max")
        self.assertEqual(row(report, "memory_swap_max")["actual"], "max")
        self.assertEqual(row(report, "memory_swap_max")["error_code"], "BUILD_LIMITS_INVALID")
        self.assertEqual(row(report, "host_memory_swap")["status"], "pass")
        self.f.limits["memory.swap.max"] = "0"
        self.assertTrue(self.f.admission())
        self.assertEqual(self.report()["overall_status"], "pass")

    def test_wrong_resources_in_kernel_or_docker_config(self):
        for filename, actual, name in (("memory.max", "max", "memory_max"),
                                       ("cpu.max", "max 100000", "cpu_max")):
            with self.subTest(cgroup=filename), mock.patch.dict(self.f.limits, {filename: actual}):
                self.check_rejected(name)
        for field, name in (("MemorySwap", "host_memory_swap"), ("Memory", "host_memory"),
                            ("CpuPeriod", "cpu_period"), ("CpuQuota", "cpu_quota")):
            with self.subTest(field=field), mock.patch.dict(self.f.info["HostConfig"], {field: 777}):
                self.check_rejected(name)

    def test_buildx_name_driver_endpoint_and_node_cardinality(self):
        original = copy.deepcopy(self.f.builders[0])
        for field, bad in (("Name", "other"), ("Driver", "remote"), ("Nodes", []),
                           ("Nodes", [{"Endpoint": "tcp://fixture.invalid"}]),
                           ("Nodes", original["Nodes"] * 2)):
            with self.subTest(field=field), mock.patch.dict(self.f.builders[0], {field: bad}):
                self.check_rejected()
        self.f.builders.append({**original, "Driver": "remote"})
        self.check_rejected()

    def test_container_missing_stopped_and_wrong_image(self):
        with mock.patch.object(self.f, "info", None):
            self.check_rejected()
        with mock.patch.dict(self.f.info["State"], {"Running": False}):
            self.check_rejected()
        with mock.patch.dict(self.f.info["Config"], {"Image": "other"}):
            self.check_rejected()

    def test_network_namespace_mounts_and_entitlements(self):
        for field, bad in (("NetworkMode", "host"), ("CgroupnsMode", "host")):
            with self.subTest(field=field), mock.patch.dict(self.f.info["HostConfig"], {field: bad}):
                self.check_rejected()
        with mock.patch.dict(self.f.info, {"Mounts": self.f.info["Mounts"] * 2}):
            self.check_rejected()
        for flags in (["--oci-worker-no-process-sandbox"],
                      ["--allow-insecure-entitlement", "security.insecure"], ["--allow-insecure-entitlement"]):
            with self.subTest(flags=flags), mock.patch.dict(self.f.info["Config"], {"Cmd": flags}):
                self.check_rejected()

    def test_required_pinned_images(self):
        for image in self.f.refs.values():
            with self.subTest(image=image):
                self.f.unavailable = {image}
                self.check_rejected()

    def test_cgroup_unreadable(self):
        self.f.limits.clear()
        self.assertFalse(self.f.admission())
        report = self.report()
        for name in ("memory_max", "memory_swap_max", "cpu_max"):
            self.assertEqual(row(report, name)["status"], "unknown")

    def test_docker_unavailable_omits_raw_error(self):
        with mock.patch.object(self.f, "builder_list", side_effect=OSError("SECRET-FIXTURE\n::error::")), \
             mock.patch.object(self.f, "builder", side_effect=OSError("SECRET-FIXTURE")), \
             mock.patch.object(self.f, "image_available", side_effect=OSError("SECRET-FIXTURE")):
            report = self.report()
        self.assertNotEqual(report["overall_status"], "pass")
        self.assertNotIn("SECRET-FIXTURE", json.dumps(report))
        self.assertEqual(row(report, "memory_swap_max")["status"], "unknown")


def encode(obj):
    return json.dumps(obj).encode("utf-8")


def row(report, name):
    return next(check for check in report["checks"] if check["name"] == name)


class SystemFixture(Fixture):
    cpu_count = staticmethod(lambda: 3)
    loads = staticmethod(lambda: (0.1, 0.5, 1.1))
    cpu_percent = staticmethod(lambda: 24.8)
    disk = staticmethod(lambda: (987654321, 100000000))
    docker_fs_used = staticmethod(lambda: 142170)
    reboot_required = staticmethod(lambda: False)
    docker_usage = staticmethod(lambda: {"docker_images_bytes": 411, "docker_containers_bytes": 27,
                                         "docker_volumes_bytes": 220, "docker_build_cache_bytes": 182})

    def metric(self, path):
        fixed = {Path("/proc/meminfo"): "MemTotal: 2048 kB\nMemAvailable: 159 kB\nSwapTotal: 32 kB\nSwapFree: 9 kB\n",
                 Path("/proc/uptime"): "123.9 412.1\n", self.base / "memory.current": "12100",
                 self.base / "memory.swap.current": "14", self.base / "memory.events": "oom 3\noom_kill 2\n"}
        return fixed[path] if path in fixed else super().metric(path)


class SystemTests(unittest.TestCase):
    def test_numeric_aggregates_available_only_in_private_payload(self):
        report = collector.collect("system", SystemFixture())
        self.assertEqual(report["overall_status"], "pass", report)
        output = public.public_report(encode(report), "system")
        self.assertEqual(row(report, "memory_total_bytes")["actual"], 2048 * 1024)
        self.assertEqual(row(report, "swap_used_bytes")["actual"], (32 - 9) * 1024)
        self.assertEqual(row(report, "builder_oom_kill_count")["actual"], 2)
        self.assertEqual(row(report, "system_uptime_seconds")["actual"], 123)
        for name in (check["name"] for check in report["checks"] if check["name"] != "reboot_required"):
            self.assertEqual(row(output, name)["status"], "pass")
            self.assertEqual(row(output, name)["actual"], "withheld")

    def test_nonroot_cgroup_denied_no_fabricated_zeros(self):
        fixture = SystemFixture()
        with mock.patch.object(fixture, "group", side_effect=OSError("Unavailable")):
            report = collector.collect("system", fixture)
        for name in ("builder_memory_current_bytes", "builder_oom_count"):
            self.assertEqual(row(report, name)["status"], "unknown")
            self.assertIsNone(row(report, name)["actual"])

    def test_all_mode_contains_each_module_and_unknown_timeout(self):
        fixture = SystemFixture()
        fixture.record = mock.Mock(return_value=None)
        fixture.web = mock.Mock(return_value=None)
        fixture.healthy_http = mock.Mock(side_effect=TimeoutError("SECRET"))
        report = collector.collect("all", fixture)
        self.assertEqual(row(report, "memory_swap_max")["status"], "pass")
        self.assertEqual(row(report, "http_health")["error_code"], "TIMEOUT")
        self.assertEqual(row(report, "activated_at")["error_code"], "UNAVAILABLE")
        self.assertEqual(row(report, "web_running")["error_code"], "WEB_STOPPED")
        self.assertEqual(row(report, "builder_oom_count")["status"], "pass")
        self.assertNotIn("SECRET", json.dumps(public.public_report(encode(report), "all")))

    def test_inventory_timeout_preserves_release_history_and_builder_metrics(self):
        fixture = SystemFixture()
        fixture.record = lambda: {"sha": SHA, "image_id": IMAGE_ID, "config_digest": IMAGE_ID}
        fixture.image_revision = lambda image: SHA
        fixture.web = lambda: {"Image": IMAGE_ID, "RestartCount": 1, "State": {
            "Running": True, "StartedAt": "2020-01-01T00:00:00Z", "Health": {"Status": "healthy"}}}
        fixture.healthy_http = lambda: True
        inventory = {"docker_images_bytes", "docker_containers_bytes", "docker_volumes_bytes",
                     "docker_build_cache_bytes"}
        for error in (TimeoutError, collector.CollectionDeadline, OSError):
            with self.subTest(error=error), mock.patch.object(fixture, "docker_usage", side_effect=error) as call:
                report = collector.collect("all", fixture)
                call.assert_called_once_with()
                summary = public.public_report(encode(report), "all")
                self.assertEqual(summary["overall_status"], "unknown")
                missing = {c["name"]: c["error_code"] for c in summary["checks"] if c["status"] == "unknown"}
                self.assertEqual(missing, {
                    **dict.fromkeys(inventory, "UNAVAILABLE" if error is OSError else "TIMEOUT"),
                    **dict.fromkeys(("activated_at", "pending_activation", "last_deploy_result",
                                     "last_failure_stage", "last_failure_code"), "UNAVAILABLE")})
                self.assertEqual(sum(c["status"] == "pass" for c in summary["checks"]), 50)
                for key in ("builder_memory_current_bytes", "builder_swap_current_bytes",
                            "builder_oom_count", "builder_oom_kill_count"):
                    self.assertEqual(row(summary, key)["actual"], "withheld")
        self.assertEqual(collector.collect("system", fixture)["overall_status"], "pass")

    def test_inventory_alarm_preserves_failure_and_unavailable_metrics(self):
        fixture = SystemFixture()
        fixture.limits["memory.swap.max"] = "max"
        fixture.record = fixture.web = lambda: None
        fixture.healthy_http = lambda: True
        fixture.docker_fs_used = mock.Mock(side_effect=OSError)
        fixture.docker_usage = mock.Mock(side_effect=collector.CollectionDeadline)
        report = collector.collect("all", fixture)
        self.assertEqual(report["overall_status"], "fail")
        self.assertEqual(row(report, "memory_swap_max")["error_code"], "BUILD_LIMITS_INVALID")
        self.assertEqual(row(report, "docker_filesystem_used_bytes")["error_code"], "UNAVAILABLE")
        self.assertEqual(row(report, "docker_images_bytes")["error_code"], "TIMEOUT")

    def test_hard_deadline_before_inventory_stops_collection(self):
        fixture = SystemFixture()
        fixture.docker_fs_used = mock.Mock(side_effect=collector.CollectionDeadline)
        fixture.docker_usage = mock.Mock()
        report = collector.collect("system", fixture)
        self.assertEqual(row(report, "cpu_count")["actual"], 3)
        self.assertEqual(row(report, "docker_filesystem_used_bytes")["error_code"], "TIMEOUT")
        fixture.docker_usage.assert_not_called()

    def test_inventory_uses_remaining_deadline_once(self):
        with mock.patch.object(collector.time, "monotonic", return_value=100) as clock, \
             mock.patch.object(collector, "run_docker", return_value="Images|3GB") as run:
            probe = collector.LinuxProbe()
            self.assertEqual(probe.deadline, 112)
            probe.docker("info")
            self.assertEqual(run.call_args.args[1], 3)
            self.assertEqual(probe.docker_usage()["docker_images_bytes"], 3_000_000_000)
            self.assertEqual(run.call_args.args[1], 6)
            clock.return_value = 110
            probe.docker_usage()
            self.assertEqual(run.call_args.args[1], 1.5)
            clock.return_value = 111.5
            with self.assertRaises(TimeoutError):
                probe.docker_usage()
            self.assertEqual(run.call_count, 3)


class ReleaseAndHealth(unittest.TestCase):
    def setUp(self):
        self.fixture = Fixture()
        self.fixture.record = mock.Mock(return_value={
            "sha": SHA, "image_id": IMAGE_ID, "config_digest": IMAGE_ID,
            "ref": "ekiden-local:" + SHA + "-" + IMAGE_ID.removeprefix("sha256:")})
        self.web = {"Id": "e" * 64, "Image": IMAGE_ID, "State": {"Running": True,
                    "StartedAt": "2020-01-01T00:00:00Z", "Health": {"Status": "healthy"}},
                    "RestartCount": 1}
        self.fixture.web = mock.Mock(return_value=self.web)
        self.fixture.image_revision = mock.Mock(return_value=SHA)
        self.fixture.healthy_http = mock.Mock(return_value=True)

    def test_recorded_and_running_revisions_require_separate_observations(self):
        report = collector.collect("release", self.fixture)
        for name in ("recorded_sha", "running_image_revision"):
            self.assertEqual(row(report, name)["actual"], SHA)
        self.assertEqual(row(report, "release_consistent")["status"], "pass")
        self.assertEqual(row(public.public_report(encode(report), "release"), "running_image_revision")["actual"], "withheld")
        self.assertEqual(row(public.public_report(encode(report), "release", {SHA}), "running_image_revision")["actual"], SHA)
        # The current record has no activation timestamp or failure receipt.
        for name in ("activated_at", "last_deploy_result", "last_failure_code", "last_failure_stage"):
            self.assertEqual(row(report, name)["status"], "unknown")

    def test_no_running_version_or_record(self):
        self.fixture.web.return_value = None
        self.fixture.record.side_effect = FileNotFoundError()
        report = collector.collect("release", self.fixture)
        for name in ("recorded_sha", "running_image_revision", "release_consistent"):
            self.assertEqual(row(report, name)["status"], "unknown")

    def test_release_image_or_revision_differs(self):
        for field in ("image", "revision"):
            with self.subTest(field=field), mock.patch.dict(self.web):
                self.fixture.image_revision.return_value = "e" * 40 if field == "revision" else SHA
                if field == "image":
                    self.web["Image"] = "sha256:" + "f" * 64
                report = collector.collect("release", self.fixture)
                self.assertEqual(row(report, "release_consistent")["status"], "fail")
                if field == "image":
                    self.assertEqual(row(report, "image_identity_match")["status"], "fail")

    def test_only_valid_image_revision_can_leave_collector(self):
        self.fixture.image_revision.return_value = "PRIVATE.example/SECRET"
        report = collector.collect("release", self.fixture)
        self.assertEqual(row(report, "running_image_revision")["status"], "unknown")
        self.assertNotIn("PRIVATE", json.dumps(report))

    def test_web_health_and_http_observations_are_independent(self):
        report = collector.collect("health", self.fixture)
        self.assertEqual(row(report, "web_health")["status"], "pass")
        self.assertEqual(row(report, "http_health")["status"], "pass")
        self.fixture.healthy_http.return_value = False
        report = collector.collect("health", self.fixture)
        self.assertEqual(row(report, "web_health")["status"], "pass")
        self.assertEqual(row(report, "http_health")["status"], "fail")

    def test_legacy_image_requires_pinned_source_and_local_inspect(self):
        self.fixture.record.return_value["config_digest"] = None
        original = "ghcr.io/stagnantwater657/ekiden-database:" + SHA + "@" + IMAGE_ID
        self.web.update(Image="sha256:" + "a" * 64, Config={"Image": original})
        for value, expected in ((True, "pass"), (False, "fail"), (OSError("unavailable"), "unknown")):
            self.fixture.legacy_image_match = mock.Mock(side_effect=[value])
            report = collector.collect("release", self.fixture)
            with self.subTest(expected=expected):
                self.assertEqual(row(report, "image_identity_match")["status"], expected)
                self.assertEqual(row(report, "release_consistent")["status"], expected)
                self.fixture.legacy_image_match.assert_called_once_with(original, SHA, IMAGE_ID)




class PublicBoundary(unittest.TestCase):
    def setUp(self):
        self.report = collector.collect("build", Fixture())

    def reject(self, raw, module="build"):
        with self.assertRaises(ValueError):
            public.public_report(raw, module)

    def test_extra_and_omitted_fields(self):
        self.reject(encode({**self.report, "secrets": "PRIVATE"}))
        self.reject(encode({**self.report, "checks": self.report["checks"][1:]}))
        self.report["checks"][0]["extra"] = "PRIVATE"
        self.reject(encode(self.report))

    def test_unknown_name_and_duplicate_checks(self):
        self.reject(encode({**self.report, "checks": self.report["checks"] * 2}))
        self.report["checks"][0]["name"] = "runtime.env"
        self.reject(encode(self.report))

    def test_raw_values_of_wrong_type(self):
        for value in ("/home/example/runtime.env", "INTERNAL\n::error::injection",
                      {"container_env": "PRIVATE"}, True, float("inf")):
            row(self.report, "host_memory")["actual"] = value
            with self.subTest(kind=type(value).__name__):
                self.reject(encode(self.report))

    def test_json_with_duplicate_keys_or_oversize(self):
        self.reject(encode(self.report).replace(b'"schema_version":', b'"schema_version":1,"schema_version":'))
        self.reject(b" " * (1024 * 1024) + encode(self.report))

    def test_status_and_request_binding(self):
        self.reject(encode(self.report), "release")
        self.reject(encode({**self.report, "overall_status": "fail"}))
        self.report["checks"][0]["status"] = "okay"
        self.reject(encode(self.report))


class LinuxAdapterTests(unittest.TestCase):
    def test_single_fixed_buildx_record_is_sanitized_without_endpoint_discovery(self):
        import socket
        probe = collector.LinuxProbe()
        fixture = Fixture()
        stored = copy.deepcopy(fixture.builders[0])
        stored["Nodes"][0].update(Endpoint="tcp://unreachable.invalid:2345", Files={"private.conf": "SECRET"})
        with mock.patch.object(collector, "small_file", return_value=json.dumps(stored)) as read, \
             mock.patch.object(probe, "docker", side_effect=AssertionError("unexpected Docker call")), \
             mock.patch.object(socket.socket, "connect", side_effect=AssertionError("unexpected network call")):
            fixture.builder_list = probe.builder_list
            report = collector.collect("build", fixture)
            read.assert_called_once_with(Path("/etc/ekiden/source-docker/buildx/instances/ekiden-source"), secure=True)
            self.assertNotIn("Files", probe.builder_list()[0]["Nodes"][0])
        self.assertEqual(row(report, "endpoint_match")["status"], "fail")
        self.assertNotIn("SECRET", json.dumps(report))
        self.assertNotIn("unreachable.invalid", json.dumps(report))
        for malformed in ('{"Name":"a","Name":"b"}', '[{}]', '{"Name":"x","Driver":"x","Nodes":[{}]}'):
            with self.subTest(malformed=malformed), mock.patch.object(collector, "small_file", return_value=malformed):
                with self.assertRaises(ValueError):
                    probe.builder_list()

    def test_legacy_image_reads_only_the_exact_pinned_repository_and_commit(self):
        probe = collector.LinuxProbe()
        original = "ghcr.io/stagnantwater657/ekiden-database:" + SHA + "@" + IMAGE_ID
        with mock.patch.object(probe, "docker", return_value=IMAGE_ID) as docker:
            for invalid in (None, original.replace(SHA, "f" * 40), original.replace("ghcr.io", "elsewhere.invalid")):
                with self.subTest(original=invalid):
                    self.assertFalse(probe.legacy_image_match(invalid, SHA, IMAGE_ID))
            docker.assert_not_called()
            self.assertTrue(probe.legacy_image_match(original, SHA, IMAGE_ID))
            docker.assert_called_once_with("image", "inspect", "--format", "{{.Id}}", original)

    def test_bounded_files_and_symlinks(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            real = root / "real"
            real.mkdir()
            target = real / "metric"
            target.write_text("123")
            self.assertEqual(collector.small_file(target), "123")
            (root / "link").symlink_to(target)
            (root / "directory-link").symlink_to(real, target_is_directory=True)
            for path in (root / "link", root / "directory-link" / "metric", real / ".." / "real" / "metric"):
                with self.subTest(path=path), self.assertRaises((ValueError, OSError)):
                    collector.small_file(path)
            target.write_bytes(b"a" * (collector.MAX_BYTES + 1))
            with self.assertRaises(ValueError):
                collector.small_file(target)

    def test_command_output_limit_and_deadline_use_local_program_only(self):
        popen = subprocess.Popen
        for script, timeout, error in (
            ("import time;time.sleep(2)", 0.1, TimeoutError),
            ("import sys;sys.stderr.buffer.write(b'x'*262144)", 2, ValueError)):
            def fixture(args, **kwargs):
                self.assertEqual(args[0], "/usr/bin/docker")
                self.assertEqual(kwargs["env"]["PATH"], "/usr/bin:/bin")
                return popen([sys.executable, "-B", "-c", script], **kwargs)
            with self.subTest(error=error.__name__), mock.patch.object(collector.subprocess, "Popen", fixture):
                with self.assertRaises(error):
                    collector.run_docker(("info",), timeout)

    def test_fixed_web_service_refuses_ambiguous_selection(self):
        probe = collector.LinuxProbe()
        with mock.patch.object(probe, "docker", return_value="a" * 64 + "\n" + "b" * 64) as client:
            with self.assertRaises(ValueError):
                probe.web()
            self.assertEqual(client.call_count, 1)
            self.assertIn("label=com.docker.compose.project=ekiden", client.call_args.args)
            self.assertIn("label=com.docker.compose.service=web", client.call_args.args)

    def test_health_no_redirect_or_body_only_shortcut(self):
        for status, body, expected in [
            (200, b'{"status":"ok","service":"ekiden-database"}', True),
            (302, b'{"status":"ok","service":"ekiden-database"}', False),
            (200, b'{"status":"error","status":"ok","service":"ekiden-database"}', False),
            (200, b'{"status":"ok","service":"other"}', False), (200, b"not-json", False)]:
            with self.subTest(status=status, body=body):
                probe = collector.LinuxProbe()
                with mock.patch.object(collector.http.client, "HTTPConnection") as connection:
                    conn = connection.return_value
                    res = conn.getresponse.return_value
                    res.status = status
                    res.read.return_value = body
                    self.assertIs(probe.healthy_http(), expected)
                    connection.assert_called_once_with("127.0.0.1", 3001, timeout=2)
                    conn.request.assert_called_once_with("GET", "/api/health")
                    conn.close.assert_called_once()

    def test_busy_deployment_never_samples_or_changes_lock_content(self):
        import fcntl
        with tempfile.TemporaryDirectory() as td:
            gate, lock = (Path(td) / name for name in ("gate", "deployment"))
            gate.write_bytes(b"administrator-created gate")
            lock.write_bytes(b"production deployment in progress")
            with lock.open("rb") as busy, mock.patch.object(collector, "GATE", gate), \
                 mock.patch.object(collector, "LOCK", lock), mock.patch.object(collector, "root_owned"), \
                 mock.patch.object(collector.time, "sleep"), mock.patch.object(collector, "collect") as sample:
                fcntl.flock(busy, fcntl.LOCK_EX)
                response = collector.collected_under_lock("health")
                self.assertEqual(response["errors"], ["BUSY"])
                self.assertEqual(response["overall_status"], "unknown")
                sample.assert_not_called()
            self.assertEqual(lock.read_bytes(), b"production deployment in progress")
            self.assertEqual(gate.read_bytes(), b"administrator-created gate")



class RunnerBoundary(unittest.TestCase):
    """Run the actual shell pipeline, with the host connection replaced by a local fixture."""
    def run_runner(self, program, *, timeout=False, module="build"):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            fixture_home = root / "temp"
            fixture_home.mkdir()
            ssh = root / "ssh"
            ssh.write_text("#!/bin/bash\n" + program)
            ssh.chmod(0o700)
            runner = root / "runner"
            source_text = (OPS / "runner-diagnostics.sh").read_text()
            source_text = source_text.replace("/usr/bin/ssh ", str(ssh) + " ")
            source_text = source_text.replace("git rev-list --max-count=10000 HEAD", "/usr/bin/true")
            if timeout:
                source_text = source_text.replace("45s", "0.1s")
            runner.write_text(source_text)
            result = subprocess.run(
                ["/bin/bash", str(runner), module], cwd=OPS.parent, timeout=8, capture_output=True,
                env={"PATH": "/usr/bin:/bin", "RUNNER_TEMP": str(fixture_home),
                     "DIAG_HOST": "example.invalid", "DIAG_PORT": "22", "DIAG_SSH_KEY": "PRIVATE-TEST-KEY",
                     "DIAG_KNOWN_HOST": "ekiden-diagnostics ssh-ed25519 " + "a" * 68})
            self.assertEqual(list(fixture_home.iterdir()), [])
            self.assertNotIn(b"PRIVATE", result.stdout + result.stderr)
            return result

    def test_valid_snapshot_with_decoy_secret_on_stderr(self):
        report = collector.collect("build", Fixture())
        report["source"] = "server"  # Synthetic SSH response on a local-only test pipe.
        program = "echo PRIVATE-TEST-STDERR >&2\ncat <<'END'\n" + json.dumps(report) + "\nEND\n"
        run = self.run_runner(program)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout), public.public_report(encode(report), "build"))

    def test_ssh_failure_after_valid_response_publishes_nothing(self):
        report = collector.collect("build", Fixture())
        report["source"] = "server"
        program = "cat <<'END'\n" + json.dumps(report) + "\nEND\nexit 255\n"
        run = self.run_runner(program)
        self.assertNotEqual(run.returncode, 0)
        self.assertEqual(run.stdout, b"")

    def test_unmarked_and_fixture_data_cannot_be_published_as_production(self):
        report = collector.collect("build", Fixture())
        self.assertEqual(public.public_report(encode(report), "build")["source"], "fixture")
        for remove_source in (False, True):
            submitted = report.copy()
            if remove_source:
                del submitted["source"]
            with self.subTest(missing=remove_source):
                result = self.run_runner("cat <<'END'\n" + json.dumps(submitted) + "\nEND\n")
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, b"")

    def test_oversize_malformed_and_timed_out_transports(self):
        for program, timeout in (("printf PRIVATE-MALFORMED", False),
                                 ("head -c 131072 /dev/zero", False), ("exec /bin/sleep 2", True)):
            with self.subTest(timeout=timeout):
                run = self.run_runner(program, timeout=timeout)
                self.assertNotEqual(run.returncode, 0)
                self.assertEqual(run.stdout, b"")



class AccessBoundary(unittest.TestCase):
    def test_workflow_exposes_only_manual_main_job_with_dedicated_environment(self):
        text = (OPS.parent / ".github/workflows/diagnose-production.yml").read_text()
        triggers = text.split("\non:\n", 1)[1].split("\npermissions:", 1)[0]
        self.assertEqual([line.strip() for line in triggers.splitlines()
                          if line.startswith("  ") and not line.startswith("   ")], ["workflow_dispatch:"])
        job = text.split("\njobs:\n", 1)[1]
        self.assertRegex(job, r"(?m)^  diagnose:\n    if: github.repository == 'stagnantwater657/ekiden-database' && github.ref == 'refs/heads/main'$")
        self.assertIn("name: production-diagnostics", job)
        self.assertRegex(text, r"(?m)^permissions:\n  contents: read$")
        self.assertNotIn("pull_request_target", text)
        self.assertNotIn("secrets.DEPLOY", text)

    def test_force_command_suppresses_sudo_diagnostics(self):
        source_text = (OPS / "ekiden-diagnostic-command").read_text()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            sudo = root / "sudo"
            sudo.write_text("#!/bin/sh\necho PRIVATE-SUDO-DIAGNOSTIC >&2\nexit 1\n")
            sudo.chmod(0o700)
            wrapper = root / "wrapper"
            wrapper.write_text(source_text.replace("/usr/bin/sudo", str(sudo)))
            result = subprocess.run(["/bin/sh", str(wrapper)], env={"SSH_ORIGINAL_COMMAND": "diagnose-build"},
                                    capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn(b"PRIVATE", result.stdout + result.stderr)

    def test_force_command_accepts_only_five_complete_commands(self):
        source_text = (OPS / "ekiden-diagnostic-command").read_text()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            recorder = root / "recorder"
            recorder.write_text("#!/bin/sh\nprintf '%s\\n' \"$@\"\n")
            recorder.chmod(0o700)
            wrapper = root / "wrapper"
            wrapper.write_text(source_text.replace("/usr/bin/sudo", str(recorder)))
            for module in MODULES:
                cmd = "diagnose-" + module
                outcome = subprocess.run(["/bin/bash", str(wrapper)],
                                         env={"SSH_ORIGINAL_COMMAND": cmd}, capture_output=True)
                self.assertEqual(outcome.returncode, 0, (cmd, outcome.stderr))
                self.assertIn(module, outcome.stdout.decode().splitlines())
            for cmd in ("", "sh", "diagnose-*", "diagnose-all ", "diagnose-health /etc",
                        "diagnose-system\nwhoami", "diagnose-build -h", "deploy-source " + SHA,
                        "diagnose-release;true", "diagnose-health http://fixture.invalid", "diagnose-../all"):
                with self.subTest(cmd=cmd):
                    result = subprocess.run(["/bin/bash", str(wrapper)],
                                            env={"SSH_ORIGINAL_COMMAND": cmd}, capture_output=True)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertEqual(result.stdout, b"")

    def test_offline_entry_rejects_extra_arguments_before_any_probe(self):
        path = OPS / "ekiden-diagnostics.py"
        for arguments in (["all", "extra"], ["../build"], ["build;id"], ["health", "http://example.invalid"]):
            result = subprocess.run([sys.executable, "-B", str(path), *arguments],
                                    capture_output=True, timeout=5)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn(b"Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()

