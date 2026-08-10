"""`area://` / `goal://` 的 resource 面 —— **已退化为对反射的委派**(ADR 0103 G8)。

原本这里是 ~170 行手写实现(`templates()` / `list_()` / `read()` 各一份 URI 分支)。
它现在**一行业务逻辑都没有**:全部转调 `reflect` + `GoalManager`,
真相在 `goal/manager.py` 的 `@read` 装饰器上。

## 为什么留这个模块而不是删掉

原计划(brief §G8 步骤 1)是删。实际有四个消费者还按模块接口用它:

    server.py:164                      context://index 的聚合(extra_resource_modules)
    tests/selftest_context_resources   同上
    tests/selftest_disclosure_resources 直接 read() + 用 fixture 跑
    app/goal_resources_api.py          注册入口

把这四处改成直接吃 `GoalManager` 是**另一个 ticket**(context 聚合的 provider 协议
要先长出"从 Manager 来"的形态)。而"只有一份实现"这条不变量,委派已经兑现 ——
删不删这个文件不影响它。**留一个零逻辑的适配器,比为了删它而顺手改四个消费者安全。**

## 单一实现的机器保证

`domain/ops/selftest_domain_kernel.py` 断言本模块不含任何 URI 字面量 ——
哪天有人往这里塞回一段"临时"实现,当场红。
"""
from __future__ import annotations

import citizen_reflect as reflect
import resource_contract as RESOURCE

ResourceNotFound = RESOURCE.ResourceNotFound


def _manager():
    """取 GoalManager,并**顺手保证 egress 端口已注入**。

    为什么在这里注入而不是只在 `wiring.wire()`:本模块是 brain-mcp 侧的适配器,
    egress 就在它手边;而它的调用方(context 聚合、两个 selftest)不一定跑过
    composition root。端口注入是幂等的,重复调用零代价。

    方向仍然正确:**brain-mcp 注入,声明层只声明需要什么**。
    """
    import egress
    from goal.manager import GoalManager, configure_ports
    configure_ports(area_record=egress.area_record, goal_record=egress.goal_record)
    return GoalManager


def templates():
    return reflect.resource_templates(_manager())


def list_(*, visibility="founder"):
    return reflect.resource_list(_manager(), visibility=visibility)


def read(uri: str, *, visibility="founder"):
    return reflect.read_uri(_manager(), uri, visibility=visibility)


def _areas():
    """原始行(测试与聚合仍在用)。排序与读面一致。"""
    from goal.manager import _sorted_areas
    return _sorted_areas()


def _goals():
    from goal.manager import _sorted_goals
    return _sorted_goals()
