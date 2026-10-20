"""The single, lazy Contexture composition root for one-creator."""

from contexture import Contexture, Resource

from .runtime import OcApplicationRuntime
from ..capabilities.commands import PROMPTS as COMMAND_PROMPTS
from ..capabilities.commands import CommandsRole
from ..capabilities.goal import GoalRole
from ..capabilities.project import ProjectRole
from ..capabilities.project_intent import ProjectIntentRole
from ..capabilities.infrastructure import InfrastructureRole
from ..capabilities.team import Team
from ..capabilities.notebook import NotebookRole
from ..capabilities.desk import DeskRole
from ..capabilities.memory import ProjectMemoryRole
from ..capabilities.account import AccountRole
from ..capabilities.schedule import ScheduleRole
from ..capabilities.audit import AuditRole
from ..capabilities.project_adoption import ProjectAdoptionRole
from ..capabilities.hands import HandsRole
from ..capabilities.work import WorkRole
from ..capabilities.information import InformationRole
from ..capabilities.message import MessageRole


class CurrentFocusResource(Resource):
    def __init__(self) -> None:
        super().__init__(opens="goal/current-focus", uri="goal://focus", mime_type="application/json",
                         description="The current main thread and not-doing list.")


class AreasResource(Resource):
    """Stable host address for the complete Area roster."""

    def __init__(self) -> None:
        super().__init__(opens="goal/list-areas", uri="area://index", mime_type="application/json",
                         description="Attention areas, their budgets, and maintenance standards.")


class GoalsResource(Resource):
    """Stable host address for the complete Goal roster."""

    def __init__(self) -> None:
        super().__init__(opens="goal/list-goals", uri="goal://index", mime_type="application/json",
                         description="Goals grouped by their owning attention area.")


class ProjectIndexResource(Resource):
    """Stable host address for the Project declaration index."""

    def __init__(self) -> None:
        super().__init__(opens="project/list-projects", uri="project://index", mime_type="application/json",
                         description="Project declarations visible to the host.")


class GoalObjectShapesResource(Resource):
    def __init__(self) -> None:
        super().__init__(opens="goal/object-shapes", uri="goal://objects", mime_type="application/json",
                         description="Validated field shapes for Area, Goal, and Focus.")


# Commands are an ordinary root: a person still has the named Prompt door, and
# an Agent may open the same procedure after telling the person (see
# `CommandsRole`).
app = Contexture(name="one-creator", roots=(GoalRole, ProjectRole, ProjectIntentRole, ProjectAdoptionRole, WorkRole, HandsRole, InfrastructureRole, Team, InformationRole, MessageRole, NotebookRole, DeskRole, ProjectMemoryRole, AccountRole, ScheduleRole, AuditRole, CommandsRole),
                 channels=OcApplicationRuntime,
                 prompts=COMMAND_PROMPTS,
                 resources=(AreasResource, GoalsResource, ProjectIndexResource, CurrentFocusResource,
                            GoalObjectShapesResource))

__all__ = ["app"]
