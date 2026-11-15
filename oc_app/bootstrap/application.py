"""The single, lazy Contexture composition root for one-creator."""

from contexture import Contexture, Resource

from ..capabilities.account import AccountRole
from ..capabilities.agent import AgentRole
from ..capabilities.audit import AuditRole
from ..capabilities.information import InformationRole
from ..capabilities.infrastructure import InfrastructureRole
from ..capabilities.automation import AutomationRole
from ..capabilities.project import ProjectRole
from ..capabilities.reconciliation import ReconciliationRole
from ..capabilities.project_intent import ProjectIntentRole
from ..capabilities.resident import ResidentRole
from ..capabilities.team import Team
from ..capabilities.work import WorkRole
from .presentation import RUNTIME_PRESENTATION
from .runtime import OcApplicationRuntime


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


app = Contexture(
    name="one-creator",
    roots=(
        AgentRole,
        ProjectRole,
        ProjectIntentRole,
        ReconciliationRole,
        WorkRole,
        InfrastructureRole,
        Team,
        InformationRole,
        AutomationRole,
        AccountRole,
        ResidentRole,
        AuditRole,
    ),
    channels=OcApplicationRuntime,
    resources=(ProjectIndexResource, ResidentManifestResource),
    presentation=RUNTIME_PRESENTATION,
)

__all__ = ["app"]
