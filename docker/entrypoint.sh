#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Kenn
set -euo pipefail

DATA_DIR="${CRIMSON_DATA_ROOT:-/data}"
APP_DIR="/opt/crimson"

mkdir -p "${DATA_DIR}/plugins" "${DATA_DIR}/world"
cd "${DATA_DIR}"

# Link immutable compiled protocol/worldgen/bedrock data tables into working dir
ln -sfn "${APP_DIR}/data" "${DATA_DIR}/data"

# Install built-in native plugins (Crimson ignores any legacy .jar plugins)
cp -f "${APP_DIR}/plugins/crimson_bedrock.so" "${DATA_DIR}/plugins/crimson_bedrock.so"

# Copy repo-held config assets (e.g. server-icon.png) from read-only /config if mounted
if [ -d /config ]; then
    if [ -f /config/server-icon.png ]; then
        cp -f /config/server-icon.png "${DATA_DIR}/server-icon.png"
    fi
    if [ -f /config/crimson-bedrock.toml ]; then
        cp -f /config/crimson-bedrock.toml "${DATA_DIR}/plugins/crimson-bedrock.toml"
    fi
fi

# Normalize boolean env helper
norm_bool() {
    case "$(printf '%s' "${1:-}" | tr '[:upper:]' '[:lower:]')" in
        true|1|yes|on) printf 'true' ;;
        *) printf 'false' ;;
    esac
}

PORT="${SERVER_PORT:-25565}"
ONLINE="$(norm_bool "${ONLINE_MODE:-true}")"
SECURE="$(norm_bool "${ENFORCE_SECURE_PROFILE:-false}")"
GAMEMODE="${MODE:-survival}"
DIFF="${DIFFICULTY:-normal}"
MAXP="${MAX_PLAYERS:-20}"
VD="${VIEW_DISTANCE:-10}"
SD="${SIMULATION_DISTANCE:-8}"
MOTD_VAL="${MOTD:-A Crimson Minecraft Server}"
LTYPE="${LEVEL_TYPE:-default}"
LSEED="${LEVEL_SEED:-}"
PROM_PORT="${PROMETHEUS_PORT:-0}"

# Write authoritative server.properties from environment
cat > "${DATA_DIR}/server.properties" <<PROPS
server-port=${PORT}
online-mode=${ONLINE}
enforce-secure-profile=${SECURE}
gamemode=${GAMEMODE}
difficulty=${DIFF}
max-players=${MAXP}
view-distance=${VD}
simulation-distance=${SD}
motd=${MOTD_VAL}
level-name=world
level-type=${LTYPE}
level-seed=${LSEED}
prometheus-port=${PROM_PORT}
PROPS

# Populate ops.json from OPS env var (comma/space separated usernames) if not already written
if [ -n "${OPS:-}" ] && [ ! -s "${DATA_DIR}/ops.json" ]; then
    python3_or_curl_ops() {
        local first=1
        printf '[' > "${DATA_DIR}/ops.json"
        for op_name in $(printf '%s' "${OPS}" | tr ',;' '  '); do
            [ -z "${op_name}" ] && continue
            local raw_id=""
            raw_id="$(curl -fsS --max-time 5 "https://api.mojang.com/users/profiles/minecraft/${op_name}" 2>/dev/null | sed -n 's/.*"id"[[:space:]]*:[[:space:]]*"\([0-9a-fA-F]\{32\}\)".*/\1/p' | head -n 1 || true)"
            local uuid_fmt="00000000-0000-0000-0000-000000000000"
            if [ "${#raw_id}" -eq 32 ]; then
                uuid_fmt="${raw_id:0:8}-${raw_id:8:4}-${raw_id:12:4}-${raw_id:16:4}-${raw_id:20:12}"
            fi
            [ "${first}" -eq 0 ] && printf ',' >> "${DATA_DIR}/ops.json"
            printf '{"uuid":"%s","name":"%s","level":4,"bypassesPlayerLimit":true}' "${uuid_fmt}" "${op_name}" >> "${DATA_DIR}/ops.json"
            first=0
        done
        printf ']\n' >> "${DATA_DIR}/ops.json"
    }
    python3_or_curl_ops
fi

# Configure native crimson-bedrock plugin from environment
export BEDROCK_PORT="${BEDROCK_PORT:-19132}"
export BEDROCK_WEBRTC_PORT="${BEDROCK_WEBRTC_PORT:-19133}"
export BEDROCK_ONLINE_AUTH="$(norm_bool "${BEDROCK_ONLINE_AUTH:-${ONLINE}}")"
export BEDROCK_MOTD="${BEDROCK_MOTD:-${SERVER_NAME:-kenn minecraft}}"
export BEDROCK_SUB_MOTD="${BEDROCK_SUB_MOTD:-Java + Bedrock}"
export BEDROCK_ADVERTISE_HOST="${BEDROCK_ADVERTISE_HOST:-${CFG_MINECRAFT_HOST:-0.0.0.0}}"
export BEDROCK_DATA_DIR="${APP_DIR}/data/bedrock"

exec "${APP_DIR}/crimson" --port "${PORT}"
