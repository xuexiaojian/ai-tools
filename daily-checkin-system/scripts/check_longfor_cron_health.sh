#!/bin/sh
set -u

SCRIPT_DIR=$(CDPATH= cd "$(dirname "$0")" && pwd)
PROJECT_DIR=$(CDPATH= cd "$SCRIPT_DIR/.." && pwd)
PYTHON_BIN="${PYTHON_BIN:-python3}"
STATE_FILE="${LONGFOR_STATE_FILE:-$PROJECT_DIR/var/longfor-checkin-state.json}"
LOG_FILE="${LONGFOR_LOG_FILE:-/tmp/longfor-checkin.log}"
AFTER_HOUR="${LONGFOR_WATCHDOG_AFTER_HOUR:-10}"

cd "$PROJECT_DIR" || exit 2

"$PYTHON_BIN" scripts/watch_longfor_cron.py \
  --state-file "$STATE_FILE" \
  --log-file "$LOG_FILE" \
  --job-script "$PROJECT_DIR/scripts/run_longfor_checkin.sh" \
  --after-hour "$AFTER_HOUR" \
  --notify
