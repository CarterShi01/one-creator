#!/usr/bin/env python3
"""Runner placement selection: native, fallback, preference and lease recovery.

Placement no longer decides whether a seat is *usable* — freshness, health and
free capacity are the Activity domain's rule, and this module consumes seats that
already passed it (`activity/activity-ops/selftest_presence.py` owns those cases).

So the fixtures here feed placement through the real presence projection rather
than hand-writing "schedulable" rows: that keeps the two halves honest about the
seam, and a regression on either side fails here as well as in its own file.
"""
import os
import sys


HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
REPO = os.path.dirname(ROOT)
for path in (ROOT, os.path.join(ROOT, "kernel"), os.path.join(ROOT, "domains", "work"),
             REPO):
    if path not in sys.path:
        sys.path.insert(0, path)

import runner_routing as R  # noqa: E402
from activity import api as ACTIVITY  # noqa: E402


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
    """One raw presence row, as a seat would have reported it."""
    return {"node_id": runner_id, "kind": "runner", "driver": executor,
            "executor": executor, "hand_ref": hand_ref, "machine_ref": None,
            "projects": ["one-creator"], "project": None,
            "last_seen": ACTIVITY.iso() if online else "2000-01-01T00:00:00Z",
            "health": health, "capacity": capacity, "active": active,
            "renew_errors": 0, "last_error": ""}


CC = node("cc-1", "claude-code", "hand://cc-core")
HERMES = node("hermes-1", "hermes", "hand://hermes-core")


def schedulable(rows):
    """Exactly what the wired presence port hands to placement in production."""
    return ACTIVITY.schedulable(rows)


def route(cards, who, nodes, policies=POLICY, owned=()):
    executor, hand = {
        "cc-1": ("claude-code", "hand://cc-core"),
        "hermes-1": ("hermes", "hand://hermes-core"),
    }[who]
    return R.filter_by_placement(
        cards, owner="founder", runner_id=who, executor=executor, hand_ref=hand,
        project="one-creator", owned_keys=owned, nodes=schedulable(nodes),
        policies=policies)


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

# 交互席位:人正坐在那儿。在场那层永不把它报成可调度,这里再拒一次 ——
# 唯一一个「派错了就撤不回来」的失败,两处都守。
human = dict(CC, node_id="cc-session-1", kind="interactive", capacity=0)
check("在场层不会把交互席位报成可调度", schedulable([human]) == [], schedulable([human]))
kept, stats = R.filter_by_placement(
    [DEV], owner="founder", runner_id="cc-session-1", executor="claude-code",
    hand_ref="hand://cc-core", project="one-creator",
    nodes=[dict(human, known=True)], policies=POLICY)
check("即便有人硬塞一行交互席位,派卡仍然拒绝", kept == [], (kept, stats))

# 在场不可达 = 不派卡。未注入端口时必须走这条路,而不是当成「没有可用节点」。
saved = R._PORTS.get("presence")
R._PORTS._values.pop("presence", None)
kept, stats = R.filter_by_placement(
    [DEV], owner="founder", runner_id="cc-1", executor="claude-code",
    hand_ref="hand://cc-core", project="one-creator", policies=POLICY)
check("在场端口未注入时不派卡,并如实报 presence_unavailable",
      kept == [] and stats["presence_unavailable"], (kept, stats))
if saved is not None:
    R.register_presence(saved)

print("\n== %d/%d checks passed ==" % (sum(checks), len(checks)))
raise SystemExit(0 if all(checks) else 1)
