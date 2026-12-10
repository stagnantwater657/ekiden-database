"""Evaluate GitHub Actions evidence shared by the handoff, relay and supervisor."""

REPO = "stagnantwater657/ekiden-database"
WEB = f"https://github.com/{REPO}"
FAILURES = {"failure", "cancelled", "timed_out", "action_required", "startup_failure", "stale"}
PENDING = {"queued", "pending", "in_progress", "waiting", "requested"}
# This repository's CI is triggered by pushes and pull requests. Its manual
# deployment, diagnostics and privileged PR-target jobs do not attest task CI.
UNRELATED_EVENTS = {"workflow_dispatch", "schedule", "pull_request_target", "workflow_run",
                    "repository_dispatch", "release", "issue_comment", "issues"}


def positive_int(value):
    return type(value) is int and value > 0


def checks_state(pr):
    if pr is None or not pr.get("statusCheckRollup"):
        return "none"
    checks = pr["statusCheckRollup"]
    if not isinstance(checks, list):
        return "unknown"
    states = {"unknown"} if len(checks) >= 100 else set()
    for check in checks:
        if not isinstance(check, dict):
            states.add("unknown")
            continue
        value = check.get("conclusion") or check.get("status") or check.get("state")
        value = value.lower() if isinstance(value, str) else ""
        if value in FAILURES or value == "error":
            states.add("failed")
        elif value in PENDING or value == "expected":
            states.add("pending")
        elif value == "success":
            states.add("passed")
        else:
            states.add("unknown")
    return next(s for s in ("failed", "pending", "unknown", "passed") if s in states)


def run_state(row):
    status = row.get("status")
    conclusion = row.get("conclusion")
    if not isinstance(status, str) or (conclusion is not None and not isinstance(conclusion, str)):
        return "unknown"
    if status in PENDING and conclusion in (None, ""):
        return "pending"
    if status == "completed":
        if conclusion in FAILURES:
            return "failed"
        if conclusion == "success":
            return "passed"
    return "unknown"


def scope_state(row, branch, head):
    """Classify rows before using their state or identity in a notification."""
    if not isinstance(row, dict):
        return "unknown"
    for key, expected in (("headBranch", branch), ("headSha", head),
                          ("headRepository", REPO), ("repository", REPO)):
        value = row.get(key)
        if isinstance(value, str) and value and value != expected:
            return "unrelated"
    event = row.get("event")
    if isinstance(event, str) and event in UNRELATED_EVENTS:
        return "unrelated"
    run_id = row.get("databaseId")
    if (not positive_int(run_id) or not branch or not head or row.get("headBranch") != branch
            or row.get("headSha") != head or row.get("headRepository") != REPO
            or row.get("url") != f"{WEB}/actions/runs/{run_id}"
            or ("repository" in row and row["repository"] != REPO)):
        return "unknown"
    if event == "push":
        return "scoped"
    if event == "pull_request":
        linked = row.get("pullRequests")
        if not isinstance(linked, list) or not linked or not all(positive_int(n) for n in linked):
            return "unknown"
        if ("taskPullRequest" not in row
                or (row["taskPullRequest"] is not None and not positive_int(row["taskPullRequest"]))):
            return "unknown"
        return "scoped" if row["taskPullRequest"] in linked else "unrelated"
    return "unknown"


def workflow_facts(runs, branch, head):
    """Return aggregate state and effective failed (run id, attempt) identities."""
    if not isinstance(runs, list):
        return "unknown", ()
    # The frozen relay reads just the rows. Retain the REST response count
    # with full-page rows so that all three readers can verify completeness.
    counted = any(isinstance(row, dict) and "sourceTotalCount" in row for row in runs)
    if (counted or len(runs) >= 100) and not all(
            isinstance(row, dict) and type(row.get("sourceTotalCount")) is int
            and row["sourceTotalCount"] == len(runs) for row in runs):
        return "unknown", ()
    states = set()
    latest = {}
    for row in runs:
        scope = scope_state(row, branch, head)
        if scope != "scoped":
            if scope == "unknown":
                states.add("unknown")
            continue
        # Phase C v1 used a canonical run URL but did not store attempts. A
        # legacy observation has its own identity (0), never an invented retry.
        attempt = row.get("runAttempt", 0)
        if "runAttempt" in row and not positive_int(attempt):
            states.add("unknown")
            continue
        run_id = row["databaseId"]
        state = run_state(row)
        prior = latest.get(run_id)
        if prior is None or attempt > prior[0]:
            latest[run_id] = (attempt, {state})
        elif attempt == prior[0]:
            prior[1].add(state)
    failures = []
    for run_id, (attempt, observations) in latest.items():
        if "failed" in observations:
            states.add("failed")
            failures.append((run_id, attempt))
        elif len(observations) != 1:
            states.add("unknown")
        else:
            states.update(observations)
    aggregate = next((s for s in ("failed", "pending", "unknown", "passed") if s in states), "none")
    return aggregate, tuple(sorted(failures))


def workflow_ci(runs, branch, head):
    """Phase C relay's existing interface to branch evidence."""
    return workflow_facts(runs, branch, head)[0]


def scoped_receipt(remote):
    """A missing scope on newly shaped REST rows cannot downgrade their checks."""
    runs = remote.get("runs")
    return ("workflow_scope" in remote or
            (isinstance(runs, list) and any(isinstance(row, dict) and "repository" in row for row in runs)))


def archived_ci(remote, task_id, branch, head):
    """Return the verified PR, its checks, and scoped workflow facts."""
    unverified = (None, "unknown", ("unknown", ()))
    runs = remote.get("runs")
    pr = remote.get("pr")
    pr_ci = remote.get("ci", "unknown")
    if remote.get("available") is not True:
        return unverified
    if scoped_receipt(remote):
        scope = remote.get("workflow_scope")
        if not isinstance(runs, list) or not isinstance(scope, dict):
            return unverified
        expected = {"repository": REPO, "task_id": task_id, "branch": branch, "head": head,
                    "total_count": len(runs)}
        if scope != expected or type(scope.get("total_count")) is not int:
            return unverified
        if pr is not None and (
                not isinstance(pr, dict) or not positive_int(pr.get("number"))
                or pr.get("url") != f"{WEB}/pull/{pr['number']}" or pr.get("isCrossRepository") is not False
                or pr.get("baseRefName") != "main" or pr.get("headRefName") != branch
                or pr.get("headRefOid") != head):
            return unverified
        computed = checks_state(pr)
        if computed != pr_ci:
            pr_ci = "failed" if computed == "failed" else "unknown"
        number = pr["number"] if pr else None
        if any(not isinstance(row, dict) or "repository" not in row or "runAttempt" not in row
               or (row.get("event") == "pull_request" and row.get("taskPullRequest") != number)
               for row in runs):
            return unverified
    state, failures = workflow_facts(runs, branch, head)
    if state in ("failed", "pending"):
        return pr, pr_ci, (state, failures)
    # Early Phase B snapshots neither bound the source repository nor attested
    # the total count. They remain readable without becoming proof of success.
    if remote.get("workflow_ci") != state:
        state = "unknown"
    return pr, pr_ci, (state, failures)


def scoped_runs(response, pr):
    """Preserve source and attempt from the repository-scoped REST response."""
    if not isinstance(response, dict):
        raise ValueError("Missing workflow run response")
    rows, total = response.get("workflow_runs"), response.get("total_count")
    if not isinstance(rows, list) or type(total) is not int or total != len(rows):
        raise ValueError("Incomplete workflow run evidence")
    result = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Malformed workflow run")
        links = row.get("pull_requests")
        result.append({
            "databaseId": row["id"], "name": row.get("name"), "status": row["status"],
            "conclusion": row["conclusion"], "headSha": row["head_sha"], "headBranch": row["head_branch"],
            "repository": (row.get("repository") or {}).get("full_name"),
            "headRepository": (row.get("head_repository") or {}).get("full_name"),
            "event": row["event"], "url": row["html_url"], "runAttempt": row.get("run_attempt"),
            "pullRequests": [link["number"] for link in links] if isinstance(links, list) else None,
            "taskPullRequest": pr["number"] if pr else None,
        })
    if total >= 100:
        for row in result:
            row["sourceTotalCount"] = total
    return result
