"""The single, lazy Contexture composition root for one-creator."""

from contexture import Contexture, Resource

from .channels import OneCreatorChannels
from .workflows import PROMPTS as COMMAND_PROMPTS
from .workflows import CommandsRole
from .domains.goal import GoalRole
from .domains.project import ProjectRole
from .domains.project_intent import ProjectIntentRole
from .domains.workitem import WorkItemRole
from .domains.work_execution import WorkExecutionRole
from .domains.architecture import ArchitectureRole
from .domains.infra import InfraRole
from .domains.team import Team
from .domains.notebook import NotebookRole
from .domains.activity import ActivityRole
from .domains.desk import DeskRole
from .domains.memory import ProjectMemoryRole
from .domains.account import AccountRole
from .domains.schedule import ScheduleRole
from .domains.conversation import ConversationRole
from .domains.audit import AuditRole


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


app = Contexture(name="one-creator", roots=(CommandsRole, GoalRole, ProjectRole, ProjectIntentRole, WorkItemRole, WorkExecutionRole, ArchitectureRole, InfraRole, Team, NotebookRole, ActivityRole, DeskRole, ProjectMemoryRole, AccountRole, ScheduleRole, ConversationRole, AuditRole), channels=OneCreatorChannels,
                 prompts=COMMAND_PROMPTS,
                 resources=(AreasResource, GoalsResource, ProjectIndexResource, CurrentFocusResource,
                            GoalObjectShapesResource))

__all__ = ["app"]
