---
doc: runbook
title: "升级:跟进社区最新版(改钉子,不是自动)"
status: current
summary: "跟进社区最新版(改钉子,不是自动)"
last_reconciled: "2026-07-03"
---

# 升级:跟进社区最新版(改钉子,不是自动)

升级是**有意为之**的(钉新 commit → 测 → 提交新钉子),不自动漂移。版本钉子记录在 `README.md` 的「钉死的版本」表。以 hermes-agent 为例:

```bash
cd vendor/hermes-agent
git fetch upstream                       # 拉社区最新
git log --oneline upstream/main -5       # 挑一个新 commit / release tag
git push origin upstream/main:main       # 把 fork 同步到最新(或用 GitHub 网页 "Sync fork")
git checkout <新-commit-sha>             # vendor 切到新版本(构建用的就是它)
cd ../..
# 改 README 表格里的 commit 钉子为 <新-commit-sha>
docker compose down && docker volume rm one-creator_hermes-agent-src && ./infra/infra-ops/up.sh   # ★ 刷新 agent 源码卷,否则 webui 仍用旧源码
# 验证一切正常后,提交 "bump hermes-agent pin -> <sha>"
```

要点:
1. 先 Sync fork 让 fork 跟上社区,再 checkout 钉新版;
2. hermes-agent 升级**必须**删 `hermes-agent-src` 卷再起,否则 webui 还在用旧源码;
3. 每次升级都更新 README 的 commit 钉子并提交,保持可复现。
