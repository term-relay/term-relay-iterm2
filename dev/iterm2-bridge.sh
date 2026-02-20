#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SOCKET_PATH="${TERM_RELAY_ITERM2_BRIDGE_SOCKET:-/tmp/term-relay-iterm2.sock}"
IT2RUN_BIN="${IT2RUN_BIN:-}"

usage() {
  cat <<'EOF'
Usage:
  dev/iterm2-bridge.sh [--socket PATH]

Starts iTerm2 bridge service via iTerm2 Python runtime (it2run).

Examples:
  dev/iterm2-bridge.sh
  dev/iterm2-bridge.sh --socket /tmp/term-relay-iterm2.sock
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --socket)
      shift
      [[ $# -gt 0 ]] || { echo "error: --socket requires a value" >&2; exit 1; }
      SOCKET_PATH="$1"
      ;;
    --socket=*)
      SOCKET_PATH="${1#*=}"
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "error: unknown option: $1" >&2
      usage
      exit 1
      ;;
  esac
  shift || true
done

resolve_it2run() {
  if [[ -n "$IT2RUN_BIN" ]]; then
    if [[ -x "$IT2RUN_BIN" ]]; then
      printf "%s" "$IT2RUN_BIN"
      return 0
    fi
    echo "error: IT2RUN_BIN is set but not executable: $IT2RUN_BIN" >&2
    exit 1
  fi

  if command -v it2run >/dev/null 2>&1; then
    command -v it2run
    return 0
  fi

  local candidates=(
    "/Applications/iTerm.app/Contents/Resources/it2run"
    "$HOME/Applications/iTerm.app/Contents/Resources/it2run"
  )
  local candidate
  for candidate in "${candidates[@]}"; do
    if [[ -x "$candidate" ]]; then
      printf "%s" "$candidate"
      return 0
    fi
  done

  cat >&2 <<'EOF'
error: it2run not found.
hint:
  1) open iTerm2 -> Settings -> General -> Magic -> Enable Python API
  2) install iTerm2 Python runtime if prompted
  3) or run with explicit binary:
     IT2RUN_BIN=/Applications/iTerm.app/Contents/Resources/it2run dev/iterm2-bridge.sh
EOF
  exit 1
}

IT2RUN_BIN="$(resolve_it2run)"
exec "$IT2RUN_BIN" "$ROOT_DIR/dev/iterm2-bridge.py" --socket "$SOCKET_PATH"
