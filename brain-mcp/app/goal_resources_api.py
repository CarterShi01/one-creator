"""MCP binding for `area://` and `goal://` resources.

★ **ADR 0103 G5:注册改由 `GoalManager` 反射产出。**

本模块从「手写五个 `@mcp.resource` handler」退化成「一句 `reflect.register_resources`」。
URI、元数据、输出**逐字节不变** —— 对等性证明 #3 在
`tests/selftest_goal_reflect.py` 里逐条盯着(5 个模板 · 有序 list · 13 个 URI 的 read)。

`domains/goal/goal_resources.py`(手写实现)**打样期仍在**,有两个理由:
  ① `server.py` 把它当 `extra_resource_modules` 喂给 `context://index` 聚合
  ② 它是对等性证明的**活基准** —— 删了就只能对着冻结快照比,弱一档
G8 删它时,把 ① 改指反射、把证明改成结构断言 + 冻结 fixture。
"""
from __future__ import annotations

import citizen_reflect as reflect
import resource_contract as RESOURCE

import goal_resources                     # noqa: F401 —— server.py 仍取它做 context 聚合

ResourceSurfaceUnavailable = RESOURCE.ResourceSurfaceUnavailable


def register(mcp, *, io, principal, role, resources=None, cockpit_principals=None):
    from goal.manager import GoalManager
    return reflect.register_resources(mcp, GoalManager, io=io, principal=principal,
                                      role=role, cockpit_principals=cockpit_principals)
