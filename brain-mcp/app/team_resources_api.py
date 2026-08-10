"""MCP binding for `team://` resources.

★ **ADR 0103 B4 · G5:注册改由 `TeamManager` 反射产出。**

本模块从「手写五个 `@mcp.resource` handler」退化成「一句 `reflect.register_resources`」。
URI、元数据、输出**逐字节不变** —— 对等性证明 #3 在 G4 影子比对里逐条验过:
134 个 (URI × visibility) 中 116 个逐字节相同(含 12 条负例:非法 selector 仍抛),
其余 18 个的**全部**差异只有 `write-design-doc` / `write-prd` 两条 skill
(那是 `eeb0e76f` 补登记进 catalog 的**声明数据**变化,不是面漂移)。

`domains/team/team_resources.py`(手写实现)**迁移期仍在**,理由同 goal:
  ① `server.py` 把它当 `extra_resource_modules` 喂给 `context://index` 聚合
  ② 它是对等性证明的**活基准** —— 删了就只能对着冻结快照比,弱一档
G8 删它时,把 ① 改指反射、把证明改成结构断言 + 冻结 fixture。
"""
from __future__ import annotations

import citizen_reflect as reflect
import resource_contract as RESOURCE

import team_resources                     # noqa: F401 —— server.py 仍取它做 context 聚合

ResourceSurfaceUnavailable = RESOURCE.ResourceSurfaceUnavailable


def register(mcp, *, io, principal, role, resources=None, cockpit_principals=None):
    from team.manager import TeamManager
    return reflect.register_resources(mcp, TeamManager, io=io, principal=principal,
                                      role=role, cockpit_principals=cockpit_principals)
