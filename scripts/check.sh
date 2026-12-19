#!/usr/bin/env bash
# ==============================================================================
# REC Monorepo Quality & Design Verification Gate ("Definition of Done")
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "🔍 Starting REC Full Verification Gate"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

# 1. Backend Verification (pytest in admin_bot)
echo ""
echo "▶ [1/3] Backend Quality & Tests (admin_bot)..."
cd "${ROOT_DIR}/admin_bot"
if command -v uv >/dev/null 2>&1; then
  uv run pytest -q
else
  pytest -q
fi
echo "✔ Backend tests passed."

# 2. Frontend Tests & Build (web_app)
echo ""
echo "▶ [2/3] Frontend Quality & Tests (web_app)..."
cd "${ROOT_DIR}/web_app"
npm test
npm run build
echo "✔ Frontend tests and build passed."

# 3. Design Tokens & UI Guardrail Linter
echo ""
echo "▶ [3/3] Design System & UI Guardrail Linter..."
cd "${ROOT_DIR}"
node scripts/lint-design.mjs
echo "✔ Design tokens and UI guardrails passed."

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "🎉 ALL CHECKS PASSED: Ready for commit/production!"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
