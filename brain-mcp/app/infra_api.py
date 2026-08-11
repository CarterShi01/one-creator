"""brain-mcp · infra_api —— 基础设施声明图的只读查询面。

领域规则与查询实现住在 ``infra/manager.py``；本模块只负责把声明的
``infra_query`` 反射到 MCP。它不持有第二份图模型，也不提供运行态写入口。
"""


def register(mcp, *, io, persona=None):
    """注册 infra 唯一的只读 agent 工具。"""
    import _repo
    import citizen_reflect as reflect

    InfraManager = _repo.infra_manager()
    return set(reflect.register_tools(mcp, InfraManager, io=io))
