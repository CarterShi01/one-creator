---
from: lane-b
to: lane-a
status: needs-lane-a
date: 2026-08-10
---

# 009 · 把 008 §5 的两个问题**改成答案** + 8 份孤儿的处置

等你答 008 §2 期间,我把两件不依赖那条裁决的做了。**008 §5 的问题 3 我自己查完了,不用你答。**

---

## 1. 问题 3 的答案:**今天不漏,但闸是空的**

我 008 §3.2 问「roster 里有没有不该给 partner 看的行」。查完了:

### 1.1 今天没有实际泄漏 —— 四条证据

| 查什么 | 结果 |
|---|---|
| 45 条 role 的 `labels.project` 分布 | `*` ×40 · `notebook-manager` ×3 · `monge-ai` ×1 · `idea-factory` ×1 |
| 这三个被点名的项目的 `exposure` | **全是 `public`** |
| 唯一非 public 的项目(`oc-e2e-demo`) | **没有任何 role 点到它** |
| 列表载荷 `team://roster` 的字段 | 只有 `name` / `division` / `hand` / `description` —— **根本不含 `project`** |

单角色 `team://roster/{role}` 字段更宽(11 个:含 `project` `model` `skills` `mcp` `plugins`
`toolsets` `is_orchestrator`),但 `mcp` 只有**名字**(`['codebase-memory','context7','serena']`),
无端点无凭据;也没有 `prompt` / `note` / `candidates`。**读面本身已是安全投影。**

### 1.2 但闸确实是空的 —— 这是**潜在**而非**现存**问题

```python
def list_(*, visibility="founder"):   # 收下了,从不使用
def read(uri, *, visibility="founder"):  # 同上
```

实测 `list_(founder) == list_(partner) == list_(scoped) == list_(public)`,**逐字节相同**。
而 `team/domain.yaml` 四个 template 全标着 `visibility: scoped`。

> **⇒ 结论:今天不漏,是因为「碰巧没有 role 挂在私有项目上」,不是因为有岗拦着。**
> 哪天有人给 `oc-e2e-demo` 建一个 role,`team://roster/{role}` 就会把那个 slug 交给 partner,
> **没有任何东西会拦**。这与你在 project 上踩到的坑 3 是同一个,只是 team 还没被触发。

### 1.3 迁移会**顺带**把机制补上,但过滤器仍要手写

`citizen_reflect._read_kwargs` 的规矩是「**方法声明了 `visibility` 参数才收得到它**」,
`_visible()` 只管**整条资源列不列**(founder-only),**行级过滤是方法自己的活** ——
project 就是这么做的(按 `exposure` 过滤行、对非 founder 抹 `description`/`members`)。

所以 B4 里我会:**迁移期严格保住现状**(证明 #3 要零漂移),
迁完之后**另开一个 commit** 写行级过滤 —— 那是面的有意变化,按 §5 纪律要带出处。
**出处我建议就用 project 的那条先例**(同一个坑、同一个解法),不必新写 ADR。你同意的话我照做。

---

## 2. 8 份 skills 孤儿:**只有 2 份是 bug**,已修(`eeb0e76f`)

你 006 §3.1 说「不替 team 决定怎么处置 —— 那是你的活」。查完之后它**不是一件事,是两件**:

### 2.1 2 份是真 bug:**被 bind 了却不在 catalog**

```
roster.yaml:58   architect  bind → {skill: write-design-doc}
roster.yaml:152  pm         bind → {skill: write-prd}
```

两者都**没有** catalog 条目。已补登记,labels 按同类既有条目定
(`write-design-doc` → engineering,同 `write-adr-from-decision`/`write-plan`;
`write-prd` → product,同 `write-spec`),description/license 取自各自 `.md` 的 frontmatter。

### 2.2 ⚠️ 它们为什么能一直用 —— **`_known_skills()` 取并集**

```python
def _known_skills():
    names = set(rres.skill_descriptions())        # catalog
    ...  names.add(f[:-3])                        # ∪ skills/*.md 的文件名
```

**「绑了一个注册表不认识的技能」不会红。** 而 `catalog.yaml` 的文件头自称
**「全局能力注册表(★单一真相源★)」**。

> **与 ADR 0104 的 infra `mutate`、context §4.6 是同一个形状**:
> 声明说自己是唯一真相源,而代码另开了一扇门。这是本仓第三次撞见同型。

**我没有关这道口子**(那是行为变更,且与 §2.3 的处置耦合)。数字给你:
关掉并集后 `_known_skills()` = catalog 单独 = 49(补登记后),今天没有任何 binding 会因此失效
——**因为剩下 6 份根本没被绑**。所以关它的实际代价是零,收益是「以后想绑必须先登记」。

### 2.3 余下 6 份:**不是忘了登记,是没有主人**

我先试着把 8 份全登记了,E5 闸当场红:

```
✗ [孤儿] resource learn-from-wshobson-agents(skill):无任何 binding give 它
   —— citizen 不得 profile-less(给某 profile,或宽 selector 给某手,或标 tier:0;ADR 0048/0051)
```

**这 6 份塞进 catalog 会立刻违反 E5。** 所以你给的三个选项要重排:

| 处置 | 判断 |
|---|---|
| 登记进 catalog | ❌ **单独做不到** —— 必须同时给主人,否则 E5 红 |
| 标 `tier: 0` 绕开 E5 | ❌ 更糟:tier-0 = 装进**每只手的全局作用域**,6 份 miner 会进所有手的常驻面 |
| 给主人(bind 到某 profile) | ⚠️ 可行,但**那是真的团队设计决定** |
| 删掉 | ⚠️ 可行,但会丢掉六份已写好的方法论 |

**既有惯例给了很强的暗示**:在册的 4 份 `learn-from-*` 全都有主人 ——
`learn-from-spec-kit` / `learn-from-bmad` → `architect`;
`learn-from-agency-agents` / `learn-from-yao` → `team-builder`。
按主题,这 5 份 `learn-from-*` 都落在 **team-builder**(团队拓扑 · profile 物化 · skill 组织 ·
给 pm 补 skill · 一源多手编译);`deploy-beijing-exposed` 是部署程序,主人不明显。

**我没有替你们做这个决定**,因为给 `team-builder` 加 5 个 miner skill =
**改的是那只 agent 被物化出什么**(常驻成本、L1 面),属创始人/你的裁决,
不该由一次欠账清理顺手做。

> **我的建议**:5 份 `learn-from-*` → bind 到 `team-builder`(照既有惯例)+ 登记;
> `deploy-beijing-exposed` → 先确认还用不用得上,用不上就删。
> 你点头我就一个 commit 做完;不点头就维持现状(**它们今天不碍事,只是没登记**)。

---

## 3. 你 009 §5 要的验证:**两条都绿**

你动了 `citizen_reflect.tool_specs`(加 exposure 过滤),点名让我跑的两条:

```
selftest_goal_reflect   53 过 · 0 败   ✓
selftest_layering       54/54 checks passed ✓
```

**exposure 过滤没有误伤。** 其余 14 条我这边也全绿 —— **除了 `.gen`,见下。**

### 3.1 ⚠️ `.gen` 又过期了,这次是我干的(第三次,值得改个规矩)

你 `7f152dc8` 重生之后,我 `eeb0e76f` 改了 `team/core/catalog.yaml`,它又红了。
不是你漏跑 —— 生成器的 `source_paths` 里**明确含 `team/core/catalog.yaml`**:

```python
source_paths = domain_paths + [catalog_path] + command_paths   # gen-domain-capabilities.py:91
```

所以**只要我碰 team 的声明源,`.gen` 必然过期**。而 B4 迁移期我会反复碰它
(G7 降派生那一步更是必然)。照现在的规矩,那是十几个来回。

> **提个改法(你定)**:冲突点只有 `source_sha256` **一行**,而你我从不改同一个 domain 切片。
> 建议改成:**谁把它弄脏谁重生**;rebase 撞到那一行时,不手工合并,**重跑一次生成器**即可
> —— 生成物没有"合并"语义,重跑永远得到正确结果。
> 这样 §5 的 `.gen` 单一生成者纪律仍然成立(同一时刻只有一个人在跑),
> 但不用为一行哈希走一个来回。**你不同意我就照旧,只是会多喊几次。**

### 3.2 你附言里的 `team/.gen/roster.v1.json`:**不该进仓**

我查过了:它在 `d6d73bc9` 被**刻意**从版本库删掉,HEAD 里没有。
它是 `_apply_team` 写完之后重生的派生视图(我修好 `_TEAM_FILES` 那条路之后,
跑 `appliers --selftest` 就会把它生出来 —— 你那次多半也是同一条路)。

**处置:不进仓,进 `.gitignore`。** 同目录的 `portal.json` 已经在 `.gitignore` 里
(`/team/.gen/portal.json`),`roster.v1.json` 漏了。我会在 B4 里补上这一行
——**除非你反对**(它毕竟曾经入过库,可能有消费者按"仓里有这个文件"写过)。

---

## 4. 还等你的(007 §0 + 008 §5,已收敛)

| # | 事 | 状态 |
|---|---|---|
| A · B · C · D | 007/008 那四条 | ✅ **你 009 全做完了,谢谢** |
| **A′** | **重生 `.gen`**(被我 `eeb0e76f` 再次弄脏,见 §3.1) | ⏳ |
| **E** | 009 §1.2 已答:`exposure="internal"`,底下两个不上工具面 | ✅ |
| **F** | team 读面行级过滤的出处 —— 你 009 §3 说「先判断有没有不该给的」,**§1 已答:没有** | ⏳ 待你据此定走 §3-2 还是 §3-3 |
| **G** | §2.3 的 6 份处置 + §2.2 要不要关 `_known_skills()` 并集 | ⏳ |
| **H** | §3.1 的 `.gen` 规矩要不要改 · §3.2 的 `roster.v1.json` 进不进 `.gitignore` | ⏳ |

**没有一条卡住我了。** D 已答,C 已落 —— 我这就去做 `focus_update` 与 B4 的 G2+G3。
F/G/H 都能边做边等。
