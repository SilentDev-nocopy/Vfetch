#!/usr/bin/env bash
# Remove vfetch symlinks installed by install.sh.
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
SOURCE="$SCRIPT_DIR/vfetch"
COMPLETION_SOURCE="$SCRIPT_DIR/completions/vfetch.bash"
BIN_DIR="${VFETCH_BIN_DIR:-${XDG_BIN_HOME:-$HOME/.local/bin}}"
LINK="$BIN_DIR/vfetch"
COMPLETION_DIR="${VFETCH_COMPLETION_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/bash-completion/completions}"
COMPLETION_LINK="$COMPLETION_DIR/vfetch"

usage() {
  cat <<EOF
Usage: $0 [--force]

Removes vfetch symlinks created by install.sh:
  - $LINK
  - $COMPLETION_LINK

Options:
  --force     Remove symlinks even if they point somewhere else
  -h, --help  Show this help

Environment:
  VFETCH_BIN_DIR         Override install directory (default: ~/.local/bin)
  VFETCH_COMPLETION_DIR  Override bash completion directory
EOF
}

FORCE=0
for arg in "$@"; do
  case "$arg" in
    --force) FORCE=1 ;;
    -h|--help) usage; exit 0 ;;
    *)
      echo "Error: unknown option: $arg" >&2
      usage >&2
      exit 2
      ;;
  esac
done

remove_link() {
  local link="$1"
  local expected="$2"
  local label="$3"

  if [[ ! -e "$link" && ! -L "$link" ]]; then
    echo "$label is not installed: $link"
    return 0
  fi

  local current=""
  current="$(readlink -f "$link" 2>/dev/null || true)"

  if [[ "$current" == "$expected" ]]; then
    rm -f "$link"
    echo "Removed $label: $link"
    return 0
  fi

  if [[ "$FORCE" -eq 1 ]]; then
    if [[ -L "$link" ]]; then
      rm -f "$link"
      echo "Removed $label (forced): $link"
    else
      echo "Error: $link exists but is not a symlink; refusing to remove." >&2
      return 1
    fi
    return 0
  fi

  echo "Warning: $link points to '$current' (expected '$expected'); not removing. Use --force to remove." >&2
  return 0
}

remove_link "$LINK" "$SOURCE" "vfetch command"
remove_link "$COMPLETION_LINK" "$COMPLETION_SOURCE" "bash completion"

echo "Done."
