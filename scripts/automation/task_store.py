"""Publish handoffs on a local filesystem. Immutable history is the source of truth."""

from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import re
import stat
import tempfile

from task_decision import evaluate, text, validate_spec


STATES = {"pending", "running", "completed", "failed", "interrupted",
          "awaiting_review", "awaiting_authorization", "blocked"}
METADATA = {"sequence", "updated_at", "prompt_path", "previous_digest"}
ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}")


def check_id(value):
    if not isinstance(value, str) or not ID.fullmatch(value) or PureWindowsPath(value).is_reserved():
        raise ValueError(f"Invalid task ID: {value!r}")


def validate(record):
    check_id(record["task_id"])
    if record["status"] not in STATES or type(record["technical_complete"]) is not bool:
        raise ValueError("Invalid handoff status or completion flag")
    prompt, task = record["generated_prompt"], record["next_task"]
    evidence = record.get("evidence", {})
    if task is None and prompt is None and "supervisor_draft" not in evidence:
        return
    if not record["technical_complete"] or not isinstance(task, dict) or not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("A prompt needs a completed handoff and a next task")
    check_id(task["id"])
    if task["id"].casefold() == record["task_id"].casefold():
        raise ValueError("A task cannot suggest itself")
    if "supervisor_draft" in evidence:
        expected = {"parent_task_id": record["task_id"], "candidate_id": task["id"],
                    "sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
                    "delivery_fingerprint": evidence["git"]["fingerprint"]}
        if evidence["supervisor_draft"] != expected or task.get("requires_user_confirmation") is not True:
            raise ValueError("Invalid Supervisor task, delivery or proposal binding")
        spec = {k: record[k] for k in ("phase", "task_id", "task_title", "baseline_sha", "branch",
                                      "target", "authorization")}
        spec.update(agents=record["agent_assignments"], event=evidence["event"], candidates=[task],
                    reviews=record["audit_results"], requirements=evidence["requirements"],
                    test_profiles=evidence["test_profiles"])
        validate_spec(spec)
        obs = dict(evidence, github=record["github_status"], tests=record["test_results"])
        status, accepted, _ = evaluate(spec, obs)
        if not accepted or status != record["status"] or record["current_sha"] != evidence["git"]["head"]:
            raise ValueError("Supervisor proposal requires independent receipts for this delivery")


def encode(record):
    return (json.dumps(record, ensure_ascii=False, sort_keys=True, allow_nan=False, indent=2) + "\n").encode("utf-8")


def digest(record):
    return hashlib.sha256(encode(record)).hexdigest()


def prompt_path(record):
    if record["next_task"] is not None:
        return f"outbox/{record['task_id']}.md"
    return None


def regular(path, *, directory=False):
    """Require an ordinary file/directory if present, including on Windows."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    expected = stat.S_ISDIR if directory else stat.S_ISREG
    if not expected(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError(f"Unexpected link or file type: {path}")
    return True


def staging_directory(base):
    for ancestor in (*reversed(base.parents), base):
        regular(ancestor, directory=True)
    ancestors = (base, *base.parents)
    workspace = next((p for p in reversed(ancestors) if (p / ".git").exists()), base)
    device = next(p for p in ancestors if p.exists()).stat().st_dev
    key = hashlib.sha256(os.fsencode(os.path.normcase(str(base)))).hexdigest()
    # Hard linking history and replacing the index both require one filesystem.
    # A killed writer must not leave a new Git-visible path at any step.
    for parent in (Path(tempfile.gettempdir()).resolve(), workspace.parent):
        if parent.is_relative_to(workspace) or not parent.is_dir() or parent.stat().st_dev != device:
            continue
        folder = parent / f"ekiden-handoff-{key}"
        try:
            folder.mkdir(mode=0o700, exist_ok=True)
        except PermissionError:
            continue
        regular(folder, directory=True)
        return folder
    raise OSError("No writable same-filesystem staging directory outside the worktree")


@contextmanager
def writer_lock(base):
    # An OS-owned byte-range/advisory lock releases on process exit. Keep the
    # lock file so concurrent openers cannot lock different inodes for one base.
    folder = staging_directory(base)
    lock = folder / "writer.lock"
    regular(lock)
    with lock.open("a+b") as handle:
        handle.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        # This single reserved filename is used exclusively under this lock.
        # Never truncate it: a crash after link() may have linked it to history.
        temporary = folder / "write.tmp"
        if regular(temporary):
            temporary.unlink()
        yield temporary


def sync_dir(path):
    if os.name != "nt":
        fd = os.open(path, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def write_file(path, content, temporary, *, replace=False):
    """Stage on the destination filesystem; publish immutable files without clobber."""
    regular(path)
    if path.parent.stat().st_dev != temporary.parent.stat().st_dev:
        raise OSError(f"Destination is on another filesystem: {path.parent}")
    stream = temporary.open("xb")
    try:
        with stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        if replace:
            os.replace(temporary, path)
        else:
            os.link(temporary, path)
        sync_dir(path.parent)
    finally:
        temporary.unlink(missing_ok=True)


def load_history(base):
    for parent in (*reversed(base.parents), base):
        regular(parent, directory=True)
    history = base / "history"
    records = []
    previous = None
    if regular(history, directory=True):
        for path in sorted(history.glob("*.json")):
            regular(path)
            record = json.loads(path.read_bytes())
            validate(record)
            number = len(records) + 1
            checksum = digest(record)
            if (record["sequence"] != number or record["previous_digest"] != previous
                    or path.name != f"{number:08d}-{checksum}.json"
                    or record["prompt_path"] != prompt_path(record)):
                raise ValueError(f"Broken handoff history: {path}")
            records.append(record)
            previous = checksum
    return records


def verify_signoffs(record):
    """Require two independent read-only signers for this exact archived delivery."""
    git = record["evidence"]["git"]
    fingerprint = git.get("fingerprint")
    if (not isinstance(fingerprint, str) or not re.fullmatch("[a-f0-9]{64}", fingerprint)
            or record["current_sha"] != git["head"] or record["branch"] != git["branch"]):
        raise ValueError("Invalid archived delivery identity")
    assignments = record["agent_assignments"]
    identities = [agent["id"].strip().casefold() for agent in assignments]
    threads = [agent["thread_id"].strip().casefold() for agent in assignments if agent.get("thread_id")]
    if not all(identities) or len(set(identities)) != len(identities) or len(set(threads)) != len(threads):
        raise ValueError("Independent agent identities required")
    for role in ("auditor", "tester"):
        receipt = record["audit_results"].get(role)
        if (not isinstance(receipt, dict) or receipt.get("verdict") != "passed"
                or receipt.get("fingerprint") != fingerprint):
            raise ValueError("Missing matching independent review")
        owner = next((agent for agent in assignments if agent["id"] == receipt.get("id")), None)
        if (not owner or owner.get("role") != role or owner.get("scope") != []
                or owner.get("status") != "completed" or not text(owner.get("result"))):
            raise ValueError("Invalid independent signer assignment")


def verify_attachment(base, record):
    path = base / record["prompt_path"]
    if not regular(path.parent, directory=True) or not regular(path):
        raise ValueError("Missing private outbox attachment")
    actual, expected = path.read_bytes(), record["generated_prompt"].encode("utf-8")
    if "supervisor_draft" not in record.get("evidence", {}):
        # Git may convert line endings in historical Phase B Markdown.
        actual = actual.replace(b"\r\n", b"\n")
        expected = expected.replace(b"\r\n", b"\n")
    if actual != expected:
        raise ValueError("Private outbox differs from archived handoff")


def verify_supervisor_archives(base, history):
    """Read-only verification of completion signoffs and corresponding attachments."""
    for record in history:
        if record["technical_complete"]:
            verify_signoffs(record)
        if record["prompt_path"] is not None:
            verify_attachment(base, record)


def active_record(history):
    # Updating evidence for an older task doesn't replace a later task on the dashboard.
    latest_by_task = {r["task_id"]: r for r in history}
    return next(reversed(latest_by_task.values()), None)


def observed(record):
    """Separate live evidence from projections derived from the growing history."""
    skip = METADATA | {"pending_tasks", "completed_tasks", "next_task", "generated_prompt"}
    facts = deepcopy({k: v for k, v in record.items() if k not in skip})
    evidence = facts.get("evidence", {})
    evidence.pop("history_task_ids", None)
    evidence.pop("remaining_candidates", None)
    for receipt in facts.get("test_results", []):
        if isinstance(receipt.get("output"), str):
            receipt["output"] = re.sub(r"(?m)^(Ran \d+ tests? in )[0-9.]+s$", r"\1<elapsed>",
                                       receipt["output"])
    return facts


def reconcile(base, history, temporary):
    """Repair projections after a stopped publish; reject conflicting user edits."""
    outbox = base / "outbox"
    regular(outbox, directory=True)
    index = base / "task-handoff.json"
    current = None
    if regular(index):
        current = json.loads(index.read_bytes())
        if current not in history:
            raise ValueError("Latest handoff conflicts with immutable history")
    for record in history:
        if record["prompt_path"] is None:
            continue
        path = base / record["prompt_path"]
        if regular(path):
            verify_attachment(base, record)
        else:
            outbox.mkdir(exist_ok=True)
            write_file(path, record["generated_prompt"].encode("utf-8"), temporary)
    latest = active_record(history)
    if latest is not None and current != latest:
        write_file(index, encode(latest), temporary, replace=True)


def restore(base):
    base = Path(os.path.abspath(base))
    with writer_lock(base) as temporary:
        history = load_history(base)
        reconcile(base, history, temporary)
        if not history:
            raise FileNotFoundError("No recorded handoff")
        return active_record(history)


def publish(base, assemble):
    base = Path(os.path.abspath(base))
    with writer_lock(base) as temporary:
        history = load_history(base)
        reconcile(base, history, temporary)
        record = assemble(deepcopy(history))
        validate(record)
        if METADATA.intersection(record):
            raise ValueError("Handoff input contains reserved storage metadata")
        task_id = record["task_id"]
        revisions = [r for r in history if r["task_id"].casefold() == task_id.casefold()]
        prior = revisions[-1] if revisions else None
        trigger = record.get("evidence", {}).get("trigger", {})
        if trigger.get("kind") == "exec-jsonl":
            checksum = trigger.get("sha256")
            if not isinstance(checksum, str) or not re.fullmatch("[a-f0-9]{64}", checksum):
                raise ValueError("Missing CLI capture identity")
            for saved in history:
                previous = saved.get("evidence", {}).get("trigger", {})
                if previous.get("kind") == "exec-jsonl" and previous.get("sha256") == checksum:
                    if saved != prior or observed(saved) != observed(record):
                        raise ValueError("CLI capture was already archived with different or superseded evidence")
                    return saved
        frozen = next((r for r in revisions if r["technical_complete"]), None)
        if prior is not None:
            if any(prior.get(k) != record.get(k) for k in ("task_id", "phase", "task_title")):
                raise ValueError("Task ID already belongs to another task")
        if frozen is not None and record["technical_complete"]:
            frozen_fp = frozen.get("evidence", {}).get("git", {}).get("fingerprint")
            current_fp = record.get("evidence", {}).get("git", {}).get("fingerprint")
            if frozen_fp or current_fp:
                same_delivery = bool(frozen_fp) and frozen_fp == current_fp
            else:
                same_delivery = observed(frozen) == observed(record)
            if same_delivery:
                record = dict(record, next_task=frozen["next_task"], generated_prompt=frozen["generated_prompt"])
            else:
                # Keep the first prompt intact. A new successful decision against
                # different evidence needs a new task ID and an independent review.
                record = dict(record, status="blocked", technical_complete=False,
                              reason="冻结交接的证据已变化；请使用新的 task_id 重新验收。",
                              completed_tasks=[t for t in record.get("completed_tasks", []) if t != task_id],
                              blocked_tasks=[task_id], next_task=None, generated_prompt=None)
        if prior is not None:
            if observed(prior) == observed(record) and prior["generated_prompt"] == record["generated_prompt"]:
                return prior

        name = prompt_path(record)
        if name is not None and frozen is None:
            target = record["next_task"]["id"].casefold()
            if any(target == r["task_id"].casefold() or
                   (r["next_task"] and target == r["next_task"]["id"].casefold()) for r in history):
                raise ValueError("Next task already recorded in handoff history")
            if regular(base / name):
                raise ValueError(f"Outbox path is already in use: {name}")
        # A frozen projection can replace parts of a proposal. Validate the final
        # binding before the immutable record is committed.
        validate(record)
        number = len(history) + 1
        record = dict(record, sequence=number, prompt_path=name,
                      updated_at=datetime.now(timezone.utc).isoformat(),
                      previous_digest=digest(history[-1]) if history else None)
        archive = base / "history"
        archive.mkdir(parents=True, exist_ok=True)
        write_file(archive / f"{number:08d}-{digest(record)}.json", encode(record), temporary)
        # The archived record commits the transaction. Restore can recreate
        # both derivatives if this process exits after this point.
        reconcile(base, [*history, record], temporary)
        return record
