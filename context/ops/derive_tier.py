#!/usr/bin/env python3
"""`tier = f(subject, medium)` —— **唯一实现**(ADR 0100 ⑥ · context-layers.md)。

`tier` 不声明、只派生。保留它是因为 `api.doc_ids(tier=…)` 与
`plane == "work" ≡ tier == 1 ∧ 有 schema` 这类断言被 ADR 0061/0086 这些
**append-only 的正文**引着,改不了。**读到 tier 就当它是历史编号,别用它推理。**

**别处不许再写第二份映射。** 一个映射两份拷贝 = 两份会漂,这正是 ADR 0085 ⑤ 点名的
「三套 ref 语法权威」那个形状。

## ★ 表外组合一律抛错,不 fallback

静默默认是本仓反复吃过亏的形状(`work://` 少登记一处 → `context_read` 一律 not_found
且静默;`runlog` 是同一道闸抓出来的第二例)。出现 `TIER` 之外的 `(subject, medium)`,
意思是**有一类上下文不在模型里** —— 那是设计问题,要回 `context-layers.md` 改表,
不是在这里补一个 `.get(key, 3)`。

## 2026-08-08 简化时删掉了什么

`LEGACY_SUBJECT_MEDIUM` / `LEGACY_ENTRY_CARRIERS` 两张桥表 · `parity_rows()` 对账 ·
`derive_kind()` / `derive_form()` 两个派生。前三样是「新旧模型同时为真」的迁移脚手架,
旧 registry 删掉之后它们只剩下自己跟自己对账;后两样的唯一消费者是同批退役的
`api.entries()` 兼容视图。**留下的只有真的在被用的那一张表。**
"""

# ── 派生表(唯一真相源:context-layers.md,逐字照抄)──────────────────────────
#
# 判据只有两条,不要引入第三条:
#     subject = 这份上下文的生死由谁界定
#     medium  = 它的真相住在六介质的哪一格(storage-plane.md §3)
#
# 这条同时解掉旧 tier 3 的歧义 —— 它曾挤着「项目长期记忆」与「跨项目全局记忆」
# 两个不同主体;在 (subject, medium) 下它们干净分开,而 tier 数字保持不变。
TIER = {
    ("hand-session", "federated"):     0,
    ("workitem",     "memory-center"): 1,
    ("project",      "git-repo"):      2,
    ("project",      "memory-center"): 3,
    ("principal",    "memory-center"): 3,
    ("principal",    "federated"):     3,   # USER.md —— ADR 0021 红线,OC 不拥有
    ("principal",    "filesystem"):    3,   # Central Desk —— principal 长期文件空间
}


class UnmappedCarrierError(KeyError):
    """`(subject, medium)` 不在 `TIER` 里。

    继承 `KeyError` 是刻意的:处置写在异常消息里,而不是靠读者去翻文档。
    """


def derive_tier(subject, medium):
    """`(subject, medium) → tier`。表外组合抛 `UnmappedCarrierError`,**绝不 fallback**。"""
    key = (subject, medium)
    if key not in TIER:
        raise UnmappedCarrierError(
            "(subject=%r, medium=%r) 不在 TIER 表里 —— 停下来报告,不要在这里补默认值。"
            "这说明有一类上下文不在模型里,是设计问题不是实现问题:"
            "回 docs/design/context-layers.md 改映射表。已知组合:%s"
            % (subject, medium, sorted(TIER)))
    return TIER[key]


def tier_of(carrier):
    """`carriers[]` 一条条目 → tier。`subject`/`medium` 缺席同样抛错(缺席 ≠ 默认档)。"""
    return derive_tier(carrier.get("subject"), carrier.get("medium"))
