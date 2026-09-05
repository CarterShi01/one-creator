"""Team capability construction records and pinned external candidates."""

from __future__ import annotations

import asyncio
import base64
import copy
import hashlib
import json
from pathlib import PurePosixPath
import secrets

import yaml

from oc_app.platform.invocation.permissions import require_permission


_GOALS = frozenset({"introduce", "improve", "equip", "merge", "retire", "diagnose"})
_KINDS = frozenset({"any", "skill", "plugin", "role", "tool", "mcp", "repository"})


def _text(value: object, label: str, maximum: int = 4000) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise ValueError(f"{label}须为 1..{maximum} 字符")
    return value.strip()


def _find(rows: list[dict], key: str, value: str) -> dict:
    row = next((row for row in rows if row.get(key) == value), None)
    if row is None:
        raise ValueError("建设记录或候选不存在")
    return row


class TeamAcquisition:
    """Compatibility-named application for the broader capability-build flow."""

    def __init__(self, *, repository, sources, checkers, team, actor, clock):
        self.repository, self.sources, self.checkers = repository, sources, checkers
        self.team, self.actor, self.clock = team, actor, clock

    def _authorize(self):
        require_permission(self.actor().permissions, "team.optimize")

    def acquisition_sources(self) -> dict:
        self._authorize()
        return {"sources": self.sources.descriptors(), "checkers": self.checkers.descriptors()}

    def list_acquisitions(self) -> dict:
        self._authorize()
        return {"tasks": [self._public(row, detail=False) for row in self.repository.list()]}

    def get_acquisition(self, task_id: str) -> dict:
        self._authorize()
        return {"task": self._public(self.repository.get(task_id))}

    def create_acquisition(self, *, brief: str, target_role: str = "",
                           goal: str = "introduce", title: str = "") -> dict:
        self._authorize()
        brief = _text(brief, "建设目标")
        if goal not in _GOALS:
            raise ValueError("未知建设类型")
        if target_role:
            try:
                self.team.get_role(target_role)
            except KeyError as error:
                raise ValueError("目标 Role 不存在") from error
        task_id = "ta_" + secrets.token_hex(12)
        created = self.clock()
        row = {
            "schema_version": 2, "task_id": task_id,
            "title": title.strip()[:120] if title.strip() else brief[:120],
            "brief": brief, "goal": goal, "target_role": target_role,
            "status": "active", "stage": "inspect", "created_by": self.actor().principal_id,
            "created_at": created, "updated_at": created,
            "candidates": [], "searches": [], "validations": [], "events": [
                {"kind": "created", "at": created, "by": self.actor().principal_id}],
            "draft_ids": [],
        }
        with self.repository.edit(task_id, create=row):
            pass
        return {"task": self._public(row)}

    async def search_capabilities(self, *, task_id: str, query: str,
                                  sources: list[str], kind: str = "any") -> dict:
        self._authorize()
        query = _text(query, "搜索条件", 300)
        if kind not in _KINDS:
            raise ValueError("未知能力类型")
        available = {row["id"] for row in self.sources.descriptors()
                     if row["search"] and row.get("status") != "unavailable"}
        if (not isinstance(sources, list) or not sources or len(sources) > 8
                or any(source not in available for source in sources)):
            raise ValueError("请选择当前可用的搜索来源")
        selected = list(dict.fromkeys(sources))
        self.repository.get(task_id)
        results = await asyncio.gather(
            *(self.sources.search(source, query, kind) for source in selected),
            return_exceptions=True,
        )
        outcome = []
        with self.repository.edit(task_id) as row:
            self._upgrade(row)
            for source, result in zip(selected, results):
                if isinstance(result, BaseException):
                    outcome.append({"source": source, "status": "failed", "detail": str(result)[:500]})
                    continue
                outcome.append({"source": source, "status": "complete", "count": len(result)})
                for item in result[:12]:
                    self._add(row, item)
            row["searches"].append({"query": query, "kind": kind, "at": self.clock(), "sources": outcome})
            row["searches"] = row["searches"][-30:]
            row["stage"] = "discover"
            self._event(row, "searched")
        return self.get_acquisition(task_id)

    def import_capability(self, *, task_id: str, url: str, kind: str = "skill") -> dict:
        self._authorize()
        from ..providers.discovery.public_http import public_url
        url = public_url(_text(url, "链接", 2048))
        if kind not in _KINDS - {"any"}:
            raise ValueError("未知能力类型")
        with self.repository.edit(task_id) as row:
            self._upgrade(row)
            self._add(row, {"source": "url", "locator": url, "url": url,
                "name": url.split("/")[-1] or url, "description": "指定公开来源，尚未固定内容",
                "kind": kind, "metadata": {}})
            row["stage"] = "discover"
            self._event(row, "source-added")
        return self.get_acquisition(task_id)

    async def stage_capability(self, *, task_id: str, candidate_id: str) -> dict:
        self._authorize()
        item = _find(self.repository.get(task_id).get("candidates") or [], "candidate_id", candidate_id)
        if item.get("digest"):
            return self.get_acquisition(task_id)
        try:
            result = await self.sources.resolve(item)
            content, total = self._bundle(result.get("files"))
            digest = hashlib.sha256(json.dumps(content, sort_keys=True,
                separators=(",", ":")).encode()).hexdigest()
            with self.repository.edit(task_id) as row:
                self._upgrade(row)
                current = _find(row["candidates"], "candidate_id", candidate_id)
                if not current.get("digest"):
                    current.update({"digest": digest, "files": content,
                        "revision": result.get("revision", ""),
                        "materialization": result.get("materialization", ""),
                        "status": "staged", "staged_at": self.clock(), "error": None,
                        "bundle_summary": f"{len(content)} 个文件 · {total} bytes"})
                row["stage"] = "adapt"
                self._event(row, "candidate-staged", candidate_id=candidate_id)
        except Exception as error:
            with self.repository.edit(task_id) as row:
                self._upgrade(row)
                _find(row["candidates"], "candidate_id", candidate_id).update(
                    {"status": "failed", "error": str(error)[:500]})
                self._event(row, "candidate-stage-failed", candidate_id=candidate_id)
            raise
        return self.get_acquisition(task_id)

    async def check_capability(self, *, task_id: str, candidate_id: str) -> dict:
        self._authorize()
        candidate = _find(self.repository.get(task_id).get("candidates") or [],
                          "candidate_id", candidate_id)
        results = await asyncio.to_thread(self.checkers.run, candidate)
        with self.repository.edit(task_id) as row:
            self._upgrade(row)
            current = _find(row["candidates"], "candidate_id", candidate_id)
            current["checks"] = results
            current["checked_at"] = self.clock()
            row["validations"].append({"validation_id": "check_" + secrets.token_hex(10),
                "candidate_id": candidate_id, "kind": "compatibility-and-security",
                "status": "blocked" if any(result["status"] == "findings" for result in results) else "complete",
                "results": results, "at": self.clock(), "by": self.actor().principal_id})
            row["validations"] = row["validations"][-50:]
            row["stage"] = "validate"
            self._event(row, "candidate-checked", candidate_id=candidate_id)
        return self.get_acquisition(task_id)

    def promote_capability(self, *, task_id: str, candidate_id: str,
                           name: str, body: str, evidence: str) -> dict:
        self._authorize()
        require_permission(self.actor().permissions, "team.govern")
        body = _text(body, "接入提案", 50_000)
        evidence = _text(evidence, "送审依据", 4_000)
        proposal = yaml.safe_load(body)
        if not isinstance(proposal, dict):
            raise ValueError("接入提案须为 YAML mapping")
        with self.repository.edit(task_id) as row:
            self._upgrade(row)
            candidate = _find(row["candidates"], "candidate_id", candidate_id)
            if not candidate.get("digest"):
                raise ValueError("送审前必须固定候选版本")
            existing = next((item for item in row["events"]
                             if item.get("kind") == "draft-created"
                             and item.get("candidate_id") == candidate_id
                             and item.get("digest") == candidate["digest"]), None)
            if existing:
                return {**self.get_acquisition(task_id), "draft_id": existing["draft_id"]}
            envelope = {"proposal": proposal, "goal": row["goal"],
                "target_role": row["target_role"], "evidence": evidence,
                "provenance": {"source": candidate["source"], "locator": candidate["locator"],
                    "revision": candidate.get("revision", ""), "sha256": candidate["digest"]},
                "checks": candidate.get("checks") or []}
            result = self.team.create_draft(kind=candidate["kind"], title="能力建设 · " + name,
                reason=row["brief"], name=name,
                target_scope="role" if candidate["kind"] == "role" else "resource",
                body=yaml.safe_dump(envelope, allow_unicode=True, sort_keys=False),
                effect="目标角色：" + (row["target_role"] or "待指定"),
                source="team-construction:" + task_id)
            draft_id = result["draft"]["draft_id"]
            row["draft_ids"].append(draft_id)
            row["stage"] = "review"
            self._event(row, "draft-created", candidate_id=candidate_id,
                        digest=candidate["digest"], draft_id=draft_id)
        return {**self.get_acquisition(task_id), "draft_id": draft_id}

    @staticmethod
    def _bundle(files: object) -> tuple[dict[str, str], int]:
        if not isinstance(files, dict) or not 1 <= len(files) <= 100:
            raise ValueError("候选须包含 1..100 个文件")
        content, total = {}, 0
        for path, encoded in files.items():
            relative = PurePosixPath(path)
            if (not isinstance(path, str) or relative.is_absolute() or ".." in relative.parts
                    or "\\" in path or not path or len(path) > 240):
                raise ValueError("候选包含非法文件路径")
            raw = base64.b64decode(encoded, validate=True)
            total += len(raw)
            if total > 1_000_000:
                raise ValueError("候选超过 1 MB，请缩小范围")
            content[path] = base64.b64encode(raw).decode()
        return content, total

    def _add(self, task: dict, item: dict):
        ident = "cand_" + hashlib.sha256((item["source"] + ":" + item["locator"]).encode()).hexdigest()[:24]
        if any(row["candidate_id"] == ident for row in task["candidates"]):
            return
        if len(task["candidates"]) >= 100:
            raise ValueError("每项能力建设最多保存 100 个候选")
        task["candidates"].append({**item, "candidate_id": ident,
                                   "status": "discovered", "files": []})

    def _event(self, row: dict, kind: str, **detail: object) -> None:
        now = self.clock()
        row["updated_at"] = now
        row["events"].append({"kind": kind, "at": now,
                              "by": self.actor().principal_id, **detail})
        row["events"] = row["events"][-100:]

    @staticmethod
    def _upgrade(row: dict) -> None:
        row.setdefault("schema_version", 2)
        row.setdefault("title", row.get("brief", "")[:120])
        row.setdefault("goal", "introduce")
        row.setdefault("status", "active")
        row.setdefault("stage", "discover" if row.get("candidates") else "inspect")
        row.setdefault("validations", [])
        row.setdefault("events", [])
        row.setdefault("draft_ids", [])

    @classmethod
    def _public(cls, row: dict, detail: bool = True) -> dict:
        value = copy.deepcopy(row)
        cls._upgrade(value)
        value["candidate_count"] = len(value.get("candidates") or [])
        value["pending_action"] = "选择或查找方案" if value["stage"] in {"inspect", "discover"} else (
            "检查并形成接入提案" if value["stage"] in {"adapt", "validate"} else "等待审核")
        if not detail:
            keys = ("task_id", "title", "brief", "goal", "target_role", "status", "stage",
                    "updated_at", "candidate_count", "pending_action")
            return {key: value.get(key) for key in keys}
        for candidate in value.get("candidates") or []:
            files = candidate.pop("files", {})
            if isinstance(files, dict):
                candidate["files"] = [{"path": path, "bytes": len(base64.b64decode(content)),
                    "preview": base64.b64decode(content).decode("utf-8", errors="replace")[:20_000]}
                    for path, content in files.items()]
        value.pop("runs", None)
        return value
