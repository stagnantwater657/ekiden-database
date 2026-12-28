"""Offline source admission/build failure tests; no production daemon/network."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

source = load("source", "ops/ekiden-source.py")
policy = load("source_policy", "ops/source-policy.py")
old_tests = load("old_tests", "tests/deployment_test.py")
SHA = old_tests.SHA
ID = "sha256:" + "e" * 64
CONFIG = {"node_image": "m.daocloud.io/docker.io/library/node:24-bookworm-slim@sha256:" + "1"*64,
          "buildkit_image": "m.daocloud.io/docker.io/moby/buildkit:v0.26.2@sha256:" + "2"*64}


class PolicyTests(unittest.TestCase):
    def responses(self, sha=SHA, conclusion="success"):
        run = {"id": 7, "event": "push", "head_sha": sha, "head_branch": "main",
               "path": ".github/workflows/ci.yml", "repository": {"full_name": policy.REPO},
               "status": "completed", "conclusion": conclusion}
        jobs = [{"name": name, "status": "completed", "conclusion": "success"} for name in policy.REQUIRED_JOBS]
        return [{"commit": {"sha": sha}}, {"workflow_runs": [run]}, {"total_count": len(jobs), "jobs": jobs}]

    def test_current_main_with_every_required_push_ci_job(self):
        policy.approve(SHA, get=mock.Mock(side_effect=self.responses()))

    def test_non_main_or_invalid_sha_rejected(self):
        for sha in ["latest", SHA+";id", SHA+" extra", "A"*40]:
            with self.assertRaises(policy.PolicyError):
                policy.approve(sha, get=mock.Mock())
        with self.assertRaisesRegex(policy.PolicyError, "MAIN_SHA_MISMATCH"):
            policy.approve("b"*40, get=mock.Mock(side_effect=self.responses()))

    def test_failed_pending_skipped_or_missing_ci_fails_closed(self):
        for case in ["failed", "pending", "skipped", "missing", "pr-only"]:
            data = self.responses()
            if case == "failed": data[1]["workflow_runs"][0]["conclusion"] = "failure"
            if case == "pending": data[1]["workflow_runs"][0]["status"] = "in_progress"
            if case == "skipped": data[2]["jobs"][0]["conclusion"] = "skipped"
            if case == "missing": data[2]["jobs"].pop()
            if case == "pr-only": data[1]["workflow_runs"][0]["event"] = "pull_request"
            with self.subTest(case=case), self.assertRaises(policy.PolicyError):
                policy.approve(SHA, get=mock.Mock(side_effect=data))


class SourceTests(unittest.TestCase):
    def setUp(self):
        self.base = old_tests.ProtocolTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        self.api = old_tests.deploy
        self.state = self.base.root
        (self.state / "source-builds").mkdir()
        self.patches = self.base.patches
        self.patches.enter_context(mock.patch.object(source, "DISK_DIR", self.state / "maintenance"))
        self.patches.enter_context(mock.patch.object(source, "RUNTIME_MODE", self.state / "runtime"))
        self.patches.enter_context(mock.patch.object(source, "MIN_DISK", 0))
        self.patches.enter_context(mock.patch.object(source, "load_config", return_value=CONFIG))
        self.patches.enter_context(mock.patch.object(source, "read_token", return_value=None))
        self.approve = mock.Mock()
        self.patches.enter_context(mock.patch.object(source, "load_policy", return_value=mock.Mock(approve=self.approve, PolicyError=policy.PolicyError)))
        self.fetch = self.patches.enter_context(mock.patch.object(source, "fetch_main", wraps=source.fetch_main))
        self.download = self.patches.enter_context(mock.patch.object(source, "download_source", return_value=self.state / "source.tar.gz"))
        self.patches.enter_context(mock.patch.object(source, "checkout", return_value=self.state))
        self.verify = self.patches.enter_context(mock.patch.object(source, "verify_builder"))
        self.patches.enter_context(mock.patch.object(source, "resource_probe"))
        self.patches.enter_context(mock.patch.object(source, "image_config_digest", return_value=ID))
        self.build = self.patches.enter_context(mock.patch.object(source, "build_command", side_effect=self.successful_build))

    def successful_build(self, api, args, logfile, timeout):
        self.assertEqual(timeout, 1200)
        self.assertIn("BUILD_NODE_OPTIONS=--max-old-space-size=768", args)
        self.assertIn("BUILD_CPUS=1", args)
        self.assertIn("NPM_REGISTRY=https://registry.npmmirror.com", args)
        metadata = Path(args[args.index("--metadata-file")+1])
        metadata.write_text(json.dumps({"containerimage.config.digest": ID}))
        info = {"Id": ID, "Config": {"Labels": {"org.opencontainers.image.revision": SHA}}}
        self.base.images["ekiden-source:"+SHA] = info
        self.base.images[ID] = info

    def test_approved_main_build_and_activate_reuses_existing_state(self):
        previous = self.base.seed_current()
        source.run(self.api, SHA)
        self.assertEqual(self.base.running, ID)
        self.assertEqual(self.api.read_record("previous"), previous)
        self.assertEqual(self.fetch.call_count, 2)
        self.assertEqual(self.approve.call_count, 2)

    def test_build_only_does_not_update_current_or_containers(self):
        previous = self.base.seed_current()
        source.run(self.api, SHA, build_only=True)
        self.assertEqual(self.api.read_record("current"), previous)
        self.assertEqual(self.base.running, old_tests.OLD_ID)
        self.assertTrue((self.state / "ready" / (SHA+".json")).exists())
        self.assertFalse(any("up" in call for call in self.base.calls))

    def test_first_deploy_has_no_previous_image(self):
        source.run(self.api, SHA)
        self.assertEqual(self.base.running, ID)
        self.assertFalse((self.state / "previous.json").exists())

    def test_health_failure_restores_old_website(self):
        previous = self.base.seed_current()
        self.base.fail_health = True
        with self.assertRaisesRegex(source.SourceError, "SOURCE_HEALTH_FAILED"):
            source.run(self.api, SHA)
        self.assertEqual(self.base.running, old_tests.OLD_ID)
        self.assertEqual(self.api.read_record("current"), previous)

    def test_all_pre_activation_failures_preserve_current_and_bots(self):
        previous = self.base.seed_current()
        for code in ["NPM_CI_FAILED", "SOURCE_BUILD_OOM", "SOURCE_BUILD_TIMEOUT", "SOURCE_BUILD_FAILED"]:
            self.build.side_effect = source.SourceError(code)
            with self.subTest(code=code), self.assertRaisesRegex(source.SourceError, code):
                source.run(self.api, SHA)
            self.assertEqual(self.base.running, old_tests.OLD_ID)
            self.assertEqual(self.api.read_record("current"), previous)
        self.assertFalse(any("compose" in call for call in self.base.calls))
        self.assertFalse(any("AstrBot" in str(call) or "NapCat" in str(call) for call in self.base.calls))

    def test_source_fetch_timeout_or_non_main_does_not_build(self):
        for code in ["SOURCE_FETCH_TIMEOUT", "MAIN_SHA_MISMATCH"]:
            self.fetch.side_effect = source.SourceError(code)
            with self.assertRaisesRegex(source.SourceError, code):
                source.run(self.api, SHA)
        self.build.assert_not_called()

    def test_main_moving_during_build_prevents_activation(self):
        previous = self.base.seed_current()
        self.approve.side_effect = [None, policy.PolicyError("MAIN_SHA_MISMATCH")]
        with self.assertRaisesRegex(source.SourceError, "MAIN_SHA_MISMATCH"):
            source.run(self.api, SHA)
        self.assertEqual(self.api.read_record("current"), previous)

    def test_download_failure_keeps_old_website_and_cleans_temporary_directory(self):
        previous = self.base.seed_current()
        self.download.side_effect = source.SourceError("SOURCE_FETCH_FAILED")
        with self.assertRaises(source.SourceError):
            source.run(self.api, SHA)
        self.assertEqual(self.api.read_record("current"), previous)
        self.assertEqual(self.base.running, old_tests.OLD_ID)
        self.assertEqual(list((self.state/"source-builds").iterdir()), [])
        self.build.assert_not_called()

    def test_admission_rejects_before_downloading(self):
        for code in ["MAIN_SHA_MISMATCH", "CI_NOT_APPROVED"]:
            self.approve.side_effect = policy.PolicyError(code)
            with self.assertRaisesRegex(source.SourceError, code):
                source.run(self.api, SHA)
        self.download.assert_not_called()

    def test_low_disk_and_unavailable_base_image(self):
        with mock.patch.object(source, "MIN_DISK", 10**30), self.assertRaisesRegex(source.SourceError, "SOURCE_DISK_LOW"):
            source.run(self.api, SHA)
        self.fetch.assert_not_called()
        self.verify.side_effect = source.SourceError("BUILD_IMAGE_UNAVAILABLE")
        with self.assertRaisesRegex(source.SourceError, "BUILD_IMAGE_UNAVAILABLE"):
            source.run(self.api, SHA)
        self.build.assert_not_called()

    def test_concurrent_operation_fails_before_build(self):
        with self.api.deployment_lock(), self.assertRaises(self.api.Rejected):
            with self.api.deployment_lock():
                source.run(self.api, SHA)
        self.build.assert_not_called()

    def test_wrapper_and_root_reject_injection_or_extra_parameters(self):
        wrapper = (ROOT / "ops/ekiden-ssh-command").read_text()
        sudo = self.state / "sudo"
        sudo.write_text('#!/bin/sh\nprintf "%s\\n" "$@"\n')
        sudo.chmod(0o700)
        path = self.state / "wrapper"
        path.write_text(wrapper.replace("/usr/bin/sudo", str(sudo)))
        for verb in ["deploy-source", "build-source"]:
            for sha in ["latest", SHA+";id", SHA+" extra", SHA+"\nid", "A"*40]:
                command = verb + " " + sha
                with self.subTest(command=command), self.assertRaises(self.api.Rejected):
                    self.api.parse_args([verb, sha])
                result = subprocess.run(["bash", str(path)], env={"SSH_ORIGINAL_COMMAND": command}, capture_output=True)
                self.assertNotEqual(result.returncode, 0)
            self.assertEqual(self.api.parse_args([verb, SHA]), (verb, SHA))
            result = subprocess.run(["bash", str(path)], env={"SSH_ORIGINAL_COMMAND": verb+" "+SHA}, capture_output=True)
            self.assertEqual(result.returncode, 0)


class DiskHookTests(unittest.TestCase):
    def setUp(self):
        floor = source.MIN_DISK
        self.assertEqual(floor, 12 * 1024**3)
        self.h = SourceTests()
        self.addCleanup(self.h.doCleanups)
        self.h.setUp()
        self.api, self.state, stack = self.h.api, self.h.state, self.h.patches
        self.event = stack.enter_context(mock.patch.object(self.api, "disk_event", create=True))
        stack.enter_context(mock.patch.object(source, "MIN_DISK", floor))
        self.usage = stack.enter_context(mock.patch.object(source.shutil, "disk_usage"))
        self.usage.return_value.free = source.MIN_DISK
        self.directory = source.DISK_DIR
        self.directory.mkdir(mode=0o700)
        (self.directory / "disk_inventory.py").write_text("value = 1\n")
        (self.directory / "disk_maintenance.py").write_text("from disk_inventory import value\n")
        (self.directory / "disk_live.py").write_text(
            "import disk_inventory, disk_maintenance, sys\n"
            "def on_deployment(api, stage, sha, record):\n"
            "    assert disk_inventory.value == disk_maintenance.value == 1\n"
            "    print('private-output', file=sys.stderr)\n"
            "    print('private-output')\n"
            "    api.disk_event(stage, sha, record)\n")
        # Simulate an isolated root-owned installation in a private temp directory.
        stack.enter_context(mock.patch.dict(sys.modules))
        for name in source.DISK_MODULES:
            sys.modules.pop(name, None)
            (self.directory / (name + ".py")).chmod(0o600)
        isolated = mock.Mock(modules=sys.modules)
        isolated.flags.isolated = True
        stack.enter_context(mock.patch.object(source, "sys", isolated))
        lstat = Path.lstat
        self.owner = 0
        def installed(path):
            info = lstat(path)
            if path in self.directory.parents:
                return mock.Mock(st_uid=0, st_mode=info.st_mode & ~0o022)
            if path == self.directory or path.parent == self.directory:
                return mock.Mock(st_uid=self.owner, st_mode=info.st_mode, st_nlink=info.st_nlink)
            return info
        stack.enter_context(mock.patch.object(Path, "lstat", installed))

    def runtime(self):
        helper = mock.Mock()
        helper.Release.return_value.prepare.return_value = self.state
        self.h.patches.enter_context(mock.patch.object(source, "runtime_module", return_value=helper))
        self.h.patches.enter_context(mock.patch.object(source, "TRUSTED_DOCKERFILE", mock.Mock()))
        self.h.patches.enter_context(mock.patch.object(source, "use_runtime", return_value=True))
        return helper.Release

    def test_deploy_orders_both_hooks_and_uses_activated_record(self):
        release = self.runtime()
        events = []
        self.usage.return_value.free -= 1
        def observe(stage, sha, record):
            if stage == "pre":
                events.append(list((self.state / "source-builds").iterdir()))
                self.usage.return_value.free += 1
            events.append((stage, sha, record, self.api.read_record("current")))
        self.event.side_effect = observe
        order = mock.Mock()
        for name, action in [("admit", self.h.fetch), ("verify", self.h.verify), ("release", release),
                             ("hook", self.event), ("measure", self.usage), ("prepare", release.return_value.prepare)]:
            order.attach_mock(action, name)
        source.run(self.api, SHA)
        self.assertEqual([call[0] for call in order.method_calls],
                         ["admit", "verify", "release", "hook", "measure", "prepare", "admit", "hook"])
        current = self.api.read_record("current")
        self.assertEqual(events, [[], ("pre", SHA, None, None), ("post", SHA, current, current)])
        self.usage.assert_called_once_with(self.state)
        self.assertFalse(set(source.DISK_MODULES).intersection(sys.modules))

    def test_health_handler_cannot_swallow_operator_stop(self):
        sig = source.signal.SIGTERM
        def consume_stop(*args):
            try:
                source.signal.getsignal(sig)(sig, None)
            except self.api.Rejected:
                pass
        self.event.side_effect = consume_stop
        handlers = {sig: self.api.interrupted}

        def replace(key, handler):
            prior = handlers.get(key)
            handlers[key] = handler
            return prior

        with mock.patch.object(source.signal, "signal", side_effect=replace), mock.patch.object(
                source.signal, "getsignal", side_effect=handlers.get):
            with self.assertRaises(self.api.TransferRejected) as err:
                source.run(self.api, SHA)
            self.assertEqual(err.exception.code, "OPERATION_INTERRUPTED")
            self.assertIs(source.signal.getsignal(sig), self.api.interrupted)
            self.h.download.assert_not_called()

    def test_rejected_admission_builder_or_runtime_cannot_trigger_maintenance(self):
        release = self.runtime()
        for step in (self.h.fetch, self.h.verify, release):
            step.side_effect = source.SourceError("SOURCE_FETCH_FAILED")
            with self.assertRaises(source.SourceError):
                source.run(self.api, SHA)
            step.side_effect = None
        self.event.assert_not_called()
        release.return_value.prepare.assert_not_called()
        self.h.download.assert_not_called()

    def test_build_only_keeps_initial_floor_and_skips_both_hooks(self):
        self.usage.return_value.free -= 1
        with self.assertRaisesRegex(source.SourceError, "SOURCE_DISK_LOW"):
            source.run(self.api, SHA, build_only=True)
        self.h.fetch.assert_not_called()
        self.usage.return_value.free += 1
        source.run(self.api, SHA, build_only=True)
        self.event.assert_not_called()

    def test_failed_health_rolls_back_without_post(self):
        previous = self.h.base.seed_current()
        self.h.base.fail_health = True
        with self.assertRaisesRegex(source.SourceError, "SOURCE_HEALTH_FAILED"):
            source.run(self.api, SHA)
        self.event.assert_called_once_with("pre", SHA, None)
        self.assertEqual(self.api.read_record("current"), previous)

    def test_maintenance_error_keeps_real_floor_and_success_without_output(self):
        self.event.side_effect = OSError("private-error")
        self.usage.return_value.free -= 1
        capture = io.StringIO()
        with contextlib.redirect_stdout(capture), contextlib.redirect_stderr(capture):
            with self.assertRaisesRegex(source.SourceError, "SOURCE_DISK_LOW"):
                source.run(self.api, SHA)
            self.event.assert_called_once_with("pre", SHA, None)
            self.h.download.assert_not_called()
            self.usage.return_value.free += 1
            source.run(self.api, SHA)
        self.assertEqual(self.event.call_count, 3)
        self.assertEqual(self.api.read_record("current")["image_id"], ID)
        self.assertIn("source_complete", capture.getvalue())
        self.assertNotIn("private-", capture.getvalue())

    def test_dispatcher_interrupt_is_never_suppressed(self):
        for stage in ("pre", "post"):
            def interrupt(when, *_):
                if when == stage:
                    self.api.interrupted(None, None)
            self.event.side_effect = interrupt
            with self.assertRaises(self.api.TransferRejected) as caught:
                source.run(self.api, SHA)
            self.assertEqual(caught.exception.code, "OPERATION_INTERRUPTED")
            self.assertFalse(set(source.DISK_MODULES).intersection(sys.modules))

    def test_reject_untrusted_installation_and_preserve_initial_gate(self):
        self.assertTrue(source.disk_available())
        source.sys.flags.isolated = False
        self.assertFalse(source.disk_available())
        source.sys.flags.isolated = True
        self.owner = 1000
        self.assertFalse(source.disk_available())
        self.owner = 0
        for item in [self.directory, *self.directory.iterdir()]:
            mode = item.stat().st_mode
            item.chmod(mode | 0o022)
            self.assertFalse(source.disk_available())
            item.chmod(mode)
        live = self.directory / "disk_live.py"
        target = live.rename(self.state / "other.py")
        self.assertFalse(source.disk_available())
        live.hardlink_to(target)
        self.assertFalse(source.disk_available())
        live.unlink()
        live.symlink_to(target)
        self.assertFalse(source.disk_available())
        self.usage.return_value.free -= 1
        with self.assertRaisesRegex(source.SourceError, "SOURCE_DISK_LOW"):
            source.run(self.api, SHA)
        self.h.fetch.assert_not_called()
        self.event.assert_not_called()


class LowLevelTests(unittest.TestCase):
    def test_docker_build_error_classification_and_timeout_stop_only_builder(self):
        with tempfile.TemporaryDirectory() as directory:
            log = Path(directory) / "build.log"
            api = mock.Mock(DOCKER="/usr/bin/docker")
            for message, expected in [(b"EKIDEN_NPM_CI_FAILED", "NPM_CI_FAILED"),
                                      (b"JavaScript heap out of memory", "SOURCE_BUILD_OOM"),
                                      (b"exit code: 137", "SOURCE_BUILD_OOM"),
                                      (b"failed to resolve source metadata", "BUILD_IMAGE_UNAVAILABLE"),
                                      (b"compiler failed", "SOURCE_BUILD_FAILED")]:
                def result(_cmd, **kwargs):
                    kwargs["stdout"].write(message)
                    return subprocess.CompletedProcess([], 1)
                with mock.patch.object(source.subprocess, "run", side_effect=result), self.assertRaisesRegex(source.SourceError, expected):
                    source.build_command(api, [], log, 1200)
            with mock.patch.object(source.subprocess, "run", side_effect=subprocess.TimeoutExpired("buildx", 1200)):
                with self.assertRaisesRegex(source.SourceError, "SOURCE_BUILD_TIMEOUT"):
                    source.build_command(api, [], log, 1200)
            api.engine.assert_any_call("container", "stop", "--time", "10", source.CONTAINER)

    def test_worker_pid_must_be_inside_fixed_resource_budget(self):
        with mock.patch.object(source.Path, "read_text", return_value="0::/ekiden-build/buildkit/abc\n"):
            self.assertEqual(source.process_cgroup(123), "/ekiden-build/buildkit/abc")
        for path in ["/", ""]:
            with mock.patch.object(source.Path, "read_text", return_value="0::"+path+"\n"), self.assertRaises(source.SourceError):
                source.process_cgroup(123)

    def test_real_builder_cgroup_limits_not_just_requested_flags(self):
        builder = {"Id": "a"*64, "State": {"Running": True, "Pid": 123}, "Config": {"Image": CONFIG["buildkit_image"], "Cmd": ["--oci-worker-gc=false", "--allow-insecure-entitlement=network.host"]},
                   "HostConfig": {"Memory": source.MEMORY, "MemorySwap": source.MEMORY, "CpuPeriod": 100000,
                                  "CpuQuota": 125000, "NetworkMode": "default", "CgroupnsMode": "private"},
                   "Mounts": [{"Type": "volume", "Name": source.CONTAINER+"_state", "Destination": "/var/lib/buildkit"}]}
        info = {"Name": source.BUILDER, "Driver": "docker-container", "Nodes": [{"Endpoint": "unix:///var/run/docker.sock"}]}
        def api_with(limits):
            def engine(*args, **_kwargs):
                if args[:2] == ("buildx", "ls"): return (json.dumps(info)+"\n"+json.dumps(info)).encode()
                if args[:2] == ("container", "inspect"): return json.dumps([builder]).encode()
                if args[0] == "exec": return limits
                return b"[]"
            return mock.Mock(engine=engine)
        with mock.patch.object(source, "builder_group", return_value=Path("/sys/fs/cgroup/daemon")), \
             mock.patch.object(source, "process_cgroup", return_value="/daemon"), \
             mock.patch.object(source, "read_limits", return_value=["1610612736", "125000 100000", "0"]):
            source.verify_builder(api_with(b"268435456\n25000 100000\n0\n"), CONFIG)
        for limits in [["max", "max 100000", "max"], ["8589934592", "125000 100000", "0"]]:
            with mock.patch.object(source, "process_cgroup", return_value="/daemon"), \
                 mock.patch.object(source, "read_limits", return_value=limits), self.assertRaisesRegex(source.SourceError, "BUILD_LIMITS_INVALID"):
                source.verify_builder(api_with(b""), CONFIG)
        builder["Mounts"].append({"Type": "bind", "Source": "/var/run/docker.sock", "Destination": "/var/run/docker.sock"})
        with self.assertRaisesRegex(source.SourceError, "BUILD_LIMITS_INVALID"):
            source.verify_builder(api_with(b"268435456\n25000 100000\n0\n"), CONFIG)


class LocalIdentityTests(unittest.TestCase):
    def test_local_archive_identity_and_cleanup_on_rejection_or_timeout(self):
        import io
        import hashlib
        import tarfile
        tag = "ekiden-source:"+SHA
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            api = mock.Mock(DOCKER="/usr/bin/docker")
            for revision in [SHA, "b"*40]:
                config = json.dumps({"config": {"Labels": {"org.opencontainers.image.revision": revision}}}).encode()
                def save(_command, **kwargs):
                    with tarfile.open(fileobj=kwargs["stdout"], mode="w") as archive:
                        for name, data in [("manifest.json", json.dumps([{"RepoTags": [tag], "Config": "config.json"}]).encode()), ("config.json", config)]:
                            member = tarfile.TarInfo(name); member.size = len(data)
                            archive.addfile(member, io.BytesIO(data))
                with mock.patch.object(source.subprocess, "run", side_effect=save):
                    if revision == SHA:
                        self.assertEqual(source.image_config_digest(api, tag, SHA, root), "sha256:"+hashlib.sha256(config).hexdigest())
                    else:
                        with self.assertRaisesRegex(source.SourceError, "SOURCE_IMAGE_IDENTITY_FAILED"):
                            source.image_config_digest(api, tag, SHA, root)
                self.assertFalse((root/"identity.tar").exists())
            with mock.patch.object(source.subprocess, "run", side_effect=subprocess.TimeoutExpired("save", 180)), self.assertRaises(source.SourceError):
                source.image_config_digest(api, tag, SHA, root)
            self.assertFalse((root/"identity.tar").exists())


class ProbeTests(unittest.TestCase):
    layer = "sha256:" + "a"*64
    base = "#2 [internal] load metadata for node\n#4 [1/2] FROM node@sha256:123\n"
    run_line = "#5 [2/2] RUN node -e console.log('EKIDEN_LIMITS_OK')\n"
    ok = run_line + "#5 0.116 EKIDEN_LIMITS_OK\n#5 DONE 5.2s\n"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.api = mock.Mock(STATE=self.root)
        self.builder = "1"*64
        self.pid = b"  42 EKIDEN_PROBE_0123456789abcdef\n"
        self.api.engine.side_effect = lambda op, *a: self.pid if op == "top" else json.dumps([{"Id": self.builder}])
        self.failure = self.root/"probe-failure.json"
        self.last = self.root/"probe-last.json"
        self.clock = 100.0
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        for owner, name, value in [
            (source, "builder_group", Path("/sys/fs/cgroup/worker")),
            (source, "read_limits", [str(source.MEMORY), "125000 100000", "0"]),
            (source, "process_cgroup", "/worker/child"),
            (source.secrets, "token_hex", "0123456789abcdef"),
        ]:
            stack.enter_context(mock.patch.object(owner, name, return_value=value))
        stack.enter_context(mock.patch.object(source.time, "monotonic", side_effect=lambda: self.clock))
        self.output = stack.enter_context(contextlib.redirect_stdout(io.StringIO()))

    def simulate(self, lines, error=None):
        def build(api, args, logfile, timeout, observer, on_exit):
            self.assertEqual(timeout, 120)
            with logfile.open("wb") as out:
                for fragment in lines:
                    self.clock += 1
                    out.write(fragment.encode())
                    out.flush()
                    observer()
                self.clock += 1
            on_exit()
            self.clock += 10  # post-command diagnostics/cleanup must not count
            if error:
                raise source.SourceError(error)
        with mock.patch.object(source, "build_command", side_effect=build):
            with tempfile.TemporaryDirectory(dir=self.root) as work:
                source.resource_probe(self.api, CONFIG, Path(work))

    def growth(self):
        return [self.base, f"#4 {self.layer} 123.00kB / 1.05MB 0.1s\n",
                f"#4 {self.layer} 0.62MB / 1.05MB 0.2s\n", f"#4 extracting {self.layer} 0.3s done\n"]

    def test_sampled_timings_and_split_output(self):
        self.simulate(["#2 [internal] load meta", "data for node\n", "#4 [1/2] FROM node\n",
                       *self.growth()[1:], self.run_line, "#5 0.11 EKIDEN_LIM", "ITS_OK\n"])
        trace = json.loads(self.last.read_bytes())
        self.assertTrue(trace["observed"] and trace["marker"])
        self.assertEqual(trace["step_ms"], {"preflight": 0, "startup": 2000, "metadata": 1000,
                                          "resolve": 1000, "layers": 2000, "extract": 1000,
                                          "node": 3000, "finish": 0})
        self.assertEqual(trace["total_ms"], 10000)
        self.assertIn("result=ok last=finish total_ms=10000", self.output.getvalue())
        self.assertFalse(self.failure.exists())

    def test_timeout_evidence_survives_cleanup_and_success_without_raw_output(self):
        with self.assertRaisesRegex(source.SourceError, "SOURCE_BUILD_TIMEOUT"):
            self.simulate([*self.growth()[:-1], "#4 ERROR: timeout /private TOKEN123\n"], "SOURCE_BUILD_TIMEOUT")
        receipt = self.failure.read_bytes()
        info = json.loads(receipt)
        self.assertEqual((info["result"], info["last"], info["signal"]), ("timeout", "layers", "timeout"))
        self.assertIn("receipt=saved", self.output.getvalue())
        self.assertEqual(self.failure.stat().st_mode & 0o777, 0o600)
        self.assertLess(len(receipt), 16384)
        self.simulate([self.base, self.ok])
        self.assertEqual(receipt, self.failure.read_bytes())
        for text in [receipt.decode(), self.output.getvalue()]:
            for secret in ["TOKEN123", "/private", "node -e", "0123456789abcdef", "worker/child", CONFIG["node_image"]]:
                self.assertNotIn(secret, text)

    def test_missing_pid_and_echoed_or_wrong_vertex_marker_do_not_pass(self):
        for log in (self.run_line, self.run_line + "#3 0.1 EKIDEN_LIMITS_OK\n"):
            with self.assertRaisesRegex(source.SourceError, "BUILD_LIMITS_INVALID"):
                self.simulate([self.base, log])
        self.pid = b""
        with self.assertRaisesRegex(source.SourceError, "BUILD_LIMITS_INVALID"):
            self.simulate([self.base, self.ok])
        self.assertFalse(json.loads(self.failure.read_bytes())["observed"])

    def test_log_boundary_rejects_crossing_marker_and_truncated_suffix(self):
        marker = "#5 0.1 EKIDEN_LIMITS_OK\n"
        def pad(size):
            return ("x"*4095 + "\n") * (size//4096) + "x"*(size%4096 - 1) + "\n"
        remaining = source.PROBE_SCAN_LIMIT - len(self.run_line)
        self.simulate([self.run_line, pad(remaining - len(marker)), marker])
        self.assertFalse(json.loads(self.last.read_bytes())["parse_limit"])
        for log, seen in [(self.run_line + pad(remaining - 1) + marker, False),
                          (self.ok + "z"*8192 + "\n", True), (self.ok + "partial", True)]:
            with self.assertRaisesRegex(source.SourceError, "BUILD_LIMITS_INVALID"):
                self.simulate([log])
            record = json.loads(self.failure.read_bytes())
            self.assertEqual(record["marker"], seen)
            self.assertTrue(record["parse_limit"])

    def test_growth_not_full_size_snapshot_or_cache_or_extraction(self):
        for body in ("CACHED", f"extracting {self.layer}", f"{self.layer} 1.05MB / 1.05MB 0.3s done",
                     f"{self.layer} 125.00kB / 1.05MB"):
            self.simulate([self.base, f"#4 {body}\n"*2, self.ok])
            record = json.loads(self.last.read_bytes())
            self.assertEqual(record["growing"], [])
            self.assertEqual(record["repeated"], "unknown")
            self.assertEqual(record["base_cached"], body == "CACHED")

    def test_compare_across_runs_only_for_same_builder_and_pinned_image(self):
        def compare(expected):
            self.simulate([*self.growth(), self.ok])
            record = json.loads(self.last.read_bytes())
            self.assertEqual(record["repeated"], expected)
            self.assertEqual(record["layer_lines"], 2)
        compare("unknown")
        compare(1)
        self.builder = "2"*64
        compare("unknown")
        with mock.patch.dict(CONFIG, node_image="another-pin"):
            compare("unknown")
            compare(1)
            self.last.write_text("invalid")
            compare("unknown")

    def test_distinct_layers_across_probes(self):
        self.simulate([*self.growth(), self.ok])
        self.layer = "sha256:" + "c"*64
        self.simulate([*self.growth(), self.ok])
        self.assertEqual(json.loads(self.last.read_bytes())["repeated"], 0)

    def test_invalid_baseline_and_unwritable_receipt_do_not_mask_failure(self):
        victim = self.root/"victim"
        victim.write_text("keep")
        self.failure.symlink_to(victim)
        self.last.symlink_to(victim)
        with self.assertRaisesRegex(source.SourceError, "BUILD_IMAGE_UNAVAILABLE"):
            self.simulate(self.growth(), "BUILD_IMAGE_UNAVAILABLE")
        self.assertIn("receipt=unavailable", self.output.getvalue())
        self.assertEqual(victim.read_text(), "keep")

    def test_preflight_failure_emits_only_fixed_codes(self):
        with mock.patch.object(source, "read_limits", side_effect=source.SourceError("private-detail")):
            with self.assertRaisesRegex(source.SourceError, "private-detail"):
                self.simulate([])
        record = json.loads(self.failure.read_bytes())
        self.assertEqual((record["last"], record["error"]), ("preflight", "OTHER"))
        self.assertNotIn("private-detail", self.output.getvalue())

    def test_compare_deadlines_with_simulated_buildx(self):
        # Exercise the real poll, kill and dedicated-builder stop paths with a virtual clock.
        self.assertEqual((source.PROBE_SECONDS, source.BUILD_SECONDS), (120, 1200))
        for duration, limit in [(30, 120), (175, 120), (175, 300), (320, 300)]:
            with self.subTest(duration=duration, limit=limit):
                self.clock = 0
                self.api.engine.reset_mock()
                def advance(seconds):
                    self.clock += seconds
                with mock.patch.object(source.time, "sleep", side_effect=advance), \
                        mock.patch.object(source.subprocess, "Popen") as start:
                    process = start.return_value.__enter__.return_value
                    process.poll.side_effect = lambda: None if self.clock < duration else 0
                    process.returncode = 0
                    expectation = (self.assertRaisesRegex(source.SourceError, "SOURCE_BUILD_TIMEOUT")
                                   if duration > limit else contextlib.nullcontext())
                    with expectation:
                        source.build_command(self.api, [], self.root/"log", limit, observer=lambda: None)
                    self.assertEqual(self.clock, min(duration, limit))
                    if duration > limit:
                        process.kill.assert_called_once()
                        self.api.engine.assert_called_once_with("container", "stop", "--time", "10", source.CONTAINER)
                    else:
                        process.kill.assert_not_called()
                        self.api.engine.assert_not_called()


class AncestorTests(unittest.TestCase):
    def test_daemon_init_leaf_resolves_to_fixed_docker_ancestor(self):
        identity = "a"*64
        builder = {"Id": identity, "State": {"Pid": 123}}
        for prefix in ["/system.slice/docker-"+identity+".scope", "/docker/"+identity]:
            with mock.patch.object(source, "process_cgroup", return_value=prefix+"/init"):
                self.assertEqual(source.builder_group(builder), Path("/sys/fs/cgroup"+prefix))
        with mock.patch.object(source, "process_cgroup", return_value="/init"), self.assertRaises(source.SourceError):
            source.builder_group(builder)


if __name__ == "__main__":
    unittest.main()
