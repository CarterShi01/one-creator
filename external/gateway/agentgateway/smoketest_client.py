import asyncio, sys
from mcp import ClientSession
try:
    from mcp.client.streamable_http import streamable_http_client
except Exception as e:
    print("IMPORT_ERR", e); sys.exit(2)

async def try_url(url):
    async with streamable_http_client(url) as (read, write, _):
        async with ClientSession(read, write) as s:
            await s.initialize()
            tools = await s.list_tools()
            names = [t.name for t in tools.tools]
            print(f"✅ 连上 {url}")
            print("聚合工具(应含 alpha_* 与 beta_* 前缀):", names)
            # Call one tool from each backend
            ae = next((n for n in names if "alpha" in n and "echo" in n), None)
            ba = next((n for n in names if "beta" in n and "add" in n), None)
            if ae:
                r = await s.call_tool(ae, {"text": "hello-via-gateway"})
                print(f"调用 {ae}:", [c.text for c in r.content])
            if ba:
                r = await s.call_tool(ba, {"a": 3, "b": 4})
                print(f"调用 {ba}:", [c.text for c in r.content])
            return True
    return False

async def main():
    for url in ["http://oc-agentgateway:3000/mcp", "http://oc-agentgateway:3000/"]:
        try:
            if await try_url(url): return
        except Exception as e:
            print(f"✗ {url} -> {type(e).__name__}: {e}")
asyncio.run(main())
