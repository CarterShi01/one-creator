# Resident Hermes 历史资产审计（2026-08-31）

本清单记录本次 Cockpit「助理」收口时发现的旧资产及处置。它不包含 credential、正文、数据库内容或
Provider transcript。

| 资产 | 结论 | 处置 |
|---|---|---|
| `hermes/patches/agent/` | Resident native Session/run API 的必要扩展曾被旧运行层退役提交一并删除 | 恢复交互、metadata，并新增 Session continuity/cursor replay 补丁；部署漂移 fail closed |
| `distribution/lifecycle/hermes/install_project_intent_dream.sh` | 引用不存在且无 Distribution 发布来源的 `project-intent-manager` profile | 连同专用 prompt 退役；不创建一个永远失败的 cron 入口 |
| `personal-assistant` Team profile | 文案错误地声称它是默认闲聊人格 | 保留为可显式调用的专门角色；Cockpit 默认身份改为普通 Resident Session |
| 顶层 `hermes-home/` | gitignored 的旧本地状态，约 312K；只见 `oc.db`、`kanban/`、`projects/`、`audit/` 类型，未读取内容 | 隔离保留，不删除、不复制、不挂载；正式 Home 只认 Storage custody 路径 |

## 唯一正式 Home

运行声明 `hermes/runtime/compose.yaml` 对 `hermes-agent`、`hermes-schedule`、`hermes-provider` 和 WebUI
统一使用 `${OC_STORAGE_ROOT}/providers/hermes/home`。顶层 `hermes-home/` 不在 Compose、release 或恢复合同中，
不得因名称相似被自动合并。若以后需要人工取证，应先做只读 digest/类型/mtime inventory，再按 session、memory、
cron、credential 分类迁移；credential 只能留在受控凭据路径，任何内容都不得进入 Git。

## 没有搬进 `hermes/` 的内容

OC App Assistant 鉴权 facade、Cockpit UI、Team profile，以及 Gateway/Lark/Playwright/推理/网络等共享 Substrate
仍留在各自 owner。页面上的「能力与连接」只是由 `owner` 与 `consumers: [resident-hermes]` 声明生成的投影，
不改变源码或生命周期所有权。
