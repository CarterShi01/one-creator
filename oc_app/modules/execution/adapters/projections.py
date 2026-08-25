"""Adapters for Activity observations and Contexture Team placement metadata."""

from collections.abc import Callable


class CallableActivityPlacement:
    def __init__(self, load: Callable[[], list[dict]]) -> None:
        self._load = load

    def schedulable_nodes(self) -> list[dict]:
        return list(self._load())


class DeclaredExecutionProfiles:
    def __init__(self, placements: Callable[[], dict]) -> None:
        self._placements = placements

    def placements_for_role(self, role: str) -> list[dict]:
        found = self._placements().get(role)
        if found is None:
            return []
        primary, fallbacks = found
        values = [{"hand": primary, "priority": 0}]
        values.extend(
            {"hand": hand, "priority": index + 1}
            for index, hand in enumerate(fallbacks)
        )
        return [value for value in values if value.get("hand")]


__all__ = ["CallableActivityPlacement", "DeclaredExecutionProfiles"]
