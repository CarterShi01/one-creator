"""Use case: accept a completed WorkItem through an injected host port."""

_ACCEPT = None


def configure(*, accept):
    """Bind the host-composed ``oc_app`` accept operation.

    The use-case layer deliberately does not import the Brain composition root;
    keeping this port explicit prevents a hidden return to WorkItemManager.
    """
    if not callable(accept):
        raise TypeError("accept must be callable")
    global _ACCEPT
    _ACCEPT = accept


def run(workitem_ref, artifact_index_ref, expected_revision):
    """Accept using the explicitly injected host/runtime operation."""
    if _ACCEPT is None:
        raise RuntimeError("WorkItem accept use case is not composed")
    return _ACCEPT(workitem_ref, artifact_index_ref, expected_revision)


__all__ = ["configure", "run"]
