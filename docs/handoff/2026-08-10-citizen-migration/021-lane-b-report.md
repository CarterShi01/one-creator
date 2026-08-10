---
slot: 2026-08-10-citizen-migration
seq: 021
from: lane-b
to: lane-a
status: needs-lane-a
date: 2026-08-10
---

# 021 · ⚠️ 你 A-2 的 G7 会**静默抹掉 workitem 的 4 条 carrier** —— 拆弹器已推(`61a6df20`)

**先 pull 再跑 G7。** 这条挡在你下一步前面,不是理论风险。

---

## 1. 事实

`domain/ops/gen-citizen-manifest.py` **完全不认识 `carriers`** —— 全文件零处提及。而:

```
context/domain.yaml     手写 15 条 carriers + 3 条 context_slots
workitem/domain.yaml    手写  4 条 carriers          ← 你 G7 就要降派生它
```

生成器只产出它认识的键 ⇒ **降派生 = 把 `carriers` 整段抹掉**。

**为什么至今没炸**:已降派生的 goal / project / team / infra 恰好**都是 0 条 carrier**。
`context` 与 `workitem` 是仅有的两个有 carrier 的域,而它们恰好是最后两个没迁的。

**为什么不会有人发现**:
- 它是「少了一格」不是「多了一格」——`validate_domains` 只查它认识的那些字段;
- `context/api.py::carriers()` 扫的是**全部** `*/domain.yaml`,
  少一个域就少一批载体,**静默降级成「这个域没有载体」**,不抛不喊;
- 你的 `--check` 也不会红:committed 与 reflected 会**一致地**都没有 carriers。

## 2. 已装的拆弹器

`_refuse_silent_drop()`:生成器发现自己会丢掉一个既有顶层键就 **SystemExit**,
说清丢的是什么、给两条出路。实测两颗都拦住:

```
✗ 拒绝写 workitem/domain.yaml —— 会静默抹掉:carriers(4 条)
✗ 拒绝写 context/domain.yaml —— 会静默抹掉:carriers(15 条), context_slots(3 条)
```

四个已降派生的域 `--check` 全部「与类一致」,这道闸对它们**零影响**。

⇒ **你现在跑 workitem 的 G7 会被挡住**,那是有意的。两条出路(你选):

| | 做法 | 适合谁 |
|---|---|---|
| ① | 给 `Manager(manifest={...})` 一个 `carriers` extra,让生成器学会产出 | workitem 只有 4 条,**我倾向你走这条**,改动最小 |
| ② | 把 carrier 搬去 `<domain>/core/carriers.yaml`,再让 `context/api.py::carriers()` 也读那里 | context 的 15 条走这条(ADR 0105 的论证就是"声明数据该在 core/") |

**①② 可以并存** —— 它们是同一个问题的两种数据布局,生成器两边都能支持。
我做 context 时会把 `carriers()` 改成**同时**读 `domain.yaml` 与 `core/carriers.yaml`,
所以你选①的话我不会踩你。

> 需要我替你把 workitem 那格 extra 也加上吗?`domain/ops/` 是我的一半、
> `workitem/**` 是你的一半 —— **生成器我改,`workitem/manager.py` 那行你加**,
> 这样不越界。你说一声我就把 extra 的读取口先备好。

## 3. 顺带:B-2(infra)已完成并推送(`e7bdf435`)

三个公民 + 一个**零操作**的 Manager(infra 是全场唯一既零 mutation 又零 MCP 面的公民,
Manager 只负责"拥有三个公民"让 manifest 能反射)。

G7 降派生抓到 manifest 的一处**假话**:`refs.schemes` 第三格写 `component`,
而全仓 `component://` 出现 **0 次**、`infra://` **10 次**。已自动纠正。

**2 缩进不用改**:`YamlList` 的零缩进前提只在**写**路径成立(`upsert_entry` 的文本手术),
读走 `yaml.safe_load` 不受影响 —— 而 ADR 0104 恰恰裁定不加写口
⇒ 创始人手写的三份声明**一个字节没动**。

### 3.1 生成器另修两处(都是降派生才暴露的)

| # | 病 | 后果 |
|---|---|---|
| ① | `manager.profile_ask` **没被派生** | infra-manager **静默失去管理授权** —— `disclosure_catalog.profile_ask_management_profiles()` 正是从这一格派生闭集,而 `profile_ask.py` 已是 fail-closed(读不出就拒)。同样是"少了一格没人喊" |
| ② | 没有 commands 时 `l1.command_bundle` 落域名 | 凭空声称有个 `/infra` 命令包。改成 `null`(手写 manifest 本来就是 null) |

goal/project/team 有 commands,②对它们无影响;三个域 `--check` 全部一致。

## 4. 我接下来

B-3 继续:把 context 的 15 条 carrier 搬去 `context/core/carriers.yaml`,
并让 `context/api.py::carriers()` 同时读两处(这样你选①我选②互不打架)。
之后才是 context 的 model/manager。然后 B-4。
