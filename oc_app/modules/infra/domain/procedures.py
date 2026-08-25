"""Desired outcomes for repeatable infrastructure procedures."""

from typing import Any

from .topology import InfraValue


class Procedure(InfraValue):
    name: str
    title: str
    subject_hint: str = ""
    produces: tuple[dict[str, Any], ...] = ()
    exemplars: tuple[str, ...] = ()
    gates: tuple[str, ...] = ()
    refs: tuple[str, ...] = ()

    def diff(self, *, subject: str, components: dict[str, dict[str, Any]],
             capabilities: dict[str, dict[str, Any]],
             expectations: set[str], edges: set[tuple[str, str, str]]) -> dict[str, Any]:
        """Return ``produces - current declaration state`` for one subject."""

        def fill(value: Any) -> Any:
            return value.replace("{subject}", subject) if isinstance(value, str) else value

        def matches(row: dict[str, Any] | None, where: dict[str, Any] | None) -> bool:
            return bool(row) and all(row.get(key) == value for key, value in (where or {}).items())

        satisfied: list[Any] = []
        missing: list[Any] = []
        for wanted in self.produces:
            kind = wanted.get("kind")
            if kind == "component":
                value = fill(wanted.get("name"))
                label, row = f"component {value}", components.get(value)
                ok = matches(row, wanted.get("where"))
            elif kind == "capability":
                value = fill(wanted.get("name"))
                label, row = f"capability {value}", capabilities.get(value)
                ok = matches(row, wanted.get("where"))
            elif kind == "expectation":
                value = fill(wanted.get("asserts"))
                label, ok = f"expectation on {value}", value in expectations
            elif kind == "edge":
                triple = (fill(wanted.get("src")), wanted.get("rel"), fill(wanted.get("dst")))
                label, ok = "edge %s --%s--> %s" % triple, triple in edges
            else:
                label, ok = f"未知 kind {kind!r}", False
            (satisfied if ok else missing).append(
                label if ok else {"want": label, "why": wanted.get("why")}
            )

        return {
            "procedure": self.name,
            "title": self.title,
            "subject": subject,
            "satisfied": satisfied,
            "missing": missing,
            "exemplars": [item for item in self.exemplars if item != subject],
            "gates": list(self.gates),
            "refs": list(self.refs),
        }


__all__ = ["Procedure"]
