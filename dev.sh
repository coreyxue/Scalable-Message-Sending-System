#!/usr/bin/env bash
# dev.sh — spin up the full local dev stack in Docker
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

# ── Colours ───────────────────────────────────────────────────────────────────
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'
CYAN='\033[0;36m'; BOLD='\033[1m'; RESET='\033[0m'

info()    { echo -e "${CYAN}▸ $*${RESET}"; }
ok()      { echo -e "${GREEN}✓ $*${RESET}"; }
warn()    { echo -e "${YELLOW}⚠ $*${RESET}"; }
error()   { echo -e "${RED}✗ $*${RESET}" >&2; }
heading() { echo -e "\n${BOLD}$*${RESET}"; }

# ── Helpers ───────────────────────────────────────────────────────────────────
require() {
  if ! command -v "$1" &>/dev/null; then
    error "Required tool not found: $1"
    echo "  Install it and re-run this script."
    exit 1
  fi
}

# Wait for a docker-compose service to reach healthy/running status
wait_healthy() {
  local svc="$1" timeout="${2:-60}" elapsed=0
  info "Waiting for ${svc} to be healthy…"
  while true; do
    local state
    state=$(docker compose ps --format json "$svc" 2>/dev/null \
            | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('Health','') or d.get('State',''))" \
            2>/dev/null || echo "")
    if [[ "$state" == "healthy" || "$state" == "running" ]]; then
      ok "${svc} is ready"
      return 0
    fi
    if (( elapsed >= timeout )); then
      error "${svc} did not become healthy within ${timeout}s"
      docker compose logs --tail=20 "$svc"
      exit 1
    fi
    sleep 2; (( elapsed += 2 ))
  done
}

# ── Parse flags ───────────────────────────────────────────────────────────────
REBUILD=false
SEED=false
DETACH=true

usage() {
  echo "Usage: $0 [--rebuild] [--seed] [--foreground]"
  echo ""
  echo "  --rebuild      Force rebuild of all Docker images"
  echo "  --seed         Seed the database after migrations"
  echo "  --foreground   Stream logs instead of running in the background"
  exit 0
}

for arg in "$@"; do
  case "$arg" in
    --rebuild)    REBUILD=true ;;
    --seed)       SEED=true ;;
    --foreground) DETACH=false ;;
    --help|-h)    usage ;;
    *) error "Unknown argument: $arg"; usage ;;
  esac
done

# Check for a process already bound to a TCP port (macOS + Linux)
check_port() {
  local port="$1" name="$2"
  local pid
  pid=$(lsof -iTCP:"$port" -sTCP:LISTEN -t 2>/dev/null | head -1 || true)
  if [[ -n "$pid" ]]; then
    local cmd; cmd=$(ps -p "$pid" -o comm= 2>/dev/null || echo "unknown")
    warn "Port ${port} (${name}) is already in use by '${cmd}' (pid ${pid})."
    warn "This will intercept traffic meant for the Docker container."
    warn "Run: kill ${pid}   — then re-run this script."
    exit 1
  fi
}

# ── 1. Prerequisites ──────────────────────────────────────────────────────────
heading "1. Checking prerequisites"
require docker
require python3

# Ensure the compose plugin (v2) is available
if ! docker compose version &>/dev/null; then
  error "'docker compose' (v2 plugin) not found."
  echo "  Install Docker Desktop or the compose plugin and retry."
  exit 1
fi
ok "docker $(docker --version | awk '{print $3}' | tr -d ',')"
ok "docker compose $(docker compose version --short)"

# ── 2. Environment file ───────────────────────────────────────────────────────
heading "2. Environment"
if [[ ! -f .env ]]; then
  warn ".env not found — copying from .env.example"
  cp .env.example .env
  ok ".env created (review it before production use)"
else
  ok ".env already exists"
fi

# ── 3. Port conflict check ────────────────────────────────────────────────────
heading "3. Checking ports"
check_port 3000 "web"
check_port 8000 "api"
check_port 8001 "gateway"
ok "Ports 3000, 8000, 8001 are free"

# ── 4. Build & start ──────────────────────────────────────────────────────────
heading "4. Building & starting containers"

info "Running: docker compose up -d --build"
docker compose up -d --build

ok "All containers started"

# ── 5. Wait for infra health ──────────────────────────────────────────────────
heading "5. Waiting for infrastructure"
wait_healthy mysql  60
wait_healthy redis  30
wait_healthy kafka  90

# ── 6. Migrations ─────────────────────────────────────────────────────────────
heading "6. Running database migrations"
info "Applying db/migrations/001_initial.sql…"
docker compose exec -T mysql \
  mysql -u msg -pmsg messaging < db/migrations/001_initial.sql 2>/dev/null \
  && ok "Migrations applied" \
  || warn "Migration may have already been applied (duplicate key errors are OK)"

# ── 7. Seed data (optional) ───────────────────────────────────────────────────
if $SEED; then
  heading "7. Seeding database"
  info "Inserting db/seed.sql…"
  docker compose exec -T mysql \
    mysql -u msg -pmsg messaging < db/seed.sql 2>/dev/null \
    && ok "Seed data inserted" \
    || warn "Seed may have already been applied"
fi

# ── 8. Summary ────────────────────────────────────────────────────────────────
heading "8. Stack is up"
echo ""
echo -e "  ${BOLD}Service endpoints:${RESET}"
echo -e "  ${GREEN}Web UI        ${RESET}  http://localhost:3000"
echo -e "  ${GREEN}REST API      ${RESET}  http://localhost:8000"
echo -e "  ${GREEN}WS Gateway    ${RESET}  ws://localhost:8001"
echo -e "  ${GREEN}MySQL         ${RESET}  localhost:3307  (user: msg / msg)"
echo -e "  ${GREEN}Redis         ${RESET}  localhost:6379"
echo -e "  ${GREEN}Kafka         ${RESET}  localhost:9093"
echo -e "  ${GREEN}Fake GCS      ${RESET}  http://localhost:4443"
echo ""
echo -e "  ${BOLD}Useful commands:${RESET}"
echo -e "  docker compose logs -f api          # tail API logs"
echo -e "  docker compose logs -f gateway      # tail Gateway logs"
echo -e "  docker compose ps                   # service status"
echo -e "  docker compose down                 # tear everything down"
echo -e "  bash dev.sh --seed                  # re-run with seed data"
echo ""

if ! $DETACH; then
  heading "Streaming logs (Ctrl-C to stop containers)"
  docker compose logs -f
fi
