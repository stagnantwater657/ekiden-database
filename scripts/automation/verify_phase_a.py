"""Read the Issue #33 handoff and verify it against the isolated checkout."""

from graphlib import TopologicalSorter
import hashlib
import json
from pathlib import Path, PureWindowsPath
import re
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]
STATE = "docs/automation/phase-a-state.json"
BASE = "85fd177b3b61f24718851a261e10e5831747b7c6"
BRANCH = "codex/issue-33-native-agents"
DATA_SHA256 = "bbebd42526b5574c49520c09d91c8087a7f556f040810d2e6a0f33bbd57cd445"
ALLOWED_FILES = {
    "AGENTS.md",
    ".codex/config.toml",
    ".codex/agents/researcher.toml",
    ".codex/agents/data_engineer.toml",
    ".codex/agents/developer.toml",
    ".codex/agents/auditor.toml",
    ".codex/agents/tester.toml",
    "docs/automation/README.md",
    "docs/automation/phase-a-report.md",
    STATE,
    "scripts/automation/verify_phase_a.py",
}


def git(*args):
    return subprocess.check_output(
        ["git", "--no-optional-locks", *args], cwd=ROOT
    ).decode("utf-8", errors="surrogateescape")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def text_list(value):
    return isinstance(value, list) and all(nonempty(item) for item in value)


def verify_script_digest(handoff):
    key = "audited_script_sha256"
    verification = handoff.get("verification") if isinstance(handoff, dict) else None
    expected = verification.get(key) if isinstance(verification, dict) else None
    require(isinstance(expected, str) and re.fullmatch(r"[0-9a-f]{64}", expected),
            f"handoff.verification.{key} must contain 64 lowercase hex digits")
    actual = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    require(actual == expected, f"Current script SHA-256 {actual} differs from handoff {key}")

    report = (ROOT / "docs/automation/phase-a-report.md").read_text(encoding="utf-8")
    records = [line for line in report.splitlines() if line.lstrip().startswith(key)]
    require(records == [f"{key} = {actual}"],
            f"Expected one matching independent Auditor {key} record in phase-a-report.md")


def validate_tasks(tasks, implementers, auditor):
    require(isinstance(tasks, list) and tasks, "Missing task table")
    dependencies = {}
    owners = {}
    for task in tasks:
        for key in ("id", "owner", "task", "status"):
            require(nonempty(task[key]), f"Missing task field: {key}")
        task_id, owner = task["id"], task["owner"]
        require(task_id not in dependencies, f"Duplicate task ID: {task_id}")
        parents, scope = task["depends_on"], task["scope"]
        require(text_list(parents) and len(set(parents)) == len(parents),
                f"Invalid dependencies for {task_id}")
        dependencies[task_id] = parents
        require(text_list(scope), f"Missing scope list for {task_id}")
        if task_id == "audit" and auditor is not None:
            require(owner == auditor, "Audit task owner differs from handoff auditor")
        if task_id in ("audit", "testing") or owner == auditor or owner.endswith(("/tester", "/auditor")):
            require(not scope, f"{task_id} must be read-only")
        if scope:
            require(owner in implementers, f"Write owner absent from handoff: {owner}")
        for entry in scope:
            if entry in (".codex/agents/", "docs/automation/"):
                files = {name for name in ALLOWED_FILES if name.startswith(entry)}
            else:
                files = {entry} & ALLOWED_FILES
            require(files, f"Scope outside the deliverable: {entry}")
            for name in files:
                require(name not in owners, f"Overlapping write ownership for {name}")
                owners[name] = task_id
    require({"audit", "testing"} <= dependencies.keys(), "Missing audit or testing task")
    require(owners.keys() == ALLOWED_FILES, f"Unowned files: {sorted(ALLOWED_FILES - owners.keys())}")
    for task_id, parents in dependencies.items():
        require(set(parents) <= dependencies.keys(), f"Unknown dependency for {task_id}")
    # Constructing the order also rejects self references and longer cycles.
    tuple(TopologicalSorter(dependencies).static_order())


def validate_handoff(state):
    for key in ("phase", "task", "next_step", "worktree"):
        require(nonempty(state[key]), f"Missing handoff text: {key}")
    require(state["repository"] == "https://github.com/stagnantwater657/ekiden-database",
            "Handoff repository differs from Issue #33")
    location = state["worktree"]
    require(Path(location).is_absolute() or PureWindowsPath(location).is_absolute(),
            "Handoff worktree needs an absolute path")
    require(state["status"] in ("in_progress", "blocked", "awaiting_review"), "Invalid status")
    require(text_list(state["blockers"]), "Invalid blockers list")
    if state["status"] == "blocked":
        require(state["blockers"], "Blocked task needs a blocker")
    for key in ("allowed", "forbidden"):
        entries = state["authorization"][key]
        require(text_list(entries) and entries, f"Missing authorization.{key}")

    writers = state["handoff"]["implementers"]
    auditor = state["handoff"]["auditor"]
    require(text_list(writers) and writers, "Missing implementer IDs")
    if state["status"] == "awaiting_review" or auditor is not None:
        require(nonempty(auditor), "Missing independent auditor ID")
        writer_ids = {writer.strip().casefold() for writer in writers}
        require(auditor.strip().casefold() not in writer_ids, "Auditor is an implementer")
    validate_tasks(state["tasks"], writers, auditor)

    require(text_list(state["evidence"]) and state["evidence"], "Missing evidence paths")
    for entry in state["evidence"]:
        relative = Path(entry)
        path = (ROOT / relative).resolve()
        require(not relative.anchor and path.is_relative_to(ROOT) and path.is_file(),
                f"Invalid repository evidence file: {entry}")


def verify_scope():
    for name in sorted(ALLOWED_FILES):
        path = ROOT / name
        require(path.is_file() and path.resolve() == path, f"Missing or linked deliverable: {name}")
    # Inspect both layers; a staged change can be reverted only in the working tree.
    paths = set()
    for args in (
        ("diff", "--no-ext-diff", "--name-only", "--no-renames", "-z", BASE),
        ("diff", "--cached", "--no-ext-diff", "--name-only", "--no-renames", "-z", BASE),
        ("ls-files", "--full-name", "--others", "--exclude-standard", "-z"),
        ("ls-files", "--full-name", "--others", "--ignored", "--exclude-standard", "-z"),
    ):
        # ROOT cwd and Git's full names supply repository-relative slash paths.
        # Split only at NUL; whitespace and literal backslashes can be filename bytes.
        paths.update(filter(None, git(*args).split("\0")))
    unexpected = sorted(paths - ALLOWED_FILES)
    require(not unexpected, f"Outside Issue #33 file ownership: {unexpected}")
    return sorted(paths)


def verify_data(baseline):
    tree = git("rev-parse", f"{BASE}:data").strip()
    require(baseline["tree"] == tree, "Handoff data tree differs from baseline commit")
    blobs = {}
    for entry in git("ls-tree", "-rz", BASE, "--", "data").split("\0"):
        if entry:
            header, name = entry.split("\t", 1)
            blobs[name] = header.split()[2]

    data_root = ROOT / "data"
    require(data_root.is_dir() and not data_root.is_symlink(), "Invalid data directory")
    actual = set()
    for path in data_root.rglob("*"):
        require(not path.is_symlink(), f"Unexpected data symlink: {path}")
        if not path.is_dir():
            require(path.is_file(), f"Invalid data file: {path}")
            actual.add(path.relative_to(ROOT).as_posix())
    require(actual == blobs.keys(),
            f"Data paths differ, added={sorted(actual - blobs.keys())}, "
            f"missing={sorted(blobs.keys() - actual)}")

    # hash-object applies the same clean filters as Git (including configured EOL
    # conversion). Without -w it computes IDs without adding objects to the repo.
    names = sorted(blobs)
    require(baseline["files"] == len(names), "Handoff data file count differs from baseline")
    ids = git("hash-object", "--", *names).splitlines()
    require(len(ids) == len(names), "Incomplete Git hash output")
    changed = [name for name, oid in zip(names, ids) if blobs[name] != oid]
    require(not changed, f"Data content differs from baseline: {changed}")
    manifest = hashlib.sha256()
    for name in names:
        manifest.update(name.encode("utf-8") + b"\0")
        manifest.update(hashlib.sha256((ROOT / name).read_bytes()).digest())
    require(manifest.hexdigest() == baseline["local_bytes_manifest_sha256"] == DATA_SHA256,
            "Raw data byte manifest differs from the frozen local checkout")

    results = (data_root / "performances" / "results.json").read_bytes()
    count = len(json.loads(results)["results"])
    require(count == baseline["ordinary_results"] == 140, "Formal result count differs from 140")
    require(baseline["pending_candidates"] == 101, "Issue #33 declares 101 pending candidates")
    return {"tree": tree, "files": len(blobs), "local_bytes_manifest_sha256": manifest.hexdigest(),
            "ordinary_results": count,
            "results_file_sha256": hashlib.sha256(results).hexdigest(),
            "pending_candidates_per_issue": 101}


def main():
    state = json.loads((ROOT / STATE).read_text(encoding="utf-8"))
    require(state["branch"] == BRANCH == git("branch", "--show-current").strip(),
            "Not on the Issue #33 branch")
    require(state["baseline_sha"] == BASE == git("rev-parse", "HEAD").strip(),
            "HEAD or recorded baseline differs from Issue #33")
    verify_script_digest(state.get("handoff"))
    validate_handoff(state)
    paths = verify_scope()
    data = verify_data(state["data_baseline"])
    summary = {key: state[key] for key in (
        "phase", "repository", "worktree", "branch", "baseline_sha", "task", "tasks", "status", "authorization",
        "blockers", "evidence", "handoff", "next_step",
    )}
    print(json.dumps({**summary, "verified_data": data, "changed_files": paths},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (KeyError, OSError, TypeError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f"Phase A verification failed: {error}")
