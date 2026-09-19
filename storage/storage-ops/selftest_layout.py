#!/usr/bin/env python3
"""Focused behavioral checks for Storage addressing."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from storage.api import StorageCatalog  # noqa: E402
from storage.model import (BackendFormat, BackendKind, RecoveryStrategy,
                           StorageLocationError)  # noqa: E402


def main():
    checks = []

    def check(name, condition, got=None):
        ok = bool(condition)
        checks.append(ok)
        print(("PASS " if ok else "FAIL ") + name)
        if not ok and got is not None:
            print("  got: %r" % (got,))

    def rejects(name, fn):
        try:
            fn()
        except StorageLocationError:
            check(name, True)
        else:
            check(name, False)

    with tempfile.TemporaryDirectory(prefix="oc-storage-layout-") as tmp:
        catalog = StorageCatalog(storage_root=tmp)
        rejects("普通运行逻辑不能读退役 principal DB",
                lambda: catalog.location("recovery.legacy-runtime-db", principal="carter"))
        a = catalog.location("recovery.legacy-runtime-db", principal="carter",
                             purpose="recovery")
        b = catalog.location("recovery.legacy-runtime-db", principal="tseme",
                             purpose="recovery")
        check("恢复工具仍可区分不同 principal 的旧 DB", a.path != b.path)
        for store_id, scope in (("desk.files", {}), ("memory.global", {}),
                                ("project.memory", {"project": "one-creator"}),
                                ("memory.task-context", {"project": "one-creator"}),
                                ("project.notes", {"project": "one-creator"}),
                                ("project.resources", {"project": "one-creator"}),
                                ("goal.context", {"goal": "ship-release"})):
            rejects(f"{store_id} 禁止普通运行读取", lambda sid=store_id, s=scope: catalog.location(sid, **s))
            recovery = catalog.location(store_id, purpose="recovery", **scope)
            check(f"{store_id} 保留 recovery-only custody",
                  recovery.custody.role.value == "recovery"
                  and recovery.custody.durability.value == "recoverable"
                  and not recovery.custody.normal_read)
        da = catalog.location("desk.files", purpose="recovery")
        check("旧 Desk 地址仅供离线恢复读取",
              da.relative_path == "durable/git/desk")

        m1 = catalog.location("project.memory", project="one-creator", purpose="recovery")
        check("Project Memory 不落 principal 子树",
              "tenants" not in m1.relative_path and "desks" not in m1.relative_path,
              m1.relative_path)
        check("Global Memory 有独立显式地址、不拿空 project 冒充",
              catalog.location("memory.global", purpose="recovery").relative_path ==
              "durable/git/global/memory")
        goal_context = catalog.location("goal.context", goal="ship-release", purpose="recovery")
        check("Goal Context 有独立 goal scope、不拿 project 冒充",
              goal_context.relative_path == "durable/git/goals/ship-release")
        for collection in ("notes", "resources"):
            check(f"Project {collection} 保留原恢复地址",
                  catalog.location("project." + collection, project="one-creator", purpose="recovery").relative_path ==
                  "durable/git/projects/one-creator/" + collection)
        task_context = catalog.location("memory.task-context", project="one-creator", purpose="recovery")
        check("Task Context 归属于 Project 下的 Task 树",
              task_context.relative_path == "durable/git/projects/one-creator/tasks")
        check("Catalog v2 将 backend/format/versioning 与 custody 正交分类",
              catalog.layout_version == 2
              and m1.backend.kind == BackendKind.FILESYSTEM
              and m1.backend.format == BackendFormat.MARKDOWN_TREE
              and m1.recovery.strategy == RecoveryStrategy.GIT_PUSH
              and not m1.custody.normal_read)
        rejects("旧用户 JSON 只能显式恢复访问", lambda: catalog.location("platform.users"))
        platform = catalog.location("platform.users", purpose="recovery")
        check("平台表在所有 principal 之外", "tenants" not in platform.relative_path,
              platform.relative_path)
        check("activation manifest 是 Catalog 内的 Git authority",
              catalog.location("storage.activation", purpose="admin").relative_path ==
              "durable/git/_storage/activation.json")
        check("project 集合根由同一份 layout 推导",
              catalog.collection_path("project.memory", purpose="recovery") ==
              (Path(tmp) / "durable/git/projects").resolve())
        check("文件 store 的容器由 Catalog 显式给出",
              catalog.container_path("platform.users", purpose="recovery") ==
              (Path(tmp) / "durable/git/platform").resolve())
        check("tree store 的容器就是权威目录自身",
              catalog.container_path("ledger.audit") ==
              (Path(tmp) / "durable/git/ledgers/audit").resolve())
        check("inventory 稳定按 id 排序",
              [row["id"] for row in catalog.inventory()] ==
              sorted(row["id"] for row in catalog.inventory()))
        check("Hermes Home 精确落 provider 子树",
              catalog.provider_home("hermes").relative_path == "providers/hermes/home")
        omnigent_data = catalog.location("provider.omnigent.data", purpose="provider")
        omnigent_postgres = catalog.location("provider.omnigent.postgres", purpose="provider")
        omnigent_agents = catalog.location("provider.omnigent.agents", purpose="provider")
        check("Omnigent DB、artifact 与 AgentSpec 分别落独立 provider custody",
              omnigent_data.relative_path == "providers/omnigent/data"
              and omnigent_postgres.relative_path == "providers/omnigent/postgres"
              and omnigent_agents.relative_path == "providers/omnigent/agents"
              and not omnigent_data.custody.normal_read
              and not omnigent_postgres.custody.normal_read
              and not omnigent_agents.custody.normal_read)
        rejects("普通逻辑不能直接解析 Omnigent provider data",
                lambda: catalog.location("provider.omnigent.data"))
        rejects("普通逻辑不能直接解析 Omnigent AgentSpec",
                lambda: catalog.location("provider.omnigent.agents"))

        rejects("非法 project 不能逃根",
                lambda: catalog.location("project.memory", project="../../etc", purpose="recovery"))
        rejects("非法 goal 不能逃根",
            lambda: catalog.location("goal.context", goal="../../etc", purpose="recovery"))
        rejects("非法 Task Context project 不能逃根",
                lambda: catalog.location("memory.task-context", project="../../etc", purpose="recovery"))
        quarantine = catalog.location("recovery.legacy-provider", purpose="recovery")
        check("legacy provider 隔离区由 Catalog 寻址且不搭普通备份",
              quarantine.relative_path == "recovery/legacy/providers/hermes"
              and quarantine.recovery.strategy == RecoveryStrategy.PROVIDER_POLICY
              and not quarantine.custody.normal_read)
        rejects("普通逻辑不能读取 legacy provider 隔离区",
                lambda: catalog.location("recovery.legacy-provider"))
        rejects("普通逻辑不能直接解析 provider Home",
                lambda: catalog.location("provider.hermes.home"))

    saved_root = os.environ.get("OC_STORAGE_ROOT")
    try:
        os.environ["OC_STORAGE_ROOT"] = "relative/storage"
        from storage.api import root
        rejects("OC_STORAGE_ROOT 必须是绝对路径", lambda: root())
        rejects("显式 StorageCatalog root 也必须是绝对路径",
                lambda: StorageCatalog(storage_root="relative/storage"))
    finally:
        if saved_root is None:
            os.environ.pop("OC_STORAGE_ROOT", None)
        else:
            os.environ["OC_STORAGE_ROOT"] = saved_root

    print("\nlayout API selftest: %d 过 · %d 败" % (
        sum(checks), len(checks) - sum(checks)))
    return 0 if all(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
