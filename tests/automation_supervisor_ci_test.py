"""Offline cross-component CI evidence tests. No GitHub writes or production data."""
import copy
from pathlib import Path
import unittest
from unittest.mock import patch

from automation_phase_b_test import accepted_inputs
from supervisor_review import changes_since
from task_decision import build_handoff
import task_handoff
from task_store import digest
from workflow_evidence import REPO, WEB, archived_ci, workflow_ci


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.spec, self.obs = accepted_inputs()
        self.branch = self.spec["branch"]
        self.head = self.obs["git"]["head"]
        self.pr = {"number": 37, "state": "OPEN", "url": f"{WEB}/pull/37", "isDraft": True,
                   "headRefName": self.branch, "headRefOid": self.head, "baseRefName": "main",
                   "isCrossRepository": False, "statusCheckRollup": [{"conclusion": "SUCCESS"}]}

    def raw(self, run_id=1, attempt=1, **changes):
        return dict({"id": run_id, "run_attempt": attempt, "name": "CI", "event": "push",
                     "repository": {"full_name": REPO}, "head_repository": {"full_name": REPO},
                     "html_url": f"{WEB}/actions/runs/{run_id}", "head_branch": self.branch,
                     "head_sha": self.head, "status": "completed", "conclusion": "success",
                     "pull_requests": []}, **changes)

    def snapshot(self, rows, total=None, prs=()):
        def response(root, args):
            if args[0] == "api":
                self.assertIn(f"repos/{REPO}/actions/runs?head_sha={self.head}", args[-1])
                return {"workflow_runs": rows, "total_count": len(rows) if total is None else total}
            return list(prs) if "--head" in args else []
        with patch.object(task_handoff, "gh_json", side_effect=response), \
                patch.object(task_handoff, "git", return_value=(WEB + ".git").encode()):
            return task_handoff.github_snapshot(Path("."), self.spec, self.obs["git"])

    def record(self, remote, sequence=1):
        self.obs["github"] = remote
        handoff = build_handoff(self.spec, self.obs, [])
        handoff["sequence"] = sequence
        return handoff

    def delta(self, previous, following):
        a = self.record(previous)
        b = self.record(following, 2)
        return changes_since([a, b], digest(a))["events"]

    def test_foreign_repository_or_head_branch_or_irrelevant_event_is_silent(self):
        clean = self.snapshot([])
        for fields in ({"head_repository": {"full_name": "fork/repo"}},
                       {"repository": {"full_name": "fork/repo"}}, {"head_branch": "other"},
                       {"head_sha": "c" * 40}, {"event": "schedule"}, {"event": "workflow_dispatch"},
                       {"event": "pull_request_target"}):
            with self.subTest(fields=fields):
                remote = self.snapshot([self.raw(conclusion="failure", **fields)])
                self.assertEqual(remote["workflow_ci"], "none")
                self.assertEqual(self.delta(clean, remote), [])

    def test_distinct_failure_is_retained_and_new_failure_is_notified(self):
        fail = self.raw(1, conclusion="failure")
        success = self.raw(2)
        initial = self.snapshot([fail])
        succeeded_elsewhere = self.snapshot([success, fail])
        self.assertEqual(self.record(succeeded_elsewhere)["status"], "failed")
        self.assertEqual(self.delta(initial, succeeded_elsewhere), [])
        second_failure = self.raw(3, conclusion="failure")
        changed = self.snapshot([second_failure, success, fail])
        event, = self.delta(succeeded_elsewhere, changed)
        self.assertEqual(event["workflow_ci"], "failed")
        self.assertEqual(event["failed_attempts"], [{"run_id": 1, "attempt": 1}, {"run_id": 3, "attempt": 1}])
        self.assertEqual(self.delta(changed, self.snapshot([fail, success, second_failure])), [])

    def test_attempt_retry_pending_failure_and_recovery(self):
        fail = self.raw(conclusion="failure")
        initial = self.snapshot([fail])
        retry = self.raw(attempt=2, status="in_progress", conclusion=None)
        in_progress = self.snapshot([retry, fail])
        self.assertEqual(self.record(in_progress)["status"], "awaiting_review")
        self.assertEqual(self.delta(initial, in_progress)[0]["workflow_ci"], "pending")
        failed_again = self.snapshot([dict(retry, status="completed", conclusion="failure"), fail])
        self.assertEqual(self.delta(initial, failed_again)[0]["failed_attempts"], [{"run_id": 1, "attempt": 2}])
        recovered = self.snapshot([fail, self.raw(attempt=3)])
        self.assertEqual(self.delta(failed_again, recovered)[0]["workflow_ci"], "passed")
        self.assertTrue(self.record(recovered)["technical_complete"])

    def test_unknown_source_event_conclusion_or_attempt_blocks(self):
        for fields in ({"head_repository": None}, {"repository": None}, {"head_sha": None},
                       {"head_branch": None}, {"run_attempt": None}, {"run_attempt": True},
                       {"event": None}, {"event": "unknown-event"}, {"status": "unknown"},
                       {"conclusion": "neutral"}, {"html_url": "https://github.com/fork/repo/actions/runs/1"}):
            with self.subTest(fields=fields):
                snap = self.snapshot([self.raw(**fields)])
                self.assertEqual(snap["workflow_ci"], "unknown")
                self.assertEqual(self.record(snap)["status"], "blocked")

    def test_incomplete_pagination_and_full_legacy_page_are_unknown(self):
        incomplete = self.snapshot([self.raw()], total=3)
        self.assertFalse(incomplete["available"])
        self.assertEqual(self.record(incomplete)["status"], "blocked")
        self.assertEqual(archived_ci(incomplete, self.spec["task_id"], self.branch, self.head),
                         (None, "unknown", ("unknown", ())))
        self.assertEqual(workflow_ci([{}] * 100, self.branch, self.head), "unknown")
        self.assertEqual(self.snapshot([], prs=[self.pr] * 100)["available"], False)

    def test_exact_full_page_keeps_valid_failure(self):
        passed = [self.raw(i) for i in range(1, 101)]
        failed = passed[:-1] + [self.raw(100, conclusion="failure")]
        initial, changed = self.snapshot(passed), self.snapshot(failed)
        self.assertEqual(initial["workflow_ci"], "passed")
        self.assertEqual(self.record(changed)["status"], "failed")
        event, = self.delta(initial, changed)
        self.assertEqual(event["failed_attempts"], [{"run_id": 100, "attempt": 1}])

    def test_full_page_reaches_frozen_relay_projection(self):
        import tempfile
        from automation_phase_c_test import inputs
        from relay_event import project
        from task_store import publish

        self.spec, self.obs = inputs()
        self.branch, self.head = self.spec["branch"], self.obs["git"]["head"]
        for conclusion, expected in (("failure", "failed"), ("success", "passed")):
            with self.subTest(conclusion=conclusion), tempfile.TemporaryDirectory() as folder:
                self.obs["github"] = self.snapshot([self.raw(i) for i in range(1, 100)] +
                                                   [self.raw(100, conclusion=conclusion)])
                root = Path(folder)
                record = publish(root, lambda history: build_handoff(self.spec, self.obs, history))
                self.assertEqual(project(root, record, digest(record))["ci"], expected)
                rows = self.obs["github"]["runs"]
                self.assertEqual(workflow_ci(rows[:-1], self.branch, self.head), "unknown")
                del rows[0]["sourceTotalCount"]
                self.assertEqual(workflow_ci(rows, self.branch, self.head), "unknown")

    def test_exact_pr_membership_is_required(self):
        for links, expected in (([{"number": 37}], "failed"), ([{"number": 38}], "none"),
                                ([], "unknown"), (None, "unknown")):
            with self.subTest(links=links):
                remote = self.snapshot([self.raw(event="pull_request", conclusion="failure", pull_requests=links)],
                                       prs=[self.pr])
                self.assertEqual(remote["workflow_ci"], expected)
        remote = self.snapshot([self.raw(event="pull_request", pull_requests=[{"number": 37}])], prs=[self.pr])
        remote["runs"][0]["taskPullRequest"] = 38
        self.assertEqual(self.record(remote)["status"], "blocked")
        other = dict(self.pr, number=38, url=f"{WEB}/pull/38")
        ambiguous = self.snapshot([self.raw()], prs=[self.pr, other])
        self.assertFalse(ambiguous["available"])
        self.assertEqual(self.record(ambiguous)["status"], "blocked")

    def test_receipts_cannot_be_transplanted_between_tasks_or_scopes(self):
        remote = self.snapshot([self.raw()])
        for fields in ({"task_id": "other-task"}, {"head": "b" * 40}, {"branch": "other"},
                       {"repository": "another/repo"}, {"total_count": 2}):
            with self.subTest(fields=fields):
                changed = copy.deepcopy(remote)
                changed["workflow_scope"].update(fields)
                self.assertEqual(self.record(changed)["status"], "blocked")
        missing = copy.deepcopy(remote)
        del missing["runs"][0]["repository"]
        self.assertEqual(self.record(missing)["status"], "blocked")
        missing_scope = copy.deepcopy(remote)
        del missing_scope["workflow_scope"]
        del missing_scope["workflow_ci"]
        self.assertEqual(self.record(missing_scope)["status"], "blocked")
        forged = self.snapshot([self.raw(conclusion="failure")])
        forged["workflow_ci"] = "passed"
        self.assertEqual(self.record(forged)["status"], "failed")

    def test_legacy_phase_b_snapshots_are_readable_with_unknown_workflow_source(self):
        raw = self.raw()
        legacy = copy.deepcopy(self.obs["github"])
        legacy["runs"] = [dict(databaseId=1, name="CI", url=raw["html_url"], headSha=self.head,
                               headBranch=self.branch, event="push", status="completed", conclusion="success")]
        handoff = self.record(legacy)
        self.assertTrue(handoff["technical_complete"])
        event, = changes_since([handoff], None)["events"]
        self.assertEqual(event["workflow_ci"], "unknown")
        self.assertEqual(event["failed_attempts"], [])

    def test_failed_branch_beats_unknown_pr_and_failed_pr_beats_pending_branch(self):
        unknown_pr = dict(self.pr, statusCheckRollup=[{"conclusion": "NEUTRAL"}])
        branch_failure = self.snapshot([self.raw(conclusion="failure")], prs=[unknown_pr])
        self.assertEqual(self.record(branch_failure)["status"], "failed")
        failed_pr = dict(self.pr, statusCheckRollup=[{"conclusion": "FAILURE"}])
        pr_failure = self.snapshot([self.raw(status="in_progress", conclusion=None)], prs=[failed_pr])
        self.assertEqual(self.record(pr_failure)["status"], "failed")
        pr_failure["pr"]["url"] = "https://github.com/other/repo/pull/37"
        self.assertEqual(self.record(pr_failure)["status"], "blocked")


if __name__ == "__main__":
    unittest.main()
