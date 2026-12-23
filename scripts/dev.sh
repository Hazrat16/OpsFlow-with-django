#!/usr/bin/env bash
# Runs the whole app for development in one terminal (called by `make dev`):
# Django (HTTP + WebSockets), a Celery worker, Celery beat and Next.js.
# Each line of output is labelled with its process. Ctrl-C stops all of them;
# if one of them exits (a port already in use, a crash), the rest stop too.
set -uo pipefail
set -m   # each process gets its own process group, so we can stop exactly ours

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export PYTHONUNBUFFERED=1   # Python output shows up immediately, not in blocks
export FORCE_COLOR=1        # keep Next.js colours through the pipe

# Daphne logs "Listen failure" on a busy port but keeps running, so check
# first instead of finding out from a half-started stack.
for port in 8000 3000; do
  if (exec 3<>"/dev/tcp/127.0.0.1/$port") 2>/dev/null; then
    echo "Port $port is already in use (another 'make dev' or runserver?). Stop it first:" >&2
    echo "  lsof -i :$port   or   ss -ltnp | grep :$port" >&2
    exit 1
  fi
done

run() {  # run <label> <colour> <dir> <command...>
  local label=$1 colour=$2 dir=$3; shift 3
  (cd "$ROOT/$dir" && exec "$@") 2>&1 \
    | sed -u "s/^/$(printf '\033[%sm%-8s\033[0m│ ' "$colour" "$label")/" &
}

# Stop everything we started (each job's whole group: uv, python, sed…),
# and nothing else: not make, not other terminals.
cleanup() {
  trap - INT TERM EXIT
  echo; echo "Stopping…"
  for pgid in $(jobs -p); do kill -TERM -- "-$pgid" 2>/dev/null; done
  wait 2>/dev/null
  echo "Stopped."
}
trap 'cleanup; exit 0' INT TERM
trap cleanup EXIT

run django 32 backend uv run python manage.py runserver 127.0.0.1:8000
run worker 33 backend uv run celery -A config worker --loglevel INFO --concurrency 2
run beat   35 backend uv run celery -A config beat --loglevel INFO
run next   36 frontend npm run dev

cat <<MSG

  OpsFlow is starting:
    web app   http://localhost:3000
    API docs  http://127.0.0.1:8000/api/docs/
  Emails (invitations, pages) are printed in the worker's output.
  Ctrl-C stops everything.

MSG

wait -n   # returns as soon as any one process exits
echo "A process exited; stopping the others." >&2
exit 1
