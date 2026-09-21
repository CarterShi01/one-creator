# Tool Access Gateway

Shared MCP ingress and routing substrate. This directory owns its pinned runtime
descriptor, static routes, configuration generator, smoke test and recovery path.
OC App consumes the gateway contract; Ops only selects the unit and supplies
environment bindings.

## Ownership and route contract

- Team `McpBinding` declarations own logical binding IDs, Role references and
  frozen tool contracts.
- `targets.yaml` owns deployment endpoints and outbound credential references.
- `static-routes.yaml` owns routes that are not Team bindings, such as `/cto`.
- `tools/architecture/generate_gateway_config.py` joins those sources into
  `config.yaml`; generated routes are stable `/bindings/<binding-id>` routes,
  contain exactly one target, require `OC_GATEWAY_TOKEN`, and authorize exactly
  the tools in the frozen contract.
- Secrets are supplied by the deployment environment. They do not belong in a
  Team profile, contract snapshot, generated config literal or Cockpit response.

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

Backend credentials are independent and may be absent without preventing the
gateway from starting. Agentgateway 1.3.1 rejects an empty `backendAuth` key, so
Compose substitutes the non-secret `oc-unconfigured-no-credential` sentinel for
an absent backend credential. The upstream rejects that deliberately invalid
Bearer, the OC binding becomes unavailable, and unrelated routes remain live.
The sentinel grants no access and is never a substitute for provisioning a real
credential.
For the production Cointent binding, provision the existing token without
printing it:

```bash
set -o pipefail
ssh beijing-idea-factory \
  'sed -n "s/^COINTENT_MCP_TOKEN=//p" "$HOME/cointent/.env"' \
  | uv run python ops/deploy/provision_external_tools.py \
      --env-file .env --cointent-token-stdin
```

The production functional probe initializes `/bindings/playwright` with the
same bearer. A leaf being down is visible in OC System → Connections → External
Tools and does not prevent OC core startup. Contract drift is fail-closed: sync
and review the real upstream contract, regenerate the proxy and gateway config,
then deploy them together.

GitHub is a private official HTTP leaf in the core stack, pinned to
`github-mcp-server` v1.12.2 by image digest. It enables only the 15 wire tools
frozen in the `github-mcp` contract. The official HTTP leaf authenticates each
request with a GitHub Bearer, so agentgateway holds
`GITHUB_PERSONAL_ACCESS_TOKEN` and injects it only for that target. Cointent uses
the same backend-auth mechanism against an externally operated leaf.
