# S5 · 一脑 N 项目并行(零串扰回归网)

**状态:第二梯队,journey.sh 待第一梯队全绿后授权编写。**

**为什么单列**:"跨项目污染"是 team/core/skills/oc-user-dimension.md 明文的头号反模式,但目前没有专门的交错并发回归测试。

**旅程草案**(两个真项目,如 algorithm_practice + oc-e2e-demo,交替驱动):
1. 项目 A 里 enable 某 skill,项目 B 里确认**没有**跟着出现(squad 隔离)
2. 项目 A 落卡、项目 B 落卡,交错 `/work`,验证各自只看到自己的卡(recall_board view=mine 不串)
3. 项目 A learn_deposit(project 作用域),项目 B 查记忆确认不可见(除非显式全局)
4. 两个项目并发跑时互不阻塞(无锁等待/死锁)

**核心断言**:squad/board/memory 三面零串扰;project resolver 在快速切换 cwd 下不误判。
