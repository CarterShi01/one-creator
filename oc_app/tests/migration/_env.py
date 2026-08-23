"""Environment shims so the translation can be checked without the full runtime.

This machine has no `jsonschema`, `pydantic` or `mcp` wheel available, and the
retired `infrastructure/__init__` imports the jsonschema-backed writer at module
scope. None of those three is needed to build or validate a Contexture forest:
the object model, the address index, the `uses` resolution and the disclosure
payloads are all pure Python.

So the checks below install the narrowest stand-ins that let the import succeed,
and never touch anything the assertions actually read. Delete this module with
the rest of `tests/migration/` once the translation is verified.
"""
from __future__ import annotations

import sys
import types


def install() -> list[str]:
    """Stub only what is missing. Returns the names that were stubbed."""
    stubbed: list[str] = []

    if "jsonschema" not in sys.modules:
        try:
            import jsonschema  # noqa: F401
        except ModuleNotFoundError:
            module = types.ModuleType("jsonschema")

            class _ValidationError(Exception):
                message = ""

            module.ValidationError = _ValidationError
            validators = types.ModuleType("jsonschema.validators")

            def _validator_for(_schema):
                class _V:
                    def __init__(self, _s): ...
                    def validate(self, _document): ...
                return _V

            validators.validator_for = _validator_for
            module.validators = validators
            sys.modules["jsonschema"] = module
            sys.modules["jsonschema.validators"] = validators
            stubbed.append("jsonschema")

    if "contexture.server.binding" not in sys.modules:
        try:
            import contexture.server.binding  # noqa: F401
        except ModuleNotFoundError:
            # Only the schema-deriving half needs the MCP SDK; the object model
            # does not. `PlainBinding` answers with an empty schema, which is
            # exactly what a structural check wants.
            from contexture.core.model.binding import PlainBinding

            module = types.ModuleType("contexture.server.binding")
            module.TypeHintBinding = PlainBinding
            sys.modules["contexture.server.binding"] = module
            stubbed.append("contexture.server.binding (schema derivation)")

    return stubbed


__all__ = ["install"]
