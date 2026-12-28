"""Read-only evidence from the two Ekiden production workflows. Never persist runner logs.

'since' bounds the contiguous recent window of visible official runs. A run-number
gap or missing evidence invalidates earlier coverage. Unknown pagination, concurrent
changes or an active workflow invalidate the window. This says nothing about manual
server changes. Successful attempts of one commit are separate release events.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import io
import json
from pathlib import Path
import re
import subprocess
import zipfile

REPO = "stagnantwater657/ekiden-database"
SOURCE = "deploy-source.yml"
WORKFLOWS = {
    SOURCE: (412159804, "deploy-source", "Request fixed server-side source build"),
    "deploy.yml": (411686899, "build-and-deploy", "Upload, verify, import and activate Ekiden"),
}
MAIN_CHECK = "Require current main HEAD and successful main CI"
STAMP = r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d"
LINE = re.compile(rf"^({STAMP})\.\d+Z (.*)$")
ERRORS = (OSError, ValueError, TypeError, KeyError, AttributeError, zipfile.BadZipFile,
          RuntimeError, subprocess.SubprocessError)


def require(condition):
    if not condition:
        raise ValueError("Missing or inconsistent workflow evidence")


def timestamp(value):
    require(re.fullmatch(STAMP + "Z", value))
    datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
    return value


def get(path):
    """Fixed GitHub endpoint. Capture both streams, including redirect errors."""
    for _ in range(3):
        try:
            return subprocess.run(
                ["gh", "api", "--hostname", "github.com", "--method", "GET",
                 f"repos/{REPO}/actions/{path}"],
                stdin=subprocess.DEVNULL, capture_output=True, timeout=45, check=True,
            ).stdout
        except subprocess.SubprocessError:
            continue
    raise ValueError("GitHub evidence unavailable")


def pages(path, field):
    rows = []
    total = None
    while True:
        sep = "&" if "?" in path else "?"
        page = json.loads(get(f"{path}{sep}per_page=100&page={len(rows) // 100 + 1}"))
        if total is None:
            total = page["total_count"]
        require(page["total_count"] == total and isinstance(page[field], list))
        rows.extend(page[field])
        if len(rows) == total:
            require(len({r["id"] for r in rows}) == total)
            return rows
        require(len(rows) < total and len(page[field]) == 100)


def read_job(run_id, attempt, job):
    # Only read the expected job transcript in memory. Older archives have no
    # per-step files. Never extract files or include server responses in errors.
    data = get(f"runs/{run_id}/attempts/{attempt}/logs")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        entry, = [f for f in archive.infolist() if f.filename == f"0_{job}.txt"]
        require(entry.file_size <= 8 * 1024 * 1024)
        return archive.read(entry).decode("utf-8-sig")


def receipt(workflow, step, text):
    """Return the exact completion second, or None for an explicit build/upload only."""
    source = workflow == SOURCE
    start, end = timestamp(step["started_at"]), timestamp(step["completed_at"])
    mode = "BUILD_ONLY" if source else "UPLOAD_ONLY"
    modes, stages = [], []
    for line in text.splitlines():
        match = LINE.fullmatch(line)
        if not match:
            continue
        at, signal = match[1] + "Z", match[2]
        if not start <= at <= end:
            continue
        flag = re.fullmatch(rf" +{mode}: (true|false)", signal)
        if flag:
            modes.append(flag[1])
        if signal.startswith("Server stage: "):
            stages.append((signal.removeprefix("Server stage: "), timestamp(at)))
        require(not signal.startswith("Server error:"))
    require(modes in (["true"], ["false"]))
    names = [name for name, _ in stages]
    if source:
        only = ["source_build_complete"]
        deployed = only + ["source_health_check", "source_complete"]
    else:
        only = ["upload_complete"]
        deployed = only + ["deploy_complete"]
    relevant = [name for name in names if name in deployed]
    if modes == ["true"]:
        require(relevant == only)
        return None
    require(relevant == deployed and names[-1] == deployed[-1])
    require([at for _, at in stages] == sorted(at for _, at in stages))
    return stages[-1][1]


def successful(item):
    return item["status"] == "completed" and item["conclusion"] == "success"


def events(pair):
    workflow, run = pair
    workflow_id, job_name, step_name = WORKFLOWS[workflow]
    found = []
    known = True
    try:
        require(run["repository"]["full_name"] == run["head_repository"]["full_name"] == REPO)
        require(run["workflow_id"] == workflow_id and run["event"] == "workflow_dispatch")
        require(run["path"] == ".github/workflows/" + workflow and run["head_branch"] == "main")
        require(run["status"] == "completed" and type(run["id"]) is int and run["id"] > 0)
        jobs = pages(f"runs/{run['id']}/jobs?filter=all", "jobs")
        require(0 < len(jobs) == run["run_attempt"])
        for attempt, job in enumerate(sorted(jobs, key=lambda j: j["run_attempt"]), 1):
            require(job["run_attempt"] == attempt and job["run_id"] == run["id"])
            require(job["head_sha"] == run["head_sha"] and job["head_branch"] == "main")
            require(job["name"] == job_name and job["status"] == "completed")
            if attempt == run["run_attempt"]:
                require(run["conclusion"] == job["conclusion"])
            step, = [s for s in job["steps"] if s["name"] == step_name]
            if job["conclusion"] == "failure" and step["conclusion"] in ("failure", "skipped"):
                continue
            require(successful(job) and successful(step))
            if workflow == SOURCE:
                check, = [s for s in job["steps"] if s["name"] == MAIN_CHECK]
                require(successful(check))
            started = timestamp(job["started_at"])
            require(started <= step["started_at"] <= step["completed_at"] <= timestamp(job["completed_at"]))
            try:
                at = receipt(workflow, step, read_job(run["id"], attempt, job_name))
            except ERRORS:
                # A missing transcript need not obscure a later, proven attempt.
                known = False
                continue
            if at:
                found.append({"sha": run["head_sha"], "run_id": run["id"], "workflow": workflow,
                              "started_at": started, "at": at})
        return found, known
    except ERRORS:
        return found, False


def snapshot():
    return [(name, run) for name in WORKFLOWS
            for run in pages(f"workflows/{name}/runs", "workflow_runs")]


def collect():
    history = {"repo": REPO, "successes": [], "uncertain": [], "complete": False, "since": None}
    try:
        runs = snapshot()
        require(runs and len({r["id"] for _, r in runs}) == len(runs))
        holes = []
        for name in WORKFLOWS:
            previous = 0
            for run in sorted((r for w, r in runs if w == name), key=lambda r: r["run_number"]):
                require(re.fullmatch("[0-9a-f]{40}", run["head_sha"]))
                require(run["run_number"] > previous)
                if run["run_number"] != previous + 1:
                    holes.append(timestamp(run["created_at"]))
                previous = run["run_number"]
        with ThreadPoolExecutor(max_workers=3) as pool:
            for (_, run), (found, known) in zip(runs, pool.map(events, runs)):
                history["successes"].extend(found)
                if not known:
                    history["uncertain"].append(run["head_sha"])
                    holes.append(timestamp(run["updated_at"]))
        require(all(r["status"] == "completed" for _, r in runs))
        require(snapshot() == runs)
        history["since"] = max(holes) if holes else min(timestamp(r["created_at"]) for _, r in runs)
        history["complete"] = not holes
    except ERRORS:
        pass  # Incomplete or changed inventories cannot certify a recent window.
    history["successes"].sort(key=lambda event: event["at"], reverse=True)
    history["uncertain"] = sorted(set(history["uncertain"]))
    return history


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Write a new private JSON file instead of stdout")
    args = parser.parse_args()
    result = json.dumps(collect(), indent=2) + "\n"
    if args.output:
        with args.output.open("x", encoding="utf-8") as stream:
            stream.write(result)
    else:
        print(result, end="")
