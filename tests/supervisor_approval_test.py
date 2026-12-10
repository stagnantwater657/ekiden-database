"""Exercise private approval with a temporary ledger. No command is dispatched."""
from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from automation_phase_b_test import accepted_inputs, build_handoff
from supervisor_approval import claim
from task_store import digest, publish


class ApprovalTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.archive = self.home / "archive"
        self.decisions = self.home / "decisions"
        self.repo = self.home / "checkout"
        for p in (self.archive, self.decisions, self.repo):
            p.mkdir()
        spec, obs = accepted_inputs()
        spec["candidates"][0]["files"] = ["notes.md"]
        self.source = publish(self.archive, lambda history: build_handoff(spec, obs, history))
        self.candidate = self.source["next_task"]["id"]
        self.raw = self.source["generated_prompt"].encode()
        self.draft = self.decisions / (self.candidate + ".md")
        self.draft.write_bytes(self.raw)
        self.approval = {"candidate_id": self.candidate, "source_task_id": self.source["task_id"],
                         "granted": True, "prompt_sha256": sha256(self.raw).hexdigest(),
                         "delivery_fingerprint": obs["git"]["fingerprint"], "source_digest": digest(self.source),
                         "head": obs["git"]["head"], "branch": spec["branch"], "files": ["notes.md"],
                         "expires_at": "2099-01-01T00:00:00Z"}
        env = patch.dict(os.environ, {"HOME": str(self.home), "USERPROFILE": str(self.home)})
        env.start()
        self.addCleanup(env.stop)
        git = patch("supervisor_approval.git", side_effect=lambda root, cmd, *args:
                    (self.approval["head"] if cmd == "rev-parse" else self.approval["branch"]).encode())
        self.origin = patch("task_handoff.git", return_value=b"https://github.com/stagnantwater657/ekiden-database.git")
        self.origin_mock = self.origin.start()
        self.addCleanup(self.origin.stop)
        git.start()
        self.addCleanup(git.stop)

    def decide(self, **changes):
        data = dict(self.approval, **changes)
        raw = json.dumps(data).encode()
        (self.decisions / (self.candidate + ".approval.json")).write_bytes(raw)
        return sha256(raw).hexdigest()

    def consume(self, pin):
        return claim(self.archive, self.decisions, self.source["task_id"], self.candidate, pin, self.repo)

    def test_separate_review_proposal_is_claimed_only_once(self):
        self.candidate = "new-fixture"
        self.approval["candidate_id"] = self.candidate
        (self.decisions / "new-fixture.md").write_bytes(self.raw)
        pin = self.decide()
        self.assertEqual(self.consume(pin)["state"], "claimed")
        with self.assertRaisesRegex(ValueError, "already claimed"):
            self.consume(pin)

    def test_wrong_origin_or_case_alias_cannot_claim(self):
        pin = self.decide()
        self.origin_mock.return_value = b"https://github.com/foreign/ekiden-database.git"
        with self.assertRaisesRegex(ValueError, "Origin"):
            self.consume(pin)
        self.origin_mock.return_value = b"https://github.com/stagnantwater657/ekiden-database.git"
        self.candidate = self.candidate.upper()
        (self.decisions / (self.candidate + ".md")).write_bytes(self.raw)
        with self.assertRaisesRegex(ValueError, "spelling"):
            self.consume(self.decide(candidate_id=self.candidate))
        self.assertFalse(any((self.home / ".ekiden-supervisor").rglob("*.json")))

    def test_missing_negative_stale_or_misbound_decisions_stop(self):
        with self.assertRaises(ValueError):
            self.consume("0" * 64)
        for change in ({"granted": False}, {"source_task_id": "other"}, {"candidate_id": "other"},
                       {"expires_at": "2000-01-01T00:00:00Z"}, {"source_digest": "0"*64},
                       {"prompt_sha256": "0"*64}, {"delivery_fingerprint": "0"*64}, {"files": ["../outside"]},
                       {"files": ["private.md"]}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.consume(self.decide(**change))
        with self.assertRaises(ValueError):
            self.consume("9" * 64)
        (self.decisions / (self.candidate + ".revoked")).touch()
        with self.assertRaisesRegex(ValueError, "revoked"):
            self.consume(self.decide())
        self.assertFalse((self.home / ".ekiden-supervisor" / "claims").exists())

    def test_selected_candidate_and_its_outbox_must_agree(self):
        pin = self.decide()
        attachment = self.archive / self.source["prompt_path"]
        attachment.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "outbox differs"):
            self.consume(pin)
        attachment.write_bytes(self.raw)
        self.assertEqual(self.consume(pin)["files"], ["notes.md"])

    def test_selected_handoff_candidate_requires_the_archived_bytes(self):
        self.draft.write_bytes(b"unreviewed replacement")
        with self.assertRaisesRegex(ValueError, "Selected handoff proposal"):
            self.consume(self.decide(prompt_sha256=sha256(self.draft.read_bytes()).hexdigest()))


if __name__ == "__main__":
    unittest.main()
