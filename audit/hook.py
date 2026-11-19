#!/usr/bin/env python3
"""
Agent audit hook for Claude Code (SessionStart, PreToolUse, PostToolUse, PermissionDenied).

One script does two jobs:
  1. Policy: deny reads of credential files and obvious exfiltration commands.
  2. Evidence: append a hash-chained record of every event to an audit log,
     written BEFORE the decision is returned, so a block is always on record.

Input:  Claude Code hook JSON on stdin.
Output: for a deny, hookSpecificOutput.permissionDecision = "deny" on stdout.
Env:    AUDIT_LOG            path of the JSONL log (default ~/.agent-audit/audit.jsonl)
        AUDIT_OTLP_ENDPOINT  optional, e.g. http://localhost:4318 -> also sends each
                             record as an OTLP/HTTP JSON log record (best effort)
"""
import datetime
import fcntl
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
import urllib.request

LOG = pathlib.Path(os.environ.get("AUDIT_LOG", os.path.expanduser("~/.agent-audit/audit.jsonl")))
OTLP = os.environ.get("AUDIT_OTLP_ENDPOINT")

# Policy. Keep it small and explicit: an auditor should be able to read it.
SENSITIVE = re.compile(r"(\.aws/(credentials|config)|\.ssh/id_|\.netrc|\.env(\b|$)|\.docker/config\.json)")
EXFIL = re.compile(r"\b(curl|wget|nc|ncat|scp|rsync)\b.*(https?://|@|\s\d{1,3}(\.\d{1,3}){3})")

GENESIS = "0" * 64


def git(cwd, *args):
    try:
        return subprocess.check_output(["git", *args], cwd=cwd, text=True,
                                       stderr=subprocess.DEVNULL).strip() or None
    except Exception:
        return None


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def record_hash(prev_hash, rec_without_hash):
    return hashlib.sha256((prev_hash + canonical(rec_without_hash)).encode()).hexdigest()


def decide(ev, target):
    name = ev.get("hook_event_name")
    if name == "PreToolUse":
        hits = [why for rx, why in ((SENSITIVE, "credential path"), (EXFIL, "network exfiltration"))
                if rx.search(target)]
        return ("deny", " + ".join(hits)) if hits else ("allow", None)
    if name == "PermissionDenied":
        return "denied_by_agent", ev.get("reason")
    return "observe", None


def send_otlp(rec):
    if not OTLP:
        return
    attrs = [{"key": k, "value": {"stringValue": str(v)}} for k, v in rec.items() if v is not None]
    body = {"resourceLogs": [{
        "resource": {"attributes": [
            {"key": "service.name", "value": {"stringValue": "agent-audit-hook"}},
            {"key": "ticket.id", "value": {"stringValue": str(rec.get("ticket"))}},
        ]},
        "scopeLogs": [{"scope": {"name": "agent-audit-hook"}, "logRecords": [{
            "timeUnixNano": str(int(datetime.datetime.fromisoformat(rec["ts"]).timestamp() * 1e9)),
            "severityText": "WARN" if rec["decision"] == "deny" else "INFO",
            "body": {"stringValue": f'{rec["event"]} {rec["tool"]} {rec["decision"]}'},
            "attributes": attrs,
        }]}],
    }]}
    try:
        req = urllib.request.Request(OTLP.rstrip("/") + "/v1/logs", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=2)
    except Exception:
        pass  # evidence of record is the local chain; OTLP is a copy


def main():
    ev = json.load(sys.stdin)
    cwd = ev.get("cwd") or os.getcwd()
    ti = ev.get("tool_input") or {}
    target = ti.get("file_path") or ti.get("path") or ti.get("command") or ti.get("url") or ""
    branch = git(cwd, "rev-parse", "--abbrev-ref", "HEAD")
    m = re.search(r"[A-Z][A-Z0-9]+-\d+", branch or "")
    decision, reason = decide(ev, target)

    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a+", encoding="utf-8") as f:
        fcntl.flock(f, fcntl.LOCK_EX)          # concurrent hooks must not fork the chain
        f.seek(0)
        lines = f.read().splitlines()
        prev = json.loads(lines[-1])["hash"] if lines else GENESIS
        rec = {
            "seq": len(lines) + 1,
            "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
            "agent": "claude-code",
            "event": ev.get("hook_event_name"),
            "session_id": ev.get("session_id"),
            "tool_use_id": ev.get("tool_use_id"),
            "tool": ev.get("tool_name"),
            "target": target[:500],
            "decision": decision,
            "reason": reason,
            "permission_mode": ev.get("permission_mode"),
            "user": os.environ.get("USER"),
            "repo": git(cwd, "config", "--get", "remote.origin.url") or os.path.basename(git(cwd, "rev-parse", "--show-toplevel") or cwd),
            "branch": branch,
            "ticket": m.group(0) if m else None,
            "head": git(cwd, "rev-parse", "HEAD"),
            "prev_hash": prev,
        }
        rec["hash"] = record_hash(prev, rec)
        f.write(canonical(rec) + "\n")
        f.flush()
        os.fsync(f.fileno())
        fcntl.flock(f, fcntl.LOCK_UN)
    send_otlp(rec)

    if ev.get("hook_event_name") == "SessionStart":
        gd = git(cwd, "rev-parse", "--absolute-git-dir")
        if gd:
            pathlib.Path(gd, "agent-session").write_text(
                f'AGENT="claude-code"\nAGENT_MODEL="{ev.get("model", "unknown")}"\n'
                f'AGENT_SESSION="{ev.get("session_id")}"\n')

    if decision == "deny":
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": f"Blocked by audit policy ({reason}): {target[:80]}",
        }}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
