"""Invoke an explicitly owner-configured public operation; never an OC worker."""
import os
import sys
from hermes.mcp_client import MCPClient


def main():
    if sys.argv[1:] != ["idea-top3-message"]:
        return 2
    ref = os.environ.get("HERMES_IDEA_TOP3_REF", "")
    if not ref:
        print('{"status":"blocked","reason":"public operation ref not configured"}')
        return 2
    try:
        MCPClient(os.environ["OC_MCP_URL"], os.environ["OC_TOKEN"],
                  selection="automation,project,work").invoke(ref, {})
    except Exception:
        print('{"status":"blocked","reason":"public MCP operation failed"}')
        return 1
    print('{"status":"completed","evidence":"public MCP operation returned"}')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())