#!/usr/bin/env bash
# Markdown -> PDF through pandoc (HTML) and weasyprint, with one sober stylesheet.
#   bash scripts/md_to_pdf.sh agentic/S1_workflow_or_agent/agent_sheet_auditor.md
#   bash scripts/md_to_pdf.sh docs/TECHNICAL_GUIDE.md docs/TECHNICAL_GUIDE.pdf
# Needs pandoc and weasyprint on the PATH (both outside the uv environment).
set -euo pipefail
src="$1"
out="${2:-${src%.md}.pdf}"
here="$(cd "$(dirname "$0")" && pwd)"
html="$(mktemp -t md_to_pdf).html"
# --resource-path lets the HTML find images relative to the markdown file.
pandoc "$src" -s --metadata pagetitle="$(basename "${src%.md}")" \
  --css "$here/pdf.css" --embed-resources --resource-path "$(dirname "$src")" -o "$html"
# macOS: weasyprint finds pango/gobject from Homebrew only through this variable,
# and /bin/bash drops DYLD_* from its own environment, so it is set here.
export DYLD_FALLBACK_LIBRARY_PATH="${DYLD_FALLBACK_LIBRARY_PATH:-/opt/homebrew/lib}"
weasyprint "$html" "$out"
rm -f "$html"
echo "wrote $out"
