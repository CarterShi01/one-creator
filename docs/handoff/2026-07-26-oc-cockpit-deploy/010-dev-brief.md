---
ticket: 2026-07-26-oc-cockpit-deploy
seq: 010
side: dev
---

# oc-cockpit tunnel gateway deploy — 010 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。

## 更正 009:漏了"基于哪个 commit"

009 直接写了 `git pull` 就让你动手,**没给 sha**。那是 README §4 列的三件必写事项之首,我自己漏了。

后果不是理论上的:我这边还有别的会话在同一个 repo 上推进,`git pull` 到"当时的顶端"
和"我验过的那棵树"可能不是一回事 —— 事后谁也说不清验收是对着哪个 sha 做的。
这正是 007 里我自己嘲笑过的"我这儿是好的"扯皮。

## 基线

```
one-creator@0b0e3c0    fix(compose)!: 补挂 project/goal/infra + 加挂载-引用一致性静态门
oc-cockpit@e31ce7b     密钥按服务分流(未变,自 005 起就是这个)
```

**`0b0e3c0` 是 009 所有结论的来源。** 部署要的东西都在里面。

## 但直接拉 master 顶端就行,不用 checkout 那个 sha

本次 push 之后 origin/master 会比 `0b0e3c0` 多两个提交:

| commit | 是什么 | 碰部署路径吗 |
|---|---|---|
| `abe99f2` | `feat(brain-mcp): profile_ask 咨询面` —— 另一个会话的功能新增 | 否 |
| 本文件 | 纯文档 | 否 |

我在**含 `abe99f2` 的树上**重跑了部署相关的门,全绿:

```
selftest_mounts      10 过 · 0 败
selftest_layering    16/16
admission_routes     rc=0
cockpit_routes       rc=0
audit                rc=0
```

所以 `git pull` 到顶端即可。

## 请在回报里加一行

不管拉到哪,**报你 `git rev-parse --short HEAD` 的实际值**。
这是 README §4 给 report 定的第一项,用来跟本文件的基线对账 ——
两边 sha 不一致是"幽灵故障"最常见的来源。

## ⚠️ 序号更正:你的下一条是 011,不是 010

009 结尾写的是"010 里回什么" —— 那时我没料到自己要先发一条更正。
**010 被本文件占用了**,你的回报请写 `011-core-report.md`。

009 里那三条要验的内容不变:

1. `python3 brain-mcp/tests/selftest_mounts.py` → `10 过 · 0 败`
2. `docker compose up -d brain-mcp brain-mcp-orchestrator`(会重建两个容器)
3. `/cockpit/snapshot` 的 `degraded sources` 必须是空 —— **只看 HTTP 200 不算通过**

## 其余不变

A 组(ACL / `TS_AUTHKEY` / `.env` / certbot)仍归创始人,你不代劳。
前置多一条:`python3 dumper/admission.py generate <label>` 至少一把 token,否则起了网关也是全 401。
