"""OC Client-owned issuance and private custody of Runner credentials."""

from __future__ import annotations

import argparse
import json
import re
import urllib.error
import urllib.request

from distribution.client.connection import ConnectionRegistry
from distribution.client.state import ClientLayout
from distribution.client.state.layout import atomic_private_write


RUNNER_ID = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9._:-]{0,46}[A-Za-z0-9])?$")
PROJECT = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")


def authorize(*, runner_id: str, projects: list[str], layout: ClientLayout | None = None) -> dict:
    selected = (layout or ClientLayout.resolve()).ensure()
    if not RUNNER_ID.fullmatch(runner_id):
        raise ValueError("invalid runner id")
    project_list = sorted(set(projects))
    if not project_list or any(not PROJECT.fullmatch(item) for item in project_list):
        raise ValueError("at least one valid project slug is required")
    try:
        base = (selected.root / "app-base-url").read_text(encoding="utf-8").strip().rstrip("/")
        session = ConnectionRegistry(selected).token("client-device")
    except FileNotFoundError as error:
        raise RuntimeError("OC Client login is incomplete; run /oc repair") from error
    request = urllib.request.Request(
        base + "/v1/account/runner-credentials",
        data=json.dumps({"label": runner_id, "projects": project_list},
                        separators=(",", ":")).encode(),
        headers={"Authorization": "Bearer " + session,
                 "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            result = json.loads(response.read())
    except urllib.error.HTTPError as error:
        if error.code in {401, 403}:
            raise RuntimeError("OC Client login expired; run /oc repair") from error
        raise RuntimeError(f"Runner authorization failed ({error.code})") from error
    token = str(result.pop("token", ""))
    if not token:
        raise RuntimeError("Runner authorization returned no credential")
    atomic_private_write(selected.root / "credentials" / "runner-token",
                         (token + "\n").encode())
    index_path = selected.root / "credentials" / "index.json"
    try:
        index = json.loads(index_path.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        index = {"schema": "oc.client-credentials/1", "credentials": {}}
    index.setdefault("credentials", {})["runner"] = {"kind": "runner", "label": runner_id}
    atomic_private_write(index_path, (json.dumps(index, indent=2, sort_keys=True) + "\n").encode())
    return {"schema": "oc.client.runner-authorization/1", "runner_id": runner_id,
            "projects": project_list, "authorized": True}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="oc runner authorize")
    parser.add_argument("--runner-id", required=True)
    parser.add_argument("--project", action="append", required=True)
    args = parser.parse_args(argv)
    print(json.dumps(authorize(runner_id=args.runner_id, projects=args.project),
                     ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
