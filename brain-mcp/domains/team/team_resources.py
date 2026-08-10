"""`team://` 的 resource 面 —— **已退化为对反射的委派**(ADR 0103 B4 · G8)。

原本这里是手写的 `templates()` / `list_()` / `read()` 各一份 URI 分支。
它现在**一行业务逻辑都没有**:全部转调 `reflect` + `TeamManager`,
真相在 `team/manager.py` 的 `@read` 装饰器上。

## 为什么留这个模块而不是删掉(同 goal G8-1 的判断)

四个消费者仍按模块接口用它:

    server.py:162                       context://index 的聚合(extra_resource_modules)
    tests/selftest_context_resources     同上
    tests/selftest_disclosure_resources  直接 read() + 用 fixture 跑
    app/team_resources_api.py            注册入口

把这四处改成直接吃 `TeamManager` 是**另一个 ticket**(context 聚合的 provider 协议
要先长出"从 Manager 来"的形态)。「只有一份实现」这条不变量,委派已经兑现。

## ⚠️ 端口注入在这里,理由与 goal 相同但内容不同

goal 只需要注入 `egress`(横切安全边界)。team 还要注入**读面逻辑**:
project 收窄 · selector 收窄 · 路由面渲染 · 候选资源撮合 —— 它们住
`domains/team/{team_tools,routing}.py`。

那不是"还没搬完",是**它们本来就该在 brain-mcp**:
`routing_surface` 是 A2A 路由面的**渲染**、`project_resource_candidates` 要撮合
`usage` 这类**运行态**证据(ADR 0051:声明的 tier 与实测的 usage 永不互污)。
声明层只许 stdlib+yaml+domain,也不该知道运行态。**所以这几个是长期端口,不是过渡件。**

## 单一实现的机器保证

`domain/ops/selftest_domain_kernel.py` 断言 provider 不含 URI 字面量 ——
哪天有人往这里塞回一段"临时"实现,当场红。
"""
from __future__ import annotations

import resource_contract as RESOURCE
import citizen_reflect as reflect
import routing as ROUTING
import team_tools as TEAM

ResourceNotFound = RESOURCE.ResourceNotFound


def _manager():
    """取 TeamManager,并**顺手保证读面端口已注入**(幂等,重复调用零代价)。

    在这里注入而不是只在 `wiring.wire()`:本模块是 brain-mcp 侧的适配器,
    `team_tools`/`routing` 就在它手边;而它的调用方(context 聚合、两个 selftest)
    不一定跑过 composition root。

    方向仍然正确:**brain-mcp 注入,声明层只声明它需要什么。**
    """
    from team.manager import TeamManager, configure_ports
    configure_ports(roster_query=TEAM.roster_query,
                    project_roster=TEAM.project_roster,
                    scoped_roster=TEAM.scoped_roster,
                    routing_surface=ROUTING.routing_surface,
                    resource_candidates=TEAM.project_resource_candidates)
    return TeamManager


def templates():
    return reflect.resource_templates(_manager())


def list_(*, visibility="founder"):
    return reflect.resource_list(_manager(), visibility=visibility)


def read(uri: str, *, visibility="founder"):
    return reflect.read_uri(_manager(), uri, visibility=visibility)
