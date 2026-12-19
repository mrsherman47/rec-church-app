#!/usr/bin/env bash
# Local launcher: backend + Telegram bot (FastAPI) and the Mini App (Vite) in one terminal.
#   ./start.sh            # API on :8000, app on :5173
#   PORT=9000 WEB_PORT=3000 ./start.sh
# Ctrl+C stops both. Installs missing dependencies and creates admin_bot/.env on first run.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
API_PORT="${PORT:-8000}"
WEB_PORT="${WEB_PORT:-5173}"

need() { command -v "$1" >/dev/null 2>&1 || { echo "✗ '$1' not found. $2" >&2; exit 1; }; }
need uv "Install: https://docs.astral.sh/uv/"
need npm "Install Node.js 20+: https://nodejs.org/"

port_busy() { (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null; }
for p in "$API_PORT" "$WEB_PORT"; do
  if port_busy "$p"; then echo "✗ Port $p is already in use (override with PORT / WEB_PORT)." >&2; exit 1; fi
done

if [ ! -f "$ROOT/admin_bot/.env" ]; then
  cp "$ROOT/admin_bot/.env.example" "$ROOT/admin_bot/.env"
  echo "• Created admin_bot/.env from .env.example (set BOT_TOKEN there to enable the bot)."
fi

echo "• Installing dependencies…"
(cd "$ROOT/admin_bot" && uv sync -q)
(cd "$ROOT/web_app" && { [ -d node_modules ] || npm install --no-audit --no-fund; })

pids=()
cleanup() {
  trap - EXIT INT TERM
  for pid in "${pids[@]:-}"; do kill "$pid" 2>/dev/null || true; done
  wait 2>/dev/null || true
}
trap cleanup EXIT INT TERM

(cd "$ROOT/admin_bot" && exec uv run uvicorn app.main:app --host 127.0.0.1 --port "$API_PORT") &
pids+=($!)
(cd "$ROOT/web_app" && API_TARGET="http://127.0.0.1:$API_PORT" exec npx vite --host 0.0.0.0 --port "$WEB_PORT" --strictPort) &
pids+=($!)

cat <<EOF

  App (outside Telegram)  http://localhost:$WEB_PORT/?preview=true
  Admin panel             http://localhost:$WEB_PORT/?mode=admin#/admin   (dev token: admin_secret_dev_token_2026,
                          works only while BOT_TOKEN is empty)
  API docs                http://localhost:$API_PORT/docs

EOF

# Exit as soon as either process dies, so a crash is not hidden behind the other one.
if [ "${BASH_VERSINFO[0]:-0}" -ge 4 ]; then
  wait -n
else
  while kill -0 "${pids[0]}" 2>/dev/null && kill -0 "${pids[1]}" 2>/dev/null; do
    sleep 1
  done
fi
