---
ticket: YYYY-MM-DD-<slug>
side: dev            # 本文件只有 Windows 开发机能写
round: 1             # 每加一轮 +1
---

# <单子标题> — brief(dev → core)

> ⚠️ **core 只读本文件。** 有意见写进 `report.md`,不要改这里。

## 目标

<一句话说清这次要达成什么。不是"部署一下",而是"让北京机的网关能穿隧道取到私域快照"。>

---

## R1

### 基于哪个 commit

```
one-creator@<sha>     <一句话:这版里有什么>
oc-cockpit@<sha>      <一句话>
```

> 没有 sha,core 就不知道拉到哪个版本,"我这儿是好的"会变成扯皮。

### 请 core 执行

```bash
# 可直接粘贴执行,不要写"部署一下"这种需要再翻译的话
git pull --ff-only
...
```

### 怎么算成功

- <期望的输出 / 状态码 / 日志里应该出现的那一行>
- <例:curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8790/health → 200>

### 怎么算失败(以及失败时请额外贴什么)

- <例:若 /cockpit/* 返回 503,请额外贴 `tailscale status` 与网关日志末 20 行>

### 已知风险 / 不可逆动作

- <例:改 ACL 可能切断现有的手 —— 动手前先存一份 ACL 快照>
- <没有就写"无">
