"""Evaluate GitHub Actions evidence shared by the handoff, relay and supervisor."""

from datetime import datetime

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


def recovery_pr(remote):
    # A commit's checks can be shared by PRs against different base branches.
    # Require the same unambiguous association on collection and on replay.
    if not remote or "workflow_scope" not in remote:
        return None
    pr, candidates = remote.get("pr"), remote.get("branch_prs")
    if (not isinstance(pr, dict) or not isinstance(candidates, list) or len(candidates) >= 100
            or not all(isinstance(p, dict) and p.get("headRefOid") for p in candidates)):
        return None
    matches = [p for p in candidates if p["headRefOid"] == pr.get("headRefOid")]
    if (len(matches) == 1 and positive_int(matches[0].get("number"))
            and all(matches[0].get(k) == pr.get(k) for k in ("number", "state", "url", "baseRefName"))):
        return pr
    return None


def merged_job_path(row, pr, branch, head):
    """Only an explicit empty association on the exact merged PR can be repaired."""
    run, attempt = row.get("databaseId"), row.get("runAttempt")
    if (row.get("event") != "pull_request" or row.get("pullRequests") != []
            or not positive_int(run) or not positive_int(attempt)
            or row.get("repository") != REPO or row.get("headRepository") != REPO
            or row.get("headBranch") != branch or row.get("headSha") != head
            or row.get("url") != f"{WEB}/actions/runs/{run}"
            or not isinstance(pr, dict) or pr.get("state") != "MERGED" or pr.get("isDraft") is not False
            or pr.get("isCrossRepository") is not False or pr.get("baseRefName") != "main"
            or pr.get("headRefName") != branch or pr.get("headRefOid") != head
            or not positive_int(pr.get("number")) or not positive_int(row.get("taskPullRequest"))
            or pr["number"] != row["taskPullRequest"] or pr.get("url") != f"{WEB}/pull/{pr['number']}"):
        return None
    try:
        datetime.strptime(pr.get("mergedAt"), "%Y-%m-%dT%H:%M:%SZ")
    except (TypeError, ValueError):
        return None
    checks = pr.get("statusCheckRollup")
    if (not isinstance(checks, list) or not 0 < len(checks) < 100
            or not any(isinstance(c, dict) and isinstance(c.get("detailsUrl"), str)
                       and c["detailsUrl"].startswith(row["url"] + "/job/") for c in checks)):
        return None
    return f"repos/{REPO}/actions/runs/{run}/attempts/{attempt}/jobs?per_page=100"


def job_evidence(response):
    """Retain only matching fields, never steps, runner identities or logs."""
    jobs = response.get("jobs") if isinstance(response, dict) else None
    if not isinstance(jobs, list) or not all(isinstance(j, dict) for j in jobs):
        return None
    fields = ("id", "run_id", "run_attempt", "head_sha", "head_branch", "html_url",
              "name", "workflow_name", "status", "conclusion")
    return {"total_count": response.get("total_count"),
            "jobs": [{field: j.get(field) for field in fields} for j in jobs]}


def merged_jobs_match(row, pr, branch, head):
    # Recheck the two independent sources on every archive read. A run link,
    # a matching SHA or a cached success flag alone is not a PR association.
    proof = row.get("jobEvidence")
    if not isinstance(proof, dict) or not merged_job_path(row, pr, branch, head):
        return False
    jobs = proof.get("jobs")
    if (not isinstance(jobs, list) or not positive_int(proof.get("total_count"))
            or not 0 < len(jobs) == proof["total_count"] < 100):
        return False
    prefix = row["url"] + "/job/"
    checks = {}
    for check in pr["statusCheckRollup"]:
        if not isinstance(check, dict):
            return False
        url = check.get("detailsUrl")
        if isinstance(url, str) and url.startswith(prefix):
            if check.get("__typename") != "CheckRun" or url in checks:
                return False
            checks[url] = check
    for job in jobs:
        if (not isinstance(job, dict) or not positive_int(job.get("id"))
                or not positive_int(job.get("run_id")) or job["run_id"] != row["databaseId"]
                or not positive_int(job.get("run_attempt")) or job["run_attempt"] != row["runAttempt"]
                or job.get("head_sha") != head or job.get("head_branch") != branch
                or job.get("html_url") != prefix + str(job["id"])):
            return False
        check = checks.pop(job["html_url"], None)
        if (not check or not all(isinstance(job.get(k), str) and job[k].strip()
                                 for k in ("name", "workflow_name", "status", "conclusion"))
                or check.get("name") != job["name"]
                or not check.get("workflowName") == job["workflow_name"] == row.get("name")
                or job["status"] != "completed" or check.get("status") != "COMPLETED"
                or check.get("conclusion") != job["conclusion"].upper()):
            return False
    return not checks


def scope_state(row, branch, head, pr=None):
    """Classify rows before using their state or identity in a notification."""
    if not isinstance(row, dict):
        return "unknown"
    if "jobEvidence" in row:
        return "scoped" if merged_jobs_match(row, pr, branch, head) else "unknown"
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


def workflow_facts(runs, branch, head, remote=None):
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
    pr = recovery_pr(remote)
    for row in runs:
        scope = scope_state(row, branch, head, pr)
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


def workflow_ci(runs, branch, head, remote=None):
    """Phase C relay's existing interface to branch evidence."""
    return workflow_facts(runs, branch, head, remote)[0]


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
    state, failures = workflow_facts(runs, branch, head, remote)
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
