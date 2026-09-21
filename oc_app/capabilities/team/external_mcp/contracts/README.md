# Team external MCP contracts

Each JSON file is a normalized, credential-free `initialize` + `tools/list`
snapshot.  It freezes the Team Tool graph at build time.  Runtime discovery is
used only to verify the digest; it never mutates the Contexture graph.

Refresh a contract only as an explicit onboarding or upgrade operation:

```bash
uv run python tools/team/sync_mcp_contract.py --sync \
  --binding-id a-win --url http://172.17.0.1:8951/mcp \
  --host-header 127.0.0.1:8951
```

Use `--check --binding-id <id>` in CI to regenerate in memory and verify that
the committed generated module is deterministic without contacting a server.
Snapshots never contain Authorization, Cookie, endpoint, or response content.

The curated GitHub snapshot was captured from the pinned official
`github-mcp-server` container in stdio mode with the same 15 `GITHUB_TOOLS`
listed in `substrate/tool_access/providers/github/compose.yaml`. A refresh must
pin the new image digest first and use that exact allow-list; do not capture the
server's default or `all` toolset. A real PAT is required only for the HTTP/live
call proof and must never be written into the snapshot command or output.
