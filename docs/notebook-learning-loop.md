# Notebook 学习回路 — 设计记录(deep-research 综合)

> **姊妹篇**:[`notebook-architecture.md`](./notebook-architecture.md) 定了**壳/存储/event-sourcing**(笔记放哪、什么格式);
> 本文定**学习回路(learning loop)**——LLM 怎么基于这些笔记**学习 / 总结 / 自我进化**。即「重头戏」。
> 状态标注 ✅已定 / 🔵推荐待拍板 / 🟡已设计未落地 / ⬜未做。

> ⚠️ **范围收敛(2026-06)**:notebook 已回归**纯个人笔记**,项目内容只在项目 repo(+ Kanban)。故本回路**只在个人知识上跑**:
> L0 = 个人笔记 / `growth/`(**不再是项目 event 流**);文中「项目 event-sourcing / converge-per-project」部分**作废**。
> 三步蒸馏 → 写 `knowledge/` → 上浮 `MEMORY/USER` → status 折叠 + git 回滚护栏,**仍适用于个人知识**。执行者 = 未来 `NotebookManager` 角色(out-of-band)。

> **方法与诚实边界**:本文结论来自一轮 deep-research(5 角度 / 19 源 / 77 claim 抽取 / 25 条 3 票对抗式核查 →
> 23 confirmed、2 killed)+ 融合既有设计。⚠️ **没有任何来源端到端验证过「Hermes skill + no_agent cron +
> plain-md」这套确切组合**;以下是带引证的**综合**,不是现成配方。来源多为 2025–2026 快速迭代的 preprint。

---

## 0. 一句话结论

研究**正面验证了你既有的三个直觉**,并补齐了你只画了草图的回路细节:

1. **file-native(plain-md + git)是对的** —— md 当唯一真身、向量索引当可丢弃影子,不锁死。
2. **不引入独立记忆 DB(Mem0/Letta/A-MEM)是对的** —— 它们自我编辑强,但把知识绑进专有 schema + 是第二个带 LLM 决策的脑。
3. **回路必须 out-of-band(独立摄入/蒸馏/写回,不接管推理)** —— 这恰好就是「不变成第二个大脑」的技术边界。

你缺的不是工具,是把 **converge 引擎 + 上浮** 从设计稿变成 **synthesis skill + no_agent cron**。研究给了可直接抄的算法。

---

## 1. 两条路线对比(研究核查结论)

### 1.1 File-native / git-as-memory ✅ 选这条
plain-md 是权威真身,任何向量索引都是**可重建的一次性影子** → 无锁死。〔high〕

| 蓝本(开源) | 机制 | 借什么 |
|---|---|---|
| **DiffMem** (Growth-Kinetics) | 纯 plaintext md in git,**无 embedding / 无向量 DB / 无 BM25**;检索靠 `grep`/`git-log`/`diff`/`blame`;`index.md` 可丢弃 | 整套「git 即记忆」哲学 + out-of-band consolidator |
| **memsearch** (zilliztech,从 OpenClaws 抽出开源) | **Markdown = 真相源,Milvus = 可重建缓存**;蒸馏由 `min_interval_hours` 节流 | 「索引是影子、可删可重建」范式 |
| **MUSE-Autoskill** | 每个 skill 一份 `memory.md`,纯 append-only 分层 | 按 skill / 项目分片的记忆落点 |

来源:DiffMem repo、memsearch repo、MUSE(arXiv 2605.27366)。

### 1.2 DB-native 记忆 ❌ 不选(知道为什么不用)
自我编辑/晋升能力强,但**把可移植性绑死在专有 API/schema 上**。〔high〕
- **Letta / MemGPT**:OS 式分页(main memory → recall DB → vector archive);self-editing 靠 `core_memory_append/replace`,但 block 存在 **Postgres、带 block-id、经 API/ADE 访问,不是 git**。
- **A-MEM**:每次交互一条结构化 note + evolution 机制更新既有 note —— 思路好,但同样进专有存储。

来源:Letta memory-blocks 博客(primary)、MemGPT 综述(arXiv 2603.07670)、A-MEM(arXiv 2502.12110)。

> **对 one-creator 的意义**:②正是你 §3.9 第 3 条纪律(「大脑只能有一个」)要挡的。采纳①,②当反面教材。

---

## 2. 回路怎么跑:out-of-band,不接管推理 ✅方向已定

「学习回路」是一条**独立于主 agent 推理的旁路**,只做摄入 → 蒸馏 → 写回。这是**「不变成第二个脑」的边界定义**。〔high〕
- **DiffMem consolidator**:独立触发(POST 端点 + lockfile 防并发),做三件事 —— `dedupe`(去重)、`redistribute`(单文件 >~32K token 才拆分)、`link`(扫最近 3 个 commit 把实体接成 `[[wikilink]]`)。
- **Letta sleep-time agents**:在 idle 时反思、蒸馏「学到的上下文」,是一条**与对话主循环分开**的 loop。

→ 落到你这:**`no_agent` cron 跑 synthesis,主 Hermes 推理不掺和** —— 你 backup.sh 已经是这个机制原型。

---

## 3. Reflection / 蒸馏算法(可直接抄)✅ 采用 Generative Agents 三步

斯坦福 Generative Agents 给了一套**可移植的蒸馏 + 检索公式**。〔high〕

**蒸馏三步**(= 你 §3.6 converge 的 `fold(events)` 的具体算法):
1. 取**最近 ~100 条记录**;
2. 让 LLM 提**3 个最显著的问题**(salient questions);
3. 用这 3 问当检索 query,**取回相关记忆(含此前的 reflection)→ 综合出 insight,且 insight 引用来源记忆的 id**。

**检索打分**(需要排序时用):三个归一化、等权(α=1)分数求和 ——
- recency = 指数衰减 0.995
- importance = poignancy 1–10
- relevance = cosine 相似度

来源:Generative Agents(arXiv 2304.03442 §4.2)。

> insight **引用 event id** 这点和你的 event-sourcing 天作之合:蒸馏产物 `knowledge/*.md` 在 frontmatter `links:`
> 里回指原始 event,既可追溯又能被 `superseded` 折叠。

---

## 4. 触发:先用周期 cron,别急着上重要度阈值 ✅

触发分两族。〔high〕

| 族 | 代表 | 机制 | 对你 |
|---|---|---|---|
| **周期 / 窗口** | memsearch(`min_interval_hours`)、Nemori(buffer 窗口 w)、EvolveR(离线自蒸馏、policy 冻结) | 到点/满窗就跑 | ✅ **= 你的 `no_agent` cron**,零额外状态 |
| **重要度阈值** | Generative Agents(累计 importance >150,日均触发 2–3 次) | 累计分数过线才跑 | 需额外维护每条记忆的 importance 分;**先不做** |

→ **Phase A 用纯周期 cron**(如每日一次,或每 N 条新 event)。重要度触发等真有需求再加。

---

## 5. 检索层:先直读,索引留作可丢弃影子 ✅

- **小语料直读 > naive chunk-RAG**:实测直接塞上下文 **56.3% vs 49.0%** 胜过分块 RAG〔验证 2-1;有截断、约 10% 查询确实需要 RAG,只是 *chunk*-RAG 落后〕。
- ⚠️ **没有干净的 token 阈值**:坊间「~32K 以下用 RAG、以上用长上下文」的 crossover 说法**被本轮核查 0-3 驳倒**,别再引用它当切换标准。
- **决策依据是检索质量,不是语料 token 数**:`grep`/frontmatter 查询召回变差或变慢、出现跨项目语义检索需求时,再加向量层。
- **加的时候保持可丢弃**(memsearch 范式):md 仍是唯一真身,向量(khoj / LlamaIndex / Milvus 任选)是可删可重建的缓存,胶水**不依赖**它的非可移植特性。

---

## 6. 自我进化写回:安全、防污染、可回滚 ✅

写回(上浮)是回路最危险的一环——错误结论会**固化成被反复检索的「事实」**〔high,3-0〕。研究给的护栏:

1. **git = 免费回滚**:每次写回(蒸馏结论 → `knowledge/` 或 `MEMORY/USER`)都是**一个可 `revert` 的 commit**。
   > 注:坊间「file-native 框架无任何 prune/validate/rollback」的绝对化说法被本轮 **0-3 驳倒** —— git loop 天然给了回滚。
2. **综述开的护栏清单**〔high,3-0〕:external validation(外部校验)、confidence decay(置信度随时间衰减)、expiration(frontmatter 设过期)、adversarial probing(对抗性探测)。
3. **`status: open|done|superseded` 折叠**(你 §3.5 已有):新结论把旧结论标 `superseded`,**保留历史但不污染现状投影**。
4. **EvolveR 的可移植载体**〔high,3-0〕:把学到的东西存成 **自然语言 + 三元组(NL + triples)的「原则」**,而非模型权重 —— 与纯 md 完全兼容,换模型不丢。

> ⚠️ caveat:综述也承认 **consolidation 仍是脆弱/未解的问题,cron synthesis 是事实上的 SOTA**〔2-1〕。
> 即「定时蒸馏」是目前最好的工程答案,但别指望它完美;护栏(2)+ git 回滚(1)是兜底。

---

## 7. 三层记忆 + 回路落点(融合你的 RAM/磁盘模型)

| 层 | 放什么 | 物理位置 | 谁写 |
|---|---|---|---|
| **L0 原始 event(真身)** | append-only event 流 | `notebook/projects/<p>/events/`、`growth/` | 人 / 手(append) |
| **L1 蒸馏知识** | reflection 产物,frontmatter `links:` 回指 event id | `notebook/knowledge/` | synthesis cron(机器拥有,别人手改) |
| **L2 大脑记忆(上浮)** | 跨任务高价值结论 / 指针,有界、每轮注入 | `hermes-home/memories/MEMORY.md`、`USER.md` | 上浮写回(精选) |

**回路一圈(`no_agent` cron)**:
```
读 L0(直读+grep+frontmatter) → 蒸馏(Generative Agents 三步)→ 写 L1(引用 event id)
  → 上浮高价值结论到 L2(git commit,可 revert)→ 旧结论标 superseded
```
这正是你 §3.6 `converge` + CLAUDE.md「上浮」的合体,引擎自身也产出 `convergence-plan` event 进 L0 → 闭环、可被下轮体检。

---

## 8. 落地阶段(glue-only,对齐 §3.9 风格)

| 阶段 | 上什么 | 触发条件 | 自写 glue / 借开源 |
|---|---|---|---|
| **Phase A(现在)** | claude-obsidian `wiki-fold` 蒸馏(✅已实测)+ `no_agent` cron 触发 + 上浮写回(原生 background review)+ status 折叠 | 先解 creds 续期前置,再挂 cron | **几乎不自写**:wiki-fold 已实现蒸馏;cron/写回/回滚白嫖原生 |
| **Phase B(规模上来)** | 加可丢弃向量索引层 | grep 召回差 / 跨项目语义查询 | 借 khoj / LlamaIndex,当影子 |
| **Phase C(可选)** | importance-scored 触发 | 周期 cron 不够精时 | 借 Generative Agents 评分 |

**承重墙永远是 plain-md + git**;DiffMem/memsearch/Generative-Agents 都是**蓝本/可换件**,胶水不硬绑任一工具的非可移植特性 → 换工具近乎零迁移。

---

### 8.1 实测更新(2026-06-08):自写面砍掉一大半

原以为 Phase A 要"自写 synthesis skill(Generative Agents 三步)"。复核 + headless 实测后修正:

- **蒸馏齿轮不用自写** —— claude-obsidian 的 **`wiki-fold`** 已实现:extractive 把 `wiki/log.md` 的日志条目滚成 `wiki/folds/` meta-page,确定性 fold-ID、count-check、逐条 `children:` 溯源 + per-page 去重。**真喊 notebook-manager 手 headless 跑通,且在删除预置答案后独立生成**:核心质量好(溯源引用齐、跨条目主题自洽、计数一致);两个小瑕疵 —— 输出多了模板外字段(`n`/`earliest`/`latest`)、`page_missing` 未真验(标 `false` 但页其实不存在),`wiki-lint` 或更严提示可收。
- **触发 / 写回 / 回滚全白嫖原生** —— `no_agent` cron = gateway cron ticker(原生 Curator 就跑在上面);每轮上浮 = 原生 **background review**(rubric-based 决定存/更新哪些 memory/skill);回滚 = git。原生还有 **Autonomous Curator**(168h consolidate/prune skill 库,出 REPORT.md)可作 cron+report 的现成骨架蓝本。
- **真正剩下的自写 ≈ 一条 cron 配置 + 一句 brief**(定时喊 notebook-manager 跑 `wiki-fold`)。执行者 `NotebookManager` 角色 + claude-obsidian **已落地并验证**(本文开头"未来执行者"已成现在)。

> **⚠️ Phase A 上 cron 的硬前置:durable creds 续期。**
> per-profile 手的 OAuth token ~8–24h 过期,headless `claude -p` **不自动续** → 定时 out-of-band 跑会 `401` 静默失败(2026-06-08 实测踩到)。**挂 cron 前必须先有一个续期机制**:每次 cron 前(或定时)re-copy 宿主新鲜 creds 进 `hermes-home/profiles/notebook-manager/claude-code/.credentials.json`。详见大脑记忆 `hand-claude-code-auth-via-cred-copy`。这是 Phase A 自动化的**第一个待办**,排在写 cron brief 之前。

**修正后的 Phase A 待办顺序**:① 解决 durable creds 续期(硬前置)→ ② 写一句 cron brief(喊 notebook-manager `wiki-fold`,先低频如每日)→ ③ 跑通后接 `wiki-ingest`/`save` 让个人笔记自动进 `log.md`(攒够 2^k 才有得 fold)。**不再需要自写 synthesis skill。**

### 8.2 cron 已接(dormant,2026-06-08)

触发已落地,但**故意休眠**,等前置就绪才会真 fold:

- **脚本**:`hermes-home/scripts/notebook-fold.sh`(no_agent 脚本,零 LLM token 触发)。永远 `exit 0`;dormant 守卫:vault 未初始化 / `wiki/log.md` < 2^k 条 → 静默跳过;检测到 401 → 明确报"creds 过期"后跳过。`MODE=dry-run`(只 stdout 进 cron output,不写 vault;验证够了再改 `commit`)。
- **cron job**:`hermes-home/cron/jobs.json` 加了 `notebook-fold`(`no_agent:true, script:notebook-fold.sh, schedule:"0 3 * * *"`,enabled)。与跑了 577 次的 `backup.sh` 同机制。两者都随 `backup.sh` 的 `git add -A` 进 notebook 备份。
- **现在跑会发生什么**:每日 03:00 UTC 触发 → 脚本走 dormant 守卫(vault 未初始化 + log 0 条)→ 静默跳过。**无害、无产出。**
- **要它真 fold,仍卡两件**(均已在 §8.1 标注):① **durable creds 续期**(容器内拿不到 host creds,headless 不自动续 → 401)—— 这是真正的下一块硬骨头;② vault 用 `/wiki` 初始化 + `wiki-ingest` 攒够 8 条 log。
- **运维注意**:no_agent 脚本超时默认 120s,真跑 `claude -p` 可能逼近 → 上线前把 `cron.script_timeout_seconds` 调大(如 300)。
- **验证 job 已被容器 scheduler 收录**(host 直接编辑的 jobs.json,需确认热载):`sudo docker exec oc-hermes-agent hermes cron list`。✅ 2026-06-08 已确认收录(`notebook-fold` [active])。

**creds 续期决策(2026-06-08):半自动,不追全自动。** 根因见 §8.1 + 大脑记忆:Max 账号的 OAuth refresh token 轮换,同账号宿主交互端 + 容器并用会互相挤掉,copy 对长期并发结构性脆弱。官方解 `claude setup-token`(1 年长效、可并存、不封号)被用户出于顾虑搁置;账号又不能专供容器(host 还要自己用)→ **决定走半自动**:
- 全自动 cron(`notebook-fold`)保留为**机会触发** —— creds 恰好新鲜 + 有料时它会自动 fold,否则 401/dormant 静默跳过,无害。
- 想确定性 fold 时,host 上一条命令:**`bash scripts/notebook-fold-now.sh`**(先用 host live creds 刷新 notebook-manager 手,再复用 `notebook-fold.sh` 跑 fold;无需 docker/sudo)。
- **代价**:不是无人值守;每次 fold 前隐含"刷一次 creds"。要升级全自动,改主意用 setup-token 即可(届时把 `CLAUDE_CODE_OAUTH_TOKEN` 喂给两条路径)。

---

## 附:研究统计与来源

- **统计**:5 角度 · 19 源抓取 · 77 claim 抽取 · 25 条 3 票对抗核查 · **23 confirmed / 2 killed** · 综合为 5 条高置信发现 + 4 条 caveat。
- **被驳倒(别再引用)**:① 「~32K token 的 RAG-vs-长上下文 crossover 阈值」(0-3);② 「file-native 框架完全无 prune/validate/rollback 机制」(0-3)。
- **主要来源**(primary):
  - DiffMem — https://github.com/Growth-Kinetics/DiffMem
  - memsearch — https://github.com/zilliztech/memsearch · https://milvus.io/blog/we-extracted-openclaws-memory-system-and-opensourced-it-memsearch.md
  - basic-memory — https://github.com/basicmachines-co/basic-memory
  - Generative Agents — https://arxiv.org/pdf/2304.03442
  - Letta memory-blocks — https://www.letta.com/blog/memory-blocks
  - MemGPT 综述 — https://arxiv.org/html/2603.07670v1
  - A-MEM — https://arxiv.org/abs/2502.12110
  - Nemori — https://arxiv.org/html/2508.03341v4
  - EvolveR — https://arxiv.org/html/2510.16079v1
  - MUSE-Autoskill — https://arxiv.org/html/2605.27366v1
  - 长上下文 vs RAG — https://arxiv.org/html/2501.01880v1
- **诚实边界**:preprint 快速迭代;「纯 git+grep」在大规模未经证明;EvolveR 本是神经权重 RL loop(仅作类比);**无来源端到端验证本文的确切组合** —— 落地按 Phase A 小步验证。
