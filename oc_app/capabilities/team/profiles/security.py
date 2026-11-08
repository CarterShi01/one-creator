from __future__ import annotations

from .. import bodies
from ..hands import CLAUDE_CODE
from ..profile import Profile
from ..skills.engineering import SoftwareDevelopment
from ..skills.security import (
    ReviewAgainstOwaspAsvs,
    SanitizeAClaudeCodeHost,
    SecretScan,
)
from ..tools.docs import LookUpLibraryDocs, ResolveLibraryId


class Security(Profile):
    hand = CLAUDE_CODE
    division = "engineering"
    model = "tc-code"
    connectors = ("codebase-memory", "context7", "mcp-scan", "serena", "trivy")
    plugins = ("anthropics-skills/document-skills", "official/security-guidance", "semgrep/semgrep", "superpowers/superpowers")

    def __init__(self) -> None:
        super().__init__(
            name="security",
            description="安全:PR secret/OWASP/依赖 CVE 审,Critical block merge",
            instructions=bodies.profile("security"),
            skills=[
                SanitizeAClaudeCodeHost(),
                ReviewAgainstOwaspAsvs(),
                SoftwareDevelopment(),
                SecretScan(),
            ],
            tools=[
                LookUpLibraryDocs(),
                ResolveLibraryId(),
            ],
        )


__all__ = ["Security"]
