"""极小 MCP 测试后端(streamable-http)。两个工具,名字带实例标识便于看前缀聚合。"""
import os
from mcp.server.fastmcp import FastMCP

TAG = os.environ.get("SRV_TAG", "srv")
PORT = int(os.environ.get("SRV_PORT", "9000"))
mcp = FastMCP(f"test-{TAG}", host="0.0.0.0", port=PORT)

@mcp.tool()
def echo(text: str) -> str:
    """回显输入文本(来自 %s 后端)。""" % TAG
    return f"[{TAG}] echo: {text}"

@mcp.tool()
def add(a: int, b: int) -> int:
    """两数相加(来自 %s 后端)。""" % TAG
    return a + b

if __name__ == "__main__":
    mcp.run(transport="streamable-http")
