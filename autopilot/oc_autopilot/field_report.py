"""Validate and persist redacted Windows Field Lab observations in central OC.

The Observer owns this narrow handoff. It never uploads provider transcripts,
credentials or arbitrary attachments: one bounded JSON report becomes either a
deduplicated manual Task or a comment on an explicitly selected Task.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

SCHEMA_V1 = "oc.windows-field-observation/1"
SCHEMA_V2 = "oc.windows-field-observation/2"
SCHEMA = SCHEMA_V1
SCHEMAS = {SCHEMA_V1, SCHEMA_V2}
SOURCES = {"daily", "regression", "onboarding", "upgrade", "chaos"}
SEVERITIES = {"critical", "high", "medium", "low", "none"}
REPRODUCIBILITY = {"always", "intermittent", "once", "not-applicable"}
VERDICTS = {"符合", "有摩擦", "错误", "未演练"}
ROLLBACK_IMPACTS = {"none", "candidate-rejected", "rolled-back", "data-risk", "unknown"}
CANDIDATE_RESULTS = {"accepted", "rolled-back", "rejected", "not-tested"}
DEFENDER = {"enabled", "disabled", "unknown"}
PROXY = {"configured", "none", "unknown"}
CLIENT_MODES = {"create", "join", "unconfigured"}
MAX_REPORT_BYTES = 128 * 1024
_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{2,99}$")
_PROJECT = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
_HEX32 = re.compile(r"^[a-f0-9]{32}$")
_SHA256 = re.compile(r"^[a-f0-9]{64}$")
_REVISION = re.compile(r"^[a-f0-9]{7,40}$")
_SAFE_FILE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,159}$")
_MACHINE = re.compile(r"^machine://[a-z0-9][a-z0-9._-]{0,79}$")
_AGENT = re.compile(r"^[a-z][a-z0-9-]{0,39}$")
_TASK_ID = re.compile(r"^(?:work://task/)?([1-9][0-9]*)$")
_SECRET_VALUE = re.compile(
    r"(?:\bAuthorization\s*:\s*Bearer\s+[A-Za-z0-9._~+/=-]+|"
    r"\bBearer\s+[A-Za-z0-9._~+/=-]{16,}|\boc_(?:hand|client|lease)_[A-Za-z0-9._-]+|"
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----)", re.IGNORECASE,
)
_SECRET_KEY = re.compile(
    r"(?:^|_)(?:token|secret|password|cookie|authorization|credential|private_?key|lease)(?:$|_)",
    re.IGNORECASE,
)


def _object(value: Any, required: set[str], label: str, optional: set[str] | None = None) -> dict:
    if not isinstance(value, dict):
        raise ValueError(f"{label} 必须是对象")
    keys = set(value)
    optional = optional or set()
    if not required <= keys or keys - required - optional:
        raise ValueError(f"{label} 字段不完整或含未允许字段")
    return value


def _text(value: Any, label: str, limit: int) -> str:
    if not isinstance(value, str) or value != value.strip() or not value or len(value) > limit:
        raise ValueError(f"{label} 为空、未规范化或过长")
    if any(ord(char) < 32 and char not in "\n\t" for char in value):
        raise ValueError(f"{label} 含控制字符")
    return value


def _choice(value: Any, choices: set[str], label: str) -> str:
    selected = _text(value, label, 80)
    if selected not in choices:
        raise ValueError(f"{label} 不受支持")
    return selected


def _bounded_int(value: Any, label: str) -> int:
    if type(value) is not int or value < 0 or value > 2**63 - 1:
        raise ValueError(f"{label} 必须是非负整数")
    return value


def _no_secrets(value: Any, path: str = "report") -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            if _SECRET_KEY.search(str(key)):
                raise ValueError(f"{path} 含敏感字段名")
            _no_secrets(item, f"{path}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            _no_secrets(item, f"{path}[{index}]")
    elif isinstance(value, str) and _SECRET_VALUE.search(value):
        raise ValueError(f"{path} 看起来含凭据或私钥")


def validate_report(value: Any) -> dict:
    """Return *value* after strict, side-effect-free validation."""

    report = _object(value, {
        "schema", "observation_id", "observed_at", "source", "project",
        "environment", "observation", "evidence", "candidate",
    }, "报告")
    schema = report["schema"]
    if schema not in SCHEMAS:
        raise ValueError("Windows Field Lab 报告 schema 不受支持")
    if not _ID.fullmatch(_text(report["observation_id"], "observation_id", 100)):
        raise ValueError("observation_id 格式无效")
    observed_at = _text(report["observed_at"], "observed_at", 64)
    try:
        moment = datetime.fromisoformat(observed_at.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError("observed_at 不是 ISO 8601 时间") from error
    if moment.tzinfo is None:
        raise ValueError("observed_at 必须带时区")
    _choice(report["source"], SOURCES, "source")
    if not _PROJECT.fullmatch(_text(report["project"], "project", 63)):
        raise ValueError("project slug 无效")

    environment_fields = {
        "machine_id", "instance_id", "oc_app_version", "runtime_release",
        "windows_build", "locale", "architecture", "memory_bytes",
        "free_disk_bytes", "defender", "proxy", "agents",
    }
    if schema == SCHEMA_V2:
        environment_fields.add("client_mode")
    environment = _object(report["environment"], environment_fields, "environment")
    if not _ID.fullmatch(_text(environment["machine_id"], "machine_id", 100)):
        raise ValueError("machine_id 格式无效")
    instance_id = environment["instance_id"]
    if schema == SCHEMA_V1:
        if not _HEX32.fullmatch(_text(instance_id, "instance_id", 32)):
            raise ValueError("instance_id 格式无效")
    else:
        client_mode = _choice(environment["client_mode"], CLIENT_MODES, "client_mode")
        if client_mode == "create":
            if not isinstance(instance_id, str) or not _HEX32.fullmatch(instance_id):
                raise ValueError("create 模式必须有本地 instance_id")
        elif instance_id is not None and (
                not isinstance(instance_id, str) or not _HEX32.fullmatch(instance_id)):
            raise ValueError("远程或未配置客户端的 instance_id 必须为空或为规范 ID")
    for key, limit in (("oc_app_version", 80), ("runtime_release", 120),
                       ("windows_build", 160), ("locale", 40), ("architecture", 40)):
        _text(environment[key], key, limit)
    _bounded_int(environment["memory_bytes"], "memory_bytes")
    _bounded_int(environment["free_disk_bytes"], "free_disk_bytes")
    _choice(environment["defender"], DEFENDER, "defender")
    _choice(environment["proxy"], PROXY, "proxy")
    agents = environment["agents"]
    if not isinstance(agents, list) or len(agents) > 12:
        raise ValueError("agents 必须是最多 12 项的数组")
    for index, agent in enumerate(agents):
        item = _object(agent, {"product", "version"}, f"agents[{index}]")
        _text(item["product"], f"agents[{index}].product", 80)
        _text(item["version"], f"agents[{index}].version", 80)

    observation = _object(report["observation"], {
        "title", "severity", "reproducibility", "expected", "actual", "steps",
        "founder_verdict", "rollback_impact",
    }, "observation")
    _text(observation["title"], "title", 160)
    _choice(observation["severity"], SEVERITIES, "severity")
    _choice(observation["reproducibility"], REPRODUCIBILITY, "reproducibility")
    _text(observation["expected"], "expected", 2000)
    _text(observation["actual"], "actual", 2000)
    steps = observation["steps"]
    if not isinstance(steps, list) or not steps or len(steps) > 20:
        raise ValueError("steps 必须是 1 至 20 项的数组")
    for index, step in enumerate(steps):
        _text(step, f"steps[{index}]", 1000)
    _choice(observation["founder_verdict"], VERDICTS, "founder_verdict")
    _choice(observation["rollback_impact"], ROLLBACK_IMPACTS, "rollback_impact")

    evidence = report["evidence"]
    if not isinstance(evidence, list) or len(evidence) > 20:
        raise ValueError("evidence 必须是最多 20 项的数组")
    for index, entry in enumerate(evidence):
        item = _object(entry, {"kind", "name", "sha256", "redacted"}, f"evidence[{index}]")
        _text(item["kind"], f"evidence[{index}].kind", 80)
        if not _SAFE_FILE.fullmatch(_text(item["name"], f"evidence[{index}].name", 160)):
            raise ValueError("evidence name 必须只是安全文件名")
        if not _SHA256.fullmatch(_text(item["sha256"], f"evidence[{index}].sha256", 64)):
            raise ValueError("evidence SHA-256 无效")
        if item["redacted"] is not True:
            raise ValueError("Field Lab 只接受已脱敏 evidence")

    candidate = report["candidate"]
    if candidate is not None:
        item = _object(candidate, {
            "source_revision", "app_version", "runtime_release", "result", "fixing_commit",
        }, "candidate")
        if not _REVISION.fullmatch(_text(item["source_revision"], "source_revision", 40)):
            raise ValueError("candidate source_revision 无效")
        _text(item["app_version"], "candidate app_version", 80)
        _text(item["runtime_release"], "candidate runtime_release", 120)
        _choice(item["result"], CANDIDATE_RESULTS, "candidate result")
        if item["fixing_commit"] is not None and not _REVISION.fullmatch(
                _text(item["fixing_commit"], "fixing_commit", 40)):
            raise ValueError("fixing_commit 无效")

    _no_secrets(report)
    encoded = json.dumps(report, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(encoded) > MAX_REPORT_BYTES:
        raise ValueError("Windows Field Lab 报告超过 128 KiB")
    return report


def load_report(path: str | Path) -> dict:
    file = Path(path).expanduser()
    try:
        details = file.lstat()
        if file.is_symlink() or not file.is_file() or details.st_size <= 0 or details.st_size > MAX_REPORT_BYTES:
            raise ValueError("报告必须是一个有界、非链接的普通文件")
        value = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ValueError(f"无法读取 Windows Field Lab 报告：{error}") from error
    return validate_report(value)


def report_fingerprint(report: dict) -> str:
    observation = report["observation"]
    basis: dict[str, Any] = {
        "schema": report["schema"], "project": report["project"], "source": report["source"],
        "title": observation["title"], "expected": observation["expected"],
        "actual": observation["actual"], "steps": observation["steps"],
    }
    if observation["severity"] == "none":
        basis["observation_id"] = report["observation_id"]
    raw = json.dumps(basis, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _normalize_task_id(value: str) -> str:
    """Accept the Task ID users see in either compact or canonical form."""

    match = _TASK_ID.fullmatch(str(value).strip())
    if not match:
        raise ValueError("Task 必须是数字 ID 或 work://task/<ID>")
    return match.group(1)


def render_report(report: dict, fingerprint: str | None = None) -> str:
    fingerprint = fingerprint or report_fingerprint(report)
    environment, observation = report["environment"], report["observation"]
    candidate = report["candidate"]
    client_mode = environment.get("client_mode", "create")
    instance_id = environment["instance_id"] or "not-local"
    lines = [
        f"OC-FIELD-OBSERVATION: {fingerprint}", "",
        f"- Run: `{report['observation_id']}` / {report['source']} / {report['observed_at']}",
        f"- Machine: `{environment['machine_id']}`; mode `{client_mode}`; Instance `{instance_id}`",
        f"- OC: app `{environment['oc_app_version']}`; runtime `{environment['runtime_release']}`",
        f"- Windows: {environment['windows_build']} / {environment['architecture']} / {environment['locale']}",
        f"- Security: Defender `{environment['defender']}`; proxy `{environment['proxy']}`",
        f"- Severity / reproducibility: `{observation['severity']}` / `{observation['reproducibility']}`",
        f"- Founder verdict / rollback: `{observation['founder_verdict']}` / `{observation['rollback_impact']}`",
        "", "## Expected", "", observation["expected"], "", "## Actual", "", observation["actual"],
        "", "## Reproduction", "",
        *[f"{index}. {step}" for index, step in enumerate(observation["steps"], 1)],
    ]
    if candidate:
        lines.extend(["", "## Candidate", "",
                      f"- Source `{candidate['source_revision']}`; app `{candidate['app_version']}`; "
                      f"runtime `{candidate['runtime_release']}`; result `{candidate['result']}`",
                      f"- Fixing commit: `{candidate['fixing_commit'] or 'none'}`"])
    if report["evidence"]:
        lines.extend(["", "## Redacted evidence", ""])
        lines.extend(f"- {row['kind']}: `{row['name']}` / `{row['sha256']}`"
                     for row in report["evidence"])
    lines.extend(["", "## Canonical redacted observation", "", "```json",
                  json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2), "```"])
    return "\n".join(lines) + "\n"


def submit_report(session: Any, report: dict, *, task_id: str | None = None) -> dict:
    report = validate_report(report)
    fingerprint = report_fingerprint(report)
    body = render_report(report, fingerprint)
    project = report["project"]
    if task_id:
        task_id = _normalize_task_id(task_id)
        selected = session.invoke("work/get-task", {"project": project, "task_id": task_id})
        task = selected.get("task") or selected
        if str(task.get("project") or "") != project:
            raise ValueError("目标 Task 不属于报告中的 Project")
        comments = session.invoke("work/list-comments", {"project": project, "task_id": str(task_id)})
        rows = comments.get("comments") or []
        if any(f"OC-FIELD-OBSERVATION: {fingerprint}" in str(row.get("body") or "")
               for row in rows if isinstance(row, dict)):
            return {"task_id": str(task_id), "task_ref": task.get("ref"),
                    "fingerprint": fingerprint, "mode": "comment", "deduplicated": True}
        session.invoke("work/add-comment", {"project": project, "task_id": str(task_id), "body": body})
        return {"task_id": str(task_id), "task_ref": task.get("ref"),
                "fingerprint": fingerprint, "mode": "comment", "deduplicated": False}

    observation = report["observation"]
    created = session.invoke("work/create-task", {
        "project": project,
        "title": f"[Windows {observation['severity']}] {observation['title']}",
        "description": body,
        "execution_mode": "manual",
        "unattended": False,
        "acceptance": [
            "复现条件、期望和实际行为已由负责人核对",
            "修复候选通过 Windows canary，或失败后明确回退到健康版本",
            "Observer 回传最终 founder verdict 与脱敏证据哈希",
        ],
        "required_capabilities": ["windows-client", "field-observation"],
        "brief": body,
        "idempotency_key": f"windows-field-observation-{fingerprint}"[:120],
    })
    task = created.get("task") or created
    return {"task_id": str(task.get("id") or ""), "task_ref": task.get("ref"),
            "fingerprint": fingerprint, "mode": "task",
            "deduplicated": created.get("deduped") is True}


def route_report(session: Any, report: dict, *, task_id: str, machine: str,
                 agent: str, confirmed_fingerprint: str) -> dict:
    """Create one bounded repair Task after an operator confirms its observation.

    Submission deliberately creates manual Tasks. This separate operation is
    the only bridge to unattended repair: it proves that the exact report is
    already attached to the selected source Task, pins execution to the local
    Fixer, and remains idempotent by report fingerprint. It never merges,
    publishes or promotes a candidate.
    """

    report = validate_report(report)
    fingerprint = report_fingerprint(report)
    if confirmed_fingerprint != fingerprint:
        raise ValueError("确认指纹与报告不一致；拒绝创建自动修复 Task")
    observation = report["observation"]
    if observation["severity"] == "none":
        raise ValueError("健康观察不能路由为自动修复 Task")
    if not _MACHINE.fullmatch(machine) or not _AGENT.fullmatch(agent):
        raise ValueError("修复机器或 Agent 标识无效")
    task_id = _normalize_task_id(task_id)
    project = report["project"]
    selected = session.invoke("work/get-task", {"project": project, "task_id": str(task_id)})
    source = selected.get("task") or selected
    if str(source.get("project") or "") != project:
        raise ValueError("来源 Task 不属于报告中的 Project")
    if (source.get("execution") or {}).get("unattended") is True:
        raise ValueError("来源必须是人工观察 Task，不能从自动 Task 链式放大")
    marker = f"OC-FIELD-OBSERVATION: {fingerprint}"
    attached = marker in str(source.get("description") or "")
    if not attached:
        comments = session.invoke("work/list-comments", {"project": project,
                                                          "task_id": str(task_id)})
        attached = any(marker in str(row.get("body") or "")
                       for row in comments.get("comments") or [] if isinstance(row, dict))
    if not attached:
        raise ValueError("来源 Task 没有附上这份报告的精确指纹")

    steps = "\n".join(f"{index}. {step}" for index, step in enumerate(observation["steps"], 1))
    source_ref = str(source.get("ref") or f"work://task/{task_id}")
    body = (
        f"Source observation: {source_ref}\n"
        f"OC-FIELD-OBSERVATION: {fingerprint}\n\n"
        f"Expected:\n{observation['expected']}\n\n"
        f"Actual:\n{observation['actual']}\n\n"
        f"Reproduction:\n{steps}\n\n"
        "Boundary: reproduce and repair only in the dedicated lab branch. "
        "Do not merge, publish, expose a download, or mark founder acceptance."
    )
    created = session.invoke("work/create-task", {
        "project": project,
        "title": f"[Field repair] {observation['title']}",
        "description": body,
        "execution_mode": "automatic",
        "allocation": {
            "state": "no_team_required", "assignments": [], "alternatives": [],
            "rationale": "Explicitly routed to the bounded Windows Field Lab Fixer.",
            "capability_gaps": [],
        },
        "acceptance": [
            "The exact reported behavior is reproduced or disproved with evidence",
            "Repository gates pass and the fixing revision is recorded",
            "A protected private candidate is produced only after gates pass",
            "No merge, website publication or founder acceptance is performed",
        ],
        "unattended": True,
        "machine": machine,
        "agent": agent,
        "idempotency_key": f"windows-field-repair-{fingerprint}"[:120],
    })
    task = created.get("task") or created
    return {
        "source_task_id": str(task_id), "repair_task_id": str(task.get("id") or ""),
        "repair_task_ref": task.get("ref"), "fingerprint": fingerprint,
        "machine": machine, "agent": agent, "deduplicated": created.get("deduped") is True,
    }


__all__ = ["SCHEMA", "SCHEMA_V1", "SCHEMA_V2", "load_report", "render_report",
           "report_fingerprint", "route_report", "submit_report", "validate_report"]
