"""One Creator-owned metadata projected into Contexture Node Catalog."""

from __future__ import annotations

from typing import Any

from .sources import BY_KEY, NODE_SOURCE_KEYS


class ArchitectureSourceContributor:
    """Attach the validated source authorities for each Architecture node."""

    namespace = "one-creator/source"

    def describe(self, ref: str, node: Any, graph: Any) -> dict[str, Any] | None:
        del node, graph
        keys = NODE_SOURCE_KEYS.get(ref)
        if keys is None:
            # compile_architecture() validates exact coverage before this
            # contributor is used. Refuse direct misuse rather than turning a
            # missing authority into an empty card.
            raise ValueError(f"Architecture node {ref!r} has no source contract")
        items: list[dict[str, str]] = []
        for key in keys:
            try:
                contract = BY_KEY[key]
            except KeyError as error:
                raise ValueError(
                    f"Architecture node {ref!r} names unknown source {key!r}"
                ) from error
            items.append(
                {
                    "key": contract.key,
                    "owner": contract.owner,
                    "classification": contract.classification,
                    "source": contract.source,
                }
            )
        return {"items": items}


__all__ = ["ArchitectureSourceContributor"]
