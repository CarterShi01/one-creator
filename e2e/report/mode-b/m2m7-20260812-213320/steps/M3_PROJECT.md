**CC:** 我帮你查一下这个项目的成员和权限配置。先读项目的完整声明。

`tool: ReadMcpResourceTool` args≈{"server": "brain-mcp", "uri": "project://algorithm_practice"}

**CC:** ## 项目 `algorithm_practice` 的成员与权限

**当前配置：**
- **成员列表** → `[]` (空)
- **exposure** → `private`（私有项目）
- **board** → `algorithm_practice`

**现状解释：**
这个项目现在**没有显式分派给任何成员**。作为私有项目，只有创始人（你）能访问。

---

## 如果要添加成员或改权限

Project 声明层面，能配的是：

| 字段 | 现状 | 能改吗 |
|------|------|-------|
| `members` | [] | ✅ 可以通过 `/project upsert` 添加 |
| `exposure` | private | ❌ 只能由创始人在声明文件改，改成 public 后不可逆 |
| `division` | （未设置） | ✅ 可以通过 `upsert` 设置 (strategy/product/engineering/knowledge) |

**权限模型的细节**（谁能读/写/执行）不在 Project 声明里，而在：
- Team 的 `squad` 配置（角色编制）
- Board 上每张卡的 assignee/reviewer（工作流权限）
- 如果有 hand lease 的，也由 work_runner 管

---

## 下一步选项

1. **要添加成员？** 
   ```
   /project upsert algorithm_practice
   ```
   然后在 members 里加 hand 或角色

2. **要改 division（业务分类）？**
   比如从无到 "engineering"、"knowledge" 等

3. **只是看 board 上谁在干什么？**
   ```
   /work items algorithm_practice
   ```

你现在想改什么吗？