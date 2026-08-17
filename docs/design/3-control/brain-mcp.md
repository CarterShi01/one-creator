---
doc: design
title: "Brain MCP — 机器可调用面"
status: current
canon: control
owns: [brain-mcp]
summary: "Brain MCP 把 DomainSurface 编译成机器可调用面，按域组织不按技术分层，usecases/ 承担跨域写的次序，让各域仍然只懂自己的事。"
acceptance_questions:
  - "业务公民的语义怎么变成 agent 真的能调用的工具，中间经过哪些编译步骤？"
  - "Brain MCP 和 Agent Profile 各自负责什么，为什么是平级而不是包含关系？"
  - "编译出来的两份产物分别是哪个文件，谁消费它们？"
  - "一个 agent 看得见哪些工具，这件事由什么决定？"
  - "为什么 endpoint、密钥和安装路径不许出现在这一层？"
last_reconciled: "2026-08-17"
---

# Brain MCP

## 这一枝解决什么问题

业务代码里写着"一个工作项可以被接受"，而一只 agent 需要的是"有个叫 `workitem_accept`
的工具，参数长这样，调用前要人点头"。中间这段翻译如果靠手写，就会有两份真相：
代码改了、工具描述没改，agent 于是拿着过时的说明去调用。

这一枝的做法是：**翻译由编译器做**。业务公民只声明一次——用一个
[Manager](../glossary.md#manager) 或一份 `domain.yaml`，编译出它的
[DomainSurface](../glossary.md#domainsurface)（见 [`../2-citizens/citizens.md`](../2-citizens/citizens.md)），
机器面和身份面各自从同一份声明生成，两者都不许手写。

## 两个平级投影

```
各公民的 Manager / domain.yaml
          │ 编译  domain/compiler/
          ▼
  .gen/domain-surfaces.v2.json          ← 唯一的中间真相
       ├──────────────┬──────────────┐
       ▼              ▼
   brain-mcp/     agent-profile/
       │              │
       ▼              ▼
 .gen/mcp-client-   agent-profile/.gen/
  manifest.v1.json   release/catalog.json
       │              │
       └──────┬───────┘
              ▼
        distribution/   （见 ../4-distribution/）
```

**两者平级，谁都不经过谁。** [Brain MCP](../glossary.md#brain-mcp) 回答"这个工具怎么调"，
[Agent Profile](../glossary.md#agent-profile)（见 [`agent-profile.md`](agent-profile.md)）
回答"这个 agent 是谁、需要哪些工具"。
身份面塞进控制中心，换一套 agent 人格就要改控制中心；工具注册塞进身份面，
每个 agent 就各自维护一份工具表。

## 按域组织，不按技术分层

`brain-mcp/` 按**域**组织：

| 目录 | 干什么 |
|---|---|
| `server.py` | 装配器：按 [principal](../glossary.md#principal) × 角色注册这次会话能看到的工具 |
| `surface_registry/` | 工具与读面的统一注册图，并投影出对外清单 |
| `kernel/boundary/` | 所有边界纪律，见 [`boundaries.md`](boundaries.md) |
| `domains/` | 承重域：每个域拥有自己的不变量与存储适配 |
| `usecases/` | 跨域写编排：开工、拆卡、验收、放弃、收尾 |
| `app/` | 组装与聚合：HTTP 入口、给人的快照、上下文编译 |
| `offline/` | 不在请求路径上的活：派发、采集、清理 |

发布产物是 `.gen/mcp-client-manifest.v1.json`：**125 个操作、27 个读面、22 个服务端、
21 个连接器**（由 `brain-mcp/surface_registry/surface_client_manifest.py:7` 编译）。

`usecases/` 这一层存在的理由是**跨域的写必须有次序**。开一件工作要同时碰
[WorkItem](../glossary.md#workitem)、[Work Unit](../glossary.md#work-unit) 目录和卡片图；
把这个次序放进任何一个域，那个域就开始知道别人的事。放在 usecases 里，各域仍然只懂自己。

## 这一层明确不许有什么

`brain-mcp/` 与 DomainSurface 都不许携带：

- 具体是哪只[手](../glossary.md#hand)、endpoint 地址
- 任何密钥
- 目标运行时的文件路径、插件与钩子的形状

这些属于[分发](../glossary.md#distribution)（[`../4-distribution/`](../4-distribution/)）。

**理由是可替换性。** 公民和控制中心一旦知道自己会被装到哪里，换一个 agent 生态就要改它们；
而它们本该是最稳定的一层。判断方法很简单：**这个字段换一只手会不会变？会 → 它不属于这里。**

## 自检

```bash
python3 domain/compiler/build_surfaces.py --check    # 中间真相有没有漂
python3 brain-mcp/ops/compile-client-manifest.py --check  # 发布物与源是否一致
```

两个都带 `--check` 式的漂移门：**编译产物必须已提交**，源改了没重编就报红。
这样"产物落后于源"不会安静地存在。
