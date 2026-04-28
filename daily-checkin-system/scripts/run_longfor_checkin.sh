#!/bin/sh
set -u

SCRIPT_DIR=$(CDPATH= cd "$(dirname "$0")" && pwd)
PROJECT_DIR=$(CDPATH= cd "$SCRIPT_DIR/.." && pwd)
REQUEST_JSON="${LONGFOR_REQUEST_JSON:-/tmp/longfor-clock-request.json}"
PAGE_INFO_JSON="${LONGFOR_PAGE_INFO_JSON:-/tmp/longfor-page-info-request.json}"
PYTHON_BIN="${PYTHON_BIN:-python3}"
STATE_FILE="${LONGFOR_STATE_FILE:-$PROJECT_DIR/var/longfor-checkin-state.json}"
START_HOUR="${LONGFOR_START_HOUR:-8}"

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
