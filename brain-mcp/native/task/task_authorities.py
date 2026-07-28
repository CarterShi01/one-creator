"""Cross-domain URI resolution through each domain's public read API."""

import _repo
from task_errors import ValidationError


class AuthoritySnapshot:
    def __init__(self, extra_surface_refs=()):
        goal_api = _repo.goal_api()
        project_api = _repo.project_api()
        team_api = _repo.team_api()
        infra_api = _repo.infra_api()
        self.projects = {"project://%s" % item["slug"]: item for item in project_api.projects()}
        self.goals = {"goal://%s" % item["slug"]: item for item in goal_api.goals()}
        self.agents = dict(team_api.agents())
        self.hands = {"hand://%s" % item["name"]: item for item in infra_api.hands()}
        self.coordinators = set()
        self.surfaces = set(extra_surface_refs or ())
        for ref, view in self.agents.items():
            if view.get("is_orchestrator"):
                self.coordinators.add(ref)
        for hand_ref in self.hands:
            for project_ref in self.projects:
                slug = project_ref[len("project://"):]
                self.surfaces.add("%s/%s" % (hand_ref, slug))
        self.backends = {}
        for provider in infra_api.task_backend_specs():
            self.backends[provider["ref"]] = provider
            self.surfaces.add(provider["surface_ref"])

    def validate_task_metadata(self, metadata, extension_uri):
        extension = (metadata or {}).get(extension_uri) or {}
        project_ref = extension.get("projectRef")
        if project_ref not in self.projects:
            raise ValidationError("projectRef does not resolve")
        for goal_ref in extension.get("goalRefs") or []:
            if goal_ref not in self.goals:
                raise ValidationError("goalRef does not resolve: %s" % goal_ref)
        assigned_ref = extension.get("assignedAgentRef")
        if assigned_ref not in self.agents:
            raise ValidationError("assignedAgentRef does not resolve")
        coordinator_ref = extension.get("coordinatorRef")
        if coordinator_ref is not None and coordinator_ref not in self.agents:
            raise ValidationError("coordinatorRef does not resolve")
        execution = extension.get("execution") or {}
        backend_ref = execution.get("backendRef")
        if backend_ref is not None and backend_ref not in self.backends:
            raise ValidationError("backendRef does not resolve")
        expected_surface = None
        if backend_ref is not None:
            expected_surface = self.backends[backend_ref]["surface_ref"]
        supplied_surface = execution.get("surfaceRef")
        if backend_ref is None and supplied_surface is not None:
            raise ValidationError("direct Task surfaceRef belongs to TaskAttempt handRef")
        if supplied_surface is not None and supplied_surface not in self.surfaces:
            raise ValidationError("surfaceRef does not resolve")
        if expected_surface is not None and supplied_surface not in (None, expected_surface):
            raise ValidationError("surfaceRef does not match Team/Infra authority")
        if expected_surface is not None:
            execution["surfaceRef"] = expected_surface
        return metadata

    def validate_hand_for_agent(self, hand_ref, agent_ref):
        hand = self.hands.get(hand_ref)
        if hand is None:
            raise ValidationError("handRef does not resolve")
        if hand.get("status") != "active":
            raise ValidationError("handRef is not active")
        agent = self.agents.get(agent_ref) or {}
        if agent.get("hand") != hand.get("engine"):
            raise ValidationError("handRef engine does not match assigned Agent")
        return hand

    def hand_surface(self, hand_ref, project_ref):
        surface_ref = "%s/%s" % (hand_ref, project_ref[len("project://"):])
        if surface_ref not in self.surfaces:
            raise ValidationError("Hand surface does not resolve")
        return surface_ref
