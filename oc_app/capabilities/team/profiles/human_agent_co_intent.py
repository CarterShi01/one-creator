from __future__ import annotations

from oc_app.capabilities.team.external_mcp.generated.cointent import TOOLS

from .. import bodies
from ..external_mcp.binding import McpBinding
from ..hands import CLAUDE_CODE
from ..profile import Profile


COINTENT_BINDING = McpBinding(
    binding_id="cointent",
    target="cointent",
    route="/bindings/cointent",
    contract="oc_app/capabilities/team/external_mcp/contracts/cointent.json",
    exposure="native-all",
    role_ref="team/HumanAgentCoIntent",
)


class HumanAgentCoIntent(Profile):
    """Human-owned intent alignment; external Tools activate from its contract."""

    hand = CLAUDE_CODE
    division = "engineering"
    model = "tc-code"
    mcp_bindings = (COINTENT_BINDING,)

    def __init__(self) -> None:
        super().__init__(
            name="HumanAgentCoIntent",
            description=(
                "维护人类意图、代码实际行为与 Agent 实施工作之间的可审查对齐：把代码解释为 "
                "Responsibilities 和 Workflows，维护人类拥有的目标设计，识别当前实现与目标之间的差异，"
                "并形成带版本与证据的实施上下文。不替人决定产品意图，也不直接承担代码实现。"
            ),
            instructions=bodies.profile("HumanAgentCoIntent"),
            tools=[factory() for factory in TOOLS],
        )


__all__ = ["HumanAgentCoIntent"]
