"""Test the opt-in path using the existing offline deploy harness or a disposable CI daemon."""
import base64
import contextlib
import hashlib
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest import mock

import source_deployment_test as fixtures

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ops"))
import runtime_delta as delta
import runtime_package as package
import runtime_release as release

source, SHA = fixtures.source, fixtures.SHA


def fingerprint(path):
    return delta.digest(delta.scan(path))


def smoke(archive, original, node_digest):
    import runtime_delta_linux as site
    with tempfile.TemporaryDirectory() as name:
        stage = Path(name)
        empty = stage / "empty"
        empty.mkdir()
        delta.restore(empty, archive, stage / "payload", fingerprint(original))
        (stage / "Dockerfile").write_text(release.ASSEMBLY)
        runtime = "ekiden-packaged:check"
        site.docker("build", "--network=none", "--build-arg", "NODE_IMAGE=node@sha256:" + node_digest,
                    "--tag", runtime, str(stage))
        cid = site.docker("run", "-d", "--read-only", "--memory=384m", "--memory-swap=384m",
                          "--cpus=1", "--cap-drop=ALL", "--security-opt=no-new-privileges",
                          "-p", "127.0.0.1::3000", runtime)
        try:
            info = json.loads(site.docker("inspect", cid))[0]
            site.check(info["Config"]["User"] == "1001:1001", "Non-root runtime required")
            port = int(info["NetworkSettings"]["Ports"]["3000/tcp"][0]["HostPort"])
            site.ready(port)
            site.probe(port, True)
            site.memory(cid)
        finally:
            site.docker("rm", "-f", cid)
        print(f"PACKAGED_RUNTIME_OK full_bytes={archive.stat().st_size}")


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        harness = fixtures.SourceTests()
        self.addCleanup(harness.doCleanups)
        harness.setUp()
        self.h = harness
        self.root = harness.state
        self.before = harness.base.seed_current()
        self.helper = mock.Mock()
        self.files = {"Dockerfile": b"approved", "package-lock.json": b'{"lockfileVersion":3,"packages":{}}'}
        def contents(path, token):
            key = path.split("/contents/")[1].split("?")[0]
            data = self.files[key]
            return dict(path=key, type="file", encoding="base64", size=len(data),
                        content=base64.b64encode(data).decode(),
                        sha=hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest())
        self.mode = self.root / "mode"
        self.mode.write_bytes(b"v1\n")
        trusted = self.root / "approved"
        trusted.write_bytes(self.files["Dockerfile"])
        modules = dict(runtime_artifact=self.helper, runtime_delta=delta, runtime_release=release)
        for key, value in dict(RUNTIME_MODE=self.mode, TRUSTED_DOCKERFILE=trusted,
                               protected=mock.Mock(), runtime_module=modules.__getitem__).items():
            harness.patches.enter_context(mock.patch.object(source, key, value))
        source.read_token.return_value = "fixture"
        source.load_policy.return_value.github_json = contents
        self.old, self.new, self.empty = (self.root / key for key in ("old", "new", "empty"))
        self.empty.mkdir()
        for path in (self.old, self.new):
            (path / ".next/static").mkdir(parents=True)
            (path / "package.json").write_text("{}")
            (path / "server.js").write_text("test")
            (path / ".next/BUILD_ID").write_text(path.name)
            (path / ".next/static/style.css").write_text("body{}")
        self.helper.download.side_effect = lambda a, t, dest: shutil.copyfile(self.root / a["name"], dest)
        self.choose(self.old)

    def choose(self, target):
        def artifact(name, base):
            f = self.root / name
            delta.pack(base, target, f)
            return dict(name=name, id=1, digest=hashlib.sha256(f.read_bytes()).hexdigest(),
                        size_in_bytes=f.stat().st_size)
        self.chosen = dict(full=artifact(target.name + ".full", self.empty), run_id=1,
                           attempt=1, target=fingerprint(target), delta=None, base=None)
        if target == self.new:
            self.chosen.update(delta=artifact("update", self.old), base=fingerprint(self.old))
        self.helper.select_release.return_value = self.chosen

    def test_build_only_bootstrap_then_real_delta(self):
        source.run(self.h.api, SHA, build_only=True)
        self.assertEqual(self.h.api.read_record("current"), self.before)
        self.choose(self.new)
        source.run(self.h.api, SHA)
        self.assertEqual([c.args[0]["name"] for c in self.helper.download.call_args_list],
                         ["old.full", "update"])
        self.assertEqual(fingerprint(self.root / "runtime-cache-v1/tree"), fingerprint(self.new))
        self.assertEqual(self.h.api.read_record("previous"), self.before)
        self.assertEqual(self.h.fetch.call_count, 4)
        self.assertEqual(self.helper.select_release.call_count, 4)
        self.h.download.assert_not_called()

    def test_skip_parent_full_then_reuse_verified_tree(self):
        self.choose(self.new)
        for _ in range(2):
            source.run(self.h.api, SHA, build_only=True)
        self.helper.download.assert_called_once()
        self.assertEqual(self.helper.download.call_args.args[0]["name"], "new.full")

    def test_corrupted_delta_cannot_trigger_full_fallback(self):
        source.run(self.h.api, SHA, build_only=True)
        self.choose(self.new)
        (self.root / "update").write_bytes(b"damaged")
        with self.assertRaisesRegex(source.SourceError, "SOURCE_FETCH_FAILED"):
            source.run(self.h.api, SHA)
        self.assertEqual(self.helper.download.call_count, 2)
        self.assertEqual(fingerprint(self.root / "runtime-cache-v1/tree"), fingerprint(self.old))
        self.assertEqual(self.h.api.read_record("current"), self.before)

    def test_corrupted_cache_and_invalid_switch_stop(self):
        source.run(self.h.api, SHA, build_only=True)
        (self.root / "runtime-cache-v1/tree/server.js").write_bytes(b"changed")
        with self.assertRaises(source.SourceError):
            source.run(self.h.api, SHA)
        self.mode.write_bytes(b"bad")
        with self.assertRaises(source.SourceError):
            source.run(self.h.api, SHA)
        self.h.download.assert_not_called()
        self.assertEqual(self.h.api.read_record("current"), self.before)

    def test_replaced_release_never_ready_or_active(self):
        for swap in ({"attempt": 2}, {"run_id": 2},
                     {"full": dict(self.chosen["full"], id=99)}):
            self.helper.select_release.side_effect = [self.chosen, dict(self.chosen, **swap)]
            with self.assertRaisesRegex(source.SourceError, "SOURCE_FETCH_FAILED"):
                source.run(self.h.api, SHA)
            self.assertFalse((self.root / "runtime-cache-v1").exists())
            self.assertFalse((self.root / "ready" / (SHA + ".json")).exists())
            self.assertEqual(self.h.api.read_record("current"), self.before)

    def test_dispatcher_reports_package_failure_without_leaking_the_url(self):
        # Use the deployed dispatcher's actual error allowlist and the runner's parser.
        api = self.h.api
        logger = fixtures.load("transfer", "ops/transfer-log.py")
        self.helper.download.side_effect = OSError("private-signed-url")
        capture = io.StringIO()
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.dict(sys.modules, {api.__name__: api}))
            stack.enter_context(mock.patch.object(api, "signal"))
            stack.enter_context(mock.patch.object(api, "deployment_lock", contextlib.nullcontext))
            stack.enter_context(mock.patch.object(api, "os")).geteuid.return_value = 0
            path = stack.enter_context(mock.patch.object(api, "Path")).return_value
            path.stat.return_value = mock.Mock(st_uid=0, st_mode=0o600)
            path.is_symlink.return_value = False
            loader = stack.enter_context(mock.patch.object(api, "importlib"))
            loader.util.module_from_spec.return_value = source
            with contextlib.redirect_stdout(capture), self.assertRaises(api.TransferRejected) as rejected:
                api.main(["build-source", SHA])
        self.assertEqual(rejected.exception.code, "SOURCE_FETCH_FAILED")
        self.assertNotIn("private-signed-url", capture.getvalue() + str(rejected.exception))
        report = self.root / "receipt.json"
        stream = capture.getvalue() + f"EKIDEN error code={rejected.exception.code}\n"
        with contextlib.redirect_stdout(capture):
            logger.consume(io.BytesIO(stream.encode()), report, 0, "build-source")
        status = json.loads(report.read_text())
        self.assertEqual(status["error"], "SOURCE_FETCH_FAILED")
        self.assertFalse(status["complete"])
        self.assertIn("runtime package", capture.getvalue())
        self.h.build.assert_not_called()
        self.assertEqual(self.h.api.read_record("current"), self.before)

    def test_source_checks_preserved(self):
        for key in self.files:
            with mock.patch.dict(self.files, {key: b"{}"}), self.assertRaises(source.SourceError):
                source.run(self.h.api, SHA)
        source.read_token.return_value = None
        with self.assertRaises(source.SourceError):
            source.run(self.h.api, SHA)
        self.h.build.assert_not_called()

    def test_private_inputs_rejected(self):
        self.assertEqual(package.runtime_digest(self.old), fingerprint(self.old))
        for name in [".env", "auth.json", "key.pem", ".next/.env.production", "credentials.json"]:
            bad = self.old / name
            bad.write_bytes(b"fixture")
            with self.assertRaises(RuntimeError):
                package.runtime_digest(self.old)
            bad.unlink()


if __name__ == "__main__":
    if sys.argv[1:2] == ["--smoke"]:
        smoke(Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4])
    else:
        unittest.main()
