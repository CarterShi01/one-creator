"""全链路 demo:A线入站事件 → 信息交互官决策(真 router 引擎)→ B线出站工具(真 agentgateway)→ 回复。
真实部分:决策引擎(external/mcp/inbound/router.py)+ 出站(agentgateway/mcp)。
待 founder 部分:入站真飞书消息 + 最终经原生 adapter 回原群(此处注入事件 + 产出回复文本)。"""
import asyncio, sys
sys.path.insert(0, "/router")
import router as R
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

POLICY = {
  "access_control": {"mode": "whitelist", "list": ["feishu:grpFounder", "feishu:grpFounder/ouFounder"]},
  "trust_tiers": [{"match": {"sender": "ouFounder"}, "trust": "founder"}, {"match": {}, "trust": "untrusted"}],
  "routes": [
    {"match": {"contains_any": ["douyin.com","mp.weixin.qq.com"]}, "plan_mode": "fixed", "workflow": "oc-content-intel", "risk": "low"},
    {"match": {}, "plan_mode": "dynamic", "risk": "medium"}],
  "bundles": {"founder": "cockpit", "untrusted": "researcher"},
  "gate": {"founder": {"low":"auto","medium":"auto","high":"hitl"}, "untrusted": {"low":"hitl","medium":"hitl","high":"hitl"}},
  "rule_of_two": {"enforce": True, "untrusted_tiers": ["untrusted"]},
}

async def call_gw(tool, args):
    async with streamablehttp_client("http://oc-agentgateway:3000/mcp") as (r,w,_):
        async with ClientSession(r,w) as s:
            await s.initialize()
            res = await s.call_tool(tool, args)
            return [c.text for c in res.content]

async def main():
    print("="*64)
    # ── 1. A线入站事件(等价注入;真飞书往返待 founder)──
    event = {"im":"feishu","chat_id":"grpFounder","sender":"ouFounder",
             "text":"OC 收到素材,帮我回显确认信息交互官已受理"}
    print("① 入站事件(模拟飞书,真往返待 founder):", event)

    # ── 2. 信息交互官决策(真 router 引擎 = 确定性安全地板,日后并入 charter)──
    d = R.route(event, policy=POLICY)
    print("② 信息交互官决策(真 router):", d["reason"])
    if d["action"] != "process":
        print("   → discard,链路止"); return

    # ── 3. B线出站:据决策经真 agentgateway 调一个出站工具 ──
    print(f"③ B线出站(真 agentgateway):gate={d['gate']} → 调工具 alpha_echo")
    out = await call_gw("alpha_echo", {"text": f"信息交互官受理 [{d['trust']}/{d['plan_mode']}]"})
    print("   ← agentgateway 返回:", out)

    # ── 4. 回复(待原生 adapter 回原群原线程;此处产出回复文本)──
    reply = f"[回 {event['chat_id']}/{event['sender']}] {out[0]}"
    print("④ 回复(待原生 adapter 回原群):", reply)
    print("="*64)
    print("✅ 全链路控制流贯通:入站→决策(真)→出站(真agentgateway)→回复")

asyncio.run(main())
