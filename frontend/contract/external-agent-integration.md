# Product / external Agent integration contract

Cockpit and OC App do not depend on a default assistant or Agent Runtime. External Agents initiate
authenticated OC MCP/HTTP connections; their model, Session, Workspace, MCP, Connector, credentials
and native UI stay outside Core.

## Product invariants

- `GET /v1/resident/providers` and connections return provider-neutral reported facts. Empty,
  unavailable, partial and stale are distinct; no source UI or private Home is inferred.
- `agent-reported` providers never receive fabricated start/pause/stop support. A requested desired
  state remains requested until a matching ack/observation arrives.
- Information, Schedule, Team, Project and Work accept ordinary authorized Agent calls. They do not
  construct a fixed Agent, choose a model, connect an external MCP or fall back to a supplier endpoint.
- The product has no native transcript relay. The OC App human API (`/v1`) has no assistant,
  notebook-assistant or team-ops-assistant chat routes; the retired Panel `/api/assistant/**`,
  `/api/notebook-assistant/**` and `/api/team/ops/assistant/**` paths are not product contracts.
- Team Tool declarations provide purpose, conditions, expected evidence and security guidance only.
  Live MCP endpoint, credential, proxy Session and health worker belong to the Agent.
- Distribution publishes generic OC clients. Supplier-specific Agent packages, images, UI, Homes and
  migration tools use their own release and rollback boundary.
- Remote desktop Agents discover the OC instance's OAuth authority from `/mcp`, use Authorization
  Code + PKCE and receive an `oc:mcp` resource-bound credential. OAuth client/code/refresh records
  are Account identity-boundary facts, not Agent presence, heartbeat or runtime state.

## Environment and artifacts

Core uses its existing OC endpoint, Account identity and storage inputs. It has no supplier Agent
URL/key/engine variable and never mounts an Agent Home. Product source selection, image, installer,
Marketplace bundle, startup catalog, owner matrix and generated Compose must remain valid when every
supplier-specific Agent directory is physically absent.

Historical provider cutover evidence belongs to the corresponding external Agent package, not this
current product contract.
