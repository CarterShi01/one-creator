#!/usr/bin/env python3
"""Explicit OC Agent launches observe one canonical workspace root."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path

from distribution.client.workspace_observation import (
    observe_current_workspace,
    resolve_workspace,
)


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-workspace-") as temporary:
        base = Path(temporary)
        client = base / "client"
        (client / "credentials").mkdir(parents=True)
        (client / "app-base-url").write_text("https://oc.example.test\n")
        (client / "machine-ref").write_text("machine://singapore-2\n")
        (client / "credentials" / "client-device").write_text("device-token\n")
        for path in (client / "app-base-url", client / "machine-ref",
                     client / "credentials" / "client-device"):
            os.chmod(path, 0o600)

        project = base / "algorithm_practice"
        nested = project / "src" / "algorithms"
        nested.mkdir(parents=True)
        (project / ".git").mkdir()
        assert resolve_workspace(nested).root == project.resolve()

        seen: dict[str, object] = {}
        expected_ref = "workspace://" + hashlib.sha256(
            f"machine://singapore-2\0{project.resolve()}".encode(),
        ).hexdigest()[:32]

        def transport(request, timeout: float):
            body = json.loads(bytes(request.data or b"{}"))
            seen.update(url=request.full_url, authorization=request.get_header("Authorization"),
                        timeout=timeout, body=body)
            return 200, json.dumps({"created": True, "workspace": {
                **body, "workspace_ref": expected_ref,
            }}).encode()

        result = observe_current_workspace(
            nested, client_root=client, transport=transport,
            runtime_host_resolver=lambda registry: "host-singapore-2",
        )
        assert result["root"] == str(project.resolve()) and result["project"] is None
        assert seen["url"] == "https://oc.example.test/v1/workspaces/observe"
        assert seen["authorization"] == "Bearer device-token"
        assert seen["body"]["workspace"] == str(project.resolve())
        assert seen["body"]["provider_host_ref"] == "host-singapore-2"
        assert seen["body"]["root_fingerprint"] == hashlib.sha256(
            str(project.resolve()).encode(),
        ).hexdigest()
        # A development Machine without the Omnigent Host still observes its root.
        os.environ.pop("OC_OMNIGENT_SERVER_URL", None)
        observe_current_workspace(nested, client_root=client, transport=transport)
        assert seen["body"]["provider_host_ref"] is None

        (project / ".oc").mkdir()
        (project / ".oc" / "project").write_text("algorithm-practice\n")
        bound = resolve_workspace(nested)
        assert bound.root == project.resolve() and bound.slug == "algorithm-practice"
    print("workspace observation: OC binding, Git fallback and client credential pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
