"""Crafts for finding what a scanner cannot."""
from __future__ import annotations

from contexture import Skill

from .. import bodies


class ReviewAgainstOwaspAsvs(Skill):
    def __init__(self) -> None:
        super().__init__(
            name="owasp-asvs-review",
            description="按 OWASP Top-10 与 ASVS 逐条评审：访问控制、注入、认证、SSRF、反序列化。补 SAST 抓不到的逻辑级越权。",
            instructions=bodies.skill("owasp-asvs-review"),
        )


class SanitizeAClaudeCodeHost(Skill):
    def __init__(self) -> None:
        super().__init__(
            name="claude-code-sanitize",
            description="给一台交接来的 Claude Code 机器消毒：隔离旧账号、凭证、浏览器状态与工作区残留，并验证干净。",
            instructions=bodies.skill("claude-code-sanitize"),
        )


__all__ = ["ReviewAgainstOwaspAsvs", "SanitizeAClaudeCodeHost"]
