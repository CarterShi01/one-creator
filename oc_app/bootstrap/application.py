"""The single, lazy Contexture composition root for one-creator."""

from contexture import Contexture, Resource

from .runtime import OcApplicationRuntime
from ..capabilities.commands import PROMPTS as COMMAND_PROMPTS
from ..capabilities.commands import CommandsRole
from ..capabilities.project import ProjectRole
from ..capabilities.project_intent import ProjectIntentRole
from ..capabilities.infrastructure import InfrastructureRole
from ..capabilities.team import Team
from ..capabilities.notebook import NotebookRole
from ..capabilities.account import AccountRole
from ..capabilities.schedule import ScheduleRole
from ..capabilities.resident import ResidentRole
from ..capabilities.audit import AuditRole
from ..capabilities.project_adoption import ProjectAdoptionRole
from ..capabilities.hands import HandsRole
from ..capabilities.work import WorkRole
from ..capabilities.information import InformationRole
from ..capabilities.message import MessageRole


class ProjectIndexResource(Resource):
    """Stable host address for the Project declaration index."""

    def __init__(self) -> None:
        super().__init__(opens="project/list-projects", uri="project://index", mime_type="application/json",
                         description="Project declarations visible to the host.")


class ResidentManifestResource(Resource):
    """Stable host address for the sanitized Resident capability manifest."""

    def __init__(self) -> None:
        super().__init__(opens="resident/manifest", uri="resident://manifest",
                         mime_type="application/json",
                         description="Current sanitized Resident capability manifest.")


# Commands are an ordinary root: a person still has the named Prompt door, and
# an Agent may open the same procedure after telling the person (see
# `CommandsRole`).
app = Contexture(name="one-creator", roots=(ProjectRole, ProjectIntentRole, ProjectAdoptionRole, WorkRole, HandsRole, InfrastructureRole, Team, InformationRole, MessageRole, NotebookRole, AccountRole, ResidentRole, ScheduleRole, AuditRole, CommandsRole),
                 channels=OcApplicationRuntime,
                 prompts=COMMAND_PROMPTS,
                 resources=(ProjectIndexResource, ResidentManifestResource))

__all__ = ["app"]
