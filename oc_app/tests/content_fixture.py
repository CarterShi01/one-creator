"""Explicit local content authority for business tests (Personal ships local only)."""

from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from storage.providers.local import LocalContentConfig, LocalContentStore
from oc_app.modules.project.adapters.content_storage import ContentProjectContextStorage
from oc_app.modules.project.adapters.task_context_storage import ContentTaskContextStorage


@dataclass(frozen=True)
class ContentFixture:
    store: LocalContentStore
    tasks: ContentTaskContextStorage
    environment: dict[str, str]
    projects: ContentProjectContextStorage

    def project_context_factory(self, principal, slug, collection):
        return self.projects.project_context(principal, slug, collection)


@contextmanager
def content_fixture(root):
    """Caller owns root/SQL lifecycle and opts into any environment patching.

    Hosts started with ``environment`` open the same local content root.
    """
    content_root = Path(root).resolve() / "local-content"
    store = LocalContentStore(LocalContentConfig(root=content_root).validate())
    store.initialize()
    store.mkdir("content/projects")
    environment = {"OC_CONTENT_PROVIDER": "local", "OC_LOCAL_CONTENT_ROOT": str(content_root)}
    yield ContentFixture(
        store, ContentTaskContextStorage(store), environment,
        ContentProjectContextStorage(store),
    )
