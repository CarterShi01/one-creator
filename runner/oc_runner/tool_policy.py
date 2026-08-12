"""Materialize Brain-compiled Card policy under a machine Driver ceiling."""
from __future__ import annotations

import hashlib
import json


CLAUDE_TOOLS = frozenset({
    "Read", "Glob", "Grep", "Edit", "Write", "NotebookEdit", "Bash",
    "WebFetch", "WebSearch",
})
SANDBOX_RANK = {"read-only": 0, "workspace-write": 1, "danger-full-access": 2}


def _digest(value):
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True,
                     separators=(",", ":")).encode("utf-8")
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def _valid(policy):
    return (isinstance(policy, dict) and policy.get("version") == 1
            and policy.get("filesystem") in {"read-only", "workspace-write"}
            and isinstance(policy.get("shell"), bool)
            and isinstance(policy.get("network"), bool))


def _lane(cfg, driver):
    if driver == "hermes-acp":
        return cfg.get("gateway") if isinstance(cfg.get("gateway"), dict) else {}
    drivers = cfg.get("drivers") if isinstance(cfg.get("drivers"), dict) else {}
    lane = drivers.get(driver) if isinstance(drivers, dict) else {}
    if driver in {"claude-code-acp", "codex-acp"} and isinstance(lane, dict):
        return lane.get("gateway") if isinstance(lane.get("gateway"), dict) else {}
    return lane if isinstance(lane, dict) else {}


def _claude(policy, lane):
    allowed = {"Read", "Glob", "Grep"}
    if policy["filesystem"] == "workspace-write":
        allowed |= {"Edit", "Write", "NotebookEdit"}
    if policy["shell"]:
        allowed.add("Bash")
    if policy["network"]:
        allowed |= {"WebFetch", "WebSearch"}
    ceiling = lane.get("allowed_tools")
    if isinstance(ceiling, list) and ceiling:
        lane_tools = {str(item) for item in ceiling}
        # MCP tools remain permitted only for write-capable Cards and only if
        # the machine explicitly names them in its ceiling.
        if (policy["filesystem"] == "workspace-write"
                and policy.get("derived_from", {}).get("kind") == "automation"):
            allowed |= {item for item in lane_tools if item.startswith("mcp__")}
        allowed &= lane_tools
    allowed = sorted(allowed)
    degraded = []
    if policy["shell"] and not policy["network"]:
        # Bash can open sockets; Claude CLI has no separate network sandbox.
        degraded.append("network-not-isolated-from-claude-bash")
    return {
        "kind": "claude-cli",
        "allowed_tools": allowed,
        "disallowed_tools": sorted(CLAUDE_TOOLS - set(allowed)),
        "enforcement": "degraded" if degraded else "native",
        "degradations": degraded,
    }


def _codex(policy, lane):
    requested = policy["filesystem"]
    ceiling = str(lane.get("sandbox") or "workspace-write")
    if ceiling not in SANDBOX_RANK:
        ceiling = "read-only"
    effective = min((requested, ceiling), key=lambda value: SANDBOX_RANK[value])
    degraded = []
    # Codex exposes one native sandbox switch, not independent shell/network
    # switches.  This is recorded rather than silently claiming those axes.
    if not policy["shell"]:
        degraded.append("shell-toggle-not-exposed-by-codex-exec")
    if not policy["network"]:
        degraded.append("network-toggle-not-exposed-by-codex-exec")
    return {
        "kind": "codex-cli",
        "sandbox": effective,
        "approve_for_me": False,
        "enforcement": "degraded" if degraded else "native",
        "degradations": degraded,
    }


def _gateway(policy, lane, driver):
    desired = set()
    if policy["filesystem"] == "workspace-write":
        desired.add("file")
    if policy["shell"]:
        desired.add("terminal")
    # Workflow Cards need Brain mutations such as team_draft_create.  Hermes
    # can only narrow MCP at server granularity today, so this scoped grant is
    # carried as an explicit degradation below rather than presented as
    # per-tool enforcement.
    if (policy["filesystem"] == "workspace-write"
            and policy.get("derived_from", {}).get("kind") == "automation"):
        desired.add("gw")
    if policy["network"]:
        desired.add("web")
    ceiling = lane.get("toolsets")
    if isinstance(ceiling, list) and ceiling:
        desired &= {str(item) for item in ceiling}
    degraded = []
    if "gw" in desired:
        degraded.append("gateway-mcp-tools-are-toolset-scoped-not-per-tool")
    if "terminal" in desired and not policy["network"]:
        degraded.append("network-not-isolated-from-gateway-terminal")
    return {
        "kind": "gateway-toolsets",
        "toolsets": sorted(desired),
        "enforcement": "degraded" if degraded else "native",
        "degradations": degraded,
        "driver": driver,
    }


def materialize(card_policy, cfg, driver, frozen=None):
    """Return a durable receipt; a frozen receipt wins across resume.

    Current machine configuration may narrow a fresh policy.  A reusable
    execution keeps its prior materialization; the receipt exposes any Brain
    policy drift rather than silently changing permissions mid-run.
    """
    if not _valid(card_policy):
        return {
            "version": 1, "card_policy": None, "card_policy_digest": None,
            "effective": {}, "effective_digest": None,
            "enforcement": "degraded", "degradations": ["legacy-card-policy-missing"],
            "policy_drift": False,
        }
    card_policy = dict(card_policy)
    digest = _digest(card_policy)
    if isinstance(frozen, dict) and isinstance(frozen.get("effective"), dict):
        receipt = dict(frozen)
        receipt["policy_drift"] = frozen.get("card_policy_digest") != digest
        return receipt

    lane = _lane(cfg, driver)
    if driver == "claude-code-print":
        effective = _claude(card_policy, lane)
    elif driver == "codex-exec":
        effective = _codex(card_policy, lane)
    elif driver in {"hermes-acp", "claude-code-acp", "codex-acp"}:
        effective = _gateway(card_policy, lane, driver)
    else:
        effective = {"kind": "unsupported", "enforcement": "denied",
                     "degradations": ["driver-has-no-tool-policy-adapter"],
                     "denied_reason": "unsupported-driver-tool-policy:%s" % (driver or "missing")}
    return {
        "version": 1,
        "card_policy": card_policy,
        "card_policy_digest": digest,
        "effective": effective,
        "effective_digest": _digest(effective),
        "enforcement": effective.get("enforcement"),
        "degradations": list(effective.get("degradations") or []),
        "policy_drift": False,
    }


__all__ = ["materialize"]
