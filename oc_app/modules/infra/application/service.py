from dataclasses import dataclass

from ..domain import InfraGraph
from .ports import InfraDeclarationSource, InfraProjectionSource


@dataclass(slots=True)
class InfraApplication:
    declarations: InfraDeclarationSource
    projection: InfraProjectionSource | None = None

    def catalog(self) -> dict:
        if self.projection is None:
            raise RuntimeError("Infra projection is not configured")
        return self.projection.catalog(self.declarations)

    def graph(self) -> InfraGraph:
        return InfraGraph.build(
            raw=self.declarations.raw(), expectations=self.declarations.expectations(),
            procedures=self.declarations.procedures(), edges=self.declarations.edges(),
            findings=self.declarations.findings(), known_gaps=self.declarations.known_gaps(),
        )

    def query(self, *, start: str | None = None, direction: str | None = None,
              follow: list[str] | None = None, depth: int | None = None,
              goal: str | None = None, subject: str | None = None) -> dict:
        if goal:
            if not subject:
                raise ValueError("goal requires subject")
            graph = self.graph()
            capabilities = {
                name: {"endpoint": endpoint}
                for name, endpoint in self.declarations.gateway_capabilities()
            }
            return graph.procedure_diff(goal, subject=subject, capabilities=capabilities)
        graph = self.graph()
        if start:
            return graph.traverse(start, direction=direction or "impact",
                                  follow=follow, depth=depth or 2)
        return graph.overview()

    def validate(self) -> dict:
        errors = self.declarations.validation_errors()
        return {"ok": not errors, "errors": errors}


__all__ = ["InfraApplication"]
