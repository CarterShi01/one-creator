**CC:** 我帮你看一下这个项目在 OC 里的目标和领域归属。

先加载相关工具，读取 OC 的目标/领域资源。

`tool: ToolSearch` args≈{"query": "select:ReadMcpResourceTool,ListMcpResourcesTool", "max_results": 5}

`tool: ReadMcpResourceTool` args≈{"server": "brain-mcp", "uri": "goal://focus"}

`tool: ReadMcpResourceTool` args≈{"server": "brain-mcp", "uri": "area://index"}

`tool: ReadMcpResourceTool` args≈{"server": "brain-mcp", "uri": "goal://index"}

`tool: ReadMcpResourceTool` args≈{"server": "brain-mcp", "uri": "project://index"}

**CC:** ## 你的项目现状

**项目归属：**
- **项目名** → `algorithm_practice`（算法练习）
- **所属领域** → `growth`（认知成长）
- **类别** → lab（实验室）
- **暴露度** → private（私有）

**字段绑定：**
- **关联目标** → 无（`goals: []`）
- **team 成员** → 无

---

## Growth 领域现状

这个领域专注于：
> AI 会把单点问题与专精人才完全稀释，唯一没被稀释的轴是"在人与 agent 协作的每一道边界上管理上下文"的能力。

**预算分配** → 30（活跃领域总预算 100）

**该领域的目标：**

1. `explain-every-layer`（2026-Q4）
   - 能不看文档解释 OC 每一层为什么这么设计

2. `weekly-intake`（2026-Q4）
   - 每周至少一条新信息被真正用上

---

## ⚠️ 一个需要确认的点

你的项目现在**没有直接绑定任何目标**。这算法练习本身是技能训练，但：

- 它是服务于 `explain-every-layer` 还是 `weekly-intake`？
- 还是它就是 growth 领域里的附属建设，不需要绑目标？

要不要我帮你把这个项目挂到某个具体的目标上？（用 `/ocgoal review` 可以看项目→领域→目标的完整链条）