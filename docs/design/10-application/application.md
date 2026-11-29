---
doc: design
title: "OC App 应用架构"
status: current
summary: "Contexture 声明能力，owner Module 解释业务事实；Runtime 与独立 Architecture 使用不同的应用和认证入口。"
canon: application
last_reconciled: "2026-11-23"
acceptance_questions:
  - "能力声明、模块用例和存储适配各负责什么？"
  - "Runtime 和 Architecture 为什么是两个应用？"
  - "HTTP 与 MCP 如何共享用例而不相互调用？"
  - "动作按钮如何对应 owner module 的 Skill？"
  - "源码、生成合同和现场可用性如何区分？"
---

# OC App 应用架构

术语索引：[Project](../glossary.md#project)、[Team](../glossary.md#team)。

OC App 是能力型模块化单体。[Contexture](../glossary.md#contexture) 提供声明、编译、依赖注入、
渐进披露和协议投影；[owner Module](../glossary.md#owner-module) 提供业务规则、授权和持久化端口。
框架不会替模块决定谁拥有数据，也不会替外部 Agent 运行模型。

## 1. 两个应用

Runtime 的 [Application](../glossary.md#application) 注册六个根：
`agent`、`project`、`work`、`team`、`automation`、`account`，与前端一级入口的业务模块对应
（见 [模块地图](../20-modules/modules.md)）；Audit 与 System 没有根。
它绑定 `OcApplicationRuntime`，在 `/mcp` 提供业务能力，并与 Human HTTP 共享服务。

Architecture 是独立应用和进程，根为 `one-creator-system`、`one-creator-business`，
通过 `/architecture/mcp` 披露结构和 Brain Prompt。其编译不绑定 Runtime 服务，不能执行业务写入。
Brain 是这里的架构阅读入口，不是另一个业务控制中心。
独立 [Host](../glossary.md#host) 的源码和可编译合同不等于已随原生实例交付：
native services 没有启动 Architecture，原生 bundle 也未包含完整 Architecture 运行内容。

## 2. 依赖方向

```text
Capability / Human HTTP
        ↓
Module API → Application → Domain
                           ↓ Port
                         Adapter → Storage / 外部系统
```

[Capability](../glossary.md#capability) 负责 Agent 可见的 schema、说明与调用翻译；
[Module API](../glossary.md#module-api) 是模块公开合同；
[Domain](../glossary.md#domain) 保存规则，[Adapter](../glossary.md#adapter) 实现 I/O。
HTTP 不把人类动作转成通用 Tool RPC，能力也不通过 HTTP 回调同进程服务。
跨模块协调通过公开 API 或注入的端口完成，不读取别的模块的私有仓储。

## 3. 动作属于资源的模块

`Action` 是普通 [Skill](../glossary.md#skill) 的声明来源：过程放在对应能力目录，
按钮与复制给 Agent 的短句由同一声明生成。`uses` 只能引用本模块节点；
跨模块的下一步在过程文字中指明，由 Agent 自己打开目标模块。
`ActionCatalog` 只聚合 Agent、Project、Team、Work、Automation 的动作，不执行它们、不保存运行。
人的同意要求写在动作入口指令中；真正的权限仍由服务端用例执行。

## 4. 已实现不等于已可用

源码声明证明存在合同，生成清单证明某次编译结果；通过相应测试才证明该层合同成立。
现场还需要凭据、授权、存储、运行档位以及可选外部连接。Personal 档位可以保留核心能力，
同时明确返回可选 Provider 不可用。客户端中的一个按钮也不证明目标 Agent 或外部工具在线。
服务端 Work 管租约；独立 Autopilot worker 可在另一进程驱动本机 Omnigent，
但它不是默认 desktop/native 服务，不能据此把模型执行归给 OC App。

## 代码证据

- `oc_app/bootstrap/application.py:1`：Runtime roots 与 resources。
- `oc_app/architecture/application.py:1`：独立披露应用与校验编译。
- `oc_app/bootstrap/services.py:1`：模块公开面和共享对象图。
- `oc_app/capabilities/actions.py:1`：动作约束和 Skill 生成。
- `oc_app/capabilities/action_catalog.py:1`：只读客户端目录。
- `oc_app/tests/check_application_root.py:1`：真实入口编译合同。
