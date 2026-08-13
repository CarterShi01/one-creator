**CC:** 我看到你的项目是 `algorithm_practice`。现在让我查看这个项目的完整状态。

`tool: Bash` args≈{"command": "find /home/claude-user/workspace/algorithm_practice -name \"*.yaml\" -path \"*/project/*\" -o -name \"*.yaml\" -path \"*/goal/*\" 2>/dev/null | head -20", "description": "Find project and

`tool: Read` args≈{"file_path": "/home/claude-user/workspace/algorithm_practice/.oc/team.json"}

`tool: Read` args≈{"file_path": "/home/claude-user/workspace/algorithm_practice/.oc/squad.json"}

**CC:** 我看到你的项目本地配置,但无法在这个非交互环境中直接连接到 Cockpit 来查询完整的目标/领域信息。以下是已知的状态:

**当前项目**  
- **项目标识**: `algorithm_practice`
- **分配角色**: `dev`(开发)

**已加载的本地配置**  
- `.oc/project`: 项目 ID 已记录
- `.oc/squad.json`: 当前手指定为 `dev` profile(后端实现角色)
- `.oc/team.json`: 团队角色表已加载(27 个标准角色+capabilities)

**缺失的信息** ⚠️  
我现在无法查看:
- ❓ 这个项目**归属哪个 Area(领域)** 
- ❓ 挂在**哪些 Goal(目标)**
- ❓ 项目的完整声明(title/category/exposure/members)

---

**下一步** — 三个入口:

1. **`/brain "algorithm_practice 项目在 OC 里是什么身份?归属哪个领域和目标?"`**  
   → 通过 Hermes 实时查 Cockpit 数据库

2. **`/project check`**  
   → 校验本地声明与远端一致性(如果有本地 goal/project 声明文件)

3. **在 Cockpit 页面** — 去 Projects 面板直接看「algorithm_practice」卡片

你想用哪个入口?