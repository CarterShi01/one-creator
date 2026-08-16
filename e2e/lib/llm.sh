#!/usr/bin/env bash
# llm.sh — L6:用**真模型**跑一条旅程(`claude -p`),并把它实际做了什么解出来。
#
# ## 它验的是 L4 验不到的那一半
#
#   L4(脚本直调 MCP)  → **系统能不能**       零 token
#   L6(claude -p)      → **模型会不会**       真 token
#
# 两者不可互相替代:L4 全绿而 L6 红 = prompt 写得不对;
# L6 全绿而 L4 红 = 模型碰巧绕过去了(换个模型/换个措辞就不灵)。
#
# ## 成本纪律(不是建议,是这一层能不能长期存在的前提)
#
# 1. **尊重既有的闸**:`cc.sh` 的 headless toggle 是创始人控制的**预算闸**。
#    OFF 时 `llm_available` 返回假,旅程**明确跳过并说明** —— **绝不自己打开**。
# 2. **`ANTHROPIC_API_KEY` 必须不存在**(ADR 0018 的计费坑:它存在时 claude 会
#    优先按 API 计费而不是走订阅)。存在就拒跑,不是警告。
# 3. **禁止 `--dangerously-skip-permissions`**。用 `--allowedTools` 白名单,
#    越界即中止 —— 那正是我们要观察的行为,不是要绕过的障碍。
# 4. 每次跑都打印 `total_cost_usd`。**成本本身是一条断言**(防 prompt 膨胀)。

: "${OC_E2E_LLM_MAX_TURNS:=30}"
: "${OC_E2E_LLM_MAX_BUDGET_USD:=2.00}"

# llm_available — 能不能跑真模型。**不能跑时把原因说清楚**,不静默跳过。
llm_available() {
  local root; root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
  if [ -n "${ANTHROPIC_API_KEY:-}" ]; then
    echo "✗ 检测到 ANTHROPIC_API_KEY —— claude 会优先按 API 计费而不是走订阅(ADR 0018)。unset 后再跑。"
    return 1
  fi
  command -v claude >/dev/null 2>&1 || { echo "✗ 没有 claude CLI"; return 1; }
  [ -f "$HOME/.claude/.credentials.json" ] || { echo "✗ claude 未登录(订阅登录态不在)"; return 1; }
  local budget_gate="${OC_E2E_HEADLESS_GATE:-$HOME/.oc/allow-headless-e2e}"
  if [ ! -f "$budget_gate" ]; then
    echo "✗ headless E2E 预算闸是 OFF:$budget_gate"
    echo "  —— 这一层**不会自己打开它**,打开是人的显式动作。"
    return 1
  fi
  # ★ 这两条是第一次真跑时撞出来的:核心机**不是一只手** —— 它是脑宿主。
  #   没有这两个检查,旅程会跑出「成本 $0、序列为空、几条断言莫名其妙红」的结果,
  #   而真相是模型根本没拿到命令、也连不上脑。**看起来像功能坏了,其实是环境没装。**
  #   两者的处置完全不同,所以必须分开报。
  local plugin_root="${OC_CC_PLUGIN_ROOT:-$HOME/.claude/plugins/one-creator}"
  if [ ! -f "$plugin_root/commands/do.md" ] && [ ! -f "$plugin_root/commands/next.md" ]; then
    echo "✗ 这台机器没有装 OC plugin 命令面($plugin_root/commands/do.md 不在)。"
    echo "  装:oc sync"
    return 1
  fi
  if ! claude mcp list 2>/dev/null | grep -q brain-mcp; then
    echo "✗ 这台机器没注册 brain-mcp —— 模型拿不到任何 work_* 工具。"
    echo "  注册:claude mcp add brain-mcp --transport http http://\$OC_TS_IP:8932/mcp"
    return 1
  fi
  return 0
}

# llm_run <cwd> <allowed-tools> <prompt>  → 把 stream-json 落到 $LLM_OUT
#
# `--output-format stream-json --verbose` 让每一步都可解析(工具调用**带参数**),
# 这正是 L6 比 tool_audit 强的地方:tool_audit 不记参数(那是刻意的数据驻留纪律),
# 而这里是本机测试进程自己的输出,可以看全。
llm_run() {
  local cwd="$1" tools="$2" prompt="$3"
  if [ -d "$cwd/.git" ] && [ -n "$(git -C "$cwd" remote 2>/dev/null)" ]; then
    echo "llm_run: REFUSED: cwd has a git remote: $cwd" >&2
    LLM_RC=3; export LLM_RC; return 0
  fi
  LLM_OUT="$(mktemp)"
  ( cd "$cwd" && timeout "${OC_E2E_LLM_TIMEOUT:-600}" claude -p "$prompt" \
      --output-format stream-json --verbose \
      --permission-mode acceptEdits \
      --allowedTools "$tools" \
      --max-turns "$OC_E2E_LLM_MAX_TURNS" \
      --max-budget-usd "$OC_E2E_LLM_MAX_BUDGET_USD" ) > "$LLM_OUT" 2>&1
  LLM_RC=$?
  export LLM_OUT LLM_RC
  return 0        # 非零退出交给断言判,不在这里中断旅程
}

# llm_calls — 手侧实际调用的 MCP 工具名,按时间顺序一行一个。
llm_calls() {
  python3 -c '
import json,sys
for line in open(sys.argv[1], encoding="utf-8", errors="replace"):
    line=line.strip()
    if not line.startswith("{"): continue
    try: ev=json.loads(line)
    except Exception: continue
    msg = ev.get("message") or {}
    for block in (msg.get("content") or []):
        if isinstance(block, dict) and block.get("type")=="tool_use":
            name=str(block.get("name") or "")
            if name.startswith("mcp__"):
                rest=name[len("mcp__"):]
                print(rest.split("__",1)[1] if "__" in rest else rest)' "$LLM_OUT"
}

# llm_call_args <tool> — 某个工具**每次调用的参数**(一行一个 JSON)。
#
# ★ 这是 L6 独有的能力。`tool_audit` 刻意不记参数(参数里有卡正文/答复文本,
#   记了就是第二个数据驻留面),所以「`work_next` 传的 project 是不是锚里那个」
#   这类断言**只有 L6 做得了**。
llm_call_args() {
  python3 -c '
import json,sys
want=sys.argv[2]
for line in open(sys.argv[1], encoding="utf-8", errors="replace"):
    line=line.strip()
    if not line.startswith("{"): continue
    try: ev=json.loads(line)
    except Exception: continue
    for block in ((ev.get("message") or {}).get("content") or []):
        if isinstance(block, dict) and block.get("type")=="tool_use":
            name=str(block.get("name") or "")
            if name.endswith("__"+want) or name==want:
                print(json.dumps(block.get("input") or {}, ensure_ascii=False))' "$LLM_OUT" "$1"
}

# llm_cost — 本次的花费(美元)。取不到打印 0。
llm_cost() {
  python3 -c '
import json,sys
cost=0.0
for line in open(sys.argv[1], encoding="utf-8", errors="replace"):
    line=line.strip()
    if not line.startswith("{"): continue
    try: ev=json.loads(line)
    except Exception: continue
    if ev.get("type")=="result":
        cost=float(ev.get("total_cost_usd") or 0)
print(f"{cost:.4f}")' "$LLM_OUT"
}

# llm_text — 最终回复正文(给人看的断言用)。
llm_text() {
  python3 -c '
import json,sys
out=""
for line in open(sys.argv[1], encoding="utf-8", errors="replace"):
    line=line.strip()
    if not line.startswith("{"): continue
    try: ev=json.loads(line)
    except Exception: continue
    if ev.get("type")=="result":
        out=str(ev.get("result") or "")
print(out)' "$LLM_OUT"
}

# llm_cost_under <上限美元> — 成本断言。**防 prompt 膨胀**:
# 功能没坏但每次贵了一倍,今天不会有任何东西红。
llm_cost_under() {
  python3 -c '
import sys
got, cap = float(sys.argv[1]), float(sys.argv[2])
if got > cap:
    print(f"成本超标:${got:.4f} > 声明的 ${cap:.4f} —— prompt 或 roster 展开可能膨胀了")
    sys.exit(1)
print(f"成本 ${got:.4f}/${cap:.4f}")' "$(llm_cost)" "$1"
}
