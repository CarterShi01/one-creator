from __future__ import annotations

import logging

from langbot_plugin.api.definition.plugin import BasePlugin

logger = logging.getLogger("oc-forward")


class OCForward(BasePlugin):
    """OC inbound dumb-pipe front door.

    Writes material forwarded into an IM group (video, article, and post links)
    into the OC inbox directory, and suppresses the LLM reply. Reading, sifting,
    and evaluating happen in a brain-side workflow; this plugin uses zero LLM
    tokens and only senses and files.

    Card creation is elsewhere: oc_inbox_consume.py watches the inbox and calls
    workflow.py instantiate. See oc_app/modules/content_ingress/providers/langbot/README.md.
    """

    def __init__(self):
        super().__init__()

    async def initialize(self):
        logger.info("oc-forward plugin initialized (dumb-pipe inbound sensing, ADR 0042)")
