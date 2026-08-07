---
id: "0098"
title: "Memory 中心化 —— 位置是常量,ADR 0096 的跨机那半退役"
status: accepted
date: 2026-08-07
deciders: [founder]
tags: [storage, memory, context, tenancy, workitem, simplification]
decision: "把 tier1 单期 Context 与 tier3 项目长期记忆合并进**一个中心化 markdown 空间**(`<center>/memory/<project>/[<wi_id>-<slug>/]`),手侧只保留**可丢弃 cache**(`~/.oc/cache`),产物**经 MCP 写回**中心。由此 ADR 0096 的**跨机那半**整体退役:`context.{origin_hand_ref,locations,shared_at,shared_revision}` 四个字段、`sharing_required()`/`staleness()`/`record_location()`/`mark_shared()` 四个方法、`index.yaml`/`.gitignore` 两个派生物、以及 `oc-work-bus` 这个 git 仓,全部删除。0096 的**身份那半**(`work://` 是身份、恒定;机器与手一律不进 ref)**保留且仍然成立**。归属模型同时分成两根轴:`owner` 记在每篇 frontmatter(谁写的,只记录),可见性走 `project.members`(谁能看,业务层判)。索引引擎选 Basic Memory,但它坐在一个 port 后面、只被 brain-mcp 消费。"
why: "ADR 0096 的承重句是「**ref 是身份,位置是状态**」,那整套复杂度(复数 locations、成对的 shared_at/shared_revision、算出来的推送判据、跨机陈旧检测)存在的唯一理由就是**位置真的是变量**。中心化之后位置是**常量**——只有一个空间——于是那些机制不是『可以简化』,是**它们描述的状态在结构上不再可能存在**。这不是重构偏好:那套机制上线一天就被查出三处消费口未接线(`work://` 不在 Context 注册表、不在 `context_reader` handler 表、不在 `egress` 白名单,后者让**座舱里每个新 WorkItem 的 `context_ref` 恒为 null**),`artifact_index_ref` 还漏改导致 **post-0096 的 WorkItem 走不完关单**,而 0096 §6 自陈『收割还没跑过一次真实关单』。同时它的跨机陈旧检测读的是 ADR 0097 明确降级为**备份格式**的 YAML 导出——用备份当正确性基准。删掉它同时解掉一处错名:`execution_policy` 此前兼职跨机判据,给一件活多加一只备选手会**静默**把『一个字节都不出本地』翻成『必须推总线』。"
design_refs: ["storage-plane", "memory-plane"]
depends_on: ["0096", "0097", "0091"]
related_to: ["0081", "0086", "0090", "0095", "0066", "0021", "0005"]
project: "one-creator"
superseded_by: null
---

# 0098. Memory 中心化 —— 位置是常量,ADR 0096 的跨机那半退役

> **一句话(Y-statement)**:在"同一根持久度轴上的相邻刻度被拆在三处物理面、而跨机同步那套刚上线就查出三处消费口未接线"的 context 下,
> 面对"手侧真相不可重建、关单走不完、陈旧检测拿备份当基准"的题,我们决定
> **把 Context 与项目记忆合并进一个中心化 markdown 空间、手侧只留可丢弃 cache**,
> 放弃"继续维护 locations/shared_at/oc-work-bus 那套跨机机制",
> 以达成**一整个子系统的删除 + 收割从跨物理面搬运降成改一个字段**,
> 接受**手对中心的在线依赖**与**产物写回要调工具而不是直接 Edit**。

## Context

### ① 同一根轴的相邻刻度,散在三处物理面

`context-plane.md` §2.4 早就写着持久度是**一根轴四个刻度**。但落地时:

| 刻度 | 今天住哪 |
|---|---|
| tier 1 单期 Context | `~/.oc/work/<user>/<project>/<wi>-<slug>/`(手侧) |
| tier 3 项目长期记忆 | `hermes-home/projects/<slug>/memory.md`(脑侧) |
| 项目资料 | `hermes-home/projects/<slug>/{docs,notes,resources}/` |

三套存储、三套寻址、三套读法。**「关单收割」这个动作因此是跨物理面的搬运** ——
这多半就是它一次都没跑通过的结构性原因,而不只是时间没到。

### ② 跨机那套上线一天就查出三处未接线,且都是静默的

`work://` 在 `workitem.schema.json` 里生效了,但:

- 不在 `context/core/context-registry.yaml` 的 `templates` → `parse_ref()` 返回 `None`
- 不在 `native/context/context_reader.py` 的 handler 表 → `context_read` 一律 `not_found`
- 不在 `gate/egress.py::WORKITEM_REF_SCHEMES` → **座舱里每个新 WorkItem 的 `context_ref` 恒为 null**

同一次迁移还漏了 `artifact_index_ref`:`workitem/api.py` 里它与 `context.root_ref` **相隔四行**,
后者收了 `work://`,前者没有;而 `status == accepted` 强制要求这个字段 →
**post-0096 建的 WorkItem 走不完关单**。

### ③ 陈旧检测拿备份当基准

`create-workitem-context.py` 的第 3 道检查(0096 §5 自称"这一节存在的全部理由")
读的是 `<home>/projects/*/workitems/*.yaml` —— 那是 ADR 0097 **明确降级为写时导出的备份格式**。
导出有脏窗口,于是这道检查会在窗口里静默判错。

### ④ 那套机制的存在前提本身可以被取消

「位置是状态」是 0096 的公理,但它不是自然律 —— 它是"允许同一份上下文存在于 N 台机"这个
选择的**推论**。取消那个选择,推论跟着消失。

## Decision

1. **一个中心化 markdown 空间**:`<center>/memory/<project>/` 装 tier3,
   `<center>/memory/<project>/<wi_id>-<slug>/` 装 tier1。`tier` 是 frontmatter 的一个字段,
   **收割 = 改字段 + 移目录**,不再是跨存储搬运。
2. **手侧只有可丢弃 cache**(`~/.oc/cache`):可删、不备份、不进 git、按可见性下发。
   保留本地文件是因为 CC/Codex 的工具链是文件原生的;**"手是干净的"判据是"有没有真相",不是"有没有字节"**。
3. **写回经 MCP**(不用 sync、不用 git)—— 让"中心是唯一真相"成为结构性质而不是纪律。
4. **删掉 0096 的跨机那半**(字段/方法/派生物/git 仓,清单见 `decision`);
   **保留身份那半**:`work://` 恒定、机器与手一律不进 ref。
5. **归属两根轴**(ADR 0091 §2 的兑现):`owner` 记在 frontmatter(只记录),
   可见性走 `project.members`(业务层判)。**路径里没有 `<user>` 段** ——
   按 owner 切目录会让同项目两个成员的结论互相看不见,把复利减半。
6. **索引引擎坐在 port 后面**:选 Basic Memory,但它只被 brain-mcp 消费(它没有租户模型),
   且有文件系统兜底(按地址取整篇不需要索引)。

## Consequences

**得到的:**

- 一整个子系统删除:4 个 schema 字段 + 4 个方法 + 2 个派生物 + 1 个 git 仓
- `execution_policy` 的错名解掉(不再兼职跨机判据)
- 三处物理面并成一处,收割降成两个可回滚的动作
- `project.members` 与 `project.exposure` 从零承重变回承重(可见性 / 正文出境)

**代价(已知并接受):**

- **手依赖中心在线**。cache 让当前这轮能干完;中心不可用时写回应显式失败,不静默丢。
- **agent 写产物要调工具而不是 `Edit`**,这条要写进手侧 command/skill。
- **引擎会写回文件**(往 frontmatter 注入 `permalink:`)→ git 会有引擎产生的 churn。
- **引擎有 ~8.5s 的 reindex 固定开销**(M0 实测)→ 索引异步/批量,不在写路径上同步调。
- **引擎要求 Python ≥ 3.12** —— 核心机版本需在 preflight 确认。

## 不做

- 不把 Memory 迁进 `oc.db`:正文要被 agent 整篇读、要人能直接改,DB 两条都不占优。
- 不把 Notebook 并进来:判据是**接收者**(Notebook 人写人读,Memory agent 写 agent 读);
  且 SilverBullet 的 Space Lua 会执行代码,拿它当 agent 主写的空间就是 ADR 0082 那条红线。
- 不迁 `MEMORY.md` / `USER.md`:它们是 Hermes 原生注入面,联邦引用不吞并(ADR 0021 红线)。
- 不做双写:导出格式即回滚路径(沿用 ADR 0097 的立场)。
