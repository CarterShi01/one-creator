"""Read adapter for Infra's existing YAML declaration authority.

This is intentionally a projection-only adapter: it does not introduce a new
Infra data store or a typed write path.  YAML remains the as-code authority.
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import yaml


_REPO = Path(__file__).resolve().parents[4]
_CORE = Path(__file__).resolve().parent / "declaration_data" / "core"
_SCHEMES = {"machines": "machine", "hands": "hand", "components": "infra"}
_BRIDGES = {"2280": "l3-bridge", "8100": "l3-bridge-top3", "8931": "bridge-socat-browser", "8951": "bridge-socat-win", "8971": "bridge-socat-cu"}


class InfraDeclarationRepository:
    def __init__(self, core: Path | None = None, catalog: Path | None = None) -> None:
        #: Capability declarations. Team used to declare a `transport` per connector
        #: and this read that catalog; ADR 0118 put every centralizable connector
        #: behind one gateway, so the thing with an expected state is the gateway,
        #: not each leaf, and that catalog is gone. Absent an explicit document this
        #: answers with nothing rather than guessing.
        self.core, self.catalog = core or _CORE, catalog

    def raw(self) -> dict[str, list[dict[str, Any]]]:
        return {stem: [dict(row) for row in (self._yaml(self.core / f"{stem}.yaml").get(stem) or [])]
                for stem in _SCHEMES}

    def expectations(self) -> list[dict[str, Any]]:
        out = [dict(row, source="declared") for row in (self._yaml(self.core / "expectations.yaml").get("expectations") or [])]
        for stem, scheme in _SCHEMES.items():
            for row in self.raw()[stem]:
                spec = row.get("doctor") or {}
                probe = self.parse_probe(spec.get("check"), spec.get("timeout_s"))
                if probe is not None:
                    out.append({"name": f"{row['name']}-check", "asserts": f"{scheme}://{row['name']}", "probe": probe,
                                "severity": "critical" if row.get("critical") else "warn", "source": "derived"})
        return out

    @staticmethod
    def parse_probe(check: object, timeout_s: object = None) -> dict[str, Any] | None:
        if not check or check == "declared": return None
        kind, _, rest = str(check).partition(":")
        args = list(rest.rsplit(":", 1)) if kind in {"backup-age", "port"} and ":" in rest else [rest]
        out: dict[str, Any] = {"kind": kind, "args": args}
        if timeout_s: out["timeout_s"] = timeout_s
        return out

    def procedures(self) -> list[dict[str, Any]]:
        return list(self._yaml(self.core / "procedures.yaml").get("procedures") or [])

    def edges(self) -> list[dict[str, str]]:
        data, out = self.raw(), []
        components = {row.get("name") for row in data["components"]}
        hosts = [row for row in data["machines"] if row.get("layer") == "host"]
        host = f"machine://{hosts[0]['name']}" if len(hosts) == 1 else None
        add = lambda src, rel, dst, via: out.append({"src": src, "rel": rel, "dst": dst, "via": via})
        for stem, scheme in _SCHEMES.items():
            for row in data[stem]:
                ref = f"{scheme}://{row['name']}"
                for path in self._paths(row.get("declared_in")):
                    add(ref, "declared_by", path if "://" in path else f"file://{path}", f"{stem}.declared_in")
                if stem == "hands" and row.get("machine_ref"): add(ref, "runs_on", row["machine_ref"], "hands.machine_ref")
                if stem == "components":
                    if host and row.get("layer") != "remote-node": add(ref, "runs_on", host, "components.layer(derived)")
                    for destination in row.get("depends_on_refs") or []: add(ref, "depends_on", destination, "components.depends_on_refs")
                    for destination in row.get("surfaces") or []: add(ref, "exposes", destination, "components.surfaces")
        for expectation in self.expectations():
            probe = expectation.get("probe") or {}
            if probe.get("kind") == "backup-age":
                target = (probe.get("args") or [""])[0]
                destination = f"infra://{target}"
                if target in components and destination != expectation["asserts"]:
                    add(expectation["asserts"], "checked_via", destination, f"expectation.probe(backup-age·{expectation['source']})")
        for name, endpoint in self._http_capabilities():
            target, why = self._backing(endpoint, components)
            if target: add(f"capability://{name}", "backed_by", target, f"catalog.mcp.endpoint({why})")
        return out

    def findings(self) -> list[str]:
        data = self.raw()
        known = {f"{scheme}://{row['name']}" for stem, scheme in _SCHEMES.items() for row in data[stem]}
        watched: dict[str, list[dict[str, Any]]] = {}
        for item in self.expectations(): watched.setdefault(item["asserts"], []).append(item)
        out = []
        for edge in self.edges():
            if edge["dst"].startswith(("machine://", "hand://", "infra://")) and edge["dst"] not in known:
                out.append(f"{edge['src']} --{edge['rel']}--> {edge['dst']}: target missing")
        for stem, scheme in _SCHEMES.items():
            for row in data[stem]:
                ref = f"{scheme}://{row['name']}"
                if row.get("critical") and not watched.get(ref): out.append(f"{ref} 是 critical 但没有任何断言看着它")
        return out

    def procedure_diff(self, name: str, subject: str) -> dict[str, Any]:
        spec = next((item for item in self.procedures() if item.get("name") == name), None)
        if spec is None: raise KeyError(name)
        data = self.raw(); components = {row["name"]: row for row in data["components"]}
        watched = {item["asserts"] for item in self.expectations()}; graph = {(e["src"], e["rel"], e["dst"]) for e in self.edges()}
        capabilities = {} if self.catalog is None else {
            row.get("name"): {"transport": (row.get("mcp") or {}).get("transport")}
            for row in (self._yaml(self.catalog).get("resources") or [])}
        satisfied, missing = [], []
        fill = lambda value: value.replace("{subject}", subject) if isinstance(value, str) else value
        for want in spec.get("produces") or []:
            kind, ok, label = want.get("kind"), False, ""
            if kind == "component":
                value = fill(want.get("name")); label, row = f"component {value}", components.get(value); ok = bool(row) and all(row.get(key) == value for key, value in (want.get("where") or {}).items())
            elif kind == "capability":
                value = fill(want.get("name")); label, row = f"capability {value}", capabilities.get(value); ok = bool(row) and all(row.get(key) == value for key, value in (want.get("where") or {}).items())
            elif kind == "expectation":
                value = fill(want.get("asserts")); label, ok = f"expectation on {value}", value in watched
            elif kind == "edge":
                triple = (fill(want.get("src")), want.get("rel"), fill(want.get("dst"))); label, ok = f"edge {triple[0]} --{triple[1]}--> {triple[2]}", triple in graph
            (satisfied if ok else missing).append(label if ok else {"want": label, "why": want.get("why")})
        return {"procedure": name, "title": spec.get("title"), "subject": subject, "satisfied": satisfied, "missing": missing,
                "exemplars": [item for item in (spec.get("exemplars") or []) if item != subject], "gates": spec.get("gates") or [], "refs": spec.get("refs") or []}

    def _http_capabilities(self) -> list[tuple[str, str]]:
        if self.catalog is None: return []
        return [(row.get("name"), (row.get("mcp") or {})["endpoint"]) for row in (self._yaml(self.catalog).get("resources") or [])
                if (row.get("mcp") or {}).get("transport") == "http" and (row.get("mcp") or {}).get("endpoint")]

    @staticmethod
    def _paths(value: object) -> list[str]: return [part.strip() for part in str(value or "").split(" + ") if part.strip()]
    @staticmethod
    def _yaml(path: Path) -> dict[str, Any]:
        try: return yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except OSError as error: raise RuntimeError(f"Infra declaration unavailable: {path}") from error
    @staticmethod
    def _backing(endpoint: str, components: set[str]) -> tuple[str | None, str]:
        authority = endpoint.split("://", 1)[-1].split("/", 1)[0]; host, sep, port = authority.rpartition(":")
        host, port = (host or authority), (port if sep else None)
        if host in components: return f"infra://{host}", "endpoint.host"
        if ("${" in host or host.startswith(("100.", "172.18."))) and port in _BRIDGES: return f"infra://{_BRIDGES[port]}", "endpoint.port(bridge)"
        if host.endswith((".com", ".io", ".dev", ".ai", ".net", ".org")): return None, "external"
        return None, "unresolved"
