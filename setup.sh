#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="${SCRIPT_DIR}"

PYTHON_BIN="${PYTHON_BIN:-python3}"
VENV_DIR="${VENV_DIR:-${REPO_ROOT}/.venv}"
SKIP_INIT=0
OVERWRITE_INIT=0

log() {
  printf '[omni-setup] %s\n' "$*"
}

warn() {
  printf '[omni-setup] WARNING: %s\n' "$*" >&2
}

die() {
  printf '[omni-setup] ERROR: %s\n' "$*" >&2
  exit 1
}

usage() {
  cat <<'EOF'
Usage: ./setup.sh [options]

Bootstraps this omni repository for local development/use:
- creates (or reuses) a Python virtual environment
- installs omni in editable mode
- initializes ~/.omni defaults via `omni init`

Options:
  --python <bin>       Python binary to use (default: python3 or $PYTHON_BIN)
  --venv-dir <path>    Virtual env directory (default: ./.venv or $VENV_DIR)
  --skip-init          Skip `omni init`
  --overwrite-init     Run `omni init --overwrite`
  -h, --help           Show this help

Examples:
  ./setup.sh
  ./setup.sh --python python3.12
  ./setup.sh --venv-dir /tmp/omni-venv --overwrite-init
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --python)
      [[ $# -ge 2 ]] || die "--python requires a value"
      PYTHON_BIN="$2"
      shift 2
      ;;
    --venv-dir)
      [[ $# -ge 2 ]] || die "--venv-dir requires a value"
      VENV_DIR="$2"
      shift 2
      ;;
    --skip-init)
      SKIP_INIT=1
      shift
      ;;
    --overwrite-init)
      OVERWRITE_INIT=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      die "Unknown argument: $1"
      ;;
  esac
done

if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  die "Python binary not found: $PYTHON_BIN"
fi

if [[ ! -d "$VENV_DIR" ]]; then
  log "Creating virtual environment: $VENV_DIR"
  "$PYTHON_BIN" -m venv "$VENV_DIR"
else
  log "Using existing virtual environment: $VENV_DIR"
fi

PYTHON_EXE="$VENV_DIR/bin/python"
OMNI_EXE="$VENV_DIR/bin/omni"

[[ -x "$PYTHON_EXE" ]] || die "Python executable not found in venv: $PYTHON_EXE"

log "Upgrading pip/setuptools/wheel"
"$PYTHON_EXE" -m pip install --upgrade pip setuptools wheel

log "Installing omni in editable mode"
"$PYTHON_EXE" -m pip install -e "$REPO_ROOT"

if [[ "$SKIP_INIT" -eq 0 ]]; then
  if [[ "$OVERWRITE_INIT" -eq 1 ]]; then
    log "Bootstrapping ~/.omni with overwrite"
    "$PYTHON_EXE" -m omnitool init --overwrite
  else
    log "Bootstrapping ~/.omni"
    "$PYTHON_EXE" -m omnitool init
  fi
else
  log "Skipping omni init as requested"
fi

if ! command -v fzf >/dev/null 2>&1; then
  warn "fzf is not installed. omni fzf and omni ai pick need fzf in PATH."
fi

log "Setup complete"
printf '\nNext steps:\n'
printf '1) Activate venv: source "%s/bin/activate"\n' "$VENV_DIR"
printf '2) Test CLI: "%s" --help\n' "$OMNI_EXE"
printf '3) Set secrets only (examples):\n'
printf '   export GEMINI_API_KEY="..."\n'
printf '   export ANTHROPIC_API_KEY="..."\n'
printf '   export AWS_PROFILE="..." AWS_REGION="..."\n'
