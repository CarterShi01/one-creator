from collections.abc import Mapping

from .errors import (
    RuntimeBindingConflict,
    RuntimeProviderError,
    RuntimeProviderInvalidResponse,
    RuntimeProviderNotFound,
    RuntimeProviderRejected,
    RuntimeProviderUnauthorized,
    RuntimeProviderUnavailable,
)
from .model import (
    RuntimeAgentView,
    RuntimeCapabilities,
    RuntimeCreateIntent,
    RuntimeElicitationChoiceView,
    RuntimeElicitationQuestionView,
    RuntimeElicitationView,
    RuntimeHarnessView,
    RuntimeHostLink,
    RuntimeHostView,
    RuntimeSessionItemView,
    RuntimeSessionQuery,
    RuntimeSessionUsageView,
    RuntimeSessionView,
)
from .permissions import HandsPermissionRequired, require_permission


def runtime_mapping(value: object) -> dict:
    if isinstance(value, Mapping):
        return dict(value)
    model_dump = getattr(value, "model_dump", None)
    as_dict = getattr(value, "as_dict", None)
    if callable(model_dump):
        result = model_dump(mode="json")
    elif callable(as_dict):
        result = as_dict()
    else:
        raise TypeError("Runtime resolver must return a mapping or a typed runtime view")
    if not isinstance(result, dict):
        raise TypeError("Runtime resolver serialization must return a mapping")
    return result

__all__ = [
    "HandsPermissionRequired",
    "RuntimeAgentView",
    "RuntimeBindingConflict",
    "RuntimeCapabilities",
    "RuntimeCreateIntent",
    "RuntimeElicitationChoiceView",
    "RuntimeElicitationQuestionView",
    "RuntimeElicitationView",
    "RuntimeHarnessView",
    "RuntimeHostLink",
    "RuntimeHostView",
    "RuntimeProviderError",
    "RuntimeProviderInvalidResponse",
    "RuntimeProviderNotFound",
    "RuntimeProviderRejected",
    "RuntimeProviderUnauthorized",
    "RuntimeProviderUnavailable",
    "RuntimeSessionItemView",
    "RuntimeSessionQuery",
    "RuntimeSessionUsageView",
    "RuntimeSessionView",
    "require_permission",
    "runtime_mapping",
]
