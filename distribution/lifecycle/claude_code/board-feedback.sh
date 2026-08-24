#!/usr/bin/env bash
# UserPromptSubmit hook — P4:在 OC 仓里把看板的【增量变化】(刚完成的卡 / 待你 YES 的 blocked 卡)
# 顺手注入当前 CC 会话,让你不用只盯飞书。纯**只读**查 OC App，按 board
# 维护 last-seen,只报"自上次以来新出现"的;默认 60s 限流(OC_BOARD_POLL_MIN_INTERVAL 改),所以多数
# prompt 是一次文件读即返回、零延迟。冷启动只建 baseline 不把存量当"新"。
#
# 测试:设 OC_BOARD_POLL_FIXTURE=<json 文件>(内容同 project-board-summary 返回:{"cards":[{id,status,title}]})
# 跳过真 MCP 查询,确定性验 diff/冷启动/限流。
set -euo pipefail

# gate-B(#1):board 有活卡才激活,否则静默(= 原生 CC)。helper 由 projector 装到 hooks/lib/oc-gate.py。
SCRIPT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
_OC_GATE="$SCRIPT_ROOT/lib/oc-gate.py"
if command -v python3 >/dev/null 2>&1 && [ -f "$_OC_GATE" ]; then
  python3 "$_OC_GATE" || exit 0
else
  [ "${OC_SESSION:-}" = "1" ] || exit 0
fi
command -v python3 >/dev/null 2>&1 || exit 0

python3 - "$SCRIPT_ROOT/lib" "$SCRIPT_ROOT/../policy" 2>/dev/null <<'PY' || exit 0
import json, os, sys, time, urllib.request

# 1) board slug + 该项目 .oc/ 目录:复用 oc_project(与 oc-gate/squad_gate/session-start 同一份判据,
#    DRY)。之前这里自带一份"从 cwd 上溯找 .oc/project"的重实现,与 oc_project.oc_slug()(只认精确
#    cwd,不上溯)判据不一致;因为 gate-B 已先用 oc_slug 把关,这份上溯分支其实永远走不到 —— 死代码,
#    删掉重实现,直接复用同一份(2026-08-07)。
for path in sys.argv[1:]:
    if os.path.isdir(path):
        sys.path.insert(0, path)
import oc_project
board = oc_project.oc_slug()
if not board:
    raise SystemExit(0)
ocdir = oc_project.oc_dir(board)

# 2) last-seen + 限流(ADR 0041:per-project 缓存住 <repo>/.oc/;无锚目录兜底手侧)
seen_path = (os.path.join(ocdir, "board-seen.json") if ocdir
             else os.path.expanduser(f"~/.oc-board-seen-{board}.json"))
try:
    state = json.load(open(seen_path, encoding="utf-8"))
except Exception:
    state = {}
cold = not state
now = int(time.time())
min_iv = int(os.environ.get("OC_BOARD_POLL_MIN_INTERVAL", "60"))
if not cold and (now - int(state.get("ts", 0))) < min_iv:
    raise SystemExit(0)

# 3) 取 board 卡(测试用 fixture 跳过真 MCP;否则查 OC App）
def query_cards():
    fx = os.environ.get("OC_BOARD_POLL_FIXTURE")
    if fx:
        return json.load(open(fx, encoding="utf-8"))
    try:
        cfg = json.load(open(os.path.expanduser("~/.claude.json"), encoding="utf-8"))
        base = os.environ.get("OC_APP_BASE_URL", "").rstrip("/")
        url = (base + "/mcp") if base else cfg.get("mcpServers", {}).get("oc-app", {}).get("url", "")
    except Exception:
        url = ""
    if not url:
        return None
    def post(payload, sid=None):
        hdr = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        if sid:
            hdr["mcp-session-id"] = sid
        req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=hdr, method="POST")
        r = urllib.request.urlopen(req, timeout=6)
        sid2 = r.headers.get("mcp-session-id")
        ctype = (r.headers.get("Content-Type") or "").lower()
        msg = None
        if "text/event-stream" in ctype:
            for ln in r:
                ln = ln.decode("utf-8", "replace").strip()
                if ln.startswith("data:"):
                    c = ln[5:].strip()
                    if c and c != "[DONE]":
                        try:
                            msg = json.loads(c); break
                        except Exception:
                            pass
        else:
            try:
                msg = json.loads(r.read().decode("utf-8", "replace"))
            except Exception:
                msg = None
        r.close()
        return sid2, msg
    sid, _ = post({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                   "params": {"protocolVersion": "2024-11-05", "capabilities": {},
                              "clientInfo": {"name": "oc-hook", "version": "1"}}})
    try:
        post({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}}, sid)
    except Exception:
        pass
    _, m = post({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                 "params": {"name": "work-execution/project-board-summary", "arguments": {"project": board}}}, sid)
    if not m or "result" not in m:
        return None
    txt = "".join(c.get("text", "") for c in m["result"].get("content", []) if c.get("type") == "text")
    try:
        return json.loads(txt)
    except Exception:
        return None

data = query_cards()
if not data:
    raise SystemExit(0)
cards = data.get("cards", [])
done = {c["id"] for c in cards if c.get("status") == "done"}
blocked = [c for c in cards if c.get("status") == "blocked"]

# 4) 总是先更新 baseline(避免重复报);冷启动到此为止(不把存量当"新")
new_state = {"ts": now, "done": sorted(done), "blocked": sorted(c["id"] for c in blocked)}
json.dump(new_state, open(seen_path, "w", encoding="utf-8"))
if cold:
    raise SystemExit(0)

# 5) 算增量
new_done = done - set(state.get("done", []))
prev_blk = set(state.get("blocked", []))
new_blk = [c for c in blocked if c["id"] not in prev_blk]
bits = []
if new_done:
    bits.append(f"{len(new_done)} 张卡刚完成")
if new_blk:
    titles = ", ".join((c.get("title") or c["id"])[:20] for c in new_blk[:3])
    bits.append(f"{len(new_blk)} 张待你 YES(blocked):{titles}")
if not bits:
    raise SystemExit(0)
msg = f"📋 看板[{board}]:" + ";".join(bits) + "。要的话我帮你看/处理 WorkExecution 卡。"
print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                          "additionalContext": msg}}, ensure_ascii=False))
PY
