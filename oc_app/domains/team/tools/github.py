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

_ROUTE = "github-mcp"


class _GitHub(Tool):
    """Shared plumbing. Each subclass still writes its own `invoke`, because
    that signature is the schema the model is handed."""

    _wire: str

    async def _call(self, arguments: dict) -> dict:
        return await self.channels.gateway.call(_ROUTE, type(self)._wire, arguments)


# ── reading ──────────────────────────────────────────────────────────────────
class ReadPullRequest(_GitHub):
    _wire = "get_pull_request"

    def __init__(self) -> None:
        super().__init__(name="read-pull-request", read_only=True,
                         description="读一个 PR 的标题、状态与描述。")

    async def invoke(self, repo: str, number: int) -> dict:
        """repo: 'owner/name'。"""
        return await self._call({"repo": repo, "number": number})


class ReadPullRequestDiff(_GitHub):
    _wire = "get_pull_request_diff"

    def __init__(self) -> None:
        super().__init__(name="read-pull-request-diff", read_only=True,
                         description="读一个 PR 的完整 diff。评审先读 diff，再读描述。")

    async def invoke(self, repo: str, number: int) -> dict:
        return await self._call({"repo": repo, "number": number})


class ListPullRequestFiles(_GitHub):
    _wire = "get_pull_request_files"

    def __init__(self) -> None:
        super().__init__(name="list-pull-request-files", read_only=True,
                         description="列出一个 PR 改了哪些文件，用来判断改动面。")

    async def invoke(self, repo: str, number: int) -> dict:
        return await self._call({"repo": repo, "number": number})


class ListPullRequests(_GitHub):
    _wire = "list_pull_requests"

    def __init__(self) -> None:
        super().__init__(name="list-pull-requests", read_only=True,
                         description="列出仓库当前的 PR，可按状态筛。")

    async def invoke(self, repo: str, state: str = "open") -> dict:
        """state: open / closed / all。"""
        return await self._call({"repo": repo, "state": state})


class ReadFile(_GitHub):
    _wire = "get_file_contents"

    def __init__(self) -> None:
        super().__init__(name="read-file", read_only=True,
                         description="读远端仓库里一个文件的内容，不用先克隆。")

    async def invoke(self, repo: str, path: str, ref: str = "") -> dict:
        """ref: 分支、tag 或 commit；留空取默认分支。"""
        return await self._call({"repo": repo, "path": path, "ref": ref})


class SearchCode(_GitHub):
    _wire = "search_code"

    def __init__(self) -> None:
        super().__init__(name="search-code", read_only=True,
                         description="在远端仓库里搜代码，用来找既有实现照着写。")

    async def invoke(self, query: str, repo: str = "") -> dict:
        return await self._call({"q": query, "repo": repo})


class ListCommits(_GitHub):
    _wire = "list_commits"

    def __init__(self) -> None:
        super().__init__(name="list-commits", read_only=True,
                         description="列出一个分支上的提交。")

    async def invoke(self, repo: str, ref: str = "") -> dict:
        return await self._call({"repo": repo, "sha": ref})


class ReadIssue(_GitHub):
    _wire = "get_issue"

    def __init__(self) -> None:
        super().__init__(name="read-issue", read_only=True,
                         description="读一个 issue 的标题、状态与正文。")

    async def invoke(self, repo: str, number: int) -> dict:
        return await self._call({"repo": repo, "number": number})


class ListIssues(_GitHub):
    _wire = "list_issues"

    def __init__(self) -> None:
        super().__init__(name="list-issues", read_only=True,
                         description="列出仓库的 issue，可按状态与标签筛。")

    async def invoke(self, repo: str, state: str = "open", labels: str = "") -> dict:
        return await self._call({"repo": repo, "state": state, "labels": labels})


class SearchIssues(_GitHub):
    _wire = "search_issues"

    def __init__(self) -> None:
        super().__init__(name="search-issues", read_only=True,
                         description="跨仓库搜 issue，用来查一个问题是不是已经报过。")

    async def invoke(self, query: str) -> dict:
        return await self._call({"q": query})


# ── continuous integration ───────────────────────────────────────────────────
class ReadWorkflowRun(_GitHub):
    _wire = "get_workflow_run"

    def __init__(self) -> None:
        super().__init__(name="read-workflow-run", read_only=True,
                         description="读一次 CI 运行的状态与结论。")

    async def invoke(self, repo: str, run_id: int) -> dict:
        return await self._call({"repo": repo, "run_id": run_id})


class ListWorkflowRuns(_GitHub):
    _wire = "list_workflow_runs"

    def __init__(self) -> None:
        super().__init__(name="list-workflow-runs", read_only=True,
                         description="列出最近的 CI 运行，用来看一条流水线是不是一直在红。")

    async def invoke(self, repo: str, branch: str = "") -> dict:
        return await self._call({"repo": repo, "branch": branch})


class ListWorkflowJobs(_GitHub):
    _wire = "list_workflow_jobs"

    def __init__(self) -> None:
        super().__init__(name="list-workflow-jobs", read_only=True,
                         description="列出一次 CI 运行里的各个 job 与它们的结果。")

    async def invoke(self, repo: str, run_id: int) -> dict:
        return await self._call({"repo": repo, "run_id": run_id})


class ReadJobLogs(_GitHub):
    _wire = "get_job_logs"

    def __init__(self) -> None:
        super().__init__(name="read-job-logs", read_only=True,
                         description="读一个失败 job 的日志。定位 CI 失败先读它，不要靠猜。")

    async def invoke(self, repo: str, job_id: int) -> dict:
        return await self._call({"repo": repo, "job_id": job_id})


# ── writing ──────────────────────────────────────────────────────────────────
class OpenPullRequest(_GitHub):
    _wire = "create_pull_request"

    def __init__(self) -> None:
        super().__init__(name="open-pull-request", read_only=False,
                         description="从一个已经 push 的分支创建 PR。不会合并它。")

    async def invoke(self, repo: str, title: str, head: str, base: str = "",
                     body: str = "") -> dict:
        """head: 已 push 的分支名；title: 说清楚这个 PR 改变了什么行为。"""
        return await self._call({"repo": repo, "title": title, "head": head,
                                 "base": base, "body": body})


class StartPullRequestReview(_GitHub):
    _wire = "create_pending_pull_request_review"

    def __init__(self) -> None:
        super().__init__(name="start-pull-request-review", read_only=False,
                         description="开一份待提交的评审，逐条攒意见。攒完再 submit。")

    async def invoke(self, repo: str, number: int) -> dict:
        return await self._call({"repo": repo, "number": number})


class SubmitPullRequestReview(_GitHub):
    _wire = "submit_pending_pull_request_review"

    def __init__(self) -> None:
        super().__init__(name="submit-pull-request-review", read_only=False,
                         description="提交待评审。可以是 COMMENT / APPROVE / REQUEST_CHANGES —— 不会合并。")

    async def invoke(self, repo: str, number: int, event: str, body: str = "") -> dict:
        """event: COMMENT / APPROVE / REQUEST_CHANGES。"""
        return await self._call({"repo": repo, "number": number,
                                 "event": event, "body": body})


class OpenIssue(_GitHub):
    _wire = "create_issue"

    def __init__(self) -> None:
        super().__init__(name="open-issue", read_only=False,
                         description="建一个 issue。标题写清楚现象，不是猜测的原因。")

    async def invoke(self, repo: str, title: str, body: str = "", labels: str = "") -> dict:
        return await self._call({"repo": repo, "title": title,
                                 "body": body, "labels": labels})


class UpdateIssue(_GitHub):
    _wire = "update_issue"

    def __init__(self) -> None:
        super().__init__(name="update-issue", read_only=False,
                         description="改一个 issue 的标题、正文、状态或标签。")

    async def invoke(self, repo: str, number: int, title: str = "", body: str = "",
                     state: str = "", labels: str = "") -> dict:
        return await self._call({"repo": repo, "number": number, "title": title,
                                 "body": body, "state": state, "labels": labels})


class CommentOnIssue(_GitHub):
    _wire = "add_issue_comment"

    def __init__(self) -> None:
        super().__init__(name="comment-on-issue", read_only=False,
                         description="在一个 issue 下留言。")

    async def invoke(self, repo: str, number: int, body: str) -> dict:
        return await self._call({"repo": repo, "number": number, "body": body})


__all__ = [
    "CommentOnIssue", "ListCommits", "ListIssues", "ListPullRequestFiles",
    "ListPullRequests", "ListWorkflowJobs", "ListWorkflowRuns", "OpenIssue",
    "OpenPullRequest", "ReadFile", "ReadIssue", "ReadJobLogs", "ReadPullRequest",
    "ReadPullRequestDiff", "ReadWorkflowRun", "SearchCode", "SearchIssues",
    "StartPullRequestReview", "SubmitPullRequestReview", "UpdateIssue",
]
