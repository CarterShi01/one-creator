# `context/session/` — 会话(component)

**这个目录只有协议,没有实现 —— OC 不拥有这一类 context。**

它登记的 2 条 carrier(`hand-session-transcript` · `hermes-card-context`)声明在
`execution/domain.yaml`,`truth_owner: federated` —— truth 在 harness 与 Hermes 那边,
OC 登记但管不着。

## 那为什么还要登记

**只为一件事:`promote_to`。**

```
hand-session-transcript  →  workitem · principal
hermes-card-context      →  workitem
```

不入表 ⟹ 那条上浮边不存在 ⟹ **会话的结论永远上不来**。
这两条的 `exposure: none` 是因为它们**是**窗口本身,不是进窗口的东西。

设计见 [`docs/design/context-layers.md`](../../docs/design/context-layers.md) §2。
