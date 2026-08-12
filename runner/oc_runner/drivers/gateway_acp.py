"""Configurable ACP-over-Gateway Driver for Claude Code and Codex.

OC does not touch or copy a vendor login token.  The selected machine runs an
ACP/Gateway adapter next to the official CLI and Runner connects only to that
explicit local/remote endpoint.  Missing transport, URL, or opt-in keeps the
lane unhealthy before claim.
"""

from __future__ import annotations

import copy

from ..driver import DriverUnavailable
from ..models import DriverDescriptor, DriverHealth
from . import hermes_acp


class GatewayAcpDriver:
    def __init__(self, name, executor):
        self.descriptor = DriverDescriptor(
            name=name, executor=executor, protocol="acp/gateway-v1",
            capabilities=frozenset({"observe", "cancel", "permission", "input", "resume"}),
            runnable=True)

    def _lane(self, cfg):
        drivers = cfg.get("drivers") if isinstance(cfg, dict) else None
        lane = drivers.get(self.descriptor.name) if isinstance(drivers, dict) else None
        return lane if isinstance(lane, dict) else {}

    def configured(self, cfg):
        lane = self._lane(cfg)
        gateway = lane.get("gateway") if isinstance(lane.get("gateway"), dict) else {}
        return (lane.get("enabled") is True
                and str(lane.get("transport") or "") == "gateway-v1"
                and bool(str(gateway.get("url") or "").strip()))

    def health(self, cfg):
        if not self.configured(cfg):
            return DriverHealth(
                False,
                "%s 默认关闭；需 drivers.%s.enabled=true + transport=gateway-v1 + gateway.url"
                % (self.descriptor.name, self.descriptor.name))
        result = hermes_acp.health(self._compiled(cfg))
        detail = dict(result.detail or {})
        detail["transport"] = "gateway-v1"
        return DriverHealth(result.ready, result.reason, detail=detail)

    def _compiled(self, cfg):
        lane = self._lane(cfg)
        out = copy.deepcopy(dict(cfg))
        out["gateway"] = copy.deepcopy(lane.get("gateway") or {})
        out["engine"] = self.descriptor.executor
        out["driver"] = self.descriptor.name
        return out

    def run(self, card, context, cfg, mcp):
        if not self.configured(cfg):
            raise DriverUnavailable(self.health(cfg).reason)
        return hermes_acp.run(card, context, self._compiled(cfg), mcp)


__all__ = ["GatewayAcpDriver"]
