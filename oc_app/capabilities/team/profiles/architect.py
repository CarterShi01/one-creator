from __future__ import annotations

from .. import bodies
from ..hands import CLAUDE_CODE
from ..profile import Profile
from ..skills.design import (
    Diagramming,
    McpBuilder,
    ReviewAnArchitecture,
    ThreatModeling,
    WriteADesignDoc,
    WriteAdrFromDecision,
)
from ..skills.engineering import SoftwareDevelopment
from ..tools.docs import LookUpLibraryDocs, ResolveLibraryId


class Architect(Profile):
    hand, division, model = CLAUDE_CODE, "engineering", "tc-code"
    connectors = ("codebase-memory", "context7", "serena")
    plugins = ("anthropics-skills/document-skills", "superpowers/superpowers", "wshobson/api-scaffolding", "wshobson/backend-development", "wshobson/c4-architecture")

    def __init__(self) -> None:
        super().__init__(
            name="architect",
            description="系统架构师：选型、接口契约、技术路线、架构评审。不写实现，不 merge。",
            instructions=bodies.profile("architect"),
            skills=[
                SoftwareDevelopment(),
                Diagramming(),
                McpBuilder(),
                ReviewAnArchitecture(),
                WriteADesignDoc(),
                WriteAdrFromDecision(),
                ThreatModeling(),
            ],
            tools=[
                LookUpLibraryDocs(),
                ResolveLibraryId(),
            ],
        )


__all__ = ["Architect"]
