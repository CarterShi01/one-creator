from __future__ import annotations

import logging

from langbot_plugin.api.definition.plugin import BasePlugin

logger = logging.getLogger("oc-forward")


class OCForward(BasePlugin):
    """OC inbound dumb-pipe front door.

    Sends material forwarded into an IM group to Information Hermes and
    suppresses the LangBot LLM reply. Reading, sifting and evaluating happen in
    InfoInteractionOfficer; this plugin uses zero LLM tokens.

    OC state creation is elsewhere: InfoInteractionOfficer uses Contexture.
    """

    def __init__(self):
        super().__init__()

    async def initialize(self):
        logger.info("oc-forward initialized (Information Hermes transport connector)")
