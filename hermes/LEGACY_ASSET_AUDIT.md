# Resident Hermes 历史资产审计（2026-08-31）

本清单记录本次 Cockpit「助理」收口时发现的旧资产及处置。它不包含 credential、正文、数据库内容或
Provider transcript。

| 资产 | 结论 | 处置 |
|---|---|---|
| `hermes/patches/agent/` | Resident native Session/run API 的必要扩展曾被旧运行层退役提交一并删除 | 恢复交互、metadata，并新增 Session continuity/cursor replay 补丁；部署漂移 fail closed |
| `distribution/lifecycle/hermes/install_project_intent_dream.sh` | 引用不存在且无 Distribution 发布来源的 `project-intent-manager` profile | 连同专用 prompt 退役；不创建一个永远失败的 cron 入口 |
| `personal-assistant` Team profile | 文案错误地声称它是默认闲聊人格 | 保留为可显式调用的专门角色；Cockpit 默认身份改为普通 Resident Session |
| 顶层 `hermes-home/` | gitignored 的旧本地状态；两个工作树副本分别约 44K 与 312K，均无运行时引用、挂载或打开文件 | 不迁入 Provider Home；按下文分类留证，满足备份门禁后清理；正式 Home 只认 Storage custody 路径 |

## 唯一正式 Home

运行声明 `hermes/runtime/compose.yaml` 对 `hermes-agent`、`hermes-schedule`、`hermes-provider` 和 WebUI
统一使用 `${OC_STORAGE_ROOT}/providers/hermes/home`。顶层 `hermes-home/` 不在 Compose、release 或恢复合同中，
不得因名称相似被自动合并。若以后需要人工取证，应先做只读 digest/类型/mtime inventory，再按 session、memory、
cron、credential 分类迁移；credential 只能留在受控凭据路径，任何内容都不得进入 Git。

## 旧 Home 数据去向（2026-08-31 实证）

已核对三个位置：两个工作树残留 `hermes-home/`、以及
`$OC_STORAGE_ROOT/recovery/legacy/providers/hermes`。当前 Provider Home 是
`$OC_STORAGE_ROOT/providers/hermes/home`，由 `oc-hermes-agent`、`oc-hermes-provider` 和
`oc-hermes-schedule` 使用；旧位置均不承载运行时。

| 数据类别 | 实证 | 裁决 |
|---|---|---|
| Hermes 原生 Home | adoption 已迁入 Provider Home；activation 记录为 verified | 已完成，不再从旧根补拷 |
| 现役项目长期记忆 | recovery 的 `memory/{algorithm_practice,idea-factory,oc-e2e-demo,one-creator}/memory.md` 与当前 Storage 记忆几乎无文本重合，包含独有历史结论 | **待迁**：逐字节保存为各项目 `memory/imported/legacy-hermes-memory-2026-08-11.md`，只作导入材料；人工筛选后再提升到当前 `memory.md`，禁止覆盖或自动拼接 |
| 退役/测试项目记忆 | `demo`、`oc-modeb-demo`、`oc-modeb-demo-win` 不在当前 Project authority；`projects/<slug>/memory.md` 是上述 `memory/<slug>/memory.md` 的较旧副本 | 仅留恢复归档，不创建现役项目；较旧重复副本无需再次迁移 |
| OC DB、Kanban、WorkItem/lease、旧 Session 索引 | 旧库 integrity 正常但属于切换前 schema/authority；工作树副本数据库为空；Kanban 已由 ADR 0112 退役，当前 Work/Task 另有权威 | 不导入、不重新激活；在恢复隔离区保留到留证和恢复门禁完成 |
| Project 声明、squad | 当前 Object DB/Storage 已有 Project authority；旧文件会覆盖更新后的状态 | 不迁、不覆盖；只作历史取证 |
| `.oc-suggestions`、`.oc-candidates`、`reflux/pending.md` | 建议生成于 2026-07，旧 candidate/reflux 协议已由 ADR 0121 退役；pending 主要是测试探针 | 不喂入当前 DraftDecision；保留历史后清理 |
| usage JSONL | 工作树仅 4 条 metadata-only `learn_deposit` 遥测；知识正文不在此账本 | 不合并；它不能恢复知识，只保留计数证据/hash |
| audit JSONL | 两个工作树是切换后短时、未声明 principal/hand 的单域流，与当前 durable audit 无记录重合 | 不并入当前审计权威；保留摘要/hash 后清理 |
| `_platform` 用户/ownership/初始密码 | 当前 Storage 已有同一用户与新的平台权威；旧初始密码属于敏感过期物 | 不迁；不得进入 Git 或普通归档 |
| legacy `.git` | 保存旧 Hermes Home 历史，但 remote push 回执已过期 | 继续留在 recovery；远端备份与恢复演练完成前不得删 |
| `home/.cache`、`home/.npm`、Claude plugin cache、logs、tmp、locks、模型/媒体 cache、旧 profile tar | 可重建或诊断产物，约占隔离区绝大部分 | 不迁；备份门禁满足后可删 |

两个工作树残留都不应整体迁移：一个只有 150 条旧 mutation audit；另一个只有 263 条 audit、空的
`oc.db`/Kanban DB 与 4 条 usage 遥测。它们不是 Provider Home，也没有需要注入现役业务 authority 的数据。

本次严格 `storage doctor --require-activation --require-backups` 仍为红色：durable Git 的 verified remote
push 已过期，且未配置独立 snapshot root。因此当前只允许分类和准备导入，**不允许删除 recovery quarantine、
legacy `.git` 或两个工作树残留**。清理前至少要恢复异机 Git、创建离根 snapshot，并完成规定的恢复演练。

## 没有搬进 `hermes/` 的内容

OC App Assistant 鉴权 facade、Cockpit UI、Team profile，以及 Gateway/Lark/Playwright/推理/网络等共享 Substrate
仍留在各自 owner。页面上的「能力与连接」只是由 `owner` 与 `consumers: [resident-hermes]` 声明生成的投影，
不改变源码或生命周期所有权。
