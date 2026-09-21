"""Generated from an MCP tools/list contract.  DO NOT EDIT."""

from __future__ import annotations

from typing import Any

from oc_app.capabilities.team.external_mcp.tool import ExternalMcpTool

CONTRACT_DIGEST = 'sha256:4c2828da7537c75bda090271b403c7ec4378a75aa216c6ad58699e92f4999cff'

class ActionsGet(ExternalMcpTool):
    binding_id = 'github-mcp'
    wire_name = 'actions_get'
    input_schema = {'type': 'object', 'properties': {'method': {'type': 'string', 'description': 'The method to execute', 'enum': ['get_workflow', 'get_workflow_run', 'get_workflow_job', 'download_workflow_run_artifact', 'get_workflow_run_usage', 'get_workflow_run_logs_url']}, 'owner': {'type': 'string', 'description': 'Repository owner', 'x-mcp-header': 'owner'}, 'repo': {'type': 'string', 'description': 'Repository name', 'x-mcp-header': 'repo'}, 'resource_id': {'type': 'string', 'description': 'The unique identifier of the resource. This will vary based on the "method" provided, so ensure you provide the correct ID:\n- Provide a workflow ID or workflow file name (e.g. ci.yaml) for \'get_workflow\' method.\n- Provide a workflow run ID for \'get_workflow_run\', \'get_workflow_run_usage\', and \'get_workflow_run_logs_url\' methods.\n- Provide an artifact ID for \'download_workflow_run_artifact\' method.\n- Provide a job ID for \'get_workflow_job\' method.\n'}}, 'required': ['method', 'owner', 'repo', 'resource_id']}

    def __init__(self) -> None:
        super().__init__(description='Get details about specific GitHub Actions resources.\nUse this tool to get details about individual workflows, workflow runs, jobs, and artifacts by their unique IDs.\n', read_only=True)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class ActionsList(ExternalMcpTool):
    binding_id = 'github-mcp'
    wire_name = 'actions_list'
    input_schema = {'type': 'object', 'properties': {'method': {'type': 'string', 'description': 'The action to perform', 'enum': ['list_workflows', 'list_workflow_runs', 'list_workflow_jobs', 'list_workflow_run_artifacts']}, 'owner': {'type': 'string', 'description': 'Repository owner', 'x-mcp-header': 'owner'}, 'page': {'type': 'number', 'description': 'Page number for pagination (default: 1)', 'minimum': 1}, 'perPage': {'type': 'number', 'description': 'Results per page for pagination (default: 30, max: 100)', 'minimum': 1, 'maximum': 100}, 'repo': {'type': 'string', 'description': 'Repository name', 'x-mcp-header': 'repo'}, 'resource_id': {'type': 'string', 'description': 'The unique identifier of the resource. This will vary based on the "method" provided, so ensure you provide the correct ID:\n- Do not provide any resource ID for \'list_workflows\' method.\n- Provide a workflow ID or workflow file name (e.g. ci.yaml) for \'list_workflow_runs\' method, or omit to list all workflow runs in the repository.\n- Provide a workflow run ID for \'list_workflow_jobs\' and \'list_workflow_run_artifacts\' methods.\n'}, 'workflow_jobs_filter': {'type': 'object', 'properties': {'filter': {'type': 'string', 'description': 'Filters jobs by their completed_at timestamp', 'enum': ['latest', 'all']}}, 'description': "Filters for workflow jobs. **ONLY** used when method is 'list_workflow_jobs'"}, 'workflow_runs_filter': {'type': 'object', 'properties': {'actor': {'type': 'string', 'description': "Filter to a specific GitHub user's workflow runs."}, 'branch': {'type': 'string', 'description': 'Filter workflow runs to a specific Git branch. Use the name of the branch.'}, 'event': {'type': 'string', 'description': 'Filter workflow runs to a specific event type', 'enum': ['branch_protection_rule', 'check_run', 'check_suite', 'create', 'delete', 'deployment', 'deployment_status', 'discussion', 'discussion_comment', 'fork', 'gollum', 'issue_comment', 'issues', 'label', 'merge_group', 'milestone', 'page_build', 'public', 'pull_request', 'pull_request_review', 'pull_request_review_comment', 'pull_request_target', 'push', 'registry_package', 'release', 'repository_dispatch', 'schedule', 'status', 'watch', 'workflow_call', 'workflow_dispatch', 'workflow_run']}, 'status': {'type': 'string', 'description': 'Filter workflow runs to only runs with a specific status', 'enum': ['queued', 'in_progress', 'completed', 'requested', 'waiting']}}, 'description': "Filters for workflow runs. **ONLY** used when method is 'list_workflow_runs'"}}, 'required': ['method', 'owner', 'repo']}

    def __init__(self) -> None:
        super().__init__(description='Tools for listing GitHub Actions resources.\nUse this tool to list workflows in a repository, or list workflow runs, jobs, and artifacts for a specific workflow or workflow run.\n', read_only=True)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class AddIssueComment(ExternalMcpTool):
    binding_id = 'github-mcp'
    wire_name = 'add_issue_comment'
    input_schema = {'type': 'object', 'properties': {'body': {'type': 'string', 'description': 'Comment content. Required unless reaction is provided.', 'minLength': 1}, 'comment_id': {'type': 'integer', 'description': 'The numeric ID of the issue or pull request comment to react to. Use this for reactions to comments; omit it to react to the issue or pull request itself. Cannot be combined with body.', 'minimum': 1}, 'issue_number': {'type': 'number', 'description': 'Issue or pull request number to comment on or react to.'}, 'owner': {'type': 'string', 'description': 'Repository owner', 'x-mcp-header': 'owner'}, 'reaction': {'type': 'string', 'description': 'Emoji reaction to add. Required unless body is provided.', 'enum': ['+1', '-1', 'laugh', 'confused', 'heart', 'hooray', 'rocket', 'eyes']}, 'repo': {'type': 'string', 'description': 'Repository name', 'x-mcp-header': 'repo'}}, 'required': ['owner', 'repo', 'issue_number']}

    def __init__(self) -> None:
        super().__init__(description='Add a comment and/or reaction to a specific issue or issue comment in a GitHub repository. Use this tool with pull requests as well (in this case pass pull request number as issue_number), but only if user is not asking specifically to add or react to review comments. At least one of body or reaction is required.', read_only=False)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class CreatePullRequest(ExternalMcpTool):
    binding_id = 'github-mcp'
    wire_name = 'create_pull_request'
    input_schema = {'type': 'object', 'properties': {'base': {'type': 'string', 'description': 'Branch to merge into'}, 'body': {'type': 'string', 'description': 'PR description'}, 'draft': {'type': 'boolean', 'description': 'Create as draft PR'}, 'head': {'type': 'string', 'description': 'Branch containing changes'}, 'maintainer_can_modify': {'type': 'boolean', 'description': 'Allow maintainer edits'}, 'owner': {'type': 'string', 'description': 'Repository owner', 'x-mcp-header': 'owner'}, 'repo': {'type': 'string', 'description': 'Repository name', 'x-mcp-header': 'repo'}, 'reviewers': {'type': 'array', 'items': {'type': 'string'}, 'description': 'GitHub usernames or ORG/team-slug team reviewers to request reviews from'}, 'title': {'type': 'string', 'description': 'PR title'}}, 'required': ['owner', 'repo', 'title', 'head', 'base']}

    def __init__(self) -> None:
        super().__init__(description='Create a new pull request in a GitHub repository.', read_only=False)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class GetFileContents(ExternalMcpTool):
    binding_id = 'github-mcp'
    wire_name = 'get_file_contents'
    input_schema = {'type': 'object', 'properties': {'fields': {'type': 'array', 'items': {'type': 'string', 'enum': ['type', 'name', 'path', 'size', 'sha', 'url', 'git_url', 'html_url', 'download_url']}, 'description': "Subset of fields to return for each entry when the path is a directory. If omitted, all fields are returned. Ignored when the path is a single file. Use this to reduce response size when listing directories and you only need specific fields, e.g. just 'name' and 'type'."}, 'owner': {'type': 'string', 'description': 'Repository owner (username or organization)', 'x-mcp-header': 'owner'}, 'path': {'type': 'string', 'description': 'Path to file/directory', 'default': '/'}, 'ref': {'type': 'string', 'description': 'Accepts optional git refs such as `refs/tags/{tag}`, `refs/heads/{branch}` or `refs/pull/{pr_number}/head`'}, 'repo': {'type': 'string', 'description': 'Repository name', 'x-mcp-header': 'repo'}, 'sha': {'type': 'string', 'description': 'Accepts optional commit SHA. If specified, it will be used instead of ref'}}, 'required': ['owner', 'repo']}

    def __init__(self) -> None:
        super().__init__(description='Get the contents of a file or directory from a GitHub repository', read_only=True)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class GetJobLogs(ExternalMcpTool):
    binding_id = 'github-mcp'
    wire_name = 'get_job_logs'
    input_schema = {'type': 'object', 'properties': {'failed_only': {'type': 'boolean', 'description': 'When true, gets logs for all failed jobs in the workflow run specified by run_id. Requires run_id to be provided.'}, 'job_id': {'type': 'number', 'description': 'The unique identifier of the workflow job. Required when getting logs for a single job.'}, 'owner': {'type': 'string', 'description': 'Repository owner', 'x-mcp-header': 'owner'}, 'repo': {'type': 'string', 'description': 'Repository name', 'x-mcp-header': 'repo'}, 'return_content': {'type': 'boolean', 'description': 'Returns actual log content instead of URLs'}, 'run_id': {'type': 'number', 'description': 'The unique identifier of the workflow run. Required when failed_only is true to get logs for all failed jobs in the run.'}, 'tail_lines': {'type': 'number', 'description': 'Number of lines to return from the end of the log', 'default': 500}}, 'required': ['owner', 'repo']}

    def __init__(self) -> None:
        super().__init__(description='Get logs for GitHub Actions workflow jobs.\nUse this tool to retrieve logs for a specific job or all failed jobs in a workflow run.\nFor single job logs, provide job_id. For all failed jobs in a run, provide run_id with failed_only=true.\n', read_only=True)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class IssueRead(ExternalMcpTool):
    binding_id = 'github-mcp'
    wire_name = 'issue_read'
    input_schema = {'type': 'object', 'properties': {'issue_number': {'type': 'number', 'description': 'The number of the issue'}, 'method': {'type': 'string', 'description': 'The read operation to perform on a single issue.\nOptions are:\n1. get - Get issue details. Also returns best-effort hierarchy flags (`has_parent`, `has_children`); `parent` and `sub_issues_summary` are optional relationship summaries, and `closed_by_pull_requests` summarizes the pull requests configured to close the issue as `total_count` plus up to 5 `references`.\n2. get_comments - Get issue comments.\n3. get_sub_issues - Get sub-issues (children) of the issue.\n4. get_parent - Get the parent issue, if this issue is a sub-issue of another.\n5. get_labels - Get labels assigned to the issue.\n', 'enum': ['get', 'get_comments', 'get_sub_issues', 'get_parent', 'get_labels']}, 'owner': {'type': 'string', 'description': 'The owner of the repository', 'x-mcp-header': 'owner'}, 'page': {'type': 'number', 'description': 'Page number for pagination (min 1)', 'minimum': 1}, 'perPage': {'type': 'number', 'description': 'Results per page for pagination (min 1, max 100)', 'minimum': 1, 'maximum': 100}, 'repo': {'type': 'string', 'description': 'The name of the repository', 'x-mcp-header': 'repo'}}, 'required': ['method', 'owner', 'repo', 'issue_number']}

    def __init__(self) -> None:
        super().__init__(description='Get information about a specific issue in a GitHub repository.', read_only=True)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class IssueWrite(ExternalMcpTool):
    binding_id = 'github-mcp'
    wire_name = 'issue_write'
    input_schema = {'type': 'object', 'properties': {'assignees': {'type': 'array', 'items': {'type': 'string'}, 'description': 'Usernames to assign to this issue'}, 'body': {'type': 'string', 'description': 'Issue body content'}, 'duplicate_of': {'type': 'number', 'description': "Issue number that this issue is a duplicate of. Required when state_reason is 'duplicate'."}, 'issue_fields': {'type': 'array', 'items': {'type': 'object', 'properties': {'delete': {'type': 'boolean', 'description': "Set to true to clear this field's current value on the issue. When false or omitted, this property is ignored. Cannot be true when 'value' or 'field_option_name' is provided."}, 'field_name': {'type': 'string', 'description': 'Issue field name (case-insensitive). Must match a field returned by list_issue_fields for this repository or its organization.'}, 'field_option_name': {'type': 'string', 'description': "Option name for single-select fields. Validated against the field's options before the API call. Cannot be combined with 'value' or 'delete: true'."}, 'value': {'type': ['string', 'number', 'boolean'], 'description': "Value to set. Use for text, number, and date fields (date as YYYY-MM-DD). For single-select fields, prefer 'field_option_name' so the option is validated before the API call. Cannot be combined with 'field_option_name' or 'delete: true'."}}, 'required': ['field_name'], 'additionalProperties': False}, 'description': "Issue field values to set or clear. Each item requires 'field_name' and exactly one of 'value', 'field_option_name', or 'delete: true'."}, 'issue_number': {'type': 'number', 'description': 'Issue number to update'}, 'labels': {'type': 'array', 'items': {'type': 'string'}, 'description': 'Labels to apply to this issue'}, 'method': {'type': 'string', 'description': "Write operation to perform on a single issue.\nOptions are:\n- 'create' - creates a new issue.\n- 'update' - updates an existing issue.\n", 'enum': ['create', 'update']}, 'milestone': {'type': 'number', 'description': 'Milestone number'}, 'owner': {'type': 'string', 'description': 'Repository owner', 'x-mcp-header': 'owner'}, 'parent_issue_number': {'type': 'number', 'description': "Issue number of the parent issue. Only used when method is 'create' and cannot be combined with issue_fields. The new issue is created and attached to this parent in the same operation.", 'minimum': 1}, 'parent_owner': {'type': 'string', 'description': "Repository owner of the parent issue. Must be provided with parent_repo. Omit both to use owner and repo. Only used when method is 'create' and parent_issue_number is provided."}, 'parent_repo': {'type': 'string', 'description': "Repository name of the parent issue. Must be provided with parent_owner. Omit both to use owner and repo. Only used when method is 'create' and parent_issue_number is provided."}, 'repo': {'type': 'string', 'description': 'Repository name', 'x-mcp-header': 'repo'}, 'state': {'type': 'string', 'description': 'New state', 'enum': ['open', 'closed']}, 'state_reason': {'type': 'string', 'description': 'Reason for the state change. Ignored unless state is changed.', 'enum': ['completed', 'not_planned', 'duplicate']}, 'title': {'type': 'string', 'description': 'Issue title'}, 'type': {'description': "Type of this issue. For updates, pass null to remove the current type. Only use if issue types are enabled for this repository. Use list_issue_types to get valid type values for this repository or its owner organization. If the repository doesn't support issue types, omit this parameter.", 'anyOf': [{'type': 'string', 'minLength': 1}, {'type': 'null'}]}}, 'required': ['method', 'owner', 'repo']}

    def __init__(self) -> None:
        super().__init__(description='Create a new or update an existing issue in a GitHub repository.', read_only=False)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class ListCommits(ExternalMcpTool):
    binding_id = 'github-mcp'
    wire_name = 'list_commits'
    input_schema = {'type': 'object', 'properties': {'author': {'type': 'string', 'description': 'Author username or email address to filter commits by'}, 'fields': {'type': 'array', 'items': {'type': 'string', 'enum': ['sha', 'html_url', 'commit', 'author', 'committer']}, 'description': "Subset of fields to return for each commit. If omitted, all fields are returned. Use this to reduce response size when you only need specific fields, e.g. just 'sha' and 'html_url'."}, 'owner': {'type': 'string', 'description': 'Repository owner', 'x-mcp-header': 'owner'}, 'page': {'type': 'number', 'description': 'Page number for pagination (min 1)', 'minimum': 1}, 'path': {'type': 'string', 'description': 'Only commits containing this file path will be returned'}, 'perPage': {'type': 'number', 'description': 'Results per page for pagination (min 1, max 100)', 'minimum': 1, 'maximum': 100}, 'repo': {'type': 'string', 'description': 'Repository name', 'x-mcp-header': 'repo'}, 'sha': {'type': 'string', 'description': 'Commit SHA, branch or tag name to list commits of. If not provided, uses the default branch of the repository. If a commit SHA is provided, will list commits up to that SHA.'}, 'since': {'type': 'string', 'description': 'Only commits after this date will be returned (ISO 8601 format: YYYY-MM-DDTHH:MM:SSZ or YYYY-MM-DD)'}, 'until': {'type': 'string', 'description': 'Only commits before this date will be returned (ISO 8601 format: YYYY-MM-DDTHH:MM:SSZ or YYYY-MM-DD)'}}, 'required': ['owner', 'repo']}

    def __init__(self) -> None:
        super().__init__(description='Get list of commits of a branch in a GitHub repository. Returns at least 30 results per page by default, but can return more if specified using the perPage parameter (up to 100).', read_only=True)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class ListIssues(ExternalMcpTool):
    binding_id = 'github-mcp'
    wire_name = 'list_issues'
    input_schema = {'type': 'object', 'properties': {'after': {'type': 'string', 'description': 'Cursor for pagination. Use the cursor from the previous response.'}, 'direction': {'type': 'string', 'description': "Order direction. If provided, the 'orderBy' also needs to be provided.", 'enum': ['ASC', 'DESC']}, 'field_filters': {'type': 'array', 'items': {'type': 'object', 'properties': {'field_name': {'type': 'string', 'description': 'Name of the custom field (e.g. "Priority"). Case-insensitive.'}, 'value': {'type': 'string', 'description': 'Value to filter on. For single-select fields, the option name (e.g. "P1"). For dates, YYYY-MM-DD. For numbers, the numeric value as a string. For text, the text value.'}}, 'required': ['field_name', 'value']}, 'description': 'Filter by custom issue field values. Each entry takes a field_name and a value; the server looks up the field and coerces the value to its type (single-select option name, text, number, or YYYY-MM-DD date).'}, 'fields': {'type': 'array', 'items': {'type': 'string', 'enum': ['number', 'title', 'body', 'state', 'user', 'labels', 'assignees', 'comments', 'created_at', 'updated_at', 'field_values']}, 'description': "Subset of fields to return for each issue. If omitted, all fields are returned. Use this to reduce response size when you only need specific fields; omitting 'body' and 'field_values' in particular drops the largest per-result data."}, 'labels': {'type': 'array', 'items': {'type': 'string'}, 'description': 'Filter by labels'}, 'orderBy': {'type': 'string', 'description': "Order issues by field. If provided, the 'direction' also needs to be provided.", 'enum': ['CREATED_AT', 'UPDATED_AT', 'COMMENTS']}, 'owner': {'type': 'string', 'description': 'Repository owner', 'x-mcp-header': 'owner'}, 'perPage': {'type': 'number', 'description': 'Results per page for pagination (min 1, max 100)', 'minimum': 1, 'maximum': 100}, 'repo': {'type': 'string', 'description': 'Repository name', 'x-mcp-header': 'repo'}, 'since': {'type': 'string', 'description': 'Filter by date (ISO 8601 timestamp)'}, 'state': {'type': 'string', 'description': 'Filter by state, by default both open and closed issues are returned when not provided', 'enum': ['OPEN', 'CLOSED']}}, 'required': ['owner', 'repo']}

    def __init__(self) -> None:
        super().__init__(description="List issues in a GitHub repository. For pagination, use the 'endCursor' from the previous response's 'pageInfo' in the 'after' parameter.", read_only=True)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class ListPullRequests(ExternalMcpTool):
    binding_id = 'github-mcp'
    wire_name = 'list_pull_requests'
    input_schema = {'type': 'object', 'properties': {'base': {'type': 'string', 'description': 'Filter by base branch'}, 'direction': {'type': 'string', 'description': 'Sort direction', 'enum': ['asc', 'desc']}, 'fields': {'type': 'array', 'items': {'type': 'string', 'enum': ['number', 'title', 'body', 'state', 'draft', 'merged', 'mergeable_state', 'html_url', 'user', 'labels', 'assignees', 'requested_reviewers', 'merged_by', 'head', 'base', 'additions', 'deletions', 'changed_files', 'commits', 'comments', 'created_at', 'updated_at', 'closed_at', 'merged_at', 'milestone']}, 'description': "Subset of fields to return for each pull request. If omitted, all fields are returned. Use this to reduce response size when you only need specific fields; omitting 'body' in particular drops the largest per-result data."}, 'head': {'type': 'string', 'description': 'Filter by head user/org and branch'}, 'owner': {'type': 'string', 'description': 'Repository owner', 'x-mcp-header': 'owner'}, 'page': {'type': 'number', 'description': 'Page number for pagination (min 1)', 'minimum': 1}, 'perPage': {'type': 'number', 'description': 'Results per page for pagination (min 1, max 100)', 'minimum': 1, 'maximum': 100}, 'repo': {'type': 'string', 'description': 'Repository name', 'x-mcp-header': 'repo'}, 'sort': {'type': 'string', 'description': 'Sort by', 'enum': ['created', 'updated', 'popularity', 'long-running']}, 'state': {'type': 'string', 'description': 'Filter by state', 'enum': ['open', 'closed', 'all']}}, 'required': ['owner', 'repo']}

    def __init__(self) -> None:
        super().__init__(description='List pull requests in a GitHub repository. If the user specifies an author, then DO NOT use this tool and use the search_pull_requests tool instead.', read_only=True)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class PullRequestRead(ExternalMcpTool):
    binding_id = 'github-mcp'
    wire_name = 'pull_request_read'
    input_schema = {'type': 'object', 'properties': {'after': {'type': 'string', 'description': "Cursor for pagination, used only by the get_review_comments method. Pass the endCursor from the previous page's PageInfo to fetch the next page."}, 'method': {'type': 'string', 'description': "Action to specify what pull request data needs to be retrieved from GitHub. \nPossible options: \n 1. get - Get details of a specific pull request.\n 2. get_diff - Get the diff of a pull request.\n 3. get_status - Get combined commit status of a head commit in a pull request.\n 4. get_files - Get the list of files changed in a pull request. Use with pagination parameters to control the number of results returned.\n 5. get_commits - Get the list of commits on a pull request. Use with pagination parameters to control the number of results returned.\n 6. get_review_comments - Get review threads on a pull request. Each thread contains logically grouped review comments made on the same code location during pull request reviews. Returns thread metadata and comments with nullable current and original line-range coordinates (line, start_line, original_line, original_start_line). Current coordinates are omitted when unavailable, such as for outdated comments. Use cursor-based pagination (perPage, after) to control results.\n 7. get_reviews - Get the reviews on a pull request. When asked for review comments, use get_review_comments method. Use with pagination parameters to control the number of results returned.\n 8. get_comments - Get comments on a pull request. Use this if user doesn't specifically want review comments. Use with pagination parameters to control the number of results returned.\n 9. get_check_runs - Get check runs for the head commit of a pull request. Check runs are the individual CI/CD jobs and checks that run on the PR.\n", 'enum': ['get', 'get_diff', 'get_status', 'get_files', 'get_commits', 'get_review_comments', 'get_reviews', 'get_comments', 'get_check_runs']}, 'owner': {'type': 'string', 'description': 'Repository owner', 'x-mcp-header': 'owner'}, 'page': {'type': 'number', 'description': 'Page number for pagination (min 1)', 'minimum': 1}, 'perPage': {'type': 'number', 'description': 'Results per page for pagination (min 1, max 100)', 'minimum': 1, 'maximum': 100}, 'pullNumber': {'type': 'number', 'description': 'Pull request number'}, 'repo': {'type': 'string', 'description': 'Repository name', 'x-mcp-header': 'repo'}}, 'required': ['method', 'owner', 'repo', 'pullNumber']}

    def __init__(self) -> None:
        super().__init__(description='Get information on a specific pull request in GitHub repository.', read_only=True)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class PullRequestReviewWrite(ExternalMcpTool):
    binding_id = 'github-mcp'
    wire_name = 'pull_request_review_write'
    input_schema = {'type': 'object', 'properties': {'body': {'type': 'string', 'description': 'Review comment text'}, 'commitID': {'type': 'string', 'description': 'SHA of commit to review'}, 'event': {'type': 'string', 'description': 'Review action to perform.', 'enum': ['APPROVE', 'REQUEST_CHANGES', 'COMMENT']}, 'method': {'type': 'string', 'description': 'The write operation to perform on pull request review.', 'enum': ['create', 'submit_pending', 'delete_pending', 'resolve_thread', 'unresolve_thread']}, 'owner': {'type': 'string', 'description': 'Repository owner', 'x-mcp-header': 'owner'}, 'pullNumber': {'type': 'number', 'description': 'Pull request number'}, 'repo': {'type': 'string', 'description': 'Repository name', 'x-mcp-header': 'repo'}, 'threadId': {'type': 'string', 'description': 'The node ID of the review thread (e.g., PRRT_kwDOxxx). Required for resolve_thread and unresolve_thread methods. Get thread IDs from pull_request_read with method get_review_comments.'}}, 'required': ['method', 'owner', 'repo', 'pullNumber']}

    def __init__(self) -> None:
        super().__init__(description='Create and/or submit, delete review of a pull request.\n\nAvailable methods:\n- create: Create a new review of a pull request. If "event" parameter is provided, the review is submitted. If "event" is omitted, a pending review is created.\n- submit_pending: Submit an existing pending review of a pull request. This requires that a pending review exists for the current user on the specified pull request. The "body" and "event" parameters are used when submitting the review.\n- delete_pending: Delete an existing pending review of a pull request. This requires that a pending review exists for the current user on the specified pull request.\n- resolve_thread: Resolve a review thread. Requires only "threadId" parameter with the thread\'s node ID (e.g., PRRT_kwDOxxx). The owner, repo, and pullNumber parameters are not used for this method. Resolving an already-resolved thread is a no-op.\n- unresolve_thread: Unresolve a previously resolved review thread. Requires only "threadId" parameter. The owner, repo, and pullNumber parameters are not used for this method. Unresolving an already-unresolved thread is a no-op.\n', read_only=False)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class SearchCode(ExternalMcpTool):
    binding_id = 'github-mcp'
    wire_name = 'search_code'
    input_schema = {'type': 'object', 'properties': {'fields': {'type': 'array', 'items': {'type': 'string', 'enum': ['name', 'path', 'sha', 'repository', 'text_matches']}, 'description': "Subset of fields to return for each code search result. If omitted, all fields are returned. Use this to reduce response size when you only need specific fields; omitting 'repository' and 'text_matches' in particular drops the largest per-result data."}, 'order': {'type': 'string', 'description': 'Sort order for results', 'enum': ['asc', 'desc']}, 'page': {'type': 'number', 'description': 'Page number for pagination (min 1)', 'minimum': 1}, 'perPage': {'type': 'number', 'description': 'Results per page for pagination (min 1, max 100)', 'minimum': 1, 'maximum': 100}, 'query': {'type': 'string', 'description': 'Search query (GitHub code search REST). Implicit AND between terms; supports `OR`, `NOT`, and `"quoted phrase"` for exact match. Qualifiers: `repo:owner/repo`, `org:`, `user:`, `language:`, `path:dir` (prefix match), `filename:exact.ext`, `extension:`, `in:file`, `in:path`, `size:`, `is:archived`, `is:fork`. Max 256 chars. Examples: `WithContext language:go org:github`; `"package main" repo:o/r`; `func extension:go path:cmd repo:o/r`; `NOT TODO language:go repo:o/r`.'}, 'sort': {'type': 'string', 'description': "Sort field ('indexed' only)"}}, 'required': ['query']}

    def __init__(self) -> None:
        super().__init__(description="Fast and precise code search across ALL GitHub repositories using GitHub's native search engine. Best for finding exact symbols, functions, classes, or specific code patterns.", read_only=True)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class SearchIssues(ExternalMcpTool):
    binding_id = 'github-mcp'
    wire_name = 'search_issues'
    input_schema = {'type': 'object', 'properties': {'fields': {'type': 'array', 'items': {'type': 'string', 'enum': ['number', 'title', 'body', 'state', 'state_reason', 'draft', 'locked', 'html_url', 'user', 'author_association', 'labels', 'assignee', 'assignees', 'milestone', 'comments', 'reactions', 'created_at', 'updated_at', 'closed_at', 'closed_by', 'type', 'repository_url', 'pull_request', 'field_values']}, 'description': "Subset of fields to return for each issue result. If omitted, all fields are returned. Use this to reduce response size when you only need specific fields; omitting 'body', 'reactions', and 'labels' in particular drops the largest per-result data."}, 'order': {'type': 'string', 'description': 'Sort order', 'enum': ['asc', 'desc']}, 'owner': {'type': 'string', 'description': 'Optional repository owner. If provided with repo, only issues for this repository are listed.', 'x-mcp-header': 'owner'}, 'page': {'type': 'number', 'description': 'Page number for pagination (min 1)', 'minimum': 1}, 'perPage': {'type': 'number', 'description': 'Results per page for pagination (min 1, max 100)', 'minimum': 1, 'maximum': 100}, 'query': {'type': 'string', 'description': 'The search query, as natural language. When the user gives alternative wordings, include them as plain words rather than joining them with OR.'}, 'repo': {'type': 'string', 'description': 'Optional repository name. If provided with owner, only issues for this repository are listed.', 'x-mcp-header': 'repo'}, 'sort': {'type': 'string', 'description': 'Sort field by number of matches of categories, defaults to best match', 'enum': ['comments', 'reactions', 'reactions-+1', 'reactions--1', 'reactions-smile', 'reactions-thinking_face', 'reactions-heart', 'reactions-tada', 'interactions', 'created', 'updated']}}, 'required': ['query']}

    def __init__(self) -> None:
        super().__init__(description='Search issues using natural-language semantic matching. Best for conceptual or paraphrased queries (e.g. "login fails after password reset"). Already scoped to is:issue.', read_only=True)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


TOOLS = (ActionsGet, ActionsList, AddIssueComment, CreatePullRequest, GetFileContents, GetJobLogs, IssueRead, IssueWrite, ListCommits, ListIssues, ListPullRequests, PullRequestRead, PullRequestReviewWrite, SearchCode, SearchIssues)

__all__ = ['ActionsGet', 'ActionsList', 'AddIssueComment', 'CreatePullRequest', 'GetFileContents', 'GetJobLogs', 'IssueRead', 'IssueWrite', 'ListCommits', 'ListIssues', 'ListPullRequests', 'PullRequestRead', 'PullRequestReviewWrite', 'SearchCode', 'SearchIssues', 'TOOLS', 'CONTRACT_DIGEST']
