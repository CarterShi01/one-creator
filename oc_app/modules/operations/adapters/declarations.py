"""Operational authority for deployed units, assertions and graph projections.

YAML stays the as-code truth and this is projection-only — no Infra data store,
no typed write path (ADR 0104).  Writing means editing the declaration and
opening a PR; the audit boundary is the git commit.

This was two implementations until the declarations moved into the domain: a
661-line `infra/api.py` and a compact partial copy here.  They diverged within a
day of being forked — one got a fix the other did not, and one carried a
referential-integrity check the other silently lacked — so they are now one.

Layered deliberately:

    module functions    pure — probe parsing, endpoint resolution, path splitting
    the repository      everything that reads a file

Nothing here reaches for the network or the host; asking whether a declared
thing is actually *running* is `ops/observe/doctor.py`'s job, on the host,
against this read surface.
"""

from __future__ import annotations

import copy
import json
import os
import subprocess
from pathlib import Path
from collections.abc import Callable
from typing import Any

import yaml


_HERE = Path(__file__).resolve().parent
_REPO = _HERE.parents[3]
_CORE = _REPO / "substrate" / "machines" / "adapters" / "declaration_data" / "core"
_OPERATIONS_CORE = (
    _REPO / "oc_app" / "modules" / "operations" / "adapters"
    / "declaration_data" / "core"
)
_RUNTIME_LEGACY_CORE = (
    _REPO / "hands" / "control" / "adapters"
    / "declaration_data" / "legacy"
)
#: Where capabilities come from; see `OperationsDeclarationRepository.gateway_capabilities`.
_GATEWAY_CONFIG = _REPO / "substrate" / "tool_access" / "gateway" / "config.yaml"
_GENERATED_OPERATIONS = _REPO / ".gen" / "ops" / "core"

_STEMS = ("machines", "hands", "deployed_units")
_SCHEME_OF = {"machines": "machine", "hands": "hand", "deployed_units": "deployed-unit"}
#: Optional tables: schema-validated like the node tables, but kept out of
#: `_STEMS` because `raw()` and `resources()` shape themselves after that tuple.
_SIDE_TABLES = ("expectations", "known_gaps")

#: Two probe kinds take two args (the rest take one); `cmd`'s single arg may contain colons.
_TWO_ARG_KINDS = ("backup-age", "port")

# ── Two tables for the edge projection; see `edges()` ──────────────────────────
#
# Some endpoints' hostnames are `${…}` placeholders and resolve to no concrete
# object, but their ports are stable and each socat bridge forwards one port. So
# those can only be resolved by port.
_BRIDGE_BY_PORT = {
    "2280": "l3-bridge",
    "8100": "l3-bridge-top3",
    "8931": "bridge-socat-browser",
    "8951": "bridge-socat-win",
    "8971": "bridge-socat-cu",
}
# Public SaaS endpoints correctly have no infra object — we do not own their
# expected state — so they must not be reported as gaps.
_EXTERNAL_HOST_SUFFIXES = (".com", ".io", ".dev", ".ai", ".net", ".org")


class OperationalDeclarationError(ValueError):
    pass


class SchemaValidatorMissing(RuntimeError):
    """Missing `jsonschema` is an environment failure, not an invalid declaration.
    Returning it as one more validation error would let callers degrade silently:
    missing package → "declaration invalid" → treated as absent.
    """


# ══════════════════════════════════════════════════════════════════════════════
# Pure helpers — no file reads, so selftests can exercise them directly
# ══════════════════════════════════════════════════════════════════════════════

def parse_probe(check: object, timeout_s: object = None) -> dict[str, Any] | None:
    """Legacy `kind:arg[:arg]` string → typed probe. `declared` or empty → None.

    Returning None for `declared` is the point of the design: it is a null-object
    meaning "no check", and "no check" is expressed by having no assertion rather
    than a fake one.
    """
    if not check or check == "declared":
        return None
    kind, _, rest = str(check).partition(":")
    if kind in _TWO_ARG_KINDS and ":" in rest:
        head, _, tail = rest.rpartition(":")
        args = [head, tail]
    else:
        args = [rest]                    # a `cmd` command may contain colons, so do not split
    probe: dict[str, Any] = {"kind": kind, "args": args}
    if timeout_s:
        probe["timeout_s"] = timeout_s
    return probe


def render_probe(probe: dict[str, Any]) -> str:
    """typed probe → legacy check string, so `doctor.py`'s seven probe functions are
    reused unchanged."""
    return ":".join([probe["kind"], *probe.get("args", [])])


def split_endpoint(endpoint: str) -> tuple[str, str | None]:
    """`http://host:port/path` → `(host, port)`; port may be None."""
    rest = endpoint.split("://", 1)[-1].split("/", 1)[0]
    if ":" in rest:
        host, _, port = rest.rpartition(":")
        return (host or rest), (port or None)
    return rest, None


def is_external_host(host: str) -> bool:
    """A public SaaS endpoint should have no infra object, so it is not a gap."""
    return any(host.endswith(suffix) for suffix in _EXTERNAL_HOST_SUFFIXES)


def resolve_backing(endpoint: str, unit_names: set[str]) -> tuple[str | None, str]:
    """Which infra object an endpoint lands on → `(ref | None, explanation)`."""
    host, port = split_endpoint(endpoint)
    if host in unit_names:                       # internal DNS equals a deployed-unit name
        return "deployed-unit://core/%s" % host, "endpoint.host"
    if ("${" in host or host.startswith(("100.", "172.18."))) and port in _BRIDGE_BY_PORT:
        return "deployed-unit://core/%s" % _BRIDGE_BY_PORT[port], "endpoint.port(bridge)"
    if is_external_host(host):
        return None, "external"                       # public SaaS: correctly has no object
    return None, "unresolved"


def declared_paths(value: object) -> list[str]:
    """`declared_in` → a list of paths.

    This field occasionally holds more than one path, which is a sign the field's
    semantics have burst: a `declared_by` relation stuffed into a string. Split on
    ` + ` here, and `findings()` reports fields carrying N edges.
    """
    if not value:
        return []
    return [part.strip() for part in str(value).split(" + ") if part.strip()]


def declared_target(path: str) -> str:
    """A repo path becomes `file://`; a typed authority URI stays typed."""
    return path if "://" in path else "file://%s" % path


def edge(src: str, rel: str, dst: str, via: str) -> dict[str, str]:
    return {"src": src, "rel": rel, "dst": dst, "via": via}


def object_ref(stem: str, name: str) -> str:
    if stem == "deployed_units":
        return f"deployed-unit://core/{name}"
    return f"{_SCHEME_OF[stem]}://{name}"


def is_gitignored(path: str, repo: Path | None = None) -> bool:
    """Out-of-repo or runtime paths. `declared_in` legitimately points at them, so they
    must not be reported as broken links — they are gitignored because they hold
    secrets or pure runtime state. Without git, returns True conservatively.
    """
    try:
        # Directory-only rules such as `/notebook/` do not match the spelling
        # `notebook` when that independently restored directory is absent.
        candidates = [path]
        if path and not path.endswith("/"):
            candidates.append(path + "/")
        return any(
            subprocess.run(["git", "check-ignore", "-q", candidate], cwd=str(repo or _REPO),
                           capture_output=True, timeout=5).returncode == 0
            for candidate in candidates
        )
    except (OSError, subprocess.SubprocessError):
        return True


# ══════════════════════════════════════════════════════════════════════════════
# The repository
# ══════════════════════════════════════════════════════════════════════════════

class OperationsDeclarationRepository:
    """Read the operational catalog assembled from its owning declaration roots.

    `core` and `gateway_config` are injectable so selftests can run the whole
    projection over a synthetic declaration instead of asserting against live
    data, where an edge kind legitimately dropping to zero would otherwise look
    like a broken derivation.
    """

    def __init__(self, core: Path | None = None, gateway_config: Path | None = None,
                 repo: Path | None = None, operations_core: Path | None = None,
                 runtime_legacy_core: Path | None = None,
                 runtime_kinds: Callable[[], set[str]] | None = None) -> None:
        self.core = Path(core) if core else _CORE
        self.operations_core = (
            Path(operations_core) if operations_core is not None
            else (Path(core) if core is not None else _OPERATIONS_CORE)
        )
        self.runtime_legacy_core = (
            Path(runtime_legacy_core) if runtime_legacy_core is not None
            else (Path(core) if core is not None else _RUNTIME_LEGACY_CORE)
        )
        self.gateway_config = Path(gateway_config) if gateway_config else _GATEWAY_CONFIG
        self.repo = Path(repo) if repo else _REPO
        self.runtime_kinds = runtime_kinds

    # ── loading ───────────────────────────────────────────────────────────────

    def _yaml(self, path: Path) -> dict[str, Any]:
        try:
            with open(path, encoding="utf-8") as stream:
                return yaml.safe_load(stream) or {}
        except OSError as error:
            raise RuntimeError(f"Operational declaration unavailable: {path}") from error

    def _source_dir(self, stem: str) -> Path:
        if stem == "machines":
            return self.core
        if stem == "hands":
            return self.runtime_legacy_core
        return self.operations_core

    def _table(self, stem: str, key: str | None = None) -> list[dict[str, Any]]:
        path = self._source_dir(stem) / f"{stem}.yaml"
        if not path.is_file():
            return []
        rows = list(self._yaml(path).get(key or stem) or [])
        if stem != "deployed_units":
            return rows
        generated_path = _GENERATED_OPERATIONS / "deployed-units.json"
        manifest_path = _GENERATED_OPERATIONS / "manifest.json"
        if not generated_path.is_file() or not manifest_path.is_file():
            raise RuntimeError(
                "generated Operations projection is unavailable; run ops/generate_runtime.py"
            )
        generated = json.loads(generated_path.read_text(encoding="utf-8"))
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        fragment_for = {
            item["unit"]: item["fragment"] for item in manifest.get("provenance") or []
        }
        by_name = {str(row.get("name")): dict(row) for row in rows}
        for item in generated.get("units") or []:
            name = str(item["service"])
            current = by_name.get(name, {
                "name": name, "layer": "compose", "area": "generated",
                "category": "mechanism", "domain": "runtime-substrate",
                "critical": False, "doctor": {"check": f"container:{name}"},
                "recovery": {"how": "reconcile owner runtime fragment", "data": "owner state custody"},
            })
            current.update({
                "owner_ref": str(item["unit_id"]),
                "declared_in": fragment_for[str(item["unit_id"])],
            })
            by_name[name] = current
        return list(by_name.values())

    def raw(self) -> dict[str, list[dict[str, Any]]]:
        """The three node tables, unvalidated.

        Unvalidated on purpose: a projection must not be blocked by the absence of
        the schema validator, which is a hard dependency of `validation_errors()`
        and is not installed everywhere. Referential integrity is `findings()`'s
        job and schema validation is `validate.py`'s.
        """
        return {stem: [dict(row) for row in self._table(stem)] for stem in _STEMS}

    # ── validation ────────────────────────────────────────────────────────────

    def validation_errors(self) -> list[str]:
        """Is the declaration legal? Schema plus cross-table foreign keys.

        Separate from `findings()`, which asks whether the resulting graph makes
        sense. Only this half needs `jsonschema`, and separating them is what lets
        the projection run on a machine without the validator.
        """
        errors: list[str] = []
        documents: dict[str, dict[str, Any]] = {}
        try:
            import jsonschema
        except ImportError as exc:  # environment failure: hard red, never disguised as a validation error
            raise SchemaValidatorMissing(
                "jsonschema is required for operational declaration validation "
                "(hard dependency; `pip install jsonschema`)") from exc

        for stem in (*_STEMS, *_SIDE_TABLES):
            yaml_path = self._source_dir(stem) / f"{stem}.yaml"
            schema_path = self._source_dir(stem) / f"{stem}.schema.json"
            if stem in _SIDE_TABLES and not yaml_path.is_file():
                continue
            try:
                document = (
                    {"schema_version": 1, "deployed_units": self._table("deployed_units")}
                    if stem == "deployed_units" else self._yaml(yaml_path)
                )
                with open(schema_path, encoding="utf-8") as stream:
                    schema = json.load(stream)
                documents[stem] = document
                validator = jsonschema.Draft202012Validator(schema)
                for error in sorted(validator.iter_errors(document), key=lambda item: list(item.path)):
                    location = ".".join(str(part) for part in error.path) or "<root>"
                    errors.append("%s schema %s: %s" % (stem, location, error.message))
            except (OSError, ValueError, yaml.YAMLError) as exc:
                errors.append("%s declaration unreadable: %s" % (stem, exc))

        if errors:
            return errors

        machines = documents["machines"].get("machines") or []
        hands = documents["hands"].get("hands") or []
        deployed_units = documents["deployed_units"].get("deployed_units") or []

        all_names = []
        for rows in (machines, hands, deployed_units):
            all_names.extend(item.get("name") for item in rows if isinstance(item, dict))
        duplicates = sorted({name for name in all_names if all_names.count(name) > 1})
        if duplicates:
            errors.append("duplicate Infra object names: %s" % duplicates)

        machine_refs = {"machine://%s" % item["name"] for item in machines}
        engines = self._team_hand_names()
        if engines is None:
            engines = {hand.get("engine") for hand in hands}   # Team unreachable: skip the check
        for hand in hands:
            if hand.get("machine_ref") not in machine_refs:
                errors.append("%s references unknown Machine %s" % (hand.get("name"), hand.get("machine_ref")))
            if hand.get("engine") not in engines:
                errors.append("%s references unknown Team engine %s" % (hand.get("name"), hand.get("engine")))

        # An assertion's `asserts` must point at a known object; a probe firing into
        # nothing is the same shape as a false red.
        known_refs = {"machine://%s" % item["name"] for item in machines}
        known_refs |= {"hand://%s" % item["name"] for item in hands}
        known_refs |= {"deployed-unit://core/%s" % item["name"] for item in deployed_units}
        for row in (documents.get("expectations") or {}).get("expectations") or []:
            if row.get("asserts") not in known_refs:
                errors.append("expectation %s asserts unknown object %s"
                              % (row.get("name"), row.get("asserts")))

        unit_names = {item.get("name") for item in deployed_units}
        surface_owners: dict[str, str] = {}
        for unit in deployed_units:
            name = unit.get("name", "<unknown>")
            for surface_ref in unit.get("surfaces") or []:
                if surface_ref in surface_owners:
                    errors.append("surface %s is declared by both %s and %s" % (
                        surface_ref, surface_owners[surface_ref], name))
                surface_owners[surface_ref] = name
            for dependency_ref in unit.get("depends_on_refs") or []:
                dependency_name = (dependency_ref[len("deployed-unit://core/"):]
                                   if dependency_ref.startswith("deployed-unit://core/") else "")
                if dependency_name not in unit_names:
                    errors.append("%s depends on unknown Deployed Unit %s" % (name, dependency_ref))

        return errors

    def _team_hand_names(self) -> set[str] | None:
        """Runtime kinds are injected through Team's public declaration view."""
        return set(self.runtime_kinds()) if self.runtime_kinds is not None else None

    def model(self) -> dict[str, list[dict[str, Any]]]:
        errors = self.validation_errors()
        if errors:
            raise OperationalDeclarationError("invalid operational declaration: %s" % "; ".join(errors))
        return self.raw()

    # ── node reads ────────────────────────────────────────────────────────────

    def machines(self) -> list[dict[str, Any]]:
        return copy.deepcopy(self.model()["machines"])

    def hands(self) -> list[dict[str, Any]]:
        return copy.deepcopy(self.model()["hands"])

    def deployed_units(self) -> list[dict[str, Any]]:
        return copy.deepcopy(self.model()["deployed_units"])

    def machine_refs(self) -> set[str]:
        return {"machine://%s" % item["name"] for item in self.machines()}

    def hand_refs(self) -> set[str]:
        return {"hand://%s" % item["name"] for item in self.hands()}

    def resolve(self, ref: str) -> dict[str, Any]:
        # The declaration is read before the ref is inspected, so an unreadable
        # declaration is reported as such even when the caller also passed a
        # malformed ref. Checking the ref first would be cheaper and would name the
        # caller's mistake more directly, but it would also let a broken
        # declaration hide behind a typo.
        model = self.model()
        if not isinstance(ref, str) or "://" not in ref:
            raise KeyError(ref)
        scheme, name = ref.split("://", 1)
        tables = {
            "machine": model["machines"],
            "hand": model["hands"],
            "deployed-unit": model["deployed_units"],
        }
        if scheme == "deployed-unit":
            name = name.removeprefix("core/")
        for item in tables.get(scheme, []):
            if item.get("name") == name:
                out = copy.deepcopy(item)
                out["ref"] = ref
                return out
        raise KeyError(ref)

    def resources(self) -> list[dict[str, Any]]:
        """Machines, Hands and Assets in one envelope, each carrying its `ref`.

        A Hand inherits its machine's `layer` and `platform` rather than declaring
        them: a seat cannot be on a different platform than the machine it sits on,
        and copying the fields would let the two drift apart.
        """
        data = self.model()
        machine_by_ref = {"machine://%s" % item["name"]: item for item in data["machines"]}
        out = []
        for machine in data["machines"]:
            item = copy.deepcopy(machine)
            item.update({"ref": "machine://%s" % machine["name"], "category": "machine"})
            out.append(item)
        for hand in data["hands"]:
            item = copy.deepcopy(hand)
            machine = machine_by_ref[hand["machine_ref"]]
            item.update({
                "ref": "hand://%s" % hand["name"],
                "category": "hand",
                "layer": machine["layer"],
                "platform": machine["platform"],
            })
            out.append(item)
        for unit in data["deployed_units"]:
            item = copy.deepcopy(unit)
            item["ref"] = "deployed-unit://core/%s" % unit["name"]
            out.append(item)
        return out

    # ── assertions ────────────────────────────────────────────────────────────

    def expectations(self) -> list[dict[str, Any]]:
        """All assertions: the declared ones plus those derived from nodes' `doctor:` field.

        The derivation is byte-faithful, so `doctor` behaviour is unchanged, and
        `check: declared` derives zero assertions. The existing tables need no edits
        while "several assertions per node" becomes available immediately.

        Each carries `source` (declared|derived), like `edges()`'s `via`: something
        derived must never pose as something declared.
        """
        out = [dict(row, source="declared") for row in self._table("expectations")]
        data = self.raw()
        for stem in _STEMS:
            for row in data[stem]:
                spec = row.get("doctor") or {}
                probe = parse_probe(spec.get("check"), spec.get("timeout_s"))
                if probe is None:
                    continue             # `declared` or no check means nobody watches this node
                out.append({
                    "name": "%s-check" % row["name"],
                    "asserts": object_ref(stem, row["name"]),
                    "probe": probe,
                    # A derived entry's severity must correspond byte for byte to the
                    # old `critical`, or the alerting surface drifts.
                    "severity": "critical" if row.get("critical") else "warn",
                    "source": "derived",
                })
        return out

    def expectations_by_target(self) -> dict[str, list[dict[str, Any]]]:
        """`{object ref: [assertion, …]}` — the entry point `doctor.py` runs per node."""
        out: dict[str, list[dict[str, Any]]] = {}
        for item in self.expectations():
            out.setdefault(item["asserts"], []).append(item)
        return out

    # ── capabilities ──────────────────────────────────────────────────────────

    def gateway_capabilities(self) -> list[tuple[str, str]]:
        """`[(capability, endpoint)]` — the capabilities that have a resident endpoint,
        read from the gateway's own routing table.

        The criterion used to be `transport: http` in Team's capability catalog. ADR
        0118 put every centralizable connector behind one gateway and Team stopped
        declaring transport, so that document no longer exists — and asking each leaf
        to describe itself was always second-hand anyway.

        The gateway's route table is the better source for the same fact: a target in
        it **is** something being routed to right now, not something claiming it can
        be. Being in the table is what "has a resident endpoint" means, so no
        transport field is needed to tell the two kinds apart — a stdio connector
        started on use has no route.

        Read-only, and tolerant of the file's absence: the gateway config is
        generated (`tools/architecture/generate_gateway_config.py`) and a
        checkout without it should not turn this projection into a crash.
        """
        if not self.gateway_config.is_file():
            return []
        out = []
        for bind in (self._yaml(self.gateway_config).get("binds") or []):
            for listener in (bind.get("listeners") or []):
                for route in (listener.get("routes") or []):
                    for backend in (route.get("backends") or []):
                        for target in ((backend.get("mcp") or {}).get("targets") or []):
                            endpoint = (target.get("mcp") or {}).get("host")
                            if target.get("name") and endpoint:
                                out.append((target["name"], endpoint))
        # One capability is reached by several profiles, so it appears under several
        # route prefixes. Deduplicate on (name, endpoint): the graph asks where a
        # capability lands, not how many doors lead to it.
        return sorted(set(out))

    # ── relation projection ───────────────────────────────────────────────────

    def edges(self) -> list[dict[str, str]]:
        """A unified projection of every infrastructure relation. Derived: the truth stays
        in the individual fields.

        Six edge kinds, none of them declared as edges:

            runs_on      hands.machine_ref; deployed_units.layer (non remote-node → the
                         single host machine)
            depends_on   deployed_units.depends_on_refs
            exposes      deployed_units.surfaces
            declared_by  declared_in → file://<path>
            checked_via  the <X> inside a doctor `backup-age:<X>:<h>` — a containment
                         relation otherwise entirely invisible
            backed_by    a gateway route's target host → an infra object — also
                         otherwise invisible

        Each edge carries `via`, its derivation, because the edges are not equally
        hard: `machine_ref` is an explicit declaration, while "a non remote-node layer
        runs on the single host machine" is an inference. Conflating them would let
        consumers trust an inferred edge as much as a declared one.
        """
        data = self.raw()
        unit_names = {row.get("name") for row in data["deployed_units"]}
        hosts = [row for row in data["machines"] if row.get("layer") == "host"]
        host_ref = "machine://%s" % hosts[0]["name"] if len(hosts) == 1 else None

        out = []
        for machine in data["machines"]:
            ref = "machine://%s" % machine["name"]
            if machine.get("declared_in"):
                out.append(edge(ref, "declared_by", "file://%s" % machine["declared_in"],
                                "machines.declared_in"))
        for hand in data["hands"]:
            ref = "hand://%s" % hand["name"]
            if hand.get("machine_ref"):
                out.append(edge(ref, "runs_on", hand["machine_ref"], "hands.machine_ref"))
            if hand.get("declared_in"):
                out.append(edge(ref, "declared_by", "file://%s" % hand["declared_in"],
                                "hands.declared_in"))
        for unit in data["deployed_units"]:
            ref = "deployed-unit://core/%s" % unit["name"]
            if host_ref and unit.get("layer") != "remote-node":
                out.append(edge(ref, "runs_on", host_ref, "deployed_units.layer(推断)"))
            for dependency in unit.get("depends_on_refs") or []:
                out.append(edge(ref, "depends_on", dependency, "deployed_units.depends_on_refs"))
            for surface in unit.get("surfaces") or []:
                out.append(edge(ref, "exposes", surface, "deployed_units.surfaces"))
            for path in declared_paths(unit.get("declared_in")):
                out.append(edge(ref, "declared_by", declared_target(path),
                                "deployed_units.declared_in"))
        # `checked_via` goes through the typed probe rather than parsing the string
        # again, so declared assertions contribute this edge too, not just derived ones.
        for expectation in self.expectations():
            probe = expectation.get("probe") or {}
            if probe.get("kind") != "backup-age":
                continue
            target = (probe.get("args") or [""])[0]
            src = expectation["asserts"]
            dst = "deployed-unit://core/%s" % target
            # A self-loop is not a relation: a probe checking its own object is not borrowing.
            if target in unit_names and dst != src:
                # An object whose probe names another object borrows that object's
                #   check because it lives inside it. This containment relation existed
                #   only inside the probe string before.
                out.append(edge(src, "checked_via", dst,
                                "expectation.probe(backup-age·%s)" % expectation["source"]))
        for name, endpoint in self.gateway_capabilities():
            target, why = resolve_backing(endpoint, unit_names)
            if target:
                out.append(edge("capability://%s" % name, "backed_by", target,
                                "gateway.route.host(%s)" % why))
        return out

    # ── graph integrity and gaps ──────────────────────────────────────────────

    def findings(self) -> list[str]:
        """Problems in the graph: referential integrity plus coverage gaps, as
        human-readable strings.

        Separate from `validation_errors()` because that asks whether the declaration
        is legal while this asks whether the graph makes sense (do edges resolve, is
        anything with an expected state watched). The former needs `jsonschema`, the
        latter does not.
        """
        data = self.raw()
        known = {"machine://%s" % row["name"] for row in data["machines"]}
        known |= {"hand://%s" % row["name"] for row in data["hands"]}
        known |= {"deployed-unit://core/%s" % row["name"] for row in data["deployed_units"]}
        unit_names = {row["name"] for row in data["deployed_units"]}

        out = []
        for item in self.edges():
            dst = item["dst"]
            if dst.startswith("file://"):
                path = dst[len("file://"):]
                if not (self.repo / path).exists() and not is_gitignored(path, self.repo):
                    out.append("declared_by 指向仓内不存在、且未被 gitignore 的路径:%s → %s"
                               % (item["src"], path))
            elif dst.startswith(("machine://", "hand://", "deployed-unit://core/")) and dst not in known:
                out.append("%s --%s--> %s:目标不存在" % (item["src"], item["rel"], dst))

        # A routed capability must land on an infra object, public SaaS aside: the
        # gateway forwarding to a host nobody declares is a service with no expected
        # state, which is exactly the shape this layer exists to catch.
        for name, endpoint in self.gateway_capabilities():
            target, why = resolve_backing(endpoint, unit_names)
            if target is None and why != "external":
                out.append("网关路由到 %s,但它落不到任何 infra 对象(host=%s)" % (name, endpoint))

        # One `declared_in` holding more than one edge: the field's semantics have burst.
        for stem in _STEMS:
            for row in data[stem]:
                paths = declared_paths(row.get("declared_in"))
                if len(paths) > 1:
                    out.append("%s 的 declared_in 装了 %d 条路径,应是 %d 条 declared_by 边:%s"
                               % (object_ref(stem, row["name"]), len(paths), len(paths), paths))

        # An assertion pointing at a missing object: the probe fires into nothing.
        watched = self.expectations_by_target()
        for target, items in watched.items():
            if target not in known:
                out.append("断言 %s 的 asserts 指向不存在的对象:%s"
                           % ([item["name"] for item in items], target))

        # A critical object no assertion watches — the cost of this gap is an outage
        # nobody notices for days.
        for stem in _STEMS:
            for row in data[stem]:
                ref = object_ref(stem, row["name"])
                if row.get("critical") and not watched.get(ref):
                    out.append("%s 是 critical 但没有任何断言看着它" % ref)
        return out

    def known_gaps(self) -> list[dict[str, Any]]:
        """Graph gaps whose disposition is a product judgement, registered by hand.

        A finding that nobody can act on today would otherwise force a choice between
        a permanently red gate and no gate at all. Registering it keeps the gate
        meaningful and makes "not now" a declared decision with an owner, rather than
        a silent absence.
        """
        return self._table("known_gaps")

    def unregistered_findings(self) -> tuple[list[str], list[str]]:
        """`(new, stale)` — the two ways that table can be wrong.

        `new`   findings nobody registered: a defect that appeared since last time.
        `stale` registrations that no longer match any finding: the gap was fixed (or
                reworded) and the entry now exempts nothing. Without this half the
                table becomes a write-only dumping ground that silently widens.
        """
        found = self.findings()
        registered = [row.get("finding") for row in self.known_gaps()]
        return ([item for item in found if item not in registered],
                [item for item in registered if item not in found])
