---
ticket: 2026-08-08-context-layers
seq: 002
side: dev
---

# 上下文分层 M6 + registry 退役 — 002 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(handoff/README §2)。

## 与 001 的关系

[`001-dev-brief.md`](001-dev-brief.md) 是**验收单**(把 M1–M5 在核心机复跑一遍)。
本条是**施工单**:M1–M5 已进 master,接下来的活在你那边。

**次序**:001 的四件先跑完再开 002。理由不是仪式 —— 001 的 B(收割 dry-run)会告诉你
存量 WorkItem 的声明干不干净,而 002 ① 要动的正是同一批数据的邻居。

## 基于哪个 commit

```
one-creator@05bbd773   master —— M1–M5 全部已合;五道 CI 闸 + 23 条红例
```

## 已经做完的,别重做

| 阶段 | 落地件 |
|---|---|
| M1 | `context/core/carrier.schema.json` · `context-ops/derive_tier.py` · `--tier-parity` · `--scheme-registration` |
| M2 | 23 条 `carriers[]` 落进 workitem/context/memory/execution 四份 `domain.yaml` · `--carriers` 九条红例 |
| M3 | `execution/domain.yaml` 的 `context_slots` · `context-ops/slot_cost.py` |
| M4 | `usecases/compact_context.py` + `usecases/promote_context.py` · 孤儿闸接进 `accept()` · resolver 收口到声明源 |
| M5 | `materialize/compile/carriers.py` + `context/.gen/carrier-catalog.yaml` · `--registry-parity` 13/13 |

四条创始人裁决已写进 `docs/design/2-interfaces/context.md`:§5.1(契约字段 ≠ 登记字段)·
§5.2(根按 `(subject, medium)` 数)· §5.3(`kind`/`form` 降为派生)。**改设计回那一章改,别在本单改。**

---

## 你要干的四件,按这个顺序

### ① M6 #1 —— memory 双轨收口(★ 优先级最高)

**为什么最高**:旧模型下它只是「迁移没做完」;新模型下它是
**domain-resource-protocol §2.1 的违反 —— 同一主体两个 truth**。
`memory/domain.yaml` 今天的 `mutations: []` 是**刻意空着**的,文件头注写了原因:
在同一主体还有两套写口时登记,等于把违反固化成声明。

**现状盘点(我在开发机上能看到的那半)**:

| | `memory_tools.py` | `memory_center.py` |
|---|---|---|
| 写口 | `write(content, scope, slug, title)` · `ingest_adr()` | `write(ref, principal, body, front)` |
| 有没有归属闸 | ❌ 无 principal 概念 | ✅ `can_see()` → `project.members` |
| 谁在调 | `app/adapters/memory.py` · `app/cockpit_api.py` · `app/context_reader.py` · `app/recall_api.py` · `app/wiring.py` · `usecases/deposit_learning.py` · `domains/memory/reflux.py` | `context_read` 的 `work://` 路径 |

**★ 注意 `reflux.py` 与 `deposit_learning.py`** —— 这两个是**写路径**,不是读路径。
它们今天走 `memory_tools.write()`,即**绕过归属闸**。收口时它俩是重点,不是顺带。

**动作**:

```bash
# a. 先只读盘点:两套写口各写了什么,落点有没有重叠
python3 - <<'PY'
import os, sys
sys.path.insert(0, 'brain-mcp'); sys.path.insert(0, 'brain-mcp/domains/memory')
import memory_tools as T, memory_space as S
print('memory_tools 根:', T._root())
print('memory_center 根:', S.root())
print('两根是否同一棵树:', os.path.realpath(T._root()) == os.path.realpath(S.root()))
PY

# b. 看存量分布(只读)
ls -la "$HERMES_HOME/memories/" "$HERMES_HOME/memory/" 2>/dev/null
find "$HERMES_HOME" -name "memory.md" -path "*/projects/*" | head -20
```

**先把 a/b 的输出贴回来,再动手改代码。** 两个根是不是同一棵树,决定收口是「改调用方」
还是「改调用方 + 搬数据」,两者工作量差一个量级。

**收口完成的判据**:`memory/domain.yaml` 的 `mutations: []` 能填成真实清单且
`validate_domains.py` 绿(注意 master 新加的闸要求 mutation 带
`tool` / `api_binding` / `command_exposure` / `write_authorities`)。

### ② M6 #2 —— runlog 写侧

**★ 这一件我刻意没做:它需要先定设计,而三份文档里没有。** 三个未决:

| 未决 | 选项 |
|---|---|
| 导出格式 | 每次 run 一个 md?按天聚合?JSONL? |
| 触发时机 | run 结束即导?收工批量?cron? |
| 备份接线 | 进 `oc-brain-bus` 的哪一条?`runlog` 是 `role: truth`,按 storage-plane §1 规则 3 **介质必须进备份** |

carrier 已登记在 `memory/domain.yaml`,`status: planned`,note 写着「这一挡没有落点」。

**定了之后的顺序**(★ 别写反):

1. 建 runlog-export,先让它真能写出东西;
2. 把 carrier 的 `status` 由 `planned` 改 `implemented`;
3. 这时 `--registry-parity` 会**立刻红**(存量注册表那条也是 `planned`);
4. **这一次才是「同时改存量」是对的** —— 因为它真的实现了。
   ⚠️ 与 M1 的规矩相反,那时是「门红了改声明不改存量」;区别在于**事实变了没有**。
   事实没变而门红 = 声明写错;事实变了而门红 = 存量过期。别把这两种混了。

### ③ M6 #3 memory 人面 · #4 `project.members`

- **#3**:C3 的根今天只编译出 `audience: assistant` 那一份,`audience: user` 那一半缺。
  座舱活,不在 `context/`。carrier 已声明 `audience: [assistant]` —— 补人面时把它改成
  `[user, assistant]`,`--carriers` 不会拦(audience 不是闸),但**改了要记得重跑
  `carriers.py` 提交派生物**,否则 `--check` 红。
- **#4**:`project.members` 5 个项目 0 个写。**人写声明,非代码活**(brief §7.2 原话)。
  它是 `visibility` 闸的唯一声明源;不写,`memory_center.can_see()` 就只能退化成
  「没声明就是可见」。

### ④ M5 的第 3、4 步 —— 切消费者,然后删 registry

`--registry-parity 13/13` 已经证明**这一步是安全的**:`carriers[]` 逐字段覆盖了存量
13 条(`tier`/`kind`/`form`/`dir`/`template`/`schema`/`harvest`/`status` + note 有无)。

```
第3步 切消费者   api.doc_ids() / read_schemes() / harvest_destinations() 改从 carriers() 派生
第4步 删旧       context/core/context-registry.yaml 退役
```

**★ 终态是删掉它,不是永远生成它。** 我没有把它做成编译产物就是这个原因
(§5.3 末段写了)。第 3 步做完、跑一轮确认无回归,第 4 步才动。

顺带:删它会**同时消掉自装件漂移的一大半**(`docs/adr/context-registry.yaml` 是它的装件)。

---

## 怎么算成功

- **①**:`validate_domains.py` 绿,且 `memory/domain.yaml` 的 `mutations` 不再是 `[]`。
  `reflux` 与 `deposit_learning` 的写路径经过归属闸。
- **②**:`runlog://` 读得到真东西(今天读侧可用但无内容);备份里有它。
- **④**:`git grep "context-registry.yaml"` 只剩历史引用(ADR 正文里的不算,那是 append-only)。

每一件做完都要过这一串:

```bash
python3 context/context-ops/validate_registry.py --tier-parity --carriers --registry-parity --scheme-registration --selftest
python3 context/materialize/compile/carriers.py --check
python3 context/context-ops/validate-adr.py
python3 context/context-ops/validate_domains.py
PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_architecture.py
PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_ref_schemes.py
PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_context_ref_resolver.py
```

## 怎么算失败(以及失败时请额外贴什么)

| 症状 | 含义 | 处置 |
|---|---|---|
| `--carriers` 报「跨树挂靠」 | `root_ref` 越过了 `(subject, medium)` 格 | 贴整段。改 carrier 的 `root_ref`,不要放宽闸 |
| `--registry-parity` 红 | 先问**事实变了没有**(见 ②) | 事实没变 → 改 carriers;事实变了 → 同时改存量,并在提交信息里写明变的是什么 |
| `--tier-parity` 红 | `(subject, medium)` 判断写错 | **改映射表,不许改存量 tier,不许放宽门** |
| `carriers.py --check` 红 | 改了 `carriers[]` 没重跑编译 | `python3 context/materialize/compile/carriers.py` 后提交派生物 |
| `accept()` 被孤儿闸拦 | 有 carrier 既无 `promote_to` 也无 `evict` | **这是设计缺陷不是环境问题**,贴回来,别改声明绕过去 |

## 已知风险 / 不可逆动作

- **`bm reindex` 很贵**:核心机实测 7 个文件 **44.7s**,且遍历全部 project。
  **不许在写路径上同步调**;①/②/④ 的批量动作全部做完之后**统一跑一次**。
- **孤儿闸已在 `accept()` 的状态迁移之前**。存量 WorkItem 在 accept 前,先跑
  `promote_context.py --subject workitem --dry-run` 看清单。
- **`compact_context.py` / `promote_context.py` 目前只出计划不搬运**,`--apply` 会响亮报错。
  真正的搬运实现是 ① 之后的事 —— 别绕过那条报错。
- **`MEMORY.md` / `USER.md` 内容谁都不碰**(ADR 0021 红线)。`user-profile` 那条 carrier
  的 `truth_owner` 就是 `federated`,不是笔误。
- **自装件漂移先于本轮就存在**(`context-registry.yaml` 34 行 · `create-workitem-context.py`
  236 行 · `selftest_workitem_docs.py` 61 行),ADR 0086 ⑨ 记过,另案。
  ④ 做完会消掉其中一条。**别在 ①②③ 里捎带修**,否则那几轮的 diff 没法审。

## 我在开发机上确认不了的两件

1. **四个 `oc-*/SKILL.md` 读不到** —— 它们是 WSL 符号链接,Windows 侧 `Invalid argument`。
   `slot_cost.py` 已经把它们打成 `⚠ 读不到` 而不是算 0(0 和「没量到」在成本表里是相反的两件事)。
   你那边应该能读,catalog 的数会变大。
2. **`$HERMES_HOME` 本机未设** ⇒ `MEMORY.md` 没进 resident 槽。本机合计 12667 bytes
   是**不完整**的,真数在你那边。
