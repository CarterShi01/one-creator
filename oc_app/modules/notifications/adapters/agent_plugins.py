"""Optional Agent-notification plugin composition.

The product image has no supplier dependency.  An operator who installs a
separate Adapter package can opt in with an explicit factory and route file.
"""
from __future__ import annotations

import importlib
import os
from pathlib import Path
from typing import Any

from ..application.agent_delivery import AgentNotificationPublisher


def configured_agent_notification_publisher(*, clock, environment=None) -> AgentNotificationPublisher:
    source = os.environ if environment is None else environment
    spec = str(source.get("OC_AGENT_NOTIFICATION_PLUGIN") or "").strip()
    route_file = str(source.get("OC_AGENT_NOTIFICATION_ROUTES") or "").strip()
    if not spec and not route_file:
        return AgentNotificationPublisher()
    if not spec or not route_file:
        raise RuntimeError("Agent notification plugin and routes must be configured together")
    module_name, separator, attribute = spec.partition(":")
    if (not separator or not module_name or not attribute
            or module_name.startswith("oc_app.") or module_name in {"oc_app", "hands"}):
        raise RuntimeError("Agent notification plugin must be an external module:factory")
    path = Path(route_file)
    if not path.is_absolute() or path.is_symlink() or not path.is_file():
        raise RuntimeError("Agent notification routes must be an absolute regular file")
    factory: Any = getattr(importlib.import_module(module_name), attribute)
    if not callable(factory):
        raise TypeError("Agent notification plugin factory is not callable")
    publisher = factory(path=path, clock=clock, environment=source)
    if not isinstance(publisher, AgentNotificationPublisher):
        raise TypeError("Agent notification plugin returned an invalid publisher")
    return publisher


__all__ = ["configured_agent_notification_publisher"]
