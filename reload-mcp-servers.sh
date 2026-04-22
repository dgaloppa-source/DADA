#!/usr/bin/env bash
set -euo pipefail

# reload-mcp-servers.sh
# Reads MCP server definitions from Claude Code settings, kills any running
# instances, and restarts them in the background.
#
# Usage: reload-mcp-servers.sh [--dry-run] [--settings PATH]

# ── helpers ───────────────────────────────────────────────────────────────────

info()  { printf '\033[1;34minfo\033[0m  %s\n' "$*"; }
ok()    { printf '\033[1;32m ok \033[0m  %s\n' "$*"; }
warn()  { printf '\033[1;33mwarn\033[0m  %s\n' "$*" >&2; }
fatal() { printf '\033[1;31mfail\033[0m  %s\n' "$*" >&2; exit 1; }

# ── argument parsing ──────────────────────────────────────────────────────────

DRY_RUN=false
CUSTOM_SETTINGS=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run)      DRY_RUN=true;         shift ;;
    --settings)     CUSTOM_SETTINGS="$2"; shift 2 ;;
    -h|--help)
      printf 'Usage: %s [--dry-run] [--settings PATH]\n' "$(basename "$0")"
      printf '\nOptions:\n'
      printf '  --dry-run          Show what would be done without making changes\n'
      printf '  --settings PATH    Path to a Claude Code settings.json file\n'
      exit 0
      ;;
    *) fatal "Unknown argument: $1" ;;
  esac
done

# ── JSON helpers ──────────────────────────────────────────────────────────────

# json_keys <file> <jq-path>  — print one key per line
# Falls back to python3 if jq is unavailable.
if command -v jq >/dev/null 2>&1; then
  json_keys() {
    local file="$1" path="$2"
    jq -r "${path} | keys[]? // empty" "$file" 2>/dev/null
  }
  json_get() {
    local file="$1" path="$2"
    jq -r "${path} // empty" "$file" 2>/dev/null
  }
  json_array() {
    local file="$1" path="$2"
    jq -r "${path}[]? // empty" "$file" 2>/dev/null
  }
elif command -v python3 >/dev/null 2>&1; then
  json_keys() {
    local file="$1" path="$2"
    # Convert a simple jq-style path like .mcpServers to Python key access
    python3 - "$file" "$path" <<'EOF'
import sys, json, re
data = json.load(open(sys.argv[1]))
path = sys.argv[2]
keys = re.findall(r'\.(\w+)', path)
for k in keys:
    data = data.get(k, {})
if isinstance(data, dict):
    print('\n'.join(data.keys()))
EOF
  }
  json_get() {
    local file="$1" path="$2"
    python3 - "$file" "$path" <<'EOF'
import sys, json, re
data = json.load(open(sys.argv[1]))
path_parts = [p for p in sys.argv[2].lstrip('.').split('.') if p]
for k in path_parts:
    if isinstance(data, dict):
        data = data.get(k)
    else:
        data = None
        break
if data is not None:
    print(data)
EOF
  }
  json_array() {
    local file="$1" path="$2"
    python3 - "$file" "$path" <<'EOF'
import sys, json, re
data = json.load(open(sys.argv[1]))
path_parts = [p for p in sys.argv[2].lstrip('.').split('.') if p]
for k in path_parts:
    if isinstance(data, dict):
        data = data.get(k)
    else:
        data = None
        break
if isinstance(data, list):
    for item in data:
        print(item)
EOF
  }
else
  fatal "Neither jq nor python3 found. Install one to parse settings."
fi

# ── settings discovery ────────────────────────────────────────────────────────

find_settings_files() {
  local files=()

  if [[ -n "$CUSTOM_SETTINGS" ]]; then
    [[ -f "$CUSTOM_SETTINGS" ]] || fatal "Settings file not found: $CUSTOM_SETTINGS"
    files=("$CUSTOM_SETTINGS")
  else
    local candidates=(
      "${HOME}/.claude/settings.json"
      ".claude/settings.json"
    )
    for f in "${candidates[@]}"; do
      [[ -f "$f" ]] && files+=("$f")
    done
  fi

  if [[ ${#files[@]} -eq 0 ]]; then
    fatal "No Claude Code settings.json found. Searched:
  ~/.claude/settings.json
  .claude/settings.json
Use --settings to specify a path."
  fi

  printf '%s\n' "${files[@]}"
}

# ── process management ────────────────────────────────────────────────────────

kill_process_by_cmd() {
  local cmd="$1"
  local pids
  # Match the command basename to avoid killing unrelated processes
  pids=$(pgrep -f "$(basename "$cmd")" 2>/dev/null || true)
  if [[ -n "$pids" ]]; then
    if $DRY_RUN; then
      info "[dry-run] Would kill PIDs $pids (cmd: $cmd)"
    else
      # shellcheck disable=SC2086
      kill $pids 2>/dev/null || true
      info "Killed process(es) $pids for: $cmd"
    fi
  fi
}

start_server() {
  local name="$1" cmd="$2"
  shift 2
  local args=("$@")

  if $DRY_RUN; then
    info "[dry-run] Would start server '${name}': ${cmd} ${args[*]:-}"
    return
  fi

  info "Starting server '${name}': ${cmd} ${args[*]:-}"
  # Start in background, detached from this shell's process group
  nohup "$cmd" "${args[@]}" </dev/null >"/tmp/mcp-${name}.log" 2>&1 &
  ok "Server '${name}' started (PID $!). Log: /tmp/mcp-${name}.log"
}

# ── main ──────────────────────────────────────────────────────────────────────

reload_servers_from_file() {
  local settings_file="$1"
  info "Reading MCP servers from: $settings_file"

  local server_names
  server_names=$(json_keys "$settings_file" ".mcpServers") || true

  if [[ -z "$server_names" ]]; then
    warn "No mcpServers found in $settings_file"
    return
  fi

  local count=0
  while IFS= read -r name; do
    [[ -z "$name" ]] && continue

    local cmd args_json
    cmd=$(json_get "$settings_file" ".mcpServers.${name}.command") || true

    if [[ -z "$cmd" ]]; then
      warn "Skipping '${name}': missing 'command' field"
      continue
    fi

    # Collect args array into a bash array
    local args=()
    while IFS= read -r arg; do
      [[ -n "$arg" ]] && args+=("$arg")
    done < <(json_array "$settings_file" ".mcpServers.${name}.args")

    # Apply any env vars declared in the server config
    local env_keys
    env_keys=$(json_keys "$settings_file" ".mcpServers.${name}.env") || true
    while IFS= read -r key; do
      [[ -z "$key" ]] && continue
      local val
      val=$(json_get "$settings_file" ".mcpServers.${name}.env.${key}") || true
      [[ -n "$val" ]] && export "${key}=${val}"
    done <<< "$env_keys"

    kill_process_by_cmd "$cmd"
    start_server "$name" "$cmd" "${args[@]}"
    (( count++ )) || true
  done <<< "$server_names"

  if [[ $count -eq 0 ]]; then
    warn "No valid MCP server entries processed in $settings_file"
  else
    ok "Reloaded $count server(s) from $settings_file"
  fi
}

main() {
  $DRY_RUN && info "Dry-run mode enabled — no processes will be changed"

  local total=0
  while IFS= read -r settings_file; do
    reload_servers_from_file "$settings_file"
    (( total++ )) || true
  done < <(find_settings_files)

  ok "Done. Processed $total settings file(s)."
}

main
