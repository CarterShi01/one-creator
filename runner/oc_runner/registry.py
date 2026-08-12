"""Single registry for Runner drivers and executor routing."""

from __future__ import annotations

from .driver import ModuleDriver
from .models import DriverDescriptor
from .drivers import hermes_acp
from .drivers.gateway_acp import GatewayAcpDriver
from .drivers.process_json import ProcessJsonDriver


_DRIVERS = {}


def register(driver):
    name = driver.descriptor.name
    if not name or name in _DRIVERS:
        raise ValueError("duplicate/empty runner driver: %r" % name)
    _DRIVERS[name] = driver
    return driver


register(ModuleDriver(
    DriverDescriptor(
        name="hermes-acp", executor="hermes", protocol="acp",
        capabilities=frozenset({"observe", "cancel", "permission", "input", "resume"})),
    hermes_acp,
))
register(GatewayAcpDriver("claude-code-acp", "claude-code"))
register(GatewayAcpDriver("codex-acp", "codex"))
register(ProcessJsonDriver("claude-code-print", "claude-code", "claude-code", "claude"))
register(ProcessJsonDriver("codex-exec", "codex", "codex", "codex"))


def get(name):
    return _DRIVERS.get(str(name or ""))


def all_drivers():
    return dict(_DRIVERS)


def executors():
    return {name: driver.descriptor.executor for name, driver in _DRIVERS.items()}


def runnable_names():
    return {name for name, driver in _DRIVERS.items() if driver.descriptor.runnable}


def future_names():
    return {name for name, driver in _DRIVERS.items() if not driver.descriptor.runnable}
