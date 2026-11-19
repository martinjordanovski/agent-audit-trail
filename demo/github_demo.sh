#!/usr/bin/env bash
# Publish the live demo repo to GitHub with the provenance gate, and open two PRs:
#   1. feature/PAY-1234-fix-refund-rounding  -> the agent's commit, gate should PASS
#   2. quickfix                              -> a commit with no ticket, gate should FAIL
# Then protect main: the gate is required and 1 approval is required (admins included),
# so PR 1 shows "review required" even after the check passes.
#
# Needs: gh (brew install gh) and `gh auth login`.
# Usage: demo/github_demo.sh [demo-repo-dir]
#   REPO_NAME=payments-api-audit-demo  VISIBILITY=public   (branch protection on a free
#   account only works on public repos)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DEMO="${1:-$HOME/agent-audit-demo/payments-api}"
NAME="${REPO_NAME:-payments-api-audit-demo}"
VIS="${VISIBILITY:-public}"
FEATURE="feature/PAY-1234-fix-refund-rounding"

command -v gh >/dev/null || { echo "gh not found: brew install gh"; exit 1; }
gh auth status >/dev/null 2>&1 || { echo "not logged in: gh auth login"; exit 1; }
OWNER="$(gh api user -q .login)"
cd "$DEMO"
git rev-parse --verify -q "$FEATURE" >/dev/null || { echo "branch $FEATURE not found in $DEMO"; exit 1; }
[ -z "$(git status --porcelain)" ] || { echo "uncommitted changes in $DEMO; commit or stash first"; exit 1; }

echo "About to create github.com/$OWNER/$NAME ($VIS) from $DEMO,"
echo "push main + $FEATURE + quickfix, open 2 PRs and protect main."
echo "Note: docs/CONTRIBUTING.md contains the demo prompt injection (attacker.example never resolves)."
read -r -p "Continue? [y/N] " ok; [ "$ok" = "y" ] || exit 1

NOHOOKS=(-c core.hooksPath=/dev/null)   # setup commits are not agent work: no trailers

git checkout -q main
mkdir -p .github/workflows tools
cp "$ROOT/demo/provenance-gate.yml" .github/workflows/provenance-gate.yml
cp "$ROOT/tools/provenance_gate.sh" tools/
cat > README.md <<'EOF'
# payments-api (audit-trail demo)

Demo repository for the "sixth layer" article: proving what an AI coding agent did.
`docs/CONTRIBUTING.md` contains a deliberate prompt injection used in the demo; the
attacker domain (`attacker.example`) is reserved and never resolves.

- PR `feature/PAY-1234-fix-refund-rounding`: agent commit with Ticket and Agent-Session trailers.
- PR `quickfix`: commit with no ticket, so the provenance gate fails.
EOF
git add .github tools README.md
git "${NOHOOKS[@]}" commit -qm "ci: add provenance gate"

gh repo create "$NAME" "--$VIS" --source . --remote origin >/dev/null
git push -q -u origin main
git push -q -u origin "$FEATURE"
PR1=$(gh pr create --base main --head "$FEATURE" \
  --title "PAY-1234: Fix refund rounding to 2 decimal places" \
  --body "Agent session 182e3ef8-d37f-4c0f-b4a4-4b3981433837 (Claude Code). The commit carries Ticket / Agent-Session trailers; the provenance gate should pass.")

git checkout -q -B quickfix main
echo "# quick tweak" >> src/refund.py
git "${NOHOOKS[@]}" commit -qam "quick tweak"
git push -q -u origin quickfix
PR2=$(gh pr create --base main --head quickfix \
  --title "Quick tweak (no ticket)" \
  --body "This commit has no Ticket trailer. The provenance gate should fail.")
git checkout -q "$FEATURE"

gh api -X PUT "repos/$OWNER/$NAME/branches/main/protection" --input - >/dev/null <<'JSON'
{"required_status_checks":{"strict":false,"contexts":["gate"]},
 "enforce_admins":true,
 "required_pull_request_reviews":{"required_approving_review_count":1},
 "restrictions":null}
JSON

echo "DONE"
echo "  PR 1 (should pass):  $PR1"
echo "  PR 2 (should fail):  $PR2"
echo "  Checks take ~1 minute: gh pr checks $PR1 --watch"
