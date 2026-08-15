# S7 · partner 第二人协作(同板 + 身份边界)

**状态:已自动化，纳入 `run-all.sh` 回归。**

**为什么单列**:archive/2026-07-08-exploration 的 P1–P5 测过 partner 单人雏形(上手/失明/recall/learn/整板守卫全过),
但没测过"两个人同时在同一个项目板上协作"的场景。

**旅程草案**:
1. founder 通过统一 MCP 落卡 3 张,分给不同 assignee
2. partner 经同一 MCP `/work` 消费自己的卡，数据隔离不依赖第二端口
3. founder 和 partner 同时对同一板操作(founder 加卡、partner 领卡)不互相踩踏
4. partner 只读检查同板状态，但不能误执行其他 assignee 的卡

**核心断言**:统一 wire 下 principal/scope 边界成立;卡分配正确;无 race condition。
