"""Offline checks for Ekiden's release evidence. Never call GitHub or touch a real log."""
from copy import deepcopy
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "ops"))
import release_history as history


SHA = "a" * 40
T = "2026-12-28T01:02:"
OK = {"status": "completed", "conclusion": "success"}
STEP = dict(OK, name=history.WORKFLOWS[history.SOURCE][2], started_at=T+"11Z", completed_at=T+"49Z")
JOB = dict(OK, id=123, run_id=1, head_branch="main", head_sha=SHA, name="deploy-source", run_attempt=1,
           started_at=T+"10Z", completed_at=T+"50Z", steps=[dict(OK, name=history.MAIN_CHECK), STEP])
RUN = dict(OK, id=1, run_number=1, head_sha=SHA, head_branch="main", run_attempt=1,
           workflow_id=history.WORKFLOWS[history.SOURCE][0], event="workflow_dispatch",
           path=".github/workflows/deploy-source.yml", created_at=T+"01Z", updated_at=T+"51Z",
           repository={"full_name": history.REPO}, head_repository={"full_name": history.REPO})
BUILD = f"{T}12.01Z   BUILD_ONLY: false\n{T}15.01Z Server stage: source_build_complete\n"
HEALTH = f"{T}16.01Z Server stage: source_health_check\n"
DONE = f"{T}27.01Z Server stage: source_complete\n"
LOG = BUILD + HEALTH + DONE


class ReleaseHistoryTests(unittest.TestCase):
    def setUp(self):
        guard = patch.object(history.subprocess, "run", side_effect=AssertionError("Offline only"))
        guard.start()
        self.addCleanup(guard.stop)

    def collect(self, runs, jobs, logs, after=None):
        first = [(history.SOURCE, run) for run in runs]
        with patch.object(history, "snapshot", side_effect=[first, first if after is None else after]), \
             patch.object(history, "pages", return_value=jobs), \
             patch.object(history, "read_job", side_effect=logs):
            return history.collect()

    def test_same_sha_and_repeated_attempts_count_in_completion_order(self):
        report = self.collect([dict(RUN, run_attempt=2)], [dict(JOB, id=124, run_attempt=2), JOB],
                              [LOG, LOG.replace("27.01", "39.01")])
        self.assertTrue(report["complete"])
        self.assertEqual(report["since"], T+"01Z")
        self.assertEqual(report["successes"], [
            {"sha": SHA, "run_id": 1, "workflow": "deploy-source.yml",
             "started_at": T+"10Z", "at": T+s+"Z"} for s in ("39", "27")])

    def test_same_commit_from_archive_and_source_keeps_workflow_origin(self):
        workflow_id, job_name, step_name = history.WORKFLOWS["deploy.yml"]
        archive = dict(RUN, id=2, workflow_id=workflow_id, path=".github/workflows/deploy.yml")
        archive_job = dict(JOB, id=124, run_id=2, name=job_name, steps=[dict(STEP, name=step_name)])
        archive_log = (BUILD.replace("BUILD_ONLY", "UPLOAD_ONLY").replace("source_build", "upload")
                       + DONE.replace("source", "deploy").replace("27.01", "32.01"))
        runs = [(history.SOURCE, RUN), ("deploy.yml", archive)]
        with patch.object(history, "snapshot", return_value=runs), \
             patch.object(history, "pages", side_effect=lambda path, _: [JOB if "/1/" in path else archive_job]), \
             patch.object(history, "read_job", side_effect=lambda n, *_: LOG if n == 1 else archive_log):
            report = history.collect()
        self.assertTrue(report["complete"])
        self.assertEqual([(e["sha"], e["run_id"], e["workflow"]) for e in report["successes"]],
                         [(SHA, 2, "deploy.yml"), (SHA, 1, "deploy-source.yml")])

    def test_explicit_build_and_upload_only_are_no_release(self):
        report = self.collect([RUN], [JOB], [BUILD.replace("false", "true")])
        self.assertEqual(report["successes"], [])
        self.assertEqual(report["uncertain"], [])
        self.assertTrue(report["complete"])
        archive = BUILD.replace("BUILD_ONLY", "UPLOAD_ONLY").replace("source_build", "upload")
        self.assertIsNone(history.receipt("deploy.yml", STEP, archive.replace("false", "true")))
        self.assertEqual(history.receipt("deploy.yml", STEP, archive+DONE.replace("source", "deploy")), T+"27Z")

    def test_missing_previous_attempt_retains_later_proof_and_uncertainty(self):
        report = self.collect([dict(RUN, run_attempt=2)], [JOB, dict(JOB, id=124, run_attempt=2)],
                              [OSError("offline"), LOG])
        self.assertFalse(report["complete"])
        self.assertEqual(report["uncertain"], [SHA])
        self.assertEqual(len(report["successes"]), 1)

    def test_missing_conflicting_wrong_step_and_forged_lines_are_uncertain(self):
        for log in (OSError("private"), BUILD, BUILD+DONE, BUILD+DONE+HEALTH,
                    LOG.replace("false", "true"), LOG.replace("27.01", "58.01"),
                    LOG.replace("Server stage:", "echo Server stage:"), LOG+DONE,
                    LOG.replace("source_health_check", "incomplete")):
            with self.subTest(log=type(log).__name__):
                report = self.collect([RUN], [JOB], [log])
                self.assertFalse(report["complete"])
                self.assertEqual(report["successes"], [])
                self.assertEqual(report["uncertain"], [SHA])
                self.assertEqual(report["since"], T+"51Z")
                self.assertNotIn("private", json.dumps(report))

    def test_wrong_run_job_or_missing_main_check_cannot_succeed(self):
        for changes in ({"path": ".github/workflows/other.yml"}, {"head_branch": "topic"},
                        {"event": "push"}, {"head_repository": {"full_name": "other/other"}},
                        {"workflow_id": 20}, {"conclusion": "failure"}):
            self.assertEqual(self.collect([dict(RUN, **changes)], [JOB], [LOG])["uncertain"], [SHA])
        for changes in ({"head_sha": "b"*40}, {"run_id": 2}, {"steps": [STEP]}, {"run_attempt": 2}):
            self.assertEqual(self.collect([RUN], [dict(JOB, **changes)], [LOG])["uncertain"], [SHA])

    def test_old_gap_preserves_recent_window_but_new_or_live_runs_block_it(self):
        result = self.collect([dict(RUN, run_number=3)], [JOB], [LOG])
        self.assertFalse(result["complete"])
        self.assertEqual(result["since"], T+"01Z")
        self.assertEqual(len(result["successes"]), 1)
        self.assertIsNone(self.collect([RUN], [JOB], [LOG], after=[])["since"])
        self.assertIsNone(self.collect([dict(RUN, status="in_progress")], [JOB], [LOG])["since"])

    def test_failure_at_deployment_step_not_counted(self):
        job = deepcopy(JOB)
        job["conclusion"] = job["steps"][1]["conclusion"] = "failure"
        self.assertEqual(self.collect([dict(RUN, conclusion="failure")], [job], [])["successes"], [])

    def test_only_exact_archive_job_is_read_and_output_is_minimal(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("0_deploy-source.txt", LOG+"unrelated private text")
            archive.writestr("other.txt", DONE)
        def get(path):
            if path.endswith("/logs"):
                self.assertEqual(path, "runs/1/attempts/1/logs")
                return buffer.getvalue()
            if "jobs?" in path:
                return json.dumps({"total_count": 1, "jobs": [JOB]})
            runs = [RUN] if history.SOURCE in path else []
            return json.dumps({"total_count": len(runs), "workflow_runs": runs})
        with patch.object(history, "get", side_effect=get):
            result = history.collect()
        self.assertTrue(result["complete"])
        self.assertEqual(set(result), {"repo", "complete", "since", "successes", "uncertain"})
        self.assertNotIn("private", json.dumps(result))
        self.assertEqual(result["successes"][0]["sha"], SHA)

    def test_partial_duplicate_or_unavailable_pages_do_not_certify_coverage(self):
        for response in (OSError("offline"), '{"total_count":2,"workflow_runs":[]}',
                         '{"total_count":2,"workflow_runs":[{"id":1},{"id":1}]}'):
            with patch.object(history, "get", side_effect=[response]):
                result = history.collect()
            self.assertFalse(result["complete"])
            self.assertIsNone(result["since"])


if __name__ == "__main__":
    unittest.main()
