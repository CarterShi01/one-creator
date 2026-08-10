"""MCP binding for `project://` resources.

★ **ADR 0103 A2:注册改由 `ProjectManager` 反射产出。**

从「手写两个 `@mcp.resource` handler」退化成「一句 `reflect.register_resources`」。
URI、元数据、输出**逐字节不变** —— 影子比对 6/6(12 个 URI × visibility 的输出
与旧实现相同)。

`domains/project/project_resources.py` 打样期仍在:`server.py` 把它当
`extra_resource_modules` 喂给 `context://index` 聚合,两个 selftest 也直接用它。
同 goal 那次,G8 把它退化成对反射的委派。
"""
from __future__ import annotations

import citizen_reflect as reflect
import resource_contract as RESOURCE

import project_resources                  # noqa: F401 —— server.py 仍取它做 context 聚合

ResourceSurfaceUnavailable = RESOURCE.ResourceSurfaceUnavailable


def register(mcp, *, io, principal, role, resources=None, cockpit_principals=None):
    from project.manager import ProjectManager
    return reflect.register_resources(mcp, ProjectManager, io=io, principal=principal,
                                      role=role, cockpit_principals=cockpit_principals)
