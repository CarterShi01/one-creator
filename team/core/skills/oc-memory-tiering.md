---
name: oc-memory-tiering
description: OC 记忆分层原则:Storage 中心 Memory、项目 repo、各 Hand/Provider 原生记忆与 runlog 各归其位。任何 memory 写入前先判断 authority，不将 Hermes Provider Memory 当作 OC Memory。
version: 2.0.0
license: internal
metadata:
  hermes:
    tags: [memory, architecture, system]
---

## 记忆分层

不是所有 Hand 的决策/记忆都塞进 Brain，更不能塞进 Hermes Home 当作共享真相。

- 跨项目、跨 Hand 的精选事实/用户偏好/全局约定 → Storage `memory.global`。
- 项目共享经验 → Storage `project.memory`，经 Brain `learn_deposit` 写入。
- 与代码强绑定的架构决策 → 项目自己的 repo。
- 每只 Hand 的本地 auto-memory → 各自原生配置根，不自动并入 OC。
- Hermes `provider.hermes.home/memories` → Provider 私有 continuity/策展输入；Brain 可读取精选 `MEMORY.md`/`USER.md`，但它们不是 OC Memory authority。
- 会话/runlog → 对应 Provider/Hand 的运行记录；需跨手共享时只上浮结论或指针。

只有“会改变未来跨任务决策”的高价值结论才上浮到 OC Memory；其余留在原位，OC 存指针。**联邦记忆，引用而不吞并。**

Claude Code/Codex 原生 memory 若值得跨机器、跨手、跨会话共享，改走 `/learn` 或明确调用 `learn_deposit`。不要把同一条同时写进本地 memory 和 OC Memory。
