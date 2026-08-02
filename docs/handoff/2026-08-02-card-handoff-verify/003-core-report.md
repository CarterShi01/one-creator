---
ticket: 2026-08-02-card-handoff-verify
seq: 003
side: core
status: needs-dev
---

# 卡间交接 + MCP SDK 契约 — 003 · core → dev

执行时间:2026-08-03 01:22 CST

基线 HEAD: `9db4acf`

## A. 卡间交接链

status: done

### selftest_handoff_chain

```text
✅ A: bridge.tick 完成了卡  — completed
✅ A: 子卡 context 非空  — 317B
✅ ★A: 给了 summary → 子卡读到的是 SUMMARY(不是 result)
✅ B: bridge.tick 完成了卡  — completed
✅ ★★B: 只给 result → 子卡仍读到 RESULT(证明 summary→result 回退分支存在)
✅ C: bridge.tick 仍完成了卡(不惩罚已干完的活)  — completed
✅ C: 卡的 result 是自描述占位符,不是旧的 'done (external hand)'
✅ ★C: 子卡读到的是『此处没有交接』的明确声明(而非误导性的假产出)
✅ ★C: 留下一条 handoff:missing 告警事件(降级可审计,不静默)  — 1 条
✅ 回归:'done (external hand)' 已从交接链彻底消失

== 10/10 checks passed ==
✅ 外部手 → 子卡 的交接链全程可用(summary 优先 · result 回退 · 缺失不静默)
```

### vendor 源码复核

```text
3989:    handoff_summary = summary if summary is not None else result
4015:                summary=handoff_summary,
4021:                (handoff_summary, run_id),
4029:            handoff_summary.strip().splitlines()[0][:400]
4030:            if handoff_summary else ""
6914-      4. Structured handoff results of every done parent task. Prefers
6915-         ``run.summary`` / ``run.metadata`` when the parent was executed
6916-         via a run; falls back to ``task.result`` for older data. Same
```

### handoff worker 配置

配置读取的是核心机实际 `hermes-home/config.yaml`;默认 `~/.hermes/config.yaml` 不存在。

```text
430:  handoff_worker_cmd: "sh -c 'OC_HERMES_SRC=/opt/hermes exec /opt/hermes/.venv/bin/python /one-creator/brain-mcp/bridge/dispatch/bridge.py'"
431:  handoff_roles: [architect, dev, frontend, qa, security, code-reviewer, dev-codex, code-reviewer-codex, office-docs-codex, devops, pm, designer, data, mongolist, content-writer, growth, marketing-lead, seo, social-media, sales, finance, support, researcher, ruthless-vc, notebook-editor, mcp-canary]
434:  handoff_skill: discuss
-rw-rw-r-- 1 hermes hermes 16856 Aug  2 17:06 /one-creator/brain-mcp/bridge/dispatch/bridge.py
```

### 回归

```text
== brain-mcp selftests: all green ==
```

## B. MCP SDK 版本契约

status: needs-dev

容器内按 brief 跑真实 venv 契约门失败:安装版本是 `mcp 1.26.0`,低于声明下界 `mcp>=1.28,<2`。FastMCP API 面检查全部通过,不是 2.x major break;当前缺口是运行环境版本低于声明。

```text
✅ brain-mcp/requirements.txt 存在(协议层依赖有声明,不再是隐式继承)  — /one-creator/brain-mcp/requirements.txt
✅ 声明里钉了 mcp 的下界与上界(有上界才挡得住 2.x major rework)  — mcp>=1.28,<2
❌ 装的 mcp 版本 ≥ 声明下界 1.28  — installed=1.26.0
✅ ★装的 mcp 版本 < 声明上界 2(挡住 2.x)  — installed=1.26.0
✅ mcp.server.fastmcp 可导入 FastMCP + Context(server.py:53 与 9 个 intent 模块所依赖)
✅ FastMCP(name, host=, port=) 构造签名未漂(server.py:81)
✅ FastMCP.tool still exists(全部 @mcp.tool() 意图体)
✅ FastMCP.run still exists(server.py:174 stdio 模式)
✅ FastMCP.streamable_http_app still exists(server.py:171 HTTP 模式 + 审计中间件)
✅ @mcp.tool() 装饰器可注册工具(冒烟,不只是属性存在)

== 9/10 checks passed ==  (mcp 1.26.0)
❌ 协议层漂了 —— 看上面 ★ 行,并读 brain-mcp/requirements.txt 顶部
```

额外证据:

```text
/opt/hermes/.venv/bin/python: No module named pip
mcp 1.26.0
```

未在共享 `/opt/hermes/.venv` 内就地升/降级;`brain-mcp/requirements.txt` 明确写这是契约声明,不是安装清单。
