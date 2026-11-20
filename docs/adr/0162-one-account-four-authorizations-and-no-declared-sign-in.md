---
id: "0162"
title: "一个 OC 账号，四种分开的授权；登录只以服务端交换成功为准，界面不能声明任何一步已完成"
status: accepted
date: 2026-11-20
decision: "用户只有一个 OC 账号，但证明人是谁（官方 Account 会话）、证明一个 OC 属于谁（Owner 认领）、允许一台电脑访问某个 OC（设备授权）和允许一个 Agent 做什么（Agent 凭据）是四种授权，各有自己的签发方和凭据，互不代替。Client 不持有任何账号状态：首屏只有“本地启动 / 连接我的 OC”两个真实意图；认领与设备授权由系统浏览器完成，Client 只观察服务端结果并自动继续。任何按钮、本地标记、已打开的窗口或链接都不能把一步标为完成。应用链接只能携带一个 OC 地址；只有本机宿主记得用户刚刚在此发起“从我的账户选择”时才不再二次确认。设备授权被拒绝或浏览器登录失败时，实例把有界原因回送到 Client 的回环监听，而不是让它等到超时。官方登录回调、实例登录与设备授权、Client 设备登录都记录不含秘密的分阶段事件；官方上游可达性与进程存活分开报告。"
why: "2026-11-20 的真实故障：WorkOS 已认证成功，但 Official Home 换码因地址族自动选择超时失败，浏览器只看到 sign_in_failed，而 Client 的“我已登录，继续”只写本地标记，把失败显示成第一步已完成。根因不是一个按钮，而是界面可以自己声明登录结果、失败无法定位阶段、以及把“登录账号”当成进入产品的前置步骤。Client 实际上从不持有官方会话，它需要的只是某个实例签发的设备凭据，所以“先登录”这一步既不真实也不必要。"
deciders: [founder, architect]
tags: [identity, onboarding, client, device-authorization, claim, observability]
project: "one-creator"
depends_on: ["0153", "0160"]
related_to: ["0159", "0161"]
design_refs: ["50-delivery/local-first-personal-product", "30-interfaces/cockpit"]
supersedes: null
superseded_by: null
---

# 0162. 一个账号、四种授权与不可声明的登录

设计原文：[OC 商业化身份、中心认领与全链路 Onboarding 终局设计](../briefs/oc-commercial-identity-and-onboarding-terminal-design.md)。
本 ADR 记录其中已经裁决并落地的部分，以及实现时相对原文的调整。

## 决策

1. **四种授权各归其主**，凭据不复用：

   | 授权 | 签发方 | 凭据 | 不能当作 |
   | --- | --- | --- | --- |
   | 你是谁 | Official Home（经 WorkOS） | `oc_home_session` | 任何实例的访问权 |
   | 这个 OC 是你的 | Official Home 登记 + 实例私钥证明 | claim → binding | 设备或 Agent 凭据 |
   | 这台电脑可以访问 | 该私有实例 | 每设备 `app_session` | 其他实例、Agent 凭据 |
   | 这个 Agent 可以做什么 | 该私有实例 | 每 Agent 凭据（浏览器审批 + 一次性验证码） | 人的会话、设备凭据 |

2. **Client 没有“账号登录”这一步**。首屏是“本地启动 / 连接我的 OC”。旧版本写下的
   `oc.client.first-run.signed-in` 一经发现即删除，永不作为状态读取。
3. **“已登录”只有一个来源**：实例用一次性 code + PKCE 换出 `app_session`，且 Client 已把它封存进系统
   凭据库。封存失败时刚签发的凭据立即吊销，状态仍是未登录。
4. **认领与设备授权自动衔接，但仍是两条授权记录**：本地创建后由宿主进程按该 OC 自己报告的地址打开
   认领页（界面不提供地址，因此不再弹“是否打开外部页面”）；Client 每 3 秒向 OC 询问一次，OC 说已认领后
   自动发起本机设备授权。没有“我已确认”。认领链接过期被替换时只提示，不在用户背后再开标签页。
5. **“连接我的 OC”**：Client 打开 `/account?intent=connect`，账户页列出装在服务器上的 OC，点选后以
   `contextoctopus://connect?origin=…` 把地址交回。只有宿主进程记得“十分钟内用户在此按过从我的账户选择、
   且当前未连接任何 OC”时才直接连接；这一记忆只在宿主进程内、单次有效，不进入页面地址。其他任何
   连接链接只显示目标，由用户提交。
6. **一个地址先证明自己是 OC**：连接后立即读取 `/v1/server-info`；不是 OC 或 API 合同不兼容时撤销这次
   连接并说明原因，不请用户批准任何东西。
7. **设备批准页说清四件事并可拒绝**：连接到哪里、哪台电脑、哪个账号（邮箱）、范围（作为人的 Client，
   不是 Agent）。拒绝、或浏览器登录失败，都带 `error=access_denied|identity_not_linked|sign_in_failed`
   回到回环监听；登录失败不再在实例与官方之间无限重定向。
8. **失败能定位到阶段**：
   - Official Home 回调：`provider_authorization → state_validation → code_exchange_network →
     code_exchange_response → identity_validation → home_account_persist → cookie_issue → redirect_complete`；
   - 实例：`browser_sign_in`（handoff_state / handoff_browser_binding / handoff_verification /
     account_mapping / session_issue）与 `device_authorization`（request_validation / human_identity /
     human_approval / code_exchange / credential_issue / revoke）；
   - Client 宿主：`device-auth`（begin / browser_open / callback / code_exchange / credential_store / finished）。
   事件只含阶段、结果、有界错误码、上游状态类别、耗时和单向流程号；浏览器仍只收到
   `cancelled / sign_in_expired / sign_in_failed`。
9. **存活不等于可登录**：`/api/health` 的 `ok` 只表示进程存活；`identity_upstream` 单独报告对身份提供方的
   无凭据可达性。上游不可达时账户页明确说“新的登录暂时不稳定，已在用的 OC 不受影响”。
10. **官方出站连接**：每个地址族的尝试窗口由 Node 默认的 250 ms 放宽为 2500 ms
    （`OC_IDENTITY_FAMILY_ATTEMPT_TIMEOUT_MS`）；换码有 12 s 上限，仅在“未能到达提供方”时重试一次。

## 相对设计原文的调整

- **首屏保留两个圆**，不是三个并列入口：“输入一个 OC 地址”收在“连接我的 OC”里。沿用已确认的视觉。
- **同机“认领并连接这台电脑”暂不合并为一次点击**：设备授权的明确确认是防止本机其他程序借用浏览器
  会话的唯一一道人工闸门，且合并需要 Official Home 把浏览器带回实例。现为两个页面自动衔接、不重复登录、
  不回 Client 点击（原文 §4.3 允许的形态）。
- **“连接我的 OC”在用户刚刚发起时免二次确认**（原文要求一律显示目标再提交）。理由与约束见决策 5；
  官方 handoff 只为该账号名下的实例签发，因此误连到陌生地址也无法以用户身份登录。
- **回环回调增加错误返回**（原文未涉及），否则被拒绝或登录失败时 Client 只能等 10 分钟超时。
- **一个 OC 只属于一个人**（创始人 2026-11-20 裁决）：OC 是每个人专属的工具账号，默认只有本人持有和使用，
  现阶段不考虑非 Owner 登录。Official Home 只为实例的 Owner 签发 handoff 是产品定义，不是待补的缺口；
  其他账号到达时看到可操作的说明页。原文中“成员”“成员邀请接受”的表述不在本阶段范围内。
  将来可能通过邮件把项目或技能分享给另一个人，企业版也留待将来单独设计；二者都不以“让别人登录我的 OC”
  为前提，届时另立决策。
- **回环被阻断时的手工 device-flow 兜底未实现**（原文 §6.4 标为“评估”）。

## 不变量

- Official Home 不调用实例、不设置实例 Cookie、不出现在业务数据路径上。
- 预览码、安装机器码、下载凭据不进入人、设备或 Agent 登录。
- 已签发的设备与 Agent 凭据不因本次改造失效；数据与 schema 无迁移。
- `/v1/server-info` 仍是 `oc.server-info/1`、`api_contract` 仍为 1；新增字段只增不改。

## 验证

- `official/identity/tests/auth-stage.test.mjs`、`server.test.mjs`
- `oc_app/tests/check_http_session.py`
- `deployment/tests/test_native_runtime.py`（`ServerFinishSetupTest`）、`desktop/runtime_tests/test_account_service.py`
- `frontend/client/host/tests/client-data.test.cjs`、`frontend/client/ui-contract/first-run.spec.ts`
- `official/site/scripts/test-browser.mjs`
- Electron 旅程 `frontend/client/host/ui-tests/onboarding.spec.cjs` 已改写，须在有 Electron 的机器上运行。
