from __future__ import annotations

from .. import bodies
from ..hands import CLAUDE_CODE
from ..profile import Profile
from ..tools.docs import LookUpLibraryDocs, ResolveLibraryId
from ..tools.github import ListCommits, ListWorkflowJobs, ListWorkflowRuns, ReadFile, ReadJobLogs, ReadPullRequest, ReadWorkflowRun


class Devops(Profile):
    hand = CLAUDE_CODE
    division = "engineering"
    model = "tc-code"
    connectors = ("codebase-memory", "context7", "github-mcp", "serena")
    plugins = ("anthropics-skills/document-skills", "superpowers/superpowers", "wshobson/cicd-automation", "wshobson/deployment-strategies", "wshobson/incident-response", "wshobson/kubernetes-operations", "wshobson/observability-monitoring")

    def __init__(self) -> None:
        super().__init__(
            name="devops",
            description="运维:部署/监控/通知/回滚",
            instructions=bodies.profile("devops"),
            tools=[
                LookUpLibraryDocs(),
                ResolveLibraryId(),
                ListCommits(),
                ListWorkflowJobs(),
                ListWorkflowRuns(),
                ReadFile(),
                ReadJobLogs(),
                ReadPullRequest(),
                ReadWorkflowRun(),
            ],
        )


__all__ = ["Devops"]
