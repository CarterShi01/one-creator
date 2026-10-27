"""Deployment declarations for Agent Reported Resident providers.

The declaration contains no provider credential or transport endpoint.  It only
registers the stable Provider identity, its conservative offer catalog, the
freshness window, and the OC principals allowed to report evidence for it.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
import re

from ..application import ResidentProviderRegistration
from .reported import ReportedResidentProvider


ENV_NAME = "OC_RESIDENT_REPORTED_PROVIDERS_JSON"
_OFFER = re.compile(r"^[a-z][a-z0-9.-]{0,127}$")
_ALLOWED_FIELDS = frozenset({
    "id", "display_name", "offers", "ttl_seconds", "reporter_principal_ids",
})


@dataclass(frozen=True, slots=True)
class ReportedProviderConfiguration:
    registration: ResidentProviderRegistration
    reporter_principal_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ReportedProviderDeclaration:
    provider_id: str
    display_name: str
    offers: tuple[str, ...]
    ttl_seconds: int
    reporter_principal_ids: tuple[str, ...]


def _document(raw: str | None) -> list[dict]:
    source = str(raw or "").strip()
    if not source:
        return []
    try:
        value = json.loads(source)
    except json.JSONDecodeError as error:
        raise RuntimeError(f"{ENV_NAME} must be valid JSON") from error
    if not isinstance(value, list):
        raise RuntimeError(f"{ENV_NAME} must be a JSON array")
    if len(value) > 32:
        raise RuntimeError(f"{ENV_NAME} supports at most 32 providers")
    if any(not isinstance(item, dict) for item in value):
        raise RuntimeError(f"{ENV_NAME} entries must be JSON objects")
    return value


def reported_provider_declarations(
    raw: str | None = None,
) -> tuple[ReportedProviderDeclaration, ...]:
    """Parse and validate the cold deployment declaration exactly once."""
    rows = _document(os.environ.get(ENV_NAME) if raw is None else raw)
    result: list[ReportedProviderDeclaration] = []
    seen: set[str] = {"hermes"}
    for row in rows:
        unknown = set(row) - _ALLOWED_FIELDS
        if unknown:
            raise RuntimeError(
                f"{ENV_NAME} contains unknown fields: {', '.join(sorted(unknown))}"
            )
        provider_id = str(row.get("id") or "").strip().lower()
        if not provider_id:
            raise RuntimeError(f"{ENV_NAME} provider id is required")
        if provider_id in seen:
            raise RuntimeError(f"{ENV_NAME} contains duplicate or reserved provider: {provider_id}")
        display_name = str(row.get("display_name") or provider_id).strip()
        if not display_name or len(display_name) > 160:
            raise RuntimeError(f"{ENV_NAME} display_name must contain 1-160 characters")
        offers = row.get("offers") or []
        if (not isinstance(offers, list) or len(offers) > 100
                or any(not isinstance(item, str) or not _OFFER.fullmatch(item)
                       for item in offers)):
            raise RuntimeError(f"{ENV_NAME} offers are invalid")
        principals = row.get("reporter_principal_ids") or []
        if (not isinstance(principals, list) or not principals or len(principals) > 32
                or any(not isinstance(item, str) or not item.strip()
                       or len(item.encode("utf-8")) > 256 for item in principals)):
            raise RuntimeError(
                f"{ENV_NAME} reporter_principal_ids must be a non-empty string array"
            )
        try:
            ttl_seconds = int(row.get("ttl_seconds", 86_400))
        except (TypeError, ValueError) as error:
            raise RuntimeError(f"{ENV_NAME} ttl_seconds must be an integer") from error
        if ttl_seconds < 60 or ttl_seconds > 86_400:
            raise RuntimeError(f"{ENV_NAME} ttl_seconds must be between 60 and 86400")
        result.append(ReportedProviderDeclaration(
            provider_id=provider_id,
            display_name=display_name,
            offers=tuple(sorted(set(offers))),
            ttl_seconds=ttl_seconds,
            reporter_principal_ids=tuple(sorted(set(item.strip() for item in principals))),
        ))
        seen.add(provider_id)
    return tuple(result)


def reported_provider_configurations(
    reports,
    *,
    clock,
    raw: str | None = None,
    declarations: tuple[ReportedProviderDeclaration, ...] | None = None,
) -> tuple[ReportedProviderConfiguration, ...]:
    """Build provider-neutral registrations over one report ledger."""
    rows = reported_provider_declarations(raw) if declarations is None else declarations
    result: list[ReportedProviderConfiguration] = []
    for row in rows:
        provider = ReportedResidentProvider(
            row.provider_id,
            row.display_name,
            reports,
            declared_offers=row.offers,
            clock=clock,
            ttl_seconds=row.ttl_seconds,
        )
        result.append(ReportedProviderConfiguration(
            registration=ResidentProviderRegistration(
                descriptor=provider, automations=provider, connections=provider,
            ),
            reporter_principal_ids=row.reporter_principal_ids,
        ))
    return tuple(result)


__all__ = [
    "ENV_NAME", "ReportedProviderConfiguration", "ReportedProviderDeclaration",
    "reported_provider_configurations", "reported_provider_declarations",
]
