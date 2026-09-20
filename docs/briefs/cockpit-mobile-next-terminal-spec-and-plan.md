# Cockpit Mobile Next 极简终端：详细设计与执行计划

> **状态：Founder 已确认，可进入实施。**  
> **确认日期：2026-09-15。**  
> **当前代码基线：`82d0f450`（`feat: add mobile speech and push notifications`）。**  
> **现状权威：** [`docs/design/30-interfaces/cockpit.md`](../design/30-interfaces/cockpit.md)。  
> **可复用能力：** 当前合同见 [`docs/design/30-interfaces/cockpit.md`](../design/30-interfaces/cockpit.md)；实现期记录归档于 [`docs/research/mobile-voice-push-plan.md`](../research/mobile-voice-push-plan.md)。
> **本文性质：** 本文描述尚未落地的目标、迁移合同与逐阶段验收；实施完成后，应把稳定终态合并到
> `docs/design/30-interfaces/cockpit.md`，本文转为完成记录或明确标记历史。

---

## 0. 一句话决策

Cockpit 同时保留当前完整响应式 Web 和一个新的 Mobile Next：Mobile Next 只有“消息、对话、进行中”三个
底部入口，所有业务处理优先通过 Resident Hermes 的文字或语音对话完成；需要查看完整材料时，可临时穿透到
现有 PC 深链页面，并从统一兼容栏返回同一对话和同一业务上下文。

这不是把 PC 页面重新做成三张手机页面，也不是立即删除现有手机端。它是一条可回滚的渐进迁移：

```text
当前完整响应式 Cockpit（继续可用）
                    │
                    │ 独立入口、逐设备试用
                    ▼
Mobile Next
├─ 消息 ──────┐
├─ 对话 ◄─────┼─ 携带权威 context_ref
└─ 进行中 ────┘
       │
       └─ 查看完整材料 ─► 现有 PC 深链 Surface
                                  │
                                  └─ 全局兼容栏 ─► 返回同一对话
```

终局不是“两个前端永远并行维护”，而是 Mobile Next 逐渐覆盖手机高频旅程；旧页面只作为兼容深链存在，按真实
访问证据逐步缩小，最后在不再需要时退出手机路径。

---

## 1. 已确认的产品裁决

以下决策已经确定，实施方不得在开发中重新发明另一套方向。

### 1.1 两个产品使命不同

- **桌面 Web**：完整审阅、配置、比较、批量浏览、复杂图形和深度工作交互。
- **Mobile Next**：随身接收、询问、发令、跟进和快速确认。
- 手机不是桌面 Web 的缩小版；新 Web Surface 不再默认产生 Mobile Next Surface。
- Mobile Next 可以读取同一业务事实、调用同一后端能力，但拥有独立的信息预算和导航合同。

### 1.2 三个且只有三个一级入口

Mobile Next 的固定底部导航为：

1. **消息**；
2. **对话**；
3. **进行中**。

不设置“更多”，不把工作台、空间、知识、系统、自动化、团队、架构等桌面产品区塞回手机一级导航。

### 1.3 业务处理由对话承接

- 消息或 WorkItem 的首要处理路径是“带上下文进入对话”。
- 用户通过打字或语音表达处理意见和操作意图。
- 有后果的操作仍由闭集命令、权限、审批、幂等和 owner Module 执行，不能因为入口是自然语言就绕开原合同。
- 打开消息、打开 WorkItem 或进入对话本身都不是“处理完成”，不得产生隐式业务写入。

### 1.4 兼容深链暂时保留完整能力

- 过渡期内，现有 PC 深链页面在手机上继续按当前实现工作，包括已有的业务操作。
- 穿透页面必须显式显示“兼容页面”身份和“返回对话”入口，避免用户误以为它属于 Mobile Next 的稳定界面。
- 第一阶段不为几十个旧 Surface 增加只读模式；这会扩大迁移成本，也不帮助验证 Mobile Next 是否真正够用。
- 最终是否收窄、替换或下线某类深链，由实际访问、失败原因和对话能力覆盖率决定。

### 1.5 上下文跳转不建立新 Session

- 从消息或进行中进入对话时，继续使用用户当前的 Resident Hermes Session。
- 上下文附着在“下一次用户提交”上，不自动发送，不复制为第二条系统消息。
- 只有用户明确要求“新建对话”时才建立新 Session。
- 切换上下文不改变正在运行的 run，也不把旧 run 的批准或澄清请求迁移到新上下文。

### 1.6 “全部通过聊天”的准确边界

“全部通过聊天”指全部**业务写操作**优先通过对话完成。下列平台级交互仍可使用直接控件：

- 底部导航、返回和打开链接；
- 登录、退出和账户恢复；
- 按住录音、松开、取消、编辑转写和发送；
- 浏览器要求由用户手势触发的麦克风与通知权限；
- 网络故障重试、无障碍替代控件和紧急停止当前录音。

平台控件不能借机重新引入 Project 编辑、Task 控制、自动化管理或运行接管等业务按钮。

---

## 2. 目标与非目标

### 2.1 本计划目标

1. 在不破坏当前手机端和桌面端的前提下，交付独立 Mobile Next 入口。
2. 将手机日常交互收敛到消息、Resident 对话和活跃 Root WorkItem。
3. 让消息和 Root WorkItem 能以权威引用进入当前对话，并在处理后获得真实 receipt。
4. 复用已经合入的语音转写、TTS、Push、认证、Session、SSE 和权限体系。
5. 为现有 PC 深链提供统一进入、统一标识和统一返回机制，而不是逐页改造。
6. 建立使用证据和退出标准，使旧手机响应式 Surface 能够逐步而非猜测式下线。

### 2.2 本计划不做

- 不制作原生 iOS 或 Android App；继续使用安装型 PWA。
- 不复制 Resident Hermes，不创建 Mobile 专用 Agent、模型、会话事实或 transcript。
- 不把桌面 Workbench、Task DAG、Project 编辑器、Team 图谱或 System 页面重做成 Mobile Next 页面。
- 不允许浏览器把自然语言直接翻译成无权限约束的通用 HTTP/Tool RPC。
- 不把消息正文、Task 正文、凭据、机器路径或完整 prompt 放入 URL、埋点或通知正文。
- 不在第一阶段删除当前响应式实现、旧路由、旧测试或桌面 Surface。
- 不以“页面打开过”代替 owner Module 的完成、稍后、批准、拒绝或状态变更 receipt。

### 2.3 成功的产品表现

用户在手机上的绝大多数日常旅程应是：

```text
看到一条消息或一个正在进行的工作
→ 进入当前 Resident 对话
→ 说出判断、问题或命令
→ 必要时明确确认
→ 收到结果和权威回执
```

只有需要完整阅读、密集比较、图形理解、终端操作或高级配置时，用户才穿透到旧 PC 页面或转到真正桌面环境。

---

## 3. 现状基线与可复用资产

### 3.1 当前前端是同一套响应式 Surface

当前 `CockpitNextApplication` 根据相同 Route 选择 Today、Assistant、Workbench、Space、Knowledge、System 和
Operations Surface；手机只在 CSS 与 Floorplan 层折叠布局。当前手机底栏仍从完整导航中选择“消息、助理、
工作台、空间”，并用“更多”进入知识和系统。

这套实现继续作为兼容层，但不再是 Mobile Next 的组件来源边界。Mobile Next 不得通过给每个现有 Surface
继续添加媒体查询来实现。

代码基线：

- `cockpit/web-next/src/app/shell/CockpitNextApplication.tsx:68`：完整 Surface 分发。
- `cockpit/web-next/src/app/shell/CockpitNextApplication.tsx:122`：当前五入口手机导航。
- `cockpit/web-next/src/app/navigation/navigation.model.ts:20`：桌面完整业务导航。
- `cockpit/web-next/src/floorplans/floorplans.css:155`：当前手机布局折叠合同。

### 3.2 Resident Hermes 已具备正确主干

当前助理路径已经具备：

- principal 认证和 `assistant.use` 权限；
- Provider 原生 Session 与历史；
- 新 turn、活动 run、SSE、重连、stop、queue/steer；
- 与 run 绑定的 approval 和 clarification；
- 浏览器不能自由指定 profile、model、provider 或 toolsets；
- `action_target_ref` 的基础形态。

Mobile Next 应抽取并复用这些控制逻辑，不能另写一个简化但语义不完整的聊天客户端。

代码基线：

- `oc_app/modules/assistant/application/service.py:35`：认证、Session、turn 和 run 控制。
- `oc_app/modules/assistant/domain/model.py:11`：允许的目标引用与 run ownership。
- `cockpit/web-next/src/surfaces/assistant/chat-surface.tsx:103`：现有对话状态和 UI。
- `cockpit/panel/src/assistant.ts:1`：Panel 同源 relay。

### 3.3 语音和 Push 已经落地

`82d0f450` 已加入：

- 浏览器录音、服务端转写和可编辑草稿；
- Hermes 最终文字回复的 TTS；
- Web Push 订阅、静默时段、严重级别和失效清理；
- FounderSignal 到通知的筛选；
- Service Worker 通知点击深链。

Mobile Next 只需要改变呈现、入口和目标路由，不需要重新设计 SpeechProvider 或 PushProvider。

### 3.4 消息和运行事实已经存在，但投影需收敛

- `/api/overview` 已提供 Founder 消息与有限首页组合，可作为第一阶段消息来源。
- Task Surface 已以 Root Task 为上层事项，不需要在手机重新发明 WorkItem 身份。
- Runtime Center、Task execution 与 Project binding 已分别持有机器、Agent、Session 和执行配置事实。
- Mobile Next 的“进行中”需要一个薄的跨 owner 读投影，把这些引用组合为人可读摘要；它不是新的运行 authority。

---

## 4. 信息架构与界面合同

### 4.1 全局壳

Mobile Next 全局结构固定为：

```text
┌────────────────────────────┐
│ One Creator        在线/账户 │  最小系统栏
├────────────────────────────┤
│                            │
│ 当前 Tab 或兼容页面内容      │
│                            │
├────────────────────────────┤
│  消息  │  对话  │  进行中   │  固定三入口
└────────────────────────────┘
```

约束：

- 不显示桌面业务树、汉堡菜单、“更多”或版本型导航。
- 底栏遵守 safe area；所有直接控件至少 44×44 CSS px。
- 离线、身份过期和 Provider 不可达必须显式呈现，不能显示为“没有消息”或“没有进行中工作”。
- Tab 切换保留各自滚动位置、当前对话草稿和待发送上下文。
- Mobile Next 可以在桌面浏览器打开以方便测试，但它不因此成为桌面主产品。

### 4.2 消息 Tab

#### 4.2.1 内容预算

消息 Tab 只回答：

1. 现在有什么需要知道或处理；
2. 为什么现在出现；
3. 它来自哪个对象；
4. 下一步是进入对话，还是查看完整材料。

首期沿用 FounderSignal/Today 语义，默认排序为：等待用户、blocking、critical、high、最近更新。普通 update 可以
进入较低位置，但不能挤占需要人的事项。

#### 4.2.2 单条消息展示

每条最多展示：

- 严重级别与模式；
- 一行摘要；
- 一行 guide 或来源；
- 更新时间；
- 是否等待用户；
- “处理”主入口；
- “查看完整页面”次入口（存在合法内部深链时）。

不展示：

- 完成、稍后、恢复、批准、拒绝等直接业务按钮；
- 多层筛选器和桌面四个消息视角 Tab；
- 展开式完整证据、内部 payload 或全量来源健康表。

#### 4.2.3 处理语义

“处理”执行的是导航与上下文准备：

```text
message.ref
→ 校验为当前 principal 可见的 context_ref
→ 保存 MobilePendingContext
→ 进入 /m/chat
→ 等待用户打字或说话
```

它不得调用 `triage.mark`，不得自动构造“请处理这条消息”并发送，也不得创建 Session。

### 4.3 对话 Tab

#### 4.3.1 默认状态

- 恢复用户最近使用的 Resident Session。
- 若从消息或进行中进入，输入区上方显示待发送上下文。
- 上下文默认只作用于下一次用户提交；提交后成为该 turn 的受信 metadata，但当前上下文标签可以保留到业务
  完成，供连续追问使用。
- 用户可以清除或更换上下文；清除只是 UI 状态，不修改业务对象。

#### 4.3.2 输入

Mobile Next 的首选录音交互为：

1. 按下并保持开始录音；
2. 松开停止并提交转写；
3. 转写文字进入可编辑输入框；
4. 用户点击发送后才进入 Hermes；
5. 拖离/取消或无障碍替代按钮可以丢弃录音。

必须保留点击开始/点击停止的无障碍替代方式，不能让无法长按的用户失去语音能力。录音、转写、发送是三个
不同状态；转写成功绝不等于消息已发送。

#### 4.3.3 Session 合同

- 上下文切换继续使用当前 Session ID。
- Session 不存在或失去可见性时，明确提示并恢复可用 Session；不能静默创建一个同名替代会话。
- 活动 run 期间的新输入继续遵守 queue/steer 合同。
- 如果活动 run 的 follow-up 需要携带新 `context_ref`，必须扩展正式 Provider/assistant message 合同；禁止由浏览器
  把隐藏上下文拼成普通用户文本。
- “新建对话”可以作为用户明确说出的命令或低频账户动作，不放在主界面显著位置。

#### 4.3.4 审批与澄清

视觉上允许用户通过文字或语音回答，但安全语义不能降级：

- approval 必须绑定当前 `run_id + approval_id`；
- clarification 必须绑定当前 `run_id + clarification_id`；
- 闭集选择使用确定性短语映射，例如“仅这一次同意”“本会话允许”“拒绝”；
- 转写或输入含糊时要求用户明确重述，不交给模型猜测批准级别；
- 高影响动作仍先显示对象、影响、风险和将调用的 authority，再等待下一次明确提交；
- 成功后展示 owner 返回的 receipt，并重新读取相关消息或 WorkItem。

现有审批按钮在 Mobile Next 可以改为只读选择说明；兼容 PC 页面和当前完整 Assistant Surface 暂时保留原按钮。

#### 4.3.5 回复展示

Mobile Next 只优先显示：

- 用户消息；
- Hermes 最终回复；
- 简短运行进度；
- 待批准/待澄清；
- 操作结果和 receipt；
- 明确失败及恢复方式。

长 reasoning、完整 tool payload、token 计量和调试轨迹默认折叠或只在兼容页面查看，避免把手机对话重新变成
运行控制台。TTS 保留为辅助能力，不是完成 Mobile Next 的前置条件。

### 4.4 进行中 Tab

#### 4.4.1 对象单位

一条 Mobile WorkItem 等于一个 **Root Task**。DAG 子节点、attempt、Session 和 Agent step 都是 Root 的执行事实，
不能与 Root 并列成另一条顶层工作。

系统允许同时存在多个活跃 Root。页面突出最近或最需要用户的一个，但不能为了视觉简单而隐藏其他仍在运行、
阻塞或等待用户的 Root。

#### 4.4.2 纳入规则

进入“进行中”的 Root 至少满足一项：

- Root 或其有效执行节点为 running；
- 存在活动 Session/attempt；
- blocking/blocked；
- 活动运行等待 approval、clarification 或人工接管。

仅处于普通 ready/todo、没有活动执行且不等待用户的库存不进入。done/archived 不进入。

#### 4.4.3 排序

1. 等待当前用户；
2. blocking/blocked；
3. 正在运行且最近更新；
4. 其他仍有活动执行的 Root。

排序是读投影，不改变 Kanboard、Omnigent 或 Prefect 状态。

#### 4.4.4 卡片预算

每条最多展示：

- Root Task 标题和 ID；
- Project；
- 事项状态；
- 最近可信进展摘要；
- 当前机器；
- 当前 Agent；
- 运行/Session 状态；
- 是否等待用户；
- 最后观察时间；
- “继续对话”主入口；
- “查看完整页面”次入口。

一个 Root 同时有多个活动执行位时，UI 显示“2 个活动执行位”并列出精简 machine/agent 对；不得随意选择一个
冒充唯一执行者。

#### 4.4.5 空与故障

- 所有权威成功且没有符合条件的 Root：显示“当前没有正在进行的工作”。
- Task authority 失败：显示“任务事实不可达”。
- Runtime authority 失败但 Task 可达：仍显示 Root，机器与 Agent 标为“未知”，并标注部分来源不可达。
- `null`、缺字段和请求失败不得统一渲染为“无”。

### 4.5 账户与平台设置

账户、退出、通知和麦克风权限放在最小系统栏或一次性引导中，不新增第四个底部 Tab。

通知配置仍需满足浏览器的明确用户手势要求。它可以是账户面板中的系统级控件，但不能扩张为完整 System
Surface。用户拒绝权限后不循环弹出。

---

## 5. 路由与共存模型

### 5.1 为什么不用屏幕宽度选择产品

Mobile Next 和当前响应式 Cockpit 必须能够在同一部手机上同时访问。如果仅用 `max-width` 判断：

- PC 深链会被强制改写成 Mobile Next；
- 无法验证和逐步退出旧页面；
- “在手机坚持查看完整页面”的需求无法成立；
- 桌面缩窄窗口也会意外切换产品身份。

因此产品身份由**路径**决定，宽度只负责各自内部布局。

### 5.2 Mobile Next 路由

首期固定：

| 路径 | 含义 |
|---|---|
| `/m` | 消息 |
| `/m/chat` | 当前 Resident 对话 |
| `/m/work` | 活跃 Root WorkItem |

Mobile Next 使用自己的轻量路由解析，不进入现有 `frontend-core` Surface canonicalizer。桌面现有 `/?v=...` 合同
保持不变。

上下文不以正文形式进入 URL。`/m/chat` 的当前上下文保存在 principal-scoped client state，并只在正式 assistant
请求中作为受控 `context_ref` 发送。允许为了刷新恢复使用短 ID，但服务端仍必须重新授权和解析。

### 5.3 当前 Cockpit 路由

- `/` 与全部现有 `/?v=...` 继续挂载当前完整 `CockpitNextApplication`。
- 这些路由继续保持当前桌面与响应式手机行为。
- 第一阶段不修改 PWA `start_url: "/"`，所以已安装用户不会被突然切换。
- 进入默认切换阶段后，manifest 可改为 `/m`；旧安装与书签仍能访问 `/`。

### 5.4 兼容深链桥

从 Mobile Next 打开现有同源 Cockpit 深链前，写入：

```ts
interface MobileCompatibilityReturn {
  schema: "oc.mobile-compat-return/1";
  principal_scope: string;
  return_href: "/m/chat";
  context_ref: string;
  source_mobile_href: "/m" | "/m/chat" | "/m/work";
  target_href: string;
  created_at: string;
  expires_at: string;
}
```

存储首选当前浏览上下文的 `sessionStorage`，以保证刷新后仍可返回、不同 Tab 不互相污染。要求：

- `target_href` 必须是 canonicalized 的同源现有 Cockpit 路由；拒绝绝对外站 URL、协议相对 URL、控制字符和
  认证 hash；
- `return_href` 是闭集，不接受调用方任意 URL；
- principal 变化、退出登录、超时或结构版本变化时清除；
- 该记录只控制界面返回，不携带权限，不证明对象可见；
- 浏览器 Back 始终可用，兼容栏是稳定的显式返回路径；
- 兼容栏由顶层 ApplicationShell 渲染，不逐个修改 Surface。

兼容栏最小呈现：

```text
← 返回对话     兼容页面 · 完整 Web 工作面
```

返回时恢复 `context_ref`，但不自动向 Hermes 发送内容。

### 5.5 外部 Provider 页面

Workbench 的 Provider origin、外部文档或其他非 Cockpit 页面不属于同源兼容桥。它们继续使用现有安全 handoff；
返回 Mobile Next 依赖浏览器 Back 或重新打开 PWA。禁止为了统一返回而把 bearer、任意 return URL 或 Mobile
上下文发送到外部 origin。

---

## 6. 上下文协议

### 6.1 原则

Mobile Next 传递的是对象身份，不是浏览器拼装的 prompt：

```text
用户可见摘要 != 权威上下文
权威上下文 = context_ref + 当前 principal + 服务端重新读取
```

上下文必须满足：

- 可验证语法；
- 可按当前 principal 重新授权；
- 指向 owner authority 或受控组合读模型；
- 不允许任意文件路径、URL、模型名、profile、toolset 或 workspace；
- 对象已删除或失权时明确失败，不使用缓存正文继续行动。

### 6.2 首期引用类型

| 来源 | 建议引用 | 解析责任 |
|---|---|---|
| Founder 消息 | `message://founder-signal/{id}` | Founder Communication / Today 投影 |
| 外部信息消息 | `information://event/{id}` | Information Module |
| Root Task | `task://{project}/{root_task_id}` | Work/Task authority |
| Project | `project://{slug}` | Project Module |
| 运行 Session | `session://{provider}/{id}` | Runtime/Session adapter，按 owner 绑定 |

实际命名应与 owner Module 的现有 ref 约定对齐；表中字符串是实施合同方向，不授权重复建立对象表。

当前 `action_target_ref` 只允许 project、goal、area、task、memory、notebook、infra 和 team，需要扩展为更一般的
`context_ref`，并保留每种类型的独立 resolver 和权限检查。不能简单把正则增加几个单词后直接信任引用。

### 6.3 浏览器待发送状态

```ts
interface MobilePendingContext {
  schema: "oc.mobile-pending-context/1";
  ref: string;
  kind: "message" | "information" | "task" | "project" | "session";
  label: string;
  source_href: string;
  attached_at: string;
}
```

- `label` 只供显示，不参与授权或工具选择。
- 状态按 principal scope 分区；退出时清除。
- 用户草稿与 Context 分开保存，切换对象不覆盖已输入文本。
- 发送时把 `ref` 放入正式 API 字段；服务端返回已解析的安全摘要或错误。
- Session transcript 只记录 Provider 正常事件和对象引用，不复制 owner 正文成为第二份业务真相。

### 6.4 活动 run 中的上下文

现有 assistant follow-up 只接收 `message + mode`。实施必须选择并固化以下正式合同：

```json
{
  "message": "先暂停它，周五上午再提醒我",
  "mode": "queue",
  "context_ref": "task://one-creator/305"
}
```

OC App 重新校验 run ownership 和 context authorization，再交给 Resident Provider。Provider 不支持结构化 metadata
时，适配器可以在服务端生成受控上下文 envelope；浏览器不得拼接隐藏 prompt。

### 6.5 生命周期

- 选择对象：建立 pending context。
- 用户发送：context 绑定到本次 turn/follow-up。
- 连续追问：UI 可继续显示同一 context，服务端每次重新授权。
- owner receipt 表示对象处理完成：提示用户清除或自动退回无上下文，但不能只凭模型文字判断完成。
- 用户主动切换：新 context 替换旧 context，先保留原草稿并明确提示。
- 退出、换 principal 或失权：清除 context。

---

## 7. 数据与接口设计

### 7.1 总原则

- Mobile Next read model 是投影，不是 authority。
- Panel 可以做有界组合、输入收窄和错误翻译，但不持久化业务状态。
- OC App owner Module 继续负责认证、ACL、不变量、CAS、幂等和 receipt。
- 首期优先复用稳定查询；只有“进行中”所需的跨来源摘要缺失时才增加薄接口。
- API 返回每个来源的健康和观察时间，不承诺跨 Provider 原子快照。

### 7.2 消息读合同

首期可以从现有 `/api/overview` 映射，前端只消费下列 Mobile 视图：

```ts
interface MobileMessage {
  id: string;
  context_ref: string;
  severity: "critical" | "high" | "info" | "ok";
  mode: "action_required" | "update";
  blocking: boolean;
  summary: string;
  guide: string | null;
  origin_label: string | null;
  waiting_for_user: boolean;
  updated_at: string | null;
  legacy_href: string | null;
}

interface MobileMessagesPage {
  observed_at: string;
  sources: Record<string, { ok: boolean; detail?: string }>;
  messages: MobileMessage[];
}
```

如果 `/api/overview` 后续继续服务桌面而变化频繁，应把该映射下沉为版本化 `/api/mobile/messages`；不能让 Mobile
Next 再次被桌面页面字段牵着同步改版。

### 7.3 进行中读合同

建议新增版本化组合合同：

```ts
interface MobileExecutionPlacement {
  session_ref: string | null;
  state: "running" | "waiting" | "blocked" | "unknown";
  machine_ref: string | null;
  machine_name: string | null;
  agent_ref: string | null;
  agent_name: string | null;
  observed_at: string | null;
}

interface MobileRootWorkItem {
  context_ref: string;
  project_ref: string;
  project_slug: string;
  project_title: string | null;
  root_task_id: string;
  title: string;
  task_state: string;
  attention: "waiting_for_user" | "blocked" | "running" | "active";
  progress_summary: string | null;
  placements: MobileExecutionPlacement[];
  updated_at: string | null;
  legacy_href: string;
}

interface MobileWorkItemsPage {
  assembled_at: string;
  sources: {
    tasks: { ok: boolean; observed_at?: string; detail?: string };
    runtime: { ok: boolean; observed_at?: string; detail?: string };
    projects: { ok: boolean; observed_at?: string; detail?: string };
  };
  items: MobileRootWorkItem[];
}
```

`progress_summary` 只能来自已有可信执行摘要或结构化事件；没有时为 `null`，不能让 Panel 临时调用模型生成。

### 7.4 写合同

Mobile Next 除 assistant、speech、notifications、account/platform 外不直接调用业务 mutation。业务写路径为：

```text
Mobile composer
→ Assistant HTTP
→ Resident Hermes 的受控能力
→ owner Module API
→ receipt
→ Mobile query invalidation
```

这是一项前端产品约束，不是授权边界。即使浏览器隐藏所有按钮，OC App 仍必须逐请求授权。

### 7.5 Push 路由

订阅需要记录设备选择的体验目标：`current` 或 `mobile-next`。服务端仍按相同 FounderSignal 规则筛选通知，只改变
同源目标：

- current：保持现有深链；
- mobile-next：优先进入 `/m` 并定位对应消息，或进入 `/m/chat` 准备 context；
- payload 同时保留受控 `context_ref` 与合法 legacy href，通知正文不包含业务详情；
- 体验偏好属于订阅/设备，不是账户全局开关。

Service Worker 只打开服务端或本地闭集生成的同源路径，继续拒绝任意 URL。

---

## 8. 兼容页面策略

### 8.1 为什么暂时保留完整操作

第一阶段的目标是验证三入口和聊天控制是否足够，而不是同时改造全部旧 Surface。立即把旧页面改为只读会造成：

- 大量逐页权限和 UI 分支；
- 对当前手机用户的突然能力回退；
- 难以区分“Mobile Next 能力缺失”与“人为禁用了逃生通道”；
- 无法用真实访问判断哪些深链值得保留。

因此兼容页面短期保持当前完整功能，但不再承诺为新增桌面功能制作专门手机体验。

### 8.2 兼容身份

统一兼容栏应说明：

- 当前已离开 Mobile Next；
- 这是完整 Web 工作面；
- 某些操作更适合桌面；
- 可以一键返回之前的 Resident 对话；
- 当前携带的对象上下文是什么。

它不能遮挡原页面主要动作，不能改变原 Surface URL，也不能把原页面包进跨 origin iframe。

### 8.3 使用证据

只记录最小产品遥测：

- 来源 Tab：消息/对话/进行中；
- 目标 Surface ID；
- 进入、返回、停留区间；
- 是否因为 Mobile Next 缺少信息而进入；
- 是否在兼容页完成业务 mutation（只记录 action kind，不记录参数和正文）；
- 是否最终返回聊天。

不得记录消息正文、用户输入、Hermes 回复、Task 正文、文件路径、机器凭据或 Provider payload。

没有遥测基础设施时，可以先使用匿名聚合 audit receipt；不得为了本计划引入第三方跟踪 SDK。

### 8.4 下线判据

某类兼容深链只有同时满足以下条件才可从手机入口下线：

1. 对应高频业务动作已有 Hermes 闭集能力和端到端 receipt；
2. Mobile Next 能展示完成判断所需的最小事实，或 Hermes 能可靠读取并解释；
3. 连续观察窗口内使用量足够低，且没有高价值失败案例；
4. Push、书签和旧消息中的深链有明确迁移或稳定 fallback；
5. 桌面 Web 页面本身不因此删除；删除只针对手机入口/适配；
6. 回滚方式和支持文档已验证。

不得仅因维护成本主观较高就删除仍被真实旅程依赖的逃生页面。

---

## 9. 安全、隐私与可靠性

### 9.1 授权

- 所有 Mobile API 复用当前登录 principal。
- `context_ref` 每次发送都重新授权，client state 不授予访问权。
- Session、run、approval 和 clarification 继续校验 owner 与 pending ID。
- 兼容页隐藏/显示按钮不是安全边界，最终写授权仍在 OC App。

### 9.2 自然语言控制

- Hermes 只能调用编译/注册的业务能力；不存在“输入任意 HTTP 路径”工具。
- 高影响动作需要结构化预览和明确确认。
- 对“删除它”“都批准”“照旧处理”等作用域不清的表达必须澄清。
- approval choice 使用确定性映射，模型不能把情绪或近义表达升级为长期授权。
- owner 返回失败、CAS 冲突或 stale run 时原样上浮，不能让聊天文本伪装成功。

### 9.3 URL 与返回桥

- 只允许同源 canonical Cockpit href。
- 兼容返回状态有 principal scope、schema 和过期时间。
- logout、账户切换和 admission recovery 清除旧状态。
- 不接受外站 return URL，不把 token、Bearer 或对象正文放入 URL。

### 9.4 语音

- 原始录音和合成音频保持现有 no-store/不持久化约束。
- 转写文字在用户确认发送前只是本地草稿。
- 页面进入后台、录音取消或组件卸载时释放 MediaRecorder 和 media tracks。
- 长按手势失败时文字输入和点击式录音仍可用。

### 9.5 部分失败

- 消息失败不阻塞对话；对话失败不伪装消息已处理；进行中部分失败保留可确认的 Root。
- 返回兼容状态丢失时，旧页面仍正常工作，只退化为浏览器 Back。
- Mobile Next 发布失败时 `/` 当前 Cockpit 仍是完整逃生入口。
- 新接口必须有显式 unavailable/partial，而不是空数组掩盖故障。

---

## 10. 可访问性与交互细节

- 三个 Tab 使用语义化 `nav`，当前项使用 `aria-current="page"`。
- 长按录音不能只依赖 pointer 手势；提供键盘、Switch Control 和屏幕阅读器可用的开始/停止方式。
- Context Chip 读出对象类型、标题和是否将随下一条消息发送。
- 新消息、转写完成、运行状态和 receipt 使用克制的 live region，避免逐 token 打断 VoiceOver。
- 兼容栏先于旧 Surface 主内容进入焦点顺序，并提供“跳到页面内容”。
- 虚拟键盘打开时 composer 主动作保持可见；底栏不得与 composer 重叠。
- 支持 safe-area、动态视口、横竖屏和 320–430px 常见手机宽度。
- 所有时间展示用户时区，同时保留机器可解析的 `datetime`。
- prefers-reduced-motion 下取消录音脉冲之外的非必要动画。

---

## 11. 前端结构建议

目标目录形态：

```text
cockpit/web-next/src/mobile-next/
├─ app/
│  ├─ MobileNextApplication.tsx
│  ├─ MobileNextShell.tsx
│  ├─ MobileBottomNavigation.tsx
│  └─ MobileCompatibilityBridge.ts
├─ messages/
│  └─ MobileMessagesSurface.tsx
├─ chat/
│  └─ MobileResidentChatSurface.tsx
├─ work/
│  └─ MobileWorkItemsSurface.tsx
├─ context/
│  ├─ mobile-context.store.ts
│  └─ mobile-context.types.ts
└─ styles/
   └─ mobile-next.css
```

现有 `ChatSurface` 中的网络、Session、run、事件、approval、clarification 和 speech 状态应抽为共享 controller/hook：

```text
ResidentConversationController
├─ Current full Assistant Surface renderer
└─ Mobile Next minimal renderer
```

禁止复制整份 `chat-surface.tsx` 后分别修 bug。共享的是行为合同，不要求两个 renderer 共享桌面 Floorplan、Session
侧栏、EvidenceFooter 或 tool trace。

根应用先完成认证与 principal scope，再根据 pathname 选择：

```text
/m...  → MobileNextApplication
其他   → 现有 ApplicationShell
```

这项选择不依赖 user-agent 或 viewport。

---

## 12. 分阶段执行计划

每个阶段必须独立可提交、可验证、可回滚。除明确写出的默认切换阶段外，前序阶段不能改变当前 `/` 用户体验。

### M0：合同冻结与基线

工作：

- 合入本文；
- 记录当前 master、Web build、核心 UI contract、assistant、speech 和 push 测试基线；
- 建立 Mobile Next 路由、API 与 context ref 命名清单；
- 建立“当前 Web mutation → Resident/Hermes 闭集能力”的覆盖账本。

退出条件：

- 所有现有门禁仍绿；
- 每项桌面高频动作被标为 `supported / needs-tool / desktop-only-transition`；
- 没有未裁决的一级导航或 Session 产品问题。

### M1：独立路由与空壳

工作：

- 增加 `/m`、`/m/chat`、`/m/work` 路由识别；
- 新建 MobileNextApplication、三入口壳、网络状态和账户入口；
- 复用 AdmissionGate、principal scope、Preferences、PlatformBridge 与 query client；
- 保持 manifest `start_url: "/"`；
- `/` 和全部现有路由输出不得发生视觉或行为变化。

退出条件：

- 同一手机视口可分别访问 `/` 当前界面与 `/m` 新壳；
- 三 Tab history/back/refresh 正确；
- 未登录、会话过期、离线和恢复状态正确；
- bundle audit 证明进入 `/m` 不主动加载 Workbench/Graph/Team 等重型 chunk。

回滚：删除 `/m` 路由分支；当前产品无迁移数据。

### M2：消息 Tab

工作：

- 从现有消息权威映射 MobileMessagesPage；
- 实现注意力排序、部分来源状态和空状态；
- 实现“处理 → 准备 context → `/m/chat`”；
- 实现合法 legacy href；
- 移动页不调用 triage 或其他业务 mutation。

退出条件：

- blocking/critical/action-required 顺序稳定；
- 打开消息不产生写请求；
- 处理入口不自动发送、不新建 Session；
- 不可见消息 context ref 在服务端拒绝；
- 消息正文不进入 URL、日志或埋点。

### M3：共享 Resident controller 与极简对话

工作：

- 从现有 ChatSurface 抽取共享 conversation controller；
- 保持当前完整 Assistant Surface 回归；
- Mobile renderer 只展示核心 transcript、进度、interrupt、error、receipt 和 composer；
- 恢复当前 Session；
- 接入 pending context；
- 实现按住说话与无障碍替代方式；
- 保持转写可编辑且不自动发送。

退出条件：

- 当前完整 Chat 行为和 UI contract 不回退；
- Mobile 从消息进入后仍使用原 Session ID；
- context 只随用户提交进入正式请求；
- reload/断线恢复不创建重复 run；
- stop、queue/steer、草稿保护和 TTS 原有语义保持。

### M4：Context 协议与聊天式审批

工作：

- 将 `action_target_ref` 演进为类型化、可扩展、逐类型授权的 `context_ref`；
- 增加 message/information/session 所需 resolver；
- 为活动 run 的 queue/steer 增加结构化 context；
- 把 Mobile approval/clarification 的自然语言回答确定性映射到专用端点；
- receipt 后失效相应消息和进行中查询。

退出条件：

- 任意伪造或越权 ref fail closed；
- “同意”不能落到错误 run、旧 approval 或另一个 principal；
- 含糊批准不会执行；
- context 不是通过浏览器隐藏 prompt 传递；
- owner 失败、stale/CAS 冲突在聊天中如实呈现。

### M5：进行中 Root WorkItem

工作：

- 在 Task、Project、Runtime/Session 现有 authority 上实现薄组合查询；
- 只输出 Root Task；
- 支持一个 Root 多活动 placement；
- 实现等待用户/阻塞/运行排序；
- 卡片进入当前对话并携带 task context；
- 提供现有 Task、DAG 或 Workbench legacy href。

退出条件：

- 子 Task 不与 Root 并列；
- 多机器/多 Agent 不被压成虚假的唯一值；
- Runtime 不可达时 Root 仍可见且 placement 为未知；
- done/archived 和普通无活动 ready 不进入；
- 点击卡片不改变 Task 或 Session 状态。

### M6：兼容深链与统一返回

工作：

- 实现同源 href 校验与 MobileCompatibilityReturn；
- 在现有顶层 ApplicationShell 加统一兼容栏；
- 支持从消息和进行中穿透；
- 返回 `/m/chat` 时恢复 context 和草稿；
- logout、principal change、过期清理；
- 保持旧页面原有完整操作能力。

退出条件：

- 不需要修改每个 Surface；
- refresh 后仍能返回，状态缺失时可用浏览器 Back；
- 任意外站/协议 URL 无法成为 target 或 return；
- 在兼容页完成操作后返回聊天能读取新事实；
- 外部 Provider origin 不收到 Mobile return/context 数据。

### M7：Push、逐设备试用与最小遥测

工作：

- 为通知订阅增加 current/mobile-next 体验偏好；
- Mobile Next 设备的通知进入 `/m` 或准备 message context；
- 增加显式试用入口和设备级偏好；
- 记录兼容 Surface kind、进入/返回和 action kind 的隐私安全聚合证据；
- 编写用户迁移说明。

退出条件：

- 当前设备和 Mobile Next 设备收到各自正确深链；
- 通知正文继续不泄露业务内容；
- 拒绝权限、订阅失效和换账户正确；
- 遥测中没有消息、聊天、Task 正文或路径凭据；
- 关闭 Mobile Next 偏好即可回到 `/`。

### M8：默认入口切换

前置条件：

- 核心消息处理和 Root WorkItem 旅程在真实 iPhone 验收通过；
- 高频 mutation 的 Hermes 覆盖账本达到发布阈值；
- 兼容桥无阻断性故障；
- 当前完整手机端仍可作为明确 fallback；
- Founder 单独确认切换。

工作：

- 新安装 PWA 的 `start_url` 改为 `/m`；
- 已选择 Mobile Next 的设备恢复 `/m`；
- `/`、书签和现有深链保持；
- 运维 runbook 增加一键恢复 current 入口。

退出条件：

- 新安装和升级安装真机验证；
- Push、登录恢复、冷启动和离线壳正确；
- 失败时无需数据库回滚即可把 start_url/设备偏好切回 current。

### M9：证据驱动的旧手机适配退休

工作：

- 按 Surface 类型分析兼容访问与缺口；
- 高频只读材料可按需要增加 Mobile 摘要，但不得扩张一级导航；
- Hermes 已覆盖且低使用的手机业务按钮先停止推荐，再逐步隐藏；
- 最后删除不再需要的旧手机专用 CSS、五入口导航和 parity 测试；
- 桌面 Surface 与桌面验证继续保留。

退出条件：

- 满足 §8.4 下线判据；
- 没有 Push、书签、Handbook 或消息仍指向已删除手机入口；
- `docs/design` 已改写为真实终态；
- 本 brief 标记完成/历史，不与现状文档竞争。

---

## 13. 验证计划

### 13.1 纯合同测试

- `/m` 路由与现有 canonical route 相互独立；
- 三 Tab 闭集，禁止“更多”和桌面分支进入 Mobile nav；
- context ref 语法、类型 resolver 和 principal 授权；
- compatibility href 同源 canonicalization；
- return state schema、TTL、principal scope 和清理；
- Root inclusion/sort、多 placement 和 unknown 语义；
- approval/clarification 确定性短语映射。

### 13.2 组件与浏览器合同

至少覆盖 390px iPhone 视口和桌面测试视口：

1. 消息 → 当前 Session 对话 → 输入处理意见 → receipt；
2. 消息 → 兼容深链 → 返回对话；
3. Root WorkItem → 对话 → 连续追问；
4. Root WorkItem → Task/DAG/Workbench 深链 → 返回；
5. 活动 run 中附着新 context 并 queue/steer；
6. approval、clarification、拒绝和含糊回答；
7. 长按录音、取消、转写编辑、文字 fallback；
8. 断网、SSE 中断、恢复、页面后台和冷启动；
9. principal 切换后 context/return state 清除；
10. Push 从锁屏进入正确体验；
11. 兼容状态丢失仍可浏览和 Back；
12. 所有直接控件、VoiceOver、键盘和 reduced motion。

### 13.3 不变量探针

自动化测试应直接断言：

- Mobile Messages/Work 页面没有业务 mutation 请求；
- 打开对象不调用 mark/complete/snooze/approve；
- context ref 不出现在第三方请求；
- 语音转写不自动调用 assistant turn；
- context handoff 不创建新 Session；
- approval 必须调用专用端点且匹配 pending ID；
- `/m` 初始加载不请求 Workbench、Team、Knowledge、System 数据；
- 一个来源失败不把整个 Mobile 壳变成空白；
- current `/` 既有截图、Axe、路由和 action contract 保持。

### 13.4 真机验收

- iOS/iPadOS 16.4+ 主屏幕 PWA；
- Safari 普通 Tab；
- 麦克风首次允许、拒绝后恢复；
- 通知允许、拒绝、静默、测试和点击；
- 中文、英文和中英混合按住说话；
- 虚拟键盘下 composer 与底栏；
- App 切后台后恢复活动 run；
- PC 深链复杂页面的横向浏览和返回对话；
- 弱网下消息、聊天、WorkItem 各自部分失败。

### 13.5 发布门

每个里程碑至少通过：

- Web lint/typecheck/build；
- Panel build/tests（涉及 relay/组合时）；
- OC App module/domain/HTTP tests（涉及 context 或 work projection 时）；
- current Cockpit 核心 UI contract；
- Mobile Next 专属 smoke、Axe 和 route contract；
- release audit、service worker 与 manifest 检查（涉及 PWA 时）。

---

## 14. 操作覆盖账本

实施 M0 时建立下表并持续维护。状态含义：

- `supported`：Hermes 已能通过受控能力完成，并返回 owner receipt；
- `needs-tool`：owner API 存在，但 Resident 尚无安全闭集能力；
- `transition-only`：过渡期只能进入兼容页面；
- `desktop-only`：产品上明确要求深度桌面环境，不计划通过手机执行。

首批必须盘点：

| 业务动作 | 目标状态 | 说明 |
|---|---|---|
| 消息完成/稍后/恢复 | supported | 必须绑定消息 authority，不用 transcript 冒充完成 |
| 回复外部信息/交给 Officer | supported 或 needs-tool | 保留 delivery receipt |
| Task 查询、暂停、恢复、阻塞说明 | supported | 作用于 Root/目标 Task 的引用必须明确 |
| approval/clarification | supported | run 与 pending ID 强绑定 |
| 创建 Project/Task/DAG | needs-tool 或 transition-only | 先结构化预览，再写 owner |
| Session stop/queue/steer | supported | 继续使用原生 run 合同 |
| 自动化创建/修改/立即运行 | needs-tool 或 transition-only | 不在 Mobile 建管理页 |
| Project Intent/Document/Knowledge 治理 | transition-only | 复杂审阅优先桌面 |
| Team 治理、架构、基础设施 | desktop-only 或 transition-only | 不进入 Mobile 一级入口 |
| terminal/files/复杂执行现场 | desktop-only | 穿透 Workbench/Provider 或转桌面 |

默认入口切换阈值至少包括：消息处理、Task 日常控制、approval/clarification、Session 控制全部为 `supported`；其余
transition-only 必须有可见兼容深链。

---

## 15. 发布、回滚与运维

### 15.1 发布顺序

涉及后端合同的里程碑按以下顺序：

1. OC App schema/API/能力；
2. Panel relay/BFF；
3. Web 静态资源；
4. Service Worker；
5. 逐设备开启 Mobile Next。

新 Web 必须先探测 capabilities；后端未升级时保持 current 或明确 unavailable，不能发送旧服务无法理解的字段。

### 15.2 回滚

- M1–M7：隐藏 `/m` 入口或关闭设备偏好即可；`/` 不受影响。
- Push 目标异常：把订阅体验改回 current，不更换 VAPID key。
- context 协议异常：禁用 context attachment，保留普通 Resident 对话与兼容深链。
- work projection 异常：仅“进行中”显示不可达，不影响消息和对话。
- M8 异常：恢复 manifest `start_url: "/"` 和设备默认；不删除 Mobile 数据或业务 authority。

回滚不得删除 Session、Task、消息、通知订阅或 owner receipt。

### 15.3 观测

需要区分：

- Mobile 壳可用性；
- 消息来源健康；
- Resident Provider/stream 健康；
- context resolver 拒绝类型；
- Work projection 各来源健康；
- 兼容页进入/返回；
- Push 投递与目标体验；
- owner mutation receipt 成功/失败。

日志只记录 ref 的受控类型和脱敏 digest；不记录完整 endpoint、消息正文、录音、转写、聊天正文或 Task 正文。

---

## 16. 预期代码影响面

实施时预计涉及但不限于：

- `cockpit/web-next/src/app/bootstrap/main.tsx`：按 pathname 分发产品壳；
- `cockpit/web-next/src/app/shell/CockpitNextApplication.tsx`：兼容返回栏，不改变现有 Surface 分发；
- `cockpit/web-next/src/mobile-next/**`：新壳和三个 Tab；
- `cockpit/web-next/src/surfaces/assistant/chat-surface.tsx`：抽取共享 controller，保持完整 renderer；
- `cockpit/web-next/src/surfaces/assistant/speech-controls.ts`：长按交互所需生命周期复用；
- `cockpit/web-next/src/query/**`：Mobile messages/work/context contracts；
- `cockpit/contract/**`：版本化 Mobile read model；
- `cockpit/panel/src/**`：有界 Mobile 组合、relay 和兼容能力探测；
- `oc_app/modules/assistant/**`：类型化 context、follow-up metadata 和专用交互绑定；
- Task/Runtime 相关 owner API：只补 Mobile work 投影所缺的稳定读取，不迁移 authority；
- `cockpit/web-next/public/sw.js` 与 notifications：逐设备体验深链；
- `cockpit/web-next/ui-contract/**`：Mobile Next 专属合同与 current 回归；
- `docs/handbook/**`：试用、日常路径、兼容页面和恢复说明。

此列表是影响面，不授权把 Mobile 组合逻辑散落进所有 owner Module，也不要求在一个提交中完成全部里程碑。

---

## 17. 完成定义

Mobile Next 达到可默认使用状态，必须同时满足：

1. 三入口稳定，没有第四个业务入口或“更多”；
2. 消息和所有活跃 Root WorkItem 能进入当前 Resident Session；
3. context 由服务端按 principal 重新授权，不靠 URL 正文或浏览器 prompt；
4. 语音转写可编辑且不会自动发送；
5. 日常消息、Task、approval/clarification 和 Session 控制可以通过对话获得真实 receipt；
6. 需要复杂阅读或操作时可安全进入现有 PC 深链，并可靠返回同一对话；
7. 当前 `/` 完整 Cockpit 在迁移期继续可用；
8. Push、离线、身份恢复、弱网、VoiceOver 和真机 PWA 验收通过；
9. Mobile Next 不因新增桌面 Surface 被迫同步开发；
10. 旧手机兼容能力只按证据逐步退休，且每一步可回滚。

最终终态允许兼容深链逐渐归零，但本文不预先假设归零日期。真正的完成信号是用户无需离开消息、对话和进行中
就能完成手机场景，而不是工程上提前删除了旧页面。
