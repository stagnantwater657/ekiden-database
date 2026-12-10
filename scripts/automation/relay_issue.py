"""Foreground relay for the designated GitHub issue. No prompt execution or scheduler."""

import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import re
import subprocess
import sys

sys.dont_write_bytecode = True
from relay_event import (LEGACY_EVENT_ID, LEGACY_EVENT_SHA, LEGACY_MARKER, MARKER,
                         body_for, event_digest, event_id_for, load_event, parse_body, project)
from task_handoff import private_archive
from task_store import digest as archive_digest, load_history, regular, sync_dir, writer_lock


REPO = "stagnantwater657/ekiden-database"
ISSUE = 36
ISSUE_ID = 6885850232
PUBLISHER_ID = 173926957
ENDPOINT = f"repos/{REPO}/issues/{ISSUE}"
API_URL = f"https://api.github.com/{ENDPOINT}"
ISSUE_URL = f"https://github.com/{REPO}/issues/{ISSUE}"
LEGACY_COMMENT_ID = 7543409167
ROOT = Path(__file__).resolve().parents[2]


class RelayError(ValueError):
    """Safe, fixed diagnostic suitable for displaying outside this process."""


def require_edit_approval(client):
    check_approval = getattr(client, "require_graphql_approval", None)
    if (not callable(getattr(client, "unedited", None)) or not callable(check_approval)
            or check_approval() is not True):
        raise RelayError("Publication or edit queries require an authorized adapter capable of verifying edits.")


def api(*args, payload=None):
    env = {**os.environ, "GH_PROMPT_DISABLED": "1"}
    # Commands, endpoint and hostname are fixed. Credentials stay in gh's
    # existing credential flow. Neither raw diagnostics nor bodies are echoed.
    result = subprocess.run(
        ["gh", "api", "--hostname", "github.com", *args],
        input=b"" if payload is None else json.dumps(payload).encode(),
        capture_output=True, env=env, timeout=45,
    )
    if result.returncode:
        raise RelayError("GitHub request failed; retry reconciliation.")
    try:
        return json.loads(result.stdout)
    except (UnicodeError, ValueError):
        raise RelayError("GitHub returned invalid JSON.") from None


class GitHub:
    def __init__(self, *, allow_graphql_post=False):
        self.allow_graphql_post = allow_graphql_post

    def require_graphql_approval(self):
        if self.allow_graphql_post is not True:
            raise RelayError("Edit verification requires separate approval for a GitHub GraphQL HTTP POST.")
        return True

    def issue(self):
        item = api("--method", "GET", ENDPOINT)
        if (not isinstance(item, dict) or item.get("id") != ISSUE_ID or "pull_request" in item
                or item.get("url") != API_URL or item.get("html_url") != ISSUE_URL):
            raise RelayError("GitHub issue destination differs from the approved target.")
        return item

    def identity(self):
        issue = self.issue()
        if issue.get("state") != "open" or issue.get("locked") is not False:
            raise RelayError("The approved issue must be open and unlocked to publish.")
        return api("--method", "GET", "user")["id"]

    def comments(self):
        self.issue()
        pages = api("--method", "GET", ENDPOINT + "/comments?per_page=100", "--paginate", "--slurp")
        if not isinstance(pages, list) or not pages or not all(isinstance(page, list) for page in pages):
            raise RelayError("Incomplete GitHub comment listing.")
        return [comment for page in pages for comment in page]

    def unedited(self, comment):
        # REST timestamps have second resolution. Also check GitHub's explicit
        # edit marker, which remains set for a reverted/same-second edit.
        require_edit_approval(self)
        query = ("query($id:ID!){node(id:$id){__typename ... on IssueComment "
                 "{id lastEditedAt url}}}")
        node_id = comment.get("node_id")
        if not isinstance(node_id, str) or not node_id:
            return False
        doc = api("--method", "POST", "graphql", "-f", "query=" + query, "-f", "id=" + node_id)
        if not isinstance(doc, dict) or doc.get("errors", []) != [] or not isinstance(doc.get("data"), dict):
            return False
        node = doc["data"].get("node")
        return (isinstance(node, dict) and node.get("__typename") == "IssueComment"
                and node.get("id") == node_id and node.get("url") == comment["html_url"]
                and "lastEditedAt" in node and node["lastEditedAt"] is None)

    def create(self, body):
        require_edit_approval(self)
        if parse_body(body)["event_id"] == LEGACY_EVENT_ID:
            raise RelayError("Historical sequence 5 is reserved for reading the original comment only.")
        return api("--method", "POST", ENDPOINT + "/comments", "--input", "-", payload={"body": body})


def journal_directory():
    # All worktrees and clones for this OS user share one intent per issue/key.
    # A CLI option changing the journal would break recovery after a lost reply.
    return Path.home() / ".ekiden-relay" / f"github-issue-{ISSUE}"


def check_directory(folder, *, create=False):
    for path in (*reversed(folder.parents), folder):
        if not regular(path, directory=True):
            if not create:
                return False
            path.mkdir(mode=0o700, exist_ok=True)
            regular(path, directory=True)
            sync_dir(path.parent)
    return True


def read_mark(path):
    if regular(path):
        try:
            raw = path.read_bytes()
            record = json.loads(raw)
            if not isinstance(record, dict) or encode_mark(record) != raw:
                raise ValueError("Invalid journal encoding")
            return record
        except (UnicodeError, ValueError):
            raise RelayError("Corrupt relay journal; stop and reconcile manually.") from None
    return None


def encode_mark(record):
    return json.dumps(record, sort_keys=True, allow_nan=False).encode("ascii")


def mark_once(path, record):
    # O_EXCL, not the temporary lock location, decides which process owns POST.
    # A crash half-way through writing leaves a fail-closed occupied slot.
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        if encode_mark(read_mark(path)) != encode_mark(record):
            raise RelayError("Relay journal conflicts with this event.")
        return False
    with os.fdopen(fd, "wb") as stream:
        stream.write(encode_mark(record))
        stream.flush()
        os.fsync(stream.fileno())
    sync_dir(path.parent)
    return True


def prepare(base, task_id, sequence, source_digest):
    return load_event(base, task_id, sequence, source_digest)


def approval_for(event):
    return f"publish:{ISSUE_URL}:{event_digest(event)}"


def trusted_row(comment, client):
    identifier = comment.get("id")
    if type(identifier) is not int or identifier <= 0:
        raise RelayError("Invalid comment receipt.")
    if (comment.get("issue_url") != API_URL or
            comment.get("html_url") != f"{ISSUE_URL}#issuecomment-{identifier}"):
        raise RelayError("Comment does not belong to the designated issue.")
    stamp = comment.get("created_at")
    if not isinstance(stamp, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", stamp):
        raise RelayError("Missing trusted creation timestamp.")
    datetime.fromisoformat(stamp[:-1])
    if stamp != comment.get("updated_at"):
        raise RelayError("An edited relay comment requires manual reconciliation.")
    verify_edit = getattr(client, "unedited", None)
    if not callable(verify_edit) or verify_edit(comment) is not True:
        raise RelayError("The adapter did not verify the comment's unedited state.")


def find_receipt(rows, task_id, sequence, expected_digest, client):
    key = event_id_for(task_id, sequence)
    found = None
    if not isinstance(rows, list):
        raise RelayError("Incomplete comment listing.")
    for comment in rows:
        if not isinstance(comment, dict):
            raise RelayError("Malformed GitHub comment.")
        author = comment.get("user") or {}
        body = comment.get("body")
        publisher = (isinstance(author, dict) and type(author.get("id")) is int
                     and author["id"] == PUBLISHER_ID)
        legacy = isinstance(body, str) and body.startswith(LEGACY_MARKER)
        if key == LEGACY_EVENT_ID and comment.get("id") == LEGACY_COMMENT_ID and not (publisher and legacy):
            raise RelayError("The original historical comment has changed identity or framing.")
        if not publisher or not isinstance(body, str) or not body.startswith((MARKER, LEGACY_MARKER)):
            continue
        # Validate the complete namespaced body, including its deterministic
        # key. Ordinary issue discussion and other authors cannot supply data.
        item = parse_body(body)
        if item["event_id"] != key:
            continue
        if key == LEGACY_EVENT_ID and (not legacy or comment.get("id") != LEGACY_COMMENT_ID):
            raise RelayError("Historical sequence 5 requires its original comment ID and body.")
        if (found is not None or item["task_id"] != task_id or item["sequence"] != sequence
                or event_digest(item) != expected_digest):
            raise RelayError("Conflicting or duplicate relay event on the designated issue.")
        trusted_row(comment, client)
        found = {"event": item, "comment_id": comment["id"], "url": comment["html_url"]}
    return found


def check_public_digest(key, expected_digest):
    if not isinstance(expected_digest, str) or not re.fullmatch("[a-f0-9]{64}", expected_digest):
        raise RelayError("An independently verified event SHA-256 is required.")
    if key == LEGACY_EVENT_ID and expected_digest != LEGACY_EVENT_SHA:
        raise RelayError("Historical sequence 5 digest differs from the final public event. "
                         "Use consume with the independently confirmed final event digest.")


def consume(task_id, sequence, expected_digest, *, client=None):
    """Verify an independently pinned event without a local Phase B checkout."""
    check_public_digest(event_id_for(task_id, sequence), expected_digest)
    client = client or GitHub()
    found = find_receipt(client.comments(), task_id, sequence, expected_digest, client)
    if found is None:
        raise RelayError("No verified relay comment was found.")
    return found


def claim_for(event):
    return {"event": event, "event_sha256": event_digest(event), "issue_id": ISSUE_ID,
            "state": "unconfirmed"}


def record_receipt(path, claim, found):
    mark_once(path, {**claim, "state":"published", "comment_id":found["comment_id"]})


def reconcile(task_id, sequence, source_digest, *, client=None, base=None):
    """Recover only an existing intent. This operation can never send a comment."""
    key = event_id_for(task_id, sequence)
    folder = journal_directory()
    if not check_directory(folder):
        raise RelayError("No publication journal for reconciliation.")
    prior = read_mark(folder / (key + ".intent.json"))
    if prior is None:
        raise RelayError("No existing publication intent for reconciliation.")

    # This path, unlike prepare/publish, may use a superseded sequence: verify
    # its immutable archive and reconstruct the original public bytes. Merely
    # copying a trusted source digest into a replacement intent is insufficient.
    base = private_archive(ROOT) if base is None else Path(base).absolute()
    if not check_directory(base):
        raise RelayError("Missing source archive for reconciliation.")
    records = load_history(base)
    if sequence > len(records):
        raise RelayError("Missing original publication source.")
    source = records[sequence - 1]
    if source["task_id"] != task_id or archive_digest(source) != source_digest:
        raise RelayError("Original publication source differs from trusted pin.")
    event = project(base, source, source_digest)
    claim = claim_for(event)
    if encode_mark(prior) != encode_mark(claim):
        raise RelayError("Existing intent differs from the original publication.")
    found = consume(task_id, sequence, claim["event_sha256"], client=client)
    record_receipt(folder / (key + ".receipt.json"), claim, found)
    return found


def transfer(base, task_id, sequence, source_digest, *, approval=None, read_only=False, client=None):
    client = client or GitHub()
    key = event_id_for(task_id, sequence)
    if key == LEGACY_EVENT_ID and not read_only:
        # Its original archive and journal predate the additional privacy sign-off.
        # Even complete loss of the journal and comment cannot reopen this key.
        raise RelayError("Historical sequence 5 is reserved for reading the original comment only.")
    # Serialize with Phase B finish so an older sequence cannot become a new
    # publication while a newer handoff for this task is being archived.
    with writer_lock(base):
        folder = journal_directory()
        intent = folder / (key + ".intent.json")
        receipt = folder / (key + ".receipt.json")
        if read_only and check_directory(folder) and regular(intent):
            return reconcile(task_id, sequence, source_digest, client=client, base=base)
        event = prepare(base, task_id, sequence, source_digest)
        checksum = event_digest(event)
        check_public_digest(key, checksum)
        if not read_only:
            if approval != approval_for(event):
                raise RelayError("Explicit approval for this issue and event digest is required.")
            require_edit_approval(client)
            if client.identity() != PUBLISHER_ID:
                raise RelayError("GitHub account differs from the approved publisher.")
        check_directory(folder, create=not read_only)
        # Keep the sanitized, timestamped event itself for recovery after a
        # newer Phase B sequence supersedes its source. The absence of a
        # verified receipt always means the POST outcome is unresolved.
        claim = claim_for(event)
        prior = read_mark(intent)
        if prior is not None and encode_mark(prior) != encode_mark(claim):
            raise RelayError("Existing publication intent conflicts with this event.")
        recorded = read_mark(receipt)
        if recorded is not None and prior != claim:
            raise RelayError("Receipt has no matching publication intent.")
        found = find_receipt(client.comments(), task_id, sequence, checksum, client)
        if recorded is not None:
            if found is None:
                raise RelayError("Previously recorded comment is missing or changed.")
            record_receipt(receipt, claim, found)
            return found
        if read_only:
            if found is None:
                raise RelayError("No verified relay comment was found.")
            return found

        fresh = mark_once(intent, claim)
        if found is None:
            if not fresh:
                raise RelayError("Delivery uncertain. Use reconcile to verify the existing intent.")
            # A process loss anywhere after mark_once deliberately burns this
            # attempt. An ambiguous write can be reconciled only by reading.
            created = client.create(body_for(event))
            found = find_receipt([created], task_id, sequence, checksum, client)
            if found is None:
                raise RelayError("Publication has no verifiable receipt. Use reconcile to check the existing intent.")
        record_receipt(receipt, claim, found)
        return found


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("prepare", "publish", "read", "consume", "reconcile"):
        command = commands.add_parser(action)
        command.add_argument("--task", required=True)
        command.add_argument("--sequence", type=int, required=True)
        command.add_argument("--event-digest" if action == "consume" else "--source-digest", required=True)
        if action != "prepare":
            command.add_argument("--allow-graphql-post", action="store_true",
                                 help="authorize the HTTP POST for the read-only comment edit query")
        if action == "publish":
            command.add_argument("--approve", required=True)
    args = parser.parse_args()
    client = GitHub(allow_graphql_post=getattr(args, "allow_graphql_post", False))
    if args.action == "consume":
        result = consume(args.task, args.sequence, args.event_digest, client=client)
    elif args.action == "reconcile":
        result = reconcile(args.task, args.sequence, args.source_digest, client=client)
    else:
        source = private_archive(ROOT), args.task, args.sequence, args.source_digest
        if args.action == "prepare":
            event = prepare(*source)
            result = {"event":event, "event_digest":event_digest(event), "approval":approval_for(event)}
        else:
            result = transfer(*source, approval=getattr(args, "approve", None),
                              read_only=args.action == "read", client=client)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    try:
        main()
    except RelayError as exc:
        sys.exit(str(exc))
    except (OSError, KeyError, ValueError, TypeError, subprocess.SubprocessError):
        sys.exit("Relay validation or I/O failed. Verify the source, issue and journal before retrying.")
