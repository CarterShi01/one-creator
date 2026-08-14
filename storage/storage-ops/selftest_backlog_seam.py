#!/usr/bin/env python3
"""Prove the live Memory↔Kanban↔Storage composition seam.

Kanban owns Card/DAG behavior.  Storage owns the physical ``work.unit``
location.  Memory owns ref/listing semantics.  The composition root must select
the entire Storage graph at once and then pass Memory's existing ``unit_dir``
port to Kanban.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
BRAIN = REPO / "brain-mcp"
for item in (str(REPO), str(BRAIN)):
    if item not in sys.path:
        sys.path.insert(0, item)

import _paths  # noqa: F401,E402 — installs brain-mcp's flat internal imports
import backlog_backend  # noqa: E402
import kanban_backlog_facade  # noqa: E402
import memory_tools  # noqa: E402
import memory_space  # noqa: E402
import plan_tools  # noqa: E402
import wiring  # noqa: E402
import storage  # noqa: E402
from storage.activation import StorageActivationError  # noqa: E402


def main():
    checks = []

    def check(name, condition, got=None):
        ok = bool(condition)
        checks.append(ok)
        print(("PASS " if ok else "FAIL ") + name)
        if not ok and got is not None:
            print("  got: %r" % (got,))

    saved = {key: os.environ.get(key) for key in
             ("HERMES_HOME", "OC_MEMORY_ROOT", "OC_STORAGE_ROOT")}
    isolated = None
    try:
        isolated = tempfile.mkdtemp(prefix="oc-storage-test-pin-")
        os.environ["HERMES_HOME"] = "/trap/hermes-home"
        os.environ["OC_MEMORY_ROOT"] = isolated
        os.environ.pop("OC_STORAGE_ROOT", None)
        check("孤立单测只能走显式 test pin（不偷偷启用开发 fallback）",
              Path(memory_space.root()) == Path(isolated).resolve(), memory_space.root())

        with tempfile.TemporaryDirectory(prefix="oc-storage-backlog-seam-") as tmp:
            os.environ["OC_STORAGE_ROOT"] = tmp
            try:
                wiring.wire_storage_custody(memory_space)
            except StorageActivationError:
                check("空卷即使显式设置也 fail-closed", True)
            else:
                check("空卷即使显式设置也 fail-closed", False)
            storage.activate_scope(storage.MEMORY_WORK_SCOPE, mode="fresh",
                                   source_digest="sha256:selftest")
            storage.activate_scope(storage.OC_CORE_SCOPE, mode="fresh",
                                   source_digest="sha256:selftest")
            storage.activate_scope(storage.OBJECT_DB_SCOPE, mode="fresh",
                                   source_digest="sha256:selftest")
            check("组装层接受显式 Storage cutover", wiring.wire_storage_custody(memory_space))
            check("Memory 空间报告由 Storage 托管", memory_space.storage_managed())

            backlog_backend.register_memory_space(
                projects=memory_space.projects,
                units=memory_space.units,
                unit_dir=memory_space.unit_dir,
            )
            got = Path(backlog_backend.backlog_dir("one-creator", "wi_123-demo"))
            expected = (Path(tmp) / "durable/git/projects/one-creator/work/wi_123-demo/backlog").resolve()
            check("BACKLOG_CWD 接缝只走 Storage work.unit", got == expected, got)
            check("Hermes/Memory 诱饵路径没有泄漏进结果",
                  "/trap/" not in str(got), got)
            check("接缝只寻址，不提前创建 Backlog authority", not got.exists())

            project_memory = Path(memory_space.project_dir("one-creator"))
            unit = Path(memory_space.unit_dir("one-creator", "wi_123-demo"))
            global_memory = Path(memory_space.global_dir())
            check("Project Memory 与 Work Unit 分到同一 project 的不同子树",
                  project_memory == (Path(tmp) / "durable/git/projects/one-creator/memory").resolve()
                  and unit == expected.parent, (project_memory, unit))
            check("Global Memory 有显式 global scope",
                  global_memory == (Path(tmp) / "durable/git/global/memory").resolve(),
                  global_memory)

            project_memory.mkdir(parents=True)
            (project_memory / "memory.md").write_text("# project memory\n", encoding="utf-8")
            (unit / "context").mkdir(parents=True)
            (unit / "context/spec.md").write_text("# spec\n", encoding="utf-8")
            global_memory.mkdir(parents=True)
            (global_memory / "global-notes.md").write_text("# global\n", encoding="utf-8")
            check("项目枚举仍从 Catalog 集合根工作",
                  memory_space.projects() == ["one-creator"], memory_space.projects())
            check("unit 枚举只扫 work 集合，不把 memory 目录当 unit",
                  memory_space.units("one-creator") == ["wi_123-demo"],
                  memory_space.units("one-creator"))
            rels = [rel for _, rel in memory_space.iter_documents("one-creator")]
            check("跨分离子树的 Memory 遍历保持旧相对语义",
                  rels == ["memory.md", "wi_123-demo/context/spec.md"], rels)
            check("Memory 工具显示逻辑名，不泄漏新增的物理 /memory 层",
                  memory_tools._rel(project_memory / "memory.md") ==
                  "one-creator/memory.md")
            check("Global Memory 显示名仍保持 _global 契约",
                  memory_tools._rel(global_memory / "global-notes.md") ==
                  "_global/global-notes.md")
            check("work:// ref 身份不随物理搬家改变",
                  Path(memory_space.resolve(
                      "work://one-creator/wi_123-demo/context/spec.md")) ==
                  unit / "context/spec.md")
            if backlog_backend.binary():
                initialized = backlog_backend.init_unit("one-creator", "wi_123-demo")
                graph = backlog_backend.create_graph(
                    "one-creator", "wi_123-demo", [{"title": "Storage seam smoke"}])
                check("真 Backlog CLI 在最终 work.unit 初始化成功",
                      initialized.get("ok"), initialized)
                check("真卡只写入最终 Storage 子树",
                      graph.get("ok") and len(backlog_backend.list_cards(
                          "one-creator", "wi_123-demo")) == 1
                      and any((unit / "backlog/tasks").glob("*.md")), graph)

                # New WorkItems only create their Context skeleton first.  The first
                # Card write must provision Backlog at this same Storage address; a
                # deployment that needs an out-of-band `backlog init` is not cutover-ready.
                auto_board = "one-creator/wi_124-auto"
                auto_unit = Path(memory_space.unit_dir("one-creator", "wi_124-auto"))
                root_card = kanban_backlog_facade.create(
                    "Fresh root", assignee="dev", board=auto_board, triage=True)
                check("首张 root Card 自动初始化最终 Storage unit",
                      root_card.get("ok") and (auto_unit / "backlog/tasks").is_dir(), root_card)
                plan_tools.register_roster_port(lambda: ["dev", "qa"])
                planned = plan_tools.plan_for_root(
                    [{"title": "Build", "assignee": "dev"},
                     {"title": "Verify", "assignee": "qa", "depends_on": [0]}],
                    board=auto_board, root_id=root_card.get("id"), root_assignee="dev")
                root_after = kanban_backlog_facade.get(root_card.get("id"), board=auto_board)
                child_ids = [card.get("id") for card in planned.get("staged") or []]
                check("真实 plan 链在 Storage 上写出 DAG 并把 root 作为完成汇点",
                      planned.get("mode") == "decompose" and len(child_ids) == 2
                      and set(root_after.get("dependencies") or []) == set(child_ids),
                      {"plan": planned, "root": root_after})
            else:
                check("未安装 Backlog binary 时真写 smoke 显式跳过", True)
    finally:
        if isolated:
            shutil.rmtree(isolated, ignore_errors=True)
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    print("\nBacklog seam selftest: %d 过 · %d 败" % (
        sum(checks), len(checks) - sum(checks)))
    return 0 if all(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
