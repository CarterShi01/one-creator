`tool: Skill` args≈{"skill": "do", "args": "在 string/ 目录新增 palindrome_check 题目(判断字符串是否回文的基础版:纯字符逐位双指针比较,不做大小写折叠/不跳过标点),并在 README.md 新建一份题目索引(README 目前只有一行文字,没有索引结构,这是新建不是更新)。\n\n关注点(done-when):\n- string/palindrome_chec

`tool: ToolSearch` args≈{"query": "select:ReadMcpResourceTool,mcp__brain-mcp__team_surface,mcp__brain-mcp__work_changes,mcp__brain-mcp__workitem_create,mcp__brain-mcp__approval_prepare", "max_results": 10}

`tool: mcp__brain-mcp__team_surface` args≈{"project": "algorithm_practice"}

**CC:** 查了路由面(`team://surface/algorithm_practice`),现在给你摊开一屏,点头后我就落卡并直接开始做。

**判断**:上板。理由——你提到"该配谁干"意味着可能不是这次对话直接收尾,按"跨手"判据落一张 WorkItem+Card,留执行记录。

**活(WorkItem 草案)**
- 标题:`string/ 新增 palindrome_check 基础回文题 + README 题目索引`
- 验收(success_criteria):
  1. `string/palindrome_check/palindrome_check.cc` — 纯字符逐位双指针比较,不做大小写折叠/不跳过标点
  2. `string/palindrome_check/CMakeLists.txt` — 照抄 `longest_palindrome` 的模式
  3. `string/CMakeLists.txt` 新增一行 `add_subdirectory(palindrome_check)`
  4. `README.md` 新建题目索引,覆盖现有 7 道题(含新这道)
  5. cmake 能正常 build,不破坏现有目标
- 约束(constraints):不碰 `vaild_palindrome` 现有实现 / 不处理 build 目录混乱等仓库杂项 / 不引入测试框架
- goal 挂靠:**无**——仓库没有 Goal/Area 声明,如实说明先不挂,不阻塞
- 关注点三件(ask):直接带上刚才 `/ask` 的原话、前提、not_this

**图**:只需 **1 张卡**——一个 `.cc` + 两处配置改动 + 一节 README,是"一个执行者能独立交接的单元",拆更细只会增加噪声。
- 卡:`实现 palindrome_check 基础版 + 更新 CMakeLists + README 索引` → assignee **`dev`**

**队**:当前 squad 只挂了 `dev`,这活规模小,`dev` 一个人做完全够,不需要拉 `architect`/`code-reviewer` 这类额外角色。如果你想要人复核一遍,可以事后追加一次 `code-reviewer`,但不是必须项。

**推进**:点头后,我(以 dev 身份)当前 session 直接把三个文件改完并跑一次 cmake build 验证,不需要后台 runner。

**档位**:人工确认档,这一次点头之后我就直接执行到底,不会再中途打断你。

---
确认落卡并开始做吗?还是要改哪里?