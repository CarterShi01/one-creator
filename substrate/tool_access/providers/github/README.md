# GitHub MCP provider

The official GitHub MCP server runs as a private Streamable HTTP leaf for
agentgateway. OC and its Hands never receive the GitHub PAT. The container is
pinned by digest and exposes only the 15 upstream tools used by OC's 20 curated
Team tools; agentgateway applies the same exact allow-list again.

The official HTTP server consumes the caller's Bearer token, so
`GITHUB_PERSONAL_ACCESS_TOKEN` is held by the agentgateway deployment and
injected only on this backend target. It is not an environment variable of the
leaf container. After upgrading the image, recapture `github-mcp.json`, review
schema drift, regenerate the gateway config, and redeploy OC as one reviewed
change.
