"""Production composition of the managed Runtime graph (OC_GRAPH_MODE=managed).

Static stays the default. ``OC_GRAPH_MODE=managed`` serves the Runtime graph
from a durable single-owner journal at ``OC_GRAPH_STORE``:

* identities come from the reviewed seed (``oc_app/runtime/graph-seed.runtime.json``);
* governance is :class:`~oc_app.bootstrap.graph_policy.OCHostPolicy`;
* Tools execute through the captured native bridge (no business code in the graph);
* the store is seeded once by ``python -m oc_app.bootstrap.graph_admin seed``,
  never implicitly by service startup;
* each start releases the accepted head against the running build, so a code
  deploy is pinned in the release manifest without a graph transaction.

Tool binding identity in the graph is the Tool *interface* (ABI, schema,
effect); the deployed code identity is the release manifest's dependency
build. An interface change of a locked core Tool is refused at release with
``binding_unavailable`` (a core migration, i.e. a code release decision).
"""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any
from uuid import uuid4

from contexture.core.graph.errors import GraphError

from .graph_runtime import GraphRuntimeConfig, SeedManifest, bootstrap_graph

ROOT = Path(__file__).resolve().parents[2]
SEED_PATH = ROOT / "oc_app/runtime/graph-seed.runtime.json"
SEED_SCHEMA = "oc.graph-seed/1"
# Interface epoch of OC native Tool bindings (bump only with a core migration).
TOOL_INTERFACE = "oc-native-tools/1"
# Decision 4: Team Profiles are editable; work, operations and the security and
# release chain are mutable=false barriers. Every other root stays locked.
BARRIER_PATHS = ("team/ops", "team/security")
OPEN_ROOT = "team"


@dataclass(frozen=True)
class ManagedGraphSettings:
    mode: str = "static"
    store: Path | None = None
    target_id: str = "oc-service"
    instance_id: str = "oc-service"
    prepare_timeout: float = 120.0

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> ManagedGraphSettings:
        env = os.environ if env is None else env
        mode = (env.get("OC_GRAPH_MODE") or "static").strip()
        if mode not in {"static", "managed"}:
            raise ValueError("OC_GRAPH_MODE must be static or managed")
        raw = (env.get("OC_GRAPH_STORE") or "").strip()
        store = Path(raw) if raw else None
        if mode == "managed" and (store is None or not store.is_absolute()):
            raise ValueError("OC_GRAPH_MODE=managed requires an absolute OC_GRAPH_STORE")
        instance = (env.get("OC_GRAPH_INSTANCE") or "oc-service").strip()
        return cls(mode=mode, store=store, instance_id=instance)

    @property
    def config(self) -> GraphRuntimeConfig:
        return GraphRuntimeConfig(self.mode)


def load_seed_manifest(path: Path = SEED_PATH) -> SeedManifest:
    value = json.loads(path.read_text(encoding="utf-8"))
    if value.get("schema") != SEED_SCHEMA:
        raise ValueError("unsupported graph seed schema")
    return SeedManifest(value["dataset"], value["graph_id"], value["application_name"],
                        tuple((ref, identity) for ref, identity in value["node_ids"]),
                        tuple(identity for _, identity in value["publication_ids"]))


def build_identity(root: Path = ROOT) -> str:
    """Digest of the deployed OC code and dependency closure (release pin)."""
    digest = hashlib.sha256()
    files = sorted(p for p in (root / "oc_app").rglob("*.py") if "/tests/" not in p.as_posix())
    files += [root / "uv.lock", root / "oc_app/runtime/contexture.source.lock.yaml"]
    for path in files:
        if path.is_file():
            digest.update(path.relative_to(root).as_posix().encode() + b"\0")
            digest.update(hashlib.sha256(path.read_bytes()).digest())
    return "sha256:" + digest.hexdigest()


def interface_artifact() -> str:
    return "sha256:" + hashlib.sha256(TOOL_INTERFACE.encode()).hexdigest()


def seed_mutability(compiled, manifest: SeedManifest) -> dict[str, bool | str]:
    """C2 layering by stable ID: Profiles mutable, barriers closed, rest locked.

    Roots other than ``team`` are ``mutable: false`` barriers (no creation or
    moves inside). ``team`` stays locked but admits new mutable Profiles; each
    Team Profile (a Role directly under ``team``) is mutable with its Skills,
    except the operations and security Profiles, which are barriers.
    """
    from oc_app.capabilities.team.profile import Profile

    identities = dict(manifest.node_ids)
    nodes = dict(compiled.index.walk())
    policy: dict[str, bool | str] = {}
    for ref, identity in identities.items():
        if "/" not in ref:
            policy[identity] = "inherit" if ref == OPEN_ROOT else False
        elif ref in BARRIER_PATHS:
            policy[identity] = False
        elif (ref.count("/") == 1 and ref.startswith(OPEN_ROOT + "/")
                and isinstance(nodes.get(ref), Profile)):
            policy[identity] = True
    return policy


def _owner_contracts(registry):
    def contract(descriptor):
        try:
            return registry.resolve(descriptor).publication_contract
        except GraphError:
            return None
    return contract


class LateRuntime:
    """The MCP wire is built before serving starts; requests resolve at call time."""

    def __init__(self):
        self.current: Any = None

    def request(self, **kwargs):
        if self.current is None:
            raise GraphError("not_ready", "Managed graph is not serving yet")
        return self.current.request(**kwargs)


class TransportEvidence:
    """Native Tool evidence for the managed MCP wire, from live OC identity.

    Selection is routing, not permission: every node of the accepted head
    (which contains every servable generation's nodes for this store), so
    runtime-created nodes route without a restart. Admission and the OC
    domain checks still authorize each operation.
    """

    def __init__(self, policy, seed_ids: frozenset[str]):
        self.policy, self.seed_ids = policy, seed_ids
        self.graph: Any = None

    @property
    def selection(self) -> frozenset[str]:
        graph = self.graph
        if graph is None or graph.owner is None:
            return self.seed_ids
        with self.policy.deployment("routing selection"):
            nodes = graph.owner.read(graph.graph_id).definition.nodes
        return self.seed_ids | frozenset(nodes)

    def current(self):
        from contexture.core.principal import current_principal

        from .graph_native import NativeTransportEvidence
        return NativeTransportEvidence(self.policy.current(), current_principal(), self.selection)


class ManagedOCGraph:
    """Owner, releases and runtime for one OC process (serving lifespan only)."""

    def __init__(self, compiled, settings: ManagedGraphSettings, policy, *, team_catalog=None,
                 manifest: SeedManifest | None = None, build: str | None = None, locale: str = "zh-CN"):
        from contexture.core.graph.bindings import AppDependencyContract

        from .graph_native import NativeGraphProvider, capture_native_bindings
        if settings.mode != "managed" or settings.store is None:
            raise ValueError("ManagedOCGraph requires managed settings with a store")
        self.compiled, self.settings, self.policy = compiled, settings, policy
        self.manifest = manifest or load_seed_manifest()
        self.manifest.validate(compiled, "runtime")
        self.build = build or build_identity()
        ids = frozenset(identity for _, identity in self.manifest.node_ids)
        self.evidence = TransportEvidence(policy, ids)
        self.evidence.graph = self
        self.bridge = capture_native_bindings(
            compiled, self.manifest, artifact_digest=interface_artifact(),
            dependency=AppDependencyContract("oc-app", self.build), evidence=self.evidence,
            compiler_build="oc-app:" + self.build, locale=locale, team_catalog=team_catalog)
        self.provider = NativeGraphProvider(graph_id=self.manifest.graph_id, bridge=self.bridge)
        self.runtime = LateRuntime()
        self.owner: Any = None
        self.releases: Any = None
        self.journal: Any = None
        self.team_authoring: Any = None

    @property
    def graph_id(self) -> str:
        return self.manifest.graph_id

    # -- seed -------------------------------------------------------------

    def seed_definition(self):
        """Lower the reviewed static Runtime into the seed definition (no I/O)."""
        from .runtime_instruction_reviews import reviewed_contracts

        contracts = reviewed_contracts(self.compiled, self.manifest, self.bridge.contracts)
        contracts = replace(contracts, mutability=seed_mutability(self.compiled, self.manifest))
        result = bootstrap_graph(self.compiled, dataset="runtime", config=GraphRuntimeConfig("shadow"),
                                 manifest=self.manifest, contracts=contracts)
        return result.plan.definition

    def _open_owner(self):
        from contexture.application.managed import GraphOwner
        from contexture.application.managed_releases import PROJECTION_NAME, release_projection
        from contexture.server.managed_journal import FileJournal

        from .graph_policy import utc_now
        assert self.settings.store is not None
        self.journal = FileJournal.open(self.settings.store, durability="strict")
        try:
            self.owner = GraphOwner(self.journal, identities=self.policy, admission=self.policy,
                authority_fence=self.policy, approvals=self.policy, clock=utc_now,
                publication_contracts=_owner_contracts(self.bridge.contracts.registry),
                projections={PROJECTION_NAME: release_projection()}, history_window=256)
        except BaseException:
            self.journal.close()
            raise

    def _close_owner(self):
        if self.owner is not None:
            try:
                if self.owner.records_since_snapshot and not self.owner.writes_stopped:
                    self.owner.checkpoint()
            except GraphError:
                pass  # snapshots only accelerate startup
            self.owner.close()
        if self.journal is not None:
            self.journal.close()
        self.owner = self.journal = None

    @asynccontextmanager
    async def administration(self) -> AsyncIterator[ManagedOCGraph]:
        """Owner without serving (offline admin: seed, status, history)."""
        self._open_owner()
        try:
            yield self
        finally:
            self._close_owner()

    def initialized(self) -> bool:
        with self.policy.deployment("read seed state"):
            try:
                self.owner.read(self.graph_id)
            except GraphError as error:
                if error.code in ("graph_not_found", "reference_not_found", "history_unavailable"):
                    return False
                raise
        return True

    def seed(self, *, reason: str = "seed reviewed OC Runtime graph"):
        """Approved administrative seed; refuses to overwrite an existing graph."""
        from .graph_policy import later, utc_now
        from .graph_runtime import seed_graph_once
        definition = self.seed_definition()
        envelope = {"schema": "contexture.bootstrap/v1", "graph_id": definition.graph_id,
                    "expected_revision": "0", "seed": {"inline": definition.as_json()},
                    "approval_ref": "oc.deployment.seed", "idempotency_key": "oc-seed-" + self.graph_id,
                    "reason": reason, "correlation_id": "oc-seed"}
        with self.policy.deployment(reason):
            return seed_graph_once(self.owner, self.manifest, envelope, expires_at=later(utc_now(), 300))

    # -- serving ----------------------------------------------------------

    @asynccontextmanager
    async def serving(self) -> AsyncIterator[ManagedOCGraph]:
        from contexture.application.managed_release_manager import ReleaseManager
        from contexture.application.managed_runtime import ManagedRuntime

        from .graph_policy import RequestAuthority
        self._open_owner()
        try:
            if not self.initialized():
                raise GraphError("graph_not_found",
                                 "Managed graph store is not seeded; run `python -m oc_app.bootstrap.graph_admin seed`")
            async with self.bridge.channels.lifespan():
                # The release worker acts as the deployment (it inherits this
                # scope); request handling never does.
                with self.policy.deployment("start release worker"):
                    self.releases = ReleaseManager(self.owner, graph_id=self.graph_id,
                        target_id=self.settings.target_id, instance_id=self.settings.instance_id,
                        boot_id=str(uuid4()), provider=self.provider,
                        prepare_timeout=self.settings.prepare_timeout)
                try:
                    runtime = ManagedRuntime(self.releases.serving, contexts=self.policy,
                                             authority=RequestAuthority(self.policy),
                                             adapters=self.bridge.execution)
                    await self.publish_head(reason="serve deployed build")
                    self.runtime.current = runtime
                    team = self._attach_team_authoring()
                    try:
                        yield self
                    finally:
                        self.runtime.current = None
                        if team is not None and team.managed_authoring is self.team_authoring:
                            team.managed_authoring = None
                        self.team_authoring = None
                finally:
                    await self.releases.shutdown()
                    self.releases = None
        finally:
            self._close_owner()

    def _attach_team_authoring(self):
        """B2: typed Team drafts become governed graph changes while serving."""
        from contexture.application.managed_releases import ReleaseIntentCoordinator

        from .graph_team_drafts import ManagedTeamDrafts
        services = getattr(getattr(self.compiled.index, "channels", None), "services", None)
        team = getattr(services, "team_api", None)
        if team is None or getattr(team, "expertcompose", None) is not None:
            return None  # ExpertCompose deployments keep their single writer
        if team.managed_authoring is not None:
            raise ValueError("Team managed Graph permits only one authoring authority")
        self.team_authoring = ManagedTeamDrafts(
            self, ReleaseIntentCoordinator(self.owner, manifests=self.provider))
        team.managed_authoring = self.team_authoring
        return team

    def http_contexts(self):
        """Trusted HTTP identity resolver over this graph's OCHostPolicy."""
        from .graph_http import TrustedHttpContexts
        from .graph_native import NativeTransportEvidence

        def resolve(principal):
            from contexture.core.principal import bound
            with bound(principal):
                context = self.policy.principal_context(principal)
            return NativeTransportEvidence(context, principal, self.evidence.selection)
        return TrustedHttpContexts(resolve)

    def head(self):
        with self.policy.deployment("read head"):
            return self.owner.read(self.graph_id)

    async def publish_head(self, *, reason: str, timeout: float | None = None, context=None):
        """Release the accepted head against this build and wait until it serves.

        Without ``context`` this runs as the deployment (the build is the
        reviewed authority); with a human context the caller supplies an
        approval reference through ``approval_ref``.
        """
        with self.policy.deployment(reason):
            snapshot = self.owner.read(self.graph_id)
            plan = self.provider.compile(snapshot)
            status = self.releases.status()
            request = {"schema": "contexture.release-request/v1", "graph_id": self.graph_id,
                       "target_id": self.settings.target_id, "revision": snapshot.revision,
                       "definition_digest": snapshot.definition_digest,
                       "manifest_digest": plan.manifest.manifest_digest,
                       "expected_desired_epoch": status.desired_epoch or "0",
                       "idempotency_key": "oc-release-" + uuid4().hex, "policy": "exact",
                       "reason": reason, "approval_ref": "oc.deployment.release"}
            receipt = self.releases.request(request)
            result = await self.releases.wait(receipt, timeout=timeout or self.settings.prepare_timeout)
            if result.status != "observed":
                raise GraphError(self.releases.status().last_error or "not_ready",
                                 "Managed release did not become active: " + str(result.status))
        return result

    def status(self):
        """Release state of this instance (C5: desired / preparing / active / failed)."""
        with self.policy.deployment("read release status"):
            return self.releases.status()

    # -- MCP surface ------------------------------------------------------

    def build_mcp_surface(self, options, *, locale=None):
        from contexture.server.managed import ManagedMCPServer

        from oc_app.hosts.service.mcp import McpSurface

        server = ManagedMCPServer(self.runtime, name=self.compiled.name,  # type: ignore[arg-type]
                                  lifespan=lambda _server: self.serving())
        wire = server.build(auth=options.auth)
        transport = options.transport_kwargs()
        transport.pop("port", None)
        return McpSurface(server=server, application=wire.streamable_http_app(**transport),
                          transport=transport)


def managed_graph_factory(settings: ManagedGraphSettings, *, locale: str = "zh-CN",
                          team_catalog=None):
    """``build_service_host(managed_graph_factory=...)`` hook for managed mode."""
    def factory(compiled):
        from .graph_policy import OCHostPolicy
        services = compiled.index.channels.services
        policy = OCHostPolicy(services.caller)
        return ManagedOCGraph(compiled, settings, policy, locale=locale, team_catalog=team_catalog)
    return factory


__all__ = ["LateRuntime", "ManagedGraphSettings", "ManagedOCGraph", "build_identity",
           "load_seed_manifest", "managed_graph_factory", "seed_mutability"]
