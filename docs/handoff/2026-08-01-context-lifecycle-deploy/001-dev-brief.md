---
ticket: 2026-08-01-context-lifecycle-deploy
seq: 001
side: dev
---

# Context 生命周期重构落地 — 001 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。

## 基于哪个 commit

```
one-creator  tag: v1.2.0          ← **以 tag 为准**
             代码内容 = a54c904(五个提交,见下表)+ 本 handoff 文件一提交
oc-cockpit   <不动>               本轮**不碰 Cockpit**。部署顺序恒为 core 先、Cockpit 后。
```

> `git pull` 之后 HEAD 会是 handoff 那一提交(a54c904 的下一个),不是 a54c904 本身 ——
> 所以核对请用 `git describe --tags`(应为 `v1.2.0`),别对着 a54c904 比 HEAD。

五个代码提交,分层清楚,必要时可逐个回退:

| sha | 内容 | 有运行时风险吗 |
|---|---|---|
| `cfed01b` | 修 `architecture-diagrams.md` 的非法 `adrs` 字段 | 无(纯文档;master 上 `context-validate` 此前一直红) |
| `82e2c42` | ADR 0085 + 正典重写 + brief | 无(纯文档) |
| `c98e7c2` | `harvest`/`report_kind`/`dir` 三条骨架激活 + 文种降 label | 只影响 validator/CI,不影响服务 |
| `dec4b50` | **`context_read` 改 MCP Resources** | ★ **有,见下** |
| `a54c904` | WorkItem 共享 Context 检测 + 关单汇总 | 低(派生读模型,不写任何状态) |

## 本轮唯一真风险,以及它影响哪些容器

`dec4b50` 给 brain-mcp 加了 MCP **Resources** 面。**`intent/serve/context_resources_api.py`
是全流程唯一没能在开发机验证的一层** —— `mcp` 包不在 Windows 开发机上,FastMCP 的
`@mcp.resource()` 形状只能按官方文档写。

风险面**不是全部三个容器**:

| 容器 | 端口 | persona/role | 会注册 Resources 吗 |
|---|---|---|---|
| `brain-mcp` | 8930 | 默认 = worker/hand | **不会**(`PERSONA.CONTEXT` 不在 `HAND_SURFACE`)→ **手面完全不受影响** |
| `brain-mcp-orchestrator` | 8932 | orchestrator → cockpit | **会** ← 风险面 |
| `brain-mcp-cockpit-bot` | 8933 | cockpit-bot | **会** ← 风险面 |

设计上是 **fail-loud**:FastMCP 若没有 `.resource` 原语,`register()` 会**抛异常**,
那两个容器**起不来**。这是刻意的 —— 静默少一个面会伪装成「什么都没有」。
有一个显式逃生阀 `OC_MCP_ALLOW_NO_RESOURCES=1`,**但请不要直接用它把服务顶起来就完事**:
若用了,请在回报里写明,那意味着装的 mcp 版本需要升级。

## 请 core 执行

### ① 拉取并核对

```bash
cd ~/workspace/one-creator     # 按你实际路径
git pull --ff-only
git describe --tags            # 期望:v1.2.0
git log --oneline -6           # 期望能看到 001 dev handoff + 下表五个提交
```

### ② 静态门(Linux 上跑一遍;开发机是 Windows,编码路径不同)

```bash
python3 context/context-ops/validate_carriers.py
python3 context/context-ops/validate_carriers.py --selftest
python3 context/materialize/compile/gen-contracts.py --check
python3 context/context-ops/validate-adr.py docs/adr
python3 context/context-ops/selftest_doc_lifecycle.py
python3 context/context-ops/selftest_workitem_docs.py
python3 team/materialize/model/validate_roster.py
python3 workitem/workitem-ops/validate_workitems.py
python3 brain-mcp/tests/selftest_mounts.py
PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_context_read.py
PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_context_resources.py
```

> 开发机上这些必须 `PYTHONUTF8=1` 才能跑(见 §已知问题),Linux 上不用。
> **若这一步在 Linux 上有任何一条红,先停,别往下走** —— 那说明有平台相关的问题。

### ③ ★ 关键一步:验 FastMCP 的 resource API 形状(离线,不起服务)

这一步直接命中本轮唯一的未验证面。**它比起容器更早暴露问题,也更好读。**

```bash
docker compose exec brain-mcp-orchestrator python3 - <<'PY'
import sys; sys.path.insert(0, "/one-creator/brain-mcp")
import _paths
from mcp.server.fastmcp import FastMCP
import context_resources_api, context_resources

print("mcp 版本:", __import__("importlib.metadata", fromlist=["version"]).version("mcp"))
print("FastMCP 有 .resource:", hasattr(FastMCP, "resource"))

m = FastMCP("probe")
async def io(fn, *a, **k): return fn(*a, **k)
info = context_resources_api.register(
    m, io=io, principal="founder", role="cockpit",
    resources=context_resources.ContextResources("founder", "cockpit"),
    cockpit_principals={"founder"})
print("register 返回:", info)
print("模板声明数:", len(context_resources.templates()))
for t in context_resources.templates():
    print("   ", t["uriTemplate"], t["annotations"])
PY
```

### ④ 重启两个受影响的容器,看是否干净起来

```bash
docker compose up -d brain-mcp-orchestrator brain-mcp-cockpit-bot
sleep 5
docker compose ps brain-mcp brain-mcp-orchestrator brain-mcp-cockpit-bot
docker compose logs --tail=40 brain-mcp-orchestrator
docker compose logs --tail=40 brain-mcp-cockpit-bot
```

### ⑤ 确认座舱没被打断(它现在还在用 Tool 版 `context_read`)

```bash
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8932/cockpit/health
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8932/cockpit/snapshot
```

## 怎么算成功

- ② 全部退出码 0。
- ③ 打印 `FastMCP 有 .resource: True`,`register 返回` 含 `{'templates': 5, 'index': 'context://index', 'visibility': 'founder'}`,
  且列出 **5 条** uriTemplate:`repo://{project}/{path}` · `memory://global/{name}` ·
  `memory://project/{project}` · `runlog://{project}/{entry}` · `artifact://{workitem}/{artifact}`。
- ④ 三个容器都是 `Up`,日志里**没有** `ResourceSurfaceUnavailable`、没有 traceback。
- ⑤ 两个 curl 都是 `200`。

## 怎么算失败(以及失败时请额外贴什么)

| 症状 | 额外请贴 |
|---|---|
| ③ 报 `ResourceSurfaceUnavailable` 或 `FastMCP 有 .resource: False` | `pip show mcp` 的完整输出。**这就是本轮预判的那个风险**,只需要改一个文件,别用逃生阀绕过 |
| ③ 报 `TypeError` / 装饰器签名不符 | 完整 traceback(约 20 行)+ `python3 -c "import inspect;from mcp.server.fastmcp import FastMCP;print(inspect.signature(FastMCP.resource))"` |
| ④ 容器起不来 | `docker compose logs --tail=60 <服务名>`,以及 `docker compose ps` 那一行 |
| ⑤ 非 200 | `docker compose logs --tail=40 brain-mcp-orchestrator` + `docker compose ps` |
| ② 某条静态门红 | 那条命令原文 + 退出码 + 报错前后各约 20 行 |

## 已知风险 / 不可逆动作

- **不可逆动作:无。** 本轮没有 schema 迁移、没有数据改写、没有 ACL 变更。
  `dec4b50` 只是**新增**一个 MCP 面;Tool 版 `context_read` 原样保留(它的签名是 Panel 的契约)。
- **回退最小面**:若只有 Resources 面有问题,`git revert dec4b50` 即可,
  其余四个提交互不依赖运行时。
- **手面(:8930)本轮不受影响** —— 它不注册 Resources。即使 :8932/:8933 起不来,
  在飞的手不会断。
- 逃生阀 `OC_MCP_ALLOW_NO_RESOURCES=1` 存在但**不建议直接用**;若用了请在回报里写明。

## 已知问题(不阻塞本次部署,但请知悉)

`context/context-ops/validate-adr.py:113` 的 `json.load(open(schema_path))` 没带
`encoding="utf-8"`,几个 selftest 打对勾也没带 —— **在 Windows 开发机上必须
`export PYTHONUTF8=1 PYTHONIOENCODING=utf-8` 才能跑**。Linux 上不受影响,故本轮没修。
根因是脚本没显式指定编码,已记在 `context/README.md`,待单独一张卡。

## 本轮改了什么(一段话,便于你判断日志)

`context/` 从「上下文住哪的仓储台账」重定位为「一个 WorkItem 的生命周期 + 溢出时
什么必须写下来」:传归 A2A、读归 MCP、卡内归 Hermes,OC 只留两个动词。
落到运行时的只有三处 —— ① `context_read` 的 ref 语法收进 `context/api.py`
(消除了与 `workitem/api.py` 的重复正则);② 新增 MCP Resources 面;
③ `WorkItemService` 增加两个**派生读模型**(共享 Context 物化检测、关单汇总),
不存储、不回写、不拦 accept。

权威设计:[`docs/design/2-interfaces/context.md`](../../design/context-plane.md)(canon: context);
决策:[ADR 0085](../../adr/0085-context-three-layer-attribution-a2a-mcp-lifecycle.md);
实施记录与未做项:[`docs/briefs/context-lifecycle-spec-and-plan.md`](../../briefs/context-lifecycle-spec-and-plan.md) §7。
