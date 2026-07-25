# 交接简报 · Infra:能力注册表的抽象、摸排与构建

> **这是什么**:一份**跨 worktree 交接简报**,不是 canonical 设计档。你(执行 worktree)在这里
> **先计划、再执行**,详细设计(字段名、读面签名、逐条 recon)在你那边做——本文钉死
> **背景 / 定位 / scope / 组织 / 契约 / 硬约束**,把边界画清,细节留你。
>
> **权威源**:ADR **0058**(system.yaml + doctor 拓扑)、**0065**(四频道,基建 = 能力存量)、
> `docs/design/opc-cockpit.md` §4.4,`infra/system.yaml` + `infra/ops/{doctor,gen-system-view}.py`。
> 本文的抽象是**创始人与 CC 这一轮敲定的,直接采用、别重新推导**。

## 0. 一句话

把 infra 从"零散组件清单"升级成**统一的能力注册表**:定义(k8s 信封)+ scope(五桶)+
双组织(产能 ‖ 拓扑)+ 毕业门;摸排现有系统、把五桶的实体**填进 `system.yaml`**、并给 cockpit 一个
**声明的只读读面**。**不碰 dumper、不碰前端**(dumper 缝合归 oc-cockpit 那条线 / 当前窗口)。

## 1. 背景 · 为什么单独一个 worktree

- **使命**:OC = 超级个体的**上下文操作系统**(见 `CLAUDE.md` 使命段)。infra 是"我能调动什么"那一层,
  是**项目 / 消息的依赖层**。
- **独立性**:infra 的摸排 + 抽象 + 构建实体是自足的一大块,和 oc-cockpit 前端设计、team/memory 迁移
  **正交,可并行**。三线经文档交接(同 `CLAUDE.md` 跨机协作标准:文档是唯一契约)。
- **本线边界**:只产 `infra/`(注册表 + 读面 + ADR)。**dumper 的 infra 适配器、cockpit 前端都不在本线。**

## 2. Infra 的最上层定位(设计锚点,一切从这推)

> **基础设施 = 超级个体的"产能/能力存量"层:我能调动的一切机制与产能的清单。**

- **原子是"能做"(机制/产能),不是"在做"(实例)** —— 这是 infra 与项目的分水岭。
- 回答唯一问句 **"我能调动什么"**,不回答"现在几个在跑"(那是项目)。
- 它在冰山下、除项目外那块不断扩展、但**逐步收敛**的能力(收敛在类型,生长在数量)。

## 3. Scope:五桶 + 机制内功能域 + 边界

**五桶(capacity 顶层,封闭集):机器 / 硬件 / 手 / 脑的机制 / 账号。**

**"脑的机制"桶次层功能域(前期写死一套,不做成可配置)**:

| 功能域 | 落什么 |
|---|---|
| 调度·编排 | cron 引擎 · workflow 引擎 · housekeeping |
| 知识·存储 | notebook · kanban · memory |
| 接入·IO | 社交类(feishu/lark · social-media)· 信息类(agentgateway · info-interaction) |
| 路由·调用 | router(cli-proxy-api 模型路由) |

**边界(明确不在 infra):**
- `skill / mcp / plugin / profile` 资源种类 → **team**(team 的资源模型/物化管线管它们)。**infra 不碰 mcp。**
- 具体实例(用机制干的一件具体事)→ **项目**。
- **"手"拆两面**:执行 engine(CC / Codex / playwright = "哪些手")= **infra 产能**;
  角色/经验(cto/dev 的本事)= **team**。

## 4. 机制 vs 项目 + 毕业门

- **机制** = 常驻"能做"的能力;**项目** = 用机制做的一件具体事。
- **毕业门** = `system.yaml` 现成入选判据 **"换机必重建 / 坏了会疼"**:能力**建设中 = 项目**,
  **建成承重 = 基建**。
- **cron 切法**(最易混):引擎 = 机制;维护基底的 cron(doctor / heartbeat / notebook-backup)= **承重机制留 infra**;
  做业务的 cron(爬某飞书群喂项目 X)= **项目**。一句判据:**维护基底的机制留 infra,做业务的实例归项目。**

## 5. 定义维度:`system.yaml` 信封(k8s spec+status),升成能力注册表

- **保持信封**:`name / layer / area / critical / doctor / recovery`(现有条目一字不改)。
- **加 `category ∈ {机器, 硬件, 手, 机制, 账号}`**;机制项再带一个功能域标(复用/映射现有 `area`)。
- **硬件 / 账号必进 `system.yaml`**(创始人定,统一一个注册表,不开 companion)。非容器项用
  `doctor.check: declared`(doctor 对 `declared` 返回 `skip`,**不会误报**)。

## 6. 组织维度:两个组织,永不合并(这是最容易理不清的地方)

**infra 有 1 个定义维度 + 2 个组织维度,别塞进一棵树:**

| | 组织 A · 产能视角 | 组织 B · 拓扑视角 |
|---|---|---|
| 给谁 | **创始人**(cockpit 一瞥) | **doctor / 恢复** |
| 按什么切 | `category`(五桶)× 机制内功能域 | 现有 `layer`(L0 宿主 → L4 数据)+ 依赖 |
| 待建/已有 | 待建(读面) | **已有**(system.yaml) |

**同一批原子,`system.yaml` 存一次(每条带 `category` + `layer` + `area`),两个读面各投各的**——
产能读面按桶投给 cockpit,拓扑读面按层投给 doctor。这是 ADR-0065"一实体多切面"在 infra 内部的复用。

## 7. 需求 / 交付

1. **ADR**:把这套抽象**冻进档案**(定位 + 五桶 + 功能域 + 机制/项目毕业门 + system.yaml 升级 + 双组织)。
   **extends ADR-0058,不 supersede。**
2. **摸排 + 构建实体**:recon 现有系统,把五桶实体**填进 `system.yaml`**(现有组件加 `category`;
   补齐 硬件 / 手 / 账号 / 社交·信息类机制)。这是本线的主体工作量。
3. **声明读面**:`infra/ops/` 里一个**声明的**结构化 capability digest(暂名 `infra_view`),产出 §9 契约。
   零件现成(`doctor.py` 的 `check_*`/`run_check` 已产 ok/red/skip;`gen-system-view.py` 已会遍历)。
   这是 cockpit **唯一入口**;声明为公开 API 即可——**改 dumper 去调它的动作不在本线**(归当前窗口)。

## 8. 硬约束(不损毁既有功能 —— 逐条守住)

- `doctor.py` 的漂移检测 + lark 告警循环 **不动**(新类走 `declared` / 新 check 类型,旧分发不变)。
- `gen-system-view.py`(README 全景)**不动**(遍历条目,新条目自然出现)。
- **入选判据仍是闸**:硬件 / 账号也只登记**承重**项,防止 system.yaml 被琐碎项灌水。
- 全 **additive**;现有条目一字不改;readers 忽略未知键。

## 9. 契约(读面必须产出的 cockpit 侧 read-model)

每个能力原子,两组字段(跨全部异构基建**同构**):

```
说明书(静态)   what · category · 功能域(机制) · layer · declared_in · recover_how
管理指标(存量)  存量 presence · 健康 ok/red/skip · 关键度 critical · 新鲜度 freshness
```

按 `category`(+ 机制功能域)分组。**这份契约是 cockpit 基建 tab 的 read-model**;当前窗口按同一份契约
设计前端,两边对齐——你不要擅自改字段,要改先回私域对齐。

## 10. Recon 头启动(CC 已摸的,省你冷启动 —— 起点非终点)

现有 `system.yaml` 组件按五桶初步归位(你去核实、补全、修正):

| 桶 / 功能域 | 现有组件(system.yaml) | 待补 |
|---|---|---|
| 机器 | `l3-host` · `windows-vps` · 大脑主机(compose 栈所在) | 北京公网机 |
| 手 | `playwright-mcp` | **CC / Codex(未登记)** |
| 机制·调度编排 | `hermes-native-cron` · `host-cron-{doctor,learning-heartbeat,notebook-backup}` · workflows(7 defs) | |
| 机制·知识存储 | `silverbullet`(notebook)· `kanban-db` · `hermes-home`(memory)· `records-*` | |
| 机制·接入IO | `lark-mcp`(社交/feishu)· `agentgateway`(信息)· `otel-ingest` · `derper`/`happy-relay`(relay) | |
| 机制·路由调用 | `cli-proxy-api`(router) | |
| 账号 | `router-config`(provider keys) | lark 凭证 · 各类**额度** |
| 硬件 | —— | **全待补**(录音贴片等物理设备) |

**社交/信息类基建元的老家**去这些地方摸:`external/connectors`、`external/gateway`、
`docs/design/info-interaction*.md`、`brain-mcp/native/*`。

## 11. 留你详设的 open questions(在 worktree 里定)

- `category` 与现有 `area` 的映射表(**别改 `area`**,映射即可,免得动 doctor/gen-system-view 的分组)。
- 功能域标是**新字段**还是**复用 `area`**?
- 硬件 / 账号的 `declared` 条目最小字段(无 doctor check 时,怎么表达"在不在手上 / 还有没有额度")。
- **手(CC/Codex)作为产能怎么声明**(登记"有这类执行 engine",不是登记实例)。
- **brain core 运行时**(`hermes-agent` / `brain-mcp` / `brain-mcp-orchestrator`)——算一个"机制",
  还是所有能力隐式坐落其上的**基底本身**?(定它归哪很影响五桶的完整性。)

---

> 交接纪律(同 `CLAUDE.md` 跨机协作标准):本文是唯一契约,你**只 pull 最新、照做**;对抽象/契约有异议
> 先回私域(创始人 / 主控 CC)对齐,别在本线擅改安全内核或既有功能。
