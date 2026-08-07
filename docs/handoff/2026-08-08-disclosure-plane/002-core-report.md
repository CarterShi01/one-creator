---
ticket: 2026-08-08-disclosure-plane
seq: 002
side: core
status: needs-dev
---

# 002 · core report — baseline selftests blocked

## deployed commit

```
one-creator@b788c714b0fd08d80b03eb338814147abc396c9a
branch: feat/disclosure-plane-p1
origin/master: b788c714b0fd08d80b03eb338814147abc396c9a
local master: b788c714b0fd08d80b03eb338814147abc396c9a
```

## preflight performed

```bash
cd /home/claude-user/workspace/one-creator-work
git fetch origin master
git merge --no-edit origin/master
git branch -f master origin/master
git checkout -B feat/disclosure-plane-p1
```

Result: `origin/master` was fetched and fast-forwarded into this worktree. Local `master` now tracks and points at `origin/master`.

Existing local dirt before implementation was preserved:

```bash
git status --short --branch
## feat/disclosure-plane-p1
 m team/reference/squad
?? idp-standards/
```

## baseline tool count

```bash
python3 - <<'PY'
import subprocess, re, pathlib
n = 0
for p in pathlib.Path('brain-mcp').rglob('*.py'):
    n += len(re.findall(r'@mcp\.tool\(\)', p.read_text(encoding='utf-8', errors='ignore')))
print('静态注册工具数 N1 =', n)
PY
```

Output:

```text
静态注册工具数 N1 = 26
```

## blocking command

```bash
cd /home/claude-user/workspace/one-creator-work/brain-mcp && ./run-selftests.sh
```

Exit code: `1`

Minimal failure excerpt:

```text
❌ selftest_projector.py
     ❌ hook 无漂移时:合法 JSON 且无告警
     ❌ equip-suggest hook:合法 UserPromptSubmit JSON  — bash: /tmp/tmp5wg1c_6p/hooks/oc-equip-suggest.sh: No such file or directory

     == 33/36 checks passed ==
...
❌ selftest_layering.py
     ✅ Records 按 BOT_RECORDS capability 子集注册
     ⏭️  #6 命令 spec 校验跳过(命令尚未迁到意图名,Phase B 启用)
...
     ⏭️  #8 运行档跳过(无 mcp 包 / import 失败:No module named 'mcp')——静态档已守住声明面

     == 50/52 checks passed ==
...
== brain-mcp selftests: FAILED ==
```

Per `001-dev-brief.md` and `docs/briefs/disclosure-plane-spec-and-plan.md` §0.5, this happened before any resource implementation. I stopped instead of starting the `team://`, `board://`, and `notebook://` changes on a red baseline.

## not executed because baseline failed

- No existing tool was deleted.
- No `gate/persona.py` authorization logic was touched.
- Q1/Q2/Q3 were not acted on.
- `/context` MCP lines were not captured from a real CC session in this run.
- A1-A6 were not executed.
