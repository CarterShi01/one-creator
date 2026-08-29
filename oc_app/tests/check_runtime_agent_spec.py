from __future__ import annotations

from pathlib import Path
from copy import deepcopy
import sys
import tarfile
import tempfile

from hands.providers.omnigent.agent_spec import (
    AgentSpecRequest, compile_agent_spec, materialize_execution_grant,
)
from oc_app.modules.execution.application import ExecutionGrantCompiler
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

# When the separately pinned source checkout is present, validate with its exact
# parser. A clean/offline checkout deliberately does not vendor Omnigent; the
# provider image component gate owns that validation in this case.
upstream_checkout = Path(__file__).parents[2] / "vendor" / "omnigent"
upstream_validated = "source-unavailable"
if (upstream_checkout / "omnigent" / "spec" / "parser.py").is_file():
    sys.path.insert(0, str(upstream_checkout))
    from omnigent.spec.parser import parse  # noqa: E402
    from omnigent.spec.validator import validate  # noqa: E402

    with tempfile.TemporaryDirectory(prefix="oc-agent-spec-") as directory:
        with tarfile.open(fileobj=__import__("io").BytesIO(first.bundle), mode="r:gz") as archive:
            archive.extractall(directory, filter="data")
        spec = parse(Path(directory), expand_env=False)
        try:
            result = validate(spec)
        except ModuleNotFoundError as error:
            # OC App intentionally omits Omnigent's runtime-only dependencies.
            assert error.name == "psutil"
            upstream_validated = "runtime-dependency-skip"
        else:
            assert result.valid, result.errors
            upstream_validated = "pass"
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
compiler = ExecutionGrantCompiler()


def managed_spec(item: dict, *, filesystem_ceiling: str | None = None,
                 reasoning_effort: str | None = "high", **overrides):
    values = {
        "project_ref": "project://one-creator",
        "workitem_ref": "workitem://one-creator/wi_example",
        "card_ref": "card://one-creator/unit/42",
        "role_ref": "agent://security-reviewer",
        "executor_kind": "claude-native",
        "machine_ref": "machine://core-host", "machine_platform": "linux",
        **overrides,
    }
    grant = compiler.compile(deepcopy(item), **values)
    return materialize_execution_grant(
        grant, reasoning_effort=reasoning_effort,
        filesystem_ceiling=filesystem_ceiling,
    )


managed = managed_spec(workitem)
managed_again = managed_spec(workitem)
assert managed.bundle == managed_again.bundle and managed.revision == managed_again.revision
assert managed.policy_revision == first.policy_revision
assert managed.policy == policy.model_dump(mode="json")
assert managed.sandbox_type == "linux_bwrap"

reviewer = managed_spec(workitem, filesystem_ceiling="read-only")
assert reviewer.policy["filesystem"] == "read-only"
assert reviewer.policy_revision != managed.policy_revision
with tarfile.open(fileobj=__import__("io").BytesIO(reviewer.bundle), mode="r:gz") as archive:
    reviewer_config = archive.extractfile("config.yaml").read().decode()
assert "write_paths: []" in reviewer_config

read_only_workitem = deepcopy(workitem)
read_only_workitem["execution_policy"]["tool_policy"]["filesystem"] = "read-only"
try:
    managed_spec(read_only_workitem, filesystem_ceiling="workspace-write")
except PermissionError as error:
    assert "cannot widen" in str(error)
else:
    raise AssertionError("Runner-requested filesystem ceiling widened OC policy")

for label, mutate, arguments, expected in (
    ("inactive", lambda value: value.update(status="done"), {}, "active authoritative"),
    ("wrong-card", lambda value: None,
     {"card_ref": "card://another/unit/42"}, "does not belong"),
    ("wrong-role", lambda value: None,
     {"role_ref": "agent://developer"}, "outside WorkItem"),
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
        "role_ref": "agent://security-reviewer", "executor_kind": "claude-native",
        "machine_ref": "machine://core-host",
        "machine_platform": "linux", **arguments,
    }
    try:
        grant = compiler.compile(candidate, **values)
        materialize_execution_grant(grant)
    except (ValueError, PermissionError) as error:
        assert expected in str(error), (label, error)
    else:
        raise AssertionError(label + " authority drift was accepted")

print("Runtime AgentSpec: deterministic, secret-free; upstream=" + upstream_validated)
