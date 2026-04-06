#!/bin/bash
# Operational helper for Messenger CDP health/tab handling + safe sync pipeline.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

if [ -f "$PROJECT_DIR/.env" ]; then
    set -a
    # shellcheck disable=SC1091
    source "$PROJECT_DIR/.env"
    set +a
fi

LOG_FILE="${MESSENGER_LOG_FILE:-$PROJECT_DIR/output/periodic_sync.log}"
LOCK_FILE="${MESSENGER_LOCK_FILE:-/tmp/messenger_sync.lock}"
LAST_SYNC_FILE="${MESSENGER_LAST_SYNC_FILE:-$PROJECT_DIR/output/last_sync_timestamp.json}"
ALERT_STATE_FILE="${MESSENGER_ALERT_STATE_FILE:-$PROJECT_DIR/output/messenger_alert_state.txt}"
TELEGRAM_TARGET="${TELEGRAM_TARGET:-6879015284}"

DEBUG_PORT="${MESSENGER_DEBUG_PORT:-18800}"
DEBUG_URL="http://localhost:${DEBUG_PORT}"
MESSENGER_URL="${MESSENGER_URL:-${MESSENGER_THREAD_URL:-https://www.messenger.com/}}"

CHROME_BIN="${MESSENGER_CHROME_BIN:-/Applications/Google Chrome.app/Contents/MacOS/Google Chrome}"
CHROME_PROFILE_DIR="${MESSENGER_CHROME_PROFILE_DIR:-$HOME/.chrome-debug-profile}"

TMP_FILES=()

mkdir -p "$PROJECT_DIR/output"

usage() {
    cat <<'EOF'
Usage: scripts/messenger_ops.sh <command>

Commands:
  check       CDP(18800) + messenger.com tab 상태 점검 (불량 시 exit 1)
  ensure-tab  CDP가 없으면 Chrome 디버그 모드 기동, messenger.com 탭 자동 오픈/재시도
  sync-safe   ensure-tab + extract/merge/sync를 hard-fail 정책으로 실행
EOF
}

ts() {
    date "+%a %b %e %T %Z %Y"
}

log() {
    local message="$1"
    printf '[%s] %s\n' "$(ts)" "$message" >> "$LOG_FILE"
}

send_telegram_alert() {
    local message="$1"
    if [ -x "$HOME/.local/bin/openclaw" ]; then
        "$HOME/.local/bin/openclaw" message send --channel telegram --target "$TELEGRAM_TARGET" --message "$message" >/dev/null 2>&1 && return 0
    fi
    if [ -f "$HOME/clawd/scripts/send_telegram.py" ]; then
        python3 "$HOME/clawd/scripts/send_telegram.py" --message "$message" --target "$TELEGRAM_TARGET" >/dev/null 2>&1 && return 0
    fi
    return 1
}

notify_once() {
    local key="$1"
    local message="$2"
    if [ -f "$ALERT_STATE_FILE" ] && grep -Fxq "$key" "$ALERT_STATE_FILE"; then
        return 0
    fi
    printf '%s\n' "$key" > "$ALERT_STATE_FILE"
    send_telegram_alert "$message" || true
}

clear_alert_state() {
    rm -f "$ALERT_STATE_FILE"
}

cleanup() {
    rm -f "$LOCK_FILE"
    for fp in "${TMP_FILES[@]:-}"; do
        [ -n "$fp" ] && rm -f "$fp"
    done
}

activate_venv() {
    if [ -f "$PROJECT_DIR/.venv/bin/activate" ]; then
        # shellcheck disable=SC1091
        source "$PROJECT_DIR/.venv/bin/activate"
    else
        log "ERROR: Project venv not found at $PROJECT_DIR/.venv"
        echo "ERROR: Project venv not found at $PROJECT_DIR/.venv" >&2
        return 1
    fi
}

cdp_endpoint_ok() {
    curl -fsS --max-time 3 "$DEBUG_URL/json/version" > /dev/null 2>&1
}

cdp_port_listening() {
    lsof -nP -iTCP:"$DEBUG_PORT" -sTCP:LISTEN > /dev/null 2>&1
}

wait_for_cdp() {
    local retries="${1:-15}"
    local i
    for ((i = 1; i <= retries; i++)); do
        if cdp_endpoint_ok; then
            return 0
        fi
        sleep 1
    done
    return 1
}

messenger_tab_status() {
    local tabs_json

    if ! tabs_json="$(curl -fsS --max-time 3 "$DEBUG_URL/json" 2>/dev/null)"; then
        return 1
    fi

    python3 - "$tabs_json" <<'PY'
import json
import sys

BAD_MARKERS = (
    "login.php",
    "/login/",
    "/login?",
    "checkpoint_interstitial",
    "login/checkpoint",
    "checkpoint/start",
    "/checkpoint/",
)

try:
    tabs = json.loads(sys.argv[1])
except Exception:
    sys.exit(1)

healthy = None
needs_login = None

for tab in tabs:
    if tab.get("type") == "page" and "messenger.com" in str(tab.get("url", "")):
        url = str(tab.get("url", ""))
        lowered = url.lower()
        if any(marker in lowered for marker in BAD_MARKERS):
            needs_login = needs_login or url
            continue
        healthy = healthy or url

if healthy:
    print(f"healthy\t{healthy}")
    sys.exit(0)
if needs_login:
    print(f"needs_login\t{needs_login}")
    sys.exit(0)
print("missing\t")
PY
}

ensure_cdp_running() {
    if cdp_endpoint_ok; then
        return 0
    fi

    log "CDP endpoint unavailable on :$DEBUG_PORT. Starting Chrome debug mode..."

    if [ ! -x "$CHROME_BIN" ]; then
        log "ERROR: Chrome binary not executable: $CHROME_BIN"
        echo "ERROR: Chrome binary not executable: $CHROME_BIN" >&2
        return 1
    fi

    "$CHROME_BIN" \
        --headless=new \
        --remote-debugging-port="$DEBUG_PORT" \
        --user-data-dir="$CHROME_PROFILE_DIR" \
        --no-first-run \
        --no-default-browser-check \
        about:blank \
        > /dev/null 2>&1 &

    if ! wait_for_cdp 20; then
        log "ERROR: CDP endpoint did not come up at $DEBUG_URL"
        echo "ERROR: CDP endpoint did not come up at $DEBUG_URL" >&2
        return 1
    fi

    return 0
}

open_messenger_tab() {
    local encoded_url
    encoded_url="$(python3 - "$MESSENGER_URL" <<'PY'
import sys
from urllib.parse import quote

print(quote(sys.argv[1], safe=':/?&=%'))
PY
)"

    curl -fsS --max-time 5 -X PUT "$DEBUG_URL/json/new?${encoded_url}" > /dev/null 2>&1 || \
    curl -fsS --max-time 5 -X PUT "$DEBUG_URL/json/new?url=${encoded_url}" > /dev/null 2>&1 || \
    curl -fsS --max-time 5 "$DEBUG_URL/json/new?${encoded_url}" > /dev/null 2>&1 || \
    curl -fsS --max-time 5 "$DEBUG_URL/json/new?url=${encoded_url}" > /dev/null 2>&1
}

command_check() {
    local status=0

    if cdp_port_listening; then
        echo "cdp_port:$DEBUG_PORT=LISTEN"
    else
        echo "cdp_port:$DEBUG_PORT=DOWN"
        status=1
    fi

    if cdp_endpoint_ok; then
        echo "cdp_endpoint=$DEBUG_URL/json/version OK"
    else
        echo "cdp_endpoint=$DEBUG_URL/json/version FAIL"
        status=1
    fi

    local tab_status tab_url tab_info
    if ! tab_info="$(messenger_tab_status 2>/dev/null)"; then
        echo "messenger_tab=UNKNOWN"
        status=1
        return "$status"
    fi
    tab_status="${tab_info%%$'\t'*}"
    tab_url="${tab_info#*$'\t'}"

    if [ "$tab_status" = "healthy" ]; then
        echo "messenger_tab=FOUND (${tab_url})"
    elif [ "$tab_status" = "needs_login" ]; then
        echo "messenger_tab=LOGIN_REQUIRED (${tab_url})"
        status=1
    else
        echo "messenger_tab=MISSING"
        status=1
    fi

    return "$status"
}

command_ensure_tab() {
    if ! ensure_cdp_running; then
        return 1
    fi

    local attempt
    for attempt in 1 2 3; do
        local tab_info tab_status tab_url
        tab_info="$(messenger_tab_status 2>/dev/null || printf 'missing\t')"
        tab_status="${tab_info%%$'\t'*}"
        tab_url="${tab_info#*$'\t'}"

        if [ "$tab_status" = "healthy" ]; then
            log "Messenger tab already present: ${tab_url}"
            echo "Messenger tab already present"
            return 0
        fi

        if [ "$tab_status" = "needs_login" ]; then
            log "Messenger tab requires login/checkpoint: ${tab_url}"
        else
            log "Messenger tab missing. Attempting auto-open via CDP..."
        fi

        if ! open_messenger_tab; then
            log "WARNING: CDP /json/new failed (attempt=${attempt})"
        fi

        sleep 2

        tab_info="$(messenger_tab_status 2>/dev/null || printf 'missing\t')"
        tab_status="${tab_info%%$'\t'*}"
        tab_url="${tab_info#*$'\t'}"
        if [ "$tab_status" = "healthy" ]; then
            log "Messenger tab ensured: ${tab_url}"
            echo "Messenger tab ensured"
            return 0
        fi
    done

    local final_tab_info final_tab_status final_tab_url
    final_tab_info="$(messenger_tab_status 2>/dev/null || printf 'missing\t')"
    final_tab_status="${final_tab_info%%$'\t'*}"
    final_tab_url="${final_tab_info#*$'\t'}"

    if [ "$final_tab_status" = "needs_login" ]; then
        log "ERROR: Messenger login/checkpoint still blocking sync: ${final_tab_url}"
        notify_once \
            "messenger_login_required" \
            "⚠️ Facebook Messenger 증분 동기화 중단: 로그인/보안확인(checkpoint) 상태입니다. messenger.com을 열어 확인을 완료해 주세요.\n${final_tab_url}"
        echo "ERROR: Messenger login/checkpoint required" >&2
        return 1
    fi

    log "ERROR: Messenger tab still missing after auto-open retries"
    echo "ERROR: Messenger tab still missing" >&2
    return 1
}

extract_recent_hard_fail() {
    local extract_log="$1"

    log "  Extracting recent messages..."

    if ! python3 -m fb_messenger extract --mode recent > "$extract_log" 2>&1; then
        cat "$extract_log" >> "$LOG_FILE"
        log "  ERROR: Extraction command failed"
        return 1
    fi

    cat "$extract_log" >> "$LOG_FILE"

    if grep -Eq 'cdp_no_messenger_tab|No Messenger tab found|cdp_thread_navigation_failed|cdp_login_required' "$extract_log"; then
        local current_tab_info current_tab_status current_tab_url
        current_tab_info="$(messenger_tab_status 2>/dev/null || printf 'missing\t')"
        current_tab_status="${current_tab_info%%$'\t'*}"
        current_tab_url="${current_tab_info#*$'\t'}"
        if [ "$current_tab_status" = "needs_login" ]; then
            notify_once \
                "messenger_login_required" \
                "⚠️ Facebook Messenger 증분 동기화 중단: 로그인/보안확인(checkpoint) 상태입니다. messenger.com을 열어 확인을 완료해 주세요.\n${current_tab_url}"
        fi
        log "  ERROR: Extraction failed due to missing tab/navigation"
        return 1
    fi

    local extract_json="$PROJECT_DIR/output/extract_recent_latest.json"
    if [ ! -f "$extract_json" ]; then
        log "  ERROR: Extraction output missing: $extract_json"
        return 1
    fi

    local extracted_count
    if ! extracted_count="$(python3 - "$extract_json" <<'PY'
import json
import sys

path = sys.argv[1]
try:
    with open(path, encoding='utf-8') as f:
        data = json.load(f)
except Exception:
    sys.exit(1)

messages = data.get('messages')
if isinstance(messages, list):
    print(len(messages))
    sys.exit(0)

if isinstance(data.get('total_messages'), int):
    print(data['total_messages'])
    sys.exit(0)

sys.exit(1)
PY
)"; then
        log "  ERROR: Failed to parse extraction output count"
        return 1
    fi

    if [ "$extracted_count" -le 0 ]; then
        log "  Extraction yielded 0 messages (no-op)"
        return 0
    fi

    log "  Extraction messages=$extracted_count"
}

bridge_recent_file() {
    local src="$PROJECT_DIR/output/extract_recent_latest.json"
    local dst="$PROJECT_DIR/output/recent_bomi_latest.json"

    if [ ! -f "$src" ]; then
        log "  ERROR: Bridge source missing: $src"
        return 1
    fi

    cp "$src" "$dst"
    log "  Bridged extract_recent_latest.json -> recent_bomi_latest.json"
}

merge_hard_fail() {
    local merge_log="$1"

    log "  Merging messages..."
    if ! python3 -m fb_messenger merge > "$merge_log" 2>&1; then
        cat "$merge_log" >> "$LOG_FILE"
        log "  ERROR: Merge failed"
        return 1
    fi
    cat "$merge_log" >> "$LOG_FILE"
}

sync_hard_fail() {
    local sync_log="$1"
    local explicit_since=""

    explicit_since="$(python3 - <<'PY'
import json
from pathlib import Path

path = Path("output/recent_bomi_latest.json")
if not path.exists():
    raise SystemExit(0)

try:
    data = json.loads(path.read_text(encoding="utf-8"))
except Exception:
    raise SystemExit(0)

messages = data.get("messages", []) if isinstance(data, dict) else []
timestamps = []
for msg in messages:
    try:
        ts = int(msg.get("timestamp_ms") or 0)
    except Exception:
        ts = 0
    if ts > 0:
        timestamps.append(ts)

if timestamps:
    print(min(timestamps) - 1)
PY
)"

    log "  Syncing to Neo4j..."
    if [ -n "$explicit_since" ]; then
        if ! python3 -m fb_messenger sync --incremental --since "$explicit_since" > "$sync_log" 2>&1; then
            cat "$sync_log" >> "$LOG_FILE"
            log "  ERROR: Neo4j sync failed"
            return 1
        fi
    elif ! python3 -m fb_messenger sync --incremental > "$sync_log" 2>&1; then
        cat "$sync_log" >> "$LOG_FILE"
        log "  ERROR: Neo4j sync failed"
        return 1
    fi
    cat "$sync_log" >> "$LOG_FILE"

    if grep -Eq 'messages=0|filtered_count=0' "$sync_log"; then
        log "  Sync completed without new Messenger messages (no-op)"
        return 0
    fi
}

write_last_sync_timestamp() {
    python3 - <<PY
import json
from datetime import datetime, timezone

now = datetime.now(tz=timezone.utc)
data = {
    "last_sync_ms": int(now.timestamp() * 1000),
    "synced_at": now.isoformat(),
}
with open("$LAST_SYNC_FILE", "w", encoding="utf-8") as f:
    json.dump(data, f)
PY
}

command_sync_safe() {
    activate_venv

    if [ -f "$LOCK_FILE" ]; then
        log "Already running (lock file exists): $LOCK_FILE"
        echo "Already running (lock file exists): $LOCK_FILE" >&2
        return 1
    fi

    echo $$ > "$LOCK_FILE"

    local extract_tmp_log
    local merge_tmp_log
    local sync_tmp_log

    extract_tmp_log="$(mktemp /tmp/messenger_extract.XXXXXX.log)"
    merge_tmp_log="$(mktemp /tmp/messenger_merge.XXXXXX.log)"
    sync_tmp_log="$(mktemp /tmp/messenger_sync.XXXXXX.log)"
    TMP_FILES=("$extract_tmp_log" "$merge_tmp_log" "$sync_tmp_log")

    trap cleanup EXIT

    log "========================================"
    log "Messenger sync-safe starting"

    if ! command_ensure_tab; then
        log "ERROR: ensure-tab failed"
        return 1
    fi

    if ! extract_recent_hard_fail "$extract_tmp_log"; then
        log "ERROR: sync-safe aborted at extract step"
        return 1
    fi

    if ! bridge_recent_file; then
        log "ERROR: sync-safe aborted at bridge step"
        return 1
    fi

    if ! merge_hard_fail "$merge_tmp_log"; then
        log "ERROR: sync-safe aborted at merge step"
        return 1
    fi

    if ! sync_hard_fail "$sync_tmp_log"; then
        log "ERROR: sync-safe aborted at sync step"
        return 1
    fi

    write_last_sync_timestamp

    clear_alert_state
    log "Sync complete"
    log ""
}

main() {
    cd "$PROJECT_DIR"

    local cmd="${1:-help}"
    shift || true

    case "$cmd" in
        check)
            command_check "$@"
            ;;
        ensure-tab)
            command_ensure_tab "$@"
            ;;
        sync-safe)
            command_sync_safe "$@"
            ;;
        help|-h|--help)
            usage
            ;;
        *)
            usage >&2
            return 2
            ;;
    esac
}

main "$@"
