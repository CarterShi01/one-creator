"""Team background-learning Tools shared by agents and Cockpit."""

from contexture import Tool

from oc_app.capabilities.access import services


class ListLearningTasks(Tool):
    def __init__(self): super().__init__(name="list-learning-tasks", read_only=True, description="List daily/weekly Session-learning tasks and their reviewable recommendations.")
    async def invoke(self) -> dict: return services(self).team_ops_api.learning_overview()


class GetLearningTask(Tool):
    def __init__(self): super().__init__(name="get-learning-task", read_only=True, description="Read one learning task, its batches, coverage and recommendations.")
    async def invoke(self, task_id: str) -> dict: return services(self).team_ops_api.get_learning_task(task_id)


class CreateLearningTask(Tool):
    def __init__(self): super().__init__(name="create-learning-task", description="Create a daily or weekly background-learning task from an explicitly authorized Session scope.")
    async def invoke(self, title: str, objective: str, cadence: str, hour: int, minute: int,
                     weekday: int = 0, source: str = "resident-assistant", authorization: str = "") -> dict:
        return services(self).team_ops_api.create_learning_task(title=title, objective=objective,
            cadence=cadence, hour=hour, minute=minute, weekday=weekday,
            source=source, authorization=authorization)


class CollectLearningEvidence(Tool):
    def __init__(self): super().__init__(name="collect-learning-evidence", description="Create a bounded batch from authorized, previously unseen Session evidence; return references and excerpts without copying a transcript library.")
    async def invoke(self, task_id: str) -> dict:
        return await services(self).team_ops_api.collect_learning_evidence(task_id)


class SubmitLearningRecommendations(Tool):
    def __init__(self): super().__init__(name="submit-learning-recommendations", description="Submit evidence-backed recommendations for one learning batch; never create or approve a Team change.")
    async def invoke(self, task_id: str, batch_id: str, recommendations: list[dict]) -> dict:
        return services(self).team_ops_api.submit_learning_recommendations(
            task_id=task_id, batch_id=batch_id, recommendations=recommendations)


class ControlLearningTask(Tool):
    def __init__(self): super().__init__(name="control-learning-task", description="Run, pause, or resume one provider-native background-learning task.")
    async def invoke(self, task_id: str, action: str) -> dict:
        return services(self).team_ops_api.control_learning_task(task_id=task_id, action=action)


class DecideLearningRecommendation(Tool):
    def __init__(self): super().__init__(name="decide-learning-recommendation", description="Move a recommendation into capability construction, dismiss it with a reason, or defer it.")
    async def invoke(self, recommendation_id: str, action: str, reason: str) -> dict:
        return await services(self).team_ops_api.decide_learning_recommendation(
            recommendation_id=recommendation_id, action=action, reason=reason)
