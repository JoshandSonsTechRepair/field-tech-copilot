import shutil
import subprocess
from pathlib import Path

import pytest


def test_intervention_rollback_is_rendered() -> None:
    app_js = Path("src/fieldtech/api/static/app.js").read_text(encoding="utf-8")

    assert "escapeHtml(action.rollback)" in app_js
    assert "<strong>Rollback</strong>" in app_js


def test_case_state_transitions_in_browser_script() -> None:
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is needed to execute the native browser script")
    scenario = Path(__file__).parent / "browser" / "case_state.cjs"
    subprocess.run([node, str(scenario)], check=True, timeout=20)
