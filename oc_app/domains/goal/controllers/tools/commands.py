"""Write Goal tools.  They only translate typed input to one use case."""

from __future__ import annotations

from contexture import Tool

from ...models.entities import ContextConfig, Criteria, FocusItem, Horizon, ObjectNames, Revision, Slug, Standard, Title, Why
from ...use_cases import commands


def _repository(tool: Tool):
    return tool.channels.goal_repository


class UpsertArea(Tool):
    def __init__(self) -> None:
        super().__init__(name="upsert-area", description="Create or revise an Area without changing human-owned budget or status.")

    async def invoke(self, slug: Slug, why: Why, title: Title | None = None, standard: Standard | None = None,
                     objects: ObjectNames | None = None, expected_revision: Revision | None = None) -> dict:
        return commands.upsert_area(_repository(self), slug=slug, why=why, title=title, standard=standard,
                                    objects=objects, expected_revision=expected_revision)


class UpsertGoal(Tool):
    def __init__(self) -> None:
        super().__init__(name="upsert-goal", description="Create or revise a Goal without changing human-owned status.")

    async def invoke(self, slug: Slug, why: Why, area: Slug | None = None, title: Title | None = None,
                     horizon: Horizon | None = None, success: Criteria | None = None,
                     expected_revision: Revision | None = None) -> dict:
        return commands.upsert_goal(_repository(self), slug=slug, why=why, area=area, title=title,
                                    horizon=horizon, success=success, expected_revision=expected_revision)


class UpdateGoalContext(Tool):
    def __init__(self) -> None:
        super().__init__(name="update-goal-context", description="Replace a Goal context policy under compare-and-set.")

    async def invoke(self, slug: Slug, context: ContextConfig, expected_revision: Revision) -> dict:
        return commands.update_goal_context(_repository(self), slug=slug, context=context,
                                            expected_revision=expected_revision)


class UpdateFocus(Tool):
    def __init__(self) -> None:
        super().__init__(name="update-focus", description="Change at least one field of current focus.")

    async def invoke(self, main_thread: FocusItem | None = None, week_top: list[FocusItem] | None = None,
                     not_doing: list[FocusItem] | None = None) -> dict:
        return commands.update_focus(_repository(self), main_thread=main_thread, week_top=week_top, not_doing=not_doing)
