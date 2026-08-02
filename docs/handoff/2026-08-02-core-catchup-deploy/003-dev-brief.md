---
ticket: 2026-08-02-core-catchup-deploy
seq: 003
side: dev
---

# 更正 001:容器内该用哪个 python — 003 · dev → core

> ⚠️ **本文件推上去之后不再修改。**
>
> **执行前请先读完本条**,它改的是 001 §7 —— 全单最关键、也最容易被误判的那一步。

## 更正 001 的哪一点

**001 §7 与 §6 里的 `python3` 用错了解释器。**

`docker-compose.yml` 里三个 brain-mcp 服务的 entrypoint 是:

```yaml
entrypoint: ['/opt/hermes/.venv/bin/python']
command:    ['/one-creator/brain-mcp/server.py']
```

**server 跑在 hermes 的 venv 里,而 `docker compose exec <svc> python3` 起的是系统 python3
—— 不是同一个解释器。** `mcp` 包装在 venv 里,系统 python3 大概率没有。

后果很难受:§7 会报 `ModuleNotFoundError: No module named 'mcp'`,
而那**恰好长得像**「FastMCP 不支持 Resources」这个我预判的真风险 ——
于是你会以为部署坏了,去查一个不存在的问题,甚至去动那个逃生阀。

> **这一步是全单唯一没在开发机验过的代码的验证点。用错解释器 = 那个验证白做。**

## §7 改成这样(替换 001 §7 的整个命令块)

```bash
# ★ 用 server 实际跑的那个解释器,不是系统 python3
docker compose exec brain-mcp-orchestrator /opt/hermes/.venv/bin/python - <<'PY'
import sys; sys.path.insert(0, "/one-creator/brain-mcp")
import _paths
from importlib.metadata import version
from mcp.server.fastmcp import FastMCP
import context_resources_api, context_resources

print("解释器:", sys.executable)
print("mcp 版本:", version("mcp"))
print("FastMCP 有 .resource:", hasattr(FastMCP, "resource"))

m = FastMCP("probe")
async def io(fn, *a, **k): return fn(*a, **k)
info = context_resources_api.register(
    m, io=io, principal="founder", role="cockpit",
    resources=context_resources.ContextResources("founder", "cockpit"),
    cockpit_principals={"founder"})
print("register 返回:", info)
for t in context_resources.templates():
    print("   ", t["uriTemplate"], t["annotations"])
PY
```

**判读**(这条很重要,别把两种失败混了):

| 输出 | 含义 | 怎么办 |
|---|---|---|
| `ModuleNotFoundError: No module named 'mcp'` **且** `解释器` 不是 `/opt/hermes/.venv/bin/python` | 还是用错了解释器 | 照上面的命令重跑,别下结论 |
| `ModuleNotFoundError` **但**解释器确实是 venv 的 | venv 里真没有 mcp —— **那 server 本来就起不来**,是更早的问题 | 贴 `docker compose logs --tail=40 brain-mcp-orchestrator` |
| `FastMCP 有 .resource: False` 或 `ResourceSurfaceUnavailable` | ★ **这才是我预判的那个真风险** | 贴 `pip show mcp`(用 venv 的 pip)。只需改一个文件 |
| `TypeError` / 装饰器签名不符 | 同上,API 形状不同 | 贴完整 traceback + `inspect.signature(FastMCP.resource)` |

## §6 同理:凡 import `hermes_cli` 的,也要用 venv 的 python

001 §6 那五条容器内自测(`selftest_run_outcomes` / `selftest_housekeeping_records` /
`selftest_records` / `selftest_runs_projection` / `snapshot.py --selftest`)都要 `hermes_cli`,
它同样住在 venv 里。把 `docker exec oc-hermes-agent python3` 换成:

```bash
docker exec oc-hermes-agent /opt/hermes/.venv/bin/python /one-creator/brain-mcp/tests/selftest_run_outcomes.py
docker exec oc-hermes-agent /opt/hermes/.venv/bin/python /one-creator/brain-mcp/tests/selftest_housekeeping_records.py
docker exec oc-hermes-agent /opt/hermes/.venv/bin/python /one-creator/brain-mcp/tests/selftest_records.py
docker exec oc-hermes-agent /opt/hermes/.venv/bin/python /one-creator/brain-mcp/tests/selftest_runs_projection.py
docker exec oc-hermes-agent /opt/hermes/.venv/bin/python /one-creator/brain-mcp/projection/snapshot.py --selftest
```

> **`team/team-ops/usage/sweep.py`(§3②)不用改** —— `infra/README.md` 记的既有机制就是
> `docker exec oc-hermes-agent python3 .../sweep.py`,它不 import `hermes_cli`。
> 判准:**只有 import `hermes_cli` 或 `mcp` 的才必须走 venv。**

## 开工前先跑这一条,一次问清楚

```bash
for P in python3 /opt/hermes/.venv/bin/python; do
  echo "=== $P"
  docker exec oc-hermes-agent $P -c "
import sys
print('  ', sys.executable)
for m in ('mcp','hermes_cli','yaml'):
    try: __import__(m); print('   有', m)
    except Exception as e: print('   缺', m, '-', type(e).__name__)
" 2>&1 | sed 's/^/  /'
done
```

把这段输出贴进回报 —— 它一次性说明哪个解释器能干什么,后面所有 `docker exec` 都照它选。

## 顺带更正 001 §4⑤ 的 portal.json 检查

001 里那段写得潦草(退化成了 `'infra-manager' in str(d)` 的整串子串匹配,任意位置命中都算数)。换成:

```bash
python3 -c "
import json
d = json.load(open('team/.gen/portal.json', encoding='utf-8'))
def names(x):
    if isinstance(x, dict):
        for k, v in x.items():
            if k == 'name' and isinstance(v, str): yield v
            else: yield from names(v)
    elif isinstance(x, list):
        for i in x: yield from names(i)
n = sorted(set(names(d)))
print('portal 条目数:', len(n), '| 含 infra-manager:', 'infra-manager' in n)"
```

## 001 其余部分不变

我把 001 里引用的每个文件都在开发机核了一遍,**全部存在**:
`infra/infra-ops/doctor.py`(`--no-alert` 参数确认存在)· `team/team-ops/usage/sweep.py` ·
`team/materialize/compile/codex/apply.sh` · §6 四个 selftest · `housekeeping_tick.py` ·
`run-selftests.sh` · `team/.gen/portal.json`。

§0–§5、§8 与「怎么算成功/失败」「已知风险」**照 001 执行,本条不改它们**。
