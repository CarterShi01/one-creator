"""Validated capability tiers for Agent entry; no supplier code is imported.

The executable Omnigent catalog and this access catalog intentionally remain
different.  An application can support MCP or notifications without being an
executable Session harness, and neither fact is evidence of live control.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path


DEFAULT_ENTRYPOINT_MANIFEST = Path(__file__).with_name("entrypoints.json")
_ID = re.compile(r"^[a-z][a-z0-9-]{0,63}$")
_TIERS = ("connected", "notified", "managed")
_NOTIFICATION_STATES = {"supported", "conditional", "unsupported"}
_NOTIFICATION_MODES = {"provider-message", "webhook-trigger", "next-activity-hook", "none"}
#: How an Agent learns that OC work is waiting, strongest first. The Work lease
#: policy uses the same ids; a test keeps the two lists equal.
WAKE_LEVELS = ("events", "provider", "channel", "session", "heartbeat", "human")
_WAKE_SOURCES = {"vendor-docs", "third-party", "unverified"}
#: MCP refs of the Role and Tools an Agent uses to take work from OC.
DISPATCH_ROLE = "work/claim"


def _text(value: object, *, maximum: int = 240) -> str:
    if (not isinstance(value, str) or not value or len(value) > maximum
            or any(ord(character) < 32 for character in value)):
        raise ValueError("invalid Agent entry adapter text")
    return value


@dataclass(frozen=True, slots=True)
class AgentEntryTarget:
    id: str
    label: str
    aliases: tuple[str, ...]
    default_install_tier: str
    available_tiers: tuple[str, ...]
    connection: dict
    notification: dict
    management: dict
    wake: dict

    def public(self) -> dict:
        return {
            "id": self.id,
            "label": self.label,
            "default_install_tier": self.default_install_tier,
            "available_tiers": list(self.available_tiers),
            "connection": dict(self.connection),
            "notification": dict(self.notification),
            "management": dict(self.management),
            "wake": {**self.wake, "levels": list(self.wake["levels"])},
        }


def _string_list(value: object, label: str) -> tuple[str, ...]:
    if (not isinstance(value, list) or len(value) > 16
            or not all(isinstance(item, str) for item in value)):
        raise ValueError(f"invalid Agent entry {label}")
    return tuple(value)


def _wake(value: object, *, notification_state: str | None = None) -> dict:
    """Validate one wake declaration; ``human`` is always the last resort."""

    if not isinstance(value, dict):
        raise ValueError("invalid Agent wake declaration")
    levels = _string_list(value.get("levels"), "wake levels")
    if (not levels or levels[-1] != "human"
            or tuple(level for level in WAKE_LEVELS if level in levels) != levels):
        raise ValueError("invalid Agent wake level order")
    selected = str(value.get("default") or "")
    if selected not in levels:
        raise ValueError("default Agent wake level is unavailable")
    if value.get("source") not in _WAKE_SOURCES or not isinstance(value.get("verified"), bool):
        raise ValueError("Agent wake declaration needs its evidence")
    if notification_state is not None and (
            ("provider" in levels) != (notification_state == "supported")):
        # A conditional adapter is not a way to wake an Agent on demand.
        raise ValueError("Agent wake level and notification capability disagree")
    return {"levels": levels, "default": selected, "source": value["source"],
            "verified": value["verified"]}


def entry_catalog(path: Path = DEFAULT_ENTRYPOINT_MANIFEST) -> tuple[AgentEntryTarget, ...]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if value.get("schema") != "oc.agent-entry-adapters/1":
        raise ValueError("unsupported Agent entry adapter manifest")
    tiers = value.get("tiers")
    if not isinstance(tiers, list) or tuple(row.get("id") for row in tiers) != _TIERS:
        raise ValueError("invalid Agent capability tier order")
    if tuple(row.get("rank") for row in tiers) != (1, 2, 3):
        raise ValueError("invalid Agent capability tier rank")
    for row in tiers:
        _text(row.get("meaning"))
    raw_targets = value.get("targets")
    if not isinstance(raw_targets, list) or len(raw_targets) > 32:
        raise ValueError("invalid Agent entry targets")
    results: list[AgentEntryTarget] = []
    identifiers: set[str] = set()
    for raw in raw_targets:
        if not isinstance(raw, dict):
            raise ValueError("invalid Agent entry target")
        target_id = str(raw.get("id") or "")
        aliases = _string_list(raw.get("aliases"), "aliases")
        if (not _ID.fullmatch(target_id) or any(not _ID.fullmatch(item) for item in aliases)
                or identifiers & {target_id, *aliases}):
            raise ValueError("ambiguous Agent entry target")
        identifiers.update((target_id, *aliases))
        available = _string_list(raw.get("available_tiers"), "tiers")
        if (not available or available[0] != "connected"
                or tuple(tier for tier in _TIERS if tier in available) != available):
            raise ValueError("invalid Agent entry tier progression")
        selected = str(raw.get("default_install_tier") or "")
        if selected not in available:
            raise ValueError("default Agent tier is unavailable")
        connection = raw.get("connection")
        notification = raw.get("notification")
        management = raw.get("management")
        if not all(isinstance(item, dict) for item in (connection, notification, management)):
            raise ValueError("incomplete Agent entry capability")
        if connection.get("state") != "supported" or connection.get("mode") != "mcp-oauth":
            raise ValueError("every external Agent entry requires MCP OAuth")
        template = _text(connection.get("template"))
        if template.startswith("/") or ".." in Path(template).parts or "\\" in template:
            raise ValueError("unsafe Agent integration template")
        state = notification.get("state")
        mode = notification.get("mode")
        adapter = notification.get("adapter")
        requirements = _string_list(notification.get("requires"), "requirements")
        if state not in _NOTIFICATION_STATES or mode not in _NOTIFICATION_MODES:
            raise ValueError("invalid Agent notification capability")
        if state == "unsupported":
            incomplete_notification = mode != "none" or adapter is not None or bool(requirements)
        else:
            incomplete_notification = mode == "none" or adapter is None
        if (incomplete_notification
                or (adapter is not None and not _ID.fullmatch(str(adapter)))):
            raise ValueError("incomplete Agent notification adapter")
        if ("notified" in available) != (state != "unsupported"):
            raise ValueError("Agent tier and notification capability disagree")
        if management.get("state") not in {"supported", "unsupported"}:
            raise ValueError("invalid Agent management capability")
        if ("managed" in available) != (management.get("state") == "supported"):
            raise ValueError("Agent tier and management capability disagree")
        _text(management.get("reason")) if management.get("state") == "unsupported" else None
        results.append(AgentEntryTarget(
            id=target_id,
            label=_text(raw.get("label"), maximum=100),
            aliases=aliases,
            default_install_tier=selected,
            available_tiers=available,
            connection={"state": "supported", "mode": "mcp-oauth", "template": template},
            notification={
                "state": state, "mode": mode, "adapter": adapter,
                "delivery_semantics": _text(notification.get("delivery_semantics")),
                "requires": list(requirements),
            },
            management=dict(management),
            wake=_wake(raw.get("wake"), notification_state=state),
        ))
    return tuple(results)


def wake_levels(path: Path = DEFAULT_ENTRYPOINT_MANIFEST) -> list[dict]:
    value = json.loads(path.read_text(encoding="utf-8"))
    rows = value.get("wake_levels")
    if not isinstance(rows, list) or tuple(row.get("id") for row in rows) != WAKE_LEVELS:
        raise ValueError("invalid Agent wake level catalog")
    return [{"id": row["id"], "meaning": _text(row.get("meaning"))} for row in rows]


def agent_wake(name: str, path: Path = DEFAULT_ENTRYPOINT_MANIFEST) -> dict:
    """The wake declaration of one executable Agent kind or of generic MCP."""

    value = json.loads(path.read_text(encoding="utf-8"))
    rows = value.get("agent_wake")
    if not isinstance(rows, dict) or len(rows) > 32:
        raise ValueError("invalid Agent wake catalog")
    selected = str(name or "").strip().lower()
    if selected not in rows:
        raise ValueError(f"unsupported Agent wake target: {name!r}")
    declared = _wake(rows[selected])
    return {**declared, "levels": list(declared["levels"])}


def dispatch_contract(path: Path = DEFAULT_ENTRYPOINT_MANIFEST) -> dict:
    """What an Agent does, after MCP is connected, so OC can hand it work."""

    return {
        "schema": "oc.agent-dispatch/1",
        "role": DISPATCH_ROLE,
        "tools": {
            "register": DISPATCH_ROLE + "/register-agent",
            "next": DISPATCH_ROLE + "/next-task",
            "report": DISPATCH_ROLE + "/report-progress",
            "ask": DISPATCH_ROLE + "/ask-human",
            "submit": DISPATCH_ROLE + "/submit-task",
            "release": DISPATCH_ROLE + "/release-task",
        },
        "wake_levels": wake_levels(path),
        "steps": [
            "Connect this Agent to the OC MCP endpoint and complete authorization.",
            "Pick the strongest wake level this Agent supports and set it up yourself; "
            "ask the person before creating a scheduled task or installing a hook.",
            "Call register-agent with your agent id, the chosen wake level and, for a "
            "heartbeat, its interval in minutes.",
            "Have a new session of this Agent call next-task once. OC measures how long "
            "that takes and shows it to the person as this Agent's reachability.",
        ],
        "heartbeat": {
            "suggested_minutes": 180,
            "choices": [
                {"id": "frugal", "minutes": 480, "meaning": "A few checks a day; lowest cost."},
                {"id": "balanced", "minutes": 180, "meaning": "Every few hours during working hours."},
                {"id": "prompt", "minutes": 30, "meaning": "Twice an hour; uses the most quota."},
            ],
            "instruction": (
                "Use the OC connector: enter the work/claim Role and call next-task with "
                "agent \"{agent}\". If a Task is returned, follow the instructions that come "
                "with it until you submit or release it. If nothing is returned, end the run "
                "without writing anything."
            ),
            "cost_notice": "Every check uses this Agent's own quota even when no work is waiting.",
        },
        "one_tap": {
            "instruction": (
                "Open OC through its connector, enter work/claim and call next-task; "
                "then do what the returned Task asks."
            ),
        },
    }


def capability_tiers(path: Path = DEFAULT_ENTRYPOINT_MANIFEST) -> list[dict]:
    value = json.loads(path.read_text(encoding="utf-8"))
    tiers = value.get("tiers")
    # Reuse the complete validator so this projection can never disagree with
    # the target catalog merely because only the tier header was requested.
    entry_catalog(path)
    return [{"id": row["id"], "rank": row["rank"], "meaning": row["meaning"]}
            for row in tiers]


def entry_target(name: str, path: Path = DEFAULT_ENTRYPOINT_MANIFEST) -> AgentEntryTarget:
    selected = str(name or "").strip().lower()
    for target in entry_catalog(path):
        if selected in {target.id, *target.aliases}:
            return target
    raise ValueError(f"unsupported Agent entry target: {name!r}")


def public_entry_catalog() -> list[dict]:
    return [target.public() for target in entry_catalog()]


__all__ = [
    "AgentEntryTarget", "DEFAULT_ENTRYPOINT_MANIFEST", "DISPATCH_ROLE", "WAKE_LEVELS",
    "agent_wake", "capability_tiers", "dispatch_contract", "entry_catalog", "entry_target",
    "public_entry_catalog", "wake_levels",
]
