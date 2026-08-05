#!/usr/bin/env bash
# calls.sh — 调用序列的记录与断言(旅程 e2e 的第一类断言)。
#
# ## 为什么需要它
#
# 一条旅程的正确性,**不只看最终状态,更要看它是怎么到那儿的**。
# 最终状态相同但路径不同,后果完全不同 —— 一条旅程如果绕开 `work_pending`
# 自己扫评论,状态可能一样,但**座舱那一面拿不到同样的结果**,
# 那是两个面分叉的开始,而它在状态断言下**是隐形的**。
#
# 这一类断言同时是「怎么让 LLM 精准调用」的答案:你没法让模型永远听话,
# 但你可以让不听话**当场变红**,并且知道它是在哪一步偏的。
#
# 数据源是 `brain-mcp/gate/tool_audit.py` 的 `tool-calls.jsonl`(默认关,
# 由 `calls_begin` 打开)。它记工具名与结果,**不记参数** —— 断言因此
# 只能验"调了什么、什么顺序",验不了"参数对不对"。那是刻意的:
# 参数里有卡正文与答复文本,记了就是第二个数据驻留面。

# ⚠️ **审计跑在 brain-mcp 容器里,不在这个 shell 里。**
#    第一版这里 `export OC_TOOL_AUDIT=1` 然后写本机 tmp 文件 —— 那个开关到不了容器,
#    于是序列**恒为空**,而 `calls_forbid` 在空序列上是**恒过**的:
#    一条永远绿的禁忌断言,比没有断言更坏。
#    所以:落点是 hermes-home(容器 bind-mount 的同一份),开关由部署侧给
#    (compose 的 `OC_TOOL_AUDIT=1`),这里只**读**,并在没开时**大声跳过**。
_REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
: "${OC_TOOL_AUDIT_LOG:=$_REPO_ROOT/hermes-home/audit/tool-calls.jsonl}"
export OC_TOOL_AUDIT_LOG

_CALLS_MARK=0
CALLS_ARMED=0

# calls_begin — 记下当前水位。**不清空文件**(那是活服务的日志,别人的会话也在写)。
calls_begin() {
  if [ -f "$OC_TOOL_AUDIT_LOG" ]; then
    _CALLS_MARK="$(wc -l < "$OC_TOOL_AUDIT_LOG" | tr -d ' ')"
    CALLS_ARMED=1
  else
    _CALLS_MARK=0
    CALLS_ARMED=0
  fi
}

# calls_armed — 序列断言到底能不能做。**不能做时必须说出来,不许静默恒过。**
calls_armed() {
  [ "$CALLS_ARMED" = "1" ] && return 0
  echo "调用审计未开启(容器侧需 OC_TOOL_AUDIT=1,落点 $OC_TOOL_AUDIT_LOG)——序列断言跳过,不当作通过"
  return 1
}

calls_end() { :; }

# calls_seq — 本次旅程期间的工具名,按时间顺序,一行一个。
calls_seq() {
  [ -f "$OC_TOOL_AUDIT_LOG" ] || return 0
  python3 -c '
import json,sys
path, mark = sys.argv[1], int(sys.argv[2])
for i, line in enumerate(open(path, encoding="utf-8")):
    if i < mark: continue
    line=line.strip()
    if not line: continue
    try: print(json.loads(line)["tool"])
    except Exception: pass' "$OC_TOOL_AUDIT_LOG" "$_CALLS_MARK"
}

# calls_expect <tool...> — 这些工具**都被调过**(不要求相邻,只要求出现)。
calls_expect() {
  local missing=() t
  local seq; seq="$(calls_seq)"
  for t in "$@"; do
    printf '%s\n' "$seq" | grep -qxF "$t" || missing+=("$t")
  done
  if [ ${#missing[@]} -gt 0 ]; then
    echo "缺少调用:${missing[*]}(实际序列:$(printf '%s' "$seq" | tr '\n' '>' ))"
    return 1
  fi
}

# calls_forbid <tool...> — 这些工具**一次都不许出现**。
#
# 这是本文件里最有价值的一条:它守的是「绕开唯一真相」这类偏离。
# 例:`/next` 直接调 `agent_run_approve` 而不是 `work_respond` —— 卡的状态会变对,
# 但答复没经过 Kanban,座舱那一面看不到,两个面当场分叉。
calls_forbid() {
  local hit=() t
  local seq; seq="$(calls_seq)"
  for t in "$@"; do
    printf '%s\n' "$seq" | grep -qxF "$t" && hit+=("$t")
  done
  if [ ${#hit[@]} -gt 0 ]; then
    echo "调用了禁止的工具:${hit[*]} —— 它绕开了唯一真相,另一个面拿不到同样结果"
    return 1
  fi
}

# calls_order <a> <b> — a 的**首次**调用必须早于 b 的首次调用。
#
# 用来钉住"对账永远先于正文"「预览只读、确认后才领卡」这类顺序纪律 ——
# 它们今天只写在 prompt 里,而写在提示词里的纪律会被省略。
calls_order() {
  python3 - "$OC_TOOL_AUDIT_LOG" "$1" "$2" <<'PY'
import json, sys
path, first, second = sys.argv[1], sys.argv[2], sys.argv[3]
seq = []
try:
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if line:
            try: seq.append(json.loads(line)["tool"])
            except Exception: pass
except FileNotFoundError:
    pass
ia = seq.index(first) if first in seq else -1
ib = seq.index(second) if second in seq else -1
if ia < 0:
    print(f"{first} 从未被调用");  sys.exit(1)
if ib < 0:
    print(f"{second} 从未被调用"); sys.exit(1)
if ia >= ib:
    print(f"顺序错了:{first}(#{ia})应当早于 {second}(#{ib});实际 {'>'.join(seq)}")
    sys.exit(1)
PY
}

# calls_count <tool> — 打印某个工具被调了几次。
#
# 用来抓"重复调用":同一会话里多次 `/do` 每次都重读 roster,是 context 污染的
# 主要来源,而它在功能上完全正常 —— 只有计数看得见。
calls_count() {
  calls_seq | grep -cxF "$1" || true
}
