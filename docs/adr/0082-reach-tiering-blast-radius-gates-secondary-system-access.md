---
id: "0082"
title: "穿透分级 —— 按爆炸半径定二级系统通道:展示/内容/执行三档 · 执行档上公网的五条硬条件 · Cockpit 只存 surface ref"
status: accepted
date: 2026-07-31
deciders: [founder, architect]
tags: [security, exposure, topology, tailnet, iap, deep-link, cockpit, hermes-webui, blast-radius]
decision: "为「一个界面能被谁够到」新增一根与 ADR 0066 exposure 正交的轴:穿透分级(reach tier),按**被攻破后拿到什么**把每个界面判进 display(展示)/ content(内容)/ execution(执行)三档,判据是三问取最高命中档——能执行代码或持可复用凭据或能改 agent 未来行为=执行档;能写入会被人或 agent 消费的内容/状态=内容档;其余=展示档。通道随档位定:展示档可公网直达;内容档上公网必须叠身份代理(IdP+MFA),应用密码只做纵深;**执行档不上裸公网**,合法路径只有 tailnet ACL 直达与私域代理操作(BFF)两条,除非同时满足五条硬条件(公网侧只是转发面·零数据副本·单端口 ACL·应用层准入只持 hash·私域侧独立面门与逐调用审计且撤销 ≤10 分钟)。Cockpit 到二级系统一律只存 surface ref、由部署期 registry 解析成 URL,不由 LLM 合成、不携带凭据、目标不可达时不伪造可达链接。三档命名刻意不用 L1/L2/L3,因为 L0-L4 已被五层异构模型占用、L3 又已被 L3 承载机占用。"
why: "第一性:『跳转』只决定 UI 落点,决定不了『这台终端连不连得上』和『到了那边我是谁、能干什么』。ADR 0066 的 exposure 分的是**数据 scope**(逐项目 opt-in,回答『这个项目的正文能不能出境』),它判不了『hermes-webui 该不该上公网』——webui 不是一个项目,它是一个界面。缺了这根轴,系统只能靠个案拍板,于是出现两类可预期的事故:①『Cockpit 已经在公网 → webui 也可以』这种按位置而非按爆炸半径的错误类比;②`docs/remote-access.md` 这种早于北京暴露机与 ADR 0072 的旧 runbook 仍教人『改 nginx 指到 8787 + 设个密码』,被照着执行就会在核心机开公网口。而 Cockpit 公网面之所以成立,靠的从来不是『它是个 Web 界面』,是 ADR 0072 那套零业务逻辑·零数据副本·单端口 ACL·hash-only 准入·私域面门——把这五条抽成显式硬条件,既解释了 mcp 网关为什么可以在公网,也当场判死了 webui:它是执行本体、持 hermes-home 全量(含 CC 登录态)、挂 /workspace 与 team RW、认证是单因素静态密码、无面门无审计,五条一条不占。glue-only 下的正解也不是新造组件:tailnet 本身就是已在跑的身份感知代理,把终端拉进来比把服务推出去便宜一个数量级。"
design_refs: ["system-topology"]
project: "one-creator"
supersedes: null
superseded_by: null
depends_on: ["0062", "0066", "0072"]
related_to: ["0055", "0064", "0071", "0079", "0081"]
kanban: ""
---

# 0082. 穿透分级(按爆炸半径定二级系统通道)

> **一句话(Y-statement)**:在"Cockpit 要穿透到 Hermes WebUI / idea-factory / notebook / Dify 等
> 二级系统操作、而现有 exposure 分级只管数据不管界面"的 context 下,面对"哪个界面允许被谁够到"
> 的题,我们决定**新增一根按爆炸半径判档的穿透分级(展示/内容/执行)并把通道绑死在档位上**,
> 放弃"逐个界面临时拍板"与"按它现在放在哪来类比",以达成**判据可机检 · 执行档不因跳转需求
> 被顺手推上公网 · Cockpit 只出 ref 不出 href**,接受**执行档在非 tailnet 终端上摩擦仍在**,
> 且 **glue-only**(复用已在跑的 tailnet 与 admission,不引入新组件)。

## Context

### 1. 触发

WorkItem × Hermes 执行(ADR 0081)把细粒度 Card/DAG/Run 的操作面留在 Hermes WebUI,Cockpit 只看
业务摘要。于是"从公网 Cockpit 穿透到私域 WebUI"变成一道必须回答的题;同时 idea-factory 公网 API、
notebook、Dify 也各自在问"能不能直接跳过去"。

### 2. 现有分级不够用

ADR 0066 的 `exposure: private|public` 落在 `hermes-home/projects/<slug>/project.yaml`,门控的是
**数据 scope**——某个项目的 memory 正文能不能出境、公网的手能不能对它 deposit。它有三个判不了的东西:

- 判不了**界面**:webui / studio / notebook 不是项目,没有 `project.yaml` 可挂。
- 判不了**控制**:一个界面即使一条业务正文都不显示,只要能跑 shell 就是最高危。
- 判不了**通道**:`exposure: public` 说的是"内容允许出境",不是"该开哪种口子"。

### 3. 没有判据时,系统已经在往错的方向漂

- **按位置类比**:"Cockpit 已经在公网了,所以 webui 也可以"——这个推论把
  *零业务逻辑的转发面* 和 *持全部凭据的执行本体* 当成了同一类东西。
- **旧 runbook 仍在教危险动作**:`docs/remote-access.md` 教的是"改 nginx 指向
  `127.0.0.1:8787`、设个 `HERMES_WEBUI_PASSWORD` 就把 webui 开到公网"。那是 2026-07-03 的世界观,
  早于北京暴露机(2026-07-26)与 ADR 0072;当前 `infra/core/machines.yaml` 里 `core-host` 的
  `trust_zone: core`,核心机公网入站已收敛到零。runbook 是活文档,不跟改就会被照着执行。

### 4. 反面事实(必须解释清楚,否则规则会被当成双标)

公网 `mcp` 网关转发到私域 brain-mcp 的 24 个工具面 —— 按爆炸半径这是**最高档**,而它**确实在公网上**。
所以规则不能是"执行档一律不上公网",必须说清 ADR 0072 到底付了什么代价才让它成立。那笔代价是可以
抽成条件的,抽出来就同时得到了"webui 为什么不行"的答案。

## 决策

### 1. 判据:三问,取最高命中档

对**每一个界面 / 端点**(不是每个系统 —— 同一系统的不同面可以不同档)顺序问:

1. 它能**执行代码**,或**持有可复用凭据**,或能**改变 agent 未来行为**(记忆 / 指令 / skill / 工作流)?
   → **执行档(execution)**
2. 它能**写入会被人或 agent 消费的内容或状态**? → **内容档(content)**
3. 其余(只读,或写入只影响自身且内容本就已公开)→ **展示档(display)**

> **判据只看"被攻破拿到什么",不看"它现在放在哪"、不看"它长得像不像后台"。**
> 一个只有输入框的聊天页,若那段输入会进大脑记忆,它是执行档;一个满屏图表的管理后台,
> 若全部只读且数据已公开,它是展示档。

### 2. 三档的通道与权限

| | **展示档 display** | **内容档 content** | **执行档 execution** |
|---|---|---|---|
| 典型 | 已公开的只读 API / 榜单 / 状态页 | 协作看板、评论、表单、只读+少量写的控制台 | agent 控制台、MCP/工具面、能跑代码或改记忆的编辑器 |
| 允许通道 | 公网直达 | 公网 **+ 身份代理(IAP)**,或 tailnet | **tailnet ACL 直达** 或 **私域代理操作(BFF)**;上公网须满足 §3 五条 |
| 身份 authn | 无 / 单一 Bearer key | IdP 账号 **带 MFA**(或等价的登录会话) | tailnet 设备身份(WireGuard 密钥)或应用层准入 token |
| 授权 authz | 全有或全无 | 按账号 / 组 × 路径 / 项目 scope,**每请求重算,不信 cookie 里的 scope** | ACL `tag → tag:port` **单端口** + 私域侧面门(工具白名单) |
| 审计 | 反代访问日志(**无身份**) | 带身份的访问日志 | **私域侧逐调用**,可追到具体的手 |
| 撤销时延 | 换 key(须通知所有消费方) | IdP 停用即时;会话密钥轮换 = 全量失效 | 吊销设备 key 即时;准入清单改动 ≤60s 缓存,最坏 10 分钟 |
| 纵深 | TLS + 限速 | IAP 之外**保留应用自身密码** | 应用密码 + `approvals.mode: manual` 兜底 |

**内容档的"身份代理(IAP)"是一类而非一个产品**:Cloudflare Access / Pomerium / oauth2-proxy + IdP /
Teleport 都算;**Tailscale 本身就是一种 IAP**,而且已经在跑 —— 优先用它。

### 3. 执行档上公网的五条硬条件(AND,缺一不可)

1. 上公网的是**转发面**,执行本体留在私域;
2. 公网侧**零数据副本**(不落盘任何私域正文);
3. 到私域是**单端口 ACL**(不是网段、不是 `tag:brain:*`);
4. **应用层准入**,公网侧**只持 hash、不持明文凭据**;
5. 私域侧有**独立面门 + 逐调用审计**,且**撤销 ≤10 分钟**生效。

逐条对照,规则不是双标:

| 条件 | 公网 `mcp` 网关(ADR 0072) | hermes-webui |
|---|---|---|
| ① 只是转发面 | ✅ 纯转发,执行在私域 brain-mcp | ❌ **它就是执行本体**(容器内进程内跑完整 agent) |
| ② 零数据副本 | ✅ 不落盘 | ❌ 同机持 `hermes-home` 全量(kanban.db / memories / CC 登录态)+ 挂 `/workspace`、`/notebook`、`team/` RW |
| ③ 单端口 ACL | ✅ `tag:public-gw → tag:brain:8932` | ❌ 它是终点,无下游可收窄 |
| ④ hash-only 准入 | ✅ 公网只拿 sha256 清单 | ❌ 单因素静态明文密码,无 MFA |
| ⑤ 面门 + 逐调用审计 | ✅ 私域 persona 面门,可追到具体的手 | ❌ 无面门、无逐调用审计 |

→ **网关五条全占,webui 一条不占。** 这就是"Cockpit 在公网 ≠ webui 可以在公网"的完整理由。

额外一条只对 agent 界面成立的风险:**执行档的 agent UI 是 prompt injection 入口**。攻击者不需要
拿到 shell,只要能让一段文本进入大脑上下文,就能改变未来所有任务的行为。这条风险不随"只读权限"消失。

### 4. 跳转规则:Cockpit 只存 ref,不存 href

1. **存 ref**:`hermes-webui://kanban` 这类语义 surface ref(`infra/core/components.yaml` 的
   `surface_ref` 已是此形),**不存可点 URL**。
2. **解析在部署期**:ref → URL 的映射是部署期 surface registry,**不由 LLM 合成**
   (同"opaque id 不进 `ui.apply-filter` 闭集"的既有纪律)。
3. **不伪造可达**:目标档位 ≥ 内容档时,链接只在该终端可达时点亮;不可达就给可复制 URL +
   明确降级说明。**能访问公网 Cockpit 的终端不一定能访问私域 WebUI**,把它渲染成普通链接是撒谎。
4. **跳转不降档**:链接不携带凭据;**token 绝不进 URL query**(会落日志 / history / Referer);
   `target="_blank" rel="noopener noreferrer"`;href 的 host 与 scheme 走**白名单**
   (快照里的 ref 是数据,直接进 href = open redirect / `javascript:` 注入面)。
5. **优先降摩擦的顺序**:① 把终端拉进 tailnet(装客户端,成本≈0)→ ② 私域代理操作(BFF:少数
   白名单动作走 Cockpit → 准入 token → ACL → brain-mcp 面门,全程审计)→ ③ 才考虑 IAP 上公网。
   **先想怎么把人拉进来,再想怎么把服务推出去。**

### 5. 系统落位

| 界面 / 端点 | 档 | 现状 | 结论 |
|---|---|---|---|
| idea-factory Top-3 公网 API | 展示 | 北京机公网 + Bearer | ✅ 可直接深链 |
| Cockpit Panel(人面) | 内容 | 北京机公网,登录会话 + 准入 token + 单端口 ACL | ✅ 维持 |
| 公网 `mcp` 网关(手面) | 执行 | 北京机公网 | ✅ 例外成立,因五条硬条件全占;**收窄权保留** |
| hermes-webui | 执行 | 核心机 `127.0.0.1:8787`,tailnet-only | ✅ **维持私域**,不为跳转上公网 |
| hermes-studio | 执行 | 核心机,compose profile 门控默认不起 | ✅ 维持私域 |
| notebook(SilverBullet) | 执行 | 核心机;能跑 Space Lua,且篡改即向大脑注入指令 | ⚠️ 表面像内容档,**实为执行档**;公网需 IAP 或 mTLS,只设密码不算 |
| Dify(L3 承载机) | 执行 | tailnet-only;code 节点 + provider 凭据 | ✅ 维持;将来公网需 IAP + 配额限速 |
| brain-mcp 各面 / Hermes agent API | 执行 | tailnet 绑定 / 仅 docker 网桥内 | ✅ 维持逐端口 ACL |
| Windows 执行机的工具面 | 执行 | tailnet | ⛔ **永不公网**(等价于以创始人身份操作一切) |

### 6. 命名:为什么不叫 L1/L2/L3

`L0-L4` 已被系统拓扑的**五层异构模型**占用,`L3` 又已被 **L3 承载机 / L3 工具**占用,`t0/t1/t2`
是 substrate 闭集。再借一次字母必然过载(仓库已因"硬门"一词过载吃过亏)。故三档用**自解释的词**:
`display` / `content` / `execution`,yaml 友好且不撞任何既有闭集。

## Consequences

**好的**

- "能不能跳过去"从个案拍板变成**三问判据**,新系统接入时先判档再选通道。
- 抽出五条硬条件后,ADR 0072 的公网网关**不再是个需要辩解的例外**,而是唯一一个通过了显式门的执行档公网面。
- Cockpit 侧的 ref-not-href 规则同时消掉 open redirect / 凭据入 URL / 伪造可达链接三类问题。
- 明确了"先拉终端进来、再推服务出去"的顺序,阻止为一次跳转付出永久攻击面。

**代价 / 已接受**

- **执行档在非 tailnet 终端上的摩擦保留**:临时设备、第三方终端仍然打不开 WebUI。接受;需要时按
  §4.5 的顺序处理,不因单次不便破档。
- **判档需要人判一次**:三问是判据不是全自动机检,新界面接入时要显式记档。
- **五条硬条件是 AND**:未来若真要把某个执行档界面上公网,必须逐条落地(含私域侧面门与审计),
  成本明显高于"加个密码" —— 这是有意的。

## 明确不做

- 不引入 Cloudflare Tunnel / Access 作为默认通道(与 ADR 0072 同一威胁模型,不给两套答案)。
- 不在 Cockpit 里复制 Hermes 的 Task 编辑器(ADR 0081 已定)。
- 本 ADR **不实现**任何反代、IAP、SSO 或跳转 UI;它只定档位、通道与跳转纪律。
- 不改 ADR 0066 的 `exposure` 语义:两根轴正交,**数据 scope 归 exposure,界面通道归 reach tier**。
