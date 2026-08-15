"""Read-only HTTP publication of this Brain instance's client manifest."""
from __future__ import annotations

import json

from starlette.responses import Response

from surface_client_manifest import build_client_manifest


def register(mcp, registry):
    @mcp.custom_route("/mcp-client-manifest", methods=["GET"])
    async def _manifest(_request):  # noqa: ANN001
        manifest = build_client_manifest(registry)
        body = json.dumps(manifest, ensure_ascii=False, sort_keys=True,
                          separators=(",", ":")).encode("utf-8")
        return Response(body, media_type="application/json",
                        headers={"ETag": str(manifest["content_digest"])})


__all__ = ["register"]
