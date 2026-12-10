"""Supervisor review of synthetic, independently persisted Phase B handoffs."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from automation_phase_b_test import accepted_inputs, build_handoff, publish
from supervisor_review import changes_since
import task_handoff
from task_handoff import private_directory
from task_decision import validate_spec
from task_store import digest

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts/automation/supervisor_review.py"


class SupervisorTests(unittest.TestCase):
    def setUp(self):
        self.spec, self.obs = accepted_inputs()
        self.record = build_handoff(self.spec, self.obs, [])
        self.record["sequence"] = 1

    def updated(self):
        newer = copy.deepcopy(self.record)
        newer["sequence"] += 1
        return newer

    def delta(self, newer):
        return changes_since([self.record, newer], digest(self.record))["events"]

    def test_supervisor_is_read_only_in_task_assignment(self):
        self.spec["agents"][0]["role"] = "project_supervisor"
        with self.assertRaisesRegex(ValueError, "read-only"):
            validate_spec(self.spec)

    def test_empty_scope_is_accepted_without_substituting_for_auditor(self):
        self.spec["agents"][1]["role"] = "project_supervisor"
        validate_spec(self.spec)
        self.assertFalse(build_handoff(self.spec, self.obs, [])["technical_complete"])

    def test_first_delivery_and_private_proposal(self):
        result = changes_since([self.record], None)
        self.assertEqual(len(result["events"]), 1)
        self.assertTrue(result["events"][0]["proposal_pending_approval"])
        self.assertNotIn(self.record["generated_prompt"], json.dumps(result, ensure_ascii=False))

    def test_repeated_observation_and_unrelated_ci_are_silent(self):
        newer = self.updated()
        newer["updated_at"] = "2026-12-10T10:00:00Z"
        newer["test_results"][0]["output"] = "elapsed time 15ms"
        newer["github_status"]["runs"] = [{"headBranch":"other", "headSha":"old"}]
        self.assertEqual(self.delta(newer), [])

    def test_changed_delivery_requires_review(self):
        newer = self.updated()
        newer["evidence"]["git"]["fingerprint"] = "9" * 64
        self.assertEqual(self.delta(newer)[0]["changed"], ["delivery"])

    def test_identical_workflow_rerun_is_silent_but_recovery_is_visible(self):
        repo = task_handoff.REPO
        run = dict(name="CI", headBranch=self.record["branch"], headSha=self.record["current_sha"],
                   status="completed", conclusion="failure", databaseId=10, runAttempt=1,
                   event="push", headRepository=repo, url=f"https://github.com/{repo}/actions/runs/10")
        self.record["github_status"].update(runs=[run], workflow_ci="failed")
        newer = self.updated()
        self.assertEqual(self.delta(newer), [])
        newer["github_status"]["runs"][0].update(runAttempt=2, conclusion="success")
        newer["github_status"]["workflow_ci"] = "passed"
        self.assertEqual(self.delta(newer)[0]["changed"], ["github"])

    def test_blocker_and_resolution(self):
        blocked = self.updated()
        blocked.update(status="blocked", reason="missing history", technical_complete=False,
                       next_task=None, generated_prompt=None)
        self.assertEqual(self.delta(blocked)[0]["status"], "blocked")
        resolved = copy.deepcopy(self.record)
        resolved["sequence"] = 3
        result = changes_since([self.record, blocked, resolved], digest(blocked))
        self.assertEqual(result["events"][0]["status"], self.record["status"])

    def test_unrelated_task_does_not_reset_checkpoint(self):
        other = self.updated()
        other["task_id"] = "other-task"
        newer = self.updated()
        newer["sequence"] = 3
        self.assertEqual(changes_since([self.record, other, newer], digest(other))["events"], [])

    def test_resuming_from_a_blocker_is_a_material_event(self):
        self.record.update(status="blocked", technical_complete=False, next_task=None, generated_prompt=None)
        newer = self.updated()
        newer["status"] = "running"
        self.assertEqual(self.delta(newer)[0]["status"], "running")

    def test_ci_and_permission_changes_are_observable(self):
        newer = self.updated()
        newer["github_status"]["ci"] = "failed"
        newer["authorization"]["granted"] = False
        self.assertEqual(self.delta(newer)[0]["changed"], ["authorization", "github"])

    def test_running_ci_regression_is_not_lost_after_acknowledgement(self):
        self.record.update(status="running", technical_complete=False, next_task=None, generated_prompt=None)
        self.record["github_status"]["ci"] = "passed"
        newer = self.updated()
        newer["github_status"]["ci"] = "failed"
        self.assertEqual(self.delta(newer)[0]["changed"], ["github"])
        self.assertEqual(changes_since([self.record, newer], digest(newer))["events"], [])

    def test_cold_process_and_divergent_or_missing_archive(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            def run(*args):
                return subprocess.run([sys.executable, "-B", str(CLI), "--archive", directory, *args],
                                      capture_output=True, text=True)
            self.assertNotEqual(run("--initial").returncode, 0)
            publish(folder, lambda history: build_handoff(self.spec, self.obs, history))
            first = run("--initial")
            self.assertEqual(first.returncode, 0, first.stderr)
            receipt = json.loads(first.stdout)
            self.assertEqual(len(receipt["events"]), 1)
            next_process = run("--after", receipt["cursor"])
            self.assertEqual(next_process.returncode, 0, next_process.stderr)
            self.assertEqual(json.loads(next_process.stdout)["events"], [])
            self.assertNotEqual(run("--after", "1" * 64).returncode, 0)
            entry, = (folder / "history").glob("*.json")
            corrupt = json.loads(entry.read_bytes())
            corrupt["task_id"] = "private sentinel!"
            entry.write_text(json.dumps(corrupt), encoding="utf-8")
            failed = run("--after", receipt["cursor"])
            self.assertNotEqual(failed.returncode, 0)
            self.assertNotIn("private sentinel", failed.stderr + failed.stdout)

    def test_private_location_requires_existing_directory_outside_worktrees(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory).resolve()
            self.assertEqual(private_directory(folder), folder)
            with self.assertRaises(ValueError):
                private_directory(folder / "missing")
            (folder / ".git").touch()
            with self.assertRaises(ValueError):
                private_directory(folder)

    def test_malformed_archived_evidence_has_safe_diagnostic(self):
        with tempfile.TemporaryDirectory() as directory:
            row = build_handoff(self.spec, self.obs, [])
            row["github_status"] = "private sentinel"
            publish(Path(directory), lambda history: row)
            result = subprocess.run([sys.executable, "-B", str(CLI), "--archive", directory, "--initial"],
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Review unavailable", result.stderr)
            self.assertNotIn(directory, result.stderr)
            self.assertNotIn("private sentinel", result.stderr)

    def test_private_finish_then_show_preserves_public_archive(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            checkout = root / "repo"
            public = checkout / "docs/automation"
            public.mkdir(parents=True)
            (checkout / ".git").mkdir()
            sentinel = public / "existing"
            sentinel.write_bytes(b"original")
            private = root / "private"
            private.mkdir()
            candidate = self.spec["candidates"][0]["id"]
            raw = "待用户批准的隔离草案\n".encode("utf-8")
            (private / (candidate + ".md")).write_bytes(raw)
            self.spec["supervisor_draft"] = {"id": candidate, "sha256": hashlib.sha256(raw).hexdigest()}
            (private / "task.json").write_text(json.dumps(self.spec), encoding="utf-8")
            with patch.object(task_handoff, "git", return_value=str(checkout).encode()), \
                    patch.object(task_handoff, "observation", return_value=self.obs), \
                    patch.object(task_handoff, "git_snapshot", return_value=self.obs["git"]), \
                    patch("builtins.print") as shown:
                for action in ("finish", "show"):
                    with patch.object(sys, "argv", ["handoff", action, "--private-dir", str(private), "--json"]):
                        task_handoff.main()
                    self.assertEqual(json.loads(shown.call_args.args[0])["task_id"], self.spec["task_id"])
            self.assertEqual((private / "outbox" / (self.spec["task_id"] + ".md")).read_bytes(), raw)
            self.assertEqual(list(public.iterdir()), [sentinel])
            self.assertEqual(sentinel.read_bytes(), b"original")

    def test_wrong_draft_digest_or_candidate_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory).resolve()
            binding = {"id": self.record["next_task"]["id"], "sha256": "0" * 64}
            self.spec["supervisor_draft"] = binding
            (folder / (binding["id"] + ".md")).write_bytes(b"altered draft")
            with self.assertRaisesRegex(ValueError, "digest"):
                task_handoff.attach_supervisor_draft(self.record, self.spec, folder)
            binding["id"] = "another-candidate"
            with self.assertRaisesRegex(ValueError, "selected candidate"):
                task_handoff.attach_supervisor_draft(self.record, self.spec, folder)


if __name__ == "__main__":
    unittest.main(verbosity=2)
