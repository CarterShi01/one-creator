"""The roster: every declared business identity, as a tuple of classes.

There is no `Roster` object. In Contexture the roster *is* the `Team` role's
children, and `contexture_open("team")` returns it — a second object holding a
list would be a copy of something the tree already is.

`ROSTER` holds **classes, never instances**: importing this module constructs
nothing, and a node comes into existence only when `Team` calls one of them.
"""
from __future__ import annotations

from functools import cache

from .ambient_officer import AmbientOfficer
from .architect import Architect
from .area import Area
from .automation_operator import AutomationOperator
from .claude_vscode_operator import ClaudeVscodeOperator
from .code_reviewer import CodeReviewer
from .code_reviewer_codex import CodeReviewerCodex
from .content_writer import ContentWriter
from .copilot_operator import CopilotOperator
from .copilot_vscode_operator import CopilotVscodeOperator
from .cto import Cto
from .data import Data
from .designer import Designer
from .dev import Dev
from .dev_codex import DevCodex
from .devops import Devops
from .finance import Finance
from .frontend import Frontend
from .goal import Goal
from .growth import Growth
from .human_agent_co_intent import HumanAgentCoIntent
from .info_interaction_officer import InfoInteractionOfficer
from .marketing_lead import MarketingLead
from .mcp_canary import McpCanary
from .mongolist import Mongolist
from .notebook_editor import NotebookEditor
from .oc_revolution import OcRevolution
from .office_docs_codex import OfficeDocsCodex
from .personal_assistant import PersonalAssistant
from .pm import Pm
from .project_learner import ProjectLearner
from .qa import Qa
from .researcher import Researcher
from .ruthless_vc import RuthlessVc
from .sales import Sales
from .security import Security
from .seo import Seo
from .social_media import SocialMedia
from .support import Support
from .team_consult import TeamConsult
from .team_discuss import TeamDiscuss
from .windows_vps_operation import WindowsVpsOperation

#: Every declared profile. One class per identity.
ROSTER: tuple[type, ...] = (
    Area,
    AmbientOfficer,
    AutomationOperator,
    Architect,
    CodeReviewer,
    CodeReviewerCodex,
    ClaudeVscodeOperator,
    ContentWriter,
    CopilotOperator,
    CopilotVscodeOperator,
    Cto,
    Data,
    Designer,
    Dev,
    DevCodex,
    Devops,
    Finance,
    Frontend,
    Goal,
    Growth,
    HumanAgentCoIntent,
    InfoInteractionOfficer,
    MarketingLead,
    McpCanary,
    Mongolist,
    NotebookEditor,
    OcRevolution,
    OfficeDocsCodex,
    PersonalAssistant,
    Pm,
    ProjectLearner,
    Qa,
    Researcher,
    RuthlessVc,
    Sales,
    Security,
    Seo,
    SocialMedia,
    Support,
    TeamConsult,
    TeamDiscuss,
    WindowsVpsOperation,
)


@cache
def placements() -> dict[str, tuple[str, tuple[str, ...]]]:
    """profile name -> (primary hand, ordered fallback hands).

    Read by work placement and by the plan-time assignee check, which need the
    roster without needing the disclosure tree. Building all of it costs a few
    milliseconds and is cached for the process.
    """
    return {
        profile.name: (profile.hand.name,
                       tuple(hand.name for hand in profile.fallback_hands))
        for profile in (factory() for factory in ROSTER)
    }


__all__ = ["ROSTER", "placements"]
