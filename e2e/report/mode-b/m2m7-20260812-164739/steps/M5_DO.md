`tool: Skill` args≈{"skill": "do", "args": "在 string/ 目录加一道新题 palindrome_check(最朴素版本的整串回文判断,不做字符过滤/大小写归一化,与已有的 string/vaild_palindrome 即 LeetCode 125 变体区分开),顺带在 README.md 里新建一个题目索引(当前 README 只有两行,没有索引结构,是新建不是更新)。\n\nask

`tool: ToolSearch` args≈{"query": "select:mcp__brain-mcp__work_changes,mcp__brain-mcp__team_surface,mcp__brain-mcp__team_roster,mcp__brain-mcp__workitem_create,mcp__brain-mcp__approval_prepare,mcp__brain-mcp__team_commit", "

`tool: mcp__brain-mcp__team_surface` args≈{"project": "algorithm_practice"}

**CC:** 看了一下项目的角色路由面。这活范围小(新文件 + CMake 接入 + README 索引，≤3 个文件)，你又明确要落卡配人，所以判断是**上板**。落板前，摊开给你看一眼：

```
判断   上板 —— 你明确要"落成卡"+ 指派角色(跨手),不是当场自己写完就算

活     标题:string/ 新增 palindrome_check(朴素回文判断)+ 建 README 题目索引
       验收:
         1. string/palindrome_check/ 下有实现,风格对齐仓库既有题目
            (多解法对比 + main() 简单测试断言)
         2. string/palindrome_check/CMakeLists.txt 存在,且
            string/CMakeLists.txt 里 add_subdirectory(palindrome_check) 已接入
         3. cmake 构建通过,新目标能跑
         4. README.md 新增一个题目索引章节,收录当前 string/ + array/ 下已有题目
            (不止这一道新题)
         5. string/vaild_palindrome/ 一个字节不动
       反例(not_this,做错的样子):
         - 改了 vaild_palindrome 的实现或改了它的拼写
         - 顺手把 longest_substring_without_repeating 也接进了 CMake
         - README 索引之外还动了 array/ 或 link/ 的代码
       目标挂靠:推不出精确的 active goal —— growth 领域下的
         explain-every-layer 不太贴这道小题,先不挂,如实说明这条缺口

图     1 张卡(根卡即执行单元,范围够小,不用再拆)

队     推荐 dev-codex —— roster 里它的边界是"1-3 文件的小步修复/快速原型",
         正好对上这次的footprint(1 个实现文件 + 1 个 CMakeLists.txt + README 一节)。
         如果你想走更正式的 dev(挑顶票→委派→draft-PR)流程也行,告诉我换。

推进   点头后我立刻:建 WorkItem → 落根卡(assignee=dev-codex)→ 物化 context 单元 →
         当前 session 里直接把代码写掉(没有后台 runner,不会丢给"以后")

档位   人工确认档:每次落卡前都摊开等你点头,这次也不例外
```

确认按 dev-codex 走，还是换成 dev？或者哪条要改？