"""Acquire and verify the exact signed Personal release embedded in a desktop candidate."""

from __future__ import annotations

import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

REPOSITORY = Path(__file__).resolve().parents[1]
if str(REPOSITORY) not in sys.path:
    sys.path.insert(0, str(REPOSITORY))

from deployment.acquire import acquire_release_url  # noqa: E402
from deployment.signature import (  # noqa: E402
    RELEASE_KEY_ID,
    SIGNATURE_ALGORITHM,
    SIGNATURE_AUTHORITY,
)


def verify_release_inputs(
    release_inputs: Path,
    *,
    acquire: Callable[..., tuple[Any, dict[str, Any]]] = acquire_release_url,
) -> dict[str, Any]:
    release_inputs = release_inputs.resolve(strict=True)
    metadata_path = release_inputs / "personal-release.json"
    if not metadata_path.is_file() or metadata_path.is_symlink():
        raise ValueError("Desktop candidate Personal release metadata is unavailable.")
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="oc-desktop-personal-release-") as raw:
        root = Path(raw)
        os.chmod(root, 0o700)
        release, signature = acquire(
            metadata["releaseUrl"], root / "release", apply=True,
        )
        if signature.get("verified") is not True:
            raise ValueError("Desktop candidate Personal release signature is not verified.")
        if (
            signature.get("authority") != SIGNATURE_AUTHORITY
            or signature.get("algorithm") != SIGNATURE_ALGORITHM
            or signature.get("key_id") != RELEASE_KEY_ID
        ):
            raise ValueError("Desktop candidate Personal release has an unexpected signing authority.")
        if release.version != metadata.get("installerVersion"):
            raise ValueError("Desktop candidate Personal release version differs from its installer metadata.")
        receipt = {
            "schema": "oc.desktop-personal-release-verification/2",
            "verified_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "release_url": metadata["releaseUrl"],
            "release_id": release.release_id,
            "version": release.version,
            "manifest_sha256": release.manifest_sha256,
            "signature_authority": SIGNATURE_AUTHORITY,
            "signature_algorithm": SIGNATURE_ALGORITHM,
            "signature_key_id": RELEASE_KEY_ID,
        }
    output = release_inputs / "personal-release-verification.json"
    with output.open("x", encoding="utf-8") as destination:
        json.dump(receipt, destination, ensure_ascii=False, indent=2, sort_keys=True)
        destination.write("\n")
    os.chmod(output, 0o600)
    return receipt


def main() -> int:
    try:
        receipt = verify_release_inputs(Path(__file__).resolve().parent / "release-inputs")
    except (KeyError, OSError, RuntimeError, ValueError) as error:
        print(f"FAIL: verify desktop Personal release: {error}", file=sys.stderr)
        return 1
    print(f"Verified signed Personal release {receipt['release_id']} for the desktop candidate.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
