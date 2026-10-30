"""Static release contract for the immutable Personal OC App image."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

_REPOSITORY = Path(__file__).resolve().parents[1]
if str(_REPOSITORY) not in sys.path:
    sys.path.insert(0, str(_REPOSITORY))

IMAGE_CONTRACT_SCHEMA = "contextoctopus.personal-image-contract/1"
_BASE = (
    "python:3.12.12-slim-bookworm@"
    "sha256:593bd06efe90efa80dc4eee3948be7c0fde4134606dd40d8dd8dbcade98e669c"
)
_DIRECT = {
    "anyio": "4.14.2",
    "cryptography": "50.0.0",
    "httpx2": "2.12.0",
    "jsonschema": "4.26.0",
    "kanboard": "1.1.8",
    "mcp": "2.1.1",
    "mcp-types": "2.1.1",
    "pydantic": "2.13.4",
    "pyyaml": "6.0.3",
    "uvicorn": "0.52.4",
}
_FORBIDDEN_PACKAGES = {
    "omnigent", "prefect", "pywebpush", "skillopt", "skillopt-sleep",
}
_PACKAGE = re.compile(r"^([A-Za-z0-9_.-]+)==([^ \\\n]+)(?: \\\n|$)", re.MULTILINE)
_HASH = re.compile(r"--hash=sha256:[0-9a-f]{64}")


class PersonalImageContractError(ValueError):
    """The Personal image inputs are incomplete or provider-contaminated."""


def _normalized(value: str) -> str:
    return re.sub(r"[-_.]+", "-", value).lower()


def _requirements(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8")
    matches = list(_PACKAGE.finditer(text))
    if not matches:
        raise PersonalImageContractError("Personal dependency lock is empty")
    result: dict[str, str] = {}
    for index, match in enumerate(matches):
        name = _normalized(match.group(1))
        if name in result:
            raise PersonalImageContractError("Personal dependency lock has a duplicate")
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        if not _HASH.search(text, match.end(), end):
            raise PersonalImageContractError("Personal dependency is not hash-locked")
        result[name] = match.group(2)
    return result


def validate_personal_image(repository_root: Path) -> dict[str, Any]:
    """Validate immutable inputs without building or contacting a registry."""

    from ops.source_manager import load_locks

    root = repository_root.resolve()
    dockerfile = root / "deployment" / "personal" / "oc-app.Dockerfile"
    lockfile = root / "deployment" / "personal" / "requirements.lock"
    source = dockerfile.read_text(encoding="utf-8")
    if f"ARG PYTHON_IMAGE={_BASE}" not in source:
        raise PersonalImageContractError("Personal Python base is not digest-pinned")
    if source.count("FROM ${PYTHON_IMAGE}") != 2:
        raise PersonalImageContractError("Personal image must use one pinned base authority")
    for required in (
        "--require-hashes", "--only-binary=:all:",
        "ARG PIP_INDEX_URL=https://pypi.org/simple",
        "OC_RUNTIME_PROFILE=personal", "USER 10001:10001",
        'ENTRYPOINT ["python", "-m", "oc_app.hosts.service.main"]',
    ):
        if required not in source:
            raise PersonalImageContractError("Personal image contract is incomplete")
    lowered = source.lower()
    for forbidden in (
        "copy hermes", "copy vendor/omnigent", "copy vendor/contexture",
        "prefect==", "skillopt==", "git clone", "apt-get", "curl ",
    ):
        if forbidden in lowered:
            raise PersonalImageContractError("Personal image contains a forbidden source")

    packages = _requirements(lockfile)
    for name, version in _DIRECT.items():
        if packages.get(name) != version:
            raise PersonalImageContractError(
                f"Personal direct dependency is not locked: {name}",
            )
    contaminated = sorted(set(packages) & _FORBIDDEN_PACKAGES)
    if contaminated:
        raise PersonalImageContractError("Personal dependency lock contains an optional provider")

    contexture = next(
        (item for item in load_locks("core") if item.id == "contexture"), None,
    )
    if contexture is None:
        raise PersonalImageContractError("Contexture source lock is missing")
    expected_source = f".gen/build-sources/contexture-{contexture.materialization_key[:16]}"
    if f"ARG CONTEXTURE_SOURCE={expected_source}" not in source:
        raise PersonalImageContractError("Personal Contexture source is not lock-bound")
    return {
        "schema": IMAGE_CONTRACT_SCHEMA,
        "ok": True,
        "base": _BASE,
        "dependency_count": len(packages),
        "direct_dependencies": dict(sorted(_DIRECT.items())),
        "contexture_commit": contexture.commit,
        "contexture_materialization_key": contexture.materialization_key,
        "optional_provider_packages": contaminated,
        "runtime_profile": "personal",
        "user": "10001:10001",
    }


__all__ = [
    "IMAGE_CONTRACT_SCHEMA", "PersonalImageContractError",
    "validate_personal_image",
]


def main(argv: list[str] | None = None) -> int:
    values = list(sys.argv[1:] if argv is None else argv)
    root = Path(values[0]) if values else _REPOSITORY
    try:
        result = validate_personal_image(root)
    except (OSError, PersonalImageContractError, ValueError) as error:
        print(json.dumps({
            "schema": IMAGE_CONTRACT_SCHEMA,
            "ok": False,
            "error": str(error),
        }, sort_keys=True))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
