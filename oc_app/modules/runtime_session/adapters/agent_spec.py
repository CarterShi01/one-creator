"""Compile a narrow OC role/policy declaration into an Omnigent Agent Image.

This is an operator/deployment artifact compiler, not a second Agent runtime.
It emits only stable business references and a sandbox ceiling.  Prompts,
workspace paths and credentials are session inputs and are never placed in the
bundle.  The fixed upstream parser remains the format authority.
"""

from __future__ import annotations

from dataclasses import dataclass
import gzip
import hashlib
from io import BytesIO
import json
import re
import tarfile
from typing import Protocol

import yaml

_ROLE_REF = re.compile(r"^agent://[A-Za-z0-9][A-Za-z0-9._~/-]{0,254}$")
_BUSINESS_REF = re.compile(
    r"^(?:project|workitem|card|conversation)://[A-Za-z0-9][A-Za-z0-9._~:/-]{0,254}$"
)
_NAME = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_HARNESS = re.compile(r"^[a-z0-9][a-z0-9:._-]{0,127}$")
_SANDBOXES = frozenset({"linux_bwrap", "darwin_seatbelt"})


class ToolPolicyInput(Protocol):
    """Public shape consumed from an authorized WorkItem policy projection."""

    filesystem: str
    shell: bool
    network: bool

    def model_dump(self, *, mode: str) -> dict: ...


@dataclass(frozen=True, slots=True)
class AgentSpecRequest:
    name: str
    role_ref: str
    harness: str
    tool_policy: ToolPolicyInput
    sandbox_type: str
    project_ref: str
    workitem_ref: str | None = None
    card_ref: str | None = None
    conversation_ref: str | None = None
    model: str | None = None
    reasoning_effort: str | None = None

    def __post_init__(self) -> None:
        if not _NAME.fullmatch(self.name):
            raise ValueError("AgentSpec name must match [A-Za-z0-9_-]+")
        if not _ROLE_REF.fullmatch(self.role_ref):
            raise ValueError("AgentSpec role_ref must use agent://")
        if not _HARNESS.fullmatch(self.harness):
            raise ValueError("AgentSpec harness is invalid")
        if self.sandbox_type not in _SANDBOXES:
            raise ValueError("AgentSpec requires an enforced Linux or macOS sandbox")
        for value in (self.project_ref, self.workitem_ref, self.card_ref, self.conversation_ref):
            if value is not None and not _BUSINESS_REF.fullmatch(value):
                raise ValueError("AgentSpec contains an invalid business ref")
        if not self.project_ref.startswith("project://"):
            raise ValueError("AgentSpec project_ref must use project://")
        if self.model is not None and (not self.model.strip() or len(self.model) > 256):
            raise ValueError("AgentSpec model is invalid")
        if self.reasoning_effort is not None and self.reasoning_effort not in {
            "none", "minimal", "low", "medium", "high", "xhigh", "max", "ultra",
        }:
            raise ValueError("AgentSpec reasoning effort is invalid")
        # Native coding Harnesses inherently expose their own shell. Omnigent's
        # sandbox can confine its filesystem/network effects, but this fixed
        # version cannot truthfully implement a no-shell Card ceiling.
        if self.tool_policy.shell is not True:
            raise ValueError("Omnigent native AgentSpec cannot enforce shell=false")


@dataclass(frozen=True, slots=True)
class CompiledAgentSpec:
    revision: str
    bundle_sha256: str
    policy_revision: str
    bundle: bytes
    config_yaml: str
    instructions: str


@dataclass(frozen=True, slots=True)
class ManagedAgentSpec:
    bundle: bytes
    bundle_sha256: str
    revision: str
    policy_revision: str
    policy: dict
    sandbox_type: str


@dataclass(frozen=True, slots=True)
class _PolicyProjection:
    value: dict

    @property
    def filesystem(self) -> str:
        return self.value["filesystem"]

    @property
    def shell(self) -> bool:
        return self.value["shell"]

    @property
    def network(self) -> bool:
        return self.value["network"]

    def model_dump(self, *, mode: str) -> dict:
        assert mode == "json"
        return json.loads(json.dumps(self.value))


def _policy_revision(policy: ToolPolicyInput) -> str:
    encoded = json.dumps(
        policy.model_dump(mode="json"), sort_keys=True, separators=(",", ":"),
    ).encode()
    return "oc-tool-policy/1:" + hashlib.sha256(encoded).hexdigest()


def _instructions(request: AgentSpecRequest) -> str:
    refs = [request.project_ref, request.workitem_ref, request.card_ref, request.conversation_ref]
    lines = [
        "# OC managed runtime role",
        "",
        f"You are the runtime execution of `{request.role_ref}`.",
        "OC App is the business-context authority; Omnigent is the Session/runtime authority.",
        "Stay inside the declared Card/WorkItem scope and the enforced sandbox ceiling.",
        "Use the OC MCP capability presented by the runtime for authorized business reads/actions.",
        "Do not treat terminal state, transcript state, or Session completion as WorkItem acceptance.",
        "Ask through the native Omnigent elicitation flow when approval or clarification is required.",
        "",
        "Stable business references:",
    ]
    lines.extend(f"- `{value}`" for value in refs if value is not None)
    return "\n".join(lines) + "\n"


def _tar_gz(files: list[tuple[str, bytes]]) -> bytes:
    tar_buffer = BytesIO()
    with tarfile.open(fileobj=tar_buffer, mode="w", format=tarfile.GNU_FORMAT) as archive:
        for name, content in files:
            info = tarfile.TarInfo(name=name)
            info.size = len(content)
            info.mode = 0o644
            info.mtime = 0
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            archive.addfile(info, BytesIO(content))
    output = BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=output, mtime=0, compresslevel=9) as stream:
        stream.write(tar_buffer.getvalue())
    return output.getvalue()


def compile_agent_spec(request: AgentSpecRequest) -> CompiledAgentSpec:
    policy_revision = _policy_revision(request.tool_policy)
    executor: dict[str, object] = {
        "type": "omnigent",
        "config": {"harness": request.harness, "yolo": "false"},
    }
    if request.model:
        executor["model"] = request.model.strip()
    if request.reasoning_effort:
        executor["reasoning_effort"] = request.reasoning_effort
    sandbox = {
        "type": request.sandbox_type,
        "read_paths": ["."],
        "write_paths": ["."] if request.tool_policy.filesystem == "workspace-write" else [],
        "allow_network": request.tool_policy.network,
        "cwd_allow_hidden": [".git"],
        "cwd_hidden_scan_overflow": "error",
    }
    config = {
        "spec_version": 1,
        "name": request.name,
        "description": "OC managed runtime role; business context remains in OC App.",
        "instructions": "AGENTS.md",
        "executor": executor,
        "interaction": {"conversational": True, "modalities": {"input": ["text"], "output": ["text"]}},
        "skills": "none",
        "async": False,
        "timers": False,
        "spawn": False,
        "agent_session_sharing": "none",
        "os_env": {"type": "caller_process", "cwd": ".", "sandbox": sandbox},
        "params": {
            "oc_role_ref": request.role_ref,
            "oc_project_ref": request.project_ref,
            "oc_workitem_ref": request.workitem_ref,
            "oc_card_ref": request.card_ref,
            "oc_conversation_ref": request.conversation_ref,
            "oc_policy_revision": policy_revision,
        },
    }
    # None is omitted so the format is stable and the bundle never carries a
    # fake empty ref that downstream code could mistake for a binding.
    config["params"] = {key: value for key, value in config["params"].items() if value is not None}
    config_yaml = yaml.safe_dump(
        config, allow_unicode=True, sort_keys=False, default_flow_style=False,
    )
    instructions = _instructions(request)
    canonical = ("config.yaml\0" + config_yaml + "AGENTS.md\0" + instructions).encode()
    revision = "omnigent-agent-spec/1:" + hashlib.sha256(canonical).hexdigest()
    bundle = _tar_gz([
        ("config.yaml", config_yaml.encode()),
        ("AGENTS.md", instructions.encode()),
    ])
    return CompiledAgentSpec(
        revision=revision,
        bundle_sha256=hashlib.sha256(bundle).hexdigest(),
        policy_revision=policy_revision,
        bundle=bundle,
        config_yaml=config_yaml,
        instructions=instructions,
    )


def compile_managed_agent_spec(
    workitem: dict, *, project_ref: str, workitem_ref: str, card_ref: str,
    role_ref: str, harness: str, machine_platform: str,
    model: str | None = None, reasoning_effort: str | None = None,
    filesystem_ceiling: str | None = None,
) -> ManagedAgentSpec:
    """Compile only from an authoritative WorkItem and linked Machine declaration."""
    if (workitem.get("ref") != workitem_ref or workitem.get("project_ref") != project_ref
            or workitem.get("status") != "active"):
        raise ValueError("Runtime AgentSpec requires the active authoritative WorkItem")
    runtime = workitem.get("runtime") if isinstance(workitem.get("runtime"), dict) else {}
    board = str(runtime.get("board_ref") or "").removeprefix("kanban://")
    raw_card = card_ref.removeprefix("card://")
    card_board, separator, card_id = raw_card.rpartition("/")
    if not separator or not card_id or card_board != board:
        raise ValueError("Runtime Card does not belong to the authoritative WorkItem board")
    execution = (
        workitem.get("execution_policy")
        if isinstance(workitem.get("execution_policy"), dict) else {}
    )
    allowed_roles = set(execution.get("allowed_role_refs") or ())
    if allowed_roles and role_ref not in allowed_roles:
        raise PermissionError("Runtime Role is outside the WorkItem execution policy")
    allowed_executors = set(execution.get("allowed_executor_kinds") or ())
    if allowed_executors and harness not in allowed_executors:
        raise PermissionError("Runtime Harness is outside the WorkItem execution policy")
    policy = execution.get("tool_policy")
    if not isinstance(policy, dict) or set(policy) != {
        "version", "filesystem", "shell", "network", "derived_from",
    }:
        raise ValueError("WorkItem has no valid Runtime ToolPolicy")
    derived = policy.get("derived_from")
    if (policy.get("version") != 1
            or policy.get("filesystem") not in {"read-only", "workspace-write"}
            or not isinstance(policy.get("shell"), bool)
            or not isinstance(policy.get("network"), bool)
            or not isinstance(derived, dict)
            or set(derived) != {"autonomy", "risk", "intent", "kind"}
            or any(not isinstance(value, str) or not value for value in derived.values())):
        raise ValueError("WorkItem has no valid Runtime ToolPolicy")
    if filesystem_ceiling not in {None, "read-only", "workspace-write"}:
        raise ValueError("Runtime filesystem ceiling is invalid")
    if (filesystem_ceiling == "workspace-write"
            and policy.get("filesystem") == "read-only"):
        raise PermissionError("Runtime filesystem ceiling cannot widen WorkItem policy")
    policy = json.loads(json.dumps(policy))
    if filesystem_ceiling == "read-only":
        policy["filesystem"] = "read-only"
    platform = str(machine_platform or "").strip().lower()
    sandbox = {"linux": "linux_bwrap", "darwin": "darwin_seatbelt", "macos": "darwin_seatbelt"}.get(platform)
    if sandbox is None:
        raise ValueError("linked Runtime Machine has no enforceable Omnigent sandbox")
    name_part = re.sub(r"[^A-Za-z0-9_-]+", "_", role_ref.removeprefix("agent://"))
    name = ("oc_" + name_part)[:64]
    projected = _PolicyProjection(policy)
    compiled = compile_agent_spec(AgentSpecRequest(
        name=name, role_ref=role_ref, harness=harness, tool_policy=projected,
        sandbox_type=sandbox, project_ref=project_ref, workitem_ref=workitem_ref,
        card_ref=card_ref, model=model, reasoning_effort=reasoning_effort,
    ))
    return ManagedAgentSpec(
        bundle=compiled.bundle, bundle_sha256=compiled.bundle_sha256,
        revision=compiled.revision, policy_revision=compiled.policy_revision,
        policy=projected.model_dump(mode="json"), sandbox_type=sandbox,
    )


__all__ = [
    "AgentSpecRequest", "CompiledAgentSpec", "ManagedAgentSpec",
    "compile_agent_spec", "compile_managed_agent_spec",
]
