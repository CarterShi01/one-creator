"""Inbound routing and capability mesh.

One IM message: authenticate through the trust gate, grade its trust, classify
it into plan_mode/workflow/risk, pick a capability bundle profile, then decide
the execution gate (auto or human-in-the-loop). The declarative `policy.yaml` is
the only truth. This module runs matching and builds no engine of its own —
resource matching, planning, and surface gating each belong to their own module.

The shapes are borrowed rather than invented: an allow/deny access gate; ordered
first-match routing with a default and an explicit discard; selecting a bundle
by picking a target that already carries the capabilities, instead of a
per-message ACL; and a trust ladder from read-only to autonomous, with the
invariant that an untrusted source is never autonomous.
"""
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_IM = os.environ.get("OC_INBOUND_IM", "feishu")


def _policy_path():
    p = os.environ.get("OC_INBOUND_POLICY")
    if p:
        return p
    real = os.path.join(HERE, "policy.yaml")
    return real if os.path.isfile(real) else os.path.join(HERE, "policy.example.yaml")


def load_policy(path=None):
    import yaml
    with open(path or _policy_path(), encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


# ── Source and content extraction ───────────────────────────────────────────
def _source(item):
    return (str(item.get("im") or DEFAULT_IM),
            str(item.get("chat_id") or ""),
            str(item.get("sender") or ""))


def _has_image(item):
    return bool(item.get("image_files") or item.get("image_refs"))


def _haystack(item):
    return ((item.get("text") or "") + " " + " ".join(item.get("links") or [])).lower()


# ── Matching primitives ─────────────────────────────────────────────────────
def _match_source(rule, im, chat_id, sender):
    """Every im/chat_id/sender field present in a rule must match exactly; an absent
    field constrains nothing, and {} matches everything as the default."""
    if "im" in rule and str(rule["im"]) != im:
        return False
    if "chat_id" in rule and str(rule["chat_id"]) != chat_id:
        return False
    if "sender" in rule and str(rule["sender"]) != sender:
        return False
    return True


def _access_allowed(policy, im, chat_id, sender):
    ac = policy.get("access_control") or {}
    mode = (ac.get("mode") or "whitelist").lower()
    lst = ac.get("list") or []
    keys = {f"{im}:{chat_id}", f"{im}:{chat_id}/{sender}", f"{im}:*"}
    hit = any(k in lst for k in keys)
    if mode == "whitelist":
        return hit            # allowlist: only a hit passes
    return not hit            # denylist: a hit is refused


def _trust(policy, im, chat_id, sender):
    for rule in policy.get("trust_tiers") or []:
        if _match_source(rule.get("match") or {}, im, chat_id, sender):
            return rule.get("trust", "untrusted")
    return "untrusted"


def _route_content(policy, item):
    """Ordered first match over has_image / contains_any / {} to (plan_mode, workflow, risk)."""
    hay = _haystack(item)
    img = _has_image(item)
    for rule in policy.get("routes") or []:
        m = rule.get("match") or {}
        if "has_image" in m and bool(m["has_image"]) != img:
            continue
        if "contains_any" in m and not any(str(s).lower() in hay for s in m["contains_any"]):
            continue
        return rule.get("plan_mode", "dynamic"), rule.get("workflow"), rule.get("risk", "medium")
    return "dynamic", None, "medium"   # no routes: fall back to planning on the spot


def _gate(policy, trust, risk):
    g = (policy.get("gate") or {}).get(trust) or {}
    decision = g.get(risk, "hitl")
    # Conservative invariant: an untrusted source is always human-gated,
    # overriding auto
    r2 = policy.get("rule_of_two") or {}
    if r2.get("enforce") and trust in (r2.get("untrusted_tiers") or ["untrusted"]):
        decision = "hitl"
    return decision


# ── Entry point ─────────────────────────────────────────────────────────────
def route(item, policy=None):
    """An inbox item to a routing decision: discard, run a fixed workflow, or plan on
    the spot, plus the execution gate."""
    policy = policy if policy is not None else load_policy()
    im, chat_id, sender = _source(item)

    if not _access_allowed(policy, im, chat_id, sender):
        return {"action": "discard", "reason": f"access-control 拒绝 {im}:{chat_id}/{sender}"}

    trust = _trust(policy, im, chat_id, sender)
    plan_mode, workflow, risk = _route_content(policy, item)
    bundle = (policy.get("bundles") or {}).get(trust, "researcher")
    gate = _gate(policy, trust, risk)

    return {
        "action": "process",
        "trust": trust,
        "plan_mode": plan_mode,      # fixed | dynamic
        "workflow": workflow,        # workflow name when plan_mode is fixed
        "bundle": bundle,            # capability bundle profile: the route target
        "risk": risk,                # low | medium | high
        "gate": gate,                # auto | hitl
        "reason": f"trust={trust} mode={plan_mode} risk={risk} gate={gate} bundle={bundle}",
    }
