"""`Document` —— 声明层的**单例文档**基类(ADR 0103,lane-b 007 请求 C)。

## 与 `Citizen` 的分工

`Citizen` 是「一类东西的很多个」:有主键、有列表、可以 `keys()` 取闭集、
能被 `<scheme>://<key>` 指到。`Document` 是「全系统只有这一份」:
`goal/core/focus.yaml`(当前主线 / 本周三件 / 不做清单)就是它 ——
问「哪个 focus?」这句话本身没有意义。

    Citizen    多实例 · 有主键 · YamlList/YamlDir/BodyFile/InjectedStore
    Document   单实例 · 无主键 · YamlDoc

**为什么不做成"只有一个条目的 Citizen"**:那会逼 `focus.yaml` 长出一个假主键,
而假主键会让 `focus://<什么>` 这种 ref 变得可想象 —— 那是发明了一个不存在的概念。
**为什么不给 `Citizen` 加一个 `singleton=True` 分支**:那会在基类里撒一路
`if cls.__key__ is None`,让每个多实例公民都替单例背一份判断。
两条路都比"再开一个并列的基类"贵。

字段机器(声明顺序 · 修饰 · 不变量 · 违例)与 `Citizen` **共用同一份实现**
(`citizen._assign` / `_resolve_row` / `_field_errors` / `_ordered_dict`)——
分开的只有主键那一段。

## 写

只有一种写形态:`@document` —— **patch 这一份文档的若干字段**。
没有 upsert(没有"不存在则新建":文档要么在要么这个域就是坏的)、
没有 transition(没有主键就没有"这一条的状态机")、没有 append。

⚠️ **`YamlDoc.patch` 吃注释**(见 `store.YamlDoc.patch`)。给它配 header 之前,
第一次经工具写会抹掉文件头部的人写注释。
"""
from .citizen import (CitizenError, InvariantError, _assign, _collect_fields,
                      _collect_invariants, _field_errors, _ordered_dict, _resolve_row,
                      _run_validators)
from .operation import current_operation
from .store import YamlDoc

# 与 `Citizen` **分开的**注册表:结构闸②(有 store 与 key)对单例不成立 ——
# 混进同一张表就得在闸里 `if hasattr(cls, "__key__")`,那是把两种形态的差别
# 从类型系统挪到 if 里。分表之后闸各管各的,③(必须被 Manager 拥有)两张表都跑。
_REGISTRY = {}


def registry():
    """全部已声明的单例文档。`domain/ops/` 的结构闸用它。"""
    return dict(_REGISTRY)


class Document:
    __store__ = None
    __fields__ = {}
    __invariants__ = ()

    def __init_subclass__(cls, *, store=None, **kw):
        super().__init_subclass__(**kw)
        cls.__store__ = store
        cls.__fields__ = _collect_fields(cls)
        cls.__invariants__ = _collect_invariants(cls)
        _REGISTRY[cls.__name__] = cls

    # ── 构造 ─────────────────────────────────────────────────────────────
    def __init__(self, **values):
        _assign(self, self.__class__, values)

    @classmethod
    def _from_row(cls, row):
        resolved, missing = _resolve_row(cls, row)
        obj = cls(**resolved)
        obj._row = dict(row)
        obj._missing = missing
        return obj

    # ── 读 ───────────────────────────────────────────────────────────────
    @classmethod
    def read(cls):
        """原始映射,不解引用。既有调用方(`Focus.current()`)要的就是这个形状。"""
        if cls.__store__ is None:
            raise CitizenError("%s 没有 store,读不了" % cls.__name__)
        return cls.__store__.read()

    @classmethod
    def current(cls):
        """当前这一份,已解引用。"""
        return cls._from_row(cls.read())

    @classmethod
    def scheme(cls):
        """单例没有 `<scheme>://<key>`,但它仍属于某个域 —— 默认取类名小写,
        域名与类名不同时(`Focus` 属 `goal`)由子类覆盖。"""
        return cls.__name__.lower()

    # ── 落盘形状 ─────────────────────────────────────────────────────────
    def to_dict(self):
        return _ordered_dict(self, self.__class__, {})

    # ── 不变量 ───────────────────────────────────────────────────────────
    def check(self):
        return _field_errors(self, self.__class__, self.__class__.__name__)

    @classmethod
    def check_all(cls):
        errors = list(cls.__store__.document_errors())
        errors.extend(cls.current().check())
        for name, member, scope in cls.__invariants__:
            if scope != "all":
                continue
            try:
                member(cls.current())
            except AssertionError as error:
                errors.append("%s: %s" % (cls.__name__, error or name))
        return errors

    # ── 写 ───────────────────────────────────────────────────────────────
    @classmethod
    def patch(cls, changes, *, after_write=None):
        """把若干字段 patch 进这份文档。**通用步骤在这里,方法体只写域规则。**

        与 `Citizen.upsert` 的合并规则**刻意不同**:

          · `upsert` 的"没给 = 保留旧值"是因为它同时承担新建 —— 新建时必须有个兜底
          · `patch` 只改既有文档,"没给 = 不碰"是唯一说得通的语义。
            所以 `None` 一律当"没给"(`YamlDoc.patch` 里过滤),
            **要把一个字段清空得给显式空值**(`[]` / `""`)

        write-locked 字段一律不许出现在 `changes` 里 —— 与 `@write` 同一条闸,
        只是这里在 `_validate_operations` 就拦下了(签名里根本不会有那个参数)。
        """
        operation = current_operation()
        if operation is None or operation.kind != "document" or operation.target is not cls:
            raise CitizenError("%s.patch 必须经拥有它的 Manager.invoke() 调用" % cls.__name__)
        unknown = set(changes) - set(operation.patch_fields)
        if unknown:
            raise CitizenError("%s.patch 收到 OperationSpec 之外的字段:%s"
                               % (cls.__name__, sorted(unknown)))
        store = cls.__store__
        if not isinstance(store, YamlDoc):
            raise CitizenError("%s 的 store 不支持 patch" % cls.__name__)

        coerced = {name: cls.__fields__[name].coerce(value)
                   for name, value in changes.items() if value is not None}

        with store.lock():
            original = store.snapshot()
            probe = cls._from_row({**dict(store.read()), **coerced})
            errors = probe.check()
            if errors:
                raise InvariantError("; ".join(errors))

            ordered = store.patch(coerced, order=tuple(cls.__fields__))
            try:
                _run_validators(operation.validators)
            except Exception:
                store.restore(original)                       # ★ 整文件回滚
                raise
            if after_write:
                after_write()

        return {"ok": True, "file": store.path, "document": ordered,
                "changed": sorted(coerced)}


__all__ = ["Document", "registry"]
