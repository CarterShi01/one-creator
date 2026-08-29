"""The single, lazy Contexture composition root for one-creator."""

from contexture import Contexture, Resource

from .services import ApplicationServices
from ..capabilities.commands import PROMPTS as COMMAND_PROMPTS
from ..capabilities.commands import CommandsRole
from ..capabilities.goal import GoalRole
from ..capabilities.project import ProjectRole
from ..capabilities.project_intent import ProjectIntentRole
from ..capabilities.workitem import WorkItemRole
from ..capabilities.execution import WorkExecutionRole
from ..capabilities.architecture import ArchitectureRole
from ..capabilities.infra import InfraRole
from ..capabilities.team import Team
from ..capabilities.notebook import NotebookRole
from ..capabilities.activity import ActivityRole
from ..capabilities.workspace import DeskRole
from ..capabilities.memory import ProjectMemoryRole
from ..capabilities.account import AccountRole
from ..capabilities.schedule import ScheduleRole
from ..capabilities.conversation import ConversationRole
from ..capabilities.audit import AuditRole
from ..capabilities.project_adoption import ProjectAdoptionRole
from ..capabilities.runtime import RuntimeRole
from distribution.capability_interface import DistributionRole
from external.capability_interface import ExternalRole
from hermes.capability_interface import HermesRole
from cockpit.capability_interface import CockpitRole
from ops.capability_interface import OperationsRole
from runner.capability_interface import RunnerRole
from storage.capability_interface import StorageRole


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


app = Contexture(name="one-creator", roots=(CommandsRole, GoalRole, ProjectRole, ProjectIntentRole, ProjectAdoptionRole, WorkItemRole, WorkExecutionRole, RuntimeRole, ArchitectureRole, InfraRole, Team, NotebookRole, ActivityRole, DeskRole, ProjectMemoryRole, AccountRole, ScheduleRole, ConversationRole, AuditRole, HermesRole, DistributionRole, ExternalRole, StorageRole, RunnerRole, CockpitRole, OperationsRole), channels=ApplicationServices,
                 prompts=COMMAND_PROMPTS,
                 resources=(AreasResource, GoalsResource, ProjectIndexResource, CurrentFocusResource,
                            GoalObjectShapesResource))

__all__ = ["app"]
