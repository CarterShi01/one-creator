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
    async def invoke(self, brief: str, target_role: str = "", goal: str = "introduce", title: str = "") -> dict:
        return self.channels.team_ops_api.create_acquisition(brief=brief, target_role=target_role, goal=goal, title=title)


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


class PromoteCapability(Tool):
    def __init__(self): super().__init__(name="promote-capability", description="Submit an explicit adaptation YAML and stated evidence as a Team Draft; never apply.")
    async def invoke(self, task_id: str, candidate_id: str, name: str, body: str, evidence: str) -> dict:
        return self.channels.team_ops_api.promote_capability(task_id=task_id, candidate_id=candidate_id, name=name, body=body, evidence=evidence)
