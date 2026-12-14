import json
from pathlib import Path

from app.api import app

SNAPSHOT = Path(__file__).resolve().parents[1] / "snapshots" / "openapi.json"


def test_openapi_snapshot_matches() -> None:
    expected = json.loads(SNAPSHOT.read_text())
    actual = json.loads(json.dumps(app.openapi(), sort_keys=True))
    assert actual == expected
