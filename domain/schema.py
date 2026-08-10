"""类型注解 → **JSON Schema**(ADR 0103)。

手写而不是用 pydantic:声明层的依赖面是硬约束(stdlib + PyYAML),
`goal/goal-ops/validate_goals.py` 一类的闸是裸 `python3` 跑的。
代价是这 ~120 行,换所有离线闸在任何机器上都能跑。

## 反射规则(闭集,不要加第八条)

    str / int / bool        → {"type": ...}
    list[str]               → {"type":"array","items":{"type":"string"}}
    X | None = None         → 同 X,不进 required
    <Citizen 子类>          → {"type":"string","enum": Cls.keys(**Field.ref_where)} ★
    maxlen(n)               → + {"maxLength": n}
    nonempty()              → + {"minLength": 1} / {"minItems": 1}
    founder_only / transition_only / server_managed → 【不生成】(Field.write_locked)
    docstring               → description

★ 那一条是全部价值所在:`area: Area` 让 **active 领域闭集直接进 schema**,
模型在语法上就传不出一个不存在的领域。今天那条路是「写进去 → 校验 → 回滚 → 报错 → 重试」。
"""
import inspect
import types
import typing

from .citizen import Citizen
from .field import MISSING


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
        try:
            choices = annotation.keys()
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
    out = (of_field(spec.ref_to.__key_field__)
           if spec.ref_to is not None
           # 没有注解、但声明了元素形状/数组约束 → 它就是数组。
           # (`shape` 里的子字段可以省注解,由这条兜底。)
           else of_annotation(spec.annotation
                              or (list if (spec.item is not None
                                           or spec.maxitems is not None
                                           or spec.uniqueitems) else str)))
    if spec.ref_to is not None:
        try:
            choices = spec.ref_to.keys(**spec.ref_where)
        except Exception:                                    # noqa: BLE001
            choices = []
        if choices:
            out["enum"] = sorted(choices)
    is_array = out.get("type") == "array"
    if spec.maxlen is not None:
        out["maxLength"] = spec.maxlen
    if spec.minlen is not None:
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
    if spec.maxitems is not None:
        out["maxItems"] = spec.maxitems
    if spec.uniqueitems:
        out["uniqueItems"] = True
    if spec.item is not None and is_array:
        out["items"] = of_field(spec.item)
    if spec.shape is not None:
        # 对象的键契约。`additionalProperties: false` 是**默认**而不是选项 ——
        # 声明层的对象要么把键说全,要么它就不是一个被声明的形状。
        out["type"] = "object"
        out["additionalProperties"] = False
        out["properties"] = {key: of_field(sub) for key, sub in spec.shape.items()}
        if spec.shape_required:
            out["required"] = list(spec.shape_required)
    if spec.doc:
        out["description"] = spec.doc
    return out


def of_fields(citizen_cls, *, include_write_locked=False):
    """一个 `Citizen` 的字段面。默认**不含** write-locked 字段 —— 那正是它们的全部意义。"""
    return {name: of_field(spec)
            for name, spec in citizen_cls.__fields__.items()
            if include_write_locked or not spec.write_locked}


def _hints(fn):
    try:
        return typing.get_type_hints(fn)
    except Exception:                                        # noqa: BLE001
        return {}


def of(fn):
    """一个 manager 方法 → 领域参数的 JSON Schema。

    写方法优先读取它的 `OperationSpec.target/patch_fields`,让方法签名和实体字段约束
    真正汇合。approval 属运行时协议,由 brain-mcp 适配层追加。
    """
    hints = _hints(fn)
    signature = inspect.signature(fn)
    properties, required = {}, []

    _operation = getattr(fn, "__operation__", None)
    _injected = set(getattr(_operation, "injected", ()) or ())
    for name, parameter in signature.parameters.items():
        if name in ("self", "cls", "ctx"):
            continue
        if name in _injected:
            # **宿主注入的参数不上工具面。** 调用者身份是典型:
            # `created_by_ref` 能被调用方指定,就等于能替别人建活。
            continue
        annotation = hints.get(name, parameter.annotation)
        if annotation is inspect.Parameter.empty:
            annotation = str
        operation = getattr(fn, "__operation__", None)
        target = operation.target if operation and operation.kind == "write" else None
        if target is not None and name == target.__key_param__:
            properties[name] = of_field(target.__key_field__)
        elif target is not None and name in operation.patch_fields:
            properties[name] = of_field(target.__fields__[name])
        else:
            properties[name] = of_annotation(annotation)
        _, optional = _unwrap_optional(annotation)
        if parameter.default is inspect.Parameter.empty and not optional:
            required.append(name)

    out = {"type": "object", "properties": properties}
    if required:
        out["required"] = required
    return out


def of_citizen_document(citizen_cls):
    """Citizen 的持久化文档 schema,用于证明它覆盖旧的严格 JSON Schema。"""
    properties = {citizen_cls.__key__: of_field(citizen_cls.__key_field__)}
    properties.update(of_fields(citizen_cls, include_write_locked=True))
    from .citizen import _is_optional                            # noqa: PLC0415
    item_schema = {
        "type": "object",
        "additionalProperties": False,
        # **只有真必填的进 required** —— 判据与 `Field.violations` 同一条
        # (注解带 `| None` 就是可选)。原来把 `__fields__` 整个铺进去,
        # 于是 project 的 division/goals/members/board 会被说成必填。
        "required": [citizen_cls.__key__,
                     *(n for n, spec in citizen_cls.__fields__.items()
                       if not _is_optional(spec))],
        "properties": properties,
    }
    # 容器形状随 store 走:`YamlList` 是「一个文件一个列表」,`YamlDir` 是
    # 「一个文件就是一条」—— 后者的文档**就是** item 本身,没有外层。
    list_key = getattr(citizen_cls.__store__, "list_key", None)
    if list_key is None:
        return item_schema
    version_key = getattr(citizen_cls.__store__, "version_key", "version")
    return {
        "type": "object",
        "additionalProperties": False,
        "required": [version_key, list_key],
        "properties": {
            version_key: {"type": "integer", "const": 1},
            list_key: {"type": "array", "minItems": 1, "items": item_schema},
        },
    }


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


def write_locked_leaks(manager_cls):
    """`@write` 的参数里出现 write-locked 字段 → 结构错误(控制器被当成数据)。

    返回 `[(方法名, 公民名, 字段名)]`,空 = 过。
    """
    leaks = []
    for name, fn in manager_cls.methods(kind="write"):
        params = set(of(fn).get("properties", {}))
        for citizen in manager_cls.__owns__:
            for field_name, spec in getattr(citizen, "__fields__", {}).items():
                if spec.write_locked and field_name in params:
                    leaks.append((name, citizen.__name__, field_name))
    return leaks


__all__ = ["of", "of_annotation", "of_citizen_document", "of_field", "of_fields",
           "description", "summary", "body_is_ellipsis", "write_locked_leaks", "MISSING"]
