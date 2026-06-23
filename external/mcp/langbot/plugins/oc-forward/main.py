from __future__ import annotations

import logging

from langbot_plugin.api.definition.plugin import BasePlugin

logger = logging.getLogger("oc-forward")


class OCForward(BasePlugin):
    """OC 入站哑管前门(ADR 0042)。

    把飞书群里转发进来的素材(视频号/抖音/公众号链接)写进 OC inbox 目录,并抑制 LLM 回复。
    真正的「读取→甄别→评估」由脑侧 workflow(oc-content-intel)做 —— 本插件零 LLM、零 token,
    只做"感知 + 落 inbox",守 ADR 0042 哑管纪律(不当第二个脑、不撞 6-15)。

    落卡机制不在这里:脑侧 oc_inbox_consume.py(事件驱动 --watch/inotify)消费 inbox → workflow.py instantiate。
    见 external/mcp/langbot/README.md。
    """

    def __init__(self):
        super().__init__()

    async def initialize(self):
        logger.info("oc-forward plugin initialized (dumb-pipe inbound sensing, ADR 0042)")
