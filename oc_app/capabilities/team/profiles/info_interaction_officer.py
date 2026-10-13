from __future__ import annotations

from oc_app.capabilities.team.external_mcp.generated.lark import TOOLS

from .. import bodies
from ..external_mcp.binding import McpBinding
from ..hands import HERMES
from ..profile import Profile


LARK_BINDING = McpBinding(
    binding_id="lark",
    target="lark",
    route="/bindings/lark",
    contract="oc_app/capabilities/team/external_mcp/contracts/lark.json",
    exposure="native-all",
    role_ref="team/info-interaction-officer",
)


class InfoInteractionOfficer(Profile):
    hand = HERMES
    division = "meta"
    model = "tc-code"
    mcp_bindings = (LARK_BINDING,)

    def __init__(self) -> None:
        super().__init__(
            name="info-interaction-officer",
            description="Information Hermes 的固定决策 Profile：经 Information Role 处理 IM、信息流和 webhook。",
            instructions=bodies.profile("info-interaction-officer"),
            tools=[factory() for factory in TOOLS],
        )


__all__ = ["InfoInteractionOfficer"]
