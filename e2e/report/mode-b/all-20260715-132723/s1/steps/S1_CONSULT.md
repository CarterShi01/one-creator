**CC:** 看了下仓库状态，有两点先说清楚：

1. **已有 CMakeLists.txt**：最近一次提交 `e38ec60` 就是"Add CMakeLists.txt for unified C++ build configuration"，而且已有 `build/` `build_test/` 目录。这活可能已经做了一部分。
2. **新增目录未入构建**：`link/merge_two_sorted_lists/`、`link/reverse_linked_list/`、`string/valid_parentheses/` 等是未跟踪状态，可能需要补进 CMakeLists.txt。

**咨询结论：**

| 维度 | 结论 |
|---|---|
| 角色 | `dev`（纯实现，没有架构决策，不需要 architect） |
| 需要新开 skill/tool | **不需要**——编辑 CMakeLists.txt 是标准文件操作，现有工具够用 |
| 是否可直接干 | 可以，这是本地可逆操作，没有触碰任何硬门 |

**建议下一步：**
- 先让我读一下现有的 CMakeLists.txt，确认结构，再告诉你缺什么、改哪里
- 你确认后直接动手，不必走看板（任务规模小，单卡都嫌重）

要继续吗？还是你有具体的构建结构想法（比如每个子目录独立可执行 vs. 统一一个 target）？