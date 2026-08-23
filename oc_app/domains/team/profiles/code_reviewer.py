from __future__ import annotations

from .. import bodies
from ..hands import CLAUDE_CODE
from ..profile import Profile
from ..tools.docs import LookUpLibraryDocs, ResolveLibraryId
from ..tools.github import ListPullRequestFiles, ListPullRequests, ReadFile, ReadPullRequest, ReadPullRequestDiff, SearchCode, StartPullRequestReview, SubmitPullRequestReview
from ..skills.engineering import SoftwareDevelopment


class CodeReviewer(Profile):
    hand = CLAUDE_CODE
    division = "engineering"
    model = "tc-code"

    def __init__(self) -> None:
        super().__init__(
            name="code-reviewer",
            description="独立代码评审(独立第二人,非作者):代码质量/可维护性/最佳实践,不跑运行测试",
            instructions=bodies.profile("code-reviewer"),
            skills=[
                SoftwareDevelopment(),
            ],
            tools=[
                LookUpLibraryDocs(),
                ResolveLibraryId(),
                ListPullRequestFiles(),
                ListPullRequests(),
                ReadFile(),
                ReadPullRequest(),
                ReadPullRequestDiff(),
                SearchCode(),
                StartPullRequestReview(),
                SubmitPullRequestReview(),
            ],
        )


__all__ = ["CodeReviewer"]
