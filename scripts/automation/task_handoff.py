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
import time

sys.dont_write_bytecode = True
from task_decision import build_handoff, text, validate_spec
from task_store import check_id, digest as record_digest, load_history, publish, regular, restore

from workflow_evidence import (REPO, checks_state, job_evidence, merged_job_path,
                               recovery_pr, scoped_runs, workflow_ci)

BASE = "docs/automation"
PRIVATE = BASE + "/.local"
SOURCE_FILES = ("task_handoff.py", "task_decision.py", "task_store.py", "workflow_evidence.py")
TEST = "tests/automation_phase_b_test.py"
DEFAULT_TASK = PRIVATE + "/tasks/phase-c.json"
GH_RETRY_DELAYS = (1, 2)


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
            or any(x in (".", "..") or x.endswith((" ", ".")) or x.lower() == ".git" or PureWindowsPath(x).is_reserved()
                   for x in rel.parts)):
        raise ValueError(f"Invalid repository path {name!r}")
    path = root / rel
    for parent in rel.parents:
        regular(root / parent, directory=True)
    if path.resolve() != path or not path.is_relative_to(root):
        raise ValueError(f"Linked path outside the input contract: {name}")
    return path


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def private_archive(root):
    """Use only a Git-excluded directory. Keep legacy repositories private as well."""
    folder = safe_file(root, PRIVATE)
    exists = regular(folder, directory=True)
    if (git(root, "ls-files", "--cached", "-z", "--", PRIVATE)
            or git(root, "diff", "--cached", "--name-only", "-z", "--", PRIVATE)):
        raise ValueError("The private handoff directory contains indexed files")
    probe = run(root, ["git", "check-ignore", "--no-index", "-q", "--", PRIVATE + "/"])
    if probe.returncode == 0:
        return folder
    if probe.returncode != 1 or exists or (root / BASE / "task-handoff.json").exists():
        raise ValueError("Private handoffs require the repository .gitignore rule for " + PRIVATE + "/")
    # Older checkouts without the exclusion rule or a published history can
    # still read their original task descriptor. Never emit artifacts beside it.
    return Path(os.fsdecode(git(root, "rev-parse", "--absolute-git-dir")).strip()) / "ekiden-handoff"


def task_path(root, name, base):
    path = safe_file(root, name)
    if base == root / PRIVATE:
        if path.parent not in (root / BASE / "tasks", base / "tasks") or path.suffix != ".json":
            raise ValueError("Expected a private task descriptor under " + PRIVATE + "/tasks/")
        return safe_file(root, PRIVATE + "/tasks/" + path.name)
    return path


def draft_bytes(base, binding):
    if not isinstance(binding, dict) or binding.keys() != {"id", "sha256"}:
        raise ValueError("Expected a Supervisor candidate and exact draft digest")
    check_id(binding["id"])
    path = safe_file(base, binding["id"] + ".md")
    regular(path)
    raw = path.read_bytes()
    if sha(raw) != binding["sha256"]:
        raise ValueError("Supervisor draft digest differs from the task receipt")
    return raw


def output_paths(base):
    owned = set()
    for rec in load_history(base):
        owned.add(f"{PRIVATE}/history/{rec['sequence']:08d}-{record_digest(rec)}.json")
        owned.add(PRIVATE + "/task-handoff.json")
        if rec["prompt_path"]:
            owned.add(f"{PRIVATE}/{rec['prompt_path']}")
        draft = rec.get("evidence", {}).get("supervisor_draft")
        if draft and regular(base / (draft["candidate_id"] + ".md")):
            draft_bytes(base, {"id": draft["candidate_id"], "sha256": draft["sha256"]})
            owned.add(f"{PRIVATE}/{draft['candidate_id']}.md")
        # Previous tasks can retain their private descriptors indefinitely.
        # Recognize only a descriptor named by a validated archived task.
        source = rec.get("evidence", {}).get("trigger", {}).get("source")
        if isinstance(source, str):
            rel = PurePosixPath(source)
            if rel.parent.as_posix() in (BASE + "/tasks", PRIVATE + "/tasks") and rel.suffix == ".json":
                descriptor = base / "tasks" / rel.name
                if regular(base / "tasks", directory=True) and regular(descriptor):
                    saved = read_json(descriptor)
                    if saved.get("task_id") == rec["task_id"] and saved.get("record_path") == source:
                        owned.add(f"{PRIVATE}/tasks/{rel.name}")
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
    base = private_archive(root)
    outputs = output_paths(base)
    task_file = spec.get("record_path")
    if task_file and base == root / PRIVATE:
        outputs.add(task_path(root, task_file, base).relative_to(root).as_posix())
        binding = spec.get("supervisor_draft")
        if binding is not None:
            draft_bytes(base, binding)
            outputs.add(f"{PRIVATE}/{binding['id']}.md")
    changes = [{"path": p, "status": s} for s, p in sorted(changes)
               if not (s == "!!" and p in outputs)]
    if base == root / PRIVATE and any(
        c["path"] == BASE + "/task-handoff.json" or
        c["path"].startswith(tuple(f"{BASE}/{directory}/" for directory in ("history", "outbox", "tasks")))
        for c in changes
    ):
        raise ValueError("Published handoff paths are archival; keep live handoffs under " + PRIVATE)
    committed = []
    if ancestor:
        tokens = git(root, "diff", "--no-renames", "--name-status", "-z", baseline, head).split(b"\0")[:-1]
        committed = [{"status": s.decode("ascii"), "path": os.fsdecode(p)}
                     for s, p in zip(tokens[::2], tokens[1::2])]
    declared = spec["authorization"]["files"]
    if not isinstance(declared, list) or not declared or len(set(declared)) != len(declared):
        raise ValueError("Expected unique, nonempty authorization.files")
    files = {}
    missing = []
    for name in sorted(declared):
        path = task_path(root, name, base) if name == task_file else safe_file(root, name)
        if not path.is_file():
            missing.append(name)
        else:
            files[name] = sha(path.read_bytes())
    # Sign task scope and selected inputs, excluding attestations that sign this digest.
    receipt_changes = []
    stable = static_receipt(spec)
    if task_file in files:
        files[task_file] = sha(json.dumps(stable, sort_keys=True, ensure_ascii=False).encode())
        # Only an unstaged, text-only receipt edit to an already committed task
        # can be a signature. Staging, different scope, modes or delivery edits stay dirty.
        row = {"path":task_file, "status":" M"}
        if base != root / PRIVATE and row in changes and not git(root,"diff","--summary","--",task_file):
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


def transient_gh_error(stderr):
    """Classify locally. Never copy CLI diagnostics into the private archive."""
    message = stderr.decode("utf-8", "replace").lower()
    if re.search(r"rate[ -]?limit|retry[ -]?after|bad credentials|authenticat|permission denied|"
                 r"forbidden|unauthorized|access denied|x509|certificate|context cancel{1,2}ed", message):
        return False
    statuses = re.findall(r"\bhttp(?:/\d(?:\.\d)?)?\s+(\d{3})\b", message)
    if statuses:
        return all(code in {"408", "500", "502", "503", "504"} for code in statuses)
    return bool(re.search(
        r"\beof\b|\btimeout\b|timed out|context deadline exceeded|connection (?:reset|refused|aborted)|"
        r"forcibly closed by the remote host|broken pipe|network is unreachable|"
        r"temporary failure in name resolution|no such host|error connecting to api\.github\.com", message))


def gh_json(root, args):
    # Retry one read, never a snapshot, a test suite, a publication or a write.
    if args[:2] in (["pr", "list"], ["pr", "view"], ["issue", "view"]):
        selection = ["--repo", REPO]
        label = " ".join(args[:2])
    elif len(args) == 4 and args[:3] == ["api", "--method", "GET"] and not args[3].startswith("-"):
        selection = ["--hostname", "github.com"]
        label = "api GET"
    else:
        raise ValueError("Unsupported GitHub handoff query")

    for attempt, delay in enumerate((*GH_RETRY_DELAYS, None), start=1):
        try:
            result = run(root, ["gh", *args, *selection], timeout=25)
        except (subprocess.TimeoutExpired, TimeoutError, ConnectionError):
            reason = "transport timeout or disconnect"
        except OSError:
            raise ValueError(f"gh {label} could not start") from None
        else:
            if result.returncode == 0:
                return json.loads(result.stdout.decode("utf-8"))
            reason = f"exit {result.returncode}"
            if result.returncode != 1 or not transient_gh_error(result.stderr):
                break
        if delay is None:
            break
        time.sleep(delay)
    raise ValueError(f"gh {label} failed ({reason}, attempts={attempt})")


def verify_origin(root):
    origin = git(root, "remote", "get-url", "origin").decode().strip().removesuffix(".git")
    if origin not in (f"https://github.com/{REPO}", f"git@github.com:{REPO}",
                      f"ssh://git@github.com/{REPO}"):
        raise ValueError("Origin does not match the authorized repository")


def github_snapshot(root, spec, local):
    result = {"available": False, "pr": None, "ci":"unknown", "issues":[], "open_prs":[], "runs":[]}
    try:
        verify_origin(root)
        fields = "number,url,state,isDraft,headRefName,headRefOid,baseRefName,isCrossRepository,mergedAt,statusCheckRollup"
        queries = {
            "branch_prs":["pr","list","--head",local["branch"],"--state","all","--limit","100","--json",fields],
            "open_prs":["pr","list","--state","open","--limit","100","--json","number,url,title,headRefName,headRefOid,isDraft"],
            "runs":["api", "--method", "GET", f"repos/{REPO}/actions/runs?head_sha={local['head']}&per_page=100"],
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
        if not isinstance(values["branch_prs"], list) or len(values["branch_prs"]) >= 100:
            raise ValueError("Incomplete task pull request evidence")
        branches = [pr for pr in values["branch_prs"] if pr["isCrossRepository"] is False
                    and pr["headRefName"] == local["branch"]]
        exact = [pr for pr in branches if pr["baseRefName"] == "main" and pr["headRefOid"] == local["head"]]
        if len(exact) > 1:
            raise ValueError("Ambiguous task pull request")
        pr = next(iter(exact), None)
        runs = scoped_runs(values["runs"], pr)
        scope = {"repository": REPO, "task_id": spec["task_id"], "branch": local["branch"],
                 "head": local["head"], "total_count": values["runs"]["total_count"]}
        result.update(runs=runs, workflow_scope=scope,
                      open_prs=values["open_prs"], issues=[values[f"issue_{n}"] for n in issue_numbers],
                      previous_pr=values.get("previous_pr"))
        result.update(available=True, pr=pr, ci=checks_state(pr), branch_prs=[
            {k:x[k] for k in ("number", "state", "headRefOid", "url", "baseRefName")} for x in branches])
        candidate = recovery_pr(result)
        for row in runs:
            path = merged_job_path(row, candidate, local["branch"], local["head"])
            if path:
                try:
                    row["jobEvidence"] = job_evidence(gh_json(root, ["api", "--method", "GET", path]))
                except (OSError, ValueError, subprocess.SubprocessError):
                    # Keep other runs' known failures, but never infer this association.
                    row["jobEvidence"] = None
        result["workflow_ci"] = workflow_ci(runs, local["branch"], local["head"], result)
    except (OSError, KeyError, TypeError, ValueError, AttributeError, subprocess.SubprocessError) as err:
        result["error"] = str(err)
    return result


def test_receipts(root, spec, fingerprint):
    profiles = spec.get("test_profiles")
    if profiles not in (["phase-b"], ["phase-b", "phase-c"]):
        raise ValueError("Unknown foreground test profile combination")
    # Fixed local profile. Never interpret commands in plans, receipts or generated prompts.
    suites = {
        "phase-b": (TEST, SOURCE_FILES),
        "phase-c": ("tests/automation_phase_c_test.py", (*SOURCE_FILES, "relay_event.py", "relay_issue.py")),
    }
    return [run_suite(root, fingerprint, profile, *suites[profile]) for profile in profiles]


def run_suite(root, fingerprint, profile, suite, modules):
    with tempfile.TemporaryDirectory(prefix=f"ekiden-{profile}-check-") as folder:
        checkout = Path(folder)
        for name in [*("scripts/automation/" + f for f in modules), suite]:
            dest = checkout / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(safe_file(root, name), dest)
        command = [sys.executable, "-B", suite]
        try:
            r = run(checkout, command, timeout=180)
            output = (r.stdout+r.stderr).decode("utf-8",errors="replace")
            output = re.sub(r"(Ran \d+ tests?) in [\d.]+s", r"\1", output)
            code = r.returncode
        except (OSError, subprocess.TimeoutExpired) as err:
            output, code = str(err), None
    return {"name":profile,"command":["python","-B",suite],"exit_code":code,
            "output":output.strip()[-1800:],"fingerprint":fingerprint}


def read_turn(path, expected_thread_id, spec):
    """Read the last turn of a caller-supplied, completed exec --json capture."""
    if not text(expected_thread_id):
        raise ValueError("Set cli_thread_id in the task receipt before using a CLI capture")
    agents = [dict(a) for a in spec["agents"]]
    bound = {a["thread_id"]: a for a in agents if a.get("thread_id")}
    if len(bound) != sum(bool(a.get("thread_id")) for a in agents) or expected_thread_id in bound:
        raise ValueError("Each agent must use an independent child thread")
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


def observation(root, spec, with_tests, *, archive=None):
    local = git_snapshot(root, spec)
    plan_path = "docs/PROJECT_PLAN.md"
    raw = safe_file(root, plan_path).read_bytes()
    remote = github_snapshot(root, spec, local)
    prior_pr = remote.get("previous_pr") or {}
    merge_sha = (prior_pr.get("mergeCommit") or {}).get("oid", "")
    merged_in_baseline = (prior_pr.get("state") == "MERGED" and prior_pr.get("baseRefName") == "main"
                          and re.fullmatch("[0-9a-f]{40}", merge_sha)
                          and run(root, ["git", "merge-base", "--is-ancestor", merge_sha, spec["baseline_sha"]]).returncode == 0)
    if "previous_source_digest" in spec:
        previous_id = spec["previous_task_id"]
        check_id(previous_id)
        if previous_id.casefold() == spec["task_id"].casefold():
            raise ValueError("The predecessor cannot be the current task")
        history = load_history(archive if archive is not None else private_archive(root))
        prior = next((row for row in reversed(history) if row["task_id"] == previous_id), None)
        if prior is None or record_digest(prior) != spec["previous_source_digest"]:
            raise ValueError("Missing or superseded private predecessor")
        previous = {"task_id": previous_id, "status": prior["status"], "task": prior["task_title"],
                    "source": spec["previous_source_digest"], "technical_complete": prior["technical_complete"],
                    "merged_pr": prior_pr if merged_in_baseline else None}
    elif "previous_task_id" in spec:
        # The working index advances at finish. Read the predecessor from the
        # immutable baseline so later invocations cannot select this task itself.
        path = BASE + "/task-handoff.json"
        pinned = spec["baseline_sha"] + ":" + path
        archived = json.loads(git(root, "show", pinned))
        if archived["task_id"] != spec["previous_task_id"]:
            raise ValueError("Previous task differs from the baseline handoff")
        previous = {"task_id":archived["task_id"], "status":archived["status"],
                    "source":pinned, "task":archived["task_title"],
                    "technical_complete":archived["technical_complete"] is True,
                    "merged_pr":prior_pr if merged_in_baseline else None,
                    "note":"归档状态描述上轮本地收尾；合并由 GitHub 和基线祖先关系单独核实。"}
    else:
        archived = read_json(safe_file(root, BASE + "/phase-a-state.json"))
        previous = {"task_id":"phase-a-native-agents", "status":archived["status"],
                    "source":BASE + "/phase-a-state.json", "task":archived["task"],
                    "technical_complete":bool(merged_in_baseline), "merged_pr":prior_pr or None,
                    "note":"status 是 Phase A 的归档值。合并证据单列，不推定部署。"}
    observed = {"git":local,"github":remote,
                "plan":{"path":plan_path,"sha256":sha(raw),"context":raw.decode("utf-8")},
                "previous_phase":previous, "tests":[]}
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
    for parent in (*reversed(folder.parents), folder):
        regular(parent, directory=True)
    if any(os.path.lexists(p / ".git") for p in (folder, *folder.parents)):
        raise ValueError("Private handoff must be outside Git worktrees")
    return folder


def attach_supervisor_draft(record, spec, folder):
    """Use the independently reviewed draft only for the candidate selected by Phase B."""
    binding = spec.get("supervisor_draft")
    if binding is None or not record["technical_complete"]:
        return record
    if not folder or not isinstance(binding, dict) or binding.keys() != {"id", "sha256"}:
        raise ValueError("A supervisor draft requires a private archive and an explicit binding")
    if record["next_task"] is None or binding["id"] != record["next_task"]["id"]:
        raise ValueError("Supervisor draft differs from the selected candidate")
    if spec["task_id"] != record["task_id"]:
        raise ValueError("Supervisor draft belongs to a different task")
    raw = draft_bytes(folder, binding)
    evidence = dict(record["evidence"], test_profiles=spec["test_profiles"], supervisor_draft={
        "parent_task_id": record["task_id"], "candidate_id": binding["id"], "sha256": binding["sha256"],
        "delivery_fingerprint": record["evidence"]["git"]["fingerprint"],
    })
    return dict(record, generated_prompt=raw.decode("utf-8"), evidence=evidence)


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
    external = args.private_dir is not None
    base = private_directory(args.private_dir) if external else private_archive(root)
    if not external and not load_history(base) and (root / BASE / "task-handoff.json").exists():
        raise ValueError("Restore the private handoff history before using this checkout")
    if args.action == "show":
        snapshot = restore(base)
    else:
        path = safe_file(base, "task.json") if external else task_path(root, args.task or DEFAULT_TASK, base)
        regular(path)
        raw_task = path.read_bytes()
        spec = json.loads(raw_task)
        validate_spec(spec)
        if external:
            if spec.get("record_path") is not None:
                raise ValueError("External task receipts must omit the repository record_path")
            source = "private task receipt"
        else:
            source = spec["record_path"]
            if task_path(root, source, base) != path or source not in spec["authorization"]["files"]:
                raise ValueError("Task record must identify its authorized repository path")
        trigger = {"kind":"orchestrator", "source":source}
        if args.events:
            capture = args.events.absolute()
            if capture.resolve() != capture:
                raise ValueError("Expected an unlinked CLI capture")
            for parent in capture.parents:
                regular(parent, directory=True)
            regular(capture)
            event_hash = sha(capture.read_bytes())
            spec["event"], spec["agents"] = read_turn(args.events, spec.get("cli_thread_id"), spec)
            if sha(args.events.read_bytes()) != event_hash:
                raise ValueError("CLI capture changed while reading")
            trigger = {"kind": "exec-jsonl", "sha256": event_hash, "thread_id": spec["cli_thread_id"],
                       "source": source}
        obs = observation(root, spec, args.action == "finish", archive=base)
        obs["trigger"] = trigger
        if args.action == "inspect":
            print(json.dumps(obs, ensure_ascii=False,indent=2))
            return
        def assemble(history):
            regular(path)
            if path.resolve() != path or path.read_bytes() != raw_task or git_snapshot(root,spec)["fingerprint"] != obs["git"]["fingerprint"]:
                raise ValueError("Task evidence changed before publication; collect again")
            record = build_handoff(spec, obs, history)
            if "previous_source_digest" in spec:
                prior = next((r for r in reversed(history) if r["task_id"] == spec["previous_task_id"]), None)
                if prior is None or record_digest(prior) != spec["previous_source_digest"]:
                    raise ValueError("Private predecessor changed before publication")
            return attach_supervisor_draft(record, spec, base)
        snapshot = publish(base, assemble)
    print(json.dumps(snapshot, ensure_ascii=False,indent=2) if args.json else display(snapshot))


if __name__ == "__main__":
    try:
        main()
    except (KeyError, OSError, ValueError, TypeError, subprocess.SubprocessError) as exc:
        sys.exit(f"Handoff failed: {exc}")
