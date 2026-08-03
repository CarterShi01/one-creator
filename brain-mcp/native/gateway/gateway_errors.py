"""brain-mcp · native/gateway/gateway_errors — Hermes Gateway 中继的类型化错误。

★ **四种失败必须可区分**(设计文档 `docs/design/agent-relay.md` §6)。
把它们糊成一个「出错了」是这条链路最容易犯、也最贵的错:
「没配」「key 空」「网络不通」「run 自己失败」需要的是四种完全不同的动作,
而创始人只会看到前端那一句话。
"""


class GatewayError(Exception):
    """Gateway 中继错误基类。`code` 是契约的一部分,前端按它分支。"""

    code = "gateway-error"
    http_status = 502


class GatewayNotConfigured(GatewayError):
    """`OC_HERMES_GATEWAY_URL` 没配 —— 后台运行时压根没接入。"""

    code = "gateway-not-configured"
    http_status = 503


class GatewayUnauthorized(GatewayError):
    """401/403。绝大多数情况是 `API_SERVER_KEY` 为空(compose 默认就是空)。"""

    code = "gateway-unauthorized"
    http_status = 502


class GatewayUnreachable(GatewayError):
    """连不上(DNS/拒绝连接/超时)。8643 只在 hermes-net 内网。"""

    code = "gateway-unreachable"
    http_status = 503


class GatewayInvalid(GatewayError):
    """入参不合法(run_id 形状、闭集越界)。不该到达 Gateway 就被挡下。"""

    code = "gateway-invalid"
    http_status = 400


class GatewayNotFound(GatewayError):
    """404 —— run 不存在或已过期。"""

    code = "gateway-not-found"
    http_status = 404
