from __future__ import annotations

from pathlib import Path
from copy import deepcopy
import sys
import tarfile
import tempfile

from oc_app.modules.runtime_session.adapters.agent_spec import (
    AgentSpecRequest, compile_agent_spec, compile_managed_agent_spec,
)
from oc_app.modules.workitem.domain.execution_policy import ToolPolicy, ToolPolicySource


policy = ToolPolicy(
    filesystem="workspace-write", shell=True, network=False,
    derived_from=ToolPolicySource(autonomy="mode-a", risk="low", intent="build", kind="engineering"),
)
request = AgentSpecRequest(
    name="oc_security_reviewer",
    role_ref="agent://security-reviewer",
    harness="claude-native",
    tool_policy=policy,
    sandbox_type="linux_bwrap",
    project_ref="project://one-creator",
    workitem_ref="workitem://one-creator/wi_example",
    card_ref="card://one-creator/unit/42",
    reasoning_effort="high",
)
first = compile_agent_spec(request)
second = compile_agent_spec(request)
assert first.bundle == second.bundle
assert first.revision == second.revision
assert "credential" not in first.config_yaml.lower()
assert "workspace" not in first.config_yaml.lower()
assert "write_paths:\n    - ." in first.config_yaml
assert "allow_network: false" in first.config_yaml

# Validate with the exact vendored upstream parser/validator, not an OC copy.
sys.path.insert(0, str(Path(__file__).parents[2] / "vendor" / "omnigent"))
from omnigent.spec.parser import parse  # noqa: E402
from omnigent.spec.validator import validate  # noqa: E402

with tempfile.TemporaryDirectory(prefix="oc-agent-spec-") as directory:
    with tarfile.open(fileobj=__import__("io").BytesIO(first.bundle), mode="r:gz") as archive:
        archive.extractall(directory, filter="data")
    spec = parse(Path(directory), expand_env=False)
    upstream_validated = False
    try:
        result = validate(spec)
    except ModuleNotFoundError as error:
        # The OC App dependency set intentionally does not install every
        # Omnigent runtime dependency. The live component gate repeats this
        # validation inside the pinned Server image.
        assert error.name == "psutil"
    else:
        assert result.valid, result.errors
        upstream_validated = True
    assert spec.executor.config["harness"] == "claude-native"
    assert spec.os_env.sandbox.type == "linux_bwrap"
    assert spec.os_env.sandbox.allow_network is False

no_shell = policy.model_copy(update={"shell": False})
try:
    AgentSpecRequest(
        name="oc_no_shell", role_ref="agent://security-reviewer",
        harness="claude-native", tool_policy=no_shell,
        sandbox_type="linux_bwrap", project_ref="project://one-creator",
    )
except ValueError as error:
    assert "cannot enforce shell=false" in str(error)
else:
    raise AssertionError("fixed Omnigent native Harness cannot claim a no-shell ceiling")

workitem = {
    "ref": "workitem://one-creator/wi_example",
    "project_ref": "project://one-creator", "status": "active",
    "runtime": {"board_ref": "kanban://one-creator/unit"},
    "execution_policy": {
        "allowed_role_refs": ["agent://security-reviewer"],
        "allowed_executor_kinds": ["claude-native"],
        "tool_policy": policy.model_dump(mode="json"),
    },
}
managed = compile_managed_agent_spec(
    deepcopy(workitem), project_ref="project://one-creator",
    workitem_ref="workitem://one-creator/wi_example",
    card_ref="card://one-creator/unit/42", role_ref="agent://security-reviewer",
    harness="claude-native", machine_platform="linux", reasoning_effort="high",
)
managed_again = compile_managed_agent_spec(
    deepcopy(workitem), project_ref="project://one-creator",
    workitem_ref="workitem://one-creator/wi_example",
    card_ref="card://one-creator/unit/42", role_ref="agent://security-reviewer",
    harness="claude-native", machine_platform="linux", reasoning_effort="high",
)
assert managed.bundle == managed_again.bundle and managed.revision == managed_again.revision
assert managed.policy_revision == first.policy_revision
assert managed.policy == policy.model_dump(mode="json")
assert managed.sandbox_type == "linux_bwrap"

reviewer = compile_managed_agent_spec(
    deepcopy(workitem), project_ref="project://one-creator",
    workitem_ref="workitem://one-creator/wi_example",
    card_ref="card://one-creator/unit/42", role_ref="agent://security-reviewer",
    harness="claude-native", machine_platform="linux", reasoning_effort="high",
    filesystem_ceiling="read-only",
)
assert reviewer.policy["filesystem"] == "read-only"
assert reviewer.policy_revision != managed.policy_revision
with tarfile.open(fileobj=__import__("io").BytesIO(reviewer.bundle), mode="r:gz") as archive:
    reviewer_config = archive.extractfile("config.yaml").read().decode()
assert "write_paths: []" in reviewer_config

read_only_workitem = deepcopy(workitem)
read_only_workitem["execution_policy"]["tool_policy"]["filesystem"] = "read-only"
try:
    compile_managed_agent_spec(
        read_only_workitem, project_ref="project://one-creator",
        workitem_ref="workitem://one-creator/wi_example",
        card_ref="card://one-creator/unit/42", role_ref="agent://security-reviewer",
        harness="claude-native", machine_platform="linux",
        filesystem_ceiling="workspace-write",
    )
except PermissionError as error:
    assert "cannot widen" in str(error)
else:
    raise AssertionError("Runner-requested filesystem ceiling widened OC policy")

for label, mutate, arguments, expected in (
    ("inactive", lambda value: value.update(status="done"), {}, "active authoritative"),
    ("wrong-card", lambda value: None,
     {"card_ref": "card://another/unit/42"}, "does not belong"),
    ("wrong-role", lambda value: None,
     {"role_ref": "agent://developer"}, "outside the WorkItem"),
    ("unsupported-machine", lambda value: None,
     {"machine_platform": "windows"}, "no enforceable"),
    ("no-shell", lambda value: value["execution_policy"].update(
        tool_policy={**value["execution_policy"]["tool_policy"], "shell": False}
     ), {}, "cannot enforce shell=false"),
):
    candidate = deepcopy(workitem)
    mutate(candidate)
    values = {
        "project_ref": "project://one-creator",
        "workitem_ref": "workitem://one-creator/wi_example",
        "card_ref": "card://one-creator/unit/42",
        "role_ref": "agent://security-reviewer", "harness": "claude-native",
        "machine_platform": "linux", **arguments,
    }
    try:
        compile_managed_agent_spec(candidate, **values)
    except (ValueError, PermissionError) as error:
        assert expected in str(error), (label, error)
    else:
        raise AssertionError(label + " authority drift was accepted")

print(
    "Runtime AgentSpec: deterministic, secret-free, upstream parser pass; validator="
    + ("pass" if upstream_validated else "runtime-dependency-skip")
)
