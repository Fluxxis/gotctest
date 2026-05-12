#!/usr/bin/env bash
# =====================================================================
# OTK Guarantor bot launcher for Ubuntu VPS
# - Creates/uses venv, installs deps
# - Starts FastAPI web-app in tmux session "otk-web"
# - Starts cloudflared quick tunnel in tmux session "otk-tunnel"
#   and captures the public https://*.trycloudflare.com URL
# - Writes WEBAPP_URL back to .env so the bot uses the correct URL
# - Starts the Telegram bot in tmux session "otk-bot"
#
# Usage:
#   ./start.sh           # launch everything
#   ./start.sh restart   # stop previous sessions and launch again
#   ./start.sh stop      # stop all three sessions
#   ./start.sh status    # show tmux sessions status
#   ./start.sh logs web|tunnel|bot   # attach to a session
#
# Requirements (Ubuntu):
#   sudo apt update
#   sudo apt install -y python3 python3-venv python3-pip tmux curl
#   # cloudflared (Cloudflare quick tunnel – no account needed):
#   curl -L --output cloudflared.deb \
#     https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64.deb
#   sudo dpkg -i cloudflared.deb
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
WEB_LOG="$LOG_DIR/web.log"
BOT_LOG="$LOG_DIR/bot.log"

# ------------- helpers -------------
color()  { printf "\033[%sm%s\033[0m\n" "$1" "$2"; }
info()   { color "1;34" "[*] $*"; }
ok()     { color "1;32" "[+] $*"; }
warn()   { color "1;33" "[!] $*"; }
err()    { color "1;31" "[x] $*" >&2; }

need_cmd() {
  command -v "$1" >/dev/null 2>&1 || { err "required command not found: $1"; exit 1; }
}

tmux_has() { tmux has-session -t "$1" 2>/dev/null; }

tmux_kill() {
  if tmux_has "$1"; then
    tmux kill-session -t "$1"
    info "killed tmux session $1"
  fi
}

load_env() {
  if [[ ! -f "$ENV_FILE" ]]; then
    err ".env not found. Copy .env.example -> .env and fill BOT_TOKEN, ADMIN_IDS, etc."
    exit 1
  fi
  set -o allexport; source "$ENV_FILE"; set +o allexport
  : "${BOT_TOKEN:?BOT_TOKEN is required in .env}"
  : "${WEBAPP_HOST:=127.0.0.1}"
  : "${WEBAPP_PORT:=8080}"
}

save_webapp_url() {
  local url="$1"
  if grep -q '^WEBAPP_URL=' "$ENV_FILE"; then
    # BSD/GNU sed compatibility
    sed -i.bak -E "s|^WEBAPP_URL=.*|WEBAPP_URL=${url}|g" "$ENV_FILE"
  else
    printf "\nWEBAPP_URL=%s\n" "$url" >> "$ENV_FILE"
  fi
  rm -f "${ENV_FILE}.bak"
  export WEBAPP_URL="$url"
  ok "WEBAPP_URL saved to .env -> $url"
}

ensure_venv() {
  if [[ ! -d "$VENV_DIR" ]]; then
    info "creating virtualenv at $VENV_DIR"
    python3 -m venv "$VENV_DIR"
  fi
  # shellcheck disable=SC1091
  source "$VENV_DIR/bin/activate"
  info "installing/upgrading dependencies (quiet)"
  pip install --upgrade pip >/dev/null
  pip install -r "$PROJECT_DIR/requirements.txt" >/dev/null
  ok "venv ready"
}

# ------------- actions -------------
start_web() {
  tmux_kill "$SESSION_WEB"
  info "starting FastAPI on ${WEBAPP_HOST}:${WEBAPP_PORT} in tmux session $SESSION_WEB"
  tmux new-session -d -s "$SESSION_WEB" -c "$PROJECT_DIR" \
    "source .venv/bin/activate && \
     exec uvicorn webapp.main:app --host ${WEBAPP_HOST} --port ${WEBAPP_PORT} \
       --log-level info 2>&1 | tee -a '$WEB_LOG'"

  # wait for it
  for _ in {1..30}; do
    if curl -fsS "http://${WEBAPP_HOST}:${WEBAPP_PORT}/healthz" >/dev/null 2>&1; then
      ok "web-app is up"
      return
    fi
    sleep 0.5
  done
  err "web-app did not become healthy. Check logs: tmux attach -t $SESSION_WEB"
  exit 1
}

start_tunnel() {
  need_cmd cloudflared
  tmux_kill "$SESSION_TUNNEL"
  : > "$TUNNEL_LOG"

  info "starting cloudflared quick tunnel -> http://${WEBAPP_HOST}:${WEBAPP_PORT}"
  tmux new-session -d -s "$SESSION_TUNNEL" -c "$PROJECT_DIR" \
    "exec cloudflared tunnel --no-autoupdate \
       --url http://${WEBAPP_HOST}:${WEBAPP_PORT} 2>&1 | tee -a '$TUNNEL_LOG'"

  info "waiting for trycloudflare URL…"
  local url=""
  for _ in {1..60}; do
    url="$(grep -Eo 'https://[a-zA-Z0-9.-]+\.trycloudflare\.com' "$TUNNEL_LOG" | head -n1 || true)"
    if [[ -n "$url" ]]; then
      break
    fi
    sleep 1
  done

  if [[ -z "$url" ]]; then
    err "failed to capture trycloudflare URL. See $TUNNEL_LOG"
    exit 1
  fi
  save_webapp_url "$url"
}

start_bot() {
  tmux_kill "$SESSION_BOT"
  info "starting Telegram bot in tmux session $SESSION_BOT"
  tmux new-session -d -s "$SESSION_BOT" -c "$PROJECT_DIR" \
    "source .venv/bin/activate && \
     exec python -m bot.main 2>&1 | tee -a '$BOT_LOG'"
  ok "bot started"
}

do_start() {
  need_cmd tmux
  need_cmd python3
  need_cmd curl
  ensure_venv
  load_env
  start_web
  start_tunnel
  # reload env so bot picks up the fresh WEBAPP_URL
  load_env
  start_bot
  ok "All services launched."
  echo
  color "1;36" "Web App:       $WEBAPP_URL"
  color "1;36" "Local API:     http://${WEBAPP_HOST}:${WEBAPP_PORT}"
  echo
  echo "Attach to logs:"
  echo "  tmux attach -t $SESSION_WEB"
  echo "  tmux attach -t $SESSION_TUNNEL"
  echo "  tmux attach -t $SESSION_BOT"
}

do_stop() {
  tmux_kill "$SESSION_BOT"
  tmux_kill "$SESSION_TUNNEL"
  tmux_kill "$SESSION_WEB"
  ok "all sessions stopped"
}

do_status() {
  for s in "$SESSION_WEB" "$SESSION_TUNNEL" "$SESSION_BOT"; do
    if tmux_has "$s"; then
      color "1;32" "$s: RUNNING"
    else
      color "1;31" "$s: stopped"
    fi
  done
}

do_logs() {
  local what="${1:-}"
  case "$what" in
    web)    tmux attach -t "$SESSION_WEB" ;;
    tunnel) tmux attach -t "$SESSION_TUNNEL" ;;
    bot)    tmux attach -t "$SESSION_BOT" ;;
    *)      err "usage: $0 logs web|tunnel|bot"; exit 1 ;;
  esac
}

# ------------- main -------------
cmd="${1:-start}"
case "$cmd" in
  start)    do_start ;;
  restart)  do_stop; do_start ;;
  stop)     do_stop ;;
  status)   do_status ;;
  logs)     shift; do_logs "${1:-}" ;;
  *)        err "unknown command: $cmd"; echo "usage: $0 [start|stop|restart|status|logs web|tunnel|bot]"; exit 1 ;;
esac
