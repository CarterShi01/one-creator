#!/usr/bin/env bash
# run-panorama.sh — 全景层(L5 / pN)的编排器。
#
# ## 为什么不并进 run-all.sh
#
# 两个理由,都不是洁癖:
#   ① **报告分桶**:sN 落 `report/mode-b/`,pN 落 `report/panorama/`
#      (`scenarios/README.md` 已经为「两处 mode-b 含义不同」警告过一次,不叠第三层歧义);
#   ② **别动正在用的东西**:`run-all.sh` 是 S 系列重跑要用的那把工具,
#      在它身上做 bucket 改造 = 把两件事的风险绑在一起。这里 60 行复用它的三个部件
#      (preflight / judge / aggregate),比改它便宜也更安全。
#
# ## 硬纪律:绝不与 run-all.sh 同时跑
#
# 两边都会创建/删除同一个成本门开关 `team/.cc-allow-headless`,并发时一边的 trap 会
# 把另一边的门删掉 → 对面的 actor 全被拒(F9 那条教训的同一形状)。**串行,不商量。**
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="${OC_E2E_LIVE_HOME:-/home/claude-user/workspace/one-creator}"
source "$HERE/lib/preflight.sh"

ONLY=""; SKIP=""; DO_JUDGE=1; LIST=0; BATCH_ARG=""
while [ $# -gt 0 ]; do
  case "$1" in
    --only) ONLY="$2"; shift 2;;
    --skip) SKIP="$2"; shift 2;;
    --no-judge) DO_JUDGE=0; shift;;
    --list) LIST=1; shift;;
    --batch) BATCH_ARG="$2"; shift 2;;
    *) echo "unknown arg: $1" >&2; exit 64;;
  esac
done

# 顺序 = 由便宜到贵、由地基到上层。p0 必须第一 —— 它不绿,后面几条的"三面一致"没有意义。
ORDER=(p0 p1 p2 p3 p4)
declare -A DEPS=(
  [p0]="COCKPIT THIN BROWSER PUBLIC"
  [p1]="COCKPIT THIN BROWSER"
  [p2]="COCKPIT BROWSER"
  [p3]="COCKPIT"
  [p4]="COCKPIT BROWSER"
)
declare -A NOTE=(
  [p0]="三面同真(零花费冒烟)" [p1]="一张卡的完整生命周期(四臂)"
  [p2]="用户维度串台猎杀(红队)" [p3]="两种分辨率(上下文编译)"
  [p4]="降级与负例(5 条不变量)"
)

in_csv() { case ",$1," in *",$2,"*) return 0;; esac; return 1; }
selected() { local s; for s in "${ORDER[@]}"; do
    [ -n "$ONLY" ] && ! in_csv "$ONLY" "$s" && continue
    [ -n "$SKIP" ] && in_csv "$SKIP" "$s" && continue
    echo "$s"; done; }
cap_val() { case "$1" in COCKPIT) echo $CAP_COCKPIT;; BRAIN) echo $CAP_BRAIN;;
    THIN) echo $CAP_THIN;; L2) echo $CAP_L2;; BROWSER) echo $CAP_BROWSER;;
    PUBLIC) echo $CAP_PUBLIC;; *) echo 0;; esac; }
missing_deps() { local s="$1" cap miss=""
  for cap in ${DEPS[$s]}; do [ "$(cap_val "$cap")" = 1 ] || miss="$miss $cap"; done
  echo "${miss# }"; }

echo "═══ 全景层(L5)编排器 ═══"
preflight_probe
preflight_print
echo "  judge:$([ "$DO_JUDGE" = 1 ] && echo "开(独立 $PF_JUDGE_MODEL@8317 = 腾讯 hy3)" || echo 关)"
echo
echo "── 执行计划 ──"
for s in $(selected); do
  miss="$(missing_deps "$s")"
  printf "  %-3s %-34s %s\n" "$s" "${NOTE[$s]}" \
    "$([ -z "$miss" ] && echo "▶ 跑" || echo "⏭ skip(缺:$miss)")"
done
echo
[ "$LIST" = 1 ] && { echo "(--list:仅计划,未执行)"; exit 0; }

BATCH="${BATCH_ARG:-all-$(date +%Y%m%d-%H%M%S)}"
BATCH_DIR="$HERE/../report/panorama/$BATCH"
mkdir -p "$BATCH_DIR"
echo "批次:$BATCH  →  $BATCH_DIR"
export OC_JUDGE_MODEL="$PF_JUDGE_MODEL"

SCEN_TIMEOUT="${OC_SCEN_TIMEOUT:-2400}"
for s in $(selected); do
  dir="$BATCH_DIR/$s"; mkdir -p "$dir"
  miss="$(missing_deps "$s")"
  meta() { printf '{"scenario":"%s","status":"%s","reason":"%s","deps":"%s","at":"%s"}\n' \
      "$s" "$1" "${2:-}" "${DEPS[$s]}" "$(date -Iseconds)" > "$dir/meta.json"; }
  if [ -n "$miss" ]; then meta skipped "依赖缺失:$miss"; echo "⏭  $s skip(缺 $miss)"; continue; fi
  jdir="$(ls -d "$HERE/$s"-*/ 2>/dev/null | head -1)"
  if [ -z "$jdir" ] || [ ! -f "$jdir/journey.sh" ]; then
    meta skipped "无 journey.sh"; echo "⏭  $s skip(无 journey.sh)"; continue; fi
  echo "▶  $s ${NOTE[$s]} …"
  rm -f "$dir/results.jsonl"
  meta ran ""
  export E2E_RUN_ID="$BATCH/$s"
  timeout "$SCEN_TIMEOUT" bash "$jdir/journey.sh" 2>&1 | sed "s/^/    [$s] /"
  [ "${PIPESTATUS[0]}" = 124 ] && echo "    [$s] ⚠ 场景超时(${SCEN_TIMEOUT}s)"
  if [ "$DO_JUDGE" = 1 ] && [ "$CAP_JUDGE" = 1 ] && [ -d "$dir/steps" ]; then
    python3 "$HERE/lib/judge.py" "$dir" 2>&1 | sed "s/^/    /"
  fi
done

echo; echo "═══ 汇总 ═══"
python3 "$HERE/lib/aggregate.py" "$BATCH_DIR"
rc=$?
echo; echo "批次报告:$BATCH_DIR/SUMMARY.md"
exit $rc
