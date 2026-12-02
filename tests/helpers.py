import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))


def fresh_runtime():
    """A runtime on a throwaway database, seeded from the sample tenant."""
    from cxagent.runtime import AgentRuntime

    tmp = Path(tempfile.mkdtemp(prefix="cxagent-test-"))
    rt = AgentRuntime(db_path=tmp / "test.db")
    rt.sync_accounts()
    rt.sync_documents()
    rt.refresh_health()
    return rt
