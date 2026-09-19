"""Sanitized provider failures; never include response bodies or credentials."""

from storage.files import FileConflict, FileTooLarge


class OpenVikingError(RuntimeError):
    pass


class OpenVikingNotReady(OpenVikingError):
    pass


class OpenVikingProtocolError(OpenVikingError):
    pass


class OpenVikingTransportError(OpenVikingError):
    pass


class OpenVikingHTTPError(OpenVikingError):
    def __init__(self, status, *, method=None, route=None, single_operation=False,
                 code=None, conflict_type=None, retryable=None, resource_matches=False):
        self.status = status
        # Retain recognized constants/booleans only, never upstream free text.
        self.code = "CONFLICT" if code == "CONFLICT" else None
        self.conflict_type = "path_busy" if conflict_type == "path_busy" else None
        self.retryable = retryable if type(retryable) is bool else None
        self.resource_matches = resource_matches is True
        # Pinned OV 0.4.20 batch_write acquires this tree lock BEFORE all writes.
        # No other 409 (or another handler's path_busy) proves non-execution.
        self.busy_before_write = (
            method == "POST" and route == "/api/v1/content/batch-write"
            and single_operation is True and status == 409
            and self.code == "CONFLICT" and self.conflict_type == "path_busy"
            and self.retryable is True and self.resource_matches)
        self.definitely_not_written = status == 401 or self.busy_before_write
        super().__init__(f"OpenViking HTTP request rejected (status {status})")


class OpenVikingUnknownOutcome(OpenVikingError):
    """Do not retry: reconcile the remote operation and its completion manually."""

    outcome = "unknown"


__all__ = ["FileConflict", "FileTooLarge", "OpenVikingError", "OpenVikingNotReady",
           "OpenVikingProtocolError", "OpenVikingTransportError", "OpenVikingHTTPError",
           "OpenVikingUnknownOutcome"]