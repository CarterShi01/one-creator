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

    def __init__(self, *, repository, sources, checkers, team, actor, clock,
                 target_receipts=None):
        self.repository, self.sources, self.checkers = repository, sources, checkers
        self.team, self.actor, self.clock = team, actor, clock
        self.target_receipts = target_receipts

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
                           goal: str = "introduce", title: str = "",
                           request_key: str = "") -> dict:
        self._authorize()
        brief = _text(brief, "建设目标")
        if goal not in _GOALS:
            raise ValueError("未知建设类型")
        if target_role:
            try:
                self.team.get_role(target_role)
            except KeyError as error:
                raise ValueError("目标 Role 不存在") from error
        if request_key and (not isinstance(request_key, str) or len(request_key) > 128):
            raise ValueError("request_key 须不超过 128 字符")
        task_id = "ta_" + secrets.token_hex(12)
        created = self.clock()
        row = {
            "schema_version": 3, "task_id": task_id,
            "title": title.strip()[:120] if title.strip() else brief[:120],
            "brief": brief, "goal": goal, "target_role": target_role,
            "request_key": request_key.strip(), "revision": 1,
            "controller_generation": 1,
            "requirements": [],
            "status": "active", "stage": "inspect", "created_by": self.actor().principal_id,
            "created_at": created, "updated_at": created,
            "candidates": [], "searches": [], "changes": [], "validations": [], "events": [
                {"event_id": "evt_" + secrets.token_hex(10), "sequence": 1,
                 "record_revision": 1, "kind": "created", "at": created,
                 "by": self.actor().principal_id}],
            "draft_ids": [], "assistant": {"active_run_id": None, "status": "idle"},
        }
        saved, created_new = self.repository.create_idempotent(row, request_key.strip())
        return {"task": self._public(saved), "created": created_new}

    def add_requirement(self, *, task_id: str, requirement: str,
                        expected_revision: int) -> dict:
        """Persist a new user constraint before another collaborator turn."""
        self._authorize()
        requirement = _text(requirement, "补充要求")
        with self.repository.edit(task_id) as row:
            self._upgrade(row)
            if int(expected_revision) != int(row["revision"]):
                raise ValueError("建设记录已更新，请读取最新版本后重试")
            row["requirements"].append({"text": requirement, "at": self.clock(),
                                        "by": self.actor().principal_id})
            row["requirements"] = row["requirements"][-30:]
            for change in row["changes"]:
                if change.get("status") == "prepared":
                    change["status"] = "superseded"
            row["controller_generation"] += 1
            row["status"] = "active"
            row["stage"] = "inspect"
            self._event(row, "requirement-added",
                        controller_generation=row["controller_generation"])
        return self.get_acquisition(task_id)

    def control(self, *, task_id: str, action: str,
                expected_revision: int, controller_generation: int) -> dict:
        """Pause or resume automatic preparation without claiming run cancellation."""
        self._authorize()
        if action not in {"pause", "resume"}:
            raise ValueError("建设控制动作须为 pause 或 resume")
        with self.repository.edit(task_id) as row:
            self._upgrade(row)
            if (int(expected_revision) != int(row["revision"])
                    or int(controller_generation) != int(row["controller_generation"])):
                raise ValueError("建设控制权已更新，请读取最新版本后重试")
            desired = "paused" if action == "pause" else "active"
            if row["status"] == desired:
                return {"task": self._public(row), "changed": False}
            row["controller_generation"] += 1
            row["status"] = desired
            self._event(row, "construction-" + action,
                        controller_generation=row["controller_generation"])
        return {**self.get_acquisition(task_id), "changed": True}

    def bind_assistant_run(self, *, task_id: str, run_id: str,
                           status: str, error: str = "") -> dict:
        """Project provider ownership into the construction for page recovery."""
        value = {"active_run_id": run_id or None,
                 "status": str(status), "error": str(error)[:500]}
        current = self.repository.get(task_id)
        self._upgrade(current)
        if current["assistant"] == value:
            return {"task": self._public(current)}
        with self.repository.edit(task_id) as row:
            self._upgrade(row)
            if row["assistant"] == value:
                return {"task": self._public(row)}
            row["assistant"] = value
            self._event(row, "assistant-run-bound", run_id=run_id, status=status)
        return self.get_acquisition(task_id)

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
            states = {str(result.get("status") or "failed") for result in results}
            validation_status = (
                "blocked" if "findings" in states else
                "failed" if "failed" in states else
                "incomplete" if "unavailable" in states else
                "needs-adaptation" if "needs-adaptation" in states else
                "complete"
            )
            row["validations"].append({"validation_id": "check_" + secrets.token_hex(10),
                "candidate_id": candidate_id, "kind": "compatibility-and-security",
                "status": validation_status,
                "results": results, "at": self.clock(), "by": self.actor().principal_id})
            row["validations"] = row["validations"][-50:]
            row["stage"] = "validate"
            self._event(row, "candidate-checked", candidate_id=candidate_id)
        return self.get_acquisition(task_id)

    def prepare_change(self, *, task_id: str, candidate_id: str, name: str,
                       description: str, expected_revision: int,
                       request_key: str = "") -> dict:
        """Create a versioned declaration proposal without asking for YAML input."""
        self._authorize()
        name = _text(name, "能力名称", 64)
        if not name[0].isalpha() or name.lower() != name or any(
                not (character.isalnum() or character == "-") for character in name):
            raise ValueError("能力名称须为小写字母开头的 kebab-case")
        description = _text(description, "能力说明", 4_000)
        request_key = str(request_key or "").strip()
        if len(request_key) > 128:
            raise ValueError("request_key 须不超过 128 字符")
        with self.repository.edit(task_id) as row:
            self._upgrade(row)
            if int(expected_revision) != int(row["revision"]):
                raise ValueError("建设记录已更新，请读取最新版本后重试")
            candidate = _find(row["candidates"], "candidate_id", candidate_id)
            if not candidate.get("digest"):
                raise ValueError("准备改动前必须固定候选版本")
            key_digest = hashlib.sha256(json.dumps({
                "record": task_id, "request_key": request_key,
            }, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
            existing = next((change for change in row["changes"]
                             if request_key and change.get("request_digest") == key_digest), None)
            if existing:
                return {"task": self._public(row), "change": copy.deepcopy(existing),
                        "created": False}
            proposal = {
                "schema": "oc.team-capability-change/1",
                "operation": row["goal"],
                "capability": {"kind": candidate["kind"], "name": name,
                               "description": description},
                "target": {"role": row["target_role"] or None},
                "source": {"provider": candidate["source"],
                           "locator": candidate["locator"],
                           "revision": candidate.get("revision") or "content-addressed",
                           "sha256": candidate["digest"]},
                "adaptation": {"files": sorted((candidate.get("files") or {}).keys()),
                               "status": "prepared"},
            }
            change_digest = hashlib.sha256(json.dumps(
                proposal, ensure_ascii=False, sort_keys=True,
                separators=(",", ":")).encode()).hexdigest()
            same = next((change for change in row["changes"]
                         if change.get("change_digest") == change_digest), None)
            if same:
                return {"task": self._public(row), "change": copy.deepcopy(same),
                        "created": False}
            change = {
                "change_id": "chg_" + secrets.token_hex(10), "revision": 1,
                "candidate_id": candidate_id, "candidate_digest": candidate["digest"],
                "change_digest": change_digest, "request_digest": key_digest if request_key else "",
                "name": name, "description": description, "kind": candidate["kind"],
                "target_role": row["target_role"], "proposal": proposal,
                "body": yaml.safe_dump(proposal, allow_unicode=True, sort_keys=False),
                "status": "prepared", "created_at": self.clock(),
                "created_by": self.actor().principal_id,
            }
            row["changes"].append(change)
            row["stage"] = "prepare"
            self._event(row, "change-prepared", candidate_id=candidate_id,
                        change_id=change["change_id"], change_digest=change_digest)
        return {**self.get_acquisition(task_id), "change": copy.deepcopy(change),
                "created": True}

    def record_target_validation(self, *, task_id: str, change_id: str,
                                 expected_revision: int, target_hand: str,
                                 provider_run_ref: str, outcome: str,
                                 summary: str, evidence_refs: list[str],
                                 policy_version: str = "team-target-v1") -> dict:
        """Bind an actual target-Hand receipt to one exact prepared change."""
        self._authorize()
        if outcome not in {"passed", "findings", "failed"}:
            raise ValueError("验证结果须为 passed、findings 或 failed")
        target_hand = _text(target_hand, "目标 Hand", 200)
        provider_run_ref = _text(provider_run_ref, "运行回执", 500)
        summary = _text(summary, "验证摘要", 4_000)
        if (not isinstance(evidence_refs, list) or not evidence_refs or len(evidence_refs) > 20
                or any(not isinstance(ref, str) or not ref.strip() or len(ref) > 1000
                       for ref in evidence_refs)):
            raise ValueError("验证须包含 1..20 个有效证据引用")
        if self.target_receipts is None:
            raise RuntimeError("目标 Hand 回执校验未配置")
        receipt = self.target_receipts(provider_run_ref)
        if not isinstance(receipt, dict) or not receipt.get("ref"):
            raise ValueError("目标 Hand 运行回执不存在")
        with self.repository.edit(task_id) as row:
            self._upgrade(row)
            if int(expected_revision) != int(row["revision"]):
                raise ValueError("建设记录已更新，请读取最新版本后重试")
            change = _find(row["changes"], "change_id", change_id)
            if row["target_role"]:
                role = self.team.get_role(row["target_role"])
                declared_hand = str(role.get("hand") or role.get("runtime") or "")
                if declared_hand and target_hand not in {declared_hand, f"hand://{declared_hand}"}:
                    raise ValueError("验证 Hand 与目标 Role 的声明不一致")
            receipt_digest = hashlib.sha256(json.dumps({
                "change_digest": change["change_digest"], "target_hand": target_hand,
                "provider_run_ref": provider_run_ref, "policy_version": policy_version,
                "evidence_refs": evidence_refs,
            }, ensure_ascii=False, sort_keys=True,
                separators=(",", ":")).encode()).hexdigest()
            existing = next((validation for validation in row["validations"]
                             if validation.get("receipt_digest") == receipt_digest), None)
            if existing:
                return {"task": self._public(row), "validation": copy.deepcopy(existing),
                        "created": False}
            validation = {
                "validation_id": "val_" + secrets.token_hex(10),
                "kind": "target-runtime", "change_id": change_id,
                "change_digest": change["change_digest"], "target_hand": target_hand,
                "provider_run_ref": provider_run_ref, "policy_version": policy_version,
                "outcome": outcome, "status": outcome, "summary": summary,
                "evidence_refs": [ref.strip() for ref in evidence_refs],
                "provider_receipt": {key: receipt.get(key) for key in (
                    "ref", "status", "agent_ref", "host_ref", "updated_at") if receipt.get(key) is not None},
                "receipt_digest": receipt_digest, "at": self.clock(),
                "by": self.actor().principal_id,
            }
            row["validations"].append(validation)
            row["validations"] = row["validations"][-50:]
            row["stage"] = "validate"
            self._event(row, "target-validation-recorded", change_id=change_id,
                        validation_id=validation["validation_id"], outcome=outcome)
        return {**self.get_acquisition(task_id), "validation": copy.deepcopy(validation),
                "created": True}

    def submit_change(self, *, task_id: str, change_id: str,
                      expected_revision: int, request_key: str = "") -> dict:
        """Submit one prepared and target-validated revision for human review."""
        self._authorize()
        request_key = str(request_key or "").strip()
        if len(request_key) > 128:
            raise ValueError("request_key 须不超过 128 字符")
        with self.repository.edit(task_id) as row:
            self._upgrade(row)
            if int(expected_revision) != int(row["revision"]):
                raise ValueError("建设记录已更新，请读取最新版本后重试")
            change = _find(row["changes"], "change_id", change_id)
            evidence = [validation for validation in row["validations"]
                        if validation.get("change_digest") == change["change_digest"]
                        and validation.get("kind") == "target-runtime"]
            passed = [validation for validation in evidence
                      if validation.get("outcome") == "passed"]
            if not passed:
                raise ValueError("提交审核前须有绑定当前改动版本的目标 Hand 通过回执")
            submission_digest = hashlib.sha256(json.dumps({
                "change_digest": change["change_digest"],
                "validation_digests": sorted(item["receipt_digest"] for item in evidence),
            }, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
            request_digest = (hashlib.sha256((task_id + "\0" + request_key).encode()).hexdigest()
                              if request_key else "")
            existing = next((event for event in row["events"]
                             if event.get("kind") == "draft-created"
                             and (event.get("submission_digest") == submission_digest
                                  or request_digest and event.get("request_digest") == request_digest)), None)
            if existing:
                return {**self.get_acquisition(task_id), "draft_id": existing["draft_id"],
                        "created": False}
            envelope = {"proposal": change["proposal"],
                        "change_digest": change["change_digest"],
                        "validations": evidence}
            result = self.team.submit_draft(
                kind=change["kind"], title="能力建设 · " + change["name"],
                reason=row["brief"], name=change["name"],
                target_scope="role" if change["kind"] == "role" else "resource",
                body=yaml.safe_dump(envelope, allow_unicode=True, sort_keys=False),
                effect="目标角色：" + (row["target_role"] or "待指定"),
                source="team-construction:" + task_id,
                idempotency_key=submission_digest,
            )
            draft_id = result["draft"]["draft_id"]
            row["draft_ids"].append(draft_id)
            change.update({"status": "submitted", "draft_id": draft_id,
                           "submitted_at": self.clock()})
            row["stage"] = "review"
            self._event(row, "draft-created", change_id=change_id,
                        change_digest=change["change_digest"],
                        submission_digest=submission_digest,
                        request_digest=request_digest, draft_id=draft_id)
        return {**self.get_acquisition(task_id), "draft_id": draft_id,
                "created": True}

    def promote_capability(self, *, task_id: str, candidate_id: str,
                           name: str, body: str, evidence: str) -> dict:
        self._authorize()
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
            change_digest = hashlib.sha256(json.dumps({
                "candidate_digest": candidate["digest"],
                "target_role": row["target_role"], "proposal": proposal,
                "evidence": evidence,
            }, sort_keys=True, ensure_ascii=False,
                separators=(",", ":")).encode()).hexdigest()
            existing = next((item for item in row["events"]
                             if item.get("kind") == "draft-created"
                             and item.get("change_digest") == change_digest), None)
            if existing:
                return {**self.get_acquisition(task_id), "draft_id": existing["draft_id"]}
            envelope = {"proposal": proposal, "goal": row["goal"],
                "target_role": row["target_role"], "evidence": evidence,
                "provenance": {"source": candidate["source"], "locator": candidate["locator"],
                    "revision": candidate.get("revision", ""), "sha256": candidate["digest"]},
                "checks": candidate.get("checks") or [], "change_digest": change_digest}
            result = self.team.submit_draft(kind=candidate["kind"], title="能力建设 · " + name,
                reason=row["brief"], name=name,
                target_scope="role" if candidate["kind"] == "role" else "resource",
                body=yaml.safe_dump(envelope, allow_unicode=True, sort_keys=False),
                effect="目标角色：" + (row["target_role"] or "待指定"),
                source="team-construction:" + task_id,
                idempotency_key=change_digest)
            draft_id = result["draft"]["draft_id"]
            row["draft_ids"].append(draft_id)
            row["stage"] = "review"
            self._event(row, "draft-created", candidate_id=candidate_id,
                        digest=candidate["digest"], change_digest=change_digest,
                        draft_id=draft_id)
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
        row["revision"] = int(row.get("revision") or 0) + 1
        row["events"].append({"event_id": "evt_" + secrets.token_hex(10),
                              "sequence": (int(row["events"][-1].get("sequence") or 0) + 1
                                           if row["events"] else 1),
                              "record_revision": row["revision"], "kind": kind, "at": now,
                              "by": self.actor().principal_id, **detail})
        row["events"] = row["events"][-100:]

    @staticmethod
    def _upgrade(row: dict) -> None:
        row.setdefault("schema_version", 3)
        row.setdefault("revision", 1)
        row.setdefault("controller_generation", 1)
        row.setdefault("requirements", [])
        row.setdefault("title", row.get("brief", "")[:120])
        row.setdefault("goal", "introduce")
        row.setdefault("status", "active")
        row.setdefault("stage", "discover" if row.get("candidates") else "inspect")
        row.setdefault("validations", [])
        row.setdefault("changes", [])
        row.setdefault("events", [])
        row.setdefault("draft_ids", [])
        row.setdefault("assistant", {"active_run_id": None, "status": "idle"})

    @classmethod
    def _public(cls, row: dict, detail: bool = True) -> dict:
        value = copy.deepcopy(row)
        cls._upgrade(value)
        value["candidate_count"] = len(value.get("candidates") or [])
        value["pending_action"] = "选择或查找方案" if value["stage"] in {"inspect", "discover"} else (
            "检查并形成接入提案" if value["stage"] in {"adapt", "validate"} else "等待审核")
        if not detail:
            keys = ("task_id", "title", "brief", "goal", "target_role", "status", "stage",
                    "updated_at", "candidate_count", "pending_action", "revision",
                    "controller_generation", "assistant")
            return {key: value.get(key) for key in keys}
        for candidate in value.get("candidates") or []:
            files = candidate.pop("files", {})
            if isinstance(files, dict):
                candidate["files"] = [{"path": path, "bytes": len(base64.b64decode(content)),
                    "preview": base64.b64decode(content).decode("utf-8", errors="replace")[:20_000]}
                    for path, content in files.items()]
        value.pop("runs", None)
        return value
