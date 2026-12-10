"""Offline relay acceptance. Every archive, journal, and comment belongs to a fixture."""

from contextlib import redirect_stdout
import hashlib
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


MODULES = Path(__file__).resolve().parents[1] / "scripts" / "automation"
sys.path.insert(0, str(MODULES))
import relay_event
import relay_issue
import task_handoff
from task_decision import build_handoff
from task_store import digest, publish


REPO = "stagnantwater657/ekiden-database"
ISSUE = f"https://github.com/{REPO}/issues/36"
ISSUE_API = f"https://api.github.com/repos/{REPO}/issues/36"
OWNER = 173926957
TASK = "phase-b-completion-handoff"
BRANCH = "codex/phase-b-task-handoff"
HEAD = "2" * 40
FP = "a" * 64
PRIVATE = r"C:\Users\relay-fixture\auth.json"
PERSON = "relay-fixture@example.invalid"
TOKEN = "ghp_" + "x" * 36  # Synthetic sentinel, never a credential.
REFUSAL = (ValueError, OSError, RuntimeError)

# Verbatim public body, decoded from Issue 36's REST comment 7543409167.
# Keep independent pins in these fixtures so changes to production constants are detected.
LEGACY_TASK = "phase-c-github-handoff"
LEGACY_COMMENT_ID = 7543409167
LEGACY_NODE_ID = "IC_kwDOVnoNz88AAAABwZ9KDw"
LEGACY_EVENT_SHA = "21ad61f87b7c7cdee09a0c44b88e020a45e31ee5adfcced9abdf2df8adda0f8c"
LEGACY_BODY = '''<!-- phase-c-relay-event:v1 -->
Phase C handoff event (sequence 5)

Event SHA-256 (canonical JSON, sorted keys, compact UTF-8): `21ad61f87b7c7cdee09a0c44b88e020a45e31ee5adfcced9abdf2df8adda0f8c`

```json
{
  "schema_version": 1,
  "event_id": "df4fbe805704cb73eb2ed7d3288e3ad6e98ce825ef994a25ebcc8653f2ae3b88",
  "task_id": "phase-c-github-handoff",
  "sequence": 5,
  "phase": "Automation Phase C",
  "status": "awaiting_review",
  "technical_complete": true,
  "branch": "codex/phase-c-github-handoff",
  "baseline_sha": "8a7a81e222ffe66f6652ee1a9cf8ad5d6ae510e4",
  "current_sha": "8a7a81e222ffe66f6652ee1a9cf8ad5d6ae510e4",
  "pr": null,
  "ci": "none",
  "delivery_fingerprint": "8c7a6f7457bb50b7bda8f2eac99a525a1e58f3143833cd14a85e329219c9b8d0",
  "source_digest": "b9eb4df002dd71a9f6ccb6df607d8d6cab41f3fa26c0ffa4b6550c6503097add",
  "tests": [
    {"name": "phase-b", "exit_code": 0, "count": 39},
    {"name": "phase-c", "exit_code": 0, "count": 30}
  ],
  "auditor": "passed",
  "tester": "passed",
  "blocked_reason": "user_review_required",
  "next_task": "phase-c-github-handoff-review",
  "prompt_reference": {
    "method": "user_private_attachment",
    "sha256": "ad953505e1bbc4f6405552855e4751121784ea5d8742b88733a6e3e50a2408e6"
  },
  "evidence_links": [
    "https://github.com/stagnantwater657/ekiden-database/issues/36",
    "https://github.com/stagnantwater657/ekiden-database/commit/8a7a81e222ffe66f6652ee1a9cf8ad5d6ae510e4"
  ],
  "created_at": "2026-12-09T03:47:23.767360Z"
}
```

This event is a handoff notification only. It does not authorize or launch the next task.'''


def inputs():
    requirement = "等待用户审阅。"
    roles = ("developer", "auditor", "tester")
    spec = {
        "task_id": TASK, "phase": "Automation Phase B", "branch": BRANCH,
        "task_title": "Relay fixture", "baseline_sha": "1" * 40, "target": "local_review",
        "event": "finished", "requirements": [requirement], "candidates": [],
        "test_profiles": ["phase-b"],
        "authorization": {"granted": True, "source": PERSON, "files": ["notes.md"],
                          "forbidden": ["Keep the review local"]},
        "agents": [{"role": role, "id": "/fixture/" + role, "status": "completed",
                    "scope": ["notes.md"] if role == "developer" else [],
                    "result": PRIVATE} for role in roles],
        "reviews": {role: {"id": "/fixture/" + role, "verdict": "passed", "fingerprint": FP}
                    for role in ("auditor", "tester")},
    }
    obs = {
        "git": {"branch": BRANCH, "head": HEAD, "fingerprint": FP, "changes": [],
                "committed_changes": [], "exists_baseline": True, "missing_files": [],
                "file_fingerprints": {"notes.md": "b" * 64}},
        "github": {"available": True, "pr": None, "ci": "none", "issues": [],
                   "open_prs": [], "runs": []},
        "tests": [{"name": "phase-b", "command": ["python", "-B", "tests/automation_phase_b_test.py"],
                   "fingerprint": FP, "exit_code": 0, "output": TOKEN + "\nRan 39 tests\n\nOK"}],
        "plan": {"path": "docs/PROJECT_PLAN.md", "context": "Fixture plan",
                 "sha256": "c" * 64},
        "previous_phase": {"task_id": "phase-a-native-agents", "status": "awaiting_review"},
    }
    return spec, obs


def comment(body, number=300):
    return {"id": number, "node_id": f"fixture-node-{number}", "fixture_unedited": True,
            "user": {"id": OWNER, "login": "stagnantwater657"},
            "url": f"https://api.github.com/repos/{REPO}/issues/comments/{number}",
            "html_url": f"{ISSUE}#issuecomment-{number}", "issue_url": ISSUE_API, "body": body,
            "created_at": "2026-12-09T00:00:00Z", "updated_at": "2026-12-09T00:00:00Z"}


def legacy_row():
    stamp = "2026-12-09T07:13:03Z"
    row = dict(comment(LEGACY_BODY, LEGACY_COMMENT_ID), node_id=LEGACY_NODE_ID,
               created_at=stamp, updated_at=stamp)
    del row["fixture_unedited"]  # The REST original has no edit proof of its own.
    return row


def legacy_event():
    return json.loads(LEGACY_BODY.split("```json\n")[1].split("\n```")[0])


class OfflineGh:
    """Replace only the gh process. Exercise the actual REST and GraphQL adapter."""

    def __init__(self):
        self.pages = [[legacy_row()]]
        self.node = {"__typename": "IssueComment", "id": LEGACY_NODE_ID,
                     "url": legacy_row()["html_url"], "lastEditedAt": None}
        self.graphql = {"data": {"node": self.node}}
        self.posts = []

    def run(self, args, **kwargs):
        if args[:4] != ["gh", "api", "--hostname", "github.com"]:
            raise AssertionError(f"Unexpected process {args}")
        method = args[args.index("--method") + 1] if "--method" in args else (
            "POST" if "-f" in args or "--input" in args else "GET")
        if method == "POST":
            self.posts.append(args)
        endpoint = f"repos/{REPO}/issues/36"
        if "graphql" in args and method == "POST":
            query, = [arg for arg in args if arg.startswith("query=")]
            if (not query.startswith("query=query") or "lastEditedAt" not in query
                    or "__typename" not in query):
                raise AssertionError(f"Unexpected edit-history query {args}")
            node_id, = [arg[3:] for arg in args if arg.startswith("id=")]
            if node_id == LEGACY_NODE_ID:
                data = self.graphql
                if isinstance(data, Exception):
                    raise data
            else:
                row = next(row for page in self.pages for row in page if row["node_id"] == node_id)
                data = {"data": {"node": dict(self.node, id=node_id, url=row["html_url"])}}
        elif endpoint in args and method == "GET":
            data = {"id": 6885850232, "url": ISSUE_API, "html_url": ISSUE,
                    "state": "open", "locked": False}
        elif "user" in args and method == "GET":
            data = {"id": OWNER}
        elif endpoint + "/comments?per_page=100" in args and method == "GET":
            if "--paginate" not in args or "--slurp" not in args:
                raise AssertionError("The relay must request all comment pages")
            data = self.pages
        else:
            raise AssertionError(f"Unexpected request {args}")
        return subprocess.CompletedProcess(args, 0, stdout=json.dumps(data).encode("utf-8"))


class OfflineIssue:
    """Persist remote evidence separately from the relay's local journal across processes."""

    def __init__(self, path):
        self.path = path
        self.actor = OWNER
        self.posts = 0
        self.disconnect_before_list = False
        self.disconnect_after_post = False
        self.unknown_delivery = False

    def identity(self):
        return self.actor

    def require_graphql_approval(self):
        return True

    def unedited(self, row):
        return row.get("fixture_unedited")

    def comments(self):
        if self.disconnect_before_list:
            raise OSError("fixture read timeout")
        return json.loads(self.path.read_bytes()) if self.path.exists() else []

    def replace(self, rows):
        self.path.write_text(json.dumps(rows), encoding="utf-8")

    def create(self, body):
        self.posts += 1
        if self.unknown_delivery:
            raise OSError("fixture lost connection")
        rows = self.comments()
        row = comment(body, number=300 + len(rows))
        self.replace([*rows, row])
        if self.disconnect_after_post:
            self.disconnect_before_list = True
            raise OSError("fixture lost response")
        return row


class RelayTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.base = self.root / "handoff"
        self.base.mkdir()
        self.journal = self.root / "journal"
        self.journal.mkdir()
        self.remote = OfflineIssue(self.root / "issue.json")
        self.enter_patch(patch.object(tempfile, "tempdir", str(self.root)))
        self.enter_patch(patch.dict(os.environ, TMPDIR=temp.name, TEMP=temp.name, TMP=temp.name))
        self.enter_patch(patch.object(relay_issue, "journal_directory", return_value=self.journal))
        self.spec, self.obs = inputs()

    def enter_patch(self, patcher):
        patcher.start()
        self.addCleanup(patcher.stop)

    def archive(self, alter=None):
        def assemble(history):
            record = build_handoff(self.spec, self.obs, history)
            if alter is not None:
                alter(record)
            return record
        snap = publish(self.base, assemble)
        self.key = (self.base, snap["task_id"], snap["sequence"], digest(snap))
        return snap

    def event(self):
        return relay_event.load_event(*self.key)

    def approved(self):
        return relay_issue.approval_for(self.event())

    def transfer(self, **options):
        return relay_issue.transfer(*self.key, client=self.remote, **options)

    def pr(self, ci):
        status = "IN_PROGRESS" if ci == "pending" else "COMPLETED"
        conclusion = {"pending": "", "failed": "FAILURE", "passed": "SUCCESS"}[ci]
        self.obs["github"].update(ci=ci, pr={
            "number": 35, "url": f"https://github.com/{REPO}/pull/35", "state": "OPEN",
            "headRefOid": HEAD, "headRefName": BRANCH, "baseRefName": "main",
            "isDraft": False, "isCrossRepository": False,
            "statusCheckRollup": [{"status": status, "conclusion": conclusion}],
        })

    def test_verified_publication_and_read_only_consumer(self):
        self.spec["target"] = "completed"
        snap = self.archive()
        message = self.event()
        self.assertEqual(message["status"], "completed")
        self.assertIs(message["technical_complete"], True)
        self.assertEqual(message["source_digest"], digest(snap))
        self.assertEqual(message["delivery_fingerprint"], FP)
        sent = self.transfer(approval=self.approved())
        read = self.transfer(read_only=True)
        self.assertEqual(sent, read)
        self.assertEqual(read["event"], message)
        self.assertEqual(self.remote.posts, 1)
        self.assertEqual(self.remote.comments()[0]["body"], relay_event.body_for(message))
        inbox = relay_issue.consume(TASK, message["sequence"], relay_event.event_digest(message),
                                    client=self.remote)
        self.assertEqual(inbox["event"], message)
        self.assertEqual(self.remote.posts, 1)

    def test_predecessor_is_read_from_pinned_baseline(self):
        docs = self.root / "docs"
        docs.mkdir()
        (docs / "PROJECT_PLAN.md").write_text("fixture plan", encoding="utf-8")
        spec = dict(self.spec, event="running", previous_task_id=TASK)
        archive = {"task_id": TASK, "status": "awaiting_review", "technical_complete": True,
                   "task_title": "Earlier local acceptance"}
        key = spec["baseline_sha"] + ":docs/automation/task-handoff.json"
        with patch.object(task_handoff, "git", return_value=json.dumps(archive).encode()) as git, \
             patch.object(task_handoff, "git_snapshot", return_value=self.obs["git"]), \
             patch.object(task_handoff, "github_snapshot", return_value=self.obs["github"]):
            previous = task_handoff.observation(self.root, spec, with_tests=False)["previous_phase"]
            git.assert_called_once_with(self.root, "show", key)
            self.assertEqual(previous["task_id"], TASK)
            self.assertEqual(previous["source"], key)
            spec["previous_task_id"] = "unknown-predecessor"
            with self.assertRaises(ValueError):
                task_handoff.observation(self.root, spec, with_tests=False)

    def test_local_review_keeps_confirmation_and_private_prompt_digest(self):
        snap = self.archive()
        event = self.event()
        self.assertEqual(event["status"], "awaiting_review")
        self.assertTrue(event["technical_complete"])
        self.assertEqual(event["prompt_reference"]["method"], "user_private_attachment")
        expected = hashlib.sha256(snap["generated_prompt"].encode()).hexdigest()
        self.assertEqual(event["prompt_reference"]["sha256"], expected)
        body = relay_event.body_for(event)
        canonical = json.dumps(event, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        self.assertEqual(body, f"<!-- ekiden-relay-v1 {event['event_id']} -->\n```json\n{canonical}\n```")
        self.assertEqual(relay_event.parse_body(body), event)
        with self.assertRaises(REFUSAL):
            relay_event.parse_body(body.replace("\n", "\r\n"))
        for sentinel in (PRIVATE, "relay-fixture", PERSON, TOKEN, "auth.json", "## 项目背景", "outbox/"):
            self.assertNotIn(sentinel, body)

    def test_running_task_refuses_publication(self):
        self.spec["event"] = "running"
        self.archive()
        with self.assertRaises(REFUSAL):
            self.transfer(approval="invalid")
        with self.assertRaises(REFUSAL):
            self.event()
        self.assertEqual(self.remote.posts, 0)

    def test_missing_edited_or_crlf_attachment_blocks_publication(self):
        snap = self.archive()
        approval = self.approved()
        attachment = self.base / snap["prompt_path"]
        original = attachment.read_bytes()
        self.assertNotIn(b"\r\n", original)
        attachment.unlink()
        for content in (None, original + b"edited", original.replace(b"\n", b"\r\n")):
            with self.subTest(content_length=None if content is None else len(content)):
                if content is not None:
                    attachment.write_bytes(content)
                with self.assertRaises(REFUSAL):
                    self.transfer(approval=approval)
        self.assertEqual(self.remote.posts, 0)
        attachment.write_bytes(original)
        self.assertEqual(self.event()["prompt_reference"]["sha256"], hashlib.sha256(original).hexdigest())

    def test_linked_attachment_directory_blocks_publication(self):
        snap = self.archive()
        approval = self.approved()
        outbox = (self.base / snap["prompt_path"]).parent
        target = self.root / "other-outbox"
        outbox.rename(target)
        if os.name == "nt":
            # A junction works without developer mode or symbolic-link privileges.
            from _winapi import CreateJunction
            CreateJunction(str(target), str(outbox))
        else:
            outbox.symlink_to(target, target_is_directory=True)
        with self.assertRaises(REFUSAL):
            self.transfer(approval=approval)
        self.assertEqual(self.remote.posts, 0)

    def test_missing_auditor_cannot_be_made_complete(self):
        self.archive(lambda r: r["audit_results"].pop("auditor"))
        with self.assertRaises(REFUSAL):
            self.event()

    def test_missing_tester_refuses_waiting_task(self):
        del self.spec["reviews"]["tester"]
        self.archive()
        with self.assertRaises(REFUSAL):
            self.event()

    def test_unbound_test_receipt_refuses_completion(self):
        self.archive(lambda r: r["test_results"][0].update(fingerprint="f" * 64))
        with self.assertRaises(REFUSAL):
            self.event()

    def test_ci_running_refuses_completed_event(self):
        self.pr("pending")
        self.archive(lambda r: r.update(status="completed", technical_complete=True))
        with self.assertRaises(REFUSAL):
            self.event()

    def test_failed_ci_relays_failure(self):
        self.pr("failed")
        self.archive()
        result = self.transfer(approval=self.approved())["event"]
        self.assertEqual(result["status"], "failed")
        self.assertFalse(result["technical_complete"])
        self.assertIsNone(result["prompt_reference"])

    def run_row(self, status="completed", conclusion="success"):
        return {"databaseId": 12, "event": "push", "headSha": HEAD, "headBranch": BRANCH,
                "headRepository": REPO, "status": status, "conclusion": conclusion,
                "url": f"https://github.com/{REPO}/actions/runs/12"}

    def test_workflow_ci_scopes_and_missing_evidence(self):
        row = self.run_row()
        for rows, expected in [
                ([row], "passed"), ([dict(row, headBranch="main")], "none"),
                ([dict(row, headSha="9" * 40)], "none"), ([dict(row, headRepository="fork/repo")], "none"),
                ([dict(row, headRepository=None)], "unknown"), ([], "none"),
                ([self.run_row("in_progress", None)], "pending"), ([self.run_row(conclusion="failure")], "failed"),
                (None, "unknown"), ([row] * 100, "unknown")]:
            with self.subTest(expected=expected):
                self.assertEqual(task_handoff.workflow_ci(rows, BRANCH, HEAD), expected)

    def test_producer_status_follows_branch_workflows(self):
        for row, ci, status in [(self.run_row("in_progress", None), "pending", "awaiting_review"),
                                (self.run_row(conclusion="failure"), "failed", "failed"),
                                (self.run_row(conclusion="neutral"), "unknown", "blocked")]:
            with self.subTest(status=status):
                self.obs["github"].update(runs=[row], workflow_ci=ci)
                record = build_handoff(self.spec, self.obs, [])
                self.assertEqual(record["status"], status)
                self.assertIs(record["technical_complete"], False)
                self.assertIsNone(record["generated_prompt"])

    def test_historical_completed_claim_rejects_conflicting_branch_ci(self):
        for with_pr in (False, True):
            for ci in ("pending", "failed"):
                with self.subTest(with_pr=with_pr, ci=ci):
                    self.base = self.root / f"branch-ci-{with_pr}-{ci}"
                    self.base.mkdir()
                    self.spec, self.obs = inputs()
                    if with_pr:
                        self.pr("passed")
                    row = self.run_row("in_progress", None) if ci == "pending" else self.run_row(conclusion="failure")
                    self.obs["github"]["runs"] = [row]
                    snap = self.archive()
                    self.assertTrue(snap["technical_complete"])  # Historical PR-only evaluation.
                    with self.assertRaises(REFUSAL):
                        self.event()

    def test_main_workflow_for_same_sha_cannot_block_task_branch(self):
        self.obs["github"]["runs"] = [dict(self.run_row(conclusion="failure"), headBranch="main")]
        self.archive()
        event = self.event()
        self.assertTrue(event["technical_complete"])
        self.assertEqual(event["ci"], "none")

    def test_interrupted_blocked_and_waiting_authorization_remain_distinct(self):
        for change, expected in [("paused", "interrupted"), ("denied", "awaiting_authorization"),
                                 ("out_of_scope", "blocked")]:
            with self.subTest(expected=expected):
                self.spec, self.obs = inputs()
                if change == "paused":
                    self.spec["event"] = "paused"
                elif change == "denied":
                    self.spec["authorization"]["granted"] = False
                else:
                    self.obs["git"]["changes"] = [{"path": "outside.md", "status": " M"}]
                self.archive()
                event = self.event()
                self.assertEqual(event["status"], expected)
                self.assertFalse(event["technical_complete"])
                self.assertTrue(event["blocked_reason"])

    def test_unknown_outgoing_fields_and_free_text_refused(self):
        self.archive()
        event = self.event()
        for field in ("private_note", "blocked_reason", "branch"):
            with self.subTest(field=field), self.assertRaises(REFUSAL):
                relay_event.validate_event(dict(event, **{field: PRIVATE}))

    def test_source_digest_and_tampered_archive(self):
        snap = self.archive()
        with self.assertRaises(REFUSAL):
            relay_event.load_event(self.base, TASK, snap["sequence"], "0" * 64)
        archive, = (self.base / "history").glob("*.json")
        snap["reason"] = "fixture tamper"
        archive.write_text(json.dumps(snap), encoding="utf-8")
        with self.assertRaises(REFUSAL):
            self.event()

    def test_superseded_source_is_rejected(self):
        self.archive()
        prior = self.key
        self.spec["event"] = "paused"
        self.archive()
        self.assertEqual(self.event()["status"], "interrupted")
        with self.assertRaises(REFUSAL):
            relay_event.load_event(*prior)

    def test_approval_binds_exact_event_before_any_post(self):
        self.archive()
        first = self.approved()
        self.spec["event"] = "paused"
        self.archive()
        for incorrect in (None, first, "yes"):
            with self.subTest(incorrect=incorrect), self.assertRaises(REFUSAL):
                self.transfer(approval=incorrect)
        self.assertEqual(self.remote.posts, 0)

    def test_wrong_authenticated_publisher(self):
        self.archive()
        self.remote.actor = OWNER + 1
        with self.assertRaises(REFUSAL):
            self.transfer(approval=self.approved())
        self.assertEqual(self.remote.posts, 0)

    def test_duplicate_trigger_does_not_change_comment(self):
        self.archive()
        approval = self.approved()
        first = self.transfer(approval=approval)
        raw = self.remote.path.read_bytes()
        self.assertEqual(self.transfer(approval=approval), first)
        self.assertEqual(self.remote.path.read_bytes(), raw)
        self.assertEqual(self.remote.posts, 1)

    def test_same_task_and_sequence_conflicting_event_never_overwrites(self):
        self.archive()
        first = self.transfer(approval=self.approved())["event"]
        original = self.remote.path.read_bytes()
        self.base = self.root / "divergent-archive"
        self.base.mkdir()
        self.spec["event"] = "paused"
        self.archive()
        conflicting = self.event()
        self.assertEqual(conflicting["sequence"], first["sequence"])
        self.assertEqual(conflicting["event_id"], first["event_id"])
        self.assertNotEqual(relay_event.event_digest(conflicting), relay_event.event_digest(first))
        with self.assertRaises(REFUSAL):
            self.transfer(approval=self.approved())
        self.assertEqual(self.remote.posts, 1)
        self.assertEqual(self.remote.path.read_bytes(), original)

    def test_read_timeout_before_post_can_retry(self):
        self.archive()
        approval = self.approved()
        self.remote.disconnect_before_list = True
        with self.assertRaises(REFUSAL):
            self.transfer(approval=approval)
        self.assertEqual(self.remote.posts, 0)
        self.remote.disconnect_before_list = False
        self.transfer(approval=approval)
        self.assertEqual(self.remote.posts, 1)

    def test_unknown_delivery_never_blindly_resends(self):
        self.archive()
        approval = self.approved()
        self.remote.unknown_delivery = True
        with self.assertRaises(REFUSAL):
            self.transfer(approval=approval)
        self.remote.unknown_delivery = False
        with self.assertRaises(REFUSAL):
            self.transfer(approval=approval)
        self.assertEqual(self.remote.posts, 1)

    def test_committed_comment_with_lost_receipt_recovers_in_new_process(self):
        self.archive()
        approval = self.approved()
        self.remote.disconnect_after_post = True
        try:
            self.transfer(approval=approval)
        except REFUSAL:
            pass  # Both immediate reconciliation and reconciliation at restart are safe.
        self.assertEqual(self.remote.posts, 1)
        args = [sys.executable, "-B", str(Path(__file__).resolve()), "--recover",
                str(self.root), str(self.key[2]), self.key[3], approval]
        child = subprocess.run(args, capture_output=True, timeout=30, encoding="utf-8",
                               env={**os.environ, "PYTHONUTF8": "1"})
        self.assertEqual(child.returncode, 0, child.stderr)
        result = json.loads(child.stdout)
        self.assertEqual(result["posts"], 0)
        self.assertEqual(result["receipt"]["event"], self.event())
        self.remote.disconnect_before_list = False
        self.assertEqual(len(self.remote.comments()), 1)

    def test_superseded_intent_reconciles_without_republishing(self):
        self.archive()
        original = self.event()
        old_key, approval = self.key, self.approved()
        self.remote.disconnect_after_post = True
        with self.assertRaises(REFUSAL):
            self.transfer(approval=approval)
        self.spec["event"] = "paused"
        self.archive()
        self.remote.disconnect_before_list = False
        self.assertGreater(self.key[2], old_key[2])
        with self.assertRaises(REFUSAL):
            relay_issue.transfer(*old_key, approval=approval, client=self.remote)
        with self.assertRaises(REFUSAL):
            relay_issue.reconcile(TASK, old_key[2], "0" * 64, client=self.remote, base=self.base)
        receipt_path = self.journal / (original["event_id"] + ".receipt.json")
        self.assertFalse(receipt_path.exists())
        first = relay_issue.reconcile(TASK, old_key[2], old_key[3], client=self.remote, base=self.base)
        self.assertEqual(first["event"], original)
        self.assertEqual(first["comment_id"], self.remote.comments()[0]["id"])
        raw_receipt = receipt_path.read_bytes()
        receipt = json.loads(raw_receipt)
        self.assertEqual(receipt["state"], "published")
        self.assertEqual(receipt["event"], original)
        self.assertEqual(receipt["event_sha256"], relay_event.event_digest(original))
        self.assertEqual(receipt["comment_id"], first["comment_id"])
        self.assertEqual(relay_issue.reconcile(TASK, old_key[2], old_key[3],
                                               client=self.remote, base=self.base), first)
        self.assertEqual(receipt_path.read_bytes(), raw_receipt)
        self.assertEqual(self.remote.posts, 1)

    def test_comment_edit_duplicate_owner_and_wrong_issue_refused(self):
        self.archive()
        row = comment(relay_event.body_for(self.event()))
        duplicate = comment(row["body"], number=301)
        for rows in ([dict(row, updated_at="2026-12-10T00:00:00Z")],
                     [row, duplicate], [dict(row, issue_url=ISSUE_API + "0")],
                     [dict(row, body=row["body"].replace(HEAD, "8" * 40))]):
            with self.subTest(case=rows[0]["id"]):
                self.remote.replace(rows)
                with self.assertRaises(REFUSAL):
                    self.transfer(read_only=True)
        self.assertEqual(self.remote.posts, 0)

    def test_forged_author_and_unrelated_comment_are_not_receipts(self):
        self.archive()
        row = comment(relay_event.body_for(self.event()))
        self.remote.replace([dict(row, user={"login": "stagnantwater657", "id": OWNER + 1}),
                             comment("Discuss the status", number=301)])
        with self.assertRaises(REFUSAL):
            self.transfer(read_only=True)
        self.assertEqual(self.remote.posts, 0)

    def test_remote_consumer_requires_independent_digest(self):
        self.archive()
        event = self.event()
        self.remote.replace([comment(relay_event.body_for(event))])
        with self.assertRaises(REFUSAL):
            relay_issue.consume(TASK, event["sequence"], "0" * 64, client=self.remote)
        self.assertEqual(self.remote.posts, 0)

    def test_reserved_sequence_cannot_be_published_after_deletion_or_replacement(self):
        for state in ("running", "paused", "running", "paused"):
            self.spec["event"] = state
            self.archive()
        branch = "codex/phase-c-github-handoff"
        self.spec.update(task_id=LEGACY_TASK, phase="Automation Phase C", branch=branch,
                         event="finished", test_profiles=["phase-b", "phase-c"])
        self.obs["git"]["branch"] = branch
        self.obs["tests"].append(dict(self.obs["tests"][0], name="phase-c",
                                 command=["python", "-B", "tests/automation_phase_c_test.py"]))
        self.archive()
        event = self.event()
        self.assertEqual((event["task_id"], event["sequence"]), (LEGACY_TASK, 5))
        replacement = comment(LEGACY_BODY, LEGACY_COMMENT_ID + 1)
        for rows in ([], [replacement], [legacy_row()]):
            with self.subTest(ids=[row["id"] for row in rows]):
                self.remote.replace(rows)
                with self.assertRaises(REFUSAL):
                    self.transfer(approval=self.approved())
                self.assertEqual(self.remote.posts, 0)

    def test_github_publish_requires_transport_approval_before_claim(self):
        self.archive()
        gh = OfflineGh()
        gh.pages = [[]]
        with patch.object(subprocess, "run", gh.run), self.assertRaises(REFUSAL):
            relay_issue.transfer(*self.key, approval=self.approved(), client=relay_issue.GitHub())
        self.assertEqual(gh.posts, [])
        self.assertEqual(list(self.journal.iterdir()), [])

    def test_custom_consumer_requires_explicit_boolean_edit_evidence(self):
        self.archive()
        event = self.event()
        key = (TASK, event["sequence"], relay_event.event_digest(event))
        row = comment(relay_event.body_for(event))
        self.remote.replace([row])
        without_edit_check = SimpleNamespace(comments=self.remote.comments)
        with self.assertRaises(REFUSAL):
            relay_issue.consume(*key, client=without_edit_check)
        approval = self.approved()
        for verdict in (False, None, 1, "yes"):
            with self.subTest(verdict=verdict):
                self.remote.replace([dict(row, fixture_unedited=verdict)])
                with self.assertRaises(REFUSAL):
                    relay_issue.consume(*key, client=self.remote)
                with self.assertRaises(REFUSAL):
                    self.transfer(approval=approval)
                self.assertEqual(list(self.journal.iterdir()), [])
                self.assertEqual(self.remote.posts, 0)
        self.remote.replace([row])
        self.assertIs(self.remote.unedited(row), True)
        self.assertEqual(relay_issue.consume(*key, client=self.remote)["event"], event)
        self.assertEqual(self.remote.posts, 0)

    def test_custom_publisher_checks_adapter_before_identity_intent_or_post(self):
        self.archive()
        approval = self.approved()
        capabilities = {"missing edit check": {"require_graphql_approval": self.remote.require_graphql_approval},
                        "missing permission check": {"unedited": self.remote.unedited}}
        for verdict in (False, None, 1, "yes"):
            capabilities[f"permission {verdict!r}"] = {
                "unedited": self.remote.unedited, "require_graphql_approval": Mock(return_value=verdict)}
        for case, methods in capabilities.items():
            with self.subTest(case=case):
                client = SimpleNamespace(identity=Mock(wraps=self.remote.identity),
                                         create=self.remote.create, comments=self.remote.comments, **methods)
                with self.assertRaises(REFUSAL):
                    relay_issue.transfer(*self.key, approval=approval, client=client)
                client.identity.assert_not_called()
                self.assertEqual(self.remote.posts, 0)
                self.assertEqual(list(self.journal.iterdir()), [])

    def test_recorded_comment_cannot_be_replaced_with_identical_body(self):
        self.archive()
        first = self.transfer(approval=self.approved())
        original, = self.remote.comments()
        receipt = self.journal / (first["event"]["event_id"] + ".receipt.json")
        recorded = receipt.read_bytes()
        for rows in ([], [comment(original["body"], original["id"] + 1)]):
            self.remote.replace(rows)
            for options in ({"read_only": True}, {"approval": self.approved()}):
                with self.subTest(rows=len(rows), operation=next(iter(options))), self.assertRaises(REFUSAL):
                    self.transfer(**options)
            self.assertEqual(receipt.read_bytes(), recorded)
            self.assertEqual(self.remote.posts, 1)


class HistoricalReceiptTests(unittest.TestCase):
    def setUp(self):
        self.gh = OfflineGh()
        transport = patch.object(subprocess, "run", self.gh.run)
        transport.start()
        self.addCleanup(transport.stop)

    def consume(self, *, checksum=LEGACY_EVENT_SHA, sequence=5, client=None):
        if client is None:
            client = relay_issue.GitHub(allow_graphql_post=True)
        return relay_issue.consume(LEGACY_TASK, sequence, checksum, client=client)

    def test_original_multiline_receipt_and_independent_pins(self):
        raw_pin = "a645d7544672eae74683ec6ec9ce1026c862e5c0ff311918dcbf950192e021d8"
        self.assertEqual(hashlib.sha256(LEGACY_BODY.encode("utf-8")).hexdigest(), raw_pin)
        expected = legacy_event()
        canonical = json.dumps(expected, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        self.assertEqual(hashlib.sha256(canonical.encode("utf-8")).hexdigest(), LEGACY_EVENT_SHA)
        self.gh.pages = [[comment("Ordinary discussion")], [legacy_row()]]
        receipt = self.consume()
        self.assertEqual(receipt, {"event": expected, "comment_id": LEGACY_COMMENT_ID,
                                   "url": legacy_row()["html_url"]})
        self.assertEqual(len(self.gh.posts), 1)
        self.assertIn("graphql", self.gh.posts[0])
        for checksum in (raw_pin, "0" * 64):
            with self.subTest(checksum=checksum), self.assertRaises(REFUSAL):
                self.consume(checksum=checksum)
        with self.assertRaises(REFUSAL):
            self.consume(sequence=6)

    def test_reformatted_copied_and_edited_legacy_comments_are_refused(self):
        row = legacy_row()
        other_id = LEGACY_COMMENT_ID + 1
        different_author = {"id": OWNER + 1, "login": "stagnantwater657"}
        modern_marker = f"<!-- ekiden-relay-v1 {legacy_event()['event_id']} -->"
        for name, rows in {
                "deleted": [], "reposted": [comment(LEGACY_BODY, other_id)],
                "duplicate legacy body": [row, comment(LEGACY_BODY, other_id)],
                "wrong author": [dict(row, user=different_author)],
                "wrong issue": [dict(row, issue_url=ISSUE_API + "0")],
                "wrong permalink": [dict(row, html_url=f"{ISSUE}#issuecomment-{other_id}")],
                "different marker": [dict(row, body=LEGACY_BODY.replace(LEGACY_BODY.splitlines()[0], modern_marker))],
                "reported digest": [dict(row, body=LEGACY_BODY.replace(LEGACY_EVENT_SHA, "1" * 64))],
                "event identity": [dict(row, body=LEGACY_BODY.replace(legacy_event()["event_id"], "1" * 64))],
                "sequence": [dict(row, body=LEGACY_BODY.replace('"sequence": 5', '"sequence": 6'))],
                "trailing line": [dict(row, body=LEGACY_BODY + "\n")],
                "CRLF": [dict(row, body=LEGACY_BODY.replace("\n", "\r\n"))],
                "edit timestamp": [dict(row, updated_at="2026-12-09T07:14:03Z")]}.items():
            with self.subTest(case=name), self.assertRaises(REFUSAL):
                self.gh.pages = [rows]
                self.consume()

    def test_canonical_copy_conflicts_across_pages_in_either_order(self):
        original = legacy_row()
        event = legacy_event()
        for item in (event, dict(event, delivery_fingerprint="b" * 64)):
            modern = comment(relay_event.body_for(item), LEGACY_COMMENT_ID + 1)
            for pages in ([[original], [modern]], [[modern], [original]], [[modern]]):
                self.gh.pages = pages
                for checksum in {relay_event.event_digest(item), LEGACY_EVENT_SHA}:
                    with self.subTest(pages=len(pages), checksum=checksum), self.assertRaises(REFUSAL):
                        self.consume(checksum=checksum)
        self.gh.pages = [[dict(original, body=relay_event.body_for(event))]]
        with self.assertRaises(REFUSAL):
            self.consume()

    def test_consume_cli_requires_explicit_graphql_authorization(self):
        args = ["relay_issue.py", "consume", "--task", LEGACY_TASK, "--sequence", "5",
                "--event-digest", LEGACY_EVENT_SHA]
        with patch.object(sys, "argv", args), self.assertRaises(REFUSAL):
            relay_issue.main()
        self.assertEqual(self.gh.posts, [])
        with patch.object(sys, "argv", [*args, "--allow-graphql-post"]), redirect_stdout(StringIO()) as out:
            relay_issue.main()
        self.assertEqual(json.loads(out.getvalue())["comment_id"], LEGACY_COMMENT_ID)
        self.assertEqual(len(self.gh.posts), 1)
        self.assertIn("graphql", self.gh.posts[0])

    def test_graphql_requires_matching_issue_comment_and_explicit_pristine_state(self):
        node = self.gh.node
        bad = [None, {}, {"data": None}, {"data": {}}, {"data": {"node": None}},
               {"errors": [{"message": "inaccessible"}]},
               {"errors": [{"message": "partial result"}], "data": {"node": node}},
               {"data": {"__schema": {"types": ["IssueComment"]}}}]
        bad.extend({"data": {"node": {k: v for k, v in node.items() if k != field}}}
                   for field in node)
        bad.extend({"data": {"node": dict(node, **change)}} for change in (
            {"id": "other-node"}, {"url": ISSUE}, {"__typename": "PullRequestReviewComment"},
            {"lastEditedAt": legacy_row()["created_at"]}))
        for document in bad:
            with self.subTest(document=document), self.assertRaises(REFUSAL):
                self.gh.graphql = document
                self.consume()

    def test_graphql_timeout_can_retry_by_reading_the_same_comment(self):
        self.gh.graphql = subprocess.TimeoutExpired("gh", 45)
        with self.assertRaises((*REFUSAL, subprocess.TimeoutExpired)):
            self.consume()
        self.gh.graphql = {"data": {"node": self.gh.node}}
        self.assertEqual(self.consume()["comment_id"], LEGACY_COMMENT_ID)
        self.assertEqual(len(self.gh.posts), 2)
        self.assertTrue(all("graphql" in request for request in self.gh.posts))


def recover(args):
    root, sequence, pinned, approval = args
    root = Path(root)
    remote = OfflineIssue(root / "issue.json")
    with patch.object(relay_issue, "journal_directory", return_value=root / "journal"):
        receipt = relay_issue.transfer(root / "handoff", TASK, int(sequence), pinned,
                                       approval=approval, client=remote)
    print(json.dumps({"posts": remote.posts, "receipt": receipt}))


if __name__ == "__main__":
    if sys.argv[1:2] == ["--recover"]:
        recover(sys.argv[2:])
    else:
        unittest.main(verbosity=2)
