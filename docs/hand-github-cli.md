---
doc: runbook
title: "手:GitHub CLI(`gh`)—— 共享态 repo-ops"
status: current
summary: "GitHub CLI(`gh`)—— 共享态 repo-ops"
last_reconciled: "2026-07-03"
---

# 手:GitHub CLI(`gh`)—— 共享态 repo-ops

第二只接入的"开源手"。负责 repo 操作:开 PR / 看 CI / 发 release / 管 issue。
是 [WorkMode 模式](workmode-pattern.md)的一个实例,但**和 Claude Code 正好相反**:

| | Claude Code(claude-obsidian 等) | gh |
|---|---|---|
| 状态 | 按 profile **隔离**(各一份 config) | 全 profile **共享**(一个 GitHub 身份) |
| 状态定位符 | `CLAUDE_CONFIG_DIR=$HERMES_HOME/claude-code`(per-profile) | `GH_CONFIG_DIR=<固定共享路径>`(非 per-profile) |

## 谁用它 / 谁不用

- **二进制**:容器级,装一次 → 大脑 terminal + 所有 profile 的 CC + 以后的 aider 都能调。不属于任何 WorkMode。
- **per-change repo-ops**(给刚做完的改动开 PR、回应该 PR 的 CI)→ **CC** 顺手收尾,上下文就在它手里。
- **跨 repo 编排**(全项目 CI/发版/triage)→ **大脑**,但仅当你真跑多项目并发;否则大脑不需要驱动它。
- **notebook-manager 不用**:个人笔记库没有 PR/CI/协作。笔记的版本控制是 hermes-home auto-backup 在做(`git` ≠ `gh`),在手之下、自动的。

## 接入机制

1. **二进制**(两个 Dockerfile,官方 apt 源):`infra/build/hermes-agent/Dockerfile`、`infra/build/hermes-webui/Dockerfile`。
2. **shim**(就地替换,同 claude):锁定 `GH_CONFIG_DIR` 到固定共享路径,在登录/非登录 shell 都生效。
   - agent → `/home/hermes/.hermes/gh`,webui → `/home/hermeswebui/.hermes/gh`。两者是**同一个** host 目录 `hermes-home/gh/`(两个容器各自的挂载前缀)。
3. **凭证**:`hermes-home/gh/hosts.yml` 装现有 PAT(账号 `CarterShi01`)。
   - **deny-by-default 自动排除**,不进 one-creator-notebook 备份(同 `.credentials.json` 政策)。卷丢了照下面重建。

## 重建凭证(卷丢了照此)

token 不进备份。在 host(或任意有 gh 的机器)重新生成 `hosts.yml`:

```bash
# 从现有 backup remote 抽出 PAT(或换一个新 PAT),写进共享 config
PAT=$(git -C hermes-home remote get-url origin | sed -n 's#.*x-access-token:\([^@]*\)@.*#\1#p')
mkdir -p hermes-home/gh && chmod 700 hermes-home/gh
printf '%s' "$PAT" | GH_CONFIG_DIR=hermes-home/gh gh auth login --with-token --hostname github.com
chmod 600 hermes-home/gh/hosts.yml
```

## 验证

```bash
# host 侧(凭证 + GH_CONFIG_DIR 机制,已验证 ✓):
GH_CONFIG_DIR="$PWD/hermes-home/gh" gh auth status        # → CarterShi01

# 容器侧(rebuild 后):shim 生效 + 解析到共享身份
sudo docker compose exec hermes-agent gh auth status      # → CarterShi01
sudo docker compose exec hermes-agent bash -lc 'type -a gh; gh repo view CarterShi01/one-creator-notebook'
```

## 已知边界

- **一个身份**:全 profile 共用 `CarterShi01` 的 PAT。要让某 profile **无** repo 写权限,只能给它单独的 scoped token / 不给(目前未做)。
- **PAT 明文**:`hosts.yml` 与 hermes-home 的 backup remote URL 都明文存这个 PAT(gitignored)。轮换时两处一起换(`gh auth login --with-token` + `git remote set-url`)。
