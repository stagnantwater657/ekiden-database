"""Strict decoder for the SSH response. Public logs contain only this projection."""
import datetime
import json
import math
from pathlib import Path
import re
import sys

# Works with python -IB, including on a runner whose working directory is elsewhere.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ekiden_diagnostic_fields import FIELDS, OBSERVED

MAX_BYTES = 65536
TOP = {"source", "schema_version", "collected_at", "diagnostic_type", "overall_status", "checks", "errors"}
ROW = {"name", "status", "expected", "actual", "error_code"}
UNKNOWN_CODES = {"UNAVAILABLE", "BUSY", "TIMEOUT"}


def require(condition):
    if not condition:
        raise ValueError("Diagnostic response rejected")


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result)
        result[key] = value
    return result


def timestamp(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value):
        return False
    datetime.datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
    return True


def allowed(name, kind, value):
    if isinstance(kind, tuple):
        return type(value) is str and value in kind
    if kind == "bool":
        return type(value) is bool
    if kind == "sha":
        return type(value) is str and re.fullmatch(r"[0-9a-f]{40}", value)
    if kind == "time":
        return timestamp(value)
    if kind == "number":
        return type(value) in (int, float) and 0 <= value <= (100 if name == "cpu_busy_percent" else 2**53) and math.isfinite(value)
    if kind == "cpu":
        return type(value) is str and re.fullmatch(r"(?:max|[1-9][0-9]{0,18}) [1-9][0-9]{0,18}", value)
    if kind == "limit" and value == "max":
        return True
    return kind in ("int", "limit") and type(value) is int and (
        (-1 if name in ("cpu_quota", "host_memory_swap") else 0) <= value < 2**63)


def public_report(raw, module, published_shas=()):
    require(type(raw) is bytes and 0 < len(raw) <= MAX_BYTES)
    require(module in (*FIELDS, "all"))
    doc = json.loads(raw.decode("ascii"), object_pairs_hook=unique, parse_constant=lambda _: require(False))
    require(type(doc) is dict and doc.keys() == TOP)
    require(type(doc["schema_version"]) is int and doc["schema_version"] == 1)
    require(doc["source"] in ("server", "fixture"))
    require(doc["diagnostic_type"] == module and timestamp(doc["collected_at"]))
    catalog = {k: v for group in FIELDS if module in (group, "all") for k, v in FIELDS[group].items()}
    require(type(doc["checks"]) is list and len(doc["checks"]) == len(catalog))
    rows, errors, statuses = {}, set(), set()
    for row in doc["checks"]:
        require(type(row) is dict and row.keys() == ROW)
        name = row["name"]
        require(type(name) is str and name in catalog and name not in rows)
        expected, kind, failure = catalog[name]
        require(type(row["expected"]) is type(expected) and row["expected"] == expected)
        actual, status, code = row["actual"], row["status"], row["error_code"]
        require(status in ("pass", "fail", "unknown"))
        visible = None
        if status == "unknown":
            require(actual is None and type(code) is str and code in UNKNOWN_CODES)
        else:
            require(allowed(name, kind, actual))
            match = expected == OBSERVED or (type(actual) is type(expected) and actual == expected)
            require((status == "pass" and code is None and match) or
                    (status == "fail" and code == failure and not match))
            # No arbitrary metrics, commit-shaped strings, Docker fields or paths in public logs.
            # Capacity and utilization remain private even when the metric value is zero.
            if kind == "bool" or isinstance(kind, tuple) or actual == "max" or (
                    expected != OBSERVED and match) or (kind == "sha" and actual in published_shas):
                visible = actual
            else:
                visible = "withheld"
        if code is not None:
            errors.add(code)
        statuses.add(status)
        rows[name] = dict(name=name, status=status, expected=expected, actual=visible, error_code=code)
    overall = "fail" if "fail" in statuses else "unknown" if "unknown" in statuses else "pass"
    require(doc["overall_status"] == overall and doc["errors"] == sorted(errors))
    return dict(schema_version=1, source=doc["source"], collected_at=doc["collected_at"], diagnostic_type=module,
                overall_status=overall, checks=[rows[k] for k in catalog], errors=sorted(errors))


def main(args):
    require(len(args) == 2)
    module, commit_list = args
    # Local trusted runner file from git rev-list. Never a server-controlled path.
    with open(commit_list, "rb") as handle:
        lines = handle.read(410001).splitlines()
    require(len(lines) <= 10000 and all(re.fullmatch(rb"[0-9a-f]{40}", s) for s in lines))
    report = public_report(sys.stdin.buffer.read(MAX_BYTES + 1), module, {s.decode() for s in lines})
    require(report["source"] == "server")
    print(json.dumps(report, separators=(",", ":"), allow_nan=False))


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (ValueError, KeyError, TypeError, OSError, OverflowError, RecursionError):
        sys.exit("Diagnostic response rejected.")
