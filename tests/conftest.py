import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


@pytest.fixture(scope="session")
def example_csv():
    """The synthetic helpdesk export, generated deterministically rather than committed."""
    path = ROOT / "examples" / "tickets.csv"
    if not path.exists():
        subprocess.run([sys.executable, str(ROOT / "examples" / "build_example.py")], check=True,
                       capture_output=True)
    return path


@pytest.fixture
def mk():
    from ticketmatch.tickets import make_ticket

    def _mk(id, subject, body, when="2026-12-10 10:00", status="open", resolution=""):
        return make_ticket({"id": id, "created_at": when, "subject": subject, "body": body,
                            "status": status, "resolution": resolution})
    return _mk
