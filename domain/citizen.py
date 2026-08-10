"""`Citizen` —— 一级公民的**实例类型**(ADR 0103)。

它取代 `domain/core/domain-manifest.schema.json` 回答的那个问题:**什么算一个一级公民**。
子类声明**字段**,不声明行为;行为归 `Manager`。

    class Goal(Citizen, store=YamlList("goal/core/goals.yaml", "goals"), key="slug"):
        area:  Area                     # 活引用 → 反射成 schema enum
        title: str = maxlen(30)
        status: str = founder_only("active")

## 五条硬性质

1. **`get()` 缺失就抛 `CitizenNotFound`,不返回 None。**
   同 `architecture/api.py::ArchitectureModelError` 的 fail-loud 纪律。
2. **`keys()` 是闭集的唯一来源。** schema enum / 外键校验 / 命令候选列表都从它来。
3. **字段声明顺序 == 落盘顺序。** `upsert()` 按 `__fields__` 声明序组装 ——
   这是与 `appliers.py::_apply_goal` 那段 `ordered = {...}` **逐字节对齐**的前提。
4. **读不跑不变量。** `all()` / `get()` 只加载与解引用;`check()` 只在写后与 ops 里跑。
   否则手改坏一个字段会让整个读面全炸,那比问题本身更坏。
5. **引用解析失败不抛,置 `BrokenRef`。** 一条坏引用不该让 `all()` 整体不可用;
   `check()` 负责报出来。与①不冲突:`get("不存在")` 是"你要的不在"(抛),
   `all()` 里某条指不到是"数据有一处坏"(标记)。

## 依赖面

stdlib + `domain/{field,store}.py`。**不许 import pydantic,不许 import brain-mcp。**
"""
import copy
from collections import Counter
import re
import typing

from .field import MISSING, Field
from .operation import ValidatorSpec, current_operation
from .store import StoreError, YamlDir, YamlDoc, YamlList          # noqa: F401 (转出给公民用)

# 主键形状闸。**同一条正则在 `brain-mcp/kernel/boundary/ingress.py::SLUG_RE` 还有一份** ——
# 那是 bus 入境的安全边界(挡路径穿越),这里是声明层自己的键形状。
# 两份必须逐字相同,由 `domain/ops/selftest_domain_kernel.py` **断言**(不是注释)。
# 主键的**默认**形状(slug)。它是 `__key_field__` 的默认 pattern,**不是**第二道硬闸 ——
# 主键契约只有一个来源:`cls.__key_field__`。
#
# 曾经这里的 `KEY_RE.match(key)` 在 `upsert`/`_begin_write`/`check` 里各写了一遍,
# 与 `key_field` 并存。两者一致时看不出问题,一旦某个公民的主键不是 slug
# (`workitem` 的是 `workitem://<project>/<id>`)就会发现:声明了 `key_field=` 也没用,
# 硬闸先把它拒了。**声明了却不生效的契约点比没有更坏。**
KEY_RE = re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$")


class CitizenError(RuntimeError):
    """公民层的通用失败。"""


class CitizenNotFound(KeyError):
    """按 key 取不到。**刻意继承 KeyError** —— 既有调用方按 KeyError 接(goal/api.py)。"""


class ConflictError(CitizenError):
    """CAS 前置不成立 —— 有人在你读到之后改过它。

    **刻意与 InvariantError 分开**:那个是"你写的东西不合法",这个是"你基于的版本过期了"。
    调用方对两者的正确反应不同(前者改内容重试,后者重读再重试)。
    """


class InvariantError(CitizenError):
    """不变量不成立。写路径据此回滚。"""


class BrokenRef:
    """一条指不到的引用。读面照常返回,`check()` 把它报出来。"""

    __slots__ = ("raw", "target")

    def __init__(self, raw, target):
        self.raw, self.target = raw, target

    def __bool__(self):
        return False

    def __eq__(self, other):
        return isinstance(other, BrokenRef) and self.raw == other.raw

    def __repr__(self):
        return "<BrokenRef %s→%s>" % (self.raw, getattr(self.target, "__name__", "?"))


_REGISTRY = {}


def registry():
    """全部已声明的公民类型。`domain/ops/` 的结构闸用它。"""
    return dict(_REGISTRY)


def _collect_fields(cls):
    """按 `__annotations__` 的**声明顺序**收集字段。顺序即落盘顺序,不许排序。"""
    fields = {}
    for base in reversed(cls.__mro__[1:]):
        fields.update(getattr(base, "__fields__", {}) or {})
    for name, annotation in (cls.__dict__.get("__annotations__") or {}).items():
        if name.startswith("_"):
            continue
        raw = cls.__dict__.get(name, MISSING)
        spec = raw if isinstance(raw, Field) else Field(raw)
        spec.name = name
        spec.source = spec.source or name          # 存储键名默认 == 属性名
        spec.annotation = annotation
        if isinstance(annotation, type) and issubclass(annotation, Citizen):
            spec.ref_to = annotation
        origin = typing.get_origin(annotation)
        args = typing.get_args(annotation)
        if spec.item is not None and origin in (list, tuple) and args:
            spec.item.name = name + "[]"
            spec.item.annotation = args[0]
        fields[name] = spec
        if isinstance(raw, Field):
            delattr(cls, name)          # 别让 Field 对象留在类上冒充默认值
    return fields


def _is_optional(spec):
    """字段可不可以缺席 —— 判据只有一条:注解是不是 `X | None`。"""
    from .field import _unwrap_optional
    _base, optional = _unwrap_optional(spec.annotation)
    return optional


def _collect_invariants(cls):
    out = []
    for name in dir(cls):
        if name.startswith("__"):
            continue
        member = getattr(cls, name, None)
        scope = getattr(member, "__invariant__", None)
        if scope:
            out.append((name, member, scope))
    return out


# ── 字段机器(`Citizen` 与 `Document` 共用)──────────────────────────────────
#
# 抽成函数而不是 mixin:两个基类的**主键处理**完全不同(一个有、一个根本没有),
# 混进继承链会逼出一堆 `if self.__key__ is None`。函数只接它真需要的那几样。

def _assign(obj, cls, values, key_name=None):
    """把 values 铺到实例上:声明字段缺了就补默认值,未声明的进 `_extra`。"""
    obj._extra = {}
    for name, spec in cls.__fields__.items():
        if name in values:
            setattr(obj, name, values[name])
        else:
            default = spec.get_default()
            setattr(obj, name, None if default is MISSING else default)
    for key, value in values.items():
        if key not in cls.__fields__ and key != key_name:
            obj._extra[key] = value


def _resolve_row(cls, row, key_name=None):
    """原始行 → (可构造的 kwargs, 缺失的必填字段)。ref 字段在这里解引用。"""
    data = dict(row)
    resolved = {}
    for name, spec in cls.__fields__.items():
        source = spec.source or name
        if source not in data:
            continue
        value = data.pop(source)
        if spec.ref_to is not None and isinstance(value, str):
            try:
                value = spec.ref_to.get(value)
            except CitizenNotFound:
                value = BrokenRef(value, spec.ref_to)             # ★ 性质 5
        resolved[name] = value
    if key_name is not None:
        resolved[key_name] = row.get(key_name)
        data.pop(key_name, None)
    resolved.update(data)
    # "缺"只对**必填**字段成立。可选 = 注解带 `| None`(与 `Field.violations` 同一条判据
    # —— 别在这里另立一条)。goal 的字段恰好全部必填,所以打样期没暴露这个缺口;
    # project 的 division/goals/members/board 是真可选的。
    missing = {name for name, spec in cls.__fields__.items()
               if (spec.source or name) not in row and not _is_optional(spec)}
    if key_name is not None and key_name not in row:
        missing.add(key_name)
    return resolved, missing


def _field_errors(obj, cls, label):
    """字段契约 + 实例级不变量。**不含主键检查** —— 那是 `Citizen` 独有的。"""
    errors = []
    if obj._extra:
        errors.append("%s 有未声明字段:%s" % (label, sorted(obj._extra)))
    missing = sorted(getattr(obj, "_missing", ()))
    if missing:
        errors.append("%s 缺必填字段:%s" % (label, missing))
    for name, spec in cls.__fields__.items():
        value = getattr(obj, name, None)
        if isinstance(value, BrokenRef):
            errors.append("%s.%s 指不到:%s" % (label, name, value.raw))
            continue
        # 形状约束(minlen/maxlen/pattern/choices/范围/数组)—— 与 JSON Schema 一一对应
        errors.extend("%s.%s" % (label, error) for error in spec.violations(value))
    for name, _member, scope in cls.__invariants__:
        if scope != "instance":
            continue
        try:
            getattr(obj, name)()
        except AssertionError as error:
            errors.append("%s: %s" % (label, error or name))
    return errors


_WRITE_INTERFACE = ("lock", "snapshot", "restore", "write_entry", "read")


def _writable(cls):
    """写路径要的 store。**判据是它有没有写口,不是它是哪个类。**

    这里原来是 `isinstance(store, (YamlList, YamlDir))` —— 一份写在
    `InjectedStore`/`BodyFile` 出现**之前**的类型白名单。workitem 的 truth 在
    `oc.db`,`upsert` 与 `_begin_write` 都会把它当成"不支持写"拒掉
    (2026-08-10 · A3 G6 撞上)。白名单挡的从来不是"没有写口",
    而是"不在我认识的那两个里" —— 那是两件事。
    """
    store = cls.__store__
    if store is None:
        raise CitizenError("%s 没有 store,写不了" % cls.__name__)
    missing = [name for name in _WRITE_INTERFACE if not hasattr(store, name)]
    if missing:
        raise CitizenError("%s 的 store(%s)缺写口:%s"
                           % (cls.__name__, type(store).__name__, missing))
    return store


def spec_source(cls, name):
    """字段在**存储里**的键名(默认 == 属性名)。"""
    spec = cls.__fields__[name]
    return spec.source or name


def _ordered_dict(obj, cls, out):
    """按**声明顺序**输出字段值。ref 落回 key,None 不落盘。"""
    for name in cls.__fields__:
        value = getattr(obj, name, None)
        if value is None:
            continue
        if isinstance(value, Citizen):
            value = value.key
        elif isinstance(value, BrokenRef):
            value = value.raw
        out[spec_source(cls, name)] = (copy.deepcopy(value)
                                       if isinstance(value, (list, dict)) else value)
    out.update(getattr(obj, "_extra", {}) or {})
    return out


class Citizen:
    __store__ = None
    __key__ = "slug"
    __key_param__ = "slug"
    __addressable__ = True
    __fields__ = {}
    __key_field__ = None
    __invariants__ = ()

    def __init_subclass__(cls, *, store=None, key="slug", key_field=None,
                          key_param=None, addressable=True, **kw):
        """`key` 是**存储里的键名**,`key_param` 是**操作签名里的参数名**。

        两者默认同名,在 goal/project 上恰好都是 `slug`,所以打样期看不出它们是两件事。
        workitem 的存储列叫 `ref`(`workitem://<project>/<id>`),而它的工具参数
        自古叫 `workitem_ref` —— 让 `__key__` 同时兼这两个职,就会把一个**存储实现细节**
        泄漏成**破坏性的工具改名**。所以拆开(2026-08-10 · A3 · handoff 013 §1)。

        ⚠️ 只有 workitem 需要它。goal/project/team 的两个名字本来就一样,
        **不要为了对称给它们显式写一遍** —— 那会让"这里有两件事"这个信息被稀释成噪音。
        """
        super().__init_subclass__(**kw)
        cls.__store__ = store
        cls.__key__ = key
        cls.__key_param__ = key_param or key
        # 能不能被 `<scheme>://<key>` 指到。**默认能** —— 那是公民的常态。
        # architecture 的 `Axis`/`NodeKind`/`EdgeRel` 不能:它们是**词汇表条目**,
        # 全系统没有一处写 `axis://declaration`。声明成能寻址会让 manifest 的
        # `refs.schemes` 多出三个谁都解析不了的 scheme —— 而那正是
        # `selftest_ref_schemes` 那道「要么五处都在,要么哪儿都不在」的闸要防的。
        cls.__addressable__ = addressable
        cls.__key_field__ = key_field or Field(nonempty=True, pattern=KEY_RE.pattern)
        cls.__key_field__.name = key
        cls.__key_field__.annotation = str
        cls.__fields__ = _collect_fields(cls)
        cls.__invariants__ = _collect_invariants(cls)
        _REGISTRY[cls.__name__] = cls

    # ── 构造 ─────────────────────────────────────────────────────────────
    def __init__(self, **values):
        cls = self.__class__
        setattr(self, cls.__key__, values.get(cls.__key__))
        _assign(self, cls, values, key_name=cls.__key__)

    @classmethod
    def _from_row(cls, row):
        resolved, missing = _resolve_row(cls, row, key_name=cls.__key__)
        obj = cls(**resolved)
        obj._row = dict(row)
        obj._missing = missing
        return obj

    # ── 类级读面(性质 1/2/4)────────────────────────────────────────────
    @classmethod
    def rows(cls):
        """原始行,不解引用。写路径与 schema enum 用它 —— 避免解引用递归。"""
        if cls.__store__ is None:
            raise CitizenError("%s 没有 store,读不了" % cls.__name__)
        return cls.__store__.read()

    @classmethod
    def all(cls):
        return [cls._from_row(r) for r in cls.rows()]

    @classmethod
    def get(cls, key):
        for row in cls.rows():
            if row.get(cls.__key__) == key:
                return cls._from_row(row)
        raise CitizenNotFound("%s://%s" % (cls.scheme(), key))

    @classmethod
    def keys(cls, **where):
        """闭集。`where` 是原始行上的等值过滤(如 `status="active"`)。

        ★ **schema enum 的唯一来源。** 走 `rows()` 而不是 `all()`:
        取闭集不需要解引用,而解引用会反过来调 `keys()`。
        """
        out = []
        for row in cls.rows():
            if all(row.get(k) == v for k, v in where.items()):
                key = row.get(cls.__key__)
                if key:
                    out.append(key)
        return out

    @classmethod
    def scheme(cls):
        """ref scheme = 类名小写。`Area` → `area://`,`Goal` → `goal://`。"""
        return cls.__name__.lower()

    @property
    def key(self):
        return getattr(self, self.__class__.__key__, None)

    @classmethod
    def ref_of(cls, key):
        """`<scheme>://<key>`。**除非主键本身已经是一条 typed ref。**

        `workitem` 的主键就是 `workitem://<project>/<id>` —— 那是它在 store 里的
        真实列值,不是从别处拼出来的。再拼一次会得到 `workitem://workitem://…`。

        它是 **classmethod**,因为实例上的同名属性会遮住方法:主键字段叫 `ref` 时
        `self.ref` 是那个字符串,`self.ref()` 当场 TypeError。内部一律走这个入口。
        """
        prefix = cls.scheme() + "://"
        text = str(key)
        return text if text.startswith(prefix) else prefix + text

    def ref(self):
        return self.__class__.ref_of(self.key)

    # ── 落盘形状(性质 3)────────────────────────────────────────────────
    def to_dict(self, with_key=False):
        """按**声明顺序**输出。`with_key` 时把主键放最前(对齐 YAML 列表项形状)。"""
        out = {self.__class__.__key__: self.key} if with_key else {}
        return _ordered_dict(self, self.__class__, out)

    # ── 不变量(性质 4)──────────────────────────────────────────────────
    @classmethod
    def _check_key(cls, key):
        """主键形状。**唯一判据是 `__key_field__`** —— 见 `KEY_RE` 上面那段。"""
        errors = cls.__key_field__.violations(key)
        if errors:
            raise CitizenError("%s: %s" % (cls.__name__, "; ".join(errors)))

    def check(self):
        """跑严格字段契约、引用与不变量。返回错误串列表(空 = 过)。"""
        errors = []
        errors.extend("%s.%s" % (self.__class__.__name__, error)
                      for error in self.__class__.__key_field__.violations(self.key))
        errors.extend(_field_errors(self, self.__class__,
                                    self.__class__.ref_of(self.key)))
        return errors

    @classmethod
    def check_all(cls):
        errors = (list(cls.__store__.document_errors())
                  if isinstance(cls.__store__, (YamlList, YamlDir)) else [])
        items = cls.all()
        errors.extend(e for item in items for e in item.check())
        duplicates = sorted(key for key, count in Counter(item.key for item in items).items()
                            if count > 1)
        if duplicates:
            errors.append("%s 主键重复:%s" % (cls.__name__, duplicates))
        for name, member, scope in cls.__invariants__:
            if scope != "all":
                continue
            try:
                member(items)
            except AssertionError as error:
                errors.append("%s: %s" % (cls.__name__, error or name))
        return errors

    # ── 写(性质 3 的另一半)──────────────────────────────────────────────
    @classmethod
    def upsert(cls, key, changes, expected=None, *, server=None, after_write=None):
        """幂等 upsert 到声明源。**通用五步在这里,不在每个方法体里重抄。**

        合并规则(逐条对齐 `appliers.py::_apply_goal` / `_apply_area`):
          · write-locked 字段(founder_only / transition_only / server_managed)
            → **既有值原样保留**,新建落默认。`@write` 永远改不了它们
          · 其余字段 → 给了就用(经 `Field.coerce`),没给保留旧值,都没有才落默认
          · 旧行里的**未知键原样保留**,追加在声明序之后

        `expected` 是 CAS 期望值(`@write(precondition=cas(...))` 时必给)——
        与写族另外三种同一条:不成立抛 `ConflictError`,而不是"你写的不合法"。

        `server` 是**算出来的** `server_managed` 值(服务端时钟 · 派生 id · 派生 ref)。
        与 `transition` 的 `bump`、`append` 的 `server_fields` 同一条纪律:
        谁能填 server_managed 只有一个答案 —— 基座填,方法体给值不给权。

        写后跑当前 `OperationSpec.validators`;**任一红 → 整文件回滚**,不留半成品。
        """
        operation = current_operation()
        if operation is None or operation.kind != "write" or operation.target is not cls:
            raise CitizenError("%s.upsert 必须经拥有它的 Manager.invoke() 调用" % cls.__name__)
        unknown = set(changes) - set(operation.patch_fields)
        if unknown:
            raise CitizenError("%s.upsert 收到 OperationSpec 之外的字段:%s"
                               % (cls.__name__, sorted(unknown)))
        store = _writable(cls)
        cls._check_key(key)

        with store.lock(key):
            original = store.snapshot(key)
            old = next((r for r in store.read() if r.get(cls.__key__) == key), None) or {}

            precondition = operation.precondition
            if precondition is not None:
                actual = old.get(precondition.field)
                if actual != expected:
                    raise ConflictError(
                        "%s 的 %s 是 %r,调用方以为是 %r —— 有人在你读到之后改过它"
                        % (cls.ref_of(key), precondition.field, actual, expected))

            ordered = cls._merge(old, changes, server)

            probe = cls._from_row(dict(ordered, **{cls.__key__: key}))
            errors = probe.check()
            if errors:
                raise InvariantError("; ".join(errors))

            created = store.write_entry(key, ordered, expected=expected)
            try:
                _run_validators(operation.validators)
            except Exception:
                store.restore(original, key)                  # ★ 整文件回滚
                raise
            if after_write:
                after_write()

        return {"ok": True, "file": store.path, cls.__key__: key,
                "created": created, "entry": ordered}


    @classmethod
    def _merge(cls, old, changes, server=None):
        """旧行 + 本次修改 + 算出来的服务端值 → **按声明序**的落盘条目。

        `upsert` 与 `create` 共用它 —— 两者的差别只在"允不允许旧行存在",
        合并规则本身一模一样,抄两份必漂。
        """
        server = dict(server or {})
        unknown = sorted(name for name in server
                         if not cls.__fields__.get(name)
                         or not cls.__fields__[name].server_managed)
        if unknown:
            raise CitizenError("server 只能填 server_managed 字段:%s" % unknown)
        entry = {k: v for k, v in old.items() if k != cls.__key__}
        for name, spec in cls.__fields__.items():
            if name in server:
                entry[name] = spec.coerce(server[name])
                continue
            if spec.write_locked:
                default = spec.get_default()
                entry[name] = old.get(name, None if default is MISSING else default)
                continue
            given = changes.get(name)
            if given is not None:
                entry[name] = spec.coerce(given)
            elif name in entry:
                pass
            else:
                default = spec.get_default()
                if default is not MISSING:
                    entry[name] = default
        return cls._ordered(entry)

    @classmethod
    def create(cls, key, changes, *, server=None, after_write=None):
        """**只建不改**(`@write(mode="create")`)。已存在时按幂等键决定去留。

        与 `upsert` 的差别只有一条,但它是这个 kind 的全部意义:**撞上既有的不覆盖**。

          · 幂等键(`OperationSpec.idempotent_on`)逐字段相同 → 返回既有行,
            `deduped: True`。同一个 `request_id` 重放是 no-op,不是第二件活。
          · 不同 → `ConflictError`。同一个 key 两件不同的东西,只能是调用方搞错了。

        ⚠️ `mode="create"` 此前在 `OperationSpec` 里**声明了却没有任何实现** ——
        写它的操作会静默走 upsert 的覆盖语义。与 `key_field` 那处同族:
        声明了却不生效的契约点比没有更坏(2026-08-10 · A3 发现)。
        """
        operation = current_operation()
        if (operation is None or operation.kind != "write"
                or operation.mode != "create" or operation.target is not cls):
            raise CitizenError("%s.create 必须经声明了 mode=create 的 @write 调用"
                               % cls.__name__)
        unknown = set(changes) - set(operation.patch_fields)
        if unknown:
            raise CitizenError("%s.create 收到 OperationSpec 之外的字段:%s"
                               % (cls.__name__, sorted(unknown)))
        store = _writable(cls)
        cls._check_key(key)

        with store.lock(key):
            original = store.snapshot(key)
            old = next((r for r in store.read() if r.get(cls.__key__) == key), None)
            ordered = cls._merge({}, changes, server)
            if old is not None:
                same = all(old.get(name) == ordered.get(name)
                           for name in operation.idempotent_on)
                if not (operation.idempotent_on and same):
                    raise ConflictError("%s 已存在" % cls.ref_of(key))
                return {"ok": True, "file": store.path, cls.__key__: key,
                        "created": False, "deduped": True, "entry": dict(old)}

            probe = cls._from_row(dict(ordered, **{cls.__key__: key}))
            errors = probe.check()
            if errors:
                raise InvariantError("; ".join(errors))
            store.write_entry(key, ordered)
            try:
                _run_validators(operation.validators)
            except Exception:
                store.restore(original, key)
                raise
            if after_write:
                after_write()
        return {"ok": True, "file": store.path, cls.__key__: key,
                "created": True, "deduped": False, "entry": ordered}

    # ── 写族的另外两种(A1a 从 workitem 摸出来的形态)────────────────────
    @classmethod
    def _begin_write(cls, key, kinds, expected=None):
        """三种写形态共用的开场:契约核对 · key 形状 · CAS 前置。

        返回 `(operation, store, old_row)`。**调用方负责持锁** —— 锁在各自的
        `with store.lock(key)` 里,因为回滚也要在锁内。
        """
        operation = current_operation()
        if operation is None or operation.kind not in kinds or operation.target is not cls:
            raise CitizenError("%s 的写必须经拥有它的 Manager.invoke() 调用" % cls.__name__)
        cls._check_key(key)
        store = _writable(cls)
        old = next((r for r in store.read() if r.get(cls.__key__) == key), None)
        if old is None:
            raise CitizenNotFound("%s://%s" % (cls.scheme(), key))
        precondition = operation.precondition
        if precondition is not None:
            actual = old.get(precondition.field)
            if actual != expected:
                raise ConflictError(
                    "%s://%s 的 %s 是 %r,调用方以为是 %r —— 有人在你读到之后改过它"
                    % (cls.scheme(), key, precondition.field, actual, expected))
        return operation, store, dict(old)

    @classmethod
    def _commit(cls, store, key, entry, original, operation, after_write, expected=None):
        """三种写形态共用的收尾:不变量 → 落盘 → 校验 → 红则回滚。

        `expected` 是 CAS 期望值,**传到 store 里由实现在一条语句里比对** ——
        只在 `_begin_write` 比一次是 check-then-act,两个并发写会都通过。
        文件 store 忽略它(它们靠 `lock()` + 整文件回滚)。
        """
        probe = cls._from_row(dict(entry, **{cls.__key__: key}))
        errors = probe.check()
        if errors:
            raise InvariantError("; ".join(errors))
        created = store.write_entry(key, entry, expected=expected)
        try:
            _run_validators(operation.validators)
        except Exception:
            store.restore(original, key)
            raise
        if after_write:
            after_write()
        return created

    @classmethod
    def transition(cls, key, expected=None, *, sets=None, bump=None, after_write=None):
        """状态迁移。改 `state_field`(+ `operation.sets` 声明的证据字段),别的一个都不碰。

        `sets` 是这次迁移的**证据**(如 accept 的 `artifact_index_ref`),
        与状态在**同一次 CAS 替换**里落下 —— 拆开会留下一个非法的中间态。
        能出现在这里的字段由 `@transition(sets=...)` 在类创建期钉死,方法体给不了别的。

        `bump` 是可选的 `server_managed` 字段增量(如 `{"revision": old+1}`)——
        它由基座填而不是方法体填,因为"谁能填 server_managed"这件事必须只有一个答案。
        """
        operation, store, old = cls._begin_write(key, ("transition",), expected)
        field_name = operation.state_field
        current = old.get(field_name)
        if operation.from_states and current not in operation.from_states:
            raise CitizenError(
                "%s://%s 的 %s 是 %r,只能从 %s 迁到 %r"
                % (cls.scheme(), key, field_name, current,
                   list(operation.from_states), operation.to_state))
        with store.lock(key):
            original = store.snapshot(key)
            entry = {k: v for k, v in old.items() if k != cls.__key__}
            entry[field_name] = operation.to_state
            unknown = set(sets or ()) - set(operation.sets)
            if unknown:
                raise CitizenError("%s.transition 收到 sets 之外的字段:%s"
                                   % (cls.__name__, sorted(unknown)))
            for name, value in (sets or {}).items():
                entry[name] = cls.__fields__[name].coerce(value)
            cls._apply_bump(entry, bump)
            ordered = cls._ordered(entry)
            cls._commit(store, key, ordered, original, operation, after_write,
                        expected=expected)
        return {"ok": True, "file": store.path, cls.__key__: key,
                "from": current, "to": operation.to_state, "entry": ordered}

    @classmethod
    def amend(cls, key, select, changes, expected=None, *, guard=None, bump=None,
              after_write=None):
        """原地修订 `operation.into` 里被 `select` 选中的元素的**受限键**。

        `select` 是下标数组(方法体可以先把别的选择方式翻译成下标)。
        `changes` 只能含 `operation.amend_keys` 声明的键 —— 基座在这里再挡一次,
        因为类创建期那道闸挡的是**声明**,这道挡的是**方法体临时多塞一个键**。

        `guard(row) -> None` 由方法体给:不满足就 **raise**。
        **不许静默跳过** —— 人会以为自己处理掉了一条,实际它还在队列里。

        一条都没真的改动 → **不落盘**,返回 `changed: 0`。幂等重放不该 bump revision。
        """
        operation, store, old = cls._begin_write(key, ("amend",), expected)
        unknown = sorted(set(changes) - set(operation.amend_keys))
        if unknown:
            raise CitizenError("%s.amend 收到 sets 之外的键:%s" % (cls.__name__, unknown))
        rows = copy.deepcopy(list(old.get(operation.into) or []))
        if not isinstance(select, list) or not select:
            raise CitizenError("amend 的 select 必须是非空数组")
        touched = 0
        for index in select:
            if not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < len(rows):
                raise CitizenError("%s 的 %s 下标越界:%r(共 %d 条)"
                                   % (cls.ref_of(key), operation.into, index, len(rows)))
            if guard is not None:
                guard(rows[index])
            if any(rows[index].get(k) != v for k, v in changes.items()):
                rows[index].update(changes)
                touched += 1
        if not touched:
            return {"ok": True, "file": store.path, cls.__key__: key,
                    "changed": 0, "entry": dict(old)}

        with store.lock(key):
            original = store.snapshot(key)
            entry = {k: v for k, v in old.items() if k != cls.__key__}
            entry[operation.into] = rows
            cls._apply_bump(entry, bump)
            ordered = cls._ordered(entry)
            cls._commit(store, key, ordered, original, operation, after_write,
                        expected=expected)
        return {"ok": True, "file": store.path, cls.__key__: key,
                "changed": touched, "entry": ordered}

    @classmethod
    def append(cls, key, entries, expected=None, *, server_fields=None, bump=None,
               after_write=None):
        """往数组字段追加 —— **只增不改**,按 `operation.identity` 去重。

        `server_fields` 是每条要盖上的服务端值(时钟等);调用方给的同名键**被覆盖**,
        因为那正是 `server_managed` 的意思。

        `bump` 与 `transition`/`upsert` 同义:**行级** server_managed 增量
        (`{"revision": old+1, "updated_at": now}`)。⚠️ 别与 `server_fields` 混 ——
        后者盖在**每条追加的条目**上,前者盖在**这一行**上。
        追加也是一次替换,不顶 revision 的话,带 CAS 的存储会当场拒
        (`replacement revision must increment by one`)。
        """
        operation, store, old = cls._begin_write(key, ("append",), expected)
        if not isinstance(entries, list) or not entries:
            raise CitizenError("append 的条目必须是非空数组")
        existing = list(old.get(operation.into) or [])

        def identity_of(item):
            return tuple(item.get(name) for name in operation.identity)

        seen = {identity_of(item) for item in existing} if operation.identity else set()
        fresh = []
        for item in entries:
            if not isinstance(item, dict):
                raise CitizenError("append 的每条必须是 object")
            row = dict(item)
            row.update(server_fields or {})
            if operation.identity:
                mark = identity_of(row)
                if mark in seen:
                    continue                       # 幂等:同一条再追加一次是 no-op
                seen.add(mark)
            fresh.append(row)

        if not fresh:
            # **一条都不新 → 真的什么都不做**(不写、不顶 revision)。
            # 重放 `/result` 是常态,而"幂等"若还是要落一次盘,就会:
            #   ① 每次重放都顶掉 revision,把并发方的 CAS 全打掉
            #   ② 在审计里留下一串什么都没改的写
            # 「幂等」的意思是**没有第二次效果**,不是"效果一样"。
            return {"ok": True, "file": store.path, cls.__key__: key,
                    "appended": 0, "skipped": len(entries),
                    "entry": cls._ordered({k: v for k, v in old.items()
                                           if k != cls.__key__})}
        with store.lock(key):
            original = store.snapshot(key)
            entry = {k: v for k, v in old.items() if k != cls.__key__}
            entry[operation.into] = existing + fresh
            cls._apply_bump(entry, bump)
            ordered = cls._ordered(entry)
            cls._commit(store, key, ordered, original, operation, after_write,
                        expected=expected)
        return {"ok": True, "file": store.path, cls.__key__: key,
                "appended": len(fresh), "skipped": len(entries) - len(fresh),
                "entry": ordered}

    @classmethod
    def _apply_bump(cls, entry, bump):
        """把行级 server_managed 增量盖上去。`transition` 里那段的提取 ——
        `append`/`amend` 原来**根本没有这一步**,于是它们写出去的行 revision 不变,
        任何带 CAS 的存储都会拒。三处一份实现,规则只有一个答案。"""
        for name, value in (bump or {}).items():
            if not cls.__fields__[name].server_managed:
                raise CitizenError("bump 只能填 server_managed 字段:%s" % name)
            entry[name] = value

    @classmethod
    def _ordered(cls, entry):
        """按声明序排,未知键追加在后 —— 与 `upsert` 同一条规则(落盘字节靠它)。"""
        ordered = {n: entry[n] for n in cls.__fields__ if n in entry}
        ordered.update({k: v for k, v in entry.items() if k not in ordered})
        return ordered


# ── 写后校验 ────────────────────────────────────────────────────────────────

def run_script(rel_path, *args, timeout=60, check=False):
    """跑一个仓内脚本。写后刷派生视图这类"做完就好"的动作用它。

    `check=False` 时失败只是**不刷新**,不炸写路径 —— 派生视图是可弃物,
    删掉重跑就有,不该让它的失败回滚一次合法的声明变更。
    """
    import os
    import subprocess
    import sys
    from .store import REPO
    script = rel_path if os.path.isabs(rel_path) else os.path.join(REPO, rel_path)
    if not os.path.isfile(script):
        return None
    result = subprocess.run([sys.executable, script, *args],
                            capture_output=True, text=True, timeout=timeout)
    if check and result.returncode != 0:
        raise CitizenError("%s 失败:%s" % (os.path.basename(script),
                                          (result.stdout + result.stderr)[-300:]))
    return result


def _run_validators(validators):
    import os
    import subprocess
    import sys
    from .store import REPO
    for validator in validators:
        if not isinstance(validator, ValidatorSpec):
            raise CitizenError("写后校验不是 ValidatorSpec:%r" % (validator,))
        argv = validator.argv
        script = argv[0] if os.path.isabs(argv[0]) else os.path.join(REPO, argv[0])
        if not os.path.isfile(script):
            raise CitizenError("写后校验不存在,已回滚:%s" % argv[0])
        try:
            result = subprocess.run([sys.executable, script, *argv[1:]],
                                    capture_output=True, text=True, timeout=120)
        except (OSError, subprocess.TimeoutExpired) as error:
            raise CitizenError("%s 没跑起来,已回滚:%s"
                               % (os.path.basename(script), type(error).__name__))
        if result.returncode != 0:
            tail = "\n".join((result.stdout + result.stderr).strip().splitlines()[-4:])[:400]
            raise CitizenError("改动过不了 %s,已回滚 —— %s"
                               % (os.path.basename(script), tail))
