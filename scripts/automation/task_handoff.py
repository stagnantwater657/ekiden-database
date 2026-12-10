"""Collect a foreground Codex handoff. Network operations use read-only gh commands."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
from task_decision import build_handoff, text, validate_spec
from task_store import check_id, digest as record_digest, load_history, publish, restore

REPO = "stagnantwater657/ekiden-database"
BASE = "docs/automation"
SOURCE_FILES = ("task_handoff.py", "task_decision.py", "task_store.py")
TEST = "tests/automation_phase_b_test.py"
DEFAULT_TASK = BASE + "/tasks/phase-b.json"


def run(root, args, timeout=30):
    return subprocess.run(args, cwd=root, capture_output=True, timeout=timeout,
                          env={**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GH_PROMPT_DISABLED": "1",
                               "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1"})


def git(root, *args):
    result = run(root, ["git", "--no-optional-locks", *args])
    result.check_returncode()
    return result.stdout


def safe_file(root, name):
    if not isinstance(name, str) or not name or "\\" in name or ":" in name:
        raise ValueError(f"Invalid repository path {name!r}")
    rel = PurePosixPath(name)
    if (rel.is_absolute() or rel.as_posix() != name or not rel.parts
            or any(x in (".", "..") or x.lower() == ".git" or PureWindowsPath(x).is_reserved()
                   for x in rel.parts)):
        raise ValueError(f"Invalid repository path {name!r}")
    path = root / rel
    if path.resolve() != path or not path.is_relative_to(root):
        raise ValueError(f"Linked path outside the input contract: {name}")
    return path


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def output_paths(root):
    owned = set()
    for rec in load_history(safe_file(root, BASE)):
        owned.add(f"{BASE}/history/{rec['sequence']:08d}-{record_digest(rec)}.json")
        owned.add(BASE + "/task-handoff.json")
        if rec["prompt_path"]:
            owned.add(f"{BASE}/{rec['prompt_path']}")
    return owned


def static_receipt(spec):
    # The session supplies outcomes after inspectors have signed the work.
    stable = {k: v for k, v in spec.items() if k not in ("agents", "event", "reviews")}
    stable["agents"] = [{k:v for k,v in a.items() if k not in ("status","result")}
                        for a in spec.get("agents", [])]
    return stable


def git_snapshot(root, spec):
    root = Path(root).resolve()
    baseline = spec["baseline_sha"]
    if not re.fullmatch("[0-9a-f]{40}", baseline):
        raise ValueError("Expected a full baseline SHA")
    head = git(root, "rev-parse", "HEAD").decode().strip()
    branch = git(root, "branch", "--show-current").decode().strip()
    ancestor = run(root, ["git", "merge-base", "--is-ancestor", baseline, head]).returncode == 0
    entries = git(root, "status", "--porcelain=v1", "--no-renames", "-z", "--untracked-files=all").split(b"\0")
    changes = [(e[:2].decode("ascii"), os.fsdecode(e[3:])) for e in entries if e]
    ignored = git(root, "ls-files", "--others", "--ignored", "--exclude-standard", "-z").split(b"\0")
    changes.extend(("!!", os.fsdecode(e)) for e in ignored if e)
    outputs = output_paths(root)
    changes = [{"path": p, "status": s} for s, p in sorted(changes) if p not in outputs]
    committed = []
    if ancestor:
        tokens = git(root, "diff", "--no-renames", "--name-status", "-z", baseline, head).split(b"\0")[:-1]
        committed = [{"status": s.decode("ascii"), "path": os.fsdecode(p)}
                     for s, p in zip(tokens[::2], tokens[1::2]) if os.fsdecode(p) not in outputs]
    declared = spec["authorization"]["files"]
    if not isinstance(declared, list) or not declared or len(set(declared)) != len(declared):
        raise ValueError("Expected unique, nonempty authorization.files")
    files = {}
    missing = []
    for name in sorted(declared):
        path = safe_file(root, name)
        if not path.is_file():
            missing.append(name)
        else:
            files[name] = sha(path.read_bytes())
    # Sign task scope and selected inputs, excluding attestations that sign this digest.
    task_file = spec.get("record_path")
    receipt_changes = []
    stable = static_receipt(spec)
    if task_file in files:
        files[task_file] = sha(json.dumps(stable, sort_keys=True, ensure_ascii=False).encode())
        # Only an unstaged, text-only receipt edit to an already committed task
        # can be a signature. Staging, different scope, modes or delivery edits stay dirty.
        row = {"path":task_file, "status":" M"}
        if row in changes and not git(root,"diff","--summary","--",task_file):
            previous = json.loads(git(root,"show","HEAD:" + task_file))
            if static_receipt(previous) == stable:
                changes.remove(row)
                receipt_changes.append(row)
    signed = {"head": head, "branch": branch, "baseline": baseline, "files": files, "task_spec": stable,
              "changes": changes, "committed_changes": committed,
              "index_delta":sha(git(root,"diff","--cached","--no-ext-diff","--no-textconv","--binary","HEAD")),
              "plan_sha256":sha(safe_file(root, "docs/PROJECT_PLAN.md").read_bytes()),
              "history_input_sha256":sha(safe_file(root, BASE + "/phase-a-state.json").read_bytes())}
    return {"branch": branch, "head": head, "changes": changes, "committed_changes": committed,
            "receipt_changes": receipt_changes,
            "exists_baseline": ancestor, "missing_files": missing, "file_fingerprints": files,
            "staged_diff_sha256": signed["index_delta"],
            "fingerprint": sha(json.dumps(signed, sort_keys=True, ensure_ascii=True).encode())}


def gh_json(root, args):
    result = run(root, ["gh", *args, "--repo", REPO], timeout=25)
    if result.returncode:
        raise ValueError(f"gh {args[0]} {args[1]} exited {result.returncode}")
    return json.loads(result.stdout.decode("utf-8"))


def checks_state(pr):
    if pr is None or not pr.get("statusCheckRollup"):
        return "none"
    states = []
    for check in pr["statusCheckRollup"]:
        value = (check.get("conclusion") or check.get("status") or check.get("state") or "").upper()
        if value in ("FAILURE", "ERROR", "CANCELLED", "TIMED_OUT", "ACTION_REQUIRED", "STARTUP_FAILURE", "STALE"):
            states.append("failed")
        elif value in ("QUEUED", "PENDING", "IN_PROGRESS", "WAITING", "REQUESTED", "EXPECTED"):
            states.append("pending")
        elif value == "SUCCESS":
            states.append("passed")
        else:
            states.append("unknown")
    return next((s for s in ("failed","pending","unknown") if s in states), "passed")


def github_snapshot(root, spec, local):
    result = {"available": False, "pr": None, "ci":"unknown", "issues":[], "open_prs":[], "runs":[]}
    try:
        origin = git(root, "remote", "get-url", "origin").decode().strip().removesuffix(".git")
        if origin not in (f"https://github.com/{REPO}", f"git@github.com:{REPO}",
                          f"ssh://git@github.com/{REPO}"):
            raise ValueError("Origin does not match the authorized repository")
        fields = "number,url,state,isDraft,headRefName,headRefOid,baseRefName,isCrossRepository,mergedAt,statusCheckRollup"
        queries = {
            "branch_prs":["pr","list","--head",local["branch"],"--state","all","--limit","100","--json",fields],
            "open_prs":["pr","list","--state","open","--limit","100","--json","number,url,title,headRefName,headRefOid,isDraft"],
            "runs":["run","list","--commit",local["head"],"--limit","100","--json","databaseId,name,status,conclusion,headSha,headBranch,event,url"],
        }
        issue_numbers = spec.get("issue_numbers", [])
        if not isinstance(issue_numbers,list) or any(type(n)!=int or n<=0 for n in issue_numbers):
            raise ValueError("Invalid issue numbers")
        queries.update({f"issue_{n}":["issue","view",str(n),"--json","number,state,title,url"] for n in issue_numbers})
        if spec.get("previous_pr") is not None:
            n = spec["previous_pr"]
            if type(n) is not int or n <= 0:
                raise ValueError("Invalid historical PR number")
            queries["previous_pr"] = ["pr","view",str(n),"--json","number,url,state,baseRefName,mergeCommit,mergedAt"]
        with ThreadPoolExecutor(max_workers=4) as executor:
            values = dict(zip(queries, executor.map(lambda a: gh_json(root, a), queries.values())))
        result.update(open_prs=values["open_prs"], runs=values["runs"],
                      issues=[values[f"issue_{n}"] for n in issue_numbers])
        result["previous_pr"] = values.get("previous_pr")
        branches = [pr for pr in values["branch_prs"] if not pr["isCrossRepository"]
                    and pr["headRefName"] == local["branch"] and pr["baseRefName"] == "main"]
        exact = [pr for pr in branches if pr["headRefOid"] == local["head"]]
        pr = max(exact, key=lambda x:x["number"], default=None)
        result.update(available=True, pr=pr, ci=checks_state(pr), branch_prs=[
            {"number":x["number"],"state":x["state"],"headRefOid":x["headRefOid"],"url":x["url"]} for x in branches])
    except (OSError, ValueError, subprocess.SubprocessError) as err:
        result["error"] = str(err)
    return result


def test_receipts(root, spec, fingerprint):
    if spec.get("test_profiles") != ["phase-b"]:
        raise ValueError("Supported foreground test profile: phase-b")
    # Fixed local profile. Never interpret commands in plans, receipts or generated prompts.
    with tempfile.TemporaryDirectory(prefix="ekiden-phase-b-check-") as folder:
        checkout = Path(folder)
        for name in [*("scripts/automation/" + f for f in SOURCE_FILES), TEST]:
            dest = checkout / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(safe_file(root, name), dest)
        command = [sys.executable, "-B", TEST]
        try:
            r = run(checkout, command, timeout=180)
            output = (r.stdout+r.stderr).decode("utf-8",errors="replace")
            output = re.sub(r"(Ran \d+ tests?) in [\d.]+s", r"\1", output)
            code = r.returncode
        except (OSError, subprocess.TimeoutExpired) as err:
            output, code = str(err), None
    return [{"name":"phase-b","command":["python","-B",TEST],"exit_code":code,
             "output":output.strip()[-1800:],"fingerprint":fingerprint}]


def read_turn(path, expected_thread_id, spec):
    """Read the last turn of a caller-supplied, completed exec --json capture."""
    if not expected_thread_id:
        raise ValueError("Set cli_thread_id in the task receipt before using a CLI capture")
    agents = [dict(a) for a in spec["agents"]]
    bound = {a["thread_id"]: a for a in agents if a.get("thread_id")}
    seen_thread = False
    event = "interrupted"
    active = False
    states = {"pending_init":"pending","running":"running","completed":"completed",
              "interrupted":"interrupted","errored":"failed","shutdown":"interrupted","not_found":"interrupted"}
    for line in Path(path).read_text(encoding="utf-8-sig").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        kind = row.get("type")
        if kind == "thread.started":
            if seen_thread or row.get("thread_id") != expected_thread_id:
                raise ValueError("CLI capture has the wrong or multiple threads")
            seen_thread = True
        elif not seen_thread:
            raise ValueError("Missing CLI thread identity")
        elif kind == "turn.started":
            active, event = True, "interrupted"
            for agent in bound.values():
                agent.update(status="pending", result="")
        elif kind in ("turn.completed", "turn.failed"):
            if not active:
                raise ValueError("Unexpected CLI terminal event")
            active, event = False, "finished" if kind == "turn.completed" else "failed"
        # A stream error can precede a normal terminal event. A capture ending
        # after an error without that terminal event remains interrupted.
        elif active and kind in ("item.completed", "item.updated"):
            item = row.get("item", {})
            if item.get("type") == "collab_tool_call":
                for identifier, state in item.get("agents_states", {}).items():
                    if identifier in bound:
                        bound[identifier].update(status=states.get(state.get("status"),"pending"),
                                                 result=state.get("message") or "")
    if not seen_thread:
        raise ValueError("Missing CLI thread identity")
    if spec.get("event") in ("paused","interrupted","failed"):
        event = spec["event"]
    return event, agents


def observation(root, spec, with_tests):
    local = git_snapshot(root, spec)
    plan_path = "docs/PROJECT_PLAN.md"
    raw = safe_file(root, plan_path).read_bytes()
    previous = read_json(safe_file(root, BASE + "/phase-a-state.json"))
    remote = github_snapshot(root, spec, local)
    prior_pr = remote.get("previous_pr") or {}
    merge_sha = (prior_pr.get("mergeCommit") or {}).get("oid", "")
    merged_in_baseline = (prior_pr.get("state") == "MERGED" and prior_pr.get("baseRefName") == "main"
                          and re.fullmatch("[0-9a-f]{40}", merge_sha)
                          and run(root, ["git", "merge-base", "--is-ancestor", merge_sha, spec["baseline_sha"]]).returncode == 0)
    observed = {"git":local,"github":remote,
                "plan":{"path":plan_path,"sha256":sha(raw),"context":raw.decode("utf-8")},
                "previous_phase":{"task_id":"phase-a-native-agents","status":previous["status"],
                    "source":BASE + "/phase-a-state.json","task":previous["task"],
                    "technical_complete": bool(merged_in_baseline), "merged_pr":prior_pr or None,
                    "note":"status 是 Phase A 的归档值。合并证据单列，不推定部署。"},
                "tests":[]}
    eligible = (spec.get("event") == "finished" and spec["authorization"].get("granted") is True
                and text(spec["authorization"].get("source")) and local["exists_baseline"]
                and local["branch"] == spec["branch"] and not local["missing_files"]
                and all(c["path"] in spec["authorization"]["files"]
                        for c in local["changes"] + local["committed_changes"]))
    if with_tests and eligible:
        observed["tests"] = test_receipts(root, spec, local["fingerprint"])
        if git_snapshot(root,spec)["fingerprint"] != local["fingerprint"]:
            raise ValueError("Task inputs changed during tests; collect again")
    return observed


def display(s):
    parts = [f"{s['phase']} | {s['task_id']} | {s['status']}", s['task_title'],
             f"{s['branch']} @ {s['current_sha']}", s["reason"]]
    for a in s["agent_assignments"]:
        parts.append(f"Agent {a['id']} [{a['role']}] {a['status']}: {a.get('result') or '待回报'}")
    for t in s["test_results"]:
        parts.append(f"Test {t['name']}: exit {t['exit_code']}")
    gh = s["github_status"]
    parts.extend([f"PR {gh['pr']['url'] if gh.get('pr') else ('none' if gh['available'] else 'unknown')} | CI {gh['ci']}",
                  "阻塞 " + json.dumps(s["blocked_tasks"],ensure_ascii=False),
                  "建议 " + (s["next_task"]["title"] if s.get("next_task") else "等待证据或授权")])
    if s.get("generated_prompt"):
        parts.extend([s["prompt_path"], "", s["generated_prompt"]])
    return "\n".join(parts)


def private_directory(path):
    folder = path.absolute()
    if folder != folder.resolve() or not folder.is_dir():
        raise ValueError("Expected an existing, unlinked private directory")
    if any((p / ".git").exists() for p in (folder, *folder.parents)):
        raise ValueError("Private handoff must be outside Git worktrees")
    return folder


def attach_supervisor_draft(record, spec, folder):
    """Use the independently reviewed draft only for the candidate selected by Phase B."""
    binding = spec.get("supervisor_draft")
    if binding is None or not record["technical_complete"] or record["next_task"] is None:
        return record
    if not folder or not isinstance(binding, dict) or set(binding) != {"id", "sha256"}:
        raise ValueError("A supervisor draft requires a private archive and an explicit binding")
    check_id(binding["id"])
    if binding["id"] != record["next_task"]["id"]:
        raise ValueError("Supervisor draft differs from the selected candidate")
    raw = safe_file(folder, binding["id"] + ".md").read_bytes()
    if sha(raw) != binding["sha256"]:
        raise ValueError("Supervisor draft digest differs from the task receipt")
    return dict(record, generated_prompt=raw.decode("utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["inspect","finish","show"])
    locations = parser.add_mutually_exclusive_group()
    locations.add_argument("--task", help="repository-relative task receipt")
    locations.add_argument("--private-dir", type=Path, help="external archive containing task.json")
    parser.add_argument("--json",action="store_true")
    parser.add_argument("--events", type=Path, help="optional, closed codex exec --json capture")
    args = parser.parse_args()
    root = Path(git(Path.cwd(),"rev-parse","--show-toplevel").decode().strip()).resolve()
    base = private_directory(args.private_dir) if args.private_dir else safe_file(root, BASE)
    if args.action == "show":
        snapshot = restore(base)
    else:
        task_path = args.task or DEFAULT_TASK
        path = safe_file(base, "task.json") if args.private_dir else safe_file(root, task_path)
        raw_task = path.read_bytes()
        spec = json.loads(raw_task)
        validate_spec(spec)
        if args.private_dir and spec.get("record_path") is not None:
            raise ValueError("External task receipts must omit the repository record_path")
        if not args.private_dir and (spec.get("record_path") != task_path or task_path not in spec["authorization"]["files"]):
            raise ValueError("task record must identify its authorized repository path")
        trigger = {"kind":"orchestrator", "source":"private task receipt" if args.private_dir else task_path}
        if args.events:
            event_hash = sha(args.events.read_bytes())
            spec["event"], spec["agents"] = read_turn(args.events, spec.get("cli_thread_id"), spec)
            if sha(args.events.read_bytes()) != event_hash:
                raise ValueError("CLI capture changed while reading")
            trigger = {"kind":"exec-jsonl","sha256":event_hash,"thread_id":spec["cli_thread_id"]}
        obs = observation(root, spec, args.action == "finish")
        obs["trigger"] = trigger
        if args.action == "inspect":
            print(json.dumps(obs, ensure_ascii=False,indent=2))
            return
        def assemble(history):
            if path.read_bytes() != raw_task or git_snapshot(root,spec)["fingerprint"] != obs["git"]["fingerprint"]:
                raise ValueError("Task evidence changed before publication; collect again")
            record = build_handoff(spec, obs, history)
            return attach_supervisor_draft(record, spec, base if args.private_dir else None)
        snapshot = publish(base, assemble)
    print(json.dumps(snapshot, ensure_ascii=False,indent=2) if args.json else display(snapshot))


if __name__ == "__main__":
    try:
        main()
    except (KeyError, OSError, ValueError, TypeError, subprocess.SubprocessError) as exc:
        sys.exit(f"Handoff failed: {exc}")
