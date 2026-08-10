"""Architecture 的**数据接口**(ADR 0103 · A-4)—— 轴与开放词汇表。

## 这个公民与前四个都不同:**它零 mutation**

`architecture/domain.yaml` 那句「它是**只读模型**,没有 mutations」是硬约束不是现状:
一个能写的全景模型会立刻变成真相源,那就是母域(本仓已犯过三次)。
所以这里只有 `Citizen` 的**读**那一半 —— 没有 `@write`,manager 只有 `@read`/`@compile`。

对等性证明按风险缩放:**0 mutation 只要 #1/#3**,证明 #2(落盘字节)没有对象。

## 三个类,两份声明源

    Axis      ← core/axes.yaml       六根功能轴 + 两类边(citizen→axis · module→axis)
    NodeKind  ← core/vocabulary.yaml 节点类型的开放词汇
    EdgeRel   ← 同上                 边类型的开放词汇

`vocabulary.yaml` **一个文件两个列表** —— 它们互为 sibling。原来 `YamlList` 的容器
契约写死了 `{version, <一个列表>}`,这次让它可声明(`version_key=` / `siblings=`)。

## `from` / `to` 是 Python 关键字 —— 但那不是障碍

`edge_rels[]` 的条目带 `from`/`to` 两个键,做不了字段名。**做得了 `shape` 的键** ——
`shape` 是 dict 不是类属性(lane-b 019 §2 提醒的那个坑,实测不存在,见交接槽 020)。

## 三个类都 `addressable=False`

全系统没有一处写 `axis://declaration` —— 它们是**词汇表条目**,不是可被指到的实例。
声明成可寻址会让 manifest 的 `refs.schemes` 多出三个谁都解析不了的 scheme,
而 `selftest_ref_schemes` 那道「一个 scheme 要么五处都在,要么哪儿都不在」正防这个。

## 出生控制:这里**只声明轴与它的两类边**,别的一律推

`axes.yaml` 的头注释是硬纪律:往这里抄任何一个节点的事实,就是让 architecture
变成母域。所以 `Axis.citizens` / `Axis.modules` 是**边**不是节点事实 ——
它们说"谁归哪根轴",不说"那个公民是什么"。

依赖面:stdlib + PyYAML。
"""
from domain import Citizen, YamlList, field, invariant, item, nonempty

_ID = r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$"
_MODULE_PATH = r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,127}$"

_AXES = YamlList("architecture/core/axes.yaml", "axes", key="id",
                 version_key="schema_version", siblings=("card_domain_axis",),
                 env="OC_ARCHITECTURE_AXES")
_VOCAB = "architecture/core/vocabulary.yaml"


class Axis(Citizen,
           store=_AXES, key="id", addressable=False,
           key_field=field(nonempty=True, pattern=_ID)):
    """一根功能轴 —— 系统按职责切出来的一块。

    **顺序承重**:`ordinal` 是六根轴的展示序,而 `map()` 的输出按它排。
    """

    ordinal: int = field(minimum=1, maximum=99)
    name: str = nonempty(maxlen=40)
    name_en: str = nonempty(maxlen=60)
    question: str = nonempty(maxlen=200)
    canon: str = field(pattern=_ID)
    # ── 两类边(不是节点事实)──────────────────────────────────────────────
    citizens: list | None = field(maxitems=32, uniqueitems=True,
                                  item=item(pattern=_ID, annotation=str))
    modules: list | None = field(maxitems=64, item=item(
        annotation=dict,
        shape={"path": field(pattern=_MODULE_PATH, annotation=str),
               "role": field(pattern=_ID, annotation=str),
               "note": field(maxlen=800, annotation=str | None)},
        required=("path", "role")))
    note: str | None = field(maxlen=800)

    @invariant(scope="all")
    def ordinals_are_a_dense_sequence(items):
        """`ordinal` 必须是 1..N 的**稠密**序列,不许跳号也不许重复。

        它是展示序,跳号意味着"有一根轴被删了但没人重排" —— 而那正是
        「六根轴」这个说法会悄悄变成五根的方式。
        """
        got = sorted(item.ordinal for item in items)
        assert got == list(range(1, len(items) + 1)), "ordinal 必须是 1..%d,得到 %s" % (
            len(items), got)


class NodeKind(Citizen,
               store=YamlList(_VOCAB, "node_kinds", key="id",
                              version_key="schema_version", siblings=("edge_rels",),
                              env="OC_ARCHITECTURE_VOCAB"),
               key="id", addressable=False,
               key_field=field(nonempty=True, pattern=_ID)):
    """一类节点。**开放词汇表**:加一类东西 = 加一行,不改 schema。

    `self_declared` 只对 `axis` 为真 —— 它是唯一允许没有外部 `source` 的 kind
    (轴就住在 `axes.yaml` 里)。其余每一类都必须说清"事实从哪来"。
    """

    what: str = nonempty(maxlen=200)
    source: str | None = field(maxlen=200)
    example: str = nonempty(maxlen=120)
    self_declared: bool | None = field()

    @invariant()
    def non_self_declared_needs_a_source(self):
        """不是自声明的 kind **必须**说清事实从哪来 —— 这就是出生控制那条纪律。"""
        assert self.self_declared or self.source, \
            "%s 不是自声明的,必须给 source(事实从哪来)" % self.key


class EdgeRel(Citizen,
              store=YamlList(_VOCAB, "edge_rels", key="id",
                             version_key="schema_version", siblings=("node_kinds",),
                             env="OC_ARCHITECTURE_VOCAB"),
              key="id", addressable=False,
              key_field=field(nonempty=True, pattern=_ID)):
    """一类边。`from`/`to` 是端点的 node kind。

    ⚠️ `from` / `to` 是 Python 关键字,做不了**属性名** —— 用 `source=` 把属性名与
    存储键名分开(`from_` ← `from`)。落盘形状不变。
    """

    what: str = nonempty(maxlen=200)
    from_: list = nonempty(source="from", maxitems=16, uniqueitems=True,
                           item=item(pattern=_ID, annotation=str))
    to: list = nonempty(maxitems=16, uniqueitems=True,
                        item=item(pattern=_ID, annotation=str))
    # 这两个是**布尔标记**不是描述串 —— 一条边要么是声明出来的、要么是推出来的。
    declared: bool | None = field()
    derived: bool | None = field()

    @invariant()
    def endpoints_are_declared_kinds(self):
        """两端的每一个都必须是登记过的 node kind。

        **用了没登记即红** —— 那是开放词汇表的全部意义:加一类东西的代价是加一行,
        但**不许不加**。反过来登记了没用只是 warning(允许先声明后填)。
        """
        known = set(NodeKind.keys())
        for side, values in (("from", self.from_), ("to", self.to)):
            for value in values or ():
                assert value in known, "%s 的 %s 端 %r 不在 node_kinds 里" % (
                    self.key, side, value)

    @invariant()
    def declared_or_derived(self):
        """一条边要么是**声明**出来的,要么是**推**出来的,**必须恰好是其中一种**。

        两个都真 = 同一条边有两个来源,那正是"同一个轴两个真相"(协议 §2.1)。
        两个都假 = 这条边从哪来没人说得清。
        """
        assert bool(self.declared) != bool(self.derived), \
            "%s 必须恰好是 declared 或 derived 之一(现在 declared=%r derived=%r)" % (
                self.key, self.declared, self.derived)


__all__ = ["Axis", "NodeKind", "EdgeRel"]
