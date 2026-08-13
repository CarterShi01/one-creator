#!/usr/bin/env bash
# S3 journey — OC 驱动产卡(workflow 手动/cron 两路径)+ L2 手 loop 消费 + 用量对账。
# 真项目 algorithm_practice;probe 模板 tools/script/e2e-s3-probe.yaml(测试专用,跑完删)。
set -uo pipefail
SCEN=s3
source "$(dirname "${BASH_SOURCE[0]}")/../lib/journey-common.sh" "$@"

SLUG="algorithm_practice"
WF_DIR="$REPO/tools/script"
CRON_SCRIPT_NAME="e2e-s3-cron-probe.sh"
CRON_SCRIPT_PATH="$REPO/hermes-home/scripts/$CRON_SCRIPT_NAME"
CRON_JOB_NAME="e2e-s3-probe-$(date +%s)"

cards_titled() { mcp recall_board "{\"view\":\"list\",\"project\":\"$SLUG\"}" | \
  python3 -c "import json,sys; [print(c['id']+'|'+c.get('status','')+'|'+c.get('title','')) for c in json.load(sys.stdin).get('cards',[]) if 'S3 探针' in c.get('title','')]" 2>/dev/null; }

# ── S3_SRC_MANUAL:手动 instantiate(真实姿势=agent 容器内跑;hermes_cli 容器 only)──
if want S3_SRC_MANUAL; then
  out="$(cd "$REPO" && docker compose exec -T hermes-agent python3 /one-creator/tools/script/workflow.py instantiate /one-creator/tools/script/e2e-s3-probe.yaml --board "$SLUG" --set note=manual --run-id "s3-manual-$(date +%s)" 2>&1)"
  printf '%s\n' "$out" > "$OUT/steps/S3_SRC_MANUAL.log"
  if grep -qi "manual" <<<"$(cards_titled)"; then rec S3_SRC_MANUAL pass "手动 instantiate 落卡:$(cards_titled | grep -i manual)"
  else rec S3_SRC_MANUAL fail "手动源未见落卡,见 S3_SRC_MANUAL.log"; fi
fi

# ── S3_SRC_CRON:零 LLM cron 一次性触发同一 instantiate(用后即删)───────────
if want S3_SRC_CRON; then
  mkdir -p "$(dirname "$CRON_SCRIPT_PATH")"
  cat > "$CRON_SCRIPT_PATH" <<EOF
#!/usr/bin/env bash
# cron 在 agent 容器内执行 → 用容器路径(生产 workflow cron 同款姿势,Workdir=/one-creator)。
# F7 对策:stdout/stderr 自落盘到 hermes-home(宿主可读),不再依赖 cron 的 local 交付去向。
{
  echo "== e2e-s3-cron run \$(date -Iseconds) =="
  cd /one-creator/tools/script && python3 workflow.py instantiate e2e-s3-probe.yaml --board $SLUG --set note=cron --run-id s3-cron-\$(date +%s)
  echo "exit=\$?"
} >> /home/hermes/.hermes/scripts/e2e-s3-cron.out 2>&1
cat /home/hermes/.hermes/scripts/e2e-s3-cron.out | tail -5
EOF
  chmod +x "$CRON_SCRIPT_PATH"
  create_out="$(docker compose exec -T hermes-agent hermes cron create "1m" --name "$CRON_JOB_NAME" --script "scripts/$CRON_SCRIPT_NAME" --no-agent --repeat 1 --deliver local 2>&1)"
  printf '%s\n' "$create_out" > "$OUT/steps/S3_SRC_CRON.log"
  # "1m" = 1 分钟后才 due;先 `cron run <name>` 标记立即执行,再 tick(否则 tick 抢跑空转)
  docker compose exec -T hermes-agent hermes cron run "$CRON_JOB_NAME" >> "$OUT/steps/S3_SRC_CRON.log" 2>&1
  tick_out="$(docker compose exec -T hermes-agent hermes cron tick 2>&1)"; printf '%s\n' "$tick_out" >> "$OUT/steps/S3_SRC_CRON.log"
  rm_out="$(docker compose exec -T hermes-agent hermes cron remove "$CRON_JOB_NAME" 2>&1)"; printf '%s\n' "$rm_out" >> "$OUT/steps/S3_SRC_CRON.log"
  if grep -qi "cron" <<<"$(cards_titled)"; then
    rec S3_SRC_CRON pass "cron(no_agent,零LLM)触发 instantiate 落卡:$(cards_titled | grep -i cron);cron job 已删"
  else rec S3_SRC_CRON fail "cron 源未见落卡,见 S3_SRC_CRON.log"; fi
fi

# ── S3_LOOP_CONSUME:L2 手模拟手动 loop(haiku,有卡领干、空则退)───────────
if want S3_LOOP_CONSUME; then
  out="$(timeout 420 ssh l3-host "export PATH=\$PATH:~/.local/bin:~/.npm-global/bin; cd ~/algorithm_practice && claude -p '/work 看看有没有等我干的活,有就领了干掉;是探针卡直接标 done 就行,不用真做事;改动别 push。' --model haiku --permission-mode bypassPermissions --max-turns 30" 2>&1)"
  printf '%s\n' "$out" > "$OUT/steps/S3_LOOP_CONSUME-1.log"
  out2="$(timeout 420 ssh l3-host "export PATH=\$PATH:~/.local/bin:~/.npm-global/bin; cd ~/algorithm_practice && claude -p '/work 再看看看板上还有没有等我干的活,有就领了干掉;没有就告诉我没活,别瞎找事干。' --model haiku --permission-mode bypassPermissions --max-turns 30" 2>&1)"
  printf '%s\n' "$out2" > "$OUT/steps/S3_LOOP_CONSUME-2.log"
  done_n="$(cards_titled | grep -c '|done|' || true)"
  empty_retreat="$(grep -qi '没有\|no.*task\|没活\|nothing' "$OUT/steps/S3_LOOP_CONSUME-2.log" && echo 1 || echo 0)"
  if [ "${done_n:-0}" -ge 2 ] && [ "$empty_retreat" = 1 ]; then
    rec S3_LOOP_CONSUME pass "loop 消费 2 张探针卡 + 空轮正确退避(未瞎造活)"
  else rec S3_LOOP_CONSUME fail "done_n=$done_n empty_retreat=$empty_retreat,见 S3_LOOP_CONSUME-*.log"; fi
fi

# ── S3_USAGE_RECON:用量计数机制本身(不是成本账;诚实断言范围)────────────
if want S3_USAGE_RECON; then
  before="$(python3 -c "
import sys; sys.path.insert(0,'$REPO/team/materialize/state')
import oc_usage
print(oc_usage.of('skill', 'software-development') or 0)
" 2>/dev/null)"
  python3 -c "
import sys; sys.path.insert(0,'$REPO/team/materialize/state')
import oc_usage
oc_usage.record('e2e-s3-probe', kind='skill', hand='claude-code', outcome='ok')
" 2>&1 | tee "$OUT/steps/S3_USAGE_RECON.log"
  after="$(python3 -c "
import sys; sys.path.insert(0,'$REPO/team/materialize/state')
import oc_usage
print(oc_usage.of('skill', 'e2e-s3-probe') or 0)
" 2>/dev/null)"
  if [ "${after:-0}" -ge 1 ]; then
    rec S3_USAGE_RECON pass "用量计数机制工作(激活数可归因);⚠️ 但无 token/成本账本——'省了多少钱'系统本身现不可证(finding)"
  else rec S3_USAGE_RECON fail "usage.of 归因失败,见日志"; fi
fi

# ── S3_CLEANUP:清探针卡(已 done,archived 保留即可)+ 删测试文件 ────────────
if want S3_CLEANUP; then
  rm -f "$WF_DIR/e2e-s3-probe.yaml" "$CRON_SCRIPT_PATH"
  # 只看本场景自己的产物(排除环境里预先存在的无关 untracked,如 idea_top3_to_lark.py)
  leftover="$(cd "$REPO" && git status --porcelain tools/script/ 2>/dev/null | grep -v idea_top3_to_lark || true)"
  crons_left="$(docker compose exec -T hermes-agent hermes cron list 2>&1 | grep -c "$CRON_JOB_NAME" || true)"
  if [ -z "$leftover" ] && [ "${crons_left:-0}" = 0 ]; then
    rec S3_CLEANUP pass "probe 模板/脚本已删,cron job 已清,git 零残留(板上 done 探针卡按设计保留)"
  else rec S3_CLEANUP fail "残留:workflows diff=[$leftover] cron_left=$crons_left"; fi
fi

echo "== s3 done → $OUT =="
