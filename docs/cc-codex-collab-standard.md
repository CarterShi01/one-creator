---
doc: reference
title: "跨机协作标准 — CC(Ubuntu)设计 ↔ Codex(Windows)执行,git 当总线、文档当契约"
status: current
summary: "CC(Ubuntu)设计 ↔ Codex(Windows)执行,git 当总线、文档当契约"
last_reconciled: "2026-07-26"
---

# 跨机协作标准 — CC(Ubuntu)设计 ↔ Codex(Windows)执行,git 当总线、文档当契约

> **状态:现行标准,自 [`windows-vps-build-runbook.md`](windows-vps-build-runbook.md) 起执行。** 凡是"一台机设计/一台机执行"的跨机任务,**都按本标准的文档模板写**。
> 这是 glue-only + 联邦哲学的延伸:两台机各司其职,**不共享文件系统、只共享一条 git 总线**,文档是机器间唯一契约。

---

## 0. 三台机、一条总线(2026-07-26 起区分开)

| | Ubuntu VPS | Windows Server VPS | Windows 开发机(本机) |
|---|---|---|---|
| 是什么 | **主控机 / 开发机**:Hermes(大脑)+ CC + one-creator 开发 | **皇冠明珠 / 暴露执行机**:装各 app + 登录态 + 四层 MCP | **本地开发机(非暴露)**:日常开发、跑实现 |
| 角色 | **设计权威** —— 出 spec、写文档、`commit`、`push` | **Windows 侧执行者** —— `pull` 最新文档照做 | **实现执行者** —— 读 brief、写代码、`commit`/`push` |
| repo 写权 | ✅ push | ❌ **只读、不给 push**(暴露机被攻陷也炸不了 repo) | ✅ push(走 WSL 的 SSH 钥匙) |
| 谁 | CC(one-creator 侧) | Codex | Claude Code / Codex |

> ⚠️ **别把后两台混为一台**:Windows Server **VPS** 是暴露的皇冠明珠,只读约束**保留**;
> **Windows 开发机(本机)** 是另一台本地非暴露机,有 push 权。两台是两台。

**总线 = `one-creator` repo(GitHub)。** 各机不互相 SSH、不共享盘,**只通过 git 交接**。

## 1. 方向与信任(谁能 push)

> ⚠️ **变更(2026-07-26):区分三台机,写权按"是否暴露"分级。**
> 只读约束是给**暴露的 Windows Server VPS**的,**保留**;本地**Windows 开发机**非暴露,给 push。

- **CC → Codex(主流向仍在)**:CC 在 Ubuntu 写 spec/runbook → `push master`。各 Windows 侧 `pull` 最新文档 → 照做。
- **Windows Server VPS(暴露)= 只读**:对 repo **不给 push master 权**。被攻陷时攻击者只读不到写,炸不了核心 repo。回报走"产物留本机 + 里程碑转述给 CC"或独立低信任 handoff repo。
- **Windows 开发机(本机,非暴露)= 可 push**:实现产物(代码/文档)可直接 `commit`/`push`(走 WSL 的 SSH 钥匙)。设计权威仍在 Ubuntu(有分歧回私域对齐)。**钥匙安全成为新信任边界**,别让私钥外泄。
- **不可逆/对外/花钱/改凭证** → 靠**结构性隔离**兑现(暴露机只给只读 key、容器手拿不到凭证),不靠审批门。

> 写权分级靠钥匙,不靠纪律文本 —— 钥匙给不给就是边界本身。

## 2. Windows 侧 git 接入(一次性)

1. 装 git(`winget install --id Git.Git -e`)。
2. **钥匙按机分级**:
   - **Windows Server VPS(暴露)= 只读 deploy key**,`.pub` 加到 GitHub → Settings → Deploy keys **不勾 Allow write access**:
     ```powershell
     ssh-keygen -t ed25519 -f $env:USERPROFILE\.ssh\id_oc_ro -C "windows-vps-readonly"
     ```
   - **Windows 开发机(本机)= 可写 key**(账号级 SSH key,或 deploy key **勾 Allow write access**)。本机钥匙在 **WSL** 侧,不在 Windows 原生:
     ```bash
     ssh-keygen -t ed25519 -f ~/.ssh/id_oc -C "windows-dev"
     ```
   ⚠️ 用非默认名时,`~/.ssh/config` 加 `Host github.com` / `IdentityFile <路径>` / `IdentitiesOnly yes`,否则 git 不认 key。**repo 公有** → 直接 https clone,免 key。
3. **checkout 粒度按机分**:暴露 VPS 只需文档 → `sparse-checkout` 只拉 `docs/`;本地开发机跑实现 → 全量 clone。
   ```
   # 暴露 VPS(只读、只要 docs):
   git clone --filter=blob:none --sparse <repo-url> one-creator
   cd one-creator; git sparse-checkout set docs
   ```
4. 日常:`git pull` 取最新 spec。

## 3. 文档模板(每个跨机任务 doc 必须这样分块)

```
# <任务> runbook
## 0. 共享目标 / 上下文          ← 两边都读
## A. CC(Ubuntu)侧 prompt        ← 设计 / 写文档 / 大脑端注册 / 提交
## B. Codex(Windows)侧 prompt     ← 可直接贴 Codex 的执行指令
##    B.0 先 git pull 取最新本文档
## C. 只有人能做的硬边界          ← 扫码 / 账号授权 / tunnel run / 审批
## D. 验证 / 回报                  ← 自测命令 + Codex→你→CC 的回报点
```
**铁律:A 段和 B 段物理分开、各自成块、各自可整段贴给对应 agent。** 不混写。

## 4. 命名与位置

- 跨机任务文档放 `docs/`,文件名 `*-runbook.md`。
- 一个任务一份 runbook;跨任务复用的抽象(如四层手、WorkMode)留在各自 pattern/blueprint 文档,runbook 用链接引用、不复制。

## 5. 权限畅通(Windows Server VPS · 暴露工作机)

> 本节针对**暴露的 Windows Server VPS**(皇冠明珠);本地 Windows 开发机不受此节只读约束(见 §0/§1)。

- **Codex 装机用 Administrator**(装机器级软件 + cloudflared 服务);**persona runtime 用标准用户**(§见各 runbook 的多-persona 节)。
- **git 只读 deploy key**(§2),不给写权。
- **审批 `manual`**:皇冠明珠机,敏感动作逐个确认。
- 你日常在这台机工作 = 正常人用;这台机的约束来自**只读 deploy key + 审批 manual**这两道机制,不靠纪律文本。

---

## 为什么这样定

CC 在 Ubuntu 掌握全局设计与 repo,Codex 在 Windows 只读消费文档、就地执行——**职责单一、信任最小、交接可审计(全在 git history)**。等于把"大脑设计 / 手执行"的分工,从一台机内扩展到两台机之间,介质换成 git。与 [`workmode-per-profile-hand-isolation`] 的隔离原则、team/core/skills/oc-memory-tiering.md 的"联邦记忆"与 design canon 的 glue-only 同源。
