#!/usr/bin/env python3
"""Runner placement is driven by OC App's Activity projection."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from oc_app.modules.activity.domain import AgentNode, schedulable
from oc_app.modules.execution.domain import routing


NOW = "2026-08-23T00:00:00Z"
BOARD = "one-creator/wi-auto-work"
DEV = {"id": "dev-1", "board": BOARD, "assignee": "dev"}
CTO = {"id": "cto-1", "board": BOARD, "assignee": "cto"}
POLICY = {BOARD: {"allowed_hand_refs": (), "preferred_hand_refs": ()}}
CHECKS: list[bool] = []


def check(name: str, value: bool, detail=None) -> None:
    CHECKS.append(value)
    print(("✅" if value else "❌") + " " + name + (f" — {detail!r}" if not value and detail is not None else ""))


def placements(role: str) -> list[dict]:
    return {
        "dev": [
            {"hand": "claude-code", "kind": "native", "priority": 0},
            {"hand": "hermes", "kind": "fallback", "priority": 1},
        ],
        "cto": [{"hand": "hermes", "kind": "native", "priority": 0}],
    }.get(role, [])


def node(node_id: str, executor: str, hand_ref: str, **changes) -> AgentNode:
    value = {
        "node_id": node_id, "kind": "runner", "driver": executor,
        "executor": executor, "hand_ref": hand_ref, "machine_ref": None,
        "projects": ["one-creator"], "project": None, "capacity": 1,
        "active": 0, "health": "ok", "renew_errors": 0, "last_error": "",
        "last_seen": NOW, "updated_at": NOW,
    }
    value.update(changes)
    return AgentNode.model_validate(value)


CC = node("cc-1", "claude-code", "hand://cc-core")
HERMES = node("hermes-1", "hermes", "hand://hermes-core")


def route(cards: list[dict], runner: AgentNode, nodes: list[AgentNode], *, policies=POLICY,
          owned=()):
    return routing.filter_by_placement(
        cards, runner_id=runner.node_id, executor=runner.executor,
        hand_ref=runner.hand_ref, project="one-creator", owned_keys=owned,
        nodes=schedulable(nodes, now=NOW), policies=policies,
        placements_for_role=placements)

kept, stats = route([DEV], CC, [CC, HERMES])
check("原生 Runner 在线有容量时领取其 Role", kept == [DEV], (kept, stats))
kept, stats = route([DEV], HERMES, [CC, HERMES])
check("原生层在线时 fallback 被拒绝", kept == [] and stats["higher_tier_selected"] == 1, (kept, stats))

offline_cc = node("cc-1", "claude-code", "hand://cc-core", last_seen="2000-01-01T00:00:00Z")
kept, _ = route([DEV], HERMES, [offline_cc, HERMES])
check("原生 Runner 离线后 fallback 接手", kept == [DEV], kept)
full_cc = node("cc-1", "claude-code", "hand://cc-core", active=1)
kept, _ = route([DEV], HERMES, [full_cc, HERMES])
check("容量满时 fallback 接手", kept == [DEV], kept)

preferred = {BOARD: {"allowed_hand_refs": ("hand://cc-core", "hand://hermes-core"),
                     "preferred_hand_refs": ("hand://hermes-core",)}}
kept_h, _ = route([DEV], HERMES, [CC, HERMES], policies=preferred)
kept_c, _ = route([DEV], CC, [CC, HERMES], policies=preferred)
check("WorkItem 优选席位覆盖 Role 默认层级", kept_h == [DEV] and kept_c == [], (kept_h, kept_c))

kept, stats = route([DEV], HERMES, [CC, HERMES], owned={(BOARD, "dev-1")})
check("已有 lease 不因高层恢复而迁移", kept == [DEV] and stats["owned_recovery"] == 1, (kept, stats))
kept, _ = route([CTO], CC, [CC, HERMES])
check("未声明该 executor 的 Role 不领取", kept == [], kept)

interactive = AgentNode.model_validate({
    **CC.model_dump(), "node_id": "cc-session-1", "kind": "interactive", "capacity": 0,
})
check("Activity 不把交互席位投影为可调度", schedulable([interactive], now=NOW) == [])
kept, _ = routing.filter_by_placement(
    [DEV], runner_id="cc-session-1", executor="claude-code",
    hand_ref="hand://cc-core", project="one-creator",
    nodes=[{**interactive.model_dump(), "known": True}], policies=POLICY,
    placements_for_role=placements)
check("Runner 仍拒绝被伪造的交互席位", kept == [], kept)

kept, stats = routing.filter_by_placement(
    [DEV], runner_id="cc-1", executor="claude-code",
    hand_ref="hand://cc-core", project="one-creator", policies=POLICY,
    placements_for_role=placements)
check("未接入 Activity 投影时不派卡", kept == [] and stats["presence_unavailable"], (kept, stats))

runtime_policy = {BOARD: {
    "allowed_hand_refs": ("hand://cc-core",), "preferred_hand_refs": (),
    "allowed_executor_kinds": ("claude-code",),
    "preferred_executor_kinds": ("claude-code",),
    "allowed_runtime_host_refs": ("host_core",),
    "preferred_runtime_host_refs": ("host_core",),
}}
runtime_node = {
    "node_id": "omnigent:host:codex", "kind": "runner", "executor": "claude-code",
    "hand_ref": None, "projects": [], "provider_host_ref": "host_core",
}
kept, stats = routing.filter_by_placement(
    [DEV], runner_id="runner-credential-label", executor="claude-code",
    hand_ref="hand://cc-core", runtime_host_ref="host_core", project="one-creator",
    nodes=[runtime_node], policies=runtime_policy, placements_for_role=placements,
)
check("Omnigent Host/Harness live capability 与旧 Hand 业务政策兼容求交", kept == [DEV], (kept, stats))
denied, _ = routing.filter_by_placement(
    [DEV], runner_id="runner-credential-label", executor="claude-code",
    hand_ref="hand://cc-core", runtime_host_ref="host_other", project="one-creator",
    nodes=[runtime_node], policies=runtime_policy, placements_for_role=placements,
)
check("Runtime Host hard allow-list 拒绝未授权 placement", denied == [], denied)

print(f"\n== {sum(CHECKS)}/{len(CHECKS)} checks passed ==")
raise SystemExit(0 if all(CHECKS) else 1)
