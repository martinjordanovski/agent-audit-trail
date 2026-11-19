#!/usr/bin/env python3
"""Build the per-change evidence pack (one directory per merged change).

  build_pack.py --log audit.jsonl --session SID --repo PATH --base main --head HEAD \
                --out evidence/PAY-1234 [--reviews reviews.json] [--ci ci.json]

Writes pack.json (schema/agent-change-evidence.schema.json), the hook log,
commit metadata, git-ai notes if present, and MANIFEST.sha256.
"""
import argparse
import datetime
import hashlib
import json
import pathlib
import shutil
import subprocess


def git(repo, *a):
    return subprocess.check_output(["git", *a], cwd=repo, text=True, stderr=subprocess.DEVNULL).strip()


def sha256_file(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def trailers(repo, sha):
    out = git(repo, "show", "-s", "--format=%(trailers:unfold,only)", sha)
    t = {}
    for line in out.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            t[k.strip()] = v.strip()
    return t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", required=True)
    ap.add_argument("--session", required=True)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--base", required=True)
    ap.add_argument("--head", default="HEAD")
    ap.add_argument("--out", required=True)
    ap.add_argument("--pr", type=int, default=0)
    ap.add_argument("--reviews")
    ap.add_argument("--ci")
    a = ap.parse_args()

    out = pathlib.Path(a.out)
    (out / "agent").mkdir(parents=True, exist_ok=True)
    (out / "git").mkdir(exist_ok=True)

    recs = [json.loads(l) for l in open(a.log, encoding="utf-8")]
    sess = [r for r in recs if r.get("session_id") == a.session]
    start = next(r for r in sess if r["event"] == "SessionStart")
    head_sha = git(a.repo, "rev-parse", a.head)

    # Full chain is copied so an auditor can recompute every hash from genesis.
    # In production you would copy a slice plus the boundary hashes instead.
    shutil.copy(a.log, out / "agent" / "hooklog.jsonl")

    tool_calls = []
    for r in sess:
        if r["event"] not in ("PreToolUse", "PermissionDenied"):
            continue
        tool_calls.append({
            "tool_call_id": r.get("tool_use_id") or f"seq-{r['seq']}",
            "tool": r.get("tool") or "unknown",
            "target": r.get("target", ""),
            "decision": {"allow": "allowed", "deny": "denied", "denied_by_agent": "denied"}.get(r["decision"], r["decision"]),
            "decision_source": "hook" if r["event"] == "PreToolUse" else "classifier",
            "reason": r.get("reason") or "",
            "ts": r["ts"],
            "hooklog_hash": r["hash"],
        })

    commits = []
    shas = git(a.repo, "rev-list", "--reverse", f"{a.base}..{a.head}").split()
    with open(out / "git" / "commits.txt", "w") as f:
        f.write(git(a.repo, "log", "--format=fuller", f"{a.base}..{a.head}") + "\n")
    for s in shas:
        stat = git(a.repo, "show", "--numstat", "--format=", s)
        added = sum(int(x.split()[0]) for x in stat.splitlines() if x and x.split()[0].isdigit())
        tr = trailers(a.repo, s)
        try:
            note = git(a.repo, "notes", "--ref=ai", "show", s)
            (out / "git" / f"ai-note-{s[:12]}.txt").write_text(note)
            src = "git-ai"
        except subprocess.CalledProcessError:
            src = "none"
        commits.append({"sha": s, "author": git(a.repo, "show", "-s", "--format=%an <%ae>", s),
                        "subject": git(a.repo, "show", "-s", "--format=%s", s),
                        "trailers": tr, "lines_added": added, "attribution_source": src,
                        "agent_session_linked": tr.get("Agent-Session") == a.session})

    ticket = next((c["trailers"].get("Ticket") for c in commits if c["trailers"].get("Ticket")), start.get("ticket"))

    review = {"status": "not_collected", "note": "collected at merge from the forge reviews API", "approvals": []}
    if a.reviews:
        review = json.load(open(a.reviews))
    ci = {"status": "not_collected", "note": "collected from the CI run that gated the merge"}
    if a.ci:
        ci = json.load(open(a.ci))

    pack = {
        "schema_version": "1.0.0",
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "change": {"repo": start.get("repo"), "pr_number": a.pr, "head_sha": head_sha, "base": a.base},
        "ticket": {"id": ticket, "system": "jira"},
        "sessions": [{
            "session_id": a.session,
            "agent": {"name": start.get("agent"), "model": next((c["trailers"].get("Agent-Model") for c in commits if c["trailers"].get("Agent-Model")), "unknown")},
            "initiator": {"login": start.get("user")},
            "started_at": start["ts"],
            "branch": start.get("branch"),
            "tool_calls": tool_calls,
        }],
        "commits": commits,
        "review": review,
        "ci": ci,
        "integrity": {"hooklog_chain_head": recs[-1]["hash"], "hooklog_records": len(recs)},
        "summary": {
            "tool_calls": len(tool_calls),
            "denied": sum(1 for t in tool_calls if t["decision"] == "denied"),
            "commits": len(commits),
            "commits_linked_to_session": sum(1 for c in commits if c["agent_session_linked"]),
        },
    }
    (out / "pack.json").write_text(json.dumps(pack, indent=2) + "\n")

    files = sorted(p for p in out.rglob("*") if p.is_file() and p.name not in ("MANIFEST.sha256",) and not p.name.startswith("pack.sig"))
    with open(out / "MANIFEST.sha256", "w") as f:
        for p in files:
            f.write(f"{sha256_file(p)}  {p.relative_to(out)}\n")
    print(f"PACK    {out}/pack.json")
    print(f"        ticket={ticket} session={a.session} tool_calls={len(tool_calls)} "
          f"denied={pack['summary']['denied']} commits={len(commits)}")
    print(f"        chain head {pack['integrity']['hooklog_chain_head']}")


if __name__ == "__main__":
    main()
