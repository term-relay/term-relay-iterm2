#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEFAULT_HUB_URL="${TERM_RELAY_HUB_URL:-https://termrelay.app:8443/}"
DEFAULT_SOCKET="${TERM_RELAY_ITERM2_BRIDGE_SOCKET:-/tmp/term-relay-iterm2.sock}"
DEFAULT_MANIFEST="extensions/python-iterm2/term-relay.extension.json"

usage() {
  cat <<'EOF'
Usage:
  dev/iterm2-relay.sh list [--socket PATH] [--tab FILTER] [--json]
  dev/iterm2-relay.sh share <pane-id|iterm2://pane/<id>> [-hub URL] [--socket PATH] [--manifest PATH]

Examples:
  dev/iterm2-relay.sh list
  dev/iterm2-relay.sh list --tab codex
  dev/iterm2-relay.sh list --tab 3
  dev/iterm2-relay.sh share p3A9D6CCB6E2D4E5F91A7F0A7B1C2D3E
  dev/iterm2-relay.sh share iterm2://pane/p3A9... --socket /tmp/term-relay-iterm2.sock

Notes:
  - list requires iTerm2 bridge support for JSONL message:
      {"type":"list_targets"} -> {"type":"targets","targets":[...]}
  - --tab FILTER supports tab index, tab id, or tab title substring.
  - share runs the extension launcher with auto-tmux disabled.
  - default Hub is https://termrelay.app:8443/; pass -hub http://localhost:17283 for local testing.
  - launcher resolution order:
      1) TERM_RELAY_EXT_LAUNCHER (explicit override)
      2) term-relay-ext in PATH
      3) ../term-relay-cli/dev/term-relay-ext.sh (sibling checkout)
EOF
}

fail() {
  echo "error: $*" >&2
  exit 1
}

require_socket() {
  local socket_path="$1"
  if [[ -S "$socket_path" ]]; then
    return 0
  fi
  fail "iTerm2 bridge socket not found: $socket_path
hint:
  1) start iTerm2 bridge service first:
     dev/iterm2-bridge.sh --socket $socket_path
  2) or pass correct socket path: --socket /path/to/bridge.sock
  3) current default is TERM_RELAY_ITERM2_BRIDGE_SOCKET=${TERM_RELAY_ITERM2_BRIDGE_SOCKET:-/tmp/term-relay-iterm2.sock}"
}

normalize_target() {
  local value="$1"
  if [[ "$value" == iterm2://pane/* ]]; then
    printf "%s" "$value"
    return 0
  fi
  printf "iterm2://pane/%s" "$value"
}

resolve_ext_launcher() {
  local launcher="${TERM_RELAY_EXT_LAUNCHER:-}"
  if [[ -n "$launcher" ]]; then
    if [[ -x "$launcher" ]]; then
      printf "%s" "$launcher"
      return 0
    fi
    fail "TERM_RELAY_EXT_LAUNCHER is not executable: $launcher"
  fi

  if command -v term-relay-ext >/dev/null 2>&1; then
    command -v term-relay-ext
    return 0
  fi

  launcher="$ROOT_DIR/../term-relay-cli/dev/term-relay-ext.sh"
  if [[ -x "$launcher" ]]; then
    printf "%s" "$launcher"
    return 0
  fi

  fail "term-relay-ext launcher not found
hint:
  1) set TERM_RELAY_EXT_LAUNCHER=/path/to/term-relay-ext
  2) or ensure term-relay-ext is in PATH
  3) or checkout sibling repo at ../term-relay-cli"
}

cmd="${1:-}"
if [[ -z "$cmd" ]]; then
  usage
  exit 1
fi
shift || true

case "$cmd" in
  list)
    socket_path="$DEFAULT_SOCKET"
    tab_filter=""
    json_mode=0
    while [[ $# -gt 0 ]]; do
      case "$1" in
        --socket)
          shift
          [[ $# -gt 0 ]] || fail "--socket requires a value"
          socket_path="$1"
          ;;
        --socket=*)
          socket_path="${1#*=}"
          ;;
        --tab)
          shift
          [[ $# -gt 0 ]] || fail "--tab requires a value"
          tab_filter="$1"
          ;;
        --tab=*)
          tab_filter="${1#*=}"
          ;;
        --json)
          json_mode=1
          ;;
        -h|--help)
          usage
          exit 0
          ;;
        *)
          fail "unknown option for list: $1"
          ;;
      esac
      shift || true
    done

    require_socket "$socket_path"

    REPO_ROOT="$ROOT_DIR" \
    IT2R_SOCKET="$socket_path" \
    IT2R_TAB_FILTER="$tab_filter" \
    IT2R_JSON="$json_mode" \
    python3 - <<'PY'
import json
import os
import sys
from pathlib import Path

repo_root = Path(os.environ["REPO_ROOT"])
socket_path = os.environ["IT2R_SOCKET"]
tab_filter = os.environ.get("IT2R_TAB_FILTER", "").strip().lower()
json_mode = os.environ.get("IT2R_JSON") == "1"
sys.path.insert(0, str(repo_root / "extensions"))

from python_sdk.iterm2 import list_iterm2_targets  # noqa: E402

try:
    targets = list_iterm2_targets(socket_path=socket_path, connect_timeout=2.0)
except Exception as err:  # noqa: BLE001
    print(f"error: failed to list iTerm2 panes: {err}", file=sys.stderr)
    raise SystemExit(1)

if tab_filter:
    def _string_field(value):
        if value is None:
            return ""
        return str(value)

    def _match_tab(item):
        tab_index = _string_field(item.get("tab_index"))
        tab_id = _string_field(item.get("tab_id"))
        tab_title = str(item.get("tab_title") or item.get("title") or "")
        if tab_filter == tab_index.lower():
            return True
        if tab_filter == tab_id.lower():
            return True
        return tab_filter in tab_title.lower()

    targets = [item for item in targets if _match_tab(item)]

if json_mode:
    print(json.dumps({"targets": targets}, ensure_ascii=False, indent=2))
    raise SystemExit(0)

if not targets:
    print("No iTerm2 panes found.")
    raise SystemExit(0)

print("PANE_ID\tSIZE\tWIN\tTAB\tTITLE")
def _string_field(value):
    if value is None:
        return ""
    return str(value)

for item in targets:
    pane_id = str(item.get("id") or item.get("session_id") or item.get("target") or "")
    rows = int(item.get("rows") or 0)
    cols = int(item.get("cols") or 0)
    size = f"{cols}x{rows}" if rows > 0 and cols > 0 else "-"
    win_idx = _string_field(item.get("window_index"))
    tab_idx = _string_field(item.get("tab_index"))
    tab_title = str(item.get("tab_title") or item.get("title") or "")
    window_title = str(item.get("window_title") or "")
    win = f"{win_idx}:{window_title}" if window_title else (win_idx or "-")
    tab = f"{tab_idx}:{tab_title}" if tab_title else (tab_idx or "-")
    title = str(
        item.get("title")
        or item.get("name")
        or tab_title
        or window_title
        or ""
    )
    print(f"{pane_id}\t{size}\t{win}\t{tab}\t{title}")
PY
    ;;

  share)
    hub_url="$DEFAULT_HUB_URL"
    socket_path="$DEFAULT_SOCKET"
    manifest_path="$DEFAULT_MANIFEST"
    target=""
    while [[ $# -gt 0 ]]; do
      case "$1" in
        -hub|--hub)
          shift
          [[ $# -gt 0 ]] || fail "$1 requires a value"
          hub_url="$1"
          ;;
        -hub=*|--hub=*)
          hub_url="${1#*=}"
          ;;
        --socket)
          shift
          [[ $# -gt 0 ]] || fail "--socket requires a value"
          socket_path="$1"
          ;;
        --socket=*)
          socket_path="${1#*=}"
          ;;
        --manifest)
          shift
          [[ $# -gt 0 ]] || fail "--manifest requires a value"
          manifest_path="$1"
          ;;
        --manifest=*)
          manifest_path="${1#*=}"
          ;;
        -h|--help)
          usage
          exit 0
          ;;
        -*)
          fail "unknown option for share: $1"
          ;;
        *)
          if [[ -n "$target" ]]; then
            fail "share accepts exactly one target"
          fi
          target="$1"
          ;;
      esac
      shift || true
    done

    [[ -n "$target" ]] || fail "share requires a pane id or iterm2://pane/<id>"
    require_socket "$socket_path"
    target_uri="$(normalize_target "$target")"
    ext_launcher="$(resolve_ext_launcher)"

    TERM_RELAY_AUTO_TMUX=0 \
    TERM_RELAY_ITERM2_BRIDGE_SOCKET="$socket_path" \
    exec "$ext_launcher" \
      --hub "$hub_url" \
      -ext-manifest "$manifest_path" \
      "$target_uri"
    ;;

  -h|--help|help)
    usage
    ;;

  *)
    fail "unknown command: $cmd"
    ;;
esac
