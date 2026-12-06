"""The map (static/diagram.js), run in Node with a fake page. Skipped without Node."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from app.airport import LEVEL_1_AIRPORT

pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
SCRIPT = Path(__file__).parent / "js" / "diagram_check.mjs"


def run(tmp_path, diagram, runway, phase):
    f = tmp_path / "d.json"
    f.write_text(json.dumps(diagram))
    out = subprocess.run(["node", str(SCRIPT), str(f), runway, phase], capture_output=True,
                         text=True, timeout=20, check=True).stdout
    return json.loads(out)


@pytest.mark.parametrize("runway", ["27", "9"])
def test_airplane_holds_short_next_to_the_active_runway_number(tmp_path, runway):
    r = run(tmp_path, LEVEL_1_AIRPORT.diagram, runway, "HOLDING_SHORT")
    labels = r["labels"]
    assert labels["9"]["x"] < labels["27"]["x"]          # 9 is ALWAYS the west end
    assert labels[runway]["active"]
    nearest = min(labels, key=lambda end: abs(labels[end]["x"] - r["plane"]["x"]))
    assert nearest == runway, r
