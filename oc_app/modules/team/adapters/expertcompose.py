"""Project an immutable ExpertNet Blueprint into OC's existing Team DTO port."""

from __future__ import annotations

import hashlib
import json
import time
from copy import deepcopy
from collections.abc import Callable
from pathlib import Path
from threading import Lock
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from ..api.types import HandDescriptor, McpBindingDescriptor, ProfileDescriptor


class ExpertNetProfileCatalog:
    """Compatibility adapter; it does not import ExpertCompose or Contexture."""

    def __init__(
        self,
        *,
        blueprint: Callable[[], dict[str, Any]],
        hands: Callable[[], tuple[HandDescriptor, ...]],
    ) -> None:
        self._blueprint = blueprint
        self._hands = hands

    def profiles(self) -> tuple[ProfileDescriptor, ...]:
        profiles, _profile_bodies, _skill_bodies = self._projection()
        return profiles

    def hands(self) -> tuple[HandDescriptor, ...]:
        return self._hands()

    def profile_body(self, name: str) -> bytes | None:
        _profiles, bodies, _skill_bodies = self._projection()
        value = bodies.get(name)
        return value.encode("utf-8") if value is not None else None

    def skill_body(self, name: str) -> bytes | None:
        _profiles, _profile_bodies, bodies = self._projection()
        value = bodies.get(name)
        return value.encode("utf-8") if value is not None else None

    def _projection(
        self,
    ) -> tuple[tuple[ProfileDescriptor, ...], dict[str, str], dict[str, str]]:
        value = self._blueprint()
        if value.get("schema_version") != 1 or not isinstance(value.get("roots"), list):
            raise ValueError("ExpertCompose Blueprint schema_version 1 is required")
        team = next(
            (row for row in value["roots"] if isinstance(row, dict) and row.get("name") == "team"),
            None,
        )
        if team is None:
            raise ValueError("ExpertNet Blueprint does not contain the team root")
        profiles: list[ProfileDescriptor] = []
        profile_bodies: dict[str, str] = {}
        skill_bodies: dict[str, str] = {}
        for role in _roles(team):
            annotations = role.get("annotations") or {}
            if not isinstance(annotations, dict) or "oc.profile_name" not in annotations:
                continue
            name = _text(annotations, "oc.profile_name")
            skills = role.get("skills") or []
            if not isinstance(skills, list):
                raise ValueError(f"ExpertNet Role {name!r} has invalid Skills")
            skill_names = []
            for skill in skills:
                if not isinstance(skill, dict):
                    raise ValueError(f"ExpertNet Role {name!r} has invalid Skill content")
                skill_name = str(skill.get("name") or "")
                instructions = str(skill.get("instructions") or "")
                if not skill_name or not instructions:
                    raise ValueError(f"ExpertNet Role {name!r} has an incomplete Skill")
                skill_names.append(skill_name)
                previous = skill_bodies.setdefault(skill_name, instructions)
                if previous != instructions:
                    raise ValueError(f"ExpertNet Skill {skill_name!r} has conflicting bodies")
            bindings = tuple(
                McpBindingDescriptor(
                    binding_id=_text(item, "binding_id"),
                    target=_text(item, "target"),
                    route=_text(item, "route"),
                    role_ref=_text(item, "role_ref"),
                    contract_digest=_text(item, "contract_digest"),
                    tool_count=_integer(item, "tool_count"),
                    exposure=_text(item, "exposure"),
                    required=bool(item.get("required", False)),
                )
                for item in _dict_list(annotations, "oc.mcp_bindings")
            )
            instructions = str(role.get("instructions") or "")
            if not instructions:
                raise ValueError(f"ExpertNet Role {name!r} has no instructions")
            profile_bodies[name] = instructions
            profiles.append(ProfileDescriptor(
                name=name,
                hand=_text(annotations, "oc.hand"),
                project=_text(annotations, "oc.project", "*"),
                division=_text(annotations, "oc.division", ""),
                model=_text(annotations, "oc.model", ""),
                description=str(role.get("description") or ""),
                fallback_hands=_strings(annotations, "oc.fallback_hands"),
                skills=tuple(skill_names),
                connectors=_strings(annotations, "oc.connectors"),
                mcp_bindings=bindings,
                plugins=_strings(annotations, "oc.plugins"),
                is_orchestrator=bool(annotations.get("oc.is_orchestrator", False)),
                compatible_harnesses=_strings(annotations, "oc.compatible_harnesses"),
            ))
        if not profiles:
            raise ValueError("ExpertNet Blueprint contains no OC Profile projections")
        return tuple(profiles), profile_bodies, skill_bodies


def published_blueprint_loader(manifest_path: Path | str) -> Callable[[], dict[str, Any]]:
    """Resolve a local published release without exposing its database."""

    path = Path(manifest_path).expanduser().resolve()

    def load() -> dict[str, Any]:
        manifest = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(manifest, dict) or manifest.get("status") != "published":
            raise ValueError("ExpertCompose release manifest must be published")
        artifact = Path(str(manifest.get("artifact_path") or "")).expanduser().resolve()
        blueprint_path = artifact / "expert-blueprint.json"
        blueprint = json.loads(blueprint_path.read_text(encoding="utf-8"))
        if not isinstance(blueprint, dict):
            raise ValueError("ExpertCompose release Blueprint must be a JSON object")
        if blueprint.get("blueprint_id") != manifest.get("blueprint_id"):
            raise ValueError("ExpertCompose release and Blueprint identity do not match")
        return blueprint

    return load


class ExpertComposeUnavailableError(RuntimeError):
    """The configured ExpertCompose service did not return a usable release."""


def expertcompose_catalog_loader(
    *,
    base_url: str,
    release_id: str,
    scope_refs: tuple[str, ...],
    token: str = "",
    timeout: float = 5.0,
    retries: int = 2,
) -> Callable[[], dict[str, Any]]:
    """Load and cache one immutable, Scope-selected release over HTTP."""

    root = base_url.strip().rstrip("/")
    if not root.startswith(("http://", "https://")):
        raise ValueError("ExpertCompose URL must use http or https")
    if not release_id.startswith("rel_"):
        raise ValueError("ExpertCompose release_id is invalid")
    if not scope_refs:
        raise ValueError("at least one ExpertCompose scope_ref is required")
    if timeout <= 0 or timeout > 120:
        raise ValueError("ExpertCompose timeout must be within 0..120 seconds")
    if retries < 0 or retries > 5:
        raise ValueError("ExpertCompose retries must be within 0..5")
    query = urlencode([("scope_ref", item) for item in scope_refs])
    endpoint = f"{root}/v1/releases/{quote(release_id, safe='')}/catalog?{query}"
    cached: dict[str, Any] | None = None
    lock = Lock()

    def load() -> dict[str, Any]:
        nonlocal cached
        with lock:
            if cached is None:
                cached = _fetch_catalog(
                    endpoint,
                    release_id=release_id,
                    token=token,
                    timeout=timeout,
                    retries=retries,
                )
            return deepcopy(cached)

    return load


def _fetch_catalog(
    endpoint: str,
    *,
    release_id: str,
    token: str,
    timeout: float,
    retries: int,
) -> dict[str, Any]:
    headers = {"Accept": "application/json", "X-ExpertCompose-Actor": "one-creator"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    for attempt in range(retries + 1):
        try:
            with urlopen(Request(endpoint, headers=headers), timeout=timeout) as response:
                value = json.loads(response.read())
            return _verified_catalog(value, release_id)
        except HTTPError as error:
            if error.code in {401, 403}:
                raise PermissionError(
                    "ExpertCompose denied the configured ScopeBinding"
                ) from error
            if error.code == 404:
                raise FileNotFoundError("ExpertCompose release does not exist") from error
            if error.code < 500 or attempt == retries:
                raise ExpertComposeUnavailableError(
                    f"ExpertCompose catalog request failed with HTTP {error.code}"
                ) from error
        except (URLError, TimeoutError, OSError) as error:
            if attempt == retries:
                raise ExpertComposeUnavailableError(
                    "ExpertCompose catalog service is unavailable"
                ) from error
        if attempt < retries:
            time.sleep(min(0.05 * (2**attempt), 0.2))
    raise ExpertComposeUnavailableError("ExpertCompose catalog service is unavailable")


def _verified_catalog(value: Any, release_id: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError("ExpertCompose catalog response must be an object")
    release = value.get("release")
    blueprint = value.get("blueprint")
    if not isinstance(release, dict) or not isinstance(blueprint, dict):
        raise ValueError("ExpertCompose catalog response is incomplete")
    if release.get("release_id") != release_id or release.get("status") != "published":
        raise ValueError("ExpertCompose catalog returned the wrong release")
    if blueprint.get("blueprint_id") != release.get("blueprint_id"):
        raise ValueError("ExpertCompose release and Blueprint identity do not match")
    expected = value.get("catalog_sha256")
    if not isinstance(expected, str) or not _constant_time_equal(
        _blueprint_sha256(blueprint), expected
    ):
        raise ValueError("ExpertCompose catalog Blueprint digest does not match")
    return blueprint


def _blueprint_sha256(blueprint: dict[str, Any]) -> str:
    semantic = deepcopy(blueprint)
    semantic.pop("status", None)
    semantic.pop("created_at", None)
    for binding in semantic.get("tool_bindings", []):
        if isinstance(binding, dict):
            binding.pop("reviewed_at", None)
    raw = json.dumps(semantic, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


def _constant_time_equal(actual: str, expected: str) -> bool:
    import hmac

    return hmac.compare_digest(actual, expected)


def _roles(root: dict[str, Any]):
    children = root.get("children") or []
    if not isinstance(children, list):
        raise ValueError("ExpertNet Role children must be a list")
    for child in children:
        if not isinstance(child, dict):
            raise ValueError("ExpertNet child Role must be an object")
        yield child
        yield from _roles(child)


def _text(value: dict[str, Any], key: str, default: str | None = None) -> str:
    item = value.get(key, default)
    if not isinstance(item, str) or (default is None and not item):
        raise ValueError(f"ExpertNet annotation {key!r} must be a non-empty string")
    return item


def _strings(value: dict[str, Any], key: str) -> tuple[str, ...]:
    rows = value.get(key, [])
    if not isinstance(rows, list) or any(not isinstance(item, str) for item in rows):
        raise ValueError(f"ExpertNet annotation {key!r} must be a string list")
    return tuple(rows)


def _dict_list(value: dict[str, Any], key: str) -> tuple[dict[str, Any], ...]:
    rows = value.get(key, [])
    if not isinstance(rows, list) or any(not isinstance(item, dict) for item in rows):
        raise ValueError(f"ExpertNet annotation {key!r} must be an object list")
    return tuple(rows)


def _integer(value: dict[str, Any], key: str) -> int:
    item = value.get(key)
    if type(item) is not int:
        raise ValueError(f"ExpertNet annotation {key!r} must be an integer")
    return item


__all__ = [
    "ExpertComposeUnavailableError",
    "ExpertNetProfileCatalog",
    "expertcompose_catalog_loader",
    "published_blueprint_loader",
]
