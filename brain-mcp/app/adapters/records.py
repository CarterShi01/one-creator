"""brain-mcp · projection/adapters/records — metadata-only Cockpit receipt index."""
import _repo


def _tools():
    _repo.ensure_brain_mcp()
    import records_tools as R
    return R


def index(limit=500):
    """Read the durable index. Missing index means known-empty; corruption raises."""
    return _tools().list_(limit=limit)["records"]