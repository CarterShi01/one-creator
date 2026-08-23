"""The Infra declaration authority: read, validate and project the five tables.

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
thing is actually *running* is `infra/governance/doctor.py`'s job, on the host,
against this read surface.
"""

from __future__ import annotations

import copy
import json
import os
import subprocess
from pathlib import Path
from typing import Any

import yaml


_HERE = Path(__file__).resolve().parent
_REPO = _HERE.parents[3]
_CORE = _HERE / "declaration_data" / "core"
#: Where capabilities come from; see `InfraDeclarationRepository.gateway_capabilities`.
_GATEWAY_CONFIG = _REPO / "external" / "gateway" / "agentgateway" / "config.yaml"

_STEMS = ("machines", "hands", "components")
_SCHEME_OF = {"machines": "machine", "hands": "hand", "components": "infra"}
#: Optional tables: schema-validated like the node tables, but kept out of
#: `_STEMS` because `raw()` and `resources()` shape themselves after that tuple.
_SIDE_TABLES = ("expectations", "procedures", "known_gaps")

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


class InfraDeclarationError(ValueError):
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


def resolve_backing(endpoint: str, component_names: set[str]) -> tuple[str | None, str]:
    """Which infra object an endpoint lands on → `(ref | None, explanation)`."""
    host, port = split_endpoint(endpoint)
    if host in component_names:                       # an internal DNS name equals a component name
        return "infra://%s" % host, "endpoint.host"
    if ("${" in host or host.startswith(("100.", "172.18."))) and port in _BRIDGE_BY_PORT:
        return "infra://%s" % _BRIDGE_BY_PORT[port], "endpoint.port(bridge)"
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

class InfraDeclarationRepository:
    """Every read of the Infra declaration goes through here.

    `core` and `gateway_config` are injectable so selftests can run the whole
    projection over a synthetic declaration instead of asserting against live
    data, where an edge kind legitimately dropping to zero would otherwise look
    like a broken derivation.
    """

    def __init__(self, core: Path | None = None, gateway_config: Path | None = None,
                 repo: Path | None = None) -> None:
        self.core = Path(core) if core else _CORE
        self.gateway_config = Path(gateway_config) if gateway_config else _GATEWAY_CONFIG
        self.repo = Path(repo) if repo else _REPO

    # ── loading ───────────────────────────────────────────────────────────────

    def _yaml(self, path: Path) -> dict[str, Any]:
        try:
            with open(path, encoding="utf-8") as stream:
                return yaml.safe_load(stream) or {}
        except OSError as error:
            raise RuntimeError(f"Infra declaration unavailable: {path}") from error

    def _table(self, stem: str, key: str | None = None) -> list[dict[str, Any]]:
        path = self.core / f"{stem}.yaml"
        if not path.is_file():
            return []
        return list(self._yaml(path).get(key or stem) or [])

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
                "jsonschema is required for Infra declaration validation "
                "(hard dependency; `pip install jsonschema`)") from exc

        for stem in (*_STEMS, *_SIDE_TABLES):
            yaml_path = self.core / f"{stem}.yaml"
            schema_path = self.core / f"{stem}.schema.json"
            if stem in _SIDE_TABLES and not yaml_path.is_file():
                continue
            try:
                document = self._yaml(yaml_path)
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
        components = documents["components"].get("components") or []

        all_names = []
        for rows in (machines, hands, components):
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
        known_refs |= {"infra://%s" % item["name"] for item in components}
        for row in (documents.get("expectations") or {}).get("expectations") or []:
            if row.get("asserts") not in known_refs:
                errors.append("expectation %s asserts unknown object %s"
                              % (row.get("name"), row.get("asserts")))

        component_names = {item.get("name") for item in components}
        surface_owners: dict[str, str] = {}
        for component in components:
            name = component.get("name", "<unknown>")
            for surface_ref in component.get("surfaces") or []:
                if surface_ref in surface_owners:
                    errors.append("surface %s is declared by both %s and %s" % (
                        surface_ref, surface_owners[surface_ref], name))
                surface_owners[surface_ref] = name
            for dependency_ref in component.get("depends_on_refs") or []:
                dependency_name = (dependency_ref[len("infra://"):]
                                   if dependency_ref.startswith("infra://") else "")
                if dependency_name not in component_names:
                    errors.append("%s depends on unknown Component %s" % (name, dependency_ref))

        errors.extend(self._provider_contract_errors(components))
        return errors

    @staticmethod
    def _provider_contract_errors(components: list[dict[str, Any]]) -> list[str]:
        """The Hermes Agent Provider contract, checked field by field.

        `infra://hermes-agent.agent_provider_contract` is the structured truth of
        Hermes' system identity, and every clause here exists because a looser
        version of it would let the provider quietly grow an authority it must not
        have. Exact set equality rather than a subset check: an *extra* identity or
        responsibility is precisely the drift being guarded against.
        """
        errors: list[str] = []
        contracts = [(item.get("name"), item.get("agent_provider_contract"))
                     for item in components if item.get("agent_provider_contract")]
        providers = [contract.get("provider") for _, contract in contracts]
        duplicates = sorted({item for item in providers if providers.count(item) > 1})
        if duplicates:
            errors.append("duplicate Agent Provider contracts: %s" % duplicates)

        hermes = next((contract for _, contract in contracts
                       if contract.get("provider") == "hermes"), None)
        if hermes is None:
            errors.append("Hermes Agent Provider contract is missing")
            return errors

        expected_identities = {"hand", "resident-agent-provider"}
        if set(hermes.get("identities") or []) != expected_identities:
            errors.append("Hermes identities must be exactly %s" % sorted(expected_identities))
        expected_responsibilities = {
            "external-interaction", "scheduled-trigger", "resident-agent-runs",
        }
        if set(hermes.get("responsibilities") or []) != expected_responsibilities:
            errors.append("Hermes responsibilities must be exactly %s"
                          % sorted(expected_responsibilities))
        if hermes.get("state_store") != "provider.hermes.home":
            errors.append("Hermes state_store must be provider.hermes.home")
        if hermes.get("business_write_via") != "oc-app":
            errors.append("Hermes business_write_via must be oc-app")
        required_forbidden = {
            "brain", "business-orchestrator", "workitem", "backlog-card-dag",
            "oc-memory", "storage",
        }
        if set(hermes.get("forbidden_authorities") or []) != required_forbidden:
            errors.append("Hermes forbidden authorities must be exactly %s"
                          % sorted(required_forbidden))
        return errors

    @staticmethod
    def _team_hand_names() -> set[str] | None:
        """The runtime names Team declares. Returns None when Team is not importable.

        ⚠️ Team calls these `Hand`s and this layer calls them `engine`s, and they
        are not the same concept: Team's Hand is a runtime *type* (three of them),
        Infra's Hand is a seat — one runtime on one machine (five of them). The
        collision is registered, not resolved; see the migration plan's §2.2.
        """
        try:
            from oc_app.domains.team.hands import HANDS
        except Exception:
            return None
        return {hand.name for hand in HANDS}

    def model(self) -> dict[str, list[dict[str, Any]]]:
        errors = self.validation_errors()
        if errors:
            raise InfraDeclarationError("invalid Infra declaration: %s" % "; ".join(errors))
        return self.raw()

    # ── node reads ────────────────────────────────────────────────────────────

    def machines(self) -> list[dict[str, Any]]:
        return copy.deepcopy(self.model()["machines"])

    def hands(self) -> list[dict[str, Any]]:
        return copy.deepcopy(self.model()["hands"])

    def components(self) -> list[dict[str, Any]]:
        return copy.deepcopy(self.model()["components"])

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
        tables = {"machine": model["machines"], "hand": model["hands"], "infra": model["components"]}
        for item in tables.get(scheme, []):
            if item.get("name") == name:
                out = copy.deepcopy(item)
                out["ref"] = ref
                return out
        raise KeyError(ref)

    def resources(self) -> list[dict[str, Any]]:
        """Machines, Hands and Components in one envelope, each carrying its `ref`.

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
        for component in data["components"]:
            item = copy.deepcopy(component)
            item["ref"] = "infra://%s" % component["name"]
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
            scheme = _SCHEME_OF[stem]
            for row in data[stem]:
                spec = row.get("doctor") or {}
                probe = parse_probe(spec.get("check"), spec.get("timeout_s"))
                if probe is None:
                    continue             # `declared` or no check means nobody watches this node
                out.append({
                    "name": "%s-check" % row["name"],
                    "asserts": "%s://%s" % (scheme, row["name"]),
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

    # ── procedures ────────────────────────────────────────────────────────────

    def procedures(self) -> list[dict[str, Any]]:
        return self._table("procedures")

    def procedure_diff(self, name: str, subject: str) -> dict[str, Any]:
        """`produces − reality`: what is still missing to do this thing.

        Every exemplar's diff must always be empty, enforced by
        `selftest_procedures.py`. One unverifiable `produces` entry makes even a
        completed instance report a gap, and nobody trusts that diff again — so
        unverifiable steps go in `gates`/`refs`, never in `produces`.
        """
        spec = next((item for item in self.procedures() if item.get("name") == name), None)
        if spec is None:
            raise KeyError(name)

        data = self.raw()
        components_by_name = {row["name"]: row for row in data["components"]}
        # A capability exists as far as this layer is concerned when the gateway
        # routes to it; see `gateway_capabilities()` for why that replaced Team's
        # per-leaf `transport` declaration.
        caps = {cap: {"endpoint": endpoint} for cap, endpoint in self.gateway_capabilities()}
        watched = self.expectations_by_target()
        graph = {(item["src"], item["rel"], item["dst"]) for item in self.edges()}

        fill = lambda value: value.replace("{subject}", subject) if isinstance(value, str) else value
        matches = lambda row, where: all(row.get(k) == v for k, v in (where or {}).items())

        satisfied: list[Any] = []
        missing: list[Any] = []
        for want in spec.get("produces") or []:
            kind = want.get("kind")
            if kind == "component":
                value = fill(want.get("name"))
                label, row = "component %s" % value, components_by_name.get(value)
                ok = bool(row) and matches(row, want.get("where"))
            elif kind == "capability":
                value = fill(want.get("name"))
                label, row = "capability %s" % value, caps.get(value)
                ok = bool(row) and matches(row, want.get("where"))
            elif kind == "expectation":
                value = fill(want.get("asserts"))
                label, ok = "expectation on %s" % value, bool(watched.get(value))
            elif kind == "edge":
                triple = (fill(want.get("src")), want.get("rel"), fill(want.get("dst")))
                label, ok = "edge %s --%s--> %s" % triple, triple in graph
            else:
                label, ok = "未知 kind %r" % kind, False
            (satisfied if ok else missing).append(
                label if ok else {"want": label, "why": want.get("why")})

        return {
            "procedure": name,
            "title": spec.get("title"),
            "subject": subject,
            "satisfied": satisfied,
            "missing": missing,
            # Completed instances: an agent expands their current subgraphs as a
            # template rather than reading prose.
            "exemplars": [item for item in (spec.get("exemplars") or []) if item != subject],
            "gates": spec.get("gates") or [],
            "refs": spec.get("refs") or [],
        }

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
        generated (`external/gateway/agentgateway/gen-gateway-config.py`) and a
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

            runs_on      hands.machine_ref; components.layer (non remote-node → the
                         single host machine)
            depends_on   components.depends_on_refs
            exposes      components.surfaces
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
        component_names = {row.get("name") for row in data["components"]}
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
        for component in data["components"]:
            ref = "infra://%s" % component["name"]
            if host_ref and component.get("layer") != "remote-node":
                out.append(edge(ref, "runs_on", host_ref, "components.layer(推断)"))
            for dependency in component.get("depends_on_refs") or []:
                out.append(edge(ref, "depends_on", dependency, "components.depends_on_refs"))
            for surface in component.get("surfaces") or []:
                out.append(edge(ref, "exposes", surface, "components.surfaces"))
            for path in declared_paths(component.get("declared_in")):
                out.append(edge(ref, "declared_by", declared_target(path),
                                "components.declared_in"))
        # `checked_via` goes through the typed probe rather than parsing the string
        # again, so declared assertions contribute this edge too, not just derived ones.
        for expectation in self.expectations():
            probe = expectation.get("probe") or {}
            if probe.get("kind") != "backup-age":
                continue
            target = (probe.get("args") or [""])[0]
            src = expectation["asserts"]
            dst = "infra://%s" % target
            # A self-loop is not a relation: a probe checking its own object is not borrowing.
            if target in component_names and dst != src:
                # An object whose probe names another object borrows that object's
                #   check because it lives inside it. This containment relation existed
                #   only inside the probe string before.
                out.append(edge(src, "checked_via", dst,
                                "expectation.probe(backup-age·%s)" % expectation["source"]))
        for name, endpoint in self.gateway_capabilities():
            target, why = resolve_backing(endpoint, component_names)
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
        known |= {"infra://%s" % row["name"] for row in data["components"]}
        component_names = {row["name"] for row in data["components"]}

        out = []
        for item in self.edges():
            dst = item["dst"]
            if dst.startswith("file://"):
                path = dst[len("file://"):]
                if not (self.repo / path).exists() and not is_gitignored(path, self.repo):
                    out.append("declared_by 指向仓内不存在、且未被 gitignore 的路径:%s → %s"
                               % (item["src"], path))
            elif dst.startswith(("machine://", "hand://", "infra://")) and dst not in known:
                out.append("%s --%s--> %s:目标不存在" % (item["src"], item["rel"], dst))

        # A routed capability must land on an infra object, public SaaS aside: the
        # gateway forwarding to a host nobody declares is a service with no expected
        # state, which is exactly the shape this layer exists to catch.
        for name, endpoint in self.gateway_capabilities():
            target, why = resolve_backing(endpoint, component_names)
            if target is None and why != "external":
                out.append("网关路由到 %s,但它落不到任何 infra 对象(host=%s)" % (name, endpoint))

        # One `declared_in` holding more than one edge: the field's semantics have burst.
        for stem in _STEMS:
            scheme = _SCHEME_OF[stem]
            for row in data[stem]:
                paths = declared_paths(row.get("declared_in"))
                if len(paths) > 1:
                    out.append("%s://%s 的 declared_in 装了 %d 条路径,应是 %d 条 declared_by 边:%s"
                               % (scheme, row["name"], len(paths), len(paths), paths))

        # An assertion pointing at a missing object: the probe fires into nothing.
        watched = self.expectations_by_target()
        for target, items in watched.items():
            if target not in known:
                out.append("断言 %s 的 asserts 指向不存在的对象:%s"
                           % ([item["name"] for item in items], target))

        # A critical object no assertion watches — the cost of this gap is an outage
        # nobody notices for days.
        for stem in _STEMS:
            scheme = _SCHEME_OF[stem]
            for row in data[stem]:
                ref = "%s://%s" % (scheme, row["name"])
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
