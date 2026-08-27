# oc-cockpit 前端 v2 · 详细设计稿 + 实施计划(交付给实现 model)

> **历史文档，已于 2026-08-27 被
> [`cockpit-web-query-architecture-snapshot-retirement-spec-and-plan.md`](cockpit-web-query-architecture-snapshot-retirement-spec-and-plan.md)
> 取代。** 本文的 Data Bus、`CockpitSnapshot`、`/api/cockpit`、独立 `oc-cockpit` 仓与“唯一契约”声明均不再有效；
> 仅保留为产品演进记录，不得作为实现依据。

> **这份文档给谁**:一个**逐步照做、不做设计判断**的实现 model。你(实现方)按 §9 里程碑顺序
> 一步步做,**只实现本文写死的东西**;遇到本文没规定的设计选择,**停下来回问,不要自己发明**。
> **实现落点**:`oc-cockpit` repo(独立,非 one-creator)。本文是设计权威 + 唯一契约。
> **可视化参照**:[`oc-cockpit-frontend-v2-mockup.html`](./oc-cockpit-frontend-v2-mockup.html)。
>
> **权威源**:`docs/design/opc-cockpit.md`、ADR **0062/0063/0065**、本仓 `docs/briefs/infra-*`、
> `docs/briefs/thread-b-team-memory-*`。read-model 契约(§3)是三条 worktree 对齐的接口,**不许擅改字段**。
>
> **当前交接状态(2026-07-25)**:本 worktree 只保存设计契约与 mockup;本机
> `/home/claude-user/workspace` 未发现独立 `oc-cockpit` repo。开始 M0 前先 clone/create `oc-cockpit`,
> **不要把前端实现代码落进 one-creator**。

---

## 0. 三条不可破的法则(违反即返工,先背下来)

1. **注意力压缩(恒定尺寸)**:tip 尺寸 = 创始人带宽,**恒定**。默认**只显示越过注意力阈值的东西**,
   **绝不铺库存**。计数**只给异常**(有事找你),**永不显示"我有 N 个"这种存量数**。系统再大,第一屏不变大。
2. **只投影不持真相**:前端只读 `/api/cockpit` 的 read-model,**不写任何真相源**。动作按钮**路由**到既有
   控制面(见 §8);唯一的"写"是 team/memory 的**意图提交**(不是直接改真相)。
3. **消息浮在三域之上(分层,非平级)**:消息 = 首页/注意力基地;项目·团队·基建 = 三个真相域。
   视觉上消息在上、三域在下,**不是四个并排 tab**。

---

## 1. 设计定位

oc-cockpit 是超级个体上下文操作系统的 **tip**:在恒定带宽上感知无界底层、并对它做事。PC 版(本文)=
带宽宽、大屏、信息密集但**经压缩**。默认落地 = 消息(act-first)。

---

## 2. 信息架构(v2 · 分层)

```
┌ 顶栏(取景框,横跨全局,两种节奏分离) ──────────────────────────────────┐
│  [战略·慢]  焦点:主线 · 本周≤3 · 不做       [⌘K omnibox]      [运营·快 弱化] 新鲜度·意图·主题 │
├────────────┬───────────────────────────────────────────────────────────┤
│ 左栏(两区) │  主区(随选中项)                                          │
│            │                                                          │
│ ▸ 首页·消息 │  消息首页 = 一条按严重度合并的"现在需要你"流               │
│   (强调,默认)│   [筛选 pills:全部·决策·早报·工作流·基建·成本]            │
│  ── 真相域 ──│   card(severity 排序)… + "还有 N 条较低优先级 →"(折叠)  │
│ ▸ 项目      │                                                          │
│ ▸ 团队      │  项目/团队/基建域 = 潜入底层(默认只显示需要你的,存量进搜索)│
│ ▸ 基础设施  │                                                          │
└────────────┴───────────────────────────────────────────────────────────┘
   Bot = ⌘K 召唤式 command palette(问系统 + 导航),不常驻
```

**左栏两区**:第一区只有 **首页·消息**(视觉强调、默认选中);一条分隔标签 **"真相域"**;第二区
**项目 / 团队 / 基础设施**。域导航项**只在有异常时挂一个红徽标**(数字=需你处理的条数,颜色=最高严重度),
**无异常不挂任何数**。

**顶栏两节奏**:左侧"焦点"是**战略慢变量**,用正常 ink、稳定不闪;右侧"新鲜度/意图/主题"是**运营快变量**,
用 muted、更小字号,**视觉上明显弱于焦点**——取景框要稳。

---

## 3. Read-model 契约(TypeScript · 脊柱 · 不许改字段)

前端**只消费**这个结构(来自 `GET /api/cockpit`)。infra 域由 infra worktree 的读面填充,intents 与
项目 memory 由 team/memory worktree 填充——**字段是三方接口,改字段先回私域对齐**。

```ts
interface CockpitSnapshot {
  generated_at: string;                 // ISO;新鲜度"什么时候"
  refreshed_by: "dumper" | "manual";    // "谁刷的"
  sources: Record<string, { ok: boolean; detail?: string }>; // 逐源存活;任一挂只标它 ok:false
  focus: FocusFrame;
  messages: MessageItem[];              // 注意力甲板;后端已按 severity desc 预排
  projects: ProjectGroup[];
  team: TeamSummary;
  infra: InfraGroup[];
  intents: IntentStatus[];
}

interface FocusFrame { mainline: string; weekly: string[]; notdoing: string[]; }

type Severity = "critical" | "high" | "info" | "ok";
type MessageGroup = "decision" | "digest" | "workflow" | "infra" | "cost";
interface Ref { label: string; href: string; }

interface MessageItem {
  id: string;
  severity: Severity;                   // 排序 + 色条
  group: MessageGroup;                  // 次级筛选镜,不是主切分
  summary: string;                      // 四字段①:为什么现在要看
  evidence_ref: Ref;                    // 四字段②:证据在哪(inspect)
  action_ref?: Ref;                     // 四字段③:操作在哪(route)
  guide?: string;                       // 四字段④:到了做什么、完成回写什么
  origin?: { kind: "project"|"team"|"infra"; slug: string; label: string }; // 老家(指回)
  actions?: MessageAction[];            // approve/放行 等 → 路由控制面
}
interface MessageAction { label: string; kind: "approve"|"unblock"|"reject"|"open"; primary?: boolean; endpoint: string; }

interface ProjectGroup { key: string; label: string; projects: ProjectCard[]; }
interface ProjectCard {
  slug: string; title: string;
  category: string;                     // 创业实验/个人成长/知识/内容/基建
  substrate: "t0"|"t1"|"t2";
  attention?: { severity: Severity; note: string }; // 有才需你 → 驱动域徽标;无则默认不显示
  running: number; blocked: number; ready: number;  // 实例数;仅在项目下钻里显示,绝不进导航
  memory_ref?: Ref;                     // 项目 memory(team/memory 线)
}

interface TeamSummary { roles: number; divisions: { key: string; label: string; count: number }[]; }

type InfraCategory = "机器"|"硬件"|"手"|"机制"|"账号";
interface InfraGroup { category: InfraCategory; items: InfraCapability[]; }
interface InfraCapability {
  name: string;
  domain?: string;                      // 仅"机制":调度编排/知识存储/接入IO/路由调用
  layer: string; declared_in?: string; recover_how?: string; // 说明书(静态)
  presence: boolean; health: "ok"|"red"|"skip"; critical: boolean; freshness?: string; // 管理指标(存量)
}

interface IntentStatus { id: string; target: "team"|"memory"; label: string; state: "submitted"|"applied"; }
```

---

## 4. 组件树(每个组件的职责 + 关键 props)

```
<CockpitShell snapshot>                     // 拉 /api/cockpit,管全局态,布局 grid
├─ <TopBar>
│  ├─ <FocusFrame focus/>                   // 战略慢:mainline + weekly[] chips + notdoing[]
│  ├─ <Omnibox onOpen/>                     // 触发 ⌘K palette
│  └─ <SystemStatus generated_at refreshed_by intents/>  // 运营快,muted:新鲜度 + 意图两态 + 主题切换
├─ <LeftRail active onSelect>
│  ├─ <HomeNavItem active/>                 // 首页·消息,强调
│  ├─ <RailDivider label="真相域"/>
│  └─ <DomainNavItem key badge? />          // 项目/团队/基建;badge 只在有异常时(见 §7)
├─ <MainRegion active>
│  ├─ <MessageDeck messages/>               // active=home
│  │  ├─ <FilterPills groups active onPick/> // 全部/决策/早报/工作流/基建/成本
│  │  ├─ <AttentionStream items/>           // severity 排序
│  │  │  └─ <MessageCard item/>             // 色条 + summary + refs + actions
│  │  └─ <MoreCollapsed count onExpand/>    // "还有 N 条较低优先级 →"
│  ├─ <ProjectDomain groups/>               // 默认只显示 attention 项 + "全部项目(N)→"
│  ├─ <TeamDomain team/>
│  └─ <InfraDomain groups/>                 // 默认只显示 red/critical + 每类"查看存量→"
└─ <CommandPalette open onAsk>              // bot:input → /api/ask → answer + jumps[]
共享: <SeverityStripe severity/> <RefLink ref/> <StatePill state/> <FreshnessBadge/> <ExceptionBadge severity count/>
```

---

## 5. 设计 tokens(精确值,明暗双主题)

```css
/* 仪表盘冷板岩 + 单一青信号 accent + 语义色(与 accent 分离) */
:root {                     /* dark(主) */
  --bg:#0b0f14; --panel:#111823; --panel2:#151d29; --line:#222d3b; --line2:#2c3a4b;
  --ink:#e7eef6; --ink-dim:#a3b4c6; --muted:#67788b;
  --accent:#56cbe8; --accent-dim:#2b7f97; --accent-ghost:#12303a;
  --ok:#47b98a; --warn:#d69b3f; --crit:#e5646c;
  --ok-ghost:#10241d; --warn-ghost:#2a2114; --crit-ghost:#2c1518;
}
:root[data-theme="light"] {
  --bg:#eaeff4; --panel:#fff; --panel2:#f4f7fa; --line:#d9e1ea; --line2:#c6d2de;
  --ink:#15212e; --ink-dim:#43566a; --muted:#6a7b8d;
  --accent:#0e87ab; --accent-dim:#7cc4d6; --accent-ghost:#dcf0f5;
  --ok:#1f9d6b; --warn:#b57a1f; --crit:#cf3f48;
  --ok-ghost:#dff2ea; --warn-ghost:#f6ecd6; --crit-ghost:#f8e0e1;
}
/* prefers-color-scheme 亦要镜像上面两套(见 v2 mockup),data-theme 覆盖媒体查询 */
```

- 字体:`system-ui` 栈(UI)+ `ui-monospace` 栈(数据/时间戳/id/引用)。**不引 CDN 字体**(会静默回退)。
- severity → 色:critical=`--crit`,high=`--warn`,info=`--accent`,ok=`--ok`。**语义色 ≠ accent**,不混用。
- 间距 8px 栅格;圆角 10px(卡)/8px(控件)/999px(chip)。数字列用 `font-variant-numeric: tabular-nums`。

---

## 6. 每个组件的状态与边界(必须实现,别只做 happy path)

| 组件 | loading | empty | error / stale |
|---|---|---|---|
| Shell | 骨架屏(顶栏+两区轮廓) | —— | 拉取失败:整屏一条"快照拉取失败,重试" |
| FreshnessBadge | —— | —— | `generated_at` > 30min:变 warn 色 + "可能已过期";source 有 ok:false:角标"N 源失联" |
| MessageDeck | 卡骨架 ×3 | "此刻无需你处理 ✓"(空态是好消息,别报错) | 单组失败只影响该组 |
| DomainNavItem | —— | 无异常:不挂徽标(正常) | —— |
| ProjectDomain/InfraDomain | 骨架 | "无需关注项"→ 折进"查看全部/存量" | 某源失联:该域顶部一条 muted 提示 |
| CommandPalette | 输入后 "思考中…" | —— | /api/ask 失败:"没答上来,试试直接去 X" + 给个兜底跳转 |

---

## 7. 恒定尺寸法则 · 具体参数(把法则一落成代码)

- **域导航徽标**:`DomainNavItem` 仅当该域 `attention` 项数 ≥ 1 才渲染 `<ExceptionBadge>`;
  徽标数字 = 该数,颜色 = 该域最高严重度。**永不显示库存计数(项目总数/机制总数等)。**
- **消息甲板**:`critical` + `high` 全显;当可见项 > **12** 时,`info` + `ok` 折进 `<MoreCollapsed>`
  ("还有 N 条较低优先级 →");排序 = severity desc,同级按 `id`/时间。筛选 pills 只过滤,不改排序法则。
- **项目域**:默认只渲染 `attention != null` 的 `ProjectCard`;其余进 "全部项目(N)→"(点开才铺)。
  `running/blocked/ready` 只在单卡下钻里出现,**不进导航、不进默认列表**。
- **基建域**:每个 `InfraGroup` 默认只渲染 `health==="red" || critical` 的 items(异常优先);
  其余存量进该类 "查看存量(N)→"。
- **第一屏预算**:主区首屏主条目 ≤ ~7±2。多出来的一律"一次交互之外"(展开/搜索/bot),不铺在首屏。

---

## 8. API 契约

```
GET  /api/cockpit            → CockpitSnapshot(§3)。前端只读。
POST /api/ask  {q}           → { answer: string, jumps: Ref[], sources_used: string[] }
                               bot 只吃快照 + 公网 LLM,不回连私域(ADR-0063)。
POST /api/intent {target,payload}  → { id, state:"submitted" }   // team/memory 写意图(非直写真相)
POST <MessageAction.endpoint> {id, kind}  → { ok }               // approve/unblock/放行,路由既有控制面
```

初期后端可先返回**本地 fixture 快照**(§9 M1),前端照契约开发,不阻塞。

---

## 9. 实施计划(按顺序做,每步有验收;别跳步)

- **M0 脚手架**:Vite + React + TS + Tailwind + shadcn/Radix。落 §5 tokens(明暗双主题 + `data-theme` 覆盖)。
  搭 Shell 的 CSS grid(顶栏 + 左栏 214px + 主区)。验收:空壳明暗可切、无横向滚动。
- **M1 契约 + fixture**:把 §3 类型落成 `types.ts`;造一份真数据 `fixture.json`(用本仓 projects 注册表 /
  system.yaml / roster 的真值,别用 lorem)。验收:`tsc` 通过,fixture 符合类型。
- **M2 外壳静态**:`<TopBar>`(FocusFrame 两节奏分离 + Omnibox 触发键 + SystemStatus muted)+ `<LeftRail>`
  两区(首页·消息 强调 / 分隔"真相域" / 三域,徽标按 §7)。消费 fixture。验收:对照 v2 mockup 一致。
- **M3 消息甲板**:FilterPills + AttentionStream(severity 排序)+ MessageCard(色条/summary/refs/actions)+
  MoreCollapsed(§7 阈值 12)。验收:critical 永远置顶;>12 条时低优先级折叠;pills 只过滤。
- **M4 三真相域**:ProjectDomain / TeamDomain / InfraDomain,全部按 §7 恒定尺寸(默认只显示需关注项 +
  存量进展开)。InfraDomain 按 §3 的 category×domain 分组,渲染说明书 + 管理指标两组字段。验收:切换域不铺库存。
- **M5 Bot palette**:`<CommandPalette>`(⌘K 打开 / Esc 关 / 焦点陷阱 / 可键盘操作)→ `/api/ask` →
  answer + jumps[](可点跳转)。验收:键盘全程可用;答案区显示"来自快照,不回连私域"脚注。
- **M6 接后端 + 状态**:换 fixture 为 `GET /api/cockpit`;实现 §6 全部 loading/empty/error/stale。
  FreshnessBadge 按 `generated_at`/`sources` 变色。验收:断网/过期/空态都不白屏、不误报。
- **M7 主题·响应式·可达性**:明暗双主题都过对比度;窄屏优雅降级(左栏收起,不横向滚);
  键盘焦点可见、`prefers-reduced-motion` 尊重;所有交互元素有 focus 态。验收:Lighthouse a11y ≥ 90。

---

## 10. 给实现 model 的硬约束(don't-do,逐条守)

- **不加任何库存计数**(项目总数/机制数/账号数…);计数只给异常(§7)。
- **不写真相源**;只 `GET /api/cockpit` + 规定的 POST(§8)。
- **不发明 read-model 字段**;数据缺就走空态(§6),不猜、不填假数据到线上。
- **消息不做成第四个平级 tab**;它在左栏第一区、与三域分层(§2)。
- **不引 CDN 字体/外部资源**;明暗双主题都要做;页面**无横向滚动**(宽内容自己内部滚)。
- **遇到本文没写死的设计判断,停下来回问**,不要自作主张。

---

> 交接纪律:本文 = 唯一契约,照做;对契约/字段有异议先回私域(创始人/主控 CC)对齐。
> 可视化参照见 [`oc-cockpit-frontend-v2-mockup.html`](./oc-cockpit-frontend-v2-mockup.html)。
