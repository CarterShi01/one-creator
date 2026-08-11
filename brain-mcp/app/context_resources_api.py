"""MCP binding for Context **Resources** (ADR 0085 ⑤).

与 `context_read.py`(Tool)的关系:**这是同一件事的正确原语**。Tool 版保留一个过渡期,
因为它的签名是 Panel 的契约,不能单方面改;部署顺序恒为 core 先、Cockpit 后。
Panel 迁完后删 `context_read.py`,删除条件写在 `docs/briefs/context-lifecycle-spec-and-plan.md` P2。

**visibility 从 principal 推,不再由调用方自称。** Tool 版让 Panel 传 `audience=`,
等于信任调用方自报权限;Resources 版按 MCP 规范的做法 —— 结果集随**请求携带的授权**变化
(*"MAY vary by the authorization presented on the request"*)—— 由 `surface.py` 已有的
principal 授权闸推出,调用方说了不算。这是顺带的安全收紧,不是新机制。

⚠️ **本模块是全流程唯一无法在开发机验证的一层**:`mcp` 包不在 Windows 开发机上,
FastMCP 的 resource API 形状只能按文档写。故:
  · 真正的逻辑全在 `app/context_resources.py`(纯 Python,已全测);
  · 本模块只做「把那些函数挂上去」,薄到出错就是 import/attribute 级别的响亮失败;
  · `register()` 做能力探测 —— FastMCP 若没有 `resource` 装饰器,**响亮抛**,
    不静默降级成「资源面没上但服务起来了」(那会伪装成「什么都没有」)。
"""
from __future__ import annotations

import json

import context_resources
import resource_contract as RESOURCE


ResourceSurfaceUnavailable = RESOURCE.ResourceSurfaceUnavailable


def _visibility(principal, role, cockpit_principals):
    """principal → {founder, partner}。未授权 principal 一律 partner(fail-closed 收窄)。"""
    return RESOURCE.visibility(principal, role, cockpit_principals)


def _resource_templates(extra_resource_modules=()):
    templates = list(context_resources.templates())
    for module in extra_resource_modules:
        templates += module.templates()
    return templates


def _resource_list(surface, *, visibility, extra_resource_modules=()):
    resources = list((surface.list_(visibility=visibility).get("resources") or []))
    for module in extra_resource_modules:
        resources += module.list_(visibility=visibility).get("resources") or []
    return resources


def register(mcp, *, io, principal, role, resources=None, cockpit_principals=None,
             extra_resource_modules=()):
    if not hasattr(mcp, "resource"):
        raise ResourceSurfaceUnavailable(
            "FastMCP 实例没有 .resource() —— 装的 mcp 版本不支持 Resources 原语。"
            "这是部署故障:不要降级为『只注册 Tool』,那会让资源面静默缺席。")

    if cockpit_principals is None:
        import surface as SURFACE
        cockpit_principals = SURFACE.cockpit_principals()
    surface = resources or context_resources.ContextResources(principal, role)
    visibility = _visibility(principal, role, cockpit_principals)

    def _read(uri):
        try:
            payload = surface.read(uri, visibility=visibility)
        except RESOURCE.ResourceNotFound:
            # MCP 规范:不存在 → JSON-RPC -32602。缺席与无权共用它(ADR 0078 同貌)。
            raise ValueError("resource not found: %s" % uri)
        blocks = payload.get("contents") or []
        return blocks[0].get("text", "") if blocks else ""

    # ── 参数化家族 → Resource Template(repo/runlog/artifact 无法枚举)──────
    @mcp.resource("repo://{project}/{path}")
    async def repo_document(project: str, path: str) -> str:
        """项目文档正文。手在本地已 checkout 的项目应直接读文件——本模板给座舱/Bot/跨项目的手。"""
        return await io(_read, "repo://%s/%s" % (project, path))

    @mcp.resource("work://{project}/{path}")
    async def work_unit(project: str, path: str) -> str:
        """中心 Memory 空间的单期 Context(`work://<project>/<unit>[/<file>]`)。

        手侧只有可丢弃 cache;这条给座舱/Bot/跨项目的手。目录 ref 返回清单,文件 ref 返回正文。
        """
        return await io(_read, "work://%s/%s" % (project, path))

    @mcp.resource("memory://project/{project}")
    async def project_memory(project: str) -> str:
        """该项目的记忆。"""
        return await io(_read, "memory://project/%s" % project)

    @mcp.resource("memory://global/{name}")
    async def global_memory(name: str) -> str:
        """全局记忆(MEMORY.md / USER.md / global-notes.md);仅 founder 座舱可读。"""
        return await io(_read, "memory://global/%s" % name)

    @mcp.resource("runlog://{project}/{entry}")
    async def runlog_entry(project: str, entry: str) -> str:
        """运行日志条目。★写侧未实现(carrier runlog status=planned),读侧目前无内容。"""
        return await io(_read, "runlog://%s/%s" % (project, entry))

    @mcp.resource("artifact://{workitem}/{artifact}")
    async def workitem_artifact(workitem: str, artifact: str) -> str:
        """WorkItem 正式交付物(= A2A Artifact);WorkItem accepted 后不可变。"""
        return await io(_read, "artifact://%s/%s" % (workitem, artifact))

    @mcp.resource("desk://{principal}/{path}")
    async def central_desk_file(principal: str, path: str) -> str:
        """Authenticated principal's Central Desk file; foreign owner and absence are identical."""
        return await io(_read, "desk://%s/%s" % (principal, path))

    # ── 可枚举面 → 一条 index 资源 ────────────────────────────────────────
    # FastMCP 从函数签名建资源,给不了「运行期变长的清单」;而 memory 清单确实随可见项目变。
    # 故出一条 index 资源承载它,而不是伪装成静态资源列表(那会在项目增减时静默过期)。
    @mcp.resource("context://index")
    async def context_index() -> str:
        """当前授权下可枚举的上下文资源清单(memory 面)+ 全部 Resource Template。"""
        listing = await io(_resource_list, surface, visibility=visibility,
                           extra_resource_modules=extra_resource_modules)
        return json.dumps({"resources": listing,
                           "resourceTemplates": _resource_templates(extra_resource_modules)},
                          ensure_ascii=False, indent=2)

    return {"templates": 7, "index": "context://index", "visibility": visibility}
