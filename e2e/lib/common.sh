#!/usr/bin/env bash
# common.sh — shared config + assertion helpers for the OC e2e harness.
# Sourced by run.sh and every cases/*.sh file. Zone-0 only (no model spend here).
set -uo pipefail

# ── Repo / paths ────────────────────────────────────────────────────────────
E2E_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO_DIR="$(cd "$E2E_DIR/.." && pwd)"
export E2E_DIR REPO_DIR

# ── Endpoints (override via env) ──────────────────────────────────────────────
OC_TS_IP="${OC_TS_IP:-127.0.0.1}"
# OC App 单一 facade。旧 :8930 兼容别名已退役——两个 persona 现共用
# 同一个 :8932/mcp 面;隔离在数据侧(principal token 决定归属/可见性),不在端点侧。
EP_ORCH="${OC_E2E_EP_ORCH:-http://${OC_TS_IP}:8932/mcp}"   # founder / orchestrator persona
EP_THIN="${OC_E2E_EP_THIN:-http://${OC_TS_IP}:8932/mcp}"   # thin / worker persona
WEBUI_LOCAL="${OC_E2E_WEBUI_LOCAL:-http://127.0.0.1:8787}"
# webui 已下公网(安全分区,2026-06-15)→ 改走 tailscale serve 私域(设备需在 core tailnet + ACL grant tcp:9443)。
# Windows a-browser 那台是 core 成员,能访;旧 https://enjoyapier.cloud 已失效。
WEBUI_PUBLIC="${OC_E2E_WEBUI_PUBLIC:-https://vm-0-13-ubuntu.tailc5ed2d.ts.net:9443}"
# ── Auth ──────────────────────────────────────────────────────────────────────
# The facade fails closed (EnvironmentTokenVerifier). mcp_call.py sends
# `Authorization: Bearer $OC_APP_TOKEN`. Default it to the harness token OC_E2E_TOKEN
# (run.sh supplies one; operators can also export OC_E2E_TOKEN=<founder token>).
OC_APP_TOKEN="${OC_APP_TOKEN:-${OC_E2E_TOKEN:-}}"
export OC_TS_IP EP_ORCH EP_THIN WEBUI_LOCAL WEBUI_PUBLIC OC_APP_TOKEN

# ── Demo project ──────────────────────────────────────────────────────────────
BOARD="${OC_E2E_BOARD:-oc-e2e-demo}"
PROJECT="${OC_E2E_PROJECT:-oc-e2e-demo}"
DEMO_DIR="${OC_E2E_DEMO_DIR:-/home/claude-user/workspace/oc-e2e-demo}"
LIVE_HOME="${OC_E2E_LIVE_HOME:-/home/claude-user/workspace/one-creator}"   # cc.sh + creds live here
export BOARD PROJECT DEMO_DIR LIVE_HOME

# ── Run mode ──────────────────────────────────────────────────────────────────
# E2E_MODE = dry  (default, FREE — no claude -p, no model spend)
#          | live (enables the claude -p human-interaction mock for tagged cases)
#          | llm  (true-model journeys; respects the existing headless budget gate)
E2E_MODE="${E2E_MODE:-dry}"
RUN_ID="${E2E_RUN_ID:-$(date +%Y%m%d-%H%M%S 2>/dev/null || echo run)}"
RESULTS="${E2E_RESULTS:-$E2E_DIR/report/results-${RUN_ID}.jsonl}"
export E2E_MODE RUN_ID RESULTS
mkdir -p "$E2E_DIR/report"

# ── Logging ───────────────────────────────────────────────────────────────────
_c_reset='\033[0m'; _c_red='\033[31m'; _c_grn='\033[32m'; _c_ylw='\033[33m'; _c_cyn='\033[36m'; _c_gry='\033[90m'
log()  { printf "%b\n" "${_c_gry}· $*${_c_reset}" >&2; }
info() { printf "%b\n" "${_c_cyn}▶ $*${_c_reset}" >&2; }
ok()   { printf "%b\n" "${_c_grn}✔ $*${_c_reset}" >&2; }
warn() { printf "%b\n" "${_c_ylw}⚠ $*${_c_reset}" >&2; }
err()  { printf "%b\n" "${_c_red}✘ $*${_c_reset}" >&2; }

# ── MCP wire (deterministic act + assert) ─────────────────────────────────────
# mcp <endpoint> <ref> <json-args>  -> prints JSON result; returns tool exit code.
# `<ref>` is a Contexture slash path (e.g. `workitem/list-workitems`); mcp_call.py
# routes it THROUGH the gateway (contexture_invoke_read_only by default). Gateway
# verbs (contexture_discover/open/…) are recognized and called directly.
# Hard-bounded with SIGKILL so a server-side lock/contention stall can never hang
# the whole suite (rc 137 = killed/timeout). Override window via OC_E2E_MCP_TIMEOUT.
mcp()      { timeout -s KILL "${OC_E2E_MCP_TIMEOUT:-25}" python3 "$E2E_DIR/lib/mcp_call.py" "$@"; }
# Read persona: default read-only invoke through the gateway.
mcp_orch() { mcp "$EP_ORCH" "$@"; }
mcp_thin() { mcp "$EP_THIN" "$@"; }
# Write persona: mutating invoke (contexture_invoke). Use ONLY for state-changing
# operations; the read variants above must stay side-effect free.
mcp_orch_write() { mcp "$EP_ORCH" --write "$@"; }
mcp_thin_write() { mcp "$EP_THIN" --write "$@"; }

# Assert durable business evidence through the owning domain instead of sniffing
# internal per-call logs. Usage: receipt_expect <read-ref> <json-args> <substring...>
receipt_expect() {
  local ref="$1" args="$2"; shift 2
  local out; out="$(mcp_orch "$ref" "$args" 2>&1)"
  case "$out" in *TRANSPORT_ERROR*|*PROTOCOL_ERROR*|*TOOL_ERROR*)
    echo "receipt_expect: read $ref failed — $(printf '%s' "$out" | head -c 160)"; return 1;; esac
  local missing=() want
  for want in "$@"; do
    case "$out" in *"$want"*) ;; *) missing+=("$want");; esac
  done
  if [ ${#missing[@]} -gt 0 ]; then
    echo "receipt_expect: $ref missing evidence: ${missing[*]}"
    return 1
  fi
}

# jq presence (assertions lean on it; degrade gracefully if absent)
HAVE_JQ=0; command -v jq >/dev/null 2>&1 && HAVE_JQ=1

# ── Per-case result recording ─────────────────────────────────────────────────
# A case calls exactly one of: case_pass / case_fail / case_skip.
# Globals set by run.sh before each case: CASE_ID, CASE_SURFACE, CASE_DESC, CASE_TAGS
_emit() {  # _emit <status> <detail>
  local status="$1"; shift; local detail="$*"
  detail="${detail//$'\n'/ }"; detail="${detail//\"/\'}"
  # drop invalid/truncated UTF-8 bytes so the JSONL never corrupts the report parser
  detail="$(printf '%s' "$detail" | iconv -f utf-8 -t utf-8 -c 2>/dev/null || printf '%s' "$detail")"
  printf '{"id":"%s","surface":"%s","status":"%s","mode":"%s","detail":"%s","ts":"%s"}\n' \
    "${CASE_ID:-?}" "${CASE_SURFACE:-?}" "$status" "$E2E_MODE" "$detail" \
    "$(date -Iseconds 2>/dev/null || echo now)" >> "$RESULTS"
}
case_pass() { ok   "[$CASE_ID] PASS — $*"; _emit pass "$*"; return 0; }
case_fail() { err  "[$CASE_ID] FAIL — $*"; _emit fail "$*"; return 1; }
case_skip() { warn "[$CASE_ID] SKIP — $*"; _emit skip "$*"; return 0; }

# ── Assertion helpers (set CASE_ERR; caller decides pass/fail) ────────────────
assert_eq()        { [ "$1" = "$2" ] || { CASE_ERR="expected '$2' got '$1' ($3)"; return 1; }; }
assert_contains()  { case "$1" in *"$2"*) return 0;; *) CASE_ERR="'$1' missing '$2' ($3)"; return 1;; esac; }
assert_nonempty()  { [ -n "${1// }" ] || { CASE_ERR="empty: $2"; return 1; }; }
assert_json_ok()   { # <json> : true if not a transport/protocol error blob
  case "$1" in *TRANSPORT_ERROR*|*PROTOCOL_ERROR*|*TOOL_ERROR*) CASE_ERR="mcp error: $1"; return 1;; esac; return 0; }

# ── Cost gate: the claude -p human-interaction mock (OFF by default) ──────────
# Defense-in-depth: cc-mock.sh ALSO refuses unless OC_E2E_ALLOW_CC=1 (set only by
# run.sh in live mode, inside a trap that restores OFF). See e2e/DESIGN.md §cost.
cc_mock() { OC_E2E_ALLOW_CC="${OC_E2E_ALLOW_CC:-0}" bash "$E2E_DIR/lib/cc-mock.sh" "$@"; }

# ── Case registry ─────────────────────────────────────────────────────────────
# Each cases/*.sh file declares cases with:
#     CASE <ID> <surface> <tags> "<one-line description>"
#     tc_<ID>() { ...assertions...; case_pass|case_fail|case_skip "..."; }
# tags (comma-sep): auto    = bash-runnable in dry+live+llm
#                   live    = needs the claude -p mock (live mode only)
#                   llm     = needs true claude -p model run (llm mode only)
#                   browser = a-browser operator-driven (recorded via `run.sh record`)
declare -a CASES_ORDER=()
declare -A CASE_SURFACE_OF=() CASE_TAGS_OF=() CASE_DESC_OF=()
CASE() {
  local id="$1" surface="$2" tags="$3" desc="$4"
  CASES_ORDER+=("$id")
  CASE_SURFACE_OF[$id]="$surface"; CASE_TAGS_OF[$id]="$tags"; CASE_DESC_OF[$id]="$desc"
}
has_tag() { case ",${1}," in *,"$2",*) return 0;; *) return 1;; esac; }
