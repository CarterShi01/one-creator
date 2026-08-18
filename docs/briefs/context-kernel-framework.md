# Contexture —— 一个与业务无关的声明·编译·投影框架

> **状态:设计草案,未落地。** 本文描述的是**提议中的**形态,不是系统现状。
> 系统现状见 [`docs/design/`](../design/README.md)。
>
> 框架已立仓:[Contexture](https://github.com/CarterShi01/Contexture)(pre-alpha)。
> 目标:抽一层纯技术框架,`domain/` `team/` `infra/` `distribution/` `agent-profile/` `brain-mcp/kernel`
> 全部**建立在它之上**;OC 降为它的**第一个应用方**;框架最终开源(英文)。
> 调研背景见 [`../research/context-oo-framework-oss-landscape-2026-08.md`](../research/context-oo-framework-oss-landscape-2026-08.md)。

---

## 0. 一句话

**gRPC 让你声明一次接口,编译出 N 种语言的桩;这个框架让你声明一次能力与上下文,
编译出 N 种接收者的面**——而接收者既包括 Claude Code / Codex / MCP 客户端,**也包括人**。

框架的中心不变量只有一条:**每一段的产物都是确定性字节,声明与现实对不上就编译失败。**

---

## 1. 类比落准

| gRPC | Context Kernel | 现状对应 |
|---|---|---|
| `.proto` IDL | **Declaration** —— 一份被人写下的真相 | `Manager` + 七装饰器 / `domain.yaml` / `roster.yaml` / `machines.yaml` / `targets/*.yaml` |
| `protoc` | **Compiler** —— discover → reflect → close → serialize | `domain/compiler/` 四步 |
| 各语言桩代码 | **Projection** —— 每个接收者一份 | `.claude/skills/…` 文件树 / MCP 工具面 / ContextPack / 状态栏 |
| 线协议(HTTP/2 + protobuf) | **不自己发明**:MCP · Agent Skills · A2A · AG-UI | `distribution/` 消费,`brain-mcp` 提供 |
| grpc runtime(拦截器/超时/鉴权) | **Surface Runtime** —— approval 闸 · scope 闸 · 披露预算 · 审计 | `brain-mcp/kernel/boundary/` 十三个模块 |
| ——(gRPC 没有) | **能力矩阵 + 事务安装** —— 第三条腿 | `distribution/targets/*.yaml` + `apply/transaction.py` |

MVC 那一侧的类比要换个词:框架给的**形状**是三段,每段各守一道门——

```
Truth ──closure gate──▶ Surface ──approval gate──▶ Projection ──capability gate──▶ Receiver
声明的真相              目标无关的 IR             按接收者裁剪的产物
```

**这三段 + 三道门就是框架的全部。** 其余都是它的实例。

---

## 2. 五个内核原语

### 2.1 `Declaration` —— 被人写下的一份真相

每份声明必须携带且只携带:

| 字段 | 语义 | 现状证据 |
|---|---|---|
| `ref` | 逻辑身份 `scheme://parts`,**永不含实现绑定** | `domain/refs.py:34` `LogicalRef` |
| `title` / `summary` | 给人和给 agent 的一行 | `DomainDefinition` `domain/definition.py:42` |
| `truth` | 字节住哪:`kind` + `owner` + `paths` | `TruthSpec` `domain/definition.py:12` |
| `owns` / **`does_not_own`** | 正空间与**负空间** | `Manager.__owns__` + `memory/domain.yaml` |
| `members` | 它声明了哪些成员(§2.2) | `DomainSurface.{objects,operations,resources}` |

两条硬纪律,已在代码里成立、要升为框架契约:

- **声明源可被发现而不导入消费者**(`domain/compiler/discover.py`)。这让编译轻量,不会因某个声明的运行时依赖而整体失败。
- **`ref` 不许泄漏实现**:`domain/refs.py:16` 的 `_FORBIDDEN_PARTS` 已经在挡 `claude-code` / `hermes` / `endpoint` / `token`。
  ⚠️ 但它今天**硬编码了 OC 的手名**——框架里这必须变成应用方注入的策略(见 §6)。

### 2.2 `Member` —— 类成员对象,以及**真正的"派生"轴**

设想里的"派生类"该落在这里:**框架给成员的基类,应用派生出自己的成员种类。**
不是"角色 A 继承角色 B"。

框架内建四种成员基类,全部共享同一组元字段
`(ref, source_name, kind, schema + schema_digest, visibility, status)`:

| 成员基类 | 独有字段 | 现状 |
|---|---|---|
| `ObjectMember` | 对象 schema | `ObjectSurface` `domain/surface.py:17` |
| `OperationMember` | `input/result schema` · `effects` · `risk` · **`approval`** · `writes` · `validators` · `precondition` | `OperationSurface` `domain/surface.py:24` |
| `ResourceMember` | `uri_template` · `media_type` | `ResourceSurface` `domain/surface.py:45` |
| `ContextMember` | `purpose` · `when_to_read/write` · **`audience`** · **`budget`** · `access` | `ContextSource/Sink/Channel` `domain/context.py:114+` |

应用派生自己的种类,已有三个现成例子——**它们今天各自手写了一遍,正好证明基类是缺的**:

- `infra` 的 `Assertion`(probe 七种 kind + severity)与 `Procedure` —— 独立成一级对象,所以一个节点可挂 0..n 条;
- `team` 的 `Binding`(`give` + `select`);
- `distribution` 的 `Capability`(`native` / `emulated` / `unsupported`)。

**`approval` 是成员自己的声明,不是调用方的选择。** 四档
(`none` / `authenticated-principal` / `writer-has-workitem-scope` / `explicit-human-confirmation`)
在框架里降为**三档 + 一个应用可扩展的 scope 档**——
`writer-has-workitem-scope` 是 OC 业务词,框架只认 `scoped:<应用定义的 scope 名>`。

### 2.3 `Selector` —— trait 附着与特异度(替代继承)

`team/resolver.py` 抽出来即是框架原语,零业务依赖(stdlib + yaml):

- **闭集维度登记**:每个维度的合法值必须先声明,typo 即编译失败(`labels.yaml`)。
- **选择器代数**:K8s label selector + 布尔组合 + `~` 子树匹配(层级树活在 label 里,**零父指针**)。
- **特异度裁决**:`_specificity` —— 匹配多条时更具体的赢,所以能"铺一条全局默认 + 单点覆盖"。

⚠️ **不要把它换成类继承。** 上下文与提示词是**拼接**的,不是**覆盖**的;
而 `division` 本来就多父可达,单继承会卡住、多继承要自己实现 MRO。
若确需 `extends`,限制成单父、浅层、**只继承默认值,禁止继承 `ContextMember`**——
成员必须在本类显式声明,否则披露预算不可静态计算,而"可静态计算"正是框架的卖点。

### 2.4 `Receiver` —— 框架的核心发明:人和 agent 是同一个轴

**今天 OC 用两套互不相识的机制表达同一件事:**

| | 表达"给谁、能给多少" | 住哪 |
|---|---|---|
| 人 vs agent | `ContextEnvironment.receiver` + `budget`(硬夹 0–64) | `domain/context.py:304` · `brain-mcp/app/context_compiler.py:28` |
| claude-code vs codex vs hermes | 十三项能力 × `native`/`emulated`/`unsupported` | `distribution/targets/*.yaml` |

**这是同一个抽象的两次实现。** 框架把它们合成一个:

```
Receiver = (identity, capability_matrix, budget, visibility)
```

- **人**就是一个 receiver,其能力矩阵里 `mcp_registration: unsupported` · `human_status: native`;
- **claude-code** 是一个 receiver,`mcp_operation_filter: unsupported` · `session_refresh: unsupported`;
- 投影到任一 receiver 都产出一份 **`Projection`,它自报 `degradations`**——
  `InstallationPlan.degradations`(`distribution/model/installation_plan.py:19`)已经有这个字段,只是今天只有分发侧用。

两条随之而来的纪律:

- **不取交集,也不假装支持。** 三个目标的"同会话刷新"全写 `unsupported`——
  一个 `unsupported` 是一条待办,一个假装的 `native` 是用户迟早会撞上的谜题。
- **预算由编译器夹,不由调用方给。** 否则"有界"只是个说法。
  字节层预算工具(`brain-mcp/kernel/boundary/disclosure_budget.py`)必须被读面与 context pack **共用**,
  这样"一次给多少"在两处是同一个答案。

**渐进披露不是一个功能,是"投影到低预算 receiver"的自然结果。**
L0/L1/L2 三层今天靠人手标 `tier` —— 框架里它应当从
`ContextMember.budget` + `Receiver.budget` **推导**出来。

### 2.5 `Compiler` + `Gate` —— 确定性与漂移门

```
discover  找声明,不导入消费者
   ↓
reflect   typed 源与 schema'd YAML 源 → 同一组 Member
   ↓
close     跨声明闭包检查:每个引用必须指向真实声明过的东西
   ↓
serialize 确定性字节 + content_digest / source_digest
   ↓
project   按 Receiver 裁剪 → Projection(语义,无字节)
   ↓
render    Projection → 目标原生字节(第二个指纹)
   ↓
apply     带回滚的事务 + 拥有清单
   ↓
reconcile 体检
```

三处已经验证过的关键设计,直接升为框架契约:

1. **`close` 是编译期该做的检查。** `domain/compiler/catalog.py:17` 读 storage 地址簿,
   校验每个 `storage://` 引用都真实存在——声明之间的交叉引用必须闭合,不闭合就在编译这一刻挡下。
   框架版:**应用注册一张或多张"地址簿",框架负责闭包**,不关心地址簿里是什么。
2. **语义与字节分离,两个指纹。** `InstallationPlan` 里没有文件内容;`RenderedTree` 才有。
   这样"改渲染模板"不会看起来像"改业务"。
3. **`--check` 即门。** 重编一遍、字节比对,不一致就红。因为序列化确定性,门可以是简单比对而不是语义 diff。

---

## 3. 三条腿

| 腿 | 干什么 | 现状对应 | 开源 |
|---|---|---|---|
| **compile** | 声明 → IR → Projection | `domain/` + `agent-profile/` | ✅ |
| **runtime** | 把 Surface 经协议提供出去,带四道闸 | `brain-mcp/kernel/`(6723 行) | ✅ |
| **distribute** | 把 Projection 装进目标生态 | `distribution/`(3632 行) | ✅ |

**local 模式 = compile + distribute(产物落成目标原生文件);
service 模式 = compile + runtime(同一份产物经 MCP/HTTP 提供)。**
**不是两套实现**,是同一份编译产物的两个消费端——这个结构今天就成立。

runtime 那四道闸(`brain-mcp/kernel/boundary/`)是框架件,不是 OC 件:
`ingress`(入参与路径穿越)· `scope`/`viewer`(可见性)· `admission`(approval)· `egress`+`disclosure_budget`(出参与预算)· `audit`。

---

## 4. 五个模块怎么重新落在框架上

| 模块 | 重新表达为 | 需要框架提供什么 |
|---|---|---|
| `domain/` | **框架本身的一大半**。`Citizen`/`Manager`/装饰器/编译器上移;九个公民留在 OC | `DomainDefinition` 从 `Manager.__init_subclass__` 里解耦成可插拔的 `Declaration` |
| `team/` | 一个**声明集** + 一个派生成员种类 `Binding`;角色成为 **Receiver 侧的 bundle** | `Selector` 原语 + 闭集维度登记 |
| `infra/` | 一个**只读声明集** + 两个派生成员种类 `Assertion` / `Procedure`;边全部派生 | 支持**零写口**的声明集 + 派生关系(边不是声明的) |
| `agent-profile/` | compile 腿的**投影器**:把 Member 投到"身份"这一类 receiver | 内容寻址 blob 发布物 |
| `distribution/` | distribute 腿 | 事务 + 拥有清单 + 能力矩阵(已有,需去业务耦合) |
| `brain-mcp/kernel` | runtime 腿 | 正经打包(今天靠 sys.path 平铺 import) |
| `brain-mcp/{app,domains,usecases}` | **留在 OC**,应用层 | —— |

**验收标准:`team` 和 `infra` 能只靠框架原语表达完,不需要框架为它们开特例。**
这两个形态差得最远(一个是 selector 匹配,一个是只读图零写口),
它们过了,框架的抽象就站得住。

---

## 5. 框架不许知道什么(负空间)

照 `does_not_own` 的规矩,框架自己也要写出来:

- ❌ **不拥有执行循环**。不做 planner、不做 agent loop、不做工具调用编排——那是 LangGraph/CrewAI/ADK 的地盘。
- ❌ **不发明协议**。MCP / Skills / A2A / AGENTS.md 已经是 Linux Foundation 治理的地基,框架做适配器,不做第 N 种格式。
- ❌ **不认识任何业务名词**。`workitem` `project` `goal` `hermes` 一个都不许出现在框架里。
- ❌ **不拥有存储介质**。只定义 Store 协议与地址簿闭包,不规定字节怎么存。
- ❌ **不做语义检索式披露**。检索是运行时召回,框架做的是编译期裁剪(两者可共存,但不是同一件事)。

**另有一条元规则要显式化:负空间必须可声明。** 今天这条规则在三处各实现了一遍——
`domain.yaml` 的 `does_not_own`、`labels.yaml` 的 `boundary_only`(加一个 tag 必须写明它标记哪条系统边界)、
`infra` 的**「没人看着」= 没有断言**(而不是一个 `monitored: false` 字段)。
框架应把它做成一等能力:**缺席是一种声明,不是一个空值。**

---

## 6. 两个最难的问题,OC 的现有代码已经答完了

**Q1:IDL 要不要语言中立?** —— 已答:**要,而且已经是了。**
`.gen/domain-surfaces.v2.json` 才是规范契约;typed `Manager` 与 `domain.yaml` 是**两个前端**,
收敛到同一个 `DomainSurface`(`domain/surface.py:53`)。
框架版照抄这个两层结构:**IR schema 是规范,typed API 是参考前端**——正是 `.proto` 与 protobuf wire 的关系。

**Q2:框架要不要管持久化?** —— 已答:**只定义端口,不定义介质。**
`Citizen(store=YamlList(...))` 已经是端口注入;`brain-mcp/kernel/storage_port.py` 是另一层端口。
框架给 `Store` 协议 + 三个参考实现(yaml 文本外科手术 / sqlite / file-tree),介质随便换。

---

## 7. 必须先拆掉的六处硬耦合(实测,非推断)

| # | 位置 | 问题 | 处置 |
|---|---|---|---|
| 1 | `domain/refs.py:16` | `_FORBIDDEN_PARTS` 硬编码 `claude-code`/`hermes`/`codex` 等 OC 手名 | 变成应用注入的 `RefPolicy` |
| 2 | `domain/manager.py:270` | `__init_subclass__` 强制 `DomainDefinition` 类型 | 换成 `Declaration` 协议 |
| 3 | `domain/store.py:22` | `REPO` 由 `__file__` 上溯两级硬算 | 换成注入的 root |
| 4 | `brain-mcp/kernel/application_surface_policy.py` | `APPLICATION_MUTATIONS` 是手写字典,里面全是 `team_upsert`/`workitem_ledger`——**业务泄进了 kernel** | 降为应用侧声明,kernel 只认协议 |
| 5 | `brain-mcp/kernel/*.py` | `import disclosure_catalog` / `import storage_port` 平铺,靠 sys.path | 正经打包成模块 |
| 6 | `distribution/` | import 了 `oc_project` / `project.governance` / `squad_policy` / `oc_mcp` | 上移为 target 声明或下沉回 OC |

另有非结构性成本:`team/` `infra/` `distribution/` 的注释与 YAML 说明几乎全中文,需英文化。
`domain/citizen.py` `domain/field.py` `domain/context.py` 已是英文,说明成本可控且路径已验证。

---

## 8. 分层与开源边界

| 层 | 内容 | 开源 | 规模估计 |
|---|---|---|---|
| **L0 kernel** | Declaration/Member/Selector/Receiver/Compiler + 四道闸 + 事务安装 | ✅ 全英文 | ≈ 10–12k 行 |
| **L1 stdlib** | 参考 Store(yaml/sqlite/file-tree)· 参考 target(claude-code/codex)· CLI · 一份 e2e 红绿例 | ✅ | ≈ 3–5k 行 |
| **L2 OC** | 九个公民 · roster/catalog 内容 · `brain-mcp/{app,domains,usecases}` · cockpit · infra 声明 | ❌ 私有 | 其余 |

---

## 9. 落地顺序(每步都可独立停下)

1. **先加闸,别先搬。** 给 `domain/` `team/resolver.py` `distribution/` `brain-mcp/kernel` 各加一条
   **import 白名单闸**(照 `tools/verification/check_domain_layout.py` 的做法),让"kernel 不许 import 业务"变成 CI 事实。
   **不动任何架构,却把 §7 的六处从推断变成实测清单,并防止新增泄漏。**
2. **统一 Receiver。** 把 `ContextEnvironment.receiver` 与 `targets/*.yaml` 的能力矩阵合并成一个类型,
   让"人"成为一个有能力矩阵的 receiver。**这是框架的核心发明,也是唯一必须新写的抽象。**
3. **让 role 成为 context host。** `team` 的角色实现 `ContextProtocol`——"类 = role"设想的落点。
4. **拆 §7 的六处硬耦合**,按表逐条,每条一个 PR。
5. **抽 L0 单仓,英文化**,带 `--check` 漂移门与红绿例。
6. **L1 + CLI,local 模式先行**;service 模式作为 `serve` 子命令后置。
7. **OC 反向依赖 L0** —— 做完这步才算"OC 建立在框架之上"。

---

## 10. 命名与定位

**定位句必须把它放在 agent 框架之下,而不是旁边:**

> A declaration-driven compiler for agent capability and context.
> You declare what a domain owns, what it can do, and what context it needs;
> it compiles that into bounded, receiver-specific surfaces — for any agent runtime, and for humans.
> It does not run your agents.

一旦被读成"又一个 agent 框架",就掉进红海了(LangGraph/CrewAI/ADK/OpenAI Agents SDK/cagent 已占满)。

名字待定,三个方向:
`Prism`(同一束真相,分出多份光谱——贴合 Receiver 投影)·
`Surfacer` / `surfc`(贴合核心产物)·
`ctxc`(贴合"context compiler",与业界正在成型的说法对齐)。

**外界最容易立刻理解的一句话**是分发这条腿:
"Ruler 把规则复制到 14 个 agent;这个框架**编译**到它们,带能力矩阵、事务与漂移门。"
