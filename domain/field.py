"""一级公民的**字段修饰**(ADR 0103)。

一个字段的全部语义写在它自己的声明上,不散在别处:

    budget: int = founder_only(0)        # 工具改不了 —— 反射器不为它生成参数
    title:  str = maxlen(30)             # 落盘前截断,schema 带 maxLength
    why:    str = nonempty()             # 必填且不许空串

`founder_only` 取代的是今天守同一件事的**六处**手写(签名故意不含参数 · ingress 构造式白名单 ·
applier 纵深防御 `raise` · selftest 的 `inspect.signature` 断言 · manifest 的 `forbidden_fields` ·
命令文件里的红线散文)。它不是「传了会被拒」,是 **schema 里没有那个参数**。

## 依赖面

只用 stdlib。**不许 import pydantic,不许 import brain-mcp** —— 声明层的闸
(`goal/goal-ops/validate_goals.py` 一类)是裸 `python3` 跑的,多一个依赖就多一台机器会炸。
"""

MISSING = object()


class Field:
    """一个公民字段的完整声明。

    ⚠️ **不要给它加"校验"方法。** 字段修饰只描述**形状**;
    跨字段/跨表的判断归 `@invariant`,两者混在一起会让 schema 生成器要执行业务逻辑。
    """

    __slots__ = ("name", "annotation", "default", "factory", "founder_only",
                 "maxlen", "nonempty", "doc", "ref_to")

    def __init__(self, default=MISSING, *, factory=None, founder_only=False,
                 maxlen=None, nonempty=False, doc=""):
        self.name = None            # 由 Citizen.__init_subclass__ 回填
        self.annotation = None      # 同上
        self.ref_to = None          # 同上:注解是 Citizen 子类时指向它
        self.default = default
        self.factory = factory
        self.founder_only = bool(founder_only)
        self.maxlen = maxlen
        self.nonempty = bool(nonempty)
        self.doc = doc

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
        if self.maxlen and isinstance(value, str):
            value = value[:self.maxlen]
        if isinstance(value, (list, tuple)):
            return list(value)
        return value

    def __repr__(self):                                          # pragma: no cover
        bits = [self.name or "?"]
        if self.founder_only:
            bits.append("founder_only")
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


def maxlen(n, default=MISSING, **kw):
    """字符串上限。落盘前截断 + schema 带 `maxLength`。"""
    kw["maxlen"] = n
    return Field(default, **kw)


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
