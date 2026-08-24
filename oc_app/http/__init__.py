"""HTTP host composition for OC App's MCP and explicit REST surfaces.

Import concrete host objects from ``oc_app.http.application``.  Keeping this
package initializer inert prevents a Domain-owned HTTP adapter from importing
the whole Host while it imports the small authentication protocol.
"""

__all__: list[str] = []
