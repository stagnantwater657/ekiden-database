"""Claim a human-approved private Supervisor proposal once. This tool never executes it."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys

sys.dont_write_bytecode = True
from task_decision import valid_path
from task_handoff import git, private_archive, private_directory, safe_file, verify_origin
from task_store import check_id, digest, encode, load_history, regular, verify_supervisor_archives, write_file, writer_lock


def private_input(folder, name):
    path = folder / name
    if not regular(path):
        raise ValueError("Missing private input")
    return path.read_bytes()


def claim(archive, decision_dir, source_id, candidate, approval_sha, root):
    """The approval pin comes from the operator, separately from the proposal."""
    check_id(source_id)
    check_id(candidate)
    decision_dir = private_directory(decision_dir)
    if source_id.casefold() == candidate.casefold() or not re.fullmatch(r"[a-f0-9]{64}", approval_sha):
        raise ValueError("Invalid approval binding")
    # All worktrees for this user share a claim for this repository and candidate.
    # An interrupted dispatch stays claimed and must be reconciled by the operator.
    verify_origin(root)
    ledger = Path.home() / ".ekiden-supervisor" / "claims"
    private_directory(Path.home())
    if archive == ledger or decision_dir == ledger:
        raise ValueError("Claim ledger cannot be used as an input")
    with writer_lock(archive), writer_lock(ledger) as temporary:
        decision_bytes = private_input(decision_dir, candidate + ".approval.json")
        if hashlib.sha256(decision_bytes).hexdigest() != approval_sha:
            raise ValueError("Approval differs from the separately confirmed decision")
        decision = json.loads(decision_bytes)
        fields = {"granted", "source_task_id", "candidate_id", "source_digest", "delivery_fingerprint",
                  "prompt_sha256", "branch", "head", "files", "expires_at"}
        if not isinstance(decision, dict) or set(decision) != fields or decision["granted"] is not True:
            raise ValueError("Explicit approval required")
        if decision["candidate_id"] != candidate or decision["source_task_id"] != source_id:
            raise ValueError("Approval task differs")
        files = decision["files"]
        if not isinstance(files, list) or not all(valid_path(p) for p in files) or len(set(files)) != len(files):
            raise ValueError("Invalid approved file scope")
        for name in files:
            safe_file(root, name)
        expiry = datetime.fromisoformat(decision["expires_at"].replace("Z", "+00:00"))
        if expiry.tzinfo is None or expiry <= datetime.now(timezone.utc):
            raise ValueError("Approval expired")
        if regular(decision_dir / (candidate + ".revoked")):
            raise ValueError("Approval revoked")
        if (git(root, "rev-parse", "HEAD").decode().strip() != decision["head"] or
                git(root, "branch", "--show-current").decode().strip() != decision["branch"]):
            raise ValueError("Approval checkout differs")
        history = load_history(archive)
        verify_supervisor_archives(archive, history)
        source = next((row for row in reversed(history) if row["task_id"] == source_id), None)
        if not source or not source["technical_complete"] or digest(source) != decision["source_digest"]:
            raise ValueError("Source handoff differs or is incomplete")
        fingerprint = source["evidence"]["git"]["fingerprint"]
        if (not re.fullmatch(r"[a-f0-9]{64}", fingerprint) or fingerprint != decision["delivery_fingerprint"] or
                any(row["task_id"].casefold() == candidate.casefold() for row in history)):
            raise ValueError("Source delivery or candidate differs")
        if any((row.get("next_task") or {}).get("id", "").casefold() == candidate.casefold()
               and row["task_id"] != source_id for row in history):
            raise ValueError("Candidate belongs to another source")
        prompt = private_input(decision_dir, candidate + ".md")
        if not prompt.decode("utf-8").strip() or hashlib.sha256(prompt).hexdigest() != decision["prompt_sha256"]:
            raise ValueError("Private prompt differs")
        # If this is the handoff's selected candidate, its archived bytes are authoritative.
        selected = source.get("next_task") or {}
        if selected.get("id", "").casefold() == candidate.casefold() and selected.get("id") != candidate:
            raise ValueError("Selected candidate spelling differs")
        if selected.get("id") == candidate and (source["generated_prompt"].encode("utf-8") != prompt or
                                                 sorted(selected["files"]) != sorted(files)):
            raise ValueError("Selected handoff proposal differs")
        if selected.get("id") == candidate:
            outbox = archive / "outbox"
            if not regular(outbox, directory=True) or private_input(outbox, source_id + ".md") != prompt:
                raise ValueError("Private outbox differs from the selected proposal")
        key = hashlib.sha256(("stagnantwater657/ekiden-database\0" + candidate.casefold()).encode()).hexdigest()
        for directory in (ledger.parent, ledger):
            if directory.exists():
                private_directory(directory)
            else:
                directory.mkdir(mode=0o700)
                private_directory(directory)
        receipt = ledger / (key + ".json")
        if regular(receipt):
            raise ValueError("Candidate already claimed; reconcile before dispatch")
        result = {"candidate_id": candidate, "source_task_id": source_id, "approval_sha256": approval_sha,
                  "source_digest": decision["source_digest"], "delivery_fingerprint": fingerprint,
                  "prompt_sha256": decision["prompt_sha256"], "files": files, "state": "claimed"}
        write_file(receipt, encode(result), temporary)
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-dir", type=Path, help="external source archive; defaults to the checkout's private archive")
    parser.add_argument("--decision-dir", required=True, type=Path, help="external directory for this private proposal and decision")
    parser.add_argument("--source-task", required=True)
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--approval-sha256", required=True)
    args = parser.parse_args()
    root = Path(git(Path.cwd(), "rev-parse", "--show-toplevel").decode().strip()).resolve()
    archive = private_directory(args.private_dir) if args.private_dir else private_archive(root)
    print(json.dumps(claim(archive, args.decision_dir, args.source_task, args.candidate, args.approval_sha256, root)))


if __name__ == "__main__":
    try:
        main()
    except (OSError, TypeError, KeyError, ValueError, AttributeError, RuntimeError):
        sys.exit("Private claim refused. Check approval, source, expiry, scope and prior claims.")
