"""Progressively disclosed Team acquisition operations over the shared facade."""

from contexture import Tool


class AcquisitionSources(Tool):
    def __init__(self): super().__init__(name="acquisition-sources", read_only=True, description="List capability sources and installed open-source check providers.")
    async def invoke(self) -> dict: return self.channels.team_ops_api.acquisition_sources()


class ListAcquisitions(Tool):
    def __init__(self): super().__init__(name="list-acquisitions", read_only=True, description="Resume persistent Team capability construction tasks.")
    async def invoke(self) -> dict: return self.channels.team_ops_api.list_acquisitions()


class GetAcquisition(Tool):
    def __init__(self): super().__init__(name="get-acquisition", read_only=True, description="Read candidates, pinned files, experiments and assessments for a Team task.")
    async def invoke(self, task_id: str) -> dict: return self.channels.team_ops_api.get_acquisition(task_id)


class CreateAcquisition(Tool):
    def __init__(self): super().__init__(name="create-acquisition", description="Start a Team capability construction record for introduction, improvement, equipment, merge, retirement, or diagnosis.")
    async def invoke(self, brief: str, target_role: str = "", goal: str = "introduce", title: str = "", request_key: str = "") -> dict:
        return self.channels.team_ops_api.create_acquisition(brief=brief, target_role=target_role, goal=goal, title=title, request_key=request_key)


class StartAcquisition(Tool):
    def __init__(self): super().__init__(name="start-capability-construction", description="Create one natural-language Team construction goal and start the dedicated collaborator on the same persistent record.")
    async def invoke(self, brief: str, target_role: str = "", request_key: str = "") -> dict:
        return await self.channels.team_ops_api.start_acquisition(
            brief=brief, target_role=target_role, request_key=request_key)


class ControlAcquisition(Tool):
    def __init__(self): super().__init__(name="control-capability-construction", description="Pause or resume automatic preparation using the current record revision and controller generation.")
    async def invoke(self, task_id: str, action: str, expected_revision: int,
                     controller_generation: int) -> dict:
        return await self.channels.team_ops_api.control_acquisition(
            task_id=task_id, action=action, expected_revision=expected_revision,
            controller_generation=controller_generation)


class SearchCapabilities(Tool):
    def __init__(self): super().__init__(name="search-capabilities", description="Search selected external sources and persist candidates; partial source failures are retained.")
    async def invoke(self, task_id: str, query: str, sources: list[str], kind: str = "any") -> dict:
        return await self.channels.team_ops_api.search_capabilities(task_id=task_id, query=query, sources=sources, kind=kind)


class ImportCapability(Tool):
    def __init__(self): super().__init__(name="import-capability", description="Add a public HTTPS source to a construction task without installing it.")
    async def invoke(self, task_id: str, url: str, kind: str = "skill") -> dict:
        return self.channels.team_ops_api.import_capability(task_id=task_id, url=url, kind=kind)


class StageCapability(Tool):
    def __init__(self): super().__init__(name="stage-capability", description="Fetch candidate files, fix their content digest, and preview them in isolation.")
    async def invoke(self, task_id: str, candidate_id: str) -> dict:
        return await self.channels.team_ops_api.stage_capability(task_id=task_id, candidate_id=candidate_id)


class CheckCapability(Tool):
    def __init__(self): super().__init__(name="check-capability", description="Run installed format and security check providers against one pinned candidate.")
    async def invoke(self, task_id: str, candidate_id: str) -> dict:
        return await self.channels.team_ops_api.check_capability(task_id=task_id, candidate_id=candidate_id)


class PrepareCapabilityChange(Tool):
    def __init__(self): super().__init__(name="prepare-capability-change", description="Prepare a versioned Team declaration change from a pinned candidate without requiring user-authored YAML.")
    async def invoke(self, task_id: str, candidate_id: str, name: str,
                     description: str, expected_revision: int,
                     request_key: str = "") -> dict:
        return self.channels.team_ops_api.prepare_capability_change(
            task_id=task_id, candidate_id=candidate_id, name=name,
            description=description, expected_revision=expected_revision,
            request_key=request_key)


class RecordTargetValidation(Tool):
    def __init__(self): super().__init__(name="record-target-validation", description="Verify a real Hands provider Session, then bind its task evidence to one exact prepared change revision.")
    async def invoke(self, task_id: str, change_id: str, expected_revision: int,
                     target_hand: str, provider_run_ref: str, outcome: str,
                     summary: str, evidence_refs: list[str],
                     policy_version: str = "team-target-v1") -> dict:
        return self.channels.team_ops_api.record_target_validation(
            task_id=task_id, change_id=change_id,
            expected_revision=expected_revision, target_hand=target_hand,
            provider_run_ref=provider_run_ref, outcome=outcome,
            summary=summary, evidence_refs=evidence_refs,
            policy_version=policy_version)


class SubmitCapabilityChange(Tool):
    def __init__(self): super().__init__(name="submit-capability-change", description="Submit a prepared change with target-Hand evidence for human review; never approve or apply it.")
    async def invoke(self, task_id: str, change_id: str,
                     expected_revision: int, request_key: str = "") -> dict:
        return self.channels.team_ops_api.submit_capability_change(
            task_id=task_id, change_id=change_id,
            expected_revision=expected_revision, request_key=request_key)


class PromoteCapability(Tool):
    def __init__(self): super().__init__(name="promote-capability", description="Submit an explicit adaptation YAML and stated evidence as a Team Draft; never apply.")
    async def invoke(self, task_id: str, candidate_id: str, name: str, body: str, evidence: str) -> dict:
        return self.channels.team_ops_api.promote_capability(task_id=task_id, candidate_id=candidate_id, name=name, body=body, evidence=evidence)
