"""Offline acceptance tests for Phase B. All writable repositories are temporary."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


MODULES = Path(__file__).resolve().parents[1] / "scripts" / "automation"
sys.path.insert(0, str(MODULES))
from task_decision import build_handoff
from task_handoff import REPO, SOURCE_FILES, git_snapshot, github_snapshot, observation, read_turn
from task_store import publish, restore


def accepted_inputs():
    """A synthetic task with independent attestations for the same delivered bytes."""
    fp = "a" * 64
    requirement = "人工审阅本轮交接报告"
    context = "测试项目计划\n在人工审阅后决定是否授权下一步。"
    spec = {
        "phase": "fixture-phase", "task_id": "current-task", "task_title": "交接报告",
        "baseline_sha": "1" * 40, "branch": "fixture-branch", "target": "completed",
        "event": "finished", "requirements": [requirement], "test_profiles": ["phase-b"],
        "authorization": {"granted": True, "source": "explicit fixture request",
                          "files": ["notes.md"], "forbidden": ["不得部署"]},
        "agents": [{"id": role + "-id", "role": role, "status": "completed",
                    "scope": ["notes.md"] if role == "developer" else [],
                    "result": role + " delivered its assigned evidence"}
                   for role in ("developer", "auditor", "tester")],
        "reviews": {role: {"id": role + "-id", "verdict": "passed", "fingerprint": fp}
                    for role in ("auditor", "tester")},
        "candidates": [{"id": "review-notes", "title": "审阅交接", "goal": "检查交接报告和审计记录",
                        "files": [], "source": requirement, "tests": ["复核原始测试回执"],
                        "acceptance": ["留下明确的审阅决定"]}],
    }
    obs = {
        "git": {"branch": spec["branch"], "head": "2" * 40, "changes": [],
                "committed_changes": [{"path": "notes.md", "status": "A"}],
                "fingerprint": fp, "missing_files": [], "exists_baseline": True,
                "file_fingerprints": {"notes.md": "b" * 64}},
        "tests": [{"name": "phase-b", "command": ["python", "-B", "fixture_test.py"],
                   "exit_code": 0, "fingerprint": fp}],
        "github": {"available": True, "pr": None, "ci": "none", "issues": [],
                   "open_prs": [], "runs": []},
        "plan": {"path": "docs/PROJECT_PLAN.md", "sha256": hashlib.sha256(context.encode()).hexdigest(),
                 "context": context},
        "previous_phase": {"task_id": "previous-task", "status": "awaiting_review"},
    }
    return spec, obs


class DecisionTests(unittest.TestCase):
    def setUp(self):
        self.spec, self.obs = accepted_inputs()

    def decide(self, expected, accepted=False, history=()):
        snap = build_handoff(self.spec, self.obs, history)
        self.assertEqual(snap["status"], expected, snap.get("reason"))
        self.assertIs(snap["technical_complete"], accepted)
        if not accepted:
            self.assertIsNone(snap["next_task"])
            self.assertIsNone(snap["generated_prompt"])
        return snap

    def pr(self, state, ci, head=None):
        self.obs["github"].update(pr={"state": state, "number": 7,
                                      "url": "https://example.test/pull/7",
                                      "headRefOid": head or self.obs["git"]["head"],
                                      "baseRefName": "main", "isDraft": False}, ci=ci)

    def test_completed_requires_evidence_and_produces_twelve_sections(self):
        result = self.decide("completed", True)
        self.assertEqual(result["completed_tasks"], [self.spec["task_id"]])
        self.assertEqual(result["next_task"]["id"], "review-notes")
        self.assertTrue(result["next_task"]["requires_user_confirmation"])
        prompt = result["generated_prompt"]
        self.assertEqual(sum(line.startswith("## ") for line in prompt.splitlines()), 12)
        for expected in ("项目背景", "当前任务进度", "已完成工作", "当前技术状态", "下一轮目标",
                         "文件范围", "Agent 分工", "测试要求", "数据保护", "禁止事项",
                         "验收标准", "停止条件", "检查交接报告和审计记录", self.obs["git"]["head"],
                         self.spec["requirements"][0], self.obs["plan"]["path"]):
            self.assertIn(expected, prompt)

    def test_failed_test(self):
        self.obs["tests"][0]["exit_code"] = 1
        self.decide("failed")

    def test_interrupted_agent(self):
        self.spec["agents"][0]["status"] = "interrupted"
        self.decide("interrupted")

    def test_failed_audit(self):
        self.spec["reviews"]["auditor"]["verdict"] = "failed"
        self.decide("failed")

    def test_tester_not_finished(self):
        self.spec["agents"][2]["status"] = "running"
        self.decide("awaiting_review")

    def test_required_pr_missing(self):
        self.spec["target"] = "pr"
        self.decide("awaiting_review")

    def test_ci_in_progress(self):
        self.spec["target"] = "pr"
        self.pr("OPEN", "pending")
        self.decide("awaiting_review")

    def test_ci_failed(self):
        self.spec["target"] = "merged"
        self.pr("MERGED", "failed")
        self.decide("failed")

    def test_merge_recognized_only_for_matching_head(self):
        self.spec["target"] = "merged"
        self.pr("OPEN", "passed")
        self.decide("awaiting_review")
        self.pr("MERGED", "passed", head="3" * 40)
        self.decide("blocked")
        self.pr("MERGED", "passed")
        snap = self.decide("completed", True)
        self.assertEqual(snap["github_status"]["pr"]["state"], "MERGED")
        self.assertNotIn("deployed", snap["completed_tasks"])

    def test_nonlocal_target_requires_clean_worktree(self):
        self.obs["git"]["changes"] = [{"path": "notes.md", "status": " M"}]
        self.decide("awaiting_review")
        self.spec["target"] = "local_review"
        self.decide("awaiting_review", True)

    def test_out_of_scope_dirty_or_committed_files_block(self):
        self.spec["target"] = "local_review"
        for where in ("changes", "committed_changes"):
            with self.subTest(where=where):
                original = self.obs["git"][where]
                self.obs["git"][where] = [{"path": "outside.txt", "status": "M"}]
                self.decide("blocked")
                self.obs["git"][where] = original

    def test_paused_and_in_flight_events_stop(self):
        for event, status in (("paused", "interrupted"), ("running", "running"),
                              ("pending", "pending"), ("failed", "failed")):
            with self.subTest(event=event):
                self.spec["event"] = event
                self.decide(status)

    def test_missing_user_authorization(self):
        self.spec["authorization"]["granted"] = False
        self.decide("awaiting_authorization")

    def test_missing_history_or_delivery_blocks(self):
        self.obs["git"]["missing_files"] = ["notes.md"]
        self.decide("blocked")
        self.obs["git"]["missing_files"] = []
        self.obs["previous_phase"] = {}
        self.decide("blocked")

    def test_missing_github_is_unknown(self):
        self.obs["github"]["available"] = False
        self.decide("blocked")

    def test_stale_test_or_review(self):
        self.obs["tests"][0]["fingerprint"] = "f" * 64
        self.decide("blocked")
        self.obs["tests"][0]["fingerprint"] = self.obs["git"]["fingerprint"]
        self.spec["reviews"]["auditor"]["fingerprint"] = "f" * 64
        self.decide("awaiting_review")

    def test_self_audit_rejected(self):
        self.spec["reviews"]["auditor"]["id"] = self.spec["agents"][0]["id"]
        self.decide("blocked")

    def test_readonly_actors_cannot_own_delivery(self):
        for role in ("auditor", "tester"):
            with self.subTest(role=role):
                spec, obs = accepted_inputs()
                spec["agents"][0]["scope"] = []
                next(a for a in spec["agents"] if a["role"] == role)["scope"] = ["notes.md"]
                with self.assertRaises(ValueError):
                    build_handoff(spec, obs, [])

    def test_unknown_candidate_source_stops_generation(self):
        self.spec["candidates"][0]["source"] = "UNRECORDED REQUEST"
        result = self.decide("completed", True)
        self.assertIsNone(result["generated_prompt"])

    def test_completed_or_already_proposed_candidate_is_not_repeated(self):
        for prior in ({"task_id": "review-notes", "technical_complete": True},
                      {"task_id": "another-task", "next_task": {"id": "review-notes"}}):
            with self.subTest(history=prior):
                result = self.decide("completed", True, [prior])
                self.assertIsNone(result["next_task"])
                self.assertIsNone(result["generated_prompt"])

    def test_readonly_review_generation_does_not_loop(self):
        self.spec.update(target="local_review", requirements=["等待用户审阅"], candidates=[])
        snap = self.decide("awaiting_review", True)
        self.assertEqual(snap["next_task"]["files"], [])
        self.spec["task_id"] = snap["next_task"]["id"]
        review = self.decide("awaiting_review", True, [snap])
        self.assertIsNone(review["next_task"])


class TurnCaptureTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.capture = Path(temp.name) / "turn.jsonl"
        self.spec, _ = accepted_inputs()
        self.spec["agents"][0]["thread_id"] = "child"

    def read(self, events, expected="thread"):
        rows = [{"type": "thread.started", "thread_id": "thread"}, *events]
        self.capture.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        return read_turn(self.capture, expected, self.spec)

    def test_normal_trace_binds_child_result(self):
        events = [{"type": "turn.started"}, {"type": "item.completed", "item": {
            "type": "collab_tool_call", "agents_states": {
                "child": {"status": "completed", "message": "fixture execution complete"},
                "stranger": {"status": "completed", "message": "unbound agent"}}}},
            {"type": "turn.completed"}]
        event, agents = self.read(events)
        self.assertEqual(event, "finished")
        self.assertEqual(agents[0]["result"], "fixture execution complete")
        self.assertEqual(len(agents), len(self.spec["agents"]))

    def test_final_turn_failure_or_eof(self):
        first = [{"type": "turn.started"}, {"type": "turn.completed"}, {"type": "turn.started"}]
        self.assertEqual(self.read(first)[0], "interrupted")
        self.assertEqual(self.read(first + [{"type": "turn.failed"}])[0], "failed")
        self.spec["event"] = "paused"
        self.assertEqual(self.read(first + [{"type": "turn.completed"}])[0], "paused")

    def test_trace_from_wrong_thread_rejected(self):
        with self.assertRaises(ValueError):
            self.read([{"type": "turn.started"}], expected="different-thread")

    def test_diagnostic_error_uses_final_turn_event(self):
        trace = [{"type": "turn.started"}, {"type": "error", "message": "fixture connection failure"}]
        self.assertEqual(self.read(trace + [{"type": "turn.failed"}])[0], "failed")
        self.assertEqual(self.read(trace + [{"type": "turn.completed"}])[0], "finished")
        self.assertEqual(self.read(trace)[0], "interrupted")


class RepositoryTests(unittest.TestCase):
    """Exercise real Git plumbing; GitHub responses are captured synthetic JSON."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name).resolve() / "repository"
        self.repo.mkdir()
        self.env = dict(os.environ, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                        TMPDIR=temp.name, TMP=temp.name, TEMP=temp.name)
        self.git("init", "-q", "-b", "fixture-branch")
        self.git("config", "core.autocrlf", "false")
        self.git("remote", "add", "origin", "https://github.com/stagnantwater657/ekiden-database.git")
        for name, content in (("docs/PROJECT_PLAN.md", "fixture plan"),
                              ("docs/automation/phase-a-state.json", '{"task":"fixture","status":"completed"}'),
                              (".gitignore", "*.log\n"), ("notes.md", "fixture baseline")):
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        self.git("add", "--all")
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.test",
                 "commit", "-qm", "isolated fixture")
        self.spec, _ = accepted_inputs()
        self.spec["baseline_sha"] = self.git("rev-parse", "HEAD").strip()

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.repo, env=self.env).decode()

    def test_live_git_binds_bytes_and_includes_ignored(self):
        initial = git_snapshot(self.repo, self.spec)
        self.assertEqual(initial["branch"], "fixture-branch")
        self.assertEqual(initial["changes"], [])
        self.assertEqual(initial["head"], self.spec["baseline_sha"])
        self.assertTrue(initial["exists_baseline"])
        (self.repo / "notes.md").write_text("first revision", encoding="utf-8")
        (self.repo / "extra.txt").write_text("extra", encoding="utf-8")
        (self.repo / "fixture.log").write_text("ignored", encoding="utf-8")
        now = git_snapshot(self.repo, self.spec)
        self.assertEqual({c["path"]: c["status"] for c in now["changes"]},
                         {"notes.md": " M", "extra.txt": "??", "fixture.log": "!!"})
        self.assertNotEqual(now["fingerprint"], initial["fingerprint"])
        (self.repo / "notes.md").write_text("second revision", encoding="utf-8")
        self.assertNotEqual(git_snapshot(self.repo, self.spec)["fingerprint"], now["fingerprint"])

    def test_role_scope_changes_fingerprint_without_record_path(self):
        self.spec["agents"].append({"id": "second-developer", "role": "developer", "scope": [],
                                    "status": "completed", "result": "documentation reviewed"})
        before = git_snapshot(self.repo, self.spec)["fingerprint"]
        self.spec["agents"][0]["scope"] = []
        self.spec["agents"][-1]["scope"] = ["notes.md"]
        after = git_snapshot(self.repo, self.spec)["fingerprint"]
        self.assertNotEqual(before, after)

    def task_file(self):
        name = "docs/automation/tasks/fixture.json"
        self.spec["record_path"] = name
        self.spec["authorization"]["files"].append(name)
        self.spec["agents"][0]["scope"].append(name)
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def attest(self, path):
        fp = git_snapshot(self.repo, self.spec)["fingerprint"]
        for review in self.spec["reviews"].values():
            review.update(fingerprint=fp, verdict="passed")
        self.spec["agents"][2]["result"] = "verified the current fingerprint"
        self.spec["event"] = "finished"
        path.write_text(json.dumps(self.spec), encoding="utf-8")
        return fp

    def test_merged_target_accepts_dynamic_receipt_against_exact_pr_commit(self):
        path = self.task_file()
        self.spec.update(target="merged", event="running")
        for review in self.spec["reviews"].values():
            review.update(verdict="pending", fingerprint="")
        path.write_text(json.dumps(self.spec), encoding="utf-8")
        self.git("add", self.spec["record_path"])
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.test",
                 "commit", "-qm", "freeze static task descriptor")
        fp = self.attest(path)
        local = git_snapshot(self.repo, self.spec)
        self.assertEqual(local["fingerprint"], fp)
        self.assertEqual(local["changes"], [])
        self.assertTrue(local["receipt_changes"])
        _, obs = accepted_inputs()
        obs["git"] = local
        obs["tests"][0]["fingerprint"] = fp
        pr = {"state": "MERGED", "number": 71, "url": "https://example.test/pull/71",
              "baseRefName": "main", "headRefOid": local["head"], "isDraft": False}
        obs["github"].update(pr=pr, ci="passed")
        result = build_handoff(self.spec, obs, [])
        self.assertTrue(result["technical_complete"], result["reason"])
        self.assertEqual(result["current_sha"], self.git("rev-parse", "HEAD").strip())
        pr["headRefOid"] = self.spec["baseline_sha"]
        self.assertFalse(build_handoff(self.spec, obs, [])["technical_complete"])
        self.git("add", self.spec["record_path"])
        self.assertTrue(git_snapshot(self.repo, self.spec)["changes"])

    def test_finish_retries_after_writer_process_dies(self):
        # Run the real foreground CLI with synthetic GitHub JSON and a tiny
        # local test profile. Avoid recursion into this enclosing test suite.
        path = self.task_file()
        self.spec["target"] = "local_review"
        for name in SOURCE_FILES:
            dest = self.repo / "scripts" / "automation" / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(MODULES / name, dest)
        fixture_test = self.repo / "tests" / "automation_phase_b_test.py"
        fixture_test.parent.mkdir()
        fixture_test.write_text('assert sum([1, 2]) == 3\n', encoding="utf-8")
        self.git("add", "scripts", "tests")
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.test",
                 "commit", "-qm", "test harness for this isolated repository")
        self.spec["baseline_sha"] = self.git("rev-parse", "HEAD").strip()
        path.write_text(json.dumps(self.spec), encoding="utf-8")
        self.attest(path)
        runner = (
            "import os,sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]);"
            "import task_handoff as cli; import task_store as store;"
            "cli.gh_json = lambda root,args: {'total_count':0,'workflow_runs':[]} if args[0]=='api' else [];"
            "store.os.fsync = (lambda fd: os._exit(77)) if sys.argv[2]=='crash' else store.os.fsync;"
            "sys.argv = ['cli','finish','--task',sys.argv[3],'--json']; cli.main()"
        )
        def finish(mode):
            return subprocess.run([sys.executable, "-B", "-c", runner, str(MODULES), mode,
                                   self.spec["record_path"]], cwd=self.repo, capture_output=True,
                                  env={**self.env, "PYTHONUTF8": "1"}, timeout=30)
        interrupted = finish("crash")
        self.assertEqual(interrupted.returncode, 77, interrupted.stderr)
        leftovers = self.git("ls-files", "--others", "--exclude-standard").splitlines()
        self.assertEqual(leftovers, [self.spec["record_path"]])
        retry = finish("retry")
        self.assertEqual(retry.returncode, 0, retry.stderr)
        snap = json.loads(retry.stdout)
        self.assertTrue(snap["technical_complete"], snap["reason"])
        self.assertEqual(snap["status"], "awaiting_review")
        self.assertEqual((self.repo / "notes.md").read_text(encoding="utf-8"), "fixture baseline")

    def test_github_api_failure_remains_unknown(self):
        with patch("task_handoff.gh_json", side_effect=OSError("offline")):
            result = github_snapshot(self.repo, self.spec, git_snapshot(self.repo, self.spec))
        self.assertFalse(result["available"])
        self.assertEqual(result["ci"], "unknown")

    def test_gh_matches_exact_commit_and_distinguishes_no_pr(self):
        local = git_snapshot(self.repo, self.spec)
        current = {"number": 12, "state": "OPEN", "url": f"https://github.com/{REPO}/pull/12",
                   "isDraft": True, "headRefName": local["branch"], "headRefOid": local["head"],
                   "baseRefName": "main", "isCrossRepository": False,
                   "statusCheckRollup": [{"name": "CI", "status": "IN_PROGRESS"}]}
        stale = dict(current, headRefOid="e" * 40, number=13)
        fork = dict(current, isCrossRepository=True, number=14)
        candidates = [stale, fork]
        def gh(_root, args):
            if args[:2] == ["pr", "list"] and "--head" in args:
                return candidates
            if args[0] == "api":
                return {"total_count": 0, "workflow_runs": []}
            return []
        with patch("task_handoff.gh_json", side_effect=gh):
            absent = github_snapshot(self.repo, self.spec, local)
            self.assertTrue(absent["available"])
            self.assertIsNone(absent["pr"])
            candidates.append(current)
            present = github_snapshot(self.repo, self.spec, local)
            self.assertEqual(present["pr"]["number"], current["number"])
            self.assertEqual(present["ci"], "pending")

    def test_paused_or_unauthorized_does_not_run_tests(self):
        with patch("task_handoff.github_snapshot", return_value={}), patch("task_handoff.test_receipts") as run_tests:
            for event, granted, source in (("paused", True, "user"), ("finished", False, "user"),
                                           ("finished", True, "   "), ("finished", True, 1)):
                with self.subTest(event=event, granted=granted, source=source):
                    self.spec["event"] = event
                    self.spec["authorization"]["granted"] = granted
                    self.spec["authorization"]["source"] = source
                    self.assertEqual(observation(self.repo, self.spec, with_tests=True)["tests"], [])
                    run_tests.assert_not_called()


class StorageTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve() / "delivery"
        self.base.mkdir()
        # Keep the cross-process lock and external staging in this test's own
        # sandbox, including for child processes with a fresh tempfile cache.
        py_tmp = patch.object(tempfile, "tempdir", temp.name)
        env_tmp = patch.dict(os.environ, TMPDIR=temp.name, TMP=temp.name, TEMP=temp.name)
        py_tmp.start()
        env_tmp.start()
        self.addCleanup(py_tmp.stop)
        self.addCleanup(env_tmp.stop)

    def record(self, task="one", status="completed", proposal=True):
        return {"task_id": task, "status": status, "technical_complete": status == "completed",
                "generated_prompt": "review-only proposal\n" if proposal else None,
                "next_task": {"id": task + "-review"} if proposal else None}

    def test_new_process_restore_after_missing_projections(self):
        s = publish(self.base, lambda _: self.record())
        out = self.base / s["prompt_path"]
        self.assertEqual(out.read_text(encoding="utf-8"), s["generated_prompt"])
        out.unlink()
        (self.base / "task-handoff.json").unlink()
        code = ("import json,sys;from pathlib import Path;sys.path.insert(0,sys.argv[1]);"
                "from task_store import restore;print(json.dumps(restore(Path(sys.argv[2]))))")
        output = subprocess.check_output([sys.executable, "-B", "-c", code, str(MODULES), str(self.base)])
        self.assertEqual(json.loads(output), s)
        self.assertEqual(json.loads((self.base / "task-handoff.json").read_bytes()), s)
        self.assertEqual(out.read_text(encoding="utf-8"), s["generated_prompt"])

    def test_simultaneous_processes_publish_once(self):
        code = ("import json,sys;from pathlib import Path;sys.path.insert(0,sys.argv[1]);"
                "from task_store import publish;"
                "s=publish(Path(sys.argv[2]),lambda _: json.loads(sys.argv[3]));"
                "print(json.dumps(s))")
        command = [sys.executable, "-B", "-c", code, str(MODULES), str(self.base), json.dumps(self.record())]
        workers = [subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE) for _ in range(3)]
        results = []
        for worker in workers:
            stdout, stderr = worker.communicate(timeout=30)
            self.assertEqual(worker.returncode, 0, stderr.decode(errors="replace"))
            results.append(json.loads(stdout))
        self.assertEqual(results, [restore(self.base)] * len(workers))
        self.assertEqual(len(list((self.base / "outbox").glob("*.md"))), 1)
        self.assertEqual(len(list((self.base / "history").glob("*.json"))), 1)

    def test_history_survives_updates_and_old_replay(self):
        publish(self.base, lambda _: self.record(status="running", proposal=False))
        first, = (self.base / "history").glob("*.json")
        frozen = first.read_bytes()
        original = publish(self.base, lambda _: self.record())
        latest = publish(self.base, lambda _: self.record(task="two", status="running", proposal=False))
        replay = publish(self.base, lambda _: self.record())
        self.assertEqual(replay, original)
        self.assertEqual(restore(self.base), latest)
        self.assertEqual(first.read_bytes(), frozen)

    def test_outbox_edit_is_preserved_and_reported(self):
        snap = publish(self.base, lambda _: self.record())
        out = self.base / snap["prompt_path"]
        out.write_text("user edit", encoding="utf-8")
        with self.assertRaises(ValueError):
            restore(self.base)
        self.assertEqual(out.read_text(encoding="utf-8"), "user edit")

    def test_pause_after_completion_keeps_first_proposal_on_disk(self):
        original = publish(self.base, lambda _: self.record())
        paused = publish(self.base, lambda _: self.record(status="interrupted", proposal=False))
        self.assertEqual(paused["status"], "interrupted")
        self.assertIsNone(paused["generated_prompt"])
        self.assertEqual(restore(self.base), paused)
        self.assertEqual((self.base / original["prompt_path"]).read_text(encoding="utf-8"),
                         original["generated_prompt"])

    def test_unrelated_open_pr_preserves_single_accepted_proposal(self):
        spec, obs = accepted_inputs()
        first = publish(self.base, lambda history: build_handoff(spec, obs, history))
        obs["github"]["open_prs"] = [{"number": 99, "headRefName": "other-branch"}]
        again = publish(self.base, lambda history: build_handoff(spec, obs, history))
        self.assertTrue(again["technical_complete"])
        self.assertEqual(again["generated_prompt"], first["generated_prompt"])
        self.assertEqual(again["github_status"]["open_prs"], obs["github"]["open_prs"])
        self.assertEqual(len(list((self.base / "outbox").glob("*.md"))), 1)

    def test_unsafe_task_id_rejected_before_publishing(self):
        for task in ("../outside", "CON", "a/b"):
            with self.subTest(task=task), self.assertRaises(ValueError):
                publish(self.base, lambda _: self.record(task))
        self.assertFalse((self.base / "task-handoff.json").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
