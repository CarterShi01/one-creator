#!/usr/bin/env python3
"""Runner placement selection: native, fallback, preference and lease recovery."""
import os
import sys


HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for path in (ROOT, os.path.join(ROOT, "kernel"), os.path.join(ROOT, "domains", "work")):
    if path not in sys.path:
        sys.path.insert(0, path)

import runner_routing as R  # noqa: E402


checks = []


def check(name, value, detail=None):
    checks.append(bool(value))
    print(("✅" if value else "❌") + " " + name
          + (" — %r" % (detail,) if not value and detail is not None else ""))


def placements(role):
    mapping = {
        "dev": [
            {"hand": "claude-code", "kind": "native", "priority": 0},
            {"hand": "hermes", "kind": "fallback", "priority": 1},
        ],
        "cto": [{"hand": "hermes", "kind": "native", "priority": 0}],
    }
    return mapping.get(role, [])


R.register_role_placements(placements)
BOARD = "one-creator/wi_auto-work"
DEV = {"id": "dev-1", "board": BOARD, "assignee": "dev"}
CTO = {"id": "cto-1", "board": BOARD, "assignee": "cto"}
POLICY = {BOARD: {"allowed_hand_refs": (), "preferred_hand_refs": ()}}


def node(runner_id, executor, hand_ref, *, online=True, health="ok", capacity=1, active=0):
    return {"runner_id": runner_id, "executor": executor, "hand_ref": hand_ref,
            "projects": ["one-creator"], "online": online, "health": health,
            "capacity": capacity, "active": active}


CC = node("cc-1", "claude-code", "hand://cc-core")
HERMES = node("hermes-1", "hermes", "hand://hermes-core")


def route(cards, who, nodes, policies=POLICY, owned=()):
    executor, hand = {
        "cc-1": ("claude-code", "hand://cc-core"),
        "hermes-1": ("hermes", "hand://hermes-core"),
    }[who]
    return R.filter_by_placement(
        cards, owner="founder", runner_id=who, executor=executor, hand_ref=hand,
        project="one-creator", owned_keys=owned, nodes=nodes, policies=policies)


kept, stats = route([DEV], "cc-1", [CC, HERMES])
check("原生 CC 在线有容量时领取 dev", kept == [DEV], (kept, stats))
kept, stats = route([DEV], "hermes-1", [CC, HERMES])
check("原生层在线时 Hermes fallback 被服务端拒绝", kept == []
      and stats["higher_tier_selected"] == 1, (kept, stats))

offline_cc = node("cc-1", "claude-code", "hand://cc-core", online=False)
kept, stats = route([DEV], "hermes-1", [offline_cc, HERMES])
check("CC 心跳过期时 Hermes 自动降级领取 dev", kept == [DEV], (kept, stats))

full_cc = node("cc-1", "claude-code", "hand://cc-core", capacity=1, active=1)
kept, stats = route([DEV], "hermes-1", [full_cc, HERMES])
check("CC 容量满时 Hermes 自动降级", kept == [DEV], (kept, stats))

degraded_cc = node("cc-1", "claude-code", "hand://cc-core", health="degraded")
kept, stats = route([DEV], "hermes-1", [degraded_cc, HERMES])
check("CC degraded 不扩大在飞集合，降级 Hermes", kept == [DEV], (kept, stats))

preferred = {BOARD: {"allowed_hand_refs": ("hand://cc-core", "hand://hermes-core"),
                     "preferred_hand_refs": ("hand://hermes-core",)}}
kept_h, _ = route([DEV], "hermes-1", [CC, HERMES], policies=preferred)
kept_c, _ = route([DEV], "cc-1", [CC, HERMES], policies=preferred)
check("WorkItem preferred seat 在线时可显式选择 fallback",
      kept_h == [DEV] and kept_c == [], (kept_h, kept_c))

allowed_hermes = {BOARD: {"allowed_hand_refs": ("hand://hermes-core",),
                          "preferred_hand_refs": ()}}
kept, _ = route([DEV], "hermes-1", [CC, HERMES], policies=allowed_hermes)
check("不在 WorkItem allow-list 的原生节点不阻断授权 fallback", kept == [DEV], kept)

kept, stats = route([DEV], "hermes-1", [CC, HERMES],
                    owned={(BOARD, "dev-1")})
check("fallback 已持有的鲜活 lease 不因 CC 恢复上线而搬家",
      kept == [DEV] and stats["owned_recovery"] == 1, (kept, stats))

kept, stats = route([CTO], "cc-1", [CC, HERMES])
check("未声明 fallback 的 Hermes Role 不能被 CC 领取", kept == [], (kept, stats))

wrong_id = node("hermes-other", "hermes", "hand://hermes-core")
kept, stats = route([DEV], "hermes-1", [offline_cc, wrong_id])
check("同 executor/hand_ref 但 runner_id 不同不能借别人心跳领卡",
      kept == [] and stats["runner_not_schedulable"] == 1, (kept, stats))

print("\n== %d/%d checks passed ==" % (sum(checks), len(checks)))
raise SystemExit(0 if all(checks) else 1)
