#!/usr/bin/env python3
"""oc-inbound-mcp — 入站感知外围 MCP(ADR 0042 的 pull 面)。

把「查 IM 入站日志」做成一个**独立外围 MCP 服务**(同 lark/asr-tts 的形态),
让 **Hermes(脑)本体**在对话里能感知外部消息、执行手也可按需配。**不进 brain-mcp**——
brain-mcp 是外部手 + 创始人座舱的面(ADR 0009:Hermes 不消费它),放那儿给不了脑感知。

只读、零模型、零 token:读 LangBot 哑管前门写、消费者归档的 inbox JSON(转发的视频号/抖音/
公众号链接等),回答「某 IM 群最近转发进来什么」。主动落卡分析仍走 push 路径(oc_inbox_consume.py)。

工具:
  · recall_inbound(group?, since_hours?, query?, limit=30) → 最近入站素材(倒序)
  · inbound_groups()                                       → 哪些群有动静(条数 + 最近时间)

传输:streamable-http(同 brain-mcp);tailnet 成员即鉴权,只发布在 OC_TS_IP,零公网。
注册:在 Hermes profile 的 mcp_servers 指 endpoint;漫游手 `claude mcp add`。见 README + team/resources.yaml。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import inbox_reader as R  # noqa: E402
from mcp.server.fastmcp import FastMCP  # noqa: E402

_HOST = os.environ.get("OC_INBOUND_HOST", "0.0.0.0")
_PORT = int(os.environ.get("OC_INBOUND_PORT", "8933"))
_TRANSPORT = os.environ.get("OC_INBOUND_TRANSPORT", "http").strip().lower()

mcp = FastMCP("oc-inbound", host=_HOST, port=_PORT)


@mcp.tool()
async def recall_inbound(group: str | None = None, since_hours: float | None = None,
                         query: str | None = None, limit: int = 30) -> dict:
    """查 IM 入站日志 —— 回答「某个 IM 群最近转发进来什么素材」(ADR 0042 入站感知 pull 面)。
    数据 = LangBot 哑管前门写、消费者归档的 inbox(转发的视频号/抖音/公众号链接等),留存可回看。
    - `group`=群 id(飞书 chat_id;留空=所有群)· `since_hours`=只看近 N 小时
    - `query`=文本子串过滤 · `limit`=条数上限(默认 30)。
    纯只读(不落卡、不触发分析);要主动深读分析走 push 路径(消费者落卡 → oc-content 板)。
    先不知道群 id 就调 inbound_groups() 看哪些群有动静。"""
    return R.recent(group=group, since_hours=since_hours, query=query, limit=limit)


@mcp.tool()
async def inbound_groups() -> dict:
    """列出有入站动静的 IM 群:每群条数 + 最近一条时间(拿 group id 再喂给 recall_inbound)。"""
    return R.groups()


if __name__ == "__main__":
    if _TRANSPORT == "http":
        mcp.run(transport="streamable-http")
    else:
        mcp.run()
