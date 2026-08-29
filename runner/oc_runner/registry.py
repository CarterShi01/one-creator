"""Single registry for Runner drivers and executor routing."""

from __future__ import annotations

from .drivers import AcpDriver, OmnigentDriver


_DRIVERS = {}


def register(driver):
    name = driver.descriptor.name
    if not name or name in _DRIVERS:
        raise ValueError("duplicate/empty runner driver: %r" % name)
    _DRIVERS[name] = driver
    return driver


register(AcpDriver("hermes-acp", "hermes", legacy_root=True))
register(AcpDriver("claude-code-acp", "claude-code"))
register(AcpDriver("codex-acp", "codex"))
register(OmnigentDriver("hermes-omnigent", "hermes"))
register(OmnigentDriver("claude-code-omnigent", "claude-code"))
register(OmnigentDriver("codex-omnigent", "codex"))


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
