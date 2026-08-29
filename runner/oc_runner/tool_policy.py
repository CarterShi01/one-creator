"""Materialize OC App-compiled Card policy under a machine Driver ceiling."""
from __future__ import annotations

import hashlib
import json
import re


_AGENT_SPEC_REVISION = re.compile(r"^omnigent-agent-spec/1:[0-9a-f]{64}$")
_BUNDLE_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_POLICY_REVISION = re.compile(r"^oc-tool-policy/1:[0-9a-f]{64}$")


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


def _gateway(policy, lane, driver):
    desired = set()
    if policy["filesystem"] == "workspace-write":
        desired.add("file")
    if policy["shell"]:
        desired.add("terminal")
    if policy["network"]:
        desired.add("web")
    ceiling = lane.get("toolsets")
    if isinstance(ceiling, list) and ceiling:
        desired &= {str(item) for item in ceiling}
    degraded = []
    if "terminal" in desired and not policy["network"]:
        degraded.append("network-not-isolated-from-gateway-terminal")
    return {
        "kind": "gateway-toolsets",
        "toolsets": sorted(desired),
        "enforcement": "degraded" if degraded else "native",
        "degradations": degraded,
        "driver": driver,
    }


def _omnigent(policy, runtime, driver):
    """Verify a Card ceiling against the deployed AgentSpec attestation.

    The pinned Server exposes an Agent id/version but not the bundle digest in
    its delegated inventory API.  The operator therefore records the exact OC
    compiler revision and its effective policy beside that live version.  A
    missing or wider attestation is never treated as a best-effort policy.
    """
    if runtime.get("agent_mode") == "session-bundle":
        if policy.get("shell") is not True:
            return {
                "kind": "omnigent-session-agent-spec", "enforcement": "denied",
                "degradations": ["session-agent-native-shell-exceeds-card-policy"],
                "denied_reason": "agent-spec-exceeds-card-policy", "driver": driver,
            }
        policy_revision = "oc-tool-policy/1:" + _digest(policy).split(":", 1)[1]
        return {
            "kind": "omnigent-session-agent-spec",
            "agent_policy_revision": policy_revision,
            "policy": dict(policy), "enforcement": "native",
            "degradations": [], "driver": driver,
        }
    declared = runtime.get("agent_policy")
    revision = str(runtime.get("agent_spec_revision") or "")
    bundle_sha256 = str(runtime.get("agent_bundle_sha256") or "")
    policy_revision = str(runtime.get("agent_policy_revision") or "")
    try:
        agent_version = int(runtime.get("provider_agent_version"))
    except (TypeError, ValueError):
        agent_version = 0
    invalid = []
    if not _valid(declared):
        invalid.append("agent-policy-missing-or-invalid")
    elif declared.get("shell") is not True:
        invalid.append("agent-policy-native-shell-must-be-true")
    if not _AGENT_SPEC_REVISION.fullmatch(revision):
        invalid.append("agent-spec-revision-missing-or-invalid")
    if not _BUNDLE_SHA256.fullmatch(bundle_sha256):
        invalid.append("agent-bundle-sha256-missing-or-invalid")
    if (not _POLICY_REVISION.fullmatch(policy_revision)
            or (_valid(declared) and policy_revision != "oc-tool-policy/1:" + _digest(declared).split(":", 1)[1])):
        invalid.append("agent-policy-revision-missing-or-mismatch")
    if agent_version < 1:
        invalid.append("provider-agent-version-missing-or-invalid")
    if invalid:
        return {
            "kind": "omnigent-agent-spec", "enforcement": "denied",
            "degradations": invalid,
            "denied_reason": "runtime-agent-attestation-invalid",
            "driver": driver,
        }

    declared = dict(declared)
    excess = []
    if policy["filesystem"] == "read-only" and declared["filesystem"] != "read-only":
        excess.append("agent-spec-filesystem-exceeds-card-policy")
    if not policy["shell"] and declared["shell"]:
        excess.append("agent-spec-shell-exceeds-card-policy")
    if not policy["network"] and declared["network"]:
        excess.append("agent-spec-network-exceeds-card-policy")
    if excess:
        return {
            "kind": "omnigent-agent-spec", "agent_spec_revision": revision,
            "agent_bundle_sha256": bundle_sha256,
            "agent_policy_revision": policy_revision,
            "provider_agent_version": agent_version, "policy": declared,
            "enforcement": "denied", "degradations": excess,
            "denied_reason": "agent-spec-exceeds-card-policy", "driver": driver,
        }

    narrowed = []
    if policy["filesystem"] == "workspace-write" and declared["filesystem"] == "read-only":
        narrowed.append("agent-spec-filesystem-narrowed")
    if policy["shell"] and not declared["shell"]:
        narrowed.append("agent-spec-shell-narrowed")
    if policy["network"] and not declared["network"]:
        narrowed.append("agent-spec-network-narrowed")
    return {
        "kind": "omnigent-agent-spec", "agent_spec_revision": revision,
        "agent_bundle_sha256": bundle_sha256,
        "agent_policy_revision": policy_revision,
        "provider_agent_version": agent_version, "policy": declared,
        "enforcement": "native", "degradations": narrowed, "driver": driver,
    }


def materialize(card_policy, cfg, driver, frozen=None):
    """Return a durable receipt; a frozen receipt wins across resume.

    Current machine configuration may narrow a fresh policy.  A reusable
    execution keeps its prior materialization; the receipt exposes any OC App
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
    if driver in {"hermes-acp", "claude-code-acp", "codex-acp"}:
        effective = _gateway(card_policy, lane, driver)
    elif driver in {"hermes-omnigent", "claude-code-omnigent", "codex-omnigent"}:
        runtime = cfg.get("runtime") if isinstance(cfg.get("runtime"), dict) else {}
        effective = _omnigent(card_policy, runtime, driver)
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


def narrow_filesystem(receipt, filesystem="read-only"):
    """Narrow a session-bundle receipt without changing its Card ceiling.

    OC App recompiles and verifies the same narrowed policy before creating the
    Session, so this receipt is an authorization request, not Runner authority.
    """
    if filesystem != "read-only" or not isinstance(receipt, dict):
        return receipt
    result = json.loads(json.dumps(receipt))
    effective = result.get("effective")
    policy = effective.get("policy") if isinstance(effective, dict) else None
    if (not isinstance(effective, dict)
            or effective.get("kind") != "omnigent-session-agent-spec"
            or effective.get("enforcement") != "native"
            or not _valid(policy)):
        return receipt
    if policy["filesystem"] == "read-only":
        return result
    policy["filesystem"] = "read-only"
    effective["agent_policy_revision"] = (
        "oc-tool-policy/1:" + _digest(policy).split(":", 1)[1]
    )
    degradations = list(effective.get("degradations") or [])
    if "reviewer-filesystem-narrowed" not in degradations:
        degradations.append("reviewer-filesystem-narrowed")
    effective["degradations"] = degradations
    result["effective_digest"] = _digest(effective)
    return result


__all__ = ["materialize", "narrow_filesystem"]
