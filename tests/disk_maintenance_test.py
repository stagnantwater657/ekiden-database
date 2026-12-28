"""Offline fixtures. No live Docker, production SSH, or GitHub access."""
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

OPS = Path(__file__).resolve().parents[1] / "scripts/ops"
sys.path.insert(0, str(OPS))
import disk_inventory as inv
import disk_maintenance as dm


def stamp(t):
    return datetime.fromtimestamp(t, tz=timezone.utc).isoformat()


def cache_row(key, hours=200, **other):
    return {"id": key * 20, "reclaimable": True, "shared": False, "age_hours_floor": hours,
            "bytes": 1024, "parents": [], **other}


def fixture():
    now = 1800000000
    data = dict(schema=1, timestamp=now, builder=dm.BUILDER, free=11 * dm.GIB, total=60 * dm.GIB,
                same_disk=True, images=[], records={"ready": []}, errors={},
                cache=[cache_row("a"), cache_row("b", 7)],
                journals={"archives": [{"key": "a", "mtime": 4, "bytes": dm.GIB},
                                       {"key": "b", "mtime": 2, "bytes": dm.GIB}],
                          "active_or_other_bytes": 0, "same_disk": True})
    history = dict(repo=dm.REPO, complete=True, uncertain=[], successes=[])
    for i in range(1, 5):
        sha = str(i) * 40
        image = "sha256:" + str(i) * 64
        at = now - (i * 10 * dm.DAY)
        history["successes"].append({"sha": sha, "run_id": i, "started_at": stamp(at - 5),
                                     "at": stamp(at), "workflow": "deploy-source.yml"})
        tag = f"ekiden-local:{sha}-{image[7:]}"
        data["records"]["ready"].append(dict(sha=sha, image_id=image, config_digest=image,
                                              ref=tag, mtime=at - 2))
        data["images"].append(dict(id=image, created=at - 3, tags=[tag, "ekiden-source:" + sha],
                                   foreign_tag=False, used=i == 1, df_users=int(i == 1),
                                   revision=sha, unique_bytes=dm.GIB))
    for key, row in zip(("current", "previous"), data["records"]["ready"]):
        data["records"][key] = row.copy()
    return data, history


class Simulation(unittest.TestCase):
    def setUp(self):
        self.d, self.h = fixture()
        self.old = self.d["images"][-1]
        self.refs = self.d["records"]

    def report(self):
        return dm.plan(self.d, self.h)

    def protected(self):
        self.assertEqual(self.report()["image_retirement_count"], 0)

    def test_reproducible_pre_does_not_turn_a_projection_into_permission(self):
        original = copy.deepcopy((self.d, self.h))
        with patch("subprocess.run", side_effect=AssertionError):
            r = self.report()
            self.assertEqual(r, self.report())
        self.assertEqual((self.d, self.h), original)
        self.assertEqual(r["errors"], {})
        self.assertEqual(r["image_retirement_count"], 1)
        self.assertEqual(r["image_unique_bytes"], dm.GIB)
        self.assertEqual(r["unreferenced_cache_bytes"], 1024)
        self.assertGreater(r["estimated_free_if_retired"], dm.FLOOR)
        self.assertEqual((r["gate"], r["deleted"], r["released_bytes"]), ("hold", 0, 0))

    def test_post_requires_exact_run_and_receipt(self):
        self.d["free"] = dm.TARGET
        self.protected()
        self.assertEqual(dm.plan(self.d, self.h, "post", 1)["image_retirement_count"], 1)
        for value in [None, 2, True]:
            self.assertIn("images", dm.plan(self.d, self.h, "post", value)["errors"])
        self.refs["current"]["mtime"] += 60
        self.assertIn("images", dm.plan(self.d, self.h, "post", 1)["errors"])

    def test_warning_floor_and_trigger_edges(self):
        for n in (dm.FLOOR - 1, dm.FLOOR, dm.ALERT - 1, dm.ALERT, dm.TARGET):
            self.d["free"] = n
            r = self.report()
            self.assertEqual(r["alert"], n < dm.ALERT)
            self.assertEqual(r["below_floor"], n < dm.FLOOR)
            self.assertEqual("below-target" in r["triggers"], n < dm.TARGET)

    def test_three_distinct_successes_not_runs(self):
        event = self.h["successes"][0]
        self.h["successes"].append({**event, "run_id": 7, "at": stamp(self.d["timestamp"] - 1)})
        self.assertEqual([r["reason"] for r in self.report()["images"]],
                         ["old-release", "latest-three", "rollback", "current"])

    def test_rerun_of_same_release_must_bind_to_one_commit(self):
        original = self.h["successes"][0]
        later = {**original, "at": stamp(self.d["timestamp"] - 2)}
        self.h["successes"].append(later)
        self.assertEqual(dm.successes(self.h, self.d["timestamp"])[original["sha"]][0],
                         self.d["timestamp"] - 2)
        self.assertEqual(self.report()["image_retirement_count"], 1)
        for conflict in [dict(sha="a" * 40), dict(workflow="deploy.yml"), dict(at=original["at"])]:
            with patch.dict(later, conflict):
                self.assertIn("images", self.report()["errors"])

    def test_extra_rollback_held_even_when_old(self):
        self.refs["previous"] = self.refs["ready"][-1]
        self.protected()

    def test_unknown_or_attached_container_and_alias(self):
        for fields in [dict(used=True), dict(df_users=1), dict(df_users=None),
                       dict(foreign_tag=True), dict(revision=None), dict(unique_bytes=None)]:
            with patch.dict(self.old, fields):
                self.protected()
        self.old["tags"].append("another:tag")
        self.protected()

    def test_cross_referenced_config_digest(self):
        self.refs["ready"][0]["config_digest"] = self.old["id"]
        self.protected()
        self.refs["ready"][0]["config_digest"] = self.refs["ready"][0]["image_id"]
        self.refs["ready"][-1]["config_digest"] = self.refs["previous"]["image_id"]
        self.protected()

    def test_wrong_repo_current_and_history_gap(self):
        with patch.dict(self.h, repo="another/repo"):
            self.protected()
        with patch.dict(self.h, complete=False, since=None):
            self.protected()
        with patch.dict(self.h, complete=False, since=self.h["successes"][2]["started_at"]):
            self.protected()
        with patch.dict(self.h, uncertain=[self.old["revision"]]):
            self.protected()
        self.d["images"][0]["used"] = False
        self.protected()

    def test_legacy_upload_exact_repo_only(self):
        self.h["successes"][-1]["workflow"] = "deploy.yml"
        self.protected()
        self.old["tags"][1] = inv.GHCR + ":" + self.old["revision"]
        self.assertEqual(self.report()["image_retirement_count"], 1)

    def test_rebuild_ready_without_activation_or_unknown_version(self):
        with patch.dict(self.refs["ready"][-1], mtime=self.d["timestamp"] - 2):
            self.protected()
        with patch.dict(self.refs["ready"][-1], config_digest=None):
            self.protected()
        self.h["successes"].pop()
        self.protected()

    def test_missing_or_conflicting_ready(self):
        item = self.refs["ready"].pop()
        self.protected()
        self.refs["ready"].extend([item, item])
        self.assertIn("images", self.report()["errors"])

    def test_different_images_for_one_commit(self):
        self.d["images"].append({**self.old, "id": "sha256:" + "a" * 64})
        self.protected()

    def test_young_or_exactly_one_week_old(self):
        self.d["timestamp"] = self.old["created"] + 3 + dm.GRACE
        for i, row in enumerate(self.h["successes"][:3]):
            at = self.d["timestamp"] - i
            row.update(started_at=stamp(at - 10), at=stamp(at))
        self.protected()

    def test_partial_evidence_holds_both_paths(self):
        for key in ("builder", "records", "images", "mounts"):
            with patch.dict(self.d["errors"], {key: "error"}):
                self.protected()
                self.assertEqual(self.report()["unreferenced_cache_bytes"], 0)
        self.d["same_disk"] = False
        self.protected()

    def test_cache_parents_shared_and_usage(self):
        self.d["cache"] = [cache_row("a"), cache_row("b", 168, parents=["a" * 20]),
                           cache_row("c", None), cache_row("d", shared=True),
                           cache_row("e", reclaimable=False), cache_row("f", 169)]
        self.assertEqual([r["candidate"] for r in self.report()["cache"]], [False] * 5 + [True])

    def test_invalid_cache_graph_or_size(self):
        for parents in [["x"*20], ["a"*20], ["b"*20]]:
            self.d["cache"][0]["parents"] = parents
            self.d["cache"][1]["parents"] = ["a"*20]
            self.assertIn("builder", self.report()["errors"])
            self.protected()
        self.d["cache"] = [cache_row("a", bytes=-1)]
        self.protected()

    def test_cache_budget_fires_without_pressure(self):
        self.d["free"] = dm.TARGET
        self.assertEqual(self.report()["unreferenced_cache_bytes"], 0)
        self.d["cache"][0]["bytes"] = dm.CACHE_LIMIT
        r = self.report()
        self.assertEqual(r["triggers"], ["cache-over-budget"])
        self.assertEqual(r["unreferenced_cache_bytes"], dm.CACHE_LIMIT)
        self.assertEqual(r["image_retirement_count"], 0)

    def test_host_journal_never_in_project(self):
        r = self.report()
        self.assertEqual(r["system_journal_scenario"]["oldest_archives"][0]["key"], "b")
        self.assertEqual(r["estimated_free_if_retired"], 12 * dm.GIB + 1024)
        self.d["journals"]["active_or_other_bytes"] = dm.GIB * 5
        self.assertEqual(self.report()["estimated_free_if_retired"], r["estimated_free_if_retired"])

    def test_old_snapshot_cannot_invent_manifest(self):
        stats = {"disk": {"utc": stamp(self.d["timestamp"]), "on_state_disk":
                          dict(state=True, docker=True, buildvol=True)}, "end_free": 11 * dm.GIB,
                 "inventory": dict(other_project_ids=2, other_project_ids_also_ready=2,
                                   project_ids=4, protected_ids=2), "journal_bytes": 5 * dm.GIB,
                 "other_ages": dict(under7d=0, over30d=2),
                 "unique": dict(other_images_with_only_project_tags=2, unique_unavailable=0,
                                unique_bytes=dict(other=2 * dm.GIB)),
                 "builder": dict(not_referenced_by_others_and_over7d=dict(count=0, bytes=0),
                                 total=dict(bytes=0))}
        r = dm.aggregate_plan(stats, self.h)
        self.assertEqual((r["gate"], r["images"], r["cache"]), ("hold", [], []))
        self.assertEqual(r["unconfirmed_count_limit"], 1)
        self.assertEqual(r["if_equal_size_and_all_verified_bytes"], dm.GIB)
        stats["inventory"]["other_project_ids"] += 1
        with self.assertRaises(ValueError):
            dm.aggregate_plan(stats, self.h)

    def test_no_deletion_option(self):
        result = subprocess.run([sys.executable, "-B", str(OPS / "disk_maintenance.py"), "--apply",
                                 "--inventory", "x", "--history", "y"], capture_output=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn(b"--apply", result.stderr)


class Collection(unittest.TestCase):
    def test_unique_bytes_duplicate_tags_and_prefix_collision(self):
        key = "sha256:" + "a" * 64
        line = "ekiden-source tag aaaaaaaaaaaa 5 days ago 1GB 750MB 250MB 0"
        self.assertEqual(inv.sizes(line + "\n" + line, [key])[key]["unique_bytes"], 250000000)
        self.assertEqual(inv.sizes(line, [key, key[:-1] + "b"]), {})
        with self.assertRaises(ValueError):
            inv.sizes(line + "\n" + line.replace("250MB", "255MB"), [key])
        self.assertIsNone(inv.byte_count("-"))

    def test_builder_identity_and_duration(self):
        mount = f"true volume:{inv.CONTAINER}_state:/var/lib/buildkit"
        builder = {"Name": dm.BUILDER, "Driver": "docker-container",
                   "Nodes": [{"Endpoint": inv.SOCKET, "Name": "ekiden-source0"}]}
        item = dict(ID="a"*20, LastUsedAt="7 days ago", Size="2MiB", Shared=False,
                    Parents=None, Reclaimable=True)
        with patch.object(inv, "builder_record", return_value=builder), patch.object(
                inv, "docker", side_effect=[mount, inv.CONTAINER, json.dumps(item)]):
            row, = inv.cache_inventory()
            self.assertEqual((row["age_hours_floor"], row["bytes"]), (168, 2097152))
        with patch.object(inv, "builder_record", return_value=builder), patch.object(inv, "docker", return_value="false"):
            with self.assertRaises(ValueError):
                inv.cache_inventory()
        with patch.object(inv, "builder_record", return_value={**builder, "Nodes": []}), patch.object(
                inv, "docker", side_effect=AssertionError("must not contact builder")):
            with self.assertRaises(ValueError):
                inv.cache_inventory()

    def test_reject_other_builder_node_or_shared_volume(self):
        mount = f"true volume:{inv.CONTAINER}_state:/var/lib/buildkit"
        for node, owners in [("other", inv.CONTAINER), ("ekiden-source0", inv.CONTAINER + "\nother")]:
            builder = {"Name": dm.BUILDER, "Driver": "docker-container",
                       "Nodes": [{"Endpoint": inv.SOCKET, "Name": node}]}
            with patch.object(inv, "builder_record", return_value=builder), patch.object(
                    inv, "docker", side_effect=[mount, owners]) as cli:
                with self.assertRaises(ValueError):
                    inv.cache_inventory()
                self.assertNotIn("du", [arg for call in cli.call_args_list for arg in call.args])

    def test_all_container_refs_and_no_extra_tag_or_env_disclosed(self):
        d, _ = fixture()
        current = d["records"]["current"]
        key, sha, tag = (current[x] for x in ("image_id", "sha", "ref"))
        mock = [f"{key} ekiden-source {sha}\n{key} another other-tag", "stopped",
                f"{key} {tag}", "", f"{key} 2026-01-01T01:02:03.123456789Z {json.dumps(sha)}"]
        with patch.object(inv, "docker", side_effect=mock) as cli:
            row, = inv.image_inventory(d["records"])
            self.assertTrue(row["used"] and row["foreign_tag"])
            self.assertNotIn("another", str(row))
            self.assertNotIn("Config.Env", str(cli.call_args_list))
            self.assertIn("-aq", str(cli.call_args_list))

    def test_invalid_container_or_revision_cannot_match(self):
        data, history = fixture()
        old = data["images"][-1]
        key, sha = old["id"], old["revision"]
        aliases = f"{key} ekiden-source {sha}\n{key} ekiden-local {old['tags'][0].split(':')[1]}"
        with patch.object(inv, "docker", side_effect=[aliases, "container", "bogus tag"]):
            with self.assertRaises(ValueError):
                inv.image_inventory(data["records"])
        df = f"ekiden-source tag {key[7:19]} 5 days ago 1GB 750MB 250MB 0"
        for suffix in [" EXTRA", " ", "\n"]:
            label = json.dumps(sha + suffix)
            row = f"{key} {stamp(old['created'])} {label}"
            with patch.object(inv, "docker", side_effect=[aliases, "", df, row]):
                data["images"][-1], = inv.image_inventory(data["records"])
                self.assertIsNone(data["images"][-1]["revision"])
                self.assertEqual(dm.plan(data, history)["image_retirement_count"], 0)

    def test_probe_preserves_operator_interrupt(self):
        error = RuntimeError("stop")
        error.code = "OPERATION_INTERRUPTED"
        with patch.object(inv, "records", side_effect=error), patch.object(
                inv, "docker", side_effect=AssertionError("no further probes")) as cli:
            with self.assertRaisesRegex(RuntimeError, "stop"):
                inv.inventory(include_journals=False)
            cli.assert_not_called()

    def test_timezone_required(self):
        with self.assertRaises(ValueError):
            inv.epoch("2026-01-01T00:00:00")


if __name__ == "__main__":
    unittest.main()
