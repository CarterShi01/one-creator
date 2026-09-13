"""Validate and atomically publish Project-learner suggestions."""
from oc_app.modules.team.api import project_suggestion_scope, validate_project_suggestions


validate_suggestions = validate_project_suggestions


def write_suggestions(project: str, document, *, repository=None):
    if repository is None:
        raise RuntimeError('explicit SQL suggestions repository required')
    scope = project_suggestion_scope(project)
    return repository.write(scope, validate_suggestions(document))
