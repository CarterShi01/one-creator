from __future__ import annotations

from .. import bodies
from ..hands import CLAUDE_CODE
from ..profile import Profile


class McpCanary(Profile):
    hand = CLAUDE_CODE
    division = "meta"
    model = "tc-code"
    connectors = ("dify-canary",)
    plugins = ("anthropics-skills/document-skills",)

    def __init__(self) -> None:
        super().__init__(
            name="mcp-canary",
            description="接线验证件（一次性，验完即删）：端到端验证一条外部 MCP 的接线是否通。不干业务活。",
            instructions=bodies.profile("mcp-canary"),
        )


__all__ = ["McpCanary"]
