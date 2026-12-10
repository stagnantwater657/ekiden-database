"""Read Phase B history after a review cursor. Never writes files or sends notifications."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

sys.dont_write_bytecode = True
from task_store import digest, load_history, regular, verify_supervisor_archives
from workflow_evidence import archived_ci

WAITING = {"blocked", "failed", "interrupted", "awaiting_authorization"}


def review_facts(record):
    """Compare evidence relevant to a user decision, excluding observation times."""
    remote = record["github_status"]
    branch, head = record["branch"], record["current_sha"]
    pr, pr_ci, workflows = archived_ci(remote, record["task_id"], branch, head)
    pr = pr or {}
    tests = []
    for row in record["test_results"]:
        counts = re.findall(r"(?m)^Ran (\d+) tests?\b", row.get("output", ""))
        tests.append((row["name"], row["exit_code"], counts[-1] if counts else None))
    prompt = record["generated_prompt"]
    return {
        "delivery": (branch, head, record["evidence"].get("git", {}).get("fingerprint")),
        "decision": (record["status"], record["technical_complete"], record["reason"]),
        "authorization": record["authorization"],
        "reviews": record["audit_results"],
        "tests": sorted(tests),
        "github": (remote.get("available"), pr.get("number"), pr.get("headRefOid"),
                   pr.get("state"), pr.get("isDraft"), pr_ci, workflows),
        "proposal": hashlib.sha256(prompt.encode("utf-8")).hexdigest() if prompt else None,
    }


def changes_since(history, after):
    if not history:
        raise ValueError("No verified handoff history")
    previous = {}
    events = []
    reached = after is None
    for record in history:
        cursor = digest(record)
        task = record["task_id"]
        facts = review_facts(record)
        prior = previous.get(task, {})
        changed = [key for key in facts if facts[key] != prior.get(key)]
        resolved = bool(prior) and prior["decision"][0] in WAITING and record["status"] not in WAITING
        evidence_update = bool(prior) and bool({"authorization", "github", "reviews", "tests"} & set(changed))
        reviewable = record["status"] not in ("pending", "running") or resolved or evidence_update
        if reached and changed and reviewable:
            event = {"task_id": task, "sequence": record["sequence"], "status": record["status"],
                     "changed": changed, "proposal_pending_approval": bool(facts["proposal"])}
            if "github" in changed:
                state, failures = facts["github"][-1]
                event.update(workflow_ci=state, failed_attempts=[
                    {"run_id": run_id, "attempt": attempt or None} for run_id, attempt in failures])
            events.append(event)
        previous[task] = facts
        if cursor == after:
            reached = True
    if not reached:
        raise ValueError("Review cursor does not belong to this handoff history")
    return {"cursor": cursor, "events": events}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", required=True, type=Path)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--initial", action="store_true", help="review from the beginning")
    group.add_argument("--after", help="last acknowledged Phase B archive digest")
    args = parser.parse_args()
    folder = args.archive.absolute()
    for parent in (*reversed(folder.parents), folder):
        if not regular(parent, directory=True):
            raise ValueError("Missing archive")
    history = load_history(folder)
    verify_supervisor_archives(folder, history)
    print(json.dumps(changes_since(history, args.after), indent=2))


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, TypeError, ValueError, AttributeError):
        sys.exit("Review unavailable. Check the archive and the last acknowledged cursor.")
