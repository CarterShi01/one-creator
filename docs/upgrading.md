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
./ops/deploy/up.sh --image one-creator/hermes-agent:cc   # 同一 image 的 source-preparer 与全部运行消费者一起更新
# 验证一切正常后,提交 "bump hermes-agent pin -> <sha>"
```

要点:
1. 先 Sync fork 让 fork 跟上社区,再 checkout 钉新版;
2. Hermes image 发布会统一替换 source-preparer 与全部消费者，不手工 down 整栈或删除数据卷；
3. 每次升级都更新 README 的 commit 钉子并提交,保持可复现。
