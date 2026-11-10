"""Native (container-free) Personal runtime.

One OC center runs as an ordinary OS process supervised by
:mod:`deployment.native.supervisor`, bound to loopback and persisting to
SQLite inside one owner-private Instance directory:

* ``oc-app`` — domain authority, the ``/v1`` human API, MCP, and the Web
  Workspace (the former Nginx edge responsibility, see
  :mod:`oc_app.hosts.service.web`).

A private-cloud placement adds the bundled HTTPS ``edge``.

The Instance layout, official pairing protocol and Owner first boot are the
same contracts the containerized release uses (:mod:`deployment.instance`,
:mod:`deployment.pairing`, :mod:`deployment.first_boot`); only the process
manager and the packaging differ.  Canonical plan:
``docs/briefs/local-native-runtime-plan.md``.
"""
