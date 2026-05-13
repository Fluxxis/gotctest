#!/usr/bin/env bash
# =====================================================================
# Trustify Market — launcher (tmux + cloudflared)
# =====================================================================
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_DIR"

VENV_DIR="$PROJECT_DIR/.venv"
ENV_FILE="$PROJECT_DIR/.env"
LOG_DIR="$PROJECT_DIR/logs"
mkdir -p "$LOG_DIR"

SESSION_WEB="otk-web"
SESSION_TUNNEL="otk-tunnel"
SESSION_BOT="otk-bot"

TUNNEL_LOG="$LOG_DIR/cloudflared.log"

color()  { printf "\033[%sm%s\033[0m\n" "$1" "$2"; }
info()   { color "1;34" "[*] $*"; }
ok()     { color "1;32" "[+] $*"; }
err()    { color "1;31" "[x] $*" >&2; }

tmux_has() { tmux has-session -t "$1" 2>/dev/null; }
tmux_kill() { tmux_has "$1" && tmux kill-session -t "$1" && info "killed $1"; }

load_env() {
  [[ -f "$ENV_FILE" ]] || { err ".env not found. cp .env.example .env"; exit 1; }
  set -o allexport; source "$ENV_FILE"; set +o allexport
  : "${BOT_TOKEN:?BOT_TOKEN required}"
  : "${WEBAPP_HOST:=127.0.0.1}"
  : "${WEBAPP_PORT:=8080}"
}

save_webapp_url() {
  local url="$1"
  if grep -q '^WEBAPP_URL=' "$ENV_FILE"; then
    sed -i.bak -E "s|^WEBAPP_URL=.*|WEBAPP_URL=${url}|" "$ENV_FILE"
  else
    printf "\nWEBAPP_URL=%s\n" "$url" >> "$ENV_FILE"
  fi
  rm -f "${ENV_FILE}.bak"
  export WEBAPP_URL="$url"
  ok "WEBAPP_URL=$url"
}

ensure_venv() {
  [[ -d "$VENV_DIR" ]] || { info "creating venv"; python3 -m venv "$VENV_DIR"; }
  source "$VENV_DIR/bin/activate"
  pip install --upgrade pip -q
  pip install -r "$PROJECT_DIR/requirements.txt" -q
  ok "venv ready"
}

start_web() {
  tmux_kill "$SESSION_WEB" || true
  info "starting web on ${WEBAPP_HOST}:${WEBAPP_PORT}"
  tmux new-session -d -s "$SESSION_WEB" -c "$PROJECT_DIR" \
    "source .venv/bin/activate && exec uvicorn webapp.main:app --host ${WEBAPP_HOST} --port ${WEBAPP_PORT} --log-level info"
  for _ in {1..30}; do
    curl -fsS "http://${WEBAPP_HOST}:${WEBAPP_PORT}/healthz" >/dev/null 2>&1 && { ok "web up"; return; }
    sleep 0.5
  done
  err "web failed to start"
  exit 1
}

start_tunnel() {
  command -v cloudflared >/dev/null || { err "cloudflared not installed"; exit 1; }
  tmux_kill "$SESSION_TUNNEL" || true
  : > "$TUNNEL_LOG"
  info "starting cloudflared tunnel"
  tmux new-session -d -s "$SESSION_TUNNEL" -c "$PROJECT_DIR" \
    "exec cloudflared tunnel --no-autoupdate --url http://${WEBAPP_HOST}:${WEBAPP_PORT} 2>&1 | tee '$TUNNEL_LOG'"
  local url=""
  for _ in {1..60}; do
    url="$(grep -Eo 'https://[a-zA-Z0-9.-]+\.trycloudflare\.com' "$TUNNEL_LOG" | head -1 || true)"
    [[ -n "$url" ]] && break
    sleep 1
  done
  [[ -z "$url" ]] && { err "no tunnel URL"; exit 1; }
  save_webapp_url "$url"
}

start_bot() {
  tmux_kill "$SESSION_BOT" || true
  info "starting bot"
  tmux new-session -d -s "$SESSION_BOT" -c "$PROJECT_DIR" \
    "source .venv/bin/activate && exec python -m bot.main"
  ok "bot started"
}

do_start() {
  command -v tmux >/dev/null || { err "tmux not found"; exit 1; }
  ensure_venv
  load_env
  start_web
  start_tunnel
  load_env
  start_bot
  echo
  ok "All services running."
  color "1;35" "Web App: $WEBAPP_URL"
  echo "  tmux attach -t $SESSION_WEB | $SESSION_TUNNEL | $SESSION_BOT"
}

do_stop() {
  tmux_kill "$SESSION_BOT" || true
  tmux_kill "$SESSION_TUNNEL" || true
  tmux_kill "$SESSION_WEB" || true
  ok "stopped"
}

do_status() {
  for s in "$SESSION_WEB" "$SESSION_TUNNEL" "$SESSION_BOT"; do
    tmux_has "$s" && color "1;32" "$s: RUNNING" || color "1;31" "$s: stopped"
  done
}

case "${1:-start}" in
  start)   do_start ;;
  restart) do_stop; do_start ;;
  stop)    do_stop ;;
  status)  do_status ;;
  logs)    tmux attach -t "otk-${2:-bot}" ;;
  *)       echo "usage: $0 [start|stop|restart|status|logs web|tunnel|bot]" ;;
esac
