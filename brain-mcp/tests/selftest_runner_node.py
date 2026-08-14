#!/usr/bin/env python3
"""Runner Node presence/kick persistence contract."""
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for path in (ROOT, os.path.join(ROOT, "kernel"), os.path.join(ROOT, "domains", "work")):
    if path not in sys.path:
        sys.path.insert(0, path)

import oc_store  # noqa: E402
import runner_node as R  # noqa: E402


tmp = tempfile.mkdtemp(prefix="oc-runner-node-")
os.environ["OC_DB_PATH"] = os.path.join(tmp, "oc.db")
oc_store.reset_init_cache()
checks = []


def check(name, value):
    checks.append(bool(value))
    print(("✅" if value else "❌") + " " + name)


first = R.heartbeat(owner="alice", runner_id="node-1", driver="codex-exec",
                    executor="codex", projects=["one-creator", "one-creator"],
                    capacity=2, active=1, health="ok")
check("首次心跳创建节点并返回零 kick 水位",
      first["ok"] and first["kicks"] == {"one-creator": 0})
kick = R.kick("alice", "one-creator")
second = R.heartbeat(owner="alice", runner_id="node-1", driver="codex-exec",
                     executor="codex", projects=["one-creator"], capacity=2,
                     active=0, health="degraded", renew_errors=2,
                     last_error="renew timeout")
check("kick 单调递增且心跳可见", kick["seq"] == 1 and second["kicks"]["one-creator"] == 1)
nodes = R.list_nodes("alice")
check("节点投影保留槽位/续租健康且不串 owner",
      len(nodes) == 1 and nodes[0]["capacity"] == 2 and nodes[0]["active"] == 0
      and nodes[0]["renew_errors"] == 2 and R.list_nodes("bob") == [])
with oc_store.connect_closing() as conn:
    conn.execute("UPDATE runner_node SET last_seen=? "
                 "WHERE owner_ref='principal://alice' AND runner_id='node-1'",
                 (time.time() - 1000,))
check("陈旧心跳只投影 offline，不删除节点也不改任务", R.list_nodes("alice")[0]["online"] is False)
check("schema v5 含中央 owner_ref runner_node/kick", oc_store.SCHEMA_VERSION == 5)

print("\n== %d/%d checks passed ==" % (sum(checks), len(checks)))
raise SystemExit(0 if all(checks) else 1)
