# oc-dmz-proxy —— 核心区 DMZ 消毒代理

> 一个容器,挂 N 个"从暴露区(北京公网)拉运行期数据 → 结构化消毒 → MCP 工具"。
> 设计依据:[`docs/briefs/dify-integration-draft-design.md`](../../../docs/briefs/dify-integration-draft-design.md) §4a。

## 它是什么 / 不是什么

- **是**:核心区里,替脑去够北京暴露区、把原始输出**白名单提取消毒**成干净结构、再经 MCP(→ agentgateway)喂脑的**减面代理**。核心**从不直连**北京。
- **不是**:安全主力。真正扛住"北京被攻陷"的是纵深栈的两头 —— **L1 网络单向隔离**([`core-zone-firewall-baseline.local.md`](../../../docs/core-zone-firewall-baseline.local.md) + 硬门⑦)+ **L5 下游 HITL**(top-3 只能提案不能自执行)。本代理只是中间层。详见 memory「DMZ消毒proxy的安全边界」。

## 加一个北京工具 = 加一个函数,**不加容器**

在 `dmz_proxy.py` 的「工具区」复制一段:

```python
# ── 工具 N:xxx ──
XXX_URL = os.environ["XXX_URL"]
XXX_KEY = os.environ["XXX_KEY"]
XXX_FIELDS = {"name": ("text", 120), "value": ("num", 0)}   # 白名单:字段名 → ('text',最长) | ('num',_)

@mcp.tool()
def xxx() -> dict:
    raw = _pull(XXX_URL, XXX_KEY)                 # 硬化过的 outbound(禁重定向/pin host/限大小)
    rows = _sanitize_rows(raw.get("items"), XXX_FIELDS, limit=10)
    return {"count": len(rows), "items": rows}
```

再:① `.env` 加 `XXX_URL/XXX_KEY` ② compose `environment:` 透传 ③ `docker compose up -d --build` 重建**这一个**容器。容器数恒为 1。

**为什么消毒必须 per-tool**:消毒 = 按 schema 白名单提取,须知道该工具返回哪几个字段。做不出"通用透传代理"(通用=不知 schema=原样转发=等于没消毒)。但 per-tool 的是那份 `_FIELDS` + 函数,不是容器。

## 安全硬化(outbound,已实装)

北京 = 敌区,响应完全不可信。`_pull` 做了:
- **禁跟随重定向** → 被攻陷的北京回 30x 也不会替它去打核心内部/云 metadata(防 SSRF pivot)。
- **pin host + 限 scheme=https** → 只打固定可信 host。
- **响应大小上限**(`DMZ_MAX_BYTES`,默认 1MB)→ 防超大响应 OOM。
- **socket timeout**(`DMZ_TIMEOUT`,默认 20s)。

回归:`python3 -m py_compile dmz_proxy.py`;硬化逻辑对本地 mock 的验证见提交记录(正常拉取/超大拒收/重定向拒收三情形)。

## 部署

- **过渡态(现)**：Core 主机的共享工具网络中，agentgateway 经容器名（别名 `oc-idea-factory-top3`）直连 —— 见 `docker-compose.yml`。该共享 MCP runtime 的长期归属由后续瘦身阶段裁决，不与任何特定 Agent 绑定。
- **目标态(安全正确)**:搬到 **L3 承载机独立盒**,egress-only 到北京、够不到核心内部。见 [`docs/l3-dmz-proxy-deployment-runbook.md`](../../../docs/l3-dmz-proxy-deployment-runbook.md)。**动网络栈 = 硬门⑦,创始人执行。**
