"""Backend-independent Desk errors and logical references; no local engine."""

from urllib.parse import quote, unquote, urlsplit

from .adapters.filesystem import normalize_relative_path
from .model import StorageLocationError, validate_scope_value


class DeskError(RuntimeError):
    pass


class DeskNotFound(DeskError, FileNotFoundError):
    pass


class DeskConflict(DeskError):
    pass


class DeskQuotaExceeded(DeskError):
    pass


class DeskTypeError(DeskError):
    pass


class DeskAuditError(DeskError):
    """The mutation committed, but its injected audit sink failed."""

    committed = True


def desk_ref(principal: str, path: str = "") -> str:
    owner = validate_scope_value("principal", principal)
    relative = normalize_relative_path(path, allow_root=True)
    encoded = "/".join(quote(part, safe="-._~") for part in relative.split("/")) if relative else ""
    return "desk://%s/%s" % (owner, encoded)


def parse_desk_ref(ref: str) -> tuple[str, str]:
    parsed = urlsplit(str(ref or ""))
    if parsed.scheme != "desk" or not parsed.netloc or parsed.query or parsed.fragment:
        raise StorageLocationError("invalid desk ref")
    principal = validate_scope_value("principal", parsed.netloc)
    raw_parts = parsed.path[1:].split("/") if parsed.path.startswith("/") else []
    decoded = []
    for raw in raw_parts:
        part = unquote(raw)
        if "/" in part or "\\" in part:
            raise StorageLocationError("encoded path separator is forbidden")
        decoded.append(part)
    relative = normalize_relative_path("/".join(decoded), allow_root=True)
    return principal, relative