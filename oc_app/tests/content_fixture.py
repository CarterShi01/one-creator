"""Explicit fake-HTTP content authority for business tests, never a local mirror."""

from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from storage import OpenVikingConfig, OpenVikingStore
from storage.providers.openviking.test_openviking import FAKE_KEY, ROOT, FakeOV
from oc_app.modules.desk.adapters.openviking import OpenVikingDeskFactory
from oc_app.modules.memory.adapters.openviking import (
    OpenVikingMemoryRepository, OpenVikingTaskContextStorage,
)
from oc_app.modules.project.adapters.openviking import OpenVikingProjectContextStorage
from oc_app.modules.goal.context_storage import GoalContextStorage


@dataclass(frozen=True)
class ContentFixture:
    store: OpenVikingStore
    desks: OpenVikingDeskFactory
    memory: OpenVikingMemoryRepository
    tasks: OpenVikingTaskContextStorage
    environment: dict[str, str]
    projects: OpenVikingProjectContextStorage
    goals: GoalContextStorage

    def project_context_factory(self, principal, slug, collection):
        if collection in ("notes", "resources"):
            return self.projects.project_context(principal, slug, collection)
        if collection == "memory":
            return self.memory.project_context(principal, slug, collection)
        return self.desks.project_context(principal, slug, collection)


@contextmanager
def content_fixture(root, owner="founder"):
    """Caller owns root/SQL lifecycle and opts into any environment patching."""
    http = FakeOV()
    try:
        coordination = Path(root) / "providers/openviking/coordination"
        store = OpenVikingStore(OpenVikingConfig(http.endpoint, FAKE_KEY, ROOT, coordination))
        store.initialize()
        for path in ("content/desk", "content/memory/global", "content/memory/projects",
                 "content/projects", "content/goals"):
            store.mkdir(path)
        environment = {
            "OC_CONTENT_PROVIDER": "openviking", "OC_OPENVIKING_URL": http.endpoint,
            "OC_OPENVIKING_API_KEY": FAKE_KEY, "OC_OPENVIKING_ROOT_URI": ROOT,
            "OC_OPENVIKING_COORDINATION_DIR": str(coordination), "OC_DESK_OWNER": owner,
        }
        yield ContentFixture(store, OpenVikingDeskFactory(store, owner),
                             OpenVikingMemoryRepository(store),
                             OpenVikingTaskContextStorage(store), environment,
                             OpenVikingProjectContextStorage(store), GoalContextStorage(store))
    finally:
        http.close()