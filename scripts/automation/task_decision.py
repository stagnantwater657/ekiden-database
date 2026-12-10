"""Evaluate captured task evidence and prepare a proposal for the next human decision."""

import hashlib
import re
from pathlib import PurePosixPath, PureWindowsPath
from workflow_evidence import archived_ci, scoped_receipt


EVENTS = {"pending", "running", "finished", "failed", "interrupted", "paused"}
TARGETS = {"local_review", "completed", "pr", "merged"}


def text(value):
    return isinstance(value, str) and bool(value.strip())


def strings(values):
    return isinstance(values, list) and all(text(value) for value in values)


def valid_path(name):
    if not text(name) or "\\" in name or PureWindowsPath(name).drive:
        return False
    path = PurePosixPath(name)
    return (not path.is_absolute() and name == path.as_posix() and name != "."
            and ".." not in path.parts)


def digest(value, length):
    return isinstance(value, str) and re.fullmatch(f"[a-f0-9]{{{length}}}", value) is not None


def validate_spec(spec):
    for key in ("phase", "task_id", "task_title", "branch"):
        if not text(spec.get(key)):
            raise ValueError(f"Missing task field: {key}")
    if spec.get("event") not in EVENTS or spec.get("target") not in TARGETS:
        raise ValueError("Unknown task event or target")
    if not digest(spec.get("baseline_sha"), 40):
        raise ValueError("Invalid baseline SHA")
    auth = spec.get("authorization")
    if not isinstance(auth, dict) or type(auth.get("granted")) is not bool:
        raise ValueError("Missing explicit authorization decision")
    if not strings(auth.get("files")) or not all(map(valid_path, auth["files"])):
        raise ValueError("Expected exact repository-relative authorized paths")
    if not strings(auth.get("forbidden")) or not strings(spec.get("requirements")):
        raise ValueError("Missing constraints or requirements")
    for key in ("agents", "candidates"):
        rows = spec.get(key)
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise ValueError(f"Invalid {key} list")
        ids = [row.get("id") for row in rows]
        if any(not text(i) for i in ids) or len({i.strip().casefold() for i in ids}) != len(ids):
            raise ValueError(f"Missing or duplicate ID in {key}")
    assigned = set()
    for role in spec["agents"]:
        if not text(role.get("role")) or not text(role.get("status")):
            raise ValueError("Invalid agent assignment")
        scope = role.get("scope")
        if not strings(scope) or len(scope) != len(set(scope)):
            raise ValueError("Expected explicit unique agent scope")
        if role["role"] in ("auditor", "tester", "researcher", "project_supervisor") and scope:
            raise ValueError("Independent review, test and research assignments are read-only")
        if assigned.intersection(scope):
            raise ValueError("Overlapping agent write ownership")
        assigned.update(scope)
    if assigned != set(auth["files"]):
        raise ValueError("Agent file ownership must cover exactly the authorized paths")
    for item in spec["candidates"]:
        if not all(text(item.get(k)) for k in ("title", "goal", "source")):
            raise ValueError("Next task needs a title, goal and a source")
        if not strings(item.get("files")) or not all(map(valid_path, item["files"])):
            raise ValueError("Invalid proposed file scope")
        if any(not strings(item.get(k)) or not item[k] for k in ("tests", "acceptance")):
            raise ValueError("Next task needs tests and acceptance criteria")
    if not isinstance(spec.get("reviews"), dict) or not strings(spec.get("test_profiles")):
        raise ValueError("Missing reviews or test profile list")


def evaluate(spec, obs):
    """Return workflow status, technical acceptance, and the reason for the transition."""
    event = spec["event"]
    auth = spec["authorization"]
    if event in ("paused", "interrupted"):
        return "interrupted", False, "用户暂停或回合中断，恢复需新指令。"
    if not auth["granted"] or not text(auth.get("source")):
        return "awaiting_authorization", False, "缺少当前任务的明确授权。"
    if event == "failed":
        return "failed", False, "任务回合已报告失败。"
    if event in ("pending", "running"):
        return event, False, "等待执行者结束本轮并交回证据。"

    agents = spec["agents"]
    for agent in agents:
        if agent["status"] in ("failed", "interrupted", "paused"):
            status = "failed" if agent["status"] == "failed" else "interrupted"
            return status, False, f"{agent['id']} 的执行状态为 {agent['status']}。"
    git = obs.get("git", {})
    if (git.get("branch") != spec["branch"] or git.get("exists_baseline") is not True
            or not digest(git.get("head"), 40) or not digest(git.get("fingerprint"), 64)):
        return "blocked", False, "分支、基线或当前交付指纹无法核实。"
    if git.get("missing_files") != []:
        return "blocked", False, f"缺少预期的交付文件或文件清点结果：{git.get('missing_files')}。"
    hashes = git.get("file_fingerprints")
    if (not isinstance(hashes, dict) or set(hashes) != set(auth["files"])
            or not all(digest(value, 64) for value in hashes.values())):
        return "blocked", False, "缺少交付文件的逐项内容指纹。"
    changes = git.get("changes")
    committed = git.get("committed_changes", [])
    if not isinstance(changes, list) or not isinstance(committed, list):
        return "blocked", False, "无法核实工作区变更。"
    for row in changes + committed:
        if not isinstance(row, dict) or row.get("path") not in auth["files"]:
            return "blocked", False, f"存在未授权的变更：{row}。"

    plan, previous = obs.get("plan", {}), obs.get("previous_phase", {})
    if not (text(plan.get("path")) and digest(plan.get("sha256"), 64)
            and text(plan.get("context")) and text(previous.get("task_id"))
            and text(previous.get("status")) and spec["requirements"]):
        return "blocked", False, "计划、前次交接或用户需求证据缺失。"
    github = obs.get("github", {})
    if github.get("available") is not True:
        return "blocked", False, "GitHub 状态不可核实。"
    # New receipts can also attest branch workflows without a pull request.
    # Historical Phase B receipts retain their original PR-only contract.
    branch_ci = "none"
    if scoped_receipt(github):
        pr, pr_ci, (branch_ci, _) = archived_ci(github, spec["task_id"], git["branch"], git["head"])
        if pr_ci == "failed":
            return "failed", False, "当前 PR 的 CI 失败。"
        if branch_ci != "failed" and pr_ci == "pending":
            return "awaiting_review", False, "当前 PR 的 CI 尚在运行。"
        if branch_ci not in ("failed", "pending") and (pr_ci == "unknown" or (pr and pr_ci == "none")):
            return "blocked", False, "当前 PR 的检查结果与回执不一致或未经核实。"
    elif "workflow_ci" in github:
        _, _, (branch_ci, _) = archived_ci(github, spec["task_id"], git["branch"], git["head"])
    if branch_ci == "failed":
        return "failed", False, "当前分支和 HEAD 对应的工作流失败。"
    if branch_ci == "pending":
        return "awaiting_review", False, "当前分支和 HEAD 对应的工作流仍在运行。"
    if branch_ci not in ("none", "passed"):
        return "blocked", False, "当前分支的工作流状态无法核实。"

    tests = obs.get("tests")
    if not isinstance(tests, list) or not spec["test_profiles"]:
        return "blocked", False, "缺少适用测试或运行结果。"
    expected = set(spec["test_profiles"])
    seen = set()
    for test in tests:
        if not isinstance(test, dict):
            return "blocked", False, "测试记录格式无效。"
        name, cmd, code = test.get("name"), test.get("command"), test.get("exit_code")
        if (name not in expected or name in seen or type(code) is not int
                or not (text(cmd) or (strings(cmd) and cmd))
                or test.get("fingerprint") != git["fingerprint"]):
            return "blocked", False, "缺少绑定本次交付指纹的有效测试证据。"
        seen.add(name)
        if code != 0:
            return "failed", False, f"测试 {name} 退出码为 {code}。"
    if seen != expected:
        return "blocked", False, "仍有必需测试未执行。"

    if not any(agent["role"] == "developer" for agent in agents):
        return "blocked", False, "没有执行者的交付记录。"
    for role in ("auditor", "tester"):
        review = spec["reviews"].get(role)
        if not isinstance(review, dict):
            return "awaiting_review", False, f"等待 {role} 提供本次交付的复核记录。"
        owner = next((a for a in agents if a["id"] == review.get("id") and a["role"] == role), None)
        if not owner:
            return "blocked", False, f"{role} 签收身份与独立分工不一致。"
        if review.get("verdict") == "failed":
            return "failed", False, f"{role} 未通过本次验收。"
        if (review.get("verdict") != "passed" or review.get("fingerprint") != git["fingerprint"]
                or owner["status"] != "completed" or not text(owner.get("result"))):
            return "awaiting_review", False, f"等待 {role} 核对当前交付指纹并签收。"
    if any(a["status"] != "completed" or not text(a.get("result")) for a in agents):
        return "awaiting_review", False, "仍有执行记录或交付结果尚未收齐。"

    target = spec["target"]
    if target != "local_review" and changes:
        return "awaiting_review", False, "提交工作区仍有未提交的变更。"
    pr = github.get("pr")
    if pr is not None:
        if not isinstance(pr, dict) or pr.get("headRefOid") != git["head"] or not text(pr.get("baseRefName")):
            return "blocked", False, "PR 对应的目标分支或提交与本次证据不一致。"
        if github.get("ci") == "failed":
            return "failed", False, "当前 PR 的 CI 失败。"
        if github.get("ci") == "pending":
            return "awaiting_review", False, "当前 PR 的 CI 尚在运行。"
    if target in ("pr", "merged"):
        if pr is None:
            return "awaiting_review", False, "等待本轮 PR 的创建。"
        if github.get("ci") != "passed":
            return "blocked", False, "缺少对应当前 PR 提交的通过检查。"
        if pr.get("state") not in ("OPEN", "MERGED"):
            return "blocked", False, "关联 PR 已关闭或其状态未知。"
        if target == "merged" and pr["state"] != "MERGED":
            return "awaiting_review", False, "关联 PR 仍待合并。"
    if target == "local_review":
        return "awaiting_review", True, "本地技术交付已通过独立验收，等待用户审阅。"
    return "completed", True, "已取得当前任务目标所需的交付和验收证据。"


def bullets(items):
    return "\n".join(f"- {item}" for item in items)


def render_prompt(spec, obs, candidate, completed, reason):
    git, github, plan = obs["git"], obs["github"], obs["plan"]
    pr = github.get("pr") or {}
    previous = obs["previous_phase"]
    # The project plan is a dated design document; the captured Git/GitHub values are current.
    plan_lines = [line.strip() for line in plan["context"].splitlines() if line.strip()]
    plan_title = plan_lines[0].lstrip("# ")
    plan_date = next((line for line in plan_lines if line.startswith("检查日期")), "")
    related = candidate["source"] if candidate["source"] in plan_lines else plan_title
    open_numbers = [f"#{p['number']}" for p in github.get("open_prs", []) if type(p.get("number")) is int]
    sections = [
        ("项目背景", f"仓库 ekiden-database。阅读 {plan['path']}，并保留 AGENTS.md 的数据验收规则。\n"
                   f"计划依据：{related}。{plan_date} 计划快照 SHA-256 {plan['sha256']}。"),
        ("当前任务进度", f"{spec['phase']} / {spec['task_id']} · {spec['task_title']}。{reason}\n"
                     f"前轮记录 {previous['task_id']}，记录状态 {previous['status']}。"),
        ("已完成工作", bullets(completed) + "\n" + bullets(f"{a['id']}：{a['result']}" for a in spec["agents"])),
        ("当前技术状态", f"分支 {git['branch']}，HEAD {git['head']}，工作区变更 {len(git['changes'])} 个路径。"
                     f"当前分支 PR {pr.get('url') or pr.get('number', '无')}，状态 {pr.get('state', '无')}。CI {github.get('ci', 'unknown')}。"
                     f"本次查询到的开放 PR：{'、'.join(open_numbers) or '无'}。\n"
                     + bullets(f"{t['name']} 退出码 {t['exit_code']}" for t in obs["tests"])),
        ("下一轮目标", f"{candidate['title']}（{candidate['id']}）。{candidate['goal']}\n需求依据：{candidate['source']}"),
        ("拟议文件范围", bullets(candidate["files"]) if candidate["files"] else "只读核对，拟议可写文件为空。"),
        ("Agent 分工", "Orchestrator 核实新的用户授权、分配独占路径并收集回报。按需委派 Developer；"
                     "Auditor 独立只读审计，Tester 在隔离目录复验。实录参与者、结果与未完成项。"),
        ("测试要求", bullets(candidate["tests"])),
        ("数据保护", "在新任务前后核对 data/ 文件清单与哈希，保护稳定 ID、档案、正式成绩、PB、历史审批与研究日志。"),
        ("禁止事项", bullets(["没有新的用户确认时不开始执行。禁止自行提交、推送、合并、部署、导入数据或启动新阶段。",
                              *spec["authorization"]["forbidden"]])),
        ("验收标准", bullets(candidate["acceptance"])),
        ("停止条件", "首先向用户确认本提案及范围。授权、历史或证据不足时停止。获准执行后按验收结果交接，等待用户审阅。"),
    ]
    return f"# {candidate['title']} · 待用户确认\n\n" + "\n\n".join(
        f"## {title}\n\n{body}" for title, body in sections) + "\n"


def review_candidate(spec):
    """Plan the explicitly requested human review when the producer supplies no backlog."""
    if spec["target"] != "local_review" or spec["task_id"].casefold().endswith("-review"):
        return None
    source = next((r for r in spec["requirements"] if "等待用户审阅" in r or "交给用户审阅" in r), None)
    if not source:
        return None
    task_id = spec["task_id"]
    if len(task_id) > 73:
        # Keep long IDs unique while respecting the store's 80-character filename limit.
        task_id = task_id[:55] + "-" + hashlib.sha256(task_id.encode()).hexdigest()[:16]
    return {"id": task_id + "-review", "title": f"用户审阅《{spec['task_title']}》",
            "goal": f"向用户呈现 {spec['task_id']} 的冻结交付，逐项对照验收条件，等待用户给出决定。",
            "source": source, "files": [],
            "tests": ["只读复核交接中记录的命令、退出码和签收指纹；发现差异即停止并报告。"],
            "acceptance": ["展示审计结论、测试结果、工作区差异、未决限制及追溯来源。",
                           "记录用户的实际决定；尚无决定时保持待审。"]}


def candidate_queue(spec, history, plan, previous_id):
    """Reuse backed backlog entries; newer instructions win for the same task ID."""
    unavailable = {spec["task_id"].casefold(), previous_id.casefold()}
    for row in history:
        unavailable.add(row["task_id"].casefold())
        unavailable.update(i.casefold() for i in row.get("completed_tasks", []))
        if row["task_id"] != spec["task_id"] and row.get("next_task"):
            unavailable.add(row["next_task"]["id"].casefold())
    backlog = list(spec["candidates"])
    for row in reversed(history):
        if row.get("phase") == spec["phase"]:
            backlog.extend(row.get("evidence", {}).get("remaining_candidates", []))
    if not backlog:
        review = review_candidate(spec)
        if review:
            backlog.append(review)
    remaining = []
    sources = set(spec["requirements"]) | set(plan.get("context", "").splitlines())
    for task in backlog:
        key = task["id"].casefold()
        if key not in unavailable and task["source"] in sources:
            remaining.append(task)
        unavailable.add(key)
    return remaining


def build_handoff(spec, obs, history):
    validate_spec(spec)
    status, accepted, reason = evaluate(spec, obs)
    prior = next((r for r in history if r["task_id"] == spec["task_id"] and r.get("technical_complete")), None)
    if prior and accepted and prior["evidence"]["git"]["fingerprint"] != obs["git"]["fingerprint"]:
        status, accepted, reason = "blocked", False, "已冻结任务的交付指纹发生变化，需要新的任务 ID。"
    latest = {r["task_id"]: r for r in history}
    done = {task_id for task_id, row in latest.items() if row.get("technical_complete") is True}
    previous = obs.get("previous_phase") or {}
    if previous.get("task_id") and (previous.get("status") == "completed" or previous.get("technical_complete") is True):
        done.add(previous["task_id"])
    if accepted:
        done.add(spec["task_id"])
    else:
        done.discard(spec["task_id"])
    started = {r["task_id"] for r in history} | {spec["task_id"]}
    plan = obs.get("plan", {})
    proposal, prompt = None, None
    pending = candidate_queue(spec, history, plan, previous.get("task_id", ""))
    if accepted:
        if prior:
            proposal, prompt = prior["next_task"], prior["generated_prompt"]
        elif pending:
            proposal = dict(pending[0], requires_user_confirmation=True)
            prompt = render_prompt(spec, obs, proposal, sorted(done), reason)
    git = obs.get("git", {})
    return {
        "phase": spec["phase"], "task_id": spec["task_id"], "task_title": spec["task_title"],
        "status": status, "technical_complete": accepted, "reason": reason, "target": spec["target"],
        "baseline_sha": spec["baseline_sha"], "current_sha": git.get("head"), "branch": git.get("branch"),
        "completed_tasks": sorted(done), "pending_tasks": [c["id"] for c in pending],
        "blocked_tasks": [] if accepted or status in ("running", "pending") else [spec["task_id"]],
        "agent_assignments": spec["agents"], "test_results": obs.get("tests", []),
        "audit_results": spec["reviews"], "github_status": obs.get("github", {}),
        "authorization": spec["authorization"],
        "evidence": {"event": spec["event"], "trigger": obs.get("trigger", {"kind": "orchestrator"}),
                     "git": git, "plan": plan, "requirements": spec["requirements"],
                     "previous_phase": previous, "history_task_ids": sorted(started - {spec["task_id"]}),
                     "remaining_candidates": pending},
        "next_task": proposal, "generated_prompt": prompt,
    }
