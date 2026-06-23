#!/usr/bin/env bash
# oc-cc-worker —— OC 内容情报【自治 CC 手】(ADR 0042,决策 A:用 claude -p 当自治 worker)。
#
# 背景:read/analyze 步用 researcher 角色 = 外部 CC 手,卡经 bridge hold 住等手认领;没手在线就干等。
# 本脚本 = 常驻 `claude -p`,反复领 oc-content 上等手的卡并做完(work_next→context→signal done),
# 让分析全自治、不用人坐在 CC 前。evolve 步是脑原生(oc-revolution),由脑跑(已切 brain-model 提速)。
#
# 前置:① claude 已 `claude mcp add brain-mcp --transport http http://<OC_TS_IP>:8930/mcp`(手面);
#       ② claude 已认证。用法:OC_WORKER_INTERVAL=30 ./cc_worker.sh   (Ctrl-C 停)。
set -uo pipefail
BOARD="${OC_WORKER_BOARD:-oc-content}"
INTERVAL="${OC_WORKER_INTERVAL:-30}"
MODEL="${OC_WORKER_MODEL:-claude-sonnet-4-6}"
MAX_TURNS="${OC_WORKER_MAX_TURNS:-40}"

read -r -d '' BRIEF <<EOF || true
你是 OC 内容情报 worker 手。把 board="$BOARD" 上【等你认领】的卡全部做完,然后结束。
每一轮:
1) 调 work_next(board="$BOARD") 列出等你的卡(取 id + run_id)。若返回空/无卡 → 直接回复"无卡"并结束。
2) 对每张卡:work_context(task_id=<id>, board="$BOARD") 读全文(含入站层已抽取的 source_text)。
3) 按卡 body 的指示做这一步:
   · read  = 读懂素材 + 甄别它对"一人公司 AI 操作系统 OC"有没有借鉴价值(有/弱/无 + 一句理由),输出结构化摘要。
   · analyze = 提炼可迁移到 OC 的具体点(机制/做法)+ OC 主轴自查(Hermes 单编排/board 单写者/glue-only/不锁死)。
   产出要具体、不泛泛,直接写进 result。
4) 调 work_signal(task_id=<id>, run_id=<run_id>, sig="done", project="$BOARD", result=<你的产出>)。
5) 回到第 1 步,直到 work_next 无卡。

工具须知:work_next/work_context/work_signal 是 brain-mcp 的 deferred 工具——若没直接出现在工具列表,
先用 ToolSearch 搜这些【新意图名】加载;旧名 my_work / kanban_* / signal 已全部重命名,搜不到是正常的。
回写卡只能用 work_signal(桥做原生 complete),不要直接 complete。撞不可逆/花钱/删数据 → work_signal sig="blocked"。
EOF

echo "oc-cc-worker: 轮询 board=$BOARD 每 ${INTERVAL}s(claude -p,model=$MODEL,max-turns=$MAX_TURNS)"
while true; do
  ts="$(date '+%H:%M:%S' 2>/dev/null || echo '?')"
  out="$(claude -p "$BRIEF" --model "$MODEL" --permission-mode bypassPermissions --max-turns "$MAX_TURNS" 2>&1 | tail -2)"
  echo "[$ts] $out"
  sleep "$INTERVAL"
done
