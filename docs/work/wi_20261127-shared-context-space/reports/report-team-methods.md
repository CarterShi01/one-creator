---
doc: report
report_kind: handoff
title: "Team method-first owner slice: integration contract and verification"
status: in-progress
owner: team
workitem_ref: "workitem://one-creator/wi_20261127"
summary: "Exact business-role/method APIs, native draft and package versions, MCP/frontend contracts, injected impact-reader port, test evidence and remaining composition gates."
---

# Team method-first integration handoff

## 1. Delivery and freeze

Worktree: `C:\Users\kexingshi\Desktop\kexing_work\one-creator-master-review-20261127`.
Branch remains `feat/shared-context-space-20261127`.

The Team-owned implementation is persisted and its focused checks pass. **No further Team-native
model, draft-schema, package-schema or MCP declaration changes are pending from this owner after
this handoff.** The final follow-up added the injected impact-reader hook described below and
corrected the existing `ScopeRoster` description; include that source in final core generation.
No new Team MCP Tool/node IDs were introduced.

This is not a production migration, full G4 sign-off, live HTTP/browser journey or deployment receipt.
Common routing, live cross-owner reader wiring and controlled generated core artifacts belong to
the coordinator. No commits, pushes, resets, branch switches, SDK/cache changes or production
operations were performed.

### Changed implementation files

- `oc_app\modules\team\api\facade.py`, `api\types.py`, `api\__init__.py`.
- `oc_app\modules\team\application\service.py`, `ports.py`, `portability.py`, `expert_catalog.py`.
- `oc_app\modules\team\domain\graph_draft.py`, `domain\__init__.py`.
- `oc_app\modules\team\adapters\catalog.py`.
- `oc_app\bootstrap\graph_team.py`, `graph_team_drafts.py`, new `graph_team_directory.py`.
- **Team-only** helpers/methods in `oc_app\bootstrap\space.py`; ProjectSpacePort was not edited.
- `oc_app\capabilities\team\management.py`, `actions.py`,
  `actions\assign.md`, `actions\capture.md`, `actions\hire.md`.
- `frontend\contract\team-tree.ts`.
- `frontend\workspace\src\surfaces\operations\team-page.tsx`, `team-page.css`,
  `team-graph.ts`, `expert-market-page.tsx`.
- Team tests listed in §9, `docs\design\20-modules\collaboration.md`,
  `docs\handbook\12-team.md`, and this report.

Shared services/storage, routes, `graph_authoring.py`, Project/type_catalog, generated seed,
role-map and pins were not edited by this owner.

## 2. Public Python APIs and returned shapes

Definitions: `oc_app.modules.team.api.facade.TeamAPI`;
implementation: `oc_app.modules.team.application.service.TeamApplication`.

```python
def business_role_descriptors(self) -> tuple[TeamRoleDescriptor, ...]: ...
def profile_descriptors(self) -> tuple[ProfileDescriptor, ...]: ...
def list_roster(self) -> dict: ...
def get_role(self, name: str) -> dict: ...
def resolve_project_types(self, types: list[str]) -> dict: ...
def resolve_assignment(
    self, project: str | None, assignee: str, selector: str = "*",
) -> dict: ...

def list_methods(self, *, query: str = "", limit: int = 32) -> dict: ...
def context_candidates(self, *, query: str = "", limit: int = 32) -> dict: ...
def read_method(
    self, ref: str, *, graph_version: dict | None = None,
    byte_budget: int = 262144,
) -> dict: ...
```

`TeamRoleDescriptor` is the public union `ProfileDescriptor | BusinessRoleDescriptor`.
These are frozen projection DTOs, not additional persisted Role/Skill entities.

### Business roles versus executable Profiles

- `business_role_descriptors()` returns **all authorized business responsibilities** from the
  same accepted native generation. Serialize a DTO with `.to_dict()`.
- `profile_descriptors()`, `placements()` and `resolve_assignment()` retain the executable
  Profile subset. A generic Role is rejected as a Work assignee.
- `get_role(name)` accepts the stable business key, not the current native display name.
- `resolve_project_types()` now uses all business roles, not just Profiles. Existing Project
  Type key validation remains in place. Each resolved row includes `assignable`, and managed
  rows include full `graph_version` plus native `capability_ref`.
- Management nodes are not business members or methods.

Serialized generic business Role:

```json
{
  "name": "research",
  "title": "研究做法",
  "description": "Reusable research",
  "project": "*",
  "tags": ["evidence"],
  "skills": ["check-sources"],
  "compatible_harnesses": [],
  "origin": "captured",
  "assignable": false,
  "hand": "",
  "division": "",
  "mcp": [],
  "plugins": [],
  "is_orchestrator": false,
  "graph_version": "<full version object below>"
}
```

Legacy Profile serialization preserves its existing fields (`name/title/origin/hand/project`,
`division/model/description`, `execution.fallback_hands`, `skills/mcp/oc_app_grants/plugins/toolsets`,
`is_orchestrator/compatible_harnesses/graph_version`) and adds `assignable: true`.
No legacy Profile is bulk-converted to a generic Role.

`list_roster()` returns:

```text
{
  count: number of accepted business roles,
  roles: [serialized Profile or business Role],          # compatibility field
  business_roles: [same accepted rows],
  profiles: [only accepted rows with assignable == true],
  candidates: [pending add_role/add_profile cards],      # governance permission only
  groups: {"内置": int, "我沉淀的": int, "培养中": int}
}
```

Candidates are computed from pending typed drafts, carry `assignable: false`, and never enter
the accepted method index. A draft-store failure is not turned into an empty successful list.

The human `oc.team-tree/2` remains metadata-only: its roster deliberately has `assignable: false`
even for Profiles, because that view is not proof of installed execution capability.
Its additional `execution_profile: true|false` distinguishes the Profile subset. Generic native
identities use `role_id`; old Profile identities retain `profile_id`.

### Full graph version

Every managed Role/Skill method carries a nonempty full version:

```text
{
  graph_id: str,
  node_id: str,
  revision: decimal-string,
  definition_digest: "sha256:<64 hex>",
  manifest_digest: "sha256:<64 hex>",
  generation_uuid: canonical UUID string,
  skill_node_ids: [native Skill IDs],  # [] for a Skill method
  reference: canonical ctxg reference,
  profile_digest?: "sha256:<64 hex>"
}
```

The existing Python type name is `ProfileGraphVersion`, reused for this native evidence rather
than introducing another version model. The managed method projection supplies `profile_digest`.
The human tree intentionally omits definition/manifest/profile digests; **do not use that partial
tree version as a Work pin**. Obtain the full version from candidates, `get_role`, or a budget-zero
`read_method`.

### Method index and candidates

`list_methods` returns:

```text
{
  schema: "oc.team-methods/1",
  methods: [MethodCard],
  count: number of returned cards,  # not the total number of matches
  truncated: bool
}
```

`context_candidates` returns exactly:

```text
{candidates: [MethodCard], truncated: bool}
```

A `MethodCard` has no body:

```text
{
  ref: canonical ctxg reference,
  node_id: stable native node ID,
  name: current native display name,
  kind: "role" | "skill",
  description: str,
  role: stable owning business-role key,
  role_ref: canonical reference to that business Role,
  origin: str,
  graph_version: FullGraphVersion
}
```

The index contains business Role methods and their direct Skill methods, not management
Role/Skill/Tool entries. It derives from the current authorized accepted plan, never SQL or a static
source fallback. It does not open bodies. Search is deterministic metadata matching, not semantic
ranking. Query is at most 200 characters; `limit` is an integer 1–128, default 32.

### Exact method reads and Work binding

`read_method` returns the complete `MethodCard` plus:

```text
{
  content: UTF-8 text,
  bytes: actual returned content byte count,
  total_bytes: full rendered method byte count,
  truncated: bool,
  text_only: bool
}
```

The accepted budget range is integer 0–1048576 bytes, default 262144; booleans are not accepted as
integers. UTF-8 truncation never returns a partial character. Budget zero returns no content bytes
but preserves the full exact graph version; `truncated` reflects whether any full content was omitted.
`text_only` is false for native NodeRefs or generated pre/post-process material. The ordinary text
editor refuses such bodies, and refuses truncated bodies, instead of flattening native references.

**Native scheme, not an alias:**

```text
ctxg:v1:<base64url(graph_id)>:<generation_uuid>:<base64url(node_id)>
```

The native ID remains stable; the reference is generation-specific. Do not rewrite it as
`contexture://...`, construct it from a display name, or substitute latest content.

Parent Work integration:

```python
card = team.context_candidates(query="evidence", limit=32)["candidates"][0]
pinned = team.read_method(card["ref"], byte_budget=0)

binding = {
    "ref": pinned["ref"],
    "version": {"graph_version": pinned["graph_version"]},
    "required": True,
    "usage": "Review method",
}

material = team.read_method(
    binding["ref"],
    graph_version=binding["version"]["graph_version"],  # unwrap this one level
    byte_budget=remaining_bytes,
)
```

The reader reauthorizes against the request pin. An old generation is explicitly unavailable:
there is no safe historical native disclosure port in this adapter. It does **not** read a historical
body through deployment/admin journal authority or silently accept an identical latest digest.

## 3. HTTP/frontend and exact MCP declarations

### Frontend requests now made

The Team page uses the existing shared `apiClient`, without changing that client:

| Request | Owner call / response |
|---|---|
| `GET /v1/team/methods?query=<text>&limit=32` | `list_methods`; `oc.team-methods/1` |
| `GET /v1/team/method?ref=<encoded-native-ref>&byte_budget=262144` | `read_method`; exact body shape above |
| optional `graph_version` query parameter on the method route | Parent may decode JSON and pass the full raw dict; current UI pins by native ref and does not send the partial human-tree version |

Existing roster/tree/draft/graph history and sharing/catalog endpoints remain in use.
Both new GETs must participate in the accepted-catalog pin, including the query path recognition
in `oc_app\bootstrap\graph_http.py` (`_QUERY_PATHS`) as appropriate to the common router.
Never invoke `AcceptedTeamCatalog` outside its request/task scope.

### Shared frontend-core allowlists: inspected, not edited here

The selected method URL is:

```text
/cockpit?v=team&obj=role:<business-key>&method_ref=<encoded-ctxg-ref>&q=<query>&group=<origin-group>
```

Concrete shared locations:

1. `frontend\frontend-core\src\route.ts` — `ROUTE_PARAM_ORDER` must include `method_ref`.
2. Same file — `ROUTE_HISTORY_POLICY.method_ref` must be `"push"`.
3. Same file — `surfaceParamKeys()` non-market Team branch must include `method_ref`.
4. `frontend\frontend-core\src\surface.ts` — `surfaces` entry **`team.object`** must include
   `method_ref` in its `routeParams`.

At this follow-up's inspection, items **1–3 were already present in the shared worktree**;
item **4 was still absent**. No shared frontend-core file was edited by this owner.
Do not add `method_ref` to the legacy Team cleanup deletion list. It does not need to become a
new detail-intent/object identity: `obj=role:<key>` is still the business object. Method selection
always navigates to that role object; `team.roles` and `team.market` do not need the parameter.
The Team page preserves the query when opening a method, returning to the collection or changing
the collection's source filter.

### MCP Tool classes and paths

All classes below are in `oc_app.capabilities.team.management` and are already instantiated by
`management_tools()`. **No new `ListMethods` or `ReadMethod` MCP Tool was added; do not generate
fictional `team/list-methods` or `team/read-method` nodes.**

| Class | Native author path |
|---|---|
| `ListRoster` | `team/list-roster` |
| `GetRole` | `team/get-role` |
| `ListResources` | `team/list-resources` |
| `ScopeRoster` | `team/scope-roster` |
| `ListHands` | `team/list-hands` |
| `CreateDraft` | `team/create-draft` |
| `ListDrafts` | `team/list-drafts` |
| `GetDraft` | `team/get-draft` |
| `DecideDraft` | `team/decide-draft` |
| `ReviewDraftGraph` | `team/review-draft-graph` |
| `DispatchDraftGraph` | `team/dispatch-draft-graph` |
| `DraftGraphStatus` | `team/draft-graph-status` |

Their invoke signatures were not expanded. In particular:

```python
GetRole.invoke(self, name: str) -> dict
CreateDraft.invoke(
    self, kind: str, title: str, reason: str, name: str, target_scope: str,
    body: str, effect: str = "", project: str = "",
) -> dict
ReviewDraftGraph.invoke(self, draft_id: str, proposal_id: str = "") -> dict
DecideDraft.invoke(
    self, draft_id: str, decision: str, note: str | None = None,
    reviewed_digest: str = "", approval_ref: str = "",
    release_approval_ref: str = "",
) -> dict
```

MCP Agents can read business-role cards through these existing tools, then open the returned
`graph_version.reference` through native Contexture disclosure and use its native Skill references.
That requires no Work allocation. The parent Work input tools can expose the new owner candidate/
reader APIs through their already-owned composition.

Changed declaration text includes `ListRoster`, `GetRole`, `ScopeRoster`, `CreateDraft`,
`GovernTeam` (`team/govern-team-change`) and the existing Team action procedures. The existing
`team/assign` action key is retained; its user label is now **借用它的做法**, not an execution claim.
`team/hire` and `team/capture` prefer handless `/2` responsibilities. All existing Tool/Skill
identities and the legacy Profile declarations remain intact.

## 4. Native extensions, draft versions and acceptance

| Purpose | Namespace / schema |
|---|---|
| Stable Team root, unchanged | `one-creator:team` / `oc.team-root/v1` |
| Existing executable Profile, unchanged | `one-creator:profile` / `oc.profile-metadata/v1` |
| New generic business Role | `one-creator:business-role` / `oc.business-role-metadata/v1` |
| Human accepted tree | `oc.team-tree/2`, retained with generic-role identity/execution metadata |
| Owner method index | `oc.team-methods/1` |
| Existing one-op draft | `oc.team-graph-draft/1`, still supported |
| New bounded intent | `oc.team-graph-draft/2` |
| Compiled transaction | One `contexture.transaction/v1` |

The new business extension is closed:

```json
{
  "schema": "oc.business-role-metadata/v1",
  "role_id": "research",
  "project": "*",
  "tags": ["evidence"],
  "compatible_harnesses": [],
  "origin": "captured"
}
```

It has no Hand. `origin` is `captured|market|shared`, not a trust or core-protection grant.
One node cannot have both canonical business identity extensions. A generic business Role must be
an ordinary native Role under the typed Team owner root, with a unique business key.
Management/root metadata cannot be repurposed as membership.

New `/2` shape:

```yaml
schema: oc.team-graph-draft/2
base_revision: "17"
operations:
  - op: add_role
    role: research
    title: 研究做法
    description: Preserve research evidence
    instructions: Keep sources and distinguish facts from assumptions.
  - op: add_skill
    role: research
    skill: check-sources
    description: Verify independent sources
    instructions: Open the cited sources and retain exact references.
```

Exact operation fields:

| op | Required | Optional |
|---|---|---|
| `add_role` | `op,role,description,instructions` | `title,project,tags,compatible_harnesses` |
| `update_role` | `op,role,node_id,description` | `instructions,title` |
| `add_skill` | `op,role,skill,description,instructions` | `title,role_node_id` — parent ID required unless role was added earlier in this same intent |
| `update_skill` | `op,role,node_id,description` | `instructions,title,skill` — optional skill name is an exact assertion |

There are 1–10 explicit operations, at most 262144 UTF-8 bytes for the document, bounded individual
text, and a nonzero native revision string. Existing native node IDs and stable role keys must
agree. New role IDs use `oc.rt.role.*`; new Skill IDs use `oc.rt.skill.*`, deterministically derived
from the draft and operation. Display renames preserve the business key/native ID.

One `/2` becomes one native transaction and one exact proposal/review path. There is no arbitrary
delete/retire/reparent/merge expansion. `/1` retains its existing `add_profile/update_profile`,
Skill and deployed `bind_tool` operations through the same authoring/approval/release owner.
Base conflicts, changed approval subjects, native locks and protected core remain enforced.
`ManagedTeamDrafts.auto_dispatch` and `requires_typed_drafts` remain true.

## 5. Resource packages and bootstrap Space hooks

The generic envelope remains **`oc.resource-package/1`**. Team owner representations:

```text
legacy Profile package:
  metadata.representation = "contexture.directory/v1"

package containing new business-role extensions:
  metadata.representation = "oc.team-package/2"
  metadata.directory_format = "contexture.directory/v1"
```

The historical metadata key `profile` is retained in the envelope even when its value describes a
generic business Role (`assignable: false`, empty Hand). The native directory carries the actual
closed business extension. The new receiver accepts both owner representations; an old owner
representation cannot smuggle newly created/changed business-role extensions. The baseline old
receiver's actual `_files` implementation rejects `/2`, verified in a separate Python process.

The three generic curated entries (`oc-project-coach`, `oc-evidence-reviewer`,
`oc-context-librarian`) now publish version `2.0.0` as handless business Roles.
`oc-codex-execution` and `oc-claude-research` retain their specialized Profile representation and
version `1.0.0`, with explicit `codex` / `claude-code` Hands. No generic package reads or borrows
`goal.hand`. Both new generic ROLE.md and guide SKILL.md are native typed-text templates.

**Import location correction:** `ManagedTeamSpace` remains
`oc_app.bootstrap.space.ManagedTeamSpace`. The new `graph_team_directory.py` contains the
`business_identity` and `template_member` helpers, **not** a replacement `ManagedTeamSpace` class.
No common import rewiring is needed to activate those helpers.

Changed Team directory hooks:

```python
ManagedTeamSpace.export_member(
    self, name: str, *, graph_version: dict | None = None,
) -> dict[str, Any]

ManagedTeamSpace.template_member(
    self, entry: Mapping[str, Any], hand: str | None = None,
) -> dict[str, bytes]

ManagedTeamSpace.preview_member(
    self, files: Mapping[str, bytes], name: str, *,
    allow_business_roles: bool = True,
) -> dict[str, Any]

ManagedTeamSpace.commit_member(
    self, files: Mapping[str, bytes], name: str, *,
    allow_business_roles: bool = True,
) -> dict[str, Any]
```

`TeamPortability.snapshot` passes the authorized Role's full graph version to export the exact
revision, not a later unserved owner head. Missing/mismatched retained snapshots fail explicitly.
Exports detect business-role extensions anywhere in the selected closure, and select `/2` accordingly.
`preview/commit` pass `allow_business_roles` from the owner representation, validate unique scoped
business identities and known Profile Hands, and preserve native binding/conflict/protection checks.
They do not overwrite existing definitions.

Existing `space.after_team_commit` / `sharing.after_team_commit` publication composition remains
coordinator-owned and unchanged here. Package import does not claim Agent execution or worker
adoption. Native `files()` continues to carry the original directory extensions; any outer Space
layout/version gates remain the Space owner's responsibility.

**No Team SQL migration or bulk old-Profile conversion is needed.** The code does not execute a
production graph migration. Controlled core generation/instruction reviews/core upgrade are still
required for changed Team declaration/procedure text.

### Whole-directory Space v2 preview/base fence follow-up

The whole-directory hooks (not the selected-member sharing hooks) now have these exact signatures:

```python
ManagedTeamSpace.preview(
    self, files: Mapping[str, bytes],
) -> dict[str, Any]

ManagedTeamSpace.commit(
    self, files: Mapping[str, bytes], *,
    expected_version: Mapping[str, Any] | None = None,
) -> dict[str, Any]
```

A successful `preview` retains the existing changes/created/updated/deleted/ignored/refused fields
and additionally returns this closed token as **`preview["version"]`**:

```json
{
  "schema": "oc.team-directory-version/1",
  "graph_id": "<destination native graph ID>",
  "revision": "<destination native head decimal-string>",
  "definition_digest": "sha256:<exact destination base definition digest>"
}
```

This is the **local destination owner base**, not the source directory manifest's revision, a
runtime generation reference, or an authorization credential. Persist this exact token with the
outer Space v2 review snapshot and pass it back unchanged:

```python
team_preview = team_directory.preview(team_files)
# Only accept/store a successful preview with no refusals.
review["team_version"] = team_preview["version"]
# At the later explicit import commit:
team_directory.commit(team_files, expected_version=review["team_version"])
```

With `expected_version`, commit first checks the current authorized owner head before interpreting
the files. It then checks the **actual native Preview's `prepared.base`** before approval/append;
a concurrent native three-way merge/rebase cannot silently replace the reviewed base. The real
native owner's final transaction CAS still rejects a head change after that check. Any mismatch
raises **`oc_app.kernel.failures.RevisionConflict`** with
**`error_code == "revision_conflict"`** at the whole-directory commit composition boundary, retaining
the native `GraphError` as `__cause__`. Native **`permission_denied`** from this commit path similarly
becomes **`PermissionError`**, retaining its cause. Only those two explicit codes are translated;
unknown `GraphError` instances are re-raised unchanged, not flattened into `ValueError` or inferred
from their messages. Invalid token shape/schema still raises
`ValueError("team_directory_version_invalid")`. Do not retry against latest or drop the token.
A successfully prepared preview also checks its initial/read and actual native
base agree; a mismatch raises `revision_conflict`. Other native preparation failures retain the
existing explicit `refused` path without an accepted version token.

The private proposal helper has a commit-only native-error passthrough switch so its existing
directory/preview wrapping cannot discard these exception codes or causes. Other callers retain
their previous default behavior. SpaceApplication needs no Contexture import to handle the known
conflict/permission refusals. Postcommit `OperationEvidenceError` and its `committed` fact remain
untouched; failure reporting must not erase already committed Team/Project facts.

The existing no-argument call `commit(files)` remains compatible. Commit's result shape is
unchanged. A successful no-op preview also includes the version token; its fenced commit confirms
the current base, makes no native append and retains `{"revision": None}`.

Verification: **10 focused tests passed** in
`oc_app\tests\test_team_space_version.py`, using the actual Contexture `GraphOwner` with a
test-only in-memory `JournalPort` (no filesystem/durability claim). They cover unchanged-head native
commit, already-stale rejection before reinterpretation, a merge/rebase race, a head change before
native preview, a later native CAS race, same-revision digest mismatch/invalid shape, no-op behavior
and legacy-call compatibility, known conflict/permission exception translation with causes,
unchanged unknown native errors, and preservation of a postcommit evidence failure's committed fact.
Command, with the exact `PYTHONPATH` setup from §9:

```powershell
py -3.12 -X utf8 -B -m unittest oc_app.tests.test_team_space_version -v
```

This follow-up changed only the whole-directory Team hooks and their private commit-error
passthrough, the Team-specific test and this report. ProjectSpacePort, WorkSpacePort,
SpaceApplication, shared HTTP/pins and the four attested Team program bodies were not changed.

## 6. Injected cross-owner impact reader

The placeholder is now executable, not just an evaluation note:

```python
from oc_app.modules.team.application.ports import TeamRoleImpactReader
from oc_app.bootstrap.graph_team_drafts import ManagedTeamDrafts

class TeamRoleImpactReader(Protocol):
    def __call__(
        self, *, role_keys: tuple[str, ...], profile_keys: tuple[str, ...],
    ) -> dict: ...

# Preferred composition, e.g. where ManagedOCGraph creates its Team authoring port:
authoring = ManagedTeamDrafts(graph, releases, impact_reader=read_impacts)

# Or wire the already attached instance:
graph.team_authoring.set_impact_reader(read_impacts)
```

`DraftProposalSources` has the same optional constructor keyword and setter. No common bootstrap
file was edited. The callback is synchronous, runs in the current accepted-catalog/actor request
scope, and must call public Project Type/Work readers; it must not read their private SQL/files.

- `role_keys`: all business-role keys affected by the intent.
- `profile_keys`: only affected executable Profile keys, including legacy `/1 add_profile`;
  generic roles never enter the allocation subset.

Required exact callback result:

```json
{
  "complete": true,
  "truncated": false,
  "project_types": [
    {"ref": "type://research", "role": "research", "version": {"revision": "1"}}
  ],
  "allocations": [],
  "method_inputs": [],
  "omissions": []
}
```

Contract and validation:

- Exactly the six top-level fields shown; boolean flags.
- Each usage list has at most 128 rows. A row is exactly `ref`, `role`, optional `version`.
- `ref` is nonempty, at most 1024 characters; the owner supplies its canonical resource ref.
- `role` must be in `role_keys`; allocation rows specifically must be in `profile_keys`.
- An optional `version` is a nonempty JSON object with the source owner's actual version evidence.
- At most 16 omissions, each exactly
  `{"owner": "project" | "work", "reason": "<nonempty, <=200 characters>"}`.
- `complete: true` cannot coexist with truncation or omissions.
- Entire canonical JSON readout is at most 65536 bytes. Extra top-level/row fields are rejected.
  The trusted reader must put only actual owner version evidence in the opaque `version` object,
  never titles, bodies or credentials.
- A failing live reader propagates its exception; it is not replaced with an empty success.
  A deliberately partial reader may instead return `complete: false` plus explicit omissions.

Result location:

```text
review.evaluation.impacts = {
  project_type_role_keys: [...],
  allocation_role_keys: [...],
  method_input_role_keys: [...],
  usage_lookup: "owner_port" | "owner_integration_required",
  usage: <validated callback result>
}
```

Without a reader the same shape has `complete: false`, empty rows and explicit
`impact_reader_unavailable` omissions for Project and Work. This does not pretend a scan occurred.
The readout is frozen into the proposal/review digest. Replacing/unwiring the reader increments the
source business fence and invalidates prior reviews. The returned owner versions are point-in-time
impact evidence, **not** a cross-owner lock or an atomic Project/Work write transaction.

## 7. Error classes and exact important codes

No new exception framework was added.

| Exception | Code/message / meaning |
|---|---|
| `contexture.core.graph.errors.GraphError` | `profile_scope_invalid`: no valid native request/task pin |
| Same | `permission_denied`: unauthorized/unknown method in the current disclosure view; do not leak hidden titles |
| Same | `source_version_unavailable`: requested authorized node belongs to a noncurrent generation; no historical/latest fallback |
| Same | `source_changed`: supplied current-reference version coordinates do not match |
| Same | `instruction_review_required`: existing literal/unreviewed material still needs native typed-instruction review |
| Same | `business_role_contract_invalid`, `profile_contract_invalid`: invalid accepted metadata, duplicate identities or invalid roles/Hands |
| Same | `revision_conflict`: `/2` base or native transaction head changed |
| Same | `reference_mismatch`, `reference_not_found`, `identity_conflict`: typed operation targets/keys/names disagree |
| Same | `mutation_protected`, `approval_stale`: native core/lock/exact-review barriers; not bypassed |
| `oc_app.kernel.failures.RevisionConflict` | Whole-directory `commit` translates only native `revision_conflict`; `error_code` is `revision_conflict`, native cause preserved |
| `PermissionError` | Whole-directory `commit` translates native `permission_denied`, cause preserved; existing explicit Founder gate remains |
| `ValueError` | invalid query/limit/budget/draft shape; `method_version_reference_mismatch` for a version belonging to another ref |
| `ValueError` / `TypeError` | `ProfileGraphVersion.from_dict` rejects incomplete/wrong version objects, including the un-unwrapped Work wrapper |
| `ValueError` | `team_role_impact_readout_invalid`: invalid impact port shape, scope or budget |
| `TypeError` | noncallable impact reader |
| `RuntimeError` | `accepted_team_methods_unavailable`: explicit declaration-only adapter cannot serve accepted native methods |
| `ValueError` | `share_native_team_package_required`, `share_team_owner_version_required`: unsupported/mislabeled owner representation |
| `ValueError` | `share_team_graph_version_mismatch`: export did not obtain the authorized exact snapshot |
| `RuntimeError` | `share_team_import_conflict`: fresh package preview cannot commit |

Other native graph/binding/history errors propagate or become an explicit native-directory refusal
through the existing import flow. Common HTTP status mapping is coordinator-owned; preserve the
specific conflict/unavailable/permission reason, especially when Work records an omission.
Do not turn those errors into successful empty bodies or silently latest versions.

## 8. Composition checklist before final generation / broader acceptance

- [ ] Ensure both Team GET endpoints route into the owner under the accepted catalog pin.
- [ ] Work `source_kind` / binding routing recognizes **`ctxg:v1:`** and passes the raw full
      `version.graph_version`; parent owns this change.
- [ ] Add `method_ref` to **`surface.ts` `team.object`** (the three `route.ts` entries were already
      present when inspected).
- [ ] Wire `TeamRoleImpactReader` to current authorized Project Type and Work public readers if
      live affected-resource lists are required; otherwise the explicit unavailable readout remains.
- [ ] Use `business_role_descriptors()` / `resolve_project_types()` for Project Types; keep Work
      allocation on `profile_descriptors()` / `resolve_assignment()`.
- [ ] Preserve existing post-import publication hooks and outer Space compatibility gates.
- [ ] Regenerate/review changed Team core/procedure artifacts from the frozen source, including
      `ScopeRoster`'s updated description. Do not invent new method Tool IDs.
- [ ] Run the shared HTTP/native-journal/browser and transport/private-sharing gates in an allowed
      isolated runtime environment; they are not claimed by the focused checks.

## 9. Verification evidence and exact commands

Every Python command used the exact local Contexture source and the original **read-only**
dependency cache, never globally installed Contexture 1.1:

```powershell
Set-Location 'C:\Users\kexingshi\Desktop\kexing_work\one-creator-master-review-20261127'
$env:PYTHONPATH='C:\Users\kexingshi\Desktop\kexing_work\one-creator-master-review-20261127\vendor\contexture;C:\Users\kexingshi\Desktop\kexing_work\one-creator\.gen\product-evolution-deps'

py -3.12 -X utf8 -B -m unittest `
  oc_app.tests.test_team_methods `
  oc_app.tests.test_team_method_portability `
  oc_app.tests.test_graph_team_drafts `
  oc_app.tests.test_graph_team_tree.AcceptedTeamTreeTests -q

py -3.12 -X utf8 -B -m oc_app.tests.check_team_assignment
py -3.12 -X utf8 -B -m oc_app.tests.check_team_copilot_hand
```

**After the impact-reader follow-up: 28 focused Python tests passed**, and both legacy assignment/
Copilot checks passed. Coverage includes real native compilation, one-transaction preparation and
admission, stale approvals/base revisions, immutable native method protection, exact/refused method
versions, zero/UTF-8 budgets, authorization attenuation, generic-role assignment refusal, candidate/
accepted separation, native directory overlays, pinned export, owner representation gates, a real
baseline-receiver subprocess, and impact-reader scope/fence/failure behavior.

Frontend:

```powershell
Set-Location 'C:\Users\kexingshi\Desktop\kexing_work\one-creator-master-review-20261127'
npm --prefix frontend\workspace run typecheck

& frontend\workspace\node_modules\.bin\oxlint.cmd `
  frontend\workspace\src\surfaces\operations\team-page.tsx `
  frontend\workspace\src\surfaces\operations\team-graph.ts `
  frontend\workspace\src\surfaces\operations\expert-market-page.tsx

Set-Location frontend\workspace
$register = ([System.Uri](Join-Path (Get-Location) 'scripts\test-register.mjs')).AbsoluteUri
node --experimental-strip-types --no-warnings --import $register --test `
  tests\views\team-tree.test.mjs `
  tests\views\team-graph.test.mjs `
  tests\views\team-methods.test.mjs
```

**Workspace typecheck and focused lint passed; 8 frontend tests passed** after the follow-up.
Team-owned `git diff --check` and the handoff frontmatter check passed after this follow-up.
No dependencies were installed by this owner.

### Explicit limitations / non-green additional baseline checks

- `test_team_portability.TeamPortabilityTests` was attempted with in-worktree scratch as required
  by this task. The SDK correctly refused the native journal with
  `JournalError("unsafe_path", "Journal stores must stay outside source worktrees")`.
  The guard was **not bypassed** and no outside-worktree journal was created. Focused codec/
  native-kernel tests are not falsely reported as a durable journal/server journey.
- An additional legacy test,
  `test_graph_team.GraphTeamTests.test_complete_real_declaration_profile_metadata_uses_the_same_index`,
  fails its hardcoded **38**-Profile assertion against the current source's **34**. Profile
  declarations and factories were not changed by this owner; the assertion was not weakened.
  Other exercised in-memory legacy Profile authorization/lifetime cases passed.
- Parent's known Windows SQLite cleanup and migration-tail failures remain separately recorded in
  the main implementation report; they are not asserted as newly verified Team failures here.
- No live browser/native HTTP, real two-Agent journey, official private Send/import or production
  activation was performed by this owner.

## 10. Pre-freeze Team program-body attestation

On 2026-11-27, before the coordinator freezes native source pins, the Team owner explicitly reread
the four changed program bodies below. Their SHA-256 values were independently recomputed from
the **actual UTF-8 Skill instruction strings** returned by `action_skills()` and
`GovernTeam().instructions`, not assumed from the Markdown file bytes. All four exactly match the
coordinator's supplied instruction inventory:

| Program | Instruction SHA-256 | Source |
|---|---|---|
| `team/capture` | `1668ce855668b1627c70ade36091f4768aa6550897c0f7b31cc6426a9ab8c2e0` | `oc_app\capabilities\team\actions\capture.md` |
| `team/hire` | `7e96a8e17e93c12687dbadc56352276124ce47e686e9ca24d74ec83cb1c90f89` | `oc_app\capabilities\team\actions\hire.md` |
| `team/assign` | `7bd2a8d8f43369ebdaf22c00f6dca66984eacdfb5ec8b885d301421aff185eec` | `oc_app\capabilities\team\actions\assign.md` |
| `team/govern-team-change` | `6bd87c35aa60760a14ad4e0ca9a3798cfe266ed563bacc218ec71fd3b3fe92f4` | `oc_app\capabilities\team\management.py` — `GovernTeam` |

Review conclusions:

- **Capture:** a reusable method can become a handless `add_role + add_skill` intent; existing
  responsibilities use bounded add/update operations. `/2` binds the accepted `base_revision`,
  stable business keys and exact native targets, with at most ten explicit changes. The person sees
  the whole proposal and agrees before `create-draft`; the draft remains unapplied until their
  acceptance. The existing session-record step records the draft outcome, not a Send or execution.
- **Hire:** an execution Hand is optional, requested only for an explicitly execution-specific
  Profile. The preferred proposal is one bounded `/2` native transaction, with no invented Hand.
  The person sees and agrees to the full draft before submission; pending membership is not
  presented as accepted. Legacy `/1 add_profile` remains an explicit compatibility option.
- **Assign / borrow a method:** the Agent reads the returned exact native Role/Skill reference,
  refuses silent latest substitution, and distinguishes generic methods from assignable Profiles.
  It does not create a Task/allocation merely to reuse a method. Any requested work starts only
  after the person agrees to the stated plan; adopting or reading a method does not automatically
  launch an Agent, lease, background process or workflow.
- **Govern:** `/2` is restricted to 1–10 add/update Role/Skill operations with an accepted base and
  exact existing native targets. `/1` remains supported. The body explicitly says a draft changes
  nothing until the person's approval, only records a decision actually made by that person, and
  reviews the exact change before graph commit/publication.
- **Consent and sharing boundary:** none of these bodies grants a credential, installs an
  executable, bypasses owner review, automatically runs a method after acceptance, or instructs an
  external/private-sharing Send. Govern's publication is the approved managed-graph publication,
  not execution of its methods and not Account sharing Send.

**Attested:** these exact four instruction bodies match the approved handless-method / bounded
draft-2 direction while preserving consent and precise approval. No real bug requiring a program
source change was found. This review changed only this report; the four bodies remain byte-for-byte
at the hashes above. Common pins/seed remain coordinator-owned. No unrelated tests were rerun.
This is a source-program attestation, not a production approval or a live execution/Send receipt.

## 11. Desktop Team body-read regression: byte evidence and selection intent

The desktop trace supplied on 2026-11-27 was inspected in place, without modifying the parent test,
routes or pins:

`frontend\client\test-results\shared-context-space-Team--c1457-d-selection-survives-reload-desktop-entry\trace.zip`

The observed completed request is `GET /v1/team/method?...&byte_budget=262144`, status 200.
Its response contains:

```json
{
  "content": "先核对一手来源，再把事实与推断分开。",
  "bytes": 60,
  "total_bytes": 60,
  "truncated": false
}
```

That content is **54 UTF-8 bytes**, not 60. The request budget was correct; the original page called
`apiClient.get(path, signal)` with the signal in its declared second argument. No request-budget/
AbortSignal argument mismatch was found. `Invalid Team method byte budget` was the correct strict
rejection of the fixture's inconsistent content accounting, not an instruction to load latest.
The byte validator in `frontend\contract\team-tree.ts` was not relaxed or changed.

The same real UI read path is now isolated in the Team-owned
`frontend\workspace\src\surfaces\operations\team-method-read.ts`:

```typescript
readTeamMethod(client, ref, { signal, byteBudget = 262144 } = {})
```

`team-page.tsx` calls it as `readTeamMethod(apiClient, ref, { signal })`. Named options separate
the request budget from cancellation; the adapter preserves the strict response parser and
exact-returned-reference check. Its request budget must be an integer 0–1048576. The default wire
request remains exactly `byte_budget=262144`; no endpoint or response contract changed.

Four added focused tests exercise the exact function used by the page: default budget plus
separate AbortSignal forwarding, the valid 54-byte body and refusal to exceed the requested budget, strict rejection of the observed
60-byte malformed fixture, zero/invalid/signal-as-budget inputs, and a different returned native
generation. The combined Team frontend selection/contract/model suite now has **12 passing tests**.
Workspace/desktop-client typechecks and focused lint for `team-page.tsx` / `team-method-read.ts` also passed.
At that inspection no live-browser pass was claimed against the invalid fixture. The coordinator
subsequently confirmed on 2026-11-27 that the desktop Team case passed with real UTF-8 byte counts
and the explicit method-selection control; this browser rerun was coordinator-owned.

The parent-owned fixture should compute the counters, rather than hardcode them:

```typescript
const content = "先核对一手来源，再把事实与推断分开。";
const bytes = Buffer.byteLength(content, "utf8"); // 54; content bytes, not JSON envelope bytes
// Return {...card, content, bytes, total_bytes: bytes, truncated: false, text_only: true}.
```

### Which control selects a method?

- **Role card in the collection:** deliberately selects the stable business object,
  `obj=role:evidence`, without `method_ref`. Its object view reads that responsibility's current
  accepted method reference. This is not an explicit generation-pinned method selection.
- **Method result in “查找做法”:** explicitly selects a method by calling
  `open(method.role, method.ref)`, so the URL includes both `obj` and `method_ref`. To distinguish it
  from the similarly titled Role card, the button now has the accessible name
  **`查看方法「证据复核方法」（evidence）`** for the supplied fixture.
- **An individual Skill under the role object:** its disclosure summary explicitly selects that
  native method reference and updates `method_ref`.

The parent test can select the intended collection method control unambiguously:

```typescript
await page.getByRole("button", {
  name: "查看方法「证据复核方法」（evidence）",
  exact: true,
}).click();
```

Using `getByText("证据复核方法")` does not distinguish the Role card from the method result and can
depend on which asynchronous list is already rendered. A default Role-card navigation need not
be forced to carry `method_ref`; explicit method selection should carry it and survive reload.
The parent test and its fixture were not edited by this owner.

## 12. Team SQL authority: formal initialization and HTTP fixture correction

The coordinator's final managed-HTTP trace identified
`SqlStorageError("Team authority is not explicitly activated")` from
`oc_app\modules\team\adapters\sql_state.py`, `TeamState.require_active`.
Source inspection confirms that this guard requires the existing Team owner activation marker;
creating all SQL tables is not equivalent to activating every owner's authority.
This is the identified fixture-readiness error, **not an inferred Windows cleanup failure**.

### Formal production fresh-init wiring already exists

No production owner-wiring gap was found in the current native fresh-install path:

1. `deployment\native\control.py` — `create()` calls `_activate_sql()`;
   `_prepare_runtime()` also invokes that SQL lifecycle before graph preparation.
2. The fresh `_activate_sql()` path runs `oc_app.hosts.cli.storage_sql init`, then explicit
   `storage_sql activate --mode fresh ... --approved`.
3. Before writing the Native SQL activation marker, it runs
   **`python -m deployment.personal_owner_bootstrap`** as an internal core command.
4. `deployment\personal_owner_bootstrap.py` declares
   **`PERSONAL_SQL_OWNERS = ("account", "team")`**. Its
   `activate_personal_sql_owners()` checks the initialized runtime, then explicitly calls
   `initialize_empty(dataset=dataset, factory=runtime.relational)` for each owner.
5. `oc_app\bootstrap\owner_import.py` — public
   **`initialize_empty(*, dataset, factory)`** performs
   `plan(empty=True) → apply(approved_plan_digest=plan.digest) →
   activate(approved_plan_digest=plan.digest, writers_frozen=True)`.
   Apply checks data equivalence and sets the verified marker before activation. Native
   initialization only writes its completion marker after the owner-bootstrap command succeeds.

Runtime construction and ordinary reads deliberately do not activate owner authorities.
Existing nonempty/incomplete installations require their reviewed owner lifecycle; they must not
be “fixed” by automatically treating their Team data as empty.

### Exact public fixture initialization

`oc_app\tests\account_sql_fixture.py:account_store()` currently does:

```python
runtime.initialize()  # complete registered SQL schema
initialize_empty(dataset="account", factory=runtime.relational)
```

It does **not** activate Team. For the coordinator-owned managed-HTTP fixture, after that helper
returns and before the first Team-backed HTTP/MCP request, use the same target database factory:

```python
from oc_app.bootstrap.owner_import import initialize_empty

store = account_store(database_path)  # existing helper: schemas + Account authority
initialize_empty(dataset="team", factory=store.factory)
# Then construct/use the managed HTTP services against this same database.
```

If services are already constructed against that database, the equivalent exact call is:

```python
initialize_empty(dataset="team", factory=services.relational)
```

Run this setup outside an open Account/other-owner SQL transaction. Do not initialize a different
default/environment database, manually insert an authority row, or rerun Account empty
initialization after the fixture has already created Account users.

For a wholly fresh combined fixture without `account_store`, the explicit order is:

```python
from oc_app.bootstrap.storage import storage_runtime
from oc_app.bootstrap.owner_import import initialize_empty

runtime = storage_runtime(database_path)
runtime.initialize()
for dataset in ("account", "team"):
    initialize_empty(dataset=dataset, factory=runtime.relational)
# Only then seed fixture business rows and issue the first managed request.
```

Where a fixture uses the catalog-backed SQL lifecycle, its explicit storage activation must also
already be complete, as in the formal native sequence above. The existing
`oc_app.tests.team_sql_fixture.initialize()` uses the same public Team activation call for
Team-only fixtures.

### Freeze and scope

The governance-capable roster request reads pending candidates from the Team draft owner, so an
inactive Team authority must remain an explicit unavailable failure; it must not be swallowed into
an empty candidate list. `require_ready` / `TeamState.require_active` were not relaxed.

This confirmation changed **only this report**. No production/source wiring correction was
necessary; no SQL activation/migration was executed here, no parent `test_graph_http.py` edit was
made, and no unrelated tests were rerun. The coordinator owns adding the fixture call and rerunning
`ManagedHttpJourneyTests.test_real_team_project_type_assignment_material_and_domain_denial`.
Team source, program bodies and pins remain frozen.
