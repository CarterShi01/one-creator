from __future__ import annotations

from .. import bodies
from ..hands import CLAUDE_CODE
from ..profile import Profile
from ..tools.docs import LookUpLibraryDocs, ResolveLibraryId
from ..skills.design import Diagramming, McpBuilder, ReviewAnArchitecture, WriteADesignDoc
from ..skills.engineering import SoftwareDevelopment


class Architect(Profile):
    hand, division, model = CLAUDE_CODE, "engineering", "tc-code"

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
            ],
            tools=[
                LookUpLibraryDocs(),
                ResolveLibraryId(),
            ],
        )


__all__ = ["Architect"]
