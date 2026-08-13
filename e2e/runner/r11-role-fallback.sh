#!/usr/bin/env bash
# runner/r11-role-fallback.sh — 判据出处:cron-runner-placement.md §2-§3.1。
# 使用只服务 oc-e2e-demo 的短租约伪 Node，不开关生产三节点，也不调用任何模型。
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
R_ID=r11
# shellcheck disable=SC1091
source "$HERE/lib/runner-common.sh"

CC="e2e-r11-cc-$$"
HERMES="e2e-r11-hermes-$$"
CODEX="e2e-r11-codex-$$"
ALLOWED="hand://cc-core,hand://hermes-core,hand://codex-core"

shutdown_nodes() {
  observe_heartbeat "$CC" claude-code hand://cc-core "$R_PROJECT" 0 0 blocked >/dev/null 2>&1 || true
  observe_heartbeat "$HERMES" hermes hand://hermes-core "$R_PROJECT" 0 0 blocked >/dev/null 2>&1 || true
  observe_heartbeat "$CODEX" codex hand://codex-core "$R_PROJECT" 0 0 blocked >/dev/null 2>&1 || true
}
trap shutdown_nodes EXIT

echo "▶ R11 前置 —— 原生 CC 满载；Hermes fallback 与未授权 Codex 都在线"
observe_heartbeat "$CC" claude-code hand://cc-core "$R_PROJECT" 1 1 ok >"$OUT/r11_hb_cc_full.json"
observe_heartbeat "$HERMES" hermes hand://hermes-core "$R_PROJECT" 1 0 ok >"$OUT/r11_hb_hermes.json"
observe_heartbeat "$CODEX" codex hand://codex-core "$R_PROJECT" 1 0 ok >"$OUT/r11_hb_codex.json"

WID="$(producer_workitem "$R_PROJECT" "R11 fallback probe" "e2e R11" mode-a "" "$ALLOWED" 2>"$OUT/r11_w.log")"
STAGE="$(producer_stage "$R_PROJECT" "$WID" "R11 dev fallback subtask" dev 2>"$OUT/r11_s.log")"
BOARD="$(echo "$STAGE" | awk '{print $1}')"; CHILD="$(echo "$STAGE" | awk '{print $3}')"
a "dev 子卡 stage 成功" bash -c "[ -n '$BOARD' ] && [ -n '$CHILD' ]"

echo "▶ R11a —— 不在 Role placement 的 Codex 即使在线且在 allow-list 也不能领"
CODEX_CLAIM="$(observe_claim_board "$R_PROJECT" codex "$CODEX" hand://codex-core 1 "$BOARD")"
echo "$CODEX_CLAIM" >"$OUT/r11_codex_claim.json"
a "Codex 未取得 dev 卡" bash -c "python3 - '$OUT/r11_codex_claim.json' '$BOARD' '$CHILD' <<'PY'
import json,sys
d=json.load(open(sys.argv[1]))
raise SystemExit(1 if any(c.get('board')==sys.argv[2] and c.get('id')==sys.argv[3] for c in d.get('awaiting',[])) else 0)
PY
"

echo "▶ R11b —— 原生 CC 满载时 Hermes fallback 领取"
H_CLAIM="$(observe_claim_board "$R_PROJECT" hermes "$HERMES" hand://hermes-core 1 "$BOARD")"
echo "$H_CLAIM" >"$OUT/r11_hermes_claim.json"
H_RUN="$(python3 - "$OUT/r11_hermes_claim.json" "$BOARD" "$CHILD" <<'PY'
import json,sys
d=json.load(open(sys.argv[1])); print(next((c.get('run_id') for c in d.get('awaiting',[]) if c.get('board')==sys.argv[2] and c.get('id')==sys.argv[3]),''))
PY
)"
a "Hermes fallback 取得 dev 卡和 run_id" bash -c "[ -n '$H_RUN' ]"

echo "▶ R11c —— CC 恢复后，在飞 fallback 租约仍归 Hermes 且 run_id 不变"
observe_heartbeat "$CC" claude-code hand://cc-core "$R_PROJECT" 1 0 ok >"$OUT/r11_hb_cc_recovered.json"
H_RECOVER="$(observe_claim_board "$R_PROJECT" hermes "$HERMES" hand://hermes-core 1 "$BOARD")"
echo "$H_RECOVER" >"$OUT/r11_hermes_recover.json"
H_RUN2="$(python3 - "$OUT/r11_hermes_recover.json" "$BOARD" "$CHILD" <<'PY'
import json,sys
d=json.load(open(sys.argv[1])); print(next((c.get('run_id') for c in d.get('awaiting',[]) if c.get('board')==sys.argv[2] and c.get('id')==sys.argv[3]),''))
PY
)"
a "Hermes owned recovery 保持同一 run_id" bash -c "[ '$H_RUN2' = '$H_RUN' ] && [ -n '$H_RUN' ]"
a "routing counters 明确记录 owned_recovery" \
  bash -c "python3 -c \"import json;d=json.load(open('$OUT/r11_hermes_recover.json'));raise SystemExit(0 if (d.get('routing_filtered') or {}).get('owned_recovery',0)>=1 else 1)\""

CC_CLAIM="$(observe_claim_board "$R_PROJECT" claude-code "$CC" hand://cc-core 1 "$BOARD")"
echo "$CC_CLAIM" >"$OUT/r11_cc_after_recovery.json"
a "恢复上线的 CC 不能抢走 Hermes 在飞 lease" \
  bash -c "python3 -c \"import json;d=json.load(open('$OUT/r11_cc_after_recovery.json'));raise SystemExit(0 if not d.get('awaiting') else 1)\""

observe_complete "$CHILD" "$H_RUN" "$HERMES" "$BOARD" "$R_PROJECT" done >"$OUT/r11_complete.json"
a "fallback holder 可用原 run_id 正常收卡" grep -q '"ok": *true' "$OUT/r11_complete.json"

echo "▶ R11d —— preferred_hand_refs 可在原生在线时显式选择 fallback"
WID_P="$(producer_workitem "$R_PROJECT" "R11 preferred fallback probe" "e2e R11 preferred" mode-a "" \
  "hand://cc-core,hand://hermes-core" "hand://hermes-core" 2>"$OUT/r11_wp.log")"
STAGE_P="$(producer_stage "$R_PROJECT" "$WID_P" "R11 preferred Hermes subtask" dev 2>"$OUT/r11_sp.log")"
BOARD_P="$(echo "$STAGE_P" | awk '{print $1}')"; CHILD_P="$(echo "$STAGE_P" | awk '{print $3}')"
P_CLAIM="$(observe_claim_board "$R_PROJECT" hermes "$HERMES" hand://hermes-core 1 "$BOARD_P")"
echo "$P_CLAIM" >"$OUT/r11_preferred_claim.json"
P_RUN="$(python3 - "$OUT/r11_preferred_claim.json" "$BOARD_P" "$CHILD_P" <<'PY'
import json,sys
d=json.load(open(sys.argv[1])); print(next((c.get('run_id') for c in d.get('awaiting',[]) if c.get('board')==sys.argv[2] and c.get('id')==sys.argv[3]),''))
PY
)"
a "preferred Hermes 在 CC 在线时仍被选中" bash -c "[ -n '$P_RUN' ]"
if [ -n "$P_RUN" ]; then
  observe_complete "$CHILD_P" "$P_RUN" "$HERMES" "$BOARD_P" "$R_PROJECT" done >"$OUT/r11_preferred_complete.json"
fi

runner_cleanup_board "$BOARD" "R11 探针清场"
runner_cleanup_board "$BOARD_P" "R11 preferred 探针清场"
rec R11 "$([ "$FAILED" -eq 0 ] && echo pass || echo fail)" \
  "unauthorized_codex=denied fallback_run=$H_RUN owned_recovery=$H_RUN2 preferred_run=$P_RUN"
printf '\n== R11 Role fallback: %s ==\n' "$([ "$FAILED" -eq 0 ] && echo 全过 || echo 有失败)"
exit "$FAILED"
