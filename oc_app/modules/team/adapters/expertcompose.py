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

import yaml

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
    release_id: str = "",
    scope_refs: tuple[str, ...],
    token: str = "",
    timeout: float = 5.0,
    retries: int = 2,
) -> Callable[[], dict[str, Any]]:
    """Load a pinned release, or resolve the one enabled binding for a Scope."""

    root = base_url.strip().rstrip("/")
    if not root.startswith(("http://", "https://")):
        raise ValueError("ExpertCompose URL must use http or https")
    if release_id and not release_id.startswith("rel_"):
        raise ValueError("ExpertCompose release_id is invalid")
    if not scope_refs:
        raise ValueError("at least one ExpertCompose scope_ref is required")
    if timeout <= 0 or timeout > 120:
        raise ValueError("ExpertCompose timeout must be within 0..120 seconds")
    if retries < 0 or retries > 5:
        raise ValueError("ExpertCompose retries must be within 0..5")
    query = urlencode([("scope_ref", item) for item in scope_refs])
    endpoint = (
        f"{root}/v1/releases/{quote(release_id, safe='')}/catalog?{query}"
        if release_id
        else f"{root}/v1/catalog?{query}"
    )
    lock = Lock()

    def load() -> dict[str, Any]:
        with lock:
            value = _fetch_catalog(
                endpoint,
                release_id=release_id,
                token=token,
                timeout=timeout,
                retries=retries,
            )
            return deepcopy(value)

    return load


class ExpertComposeTeamWriter:
    """Send reviewed OC Draft content through the Blueprint release lifecycle."""

    def __init__(
        self,
        *,
        base_url: str,
        project_id: str,
        scope_ref: str,
        token: str = "",
        release_id: str = "",
        timeout: float = 5.0,
        retries: int = 2,
    ) -> None:
        self.root = base_url.strip().rstrip("/")
        if not self.root.startswith(("http://", "https://")):
            raise ValueError("ExpertCompose URL must use http or https")
        if not project_id or "/" in project_id:
            raise ValueError("ExpertCompose project_id is invalid")
        if not scope_ref:
            raise ValueError("ExpertCompose scope_ref is required")
        if release_id and not release_id.startswith("rel_"):
            raise ValueError("ExpertCompose release_id is invalid")
        if timeout <= 0 or timeout > 120:
            raise ValueError("ExpertCompose timeout must be within 0..120 seconds")
        if retries < 0 or retries > 5:
            raise ValueError("ExpertCompose retries must be within 0..5")
        self.project_id = project_id
        self.scope_ref = scope_ref
        self.token = token
        self.release_id = release_id
        self.timeout = timeout
        self.retries = retries
        self._lock = Lock()

    def submit(self, draft: dict[str, Any], *, actor: str) -> dict[str, Any]:
        with self._lock:
            base_release_id = self.release_id or self._current_release(actor)
            body_value = yaml.safe_load(str(draft.get("body") or ""))
            if not isinstance(body_value, dict):
                raise ValueError("Team Draft body must be a YAML mapping")
            change = {
                key: draft.get(key, "")
                for key in (
                    "kind", "name", "target_scope", "title", "reason", "effect",
                    "source", "idempotency_key", "body",
                )
            }
            change["body_value"] = body_value
            blueprint = self._request(
                "POST",
                f"/v1/projects/{quote(self.project_id, safe='')}/revisions",
                actor=actor,
                value={
                    "base_release_id": base_release_id,
                    "authorization": "OC-authorized Team governance submission",
                    "change": change,
                },
            )
            return {
                "project_id": self.project_id,
                "scope_ref": self.scope_ref,
                "base_release_id": base_release_id,
                "blueprint_id": _required_response_text(blueprint, "blueprint_id"),
                "version": blueprint.get("version"),
                "status": blueprint.get("status"),
            }

    def decide(
        self,
        value: dict[str, Any],
        *,
        decision: str,
        note: str,
        actor: str,
    ) -> dict[str, Any]:
        with self._lock:
            blueprint_id = _required_response_text(value, "blueprint_id")
            common = {"blueprint_id": blueprint_id}
            if decision != "approve":
                superseded = self._request(
                    "POST",
                    f"/v1/projects/{quote(self.project_id, safe='')}/supersede",
                    actor=actor,
                    value=common,
                )
                return {**value, "status": superseded.get("status")}

            path = f"/v1/projects/{quote(self.project_id, safe='')}"
            self._request("POST", path + "/build", actor=actor, value=common)
            evaluation = self._request(
                "POST", path + "/evaluate", actor=actor, value=common
            )
            if evaluation.get("status") != "passed":
                raise ValueError("ExpertCompose evaluation refused the reviewed Team change")
            self._request(
                "POST", path + "/approve", actor=actor,
                value={**common, "note": note},
            )
            release = self._published_release(blueprint_id, actor)
            if release is None:
                release = self._request(
                    "POST", path + "/publish", actor=actor, value=common
                )
            release_id = _required_response_text(release, "release_id")
            if self.release_id:
                binding_id = ""
                activation = "manual"
            else:
                binding = self._replace_binding(
                    base_release_id=str(value.get("base_release_id") or ""),
                    release_id=release_id,
                    actor=actor,
                )
                binding_id = _required_response_text(binding, "binding_id")
                activation = "active"
            return {
                **value,
                "status": "published",
                "release_id": release_id,
                "binding_id": binding_id,
                "activation": activation,
            }

    def _current_release(self, actor: str) -> str:
        query = urlencode({"scope_ref": self.scope_ref})
        catalog = self._request("GET", f"/v1/catalog?{query}", actor=actor)
        release = catalog.get("release")
        if not isinstance(release, dict):
            raise ValueError("ExpertCompose Scope catalog has no release")
        return _required_response_text(release, "release_id")

    def _published_release(
        self, blueprint_id: str, actor: str
    ) -> dict[str, Any] | None:
        query = urlencode({"project_id": self.project_id})
        value = self._request("GET", f"/v1/releases?{query}", actor=actor)
        rows = value.get("releases")
        if not isinstance(rows, list):
            raise ValueError("ExpertCompose release response is invalid")
        return next(
            (
                row for row in rows
                if isinstance(row, dict)
                and row.get("blueprint_id") == blueprint_id
                and row.get("status") == "published"
            ),
            None,
        )

    def _replace_binding(
        self,
        *,
        base_release_id: str,
        release_id: str,
        actor: str,
    ) -> dict[str, Any]:
        query = urlencode({"scope_ref": self.scope_ref})
        listed = self._request("GET", f"/v1/scope-bindings?{query}", actor=actor)
        rows = listed.get("bindings")
        if not isinstance(rows, list):
            raise ValueError("ExpertCompose ScopeBinding response is invalid")
        current = [
            row for row in rows
            if isinstance(row, dict) and row.get("enabled") is True
        ]
        if len(current) == 1 and current[0].get("release_id") == release_id:
            return current[0]
        if len(current) != 1 or current[0].get("release_id") != base_release_id:
            raise ValueError("ExpertCompose ScopeBinding changed during Team review")
        selectors = current[0].get("role_selectors")
        if not isinstance(selectors, list) or any(
            not isinstance(item, str) for item in selectors
        ):
            raise ValueError("ExpertCompose ScopeBinding selectors are invalid")
        created = self._request(
            "POST", "/v1/scope-bindings", actor=actor,
            value={
                "scope_ref": self.scope_ref,
                "release_id": release_id,
                "role_selectors": selectors,
            },
        )
        try:
            self._request(
                "PATCH",
                "/v1/scope-bindings/" + quote(
                    _required_response_text(current[0], "binding_id"), safe=""
                ),
                actor=actor,
                value={
                    "enabled": False,
                    "expected_revision": current[0].get("revision"),
                },
            )
        except Exception:
            try:
                observed = self._request(
                    "GET",
                    f"/v1/scope-bindings?{query}&include_disabled=true",
                    actor=actor,
                ).get("bindings")
                if isinstance(observed, list):
                    old_id = _required_response_text(current[0], "binding_id")
                    new_id = _required_response_text(created, "binding_id")
                    old = next(
                        (row for row in observed
                         if isinstance(row, dict) and row.get("binding_id") == old_id),
                        None,
                    )
                    new = next(
                        (row for row in observed
                         if isinstance(row, dict) and row.get("binding_id") == new_id),
                        None,
                    )
                    if (
                        isinstance(old, dict) and old.get("enabled") is False
                        and isinstance(new, dict) and new.get("enabled") is True
                    ):
                        return created
            except Exception:
                pass
            try:
                self._request(
                    "PATCH",
                    "/v1/scope-bindings/" + quote(
                        _required_response_text(created, "binding_id"), safe=""
                    ),
                    actor=actor,
                    value={"enabled": False, "expected_revision": 1},
                )
            except Exception:
                pass
            raise
        return created

    def _request(
        self,
        method: str,
        path: str,
        *,
        actor: str,
        value: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        headers = {
            "Accept": "application/json",
            "X-ExpertCompose-Actor": actor or "one-creator",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        data = None
        if value is not None:
            data = json.dumps(value, ensure_ascii=False, sort_keys=True).encode()
            headers["Content-Type"] = "application/json"
        endpoint = self.root + path
        attempts = self.retries + 1 if method == "GET" else 1
        for attempt in range(attempts):
            try:
                request = Request(endpoint, data=data, headers=headers, method=method)
                with urlopen(request, timeout=self.timeout) as response:
                    result = json.loads(response.read())
                if not isinstance(result, dict):
                    raise ValueError("ExpertCompose response must be a JSON object")
                return result
            except HTTPError as error:
                if error.code in {401, 403}:
                    raise PermissionError("ExpertCompose denied Team governance") from error
                if error.code < 500 or attempt == attempts - 1:
                    detail = _http_error_detail(error)
                    raise ExpertComposeUnavailableError(
                        f"ExpertCompose request failed with HTTP {error.code}: {detail}"
                    ) from error
            except (URLError, TimeoutError, OSError) as error:
                if attempt == attempts - 1:
                    raise ExpertComposeUnavailableError(
                        "ExpertCompose governance service is unavailable"
                    ) from error
            if attempt < attempts - 1:
                time.sleep(min(0.05 * (2**attempt), 0.2))
        raise ExpertComposeUnavailableError("ExpertCompose governance service is unavailable")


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


def _verified_catalog(value: Any, release_id: str = "") -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError("ExpertCompose catalog response must be an object")
    release = value.get("release")
    blueprint = value.get("blueprint")
    if not isinstance(release, dict) or not isinstance(blueprint, dict):
        raise ValueError("ExpertCompose catalog response is incomplete")
    if (
        release.get("status") != "published"
        or release_id and release.get("release_id") != release_id
    ):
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


def _required_response_text(value: dict[str, Any], key: str) -> str:
    item = value.get(key)
    if not isinstance(item, str) or not item:
        raise ValueError(f"ExpertCompose response has no valid {key}")
    return item


def _http_error_detail(error: HTTPError) -> str:
    try:
        value = json.loads(error.read())
        if isinstance(value, dict):
            envelope = value.get("error")
            if isinstance(envelope, dict) and isinstance(envelope.get("message"), str):
                return str(envelope["message"])[:500]
    except (OSError, UnicodeError, json.JSONDecodeError):
        pass
    return str(error.reason)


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
    "ExpertComposeTeamWriter",
    "ExpertComposeUnavailableError",
    "ExpertNetProfileCatalog",
    "expertcompose_catalog_loader",
    "published_blueprint_loader",
]
