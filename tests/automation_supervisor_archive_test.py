"""Verify private handoff interoperability in disposable repositories."""

import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from automation_phase_b_test import accepted_inputs
import task_handoff as handoff
from task_decision import build_handoff
from task_store import digest, encode, load_history, publish, restore, verify_supervisor_archives

ROOT = Path(__file__).resolve().parents[1]


class PrivateArchiveTests(unittest.TestCase):
    def setUp(self):
        sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        self.top = Path(sandbox.name).resolve()
        self.repo = self.top / "checkout"
        self.repo.mkdir()
        self.git("init", "-qb", "fixture-branch")
        base = self.repo / handoff.BASE
        base.mkdir(parents=True)
        (base / "phase-a-state.json").write_text('{"task":"archive fixture","status":"completed"}')
        (base.parent / "PROJECT_PLAN.md").write_text("fixture plan")
        (self.repo / "notes.md").write_text("delivery")
        (self.repo / ".gitignore").write_text("/" + handoff.PRIVATE + "/\n")
        self.git("add", ".")
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "commit", "-qm", "isolated baseline")
        self.external = self.top / "private"
        self.external.mkdir()
        self.spec, self.obs = accepted_inputs()
        self.spec.update(baseline_sha=self.git("rev-parse", "HEAD").strip(), target="local_review")
        self.raw = b"Private candidate\r\nexact raw bytes.\r\n"
        self.candidate = self.spec["candidates"][0]["id"]
        self.spec["supervisor_draft"] = {"id": self.candidate, "sha256": hashlib.sha256(self.raw).hexdigest()}

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.repo, text=True)

    def prepare(self, external):
        base = self.external if external else self.repo / handoff.PRIVATE
        base.mkdir(parents=True, exist_ok=True)
        (base / (self.candidate + ".md")).write_bytes(self.raw)
        if external:
            descriptor = base / "task.json"
        else:
            logical = handoff.BASE + "/tasks/fixture.json"
            self.spec["record_path"] = logical
            self.spec["authorization"]["files"].append(logical)
            self.spec["agents"][0]["scope"].append(logical)
            descriptor = handoff.task_path(self.repo, logical, base)
        descriptor.parent.mkdir(exist_ok=True)
        descriptor.write_bytes(encode(self.spec))
        return base, descriptor

    def bound_record(self):
        (self.external / (self.candidate + ".md")).write_bytes(self.raw)
        record = build_handoff(self.spec, self.obs, [])
        return handoff.attach_supervisor_draft(record, self.spec, self.external)

    def cli(self, action, args):
        with patch.object(sys, "argv", ["task_handoff", action, "--json", *args]), patch("builtins.print") as out:
            handoff.main()
        return json.loads(out.call_args.args[0])

    def exercise_mode(self, external):
        base, descriptor = self.prepare(external)
        args = ["--private-dir", str(base)] if external else ["--task", self.spec["record_path"]]
        with patch.object(Path, "cwd", return_value=self.repo), \
             patch.object(handoff, "github_snapshot", return_value=self.obs["github"]), \
             patch.object(handoff, "test_receipts") as run_tests:
            obs = self.cli("inspect", args)
            self.assertEqual(obs["git"]["changes"], [])
            fp = obs["git"]["fingerprint"]
            for review in self.spec["reviews"].values():
                review["fingerprint"] = fp
            descriptor.write_bytes(encode(self.spec))
            run_tests.return_value = [dict(self.obs["tests"][0], fingerprint=fp)]
            archived = self.cli("finish", args)
            self.assertEqual(archived["status"], "awaiting_review")
            self.assertTrue(archived["technical_complete"])
            self.assertEqual(archived["evidence"]["supervisor_draft"], {
                "parent_task_id": self.spec["task_id"], "candidate_id": self.candidate,
                "sha256": hashlib.sha256(self.raw).hexdigest(), "delivery_fingerprint": fp,
            })
            self.assertEqual(self.cli("finish", args), archived)
            (base / archived["prompt_path"]).unlink()
            self.assertEqual(self.cli("show", args), archived)
            self.assertEqual((base / archived["prompt_path"]).read_bytes(), self.raw)
            self.assertEqual(load_history(base), [archived])
            self.assertEqual(self.git("status", "--porcelain"), "")

    def test_phase_c_default_finish_and_recovery(self):
        self.exercise_mode(False)

    def test_external_finish_and_recovery(self):
        self.exercise_mode(True)

    def test_default_rejects_staged_draft_even_in_ignored_archive(self):
        base, _ = self.prepare(False)
        self.git("add", "-f", "--", (base / (self.candidate + ".md")).relative_to(self.repo).as_posix())
        with self.assertRaisesRegex(ValueError, "indexed"):
            handoff.git_snapshot(self.repo, self.spec)

    def test_paths_cannot_escape_either_archive(self):
        for base in (self.external, self.repo / handoff.PRIVATE):
            for name in ("../outside", "/outside", "C:/other", ".git/config", "x/../../out",
                         "con", "test:stream", ".git./config", "nested\\alias"):
                with self.subTest(base=base.name, name=name), self.assertRaises(ValueError):
                    handoff.safe_file(base, name)
            with self.assertRaises(ValueError):
                handoff.draft_bytes(base, {"id": "../other", "sha256": "0" * 64})

    def test_linked_private_directory_and_outbox_are_refused(self):
        row = publish(self.external, lambda _: self.bound_record())
        attachment = self.external / row["prompt_path"]
        target = self.top / "outside"
        attachment.parent.rename(target)
        if os.name == "nt":
            subprocess.run(["cmd", "/c", "mklink", "/J", str(attachment.parent), str(target)],
                           check=True, capture_output=True)
        else:
            attachment.parent.symlink_to(target, target_is_directory=True)
        for operation in (lambda: handoff.private_directory(attachment.parent),
                          lambda: verify_supervisor_archives(self.external, load_history(self.external)),
                          lambda: restore(self.external)):
            with self.assertRaises(ValueError):
                operation()
        self.assertEqual((target / attachment.name).read_bytes(), self.raw)

    def test_rehashed_record_with_wrong_binding_or_wrong_signer_refused(self):
        archived = publish(self.external, lambda _: self.bound_record())
        original, = (self.external / "history").iterdir()
        original.unlink()
        mutations = [
            ("parent_task_id", "wrong-parent"), ("candidate_id", "wrong-candidate"),
            ("sha256", "f" * 64), ("delivery_fingerprint", "e" * 64),
        ]
        for field, value in mutations + [("auditor", None), ("tester", None)]:
            altered = copy.deepcopy(archived)
            if value is None:
                altered["audit_results"].pop(field)
            else:
                altered["evidence"]["supervisor_draft"][field] = value
            path = original.with_name(f"00000001-{digest(altered)}.json")
            path.write_bytes(encode(altered))
            with self.subTest(field=field), self.assertRaises(ValueError):
                load_history(self.external)
            path.unlink()

    def test_exact_outbox_bytes_are_required_and_never_overwritten(self):
        archived = publish(self.external, lambda _: self.bound_record())
        attachment = self.external / archived["prompt_path"]
        altered = self.raw.replace(b"\r\n", b"\n")
        attachment.write_bytes(altered)
        with self.assertRaises(ValueError):
            verify_supervisor_archives(self.external, load_history(self.external))
        with self.assertRaises(ValueError):
            restore(self.external)
        self.assertEqual(attachment.read_bytes(), altered)

    def cold_review(self, archive):
        return subprocess.run([sys.executable, "-B", str(ROOT / "scripts/automation/supervisor_review.py"),
                               "--archive", str(archive), "--initial"], capture_output=True)

    def test_public_phase_b_history_restores_with_independent_signers(self):
        archive = ROOT / "docs/automation"
        history = load_history(archive)
        accepted = next(row for row in history if row["technical_complete"])
        self.assertEqual(accepted["task_id"], "phase-b-completion-handoff")
        self.assertNotIn("supervisor_draft", accepted["evidence"])
        result = self.cold_review(archive)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["cursor"], digest(history[-1]))

    def test_cold_review_checks_ordinary_outbox_and_accepts_git_line_endings(self):
        archived = publish(self.external, lambda history: build_handoff(self.spec, self.obs, history))
        path = self.external / archived["prompt_path"]
        path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
        self.assertEqual(self.cold_review(self.external).returncode, 0)
        path.write_bytes(b"unrelated private attachment")
        self.assertNotEqual(self.cold_review(self.external).returncode, 0)
        self.assertEqual(path.read_bytes(), b"unrelated private attachment")
        path.unlink()
        self.assertNotEqual(self.cold_review(self.external).returncode, 0)
        self.assertFalse(path.exists())

    def test_cold_review_rejects_plain_archive_with_missing_or_misbound_signers(self):
        archived = publish(self.external, lambda history: build_handoff(self.spec, self.obs, history))
        original, = (self.external / "history").iterdir()
        original.unlink()
        cases = ("missing-auditor", "missing-tester", "wrong-fingerprint", "shared-id",
                 "shared-thread", "write-scope", "wrong-role", "incomplete", "empty-result")
        for case in cases:
            altered = copy.deepcopy(archived)
            reviews = altered["audit_results"]
            assignments = {agent["role"]: agent for agent in altered["agent_assignments"]}
            tester = assignments["tester"]
            if case.startswith("missing-"):
                del reviews[case.removeprefix("missing-")]
            elif case == "wrong-fingerprint":
                reviews["auditor"]["fingerprint"] = "1" * 64
            elif case == "shared-id":
                tester["id"] = reviews["tester"]["id"] = assignments["auditor"]["id"]
            elif case == "shared-thread":
                tester["thread_id"] = assignments["auditor"]["thread_id"] = "same-thread"
            elif case == "write-scope":
                tester["scope"] = ["notes.md"]
            elif case == "wrong-role":
                tester["role"] = "developer"
            elif case == "incomplete":
                tester["status"] = "running"
            else:
                tester["result"] = " "
            path = original.with_name(f"00000001-{digest(altered)}.json")
            path.write_bytes(encode(altered))
            with self.subTest(case=case):
                self.assertEqual(load_history(self.external), [altered])
                self.assertNotEqual(self.cold_review(self.external).returncode, 0)
            path.unlink()

    def test_capture_cannot_be_reused_after_interruption_or_for_another_task(self):
        self.spec["event"] = "interrupted"
        self.obs["trigger"] = {"kind": "exec-jsonl", "sha256": "7" * 64, "thread_id": "fixture"}
        collect = lambda history: build_handoff(self.spec, self.obs, history)
        original = publish(self.external, collect)
        self.assertEqual(publish(self.external, collect), original)
        self.spec["task_id"] = "another-task"
        with self.assertRaisesRegex(ValueError, "already archived"):
            publish(self.external, collect)
        self.spec.update(task_id=original["task_id"], event="finished")
        with self.assertRaisesRegex(ValueError, "already archived"):
            publish(self.external, collect)
        self.assertEqual(load_history(self.external), [original])

    def test_predecessor_requires_matching_task_and_private_digest(self):
        previous = publish(self.external, lambda _: self.bound_record())
        self.spec.update(task_id="follow-up", previous_task_id=previous["task_id"],
                         previous_source_digest=digest(previous))
        with patch.object(handoff, "github_snapshot", return_value=self.obs["github"]):
            observe = lambda: handoff.observation(self.repo, self.spec, False, archive=self.external)
            self.assertEqual(observe()["previous_phase"]["source"], digest(previous))
            self.spec["previous_task_id"] = "wrong-task"
            with self.assertRaisesRegex(ValueError, "predecessor"):
                observe()
            self.spec.update(previous_task_id=previous["task_id"], previous_source_digest="0" * 64)
            with self.assertRaisesRegex(ValueError, "predecessor"):
                observe()


if __name__ == "__main__":
    unittest.main(verbosity=2)
