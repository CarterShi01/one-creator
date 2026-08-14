#!/usr/bin/env python3
"""First-class Memory Authority Resource ownership and fail-closed tests."""
from __future__ import annotations

import asyncio
import sys
import tempfile
from pathlib import Path


HERE = Path(__file__).resolve().parent
BRAIN = HERE.parent
REPO = BRAIN.parent
sys.path.insert(0, str(BRAIN))
sys.path.insert(0, str(REPO))
import _paths  # noqa: F401,E402
import _repo  # noqa: E402
import memory_resources_api  # noqa: E402
from storage.api import StorageCatalog  # noqa: E402


class FakeMCP:
    def __init__(self):
        self.resources = {}

    def resource(self, uri):
        def decorate(function):
            self.resources[uri] = function
            return function
        return decorate


async def direct_io(function, *args, **kwargs):
    return function(*args, **kwargs)


def main():
    checks = []

    def check(name, condition, got=None):
        ok = bool(condition)
        checks.append(ok)
        print(("PASS " if ok else "FAIL ") + name)
        if not ok and got is not None:
            print("  got: %r" % (got,))

    with tempfile.TemporaryDirectory(prefix="oc-memory-resource-") as temp:
        catalog = StorageCatalog(storage_root=temp)
        global_path = catalog.location("memory.global").path / "MEMORY.md"
        project_path = catalog.location("project.memory", project="alpha").path / "memory.md"
        global_path.parent.mkdir(parents=True)
        project_path.parent.mkdir(parents=True)
        global_path.write_text("global secret", encoding="utf-8")
        project_path.write_text("project body", encoding="utf-8")
        manager = _repo.memory_api().manager(catalog=catalog)
        provider = _repo.memory_resources()

        founder = provider.MemoryResources(manager, allowed_projects=("alpha",), founder=True)
        listed = {row["uri"] for row in founder.list_()["resources"]}
        check("Memory Authority 枚举 stable refs",
              {"memory://global/MEMORY.md", "memory://project/alpha"} <= listed, listed)
        body = founder.read("memory://project/alpha", byte_budget=7)["contents"][0]
        check("Memory 正文按需并显式披露截断",
              body["text"] == "project" and body["_meta"]["one-creator/truncated"], body)

        partner = provider.MemoryResources(manager, allowed_projects=("alpha",), founder=False)
        denied = []
        for uri in ("memory://global/MEMORY.md", "memory://project/beta"):
            try:
                partner.read(uri)
            except PermissionError:
                denied.append(uri)
        check("Global 与未授权 Project fail closed", len(denied) == 2, denied)

        fake = FakeMCP()
        info = memory_resources_api.register(
            fake, io=direct_io, principal="founder", role="cockpit",
            resources=founder, cockpit_principals={"founder"})
        result = asyncio.run(fake.resources["memory://project/{project}"]("alpha"))
        check("Memory Authority 自持 MCP 注册与读取",
              set(fake.resources) == {"memory://global/{name}", "memory://project/{project}"}
              and result == "project body" and info["templates"] == 2,
              (fake.resources, result, info))
        check("Memory 模板只在 Authority manifest 定义",
              {row["uriTemplate"] for row in provider.templates()} ==
              {"memory://global/{name}", "memory://project/{project}"})

        original_declarations = memory_resources_api.projects.declarations
        original_memory_api = memory_resources_api._repo.memory_api
        original_memory_resources = memory_resources_api._repo.memory_resources
        memory_resources_api.projects.declarations = lambda: {"alpha": {}}
        memory_resources_api._repo.memory_api = lambda: type(
            "MemoryAPI", (), {"manager": staticmethod(lambda: manager)})
        memory_resources_api._repo.memory_resources = lambda: provider
        try:
            full_surface = FakeMCP()
            memory_resources_api.register(
                full_surface, io=direct_io, principal="founder", role="worker",
                cockpit_principals={"founder"})
            worker_role_result = asyncio.run(
                full_surface.resources["memory://project/{project}"]("alpha"))
        finally:
            memory_resources_api.projects.declarations = original_declarations
            memory_resources_api._repo.memory_api = original_memory_api
            memory_resources_api._repo.memory_resources = original_memory_resources
        check("Memory 可见性只由 principal 决定，不复活旧 role 能力门",
              worker_role_result == "project body", worker_role_result)

    print("\nMemory Resources selftest: %d 过 · %d 败" %
          (sum(checks), len(checks) - sum(checks)))
    return 0 if all(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
