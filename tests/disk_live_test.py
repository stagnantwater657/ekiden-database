"""Offline deployment maintenance tests. Only the temporary state tree is writable."""
from contextlib import ExitStack
from copy import deepcopy
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from disk_maintenance_test import cache_row, dm, fixture, inv
import disk_live as live


def read(path):
    return json.loads(path.read_bytes())


class DeploymentLock(unittest.TestCase):
    def test_only_own_exclusive_flock_for_expected_file_is_accepted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "fd").mkdir()
            (root / "fdinfo").mkdir()
            fd = root / "fd" / "7"
            fd.touch()
            info = root / "fdinfo" / "7"
            lock = Mock()
            meta = lock.lstat.return_value = SimpleNamespace(
                st_dev=fd.stat().st_dev, st_ino=fd.stat().st_ino, st_uid=0, st_mode=stat.S_IFREG | 0o600)
            pid = os.getpid()
            line = f"lock:\t1: FLOCK  ADVISORY  WRITE {pid} 08:01:1234 0 EOF\n"
            with patch.object(inv, "LOCK", lock), patch.object(live, "Path", side_effect=lambda p: root / Path(p).name):
                for text in ("", line.replace("WRITE", "READ"), line.replace("FLOCK", "POSIX"),
                             line.replace(f" {pid} ", f" {pid + 1} ")):
                    info.write_text(text)
                    with self.subTest(text=text), self.assertRaises(ValueError):
                        live.assert_locked()
                info.write_text("pos:\t0\n" + line)
                live.assert_locked()
                meta.st_ino += 1
                with self.assertRaises(ValueError):
                    live.assert_locked()


class LiveMaintenance(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)

        def replace(module, name, *args, **kwargs):
            return stack.enter_context(patch.object(module, name, *args, **kwargs))

        self.data, _ = fixture()
        self.refs = self.data["records"]
        self.current = self.refs["current"]
        self.old = self.data["images"][-1]
        self.local, self.source = self.old["tags"]
        self.tags = {tag: i["id"] for i in self.data["images"] for tag in i["tags"]}
        self.state = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        home = self.state / "maintenance-v1"
        (home / "retired").mkdir(parents=True)
        (self.state / "ready").mkdir()
        replace(inv, "STATE", self.state)
        replace(live, "HOME", home)
        replace(live, "PENDING", home / "pending.json")
        replace(live, "LEDGER", home / "activations.json")
        # Simulate the root-owned Linux directory and the dispatcher's lock on all platforms.
        replace(os, "geteuid", return_value=0, create=True)
        replace(live, "safe_home")
        self.lock = replace(live, "assert_locked")
        replace(live, "sync_state")
        replace(live, "read_state", side_effect=read)
        replace(live, "free", side_effect=lambda: self.data["free"])
        replace(live.time, "time", return_value=self.data["timestamp"])
        replace(inv, "record", side_effect=lambda path: {**read(path), "mtime": int(path.stat().st_mtime)})
        replace(inv, "records", side_effect=self.records)
        replace(inv, "image_inventory", side_effect=lambda refs: deepcopy(self.data["images"]))
        self.cache = replace(inv, "cache_inventory", side_effect=lambda: deepcopy(self.data["cache"]))
        self.inventory = replace(inv, "inventory", side_effect=self.snapshot)
        self.journal = replace(inv, "journal_inventory", side_effect=AssertionError("host journal"))
        self.docker = replace(inv, "docker", side_effect=self.engine)
        self.run_command = replace(subprocess, "run", side_effect=self.prune)
        self.api = Mock(spec=["STATE", "healthy", "activate"], STATE=self.state)
        self.api.healthy.return_value = True

        self.ledger = []
        for row in self.refs["ready"]:
            path = self.ready(row["sha"])
            path.write_text(json.dumps(live.record_body(row)), encoding="utf-8")
            os.utime(path, (row["mtime"], row["mtime"]))
            self.ledger.append(dict(ready=deepcopy(row), ns=path.stat().st_mtime_ns, activated=row["mtime"]))
        live.store(live.LEDGER, self.ledger)
        self.expected = self.records()
        self.proof = self.ledger[-1]
        self.old_path = self.ready(self.old["revision"])
        self.archive = home / "retired" / f"{self.old['revision']}-{self.proof['ns']}.json"
        (self.item,), _ = live.proposals(self.data, self.ledger, "pre", "a" * 40)

    def tearDown(self):
        self.journal.assert_not_called()
        self.api.activate.assert_not_called()

    def ready(self, sha):
        return self.state / "ready" / (sha + ".json")

    def records(self):
        refs = deepcopy(self.refs)
        refs["ready"] = [r for r in refs["ready"] if self.ready(r["sha"]).exists()]
        return refs

    def snapshot(self, *, include_journals=True):
        self.assertFalse(include_journals)
        return {**deepcopy(self.data), "records": self.records(), "journals": None}

    def engine(self, *args, **kwargs):
        if args[:-1] == ("image", "inspect", "--format", "{{.Id}}"):
            return self.tags[args[-1]]
        if args == ("image", "ls", "-aq", "--no-trunc"):
            return "\n".join(self.tags.values())
        self.assertEqual(args[:-1], ("image", "rm", "--no-prune"))
        self.assertIn(args[-1], (self.source, self.local))
        self.assertEqual(read(live.PENDING)["image"]["id"], self.old["id"])
        self.assertTrue(self.archive.is_file())
        self.assertFalse(self.old_path.exists())
        key = self.tags.pop(args[-1])
        if key not in self.tags.values():
            self.data["images"].remove(self.old)

    def prune(self, command, **kwargs):
        key = read(live.PENDING)["cache_id"]
        self.assertEqual(command, [*inv.DOCKER, "buildx", "prune", "--builder", "ekiden-source",
                                   "--filter", "id=" + key, "--filter", "until=168h"])
        self.assertTrue(kwargs["check"])
        self.data["cache"] = [r for r in self.data["cache"] if r["id"] != key]

    def pre(self, sha="a" * 40):
        return live.on_deployment(self.api, "pre", sha)

    def post(self):
        return live.on_deployment(self.api, "post", self.current["sha"], live.record_body(self.current))

    def retire(self):
        live.retire(self.item, self.proof, self.expected, actor="pre")

    def test_lock_required_before_any_work(self):
        self.lock.side_effect = ValueError("unlocked")
        with self.assertRaisesRegex(ValueError, "unlocked"):
            self.pre()
        self.inventory.assert_not_called()
        self.docker.assert_not_called()
        self.run_command.assert_not_called()

    def test_partial_inventory_blocks_both_cleanup_paths(self):
        for change in [dict(errors={"builder": "timeout"}), dict(builder="other"), dict(same_disk=False)]:
            with self.subTest(change=change), patch.dict(self.data, change), self.assertRaises(ValueError):
                self.pre()
        self.assertTrue(self.old_path.is_file())
        self.assertEqual(read(live.LEDGER), self.ledger)
        self.run_command.assert_not_called()

    def test_pre_retires_only_two_exact_tags_and_does_not_repeat(self):
        original = self.old_path.read_bytes()
        tags = self.tags.copy()
        result = self.pre()
        self.inventory.assert_called_once_with(include_journals=False)
        self.assertEqual(result["images"], [self.old["id"]])
        removed = [c.args for c in self.docker.call_args_list if c.args[:2] == ("image", "rm")]
        self.assertEqual(removed, [("image", "rm", "--no-prune", t) for t in (self.source, self.local)])
        self.assertEqual(self.tags, {k: v for k, v in tags.items() if v != self.old["id"]})
        self.assertEqual(self.archive.read_bytes(), original)
        self.assertEqual(read(self.archive.with_suffix(".receipt"))["id"], self.old["id"])
        self.assertEqual(read(live.LEDGER), self.ledger[:-1])
        self.assertFalse(live.PENDING.exists())
        self.assertTrue(result["below_floor"] and result["alert"])
        self.assertEqual(result["after"], result["before"])
        repeated = self.pre()
        self.assertEqual((repeated["images"], repeated["cache"]), ([], []))
        self.run_command.assert_called_once()

    def test_enough_space_pre_skips_post_records_activation_and_reviews_images(self):
        self.data["free"] = dm.TARGET
        before = self.pre()
        self.assertEqual((before["images"], before["cache"]), ([], []))
        live.store(live.LEDGER, self.ledger[1:])
        after = self.post()
        self.assertEqual(after["images"], [self.old["id"]])
        self.assertEqual(read(live.LEDGER), self.ledger[:-1])
        self.run_command.assert_not_called()

    def test_unhealthy_mismatched_or_drifted_post_never_records_activation(self):
        live.store(live.LEDGER, self.ledger[1:])
        for condition in ("health", "rollback tag", "record"):
            with self.subTest(condition=condition), patch.dict(self.tags):
                self.api.healthy.return_value = condition != "health"
                record = live.record_body(self.current)
                if condition == "rollback tag":
                    self.tags[self.refs["previous"]["ref"]] = self.old["id"]
                if condition == "record":
                    record["image_id"] = self.old["id"]
                with self.assertRaises(ValueError):
                    live.on_deployment(self.api, "post", self.current["sha"], record)
                self.assertEqual(read(live.LEDGER), self.ledger[1:])
                self.assertEqual(read(live.HOME / "post.json")["status"], "hold")
        self.inventory.assert_not_called()
        self.run_command.assert_not_called()

    def test_requested_or_ready_only_images_are_never_retired(self):
        self.assertEqual(self.pre(self.old["revision"])["images"], [])
        live.store(live.LEDGER, self.ledger[:-1])
        self.assertEqual(self.pre()["images"], [])
        self.assertTrue(self.old_path.is_file())

    def test_rewritten_ready_with_same_second_mtime_invalidates_proof(self):
        ns = self.proof["ns"] + 100_000_000
        os.utime(self.old_path, ns=(ns, ns))
        self.assertEqual(self.pre()["images"], [])
        with self.assertRaises(ValueError):
            self.retire()
        self.assertFalse(live.PENDING.exists())

    def test_existing_archive_cannot_be_overwritten(self):
        self.archive.write_bytes(b"existing backup")
        with self.assertRaisesRegex(ValueError, "conflicting archive"):
            self.retire()
        self.assertEqual(self.archive.read_bytes(), b"existing backup")
        self.assertTrue(self.old_path.is_file())
        self.assertFalse(live.PENDING.exists())

    def test_retire_rechecks_references_tags_and_containers_after_planning(self):
        for obj, change in [
                (self.current, dict(mtime=self.current["mtime"] + 1)),
                (self.refs["previous"], dict(sha=self.old["revision"])),
                (self.refs["ready"][2], dict(config_digest=self.old["id"])),
                (self.refs["ready"][-1], dict(config_digest=None)),
                (self.old, dict(used=True)), (self.old, dict(df_users=1)),
                (self.old, dict(used=None)), (self.old, dict(df_users=False)),
                (self.old, dict(df_users=None)), (self.old, dict(foreign_tag=None)),
                (self.old, dict(foreign_tag=True)), (self.old, dict(unique_bytes=None)),
                (self.old, dict(tags=[self.local, self.source, "other:tag"])),
                (self.tags, {self.source: self.current["image_id"]}),
                (self.tags, {self.local: self.current["image_id"]})]:
            with self.subTest(change=change), patch.dict(obj, change), self.assertRaises(ValueError):
                self.retire()
            self.assertTrue(self.old_path.is_file())
            self.assertFalse(live.PENDING.exists())
            self.assertFalse(self.archive.exists())

    def test_tag_changes_between_removals_preserve_archive_and_block_retries(self):
        def drift(*args, **kwargs):
            result = self.engine(*args, **kwargs)
            if args == ("image", "rm", "--no-prune", self.source):
                self.tags[self.local] = self.current["image_id"]
            return result

        self.docker.side_effect = drift
        with self.assertRaisesRegex(ValueError, "tag changed"):
            self.pre()
        pending = read(live.PENDING)
        self.assertEqual(pending["proof"], self.proof)
        self.assertEqual(read(self.archive), live.record_body(self.proof["ready"]))
        self.assertFalse(self.archive.with_suffix(".receipt").exists())
        self.assertNotIn(self.source, self.tags)
        self.assertEqual(self.tags[self.local], self.current["image_id"])
        self.docker.reset_mock()
        for action in (self.pre, self.post):
            with self.assertRaisesRegex(ValueError, "interrupted"):
                action()
            self.assertEqual(read(live.PENDING), pending)
            self.assertEqual(read(live.LEDGER), self.ledger)
        self.docker.assert_not_called()
        self.run_command.assert_not_called()

    def test_cache_prunes_only_cold_leaf_and_never_expands_to_new_leaf(self):
        parent = cache_row("p")
        leaf = cache_row("a", parents=[parent["id"]])
        keep = [parent, cache_row("b", 168), cache_row("c", shared=True),
                cache_row("d", reclaimable=False), cache_row("e", None)]
        self.data["cache"] = keep + [leaf]
        result = self.pre()
        self.assertEqual(result["cache"], [leaf["id"]])
        self.assertEqual(self.data["cache"], keep)
        self.run_command.assert_called_once()
        self.assertFalse(live.PENDING.exists())

    def test_cache_over_budget_stops_when_budget_restored(self):
        self.data.update(free=dm.TARGET, cache=[cache_row("a", bytes=dm.CACHE_LIMIT), cache_row("b")])
        result = self.pre()
        self.assertEqual(result["images"], [])
        self.assertEqual(result["cache"], ["a" * 20])
        self.run_command.assert_called_once()

    def test_measured_free_space_reaching_target_stops_pre_before_cache(self):
        def restore_space(*args, **kwargs):
            result = self.engine(*args, **kwargs)
            if args == ("image", "rm", "--no-prune", self.local):
                self.data["free"] = dm.TARGET
            return result

        self.docker.side_effect = restore_space
        result = self.pre()
        self.assertEqual(result["eligible_cache"], 1)
        self.assertEqual(result["after"], dm.TARGET)
        self.run_command.assert_not_called()

    def test_low_space_does_not_expand_the_cache_batch(self):
        self.data["cache"] = [cache_row(k) for k in "abcdef"]
        result = self.pre(self.old["revision"])
        self.assertEqual(result["eligible_cache"], 6)
        self.assertEqual(result["cache"], [k * 20 for k in "abcde"])
        self.assertEqual(self.data["cache"], [cache_row("f")])

    def test_cache_becomes_shared_before_prune(self):
        self.cache.side_effect = lambda: [cache_row("a", shared=True)]
        with self.assertRaisesRegex(ValueError, "cache eligibility"):
            self.pre(self.old["revision"])
        self.run_command.assert_not_called()
        self.assertFalse(live.PENDING.exists())

    def test_failed_prune_preserves_pending_and_blocks_direct_or_hook_retry(self):
        self.run_command.side_effect = subprocess.CalledProcessError(1, ["private-output"])
        with self.assertRaises(subprocess.CalledProcessError):
            self.pre(self.old["revision"])
        pending = read(live.PENDING)
        self.assertEqual(pending["cache_id"], "a" * 20)
        self.assertNotIn("private-output", (live.HOME / "pre.json").read_text())
        with self.assertRaises(ValueError):
            self.pre()
        with self.assertRaises(ValueError):
            live.prune_one(cache_row("a"))
        self.run_command.assert_called_once()
        self.assertEqual(read(live.PENDING), pending)

    def test_prune_success_without_removal_keeps_interlock(self):
        self.run_command.side_effect = None
        with self.assertRaisesRegex(ValueError, "cache remained"):
            self.pre(self.old["revision"])
        self.assertEqual(read(live.PENDING)["cache_id"], "a" * 20)
        self.assertEqual(read(live.HOME / "pre.json")["cache"], [])


if __name__ == "__main__":
    unittest.main()
