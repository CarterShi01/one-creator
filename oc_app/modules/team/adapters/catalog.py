"""ProfileCatalog adapter over injected Contexture declaration projections."""

from collections.abc import Callable

from ..api.types import HandDescriptor, ProfileDescriptor


class ContextureProfileCatalog:
    def __init__(self, *, profiles: Callable[[], tuple[ProfileDescriptor, ...]],
                 hands: Callable[[], tuple[HandDescriptor, ...]],
                 profile_body: Callable[[str], bytes | None],
                 skill_body: Callable[[str], bytes | None]) -> None:
        self._profiles, self._hands = profiles, hands
        self._profile_body, self._skill_body = profile_body, skill_body

    def profiles(self) -> tuple[ProfileDescriptor, ...]: return self._profiles()
    def hands(self) -> tuple[HandDescriptor, ...]: return self._hands()
    def profile_descriptors(self) -> tuple[ProfileDescriptor, ...]: return self.profiles()
    def hand_descriptors(self) -> tuple[HandDescriptor, ...]: return self.hands()
    def profile_body(self, name: str) -> bytes | None: return self._profile_body(name)
    def skill_body(self, name: str) -> bytes | None: return self._skill_body(name)


__all__ = ["ContextureProfileCatalog"]
