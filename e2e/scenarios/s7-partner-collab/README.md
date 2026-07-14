# S7 · partner 第二人协作(同板 + 失明边界)

**状态:第二梯队,journey.sh 待第一梯队全绿后授权编写。**

**为什么单列**:archive/2026-07-08-exploration 的 P1–P5 测过 partner 单人雏形(上手/失明/recall/learn/整板守卫全过),
但没测过"两个人同时在同一个项目板上协作"的场景。

**旅程草案**:
1. founder(座舱)落卡 3 张,分给不同 assignee
2. partner(thin)`/work` 只看到分给自己的卡(不是全部)
3. founder 和 partner 同时对同一板操作(founder 加卡、partner 领卡)不互相踩踏
4. partner 想看板上"别人的卡进度"→ 走只读视图还是被拒(边界一致性)

**核心断言**:失明边界在并发下依然成立;卡分配可见性正确;无 race condition。
