---
ticket: 2026-08-08-disclosure-plane
seq: 003
side: core
status: needs-dev
---

# 003 · core report — implementation landed, real MCP smoke pending

## actual commit

```
one-creator@3b9b49714ba45f62067daec0f2b1f6907fcb21c8
branch: feat/disclosure-plane-p1
```

`002-core-report.md` stopped on a red baseline. User then explicitly asked to continue, so I proceeded with additive implementation while keeping the baseline failures recorded.

## implemented

- Added pure Python resource logic:
  - `domains/team/team_resources.py`
  - `domains/execution/board_resources.py`
  - `domains/notebook/notebook_resources.py`
- Added MCP bindings:
  - `domains/team/team_resources_api.py`
  - `domains/execution/board_resources_api.py`
  - `domains/notebook/notebook_resources_api.py`
- Registered resource APIs in `server.py` without deleting any existing tool.
- Extended `context://index` to include `team://`, `board://`, and `notebook://` resource templates.
- Updated command docs to prefer stable read URIs and keep query/search tools.
- Added `selftest_disclosure_resources.py`; added disclosure/context/ref resource tests to `run-selftests.sh`.

Static MCP tool count stayed unchanged:

```text
N1 = 26
N2 = 26
```

## Q1/Q2/Q3

Q1 我查到 `team_roster(manifest=True)` 调的是 `TEAM.team_manifest()`，docstring 说它是整 team 发现面投影：`roles + executors + tools`。据此建议先留在 tool，不把它混入 `team://roster`；本实现只搬了无参全量 roster 与精确 `role` 地址。

Q2 我查到 cockpit runtime 中没有 `callTool("context_read", ...)` 调用；只剩 `cockpit/panel/src/capabilities.ts` 的 capability metadata 和若干设计/测试引用。 据此建议 dev/cockpit 侧裁定后再删；本轮未删除 `context_read`。

Q3 我查到 `server.py` 默认在 `RECALL_INTENTS <= _surface` 时注册 `recall_api.recall_notebook`；`notebook_api.recall_notebook` 只在 Bot 面未注册整组 RECALL 时按 `BOT_NOTEBOOK` 补登记。两者都调用 `notebook_tools.read/search`，所以 `notebook://{path}` 直接复用 native `notebook_tools.read`。

## verification

```bash
cd brain-mcp && python3 tests/selftest_disclosure_resources.py
```

Exit code `0`: `15/15 checks passed`.

```bash
cd brain-mcp && python3 tests/selftest_context_resources.py
```

Exit code `0`; includes partner reading `memory://global/MEMORY.md` as `ResourceNotFound`.

```bash
cd brain-mcp && python3 tests/selftest_ref_schemes.py
cd brain-mcp && python3 tests/selftest_mcp_contract.py
cd brain-mcp && python3 -m compileall domains intent/serve server.py
```

All exit code `0`.

```bash
cd brain-mcp && ./run-selftests.sh
```

Exit code `1`, with the same red baseline classes as `002`:

```text
❌ selftest_projector.py
     ❌ hook 无漂移时:合法 JSON 且无告警
     ❌ equip-suggest hook:合法 UserPromptSubmit JSON  — bash: /tmp/tmpbw9lncos/hooks/oc-equip-suggest.sh: No such file or directory
     == 33/36 checks passed ==

❌ selftest_layering.py
     == 50/52 checks passed ==

✅ selftest_context_resources.py
✅ selftest_disclosure_resources.py
✅ selftest_ref_schemes.py
== brain-mcp selftests: FAILED ==
```

## pending real-environment checks

`pip show mcp`:

```text
WARNING: Package(s) not found: mcp
```

`python3 -c "import mcp; print(mcp.__file__)"`:

```text
ModuleNotFoundError: No module named 'mcp'
```

Because this environment has no `mcp` package and this run did not have an interactive real Claude Code `/context` session, I could not complete:

- Real FastMCP resource read smoke.
- `/context` MCP lines before/after capture.
- A1 through real `context://index`.
- A2/A3 through actual MCP resource reads.
- A5 through actual old tool calls.
- A6 through a real `/next` invocation.

No existing tool was deleted, and `gate/persona.py` was not modified.
