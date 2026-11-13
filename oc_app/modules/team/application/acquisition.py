"""Team capability construction records and pinned external candidates."""

from __future__ import annotations

import asyncio
import base64
import copy
import hashlib
import json
from pathlib import PurePosixPath
import secrets
from contextlib import contextmanager

import yaml

from oc_app.platform.invocation.permissions import require_permission
from oc_app.platform.change_emission import emit_change
from oc_app.platform.resource_changes import ChangePublisher


_GOALS = frozenset({"introduce", "improve", "equip", "merge", "retire", "diagnose"})
_KINDS = frozenset({"any", "skill", "plugin", "role", "tool", "mcp", "repository"})
_STEP_ORDER = ("inspect", "prepare", "validate", "review", "effective")


def _steps(goal: str) -> list[dict]:
    applicable = ({"inspect", "validate"} if goal == "diagnose" else set(_STEP_ORDER))
    return [{"id": step, "applicable": step in applicable, "status": "pending"}
            for step in _STEP_ORDER]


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
                 target_receipts=None, delivery_receipts=None, changes: ChangePublisher | None = None):
        self.repository, self.sources, self.checkers = repository, sources, checkers
        self.team, self.actor, self.clock = team, actor, clock
        self.target_receipts = target_receipts
        self.delivery_receipts = delivery_receipts
        self.changes = changes

    def _authorize(self):
        require_permission(self.actor().permissions, "team.optimize")
        self.team.require_tenant("update")

    def acquisition_sources(self) -> dict:
        self._authorize()
        return {"sources": self.sources.descriptors(), "checkers": self.checkers.descriptors()}

    def list_acquisitions(self) -> dict:
        self._authorize()
        return {"tasks": [self._project(row, detail=False) for row in self.repository.list()]}

    def get_acquisition(self, task_id: str) -> dict:
        self._authorize()
        return {"task": self._project(self.repository.get(task_id))}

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
            "status": "active", "stage": "inspect", "outcome": None,
            "steps": _steps(goal), "created_by": self.actor().principal_id,
            "created_at": created, "updated_at": created,
            "candidates": [], "searches": [], "changes": [], "validations": [], "events": [
                {"event_id": "evt_" + secrets.token_hex(10), "sequence": 1,
                 "record_revision": 1, "kind": "created", "at": created,
                 "by": self.actor().principal_id}],
            "draft_ids": [], "assistant": {"active_run_id": None, "status": "idle"},
        }
        saved, created_new = self.repository.create_idempotent(row, request_key.strip())
        if created_new:
            self._changed(str(saved["task_id"]))
        return {"task": self._public(saved), "created": created_new}

    def add_requirement(self, *, task_id: str, requirement: str,
                        expected_revision: int) -> dict:
        """Persist a new user constraint before another collaborator turn."""
        self._authorize()
        requirement = _text(requirement, "补充要求")
        with self._edit(task_id) as row:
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
            previous = str((row.get("assistant") or {}).get("active_run_id") or "")
            row["assistant"] = {"active_run_id": None, "status": "superseded",
                                "superseded_run_id": previous or None,
                                "controller_generation": row["controller_generation"]}
            self._event(row, "requirement-added",
                        controller_generation=row["controller_generation"])
        return self.get_acquisition(task_id)

    def refine_goal(self, *, task_id: str, goal: str, expected_revision: int,
                    controller_generation: int, target_role: str = "",
                    title: str = "") -> dict:
        """Persist the collaborator's structured reading of a natural-language goal."""
        self._authorize()
        if goal not in _GOALS:
            raise ValueError("未知建设类型")
        if target_role:
            try:
                self.team.get_role(target_role)
            except KeyError as error:
                raise ValueError("目标 Role 不存在") from error
        if not isinstance(title, str) or len(title) > 120:
            raise ValueError("建设标题须不超过 120 字符")
        with self._edit(task_id) as row:
            self._upgrade(row)
            if (int(expected_revision) != int(row["revision"])
                    or int(controller_generation) != int(row["controller_generation"])):
                raise ValueError("建设目标已更新，请读取最新版本后重试")
            if row.get("draft_ids"):
                raise ValueError("已有审核单后不能重新分类建设目标")
            changed = (row["goal"] != goal or row["target_role"] != target_role
                       or bool(title.strip() and row["title"] != title.strip()))
            if not changed:
                return {"task": self._project(row), "changed": False}
            for change in row["changes"]:
                if change.get("status") == "prepared":
                    change["status"] = "superseded"
            row["goal"] = goal
            row["target_role"] = target_role
            if title.strip():
                row["title"] = title.strip()
            row["steps"] = _steps(goal)
            row["stage"] = "inspect"
            row["status"] = "active"
            self._event(row, "construction-goal-refined", goal=goal,
                        target_role=target_role,
                        controller_generation=row["controller_generation"])
        return {**self.get_acquisition(task_id), "changed": True}

    def control(self, *, task_id: str, action: str,
                expected_revision: int, controller_generation: int) -> dict:
        """Pause or resume automatic preparation without claiming run cancellation."""
        self._authorize()
        if action not in {"pause", "resume"}:
            raise ValueError("建设控制动作须为 pause 或 resume")
        with self._edit(task_id) as row:
            self._upgrade(row)
            if (int(expected_revision) != int(row["revision"])
                    or int(controller_generation) != int(row["controller_generation"])):
                raise ValueError("建设控制权已更新，请读取最新版本后重试")
            desired = "paused" if action == "pause" else "active"
            if row["status"] == desired:
                return {"task": self._public(row), "changed": False}
            row["controller_generation"] += 1
            row["status"] = desired
            previous = str((row.get("assistant") or {}).get("active_run_id") or "")
            row["assistant"] = {"active_run_id": None,
                                "status": "paused" if action == "pause" else "resuming",
                                "superseded_run_id": previous or None,
                                "controller_generation": row["controller_generation"]}
            self._event(row, "construction-" + action,
                        controller_generation=row["controller_generation"])
        return {**self.get_acquisition(task_id), "changed": True}

    def close_without_change(self, *, task_id: str, outcome: str,
                             summary: str, evidence_refs: list[str],
                             expected_revision: int) -> dict:
        """Finish a diagnosis or advisory construction with explicit evidence."""
        self._authorize()
        if outcome not in {"no_change", "recommendation_only"}:
            raise ValueError("无变更结束结果须为 no_change 或 recommendation_only")
        summary = _text(summary, "结束摘要", 4_000)
        if (not isinstance(evidence_refs, list) or not evidence_refs or len(evidence_refs) > 20
                or any(not isinstance(ref, str) or not ref.strip() or len(ref) > 1000
                       for ref in evidence_refs)):
            raise ValueError("无变更结束须包含 1..20 个证据引用")
        with self._edit(task_id) as row:
            self._upgrade(row)
            if int(expected_revision) != int(row["revision"]):
                raise ValueError("建设记录已更新，请读取最新版本后重试")
            if any(draft.get("status") == "pending"
                   for draft in self.team.construction_drafts(task_id)):
                raise ValueError("已有待审核改动，不能按无变更结束")
            row.update(status="completed", stage="validate", outcome=outcome,
                       completion={"summary": summary,
                                   "evidence_refs": [ref.strip() for ref in evidence_refs],
                                   "at": self.clock(), "by": self.actor().principal_id})
            self._event(row, "construction-completed", outcome=outcome,
                        artifact_refs=[ref.strip() for ref in evidence_refs])
        return self.get_acquisition(task_id)

    def bind_assistant_run(self, *, task_id: str, run_id: str,
                           status: str, error: str = "",
                           controller_generation: int | None = None) -> dict:
        """Project provider ownership into the construction for page recovery."""
        current = self.repository.get(task_id)
        self._upgrade(current)
        if controller_generation is None and run_id:
            assistant = current.get("assistant") or {}
            active = str(assistant.get("active_run_id") or "")
            if ((active and active != run_id) or
                    (not active and assistant.get("status") in {
                        "superseded", "paused", "resuming"})):
                return {"task": self._public(current), "ignored": True,
                        "reason": "run-is-not-current"}
        generation = (int(controller_generation) if controller_generation is not None
                      else int(current["controller_generation"]))
        if generation != int(current["controller_generation"]):
            return {"task": self._public(current), "ignored": True,
                    "reason": "superseded-controller-generation"}
        value = {"active_run_id": run_id or None, "status": str(status),
                 "error": str(error)[:500], "controller_generation": generation}
        if current["assistant"] == value:
            return {"task": self._public(current)}
        with self._edit(task_id) as row:
            self._upgrade(row)
            if generation != int(row["controller_generation"]):
                return {"task": self._public(row), "ignored": True,
                        "reason": "superseded-controller-generation"}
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
        with self._edit(task_id) as row:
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
        with self._edit(task_id) as row:
            self._upgrade(row)
            self._add(row, {"source": "url", "locator": url, "url": url,
                "name": url.split("/")[-1] or url, "description": "指定公开来源，尚未固定内容",
                "kind": kind, "metadata": {}})
            row["stage"] = "discover"
            self._event(row, "source-added")
        return self.get_acquisition(task_id)

    async def stage_capability(self, *, task_id: str, candidate_id: str,
                               component_id: str = "") -> dict:
        self._authorize()
        item = _find(self.repository.get(task_id).get("candidates") or [], "candidate_id", candidate_id)
        if item.get("digest") and not component_id:
            return self.get_acquisition(task_id)
        try:
            if component_id:
                component = _find(item.get("components") or [], "component_id", component_id)
                result = await self.sources.resolve_component(item, component)
            else:
                result = await self.sources.resolve(item)
            content, total = self._bundle(result.get("files"))
            digest = hashlib.sha256(json.dumps(content, sort_keys=True,
                separators=(",", ":")).encode()).hexdigest()
            with self._edit(task_id) as row:
                self._upgrade(row)
                current = _find(row["candidates"], "candidate_id", candidate_id)
                if not current.get("digest") or component_id:
                    current.update({"digest": digest, "files": content,
                        "revision": result.get("revision", ""),
                        "materialization": result.get("materialization", ""),
                        "kind": result.get("kind") or current.get("kind"),
                        "metadata": {**(current.get("metadata") or {}),
                                     **(result.get("metadata") or {})},
                        "components": result.get("components") or current.get("components") or [],
                        "selected_component": result.get("selected_component"),
                        "status": ("catalogued" if result.get("components")
                                   and not component_id else "staged"),
                        "staged_at": self.clock(), "error": None,
                        "bundle_summary": f"{len(content)} 个文件 · {total} bytes"})
                row["stage"] = "adapt"
                self._event(row, "candidate-staged", candidate_id=candidate_id,
                            component_id=component_id or None)
        except Exception as error:
            with self._edit(task_id) as row:
                self._upgrade(row)
                current = _find(row["candidates"], "candidate_id", candidate_id)
                if component_id and current.get("components"):
                    _find(current["components"], "component_id", component_id).update(
                        {"status": "failed", "error": str(error)[:500]})
                    current.update(status="catalogued", error=None)
                else:
                    current.update(status="failed", error=str(error)[:500])
                self._event(row, "candidate-stage-failed", candidate_id=candidate_id)
            raise
        return self.get_acquisition(task_id)

    async def check_capability(self, *, task_id: str, candidate_id: str) -> dict:
        self._authorize()
        candidate = _find(self.repository.get(task_id).get("candidates") or [],
                          "candidate_id", candidate_id)
        results = await asyncio.to_thread(self.checkers.run, candidate)
        with self._edit(task_id) as row:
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

    def prepare_change(self, *, task_id: str, name: str,
                       description: str, expected_revision: int,
                       candidate_id: str = "", existing_kind: str = "",
                       existing_name: str = "", request_key: str = "") -> dict:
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
        with self._edit(task_id) as row:
            self._upgrade(row)
            if int(expected_revision) != int(row["revision"]):
                raise ValueError("建设记录已更新，请读取最新版本后重试")
            if bool(candidate_id) == bool(existing_name or existing_kind):
                raise ValueError("须且只能选择一个固定候选或内部能力目标")
            if candidate_id:
                candidate = _find(row["candidates"], "candidate_id", candidate_id)
                if not candidate.get("digest"):
                    raise ValueError("准备改动前必须固定候选版本")
                source = {"provider": candidate["source"],
                          "locator": candidate["locator"],
                          "revision": candidate.get("revision") or "content-addressed",
                          "sha256": candidate["digest"]}
                capability_kind = candidate["kind"]
                adaptation_files = sorted((candidate.get("files") or {}).keys())
                source_candidate_id = candidate_id
                candidate_digest = candidate["digest"]
            else:
                if row["goal"] not in {"improve", "equip", "merge", "retire", "diagnose"}:
                    raise ValueError("引入新能力须选择一个已固定候选")
                material = self.team.capability_material(existing_kind, existing_name)
                if row["goal"] == "equip":
                    if existing_kind != "role":
                        raise ValueError("调整装备须以现有 Role 为内部目标")
                    if row["target_role"] and row["target_role"] != existing_name:
                        raise ValueError("内部 Role 与建设记录影响对象不一致")
                    row["target_role"] = existing_name
                source = {"provider": "team-declarations",
                          "locator": f"{existing_kind}:{existing_name}",
                          "revision": "content-addressed",
                          "sha256": material["sha256"]}
                capability_kind = existing_kind
                adaptation_files = [material["path"]]
                source_candidate_id = ""
                candidate_digest = material["sha256"]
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
                "capability": {"kind": capability_kind, "name": name,
                               "description": description},
                "target": {"role": row["target_role"] or None},
                "source": source,
                "adaptation": {"files": adaptation_files,
                               "instructions": description, "status": "prepared"},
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
                "candidate_id": source_candidate_id, "candidate_digest": candidate_digest,
                "change_digest": change_digest, "request_digest": key_digest if request_key else "",
                "name": name, "description": description, "kind": capability_kind,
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
        with self._edit(task_id) as row:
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
        with self._edit(task_id) as row:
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
        with self._edit(task_id) as row:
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

    def _changed(self, task_id: str) -> None:
        emit_change(self.changes, "team", task_id, scope={
            "read_path": "/v1/team/ops/acquisition", "query": {"task_id": task_id},
        })

    @contextmanager
    def _edit(self, task_id: str):
        with self.repository.edit(task_id) as row:
            previous = copy.deepcopy(row)
            yield row
            changed = previous != row
        if changed:
            self._changed(task_id)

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
        row.setdefault("outcome", None)
        row.setdefault("steps", _steps(str(row.get("goal") or "introduce")))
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
        waiting_for_component = any(
            candidate.get("status") == "catalogued"
            and candidate.get("components")
            and not candidate.get("selected_component")
            for candidate in value.get("candidates") or [])
        value["pending_action"] = (
            "建设已结束" if value["status"] == "completed" else
            "选择具体 Skill" if waiting_for_component else
            "选择或查找方案" if value["stage"] in {"inspect", "discover"} else
            "检查并形成接入提案" if value["stage"] in {"adapt", "prepare", "validate"} else
            "等待审核" if value["stage"] == "review" else "等待生效确认")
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

    def _project(self, row: dict, *, detail: bool = True) -> dict:
        """Join owned governance and delivery facts without mutating a read."""
        value = self._public(row, detail=detail)
        task_id = str(value.get("task_id") or "")
        drafts = self.team.construction_drafts(task_id)
        draft_ids = set(value.get("draft_ids") or [])
        # Legacy manual promotion may have persisted the Draft only in the
        # Team repository after a process crash.  Source ownership is stronger
        # than an incomplete local ID list, so retain both here.
        owned = [draft for draft in drafts
                 if not draft_ids or draft.get("draft_id") in draft_ids
                 or draft.get("source") == "team-construction:" + task_id]
        receipts: list[dict] = []
        if self.delivery_receipts is not None:
            refs = {"team://construction/" + task_id,
                    *("team://draft/" + str(draft.get("draft_id") or "") for draft in owned)}
            receipts = [dict(receipt) for receipt in self.delivery_receipts()
                        if refs.intersection(str(ref) for ref in receipt.get("target_refs") or [])]
        value["drafts"] = owned
        value["current_draft_id"] = ((row.get("draft_ids") or [None])[-1])
        value["delivery_receipts"] = receipts
        self._project_lifecycle(value)
        self._project_steps(value)
        return value

    @staticmethod
    def _project_lifecycle(value: dict) -> None:
        drafts = value.get("drafts") or []
        receipts = value.get("delivery_receipts") or []
        current_id = value.get("current_draft_id")
        current = next((draft for draft in drafts
                        if draft.get("draft_id") == current_id), None)
        decision = str((current or {}).get("status") or "")
        failed = next((receipt for receipt in receipts
                       if receipt.get("outcome") in {"failed", "rolled_back"}), None)
        verified = next((receipt for receipt in receipts
                         if receipt.get("type") == "distribution"
                         and receipt.get("outcome") == "verified"), None)
        applied = next((receipt for receipt in receipts
                        if receipt.get("outcome") == "applied"), None)
        if verified:
            value.update(stage="effective", status="completed", outcome="applied",
                         pending_action="已在目标环境生效")
        elif failed:
            value.update(stage="effective", status="waiting_input", outcome=None,
                         pending_action="实施失败，查看回执后决定下一步")
        elif applied:
            value.update(stage="effective", status="active", outcome=None,
                         pending_action="已应用，等待目标环境确认")
        elif decision == "approved":
            value.update(stage="effective", status="active", outcome=None,
                         pending_action="已批准，等待实施")
        elif decision in {"dismissed", "revision_requested"}:
            value.update(stage="prepare", status="waiting_input", outcome=None,
                         pending_action="审核已退回，等待修订")
        elif decision == "pending":
            value.update(stage="review", status="waiting_input", outcome=None,
                         pending_action="等待你审核明确改动")
        else:
            value.setdefault("outcome", None)

    @staticmethod
    def _project_steps(value: dict) -> None:
        has_change = bool(value.get("changes"))
        passed = any(item.get("kind") == "target-runtime" and item.get("outcome") == "passed"
                     for item in value.get("validations") or [])
        draft = next((item for item in value.get("drafts") or []
                      if item.get("draft_id") == value.get("current_draft_id")), None)
        approved = (draft or {}).get("status") == "approved"
        verified = value.get("outcome") == "applied"
        no_change = value.get("outcome") in {"no_change", "recommendation_only"}
        facts = {
            "inspect": bool(value.get("candidates") or has_change or no_change),
            "prepare": has_change,
            "validate": passed or no_change,
            "review": approved,
            "effective": verified,
        }
        steps = copy.deepcopy(value.get("steps") or _steps(value.get("goal") or "introduce"))
        if has_change:
            for step in steps:
                step["applicable"] = True
        current = str(value.get("stage") or "inspect")
        current = "prepare" if current in {"discover", "adapt"} else current
        for step in steps:
            ident = step["id"]
            if no_change and ident in {"prepare", "review", "effective"}:
                step.update(applicable=False, status="skipped",
                            summary="本次结论不需要声明变更")
            elif not step.get("applicable"):
                step.update(status="skipped", summary="此类建设不需要该阶段")
            elif facts.get(ident):
                step["status"] = "done"
            elif ident == current and value.get("status") != "completed":
                step["status"] = "current"
            else:
                step["status"] = "pending"
        value["steps"] = steps
