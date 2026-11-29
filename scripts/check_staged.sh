#!/usr/bin/env bash
# Run before every commit: refuses if the staged changes could leak a secret.
#   git add <files> && bash scripts/check_staged.sh && git commit ...
# The repository is public, so a key in one commit is a key published forever.
set -euo pipefail
cd "$(dirname "$0")/.."

# ── SAFEGUARD S22 · staged changes scanned for secrets before each commit (LLM02) ── tested by: E3
#    Same patterns as S17 plus Langfuse keys; .env and the key files of the parent folder can never be staged.
if git diff --cached --name-only | grep -qE '(^|/)(\.env|groq\.txt|hugging\.txt)$'; then
  echo "REFUSED: a secret file is staged."; exit 1
fi
PATTERN='(gsk_[A-Za-z0-9]{20,}|hf_[A-Za-z0-9]{20,}|sk-ant-[A-Za-z0-9_-]{20,}|sk-[A-Za-z0-9]{32,}|(pk|sk)-lf-[A-Za-z0-9-]{20,})'
if git diff --cached -U0 | grep -E '^\+' | grep -qE "$PATTERN"; then
  echo "REFUSED: an added line looks like an API key:"
  git diff --cached -U0 | grep -E '^\+' | grep -nE "$PATTERN" | cut -c1-40
  exit 1
fi
echo "staged changes: no secret found ($(git diff --cached --name-only | wc -l | tr -d ' ') files)"
