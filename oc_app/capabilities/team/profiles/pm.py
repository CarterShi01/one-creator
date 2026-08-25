from __future__ import annotations

from .. import bodies
from ..hands import CLAUDE_CODE
from ..profile import Profile
from ..tools.github import CommentOnIssue, ListIssues, ListPullRequests, OpenIssue, ReadIssue, SearchIssues, UpdateIssue
from ..skills.knowledge import Research
from ..skills.product import Productivity, WriteAPrd


class Pm(Profile):
    hand = CLAUDE_CODE
    division = "product"
    model = "tc-code"
    connectors = ("github-mcp",)
    plugins = ("anthropics-skills/document-skills", "knowledge-work/product-management", "product-on-purpose/pm-skills")

    def __init__(self) -> None:
        super().__init__(
            name="pm",
            description="产品经理:需求澄清、优先级、写清票;不实现",
            instructions=bodies.profile("pm"),
            skills=[
                Productivity(),
                Research(),
                WriteAPrd(),
            ],
            tools=[
                CommentOnIssue(),
                ListIssues(),
                ListPullRequests(),
                OpenIssue(),
                ReadIssue(),
                SearchIssues(),
                UpdateIssue(),
            ],
        )


__all__ = ["Pm"]
