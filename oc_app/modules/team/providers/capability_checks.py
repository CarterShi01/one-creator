"""Thin adapters for open-source capability checks.

The adapters invoke installed upstream CLIs and retain their native result as
evidence.  They do not install packages, grant credentials, or decide whether
a Team change should be approved.
"""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from .capability_registry import CapabilityCheckerAdapter, CapabilityCheckerRegistry


def _command(configured: str, fallback: str) -> str | None:
    value = configured.strip() if configured else shutil.which(fallback)
    if value and Path(value).is_file() and os.access(value, os.X_OK):
        return os.fspath(Path(value).resolve())
    return None


class CapabilityCheckers:
    """Run deterministic format and security checks against a pinned bundle."""

    def __init__(self, *, skills_ref: str | None = None,
                 skill_scanner: str | None = None,
                 registry: CapabilityCheckerRegistry | None = None) -> None:
        self.skills_ref = _command(
            skills_ref if skills_ref is not None else os.environ.get("OC_SKILLS_REF_BIN", ""),
            "skills-ref",
        )
        self.skill_scanner = _command(
            skill_scanner if skill_scanner is not None else os.environ.get("OC_SKILL_SCANNER_BIN", ""),
            "skill-scanner",
        )
        self.registry = registry or CapabilityCheckerRegistry()
        if registry is None:
            self.registry.register(CapabilityCheckerAdapter(
                "oc-bundle-structure", "OC bundle structure",
                "检查固定材料的路径、文件数量及组件入口", "1",
                frozenset({"any"}), lambda root, candidate: self._local_structure(root, candidate),
                maturity="native",
            ))
            self.registry.register(CapabilityCheckerAdapter(
                "agent-skills-reference", "Agent Skills reference validator",
                "检查 SKILL.md 与 Agent Skills 规范的结构一致性", "installed",
                frozenset({"skill"}), lambda root, _candidate: self._skills_ref(root),
                status=lambda: "ready" if self.skills_ref else "unavailable",
                maturity="reference-only",
            ))
            self.registry.register(CapabilityCheckerAdapter(
                "cisco-skill-scanner", "Cisco Skill Scanner",
                "对 Skill 包运行上游静态安全分析", "installed",
                frozenset({"skill"}), lambda root, _candidate: self._scanner(root),
                status=lambda: "ready" if self.skill_scanner else "unavailable",
            ))

    def descriptors(self) -> list[dict]:
        return self.registry.descriptors()

    def run(self, candidate: dict) -> list[dict]:
        if not candidate.get("digest") or not isinstance(candidate.get("files"), dict):
            raise ValueError("请先固定候选内容")
        with tempfile.TemporaryDirectory(prefix="oc-team-check-") as temporary:
            root = Path(temporary) / "candidate"
            root.mkdir(mode=0o700)
            for relative, encoded in candidate["files"].items():
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                target.write_bytes(base64.b64decode(encoded, validate=True))
            return [adapter.run(root, candidate)
                    for adapter in self.registry.applicable(str(candidate.get("kind") or ""))]

    @staticmethod
    def _local_structure(root: Path, candidate: dict) -> dict:
        paths = sorted(path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file())
        has_skill = any(Path(path).name == "SKILL.md" for path in paths)
        status = "passed" if candidate.get("kind") != "skill" or has_skill else "needs-adaptation"
        return {"provider": "oc-bundle-structure", "status": status,
                "summary": f"固定版本包含 {len(paths)} 个文件" + ("；找到 SKILL.md" if has_skill else "")}

    def _skills_ref(self, root: Path) -> dict:
        if not self.skills_ref:
            return {"provider": "agent-skills-reference", "status": "unavailable",
                    "summary": "未安装上游 reference validator；它只作为规范参考，不充当安全结论"}
        return self._run_plain("agent-skills-reference", [self.skills_ref, "validate", os.fspath(root)])

    def _scanner(self, root: Path) -> dict:
        if not self.skill_scanner:
            return {"provider": "cisco-skill-scanner", "status": "unavailable",
                    "summary": "当前部署未安装 Cisco Skill Scanner"}
        result = self._run_process([self.skill_scanner, "scan", os.fspath(root),
                                    "--format", "json", "--compact"])
        if result["timed_out"]:
            return {"provider": "cisco-skill-scanner", "status": "failed", "summary": "扫描超过 120 秒"}
        try:
            report = json.loads(result["stdout"])
        except (TypeError, ValueError):
            return {"provider": "cisco-skill-scanner", "status": "failed",
                    "summary": (result["stderr"] or result["stdout"] or "上游未返回 JSON")[:1000]}
        if isinstance(report, dict):
            findings = report.get("findings")
            total = len(findings) if isinstance(findings, list) else int(report.get("total_findings") or 0)
            severity = str(report.get("max_severity") or report.get("highest_severity") or "none").lower()
        elif isinstance(report, list):
            findings, total = report, len(report)
            levels = [str(row.get("severity") or "none").lower() for row in report if isinstance(row, dict)]
            severity = next((level for level in ("critical", "high", "medium", "low") if level in levels), "none")
        else:
            return {"provider": "cisco-skill-scanner", "status": "failed",
                    "summary": "上游返回的 JSON 不是对象或发现列表"}
        blocked = severity in {"critical", "high"}
        return {"provider": "cisco-skill-scanner", "status": "findings" if blocked else "passed",
                "summary": f"{total} 项发现；最高级别 {severity}",
                "report": report}

    def _run_plain(self, provider: str, command: list[str]) -> dict:
        result = self._run_process(command)
        status = "failed" if result["timed_out"] else "passed" if result["returncode"] == 0 else "findings"
        detail = (result["stdout"] or result["stderr"] or f"exit {result['returncode']}")[:4000]
        return {"provider": provider, "status": status, "summary": detail}

    @staticmethod
    def _run_process(command: list[str]) -> dict:
        environment = {key: value for key, value in os.environ.items()
                       if key in {"PATH", "LANG", "LC_ALL", "SSL_CERT_FILE", "SSL_CERT_DIR"}}
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=120,
                                    env=environment, check=False)
            return {"returncode": result.returncode, "stdout": result.stdout[:1_000_000],
                    "stderr": result.stderr[:10_000], "timed_out": False}
        except subprocess.TimeoutExpired:
            return {"returncode": -1, "stdout": "", "stderr": "", "timed_out": True}


__all__ = ["CapabilityCheckers"]
