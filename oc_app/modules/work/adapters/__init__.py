from .kanboard import KanboardWorkStore
from .objectdb_receipts import ObjectDbPlanReceiptRepository
from .objectdb_store import ObjectDbWorkStore


def work_store(factory):
    """Select the Work authority for this deployment.

    Native Instances keep Work in the OC Object DB.  The frozen container
    release still runs an external Kanboard and selects it explicitly with
    ``OC_WORK_STORE=kanboard`` until its own data migration lands.
    """
    import os

    selected = os.environ.get("OC_WORK_STORE", "objectdb").strip().lower() or "objectdb"
    if selected == "objectdb":
        return ObjectDbWorkStore(factory=factory)
    if selected == "kanboard":
        return KanboardWorkStore()
    raise RuntimeError("OC_WORK_STORE must be objectdb or kanboard")


__all__ = ["KanboardWorkStore", "ObjectDbPlanReceiptRepository", "ObjectDbWorkStore", "work_store"]
