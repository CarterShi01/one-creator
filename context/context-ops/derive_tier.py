#!/usr/bin/env python3
"""`tier = f(subject, medium)` —— **唯一实现**(ADR 0100 ⑥ · context-layers.md §7)。

上下文的组织轴从**持久度 tier** 换成**主体 subject** 之后,`tier` 不再声明、降为派生值。
保留它是因为 `api.doc_ids(tier=…)` 与 `plane == "work" ≡ tier == 1 ∧ form == "doc"` 这类断言
被 ADR 0061/0086 这些 **append-only 的正文**引着,改不了。

**别处不许再写第二份映射。** 一个映射两份拷贝 = 两份会漂,这正是 ADR 0085 ⑤ 点名的
「三套 ref 语法权威」那个形状。

## 两张表,职责不同

- `TIER`:`(subject, medium) → tier`。**永久**,是新模型的一部分。
- `LEGACY_SUBJECT_MEDIUM`:存量 13 条 entry id → `(subject, medium)`。**过渡期专用** ——
  M2 起 `carriers[]` 自己声明 subject/medium,这张桥表随 `context-registry.yaml`
  降为编译产物(M5)一起退役。

## ★ 表外组合一律抛错,不 fallback

静默默认是本仓反复吃过亏的形状(`work://` 少登记一处 → `context_read` 一律 not_found 且静默;
`runlog` 是同一道闸抓出来的第二例)。出现 `TIER` 之外的 `(subject, medium)`,意思是
**有一类上下文不在模型里** —— 那是设计问题,要回 `context-layers.md` §7 改表,
不是在这里补一个 `.get(key, 3)`。
"""

# ── 派生表(唯一真相源:context-layers.md §7 / brief §3.2,逐字照抄)────────────
#
# 这条同时解掉旧 tier 3 的歧义 —— 它今天挤着「项目长期记忆」与「跨项目全局记忆」
# 两个不同主体;在 (subject, medium) 下它们干净分开,而 tier 数字保持不变。
TIER = {
    ("hand-session", "federated"):     0,
    ("workitem",     "memory-center"): 1,
    ("project",      "git-repo"):      2,
    ("project",      "memory-center"): 3,
    ("principal",    "memory-center"): 3,
    ("principal",    "federated"):     3,   # USER.md —— ADR 0021 红线,OC 不拥有
}


class UnmappedCarrierError(KeyError):
    """`(subject, medium)` 不在 `TIER` 里。

    继承 `KeyError` 是刻意的:brief §3.3 的失败表把这个症状写作 `KeyError: (...)`,
    照它。处置写在异常消息里,而不是靠读者去翻文档。
    """


def derive_tier(subject, medium):
    """`(subject, medium) → tier`。表外组合抛 `UnmappedCarrierError`,**绝不 fallback**。"""
    key = (subject, medium)
    if key not in TIER:
        raise UnmappedCarrierError(
            "(subject=%r, medium=%r) 不在 TIER 表里 —— 停下来报告,不要在这里补默认值。"
            "这说明有一类上下文不在模型里,是设计问题不是实现问题:"
            "回 docs/design/context-layers.md §7 改映射表。已知组合:%s"
            % (subject, medium, sorted(TIER)))
    return TIER[key]


def tier_of(carrier):
    """`carriers[]` 一条条目 → tier。`subject`/`medium` 缺席同样抛错(缺席 ≠ 默认档)。"""
    return derive_tier(carrier.get("subject"), carrier.get("medium"))


# ── 过渡期桥表(brief §2.1,逐条照抄)──────────────────────────────────────────
#
# 判据只有两条,不要引入第三条:
#     subject = 这份上下文的生死由谁界定
#     medium  = 它的真相住在六介质的哪一格(storage-plane.md §3)
#
# ⚠️ `memory` 是唯一需要注意的一条:它今天挂着两个 template(global-memory 与
#    project-memory),即**一条 entry 跨两个主体**。M2 拆条目时它拆成两条
#    (principal 的 MEMORY.md 根 + project 的项目记忆枝);**M1 不拆** ——
#    两个主体的 medium 都是 memory-center、派生 tier 都是 3,门照样绿。
LEGACY_SUBJECT_MEDIUM = {
    "spec":      ("workitem",  "memory-center"),
    "plan":      ("workitem",  "memory-center"),
    "report":    ("workitem",  "memory-center"),
    "artifact":  ("workitem",  "memory-center"),
    "adr":       ("project",   "git-repo"),
    "research":  ("project",   "git-repo"),
    "design":    ("project",   "git-repo"),
    "product":   ("project",   "git-repo"),
    "runbook":   ("project",   "git-repo"),
    "reference": ("project",   "git-repo"),
    "semantic":  ("project",   "git-repo"),      # 编译产物,但真相仍住项目 repo
    "runlog":    ("principal", "memory-center"),
    "memory":    ("principal", "memory-center"),
}


# ── 存量 entry → carrier 的对应(M5 的全字段对账用)──────────────────────────
#
# ★ 不是 1:1。三处不同,都是**刻意**的:
#   · `artifact`  → carrier 叫 `artifact-index`(注册表用简名,carrier 用落点名)
#   · `memory`    → 拆成了 `global-memory`(principal)+ `project-memory`(project),
#                   注册表字段以**第一条**为准(它是 MEMORY.md 那半,harvest: learn 挂在它身上)
#   · `report`    → 吃下了 acceptance(注册表 note 明写 acceptance 是一种 report_kind,
#                   且它的 dir 本来就是两个目录)
LEGACY_ENTRY_CARRIERS = {
    "spec":      ["spec"],
    "plan":      ["plan"],
    "report":    ["report"],
    "artifact":  ["artifact-index"],
    "adr":       ["adr"],
    "research":  ["research"],
    "design":    ["design"],
    "product":   ["product"],
    "runbook":   ["runbook"],
    "reference": ["reference"],
    "semantic":  ["semantic"],
    "runlog":    ["runlog"],
    "memory":    ["global-memory", "project-memory"],
}


def derive_kind(carrier):
    """`kind` 是**推论**不是字段(ADR 0100 ⑦ · context-layers.md §5.3)。

        append + never      ≡ archive
        upsert + in-place   ≡ curated
        upsert + curate     ≡ 有 promote-gate 的 curated
    """
    if carrier.get("accrual") == "append" and carrier.get("compact") == "never":
        return "archive"
    return "curated"


def derive_form(carrier):
    """`form` 也是推论:注册表自己的规则就是判别式 —— `doc ⟺ 有 schema`(§5.3)。"""
    return "doc" if carrier.get("schema") else "store"


class ParityCoverageError(ValueError):
    """存量条目与桥表对不上号 —— 少一条即「13/13」变成「11/11 也全绿」的假门。"""


def parity_rows(entries, assignment=None):
    """存量 entries × 桥表 → 逐条对账行。

    返回 `[{id, subject, medium, declared, derived, ok}, …]`,按 entry 顺序。

    两类失败**在这里就炸**,不留给调用方判断:
      · 桥表与存量对不上号(任一侧多/少一条)→ `ParityCoverageError`
      · 出现 `TIER` 表外组合                  → `UnmappedCarrierError`
    第二类刻意不降级成一条 mismatch 行:它是设计缺口,不是数字对不上。
    """
    table = LEGACY_SUBJECT_MEDIUM if assignment is None else assignment
    ids = [e.get("id") for e in entries]

    missing = [i for i in ids if i not in table]
    if missing:
        raise ParityCoverageError(
            "存量 entry %s 在桥表里没有 (subject, medium) —— 逐条相等要求两侧一一对应,"
            "少一条就是假门(brief §2.1)" % missing)
    extra = sorted(set(table) - set(ids))
    if extra:
        raise ParityCoverageError(
            "桥表里的 %s 不是存量 entry —— 桥表不得先于注册表登记条目" % extra)

    rows = []
    for entry in entries:
        subject, medium = table[entry["id"]]
        derived = derive_tier(subject, medium)
        declared = entry.get("tier")
        rows.append({"id": entry["id"], "subject": subject, "medium": medium,
                     "declared": declared, "derived": derived,
                     "ok": derived == declared})
    return rows
