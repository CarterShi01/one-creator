from __future__ import annotations

from oc_app.capabilities.team.external_mcp.generated.lark import TOOLS

from .. import bodies
from ..external_mcp.binding import McpBinding
from ..hands import EXTERNAL_AGENT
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
    hand = EXTERNAL_AGENT
    division = "meta"
    model = "tc-code"
    mcp_bindings = (LARK_BINDING,)

    def __init__(self) -> None:
        super().__init__(
            name="info-interaction-officer",
            description="外部 Information 决策身份：经普通 OC MCP 处理 IM、信息流和 webhook，不指定运行宿主。",
            instructions=bodies.profile("info-interaction-officer"),
            tools=[factory() for factory in TOOLS],
        )


__all__ = ["InfoInteractionOfficer"]
