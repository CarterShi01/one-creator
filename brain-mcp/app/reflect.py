"""类 → MCP 面的**反射器**(ADR 0103)。

一个 `Manager` 子类进来,tool / resource / schema / 可见性出去。
**写一次服务七个公民** —— 它取代的是每域一套的 `*_resources.py` + `*_resources_api.py` +
`declare_api` 里那一段手写注册。

## 边界(复用 team-layout.md 那条铁律)

    domain/ 是设计时(什么算一个公民)· brain-mcp 是运行时(公民怎么被调用)

所以:类型、字段、不变量、方法面 → `domain/` + 公民目录;
**出境裁剪(egress)、principal→visibility、审计、approval → 留在这里**,
它们是横切安全边界,不属任何单一公民(ADR 0091 一族)。

## 工具名 = 方法名

没有映射表。`GoalManager.goal_upsert` → MCP 工具 `goal_upsert`,逐字节不变 ——
这是打样期能随时回滚、且 `/ocgoal` 一个字不改的前提。
"""
from __future__ import annotations

import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_BRAIN = os.path.dirname(_HERE)
_REPO = os.path.dirname(_BRAIN)
if _BRAIN not in sys.path:
    sys.path.insert(0, _BRAIN)
if _REPO not in sys.path:
    sys.path.append(_REPO)              # ★ append —— 理由见 kernel/atomic_file.py

import _paths  # noqa: F401,E402

import mutation_contract as MUTATION    # noqa: E402
import resource_contract as RESOURCE    # noqa: E402

from domain import schema                # noqa: E402

try:
    from mcp.server.fastmcp import Context   # noqa: F401
except ModuleNotFoundError:                  # selftest 环境无 mcp
    Context = object

ResourceNotFound = RESOURCE.ResourceNotFound

# `_json` 外壳里的 priority 恒 0.8 —— 与 `goal_resources._json()` 逐字节一致。
# 模板/列表条目的 priority 可以不同(focus 是 0.9),两者不是一个东西。
_CONTENT_PRIORITY = 0.8


# ── 地址工具 ─────────────────────────────────────────────────────────────────

def _is_template(address):
    return "{" in (address or "")


def _template_param(address):
    """`area://{area}` → `area`。"""
    return address[address.index("{") + 1:address.index("}")]


def _fill(address, key):
    return address[:address.index("{")] + str(key)


# ── ① 反射出 spec(纯数据,不碰 mcp)────────────────────────────────────────

def tool_specs(manager_cls, *, only=None):
    """`@write` 与无地址的 `@read` / `@compile` → MCP tool spec。"""
    out = []
    for name, fn in manager_cls.methods():
        kind = fn.__kind__
        if kind == "read" and getattr(fn, "__address__", None):
            continue                                   # 有地址的走 resource
        if only is not None and name not in only:
            continue
        out.append({"name": name,
                    "kind": kind,
                    "description": schema.description(fn),
                    "summary": schema.summary(fn),
                    "inputSchema": schema.of(fn)})
    return out


def resource_templates(manager_cls, *, visibility="founder"):
    """MCP `resources/templates/list` 条目。

    ⚠️ **次序不承重**(协议里模板列表无序),对等性按**集合**比。
    承重的是 `resource_list()` 的次序 —— 那个是给人看的。
    """
    out = []
    for _name, fn in manager_cls.methods(kind="read"):
        address = getattr(fn, "__address__", None)
        if not address or not _visible(fn, visibility):
            continue
        out.append({"uriTemplate": address,
                    "name": fn.__name_meta__,
                    "title": fn.__title__,
                    "mimeType": "application/json",
                    "annotations": {"audience": ["assistant"],
                                    "priority": fn.__priority__}})
    return out


def resource_list(manager_cls, *, visibility="founder"):
    """MCP `resources/list` 条目。

    次序 = **静态地址按定义序在前,模板实例按定义序在后** ——
    复刻 `goal_resources.list_()` 的既有次序(对等性证明 #3)。
    """
    static, templated = [], []
    for _name, fn in manager_cls.methods(kind="read"):
        address = getattr(fn, "__address__", None)
        if not address or not _visible(fn, visibility):
            continue
        if _is_template(address):
            for key, title in (fn.__listing__() if fn.__listing__ else []):
                templated.append(_listed(_fill(address, key),
                                         "%s-%s" % (_family(fn), key), title,
                                         fn.__priority__))
        else:
            static.append(_listed(address, fn.__name_meta__,
                                  fn.__list_title__ or fn.__title__, fn.__priority__))
    return {"resources": static + templated}


def _family(fn):
    """`area-declaration` → `area`。给实例条目拼 `area-venture` 这样的 name。"""
    return (fn.__name_meta__ or "").split("-")[0]


def _listed(uri, name, title, priority):
    return {"uri": uri, "name": name, "title": title,
            "mimeType": "application/json",
            "annotations": {"audience": ["assistant"], "priority": priority}}


def _visible(fn, visibility):
    """`visibility="founder"` 的读面只给 founder。**不列 ≠ 无权限**,这里只管列不列。"""
    return not (getattr(fn, "__visibility__", "scoped") == "founder"
                and visibility != "founder")


# ── ② 读:按 URI 派发 ────────────────────────────────────────────────────────

def read_uri(manager_cls, uri, *, visibility="founder"):
    """把一个 URI 派给对应的 `@read` 方法,套上 MCP `contents` 外壳。"""
    manager = manager_cls()
    for _name, fn in manager_cls.methods(kind="read"):
        address = getattr(fn, "__address__", None)
        if not address:
            continue
        if not _is_template(address):
            if uri != address:
                continue
            if not _visible(fn, visibility):
                raise ResourceNotFound(uri)
            return _contents(uri, fn(manager))
        prefix = address[:address.index("{")]
        if not str(uri).startswith(prefix):
            continue
        rest = uri[len(prefix):]
        if not rest or "/" in rest:
            continue
        if any(uri == other.__address__
               for _n, other in manager_cls.methods(kind="read")
               if getattr(other, "__address__", None) and not _is_template(other.__address__)):
            continue                                   # 静态地址优先(goal://focus 不是 {goal})
        if not _visible(fn, visibility):
            raise ResourceNotFound(uri)
        try:
            return _contents(uri, fn(manager, rest))
        except KeyError as error:
            raise ResourceNotFound(uri) from error
    raise ResourceNotFound(uri)


def _contents(uri, payload):
    """与 `goal_resources._json()` 逐字节一致(`indent=2` · priority 0.8)。"""
    return {"contents": [{
        "uri": uri,
        "mimeType": "application/json",
        "text": json.dumps(payload, ensure_ascii=False, indent=2),
        "annotations": {"audience": ["assistant"], "priority": _CONTENT_PRIORITY},
    }]}


# ── ③ 写:强制 + 契约 preflight + 审计 ──────────────────────────────────────

def coerce_args(manager_cls, fn, kwargs):
    """把线上传来的字符串强制成域对象。

    `area: Area` → `Area.get("venture")`。**schema enum 已经挡住模型**,
    这一层挡的是绕过 schema 的直调 —— 两层都要有(brief §G6 第 6 条用例)。
    """
    import typing
    from domain import Citizen, CitizenNotFound
    hints = typing.get_type_hints(fn)
    out = dict(kwargs)
    for name, annotation in hints.items():
        if name not in out or out[name] is None:
            continue
        target = _citizen_of(annotation)
        if target is None or isinstance(out[name], Citizen):
            continue
        try:
            out[name] = target.get(out[name])
        except CitizenNotFound as error:
            raise ValueError("%s 不在 %s 闭集:%s"
                             % (name, target.__name__, out[name])) from error
    return out


def _citizen_of(annotation):
    import types
    import typing
    from domain import Citizen
    origin = typing.get_origin(annotation)
    candidates = ([a for a in typing.get_args(annotation) if a is not type(None)]
                  if origin in (typing.Union, types.UnionType) else [annotation])
    for candidate in candidates:
        if isinstance(candidate, type) and issubclass(candidate, Citizen):
            return candidate
    return None


def call_write(manager_cls, name, kwargs, *, approval_ref=None,
               approval_choice=None, approval_source=None):
    """跑一次 `@write`:强制 → 契约 preflight → approval 上下文 → 审计。"""
    fn = dict(manager_cls.methods(kind="write"))[name]
    manager = manager_cls()
    args = coerce_args(manager_cls, fn, kwargs)
    with MUTATION.optional_approval_context(approval_ref, approval_choice, approval_source):
        return MUTATION.execute(name, lambda: fn(manager, **args))


# ── ④ 注册进 FastMCP ────────────────────────────────────────────────────────

def register_tools(mcp, manager_cls, *, io, only=None):
    """把 `@write`(与无地址的读/编译)注册成 MCP tool。工具名 = 方法名。"""
    registered = []
    for spec in tool_specs(manager_cls, only=only):
        registered.append(_bind_tool(mcp, manager_cls, spec, io))
    return registered


def _mcp_signature(fn):
    """方法签名 → **MCP 面**的签名。

    三处改写(每一处都承重):
      · 去掉 `self`
      · `Area` 这类 Citizen 注解改成 `str | None` —— 线上传的是 key,
        且 FastMCP 用 pydantic 建 schema,喂它一个 Citizen 类会炸
      · 追加 approval 三元组与 `ctx`

    ⚠️ FastMCP 从 `inspect.signature()` + `get_type_hints()` 建 inputSchema,
    所以包装函数**必须带真签名**;`**kwargs` 会让它生成一个空 schema(静默的、
    只有连上真客户端才会发现的那种坏)。
    """
    import inspect as _inspect
    import typing

    hints = typing.get_type_hints(fn)
    params, annotations = [], {}
    for name, parameter in _inspect.signature(fn).parameters.items():
        if name in ("self", "cls"):
            continue
        annotation = hints.get(name, parameter.annotation)
        if _citizen_of(annotation) is not None:
            annotation = typing.Optional[str]        # Citizen → key 字符串
        default = (None if parameter.default is _inspect.Parameter.empty
                   and annotation is typing.Optional[str] else parameter.default)
        params.append(parameter.replace(annotation=annotation, default=default))
        annotations[name] = annotation

    if getattr(fn, "__kind__", None) == "write":
        for extra in ("approval_ref", "approval_choice", "approval_source"):
            params.append(_inspect.Parameter(extra, _inspect.Parameter.KEYWORD_ONLY,
                                             default=None, annotation=typing.Optional[str]))
            annotations[extra] = typing.Optional[str]
    params.append(_inspect.Parameter("ctx", _inspect.Parameter.KEYWORD_ONLY,
                                     default=None, annotation=typing.Optional[Context]))
    annotations["ctx"] = typing.Optional[Context]
    annotations["return"] = dict
    return _inspect.Signature(params), annotations


def _bind_tool(mcp, manager_cls, spec, io):
    name = spec["name"]

    async def tool(*args, **kwargs):
        approval = {k: kwargs.pop(k, None)
                    for k in ("approval_ref", "approval_choice", "approval_source")}
        kwargs.pop("ctx", None)
        return await io(call_write, manager_cls, name, kwargs, **approval)

    signature, annotations = _mcp_signature(dict(manager_cls.methods())[name])
    tool.__name__ = name                      # ★ FastMCP 在 decoration 时读它
    tool.__qualname__ = name
    tool.__doc__ = spec["description"]
    tool.__signature__ = signature
    tool.__annotations__ = annotations
    mcp.tool()(tool)                          # 与既有 *_api.register 同款调用形状
    return name


def register_resources(mcp, manager_cls, *, io, principal=None, role=None,
                       cockpit_principals=None):
    """把有地址的 `@read` 注册成 MCP resource。"""
    if not hasattr(mcp, "resource"):
        raise RESOURCE.ResourceSurfaceUnavailable(
            "FastMCP instance has no .resource(); %s resources cannot be registered."
            % manager_cls.__name__)
    if cockpit_principals is None:
        import surface as SURFACE
        cockpit_principals = SURFACE.cockpit_principals()
    visibility = RESOURCE.visibility(principal, role, cockpit_principals)

    def _read(uri):
        try:
            payload = read_uri(manager_cls, uri, visibility=visibility)
        except ResourceNotFound:
            raise ValueError("resource not found: %s" % uri)
        blocks = payload.get("contents") or []
        return blocks[0].get("text", "") if blocks else ""

    count = 0
    for _name, fn in manager_cls.methods(kind="read"):
        address = getattr(fn, "__address__", None)
        if not address:
            continue
        count += _bind_resource(mcp, address, _read, io)
    return {"templates": count, "visibility": visibility}


def _bind_resource(mcp, address, read, io):
    """注册一条 resource。模板型的 handler **必须带与模板变量同名的真参数** ——
    FastMCP 靠签名把 URI 里的段绑给参数。"""
    import inspect as _inspect

    if _is_template(address):
        param = _template_param(address)
        prefix = address[:address.index("{")]

        async def handler(*args, **kwargs):
            return await io(read, prefix + str(kwargs.get(param, args[0] if args else "")))

        handler.__signature__ = _inspect.Signature(
            [_inspect.Parameter(param, _inspect.Parameter.POSITIONAL_OR_KEYWORD,
                                annotation=str)])
        handler.__annotations__ = {param: str, "return": str}
    else:
        async def handler():
            return await io(read, address)

        handler.__signature__ = _inspect.Signature([])
        handler.__annotations__ = {"return": str}

    name = address.replace("://", "_").replace("{", "").replace("}", "").replace("/", "_")
    handler.__name__ = name
    handler.__qualname__ = name
    mcp.resource(address)(handler)
    return 1
