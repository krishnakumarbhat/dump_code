#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONFIG="$SCRIPT_DIR/hpcc_runtime_5009.env"
[[ -f "$CONFIG" ]] || CONFIG="$SCRIPT_DIR/hpcc_runtime.env"
[[ -f "$CONFIG" ]] || CONFIG="$SCRIPT_DIR/hpcc_runtime_5009.env.example"
export HPCC_RUNTIME_CONFIG="${HPCC_RUNTIME_CONFIG:-$CONFIG}"
export HPCC_LOG_DIR="${HPCC_LOG_DIR:-$SCRIPT_DIR/logs_5009}"
export HPCC_BUNDLE_ROOT="$SCRIPT_DIR"
export HPCC_5009_GUARD=1
exec bash "$SCRIPT_DIR/run_hpcc.sh" "$@"
