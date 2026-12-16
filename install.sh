#!/usr/bin/env bash
# Install the vfetch command as a ~/.local/bin/vfetch symlink (gita-style).
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
SOURCE="$SCRIPT_DIR/vfetch"
BIN_DIR="${VFETCH_BIN_DIR:-${XDG_BIN_HOME:-$HOME/.local/bin}}"
LINK="$BIN_DIR/vfetch"
VENV_DIR="$SCRIPT_DIR/.venv"
REQUIREMENTS="$SCRIPT_DIR/requirements.txt"

usage() {
  cat <<EOF
Usage: $0 [--force] [--no-deps]

Installs vfetch as a symlink: $LINK -> $SOURCE

Options:
  --force     Replace existing $LINK if it points elsewhere
  --no-deps   Skip Python venv/dependency installation
  -h, --help  Show this help

Environment:
  VFETCH_BIN_DIR   Override install directory (default: ~/.local/bin)
  VFETCH_PYTHON    Python executable to use for dependency install
EOF
}

FORCE=0
INSTALL_DEPS=1
for arg in "$@"; do
  case "$arg" in
    --force) FORCE=1 ;;
    --no-deps) INSTALL_DEPS=0 ;;
    -h|--help) usage; exit 0 ;;
    *)
      echo "Error: unknown option: $arg" >&2
      usage >&2
      exit 2
      ;;
  esac
done

if [[ ! -f "$SOURCE" ]]; then
  echo "Error: cannot find vfetch launcher at: $SOURCE" >&2
  exit 1
fi

chmod +x "$SOURCE"

install_deps() {
  local py="${VFETCH_PYTHON:-python3}"
  if ! command -v "$py" >/dev/null 2>&1; then
    echo "Error: Python not found ($py). Install Python 3.11+ first." >&2
    exit 1
  fi

  if [[ ! -x "$VENV_DIR/bin/python" ]]; then
    echo "Creating virtual environment: $VENV_DIR"
    "$py" -m venv "$VENV_DIR"
  fi

  echo "Installing Python dependencies..."
  "$VENV_DIR/bin/pip" install --upgrade pip >/dev/null
  "$VENV_DIR/bin/pip" install -r "$REQUIREMENTS"
}

if [[ "$INSTALL_DEPS" -eq 1 ]]; then
  install_deps
else
  echo "Skipping dependency installation (--no-deps)."
fi

mkdir -p "$BIN_DIR"

if [[ -e "$LINK" || -L "$LINK" ]]; then
  current="$(readlink -f "$LINK" 2>/dev/null || true)"
  if [[ "$current" == "$SOURCE" ]]; then
    echo "vfetch is already installed: $LINK -> $SOURCE"
  else
    if [[ "$FORCE" -ne 1 ]]; then
      echo "Error: $LINK already exists ($current)." >&2
      echo "Use '$0 --force' to replace it." >&2
      exit 1
    fi
    rm -f "$LINK"
    ln -s "$SOURCE" "$LINK"
    echo "vfetch link replaced: $LINK -> $SOURCE"
  fi
else
  ln -s "$SOURCE" "$LINK"
  echo "Done: $LINK -> $SOURCE"
fi

echo "You can now run: vfetch --help"
echo "Example: vfetch \"https://www.youtube.com/watch?v=...\""

case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *)
    echo "Warning: $BIN_DIR is not on your PATH." >&2
    echo "Add this to your shell startup file:" >&2
    echo "  export PATH=\"$BIN_DIR:\$PATH\"" >&2
    ;;
esac

if ! command -v ffmpeg >/dev/null 2>&1; then
  echo "Note: ffmpeg not found. Install it for merges/embedding (Arch: sudo pacman -S ffmpeg)." >&2
fi
