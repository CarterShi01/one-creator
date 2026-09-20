---
doc: research
title: "Cockpit 手机端语音与 Web Push 设计实施计划"
last_reconciled: "2026-09-15"
---

# Cockpit 手机端语音与 Web Push 设计实施计划

> ⚠️ 历史调研档：本文保留实现阶段的方案与验收记录；当前界面与调用链以 `docs/design/30-interfaces/cockpit.md` 为准。

状态：实施与自动化验收完成，待部署后真机验收  
日期：2026-09-15  
分支：`codex/mobile-voice-push`  
worktree：`/home/claude-user/workspace/one-creator-mobile-voice-push`

## 1. 目标与产品边界

本次升级把现有 Cockpit PWA 补齐为适合 iPhone 日常使用的交互入口，交付三项能力：

1. 在 Resident Hermes 对话框中录音，将语音转成可编辑文字。
2. 将 Hermes 已完成的助手文字回复生成为音频并播放。
3. 对重要、可行动的 Founder 消息发送 iPhone Web Push，点击后回到对应 Cockpit 页面。

核心约束是“保留 Hermes”。语音输入不会建立第二套对话、不会把音频直接交给另一个模型回答；转写结果只有在用户确认并点击发送后，才按现有文字消息路径进入 Hermes。播报只读取 Hermes 已完成的文字回复。Hermes 的模型、提示词、会话、工具调用、审批、澄清、事件流和行为方式均不修改。

## 2. 非目标

- 不实现实时双向语音通话或打断式 Voice Agent。
- 不更换 Hermes 当前的推理模型或 Provider。
- 不在浏览器暴露 OpenAI API Key、VAPID 私钥或 OC App 内网地址。
- 不持久化原始录音、转写音频或合成音频。
- 不推送普通状态更新，不用通知替代 Today/FounderSignal 权威收件箱。
- 不在本次升级中制作原生 iOS App；继续使用已支持主屏幕安装的 PWA。

## 3. 总体架构

```text
iPhone Cockpit PWA
  ├─ MediaRecorder ── raw audio ──> Panel same-origin relay
  │                                      └─> OC App Speech API
  │                                           └─> SpeechProvider (OpenAI default)
  │                                                 └─> transcript
  ├─ editable transcript ── existing /assistant/turns ──> Resident Hermes
  ├─ final Hermes text ──> Speech API ──> generated audio ──> HTMLAudioElement
  └─ PushManager subscription ──> Notification API ──> durable subscription
                                                    ↑
FounderSignal created ──> NotificationPublisher ───┘──> Web Push endpoint
                                                         └─> service worker
                                                               └─> notification/deep link
```

模块职责：

- `assistant`：保持现状，只管理 Hermes 会话与运行。
- `speech`：新模块，定义可替换 `SpeechProvider`，负责转写和合成。
- `notifications`：新模块，负责订阅、偏好、发送、失效清理和投递结果。
- `founder_communication`：仍是通知事实源；仅在新信号成功创建后通知观察者，不承担 Web Push 协议。
- `panel`：保持无业务状态，只做登录会话到 OC App Bearer 的同源代理。
- `service worker`：只展示已由服务端筛选过的通知，并处理站内深链。

## 4. 语音能力设计

### 4.1 Provider 接口

```python
class SpeechProvider(Protocol):
    def capabilities(self) -> SpeechCapabilities: ...
    def transcribe(self, audio: bytes, *, media_type: str, language: str) -> str: ...
    def synthesize(self, text: str, *, voice: str, language: str) -> SpeechAudio: ...
```

默认适配器调用 OpenAI Audio API：

- 转写：`POST /v1/audio/transcriptions`，默认模型 `gpt-4o-transcribe`。
- 播报：`POST /v1/audio/speech`，默认模型 `gpt-4o-mini-tts`、声音 `marin`、AAC 输出。
- Base URL、API Key、两个模型和默认声音全部由环境变量配置，因此可以替换 API 网关或整个 Provider。
- API Key 只存在于 OC App 服务端。

应用层限制：单段录音最大 10 MiB；只接受浏览器可能生成的 WebM、MP4/M4A、AAC、Ogg、WAV；播报文本最大 4,096 字符；上游调用有明确超时；日志和错误中不包含录音或完整文本。

### 4.2 HTTP 合约

- `GET /v1/speech/capabilities`
  - 返回是否配置、允许的媒体类型、限制、默认模型/声音的非敏感标识。
- `POST /v1/speech/transcriptions?language=auto|zh|en`
  - 请求体为原始音频字节，`Content-Type` 保留浏览器实际媒体类型。
  - 返回 `{ok, text, language}`。
- `POST /v1/speech/synthesis`
  - JSON `{text, voice?, language?}`。
  - 返回音频二进制及准确 `Content-Type`，并设置 `Cache-Control: no-store`。

Panel 对应公开路径为 `/api/speech/*`。所有路径要求已登录的人类身份；未配置时返回可辨识的 `503 speech_not_configured`，而不是静默改走别的模型。

### 4.3 iPhone 交互

- 输入区增加语言选择与麦克风按钮。
- 第一次录音由明确点击触发，随后由 Safari 展示麦克风权限。
- 录音中展示计时、停止和取消；达到时长/大小边界自动停止。
- 转写完成后只填入输入框，用户可修改；绝不自动发送。
- 助手最终消息旁增加“播报/暂停”按钮；同一时间只播放一条。
- 录音、上载、转写、生成、播放失败均在原位置给出可恢复状态。
- 不支持 `MediaRecorder` 时保留完整文字输入，并说明当前浏览器不支持录音。

## 5. Web Push 设计

### 5.1 iPhone 使用前提

目标环境为 iOS/iPadOS 16.4 或更高版本。用户必须先用 Safari 将 Cockpit “添加到主屏幕”，再从主屏幕打开，并点击界面内的“开启通知”按钮。权限请求不得在页面加载时自动出现。

### 5.2 数据模型

新增 `notification_subscription` 表，每一条代表一个浏览器 PushSubscription：

- `subscription_id`：服务端生成的稳定 ID。
- `principal_id`：账户主体；所有读写按当前主体隔离。
- `endpoint_digest`：用于唯一性与查找，不保存为日志字段。
- `endpoint`、`p256dh`、`auth`：发送 Web Push 所需字段。
- `enabled`、`minimum_severity`、`quiet_start`、`quiet_end`、`timezone`。
- `created_at`、`updated_at`、`last_success_at`、`last_failure_at`。
- `doc`：版本化完整记录。

原始订阅是敏感投递凭证，仅 OC App 私有存储可见。浏览器 API 只返回本设备订阅 ID 和偏好，不返回其他设备的 endpoint/key。

### 5.3 HTTP 合约

- `GET /v1/notifications/capabilities`：返回 Web Push 是否已配置和 VAPID 公钥。
- `GET /v1/notifications/subscriptions`：返回当前主体的设备摘要。
- `POST /v1/notifications/subscriptions`：登记或更新当前设备订阅。
- `PATCH /v1/notifications/subscriptions/{id}`：更新严重级别、静默时段或启用状态。
- `DELETE /v1/notifications/subscriptions/{id}`：撤销当前设备。
- `POST /v1/notifications/test`：由当前主体向当前设备发送隐私安全的测试通知。

Panel 公开路径为 `/api/notifications/*`，原样携带当前用户身份。

### 5.4 筛选与投递

首期事件源是已存在的 FounderSignal。只在 `created=true` 时尝试投递，以沿用 FounderSignal 的幂等语义。默认推送：

- `blocking=true`；或
- `severity=critical`；或
- `mode=action_required` 且 `severity=high`。

通知内容默认不包含完整工作内容：标题为“One Creator 有事项待处理”，正文只描述级别和类别；`data.url` 使用经过校验的站内相对路径。点击后聚焦已打开的 Cockpit 窗口或新开对应页面。

发送端使用标准 Web Push + VAPID。410/404 表示订阅失效并自动禁用；其他失败记录时间但不影响 FounderSignal 业务事务。推送是尽力而为的派生提醒，Today 页面仍是权威来源。

静默时段按订阅时区判断；静默期内不发送普通 high，critical/blocking 仍发送。默认最低级别为 high。

### 5.5 Service Worker

- 增加 `push`、`notificationclick`、`notificationclose` 处理。
- 只接受同源相对 URL；非法 URL 回退 `/`。
- 展示固定 icon/badge/tag，使用 signal ID 做 tag 去重。
- 点击后关闭通知、清除 badge、聚焦或打开页面。
- 缓存版本升级，保留现有离线壳行为。

## 6. 配置

```dotenv
# Speech（独立于 Hermes 模型配置）
OC_SPEECH_PROVIDER=openai
OC_SPEECH_OPENAI_API_KEY=
OC_SPEECH_OPENAI_BASE_URL=https://api.openai.com
OC_SPEECH_TRANSCRIBE_MODEL=gpt-4o-transcribe
OC_SPEECH_TTS_MODEL=gpt-4o-mini-tts
OC_SPEECH_TTS_VOICE=marin

# Web Push
OC_WEB_PUSH_SUBJECT=mailto:owner@example.com
OC_WEB_PUSH_VAPID_PUBLIC_KEY=
OC_WEB_PUSH_VAPID_PRIVATE_KEY=
```

任一能力未配置时均 fail closed，同时保持 Cockpit 其余功能可用。Hermes 原配置不变。

## 7. 安全、隐私与可靠性

- 身份：语音与通知 API 复用现有人类 Bearer 认证；订阅只能由本人管理。
- 密钥：OpenAI Key 与 VAPID 私钥不下发前端；只下发 VAPID 公钥。
- 内容：录音与合成音频仅在内存/HTTP 流中存在；响应 `no-store`。
- 限流：前后端共同限制音频大小、播报长度和并发；测试通知需要用户手势。
- SSRF/XSS：服务端不接受自定义推送 endpoint 之外的主动抓取；浏览器只打开同源路径；通知文本按数据处理而非 HTML。
- 事务：通知失败不回滚 FounderSignal；发送异常被隔离并有可测试结果。
- 可替换性：SpeechProvider 和 PushProvider 都是端口；默认适配器不进入领域模型。

## 8. 分阶段实施清单

### 阶段 A：基线与设计

- [x] 新 worktree/分支。
- [x] 架构、边界、API、数据、风险与验收计划。
- [x] 记录基线 commit（`661175d8`）与现有门禁。

### 阶段 B：语音后端

- [x] Speech 领域端口、应用服务、OpenAI 适配器和错误模型。
- [x] 二进制 ASGI 辅助函数与认证 HTTP 路由。
- [x] 组合根与环境配置。
- [x] Panel 二进制同源代理。
- [x] 单元、HTTP 合约和 Panel 代理测试。

### 阶段 C：语音前端

- [x] Speech API client。
- [x] 录音状态机、格式探测、超时/取消/清理。
- [x] Composer 语言/录音控件和可编辑转写。
- [x] 助手消息播报控件与单音频播放。
- [x] 响应式、无障碍和浏览器能力降级测试。

### 阶段 D：通知后端

- [x] 数据库 schema 与 repository。
- [x] Notifications 应用、偏好和订阅所有权。
- [x] 标准 Web Push/VAPID Provider。
- [x] FounderSignal 创建后通知观察者。
- [x] HTTP 路由、组合根、环境配置和 Panel 代理。
- [x] repository、筛选、失效清理、HTTP 和代理测试。

### 阶段 E：通知前端

- [x] PushManager client 与 VAPID key 转换。
- [x] Today 页面通知设置卡（主屏幕安装提示、授权、级别、静默时段、测试、关闭）。
- [x] service worker push/click/badge。
- [x] iPhone/桌面能力探测与无障碍测试。

### 阶段 F：运维与验收

- [x] `.env.example`、Compose 透传和部署/使用说明。
- [x] Python、Panel、Web build/lint/test。
- [x] 存储迁移自检。
- [x] 不带真实 OpenAI Key/VAPID 私钥的 fake-provider 端到端合约测试。
- [x] 记录剩余的真实设备验收步骤和回滚方法。

## 9. 验收标准

1. 现有 Hermes 文本聊天回归通过，Hermes adapter 无行为改动。
2. iPhone 录音后得到文字，文字可编辑且只有点击发送才进入 Hermes。
3. 任一最终助手消息可以播放、暂停，再次播放不会叠音。
4. 语音 Provider 未配置/失败时，文字聊天继续正常工作且错误明确。
5. 主屏幕 PWA 可在用户点击后订阅通知；拒绝权限不会反复弹窗。
6. 新的关键 FounderSignal 只推一次；普通 update 不推；失效订阅会被禁用。
7. 点击通知回到对应内部页面；通知正文不泄露任务详情。
8. 多账户/多设备订阅隔离；用户可关闭本设备通知。
9. 所有新增 secret 均只在服务端，仓库无真实凭据。

## 10. 发布与回滚

发布顺序：先升级 OC App schema 与后端，再部署 Panel，最后部署 Web 静态资源/service worker。旧前端不会调用新 API；新前端在 capabilities 不可用时降级，因此可滚动发布。

回滚时先回滚 Web，再回滚 Panel/OC App。新增数据库表是加法迁移，不在回滚中删除；禁用 `OC_SPEECH_PROVIDER` 或移除 VAPID 私钥即可即时关闭相应外部调用。已有 PushSubscription 可保留，重新启用相同 VAPID key 后继续使用；更换 VAPID key 时用户需要重新订阅。

## 11. 实施结果与验证证据

截至 2026-09-15，代码实施和不依赖真实外部凭据的自动化验收已经完成：

- `check_mobile_voice_push`：语音 Provider、二进制 HTTP、账户隔离、通知筛选/静默、失效订阅、FounderSignal 幂等观察者和 schema 升级通过。
- Resident Hermes 原有 domain/HTTP 回归通过；`oc_app/modules/assistant` 与 `hermes` 没有代码改动。
- OC App 架构门禁通过：19 个 owner module、四层布局、8 条合法依赖边。
- Panel build 与 22 项测试通过，其中包含语音二进制 relay 和通知方法/身份透传。
- Web lint、14 项核心合约、生产 build 和 release audit 通过。
- 完整 UI 合约 72 个场景通过；其中 500 Role 既有性能场景在并发高负载复验时曾超过阈值，卸载并发后单独复跑为 9.0 秒并通过。移动端语音场景验证“只填草稿、不绕过 Hermes”和回复音频播放；通知场景验证权限必须由点击触发、测试和按设备撤销。
- axe 无障碍审计 56 项通过，覆盖桌面和 390 px 手机视口。
- System E2E 10/10 通过；Distribution、Omnigent、源码锁、部署计划、生成运行时、最终架构与仓库卫生门禁通过。

自动化测试使用 fake/capturing provider，不会向 OpenAI 或真实 Push endpoint 发送数据。仍需在部署环境完成以下真机验收，这也是把状态从“待部署后真机验收”改为“完成”的唯一剩余条件：

1. 配置独立 Speech API key、稳定 VAPID key 和 VAPID subject，执行数据库迁移并按 OC App → Panel → Web 顺序发布。
2. 在 iOS/iPadOS 16.4+ Safari 中添加 Cockpit 到主屏幕，并从主屏幕图标启动。
3. 分别录制普通话和英语，确认转写只进入可编辑草稿；发送后确认仍由 Resident Hermes 回复，再验证播放、暂停和 iOS 自动播放降级提示。
4. 在 Today 明确点击开启通知，发送测试通知；锁屏后创建 high/action-required 与 critical/blocking FounderSignal，核对筛选、静默时段绕过规则和站内深链。
5. 拒绝权限、关闭本设备订阅、轮换测试 VAPID key，并验证文字聊天始终可用、失效订阅被自动禁用且日志不含 endpoint、录音或完整消息正文。
