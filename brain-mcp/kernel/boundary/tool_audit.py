"""brain-mcp · gate/tool_audit —— 「谁在什么时候调了哪个工具」。

## 它补的是审计面的一个真实缺口,不只是测试设施

既有审计(`kernel/boundary/audit.py`)记的是 HTTP 层的 `path`,而**所有 MCP 调用的 path 恒为 `/mcp`**。
所以那份审计答得了"哪只手在什么时候打过我",答不了"它调了什么"。
ADR 0091 §6.5 把审计列为"仍然保留的五件事"之一,但现在的粒度支撑不起那句话。

同时它是旅程 e2e 的前置:整套操作的一致性依赖**每一次调用的精准性**,
而"这条旅程实际调了哪些工具、什么顺序"今天完全不可观测 ——
不可观测就没法测,没法测就只能靠 prompt 纪律,而
**写在提示词里的纪律会被省略,写进断言的省不掉。**

## 三条纪律

1. **永不抛。** 与既有审计同款:记录失败绝不带停真实调用。审计是旁路。
2. **不记参数。** 只记工具名与结果。参数里有卡正文、待人项答复、记忆内容 ——
   记了就等于开了第二个数据驻留面,而那是 ADR 0091 §6.3 明确要守的东西。
3. **默认关。** `OC_TOOL_AUDIT=1` 才开。生产不该为测试付常驻写盘成本;
   打开是排障与验证时的显式动作。

## 为什么包在注册期而不是中间件

中间件在 HTTP 层,拿不到工具名(要解 JSON-RPC body,而中间件当前不缓冲 body,
改它会碰到真实请求路径)。注册期只有一个焊点(`server.py` 的 `mcp`),
包一层就覆盖全部意图,**且对工具实现零侵入**。
"""
import functools
import inspect
import json
import os
import time

try:
    import storage_port
except ImportError:  # pragma: no cover - standalone legacy use.
    storage_port = None


def enabled():
    return os.environ.get("OC_TOOL_AUDIT") == "1"


def log_path():
    """Tool audit log under the Storage audit ledger."""
    override = os.environ.get("OC_TOOL_AUDIT_LOG")
    if override:
        return override
    if storage_port is not None and storage_port.configured():
        return os.path.join(storage_port.container("ledger.audit"), "tool-calls.jsonl")
    home = os.environ.get("HERMES_HOME") or os.path.expanduser("~/.hermes")
    return os.path.join(os.path.abspath(os.path.expanduser(home)), "audit", "tool-calls.jsonl")


def _who():
    """当前 principal。取不到就是 `(未声明)` —— **不兜底成任何人**(ADR 0091)。"""
    try:
        import principal_ctx as PC
        return PC.current_or(None) or "(未声明)"
    except Exception:  # noqa: BLE001
        return "(未声明)"


def record(tool, ok, ms, error=None):
    """追加一条。**永不抛。**"""
    if not enabled():
        return None
    try:
        row = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "tool": str(tool)[:64],
            "principal": str(_who())[:64],
            "hand": str(os.environ.get("OC_HAND_LABEL") or "(未声明)")[:64],
            "ok": bool(ok),
            "ms": int(ms),
        }
        if error:
            # 只留**类型名**,不留消息 —— 消息里可能带卡正文/路径。
            row["error"] = str(error)[:64]
        path = log_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        return row
    except Exception:  # noqa: BLE001 —— 审计是旁路,任何失败都吞掉
        return None


def instrument(mcp):
    """把 `mcp.tool()` 包一层,让每个注册出来的意图都被记录。

    ★ 用 `functools.wraps`:`inspect.signature` 会跟着 `__wrapped__` 走,
      FastMCP 的 schema 生成(签名 + 类型注解)因此**一个字都不变**。
      这一点必须由 selftest 钉住 —— 包装器悄悄改掉工具签名,
      会表现成"某个参数在 wire 上消失了",而那是最难查的一类。

    同步与异步都要处理:意图体多数是 `async def`,但 `team_surface` 之类是 `def`。
    """
    original = mcp.tool

    def tool(*t_args, **t_kwargs):
        decorate = original(*t_args, **t_kwargs)

        def wrap(fn):
            name = fn.__name__
            if inspect.iscoroutinefunction(fn):
                @functools.wraps(fn)
                async def timed(*a, **kw):
                    start = time.time()
                    try:
                        out = await fn(*a, **kw)
                    except Exception as error:  # noqa: BLE001 —— 记完原样抛
                        record(name, False, (time.time() - start) * 1000,
                               type(error).__name__)
                        raise
                    record(name, True, (time.time() - start) * 1000)
                    return out
            else:
                @functools.wraps(fn)
                def timed(*a, **kw):
                    start = time.time()
                    try:
                        out = fn(*a, **kw)
                    except Exception as error:  # noqa: BLE001
                        record(name, False, (time.time() - start) * 1000,
                               type(error).__name__)
                        raise
                    record(name, True, (time.time() - start) * 1000)
                    return out
            return decorate(timed)
        return wrap

    mcp.tool = tool
    return mcp


def read(path=None, limit=500):
    """读回调用序列(给旅程断言用)。文件不存在 → `[]`。"""
    target = path or log_path()
    if not os.path.isfile(target):
        return []
    rows = []
    with open(target, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except ValueError:
                continue          # 半行(写到一半)跳过,不让一条坏行毁掉整次读取
    return rows[-limit:]


__all__ = ["enabled", "log_path", "record", "instrument", "read"]
