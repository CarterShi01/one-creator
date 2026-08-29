"""Full-chain demo: inbound event -> routing decision -> outbound tool -> reply.

Real components: the decision engine (oc_app/modules/content_ingress/domain/routing.py) and the
outbound agentgateway MCP. Still stubbed: a real inbound IM message, and the
final reply going back to the group through the native adapter — here the event
is injected and the reply text is printed.
"""
import asyncio, sys
sys.path.insert(0, "/router")
import router as R
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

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
    async with streamable_http_client("http://oc-agentgateway:3000/mcp") as (r,w,_):
        async with ClientSession(r,w) as s:
            await s.initialize()
            res = await s.call_tool(tool, args)
            return [c.text for c in res.content]

async def main():
    print("="*64)
    # ── 1. Inbound event, injected as an equivalent of a real IM message ──
    event = {"im":"feishu","chat_id":"grpFounder","sender":"ouFounder",
             "text":"OC 收到素材,帮我回显确认信息交互官已受理"}
    print("① 入站事件(模拟飞书,真往返待 founder):", event)

    # ── 2. Routing decision: the real engine, a deterministic safety floor ──
    d = R.route(event, policy=POLICY)
    print("② 信息交互官决策(真 router):", d["reason"])
    if d["action"] != "process":
        print("   → discard,链路止"); return

    # ── 3. Outbound: call one tool through the real agentgateway ──
    print(f"③ B线出站(真 agentgateway):gate={d['gate']} → 调工具 alpha_echo")
    out = await call_gw("alpha_echo", {"text": f"信息交互官受理 [{d['trust']}/{d['plan_mode']}]"})
    print("   ← agentgateway 返回:", out)

    # ── 4. Reply. The native adapter posting back to the thread is pending ──
    reply = f"[回 {event['chat_id']}/{event['sender']}] {out[0]}"
    print("④ 回复(待原生 adapter 回原群):", reply)
    print("="*64)
    print("✅ 全链路控制流贯通:入站→决策(真)→出站(真agentgateway)→回复")

asyncio.run(main())
