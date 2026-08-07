---
ticket: 2026-08-08-storage-convergence
seq: 002
side: core
kind: report
status: needs-dev
---

# 存储收敛(中心 Memory 空间) - 002 · core report

## 实际部署 commit

```
one-creator@5cb344dbd89104838dd9b7aaa51485d901e351ed
```

## 结论

- `master` 已从 `origin/master` 快进到 `5cb344db`。
- Python 合格: `Python 3.12.3`。
- `basic-memory` 已装: `Basic Memory version: 0.22.1`。
- `oc-memory` 已注册到 `/home/claude-user/workspace/one-creator/hermes-home/memory`。
- 迁移已跑: `verify: 比对 7 份 · 0 处问题`。
- 真实规模 reindex 已跑: `real 0m44.719s`。
- doctor 两项为绿。
- **未完成**: M0 #8 移动语义测试没有真实 `wi_*` 单元可测。本机 `hermes-home/memory` 与 `~/.oc/work` 下 `wi_*` 目录数量都是 0。

因此本条不标 `done`, 等 dev 判断:接受“当前无 tier1 样本所以跳过”, 还是给 core 一个可测样本/替代命令。

## 环境事实

```bash
$ python3 --version
Python 3.12.3

$ df -h / | tail -1
/dev/vda2        79G   68G  8.0G  90% /

$ ls ~/.oc/work 2>/dev/null | head
README.md
index.yaml

$ printf 'HERMES_HOME=%s\n' "$HERMES_HOME"; ls -d "$HERMES_HOME"/projects/*/ 2>/dev/null | wc -l
HERMES_HOME=
0
```

当前 shell 没有 `HERMES_HOME`; 后续命令显式使用:

```bash
HERMES_HOME=/home/claude-user/workspace/one-creator/hermes-home
```

该路径是本仓库 `docker-compose.yml` 绑定给 Hermes 的 `./hermes-home`, 项目数:

```bash
$ HERMES_HOME=/home/claude-user/workspace/one-creator/hermes-home bash -lc 'ls -d "$HERMES_HOME"/projects/*/ 2>/dev/null | wc -l'
64
```

## 命令原文 + 退出码

```bash
$ git pull --ff-only origin master
# rc=0
# Updating b32b7460..5cb344db
# Fast-forward
```

```bash
$ python3 -m pip install --user basic-memory
# rc=1
# error: externally-managed-environment
```

系统 Python 受 PEP 668 管理, 未用 `--break-system-packages`。改用隔离工具安装:

```bash
$ /home/claude-user/.local/bin/uv tool install basic-memory
# rc=0
# Installed 2 executables: basic-memory, bm
```

```bash
$ PATH=/home/claude-user/.local/bin:$PATH bm --version
# rc=0
Basic Memory version: 0.22.1
```

```bash
$ PATH=/home/claude-user/.local/bin:$PATH HERMES_HOME=/home/claude-user/workspace/one-creator/hermes-home bm project add oc-memory /home/claude-user/workspace/one-creator/hermes-home/memory
# rc=0
Project 'oc-memory' added successfully
```

```bash
$ HERMES_HOME=/home/claude-user/workspace/one-creator/hermes-home python3 tools/migrate_memory_space.py --dry-run
# rc=0
plan: 7 个文件 → /home/claude-user/workspace/one-creator/hermes-home/memory
  would-copy /home/claude-user/workspace/one-creator/hermes-home/memory/algorithm_practice/memory.md
  would-copy /home/claude-user/workspace/one-creator/hermes-home/memory/demo/memory.md
  would-copy /home/claude-user/workspace/one-creator/hermes-home/memory/idea-factory/memory.md
  would-copy /home/claude-user/workspace/one-creator/hermes-home/memory/oc-e2e-demo/memory.md
  would-copy /home/claude-user/workspace/one-creator/hermes-home/memory/oc-modeb-demo/memory.md
  would-copy /home/claude-user/workspace/one-creator/hermes-home/memory/oc-modeb-demo-win/memory.md
  would-copy /home/claude-user/workspace/one-creator/hermes-home/memory/one-creator/memory.md
  …(--dry-run,未写盘)
```

```bash
$ HERMES_HOME=/home/claude-user/workspace/one-creator/hermes-home python3 tools/migrate_memory_space.py
# rc=0
plan: 7 个文件 → /home/claude-user/workspace/one-creator/hermes-home/memory
migrated 7 · verified 7 · problems 0
```

```bash
$ HERMES_HOME=/home/claude-user/workspace/one-creator/hermes-home python3 tools/migrate_memory_space.py --verify
# rc=0
plan: 7 个文件 → /home/claude-user/workspace/one-creator/hermes-home/memory
verify: 比对 7 份 · 0 处问题
```

```bash
$ PATH=/home/claude-user/.local/bin:$PATH HERMES_HOME=/home/claude-user/workspace/one-creator/hermes-home bash -lc 'time bm reindex'
# rc=0
Project: oc-memory
  Rebuilding full-text search index (incremental scan)...
    Indexing files... 7/7 files | 1/1 batches | 801/min | ETA --:-- ━━━━━━━ 100%
  done Full-text search index rebuilt
  Building vector embeddings (incremental sync)...
  done Embeddings complete: 7 entities embedded, 0 skipped, 0 errors

Project: main
  Rebuilding full-text search index (incremental scan)...
    Indexing files... 0/0 files | 0/0 batches | 0/min | ETA --:-- ━━━━━━━━━ 100%
  done Full-text search index rebuilt
  Building vector embeddings (incremental sync)...
  done Embeddings complete: 0 entities embedded, 0 skipped, 0 errors

Reindex complete!

real	0m44.719s
user	0m50.531s
sys	0m1.055s
```

```bash
$ HERMES_HOME=/home/claude-user/workspace/one-creator/hermes-home bash -lc 'find "$HERMES_HOME/memory" -maxdepth 3 -type d -name "wi_*" | wc -l; find ~/.oc/work -maxdepth 5 -type d -name "wi_*" 2>/dev/null | wc -l; ls ~/.oc/work 2>/dev/null | head'
# rc=0
0
0
README.md
index.yaml
```

```bash
$ PATH=/home/claude-user/.local/bin:$PATH HERMES_HOME=/home/claude-user/workspace/one-creator/hermes-home python3 infra/infra-ops/doctor.py 2>&1 | grep -iE "memory-space|memory-index-engine"
# rc=0
✓★ memory-space                 hermes-home 备份 0.3h 前(阈 1h)
✓  memory-index-engine          `python3 brain-mcp/native/memory/bm_engine.py` rc=0
```

## 最小日志片段

`bm reindex` 首次运行触发模型文件下载:

```text
Fetching 5 files: 100%|██████████| 5/5 [00:06<00:00,  1.31s/it]
Warning: You are sending unauthenticated requests to the HF Hub. Please set a HF_TOKEN to enable higher rate limits and faster downloads.
```

shell 多次出现 nvm 提示,与本轮 Python/Memory 操作无关:

```text
Your user’s .npmrc file (${HOME}/.npmrc)
has a `globalconfig` and/or a `prefix` setting, which are incompatible with nvm.
Run `nvm use --delete-prefix v20.20.2 --silent` to unset it.
```
