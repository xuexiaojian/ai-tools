#!/bin/sh
set -u

SCRIPT_DIR=$(CDPATH= cd "$(dirname "$0")" && pwd)
PROJECT_DIR=$(CDPATH= cd "$SCRIPT_DIR/.." && pwd)
PROXY_DATA_DIR="${LONGFOR_PROXY_DATA_DIR:-$PROJECT_DIR/proxy_data}"
REQUEST_JSON="${LONGFOR_REQUEST_JSON:-$PROXY_DATA_DIR/longfor-clock-request.json}"
PAGE_INFO_JSON="${LONGFOR_PAGE_INFO_JSON:-$PROXY_DATA_DIR/longfor-page-info-request.json}"
PYTHON_BIN="${PYTHON_BIN:-python3}"
STATE_FILE="${LONGFOR_STATE_FILE:-$PROJECT_DIR/var/longfor-checkin-state.json}"
START_HOUR="${LONGFOR_START_HOUR:-8}"
LOG_DIR="${LONGFOR_LOG_DIR:-$PROJECT_DIR/var/logs}"
LOG_RETENTION_DAYS="${LONGFOR_LOG_RETENTION_DAYS:-7}"
TODAY=$(/bin/date '+%Y-%m-%d')
DAILY_LOG_FILE="${LONGFOR_DAILY_LOG_FILE:-$LOG_DIR/longfor-checkin-$TODAY.log}"

prune_daily_logs() {
  case "$LOG_RETENTION_DAYS" in
    ''|*[!0-9]*|0) return ;;
  esac

  retention_cutoff=$((LOG_RETENTION_DAYS - 1))
  /usr/bin/find "$LOG_DIR" -type f -name 'longfor-checkin-????-??-??.log' -mtime +"$retention_cutoff" -exec /bin/rm -f {} \; 2>/dev/null || true
}

if [ "${LONGFOR_DAILY_LOG_ACTIVE:-0}" != "1" ]; then
  if ! /bin/mkdir -p "$LOG_DIR"; then
    echo "Failed to create log directory: $LOG_DIR" >&2
    exit 2
  fi
  prune_daily_logs

  status_file="${TMPDIR:-/tmp}/longfor-checkin-status.$$"
  (
    LONGFOR_DAILY_LOG_ACTIVE=1 LONGFOR_DAILY_LOG_FILE="$DAILY_LOG_FILE" "$0" "$@"
    echo "$?" > "$status_file"
  ) 2>&1 | /usr/bin/tee -a "$DAILY_LOG_FILE"

  if [ -f "$status_file" ]; then
    status=$(/bin/cat "$status_file")
    /bin/rm -f "$status_file"
  else
    status=2
  fi
  exit "$status"
fi

finish() {
  status="$1"
  echo "[$(/bin/date '+%Y-%m-%d %H:%M:%S %Z')] longfor check-in exit=$status"
  exit "$status"
}

echo "[$(/bin/date '+%Y-%m-%d %H:%M:%S %Z')] longfor check-in start"

if [ ! -f "$REQUEST_JSON" ]; then
  echo "Request JSON missing: $REQUEST_JSON"
  echo "Re-extract it from a fresh HAR before the next scheduled run."
  finish 2
fi

if [ ! -f "$PAGE_INFO_JSON" ]; then
  echo "Page-info request JSON missing: $PAGE_INFO_JSON"
  echo "Re-extract it from a fresh HAR before the next scheduled run."
  finish 2
fi

if ! cd "$PROJECT_DIR"; then
  echo "Failed to enter project directory: $PROJECT_DIR"
  finish 2
fi

"$PYTHON_BIN" scripts/longfor_checkin.py \
  --page-info-request "$PAGE_INFO_JSON" \
  --clock-request "$REQUEST_JSON" \
  --state-file "$STATE_FILE" \
  --start-hour "$START_HOUR" \
  --notify
status=$?

finish "$status"
