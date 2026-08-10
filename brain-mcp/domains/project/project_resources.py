"""`project://` 的 resource 面 —— **已退化为对反射的委派**(ADR 0103 A2 · G8)。

原本是 ~130 行手写实现(`templates()` / `list_()` / `read()` 各一份 URI 分支 +
`_project_record` 出境裁剪)。现在**只剩出境裁剪那一份**是真实现,
其余全部转调 `citizen_reflect` + `ProjectManager`,真相在 `project/manager.py` 的
`@read` 装饰器上。

## 为什么 `_project_record` 留在这里

它是**出境裁剪**(构造式白名单 + 按 visibility 抹 `description`/`members`)——
brain-mcp 的横切安全边界(ADR 0091 一族),不属任何单一公民。
`ProjectManager` 经端口拿它,不自带第二份。

## 为什么整个模块不删

四个消费者还按模块接口用它:`server.py:163` 的 `context://index` 聚合 ·
两个 selftest · 注册入口。同 goal 那次 —— 留一个零业务逻辑的适配器,
比为了删它而顺手改四个消费者安全。
"""
from __future__ import annotations

import citizen_reflect as reflect
import resource_contract as RESOURCE

ResourceNotFound = RESOURCE.ResourceNotFound

_FIELDS = ("slug", "board", "title", "category", "area", "description",
           "division", "exposure", "goals", "members")


def _manager():
    """取 ProjectManager,并顺手保证 egress 端口已注入(同 goal_resources)。"""
    from project.manager import ProjectManager, configure_ports
    configure_ports(project_record=_project_record)
    return ProjectManager


def templates():
    return reflect.resource_templates(_manager())


def list_(*, visibility="founder"):
    return reflect.resource_list(_manager(), visibility=visibility)


def read(uri: str, *, visibility="founder"):
    return reflect.read_uri(_manager(), uri, visibility=visibility)


def _project_record(project, *, visibility):
    """出境裁剪 —— **本模块唯一的真实现**,见模块 docstring。

    构造式:pick 什么才有什么。非 founder 看不到私有项目的正文,也看不到成员名单。
    """
    raw = {k: project.get(k) for k in _FIELDS if k in project}
    raw.setdefault("board", raw.get("slug"))
    raw["exposure"] = "public" if raw.get("exposure") == "public" else "private"
    if raw["exposure"] != "public" and visibility != "founder":
        raw.pop("description", None)
    if visibility != "founder":
        raw.pop("members", None)
    return raw


def _load_projects():
    """归一后的项目行(测试与聚合仍在用)。"""
    from project.manager import _rows
    return _rows()
