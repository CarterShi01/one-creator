"""一级公民的**字段修饰**(ADR 0103)。

一个字段的全部语义写在它自己的声明上,不散在别处:

    budget: int = founder_only(0)        # 工具改不了 —— 反射器不为它生成参数
    title:  str = truncate(30)           # 明确允许截断,同时带 maxLength
    why:    str = maxlen(500)            # 超长是错误,不静默改写内容

`founder_only` 取代的是今天守同一件事的**六处**手写(签名故意不含参数 · ingress 构造式白名单 ·
applier 纵深防御 `raise` · selftest 的 `inspect.signature` 断言 · manifest 的 `forbidden_fields` ·
命令文件里的红线散文)。它不是「传了会被拒」,是 **schema 里没有那个参数**。

## 依赖面

只用 stdlib。**不许 import pydantic,不许 import brain-mcp** —— 声明层的闸
(`goal/goal-ops/validate_goals.py` 一类)是裸 `python3` 跑的,多一个依赖就多一台机器会炸。
"""

import types
import typing


MISSING = object()


def _unwrap_optional(annotation):
    origin = typing.get_origin(annotation)
    if origin in (typing.Union, types.UnionType):
        args = [item for item in typing.get_args(annotation) if item is not type(None)]
        if len(args) == 1 and len(args) != len(typing.get_args(annotation)):
            return args[0], True
    return annotation, False


def _type_label(annotation):
    annotation, _ = _unwrap_optional(annotation)
    origin = typing.get_origin(annotation)
    if origin in (list, tuple):
        return "array"
    if origin is dict:
        return "object"
    return {str: "string", int: "integer", float: "number", bool: "boolean",
            list: "array", dict: "object"}.get(annotation,
                                                getattr(annotation, "__name__", str(annotation)))


def _matches_type(value, annotation):
    annotation, _ = _unwrap_optional(annotation)
    origin = typing.get_origin(annotation)
    if origin in (list, tuple) or annotation is list:
        return isinstance(value, list)
    if origin is dict or annotation is dict:
        return isinstance(value, dict)
    if annotation is int:
        return isinstance(value, int) and not isinstance(value, bool)
    if annotation is float:
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if annotation is bool:
        return isinstance(value, bool)
    if annotation is str:
        return isinstance(value, str)
    return True


class Field:
    """一个公民字段的完整声明。

    字段方法只判断**形状**;跨字段/跨表的判断归 `@invariant`,两者混在一起会让
    schema 生成器不得不执行业务逻辑。
    """

    __slots__ = ("name", "annotation", "default", "factory", "founder_only",
                 "transition_only", "server_managed",
                 "maxlen", "minlen", "nonempty", "pattern", "choices",
                 "minimum", "maximum", "maxitems", "uniqueitems", "item",
                 "shape", "shape_required", "source", "doc", "ref_to",
                 "truncate_at", "ref_where")

    def __init__(self, default=MISSING, *, factory=None, founder_only=False,
                 transition_only=False, server_managed=False,
                 maxlen=None, minlen=None, nonempty=False, pattern=None,
                 choices=None, minimum=None, maximum=None, maxitems=None,
                 uniqueitems=False, item=None, shape=None, required=None,
                 annotation=None, source=None, doc="", truncate_at=None,
                 ref_where=None):
        self.name = None            # 由 Citizen.__init_subclass__ 回填
        # 顶层字段的注解由 `_collect_fields` 从 `__annotations__` 回填。
        # **`shape` 里的子字段没有类注解**(它们不是类属性),所以要显式给 ——
        # 不给就默认 `str`,一个 `list` 子键会被 schema 渲染成 `type: string`。
        self.annotation = annotation
        self.ref_to = None          # 同上:注解是 Citizen 子类时指向它
        self.ref_where = dict(ref_where or {})
        self.default = default
        self.factory = factory
        self.founder_only = bool(founder_only)
        self.transition_only = bool(transition_only)
        self.server_managed = bool(server_managed)
        self.maxlen = maxlen
        self.truncate_at = truncate_at
        self.minlen = minlen
        self.nonempty = bool(nonempty)
        self.pattern = pattern
        self.choices = tuple(choices) if choices else None
        self.minimum = minimum
        self.maximum = maximum
        self.maxitems = maxitems
        self.uniqueitems = bool(uniqueitems)
        self.item = item            # 数组元素的 Field
        # 对象值的**键契约**:`{键名: Field}`。与 `item` 同构 —— 那个管数组元素,
        # 这个管对象的键,两者可以组合(`item=item(shape={...})` = 对象数组)。
        #
        # 为什么需要它:workitem 有六个嵌套对象(labels/context/execution_policy/
        # runtime/ask/ledger[]),它们的键各有 enum 与 pattern。没有 shape 就只能
        # 声明成 `dict`,那些约束要么落进 `@invariant`(schema 生成器看不见,
        # MCP 工具面上退化成 `type: object`),要么留在手写的 .schema.json 里
        # (那正是这次迁移要消灭的第二份事实源)。
        self.shape = dict(shape) if shape else None
        # 必填键。**显式给** —— 不从子 Field 的注解推:嵌套 Field 多数不带注解,
        # 推出来会把"没写注解"错当成"可选"。
        self.shape_required = tuple(required or ())
        # **存储里的键名**,默认与属性名相同。两者分开是因为有些键名做不了字段名:
        # `edge_rels[].from` / `.to` 是 Python 关键字,`cc-plugin` 带连字符。
        # 与 `Citizen.key_param`(主键的属性名 vs 存储键名)是同一件事的两个位置。
        self.source = source
        if self.item is not None and self.item.name is None:
            self.item.name = "[]"
        if self.shape is not None:
            for key, spec in self.shape.items():
                if spec.name is None:
                    spec.name = key
                if spec.item is not None and spec.item.name in (None, "[]"):
                    spec.item.name = key + "[]"
            unknown = sorted(set(self.shape_required) - set(self.shape))
            if unknown:
                raise ValueError("required 里有未声明的键:%s" % unknown)
        self.doc = doc

    # ── 形状校验(与 JSON Schema 的约束一一对应)────────────────────────────
    def violations(self, value):
        """本字段的形状错误。`Citizen.check()` 调它 —— 写后跑,读不跑。"""
        import re
        out = []
        if value is None:
            _base, optional = _unwrap_optional(self.annotation)
            return out if optional else ["%s 是必填字段" % self.name]
        if self.ref_to is not None:
            if not isinstance(value, self.ref_to):
                return ["%s 必须引用 %s,得到 %r"
                        % (self.name, self.ref_to.__name__, value)]
            for name, expected in self.ref_where.items():
                if getattr(value, name, None) != expected:
                    out.append("%s 引用的 %s.%s 必须是 %r"
                               % (self.name, self.ref_to.__name__, name, expected))
        elif self.annotation is not None and not _matches_type(value, self.annotation):
            return ["%s 必须是 %s,得到 %s"
                    % (self.name, _type_label(self.annotation), type(value).__name__)]
        if self.choices and value not in self.choices:
            out.append("%s 必须是 %s 之一,得到 %r" % (self.name, list(self.choices), value))
        if isinstance(value, str):
            if self.nonempty and not value:
                out.append("%s 不许为空字符串" % self.name)
            if self.minlen is not None and len(value) < self.minlen:
                out.append("%s 至少 %d 字,得到 %d" % (self.name, self.minlen, len(value)))
            if self.maxlen is not None and len(value) > self.maxlen:
                out.append("%s 至多 %d 字,得到 %d" % (self.name, self.maxlen, len(value)))
            if self.pattern and not re.match(self.pattern, value):
                out.append("%s 形状不合 %s:%r" % (self.name, self.pattern, value))
        if isinstance(value, bool):
            pass
        elif isinstance(value, int):
            if self.minimum is not None and value < self.minimum:
                out.append("%s 不得小于 %s,得到 %s" % (self.name, self.minimum, value))
            if self.maximum is not None and value > self.maximum:
                out.append("%s 不得大于 %s,得到 %s" % (self.name, self.maximum, value))
        if isinstance(value, list):
            if self.nonempty and not value:
                out.append("%s 不许为空数组" % self.name)
            if self.maxitems is not None and len(value) > self.maxitems:
                out.append("%s 至多 %d 项,得到 %d" % (self.name, self.maxitems, len(value)))
            if self.uniqueitems:
                seen, duplicated = [], []
                for element in value:
                    (duplicated if element in seen else seen).append(element)
                if duplicated:
                    out.append("%s 不许重复:%r" % (self.name, duplicated))
            if self.item is not None:
                for element in value:
                    # 不再加前缀 —— `item.name` 已经是 `<字段>[]`,
                    # 再套一层会印成 `tags[]: tags[] 形状不合…`。
                    out.extend(self.item.violations(element))
        if isinstance(value, dict) and self.shape is not None:
            unknown = sorted(set(value) - set(self.shape))
            if unknown:
                out.append("%s 有未声明的键:%s" % (self.name, unknown))
            for key in self.shape_required:
                if key not in value:
                    out.append("%s 缺必填键:%s" % (self.name, key))
            for key, spec in self.shape.items():
                if key in value:
                    out.extend("%s.%s" % (self.name, e)
                               for e in spec.violations(value[key]))
        return out

    # ── 写权 ─────────────────────────────────────────────────────────────────
    @property
    def write_locked(self):
        """`@write` **不为它生成参数**的三种字段,合成一个判据。

        三者反射后果相同(参数不存在),但写路径不同 ——
        `founder_only` / `transition_only` 保留既有值,`server_managed` 由系统填。
        **判据只有一个,别在各处分别查三个 flag。**
        """
        return self.founder_only or self.transition_only or self.server_managed

    # ── 默认值 ───────────────────────────────────────────────────────────────
    @property
    def has_default(self):
        return self.default is not MISSING or self.factory is not None

    def get_default(self):
        """取默认值。可变默认(list/dict)每次深拷贝 —— 共享可变默认是经典 bug。"""
        if self.factory is not None:
            return self.factory()
        if self.default is MISSING:
            return MISSING
        if isinstance(self.default, (list, dict, set)):
            import copy
            return copy.deepcopy(self.default)
        return self.default

    # ── 落盘前的形状收敛 ─────────────────────────────────────────────────────
    def coerce(self, value):
        """把一个外部给进来的值收敛成落盘形状。**只做形状,不做判断。**"""
        if value is None:
            return None
        if self.ref_to is not None:
            # 引用字段落盘存 key 字符串;传进来的可能已经是对象
            return getattr(value, value.__class__.__key__, value) \
                if hasattr(value, "__key__") else value
        if self.truncate_at and isinstance(value, str):
            value = value[:self.truncate_at]
        if isinstance(value, (list, tuple)):
            return list(value)
        return value

    def __repr__(self):                                          # pragma: no cover
        bits = [self.name or "?"]
        for flag in ("founder_only", "transition_only", "server_managed"):
            if getattr(self, flag):
                bits.append(flag)
        if self.maxlen:
            bits.append("maxlen=%s" % self.maxlen)
        return "<Field %s>" % " ".join(bits)


# ── 构造器(声明里写的就是这几个)────────────────────────────────────────────

def field(default=MISSING, **kw):
    """普通字段。直接写字面量当默认值时不必用它 —— `standard: str = "TODO"` 即可。"""
    return Field(default, **kw)


def founder_only(default=MISSING, **kw):
    """**任何工具都改不了的字段**,只有创始人手改声明文件。

    两类东西属于这里(判据:**它是控制器,不是数据**):
      · 指标的分母(`area.budget`)—— Goodhart:被考核者不能改自己的分母
      · 生命周期判断(`goal.status` `area.status`)—— 完成/放弃是人的判断
      · 单向门(`project.exposure`)—— 已出境收不回

    反射后果:`@write` 方法**不为它生成参数**;写入时既有值原样保留、新建落默认。
    """
    kw["founder_only"] = True
    return Field(default, **kw)


def transition_only(default=MISSING, **kw):
    """**只能经 `@transition` 改**的字段 —— 典型是状态机的 `status`。

    与 `founder_only` 的区别(A1a 摸排发现,goal 打样期没暴露):

        founder_only     工具【完全】不能设,只有创始人手改声明文件(goal.status)
        transition_only  工具【能】设,但只能经某条状态迁移设(workitem.status)

    一个修饰表达不了这两件事。反射后果与 `founder_only` 相同(`@write` 不生成参数),
    但 `@transition` **可以**写它;`@write` 的合并逻辑照样保留既有值。
    """
    kw["transition_only"] = True
    return Field(default, **kw)


def server_managed(default=MISSING, **kw):
    """**系统填、谁都不该给**的字段:服务端时钟、CAS 计数器、初值恒定的标记。

    实例:`workitem.ledger[].at`(服务端时钟 —— 让调用方给等于让它改历史顺序)·
    `acked`(恒从 False 起,一条判定不能自称"人已经看过了")· `revision`(CAS 计数器)。

    与 `founder_only` 语义不同:那个是「**人**手改」,这个是「**系统**填,人也不该改」。
    反射后果同样是不生成参数;写路径由基座/操作填,不是保留旧值。
    """
    kw["server_managed"] = True
    return Field(default, **kw)


def maxlen(n, default=MISSING, **kw):
    """字符串上限。超限由校验拒绝,不改写用户内容。"""
    kw["maxlen"] = n
    return Field(default, **kw)


def truncate(n, default=MISSING, **kw):
    """明确允许截断的字符串字段;约束和转换在声明上可区分。"""
    kw["maxlen"] = n
    kw["truncate_at"] = n
    return Field(default, **kw)


def item(**kw):
    """数组元素的形状。`objects: list[str] = nonempty(item=item(pattern=...))`。"""
    return Field(**kw)


def nonempty(default=MISSING, **kw):
    """不许空(空串 / 空数组)。schema 带 `minLength`/`minItems`。"""
    kw["nonempty"] = True
    return Field(default, **kw)


# ── 派生属性与不变量 ─────────────────────────────────────────────────────────

def derived(fn):
    """派生属性:**不存储、不进写面**,由其它事实算出来。

    典型是反向引用(`Area.goals` = 挂在本域下的目标)—— 存起来就会漂,算出来不会。
    """
    fn.__derived__ = True
    return property(fn)


def invariant(fn=None, *, scope="instance"):
    """不变量。`scope="instance"` 检一条;`scope="all"` 检整张表(签名收全量列表)。

    ⚠️ **读不跑不变量。** `all()` / `get()` 只加载与解引用;`check()` 只在**写后**
    与 `<x>-ops/` 里跑。理由:创始人手改坏一个字段,今天只是 validator 报红;
    若读也跑不变量,整个读面会全炸 —— 那比问题本身更坏。
    """
    def wrap(f):
        f.__invariant__ = scope
        return staticmethod(f) if scope == "all" else f
    return wrap(fn) if fn is not None else wrap
