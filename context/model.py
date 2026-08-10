"""Context 域的**数据接口**(ADR 0103 · ADR 0105)。

三个公民,全部是**词表**(登记"世界上有哪些**种**上下文载体/预算槽/收割去向"),
与 `architecture` 同类 —— 这正是 ADR 0105 判定 context 是公民的枢纽:

    Carrier         core/carriers.yaml       的 `carriers[]`          15 条
    ContextSlot     core/context-slots.yaml  的 `context_slots[]`      3 条
    HarvestSpecial  core/vocabulary.yaml     的 `harvest_specials[]`   2 条

## ⚠️ 这三份文件是 2026-08-10 才从 `domain.yaml` 搬进 `core/` 的

搬之前它们住在 ADR 0103 ⑧ 要降为**反射派生物**的那个文件里 —— 任何一次
「顺手降派生」都会把 15 条 carrier 静默抹掉。ADR 0105 §三把它定性为
**独立于「context 是不是公民」的、不能拖的一条**。搬运见 `48a85ae0` / `5c42c715`。

## `Carrier.id` 不是 `carrier://` —— 本域的 scheme 与公民不是 1:1

context 的 `refs.schemes` 是 **6 个读模板的地址空间**
(`repo` · `work` · `memory` · `runlog` · `artifact` · `context`),
而公民是 Carrier / ContextSlot / HarvestSpecial —— **两件事不同**。

goal 那种「公民自己就是 `<scheme>://<key>`」在这里不成立:
没有 `carrier://adr` 这样的地址,carrier 是**被 `reads_via` 指向**的登记项。
所以 scheme 的声明源是 `core/vocabulary.yaml` 的 `ref_schemes`,
由 `ContextManager` 的 `refs_schemes` 显式声明,**不从 `citizen.scheme()` 推**。

## 字段的可选性照实录

`carriers[]` 15 条里**必有** 9 个键(`component`/`exposure`/`subject`/`medium`/
`status`/`role`/`truth_owner`/`reads_via` + `id`),其余 8 个按 carrier 种类出现
(`dir`/`schema`/`template` 只有文档类有;`harvest`/`promote_to` 只有能上浮的有)。
可选字段一律**不给默认值** —— 给了 `Citizen.upsert` 会在缺席时补进去,那是落盘字节变化。
"""
from domain import Citizen, YamlList, field, nonempty

_ID = r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$"


class Carrier(Citizen,
              store=YamlList("context/core/carriers.yaml", "carriers", key="id",
                             env="OC_CONTEXT_CARRIERS"),
              key="id", key_field=field(pattern=_ID)):
    """一**种**上下文载体 —— 文档种类 / 记忆挡位 / 会话记录,不是某一份具体文档。

    `tier` **不在这里** —— 它是 `(subject, medium)` **算出来的**,不是读出来的
    (`context/ops/derive_tier.py`,表外组合直接抛、不 fallback)。
    把它做成字段就会立刻出现「声明的 tier」与「算出的 tier」两份真相。
    """

    # 顺序即落盘序,逐字对齐今天文件里的实际键序。
    component: str = nonempty(minlen=1)
    exposure: str = field(choices=("injected", "documented", "flowed", "none"))
    subject: str = nonempty(minlen=1)
    medium: str = nonempty(minlen=1)
    status: str = nonempty(minlen=1)
    role: str = field(choices=("truth", "projection", "cache"))
    truth_owner: str = nonempty(minlen=1)
    reads_via: list = field()
    evict: str | None = field()
    audience: list | None = field()
    schema: str | None = field()
    dir: list | None = field()
    template: str | None = field()
    harvest: str | None = field()
    promote_to: list | None = field()
    note: str | None = field()

    @classmethod
    def scheme(cls):
        # 见模块 docstring:carrier 没有自己的地址空间,它是被 reads_via 指向的登记项。
        return "context"


class ContextSlot(Citizen,
                  store=YamlList("context/core/context-slots.yaml", "context_slots",
                                 key="id", env="OC_CONTEXT_SLOTS"),
                  key="id", key_field=field(pattern=r"^slot\.[a-z0-9-]+$")):
    """一个**常驻预算槽** —— 「哪些东西每轮都占 context 窗口」的口径。

    量它的是 `team/team-ops/slot_cost.py`;这里只声明槽本身。
    """

    fills_from: list = field()
    filled_by: str = nonempty(minlen=1)
    measure: list | None = field()
    note: str | None = field()

    @classmethod
    def scheme(cls):
        return "context"


class HarvestSpecial(Citizen,
                     store=YamlList("context/core/vocabulary.yaml", "harvest_specials",
                                    key="token", env="OC_CONTEXT_VOCAB"),
                     key="token", key_field=field(pattern=_ID)):
    """一个**收割去向特例** —— 是去向 token 但不是 carrier。

    今天两条:`todo`(docs/TODO.md 的一行,是活台账不是一种上下文,所以没有 tier)·
    `none`(明确不留;它是「没有去向」的名字,不是一个去向)。
    """

    note: str = nonempty(minlen=1)

    @classmethod
    def scheme(cls):
        return "context"
