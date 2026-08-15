#!/usr/bin/env bash
# run-all.sh — Mode B 十场景无人值守编排器(真实环境,非 mock)。
#
# 把散落的 sN/journey.sh 串成一条命令:探活 → 依赖门控(缺手的场景 skip 不 fail)→
# 串行跑(共享 Brain 业务状态，避免场景互相抢卡)→ 每场景独立 judge(跨-provider 盲判)→
# 汇总终局矩阵。s6(停脑韧性)强制末位并跑完兜底拉回脑。
#
# 用法:
#   ./run-all.sh --list                 只探活 + 打印依赖/计划,不跑(零花费)
#   ./run-all.sh                         跑所有依赖满足的场景(真 actor,烧订阅计量)
#   ./run-all.sh --only s1,s4            只跑指定场景
#   ./run-all.sh --skip s6               跳过指定场景
#   ./run-all.sh --no-judge              不调 LLM 判分(省钱,仍出硬断言矩阵)
#   ./run-all.sh --l2-local              把 s0 的 L2 依赖转本机(无远程手时)
#
# 硬门纪律:actor 是真 claude-p；每场景自带临时成本门、无 remote clone 与隔离 HOME。
# 这个编排器本身绝不 push、不写 live Team/项目、不外发。
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="${OC_E2E_LIVE_HOME:-/home/claude-user/workspace/one-creator}"
source "$HERE/lib/preflight.sh"

ONLY=""; SKIP=""; DO_JUDGE=1; LIST=0; L2_LOCAL=0; HEAVY_SONNET=0; BATCH_ARG=""
LIGHT_MODEL="${OC_LIGHT_MODEL:-${E2E_CC_MODEL:-haiku}}"
# 需判断力/模拟人的场景:--heavy-sonnet 下这些用 sonnet(haiku 判断力不足会大面积假阳),其余保持 haiku 省钱。
# s3/s8 的确定性 producer/HITL 段不依赖模型判断，不在此列。
HEAVY="${OC_E2E_HEAVY:-s1,s2,s7}"
while [ $# -gt 0 ]; do
  case "$1" in
    --only) ONLY="$2"; shift 2;;
    --skip) SKIP="$2"; shift 2;;
    --no-judge) DO_JUDGE=0; shift;;
    --list) LIST=1; shift;;
    --l2-local) L2_LOCAL=1; shift;;
    --heavy-sonnet) HEAVY_SONNET=1; shift;;      # 判断力场景($HEAVY)用 sonnet,其余 haiku
    --batch) BATCH_ARG="$2"; shift 2;;           # 复用已有批次目录(选中场景清旧结果重跑)
    *) echo "unknown arg: $1" >&2; exit 64;;
  esac
done

# 场景执行顺序:纯本机 → thin → 远程 L2 → 停脑(末位)。每项依赖 = 需满足的 CAP。
ORDER=(s1 s4 s5 s8 s2 s7 s3 s9 s0 s6)
declare -A DEPS=(
  [s0]="L2" [s1]="COCKPIT" [s2]="COCKPIT THIN" [s3]="COCKPIT THIN"
  [s4]="COCKPIT" [s5]="COCKPIT" [s6]="COCKPIT" [s7]="COCKPIT THIN"
  [s8]="COCKPIT" [s9]=""
)
declare -A NOTE=(
  [s0]="全新接入(安装面)" [s1]="team+learn(资源面)" [s2]="拆卡看板(流程面)"
  [s3]="OC驱动+成本账(自主面)" [s4]="学习闭环" [s5]="多项目隔离" [s6]="韧性·停脑(末位)"
  [s7]="partner协作" [s8]="统一 HITL 闭环" [s9]="声明→bundle→apply→回退"
)

in_csv() { case ",$1," in *",$2,"*) return 0;; esac; return 1; }
selected() { local s; for s in "${ORDER[@]}"; do
    [ -n "$ONLY" ] && ! in_csv "$ONLY" "$s" && continue
    [ -n "$SKIP" ] && in_csv "$SKIP" "$s" && continue
    echo "$s"; done; }

cap_val() { case "$1" in COCKPIT) echo $CAP_COCKPIT;; BRAIN) echo $CAP_BRAIN;;
    THIN) echo $CAP_THIN;; L2) echo $CAP_L2;; *) echo 0;; esac; }

# 依赖满足? echo missing caps(空=满足)
missing_deps() { local s="$1" cap miss=""
  for cap in ${DEPS[$s]}; do
    [ "$cap" = L2 ] && [ "$L2_LOCAL" = 1 ] && continue   # L2 转本机则不需远程
    [ "$(cap_val "$cap")" = 1 ] || miss="$miss $cap"
  done; echo "${miss# }"; }

echo "═══ Mode B 无人值守编排器 ═══"
preflight_probe
preflight_print
[ "$L2_LOCAL" = 1 ] && echo "  (--l2-local:s0 走本机安装,不需远程 L2)"
echo "  judge:$([ "$DO_JUDGE" = 1 ] && echo "开(独立 $PF_JUDGE_MODEL@8317)" || echo 关)"
echo "  actor 模型:$([ "$HEAVY_SONNET" = 1 ] && echo "轻场景 $LIGHT_MODEL · 判断力场景($HEAVY)sonnet" || echo "$LIGHT_MODEL(全)")"
echo

echo "── 执行计划 ──"
for s in $(selected); do
  miss="$(missing_deps "$s")"
  mdl="$LIGHT_MODEL"; { [ "$HEAVY_SONNET" = 1 ] && in_csv "$HEAVY" "$s"; } && mdl=sonnet
  printf "  %-3s %-32s %s\n" "$s" "${NOTE[$s]}" \
    "$([ -z "$miss" ] && echo "▶ 跑 [$mdl]" || echo "⏭ skip(缺:$miss)")"
done
echo

if [ "$LIST" = 1 ]; then echo "(--list:仅计划,未执行)"; exit 0; fi

BATCH="${BATCH_ARG:-all-$(date +%Y%m%d-%H%M%S)}"
BATCH_DIR="$HERE/../report/mode-b/$BATCH"
mkdir -p "$BATCH_DIR"
[ -n "$BATCH_ARG" ] && echo "(复用已有批次 $BATCH:选中场景清旧结果重跑)"
echo "批次:$BATCH  →  $BATCH_DIR"
export OC_JUDGE_MODEL="$PF_JUDGE_MODEL"
export E2E_CC_MODEL="${E2E_CC_MODEL:-$LIGHT_MODEL}" # 直接 claude -p 步与 act 共用已验证的轻量模型
[ "$L2_LOCAL" = 1 ] && export OC_S0_HOST=local

write_meta() { # <scen> <status> <reason>
  local dir="$BATCH_DIR/$1"; mkdir -p "$dir"
  printf '{"scenario":"%s","status":"%s","reason":"%s","deps":"%s","at":"%s"}\n' \
    "$1" "$2" "${3:-}" "${DEPS[$1]}" "$(date -Iseconds)" > "$dir/meta.json"
}

SCEN_TIMEOUT="${OC_SCEN_TIMEOUT:-1800}"
for s in $(selected); do
  miss="$(missing_deps "$s")"
  if [ -n "$miss" ]; then
    write_meta "$s" skipped "依赖缺失:$miss"
    echo "⏭  $s skip(缺 $miss)"; continue
  fi
  jdir="$(ls -d "$HERE/$s"-*/ 2>/dev/null | head -1)"
  if [ -z "$jdir" ] || [ ! -f "$jdir/journey.sh" ]; then
    write_meta "$s" skipped "无 journey.sh"; echo "⏭  $s skip(无 journey.sh)"; continue
  fi
  # 模型:--heavy-sonnet 下判断力场景用 sonnet,其余 haiku(用户决策 2026-07-15)
  if [ "$HEAVY_SONNET" = 1 ] && in_csv "$HEAVY" "$s"; then
    export OC_E2E_FORCE_MODEL="${OC_HEAVY_MODEL:-claude-sonnet-4-6}"; mdl="sonnet(重判断)"
  else export OC_E2E_FORCE_MODEL="$LIGHT_MODEL"; mdl="$LIGHT_MODEL"; fi
  echo "▶  $s ${NOTE[$s]} … [$mdl]"
  rm -rf "$BATCH_DIR/$s"   # 清旧结果,避免 rec 追加污染(复跑/重跑安全)
  write_meta "$s" ran ""
  export E2E_RUN_ID="$BATCH/$s"
  timeout "$SCEN_TIMEOUT" bash "$jdir/journey.sh" 2>&1 | sed "s/^/    [$s] /"
  rc=${PIPESTATUS[0]}
  [ "$rc" = 124 ] && echo "    [$s] ⚠ 场景超时(${SCEN_TIMEOUT}s)"

  # s6 停脑 → 无条件兜底拉回脑(幂等),再探活确认,防影响后续/留脑停
  if [ "$s" = s6 ]; then
    echo "    [s6] 兜底:确保脑容器恢复…"
    ( cd "$REPO" && docker start oc-brain-mcp oc-brain-mcp-orchestrator ) >/dev/null 2>&1 || true
    preflight_probe
    [ "$CAP_COCKPIT" = 1 ] && echo "    [s6] ✅ 脑已恢复" || echo "    [s6] ⚠ 脑未探到,请人工 checkup"
  fi

  # 独立 judge(场景跑完即判;失败不阻塞)
  if [ "$DO_JUDGE" = 1 ] && [ "$CAP_JUDGE" = 1 ]; then
    python3 "$HERE/lib/judge.py" "$BATCH_DIR/$s" 2>&1 | sed "s/^/    /"
  fi
done

echo; echo "═══ 汇总 ═══"
python3 "$HERE/lib/aggregate.py" "$BATCH_DIR"
agg_rc=$?
echo; echo "批次报告:$BATCH_DIR/SUMMARY.md"
exit $agg_rc
