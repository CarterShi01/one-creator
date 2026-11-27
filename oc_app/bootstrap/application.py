"""The single, lazy Contexture composition root for one-creator."""

from contexture import Contexture, Resource

from ..capabilities.account import AccountRole
from ..capabilities.agent import AgentRole
from ..capabilities.automation import AutomationRole
from ..capabilities.project import ProjectRole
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
    """Stable host address for the sanitized Resident capability manifest.

    The URI predates the move under ``automation/reports`` and stays: Agents may hold it.
    """

    def __init__(self) -> None:
        super().__init__(opens="automation/reports/manifest", uri="resident://manifest",
                         mime_type="application/json",
                         description="Current sanitized Resident capability manifest.")


class SharingDraftsResource(Resource):
    def __init__(self) -> None:
        super().__init__(
            opens="account/sharing/list-drafts", uri="account://sharing/drafts",
            mime_type="application/json",
            description="Only this authenticated account's private, instance-local sharing drafts.",
        )


class ChangeOperationsResource(Resource):
    def __init__(self) -> None:
        super().__init__(
            opens="account/change-operations-index", uri="oc-app://change-operations",
            mime_type="application/json",
            description="Authorized, durable intent-level change reports, not an approval queue.",
        )


app = Contexture(
    name="one-creator",
    roots=(
        AgentRole,
        ProjectRole,
        WorkRole,
        Team,
        AutomationRole,
        AccountRole,
    ),
    channels=OcApplicationRuntime,
    resources=(ProjectIndexResource, ResidentManifestResource, SharingDraftsResource,
               ChangeOperationsResource),
    presentation=RUNTIME_PRESENTATION,
)

__all__ = ["app"]
