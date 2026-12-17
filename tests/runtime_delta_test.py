"""Offline CLI tests for rebuilding a runtime tree in a fresh directory."""
import copy
import gzip
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tarfile
import tempfile
import unittest


CLI = Path(__file__).resolve().parents[1] / "ops/runtime_delta.py"


def snapshot(root):
    return {p.relative_to(root).as_posix(): (stat.S_IMODE(p.stat().st_mode), p.read_bytes())
            for p in root.rglob("*") if p.is_file()}


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()


class RuntimeDeltaTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.old, self.new, self.out = (self.root / name for name in ("old", "new", "out"))
        self.delta = self.root / "delta.tar.gz"
        for tree in (self.old, self.new):
            (tree / ".next/static").mkdir(parents=True)
            (tree / ".next/static/chunk.js").write_bytes(b"unchanged")
            (tree / "server.js").write_bytes(b"old" if tree == self.old else b"new")
            (tree / "run").write_bytes(b"start")
        (self.old / "removed").write_bytes(b"gone")
        (self.new / ".asset").touch()
        (self.new / "image").write_bytes(b"\x00\xff")
        if os.name == "posix":
            (self.old / "run").chmod(0o644)
            (self.new / "run").chmod(0o755)
        self.original = snapshot(self.old)
        self.summary = json.loads(self.cli("pack", self.old, self.new, self.delta))

    def cli(self, *args, reject=False):
        result = subprocess.run([sys.executable, "-B", CLI, *args], cwd=self.root,
                                capture_output=True, timeout=20)
        self.assertEqual(snapshot(self.old), self.original)
        if reject:
            self.assertNotEqual(result.returncode, 0, result.stdout)
        else:
            self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def reject_restore(self, *args, base=None):
        before = set(self.root.iterdir())
        self.cli("restore", base or self.old, self.delta, self.out, *args, reject=True)
        self.assertEqual(set(self.root.iterdir()), before)

    def test_round_trip_transfers_only_changes(self):
        for tree, key in ((self.old, "base"), (self.new, "target")):
            digest = self.cli("digest", tree).decode().strip()
            self.assertRegex(digest, r"^[0-9a-f]{64}$")
            self.assertEqual(self.summary[key], digest)
        expected = snapshot(self.new)
        changes = [data for name, (mode, data) in sorted(expected.items())
                   if self.original.get(name) != (mode, data)]
        with tarfile.open(self.delta) as tar:
            manifest, *payload = tar.getmembers()
            self.assertEqual(manifest.name, "manifest.json")
            self.assertEqual([tar.extractfile(m).read() for m in payload], changes)
        self.assertEqual(self.summary["changed_bytes"], sum(map(len, changes)))
        self.assertEqual(self.summary["reused"], len(expected) - len(changes))
        self.assertEqual(self.summary["removed"], 1)
        target = self.summary["target"]
        self.cli("restore", self.old, self.delta, self.out, "--expected-target", target)
        self.assertEqual(snapshot(self.out), expected)
        self.assertEqual(self.cli("digest", self.out).decode().strip(), target)
        (self.out / ".next/static/chunk.js").write_bytes(b"edited")
        self.assertEqual(snapshot(self.old), self.original)

    def test_wrong_base_wrong_target_and_existing_destination(self):
        self.reject_restore(base=self.new)
        self.reject_restore("--expected-target", self.summary["base"])
        self.cli("restore", self.old, self.delta, self.old / "out", reject=True)
        self.cli("pack", self.old, self.new, self.old / "delta.tar.gz", reject=True)
        self.out.mkdir()
        self.reject_restore()
        (self.out / "keep").write_bytes(b"original")
        before = snapshot(self.out)
        self.reject_restore()
        self.assertEqual(snapshot(self.out), before)

    def test_pack_rejects_local_links(self):
        links = [os.link]
        if os.name == "posix":
            links.append(os.symlink)
        for link in links:
            with self.subTest(link=link.__name__):
                path = self.new / "link"
                link(self.new / "server.js", path)
                self.cli("pack", self.old, self.new, self.root / "bad.tar.gz", reject=True)
                self.assertFalse((self.root / "bad.tar.gz").exists())
                path.unlink()

    def test_truncation_checksum_and_trailing_data(self):
        data = self.delta.read_bytes()
        for damaged in (data[:len(data) // 2], data[:-1], data[:-8] + b"\x00" * 8,
                        data + gzip.compress(b""), gzip.compress(gzip.decompress(data) + b"x")):
            with self.subTest(length=len(damaged)):
                self.delta.write_bytes(damaged)
                self.reject_restore()

    def members(self):
        with tarfile.open(self.delta) as tar:
            return [(m, tar.extractfile(m).read()) for m in tar.getmembers()]

    def rewrite(self, members):
        # Ordinary tar writers append record padding beyond the two end blocks.
        with gzip.open(self.delta, "wb") as tar:
            for info, data in members:
                info.size = len(data)
                tar.write(info.tobuf(format=tarfile.USTAR_FORMAT))
                tar.write(data + bytes(-len(data) % 512))
            tar.write(bytes(1024))

    def test_archive_members_and_payload_integrity(self):
        members = self.members()
        self.rewrite(members)
        self.cli("restore", self.old, self.delta, self.root / "control")
        info, data = members[-1]
        extra = tarfile.TarInfo("extra")
        for name, entries in (("missing", members[:-1]), ("duplicate", members + [members[-1]]),
                              ("extra", members + [(extra, b"")]),
                              ("bad content", members[:-1] + [(info, b"!" * len(data))])):
            with self.subTest(name=name):
                self.rewrite(entries)
                self.reject_restore()
        # Keep the original zero size so links cannot fail on a size mismatch alone.
        empty, data = members[1]
        self.assertEqual(data, b"")
        for kind in (tarfile.REGTYPE, tarfile.SYMTYPE, tarfile.LNKTYPE):
            with self.subTest(kind=kind):
                item = copy.copy(empty)
                item.type = kind
                if item.isfile():
                    item.name = "../escape"
                else:
                    item.linkname = "manifest.json"
                self.rewrite([members[0], (item, data), *members[2:]])
                self.reject_restore()

    def test_manifest_paths_even_with_recomputed_digest(self):
        (info, raw), *payload = self.members()
        for path in ("../escape", r"..\escape", ".next/static/chunk.js"):
            with self.subTest(path=path):
                manifest = json.loads(raw)
                manifest["files"][0][0] = path
                manifest["target"] = hashlib.sha256(encode(manifest["files"])).hexdigest()
                self.rewrite([(info, encode(manifest)), *payload])
                self.reject_restore()


if __name__ == "__main__":
    unittest.main()
