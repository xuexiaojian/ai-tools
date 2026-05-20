#!/bin/sh
set -u

SCRIPT_DIR=$(CDPATH= cd "$(dirname "$0")" && pwd)
PROJECT_DIR=$(CDPATH= cd "$SCRIPT_DIR/.." && pwd)
PYTHON_BIN="${PYTHON_BIN:-python3}"
STATE_FILE="${LONGFOR_STATE_FILE:-$PROJECT_DIR/var/longfor-checkin-state.json}"
LOG_DIR="${LONGFOR_LOG_DIR:-$PROJECT_DIR/var/logs}"
LOG_RETENTION_DAYS="${LONGFOR_LOG_RETENTION_DAYS:-7}"
TODAY=$(/bin/date '+%Y-%m-%d')
LOG_FILE="${LONGFOR_LOG_FILE:-$LOG_DIR/longfor-checkin-$TODAY.log}"
AFTER_HOUR="${LONGFOR_WATCHDOG_AFTER_HOUR:-10}"

prune_daily_logs() {
  case "$LOG_RETENTION_DAYS" in
    ''|*[!0-9]*|0) return ;;
  esac

  retention_cutoff=$((LOG_RETENTION_DAYS - 1))
  /bin/mkdir -p "$LOG_DIR" || return
  /usr/bin/find "$LOG_DIR" -type f -name 'longfor-checkin-????-??-??.log' -mtime +"$retention_cutoff" -exec /bin/rm -f {} \; 2>/dev/null || true
}

prune_daily_logs

cd "$PROJECT_DIR" || exit 2

"$PYTHON_BIN" scripts/watch_longfor_cron.py \
  --state-file "$STATE_FILE" \
  --log-file "$LOG_FILE" \
  --job-script "$PROJECT_DIR/scripts/run_longfor_checkin.sh" \
  --after-hour "$AFTER_HOUR" \
  --notify
