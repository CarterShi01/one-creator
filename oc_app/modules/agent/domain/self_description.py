"""An Agent's self-description: one page in the space folder (pure rules, no I/O).

The Agent itself reports two things after an inventory: what it can do
(「会什么」) and what it is connected to (「连着什么」). OC keeps them as one
ordinary Markdown page at ``agents/<agent_key>/self.md`` below the space
folder, so the person can open it like any other file. Schedules are not part
of it; they stay with the resident reports and appear only under 自动化 › 定时.
"""

from __future__ import annotations

import re

from .sessions import agent_key

#: Each of the two parts is a short list, not a dump of a configuration.
MAX_SECTION_CHARS = 16 * 1024
SKILLS_HEADING = "## 会什么"
CONNECTIONS_HEADING = "## 连着什么"
_SECTION = re.compile(r"^## +(会什么|连着什么)\s*$", re.MULTILINE)


def self_description_path(client_id: str) -> str:
    """Space-relative path of one Agent connection's self-description."""
    return f"agents/{agent_key(client_id)}/self.md"


def _clean(value: object, name: str) -> str:
    text = str(value or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        raise ValueError(f"{name} is required; write 「未知」 when you cannot find out")
    if len(text) > MAX_SECTION_CHARS:
        raise ValueError(f"{name} must be at most {MAX_SECTION_CHARS} characters")
    if _SECTION.search(text):
        raise ValueError(f"{name} must not contain the page's own section headings")
    return text


def render_self_description(*, label: str, skills: str, connections: str, at: str) -> str:
    name = " ".join(str(label or "").split())[:120] or "这个 Agent"
    return "\n".join((
        f"# {name} 的自述",
        "",
        f"> 由这个 Agent 自己盘点后写入，最后更新于 {at}。OC 只记录，不核实。",
        "",
        SKILLS_HEADING,
        "",
        _clean(skills, "skills"),
        "",
        CONNECTIONS_HEADING,
        "",
        _clean(connections, "connections"),
        "",
    ))


def parse_self_description(text: str) -> dict[str, str]:
    """The two parts of a page, read leniently (a person may have edited it)."""
    parts = {"skills": "", "connections": ""}
    matches = list(_SECTION.finditer(text))
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        key = "skills" if match.group(1) == "会什么" else "connections"
        parts[key] = text[match.end():end].strip()
    return parts


__all__ = ["CONNECTIONS_HEADING", "MAX_SECTION_CHARS", "SKILLS_HEADING",
           "parse_self_description", "render_self_description", "self_description_path"]
