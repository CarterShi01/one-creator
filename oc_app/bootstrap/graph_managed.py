"""Production composition of the managed Runtime graph (the only Team authority).

The OC service always serves the Runtime graph from a durable single-owner
journal (``OC_GRAPH_STORE``, default: the Storage Catalog's oc.runtime-graph):

* identities come from the reviewed seed (``oc_app/runtime/graph-seed.runtime.json``);
* governance is :class:`~oc_app.bootstrap.graph_policy.OCHostPolicy`;
* Tools execute through the captured native bridge (no business code in the graph);
* an empty store is seeded once from the reviewed seed of the running build
  (first start, or offline by ``python -m oc_app.hosts.cli.graph_admin seed``);
  an existing graph is never re-seeded or overwritten;
* each start releases the accepted head against the running build, so a code
  deploy is pinned in the release manifest without a graph transaction.

Tool binding identity in the graph is the Tool *interface* (ABI, schema,
effect); the deployed code identity is the release manifest's dependency
build. An interface change of a locked core Tool is refused at release with
``binding_unavailable`` (a core migration, i.e. a code release decision).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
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
_LOG = logging.getLogger("oc.graph.managed")
SEED_PATH = ROOT / "oc_app/runtime/graph-seed.runtime.json"
SEED_SCHEMA = "oc.graph-seed/1"
# Interface epoch of OC native Tool bindings (bump only with a core migration).
TOOL_INTERFACE = "oc-native-tools/1"
# Decision 4: Team Profiles are editable; work, operations and the security and
# release chain are mutable=false barriers. Every other root stays locked.
BARRIER_PATHS = ("team/security",)
OPEN_ROOT = "team"


def bound_to_retired(seed, head, current_ids) -> list[dict[str, str]]:
    """Head nodes outside the seed whose binding is the binding of a retired seeded Tool."""
    from .graph_team_drafts import _paths

    retired = {node.binding.binding_id: identity for identity, node in seed.nodes.items()
               if identity not in current_ids and node.kind == "tool"
               and getattr(node, "binding", None) is not None}
    if not retired:
        return []
    refs = {identity: ref for ref, identity in _paths(head).items()}
    seed_refs = {identity: ref for ref, identity in _paths(seed).items()}
    found = []
    for identity, node in head.nodes.items():
        binding = getattr(node, "binding", None)
        if identity in seed.nodes or node.kind != "tool" or binding is None:
            continue
        if binding.binding_id in retired:
            source = retired[binding.binding_id]
            found.append({"node_id": identity, "ref": refs.get(identity, ""),
                          "binding_id": binding.binding_id,
                          "retired_node_id": source, "retired_ref": seed_refs.get(source, "")})
    return sorted(found, key=lambda item: (item["ref"], item["node_id"]))


_MEMBER_LISTS = ("children", "skills", "tools")
_MEMBER_SINGLES = ("pre_process", "post_process")


def keep_edited_retirements(base: Mapping[str, Any], ours: Mapping[str, Any], theirs: Mapping[str, Any]
                            ) -> tuple[dict[str, Any], list[str]]:
    """Approved edits win over a core retirement (module consolidation §4.3).

    ``base`` is the old seed, ``ours`` the new build's seed and ``theirs`` the
    old head (definition wires). A seeded node the new build no longer ships
    but the old head changed (an approved update, a Skill or Tool added under
    it, an edited descendant) would be a delete/modify conflict and stall the
    whole upgrade. Instead it is kept as the owner's own node: it, the old
    seed's subtree under it and any retired ancestors it needs to stay attached
    are put back into ``ours`` exactly as the old seed had them, so the
    three-way merge applies the owner's edits on top. A reference from a kept
    node to a node that still retires becomes plain text. Unedited retirements
    still go. Returns the rewritten ``ours`` and the kept ids.
    """
    from contexture.core.graph.canonical import canonical_json

    old = {node["node_id"]: node for node in base["nodes"]}
    head = {node["node_id"]: node for node in theirs["nodes"]}
    present = {node["node_id"] for node in ours["nodes"]}
    retired = set(old) - present

    def members(node) -> list[str]:
        slots = node.get("members") or {}
        return [*(item for slot in _MEMBER_LISTS for item in slots.get(slot, [])),
                *(slots[slot] for slot in _MEMBER_SINGLES if slots.get(slot))]

    parent = {child: identity for identity, node in old.items() for child in members(node)}
    edited = sorted(identity for identity in retired & set(head)
                    if canonical_json(old[identity]) != canonical_json(head[identity]))
    kept: set[str] = set()
    for identity in edited:
        pending = [identity]
        while pending:  # the edited node and the seeded subtree under it
            current = pending.pop()
            if current in retired and current not in kept:
                kept.add(current)
                pending.extend(members(old[current]))
        ancestor = parent.get(identity)
        while ancestor in retired and ancestor not in kept:  # keep it attached
            kept.add(ancestor)
            ancestor = parent.get(ancestor)
    if not kept:
        return dict(ours), []
    survivors = present | kept
    rewritten = json.loads(json.dumps(ours))

    def detached(node: dict) -> dict:
        node = json.loads(json.dumps(node))
        node["uses"] = [ref for ref in node.get("uses", []) if ref in survivors]
        template = node.get("instruction_template")
        if template:
            parts: list[dict] = []
            for part in template["parts"]:
                if part.get("kind") == "NodeRef" and part["target_id"] not in survivors:
                    target = old.get(part["target_id"], {})
                    part = {"kind": "Text", "text": part.get("label") or target.get("name", "")}
                if part.get("kind") == "Text" and parts and parts[-1].get("kind") == "Text":
                    parts[-1] = {"kind": "Text", "text": parts[-1]["text"] + part["text"]}
                else:
                    parts.append(part)
            template["parts"] = parts
        slots = node.get("members")
        if slots:
            for slot in _MEMBER_LISTS:
                if slot in slots:
                    slots[slot] = [item for item in slots[slot] if item in survivors]
            for slot in _MEMBER_SINGLES:
                if slots.get(slot) and slots[slot] not in survivors:
                    del slots[slot]
        return node

    rewritten["nodes"].extend(detached(old[identity]) for identity in sorted(kept))
    by_id = {node["node_id"]: node for node in rewritten["nodes"]}
    for identity in sorted(kept):
        owner = parent.get(identity)
        if owner is None or owner in kept:
            continue  # a kept parent already lists it
        slot = next(name for name in (*_MEMBER_LISTS, *_MEMBER_SINGLES)
                    if identity == (old[owner].get("members") or {}).get(name)
                    or identity in ((old[owner].get("members") or {}).get(name) or []))
        slots = by_id[owner].setdefault("members", {})
        if slot in _MEMBER_SINGLES:
            slots[slot] = identity
            continue
        siblings = old[owner]["members"][slot]
        current = slots.setdefault(slot, [])
        before = [sibling for sibling in siblings[:siblings.index(identity)] if sibling in current]
        current.insert(current.index(before[-1]) + 1 if before else 0, identity)
    old_entries = {catalog["locale"]: {entry["node_id"]: entry for entry in catalog["entries"]}
                   for catalog in (base.get("presentations") or {}).get("catalogs", [])}
    for catalog in (rewritten.get("presentations") or {}).get("catalogs", []):
        catalog["entries"].extend(old_entries.get(catalog["locale"], {})[identity]
                                  for identity in sorted(kept)
                                  if identity in old_entries.get(catalog["locale"], {}))
    return rewritten, sorted(kept)


@dataclass(frozen=True)
class ManagedGraphSettings:
    mode: str = "managed"
    store: Path | None = None
    target_id: str = "oc-service"
    instance_id: str = "oc-service"
    prepare_timeout: float = 120.0

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> ManagedGraphSettings:
        env = os.environ if env is None else env
        mode = (env.get("OC_GRAPH_MODE") or "managed").strip()
        if mode != "managed":
            raise ValueError("The static Team mode was removed: the managed graph is the only Team authority")
        raw = (env.get("OC_GRAPH_STORE") or "").strip()
        store = Path(raw) if raw else None
        if mode == "managed" and store is None:
            store = cataloged_store()
        if mode == "managed" and (store is None or not store.is_absolute()):
            raise ValueError("OC_GRAPH_MODE=managed requires OC_GRAPH_STORE or a configured storage root")
        instance = (env.get("OC_GRAPH_INSTANCE") or "oc-service").strip()
        return cls(mode=mode, store=store, instance_id=instance)

    @property
    def config(self) -> GraphRuntimeConfig:
        return GraphRuntimeConfig(self.mode)


def cataloged_store() -> Path | None:
    """C8: the Storage Catalog's ``oc.runtime-graph`` location, if a root is configured."""
    from storage.api import StorageCatalog
    from storage.model import StorageError
    catalog = StorageCatalog()
    try:
        catalog.pin_root()
    except StorageError:
        return None
    return catalog.location("oc.runtime-graph").path


def load_seed_manifest(path: Path = SEED_PATH) -> SeedManifest:
    value = json.loads(path.read_text(encoding="utf-8"))
    if value.get("schema") != SEED_SCHEMA:
        raise ValueError("unsupported graph seed schema")
    return SeedManifest(value["dataset"], value["graph_id"], value["application_name"],
                        tuple((ref, identity) for ref, identity in value["node_ids"]),
                        tuple(identity for _, identity in value["publication_ids"]))


def build_identity(root: Path = ROOT) -> str:
    """Digest of the deployed OC code and dependency closure (release pin)."""
    # An installed product has no Python sources; its protection receipt
    # records the digest of every source it was built from.
    receipt = root / "product-protection.json"
    if receipt.is_file():
        return "sha256:" + hashlib.sha256(receipt.read_bytes()).hexdigest()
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


class ManagedReconciliationVersions:
    """B9: Reconciliation / ``/adopt`` Owner writes carry an exact graph pin.

    ``capture`` pins the accepted head (graph, revision, definition, serving
    manifest) together with this build and the seed identity; ``hold`` refuses
    a stale pin (``reconciliation_target_version_stale``) and serializes the
    Owner writes and final coverage against other holders in this process.
    """

    def __init__(self, graph):
        import asyncio
        self.graph = graph
        self._lock = asyncio.Lock()
        self.identity_digest = "sha256:" + hashlib.sha256(json.dumps(
            [list(pair) for pair in graph.manifest.node_ids], separators=(",", ":")).encode()).hexdigest()

    def capture(self, target):
        from oc_app.modules.agent.application.versions import GraphPin, ReconciliationTargetVersion
        head = self.graph.head()
        return ReconciliationTargetVersion(
            source_digest=self.graph.build, identity_digest=self.identity_digest,
            graph_pins=(GraphPin(graph_id=self.graph.graph_id, revision=head.revision,
                                 definition_digest=head.definition_digest),))

    @asynccontextmanager
    async def hold(self, target, expected):
        async with self._lock:
            if self.capture(target) != expected:
                raise ValueError("reconciliation_target_version_stale")
            yield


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
        from contexture.core.principal import current_principal

        from .graph_selection import principal_ceiling
        with self.policy.deployment("routing selection"):
            definition = graph.owner.read(graph.graph_id).definition
        selection = self.seed_ids | frozenset(definition.nodes)
        ceiling = principal_ceiling(definition, current_principal())
        return selection if ceiling is None else selection & ceiling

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
        self.locale = locale
        self._wire: Any = None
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
        self.reconciliation_versions: Any = None
        self._serving_loop: Any = None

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

    # -- C3 environment promotion (own instances: personal / dev / prod) ---

    def export_bundle(self) -> dict:
        """Whole-graph bundle of the accepted head (business-neutral, digested)."""
        with self.policy.deployment("export graph bundle"):
            return self.owner.export_bundle(self.graph_id).as_json()

    def promote(self, bundle: Mapping[str, Any], *, base_revision: str = "1",
                resolutions: Mapping[str, Any] | None = None) -> dict:
        """Three-way merge another instance's bundle into this store's head.

        Instances share the reviewed seed, so revision 1 is the default common
        base. A clean merge is committed as one reconcile transaction (locks,
        barriers and admission still apply); conflicts are reported, never
        auto-resolved. Run offline by the operator who owns both stores.
        """
        from contexture.core.graph.bundles import GraphBundle

        from .graph_policy import later, utc_now
        theirs = GraphBundle.from_json(bundle)
        key = "oc.promote." + str(theirs.value.get("bundle_digest", ""))[7:39]
        with self.policy.deployment("promote graph bundle"):
            base = self.owner.read(self.graph_id, base_revision)
            if base.definition.graph_id != theirs.definition().graph_id:
                raise GraphError("schema_invalid", "Bundle belongs to another graph")
            result, envelope = self.owner.merge_envelope(
                self.graph_id, theirs.definition(), base_revision=base_revision,
                resolutions=resolutions, idempotency_key=key,
                reason=f"promote bundle {key} onto base revision {base_revision}", correlation_id=key)
            if envelope is None:
                return {"ok": False, "merged": False,
                        "conflicts": [conflict.as_json() for conflict in result.conflicts]}
            if self.owner.read(self.graph_id).definition_digest == result.candidate.digest():
                return {"ok": True, "merged": False, "noop": True}
            envelope = {**envelope, "approval_ref": "oc.deployment.promote"}
            preview = self.owner.preview(envelope, expires_at=later(utc_now(), 300))
            committed = self.owner.commit(preview, approval_ref="oc.deployment.promote")
            return {"ok": True, "merged": True, "revision": committed.get("revision"),
                    "protected_dependents": list(preview.prepared.protection.protected_dependents)}

    # -- core migration (locked core changed in a new build) --------------

    def missing_core_ids(self) -> list[str]:
        """Core nodes shipped by this build that the accepted head does not hold.

        Compilation can only validate nodes that are present in the accepted
        definition.  Consequently an additive core change used to look
        compatible even though the running graph was still the previous
        build's graph.  Treat additions exactly like retirements: they require
        the existing atomic core-migration path before the graph may serve.
        """
        with self.policy.deployment("check added core"):
            head = self.owner.read(self.graph_id).definition
        current = {identity for _, identity in self.manifest.node_ids}
        return sorted(current - set(head.nodes))

    def retired_core_ids(self) -> list[str]:
        """Seeded nodes this build no longer ships that the accepted head still holds.

        Removing a Role or Skill breaks no Tool binding, so compiling the head
        cannot notice it; without this the retired nodes would be served forever.
        """
        with self.policy.deployment("check retired core"):
            seed = self.owner.read(self.graph_id, "1").definition
            head = self.owner.read(self.graph_id).definition
        current = {identity for _, identity in self.manifest.node_ids}
        return sorted((set(seed.nodes) & set(head.nodes)) - current)

    def bound_to_retired(self) -> list[dict[str, str]]:
        """User Tools whose binding was copied from a seeded Tool this build no longer ships.

        A core upgrade would carry such a Tool over with a binding nothing
        registers any more, so every call would fail. The upgrade is refused
        and the operator removes the listed Tools first.
        """
        with self.policy.deployment("check bindings to retired core"):
            seed = self.owner.read(self.graph_id, "1").definition
            head = self.owner.read(self.graph_id).definition
        return bound_to_retired(seed, head, {identity for _, identity in self.manifest.node_ids})

    def migration_bundle(self) -> dict:
        """Old store side: its reviewed seed and accepted head (definitions only)."""
        with self.policy.deployment("export core migration"):
            seed = self.owner.read(self.graph_id, "1").definition
            head = self.owner.read(self.graph_id)
        return {"schema": "oc.graph-migration/1", "graph_id": self.graph_id,
                "head_revision": head.revision, "seed": seed.as_json(),
                "head": head.definition.as_json()}

    def migrate_from(self, bundle: Mapping[str, Any], *,
                     resolutions: Mapping[str, Any] | None = None) -> dict:
        """New store side: carry the old store's runtime edits onto the new core.

        Locked core nodes cannot change through transactions, so a build that
        changes them is deployed into a fresh store seeded from the new build;
        this three-way merge (old seed -> new seed, old seed -> old head)
        re-applies the governed Team edits. A retired seeded node the owner had
        edited is kept as their own node (``keep_edited_retirements``). Other
        conflicts are reported, nothing is committed until they are resolved
        explicitly.
        """
        from contexture.core.graph.merge import merge
        from contexture.core.graph.model import GraphDefinition

        from .graph_policy import later, utc_now
        if bundle.get("schema") != "oc.graph-migration/1" or bundle.get("graph_id") != self.graph_id:
            raise ValueError("an oc.graph-migration/1 bundle of this graph is required")
        theirs = GraphDefinition.from_json(bundle["head"], verify_contracts=False)
        with self.policy.deployment("core migration"):
            head = self.owner.read(self.graph_id)
            if head.revision != "1":
                raise GraphError("revision_conflict", "Core migration targets a freshly seeded store")
            base = GraphDefinition.from_json(bundle["seed"], verify_contracts=False)
            ours, kept = keep_edited_retirements(bundle["seed"], head.definition.as_json(), bundle["head"])
            ours = GraphDefinition.from_json(ours, verify_contracts=False) if kept else head.definition
            result = merge(base, ours, theirs, resolutions=resolutions)
            if result.candidate is None:
                return {"ok": False, "migrated": False,
                        "conflicts": [conflict.as_json() for conflict in result.conflicts]}
            if result.candidate.digest() == head.definition_digest:
                return {"ok": True, "migrated": False, "noop": True}
            old, new = set(head.definition.nodes), set(result.candidate.nodes)
            key = "oc.migrate." + result.candidate.digest()[7:39]
            envelope = {"schema": "contexture.transaction/v1", "graph_id": self.graph_id,
                        "base_revision": head.revision, "idempotency_key": key,
                        "reason": "core migration from revision " + str(bundle.get("head_revision")),
                        "correlation_id": key, "approval_ref": "oc.deployment.migrate",
                        "commands": [{"op": "reconcile", "scope_ids": sorted(old | new),
                                      "id_mapping": {"retained_ids": sorted(old & new),
                                                     "new_ids": sorted(new - old),
                                                     "deleted_ids": sorted(old - new)},
                                      "payload": {"inline": result.candidate.as_json()}}]}
            preview = self.owner.preview(envelope, expires_at=later(utc_now(), 300))
            committed = self.owner.commit(preview, approval_ref="oc.deployment.migrate")
        return {"ok": True, "migrated": True, "revision": committed.get("revision"),
                "kept_retired": kept}

    # -- serving ----------------------------------------------------------

    @asynccontextmanager
    async def serving(self) -> AsyncIterator[ManagedOCGraph]:
        from contexture.application.managed_release_manager import ReleaseManager
        from contexture.application.managed_runtime import ManagedRuntime

        from .graph_policy import RequestAuthority
        self._open_owner()
        self._serving_loop = asyncio.get_running_loop()
        try:
            if not self.initialized():
                # First start of an empty store: seed the reviewed Runtime graph of
                # this build (deterministic; an existing graph is never overwritten).
                _LOG.warning("seeding empty managed graph store", extra={"graph_id": self.graph_id})
                self.seed(reason="first start: seed the reviewed Runtime graph")
            missing = self.missing_core_ids()
            if missing:
                raise GraphError(
                    "core_nodes_added",
                    "Managed core migration is required before serving this build",
                )
            async with self.bridge.channels.lifespan():
                # The release worker acts as the deployment (it inherits this
                # scope); request handling never does.
                with self.policy.deployment("start release worker"):
                    self.releases = ReleaseManager(self.owner, graph_id=self.graph_id,
                        target_id=self.settings.target_id, instance_id=self.settings.instance_id,
                        boot_id=str(uuid4()), provider=self.provider,
                        prepare_timeout=self.settings.prepare_timeout)
                try:
                    from oc_app.platform.usage import usage_telemetry
                    runtime = ManagedRuntime(self.releases.serving, contexts=self.policy,
                                             authority=RequestAuthority(self.policy),
                                             adapters=self.bridge.execution,
                                             usage=usage_telemetry())
                    await self.publish_head(reason="serve deployed build")
                    self.runtime.current = runtime
                    team = self._attach_team_authoring()
                    reconciliation = self._attach_reconciliation_versions()
                    try:
                        yield self
                    finally:
                        self.runtime.current = None
                        if (reconciliation is not None
                                and reconciliation.target_versions is self.reconciliation_versions):
                            reconciliation.target_versions = None
                        self.reconciliation_versions = None
                        if team is not None and team.managed_authoring is self.team_authoring:
                            team.managed_authoring = None
                        self.team_authoring = None
                finally:
                    await self.releases.shutdown()
                    self.releases = None
        finally:
            self._serving_loop = None
            self._close_owner()

    def retry_desired_release(self, *, reason: str):
        """Schedule durable desired work on the Release Manager's owner loop.

        Team domain operations deliberately run in the accepted-catalog worker
        thread.  ReleaseManager is loop-affine, so the synchronous authority
        path must bridge back to that loop and wait for scheduling to finish.
        """
        from concurrent.futures import Future, TimeoutError as FutureTimeout

        loop, releases = self._serving_loop, self.releases
        if loop is None or releases is None or loop.is_closed():
            raise GraphError("not_ready", "Managed release loop is not serving")

        def retry():
            with self.policy.deployment(reason):
                return releases.retry_desired()

        try:
            current = asyncio.get_running_loop()
        except RuntimeError:
            current = None
        if current is loop:
            return retry()
        result: Future = Future()

        def scheduled() -> None:
            try:
                result.set_result(retry())
            except BaseException as error:
                result.set_exception(error)

        loop.call_soon_threadsafe(scheduled)
        try:
            return result.result(timeout=self.settings.prepare_timeout)
        except FutureTimeout as error:
            raise GraphError("resource_busy", "Timed out scheduling desired release") from error

    def _attach_team_authoring(self):
        """B2: typed Team drafts become governed graph changes while serving."""
        from contexture.application.managed_releases import ReleaseIntentCoordinator

        from .graph_team_drafts import ManagedTeamDrafts
        services = getattr(getattr(self.compiled.index, "channels", None), "services", None)
        team = getattr(services, "team_api", None)
        if team is None:
            return None
        if team.managed_authoring is not None:
            raise ValueError("Team managed Graph permits only one authoring authority")
        self.team_authoring = ManagedTeamDrafts(
            self, ReleaseIntentCoordinator(self.owner, manifests=self.provider),
            impact_reader=getattr(services, "team_role_impacts", None))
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

    def _attach_reconciliation_versions(self):
        services = getattr(getattr(self.compiled.index, "channels", None), "services", None)
        reconciliation = getattr(services, "reconciliation_api", None)
        if reconciliation is None:
            return None
        if reconciliation.target_versions is not None:
            raise ValueError("Reconciliation permits one trusted target-version source")
        self.reconciliation_versions = ManagedReconciliationVersions(self)
        reconciliation.target_versions = self.reconciliation_versions
        return reconciliation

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
        services = getattr(getattr(self.compiled.index, "channels", None), "services", None)
        if services is not None:
            from oc_app.platform.change_emission import emit_change
            emit_change(getattr(services, "resource_changes", None), "team", "team://accepted", scope={
                "read_path": "/v1/team/tree", "aggregate": True,
            })
        return result

    def status(self):
        """Release state of this instance (C5: desired / preparing / active / failed)."""
        with self.policy.deployment("read release status"):
            return self.releases.status()

    def status_view(self) -> dict:
        """C5: committed / desired / preparing / active / failed, for humans."""
        if self.owner is None or self.releases is None:
            return {"mode": "managed", "graph_id": self.graph_id, "state": "not_serving"}
        head = self.head()
        status = self.status()
        if status.running_epoch is not None or status.pending_epoch is not None:
            state = "preparing"
        elif (status.last_attempt is not None and status.last_attempt[1] not in
              ("local_observed", "serving_unobserved")):
            state = "failed"
        elif status.desired_epoch is not None and status.desired_epoch != status.serving_epoch:
            state = "desired"
        else:
            state = "active" if status.readiness == "ready" else status.readiness
        return {"mode": "managed", "graph_id": self.graph_id, "state": state,
                "committed_revision": head.revision, "definition_digest": head.definition_digest,
                "desired_epoch": status.desired_epoch, "serving_epoch": status.serving_epoch,
                "running_epoch": status.running_epoch, "pending_epoch": status.pending_epoch,
                "generation_id": status.generation_id, "readiness": status.readiness,
                "last_attempt": list(status.last_attempt) if status.last_attempt else None,
                "last_error": status.last_error, "build": self.build}

    # -- C4 Project navigation (disclosure-only, read-only for Agents) -----

    NAVIGATION_GRAPH = "oc.project.navigation"

    def _project_api(self):
        services = getattr(getattr(self.compiled.index, "channels", None), "services", None)
        project = getattr(services, "project_api", None)
        if project is None:
            raise GraphError("not_ready", "Project API unavailable")
        return project

    def refresh_project_navigation(self, *, context) -> dict:
        """Founder: (re)project authorized Project navigation into its own graph.

        The first refresh bootstraps the disclosure-only graph; later ones are
        ordinary reconcile transactions through the existing producer, approved
        by this one Founder decision. Content stays at its Resource owner.
        """
        from .graph_policy import later, utc_now
        from .project_navigation import ProjectNavigationProducer, navigation_definition
        if "graph.approve" not in context.host_permissions:
            raise GraphError("permission_denied", "Only a Founder or tenant admin refreshes Project navigation")
        project = self._project_api()
        exists = True
        with self.policy.deployment("read Project navigation"):
            try:
                self.owner.read(self.NAVIGATION_GRAPH)
            except GraphError as error:
                if error.code not in ("graph_not_found", "reference_not_found", "history_unavailable"):
                    raise
                exists = False
        if not exists:
            definition = navigation_definition(project.navigation_snapshot(), self.NAVIGATION_GRAPH)
            envelope = {"schema": "contexture.bootstrap/v1", "graph_id": self.NAVIGATION_GRAPH,
                        "expected_revision": "0", "seed": {"inline": definition.as_json()},
                        "approval_ref": "oc.deployment.navigation", "idempotency_key": "oc-navigation-seed",
                        "reason": "seed authorized Project navigation", "correlation_id": "oc-navigation-seed"}
            with self.policy.deployment("seed Project navigation"):
                preview = self.owner.preview_bootstrap(envelope, expires_at=later(utc_now(), 300))
                self.owner.commit_bootstrap(preview)
            return {"ok": True, "graph_id": self.NAVIGATION_GRAPH, "seeded": True}

        class Sources:
            def current(inner):
                return self.policy.current()

            def hold(inner, held):
                from contextlib import nullcontext
                if held != self.policy.current():
                    raise GraphError("approval_stale", "Project navigation identity changed")
                return nullcontext()
        producer = ProjectNavigationProducer(owner=self.owner, graph_id=self.NAVIGATION_GRAPH,
                                             project_api=project, sources=Sources())
        key = "oc-navigation-" + uuid4().hex
        review = producer.review(idempotency_key=key, correlation_id=key, expires_at=later(utc_now(), 300))
        approval = self.policy.approve(self._subject_digest(review), context=context)
        committed = producer.commit(review, approval_ref=approval)
        return {"ok": True, "graph_id": self.NAVIGATION_GRAPH, "seeded": False,
                "revision": committed.get("revision")}

    @staticmethod
    def _subject_digest(review) -> str:
        from contexture.core.graph.canonical import canonical_digest
        return canonical_digest(review["native"]["approval_subject"], "contexture.preview/v1")

    def project_navigation_view(self) -> dict:
        """Any authorized caller (Agents included): navigation filtered to THEIR Projects."""
        from .project_navigation import EXTENSION
        visible = {row["slug"] for row in self._project_api().list_projects()["projects"]}
        state = self.owner.read(self.NAVIGATION_GRAPH)
        projects = []
        for node in state.definition.nodes.values():
            meta = dict(node.extensions.get(EXTENSION, {}))
            if meta.get("kind") != "project" or meta.get("slug") not in visible:
                continue
            parent = meta.get("parent")
            projects.append({"slug": meta["slug"], "title": meta.get("title"),
                             "description": meta.get("description"), "types": meta.get("types"),
                             "tags": meta.get("tags"), "status": meta.get("status"),
                             "parent": parent if parent in visible else None,
                             "resources": meta.get("resources", [])})
        return {"graph_id": self.NAVIGATION_GRAPH, "revision": state.revision,
                "projects": sorted(projects, key=lambda row: row["slug"])}

    # -- C1 history / diff / revert ---------------------------------------

    def history_view(self, *, limit: int = 50) -> dict:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be 1..500")
        history = self.owner.history(self.graph_id)
        rows = []
        for record in reversed(history.records[-limit:]):
            event = dict(record.event or {})
            rows.append({"revision": record.state.revision, "journal_seq": record.journal_seq,
                         "type": event.get("type", "Bootstrap"), "reason": event.get("reason"),
                         "definition_digest": record.state.definition_digest})
        return {"graph_id": self.graph_id, "head": history.head.revision, "revisions": rows}

    def node_history_view(self, node_id: str) -> dict:
        history = self.owner.history(self.graph_id)
        return {"graph_id": self.graph_id, "node_id": node_id,
                "revisions": [record.state.revision for record in history.for_node(node_id)]}

    async def revert(self, body: Mapping[str, Any], *, context) -> dict:
        """Revert the graph (or ``node_ids``) to ``target_revision``.

        Founder: one decision -> approval, commit and release. Agent: preview only.
        """
        from .graph_policy import later, utc_now
        target = str(body["target_revision"])
        nodes = body.get("node_ids")
        if nodes is not None and (not isinstance(nodes, list) or not all(isinstance(n, str) for n in nodes)):
            raise ValueError("node_ids must be a list of node IDs")
        reason = str(body.get("reason") or f"revert to revision {target}")
        key = "oc.revert." + uuid4().hex
        preview = self.owner.preview_revert(self.graph_id, target, idempotency_key=key, reason=reason,
                                            correlation_id=key, expires_at=later(utc_now(), 300),
                                            node_ids=tuple(nodes) if nodes else None)
        receipt = preview.as_json()
        if "graph.approve" not in context.host_permissions:
            return {"committed": False, "proposal": receipt}
        approval = self.policy.approve(preview.prepared.approval_subject_digest, context=context)
        committed = self.owner.commit(preview, approval_ref=approval)
        await self.publish_head(reason=reason)
        return {"committed": True, "commit": committed, "preview": receipt,
                "status": self.status_view()}

    def request_selection(self, ctx) -> frozenset[str] | None:
        """``Contexture-Select`` attenuation for one managed MCP request (static parity).

        The verified token's ``contexture_select`` claim remains the ceiling in
        request authorization; this header can only narrow it.
        """
        from .graph_selection import anchors, header_selectors
        request = getattr(getattr(ctx, "request_context", None), "request", None)
        selectors = header_selectors(getattr(request, "headers", None))
        if selectors is None:
            return None
        with self.policy.deployment("resolve request selection"):
            definition = self.owner.read(self.graph_id).definition
        return anchors(definition, selectors)

    async def wire_names(self) -> tuple[list[str], list[str]]:
        """Gateway tool and prompt names of the managed MCP wire."""
        wire = self._wire
        if wire is None:
            from contexture.server.managed import ManagedMCPServer
            wire = ManagedMCPServer(self.runtime, name=self.compiled.name).build()  # type: ignore[arg-type]
        return ([tool.name for tool in await wire.list_tools()],
                [prompt.name for prompt in await wire.list_prompts()])

    # -- MCP surface ------------------------------------------------------

    def build_mcp_surface(self, options, *, locale=None):
        from contexture.server.managed import ManagedMCPServer

        from oc_app.hosts.service.mcp import McpSurface

        server = ManagedMCPServer(self.runtime, name=self.compiled.name,  # type: ignore[arg-type]
                                  lifespan=lambda _server: self.serving(),
                                  selection_resolver=self.request_selection)
        wire = server.build(auth=options.auth)
        self._wire = wire
        transport = options.transport_kwargs()
        transport.pop("port", None)
        return McpSurface(server=server, application=wire.streamable_http_app(**transport),
                          transport=transport)


def managed_service_options(settings: ManagedGraphSettings | None = None, *,
                            locale: str = "zh-CN") -> dict:
    """``build_service_host`` keyword arguments for the managed (only) Team mode."""
    from oc_app.capabilities.team.declarations import hand_descriptors

    from .graph_team import AcceptedTeamCatalog
    settings = settings or ManagedGraphSettings.from_env()
    team_catalog = AcceptedTeamCatalog(hand_descriptors())
    return {"graph_config": settings.config, "team_catalog": team_catalog,
            "managed_graph_factory": managed_graph_factory(settings, locale=locale, team_catalog=team_catalog)}


def managed_graph_factory(settings: ManagedGraphSettings, *, locale: str = "zh-CN",
                          team_catalog=None):
    """``build_service_host(managed_graph_factory=...)`` hook for managed mode."""
    def factory(compiled):
        from .graph_policy import OCHostPolicy
        services = compiled.index.channels.services
        policy = OCHostPolicy(services.caller)
        return ManagedOCGraph(compiled, settings, policy, locale=locale, team_catalog=team_catalog)
    return factory


_MAX_BODY = 64 * 1024


async def _json_body(receive) -> dict:
    import json as _json
    chunks, size = [], 0
    while True:
        message = await receive()
        chunk = message.get("body", b"")
        size += len(chunk)
        if size > _MAX_BODY:
            raise ValueError("request body too large")
        chunks.append(chunk)
        if not message.get("more_body"):
            break
    value = _json.loads(b"".join(chunks) or b"{}")
    if not isinstance(value, dict):
        raise ValueError("JSON object body required")
    return value


class ManagedGraphHttp:
    """C1/C5 human graph management over the served OC graph.

    ``GET  /v1/graph/history?limit=N``          revisions, newest first
    ``GET  /v1/graph/node-history?node_id=X``   revisions that changed one node
    ``POST /v1/graph/revert``                   {target_revision, node_ids?, reason?}

    Reads need graph read permission; a Founder's revert is one decision
    (preview -> approval -> commit -> release). Agents receive the preview
    only (propose, never commit). Locks and barriers still apply.
    """

    PREFIX = "/v1/graph/"

    def __init__(self, inner, graph: ManagedOCGraph, authenticate):
        self.inner, self.graph, self.authenticate = inner, graph, authenticate

    def __getattr__(self, name):
        return getattr(self.inner, name)

    async def try_handle(self, scope, receive, send) -> bool:
        path = str(scope.get("path") or "")
        if not path.startswith(self.PREFIX):
            return await self.inner.try_handle(scope, receive, send)
        from urllib.parse import parse_qs

        from contexture.core.principal import bound

        from oc_app.platform.http import send_json, web_request
        method = str(scope.get("method") or "GET").upper()
        route = path[len(self.PREFIX):]
        expected = "POST" if route in {"revert", "project-navigation/refresh"} else "GET"
        if route not in {"history", "node-history", "revert", "role-map-surface",
                         "project-navigation", "project-navigation/refresh"}:
            await send_json(send, 404, {"error": "not_found"})
            return True
        if method != expected:
            await send_json(send, 405, {"error": "method_not_allowed"})
            return True
        principal = await self.authenticate(web_request(scope))
        if principal is None:
            await send_json(send, 401, {"error": "unauthorized"})
            return True
        query = {k: v[-1] for k, v in parse_qs(scope.get("query_string", b"").decode()).items()}
        try:
            with bound(principal):
                context = self.graph.policy.principal_context(principal)
                if "graph.read" not in context.host_permissions:
                    raise GraphError("permission_denied", "Graph read permission required")
                if self.graph.owner is None:
                    raise GraphError("not_ready", "Managed graph is not serving")
                elif route == "history":
                    value = self.graph.history_view(limit=int(query.get("limit", "50")))
                elif route == "node-history":
                    value = self.graph.node_history_view(query["node_id"])
                elif route == "project-navigation":
                    value = self.graph.project_navigation_view()
                elif route == "project-navigation/refresh":
                    value = self.graph.refresh_project_navigation(context=context)
                elif route == "role-map-surface":
                    from .graph_role_map import runtime_surface
                    value = await runtime_surface(self.graph, locale=self.graph.locale)
                else:
                    value = await self.graph.revert(await _json_body(receive), context=context)
        except KeyError as error:
            await send_json(send, 400, {"error": "missing_parameter", "detail": str(error)})
            return True
        except (ValueError, TypeError) as error:
            await send_json(send, 400, {"error": "invalid_request", "detail": str(error)[:200]})
            return True
        except GraphError as error:
            status = {"permission_denied": 403, "mutation_protected": 409, "revision_conflict": 409,
                      "approval_stale": 409, "not_ready": 503, "history_unavailable": 404,
                      "reference_not_found": 404}.get(error.code, 400)
            await send_json(send, status, {"error": error.code})
            return True
        await send_json(send, 200, value)
        return True


GraphStatusHttp = ManagedGraphHttp


__all__ = ["GraphStatusHttp", "ManagedGraphHttp", "managed_service_options", "LateRuntime", "ManagedGraphSettings", "ManagedOCGraph", "build_identity",
           "load_seed_manifest", "managed_graph_factory", "seed_mutability"]
