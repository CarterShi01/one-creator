#!/usr/bin/env bash
# Public E2E product entry. The user asks for an intent; contract/full and
# Playwright tags remain internal implementation details.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
WEB_NEXT="$REPO/cockpit/web-next"
command="${1:-help}"
shift || true
active_run_id=""

mark_interrupted_run() {
  if [[ -n "$active_run_id" ]]; then
    node "$HERE/run-receipt.mjs" finish "$active_run_id" failed >/dev/null 2>&1 || true
  fi
}
trap mark_interrupted_run INT TERM HUP

print_plan() {
  node -e '
const fs=require("fs"), p=JSON.parse(fs.readFileSync(0,"utf8"));
if (p.state === "no-product-impact") { console.log("没有检测到需要 E2E 验证的产品改动。"); process.exit(0); }
console.log(`E2E ${p.action} 计划`);
const title=(id)=>p.capability_titles?.[id] ?? id;
console.log(`功能：${p.capabilities.map(title).join("、")}`);
if (p.coverage_accounting) {
  const a=p.coverage_accounting;
  console.log(`覆盖账目（非通过结果）：${a.runnable_journeys}/${a.total_journeys} 条可执行旅程；${a.retired_native_journeys} 条原生旅程、${a.retired_native_cases} 个 Case 已独立迁出，仍保留在总义务中。`);
}
if (p.retired_native_obligations?.length) console.log(`本次相关原生退役义务（不执行、不计通过）：${p.retired_native_obligations.join("、")}`);
for (const [id, reasons] of Object.entries(p.reasons)) console.log(`  - ${title(id)}：${reasons.join("；")}`);
for (const phase of p.phases) console.log(`验证阶段：${phase.journeys.length} 条完整用户旅程`);
console.log(`数据：${p.data_policy === "retain-until-review" ? "线上验收后保留，等待明确 cleanup" : "自动清理"}`);
'
}

plan_phases() {
  node -e '
const fs=require("fs"), p=JSON.parse(fs.readFileSync(0,"utf8"));
for (const phase of p.phases ?? []) console.log(`${phase.target}\t${phase.grep}`);
'
}

plan_state() { node -e 'const fs=require("fs"); console.log(JSON.parse(fs.readFileSync(0,"utf8")).state ?? "planned")'; }
receipt_id() { node -e 'const fs=require("fs"); console.log(JSON.parse(fs.readFileSync(0,"utf8")).run_id)'; }
plan_has_full() { node -e 'const fs=require("fs"); console.log(JSON.parse(fs.readFileSync(0,"utf8")).phases.some((p)=>p.target==="full") ? "yes" : "no")'; }

validate_full_environment() {
  # The OC product origin is the default acceptance environment. A candidate
  # deployment may still override it through the process environment, but a
  # Founder never needs to remember an obsolete alternate hostname.
  export OC_E2E_COCKPIT_ORIGIN="${OC_E2E_COCKPIT_ORIGIN:-https://oc.enjoyapier.cloud}"
  if [[ -z "${OC_E2E_SESSION_TOKEN:-}" ]]; then
    printf 'online E2E requires a pre-issued WorkOS-backed Account session\n' >&2
    return 64
  fi
  : "${OC_E2E_PROJECT:?online E2E requires a bound acceptance project}"
}

bind_founder_context() {
  # Public online actions deliberately do not permit an arbitrary interactive
  # account login: browser and reviewer must be the same Founder principal.
  if [[ -z "${OC_E2E_SESSION_TOKEN:-}" ]]; then
    printf 'the Founder acceptance session is not bound; bind the Founder browser session before online E2E\n' >&2
    return 64
  fi
  local context
  if ! context="$(node "$HERE/system/founder-context.mjs")"; then
    return 64
  fi
  export OC_E2E_PRINCIPAL_REF OC_E2E_PRINCIPAL_KIND OC_E2E_PRINCIPAL_ID OC_E2E_DEPLOYMENT_CONTEXT
  OC_E2E_PRINCIPAL_REF="$(printf '%s' "$context" | node -e 'const fs=require("fs"); console.log(JSON.parse(fs.readFileSync(0,"utf8")).principal.ref)')"
  OC_E2E_PRINCIPAL_KIND="$(printf '%s' "$context" | node -e 'const fs=require("fs"); console.log(JSON.parse(fs.readFileSync(0,"utf8")).principal.kind)')"
  OC_E2E_PRINCIPAL_ID="$(printf '%s' "$context" | node -e 'const fs=require("fs"); console.log(JSON.parse(fs.readFileSync(0,"utf8")).principal.id)')"
  OC_E2E_DEPLOYMENT_CONTEXT="$(printf '%s' "$context" | node -e 'const fs=require("fs"); console.log(JSON.stringify(JSON.parse(fs.readFileSync(0,"utf8")).deployment))')"
  export OC_E2E_REQUIRE_FOUNDER=1
}

bind_contract_session() {
  local mode="$1"
  [[ "$mode" != "contract" ]] && return 0
  # Contract E2E starts after the WorkOS boundary with one disposable Account
  # session. Always replace inherited values so a real browser credential can
  # never be sent to the isolated localhost stack.
  export OC_SYSTEM_E2E_ACCOUNT_SESSION_SECRET="synthetic-system-e2e-session-material-32-bytes"
  OC_E2E_SESSION_TOKEN="$(PYTHONPATH="$REPO" "$REPO/.venv/bin/python" -B "$HERE/system/contract_session.py")"
  export OC_E2E_SESSION_TOKEN
}

run_phase() {
  local target="$1" grep="$2"
  if [[ "$target" == "full" ]]; then validate_full_environment; fi
  cd "$WEB_NEXT"
  export OC_E2E_MODE="$target" OC_E2E_GREP="$grep"
  bind_contract_session "$target"
  npm run test:system
}

run_public_action() {
  local action="$1"
  local plan state started run_id resource_log result=0
  shift
  plan="$(node "$HERE/plan.mjs" "$action" "$@")"
  state="$(printf '%s' "$plan" | plan_state)"
  printf '%s' "$plan" | print_plan
  if [[ "$state" == "no-product-impact" || "$plan" == *'"print_only": true'* ]]; then return 0; fi
  if [[ "$(printf '%s' "$plan" | plan_has_full)" == "yes" ]]; then
    validate_full_environment
    bind_founder_context
  fi

  export OC_E2E_SOURCE_REVISION="$(git -C "$REPO" rev-parse HEAD)"
  started="$(printf '%s' "$plan" | node "$HERE/run-receipt.mjs" start)"
  run_id="$(printf '%s' "$started" | receipt_id)"
  resource_log="$(printf '%s' "$started" | node -e 'const fs=require("fs"); console.log(JSON.parse(fs.readFileSync(0,"utf8")).resource_log)')"
  export OC_E2E_RUN_ID="$run_id" OC_E2E_RESOURCE_LOG="$resource_log"
  active_run_id="$run_id"
  printf 'E2E run: %s\n' "$run_id"
  while IFS=$'\t' read -r target grep; do
    [[ -z "$target" ]] && continue
    local phase_result=passed
    if ! run_phase "$target" "$grep"; then phase_result=failed; result=1; fi
    node "$HERE/run-receipt.mjs" phase "$run_id" "$target" "$phase_result"
    [[ "$phase_result" == "failed" ]] && break
  done < <(printf '%s' "$plan" | plan_phases)

  node "$HERE/run-receipt.mjs" ingest-resources "$run_id"
  if [[ "$action" == "release" ]]; then
    # A release must never leave its exact owned resources behind, even when a
    # later assertion fails.  Preserve the original failure while making a
    # cleanup failure visible in the same receipt.
    node "$HERE/system/cleanup-owned-resources.mjs" "$run_id" || result=1
  fi

  node "$HERE/founder-review.mjs" "$action" "capabilities" "$(printf '%s' "$plan" | node -e 'const fs=require("fs"); console.log(JSON.parse(fs.readFileSync(0,"utf8")).capabilities.join(","))')" "$result" || result=1
  if [[ "$result" -eq 0 ]]; then node "$HERE/run-receipt.mjs" finish "$run_id" passed; else node "$HERE/run-receipt.mjs" finish "$run_id" failed; fi
  active_run_id=""
  if [[ "$action" == "review" && "$result" -eq 0 ]]; then
    printf '线上验收现场已保留。体验完成后执行：bash e2e/run.sh cleanup %s\n' "$run_id"
  fi
  return "$result"
}

show_status() {
  local id="${1:-}"
  if [[ -n "$id" ]]; then
    node "$HERE/run-receipt.mjs" status "$id" | node -e '
const fs=require("fs"), [run]=JSON.parse(fs.readFileSync(0,"utf8"));
console.log(`${run.run_id}  ${run.state}`);
console.log(`功能：${run.capabilities.map((id)=>run.capability_titles?.[id] ?? id).join("、") || "无"}`);
console.log(`动作：${run.action}；数据：${run.data_policy}`);
console.log(`执行者：${run.actor?.ref ?? "unknown"}`);
for (const link of run.experience_links ?? []) console.log(`体验：${link}`);
console.log(`报告：${run.evidence?.report ?? "无"}`);
'
  else
    node "$HERE/run-receipt.mjs" status | node -e '
const fs=require("fs"), runs=JSON.parse(fs.readFileSync(0,"utf8"));
if (!runs.length) { console.log("没有 E2E 运行记录。"); process.exit(0); }
for (const run of runs) console.log(`${run.run_id}\t${run.state}\t${run.capabilities.map((id)=>run.capability_titles?.[id] ?? id).join("、")}`);
'
  fi
}

legacy() {
  local mode="$1"; shift
  local profile="${1:-regression}" value=""
  if [[ "$profile" != -* ]]; then shift || true; fi
  if [[ "$profile" == "area" || "$profile" == "journey" || "$profile" == "case" ]]; then value="${1:-}"; shift || true; fi
  local selector
  selector="$(node "$HERE/select.mjs" "$profile" "$value" "$mode")"
  cd "$WEB_NEXT"
  export OC_E2E_MODE="$mode" OC_E2E_GREP="$selector"
  if [[ "$mode" == "full" ]]; then validate_full_environment; fi
  bind_contract_session "$mode"
  set +e
  npm run test:system -- "$@"
  local result=$?
  set -e
  node "$HERE/founder-review.mjs" "$mode" "$profile" "$value" "$result"
  return "$result"
}

case "$command" in
  check|release|review) run_public_action "$command" "$@" ;;
  status) show_status "${1:-}" ;;
  cleanup)
    : "${1:?cleanup requires a run id from status}"
    validate_full_environment
    bind_founder_context
    node "$HERE/system/cleanup-owned-resources.mjs" "$1"
    node "$HERE/run-receipt.mjs" cleanup "$1"
    ;;
  contract|full) legacy "$command" "$@" ;;
  help|-h|--help)
    cat <<'EOF'
usage:
  bash e2e/run.sh check [--all|--feature <feature>] [--plan]
  bash e2e/run.sh release [--all|--feature <feature>] [--plan]
  bash e2e/run.sh review [--all|--feature <feature>] [--plan]
  bash e2e/run.sh status [run-id]
  bash e2e/run.sh cleanup <run-id>

check verifies only the product capabilities affected by the current change and
cleans isolated data automatically. release verifies a bound candidate release
and cleans its owned test data. release and review both require the bound
Founder session; review prepares real online data and retains it until the
named run is explicitly cleaned. status shows outstanding review runs.

Legacy contract/full selection remains available during migration for CI and
maintainers, but is intentionally omitted from the product workflow.
EOF
    ;;
  *) printf 'unknown E2E action: %s\n' "$command" >&2; exit 64 ;;
esac
