# S8 · HITL 闭环(待人项 → 任一 UI 回答 → 续跑)

**状态:自动化。** 移动端、座舱和手侧都消费 Brain 的同一 `work_pending` / `work_respond` 真相。

**为什么单列**:验证待人项不会绑死在某个 agent 运行时或通知渠道上。

**旅程草案**:
1. `work_next` 原子签发 lease/run_id。
2. `work_signal(blocked, question, options)` 产生结构化待人项。
3. 任一 UI 调 `work_pending` 展示、调 `work_respond` 回答并解阻。
4. 新执行轮次重新 `work_next`，读取留痕后以 `work_signal(done)` 收口。

**核心断言**:唯一 pending 真相、回答持久化、解阻后可重新领取、终态即时写入。通知送达属于独立的渠道可用性测试，不参与业务状态机正确性。
