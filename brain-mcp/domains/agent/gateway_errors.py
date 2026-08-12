"""brain-mcp · native/gateway/gateway_errors -- typed errors for the Hermes Gateway
relay.

The four failure modes must be distinguishable. Collapsing them into a single generic
"something went wrong" is the easiest and most expensive mistake to make in this chain:
"not configured," "empty key," "network unreachable," and "the run itself failed" each
call for a completely different action, while the founder will only ever see whatever one
sentence the frontend shows.
"""


class GatewayError(Exception):
    """The base class for Gateway relay errors. `code` is part of the contract; the frontend branches on it."""

    code = "gateway-error"
    http_status = 502


class GatewayNotConfigured(GatewayError):
    """`OC_HERMES_GATEWAY_URL` isn't configured -- the backend was never wired up to begin with."""

    code = "gateway-not-configured"
    http_status = 503


class GatewayUnauthorized(GatewayError):
    """401/403. In the vast majority of cases this means `API_SERVER_KEY` is empty (which is compose's default)."""

    code = "gateway-unauthorized"
    http_status = 502


class GatewayUnreachable(GatewayError):
    """Can't connect (DNS failure / connection refused / timeout). Port 8643 is only reachable inside the hermes-net internal network."""

    code = "gateway-unreachable"
    http_status = 503


class GatewayInvalid(GatewayError):
    """Invalid arguments (run_id shape, an out-of-range closed-set value). Should be blocked before it ever reaches the Gateway."""

    code = "gateway-invalid"
    http_status = 400


class GatewayNotFound(GatewayError):
    """404 -- the run doesn't exist, or has expired."""

    code = "gateway-not-found"
    http_status = 404
