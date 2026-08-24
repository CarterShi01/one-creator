---
name: infra-ops-lifecycle
description: "infra-manager 管基础设施的决策剧本:识别 Machine/Hand/Component → 读声明现状 → 改声明 → validate/gen-system-view → doctor/恢复建议。Trigger: 管理基础设施 / 加机器 / 加 Hand / 改机制 / 基建体检 / 恢复路径 / infra-ops。"
version: 1.0.0
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [infra, infra-manager, machine, hand, component, doctor, recovery, lifecycle]
    related_skills: []
---

# infra-ops-lifecycle — infra-manager 的决策剧本

> 本 skill 只编排仓库已有的 `InfraDeclarationRepository` 与 `assets/infra-ops/`;不新造 daemon、数据库、MCP 或第二份声明。

## 0. 先分清对象

| 用户说法 | 标准对象 | 声明 |
|---|---|---|
| 一台宿主/VPS/开发机 | Machine | `oc_app/domains/infra/.../core/machines.yaml` |
| 某机上的 CC/Codex/Hermes 实例 | Hand | `oc_app/domains/infra/.../core/hands.yaml` |
| 服务机制、硬件、账号/额度 | Component | `oc_app/domains/infra/.../core/components.yaml` |
| 角色、A2A 身份、Engine 类型 | Team Agent/Engine | 交 `team-builder`,不要写进 Infra Component |

`playwright-mcp` 这类工具服务是 mechanism,不是 Hand。Card/WorkItem 不直接引用 Machine；执行席位
由 Role 的 Engine/Hand 绑定解析。

## 1. 读现状

- 用 `resources()` 看全量统一投影。
- 用 `resolve(ref)` 看单对象;Hand 必须继续解析 `machine_ref`。
- Hermes/CC/Codex 等 Hand 能力走 `resolve()`；Card 执行面走 `cockpit://workitems/board`，不把执行 authority 塞进 provider。
- 若 API 校验失败,先修声明;不要绕过 API 从 YAML 拼一个“临时可用”结果。

## 2. 改声明

### Machine
- 名称稳定、全局唯一;platform/machine_type/layer/trust_zone 与现实一致。
- `declared_in` 指向原生权威或 runbook;`recovery.how/data` 能回答重建与数据恢复。

### Hand
- 一个安装实例一条;同一 Codex 在两台机器上必须是两个 Hand。
- `engine` 必须存在于 Team Engine registry;`machine_ref` 必须解析到 Machine。
- status/modes/capacity 描述可调度性,不把凭证或登录态写进声明。

### Component
- category 只能是 mechanism/hardware/account。
- provider 依赖用 `infra://` 联邦引用;不复制下游配置。
- 新服务优先复用现有开源组件;glue-only,不要借登记之名自研模块。

## 3. 四道交付门

1. `python3 oc_app/domains/infra/assets/infra-ops/validate.py`
2. `python3 oc_app/domains/infra/assets/views/gen_system_view.py`
3. `python3 ops/observe/doctor.py --selftest`
4. 检查 diff:core 声明、自动全景、必要的消费者/文档是否原子一致

真实 doctor 依赖宿主环境。开发机不能探的项目应诚实保持未检;不要把“探不到”改写成正常。

## 4. 运行与恢复

- 只要求诊断/方案:停在 read + validate + doctor 证据,给恢复步骤。
- 要真实执行 `ops/deploy/up.sh` / restore:先列影响范围、成功判据、回滚与凭证边界,任务明确授权后再做。
- 执行后的现实变化必须回写 core/runbook;不留下只存在于 shell history 的知识。

## 5. 收尾格式

向创始人报告:对象与 Ref、改了什么、引用影响、验证结果、仍不可知的现实信号、部署/恢复是否执行。
