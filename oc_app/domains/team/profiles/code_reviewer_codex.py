from __future__ import annotations

from .. import bodies
from ..hands import CODEX
from ..profile import Profile
from ..tools.docs import LookUpLibraryDocs, ResolveLibraryId
from ..skills.engineering import SoftwareDevelopment


class CodeReviewerCodex(Profile):
    hand = CODEX
    division = "engineering"
    model = "tc-code"
    connectors = ("a-browser", "a-cu", "a-win", "context7")

    def __init__(self) -> None:
        super().__init__(
            name="code-reviewer-codex",
            description="第二意见代码评审(Codex/GPT 系,非 Anthropic 模型交叉验证):与 code-reviewer 结对复审同一 diff,专抓单模型盲区/成见;高风险 diff…",
            instructions=bodies.profile("code-reviewer-codex"),
            skills=[
                SoftwareDevelopment(),
            ],
            tools=[
                LookUpLibraryDocs(),
                ResolveLibraryId(),
            ],
        )


__all__ = ["CodeReviewerCodex"]
