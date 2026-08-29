"""Driver contract and compatibility adapters for ``oc run``."""

from __future__ import annotations

from typing import Any, Mapping, Protocol, runtime_checkable

from .models import DriverDescriptor, DriverHealth


def worker_context_text(context: Any) -> str:
    """Return prompt-ready agent context across OC App contract generations.

    Current OC App provides a compiled ``context`` string.  The fallback keeps
    rolling upgrades safe with the short-lived Backlog response shape that
    exposed only top-level ``body`` and ``sections``.  Only agent-audience
    mailbox sections are rendered; human FINDING/ACCEPTANCE stay out.
    """
    if not isinstance(context, Mapping):
        return str(context or "").strip()
    pack = context.get("context")
    subject = context.get("subject")
    if isinstance(pack, Mapping) and isinstance(subject, Mapping):
        parts = []
        subject_ref = str(pack.get("subject_ref") or subject.get("workitem_ref") or "").strip()
        if subject_ref:
            parts.append("## Subject\n%s" % subject_ref)
        guide = pack.get("guide") if isinstance(pack.get("guide"), Mapping) else {}
        guide_text = "\n".join(str(guide.get(key) or "").strip()
                               for key in ("title", "text") if guide.get(key))
        if guide_text:
            parts.append("## Guide\n%s" % guide_text)
        instructions = pack.get("instructions") if isinstance(pack.get("instructions"), Mapping) else {}
        items = [str(item).strip() for item in instructions.get("items") or [] if str(item).strip()]
        if items:
            parts.append("## Instructions\n" + "\n".join("- " + item for item in items))
        inventory = pack.get("inventory") if isinstance(pack.get("inventory"), Mapping) else {}
        lines = []
        for kind in ("sources", "sinks", "channels"):
            for item in inventory.get(kind) or []:
                if isinstance(item, Mapping):
                    target = item.get("ref") or item.get("target_ref") or item.get("operation") or item.get("protocol")
                    lines.append("- %s/%s: %s" % (kind[:-1], item.get("id") or "unknown",
                                                   target or "indexed"))
        if lines:
            parts.append("## Inventory index\n" + "\n".join(lines))
        omitted = [str(item) for item in pack.get("omitted") or []]
        if pack.get("truncated") or omitted:
            parts.append("## Omitted\ntruncated=%s; %s" %
                         (str(bool(pack.get("truncated"))).lower(), ", ".join(omitted) or "none"))
        card = subject.get("card")
        card_text = worker_context_text(card) if isinstance(card, Mapping) else ""
        if card_text:
            parts.append(card_text)
        return "\n\n".join(parts)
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

    def run(self, card: dict, context: dict, cfg: dict, app: Any) -> dict: ...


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

    def run(self, card, context, cfg, app):
        try:
            return self._module.run(card, context, cfg, app)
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

    def run(self, _card, _context, _cfg, _app):
        raise DriverUnavailable("driver future slot: %s" % self.descriptor.name)
