# Tool Access Gateway

Shared MCP ingress and routing substrate. This directory owns its pinned runtime
descriptor, static routes, configuration generator, smoke test and recovery path.
Ops only selects the unit and supplies environment bindings.

## What it routes now

OC App no longer forwards Team Tools through this gateway: Team's external MCP
bindings (`/bindings/<binding-id>` routes for context7, github-mcp, playwright,
cointent and the three remote-Windows servers), OC's gateway channel and the
binding deployment targets were removed in 2026-11. The gateway keeps only the
routes in `static-routes.yaml` (such as `/cto`), whose consumers are not Team
Profiles.

- `static-routes.yaml` owns every route.
- `tools/architecture/generate_gateway_config.py` renders them into
  `config.yaml`.
- Secrets are supplied by the deployment environment. They do not belong in a
  generated config literal or Cockpit response.

Regenerate and verify without contacting a leaf:

```bash
uv run python tools/architecture/generate_gateway_config.py \
  --out substrate/tool_access/gateway/config.yaml
uv run python tools/architecture/generate_gateway_config.py \
  --out substrate/tool_access/gateway/config.yaml --check
```

Start the pinned gateway after setting a non-empty bearer token:

```bash
OC_GATEWAY_TOKEN='replace-with-deployment-secret' \
docker compose -f substrate/tool_access/gateway/docker-compose.agentgateway.yml up -d
```

System → Connections → External Tools in OC shows an empty list: there are no
Team bindings to observe.
