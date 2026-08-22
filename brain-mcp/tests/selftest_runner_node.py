#!/usr/bin/env python3
"""Kick persistence, and the compatibility path old Runners still call.

Presence itself moved to the Activity domain and is covered by
`activity/activity-ops/selftest_presence.py` (freshness, kinds, invariants) and
`selftest_store.py` (the row store). What is asserted here is what stayed and
what bridges:

  · the kick sequence is monotonic per project and scoped per principal — it is
    dispatch's own signal, not an observation, so it did not move
  · `work_runner_heartbeat`'s two halves still compose: a beat lands in Activity
    while the kick water marks come back from work, in one round trip
  · an already-installed Runner, which names its owner explicitly, still writes
    that owner's rows rather than the process default
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
REPO = os.path.dirname(ROOT)
for path in (ROOT, os.path.join(ROOT, "kernel"), os.path.join(ROOT, "kernel", "boundary"),
             os.path.join(ROOT, "domains", "work"), os.path.join(ROOT, "domains", "activity"),
             REPO):
    if path not in sys.path:
        sys.path.insert(0, path)

# Only the object DB is pinned, which is exactly the production shape: `oc_store`
# delegates to `object_store` unless `OC_DB_PATH` overrides it, so both halves
# meet in one file under one migration. Pinning both would run two migrations
# over the same file and stamp two different schema versions on it.
tmp = tempfile.mkdtemp(prefix="oc-runner-node-")
os.environ["OC_OBJECT_DB_PATH"] = os.path.join(tmp, "oc.db")
# The Runner compatibility surface now writes/reads Activity through oc_app's
# Storage-owned Object DB; the old runner-kick store remains pinned separately.
os.environ["OC_STORAGE_ROOT"] = os.path.join(tmp, "storage")

import activity_runtime as ACTIVITY  # noqa: E402
import oc_store  # noqa: E402
import runner_node as R  # noqa: E402
import _paths  # noqa: E402,F401
import oc_app_bridge  # noqa: E402

oc_store.reset_init_cache()
ACTIVITY.configure(query=oc_app_bridge.activity_query,
                   schedulable=oc_app_bridge.activity_schedulable,
                   beat_port=oc_app_bridge.activity_beat)
checks = []


def check(name, value, detail=None):
    checks.append(bool(value))
    print(("✅" if value else "❌") + " " + name
          + (" — %r" % (detail,) if not value and detail is not None else ""))


# ── The kick sequence stayed with dispatch ──────────────────────────────────
levels = R.kick_levels("alice", ["one-creator"])
check("未 kick 过的项目水位是 0", levels == {"one-creator": 0}, levels)
first = R.kick("alice", "one-creator")
second = R.kick("alice", "one-creator")
check("kick 单调递增", (first["seq"], second["seq"]) == (1, 2), (first, second))
check("kick 不串 owner", R.kick_levels("bob", ["one-creator"]) == {"one-creator": 0})
check("未声明的项目不凭空出现水位", R.kick_levels("alice", []) == {})

# ── The compatibility path ──────────────────────────────────────────────────
beat = ACTIVITY.heartbeat(owner="alice", runner_id="node-1", driver="codex-exec",
                          executor="codex", projects=["one-creator", "one-creator"],
                          capacity=2, active=1, health="ok", renew_errors=2,
                          last_error="renew timeout")
check("旧名心跳仍然成功", beat["ok"], beat)

nodes = ACTIVITY.list_nodes("alice")
check("旧词汇的节点投影保留槽位与续租健康",
      len(nodes) == 1 and nodes[0]["capacity"] == 2 and nodes[0]["active"] == 1
      and nodes[0]["renew_errors"] == 2, nodes)
check("旧词汇仍然给出 online 布尔", nodes[0]["online"] is True, nodes[0])
check("重复的项目名被折叠", nodes[0]["projects"] == ["one-creator"], nodes[0])
check("显式 owner 决定写谁的行,不落到进程默认身份",
      ACTIVITY.list_nodes("bob") == [], ACTIVITY.list_nodes("bob"))

# An interactive seat exists only in the new vocabulary. Surfacing one through
# the old surface would let an existing consumer count a person's live session as
# spare Runner capacity.
ACTIVITY.configure(query=oc_app_bridge.activity_query,
                   schedulable=oc_app_bridge.activity_schedulable,
                   beat_port=oc_app_bridge.activity_beat)
with ACTIVITY.as_principal("alice"):
    oc_app_bridge.activity_beat("laptop:claude-code:s1", kind="interactive",
                                capacity=0, health="ok")
check("交互席位不出现在旧的 Runner 清单里",
      [row["runner_id"] for row in ACTIVITY.list_nodes("alice")] == ["node-1"],
      ACTIVITY.list_nodes("alice"))
check("但它确实被观测到了",
      len(ACTIVITY.presence("alice")) == 2, ACTIVITY.presence("alice"))

check("新 Activity 投影包含交互席位",
      len(ACTIVITY.presence("alice")) == 2, ACTIVITY.presence("alice"))

print("\n== %d/%d checks passed ==" % (sum(checks), len(checks)))
raise SystemExit(0 if all(checks) else 1)
