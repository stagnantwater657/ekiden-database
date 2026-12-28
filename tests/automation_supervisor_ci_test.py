"""Offline cross-component CI evidence tests. No GitHub writes or production data."""
import copy
import json
from pathlib import Path
from subprocess import CompletedProcess, TimeoutExpired
import unittest
from unittest.mock import call, patch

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

    def snapshot(self, rows, total=None, prs=(), jobs=None):
        def response(root, args):
            if args[0] == "api":
                if "/jobs?" in args[-1]:
                    self.assertIsNotNone(jobs, "Unexpected job lookup")
                    self.assertEqual(args, ["api", "--method", "GET",
                                            f"repos/{REPO}/actions/runs/41/attempts/2/jobs?per_page=100"])
                    if isinstance(jobs, ValueError):
                        raise jobs
                    return jobs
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

    def merged_ci(self):
        run = self.raw(41, 2, event="pull_request")
        checks, jobs = [], []
        for job_id, name in ((702, "lint"), (703, "test")):
            url = f"{run['html_url']}/job/{job_id}"
            checks.append({"__typename": "CheckRun", "detailsUrl": url, "name": name, "workflowName": "CI",
                           "status": "COMPLETED", "conclusion": "SUCCESS"})
            jobs.append(dict(id=job_id, run_id=41, run_attempt=2, html_url=url, head_sha=self.head,
                             head_branch=self.branch, workflow_name="CI", name=name,
                             status="completed", conclusion="success"))
        pr = dict(self.pr, headRefName=self.branch, headRefOid=self.head, state="MERGED",
                  isDraft=False, mergedAt="2026-03-20T10:02:03Z", statusCheckRollup=checks)
        return run, pr, {"total_count": len(jobs), "jobs": jobs[::-1]}

    def test_gh_retries_transient_read_failures(self):
        errors = [b'Post "https://api.github.com/graphql": EOF', b"read: connection reset by peer",
                  b"net/http: TLS handshake timeout"]
        errors.extend(f"gh: request failed (HTTP {code})".encode() for code in (408, 500, 502, 503, 504))
        for args in (["pr", "list", "--json", "number"], ["pr", "view", "37", "--json", "number"],
                     ["issue", "view", "42", "--json", "number"],
                     ["api", "--method", "GET", f"repos/{REPO}/actions/runs"]):
            selection = ["--hostname", "github.com"] if args[0] == "api" else ["--repo", REPO]
            cmd = ["gh", *args, *selection]
            success = CompletedProcess(cmd, 0, b'{"number": 37}', b"")
            failures = [CompletedProcess(cmd, 1, b"", err) for err in errors] + [TimeoutExpired(cmd, 25)]
            for failure in failures:
                with self.subTest(args=args, failure=failure), patch.object(task_handoff.time, "sleep") as sleep, \
                        patch.object(task_handoff, "run", side_effect=[failure, success]) as run:
                    self.assertEqual(task_handoff.gh_json(Path("."), args), {"number": 37})
                    self.assertEqual(run.call_args_list, [call(Path("."), cmd, timeout=25)] * 2)
                    sleep.assert_called_once_with(1)

    def test_gh_stops_on_permanent_errors_invalid_json_and_cancellation(self):
        args = ["pr", "list", "--json", "number"]
        errors = [b"API rate limit exceeded", b"permission denied", b"x509: certificate signed by unknown authority",
                  b"gh: retry after 30 seconds (HTTP 503)", b"gh: Retry-After: 30 (HTTP 503)", b"unknown error"]
        errors.extend(f"gh: request failed (HTTP {code})".encode() for code in (401, 403, 404, 422, 429))
        failures = [CompletedProcess(args, 1, b"", err) for err in errors]
        failures.extend([CompletedProcess(args, 0, b"invalid JSON", b"EOF"),
                         CompletedProcess(args, 2, b"", b"EOF"), KeyboardInterrupt()])
        for failure in failures:
            with self.subTest(failure=failure), patch.object(task_handoff.time, "sleep") as sleep, \
                    patch.object(task_handoff, "run", side_effect=[failure]) as run:
                with self.assertRaises(KeyboardInterrupt if isinstance(failure, KeyboardInterrupt) else ValueError):
                    task_handoff.gh_json(Path("."), args)
                run.assert_called_once()
                sleep.assert_not_called()

    def test_gh_rejects_write_commands_before_execution(self):
        for args in (["api", "--method", "POST", f"repos/{REPO}/issues"], ["pr", "merge", "37"],
                     ["api", "--method", "GET", "-XPOST"]):
            with self.subTest(args=args), patch.object(task_handoff, "run") as run, \
                    patch.object(task_handoff.time, "sleep") as sleep:
                with self.assertRaises(ValueError):
                    task_handoff.gh_json(Path("."), args)
                run.assert_not_called()
                sleep.assert_not_called()

    def test_gh_exhausted_timeouts_are_bounded_and_redacted(self):
        args = ["issue", "view", "42", "--json", "number"]
        errors = [TimeoutExpired(args, 25, stderr=b"private-diagnostic") for _ in range(3)]
        with patch.object(task_handoff.time, "sleep") as sleep, \
                patch.object(task_handoff, "run", side_effect=errors) as run:
            with self.assertRaises(ValueError) as raised:
                task_handoff.gh_json(Path("."), args)
            self.assertNotIn("private-diagnostic", str(raised.exception))
            self.assertEqual(run.call_count, 3)
            self.assertEqual(sleep.call_args_list, [call(1), call(2)])

    def test_snapshot_retries_only_the_failed_query_and_keeps_known_failures(self):
        self.spec["target"] = "merged"
        run, pr, jobs = self.merged_ci()
        for query, failures, expected in (("runs", 2, "completed"), ("runs", 3, "blocked"),
                                          ("jobs", 2, "completed"), ("jobs", 3, "failed")):
            rows = [run]
            if expected == "failed":
                rows.append(self.raw(52, 3, conclusion="failure"))
            responses = {"branch": [pr], "open": [], "runs": {"workflow_runs": rows, "total_count": len(rows)},
                         "jobs": jobs}
            calls = []

            def response(root, cmd, timeout):
                self.assertEqual(timeout, 25)
                if cmd[1] == "api":
                    key = "jobs" if "/jobs?" in cmd[4] else "runs"
                else:
                    key = "branch" if "--head" in cmd else "open"
                calls.append(key)
                if key == query and calls.count(key) <= failures:
                    return CompletedProcess(cmd, 1, b"", b"gh: private-diagnostic (HTTP 503)")
                return CompletedProcess(cmd, 0, json.dumps(responses[key]).encode(), b"")

            with self.subTest(query=query, failures=failures), patch.object(task_handoff.time, "sleep") as sleep, \
                    patch.object(task_handoff, "run", side_effect=response), \
                    patch.object(task_handoff, "git", return_value=(WEB + ".git").encode()):
                remote = task_handoff.github_snapshot(Path("."), self.spec, self.obs["git"])
                record = self.record(remote)
                self.assertEqual(record["status"], expected)
                self.assertNotIn("private-diagnostic", json.dumps(record))
                self.assertEqual(sleep.call_args_list, [call(1), call(2)])
                queries = ["branch", "open", "runs"] + ([] if expected == "blocked" else ["jobs"])
                self.assertCountEqual(calls, queries + [query, query])

    def test_merged_pr_recovery_requires_archived_attempt_jobs(self):
        self.spec["target"] = "merged"
        run, pr, jobs = self.merged_ci()
        # Recreate the old receipt without invoking the new job lookup.
        old = self.snapshot([dict(run, pull_requests=[{"number": pr["number"]}])], prs=[pr])
        old["runs"][0]["pullRequests"] = []
        old["workflow_ci"] = "unknown"
        self.assertEqual(self.record(old)["status"], "blocked")

        remote = self.snapshot([run], prs=[pr], jobs=jobs)
        self.assertEqual(remote["runs"][0]["pullRequests"], [])
        self.assertEqual(remote["workflow_ci"], "passed")
        self.assertEqual(archived_ci(remote, self.spec["task_id"], self.branch, self.head),
                         (pr, "passed", ("passed", ())))
        record = self.record(remote)
        self.assertEqual(record["status"], "completed")
        self.assertTrue(record["technical_complete"])
        event, = self.delta(old, remote)
        self.assertEqual((event["status"], event["workflow_ci"], event["failed_attempts"]),
                         ("completed", "passed", []))
        self.assertEqual(self.delta(remote, self.snapshot([run], prs=[pr], jobs=jobs)), [])

        for changes in ({"detailsUrl": f"{WEB}/actions/runs/42/job/703"},
                        {"detailsUrl": f"{WEB}/actions/runs/41/job/704"},
                        {"detailsUrl": jobs["jobs"][0]["html_url"] + "?extra"},
                        {"__typename": "StatusContext"}, {"workflowName": "other"}, {"name": "other"}):
            with self.subTest(changes=changes):
                tampered = copy.deepcopy(remote)
                tampered["pr"]["statusCheckRollup"][1].update(changes)
                self.assertEqual(self.record(tampered)["status"], "blocked")
                observed = self.snapshot([run], prs=[tampered["pr"]], jobs=jobs)
                self.assertEqual(self.record(observed)["status"], "blocked")
        stale = copy.deepcopy(remote)
        stale["runs"][0]["runAttempt"] += 1
        self.assertEqual(self.record(stale)["status"], "blocked")
        self.assertEqual(self.record(dict(old, workflow_ci="passed"))["status"], "blocked")

    def test_merged_pr_job_lookup_never_overrides_source_or_explicit_membership(self):
        run, pr, _ = self.merged_ci()
        for changes in ({"state": "OPEN"}, {"state": "CLOSED"}, {"isDraft": True}, {"mergedAt": None},
                        {"isCrossRepository": True}, {"headRefName": "other"}, {"headRefOid": "c" * 40},
                        {"baseRefName": "release"}):
            with self.subTest(changes=changes):
                remote = self.snapshot([run], prs=[dict(pr, **changes)])
                self.assertEqual(self.record(remote)["status"], "blocked")
        missing = run.copy()
        del missing["pull_requests"]
        for row in (missing, dict(run, pull_requests=None)):
            self.assertEqual(self.record(self.snapshot([row], prs=[pr]))["status"], "blocked")
        other = dict(run, conclusion="failure", pull_requests=[{"number": 38}])
        self.assertEqual(self.snapshot([other], prs=[pr])["workflow_ci"], "none")
        for changes in ({"head_repository": {"full_name": "fork/repo"}}, {"head_branch": "other"},
                        {"head_sha": "c" * 40}, {"event": "pull_request_target"}):
            with self.subTest(changes=changes):
                self.assertEqual(self.snapshot([dict(run, **changes)], prs=[pr])["workflow_ci"], "none")

    def test_merged_pr_requires_unique_head_across_base_branches_and_archive(self):
        run, pr, jobs = self.merged_ci()
        other = dict(pr, number=38, url=f"{WEB}/pull/38", baseRefName="release")
        ambiguous = self.snapshot([run], prs=[pr, other])  # No job lookup allowed.
        self.assertEqual(self.record(ambiguous)["status"], "blocked")

        remote = self.snapshot([run], prs=[pr], jobs=jobs)
        self.assertEqual(self.record(remote)["status"], "completed")
        original, = remote["branch_prs"]
        different = dict(original, number=other["number"], url=other["url"])
        for rows in ([], [different], [original, different]):
            with self.subTest(branch_prs=rows):
                self.assertEqual(self.record(dict(remote, branch_prs=rows))["status"], "blocked")

    def test_merged_pr_job_lookup_error_does_not_hide_push_failure(self):
        run, pr, _ = self.merged_ci()
        unknown = self.snapshot([run], prs=[pr], jobs=ValueError("Jobs unavailable"))
        self.assertEqual(self.record(unknown)["status"], "blocked")
        push = self.raw(52, 3, conclusion="failure")
        failed = self.snapshot([run, push], prs=[pr], jobs=ValueError("Jobs unavailable"))
        self.assertEqual(self.record(failed)["status"], "failed")
        event, = self.delta(unknown, failed)
        self.assertEqual(event["workflow_ci"], "failed")
        self.assertEqual(event["failed_attempts"], [{"run_id": 52, "attempt": 3}])

    def test_merged_pr_requires_complete_consistent_attempt_jobs(self):
        run, pr, jobs = self.merged_ci()
        first, second = jobs["jobs"]
        for changes in ({"id": 704}, {"run_id": 42}, {"run_attempt": 1}, {"head_sha": "c" * 40},
                        {"head_branch": "other"}, {"workflow_name": "other"}, {"name": "other"},
                        {"html_url": first["html_url"]}, {"status": "queued"}, {"conclusion": "failure"}):
            with self.subTest(changes=changes):
                response = dict(jobs, jobs=[first, dict(second, **changes)])
                remote = self.snapshot([run], prs=[pr], jobs=response)
                self.assertEqual(self.record(remote)["status"], "blocked")
        for response in (dict(jobs, total_count=3), dict(jobs, jobs=[first, first]),
                         dict(total_count=1, jobs=[first]), dict(total_count=0, jobs=[])):
            with self.subTest(response=response):
                self.assertEqual(self.record(self.snapshot([run], prs=[pr], jobs=response))["status"], "blocked")

    def test_merged_pr_failure_retains_attempt_despite_successful_push(self):
        run, pr, jobs = self.merged_ci()
        passed = self.snapshot([run], prs=[pr], jobs=jobs)
        run, pr, jobs = self.merged_ci()
        run["conclusion"] = jobs["jobs"][0]["conclusion"] = "failure"
        pr["statusCheckRollup"][1]["conclusion"] = "FAILURE"
        failed = self.snapshot([self.raw(), run], prs=[pr], jobs=jobs)
        self.assertEqual(self.record(failed)["status"], "failed")
        event, = self.delta(passed, failed)
        self.assertEqual(event["workflow_ci"], "failed")
        self.assertEqual(event["failed_attempts"], [{"run_id": 41, "attempt": 2}])

    def test_merged_pr_relay_agrees_with_archived_workflow(self):
        import tempfile
        from automation_phase_c_test import inputs
        from relay_event import project
        from task_store import publish

        self.spec, self.obs = inputs()
        self.branch, self.head = self.spec["branch"], self.obs["git"]["head"]
        run, pr, jobs = self.merged_ci()
        self.obs["github"] = self.snapshot([run], prs=[pr], jobs=jobs)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            record = publish(root, lambda history: build_handoff(self.spec, self.obs, history))
            _, _, (state, _) = archived_ci(record["github_status"], self.spec["task_id"], self.branch, self.head)
            self.assertEqual(state, "passed")
            self.assertEqual(project(root, record, digest(record))["ci"], state)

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
