---
doc: runbook
title: "oc-cockpit 一句话发布入口"
status: current
summary: "把核心机 + 北京机的日常发布压成一个受控命令:核心机 tools/release-cockpit.sh 调北京机 root-owned wrapper。"
last_reconciled: "2026-07-27"
---

# oc-cockpit 一句话发布入口

目标:在核心机 Codex 里执行一条命令完成日常发布:

```bash
cd ~/workspace/one-creator && bash tools/release-cockpit.sh
```

这条命令不 push,不改凭证,不接受任意远端路径。它只拉远端 `master`,刷新核心机
`brain-mcp`/`brain-mcp-orchestrator`,再通过 SSH 触发北京机固定 root wrapper。


## 结构

| 位置 | 文件 | 权限 | 作用 |
|---|---|---|---|
| 核心机 repo | `tools/release-cockpit.sh` | repo 管理 | 一句话入口,拉 core + 重启座舱面 + 验收 + 触发北京发布 |
| 北京机 root | `/usr/local/sbin/oc-cockpit-release` | `root:root 755` | 固定发布 wrapper,内部才有写 `/var/www` 和 reload nginx 的 root 权限 |
| 北京机 sudoers | `/etc/sudoers.d/oc-cockpit-release` | `root:root 440` | 只允许 `deploy` 无密码执行这一条固定 wrapper |

北京 wrapper 的源码模板在:

```text
tools/oc-cockpit-release.beijing-root.sh
```

## 为什么不能直接 sudo 跑 repo 里的 deploy-web.sh

`/home/deploy/oc-cockpit` 是 `deploy` 可写的。若 sudoers 允许 root 直接执行 repo 里的
`deploy-web.sh`,那么 `deploy` 改脚本再 sudo 执行,就等于拿到任意 root。

所以 sudoers 只能放开 root-owned 的固定路径:

```text
/usr/local/sbin/oc-cockpit-release
```

这个 wrapper 可以调用 `docker compose run --rm web`,但那一步用 `deploy` 身份跑。
只有复制静态文件到 `/var/www/oc-cockpit`、`nginx -t`、`systemctl reload nginx`
保留 root 身份。

## 北京机一次性安装

在核心机把模板传到北京机:

```bash
scp tools/oc-cockpit-release.beijing-root.sh beijing-idea-factory:/tmp/oc-cockpit-release
```

然后在北京机用有 sudo 的 `ubuntu` 用户执行:

```bash
sudo install -o root -g root -m 755 /tmp/oc-cockpit-release /usr/local/sbin/oc-cockpit-release
sudo tee /etc/sudoers.d/oc-cockpit-release >/dev/null <<'SUDOERS'
deploy ALL=(root) NOPASSWD: /usr/local/sbin/oc-cockpit-release
SUDOERS
sudo chmod 440 /etc/sudoers.d/oc-cockpit-release
sudo visudo -cf /etc/sudoers.d/oc-cockpit-release
```

验证:

```bash
sudo -iu deploy bash -lc 'sudo -n /usr/local/sbin/oc-cockpit-release'
```

这条会真的发布一次。

## 核心机使用

安装北京 wrapper 后,核心机执行:

```bash
cd ~/workspace/one-creator
bash tools/release-cockpit.sh
```

环境覆盖项:

```bash
OC_COCKPIT_SSH_HOST=beijing-idea-factory
OC_COCKPIT_REMOTE_RELEASE='sudo -n /usr/local/sbin/oc-cockpit-release'
```

## 还挡着 Codex 自动执行的东西

The Codex AGENTS generation source now includes a narrow exception for exactly this fixed command. Local /home/claude-user/.codex/AGENTS.md has also been regenerated; the current Codex session will not hot-reload it, but future sessions will read the new rule.

```text
例外:当用户明确说“发布 oc-cockpit”或“执行 cockpit release”时,
允许执行 `bash tools/release-cockpit.sh`;不允许顺带 push master、改凭证、
改 sudoers、改 Tailscale ACL 或执行其他部署命令。
```

源头在:

```text
team/materialize/compile/codex/apply.sh
```


## Current Landing State (2026-07-27)

Completed:

- Core one-command entrypoint is committed as `tools/release-cockpit.sh`.
- Beijing root wrapper template is committed as `tools/oc-cockpit-release.beijing-root.sh`.
- The wrapper template has been copied to `beijing-idea-factory:/tmp/oc-cockpit-release`.
- Codex AGENTS generation source has a narrow exception for `bash tools/release-cockpit.sh` only.
- Local Codex AGENTS has been regenerated at `/home/claude-user/.codex/AGENTS.md`.

Still requires founder/root action on the Beijing machine:

- Install `/tmp/oc-cockpit-release` to `/usr/local/sbin/oc-cockpit-release` as `root:root 755`.
- Create `/etc/sudoers.d/oc-cockpit-release` with only `deploy ALL=(root) NOPASSWD: /usr/local/sbin/oc-cockpit-release`.
- Run the wrapper once from the `deploy` account; it performs a real release.
