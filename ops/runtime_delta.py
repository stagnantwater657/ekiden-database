#!/usr/bin/python3 -I
"""Pack and reconstruct immutable runtime trees (Python >= 3.10).

Use a private output parent and stable inputs. The fingerprint covers ordinary
files, including their paths and permission bits, not empty directories or
timestamps. For authenticity, supply a target digest from a trusted build.
"""
import argparse
import gzip
import hashlib
import io
import json
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import stat
import sys
import tarfile
import tempfile
import zlib


MIB = 1024 * 1024
MAX_FILES = 100_000
MAX_FILE = 512 * MIB
MAX_TREE = 2048 * MIB
MAX_MANIFEST = 32 * MIB
SHA = re.compile("[0-9a-f]{64}")
END = bytes(1024)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()


def digest(rows):
    return hashlib.sha256(encode(rows)).hexdigest()


def valid_path(name):
    require(isinstance(name, str) and len(name.encode()) <= 1024
            and not re.search(r'[\x00-\x1f\x7f\\:*?"<>|]', name), "invalid path")
    parts = name.split("/")
    require(len(parts) <= 64 and all(
        part and not part.endswith((".", " ")) and len(part.encode()) <= 255
        and not PureWindowsPath(part).is_reserved() for part in parts
    ), "invalid path component")


def validate(rows):
    require(isinstance(rows, list) and len(rows) <= MAX_FILES, "invalid file count")
    total = 0
    seen = set()
    previous = ""
    for row in rows:
        require(isinstance(row, list) and len(row) == 4, "invalid file record")
        name, mode, size, sha = row
        valid_path(name)
        require(name > previous, "duplicate or unsorted path")
        previous = name
        require(all(name[:i] not in seen for i, c in enumerate(name) if c == "/"),
                "file used as directory")
        seen.add(name)
        require(type(mode) is int and 0o400 <= mode <= 0o777, "invalid file mode")
        require(type(size) is int and 0 <= size <= MAX_FILE, "invalid file size")
        total += size
        require(total <= MAX_TREE, "tree too large")
        require(isinstance(sha, str) and SHA.fullmatch(sha), "invalid file hash")


def inspect_path(path):
    info = path.lstat()
    require(not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            and (stat.S_ISDIR(info.st_mode) or
                 (stat.S_ISREG(info.st_mode) and info.st_nlink == 1)),
            "link or special file")
    return info


def transfer(source, size, output=None):
    sha = hashlib.sha256()
    while size:
        block = source.read(min(size, MIB))
        require(block, "truncated file")
        sha.update(block)
        if output is not None:
            output.write(block)
        size -= len(block)
    return sha.hexdigest()


def scan(root):
    require(stat.S_ISDIR(inspect_path(root).st_mode), "expected a directory")
    rows = []
    pending = [root]
    total = 0
    while pending:
        for path in pending.pop().iterdir():
            info = inspect_path(path)
            name = path.relative_to(root).as_posix()
            if stat.S_ISDIR(info.st_mode):
                valid_path(name)
                pending.append(path)
                continue
            total += info.st_size
            require(len(rows) < MAX_FILES and info.st_size <= MAX_FILE and total <= MAX_TREE,
                    "input exceeds runtime limits")
            with path.open("rb") as source:
                sha = transfer(source, info.st_size)
                require(not source.read(1), "size changed during scan")
            rows.append([name, stat.S_IMODE(info.st_mode), info.st_size, sha])
    rows.sort()
    validate(rows)
    return rows


def plan(old, new):
    # Only exact matches are copied. Omitted paths are implicitly deleted.
    by_name = {row[0]: row for row in old}
    changed = {i for i, row in enumerate(new) if by_name.pop(row[0], None) != row}
    metrics = dict(base=digest(old), target=digest(new), files=len(new),
                   changed=len(changed), reused=len(new) - len(changed), removed=len(by_name),
                   bytes=sum(row[2] for row in new), changed_bytes=sum(new[i][2] for i in changed))
    return changed, metrics


def header(name, size):
    # A fixed USTAR subset. Compare whole blocks instead of interpreting any
    # archive paths, extensions, ownership, link targets or sparse descriptors.
    item = tarfile.TarInfo(name)
    item.size = size
    return item.tobuf(format=tarfile.USTAR_FORMAT)


def padding(size):
    return bytes(-size % 512)


class SingleGzip(io.RawIOBase):
    """Read exactly one bounded gzip stream, including its CRC and end marker."""

    def __init__(self, raw):
        self.raw = raw
        self.decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)

    def readable(self):
        return True

    def readinto(self, buffer):
        while not self.decoder.eof:
            chunk = self.decoder.unconsumed_tail or self.raw.read(64 * 1024)
            require(chunk, "truncated gzip stream")
            block = self.decoder.decompress(chunk, len(buffer))
            if self.decoder.eof:
                require(not self.decoder.unused_data and not self.raw.read(1), "trailing gzip data")
            if block:
                buffer[:len(block)] = block
                return len(block)
        return 0


def pack(old_root, new_root, output):
    old, new = scan(old_root), scan(new_root)
    changed, metrics = plan(old, new)
    manifest = encode(dict(version=1, base=metrics["base"], target=metrics["target"], files=new))
    require(len(manifest) <= MAX_MANIFEST, "manifest too large")
    with output.open("xb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw,
                                                mtime=0, compresslevel=6) as archive:
        archive.write(header("manifest.json", len(manifest)))
        archive.write(manifest)
        archive.write(padding(len(manifest)))
        for i in sorted(changed):
            name, _, size, sha = new[i]
            archive.write(header(f"files/{i:08d}", size))
            with (new_root / name).open("rb") as source:
                require(transfer(source, size, archive) == sha and not source.read(1),
                        "file changed during pack")
            archive.write(padding(size))
        archive.write(END)
    return metrics


def expect(archive, data):
    require(archive.read(len(data)) == data, "invalid or missing archive entry")


def read_manifest(archive, old, expected):
    block = archive.read(512)
    size = int(block[124:135], 8)
    require(0 < size <= MAX_MANIFEST and block == header("manifest.json", size),
            "invalid manifest header")
    raw = archive.read(size)
    require(len(raw) == size, "truncated manifest")
    expect(archive, padding(size))
    data = json.loads(raw.decode())
    require(isinstance(data, dict) and "files" in data, "invalid manifest")
    new = data["files"]
    validate(new)
    changed, metrics = plan(old, new)
    require(raw == encode(dict(version=1, base=metrics["base"], target=metrics["target"], files=new)),
            "noncanonical manifest or tree digest mismatch")
    require(expected is None or expected.lower() == metrics["target"], "unexpected target digest")
    return new, changed, metrics


def restore(old_root, delta, output, expected):
    old = scan(old_root)
    info = inspect_path(delta)
    require(stat.S_ISREG(info.st_mode) and info.st_size <= MAX_TREE + MAX_MANIFEST
            + 1024 * MAX_FILES + 4 * MIB, "invalid archive size or type")
    with delta.open("rb") as raw, io.BufferedReader(SingleGzip(raw)) as archive:
        new, changed, metrics = read_manifest(archive, old, expected)
        output.mkdir()
        for i, (name, mode, size, sha) in enumerate(new):
            dest = output / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as sink:
                if i in changed:
                    expect(archive, header(f"files/{i:08d}", size))
                    require(transfer(archive, size, sink) == sha, "payload digest mismatch")
                    expect(archive, padding(size))
                else:
                    with (old_root / name).open("rb") as source:
                        shutil.copyfileobj(source, sink, MIB)
            dest.chmod(mode)
        expect(archive, END)
        require(not archive.read(1), "trailing archive data")  # also forces gzip CRC verification
    require(scan(output) == new, "restored tree mismatch")
    return metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("digest").add_argument("root", type=Path)
    build = commands.add_parser("pack")
    build.add_argument("old", type=Path)
    build.add_argument("new", type=Path)
    build.add_argument("output", type=Path)
    apply = commands.add_parser("restore", allow_abbrev=False)
    apply.add_argument("old", type=Path)
    apply.add_argument("delta", type=Path)
    apply.add_argument("output", type=Path)
    apply.add_argument("--expected-target")
    args = parser.parse_args()
    if args.command == "digest":
        print(digest(scan(args.root)))
        return

    output = args.output.parent.resolve(strict=True) / args.output.name
    require(not os.path.lexists(output), "output already exists")
    inputs = [args.old, args.new] if args.command == "pack" else [args.old]
    for root in inputs:
        require(not output.is_relative_to(root.resolve(strict=True)), "output inside input")
    with tempfile.TemporaryDirectory(dir=output.parent) as folder:
        stage = Path(folder) / "staged"
        if args.command == "pack":
            metrics = pack(args.old, args.new, stage)
        else:
            metrics = restore(args.old, args.delta, stage, args.expected_target)
        require(not os.path.lexists(output), "output already exists")
        stage.rename(output)
    print(json.dumps(metrics))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, EOFError, RecursionError, zlib.error) as error:
        sys.exit(f"runtime delta: {error}")
