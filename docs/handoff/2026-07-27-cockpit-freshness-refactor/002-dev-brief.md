---
ticket: 2026-07-27-cockpit-freshness-refactor
seq: 002
side: dev            # dev = Windows 开发机
---

# 座舱数据新鲜度重构 — 002 · dev → core

> ⚠️ **本文件推上去之后不再修改。**

## 更正上一条

**更正 001 的「基于哪个 commit」一节** —— 那里写的是占位符 `<本条 push 后的 sha>`,
因为 001 本身就在那个 commit 里,写的时候还拿不到 sha(鸡生蛋)。
按协议不改已推的文件,在此补上:

```
one-creator@5812be3   本次重构(A 类实时读 / B 类落盘 / TTL 默认关 / doctor 降到每小时)
one-creator@4ae43e0   前置:003 的 health 落盘 + 跨进程再入保险 —— 已在核心机
oc-cockpit@(不涉及)   本次不碰公网仓,前端轮询维持 120s
```

`git pull --ff-only` 后 `git log --oneline -1` 应当看到 `5812be3`。

**001 的其余部分全部有效**,照它执行即可。

## 顺带补一条 001 没写清的

001 第 2 步的 usage 播种命令是:

```bash
docker exec oc-hermes-agent python3 /one-creator/team/team-ops/usage/sweep.py
```

注意路径是**容器内**的 `/one-creator/...`,不是宿主的 `~/one-creator/...`
(`./team` 挂在容器的 `/one-creator/team`)。若报 `No such file or directory`,
先 `docker exec oc-hermes-agent ls /one-creator/team/team-ops/usage/` 确认挂载。

落盘落在容器内的 `$HERMES_HOME/projects/one-creator/usage-sweep-state.json`,
对应宿主的 `hermes-home/projects/one-creator/usage-sweep-state.json`(同一个 bind mount)。
