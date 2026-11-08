"""Explicit fake-HTTP content authority for business tests, never a local mirror."""

from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from storage.providers.openviking import OpenVikingConfig, OpenVikingStore
from storage.providers.openviking.test_openviking import FAKE_KEY, ROOT, FakeOV
from oc_app.modules.project.adapters.content_storage import ContentProjectContextStorage
from oc_app.modules.project.adapters.task_context_storage import ContentTaskContextStorage


@dataclass(frozen=True)
class ContentFixture:
    store: OpenVikingStore
    tasks: ContentTaskContextStorage
    environment: dict[str, str]
    projects: ContentProjectContextStorage

    def project_context_factory(self, principal, slug, collection):
        return self.projects.project_context(principal, slug, collection)


@contextmanager
def content_fixture(root):
    """Caller owns root/SQL lifecycle and opts into any environment patching."""
    http = FakeOV()
    try:
        coordination = Path(root) / "providers/openviking/coordination"
        store = OpenVikingStore(OpenVikingConfig(http.endpoint, FAKE_KEY, ROOT, coordination))
        store.initialize()
        store.mkdir("content/projects")
        environment = {
            "OC_CONTENT_PROVIDER": "openviking", "OC_OPENVIKING_URL": http.endpoint,
            "OC_OPENVIKING_API_KEY": FAKE_KEY, "OC_OPENVIKING_ROOT_URI": ROOT,
            "OC_OPENVIKING_COORDINATION_DIR": str(coordination),
        }
        yield ContentFixture(
            store, ContentTaskContextStorage(store), environment,
            ContentProjectContextStorage(store),
        )
    finally:
        http.close()
