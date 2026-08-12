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
CAP_FRESH=0
declare -A CAP_NOTE=()

# 被测服务 ↔ 它们 bind-mount 进去的源码路径。判据用「最后一次改**这些路径**的提交」
# 而不是 HEAD —— 否则一条纯文档提交就会误报整套环境过期(假判据比没判据更糟)。
PF_FRESH_SERVICES="${OC_E2E_FRESH_SERVICES:-oc-brain-mcp-orchestrator oc-brain-mcp-cockpit-bot}"
PF_FRESH_PATHS="${OC_E2E_FRESH_PATHS:-brain-mcp storage}"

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

  # ⚠️ ADR 0091:`:8930` 已退役,thin 面不再存在 —— 这一档保留只为兼容既有场景的
  #    `CAP_THIN` 依赖声明,实际探的就是主端点。等场景卡里的 THIN 依赖清干净再删。
  out="$(_pf_mcp "http://$PF_TS_IP:8932/mcp" recall_board '{"view":"boards"}')"
  if [ -n "$out" ] && grep -qiE 'boards|orchestrator-only|report-only|失明' <<<"$out"; then
    CAP_THIN=1; CAP_NOTE[thin]="(0091 后 = 主端点;:8930 已退役)"
  else CAP_NOTE[thin]="主端点不可达"; fi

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

  # 代码新鲜度(闸,不是探针):跑的是不是磁盘上这份代码
  preflight_freshness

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

# ── 代码新鲜度:跑的是不是磁盘上这份代码 ──────────────────────────────────
#
# 容器 bind-mount 源码,但**不热重载** —— 进程比源码老 = 你测的是旧代码。
#
# 2026-08-12 实测教训:`brain-mcp` 跑着 8 小时前启动的进程,而当天 06:33 有一次
# **改 Storage 语义**的提交;前半程测试结论全部作废、重跑。
# `cockpit/DEPLOY.md` 的排障表里早有「跑的是旧进程」这一条(还注明历史上出现过两次),
# **e2e 一直没有继承这条判据** —— 这个函数就是来补它的。
#
# 它是**闸不是探针**:其余 CAP_* 探不到就 skip 场景;这一条不满足意味着**已跑的结论不可信**,
# 所以默认让编排器停下来。`OC_E2E_ALLOW_STALE=1` 可显式豁免,但报告里必须如实标注。
preflight_freshness() {
  local repo src_ct src_when svc started started_ct stale=() missing=()
  repo="$(cd "$PF_E2E/.." && pwd)"

  # 判据用**文件 mtime**,不用 `git log` 的 commit 时间。
  # commit 时间是坏判据:`git checkout` 到旧分支、`git rebase` 改写 committer 时间,
  # 都会让它与「进程加载的到底是哪份字节」脱节(2026-08-12 实测:一次 rebase 就让本闸误报)。
  # mtime 才贴近真问题 —— 进程 import 那一刻,磁盘上是什么。
  #
  # ⚠️ 它仍会**过触发**:git 操作会在内容没变时碰 mtime。这是**故意接受**的不对称:
  #   · 假阳性的代价 = 一次 `docker compose restart`(约 10 秒,零风险)
  #   · 假阴性的代价 = 整轮测试结论作废(2026-08-12 真发生过,数小时)
  # 代价差三个数量级,所以宁可过触发。**不要**为了"少弹一次"把它改回 commit 时间。
  src_ct="$(cd "$repo" && find $PF_FRESH_PATHS \
             \( -name __pycache__ -o -name '*.pyc' -o -name .gen \) -prune -o \
             -type f -printf '%T@\n' 2>/dev/null | sort -rn | head -1 | cut -d. -f1)"
  if [ -z "$src_ct" ]; then
    CAP_NOTE[fresh]="扫不到源码文件($PF_FRESH_PATHS)—— 无法判断新鲜度"
    return
  fi
  src_when="$(date -d "@$src_ct" '+%m-%d %H:%M' 2>/dev/null || echo "@$src_ct")"

  command -v docker >/dev/null 2>&1 || {
    CAP_NOTE[fresh]="无 docker —— 跳过新鲜度判断(非容器部署?)"; return; }

  for svc in $PF_FRESH_SERVICES; do
    started="$(docker inspect -f '{{.State.StartedAt}}' "$svc" 2>/dev/null)"
    [ -n "$started" ] || { missing+=("$svc"); continue; }
    started_ct="$(date -d "$started" +%s 2>/dev/null || echo 0)"
    [ "$started_ct" -lt "$src_ct" ] && stale+=("$svc($(date -d "@$started_ct" '+%m-%d %H:%M' 2>/dev/null))")
  done

  if [ ${#missing[@]} -gt 0 ]; then
    CAP_NOTE[fresh]="服务不在:${missing[*]} —— 栈没起全,先起栈"
    return
  fi
  if [ ${#stale[@]} -gt 0 ]; then
    CAP_NOTE[fresh]="⚠ 进程早于源码改动($src_when):${stale[*]} —— 可能测的是旧代码,重启一次最省事"
    return
  fi
  CAP_FRESH=1
  CAP_NOTE[fresh]="进程不早于源码最后改动($src_when)—— 测的是当前代码"
}

# 闸:不新鲜就让编排器停下(显式豁免除外)。返回非零 = 别往下跑。
preflight_require_fresh() {
  [ "$CAP_FRESH" = 1 ] && return 0
  if [ "${OC_E2E_ALLOW_STALE:-0}" = 1 ]; then
    echo "⚠️  OC_E2E_ALLOW_STALE=1 —— 明知不新鲜仍继续。**报告里必须标注「测的是旧进程」**" >&2
    return 0
  fi
  echo "⛔ 代码新鲜度闸未过:${CAP_NOTE[fresh]}" >&2
  echo "   修:cd $(cd "$PF_E2E/.." && pwd) && docker compose restart $PF_FRESH_SERVICES" >&2
  echo "   或:OC_E2E_ALLOW_STALE=1 显式豁免(结论按旧代码解读)" >&2
  return 1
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
  printf "  (thin 兼容档) %s  %s\n" "$([ $CAP_THIN = 1 ] && echo ✅ || echo ❌)" "${CAP_NOTE[thin]}"
  printf "  L2 远程  ssh   %s  %s\n" "$([ $CAP_L2 = 1 ] && echo ✅ || echo ❌)" "${CAP_NOTE[l2]}"
  printf "  公网座舱 https %s  %s\n" "$([ $CAP_PUBLIC = 1 ] && echo ✅ || echo ❌)" "${CAP_NOTE[public]}"
  printf "  浏览器  pw     %s  %s\n" "$([ $CAP_BROWSER = 1 ] && echo ✅ || echo ❌)" "${CAP_NOTE[browser]}"
  printf "  judge   8317   %s  %s\n" "$([ $CAP_JUDGE = 1 ] && echo ✅ || echo ❌)" "${CAP_NOTE[judge]}"
  printf "  代码新鲜度     %s  %s\n" "$([ $CAP_FRESH = 1 ] && echo ✅ || echo ⛔)" "${CAP_NOTE[fresh]}"
  echo "───────────────────────────────────────────────────────"
}
