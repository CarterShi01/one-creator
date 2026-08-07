---
name: oc-memory-tiering
description: OC 记忆分层原则(大脑当索引不是仓库):跨项目/共享记忆 vs 项目自己 repo vs 每只手原生记忆 vs 待建的 runlog 层,该写哪一层、什么值得"上浮"进大脑。任何要往 memory 写东西、或 Claude Code auto memory 提醒"要不要记住"时先读这个,判断该落本地 memory 还是走 /learn 分流到 OC 项目记忆——不要同一条同时塞两处。原是 CLAUDE.md 常驻段,渐进式暴露重设计(2026-08-07)搬到这里按需读。
version: 1.0.0
license: internal
metadata:
  hermes:
    tags: [memory, architecture, system]
---

## 记忆分层(大脑当索引,不是仓库)

不是所有手的决策/记忆都塞进大脑。大脑记忆(`hermes-home/memories` 的 MEMORY.md / USER.md)是
**有界、精选**的快照(Hermes 每轮注入系统提示、有字数上限),只放:跨项目长期有效的高层事实、
用户画像、全局约定,以及**指针**——指向详情在哪。详情各归其位:
- project 级关键决策 → 该项目**自己的 repo**(随代码走,不进大脑)
- 每只手的原生记忆   → 各自项目内的位置;大脑不强行合并
- 对话/运行细节       → 🚧 **待建**(拟落 `hermes-home/memories/runlogs/`,runlog-export 尚未实现)。
  意图与目标见 [`docs/briefs/memory-plane-intent-and-goals.md`](docs/briefs/memory-plane-intent-and-goals.md),
  当前卡在哪见 [`docs/TODO.md`](docs/TODO.md)。**在它建起来之前,这一档没有落点** ——
  别按"已经在自动归档"来推理。

只有"会改变未来跨任务决策"的高价值结论才**上浮**进大脑(例:某只手在某条件下不可靠、
某约定全局适用、用户的硬偏好);其余留在原文件,大脑用指针引用。**联邦记忆,引用而不吞并。**

Claude Code auto memory 若提醒"要记到记忆中么":只关于本机/本手偏好的留给 Claude Code 本地记忆;
需要跨机器、跨手、跨会话共享的项目经验,提醒用户改走 `/learn` 分流,或明确调用 `learn_deposit`
写入 OC 项目 memory。不要把同一条同时塞进本地 memory 和 OC memory。

