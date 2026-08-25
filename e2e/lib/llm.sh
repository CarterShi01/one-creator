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
  # ★ 新架构(ADR 0091):命令面由 MCP prompts 提供(oc-app server),不再是本地文件。
  #   /do /next /work 等是 prompts/list 返回的 11 条 prompt —— 只要 oc-app 注册了就有。
  #   旧的 plugins/one-creator/commands/do.md 路径在 2026-08-25 之后已退役。
  #   llm_fetch_prompt() 从 server 现场拉取 prompt,保证测的是 live 版本不是缓存副本。
  if ! claude mcp list 2>/dev/null | grep -q "oc-app"; then
    echo "✗ 这台机器没注册 oc-app MCP server —— 模型拿不到 Contexture 网关工具和命令 prompts。"
    echo "  注册:claude mcp add oc-app --transport http http://\${OC_TS_IP:-127.0.0.1}:8932/mcp --header 'Authorization: Bearer \$OC_TOKEN'"
    return 1
  fi
  return 0
}

# llm_fetch_prompt <name> → 从 oc-app MCP server 拿命令 prompt 文本(模拟交互模式的 prompts/get 注入)
# 输出到 stdout；失败时输出空串并 return 1。
# 用途:在 claude -p 中模拟用户在交互模式里输入 /do /work 等 MCP prompt 命令。
llm_fetch_prompt() {
  local name="$1"
  local ep="${OC_E2E_EP_ORCH:-http://${OC_TS_IP:-127.0.0.1}:8932/mcp}"
  local token="${OC_APP_TOKEN:-${OC_E2E_TOKEN:-}}"
  python3 - "$ep" "$name" "$token" <<'PY'
import sys, json, os
sys.path.insert(0, os.path.join(os.path.dirname(sys.argv[0]), "../../e2e/lib"))
# Inline the SSE call to avoid path dependency
import urllib.request

endpoint, name, token = sys.argv[1], sys.argv[2], sys.argv[3]

def _post(endpoint, payload, session=None):
    body = json.dumps(payload).encode()
    headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    if token: headers["Authorization"] = "Bearer " + token
    if session: headers["mcp-session-id"] = session
    req = urllib.request.Request(endpoint, data=body, headers=headers, method="POST")
    resp = urllib.request.urlopen(req, timeout=15)
    sid = resp.headers.get("mcp-session-id")
    ctype = (resp.headers.get("Content-Type") or "").lower()
    try:
        if "text/event-stream" not in ctype:
            return sid, json.loads(resp.read().decode("utf-8", "replace") or "null")
        for bline in resp:
            line = bline.decode("utf-8", "replace").strip()
            if line.startswith("data:"):
                chunk = line[5:].strip()
                if chunk and chunk != "[DONE]":
                    try: return sid, json.loads(chunk)
                    except: continue
        return sid, None
    finally:
        resp.close()

try:
    sid, init = _post(endpoint, {"jsonrpc":"2.0","id":1,"method":"initialize","params":{
        "protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"llm-test","version":"1"}}})
    if not init or "result" not in init: sys.exit(1)
    _, pmsg = _post(endpoint, {"jsonrpc":"2.0","id":2,"method":"prompts/get",
        "params":{"name": name, "arguments":{}}}, session=sid)
    msgs = (pmsg or {}).get("result", {}).get("messages", [])
    text = msgs[0].get("content", {}).get("text", "") if msgs else ""
    if text: print(text)
    else: sys.exit(1)
except Exception as e:
    print(f"# llm_fetch_prompt failed: {e}", file=sys.stderr)
    sys.exit(1)
PY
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

# llm_calls — 手侧实际调用的所有工具名,按时间顺序一行一个。
# MCP 工具名去掉前缀(mcp__<server>__<name> → <name>),非 MCP 工具原样输出。
# 对于 Contexture 网关工具(contexture_invoke*),同时输出 ref 参数使断言可按业务 ref 检查。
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
            inp = block.get("input") or {}
            if name.startswith("mcp__"):
                rest=name[len("mcp__"):]
                short=rest.split("__",1)[1] if "__" in rest else rest
                # For contexture_invoke*, also emit the business ref
                if short.startswith("contexture_invoke") and "ref" in inp:
                    print(short)
                    print(inp["ref"])
                else:
                    print(short)
            else:
                # For ReadMcpResourceTool, emit the URI as well
                if name in ("ReadMcpResourceTool", "ListMcpResourcesTool") and "uri" in inp:
                    print(name)
                    print(inp["uri"])
                else:
                    print(name)' "$LLM_OUT"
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
