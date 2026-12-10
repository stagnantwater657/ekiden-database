"""Exercise the Git boundary in disposable checkouts."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "automation"))
from task_handoff import PRIVATE, git_snapshot, private_archive, task_path
from task_store import publish


class PrivacyTests(unittest.TestCase):
    def setUp(self):
        sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        self.root = Path(sandbox.name).resolve() / "checkout"
        self.root.mkdir()
        self.git("init", "-q")
        self.public = self.root / "docs" / "automation"
        self.public.mkdir(parents=True)
        self.index = self.public / "task-handoff.json"
        self.index.write_text('{"historical":true}', encoding="utf-8")
        (self.public / "phase-a-state.json").write_text("{}", encoding="utf-8")
        (self.public.parent / "PROJECT_PLAN.md").write_text("plan", encoding="utf-8")
        (self.root / ".gitignore").write_bytes((ROOT / ".gitignore").read_bytes())
        self.git("add", "--all")
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "commit", "-qm", "Public baseline")

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root)

    def show(self):
        return subprocess.run([sys.executable, "-B", str(ROOT / "scripts/automation/task_handoff.py"),
                               "show", "--json"], cwd=self.root, capture_output=True,
                              env={**os.environ, "PYTHONUTF8": "1"})

    def test_empty_clone_cannot_rewrite_public_index(self):
        before = self.index.read_bytes()
        self.assertNotEqual(self.show().returncode, 0)
        self.assertEqual(self.index.read_bytes(), before)
        self.assertEqual(self.git("status", "--porcelain"), b"")

    def test_recovery_and_staging(self):
        before = self.index.read_bytes()
        base = private_archive(self.root)
        self.assertEqual(base, self.root / PRIVATE)
        prompt = "Offline fixture prompt\n"
        record = publish(base, lambda _: {"task_id":"fixture", "phase":"local", "task_title":"fixture",
            "status":"awaiting_review", "technical_complete":True, "generated_prompt":prompt,
            "next_task":{"id":"fixture-review"}})
        (base / "task-handoff.json").unlink()
        (base / record["prompt_path"]).unlink()
        result = self.show()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), record)
        self.assertEqual((base / record["prompt_path"]).read_bytes(), prompt.encode())
        self.assertEqual(self.index.read_bytes(), before)
        self.git("add", "--all")
        self.assertEqual(self.git("diff", "--cached", "--name-only"), b"")
        self.git("add", "-f", "--", PRIVATE + "/task-handoff.json")
        self.assertNotEqual(self.show().returncode, 0)

    def test_private_alias_and_unrecognized_files(self):
        base = private_archive(self.root)
        legacy = "docs/automation/tasks/sample.json"
        physical = PRIVATE + "/tasks/sample.json"
        self.assertEqual(task_path(self.root, legacy, base), self.root / physical)
        self.assertEqual(task_path(self.root, physical, base), self.root / physical)
        spec = {"baseline_sha":self.git("rev-parse", "HEAD").decode().strip(), "record_path":legacy,
                "authorization":{"files":[legacy]}, "agents":[]}
        path = self.root / physical
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(spec), encoding="utf-8")
        (base / "unexpected.txt").write_text("fixture", encoding="utf-8")
        snapshot = git_snapshot(self.root, spec)
        self.assertEqual(snapshot["missing_files"], [])
        self.assertEqual(snapshot["changes"], [{"path":PRIVATE + "/unexpected.txt", "status":"!!"}])
        self.index.write_text("public drift", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "archival"):
            git_snapshot(self.root, spec)


if __name__ == "__main__":
    unittest.main(verbosity=2)
