"""类型注解 → **JSON Schema**(ADR 0103)。

手写而不是用 pydantic:声明层的依赖面是硬约束(stdlib + PyYAML),
`goal/goal-ops/validate_goals.py` 一类的闸是裸 `python3` 跑的。
代价是这 ~120 行,换所有离线闸在任何机器上都能跑。

## 反射规则(闭集,不要加第八条)

    str / int / bool        → {"type": ...}
    list[str]               → {"type":"array","items":{"type":"string"}}
    X | None = None         → 同 X,不进 required
    <Citizen 子类>          → {"type":"string","enum": Cls.keys(**gate)}    ★
    maxlen(n)               → + {"maxLength": n}
    nonempty()              → + {"minLength": 1} / {"minItems": 1}
    founder_only(...)       → 【不生成】
    docstring               → description

★ 那一条是全部价值所在:`area: Area` 让 **active 领域闭集直接进 schema**,
模型在语法上就传不出一个不存在的领域。今天那条路是「写进去 → 校验 → 回滚 → 报错 → 重试」。
"""
import inspect
import types
import typing

from .citizen import Citizen
from .field import MISSING

# 引用字段取闭集时的过滤条件。`Area` 只列 active —— 与 `appliers._valid_areas()` 同义。
REF_GATES = {"Area": {"status": "active"}}

# `@write` 反射时自动追加的 approval 三元组(domain-resource-protocol §2.4)。
APPROVAL_PARAMS = {
    "approval_ref": {"type": "string",
                     "description": "approval_prepare 返回的回执 ref"},
    "approval_choice": {"type": "string",
                        "description": "approval_prepare 返回的选择(once 等)"},
    "approval_source": {"type": "string",
                        "description": "command:/<name> 或 cockpit:<name>"},
}


def _unwrap_optional(annotation):
    """`X | None` / `Optional[X]` → `(X, True)`;其余 → `(annotation, False)`。"""
    origin = typing.get_origin(annotation)
    if origin in (typing.Union, types.UnionType):
        args = [a for a in typing.get_args(annotation) if a is not type(None)]
        if len(args) == 1:
            return args[0], True
        return args[0] if args else str, True
    return annotation, False


def of_annotation(annotation):
    """一个类型注解 → 一段 JSON Schema。"""
    annotation, _ = _unwrap_optional(annotation)

    if isinstance(annotation, type) and issubclass(annotation, Citizen):
        gate = REF_GATES.get(annotation.__name__, {})
        try:
            choices = annotation.keys(**gate)
        except Exception:                                    # noqa: BLE001
            choices = []
        out = {"type": "string"}
        if choices:
            out["enum"] = sorted(choices)
        return out

    origin = typing.get_origin(annotation)
    if origin in (list, tuple):
        args = typing.get_args(annotation)
        return {"type": "array", "items": of_annotation(args[0]) if args else {"type": "string"}}
    if origin is dict:
        return {"type": "object"}

    return {str: {"type": "string"}, int: {"type": "integer"},
            float: {"type": "number"}, bool: {"type": "boolean"},
            dict: {"type": "object"}, list: {"type": "array"}}.get(
                annotation, {"type": "string"})


def of_field(spec):
    """一个 `Field` → 一段 JSON Schema。**与 `Field.violations()` 是同一组约束的两种投影。**"""
    out = of_annotation(spec.ref_to or spec.annotation or str)
    is_array = out.get("type") == "array"
    if spec.maxlen:
        out["maxLength"] = spec.maxlen
    if spec.minlen:
        out["minLength"] = spec.minlen
    if spec.nonempty:
        out.setdefault("minItems" if is_array else "minLength", 1)
    if spec.pattern:
        out["pattern"] = spec.pattern
    if spec.choices:
        out["enum"] = list(spec.choices)
    if spec.minimum is not None:
        out["minimum"] = spec.minimum
    if spec.maximum is not None:
        out["maximum"] = spec.maximum
    if spec.maxitems:
        out["maxItems"] = spec.maxitems
    if spec.item is not None and is_array:
        out["items"] = of_field(spec.item)
    if spec.doc:
        out["description"] = spec.doc
    return out


def of_fields(citizen_cls, *, include_founder_only=False):
    """一个 `Citizen` 的字段面。默认**不含** `founder_only` —— 那正是它的全部意义。"""
    return {name: of_field(spec)
            for name, spec in citizen_cls.__fields__.items()
            if include_founder_only or not spec.founder_only}


def _hints(fn):
    try:
        return typing.get_type_hints(fn)
    except Exception:                                        # noqa: BLE001
        return {}


def of(fn, *, with_approval=None):
    """一个 manager 方法 → 完整的 MCP `inputSchema`。

    `with_approval` 缺省按 kind 判:`@write` 自动追加 approval 三元组。
    """
    hints = _hints(fn)
    signature = inspect.signature(fn)
    properties, required = {}, []

    for name, parameter in signature.parameters.items():
        if name in ("self", "cls", "ctx"):
            continue
        annotation = hints.get(name, parameter.annotation)
        if annotation is inspect.Parameter.empty:
            annotation = str
        properties[name] = of_annotation(annotation)
        _, optional = _unwrap_optional(annotation)
        if parameter.default is inspect.Parameter.empty and not optional:
            required.append(name)

    if with_approval is None:
        with_approval = getattr(fn, "__kind__", None) == "write"
    if with_approval:
        properties.update({k: dict(v) for k, v in APPROVAL_PARAMS.items()})

    out = {"type": "object", "properties": properties}
    if required:
        out["required"] = required
    return out


def description(fn):
    """MCP tool description = 方法 docstring(整段,cleandoc)。"""
    return inspect.cleandoc(fn.__doc__ or "")


def summary(fn):
    """L1 阶段档那一行 = docstring 首行。"""
    text = description(fn)
    return text.splitlines()[0] if text else ""


def body_is_ellipsis(fn):
    """方法体是不是 `...` —— `domain/ops/` 的结构闸用它(不许是)。"""
    try:
        source = inspect.getsource(fn)
    except (OSError, TypeError):
        return False
    lines = [ln.strip() for ln in source.splitlines()]
    body = [ln for ln in lines
            if ln and not ln.startswith(("#", "@", "def ", "async def "))
            and not ln.startswith(('"""', "'''"))]
    return body == ["..."]


def founder_only_leaks(manager_cls):
    """`@write` 的参数里出现 `founder_only` 字段 → 结构错误(控制器被当成数据)。

    返回 `[(方法名, 公民名, 字段名)]`,空 = 过。
    """
    leaks = []
    for name, fn in manager_cls.methods(kind="write"):
        params = set(of(fn).get("properties", {}))
        for citizen in manager_cls.__owns__:
            for field_name, spec in getattr(citizen, "__fields__", {}).items():
                if spec.founder_only and field_name in params:
                    leaks.append((name, citizen.__name__, field_name))
    return leaks


__all__ = ["of", "of_annotation", "of_field", "of_fields", "description", "summary",
           "body_is_ellipsis", "founder_only_leaks", "REF_GATES", "APPROVAL_PARAMS",
           "MISSING"]
