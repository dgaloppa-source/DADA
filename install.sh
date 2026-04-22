#!/usr/bin/env bash
set -euo pipefail

# DADA Install Script
# Usage: curl -fsSL https://raw.githubusercontent.com/dgaloppa-source/dada/main/install.sh | bash

REPO="dgaloppa-source/dada"
INSTALL_DIR="${DADA_INSTALL_DIR:-$HOME/.local/bin}"
APP_NAME="dada"
RELOAD_SCRIPT_NAME="reload-mcp-servers"
RELOAD_SCRIPT_URL="https://raw.githubusercontent.com/${REPO}/main/reload-mcp-servers.sh"

# ── helpers ──────────────────────────────────────────────────────────────────

info()  { printf '\033[1;34minfo\033[0m  %s\n' "$*"; }
ok()    { printf '\033[1;32m ok \033[0m  %s\n' "$*"; }
warn()  { printf '\033[1;33mwarn\033[0m  %s\n' "$*" >&2; }
fatal() { printf '\033[1;31mfail\033[0m  %s\n' "$*" >&2; exit 1; }

require() {
  command -v "$1" >/dev/null 2>&1 || fatal "Required command not found: $1"
}

# ── platform detection ────────────────────────────────────────────────────────

detect_platform() {
  local os arch
  os="$(uname -s)"
  arch="$(uname -m)"

  case "$os" in
    Linux)  OS="linux"   ;;
    Darwin) OS="darwin"  ;;
    *)      fatal "Unsupported OS: $os" ;;
  esac

  case "$arch" in
    x86_64 | amd64)  ARCH="x86_64"  ;;
    arm64  | aarch64) ARCH="arm64"   ;;
    *)                fatal "Unsupported architecture: $arch" ;;
  esac
}

# ── fetch latest release tag ──────────────────────────────────────────────────

latest_version() {
  require curl
  curl -fsSL "https://api.github.com/repos/${REPO}/releases/latest" \
    | grep '"tag_name"' \
    | sed -E 's/.*"tag_name": *"([^"]+)".*/\1/'
}

# ── download & install ────────────────────────────────────────────────────────

install_binary() {
  local version="$1"
  local url="https://github.com/${REPO}/releases/download/${version}/${APP_NAME}-${OS}-${ARCH}"
  local tmp
  tmp="$(mktemp)"

  info "Downloading ${APP_NAME} ${version} (${OS}/${ARCH})…"
  curl -fsSL "$url" -o "$tmp" || fatal "Download failed: $url"
  chmod +x "$tmp"

  mkdir -p "$INSTALL_DIR"
  mv "$tmp" "${INSTALL_DIR}/${APP_NAME}"
  ok "Installed to ${INSTALL_DIR}/${APP_NAME}"
}

# ── helper scripts ───────────────────────────────────────────────────────────

install_helpers() {
  info "Downloading ${RELOAD_SCRIPT_NAME}…"
  local tmp
  tmp="$(mktemp)"
  curl -fsSL "$RELOAD_SCRIPT_URL" -o "$tmp" || {
    warn "Could not download ${RELOAD_SCRIPT_NAME}. Skipping."
    rm -f "$tmp"
    return
  }
  chmod +x "$tmp"
  mv "$tmp" "${INSTALL_DIR}/${RELOAD_SCRIPT_NAME}"
  ok "Installed to ${INSTALL_DIR}/${RELOAD_SCRIPT_NAME}"
}

# ── PATH reminder ─────────────────────────────────────────────────────────────

check_path() {
  case ":$PATH:" in
    *":${INSTALL_DIR}:"*) ;;
    *)
      warn "${INSTALL_DIR} is not in your PATH."
      warn "Add the following line to your shell profile (~/.bashrc, ~/.zshrc, etc.):"
      warn "  export PATH=\"\$PATH:${INSTALL_DIR}\""
      ;;
  esac
}

# ── main ──────────────────────────────────────────────────────────────────────

main() {
  detect_platform

  local version="${DADA_VERSION:-}"
  if [[ -z "$version" ]]; then
    info "Fetching latest release…"
    version="$(latest_version)"
    [[ -n "$version" ]] || fatal "Could not determine latest version. Set DADA_VERSION to install a specific release."
  fi

  install_binary "$version"
  install_helpers
  check_path
  ok "Installation complete. Run '${APP_NAME} --help' to get started."
  ok "MCP server reload available: ${RELOAD_SCRIPT_NAME} --help"
}

main "$@"
