"""Driver contract and compatibility adapters for ``oc run``."""

from __future__ import annotations

from typing import Any, Mapping, Protocol, runtime_checkable

from .models import DriverDescriptor, DriverHealth


def worker_context_text(context: Any) -> str:
    """Return prompt-ready agent context across Brain contract generations.

    Current Brain provides a compiled ``context`` string.  The fallback keeps
    rolling upgrades safe with the short-lived Backlog response shape that
    exposed only top-level ``body`` and ``sections``.  Only agent-audience
    mailbox sections are rendered; human FINDING/ACCEPTANCE stay out.
    """
    if not isinstance(context, Mapping):
        return str(context or "").strip()
    compiled = context.get("context")
    if isinstance(compiled, str) and compiled.strip():
        return compiled.strip()
    parts = []
    body = str(context.get("body") or "").strip()
    if body:
        parts.append("## Card instructions\n%s" % body)
    sections = context.get("sections")
    sections = sections if isinstance(sections, Mapping) else {}
    for name, label in (("INHERITED", "Inherited context"),
                        ("NOTES", "Execution notes")):
        value = str(sections.get(name) or "").strip()
        if value:
            parts.append("## %s\n%s" % (label, value))
    return "\n\n".join(parts)


class DriverUnavailable(RuntimeError):
    """The selected runtime cannot safely start a Card on this node."""


@runtime_checkable
class RunnerDriver(Protocol):
    descriptor: DriverDescriptor

    def configured(self, cfg: Mapping[str, Any]) -> bool: ...

    def health(self, cfg: Mapping[str, Any]) -> DriverHealth: ...

    def run(self, card: dict, context: dict, cfg: dict, mcp: Any) -> dict: ...


class ModuleDriver:
    """Wrap the W0-W5 module-shaped driver without changing its behavior."""

    def __init__(self, descriptor: DriverDescriptor, module: Any):
        self.descriptor = descriptor
        self._module = module

    def configured(self, cfg):
        return bool(self._module.configured(cfg))

    def health(self, cfg):
        if not self.configured(cfg):
            return DriverHealth(False, "%s 未配置" % self.descriptor.name)
        probe = getattr(self._module, "health", None)
        if callable(probe):
            try:
                result = probe(cfg)
            except Exception as error:  # noqa: BLE001 -- health must fail closed
                return DriverHealth(False, "%s health:%s" % (
                    self.descriptor.name, type(error).__name__))
            if isinstance(result, DriverHealth):
                return result
            if isinstance(result, dict):
                return DriverHealth(bool(result.get("ready") or result.get("ok")),
                                    result.get("reason"), detail=result)
            return DriverHealth(bool(result))
        return DriverHealth(True)

    def run(self, card, context, cfg, mcp):
        try:
            return self._module.run(card, context, cfg, mcp)
        except self._module.DriverUnavailable as error:
            raise DriverUnavailable(str(error)) from error


class FutureDriver:
    """Declared lane that must fail closed until a real ACP adapter is installed."""

    def __init__(self, name, executor):
        self.descriptor = DriverDescriptor(
            name=name, executor=executor, protocol="acp",
            capabilities=frozenset(), runnable=False)

    def configured(self, _cfg):
        return False

    def health(self, _cfg):
        return DriverHealth(False, "driver future slot: %s" % self.descriptor.name)

    def run(self, _card, _context, _cfg, _mcp):
        raise DriverUnavailable("driver future slot: %s" % self.descriptor.name)
