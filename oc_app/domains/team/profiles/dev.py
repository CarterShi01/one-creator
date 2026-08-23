from __future__ import annotations

from .. import bodies
from ..hands import CLAUDE_CODE, HERMES
from ..profile import Profile
from ..tools.docs import LookUpLibraryDocs, ResolveLibraryId
from ..tools.github import ListCommits, ListIssues, ListPullRequests, OpenPullRequest, ReadFile, ReadIssue, ReadPullRequest, SearchCode
from ..skills.engineering import SoftwareDevelopment


class Dev(Profile):
    hand = CLAUDE_CODE
    division = "engineering"
    model = "tc-code"
    fallback_hands = (HERMES,)
    connectors = ("codebase-memory", "context7", "github-mcp", "serena")
    plugins = ("anthropics-skills/document-skills", "official/commit-commands", "superpowers/superpowers", "wshobson/backend-development")

    def __init__(self) -> None:
        super().__init__(
            name="dev",
            description="后端实现:修复 bug、实现业务逻辑/算法/API/数据库,挑顶票→choose-engine 委派 Claude Code/Codex→开 draft PR",
            instructions=bodies.profile("dev"),
            skills=[
                SoftwareDevelopment(),
            ],
            tools=[
                LookUpLibraryDocs(),
                ResolveLibraryId(),
                ListCommits(),
                ListIssues(),
                ListPullRequests(),
                OpenPullRequest(),
                ReadFile(),
                ReadIssue(),
                ReadPullRequest(),
                SearchCode(),
            ],
        )


__all__ = ["Dev"]
