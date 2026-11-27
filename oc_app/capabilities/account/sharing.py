"""Account Resource indexes and draft tools. There is deliberately no Send tool."""

from contexture import Role, Tool

from oc_app.capabilities.access import services
from oc_app.modules.account.api.sharing import SharingAPI


def _api(tool: Tool) -> SharingAPI:
    return services(tool).sharing_api


class ListShareDrafts(Tool):
    def __init__(self):
        super().__init__(name="list-drafts", description="Read only this account's private, instance-local sharing drafts.", read_only=True)

    async def invoke(self) -> dict:
        return _api(self).list_drafts()


class GetShareDraft(Tool):
    def __init__(self):
        super().__init__(name="get-draft", description="Read a private sharing draft by id, including its exact revision and attachment manifest.", read_only=True)

    async def invoke(self, draft_id: str) -> dict:
        return _api(self).get_draft(draft_id)


class CreateShareDraft(Tool):
    def __init__(self):
        super().__init__(name="create-draft", description="Prepare a private Project/Team snapshot and sharing draft. This never uploads or sends it.")

    async def invoke(self, source_ref: str, *, paths: list[str] | None = None,
                     recipients: list[str] | None = None, subject: str | None = None,
                     body: str = "") -> dict:
        return _api(self).create_draft(
            source_ref, paths=paths, recipients=recipients, subject=subject, body=body,
        )


class UpdateShareDraft(Tool):
    def __init__(self):
        super().__init__(name="update-draft", description="Edit a private sharing draft using its current revision. Editing invalidates prior send confirmation.")

    async def invoke(self, draft_id: str, expected_revision: int, *, subject: str | None = None,
                     body: str | None = None, recipients: list[str] | None = None,
                     refresh_attachment: bool = False) -> dict:
        changes = {key: value for key, value in {
            "subject": subject, "body": body, "recipients": recipients,
        }.items() if value is not None}
        if refresh_attachment:
            changes["refresh_attachment"] = True
        return _api(self).update_draft(draft_id, expected_revision, **changes)


class ReadShareDraftFile(Tool):
    def __init__(self):
        super().__init__(name="read-draft-file", description="Read one bounded file in the draft's private attachment snapshot, not the live source.", read_only=True)

    async def invoke(self, draft_id: str, path: str) -> dict:
        return _api(self).read_draft_file(draft_id, path)


class EditShareDraftFile(Tool):
    def __init__(self):
        super().__init__(name="edit-draft-file", description="Edit a text attachment copy with CAS; does not change the source Project/Team and never sends.")

    async def invoke(self, draft_id: str, expected_revision: int, path: str, body: str) -> dict:
        return _api(self).edit_draft_file(draft_id, expected_revision, path, body)


class SharingRole(Role):
    def __init__(self):
        super().__init__(
            name="sharing", description="Private draft resources; the platform mailbox and final Send require a human.",
            instructions=(
                "Sharing is independent of Automation work messages. Drafts and immutable attachment "
                "copies stay in this Instance until the person reviews and sends them in the UI. "
                "Use the current draft revision for every edit. You may prepare and edit but must "
                "never substitute an Agent, script or HTTP request for the person's final Send. "
                "The platform mailbox is human-only; a Project-scoped Agent does not gain access "
                "to all of the person's platform correspondence. Draft access also checks the "
                "Agent credential's current source scope. "
                "Read an individual account://sharing/drafts/<id> resource through get-draft; "
                "Contexture publishes the argument-less draft index as a Resource."
            ),
            tools=[ListShareDrafts(), GetShareDraft(), CreateShareDraft(), UpdateShareDraft(),
                   ReadShareDraftFile(), EditShareDraftFile()],
        )
