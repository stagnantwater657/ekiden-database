"""CI only. Package a clean Docker /app export and verify each reconstruction."""
import argparse
import hashlib
import importlib.util
import os
from pathlib import Path
import re
import sys
import tempfile

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import runtime_artifact as artifact
from runtime_delta import SHA, digest, pack, restore, scan


PRIVATE = {
    ".aws", ".azure", ".codex", ".config", ".docker", ".envrc", ".git", ".git-credentials",
    ".github", ".gnupg", ".kube", ".local", ".netrc", ".npmrc", ".secrets", ".ssh",
    "auth.json", "credentials", "credentials.json", "id_ed25519", "id_rsa", "secrets",
    "service-account.json",
}
LOCAL_PATH = re.compile(rb"[a-zA-Z]:[\\/]+[Uu]sers[\\/]|(?<![\w./])/(?:Users|home)/[^/\0\r\n]{1,255}/")


class PackagingError(RuntimeError):
    pass


def require(condition, message):
    if not condition:
        raise PackagingError(message)


def runtime_digest(tree):
    rows = scan(tree)
    paths = {row[0] for row in rows}
    require({"server.js", "package.json", ".next/BUILD_ID"} <= paths
            and any(p.startswith(".next/static/") for p in paths), "incomplete runtime")
    for path in paths:
        parts = path.lower().split("/")
        name = parts[-1]
        require(path in {"server.js", "package.json"}
                or path.startswith((".next/", "node_modules/", "public/"))
                or (path.startswith(("data/", "scripts/")) and path.endswith(".json")),
                "unexpected runtime path")
        require(PRIVATE.isdisjoint(parts)
                and not any(p == ".env" or p.startswith(".env.") for p in parts)
                and not name.endswith((".env", ".key", ".pem", ".p12", ".pfx", ".log")),
                "private runtime file")
        if parts[0] == "node_modules":
            continue  # Libraries include their own config modules and example paths.
        require({"config", "logs"}.isdisjoint(parts) and not name.startswith("config.")
                and not name.endswith((".ini", ".conf", ".toml", ".yaml", ".yml"))
                and not path.startswith((".next/cache/", ".next/trace")), "non-runtime file")
        with (tree / path).open("rb") as source:
            tail = b""
            while block := source.read(1024 * 1024):
                require(not LOCAL_PATH.search(tail + block), "local path in runtime")
                tail = block[-512:]
    return digest(rows)


def get_base(sha, work, empty):
    spec = importlib.util.spec_from_file_location("source_policy", OPS / "source-policy.py")
    policy = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(policy)
    token = os.environ["GH_TOKEN"]
    require(token, "missing token")
    parent = artifact.select_parent(sha, lambda path: policy.github_json(path, token))
    if parent is None:
        return None
    archive = work / "parent.tgz"
    artifact.download(parent["full"], token, archive)
    restore(empty, archive, work / "parent", expected=parent["target"])
    return parent["target"]


def package(work, kind, old, tree, base, target):
    folder = work / "out" / kind
    folder.mkdir(parents=True)
    archive = folder / "runtime.tgz"
    metrics = pack(old, tree, archive)
    require(metrics["base"] == base and metrics["target"] == target, "runtime changed")
    # The downloader bounds the entire Actions ZIP, including its headers.
    require(archive.stat().st_size <= artifact.LIMIT - 64 * 1024, "runtime package too large")
    # restore checks the manifest digest, all payloads and a fresh scan of the result.
    restore(old, archive, work / (kind + "-check"), expected=target)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--node-digest", required=True)
    parser.add_argument("--parent")
    args = parser.parse_args()
    require(SHA.fullmatch(args.node_digest), "invalid Node digest")
    require(args.parent is None or re.fullmatch("[0-9a-f]{40}", args.parent), "invalid parent")
    run, attempt = os.environ["GITHUB_RUN_ID"], os.environ["GITHUB_RUN_ATTEMPT"]
    require(all(re.fullmatch("[1-9][0-9]*", n) for n in (run, attempt)), "invalid run")
    outputs = Path(os.environ["GITHUB_OUTPUT"])
    dockerfile = hashlib.sha256((OPS.parent / "Dockerfile").read_bytes()).hexdigest()
    out, tree = args.out.resolve(), args.runtime.resolve()
    require(not args.out.is_symlink() and not out.is_relative_to(tree)
            and not outputs.resolve().is_relative_to(tree)
            and not outputs.resolve().is_relative_to(out), "invalid output path")
    target = runtime_digest(args.runtime)
    full_name = f"ekiden-full-{run}-{attempt}-{args.node_digest}-{dockerfile}-{target}"
    delta_name = ""
    with tempfile.TemporaryDirectory(dir=args.out.parent) as tmp:
        work = Path(tmp)
        empty = work / "empty"
        empty.mkdir()
        package(work, "full", empty, args.runtime, digest([]), target)
        base = get_base(args.parent, work, empty) if args.parent else None
        if base is not None:
            package(work, "delta", work / "parent", args.runtime, base, target)
            delta_name = f"ekiden-delta-{run}-{attempt}-{base}-{target}"
        (work / "out").rename(args.out)
    with outputs.open("a", encoding="utf-8") as stream:
        stream.write(f"full_name={full_name}\ndelta_name={delta_name}\n")


if __name__ == "__main__":
    try:
        main()
    except (PackagingError, artifact.ArtifactError) as error:
        sys.exit(f"Runtime packaging failed ({error})")
    except Exception as error:
        sys.exit(f"Runtime packaging failed ({type(error).__name__})")
