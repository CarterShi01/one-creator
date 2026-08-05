#!/usr/bin/env bash
# preflight.sh — 探活库(source 进 run-all.sh)。探真实环境能力,导出 CAP_* 供编排器决定 run/skip。
# 绝不 mock:每一项都真打端点/真 ssh。探不到 = 该能力标 0,依赖它的场景 skip(不 fail)。
# 用法:source preflight.sh; preflight_probe; echo "$CAP_COCKPIT $CAP_BRAIN $CAP_THIN $CAP_L2 $CAP_JUDGE"

PF_LIB="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PF_E2E="$(cd "$PF_LIB/../.." && pwd)"
PF_TS_IP="${OC_TS_IP:-100.80.85.62}"
PF_L2_HOST="${OC_L2_HOST:-l3-host}"
PF_JUDGE_URL="${OC_BRAIN_LLM_BASE_URL:-http://127.0.0.1:8317}"
PF_JUDGE_MODEL="${OC_JUDGE_MODEL:-tc-code}"
PF_JUDGE_KEY="${OC_BRAIN_LLM_API_KEY:-local-router-key}"

PF_PUBLIC_URL="${OC_PUBLIC_COCKPIT:-https://oc.enjoyapier.cloud}"

CAP_COCKPIT=0; CAP_BRAIN=0; CAP_THIN=0; CAP_L2=0; CAP_JUDGE=0; CAP_PUBLIC=0; CAP_BROWSER=0
declare -A CAP_NOTE=()

# 只读探活:调一个便宜工具,超时即判死(带 board 避免 project-scoped hang)。
_pf_mcp() { # <endpoint> <tool> <json>
  timeout 12 python3 "$PF_E2E/lib/mcp_call.py" "$1" "$2" "$3" 2>/dev/null
}

preflight_probe() {
  local out
  # 座舱(:8932 founder persona)—— view:boards 列板(非 project-scoped,不会 hang;
  # 注意:view:list 不带 project 会挂,见记忆 brain-mcp-project-scoped-needs-board-or-roots)。
  out="$(_pf_mcp "http://$PF_TS_IP:8932/mcp" recall_board '{"view":"boards"}')"
  if grep -q '"boards"' <<<"$out"; then
    CAP_COCKPIT=1; CAP_BRAIN=1; CAP_NOTE[cockpit]="座舱+脑 :8932 可达(列板正常)"
  else CAP_NOTE[cockpit]="座舱 :8932 不可达"; fi

  # thin(:8930 report-only 手面)—— 它对整板视图会**设计性拒绝**(ADR 0011 手失明),
  # 收到 orchestrator-only 拒绝 = thin 在线且行为正确(≠故障);探活据此判活。
  out="$(_pf_mcp "http://$PF_TS_IP:8930/mcp" recall_board '{"view":"boards"}')"
  if [ -n "$out" ] && grep -qiE 'boards|orchestrator-only|report-only|失明' <<<"$out"; then
    CAP_THIN=1; CAP_NOTE[thin]="thin :8930 可达(手面在线)"
  else CAP_NOTE[thin]="thin :8930 不可达"; fi

  # L2 远程手(ssh)—— s0/s3/s9 远端步骤要它
  if timeout 10 ssh -o BatchMode=yes -o ConnectTimeout=6 "$PF_L2_HOST" 'echo ok' 2>/dev/null | grep -q ok; then
    CAP_L2=1; CAP_NOTE[l2]="L2 $PF_L2_HOST ssh 可达"
  else CAP_NOTE[l2]="L2 $PF_L2_HOST ssh 不可达(远端场景将 skip 或转 local)"; fi

  # 公网座舱(全景层 pN 用)—— 只读探活,**不登录**:口令住在北京暴露机的 `.env`,核心机没有,
  # 全景层也不该去撬它。这里证的是「公网那一跳还在、且未登录时不冒充创始人」;
  # 带登录态的浏览器验证由 `lib/live-panel.sh` 在本机起同一份构建产物对真脑做。
  local me
  me="$(curl -sS -m 10 "$PF_PUBLIC_URL/api/me" 2>/dev/null)"
  if grep -q '"login_required"' <<<"$me"; then
    if grep -qE '"authed"\s*:\s*false' <<<"$me"; then
      CAP_PUBLIC=1; CAP_NOTE[public]="公网座舱 $PF_PUBLIC_URL 可达,未登录=匿名(不冒充创始人)"
    else
      CAP_NOTE[public]="⚠ 公网座舱未登录却报 authed —— 身份兜底可疑,按不可用处理"
    fi
  else CAP_NOTE[public]="公网座舱 $PF_PUBLIC_URL 不可达"; fi

  # 浏览器臂:Playwright + chromium 是否装好(全景层的臂①)。
  if [ -x "$PF_E2E/../cockpit/web/node_modules/.bin/playwright" ] \
     && node -e "require('$PF_E2E/../cockpit/web/node_modules/playwright')" 2>/dev/null; then
    CAP_BROWSER=1; CAP_NOTE[browser]="playwright 可用(cockpit/web/node_modules)"
  else CAP_NOTE[browser]="playwright 不可用 → 浏览器臂 skip"; fi

  # 独立 judge 后端(8317 跨 provider 计量端点)—— 与被测 actor(claude -p 订阅)隔离
  if _pf_judge_ping; then
    CAP_JUDGE=1; CAP_NOTE[judge]="judge 后端 $PF_JUDGE_MODEL@8317 可用(独立于被测 actor)"
    export OC_JUDGE_BACKEND=router
  elif command -v claude >/dev/null 2>&1; then
    # 降级(2026-07-16:tc-code 上游 500):claude 独立会话当 judge——独立性弱于跨厂
    # (同为 Anthropic 系),judge.json 的 model 字段如实标 claude:*,读矩阵时自辨。
    CAP_JUDGE=1; CAP_NOTE[judge]="⚠ router 不可用 → 降级 claude 独立会话判分(同厂,独立性打折,如实标注)"
    export OC_JUDGE_BACKEND=claude
  else CAP_NOTE[judge]="judge 后端不可用 → 自动判分将 skip(仍出硬断言矩阵)"; fi
}

_pf_judge_ping() {
  OC_BRAIN_LLM_BASE_URL="$PF_JUDGE_URL" OC_JUDGE_MODEL="$PF_JUDGE_MODEL" \
  OC_BRAIN_LLM_API_KEY="$PF_JUDGE_KEY" timeout 60 python3 - <<'PY' 2>/dev/null
import os,urllib.request,json,sys
body=json.dumps({"model":os.environ["OC_JUDGE_MODEL"],
  "messages":[{"role":"user","content":"Reply exactly: PING_OK"}],"temperature":0}).encode()
req=urllib.request.Request(os.environ["OC_BRAIN_LLM_BASE_URL"].rstrip("/")+"/v1/chat/completions",
  data=body,headers={"Content-Type":"application/json",
  "Authorization":"Bearer "+os.environ["OC_BRAIN_LLM_API_KEY"]})
try:
  with urllib.request.urlopen(req,timeout=55) as r:
    sys.exit(0 if "PING_OK" in json.load(r)["choices"][0]["message"]["content"] else 1)
except Exception: sys.exit(1)
PY
}

preflight_print() {
  echo "── 环境探活(真实,非 mock)─────────────────────────────"
  printf "  座舱/脑 :8932  %s  %s\n" "$([ $CAP_COCKPIT = 1 ] && echo ✅ || echo ❌)" "${CAP_NOTE[cockpit]}"
  printf "  thin    :8930  %s  %s\n" "$([ $CAP_THIN = 1 ] && echo ✅ || echo ❌)" "${CAP_NOTE[thin]}"
  printf "  L2 远程  ssh   %s  %s\n" "$([ $CAP_L2 = 1 ] && echo ✅ || echo ❌)" "${CAP_NOTE[l2]}"
  printf "  公网座舱 https %s  %s\n" "$([ $CAP_PUBLIC = 1 ] && echo ✅ || echo ❌)" "${CAP_NOTE[public]}"
  printf "  浏览器  pw     %s  %s\n" "$([ $CAP_BROWSER = 1 ] && echo ✅ || echo ❌)" "${CAP_NOTE[browser]}"
  printf "  judge   8317   %s  %s\n" "$([ $CAP_JUDGE = 1 ] && echo ✅ || echo ❌)" "${CAP_NOTE[judge]}"
  echo "───────────────────────────────────────────────────────"
}
