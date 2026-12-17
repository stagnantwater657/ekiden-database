"""Offline release admission and segmented artifact download tests."""
import hashlib
import importlib.util
import io
from pathlib import Path
import tempfile
import unittest
from unittest import mock
import zipfile


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("runtime_artifact", ROOT / "ops/runtime_artifact.py")
runtime = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runtime)

REPO = "stagnantwater657/ekiden-database"
API = f"/repos/{REPO}"
SHA = "a" * 40
NODE, DOCKERFILE, BASE, TARGET = (c * 64 for c in "1234")
RUN = dict(id=37, run_attempt=2, event="push", head_sha=SHA, head_branch="main",
           path=".github/workflows/ci.yml", repository={"full_name": REPO},
           head_repository={"full_name": REPO}, status="completed", conclusion="success")
JOBS = ("check", "Docker 29.1.3 containerd archive compatibility", "COS benchmark offline SDK tests",
        "Source deployment policy and resource limits", "Verified runtime packages")
FULL = f"ekiden-full-37-2-{NODE}-{DOCKERFILE}-{TARGET}"
DELTA = f"ekiden-delta-37-2-{BASE}-{TARGET}"


def artifact(name=FULL, ident=51, data=b"fixture"):
    return dict(name=name, id=ident, expired=False, size_in_bytes=len(data),
                digest="sha256:" + hashlib.sha256(data).hexdigest(),
                workflow_run=dict(id=37, head_sha=SHA, head_branch="main",
                                  repository_id=8, head_repository_id=8))


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.head = SHA
        self.runs = [RUN]
        self.jobs = [dict(name=name, run_id=37, run_attempt=2, head_sha=SHA, status="completed",
                          conclusion="success") for name in JOBS]
        self.full, self.delta = artifact(), artifact(DELTA, 52)
        self.artifacts = [self.full, self.delta]
        self.requests = []

    def github(self, path):
        self.requests.append(path)
        return {
            f"{API}/branches/main": {"commit": {"sha": self.head}},
            f"{API}/actions/workflows/ci.yml/runs?event=push&head_sha={SHA}&per_page=100":
                dict(total_count=len(self.runs), workflow_runs=self.runs),
            f"{API}/actions/runs/37/jobs?filter=latest&per_page=100":
                dict(total_count=len(self.jobs), jobs=self.jobs),
            f"{API}/actions/runs/37/artifacts?per_page=100":
                dict(total_count=len(self.artifacts), artifacts=self.artifacts),
        }[path]

    def release(self):
        return runtime.select_release(SHA, self.github, NODE, DOCKERFILE)

    def test_current_run_attempt_and_optional_delta(self):
        self.artifacts.append(artifact(FULL.replace("-37-2-", "-37-1-"), 50))
        self.assertEqual(self.release(), dict(full=self.full, delta=self.delta, base=BASE,
                                              target=TARGET, run_id=37, attempt=2))
        self.assertEqual(len(self.requests), 4)
        self.artifacts = [self.full]
        self.assertIsNone(self.release()["delta"])

    def test_parent_may_be_missing_or_no_longer_main(self):
        self.head = "b" * 40
        self.assertEqual(runtime.select_parent(SHA, self.github)["full"], self.full)
        self.assertNotIn(f"{API}/branches/main", self.requests)
        self.artifacts = [self.full, dict(self.delta, expired=True)]
        self.assertEqual(runtime.select_parent(SHA, self.github)["full"], self.full)
        for runs, artifacts in (([RUN], []), ([], [self.full]),
                                ([RUN], [dict(self.full, expired=True)]),
                                ([RUN, dict(RUN, id=38, conclusion="failure")], [self.full])):
            with self.subTest(runs=runs, artifacts=artifacts):
                self.runs, self.artifacts = runs, artifacts
                self.assertIsNone(runtime.select_parent(SHA, self.github))

    def test_rejects_moved_head_untrusted_runs_and_latest_failure(self):
        for change in (dict(repository={"full_name": "other/repo"}),
                       dict(head_repository={"full_name": "other/repo"}),
                       dict(head_branch="dev"), dict(head_sha="b" * 40),
                       dict(path=".github/workflows/other.yml"), dict(event="pull_request")):
            with self.subTest(change=change), self.assertRaises(runtime.ArtifactError):
                self.runs = [dict(RUN, **change)]
                self.release()
        self.runs = [RUN, dict(RUN, id=38, conclusion="failure")]
        with self.assertRaises(runtime.ArtifactError):
            self.release()
        self.runs = [RUN]
        self.head = "b" * 40
        with self.assertRaises(runtime.ArtifactError):
            self.release()

    def test_requires_successful_jobs_from_same_attempt(self):
        required = self.jobs
        for index, job in enumerate(required):
            with self.subTest(missing=job["name"]), self.assertRaises(runtime.ArtifactError):
                self.jobs = required[:index] + required[index + 1:]
                self.release()
            for change in (dict(run_attempt=1), dict(run_id=36), dict(head_sha="b" * 40),
                           dict(conclusion="failure")):
                with self.subTest(job=job["name"], change=change), self.assertRaises(runtime.ArtifactError):
                    self.jobs = required.copy()
                    self.jobs[index] = dict(job, **change)
                    self.release()

    def test_requires_explicit_run_job_and_artifact_identity(self):
        def check_missing(label, record, *fields):
            for key in fields:
                with self.subTest(record=label, missing=key), mock.patch.dict(record):
                    del record[key]
                    with self.assertRaises(runtime.ArtifactError):
                        self.release()
                    with self.assertRaises(runtime.ArtifactError):
                        runtime.select_parent(SHA, self.github)

        self.runs = [dict(RUN, head_repository={"full_name": REPO})]
        check_missing("run", self.runs[0], "head_repository")
        check_missing("run.head_repository", self.runs[0]["head_repository"], "full_name")
        for job in self.jobs:
            check_missing(job["name"], job, "run_id", "head_sha", "run_attempt")
        for item in self.artifacts:
            check_missing(item["id"], item, "workflow_run")
            check_missing(item["id"], item["workflow_run"], "id", "head_sha", "head_branch",
                          "repository_id", "head_repository_id")

    def test_matching_repository_ids_must_be_positive_integers(self):
        self.artifacts = [self.full]
        for ident in (None, 0, -1, True, "8"):
            with self.subTest(ident=ident), self.assertRaises(runtime.ArtifactError):
                self.full["workflow_run"].update(repository_id=ident, head_repository_id=ident)
                self.release()

    def test_partial_api_pages_cannot_prove_approval(self):
        for key in ("workflow_runs", "jobs", "artifacts"):
            def incomplete(path):
                data = self.github(path)
                if key in data:
                    data["total_count"] += 1
                return data

            with self.subTest(key=key), self.assertRaises(runtime.ArtifactError):
                runtime.select_release(SHA, incomplete, NODE, DOCKERFILE)

    def test_rejects_wrong_expired_oversized_or_ambiguous_artifacts(self):
        origin = self.full["workflow_run"]
        for change in (dict(expired=True), dict(digest="sha256:invalid"), dict(id=-1),
                       dict(size_in_bytes=64 * 1024**2 + 1), dict(workflow_run=dict(origin, id=36)),
                       dict(workflow_run=dict(origin, head_sha="b" * 40)),
                       dict(workflow_run=dict(origin, head_branch="dev")),
                       dict(workflow_run=dict(origin, repository_id=8, head_repository_id=9)),
                       dict(workflow_run=dict(origin, repository_id=1, head_repository_id=True)),
                       dict(name=FULL.replace(NODE, BASE)), dict(name=FULL.replace(DOCKERFILE, BASE)),
                       dict(name=FULL.replace("-37-2-", "-37-3-"))):
            with self.subTest(change=change), self.assertRaises(runtime.ArtifactError):
                self.artifacts = [dict(self.full, **change)]
                self.release()
        for other in (artifact(ident=53), dict(self.delta, expired=True),
                      dict(self.delta, workflow_run=dict(origin, repository_id=9, head_repository_id=9)),
                      artifact(DELTA.replace(TARGET, BASE), 53)):
            with self.subTest(other=other), self.assertRaises(runtime.ArtifactError):
                self.artifacts = [self.full, other]
                self.release()
        self.artifacts = [self.full, self.delta, artifact(DELTA, 53)]
        with self.assertRaises(runtime.ArtifactError):
            self.release()


HOST = "testaccount1.blob.core.windows.net"
PATH = "/artifacts/data?sig=signature-secret"
TOKEN = "github-token-secret"
PAYLOAD = bytes(range(113))


def package(*names):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        for name in names:
            archive.writestr(name, PAYLOAD)
    return data.getvalue()


def response(status, headers, body=b""):
    result = mock.Mock(status=status, read1=io.BytesIO(body).read1)
    result.getheaders.return_value = headers
    return result


class DownloadTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.target = self.root / "dest/runtime.tgz"
        self.target.parent.mkdir()
        self.data = package("runtime.tgz")
        self.location = f"https://{HOST}{PATH}"
        self.status = 302
        self.fault = None
        self.requests = []
        https = mock.patch("http.client.HTTPSConnection", side_effect=self.connect)
        https.start()
        self.addCleanup(https.stop)

    def connect(self, host, *args, **kwargs):
        conn = mock.Mock()

        def reply():
            (method, path), options = conn.request.call_args
            headers = {k.lower(): v for k, v in options["headers"].items()}
            self.requests.append((host, method, path, headers))
            if host == "api.github.com":
                return response(self.status, [("Location", self.location)])
            if host != HOST:
                raise AssertionError("Unexpected download host")
            low, high = map(int, headers["range"].removeprefix("bytes=").split("-"))
            body = self.data[low:high + 1]
            size = len(self.data)
            fields = [("Content-Length", str(len(body))), ("Content-Range", f"bytes {low}-{high}/{size}")]
            if self.fault == "wrong range":
                fields[-1] = ("Content-Range", f"bytes {low}-{high}/{size + 1}")
            if self.fault == "duplicate length":
                fields.append(fields[0])
            if self.fault == "short read":
                body = body[:-1]
            if self.fault == "extra bytes":
                body += b"x"
            if self.fault == "encoding":
                fields.append(("Content-Encoding", "gzip"))
            if self.fault == "redirect":
                return response(302, [("Location", "https://other.invalid/file")])
            if self.fault == "timeout":
                raise TimeoutError(self.location)
            return response(200 if self.fault == "ignored range" else 206, fields, body)

        conn.getresponse.side_effect = reply
        return conn

    def download(self, **changes):
        item = dict(artifact(data=self.data), **changes)
        return runtime.download(item, TOKEN, self.target)

    def reject(self, **changes):
        self.requests.clear()
        with self.assertRaises(runtime.ArtifactError) as caught:
            self.download(**changes)
        self.assertEqual(caught.exception.code, "RUNTIME_DOWNLOAD_FAILED")
        self.assertNotIn(TOKEN, str(caught.exception))
        self.assertNotIn("signature-secret", str(caught.exception))
        self.assertEqual(list(self.root.rglob("*")), [self.target.parent])

    def test_four_ranges_in_order_and_credentials_only_at_github(self):
        self.assertEqual(self.download(), self.target)
        self.assertEqual(self.target.read_bytes(), PAYLOAD)
        self.assertEqual(list(self.target.parent.iterdir()), [self.target])
        first, *parts = self.requests
        self.assertEqual(first[:3], ("api.github.com", "GET", f"{API}/actions/artifacts/51/zip"))
        self.assertEqual(first[3]["authorization"], f"Bearer {TOKEN}")
        self.assertNotIn(TOKEN, repr(parts))
        size = len(self.data)
        self.assertCountEqual([part[3]["range"] for part in parts],
                              [f"bytes={size*i//4}-{size*(i+1)//4-1}" for i in range(4)])
        for host, method, path, headers in parts:
            self.assertEqual((host, method, path), (HOST, "GET", PATH))
            self.assertNotIn("authorization", headers)

    def test_no_following_unauthorized_or_untrusted_redirects(self):
        for location in ("https://other.invalid/data", f"http://{HOST}{PATH}",
                         f"https://{HOST}.invalid{PATH}", f"https://user@{HOST}{PATH}",
                         f"https://{HOST}:8443{PATH}"):
            with self.subTest(location=location):
                self.location = location
                self.reject()
                self.assertEqual(len(self.requests), 1)
        self.location = f"https://{HOST}{PATH}"
        for self.status in (401, 403, 404):
            with self.subTest(status=self.status):
                self.reject()
                self.assertEqual(len(self.requests), 1)

    def test_invalid_metadata_is_rejected_before_network(self):
        for change in (dict(id="../51"), dict(size_in_bytes=2**40), dict(digest="invalid")):
            with self.subTest(change=change):
                self.reject(**change)
                self.assertFalse(self.requests)

    def test_corrupt_ranges_and_download_digest_leave_no_files(self):
        self.reject(digest="sha256:" + "0" * 64)
        self.assertEqual(len(self.requests), 5)
        for self.fault in ("ignored range", "wrong range", "duplicate length", "short read", "extra bytes",
                           "encoding", "redirect", "timeout"):
            with self.subTest(fault=self.fault):
                self.reject()
                self.assertGreater(len(self.requests), 1)
                self.assertNotIn(TOKEN, repr(self.requests[1:]))

    def test_bad_zip_and_wrong_or_extra_members_even_with_matching_digest(self):
        link = zipfile.ZipInfo("runtime.tgz")
        link.create_system = 3
        link.external_attr = 0o120777 << 16
        for names in ((), ("../escape",), ("runtime.tgz", "extra"), (link,)):
            with self.subTest(names=names):
                self.data = package(*names) if names else b"not a zip"
                self.reject()
                self.assertEqual(len(self.requests), 5)

    def test_limit_also_applies_after_decompression(self):
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("runtime.tgz", b"x" * 1025)
        self.data = data.getvalue()
        with mock.patch.object(runtime, "LIMIT", 1024):
            self.reject()
            self.assertEqual(len(self.requests), 5)

    def test_existing_output_survives(self):
        self.target.write_bytes(b"existing")
        with self.assertRaises(runtime.ArtifactError):
            self.download()
        self.assertEqual(self.target.read_bytes(), b"existing")


if __name__ == "__main__":
    unittest.main()
