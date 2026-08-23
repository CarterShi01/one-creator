from __future__ import annotations

from .. import bodies
from ..hands import HERMES
from ..profile import Profile


class OcCockpit(Profile):
    hand = HERMES
    division = "meta"
    model = "brain-model"

    def __init__(self) -> None:
        super().__init__(
            name="oc-cockpit",
            description="座舱主理(Action Tab 的常驻 Hermes backend):答 OC 全景问题并仅经 OC App Role capability 读取或写入业务数据；业务写先走当前…",
            instructions=bodies.profile("oc-cockpit"),
        )


__all__ = ["OcCockpit"]
