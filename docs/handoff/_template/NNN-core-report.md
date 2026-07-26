---
ticket: YYYY-MM-DD-<slug>
seq: NNN             # 三位序号,与文件名一致
side: core           # core = 核心机
status: in-progress  # in-progress(还在做) | needs-dev(球回给 dev) | done(关单)
---

# <单子标题> — 00N · core → dev

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。
> 这条规则就是从"往已推的 report 里追加、对方漏读"那次事故来的。

## 更正上一条?(可选)

<如果这条是在更正/补充自己之前的某条,在这里点明是哪条、改了什么。没有就删掉本节。>

## 实际部署的 commit

```bash
$ git rev-parse --short HEAD
<sha>                     # ← 你实际拉到的,不是 brief 里说的那个
```

> 两者不一致是最常见的"幽灵故障"来源,所以这一栏必填。

## 结果

<一句话:成了 / 卡在哪一步>

## 命令原文与退出码

```bash
$ <原样贴命令,不要转述>
<输出>
exit=<退出码>
```

## 最小可诊断日志片段

> 只贴:失败命令 + 退出码 + 报错前后各约 20 行。**超过 100 行说明还没定位**,先缩小范围。
> **提交前自查密钥**:token / 密码 / cookie / authkey / `.env` 全文 —— 一律打码。
> 已经泄漏的,**先轮换再说**(见 README §5.3),不要只改文件。

```
<片段>
```

## 环境事实

> 写**可核验的事实**,不写判断。✅「tailscale status 显示网关不在线」 ❌「网络好像有问题」

- <例:tailscale ip -4 → 100.x.x.x>
- <例:docker compose ps 里 brain-mcp-orchestrator 状态 Up 3 minutes>

## 阻塞 / 疑问(给 dev 的)

- <说清你需要 dev 做什么判断或改什么;没有就写"无">

## 结论上浮(关单时填)

> 会影响未来决策的结论,写清它该进哪个 ADR / runbook。
> handoff 是流水不是索引 —— 长期结论留在流水里 = 下次没人找得到。

- <没有就写"无">
