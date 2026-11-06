# Historical OC compatibility (not runtime)

This tree preserves retired OC adapters and administrative migration tools.
It is not a product entrypoint, an independent Hermes runtime dependency, or
an automatically supported migration command. No tool here should be run on
User Home without a separately reviewed legacy Catalog and maintenance plan.

No directory-wide import exemption exists. The remaining executable integration
adapters use only Hermes-native errors and small local wire-format primitives;
they do not import OC or Storage. Resident/Schedule adapter class interfaces are
retained for the separately owned integration suite. The resident mock does not
import this tree (verified in a relocated Hermes-only process).

## Non-executable historical source

Retired files retain their source with a `.py.archived` suffix. In addition to the
eight earlier Storage/Team/Schedule files, this now includes the old OC-side
Assistant application, HTTP adapter, Session-binding repository and the now-unused
Assistant speech HTTP/module/Panel relay. Core keeps
only the append-only `assistant.v1` schema so upgrades do not rewrite migration history.
The browser speech controls and client are retained under `hermes/ui/legacy/web` as
text-only evidence; no `OC_SPEECH_*` model secret or route remains in Core assembly.
The earlier archived set covers:
Storage paths/provider_home, storage-ops migrate_provider/backup_snapshot and
their two selftests, Team hermes_usage, and Schedule adopt_system_jobs.
They depended on retired OC registration, SQL usage or Storage authorities and
were not native mock runtime. They are evidence, not importable modules or
supported migration commands. Do not load them with runpy/importlib/exec or
rename them back as an automatic startup or recovery action. No Catalog, Home,
activation record or data was changed. Preserve old authority and source data;
any future recovery needs a separately reviewed offline plan and explicit owner
approval. The independent mock migration continues to use hermes.mock.migrate,
which preserves the original Home and has its own role/layout preflight.

Hermes source locks now resolve checkout and patched build output below Hermes
itself. There is no ops import, enclosing vendor fallback, or dynamic source-path
injection. Moving the Hermes directory preserves canonical patch hashes/keys.

## Stage2 validation (2026-11-06)

The current owner runner has nine passing groups: product source boundary,
manifest/source gate, 56-test mock regression, public-MCP integration,
reported outbox, reported domain, standalone relocation, fresh locked patches,
and generated-file comparison. The product boundary counted 760 Core Python
files, 75 external-package Python files, and 217 production UI modules; no
compat exemption was added. The standalone checks copy Hermes without the
repository and reject imports from `oc_app`, Storage, Ops, Distribution,
Cockpit, and Hands.

The OC/Storage owner runner separately passed 13/13 and reported no Hermes
imports. These are offline pre-release results, not a claim about real images,
model inference, ordinary live identity, credentials, Home migration, or
production deployment. Exact release/deployment evidence belongs in the
release receipt; old Home, Session and volume data remain preserved.
