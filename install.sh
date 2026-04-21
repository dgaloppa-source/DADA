#!/usr/bin/env bash
set -euo pipefail

# DADA Install Script
# Usage: curl -fsSL https://raw.githubusercontent.com/dgaloppa-source/dada/main/install.sh | bash

REPO="dgaloppa-source/dada"
INSTALL_DIR="${DADA_INSTALL_DIR:-$HOME/.local/bin}"
APP_NAME="dada"
CONFIG_DIR="${DADA_CONFIG_DIR:-$HOME/.config/dada}"
CREDS_FILE="$CONFIG_DIR/github-app.env"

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

# ── GitHub App authentication ─────────────────────────────────────────────────

b64url() {
  openssl base64 -A | tr '+/' '-_' | tr -d '='
}

generate_jwt() {
  local app_id="$1" key_file="$2"
  local now exp header payload sig
  now=$(date +%s)
  exp=$((now + 540))
  header=$(printf '{"alg":"RS256","typ":"JWT"}' | b64url)
  payload=$(printf '{"iat":%d,"exp":%d,"iss":"%s"}' "$now" "$exp" "$app_id" | b64url)
  sig=$(printf '%s.%s' "$header" "$payload" \
    | openssl dgst -sha256 -sign "$key_file" 2>/dev/null \
    | b64url)
  printf '%s.%s.%s' "$header" "$payload" "$sig"
}

load_github_app_token() {
  # Returns an installation access token if GitHub App credentials are configured.
  [[ -f "$CREDS_FILE" ]] || return 0
  # shellcheck source=/dev/null
  source "$CREDS_FILE"
  [[ -n "${DADA_APP_ID:-}" && -n "${DADA_INSTALLATION_ID:-}" && -f "${DADA_PRIVATE_KEY_FILE:-}" ]] || return 0

  info "Using GitHub App authentication…"
  local jwt
  jwt=$(generate_jwt "$DADA_APP_ID" "$DADA_PRIVATE_KEY_FILE") || { warn "JWT generation failed — falling back to unauthenticated."; return 0; }

  GITHUB_TOKEN=$(curl -fsSL \
    -X POST \
    -H "Authorization: Bearer $jwt" \
    -H "Accept: application/vnd.github+json" \
    -H "X-GitHub-Api-Version: 2022-11-28" \
    "https://api.github.com/app/installations/${DADA_INSTALLATION_ID}/access_tokens" \
    | grep '"token"' \
    | sed -E 's/.*"token": *"([^"]+)".*/\1/') || { warn "Could not obtain installation token — falling back to unauthenticated."; return 0; }

  export GITHUB_TOKEN
}

auth_header() {
  [[ -n "${GITHUB_TOKEN:-}" ]] && printf -- '-H "Authorization: Bearer %s"' "$GITHUB_TOKEN" || true
}

# ── fetch latest release tag ──────────────────────────────────────────────────

latest_version() {
  require curl
  local auth=()
  [[ -n "${GITHUB_TOKEN:-}" ]] && auth=(-H "Authorization: Bearer $GITHUB_TOKEN")
  curl -fsSL "${auth[@]}" "https://api.github.com/repos/${REPO}/releases/latest" \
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
  local auth=()
  [[ -n "${GITHUB_TOKEN:-}" ]] && auth=(-H "Authorization: Bearer $GITHUB_TOKEN")
  curl -fsSL "${auth[@]}" "$url" -o "$tmp" || fatal "Download failed: $url"
  chmod +x "$tmp"

  mkdir -p "$INSTALL_DIR"
  mv "$tmp" "${INSTALL_DIR}/${APP_NAME}"
  ok "Installed to ${INSTALL_DIR}/${APP_NAME}"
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
  load_github_app_token

  local version="${DADA_VERSION:-}"
  if [[ -z "$version" ]]; then
    info "Fetching latest release…"
    version="$(latest_version)"
    [[ -n "$version" ]] || fatal "Could not determine latest version. Set DADA_VERSION to install a specific release."
  fi

  install_binary "$version"
  check_path
  ok "Installation complete. Run '${APP_NAME} --help' to get started."
}

main "$@"
