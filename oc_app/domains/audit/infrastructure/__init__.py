"""Audit persistence is deliberately delegated to the shared policy adapter.

This package marks the native domain boundary.  Receipt storage remains a
cross-domain policy concern because it enforces owner-scoped idempotency for
every business authority rather than modelling an audit-owned aggregate.
"""
