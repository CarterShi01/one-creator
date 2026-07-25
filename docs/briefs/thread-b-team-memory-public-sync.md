# 交接简报 · 线 B:team + 项目 memory 的公网化与双向同步

> **这是什么**:一份**跨 worktree 交接简报**,不是 canonical 设计档。你(执行 worktree)在这里
> **先计划、再执行**,详细设计在你那边做——本文只钉死 **背景 / 需求 / 目标 / 硬约束**,把边界画清楚,
> 细节(准入方式、字段白名单、端口划分……)留给你。
>
> **权威源**(读它们,别让本文替它们复述):ADR **0055 / 0062 / 0063 / 0064**,
> `docs/design/opc-cockpit.md` §6.2 / §6.3,`dumper/README.md` + `dump.py` / `apply.py` / `whitelist.py`。

## 0. 一句话

把"手在任意机器上、不进 tailnet 也要用到的东西"送上**北京公网机**,并让 **team** 与 **项目 memory**
经中立 git bus **双向同步**;**work 看板(需实时同步)本轮明确搁置,以后再解决。**

## 1. 背景(含北京部署上下文)

- **使命**:OC = 超级个体的**上下文操作系统**,本质是上下文管理(见 `CLAUDE.md` 使命段,本轮已更新)。
  本线做的是"上下文的**跨信任域流动**"这一面——把私域的思维资产/记忆安全地投影/搬到公网,让公网的手用得上。
- **信任域拓扑**:大脑 Hermes 在**私域**(不公开、**零入站端口**);cockpit 面板 + team 资源服务未来部署在
  **北京公网机**。两域之间隔一条**中立 git bus**(`oc-cockpit-bus`,是 one-creator 的兄弟 repo)。
- **安全内核(ADR-0062,不得动)**:**门永远从私域往外开**——私域只出不进,两次跨域传输(push 出、pull 回)
  **都由私域发起**,公网**没有任何连进私域的连接、不持任何私域凭据**。
- **已有的手(扩它,别新造)**:`dumper/`(私域侧 glue)已实现——
  - **状态流** `dump.py`:读真相源 → `brain/latest.json` → 覆盖式推 bus 的 `brain` 分支(cron 10 分钟)。
  - **意图流骨架** `apply.py`:pull bus 的 `cockpit` 分支 → 白名单校验 → 经既有控制面应用 → 回写 `applied_intents`。
  - **构造式白名单** `whitelist.py`:快照**只能由它 pick 构造**,不许"序列化整个对象再删字段"。

## 2. 数据模型(关键更正 —— 务必按这个来,别沿用旧口径)

- **memory = 每个项目自己的 memory**,**不是**全局记忆库。落点:`hermes-home/projects/<slug>/memory.md`
  (项目维度记忆,权威在 `brain-mcp/registry/projects_registry.py`)。同步粒度是**项目内 memory**;
  在前端里它**挂在项目下钻里,不是独立 tab**。
  - 区分:profile 维度的策展快照 `MEMORY.md` / `USER.md` **不在本线范围**。本线只碰 `projects/<slug>/memory.md`。
- **team = 独立的一个 tab / 独立体**:`team/core/*.yaml`(声明) + ADR-0055 物化管线(产 per-hand bundle)。
- **core 资源 + 全套物化机制**属于 **team 这条线**:team 资源 = 被 ADR-0055 物化的 core 资源。

## 3. 需求(要做什么 —— work 看板不做)

1. **core 资源 + 全套物化机制 → 公网只读端点**:ADR-0055 管线产的内容哈希 per-hand bundle,新增一个
   **公网只读分发端点**(私域端点保留;**全量 bundle、不切子集**;安全靠**应用层准入 key/token**,
   替代 tailnet 原本提供的网络层准入)。
2. **team 双向同步**:
   - 读 = team 声明随 brain 快照出**只读投影**。
   - 写 = 公网提案 → bus 的 `cockpit` 分支 → 私域 pull 后**白名单校验** → 经**既有 team yaml 写入路径**
     应用 → 回写 `applied_intents`。
3. **项目 memory 双向同步(per-project)**:
   - 读 = 各项目 memory 的**索引**(名字 + 时间,**metadata-only,绝不出正文**——见 whitelist 铁律)随快照出。
   - 写 = 公网提案 → `cockpit` 分支 → 私域校验 → 经 **`learn_deposit` / 既有 memory 写入路径**应用。
     写的粒度 = **`projects/<slug>/memory.md`**。
4. **/brain 快照覆盖**:确保 `brain/latest.json` 覆盖 team 声明 + 各项目 memory 索引(dump 侧 adapter/whitelist 补齐)。
5. **/work(看板)搁置**:实时同步是另一问题,本轮**明确不碰**。

## 4. 目标 / 验收

- 私域 `dump` → bus(`brain` 分支)→ 公网 `pull`:team 声明 + 各项目 memory 索引**只读通**,面板能看。
- 公网写 team/memory 意图 → bus(`cockpit` 分支)→ 私域校验应用 → `applied_intents` 回写 →
  面板 **"已提交 / 已应用" 两态**可见。
- 公网只读端点能下发**全量 bundle**,带**应用层准入**(无 key 拒绝)。
- 裸 host `python3 dumper/dump.py --selftest` **不破**;dumper **只读纪律不破**(不 patch 其他目录)。

## 5. 硬约束(安全铁律 —— 一条都不能破)

- **私域只出不进**(零入站端口);跨域传输全部私域发起;公网不持私域凭据、不连私域。
- **公网写的是意图/提案,不是真相**;私域保留最后一道**白名单校验**(复用 `whitelist.py` 的**构造式**
  肌肉——pick 什么才有什么,不是"序列化再删")。
- 快照 **metadata-only**:memory / team **只出名字 + 时间,绝不出正文 / 凭证**。
- **bundle secret-free ≠ 可公开**(含 skill/prompt/profile 正文 = 思维资产本身)→ **必须**上应用层准入。
- **bus 历史恒有界**:每方向一分支、覆盖式单提交(`commit --amend` + `push --force-with-lease`),仓库 O(1);
  意图靠 `pending.json` 全量携带 + `applied_intents` ack 防覆盖丢失(ADR-0063)。

## 6. 落点(别放错 repo)

- **公网端点服务代码 → `oc-cockpit` repo**(ADR-0064:一机两独立服务、代码同仓、**别合并成一个服务**——
  载体/受众/内容量级不同,合并会糊掉消毒边界)。
- **私域 glue → `one-creator` 的 `dumper/`**(`dump`/`apply` 扩展 + materialize 的公网暴露改动)。
- **别把公网服务塞进 one-creator。**

## 7. 交付顺序(先计划,后执行)

1. **先出设计**(在你的 worktree 里,先别写实现):
   - 公网端点契约(路由 / 准入 / bundle 格式);
   - team 与 项目 memory 的**意图流字段白名单**(哪些字段允许公网改);
   - materialize 公网暴露的改动清单。
   - **出这份让创始人过一眼,再动实现。**
2. 再实现:materialize 公网端点 + `apply.py` 扩到覆盖 team / 项目 memory 意图 + 端点准入 +
   dump 侧 team/memory 索引投影。
3. 验证:按 §4 三条打通。

## 8. 留给你详设的 open questions(在 worktree 里定)

- 应用层准入用什么形态(单 key / per-hand token / 短期签名 URL)?吊销怎么做?
- 项目 memory 写意图的白名单字段清单——ADR-0063 留实现期定,你出草案。
- 公网端点与 cockpit 面板服务的进程 / 端口划分(同机两 systemd 单元)。
- bundle 版本 / 缓存策略(内容哈希已有,公网侧缓存失效怎么处理)。

---

> 交接纪律(同 `CLAUDE.md` 跨机协作标准):本文是唯一契约,你**只 pull 最新、照做**;对设计有异议
> 先回私域(创始人 / 主控 CC)对齐,别在公网侧擅自改安全内核。
