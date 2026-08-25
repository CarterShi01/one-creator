# reference/ — 本笔记库引用的开源框架 / 思路 / 标准

**索引页** —— 每项一篇细页(点进去深挖)。这个知识库不是凭空造的:管理方式、学习回路、分层、格式都站在成熟的开源件和方法论上。
诚实分三档 🟢**在用**(真装/真跑) · 🔵**蓝本**(借思路/算法,代码没进来) · 📐**标准**。
对应 team 的 [`docs/team-references.md`](../../../docs/team-references.md);设计细节见 [`docs/notebook-learning-loop.md`](../../../docs/notebook-learning-loop.md)、[`docs/notebook-architecture.md`](../../../docs/notebook-architecture.md)。

## 🟢 在用(实际管理这个库的工具)
- [[claude-obsidian]] — 策展引擎(LLM Wiki 复利范式;wiki-ingest/fold/lint/retrieve;混合检索;methodology modes)
- [[dragonscale-memory]] — 蒸馏齿轮规范(`wiki-fold` = 它 log-fold 的有界子集)
- [[silverbullet]] — 只读 web 窗口(`notebook.enjoyapier.cloud`)
- [[obsidian]] — Mac 主力编辑 + Git 插件 SSH 同步

## 🔵 蓝本(借思路/算法,代码未引入;一轮 deep-research 核查过)
- [[diffmem]] — 「git 即记忆」(plain-md 真身、grep 检索、out-of-band consolidator)
- [[memsearch]] — md=真相源、向量索引=可丢弃影子
- [[generative-agents]] — reflection 三步蒸馏 + recency/importance/relevance 检索打分
- [[muse-autoskill]] — 按 skill/项目分片的 append-only memory

## 📐 标准 / 格式(承重墙)
- [[markdown-as-truth]] — CommonMark + frontmatter + `[[wikilink]]`,文件即真身、不锁死
- [[note-methodologies]] — PARA / Zettelkasten / LYT(可选叠加)

> **否决项**(别再引用):「~32K token 的 RAG-vs-长上下文 crossover 阈值」、「file-native 框架完全无 prune/rollback」均被核查驳倒(git loop 天然给回滚)。

---

**原则**:承重墙永远是 **plain-md + git**;上面工具/蓝本都是**可换件**,胶水不硬绑任一工具的非可移植特性 → 换工具近乎零迁移。
新增引用时:🟢/🔵/📐 选一档,在本索引加一行 + 拆一篇细页(照现有模板:frontmatter `status` + 一句话定位 + "我们借/用什么" + "映射到本库" + 出处)。
