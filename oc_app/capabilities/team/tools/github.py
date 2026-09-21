"""GitHub, narrowed to what each profile was already granted.

The retired roster carried four explicit allow-lists for this connector — dev,
code-reviewer, devops and pm — and they are the only place in the whole
declaration where least privilege was stated exactly. Each list becomes the
tools that profile holds, so the narrowing is expressed by what it can see
rather than by a list it cannot.

Nothing here merges. That was true of all four grants and it stays true.
"""
from __future__ import annotations

from contexture import Tool

from oc_app.capabilities.access import agent_gateway

_ROUTE = "github-mcp"


def _repository(value: str) -> tuple[str, str]:
    """Translate the stable OC ``owner/name`` input into GitHub's wire shape."""

    owner, separator, name = value.strip().partition("/")
    if not separator or not owner or not name or "/" in name:
        raise ValueError("repo must have the form 'owner/name'")
    return owner, name


def _repo_arguments(repo: str, **arguments: object) -> dict:
    owner, name = _repository(repo)
    return {"owner": owner, "repo": name, **arguments}


def _present(**arguments: object) -> dict:
    """Do not send empty optional values as meaningful upstream updates."""

    return {name: value for name, value in arguments.items() if value not in ("", None)}


def _labels(value: str) -> list[str] | None:
    labels = [label.strip() for label in value.split(",") if label.strip()]
    return labels or None


class _GitHub(Tool):
    """Shared plumbing. Each subclass still writes its own `invoke`, because
    that signature is the schema the model is handed."""

    binding_id = _ROUTE
    _wire: str

    async def _call(self, arguments: dict) -> dict:
        return await agent_gateway(self).call(
            _ROUTE, type(self)._wire, arguments, read_only=self.read_only,
        )


# ── reading ──────────────────────────────────────────────────────────────────
class ReadPullRequest(_GitHub):
    _wire = "pull_request_read"

    def __init__(self) -> None:
        super().__init__(name="read-pull-request", read_only=True,
                         description="读一个 PR 的标题、状态与描述。")

    async def invoke(self, repo: str, number: int) -> dict:
        """repo: 'owner/name'。"""
        return await self._call(_repo_arguments(
            repo, method="get", pullNumber=number,
        ))


class ReadPullRequestDiff(_GitHub):
    _wire = "pull_request_read"

    def __init__(self) -> None:
        super().__init__(name="read-pull-request-diff", read_only=True,
                         description="读一个 PR 的完整 diff。评审先读 diff，再读描述。")

    async def invoke(self, repo: str, number: int) -> dict:
        return await self._call(_repo_arguments(
            repo, method="get_diff", pullNumber=number,
        ))


class ListPullRequestFiles(_GitHub):
    _wire = "pull_request_read"

    def __init__(self) -> None:
        super().__init__(name="list-pull-request-files", read_only=True,
                         description="列出一个 PR 改了哪些文件，用来判断改动面。")

    async def invoke(self, repo: str, number: int) -> dict:
        return await self._call(_repo_arguments(
            repo, method="get_files", pullNumber=number,
        ))


class ListPullRequests(_GitHub):
    _wire = "list_pull_requests"

    def __init__(self) -> None:
        super().__init__(name="list-pull-requests", read_only=True,
                         description="列出仓库当前的 PR，可按状态筛。")

    async def invoke(self, repo: str, state: str = "open") -> dict:
        """state: open / closed / all。"""
        return await self._call(_repo_arguments(repo, state=state))


class ReadFile(_GitHub):
    _wire = "get_file_contents"

    def __init__(self) -> None:
        super().__init__(name="read-file", read_only=True,
                         description="读远端仓库里一个文件的内容，不用先克隆。")

    async def invoke(self, repo: str, path: str, ref: str = "") -> dict:
        """ref: 分支、tag 或 commit；留空取默认分支。"""
        return await self._call(_repo_arguments(
            repo, path=path, **_present(ref=ref),
        ))


class SearchCode(_GitHub):
    _wire = "search_code"

    def __init__(self) -> None:
        super().__init__(name="search-code", read_only=True,
                         description="在远端仓库里搜代码，用来找既有实现照着写。")

    async def invoke(self, query: str, repo: str = "") -> dict:
        if repo:
            owner, name = _repository(repo)
            qualified = f"{query} repo:{owner}/{name}"
        else:
            qualified = query
        return await self._call({"query": qualified})


class ListCommits(_GitHub):
    _wire = "list_commits"

    def __init__(self) -> None:
        super().__init__(name="list-commits", read_only=True,
                         description="列出一个分支上的提交。")

    async def invoke(self, repo: str, ref: str = "") -> dict:
        return await self._call(_repo_arguments(repo, **_present(sha=ref)))


class ReadIssue(_GitHub):
    _wire = "issue_read"

    def __init__(self) -> None:
        super().__init__(name="read-issue", read_only=True,
                         description="读一个 issue 的标题、状态与正文。")

    async def invoke(self, repo: str, number: int) -> dict:
        return await self._call(_repo_arguments(
            repo, method="get", issue_number=number,
        ))


class ListIssues(_GitHub):
    _wire = "list_issues"

    def __init__(self) -> None:
        super().__init__(name="list-issues", read_only=True,
                         description="列出仓库的 issue，可按状态与标签筛。")

    async def invoke(self, repo: str, state: str = "open", labels: str = "") -> dict:
        normalized_state = state.strip().upper()
        if normalized_state == "ALL":
            normalized_state = ""
        elif normalized_state not in {"OPEN", "CLOSED"}:
            raise ValueError("state must be open, closed, or all")
        return await self._call(_repo_arguments(
            repo, **_present(state=normalized_state, labels=_labels(labels)),
        ))


class SearchIssues(_GitHub):
    _wire = "search_issues"

    def __init__(self) -> None:
        super().__init__(name="search-issues", read_only=True,
                         description="跨仓库搜 issue，用来查一个问题是不是已经报过。")

    async def invoke(self, query: str) -> dict:
        return await self._call({"query": query})


# ── continuous integration ───────────────────────────────────────────────────
class ReadWorkflowRun(_GitHub):
    _wire = "actions_get"

    def __init__(self) -> None:
        super().__init__(name="read-workflow-run", read_only=True,
                         description="读一次 CI 运行的状态与结论。")

    async def invoke(self, repo: str, run_id: int) -> dict:
        return await self._call(_repo_arguments(
            repo, method="get_workflow_run", resource_id=str(run_id),
        ))


class ListWorkflowRuns(_GitHub):
    _wire = "actions_list"

    def __init__(self) -> None:
        super().__init__(name="list-workflow-runs", read_only=True,
                         description="列出最近的 CI 运行，用来看一条流水线是不是一直在红。")

    async def invoke(self, repo: str, branch: str = "") -> dict:
        filters = {"branch": branch} if branch else None
        return await self._call(_repo_arguments(
            repo, method="list_workflow_runs",
            **_present(workflow_runs_filter=filters),
        ))


class ListWorkflowJobs(_GitHub):
    _wire = "actions_list"

    def __init__(self) -> None:
        super().__init__(name="list-workflow-jobs", read_only=True,
                         description="列出一次 CI 运行里的各个 job 与它们的结果。")

    async def invoke(self, repo: str, run_id: int) -> dict:
        return await self._call(_repo_arguments(
            repo, method="list_workflow_jobs", resource_id=str(run_id),
        ))


class ReadJobLogs(_GitHub):
    _wire = "get_job_logs"

    def __init__(self) -> None:
        super().__init__(name="read-job-logs", read_only=True,
                         description="读一个失败 job 的日志。定位 CI 失败先读它，不要靠猜。")

    async def invoke(self, repo: str, job_id: int) -> dict:
        return await self._call(_repo_arguments(repo, job_id=job_id))


# ── writing ──────────────────────────────────────────────────────────────────
class OpenPullRequest(_GitHub):
    _wire = "create_pull_request"

    def __init__(self) -> None:
        super().__init__(name="open-pull-request", read_only=False,
                         description="从一个已经 push 的分支创建 PR。不会合并它。")

    async def invoke(self, repo: str, title: str, head: str, base: str,
                     body: str = "") -> dict:
        """head: 已 push 的分支名；title: 说清楚这个 PR 改变了什么行为。"""
        return await self._call(_repo_arguments(
            repo, title=title, head=head, base=base, **_present(body=body),
        ))


class StartPullRequestReview(_GitHub):
    _wire = "pull_request_review_write"

    def __init__(self) -> None:
        super().__init__(name="start-pull-request-review", read_only=False,
                         description="开一份待提交的评审，逐条攒意见。攒完再 submit。")

    async def invoke(self, repo: str, number: int) -> dict:
        return await self._call(_repo_arguments(
            repo, method="create", pullNumber=number,
        ))


class SubmitPullRequestReview(_GitHub):
    _wire = "pull_request_review_write"

    def __init__(self) -> None:
        super().__init__(name="submit-pull-request-review", read_only=False,
                         description="提交待评审。可以是 COMMENT / APPROVE / REQUEST_CHANGES —— 不会合并。")

    async def invoke(self, repo: str, number: int, event: str, body: str = "") -> dict:
        """event: COMMENT / APPROVE / REQUEST_CHANGES。"""
        return await self._call(_repo_arguments(
            repo, method="submit_pending", pullNumber=number, event=event,
            **_present(body=body),
        ))


class OpenIssue(_GitHub):
    _wire = "issue_write"

    def __init__(self) -> None:
        super().__init__(name="open-issue", read_only=False,
                         description="建一个 issue。标题写清楚现象，不是猜测的原因。")

    async def invoke(self, repo: str, title: str, body: str = "", labels: str = "") -> dict:
        return await self._call(_repo_arguments(
            repo, method="create", title=title,
            **_present(body=body, labels=_labels(labels)),
        ))


class UpdateIssue(_GitHub):
    _wire = "issue_write"

    def __init__(self) -> None:
        super().__init__(name="update-issue", read_only=False,
                         description="改一个 issue 的标题、正文、状态或标签。")

    async def invoke(self, repo: str, number: int, title: str = "", body: str = "",
                     state: str = "", labels: str = "") -> dict:
        return await self._call(_repo_arguments(
            repo, method="update", issue_number=number,
            **_present(title=title, body=body, state=state, labels=_labels(labels)),
        ))


class CommentOnIssue(_GitHub):
    _wire = "add_issue_comment"

    def __init__(self) -> None:
        super().__init__(name="comment-on-issue", read_only=False,
                         description="在一个 issue 下留言。")

    async def invoke(self, repo: str, number: int, body: str) -> dict:
        return await self._call(_repo_arguments(
            repo, issue_number=number, body=body,
        ))


__all__ = [
    "CommentOnIssue", "ListCommits", "ListIssues", "ListPullRequestFiles",
    "ListPullRequests", "ListWorkflowJobs", "ListWorkflowRuns", "OpenIssue",
    "OpenPullRequest", "ReadFile", "ReadIssue", "ReadJobLogs", "ReadPullRequest",
    "ReadPullRequestDiff", "ReadWorkflowRun", "SearchCode", "SearchIssues",
    "StartPullRequestReview", "SubmitPullRequestReview", "UpdateIssue",
]
