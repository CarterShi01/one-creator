# Content ingress integration

这里是 OC App 对外部内容连接器输入的第一方适配与安全边界，不是独立服务，也不发布 MCP 或
宿主端口。LangBot、RSSHub 等外部连接器只负责产生原始事件；OC App 在此执行抽取、策略过滤和
确定性路由，再交给内部 WorkItem/工作流领域。

| 文件 | 责任 |
|---|---|
| `extract.py` | 内容与 URL 的确定性抽取 |
| `router.py` | 信任策略和内部工作流路由 |
| `policy.example.yaml` | 可审计的策略模板；真实策略不入库 |
| `asr/`、`skills/` | 内容转换工具和固定的第三方 skill 引用 |
| `selftest_router.py` | 第一方策略/路由回归 |

约束：连接器不能直接拥有 OC 的审批、身份或业务路由语义；如果要增加外部驱动入口，应先在
OC App Host 中增加经过 Account 鉴权的 REST/MCP 路由，再调用这里的 application adapter。

自测：

```bash
python3 oc_app/integrations/content_ingress/selftest_router.py
```

活动外部连接器见 [`external/connectors`](../../../external/connectors/README.md)。
