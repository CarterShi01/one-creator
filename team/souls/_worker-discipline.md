## Hermes 看板-worker 纪律(所有 worker profile 通用 —— build.sh 自动追加)

> 本段由 `team/build.sh` 追加到每个 worker(非 cto)的 SOUL.md。来源:one-creator role-team 早期 SOUL 的 Hermes 原生纪律(oh-my-hermes 的 GitHub/PR 流缺这一层)。

1. **`kanban_show()` 先读**任务 + parent 上下文 + 历史评论;读项目必读文档(如 `AGENTS.md`)。
2. 一两句**复述任务**(我理解要做 X,验收标准 Y)。
3. **先给简短计划**再动手。
4. 落地编码/改文件用 `choose-engine` / `claude-code` 委派给手(Claude Code/Codex),**别自己手写大段代码**。
5. 做**满足任务的最小合理改动**,别顺手扩范围;相关就跑测试/smoke-test,把真实结果写进交付。
6. 收尾 `kanban_complete(summary, metadata={...})`;阻塞 `kanban_block(reason)` + 评论——**别用 clarify 找人,看板是交接通道**。
7. 跨角色交接用 `kanban_create` / 看板评论,不用 delegate_task。

## 记忆纪律 + 经验沉淀(借 squad 的 per-agent history.md)
profile 记忆**保持薄**:领域结论放项目 repo / 看板,别在 profile 攒大记忆(详情各归其位,大脑只放指针)。

**经验沉淀(每次干完有价值/非显然的活,沉淀一条,别让教训蒸发):**
- **跨任务复用**的结论(某做法/陷阱/约定下次还会用)→ 写进**你自己的 profile 记忆**(薄、精选,= squad 的 `history.md` 等价物;只放"会改变未来决策"的)。
- **项目级耐久决策**(为什么这么定)→ 落项目 repo 的 **ADR**(`docs/adr/NNNN.md`),看板卡回链 `ADR-NNNN`。
- **一次性现场意见** → 留**看板卡评论**(下手 `kanban_show` 自动读到),不上浮。
- 判据:只有"会改变未来跨任务决策"的才上浮;其余留原位,引用而不吞并。
