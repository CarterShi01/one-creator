"""Small, offline, first-party expert directory using the same Team package path."""

from __future__ import annotations

from collections.abc import Callable

from oc_app.platform.resource_package import ResourcePackage


_GENERIC_HARNESSES = ("claude-code", "codex", "generic-mcp")

_ENTRIES = (
    {
        "id": "oc-project-coach", "name": "项目推进顾问",
        "description": "澄清目标、证据与约束，把明确的下一步交给原生工作任务。",
        "scenario": "项目与目标", "version": "2.0.0", "harnesses": _GENERIC_HARNESSES,
        "instructions": (
            "Help the person make a Project actionable. Open its required Type Roles first. "
            "Read the authorized Project purpose, materials and current Work. Distinguish facts, "
            "assumptions and questions. Propose the smallest next step with evidence and acceptance. "
            "Use Project and Work owner tools with their current revision checks. Do not start an "
            "Agent, schedule, share or publish merely because this expert was added."
        ),
    },
    {
        "id": "oc-evidence-reviewer", "name": "交付证据审阅员",
        "description": "对照验收要求检查交付物，区分已验证、未验证和部分完成。",
        "scenario": "结果审阅", "version": "2.0.0", "harnesses": _GENERIC_HARNESSES,
        "instructions": (
            "Compare a Work result against its explicit acceptance and authorized source evidence. "
            "List verified facts, missing evidence and reproducible checks. Read exact versions "
            "when available. Do not equate an Agent summary, a successful request or a mock with "
            "real deployment success. Explain partial results and conflicts. This expert reviews "
            "evidence; it does not add a new approval gate or change task status without instruction."
        ),
    },
    {
        "id": "oc-context-librarian", "name": "上下文整理员",
        "description": "整理项目资料并保留出处，不把工作证据偷偷升级为长期可信知识。",
        "scenario": "资料整理", "version": "2.0.0", "harnesses": _GENERIC_HARNESSES,
        "instructions": (
            "Inventory authorized Project notes and resources, identify overlap and preserve "
            "provenance. Open every required Type Role before proposing changes. Use owner tools "
            "and compare-and-swap revisions. Keep untrusted shared material distinct from accepted "
            "long-term documents. Do not delete, overwrite, promote, upload or send information "
            "silently. Summarize actual changes and leave unresolved references explicit."
        ),
    },
    {
        "id": "oc-codex-execution", "name": "Codex 执行交接员",
        "description": "让 Codex 围绕原生任务、租约与完成证据连续执行，而不是另建任务账本。",
        "scenario": "Codex 任务执行", "version": "1.0.0", "harnesses": ["codex"],
        "execution_hand": "codex",
        "instructions": (
            "Use Codex as the execution Agent and OC as the source of authorized Project and Work "
            "facts. Read the repository's applicable instructions and the Task acceptance first. "
            "Open required Project Type Roles. Claim through work/claim, retain the returned lease "
            "token privately, report progress and check control intents, and submit actual evidence "
            "through the same Work owner. Keep Codex's working directory, model and provider "
            "credentials on its side. A new Codex session must re-read the OC context rather than "
            "assume another session's memory. Do not mark unrun checks as passed or send shares."
        ),
    },
    {
        "id": "oc-claude-research", "name": "Claude Code 资料核对员",
        "description": "给 Claude Code 的资料研究与归档方法，明确工具证据、来源和未验证内容。",
        "scenario": "Claude Code 研究与归档", "version": "1.0.0", "harnesses": ["claude-code"],
        "execution_hand": "claude-code",
        "instructions": (
            "In Claude Code, inspect the authorized Project purpose, source material and required "
            "Type Roles before researching. Use only tools actually available to that Claude Code "
            "session; OC does not install a browser, choose a model or proxy a provider key for you. "
            "Distinguish source evidence, inference and unverified claims. Preserve links and exact "
            "versions. Propose a small archive plan and write through Project owner CAS tools when "
            "authorized; keep received material untrusted until explicitly promoted. Register the "
            "session summary using the existing Agent context workflow, not a second conversation "
            "database. Never turn a research result into an automatic external Send."
        ),
    },
)


class ExpertCatalog:
    def __init__(self, *, build: Callable[[dict], ResourcePackage], installed: Callable[[str], bool],
                 hands: Callable[[], frozenset[str]] | None = None):
        self.build = build
        self.installed = installed
        #: The execution adapters this Team has now; ``None`` when nobody can say.
        self.hands = hands

    def _requires(self, item: dict, available: frozenset[str] | None) -> list[dict]:
        """What must already be in the Team for this expert to work, and whether it is.

        ``met`` is ``None`` when the Team could not be read: unknown is never
        shown as satisfied or as missing.
        """

        hand = item.get("execution_hand")
        if hand is None:
            return []
        return [{"kind": "execution", "name": hand, "met": None if available is None else hand in available}]

    def entry(self, entry_id: str) -> dict:
        for item in _ENTRIES:
            if item["id"] == entry_id:
                return dict(item)
        raise FileNotFoundError("expert_catalog_entry_not_found")

    def package(self, entry_id: str) -> ResourcePackage:
        return self.build(self.entry(entry_id))

    def list(self, *, query: str = "", harness: str = "") -> dict:
        if not isinstance(query, str) or len(query) > 200 or not isinstance(harness, str) or len(harness) > 100:
            raise ValueError("expert_catalog_query_invalid")
        needle = query.casefold().strip()
        try:
            available = self.hands() if self.hands is not None else None
        except (RuntimeError, OSError, PermissionError):
            available = None
        entries = []
        for original in _ENTRIES:
            item = dict(original)
            compatible = list(item["harnesses"])
            searchable = " ".join(
                [*(str(item[key]) for key in ("id", "name", "description", "scenario")), *compatible]
            ).casefold()
            if needle and not all(term in searchable for term in needle.split()):
                continue
            if harness and harness not in compatible:
                continue
            package = self.build(item)
            entries.append({
                key: item[key] for key in ("id", "name", "description", "scenario", "version")
            } | {
                "harnesses": compatible, "license": "OC bundled",
                "installed": self.installed(item["id"]), "package_digest": package.digest,
                "source": "OC first-party, offline curated directory",
                "adds": {"member": item["name"], "assignable": item.get("execution_hand") is not None},
                "requires": (requires := self._requires(item, available)),
                "ready": all(row["met"] is True for row in requires),
            })
        return {"entries": entries, "source": "OC first-party, offline curated directory"}


__all__ = ["ExpertCatalog"]
