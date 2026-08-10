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
import re
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_BRAIN = os.path.dirname(os.path.dirname(_HERE))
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

# approval 是 MCP mutation protocol 的参数,不属于领域实体或 Manager 方法签名。
APPROVAL_PARAMS = {
    "approval_ref": {"type": "string",
                     "description": "approval_prepare 返回的回执 ref"},
    "approval_choice": {"type": "string",
                        "description": "approval_prepare 返回的选择(once 等)"},
    "approval_source": {"type": "string",
                        "description": "command:/<name> 或 cockpit:<name>"},
}


# ── 地址工具 ─────────────────────────────────────────────────────────────────

_PLACEHOLDER = re.compile(r"\{([^}]+)\}")


def _is_template(address):
    return "{" in (address or "")


def _template_params(address):
    """`team://surface/{project}/{scope}` → `["project", "scope"]`。

    ⚠️ 原来这里叫 `_template_param`,只取第一个 `{}` —— 与 `_fill`、`read_uri` 三处
    共同假设**恰好一个占位符**。goal(`area://{area}`)与 project(`project://{project}`)
    都只有一个,所以打样期没压到;team 的两条读面各有两个,实测 134 个读点里
    **36 个**因此 `ResourceNotFound`(2026-08-10 · handoff 014)。
    """
    return _PLACEHOLDER.findall(address)


def _address_re(address):
    """模板 → 匹配用的正则。每个占位符吃**一段**(不跨 `/`),字面量原样转义。

    用正则而不是"按 `/` 切段"是因为占位符不一定落在段边界上
    (`records://approval:{id}` 这类前缀式地址就不是)。
    """
    pattern, last = [], 0
    for match in _PLACEHOLDER.finditer(address):
        pattern.append(re.escape(address[last:match.start()]))
        pattern.append(r"([^/]+)")
        last = match.end()
    pattern.append(re.escape(address[last:]))
    return re.compile("^%s$" % "".join(pattern))


def _fill(address, key):
    """把占位符逐个填上。`key` 是单值或**与占位符等长**的序列。"""
    keys = [key] if isinstance(key, str) or not isinstance(key, (list, tuple)) else list(key)
    names = _template_params(address)
    if len(keys) != len(names):
        raise ValueError("%s 有 %d 个占位符,listing 给了 %d 个:%r"
                         % (address, len(names), len(keys), key))
    out, last, index = [], 0, 0
    for match in _PLACEHOLDER.finditer(address):
        out.append(address[last:match.start()])
        out.append(str(keys[index]))
        last, index = match.end(), index + 1
    out.append(address[last:])
    return "".join(out)


# ── ① 反射出 spec(纯数据,不碰 mcp)────────────────────────────────────────

def tool_specs(manager_cls, *, only=None):
    """`@write` 与无地址的 `@read` / `@compile` → MCP tool spec。"""
    out = []
    for name, fn in manager_cls.methods():
        kind = fn.__kind__
        operation = fn.__operation__
        if operation.status != "implemented":
            continue
        if kind == "read" and getattr(fn, "__address__", None):
            continue                                   # 有地址的走 resource
        if operation.exposure == "internal":
            continue        # 只在实现层存在(façade 底下的 typed 写),不注册成工具
        # `exposure="hidden"` **仍然注册** —— 它只是不进 L3 披露包。
        # 两件事正交:「有没有这个工具」vs「要不要摆在手面前」。
        if only is not None and name not in only:
            continue
        input_schema = schema.of(fn)
        # approval 三元组跟着 **`approval=`**,不跟着 kind。原来判的是 `kind == "write"`,
        # 于是 `@transition`/`@append` 声明了 HumanConfirmation 也长不出那三个参数 ——
        # goal 打样期没有这两种 kind,所以没暴露(2026-08-10 · A3 发现)。
        if fn.__operation__.approval is not None:
            input_schema["properties"].update(
                {key: dict(value) for key, value in APPROVAL_PARAMS.items()})
        out.append({"name": name,
                    "kind": kind,
                    "description": schema.description(fn),
                    "summary": schema.summary(fn),
                    "inputSchema": input_schema})
    return out


def resource_templates(manager_cls, *, visibility="founder"):
    """MCP `resources/templates/list` 条目。

    ⚠️ **次序不承重**(协议里模板列表无序),对等性按**集合**比。
    承重的是 `resource_list()` 的次序 —— 那个是给人看的。
    """
    out = []
    for _name, fn in manager_cls.methods(kind="read"):
        address = getattr(fn, "__address__", None)
        if (fn.__operation__.status != "implemented"
                or not address or not _visible(fn, visibility)):
            continue
        out.append({"uriTemplate": address,
                    "name": fn.__name_meta__,
                    "title": fn.__title__,
                    "mimeType": fn.__mime__,
                    "annotations": {"audience": list(fn.__audience__),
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
        if (fn.__operation__.status != "implemented"
                or not address or not _visible(fn, visibility)):
            continue
        if _is_template(address):
            # listing 与读方法同一条:**声明了 visibility 才收得到**。
            # project 的 partner 面只列 exposure=public 的行 —— 不传下去就会
            # 把私有项目列给 partner(A2 实测踩到)。
            listing = fn.__listing__
            items = []
            if listing:
                import inspect as _inspect
                needs = "visibility" in _inspect.signature(listing).parameters
                items = listing(visibility=visibility) if needs else listing()
            for key, title in items:
                templated.append(_listed(_fill(address, key),
                                         "%s-%s" % (_family(fn), key), title,
                                         fn.__priority__, fn.__mime__,
                                         fn.__audience__))
        else:
            static.append(_listed(address, fn.__name_meta__,
                                  fn.__list_title__ or fn.__title__,
                                  fn.__priority__, fn.__mime__, fn.__audience__))
    return {"resources": static + templated}


def _family(fn):
    """`area-declaration` → `area`。给实例条目拼 `area-venture` 这样的 name。"""
    return (fn.__name_meta__ or "").split("-")[0]


def _listed(uri, name, title, priority, mime="application/json",
            audience=("assistant",)):
    return {"uri": uri, "name": name, "title": title,
            "mimeType": mime,
            "annotations": {"audience": list(audience), "priority": priority}}


def _visible(fn, visibility):
    """`visibility="founder"` 的读面只给 founder。**不列 ≠ 无权限**,这里只管列不列。"""
    return not (getattr(fn, "__visibility__", "scoped") == "founder"
                and visibility != "founder")


# ── ② 读:按 URI 派发 ────────────────────────────────────────────────────────

def _read_kwargs(fn, visibility):
    """`@read` 方法**声明了 `visibility` 参数才收得到它**(ADR 0103 A2 加)。

    goal 的读面不需要 visibility(裁剪与它无关),project 需要
    (按 `exposure` 过滤行、对非 founder 抹掉 `description`/`members`)。
    与其让所有读方法都被迫收一个多余参数,不如**按签名给** ——
    同 `_visible()` 那条:能力由声明决定,不由基座假设。
    """
    import inspect as _inspect
    if "visibility" in _inspect.signature(fn).parameters:
        return {"visibility": visibility}
    return {}


def read_uri(manager_cls, uri, *, visibility="founder"):
    """把一个 URI 派给对应的 `@read` 方法,套上 MCP `contents` 外壳。"""
    manager = manager_cls()
    for _name, fn in manager_cls.methods(kind="read"):
        if fn.__operation__.status != "implemented":
            continue
        address = getattr(fn, "__address__", None)
        if not address:
            continue
        if not _is_template(address):
            if uri != address:
                continue
            if not _visible(fn, visibility):
                raise ResourceNotFound(uri)
            return _contents(uri, fn(manager, **_read_kwargs(fn, visibility)),
                             fn.__mime__, fn.__audience__)
        match = _address_re(address).match(str(uri))
        if not match:
            continue
        if any(uri == other.__address__
               for _n, other in manager_cls.methods(kind="read")
               if other.__operation__.status == "implemented"
               and getattr(other, "__address__", None) and not _is_template(other.__address__)):
            continue                                   # 静态地址优先(goal://focus 不是 {goal})
        if not _visible(fn, visibility):
            raise ResourceNotFound(uri)
        try:
            # 占位符按**出现顺序**依次传成位置参数 —— 方法签名
            # (`surface_scoped(self, project, scope)`)与模板逐段对齐。
            return _contents(uri, fn(manager, *match.groups(),
                                     **_read_kwargs(fn, visibility)),
                             fn.__mime__, fn.__audience__)
        except KeyError as error:
            raise ResourceNotFound(uri) from error
    raise ResourceNotFound(uri)


def _contents(uri, payload, mime="application/json", audience=("assistant",)):
    """与 `goal_resources._json()` 逐字节一致(`indent=2` · priority 0.8)。

    **非 JSON 的载荷原样返回**,不 `json.dumps` —— 把 markdown 塞进 JSON 字符串
    再声明成 markdown,两边都错。
    """
    text = (json.dumps(payload, ensure_ascii=False, indent=2)
            if mime == "application/json" else str(payload))
    return {"contents": [{
        "uri": uri,
        "mimeType": mime,
        "text": text,
        "annotations": {"audience": list(audience), "priority": _CONTENT_PRIORITY},
    }]}


# ── ③ 写:强制 + 契约 preflight + 审计 ──────────────────────────────────────

def coerce_args(manager_cls, fn, kwargs):
    """把线上传来的字符串强制成域对象。

    `area: Area` → `Area.get("venture")`。**schema enum 已经挡住模型**,
    这一层挡的是绕过 schema 的直调 —— 两层都要有(brief §G6 第 6 条用例)。
    """
    import inspect
    import typing
    from domain import Citizen, CitizenError, CitizenNotFound

    # ★ 2026-08-10:**先拒未知参数**,再谈强制。
    # 少了这一步,多给一个形参之外的键(如给 `workitem_update` 传 `ledger`)会一路
    # 走到 `fn(**args)` 才炸成 `TypeError`,而边界把 TypeError 当"运行期挂了" ——
    # 于是「这个字段不可写」对外报成 `workitem-runtime-unavailable`,调用方去重试。
    # 抛 `CitizenError` 才能被各域边界翻成 validation(同 026 §2 的 `_as_rejected`)。
    #
    # 它同时是**声明层白名单的运行期那一半**:`@write(fields=)` 之外的字段进不了签名,
    # 而签名之外的键到这里就被点名拒掉,不会被静默忽略。
    accepted = {n for n, p in inspect.signature(fn).parameters.items() if n != "self"}
    if not any(p.kind == inspect.Parameter.VAR_KEYWORD
               for p in inspect.signature(fn).parameters.values()):
        unknown = sorted(set(kwargs) - accepted)
        if unknown:
            raise CitizenError("%s 不接受这些参数:%s(可写字段:%s)"
                               % (fn.__name__, unknown, sorted(accepted)))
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
    """跑一次**写族**操作:强制 → 契约 preflight → approval 上下文 → 审计。

    ⚠️ 收的是**全部写 kind**,不只是 `@write`。原来这里(与 `call_tool` 的分派)
    只认 `kind == "write"`,于是 `@transition`/`@append`/`@document`/`@amend`
    **整个绕过 mutation 契约** —— 没有 approval、没有审计回执。
    goal/project 打样期只有 `@write`,所以没暴露;lane-b 的 `focus_update`
    是 `@document`,是第一个撞上的(2026-08-10 · A3 G5 前发现)。
    """
    writes = {n: f for n, f in manager_cls.methods() if f.__operation__.writes_truth}
    if name not in writes:
        raise KeyError("%s 不是写操作" % name)
    fn = writes[name]
    manager = manager_cls()
    args = coerce_args(manager_cls, fn, kwargs)
    with MUTATION.optional_approval_context(approval_ref, approval_choice, approval_source):
        return MUTATION.execute(name, lambda: manager.invoke(name, **args))


def call_tool(manager_cls, name, kwargs, *, approval_ref=None,
              approval_choice=None, approval_source=None):
    """按 `OperationSpec.kind` 派发一个无地址工具。"""
    methods = dict(manager_cls.methods())
    if name not in methods:
        raise KeyError("%s 没有 operation %s" % (manager_cls.__name__, name))
    fn = methods[name]
    if fn.__operation__.status != "implemented":
        raise NotImplementedError("%s 状态是 %s" % (name, fn.__operation__.status))
    if fn.__operation__.writes_truth:
        return call_write(manager_cls, name, kwargs, approval_ref=approval_ref,
                          approval_choice=approval_choice, approval_source=approval_source)
    if any((approval_ref, approval_choice, approval_source)):
        raise ValueError("%s 不是写操作,不接受 approval 参数" % name)
    args = coerce_args(manager_cls, fn, kwargs)
    return manager_cls().invoke(name, **args)


# ── ④ 注册进 FastMCP ────────────────────────────────────────────────────────

def register_tools(mcp, manager_cls, *, io, only=None, inject=None,
                   guard=None, on_error=None):
    """把写族(与无地址的读/编译)注册成 MCP tool。工具名 = 方法名。

    三个可选钩子,都是**横切安全边界**(ADR 0091 一族)——
    它们属 brain-mcp 不属公民,所以留在这一层,由注册方按域给:

    `inject={参数名: () -> 值}`
        宿主注入的参数(`OperationSpec.injected` 声明的那些)。调用时求值,
        **覆盖线上传来的同名值** —— 这正是它的意义:`created_by_ref` 由部署拓扑
        与请求身份决定,不由调用方指定。能指定别人 = 能替别人建活。

    `guard=(name, kwargs) -> None`
        调用前的域级闸,不满足就 raise。workitem 的归属检查
        (「这件活是不是你的」)就是它 —— 那是**租户不变式**,不是字段约束,
        `Citizen.check()` 判不了它(它不知道"你"是谁)。

    `on_error=(exc) -> dict`
        出境错误整形。workitem 面的既有约定是**返回** `{"ok": False, "error": …}`
        而不是抛 —— 不整形就等于换掉了那个约定。给 None 则原样抛(goal/project 的现状)。
    """
    specs = tool_specs(manager_cls, only=only)
    # ★ 先把**不需要 pydantic** 的那半闸跑完,再逐个绑。
    #   `_bind_tool` 里 `_mcp_signature` 会 import pydantic,于是在没装它的机器上
    #   任何契约错都表现成 ModuleNotFoundError —— **看不见自己的红**
    #   (2026-08-10 · A-2 G5 实际发生,lane-b 在 025 抓到)。
    #   契约判断与运行时依赖分开,判断就能处处跑。
    check_injection(manager_cls, inject, only={s["name"] for s in specs})
    registered = []
    for spec in specs:
        registered.append(_bind_tool(mcp, manager_cls, spec, io, inject=inject,
                                     guard=guard, on_error=on_error))
    return registered


def check_injection(manager_cls, inject=None, *, only=None):
    """注入契约:**未被满足的需求要抛,用不上的供给不抛**。

    `inject` 是整个 manager 共用的一张**供给表**,`injected=` 是每个方法的**需求**。
    一个域里只有部分方法要调用者身份是常态(workitem 的 create 要,
    update/accept/cancel 不要 —— 它们已经有 key 定位了)。

    纯声明层判断,**不 import pydantic** —— 所以它在任何机器上都跑得动。
    """
    problems = []
    for name, fn in manager_cls.methods():
        if only is not None and name not in only:
            continue
        declared = set(getattr(fn.__operation__, "injected", ()) or ())
        unmet = sorted(declared - set(inject or ()))
        if unmet:
            problems.append("%s.%s 声明了 injected=%s 但注册时没给" % (
                manager_cls.__name__, name, unmet))
    if problems:
        raise TypeError("; ".join(problems) +
                        " —— 那几个参数会保持默认值,而它们是安全边界(调用者身份)")


def _runtime_annotation(fragment):
    """JSON Schema 片段 → FastMCP/Pydantic 真正消费的类型注解。"""
    import typing

    enum = fragment.get("enum")
    if enum:
        base = typing.Literal.__getitem__(tuple(enum))
    elif fragment.get("type") == "array":
        base = list[_runtime_annotation(fragment.get("items") or {"type": "string"})]
    else:
        base = {"string": str, "integer": int, "number": float,
                "boolean": bool, "object": dict}.get(fragment.get("type"), str)

    constraints = {}
    if "minLength" in fragment:
        constraints["min_length"] = fragment["minLength"]
    if "maxLength" in fragment:
        constraints["max_length"] = fragment["maxLength"]
    if "minItems" in fragment:
        constraints["min_length"] = fragment["minItems"]
    if "maxItems" in fragment:
        constraints["max_length"] = fragment["maxItems"]
    if "pattern" in fragment:
        constraints["pattern"] = fragment["pattern"]
    if "minimum" in fragment:
        constraints["ge"] = fragment["minimum"]
    if "maximum" in fragment:
        constraints["le"] = fragment["maximum"]
    if "description" in fragment:
        constraints["description"] = fragment["description"]
    if constraints:
        from pydantic import Field as PydanticField
        base = typing.Annotated[base, PydanticField(**constraints)]
    return base


def _mcp_signature(fn, input_schema):
    """方法签名 → **MCP 面**的签名。

    三处改写(每一处都承重):
      · 去掉 `self`
      · 从同一份 inputSchema 生成 Literal / Annotated 约束
      · 追加 approval 三元组与 `ctx`

    ⚠️ FastMCP 从 `inspect.signature()` + `get_type_hints()` 建 inputSchema,
    所以包装函数**必须带真签名**;`**kwargs` 会让它生成一个空 schema(静默的、
    只有连上真客户端才会发现的那种坏)。
    """
    import inspect as _inspect
    import typing

    params, annotations = [], {}
    required = set(input_schema.get("required") or [])
    properties = input_schema.get("properties") or {}
    for name, parameter in _inspect.signature(fn).parameters.items():
        if name in ("self", "cls"):
            continue
        annotation = _runtime_annotation(properties.get(name) or {"type": "string"})
        if name not in required:
            annotation = typing.Optional[annotation]
        default = parameter.default if name in required else None
        params.append(parameter.replace(annotation=annotation, default=default))
        annotations[name] = annotation

    # Approval follows the declared policy, not one specific write kind.
    # transition/append/document/amend are mutations too and tool_specs already
    # adds the same three properties for them.
    if getattr(fn.__operation__, "approval", None) is not None:
        for extra in ("approval_ref", "approval_choice", "approval_source"):
            annotation = typing.Optional[_runtime_annotation(properties[extra])]
            params.append(_inspect.Parameter(extra, _inspect.Parameter.KEYWORD_ONLY,
                                             default=None, annotation=annotation))
            annotations[extra] = annotation
    params.append(_inspect.Parameter("ctx", _inspect.Parameter.KEYWORD_ONLY,
                                     default=None, annotation=typing.Optional[Context]))
    annotations["ctx"] = typing.Optional[Context]
    annotations["return"] = dict
    return _inspect.Signature(params), annotations


def _bind_tool(mcp, manager_cls, spec, io, *, inject=None, guard=None, on_error=None):
    name = spec["name"]
    # `inject` 是**整个 manager 共用的一张供给表**,`injected=` 是**每个方法的需求**。
    # 判据方向:**未被满足的需求要抛,用不上的供给不抛** ——
    # 一个域里只有部分方法要调用者身份是常态(workitem 的 create 要,
    # update/accept/cancel 不要,它们已经有 key 定位了)。
    #
    # ⚠️ 我第一版把方向写反了(供给里有方法没声明的 → 抛),于是同一张表喂给四个工具时
    # 三个当场炸(2026-08-10 · lane-b handoff 025 抓到)。这台机器没有 pydantic,
    # `_bind_tool` 走到 `_runtime_annotation` 就先 ModuleNotFoundError 了 ——
    # **我看不见自己的红**,那正是交接槽存在的理由。
    declared = set(getattr(dict(manager_cls.methods())[name].__operation__,
                           "injected", ()) or ())
    supplied = {k: v for k, v in (inject or {}).items() if k in declared}

    async def tool(*args, **kwargs):
        approval = {k: kwargs.pop(k, None)
                    for k in ("approval_ref", "approval_choice", "approval_source")}
        kwargs.pop("ctx", None)
        for param, supply in supplied.items():
            kwargs[param] = supply()          # ★ 覆盖,不是 setdefault
        try:
            if guard is not None:
                guard(name, kwargs)
            return await io(call_tool, manager_cls, name, kwargs, **approval)
        except Exception as error:            # noqa: BLE001
            if on_error is None:
                raise
            shaped = on_error(error)
            if shaped is None:
                raise
            return shaped

    signature, annotations = _mcp_signature(dict(manager_cls.methods())[name],
                                             spec["inputSchema"])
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
        if fn.__operation__.status != "implemented":
            continue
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
        params = _template_params(address)

        async def handler(*args, **kwargs):
            # FastMCP 可能按名给、也可能按位给;两种都收,再按模板顺序回填成完整 URI。
            values = [kwargs[name] if name in kwargs else args[index]
                      for index, name in enumerate(params)]
            return await io(read, _fill(address, values))

        handler.__signature__ = _inspect.Signature(
            [_inspect.Parameter(name, _inspect.Parameter.POSITIONAL_OR_KEYWORD,
                                annotation=str) for name in params])
        handler.__annotations__ = {**{name: str for name in params}, "return": str}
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
