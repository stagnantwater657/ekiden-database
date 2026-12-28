"""Project a pinned Phase B/C handoff into the public schema for Issue 36."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys

sys.dont_write_bytecode = True
from task_decision import digest, evaluate, validate_spec
from task_handoff import checks_state, private_archive, workflow_ci
from task_store import digest as archive_digest, load_history, regular


REPOSITORY = "stagnantwater657/ekiden-database"
ISSUE = 36
WEB = f"https://github.com/{REPOSITORY}"
MARKER = "<!-- ekiden-relay-v1 "
LEGACY_MARKER = "<!-- phase-c-relay-event:v1 -->"
LEGACY_EVENT_ID = "df4fbe805704cb73eb2ed7d3288e3ad6e98ce825ef994a25ebcc8653f2ae3b88"
LEGACY_EVENT_SHA = "21ad61f87b7c7cdee09a0c44b88e020a45e31ee5adfcced9abdf2df8adda0f8c"
LEGACY_BODY_SHA = "a645d7544672eae74683ec6ec9ce1026c862e5c0ff311918dcbf950192e021d8"
# An operator can add a reviewed public task identity here. Arbitrary local IDs,
# branch names, URLs and titles are never copied to the public destination.
TASKS = {
    "phase-b-completion-handoff": ("Automation Phase B", "codex/phase-b-task-handoff", ("phase-b",)),
    "phase-c-github-handoff": ("Automation Phase C", "codex/phase-c-github-handoff", ("phase-b", "phase-c")),
}
SUITES = {"phase-b": "tests/automation_phase_b_test.py", "phase-c": "tests/automation_phase_c_test.py"}
TERMINAL = {"completed", "awaiting_review", "failed", "blocked", "interrupted", "awaiting_authorization"}
FIELDS = {"schema_version", "event_id", "task_id", "phase", "sequence", "status", "technical_complete",
          "branch", "baseline_sha", "current_sha", "delivery_fingerprint", "source_digest", "pr", "ci",
          "tests", "auditor", "tester", "blocked_reason", "next_task", "prompt_reference",
          "evidence_links", "created_at"}
SENSITIVE = re.compile(
    r"(?:\b(?:github_pat_|gh[pousr]_|sk-|AKIA|ASIA)[A-Za-z0-9_-]{12,}|"
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|\bauth\.json\b|\bBearer\s+[\w./+=-]+|"
    r"\b[A-Z]:[/\\]|/(?:home|Users)/|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,})",
    re.IGNORECASE,
)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def keys(obj, expected):
    require(isinstance(obj, dict) and obj.keys() == expected, "Unexpected relay fields")


def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False)


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def event_id_for(task_id, sequence):
    require(isinstance(task_id, str) and task_id in TASKS and type(sequence) is int and 0 < sequence <= 99_999_999,
            "Unknown public task or invalid sequence")
    return sha(canonical([REPOSITORY, ISSUE, task_id, sequence]))


def utc_time(raw):
    require(isinstance(raw, str) and len(raw) <= 40, "Invalid archive timestamp")
    stamp = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    require(stamp.utcoffset() is not None, "Archive timestamp lacks offset")
    return stamp.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def links(head, pr):
    result = [f"{WEB}/issues/{ISSUE}", f"{WEB}/commit/{head}"]
    if pr is not None:
        result.append(f"{WEB}/pull/{pr['number']}")
    return result


def reason_for(status, ci, tests, auditor, tester):
    if status == "failed":
        if ci == "failed":
            return "ci_failed"
        if any(t["exit_code"] != 0 for t in tests):
            return "tests_failed"
        if "failed" in (auditor, tester):
            return "review_failed"
        return "task_failed"
    if status == "blocked":
        if ci == "unknown":
            return "github_evidence_unavailable"
        if not tests or any(t["exit_code"] is None for t in tests):
            return "test_evidence_incomplete"
        return "evidence_blocked"
    return {"interrupted": "interrupted",
            "awaiting_authorization": "authorization_required",
            "awaiting_review": "user_review_required", "completed": None}[status]


def validate_event(event):
    """Validate only the public contract. Authenticity requires a separate trusted digest."""
    keys(event, FIELDS)
    require(type(event["schema_version"]) is int and event["schema_version"] == 1, "Unknown relay schema")
    task_id = event["task_id"]
    require(event["event_id"] == event_id_for(task_id, event["sequence"]), "Incorrect event ID")
    phase, branch, suites = TASKS[task_id]
    require((event["phase"], event["branch"]) == (phase, branch), "Unapproved public labels")
    require(all(digest(event[k], 40) for k in ("baseline_sha", "current_sha"))
            and all(digest(event[k], 64) for k in ("delivery_fingerprint", "source_digest")), "Invalid digest")
    require(event["created_at"] == utc_time(event["created_at"]), "Noncanonical relay timestamp")
    status, complete = event["status"], event["technical_complete"]
    require(status in TERMINAL and complete is (status in ("completed", "awaiting_review")),
            "Unpublishable or inconsistent status")
    pr, ci = event["pr"], event["ci"]
    if pr is not None:
        keys(pr, {"number", "state"})
        require(type(pr["number"]) is int and 0 < pr["number"] < 2**31
                and pr["state"] in ("OPEN", "MERGED", "CLOSED"), "Invalid PR")
    require(ci in ("passed", "pending", "failed", "unknown", "none"), "Invalid CI status")
    tests = event["tests"]
    require(isinstance(tests, list) and len(tests) <= len(suites), "Invalid test receipts")
    for test in tests:
        keys(test, {"name", "exit_code", "count"})
        code = test["exit_code"]
        require(test["name"] in suites and (code is None or type(code) is int and -(2**31) <= code < 2**32),
                "Invalid public test receipt")
        count = test["count"]
        require(count is None or type(count) is int and 0 < count < 1_000_000, "Invalid test count")
    names = [test["name"] for test in tests]
    require(names == sorted(set(names)), "Duplicate or unordered test receipts")
    audit, tester = event["auditor"], event["tester"]
    require(all(v in ("passed", "failed", "unverified") for v in (audit, tester)), "Invalid review verdict")
    if complete:
        require(ci in ("none", "passed") and (pr is None or ci == "passed")
                and audit == tester == "passed" and names == list(suites)
                and all(t["exit_code"] == 0 and t["count"] is not None for t in tests),
                "Insufficient completion evidence")
    require(event["blocked_reason"] == reason_for(status, ci, tests, audit, tester), "Invalid reason code")
    ref = event["prompt_reference"]
    if ref is None:
        require(event["next_task"] is None, "Missing prompt reference")
    else:
        keys(ref, {"method", "sha256"})
        require(complete and ref["method"] == "user_private_attachment" and digest(ref["sha256"], 64)
                and event["next_task"] == task_id + "-review", "Unsafe prompt reference")
    require(event["evidence_links"] == links(event["current_sha"], pr), "Unapproved evidence link")
    require(not SENSITIVE.search(canonical(event)), "Sensitive public content")


def event_digest(event):
    validate_event(event)
    return sha(canonical(event))


def body_for(event):
    validate_event(event)
    return f"{MARKER}{event['event_id']} -->\n```json\n{canonical(event)}\n```"


def parse_body(body):
    require(isinstance(body, str) and len(body) < 8192, "Invalid public event body")
    if body.startswith(LEGACY_MARKER):
        # This one published envelope is immutable, including its prose and LF bytes.
        require(sha(body) == LEGACY_BODY_SHA, "Historical comment body differs from its pinned bytes")
        payload = body.partition("\n```json\n")[2].partition("\n```\n")[0]
        event = json.loads(payload)
        require(event_digest(event) == LEGACY_EVENT_SHA and event["event_id"] == LEGACY_EVENT_ID,
                "Historical event differs from its pinned identity")
        return event
    lines = body.split("\n")
    require(len(lines) == 4, "Invalid public event framing")
    event = json.loads(lines[2])
    require(body == body_for(event), "Noncanonical public event")
    return event


def public_review(record, role, fingerprint):
    receipt = record["audit_results"].get(role)
    if not isinstance(receipt, dict) or receipt.get("fingerprint") != fingerprint:
        return "unverified"
    owners = [a for a in record["agent_assignments"] if a.get("id") == receipt.get("id")]
    if len(owners) != 1 or owners[0]["role"] != role or owners[0]["scope"]:
        return "unverified"
    verdict = receipt.get("verdict")
    if verdict == "failed":
        return "failed"
    if verdict == "passed" and owners[0]["status"] == "completed" and owners[0].get("result"):
        return "passed"
    return "unverified"


def public_tests(record, fingerprint, profiles):
    tests = []
    for row in record["test_results"]:
        name = row["name"]
        require(name in profiles and row.get("command") == ["python", "-B", SUITES[name]]
                and row.get("fingerprint") == fingerprint, "Unknown or unbound test receipt")
        matches = re.findall(r"(?m)^Ran ([1-9][0-9]{0,5}) tests?(?: in [0-9.]+s)?\r?$", row.get("output", ""))
        tests.append({"name": name, "exit_code": row["exit_code"], "count": int(matches[-1]) if matches else None})
    return sorted(tests, key=lambda t: t["name"])


def project(base, record, source_digest):
    task_id = record["task_id"]
    phase, branch, suites = TASKS[task_id]
    evidence = record["evidence"]
    git = evidence["git"]
    head, fp = record["current_sha"], git["fingerprint"]
    require((record["phase"], record["branch"], git["branch"], git["head"]) == (phase, branch, branch, head),
            "Source labels or commit inconsistent")
    status, accepted = record["status"], record["technical_complete"]
    require(status in TERMINAL, "Source task is still pending or running")
    # Reuse the producer's own completion gate with its archived inputs. Any
    # local workflow authorization here concerns the task, never the later POST.
    spec = {k: record[k] for k in ("task_id", "phase", "task_title", "branch", "baseline_sha", "target", "authorization")}
    spec.update(agents=record["agent_assignments"], reviews=record["audit_results"], test_profiles=list(suites),
                event=evidence["event"], requirements=evidence["requirements"], candidates=[])
    validate_spec(spec)
    remote = record["github_status"]
    obs = dict(evidence, tests=record["test_results"], github=remote)
    evaluated, verified, _ = evaluate(spec, obs)
    # The archive layer can additionally block a frozen task after a fingerprint
    # change. Preserve that stricter decision even if the evidence gate passed.
    if status != "blocked" or accepted:
        require(verified is accepted and evaluated == status, "Status differs from the archived evidence")
    pr, ci = remote["pr"], remote["ci"]
    branch_ci = workflow_ci(remote.get("runs"), branch, head, remote)
    if "workflow_ci" in remote:
        require(remote["workflow_ci"] == branch_ci, "Branch CI differs from archived workflow runs")
    if pr is not None:
        require(pr.get("headRefOid") == head and pr.get("baseRefName") == "main"
                and pr.get("headRefName") == branch and pr.get("isCrossRepository") is False
                and pr.get("url") == f"{WEB}/pull/{pr['number']}" and checks_state(pr) == ci,
                "PR or check evidence differs from this handoff")
        if accepted:
            require(ci == "passed", "PR completion requires passed PR checks")
        pr = {"number": pr["number"], "state": pr["state"]}
    else:
        require(ci in ("none", "unknown"), "Unexpected PR check state without a PR")
    ci = next(state for state in ("failed", "pending", "unknown", "passed", "none") if state in (ci, branch_ci))
    tests = public_tests(record, fp, suites)
    audit, tester = (public_review(record, role, fp) for role in ("auditor", "tester"))
    prompt_ref = next_id = None
    if record["next_task"] is not None:
        proposal = record["next_task"]
        require(proposal["id"] == task_id + "-review" and proposal.get("requires_user_confirmation") is True,
                "Unapproved next-task label")
        outbox = base / "outbox"
        attachment = outbox / (task_id + ".md")
        require(record["prompt_path"] == f"outbox/{task_id}.md"
                and regular(outbox, directory=True) and regular(attachment), "Missing or linked prompt attachment")
        raw = attachment.read_bytes()
        require(raw == record["generated_prompt"].encode("utf-8"), "Attachment differs from archived UTF-8 bytes")
        next_id = proposal["id"]
        prompt_ref = {"method": "user_private_attachment", "sha256": hashlib.sha256(raw).hexdigest()}
    event = {"schema_version": 1, "event_id": event_id_for(task_id, record["sequence"]),
             "task_id": task_id, "sequence": record["sequence"], "phase": phase,
             "status": status, "technical_complete": accepted, "branch": branch,
             "baseline_sha": record["baseline_sha"], "current_sha": head, "pr": pr, "ci": ci,
             "delivery_fingerprint": fp, "source_digest": source_digest, "tests": tests,
             "auditor": audit, "tester": tester, "blocked_reason": reason_for(status, ci, tests, audit, tester),
             "next_task": next_id, "prompt_reference": prompt_ref,
             "evidence_links": links(head, pr), "created_at": utc_time(record["updated_at"])}
    validate_event(event)
    return event


def load_event(base: Path, task_id: str, sequence: int, source_digest: str):
    """Load the latest revision of this task. The pin must come from a trusted handoff."""
    event_id_for(task_id, sequence)
    require(digest(source_digest, 64), "Expected a trusted full source digest")
    base = Path(base).absolute()
    for path in (*reversed(base.parents), base):
        require(regular(path, directory=True), "Invalid archive directory")
    records = load_history(base)
    record = next((r for r in reversed(records) if r["task_id"] == task_id), None)
    require(record is not None and record["sequence"] == sequence, "Missing or superseded task revision")
    require(archive_digest(record) == source_digest, "Archive digest conflicts with trusted pin")
    return project(base, record, source_digest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, help="explicit archive for read-only inspection")
    parser.add_argument("--task-id", required=True, choices=TASKS)
    parser.add_argument("--sequence", required=True, type=int)
    parser.add_argument("--source-digest", required=True)
    args = parser.parse_args()
    base = args.base if args.base is not None else private_archive(Path(__file__).resolve().parents[2])
    event = load_event(base, args.task_id, args.sequence, args.source_digest)
    print(json.dumps(event, ensure_ascii=True, indent=2, sort_keys=True))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError, OverflowError) as exc:
        sys.exit(f"Relay event refused: {type(exc).__name__}")
