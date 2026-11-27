"""Preserve committed-failure facts across SDKs that redact unexpected errors."""

from functools import wraps

from oc_app.platform.operation_context import current_operation


def committed_owner_result(invoke):
    @wraps(invoke)
    async def report(*args, **kwargs):
        context = current_operation()
        try:
            return await invoke(*args, **kwargs)
        except Exception as error:
            if not getattr(error, "committed", False):
                raise
            result = {
                "ok": False, "error": "operation_evidence_incomplete",
                "committed": True, "retry_safe": False,
                "detail": "Owner changes were committed; inspect the Operation and owner state before retrying.",
            }
            operation_id = (getattr(error, "operation_id", None) or kwargs.get("operation_id")
                            or (context.operation_id if context is not None else None))
            if operation_id:
                result["operation_id"] = operation_id
            if getattr(error, "resource_ref", None):
                result["resource_ref"] = error.resource_ref
            return result
    return report


__all__ = ["committed_owner_result"]
