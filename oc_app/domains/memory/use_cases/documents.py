"""Authorization-aware Memory application services.

The host derives `allowed_projects` and `founder`; controllers must never accept
either value from an untrusted tool argument.
"""

import re

from ..models import (DocumentRepository, MemorySearchRepository, WorkUnitCacheRepository,
                      WorkUnitRepository, memory_ref, parse_memory_ref, parse_work_unit_ref,
                      validate_frontmatter, validate_project, validate_unit)


class MemoryNotFound(FileNotFoundError):
    pass


class MemoryUnauthorized(PermissionError):
    pass


def _authorize(ref, *, allowed_projects: tuple[str, ...], founder: bool) -> None:
    if ref.scope == "global":
        if not founder:
            raise MemoryUnauthorized(ref.uri)
    elif ref.name not in set(allowed_projects):
        raise MemoryUnauthorized(ref.uri)


def list_metadata(repository: DocumentRepository, *, allowed_projects: tuple[str, ...] = (), founder: bool = False) -> list[dict]:
    return repository.list_metadata(projects=list(allowed_projects), include_global=founder)


def read(repository: DocumentRepository, uri: str, *, allowed_projects: tuple[str, ...] = (), founder: bool = False, byte_budget: int = 256 * 1024) -> dict:
    ref = parse_memory_ref(uri)
    _authorize(ref, allowed_projects=allowed_projects, founder=founder)
    try:
        return repository.read(ref, byte_budget=byte_budget)
    except (FileNotFoundError, UnicodeError) as error:
        raise MemoryNotFound(uri) from error


def append(repository: DocumentRepository, uri: str, body: str, *, title: str | None = None, allowed_projects: tuple[str, ...] = (), founder: bool = False) -> dict:
    ref = parse_memory_ref(uri)
    _authorize(ref, allowed_projects=allowed_projects, founder=founder)
    return repository.append(ref, body, title=title)


def open_work_unit(repository: WorkUnitRepository, project: str, unit: str) -> dict:
    """Create the idempotent context/reports/outputs skeleton for one WorkItem."""
    return repository.create_unit(project, validate_unit(unit))


def read_work_document(repository: WorkUnitRepository, ref: str, *, byte_budget: int = 256 * 1024) -> dict:
    return repository.read_document(parse_work_unit_ref(ref), byte_budget=byte_budget)


def list_work_units(repository: WorkUnitRepository, project: str) -> dict:
    # Storage addressing validates the project; returning stable refs belongs in
    # the use case so callers never reconstruct URI syntax from filesystem paths.
    value = validate_project(project)
    return {"project_ref": f"project://{value}",
            "units": [f"work://{value}/{unit}" for unit in repository.list_units(value)]}


def search_work_memory(repository: MemorySearchRepository, query: str, *, projects: list[str],
                       limit: int = 20) -> dict:
    """Search only host-authorized projects; index selection stays adapter-owned."""
    return {"query": query,
            "hits": repository.search(query, sorted(set(projects)), limit=limit)}


def export_work_unit_cache(repository: WorkUnitCacheRepository, project: str, *,
                           unit: str | None, root: str) -> dict:
    """Materialize a disposable cache after the host has enforced visibility."""
    return repository.export_cache(validate_project(project), unit=unit, root=root)


def write_work_document(repository: WorkUnitRepository, ref: str, body: str, *, owner: str,
                        doc: str = "note", tier: int = 1, workitem_ref: str | None = None) -> dict:
    """Write the central unit document after the host fixed the author identity."""
    target = parse_work_unit_ref(ref, require_document=True)
    front = validate_frontmatter(
        doc=doc, tier=tier, owner=owner,
        workitem_ref=workitem_ref if workitem_ref is not None else f"workitem://{target.project}/{target.unit.split('-', 1)[0]}",
    )
    return repository.write_document(target, body, front=front)


_ADR_HEADING = "## ADRs(从 repo 吸收)"


def ingest_adr(repository: DocumentRepository, markdown: str, *, project: str,
               allowed_projects: tuple[str, ...] = (), founder: bool = False) -> dict:
    """Absorb one ADR as the legacy compact, idempotent project-memory line."""
    ref = parse_memory_ref(memory_ref("project", project))
    _authorize(ref, allowed_projects=allowed_projects, founder=founder)
    frontmatter = _adr_frontmatter(markdown)
    identifier = frontmatter.get("id")
    if not identifier:
        raise ValueError("ADR frontmatter requires id/title/status")
    statement = _adr_y_statement(markdown)
    entry = f"- ADR {identifier} [{frontmatter.get('status', '?')}] {frontmatter.get('title', '')}" + (f" — {statement}" if statement else "")
    result = repository.append_under_heading(ref, _ADR_HEADING, entry)
    return {"ref": ref.uri, "project": project, "adr": identifier, "title": frontmatter.get("title"), **result}


def _adr_frontmatter(markdown: str) -> dict[str, str]:
    match = re.match(r"\s*---\n(.*?)\n---", str(markdown or ""), re.S)
    found: dict[str, str] = {}
    if not match: return found
    for line in match.group(1).splitlines():
        item = re.match(r'\s*([A-Za-z_]+):\s*"?([^"\n]+?)"?\s*$', line)
        if item and item.group(1) in {"id", "title", "status", "date"}:
            found[item.group(1)] = item.group(2).strip()
    return found


def _adr_y_statement(markdown: str) -> str:
    match = re.search(r"^>\s*\*\*Y-statement[^*]*\*\*\s*[:：]?\s*(.+)$", str(markdown or ""), re.M)
    return match.group(1).strip().rstrip("。").strip()[:300] if match else ""
