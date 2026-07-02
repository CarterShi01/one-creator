---
doc: reference
title: "跨机协作标准 — CC(Ubuntu)设计 ↔ Codex(Windows)执行,git 当总线、文档当契约"
status: current
summary: "CC(Ubuntu)设计 ↔ Codex(Windows)执行,git 当总线、文档当契约"
last_reconciled: "2026-07-03"
---

# 跨机协作标准 — CC(Ubuntu)设计 ↔ Codex(Windows)执行,git 当总线、文档当契约

> **状态:现行标准,自 [`windows-vps-build-runbook.md`](windows-vps-build-runbook.md) 起执行。** 凡是"一台机设计/一台机执行"的跨机任务,**都按本标准的文档模板写**。
> 这是 glue-only + 联邦哲学的延伸:两台机各司其职,**不共享文件系统、只共享一条 git 总线**,文档是机器间唯一契约。

---

## 0. 两台机、两个 agent、一条总线

| | Ubuntu VPS | Windows Server VPS |
|---|---|---|
| 是什么 | **主控机 / 开发机**:Hermes(大脑)+ CC + one-creator 开发 | **日常工作机 / 执行机**:Codex 辅助,装各 app + 登录态 + 四层 MCP |
| 角色 | **设计权威 + repo 权威** —— 出 spec、写文档、`commit`、`push` | **Windows 侧执行者** —— `pull` 最新文档、干 Windows 的活 |
| 谁 | CC(one-creator 侧) | Codex |

**总线 = `one-creator` repo(GitHub)。** 两台机不互相 SSH、不共享盘,**只通过 git 交接**。

## 1. 方向与信任(谁能 push)

- **CC → Codex(主流向)**:CC 在 Ubuntu 写 spec/runbook → `push master`。Codex 在 Windows `pull` 最新文档 → 照做。
- **Windows = 皇冠明珠 + 日常工作机(更暴露)→ 对 repo 只读,不给 push master 权**。被攻陷时攻击者只读不到写,炸不了你的核心 repo。
- **Codex → CC 回报(轻量)**:Windows 侧产物(`SETUP.md`、状态、日志)**留在本机**;里程碑由你**转述给 CC** 记录进文档。需要更紧的回路再加独立低信任 handoff repo(不让工作机碰 one-creator 的写权)。

> 不可逆/对外/花钱/改凭证 → 仍走 L6 七类硬门([`hitl-governance.md`])。

## 2. Windows 侧 git 接入(一次性)

1. 装 git(`winget install --id Git.Git -e`)。
2. **repo 私有** → 在 Windows 生成**只读 deploy key**,把 `.pub` 加到 GitHub repo → Settings → Deploy keys(**不勾 Allow write access**):
   ```powershell
   ssh-keygen -t ed25519 -f $env:USERPROFILE\.ssh\id_oc_ro -C "windows-codex-readonly"
   ```
   ⚠️ key 用了**非默认名** `id_oc_ro` → 必须让 git 知道用它,否则 clone 不认 key 而失败。二选一:
   - `~/.ssh/config` 加 `Host github.com` / `  IdentityFile ~/.ssh/id_oc_ro` / `  IdentitiesOnly yes`,或
   - 跑前设 `$env:GIT_SSH_COMMAND = "ssh -i $env:USERPROFILE\.ssh\id_oc_ro -o IdentitiesOnly=yes"`。

   **repo 公有** → 直接 https clone,免 key。
3. **sparse-checkout 只拉 `docs/`**(工作机不需要整个 glue repo):
   ```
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

## 5. 权限畅通(Windows 工作机)

- **Codex 装机用 Administrator**(装机器级软件 + cloudflared 服务);**persona runtime 用标准用户**(§见各 runbook 的多-persona 节)。
- **git 只读 deploy key**(§2),不给写权。
- **审批 `manual`**:皇冠明珠机,敏感动作逐个确认。
- 你日常在这台机工作 = 正常人用;**自动化/无人值守仍受 L6 硬门约束**,不因"是我的工作机"放开。

---

## 为什么这样定

CC 在 Ubuntu 掌握全局设计与 repo,Codex 在 Windows 只读消费文档、就地执行——**职责单一、信任最小、交接可审计(全在 git history)**。等于把"大脑设计 / 手执行"的分工,从一台机内扩展到两台机之间,介质换成 git。与 [`workmode-per-profile-hand-isolation`] 的隔离原则、CLAUDE.md 的"联邦记忆/glue-only"同源。
